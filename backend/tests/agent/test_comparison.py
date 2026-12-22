import asyncio
import json

import pytest

from tests.agent.conftest import K, P, evidence_id, judged
from tests.fakes import FakeLLM

QUOTES = {("Teslim süresi", K): ("30 gün", "sipariş onayından itibaren", "sipariş onayından itibaren 30 gündür"),
          ("Teslim süresi", P): ("45 gün", "avans ödemesinden itibaren", "avans ödemesinden itibaren 45 gündür"),
          ("Garanti", K): ("24 ay", None, "Garanti süresi 24 aydır"),
          ("Garanti", P): ("18 ay", None, "Garanti süresi 18 aydır"),
          ("Ceza", K): ("Her gün için ceza", "gecikme hâlinde", "her gün için ceza uygulanır")}
HANDLES = {K: "B1", P: "B2"}


def table_search(*headings):
    return [("search", {"queries": list(headings), "documents": ["B1", "B2"], "per_document": True})]


def cell(messages, heading, document, **changes):
    if (heading, document) not in QUOTES and not changes:
        return {"heading": heading, "document": HANDLES[document], "status": "missing", "value": None, "condition": None, "citations": []}
    value, condition, quote = changes.get("as_", QUOTES.get((heading, document)))
    source, text = changes.get("source", document), changes.get("quote", quote)
    return {"heading": heading, "document": HANDLES[document], "status": "found", "value": value, "condition": condition,
            "citations": [{"evidence_id": evidence_id(messages, source, text), "quote": text}]}


def missing(heading, document):
    return {"heading": heading, "document": HANDLES[document], "status": "missing", "value": None, "condition": None, "citations": []}


def table(*headings, cells=None, summary=(), documents=("B1", "B2")):
    return lambda messages: [("submit_comparison", {
        "headings": list(headings), "documents": list(documents), "summary": [{"text": t, "headings": h} for t, h in summary],
        "cells": cells(messages) if cells else [cell(messages, h, d) for h in headings for d in (K, P)]})]


def fixes(*cells):
    return lambda messages: {"cells": [c(messages) if callable(c) else c for c in cells]}


def found(result, heading, document):
    ids = {d["name"]: d["id"] for d in result.table["documents"]}
    [c] = [c for c in result.table["cells"] if c["heading"] == heading and c["document_id"] == ids[document]]
    return c


async def test_table_with_sources(run):
    summary = [("Karayel'de teslim süresi 30 gün, Poyraz'da 45 gündür.", ["Teslim süresi"])]
    result, llm = await run(table_search("Teslim süresi", "Garanti"), table("Teslim süresi", "Garanti", summary=summary), judged(*[True] * 5))
    assert result.status == "answered" and result.table["headings"] == ["Teslim süresi", "Garanti"]
    c = found(result, "Teslim süresi", P)
    assert (c["status"], c["value"], c["condition"]) == ("found", "45 gün", "avans ödemesinden itibaren")
    assert (c["citations"][0].document_name, c["citations"][0].page) == (P, 1)
    assert [s.text for s in result.sentences] == [summary[0][0]] and {c.document_name for c in result.sentences[0].citations} == {K, P}
    json.dumps(result.to_json())


async def test_per_document_search_covers_every_document(run):
    _, llm = await run(table_search("Garanti"), table("Garanti"), judged(True, True))
    shown = "\n".join(m["content"] for m in llm.calls[1]["messages"])
    assert "24 aydır" in shown and "18 aydır" in shown


async def test_false_missing_is_caught_by_the_server(run):
    """Model Poyraz'ın teslim süresine "yok" der, belge ise 45 gün yazar."""
    result, llm = await run(table_search("Garanti", "Teslim süresi"),
                            table("Teslim süresi", cells=lambda m: [cell(m, "Teslim süresi", K), missing("Teslim süresi", P)]), judged(True),
                            fixes(lambda m: cell(m, "Teslim süresi", P)), judged(True))
    c = found(result, "Teslim süresi", P)
    assert (c["status"], c["value"]) == ("found", "45 gün") and result.status == "answered"
    assert "45 gündür" in llm.text(3) and llm.calls[3]["schema"] == "Fixes"


