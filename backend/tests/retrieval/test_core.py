import dataclasses

import pytest

from app.retrieval.core import Scope


def pages(result):
    return [(e.document_name, e.page) for e in result.items]


@pytest.mark.parametrize("text", ["teslim süresi", "teslim suresi", "TESLİM SÜRESİ", "teslim süresinin"])
async def test_spelling_variants_find_same_page(retriever, contracts, text):
    _, k, _, scope = contracts
    assert pages(await retriever.search(scope, text, [], document_ids=[k]))[0] == ("Karayel_Sozlesmesi.pdf", 4)


async def test_document_name_in_question_finds_right_document(retriever, contracts):
    scope = contracts[3]
    assert pages(await retriever.search(scope, "Karayel sözleşmesinde teslim süresi", []))[0] == ("Karayel_Sozlesmesi.pdf", 4)
    assert pages(await retriever.search(scope, "Poyraz sözleşmesinde teslim süresi", []))[0] == ("Poyraz_Sozlesmesi.pdf", 1)


async def test_chat_scope_never_returns_other_documents(retriever, contracts, chat):
    user, k, p, _ = contracts
    only_poyraz = await chat(user, p)
    assert {e.document_id for e in (await retriever.search(only_poyraz, "Karayel teslim süresi", [])).items} == {p}
    assert (await retriever.search(Scope(user, None, False), "teslim", [])).items == []
    wide = await retriever.search(dataclasses.replace(only_poyraz, wide=True), "Karayel teslim süresi", [])
    assert {e.document_id: e.source for e in wide.items} == {k: "mine", p: "chat"}


async def test_private_document_of_other_user_is_never_returned(retriever, contracts, add, make_user):
    _, k, _, scope = contracts
    other = make_user("Komşu")
    shared = await add(other, "Ortak.pdf", KARAYEL_SHARED, "shared")
    wide_other = Scope(other, scope.conversation_id, True)
    for doc_ids in (None, [k]):
        result = await retriever.search(wide_other, "teslim süresi", ["garanti"], document_ids=doc_ids)
        assert {e.document_id for e in result.items} <= {shared}
    owner = await retriever.search(dataclasses.replace(scope, wide=True), "ortak talimat", [])
    hit = next(e for e in owner.items if e.document_id == shared)
    assert (hit.source, hit.added_by) == ("shared", "Komşu") and hit.added_at


KARAYEL_SHARED = [("Giriş", "Bu ortak talimat herkes içindir.", 1)]


async def test_document_ids_outside_scope_are_ignored(retriever, contracts, chat):
    user, k, p, _ = contracts
    scope = await chat(user, p)
    assert (await retriever.search(scope, "teslim", [], document_ids=[k])).items == []
    assert await retriever.read_pages(scope, k, 1, 5) == []
    assert await retriever.find_text(scope, "30 gündür", k) == []


async def test_original_question_is_searched_even_with_bad_queries(retriever, contracts):
    _, k, _, scope = contracts
    result = await retriever.search(scope, "Karayel teslim süresi", ["hava durumu"])
    assert ("Karayel_Sozlesmesi.pdf", 4) in pages(result)


async def test_grouped_search_returns_results_for_every_document(retriever, contracts):
    _, k, p, scope = contracts
    result = await retriever.search(scope, "karşılaştır", ["teslim süresi", "garanti süresi"], grouped=True)
    text = {d: " ".join(e.text for e in result.items if e.document_id == d) for d in (k, p)}
    assert "30 gündür" in text[k] and "24 aydır" in text[k] and "45 gündür" in text[p] and "18 aydır" in text[p]


async def test_rerank_down_returns_unranked_results(retriever, reranker, contracts):
    reranker.down = True
    result = await retriever.search(contracts[3], "Karayel teslim süresi", [])
    assert result.reranked is False and result.items and all(e.score is None for e in result.items)
    reranker.down = False
    result = await retriever.search(contracts[3], "Karayel teslim süresi", [])
    assert result.reranked and [e.score for e in result.items] == sorted((e.score for e in result.items), reverse=True)


async def test_rare_word_beats_common_word(make_retriever, add, chat, make_user):
    user = make_user()
    doc = await add(user, "Notlar.pdf", [(f"Bölüm {i}", f"Süre konusu {i} burada anlatılır.", i) for i in range(1, 12)]
                    + [("Bölüm 12", "Tedarikçi Karayel ile görüşüldü ve karar alındı.", 12)])
    retriever = make_retriever()
    ranked = await retriever.keyword_ranking(await chat(user, doc), "Karayel süre")
    assert ranked[0].page == 12 and len(ranked) == 12


async def test_word_rarity_uses_only_visible_chunks(retriever, contracts, add, make_user):
    scope = contracts[3]
    before = [(r.id, r.score) for r in await retriever.keyword_ranking(scope, "garanti süresi")]
    stranger = make_user()
    for i in range(3):
        await add(stranger, f"Gizli{i}.pdf", [("Garanti", "Garanti süresi garanti süresi.", 1)])
    assert [(r.id, r.score) for r in await retriever.keyword_ranking(scope, "garanti süresi")] == before


