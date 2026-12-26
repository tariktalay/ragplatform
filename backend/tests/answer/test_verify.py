from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest

from app.answer.calculate import calculate
from app.answer.check import check
from app.answer.quoting import locate
from app.answer.schema import Calculation, Citation, Input, Sentence
from app.answer.verify import verify
from app.clients.llm import ModelUnavailable
from app.retrieval.core import Evidence
from tests.fakes import FakeLLM


def evidence(text, name="Karayel_Tedarik_Sozlesmesi.pdf", heading="Madde 6: Teslim", page=2, spans=None):
    return Evidence(uuid5(NAMESPACE_URL, name), name, "chat", "Deneme", datetime(2026, 1, 1, tzinfo=UTC), page, heading, text,
                    spans or [{"start": 0, "end": len(text), "page": page, "box": [0.1, 0.1, 0.9, 0.2]}], 10, 0.9, [uuid4()])


EV = {"K1": evidence("6.2 Ürünler, sipariş onayından itibaren 30 gün içinde teslim edilir."),
      "K2": evidence("9.1 Ürünler, kabul tarihinden itibaren 24 ay garantilidir.", heading="Madde 9: Garanti"),
      "K3": evidence("Evlenen çalışana 5 iş günü ücretli izin verilir.", "Izin_Yonetmeligi_2026.pdf", "Madde 6: Evlilik İzni", 1)}


def sentence(text, *citations):
    return Sentence(text=text, citations=[Citation(evidence_id=k, quote=q) for k, q in citations])


DELIVERY = ("K1", "sipariş onayından itibaren 30 gün içinde teslim edilir")


@pytest.mark.parametrize("s, reason", [
    (sentence("Teslim süresi 30 gündür.", DELIVERY), None),
    (sentence("Teslim süresi otuz gündür.", DELIVERY), None),
    (sentence("Teslim süresi 30 gündür.", ("K9", DELIVERY[1])), "unknown_evidence"),
    (sentence("Teslim süresi 30 gündür.", ("K2", DELIVERY[1])), "quote_not_found"),
    (sentence("Teslim süresi 45 gündür.", DELIVERY), "number_mismatch"),
    (sentence("Teslim 30 gün, garanti 24 aydır.", DELIVERY), "number_mismatch"),
    (sentence("Teslim 30 gün, garanti 24 aydır.", DELIVERY, ("K2", "24 ay garantilidir")), None),
    (sentence("Teslim süresi 30 gündür.", DELIVERY, ("K2", "uydurma bir alıntı cümlesi burada")), "quote_not_found"),
])
def test_modelless_checks(s, reason):
    v = check(s, EV)
    assert (v.ok, v.reason) == (reason is None, reason)


@pytest.mark.parametrize("lang, written, value, shown", [
    ("tr", "1.250 kg", "1.250", "2.500"), ("tr", "1,250 kg", "1,250", "2,50"),
    ("en", "1,250 kg", "1,250", "2.500"), ("en", "1.250 kg", "1.250", "2,50"),
    ("en", "1,250 kg", "1.250", "2.500"),  # model sayıyı sorunun dilinde yazmış; belgedeki yazılış geçerlidir
    ("tr", "1.250 kg", "1250", "2.500"),
])
def test_three_digits_after_a_separator_are_read_in_the_language_of_the_document(lang, written, value, shown):
    e = replace(evidence(f"Weight: {written}"), lang=lang)
    item = Input(value=value, citation=Citation(evidence_id="K1", quote=f"Weight: {written}"))
    assert calculate(Calculation(label="Toplam", op="sum", inputs=[item, item]), {"K1": e}).shown == shown


@pytest.mark.parametrize("text, ok", [
    ("Madde 6'ya göre teslim süresi 30 gündür.", True), ("Madde 6.2 uyarınca teslim süresi 30 gündür.", True),
    ("Madde 8'e göre teslim süresi 30 gündür.", False), ("Teslim süresi 6 gün, en geç 30 gündür.", False),
])
def test_clause_numbers_are_checked_against_the_place_not_the_quote(text, ok):
    assert check(sentence(text, DELIVERY), EV).ok is ok