async def test_unfixed_missing_becomes_uncertain_with_the_page(run):
    draft = table("Teslim süresi", cells=lambda m: [cell(m, "Teslim süresi", K), missing("Teslim süresi", P)])
    result, _ = await run(table_search("Teslim süresi"), draft, judged(True), fixes(missing("Teslim süresi", P)))
    c = found(result, "Teslim süresi", P)
    assert (c["status"], c["value"]) == ("uncertain", None) and "45 gündür" in c["citations"][0].quote and result.status == "partial"


async def test_true_missing_stays_missing(run):
    result, llm = await run(table_search("Ceza"), table("Ceza"), judged(True), coverage_threshold=0.6)
    assert found(result, "Ceza", P)["status"] == "missing" and found(result, "Ceza", K)["status"] == "found"
    assert result.status == "answered" and len(llm.calls) == 3


async def test_coverage_is_not_trusted_when_reranking_is_down(run, reranker):
    """Puan yoksa "belgede yok" kesinleşmez."""
    reranker.down = True
    result, _ = await run(table_search("Ceza"), table("Ceza"), judged(True), fixes(missing("Ceza", P)))
    assert found(result, "Ceza", P)["status"] == "uncertain"


async def test_same_value_under_a_different_condition_is_not_called_the_same(run, add, chat, make_user):
    user = make_user()
    k = await add(user, K, [("Ödeme", "Bedel, faturanın kabulünden itibaren 60 gün içinde ödenir.", 1)])
    p = await add(user, P, [("Ödeme", "Bedel, fatura tarihinden itibaren 60 gün içinde ödenir.", 1)])
    cells = lambda m: [cell(m, "Ödeme", K, as_=("60 gün", "faturanın kabulünden itibaren", "faturanın kabulünden itibaren 60 gün")),  # noqa: E731
                       cell(m, "Ödeme", P, as_=("60 gün", "fatura tarihinden itibaren", "fatura tarihinden itibaren 60 gün"))]
    summary = [("Ödeme süresi iki sözleşmede de aynıdır.", ["Ödeme"]), ("Ödeme süresi iki sözleşmede de 60 gündür ama başlangıçları farklıdır.", ["Ödeme"])]
    result, _ = await run(table_search("Ödeme"), table("Ödeme", cells=cells, summary=summary), judged(True, True, True), scope=await chat(user, k, p))
    assert [s.text for s in result.sentences] == [summary[1][0]]


async def test_every_heading_document_pair_has_a_cell(run):
    """Modelin yazmadığı hücre de sunucunun denetiminden geçer."""
    result, _ = await run(table_search("Teslim süresi", "Garanti"),
                          table("Teslim süresi", "Garanti", cells=lambda m: [cell(m, "Teslim süresi", K), cell(m, "Garanti", K)]), judged(True, True),
                          fixes(lambda m: cell(m, "Teslim süresi", P), lambda m: cell(m, "Garanti", P)), judged(True, True))
    assert len(result.table["cells"]) == 4 and all(c["status"] == "found" for c in result.table["cells"])


async def test_quote_from_the_other_document_is_rejected(run):
    swapped = lambda m: [cell(m, "Garanti", K), cell(m, "Garanti", P, source=K, quote="Garanti süresi 24 aydır", as_=("24 ay", None, ""))]  # noqa: E731
    result, llm = await run(table_search("Garanti"), table("Garanti", cells=swapped), judged(True), fixes(lambda m: cell(m, "Garanti", P)), judged(True))
    assert found(result, "Garanti", P)["value"] == "18 ay" and "başka belge" in llm.text(3)