async def test_neighbors_stay_in_heading_and_budget(make_retriever, add, chat, make_user):
    user = make_user()
    long = " ".join(f"Kural {i} uyarınca kayıt tutulur ve sonucu ilgili birime yazılı olarak bildirilir." for i in range(1, 121))
    doc = await add(user, "Uzun.pdf", [("Madde 1", long, 1), ("Madde 2", "Kayıtlar on yıl saklanır.", 2)])
    scope = await chat(user, doc)
    retriever = make_retriever(top_k=1)
    [e] = (await retriever.search(scope, "Kayıtlar on yıl saklanır", [])).items
    assert (e.heading, e.text) == ("Madde 2", "Kayıtlar on yıl saklanır.")
    [e] = (await retriever.search(scope, "Kural 60", [])).items
    assert e.heading == "Madde 1" and e.token_count > 300
    assert all(e.text[s["start"]:s["end"]] for s in e.spans)
    tight = make_retriever(top_k=3, evidence_max_tokens=900)
    result = await tight.search(scope, "Kural 60 kayıt", [])
    assert sum(e.token_count for e in result.items) <= 900 and len(result.top_ids) == 3


async def test_identical_text_is_returned_once(retriever, add, chat, make_user):
    a, b = make_user(), make_user()
    mine = await add(a, "Talimat.pdf", KARAYEL_SHARED)
    copy = await add(b, "Talimat.pdf", KARAYEL_SHARED, "shared")
    other = await add(a, "Baska.pdf", KARAYEL_SHARED)
    found = [e.document_id for e in (await retriever.search(Scope(a, None, True), "ortak talimat herkes", [])).items
             if e.document_id in (mine, copy, other)]
    assert len(found) == 2 and other in found  # aynı adlı kopya bir kez, başka belgedeki aynı cümle ayrı kanıt


async def test_find_text_matches_exact_phrase_with_suffix_and_plain_letters(retriever, contracts):
    _, k, p, scope = contracts
    assert [(e.document_id, e.page) for e in await retriever.find_text(scope, "teslim suresi")] == [(k, 4), (p, 1)]
    assert [(e.document_id, e.page) for e in await retriever.find_text(scope, "garanti süre", p)] == [(p, 2)]
    assert await retriever.find_text(scope, "%") == []


async def test_read_pages_returns_whole_pages_with_headings(retriever, contracts):
    _, k, _, scope = contracts
    [page] = await retriever.read_pages(scope, k, 4, 4)
    assert page.page == 4 and "Madde 6: Teslim" in page.text and "ceza uygulanır" in page.text
    assert [e.page for e in await retriever.read_pages(scope, k, 1, 99)] == [1, 2, 4, 5]


async def test_list_documents(retriever, contracts, chat):
    user, k, p, scope = contracts
    docs = await retriever.list_documents(scope)
    assert [(d.name, d.source, d.page_count) for d in docs] == [("Karayel_Sozlesmesi.pdf", "chat", 5), ("Poyraz_Sozlesmesi.pdf", "chat", 2)]
    assert [d.id for d in await retriever.list_documents(scope, "POYRAZ")] == [p]
    assert await retriever.list_documents(Scope(user, None, False)) == []


async def test_question_with_only_symbols_does_not_fail(retriever, contracts):
    for question in ("???", "'; DROP TABLE chunks; --", "a & | ! ( ) : * \\ '"):
        await retriever.search(contracts[3], question, [])


async def test_repeated_query_does_not_displace_the_question(make_retriever, contracts):
    embedded = []
    retriever = make_retriever()
    original = retriever.embedder.embed

    async def embed(texts):
        embedded.extend(texts)
        return await original(texts)

    retriever.embedder.embed = embed
    await retriever.search(contracts[3], "Teslim süresi", ["garanti", "TESLIM SURESI", " "])
    assert embedded == ["Teslim süresi", "garanti"]


LONG = [(f"Bölüm {i}", " ".join([f"bölüm{i}"] * 40), i) for i in range(1, 13)]


async def test_overview_covers_every_heading_when_it_fits(retriever, contracts):
    _, karayel, _, scope = contracts
    items, complete = await retriever.overview(scope, "Karayel sözleşmesini özetle")
    assert complete and {e.document_id for e in items} == {karayel}
    text = "\n".join(e.text for e in items)
    assert "imzalanmıştır" in text and "24 aydır" in text and [e.page for e in items] == sorted(e.page for e in items)


async def test_overview_without_a_name_takes_all_chat_documents(retriever, contracts):
    _, karayel, poyraz, scope = contracts
    items, _ = await retriever.overview(scope, "Bu belgeler ne anlatıyor?")
    assert {e.document_id for e in items} == {karayel, poyraz}


async def test_overview_of_a_long_document_is_spread_and_marked(make_retriever, add, chat, make_user):
    user = make_user()
    scope = await chat(user, await add(user, "Rapor.pdf", LONG))
    items, complete = await make_retriever(evidence_max_tokens=200).overview(scope, "özetle")
    pages = [e.page for e in items]
    assert not complete and sum(e.token_count for e in items) <= 200
    assert pages[0] == 1 and pages[-1] >= 10 and len(pages) >= 4