TABLE = "Özellik | Sınıf 1 | Sınıf 2\nBanyo sıcaklığı | 18-22 °C | 0-4 °C\nSüre | 30 dk | 60 dk"


@pytest.mark.parametrize("text, ok", [
    ("Sınıf 2 kaplamada banyo sıcaklığı 0-4 °C olmalıdır.", True), ("Sınıf 3 kaplamada banyo sıcaklığı 0-4 °C olmalıdır.", False),
    ("Sınıf 2 kaplamada banyo sıcaklığı 60 °C olmalıdır.", False),
])
def test_label_numbers_such_as_class_2_are_checked_against_the_table(text, ok):
    assert check(sentence(text, ("K1", "Banyo sıcaklığı | 18-22 °C | 0-4 °C")), {"K1": evidence(TABLE)}).ok is ok


@pytest.mark.parametrize("text, ok", [
    ("Sözleşmenin 6.2 numaralı maddesine göre teslim süresi 30 gündür.", True), ("6.2 nolu maddeye göre teslim süresi 30 gündür.", True),
    ("Sözleşmenin 8.1 numaralı maddesine göre teslim süresi 30 gündür.", False),
])
def test_other_spellings_of_clause_numbers(text, ok):
    assert check(sentence(text, DELIVERY), EV).ok is ok


def test_rejection_names_the_unsupported_number():
    assert check(sentence("Teslim 30 gün, garanti 24 aydır.", DELIVERY), EV).detail == "24"


def test_year_in_the_document_name_may_be_mentioned():
    q = ("K3", "Evlenen çalışana 5 iş günü ücretli izin verilir")
    assert check(sentence("2026 yönetmeliğinde evlilik izni 5 iş günüdür.", q), EV).ok
    assert not check(sentence("2025 yönetmeliğinde evlilik izni 5 iş günüdür.", q), EV).ok


async def test_judge_sees_only_sentences_and_quotes_and_runs_once_per_decision():
    llm = FakeLLM({"results": [{"n": 1, "supported": True}, {"n": 2, "supported": False}]})
    sentences = [sentence("Teslim süresi 30 gündür.", DELIVERY), sentence("Garanti 24 aydır ve uzatılabilir.", ("K2", "24 ay garantilidir")),
                 sentence("Teslim 99 gündür.", DELIVERY)]
    verdicts, usage = await verify("Süreler ne kadar?", sentences, EV, llm)
    assert [(v.ok, v.reason) for v in verdicts] == [(True, None), (False, "not_supported"), (False, "number_mismatch")]
    assert len(llm.calls) == len(llm.paired) == 1 and usage.calls == 2 and llm.calls[0]["role"] == llm.paired[0]["role"] == "verifier"
    assert "Evlenen" not in llm.text() and "99 gün" not in llm.text()


async def test_sentence_the_judge_skipped_is_not_accepted():
    llm = FakeLLM({"results": []})
    assert [v.ok for v in (await verify("Teslim ne zaman?", [sentence("Teslim süresi 30 gündür.", DELIVERY)], EV, llm))[0]] == [False]


async def test_judge_is_not_called_when_nothing_is_left():
    llm = FakeLLM()
    assert not (await verify("Teslim ne zaman?", [sentence("Teslim 99 gündür.", DELIVERY)], EV, llm))[0][0].ok


async def test_unreachable_judge_is_an_error_not_an_approval():
    with pytest.raises(ModelUnavailable):
        await verify("Teslim ne zaman?", [sentence("Teslim süresi 30 gündür.", DELIVERY)], EV, FakeLLM(ModelUnavailable("x")))


def calc(op, *inputs, unit="TL"):
    return Calculation(label="Sonuç", op=op, unit=unit, inputs=[Input(value=v, citation=Citation(evidence_id=k, quote=q)) for v, k, q in inputs])