async def test_wrong_value_is_never_shown(run):
    wrong = lambda m: cell(m, "Garanti", P, as_=("36 ay", None, "Garanti süresi 18 aydır"))  # noqa: E731
    result, _ = await run(table_search("Garanti"), table("Garanti", cells=lambda m: [cell(m, "Garanti", K), wrong(m)]), judged(True), fixes(wrong))
    c = found(result, "Garanti", P)
    assert (c["status"], c["value"]) == ("uncertain", None) and "18 aydır" in c["citations"][0].quote and result.status == "partial"


async def test_correction_names_the_number_that_is_not_quoted(run):
    """Model hangi sayıyı düzelteceğini bilmezse aynı hücreyi yeniden yazıyor."""
    wrong = lambda m: [cell(m, "Garanti", K), cell(m, "Garanti", P, as_=("18 ay", "en çok 36 ay", "Garanti süresi 18 aydır"))]  # noqa: E731
    _, llm = await run(table_search("Garanti"), table("Garanti", cells=wrong), judged(True), fixes(lambda m: cell(m, "Garanti", P)), judged(True))
    assert "alıntıda olmayan sayı: 36" in llm.text(3) and "o sayının yazdığı cümleyi de" in llm.text(3)


@pytest.mark.parametrize("second", ["missing", "unknown"])
async def test_uncertain_cell_always_points_to_a_page(run, second):
    """Düzeltme turunda alıntı kaybolsa da kullanıcı "kaynağa bak" yazısının yanında bir kaynak görür."""
    unknown = {**missing("Garanti", P), "status": "found", "value": "36 ay", "citations": [{"evidence_id": "K99", "quote": "Garanti 36 aydır"}]}
    first = unknown if second == "unknown" else None
    draft = table("Garanti", cells=lambda m: [cell(m, "Garanti", K), first or cell(m, "Garanti", P, as_=("36 ay", None, "Garanti süresi 18 aydır"))])
    result, _ = await run(table_search("Garanti"), draft, judged(True), fixes(first or missing("Garanti", P)))
    c = found(result, "Garanti", P)
    assert c["status"] == "uncertain" and c["citations"][0].document_name == P and "18 aydır" in c["citations"][0].quote


async def test_timeout_during_corrections_keeps_what_was_verified(run):
    class SlowCorrection(FakeLLM):
        async def structured(self, messages, schema, **more):
            if schema.__name__ == "Fixes":
                await asyncio.sleep(60)
            return await super().structured(messages, schema, **more)

    wrong = lambda m: [cell(m, "Garanti", K), cell(m, "Garanti", P, as_=("36 ay", None, "Garanti süresi 18 aydır"))]  # noqa: E731
    result, _ = await run(llm=SlowCorrection(table_search("Garanti"), table("Garanti", cells=wrong), judged(True)), max_seconds=3)
    assert result.status == "partial" and result.incomplete
    assert found(result, "Garanti", K)["value"] == "24 ay" and found(result, "Garanti", P)["status"] == "uncertain"


async def test_forgotten_second_quote_is_added_from_the_same_section(run, add, chat, make_user):
    """Üst sınır alıntılanan cümlenin yanındaki cümlede yazıyorsa sunucu onu da alıntıya ekler; kararı yine denetçi verir."""
    user = make_user()
    k = await add(user, K, [("Ceza", "Her takvim günü için bedelin %0,5'i oranında ceza uygulanır. Toplam ceza bedelin %10'unu aşamaz. Ödeme 60 gündür.", 1)])
    p = await add(user, P, [("Ceza", "Her takvim günü için bedelin %0,3'ü oranında ceza uygulanır.", 1)])
    cells = lambda m: [cell(m, "Ceza", K, as_=("günlük %0,5", "en çok %10", "Her takvim günü için bedelin %0,5'i oranında ceza uygulanır")),  # noqa: E731
                       cell(m, "Ceza", P, as_=("günlük %0,3", None, "Her takvim günü için bedelin %0,3'ü oranında ceza uygulanır"))]
    result, llm = await run(table_search("Ceza"), table("Ceza", cells=cells), judged(True, True), scope=await chat(user, k, p))
    c = found(result, "Ceza", K)
    assert c["status"] == "found" and [x.quote for x in c["citations"]][1:] == ["Toplam ceza bedelin %10'unu aşamaz."]
    assert "Toplam ceza bedelin" in llm.text(2) and "Ödeme 60" not in llm.text(2)