async def test_overview_needs_a_known_document(retriever, contracts):
    import dataclasses
    user, karayel, _, _ = contracts
    archive = Scope(user, None, True)
    assert await retriever.overview(archive, "Şirketi özetle") == ([], True)
    items, _ = await retriever.overview(archive, "Karayel sözleşmesini özetle")
    assert {e.document_id for e in items} == {karayel}
    assert (await retriever.overview(dataclasses.replace(archive, wide=False), "Karayel sözleşmesini özetle"))[0] == []


async def test_wide_search_keeps_room_for_the_documents_in_the_chat(make_retriever, add, chat, make_user):
    """Arşivde birbirine benzeyen çok sözleşme varken "bu sözleşmede" denince sohbete eklenen belge kaybolmamalı."""
    user = make_user()
    for i in range(8):
        await add(user, f"Arsiv{i}.pdf", [("Garanti", f"Garanti süresi {i + 10} aydır.", 1)], visibility="shared")
    mine = await add(user, "Ek.pdf", [("Garanti", "Ürünlerin garanti süresi, kabulden itibaren 24 ay olarak uygulanır.", 1)])
    scope = dataclasses.replace(await chat(user, mine), wide=True)
    r = make_retriever(top_k=3, rerank_candidates=4)
    found = await r.search(scope, "Garanti süresi kaç aydır?", [])
    assert any(e.source == "chat" for e in found.items) and len(found.items) == 3
    alone = await r.search(dataclasses.replace(scope, conversation_id=None), "Garanti süresi kaç aydır?", [])
    assert mine not in {e.document_id for e in alone.items}


async def test_large_comparison_does_not_flood_the_reranker(make_retriever, contracts, reranker):
    """8 başlık × 5 belge × 5 aday 200 çift eder; CPU'da yarım dakika sürer. Tablo büyüdükçe çift başına aday azalır."""
    counted, original = [], reranker.rerank

    async def rerank(query, texts):
        counted.append(len(texts))
        return await original(query, texts)

    reranker.rerank = rerank
    r = make_retriever()
    await r.search(contracts[3], "x", ["Teslim", "Garanti"], grouped=True)
    assert max(counted) == r.cfg.grouped_candidates
    counted.clear()
    await r.search(contracts[3], "x", [f"Başlık {i}" for i in range(20)], grouped=True)
    assert sum(counted) <= 80 and min(counted) == 2


async def test_words_in_looks_through_the_whole_document(make_retriever, contracts, two_users):
    _, karayel, poyraz, scope = contracts
    r = make_retriever()
    found = await r.words_in(scope, {karayel, poyraz}, ["garan", "siparis", "braket", "1.250"])
    assert found == {(karayel, "garan"), (poyraz, "garan"), (karayel, "siparis"), (karayel, "1.250")}
    assert await r.words_in(Scope(two_users[1], None, True), {karayel}, ["garan"]) == set()  # başkasının belgesi hakkında bilgi sızmaz


async def test_every_pair_keeps_its_best_part_and_the_budget_limits_the_rest(make_retriever, contracts):
    """Standart modda kanıtın üst sınırı vardır; sınır dolunca bir belgenin bir başlığı hiç görülmemiş olmamalı."""
    user, karayel, poyraz, scope = contracts
    r = make_retriever(grouped_results=3)
    ids, headings = [karayel, poyraz], ["Teslim süresi", "Garanti süresi"]
    everything = await r.search(scope, "x", headings, ids, grouped=True)
    tight = await r.search(scope, "x", headings, ids, grouped=True, budget=1)
    for heading in ("Teslim", "Garanti"):
        assert {e.document_id for e in tight.items if heading in e.heading} == {karayel, poyraz}
    assert len(tight.items) < len(everything.items)
    roomy = await r.search(scope, "x", headings, ids, grouped=True, budget=100_000)
    assert set(roomy.top_ids) == set(everything.top_ids)
    names = [e.document_id for e in roomy.items]
    assert names == sorted(names, key=ids.index)  # model her belgeyi bir arada okur


async def test_comparable_documents_are_the_named_and_the_attached_ones(make_retriever, add, chat, make_user, contracts):
    _, karayel, poyraz, scope = contracts
    r = make_retriever()
    assert {d.id for d in await r.comparable(scope, "İki sözleşmeyi karşılaştır")} == {karayel, poyraz}
    user = make_user()
    attached = await add(user, "Merlin_Agreement.pdf", [("Warranty", "The warranty is 18 months.", 1)])
    named = await add(user, "Lodos_Sozlesmesi.pdf", [("Garanti", "Garanti 12 aydır.", 1)])
    await add(user, "Butce_Raporu.pdf", [("Gider", "Gider 5 TL.", 1)])
    archive = dataclasses.replace(await chat(user, attached), wide=True)
    assert [d.id for d in await r.comparable(archive, "Merlin ile Lodos arasındaki fark")] == [named, attached]