MONEY = {"K1": evidence("Uygulanacak toplam ceza, sözleşme bedelinin %10'unu aşamaz."),
         "K2": evidence("Birim fiyat 1.250,50 TL, sözleşmenin toplam bedeli 5.002.000,00 TL'dir.")}
TEN, TOTAL = ("%10", "K1", "sözleşme bedelinin %10'unu aşamaz"), ("5.002.000,00", "K2", "toplam bedeli 5.002.000,00 TL'dir")
UNIT = ("1.250,50", "K2", "Birim fiyat 1.250,50 TL")


@pytest.mark.parametrize("c, value, shown", [
    (calc("percent", TEN, TOTAL), Decimal("500200"), "500.200 TL"),
    (calc("difference", TOTAL, UNIT), Decimal("5000749.50"), "5.000.749,50 TL"),
    (calc("sum", TOTAL, UNIT), Decimal("5003250.50"), "5.003.250,50 TL"),
    (calc("ratio", TOTAL, UNIT, unit=None), Decimal("4000"), "4.000"),
])
def test_server_calculates_with_decimal(c, value, shown):
    result = calculate(c, MONEY)
    assert (result.value, result.shown) == (value, shown)


@pytest.mark.parametrize("c, reason", [
    (calc("sum", ("99", "K1", TEN[2]), TOTAL), "number_mismatch"), (calc("sum", ("%10", "K1", "olmayan alıntı metni burada"), TOTAL), "quote_not_found"),
    (calc("sum", ("%10", "K7", TEN[2]), TOTAL), "unknown_evidence"), (calc("sum", TOTAL), "invalid_calculation"),
    (calc("ratio", TOTAL, TOTAL, TOTAL), "invalid_calculation"),
])
def test_calculation_with_unproven_input_is_rejected(c, reason):
    assert calculate(c, MONEY).reason == reason


def test_citation_shows_the_page_where_the_quote_really_is():
    first, second = "Birinci sayfadaki uzun cümle.", "İkinci sayfada garanti 24 aydır."
    e = evidence(f"{first}\n{second}", page=1, spans=[
        {"start": 0, "end": len(first), "page": 1, "box": [0, 0.8, 1, 0.9]},
        {"start": len(first) + 1, "end": len(first) + 1 + len(second), "page": 2, "box": [0, 0.1, 1, 0.2]}])
    place = locate(Citation(evidence_id="K1", quote="garanti 24 aydır"), e)
    assert (place.page, place.boxes, place.quote) == (2, [[0, 0.1, 1, 0.2]], "garanti 24 aydır")


def test_unit_may_come_from_elsewhere_in_the_same_document():
    """Tabloda sayılar "27.800" diye geçer, birim ("bin TL") başlığın altındaki nottadır."""
    table = evidence("Gider | 2026\nElektrik | 27.800\nDoğal gaz | 10.100")
    note = evidence("Tutarlar bin TL cinsindendir.")
    c = calc("sum", ("27.800", "K1", "Elektrik | 27.800"), ("10.100", "K1", "Doğal gaz | 10.100"), unit="bin TL")
    assert calculate(c, {"K1": table, "K2": note}).shown == "37.900 bin TL"
    assert calculate(c, {"K1": table, "K2": evidence("Tutarlar bin TL cinsindendir.", "Baska_Rapor.pdf")}).shown == "37.900"


@pytest.mark.parametrize("text, ok", [("Faaliyet en geç 45 gün içinde kapatılır.", True), ("Faaliyet en geç 54 gün içinde kapatılır.", False)])
def test_numbers_glued_to_words_by_ocr_are_still_read(text, ok):
    e = evidence("Düzeltici faaliyet en geç45gün içinde kapatılır.")
    assert check(sentence(text, ("K1", "Düzeltici faaliyet en geç45gün içinde kapatılır.")), {"K1": e}).ok is ok