async def test_summary_waiting_for_a_corrected_cell_is_judged_again(run):
    """Düzeltme turunda model özeti yeniden yazmaz; ilk turda dayanağı eksik kalan cümle, hücre düzelince denetlenir."""
    text = "Garanti Karayel'de 24 ay, Poyraz'da 18 aydır."
    wrong = lambda m: [cell(m, "Garanti", K), cell(m, "Garanti", P, as_=("36 ay", None, "Garanti süresi 18 aydır"))]  # noqa: E731
    result, _ = await run(table_search("Garanti"), table("Garanti", cells=wrong, summary=[(text, ["Garanti"])]), judged(True),
                            fixes(lambda m: cell(m, "Garanti", P)), judged(True, True))
    assert [s.text for s in result.sentences] == [text]


async def test_summary_heading_may_be_written_slightly_differently(run):
    text = "Garanti Karayel'de 24 ay, Poyraz'da 18 aydır."
    result, _ = await run(table_search("Garanti"), table("Garanti", summary=[(text, ["Garanti süresi"])]), judged(True, True, True))
    assert [s.text for s in result.sentences] == [text]


async def test_condition_must_be_in_the_quote_too(run):
    """Koşul da denetlenir: denetleyen model hücreyi reddederse hücre düzeltilir."""
    result, llm = await run(table_search("Garanti"), table("Garanti"), judged(True, False), fixes(lambda m: cell(m, "Garanti", P)), judged(True))
    assert found(result, "Garanti", P)["status"] == "found" and len(llm.calls) == 5


async def test_summary_may_mention_a_missing_cell(run):
    summary = [("Karayel'de her gün için ceza uygulanır, Poyraz'da ceza maddesi bulunmamaktadır.", ["Ceza"])]
    result, llm = await run(table_search("Ceza"), table("Ceza", summary=summary), judged(True, True), coverage_threshold=0.6)
    assert [s.text for s in result.sentences] == [summary[0][0]] and "bulunamadı" in llm.text(2)


async def test_summary_number_must_come_from_the_table(run):
    summary = [("Karayel'in garantisi 6 ay daha uzundur.", ["Garanti"]), ("Garanti Karayel'de 24 ay, Poyraz'da 18 aydır.", ["Garanti"])]
    result, _ = await run(table_search("Garanti"), table("Garanti", summary=summary), judged(True, True, True))
    assert [s.text for s in result.sentences] == [summary[1][0]]


async def test_too_large_table_is_cut_and_says_so(run):
    headings = [f"Başlık {i}" for i in range(9)]
    result, _ = await run(table_search("Garanti"), table(*headings, "Garanti", cells=lambda m: []), fixes(), coverage_threshold=0.99)
    assert len(result.table["headings"]) == 8 and result.incomplete


@pytest.mark.parametrize("documents", [["B1"], ["B1", "B9"], ["B1", "B1"]])
async def test_comparison_needs_two_known_documents(run, documents):
    result, llm = await run(table_search("Garanti"), table("Garanti", documents=documents, cells=lambda m: []), table("Garanti"), judged(True, True))
    assert llm.calls[2]["messages"][-1]["content"].startswith("Hata:") and result.status == "answered"


@pytest.mark.parametrize("text, kept", [
    ("Her iki sözleşmede de garanti vardır: 24 ay ve 18 ay.", True), ("Her iki yılda da garanti vardır.", True),
    ("Garanti iki ay daha uzundur.", False),
])
async def test_counting_the_documents_is_not_a_number_claim(run, text, kept):
    result, _ = await run(table_search("Garanti"), table("Garanti", summary=[(text, ["Garanti"])]), judged(True, True, True))
    assert bool(result.sentences) is kept