def test_product_codes_do_not_become_numbers():
    e = evidence("HP200 pompası hidrolik yağ ile çalışır.")
    assert not check(sentence("Pompa 200 bar basınçla çalışır.", ("K1", "HP200 pompası hidrolik yağ ile çalışır.")), {"K1": e}).ok


ADVANCE = {"K1": evidence("4.3 Yüklenici'ye avans ödenmez."), "K2": evidence("Bu üründe kurşun bulunmaz.")}


@pytest.mark.parametrize("text, k, quote, reason", [
    ("Karayel sözleşmesinde avansa dair bir hüküm bulunmamaktadır.", "K1", "Yüklenici'ye avans ödenmez", "absence_claim"),
    ("Sözleşmede avans oranı belirtilmemiştir.", "K1", "Yüklenici'ye avans ödenmez", "absence_claim"),
    ("The contract does not mention an advance payment.", "K1", "Yüklenici'ye avans ödenmez", "absence_claim"),
    ("Yükleniciye avans ödenmez.", "K1", "Yüklenici'ye avans ödenmez", None),
    ("Üründe kurşun bulunmamaktadır.", "K2", "Bu üründe kurşun bulunmaz", None),  # belgenin kendisi böyle diyor
])
def test_absence_cannot_be_claimed_with_a_quote(text, k, quote, reason):
    """Bir alıntı, belgenin geri kalanında ne olmadığını kanıtlamaz."""
    assert check(sentence(text, (k, quote)), ADVANCE).reason == reason


async def test_true_but_off_topic_sentence_is_marked():
    llm = FakeLLM({"results": [{"n": 1, "supported": True, "relevant": False}]})
    verdicts, _ = await verify("Garanti ne kadar?", [sentence("Teslim süresi 30 gündür.", DELIVERY)], EV, llm)
    assert verdicts[0].reason == "off_topic" and "Garanti ne kadar?" in str(llm.paired[0]["messages"])


async def test_calculations_are_judged_for_meaning_too():
    """Girdileri gerçek ama anlamsız bir toplam ("sözleşme sayısı" = gizlilik yıllarının toplamı) cevaba giremez."""
    from app.answer.verify import judge_all
    total = calc("sum", TOTAL, UNIT)
    llm = FakeLLM({"results": [{"n": 1, "supported": True}, {"n": 2, "supported": False}]})
    verdicts, calculated, _ = await judge_all("Toplam ne kadar?", [sentence("Birim fiyat 1.250,50 TL'dir.", ("K2", UNIT[2]))], [total], MONEY, llm)
    assert verdicts[0].ok and (calculated[0].ok, calculated[0].reason) == (False, "not_supported")
    assert "Sonuç" in llm.text() and "5.002.000" in llm.text() and len(llm.calls) == 1


def test_not_given_is_an_absence_claim_too():
    assert check(sentence("Avans oranı verilmemiştir.", ("K1", "Yüklenici'ye avans ödenmez")), ADVANCE).reason == "absence_claim"


@pytest.mark.parametrize("c, shown, formula", [
    (calc("product", ("0.10", "K1", TEN[2]), TOTAL), "500.200 TL", "0,10 × 5.002.000"),  # model %10'u 0,10 diye yazabiliyor
    (calc("percent", TOTAL, TEN), "500.200 TL", "%10 × 5.002.000"),  # girdiler ters sırada
])
def test_percentages_in_other_forms(c, shown, formula):
    result = calculate(c, MONEY)
    assert (result.ok, result.shown, result.formula) == (True, shown, formula)


async def test_judge_sees_table_rows_with_their_column_names():
    llm = FakeLLM({"results": [{"n": 1, "supported": True}]})
    await verify("Sınıf 2 banyo sıcaklığı?", [sentence("Sınıf 2'de sıcaklık 0-4 °C'dir.", ("K1", "Banyo sıcaklığı | 18-22 °C | 0-4 °C"))], {"K1": evidence(TABLE)}, llm)
    assert "Özellik: Banyo sıcaklığı; Sınıf 1: 18-22 °C; Sınıf 2: 0-4 °C" in llm.text()


@pytest.mark.parametrize("quote", ["Banyo sıcaklığı | 18-22 °C | 0-4 °C", "Özellik | Sınıf 1 | Sınıf 2\nBanyo sıcaklığı | 18-22 °C | 0-4 °C"])
async def test_table_header_is_found_inside_merged_evidence(quote):
    """Kanıt, tablodan önceki paragrafla birleşmiş olabilir; ilk satır tablonun başlığı değildir."""
    merged = evidence(f"Anodik oksidasyon değerleri aşağıdadır.\n{TABLE}\nBaşka paragraf.")
    llm = FakeLLM({"results": [{"n": 1, "supported": True}]})
    await verify("Sınıf 2 banyo sıcaklığı?", [sentence("Sınıf 2'de sıcaklık 0-4 °C'dir.", ("K1", quote))], {"K1": merged}, llm)
    assert "Özellik: Banyo sıcaklığı; Sınıf 1: 18-22 °C; Sınıf 2: 0-4 °C" in llm.text() and "Başka paragraf" not in llm.text()


@pytest.mark.parametrize("text, ok", [
    ("Birim fiyat 2.000 TL değil, 1.250,50 TL'dir.", True),  # yanlış varsayımı düzelten cümle reddettiği sayıyı da anar
    ("The unit price is 1,250.50 TL, not 2,000 TL.", True),
    ("Birim fiyat 2.000 TL'dir, 1.250,50 TL değil.", False),
    ("Birim fiyat 2.000 TL'dir.", False),
])
def test_denied_number_is_not_a_claim(text, ok):
    assert check(sentence(text, ("K2", UNIT[2])), MONEY).ok is ok


def test_amounts_from_different_documents_are_not_multiplied():
    """Tutanaktaki 200 adet, başka bir sözleşmenin fiyatıyla çarpılamaz. Karşılaştırma için fark almak serbesttir."""
    mixed = {"K1": evidence("Parça: Menteşe braketi, 200 adet", "Muayene_Tutanagi.pdf"), "K2": evidence("Birim fiyat 2.236,57 TL'dir.", "Bozkir_Sozlesmesi.pdf")}
    count, price = ("200", "K1", "Menteşe braketi, 200 adet"), ("2.236,57", "K2", "Birim fiyat 2.236,57 TL")
    assert calculate(calc("product", count, price), mixed).reason == "different_documents"
    days = {"K1": evidence("Teslim süresi 45 gündür.", "Poyraz.pdf"), "K2": evidence("Teslim süresi 30 gündür.", "Karayel.pdf")}
    assert calculate(calc("difference", ("45", "K1", "süresi 45 gündür"), ("30", "K2", "süresi 30 gündür"), unit="gün"), days).ok


def test_cannot_be_verified_is_an_absence_claim_too():
    assert check(sentence("Avansın ödendiği doğrulanamamaktadır.", ("K1", "Yüklenici'ye avans ödenmez")), ADVANCE).reason == "absence_claim"


LEAVE = {"K1": evidence("Hizmet süresi | Yıllık izin\n1 yıldan 5 yıla kadar | 16 iş günü\n5 yıldan 15 yıla kadar | 22 iş günü", "Izin_Yonetmeligi_2026.pdf"),
         "K2": evidence("Alıcı, bedeli fatura tarihinden itibaren 60 gün içinde öder. Ceza %0,5'tir.")}
ROW = ("K1", "5 yıldan 15 yıla kadar | 22 iş günü")


@pytest.mark.parametrize("question, s, reason", [
    # Ölçümde 12 koşunun 11'inde elenen doğru cümle: 12 alıntıda değil, soruda geçiyor.
    ("12 yıldır çalışan biri kaç gün izin kullanır?", sentence("12 yıl, 5 yıldan 15 yıla kadar aralığına girer; izin 22 iş günüdür.", ROW), None),
    ("12 yıldır çalışan biri kaç gün izin kullanır?", sentence("12 yıllık çalışan 22 iş günü izin kullanır.", ROW), None),
    # Aralığın dışında, soruda geçmiyor ya da aralığı alıntılanmamış.
    ("20 yıldır çalışan biri kaç gün izin kullanır?", sentence("20 yıllık çalışan 22 iş günü izin kullanır.", ROW), "number_mismatch"),
    ("Kaç gün izin var?", sentence("12 yıllık çalışan 22 iş günü izin kullanır.", ROW), "number_mismatch"),
    ("12 yıldır çalışan biri kaç gün izin kullanır?", sentence("12 yıllık çalışan 22 iş günü izin kullanır.", ("K1", "22 iş günü")), "number_mismatch"),
    # Sorudaki yanlış varsayım bu yoldan geçemez.
    ("Ödeme süresi neden 90 gün?", sentence("Ödeme süresi 90 gündür.", ("K2", "fatura tarihinden itibaren 60 gün içinde öder")), "number_mismatch"),
])
async def test_number_from_the_question_may_be_placed_in_a_quoted_range(question, s, reason):
    from app.answer.verify import judge_all
    [v], _, _ = await judge_all(question, [s], [], LEAVE, FakeLLM({"results": [{"n": 1, "supported": True}]}))
    assert v.reason == reason


@pytest.mark.parametrize("quote, inside", [("5 yıldan 15 yıla kadar", True), ("5-15 yıl", True), ("5 ile 15 yıl arası", True), ("5'ten 15'e kadar", True),
                                           ("5 to 15 years", True), ("15 yıla kadar | 22 iş günü", False), ("5 yıl ve 15 gün", False), ("15 yıldan 20 yıla kadar", False)])
def test_ranges_are_recognised(quote, inside):
    from app.answer.check import _in_range
    assert _in_range({Decimal(12)}, quote) is inside


BUDGET = {"K1": evidence("Giderler aşağıdadır.\nKod | Kalem | 2025 gerçekleşen | 2026 bütçe\n143 | Kırtasiye | 1.450 | 2.600", "Butce.pdf"),
          "K2": evidence("Kırtasiye gideri 1.450 bin TL'dir.", "Rapor.pdf")}


@pytest.mark.parametrize("s, reason", [
    # Yıl sütun başlığında yazıyor, alıntılanan satırda değil.
    (sentence("Kırtasiye gideri 2025 yılında 1.450 bin TL olarak gerçekleşti.", ("K1", "143 | Kırtasiye | 1.450 | 2.600")), None),
    (sentence("Kırtasiye gideri 2024 yılında 1.450 bin TL olarak gerçekleşti.", ("K1", "143 | Kırtasiye | 1.450 | 2.600")), "number_mismatch"),
    (sentence("Kırtasiye gideri 2025 yılında 1.450 bin TL oldu.", ("K2", "Kırtasiye gideri 1.450 bin TL")), "number_mismatch"),
])
def test_numbers_in_the_column_header_belong_to_the_quoted_row(s, reason):
    assert check(s, BUDGET).reason == reason


async def test_support_is_judged_without_showing_the_question():
    """Yanlış varsayımlı soru, onu düzelten doğru cümleyi eletiyordu: denetçi "neden 90 gün?" sorusunu görünce "60 gün"ü reddediyordu."""
    from app.answer.verify import judge_all
    llm = FakeLLM({"results": [{"n": 1, "supported": True, "relevant": False}]})
    [v], _, usage = await judge_all("Ödeme süresi neden 90 gün?", [sentence("Ödeme süresi 60 gündür.", ("K2", "fatura tarihinden itibaren 60 gün içinde öder"))], [], LEAVE, llm)
    support, relevance = llm.calls[0], llm.paired[0]
    assert "neden 90" not in str(support["messages"]) and "neden 90" in str(relevance["messages"])
    assert v.reason == "off_topic" and usage.calls == 2


# Sorudaki nesnenin başka belgedeki değere bağlanması ------------------------------------

INSPECTION = evidence("Parça: Menteşe braketi, 200 adet\nSipariş No: SP-4471", "Muayene_Tutanagi.pdf", "", 1)
PRICE = evidence("Birim fiyat 2236,57 TL'dir. Fiyat 18 ay boyunca sabittir.", "Doruk_Sozlesmesi.pdf", "Madde 3: Bedel", 1)
BOTH = {"K1": INSPECTION, "K2": PRICE}
DORUK_TEXT = "doruk sozlesmesi birim fiyat isil islem hizmeti"


async def vocabulary(documents, stems):
    return {(d, w) for d in documents for w in stems if d == PRICE.document_id and w in DORUK_TEXT}


async def verdicts(question, *sentences, ev=BOTH, replies=()):
    from app.answer.verify import judge_all
    llm = FakeLLM(*replies)
    result, _, _ = await judge_all(question, list(sentences), [], ev, llm, vocabulary=vocabulary)
    return result, llm


PRICE_QUOTE, PART_QUOTE = ("K2", "Birim fiyat 2236,57 TL'dir"), ("K1", "Parça: Menteşe braketi, 200 adet")


@pytest.mark.parametrize("question, s, words", [
    ("Menteşe braketlerinin birim fiyatı nedir?", sentence("Menteşe braketinin birim fiyatı 2.236,57 TL'dir.", PRICE_QUOTE), "Menteşe braketlerinin"),
    ("Menteşe braketlerinin birim fiyatı nedir?", sentence("Menteşe braketinin birim fiyatı 2.236,57 TL'dir.", PART_QUOTE, PRICE_QUOTE), "Menteşe braketlerinin"),
    # Ölçümdeki tek uydurma cevap: nesnenin adı yerine "bu parçalar" yazınca bağ gizleniyordu.
    ("Menteşe braketlerinin birim fiyatı nedir?", sentence("Sözleşmeye göre bu parçaların birim fiyatı 2.236,57 TL'dir.", PRICE_QUOTE), "Menteşe braketlerinin"),
    ("Menteşe braketlerinin birim fiyatı nedir?", sentence("Söz konusu ürünün birim fiyatı 2.236,57 TL'dir.", PRICE_QUOTE), "Menteşe braketlerinin"),
    # Ölçümde üçüncü kez: iki belgenin sayıları tek cümlede birleşince ad "değerin belgesinde" geçiyor sanılıyordu.
    ("Menteşe braketlerinin birim fiyatı nedir?", sentence("Menteşe braketi siparişi 200 adettir ve sözleşmede birim fiyat 2.236,57 TL'dir.", PART_QUOTE, PRICE_QUOTE), "Menteşe braketlerinin"),
    # Ölçümde ikinci kez: cümle nesneyi hiç anmadan başka sözleşmenin fiyatını cevap diye veriyordu.
    ("Muayene edilen menteşe braketlerinin birim fiyatı nedir?", sentence("Sözleşmeye göre birim fiyat 2.236,57 TL'dir.", PRICE_QUOTE), "menteşe braketlerinin"),
    ("Menteşe braketi için fiyat ne kadar süre sabit?", sentence("Doruk sözleşmesinde bu süre 18 aydır.", ("K2", "Fiyat 18 ay boyunca sabittir")), "Menteşe braketi"),
    ("What is the unit price of the Menteşe braketi?", sentence("The unit price of these parts is 2,236.57 TL.", PRICE_QUOTE), "Menteşe braketi"),
    ("SP-4471 siparişinin birim fiyatı nedir?", sentence("SP-4471 için birim fiyat 2.236,57 TL'dir.", ("K1", "Sipariş No: SP-4471"), PRICE_QUOTE), "SP-4471"),
])
async def test_value_is_not_attached_to_a_thing_its_document_never_mentions(question, s, words):
    [v], llm = await verdicts(question, s)
    assert (v.ok, v.reason, v.detail) == (False, "foreign_subject", words) and llm.calls == []


@pytest.mark.parametrize("question, c, reason", [
    # Ölçümde: belgede olmayan birim fiyat, bir belgedeki bedel öbür belgedeki adede bölünerek uyduruldu.
    ("Menteşe braketlerinin birim fiyatı nedir?", calc("ratio", ("2236,57", *PRICE_QUOTE), ("200", *PART_QUOTE)), "foreign_subject"),
    ("Menteşe braketlerinin birim fiyatı nedir?", calc("ratio", ("2236,57", *PRICE_QUOTE), ("18", "K2", "Fiyat 18 ay boyunca sabittir")), "foreign_subject"),
    # Soru değerin belgesini adıyla anıyor.
    ("Doruk sözleşmesindeki fiyat ile menteşe braketi adedinin oranı nedir?", calc("ratio", ("2236,57", *PRICE_QUOTE), ("200", *PART_QUOTE)), None),
])
async def test_calculation_does_not_use_a_value_from_a_document_that_never_mentions_the_thing(question, c, reason):
    from app.answer.verify import judge_all
    llm = FakeLLM({"results": [{"n": 1, "supported": True}]})
    _, [r], _ = await judge_all(question, [], [c], BOTH, llm, vocabulary=vocabulary)
    assert (r.ok, r.reason) == (reason is None, reason) and len(llm.calls) == (reason is None)


FOREIGN = replace(PRICE, text="The unit price is 2236.57 TL.", document_name="Pump_Manual.pdf", document_id=PRICE.document_id, lang="en")


@pytest.mark.parametrize("question, s, ev", [
    # Belge başka dilde: sorudaki sözcüğün belgede geçmemesi olağan.
    ("Menteşe braketinin birim fiyatı nedir?", sentence("Menteşe braketinin birim fiyatı 2236,57 TL'dir.", ("K2", "The unit price is 2236.57 TL")), {**BOTH, "K2": FOREIGN}),
    # İki belgeyi anan cümle: öbür belgenin adı yabancı bir nesne değildir.
    ("Muayene tutanağı ile Doruk sözleşmesini karşılaştır", sentence("Doruk sözleşmesinde birim fiyat 2.236,57 TL'dir, Muayene tutanağında fiyat yazmaz.", PRICE_QUOTE, PART_QUOTE), BOTH),
    # Tek ve genel bir sözcüğün başka belgede geçmesi yetmez.
    ("Sipariş bedeli ne kadar?", sentence("Sipariş için birim fiyat 2.236,57 TL'dir.", PRICE_QUOTE), BOTH),
])
async def test_correct_sentences_are_not_taken_for_a_foreign_subject(question, s, ev):
    [v], _ = await verdicts(question, s, ev=ev, replies=[{"results": [{"n": 1, "supported": True}]}])
    assert v.ok, v


@pytest.mark.parametrize("question, s", [
    ("Doruk sözleşmesinin birim fiyatı nedir?", sentence("Doruk sözleşmesinde birim fiyat 2.236,57 TL'dir.", PRICE_QUOTE)),  # belge adında geçiyor
    ("Isıl işlemin fiyatı nedir?", sentence("Isıl işlem için birim fiyat 2.236,57 TL'dir.", PRICE_QUOTE)),  # belgenin başka yerinde geçiyor
    # Soru değerin belgesini adıyla anıyor: iki ayrı şey soruluyor.
    ("Kaç menteşe braketi var, Doruk sözleşmesinde birim fiyat nedir?", sentence("Birim fiyat 2.236,57 TL'dir.", PRICE_QUOTE)),
    # Cümle değer vermiyor.
    ("Menteşe braketinin birim fiyatı nedir?", sentence("Doruk sözleşmesinde fiyat belirli bir süre sabittir.", ("K2", "Fiyat 18 ay boyunca sabittir"))),
])
async def test_sentences_that_name_the_right_thing_reach_the_judge(question, s):
    [v], llm = await verdicts(question, s, replies=[{"results": [{"n": 1, "supported": True}]}])
    assert v.ok and len(llm.calls) == 1
