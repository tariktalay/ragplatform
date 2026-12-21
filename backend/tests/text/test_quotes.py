import json

from app.text.quotes import find_quote
from tests.conftest import ROOT

PAGE = "Ürünler, sipariş onayın-\ndan itibaren 30 gün içinde tes1im edilir."


def cut(quote, page=PAGE):
    span = find_quote(quote, page)
    return span and page[span.start:span.end]


def test_quote_tolerates_ocr_noise_but_not_digits():
    assert find_quote("sipariş onayından itibaren 30 gün içinde teslim edilir", PAGE)
    assert find_quote("sipariş onayından itibaren 80 gün içinde teslim edilir", PAGE) is None


def test_span_points_at_the_original_text():
    assert cut("sipariş onayından itibaren 30 gün") == "sipariş onayın-\ndan itibaren 30 gün"


def test_whitespace_case_and_quote_marks_do_not_matter():
    page = "Ceza,\n  sözleşme bedelinin   %10’unu aşamaz."
    assert cut("sözleşme bedelinin %10'unu aşamaz", page) == "sözleşme bedelinin   %10’unu aşamaz"


def test_missing_turkish_letters_from_ocr_still_match_exactly():
    span = find_quote("Bağıl nem %60'ı geçemez", "2. Bagil nem %60'i geçemez.")
    assert span and span.exact


def test_number_must_not_be_part_of_a_longer_number():
    assert find_quote("30 gün", "Süre 130 gündür.") is None
    assert find_quote("250,50 TL", "Birim fiyat 1.250,50 TL") is None
    assert find_quote("Süre 1", "Süre 12 aydır") is None


def test_invented_and_glued_sentences_are_rejected():
    page = json.loads((ROOT / "evaluation/ground_truth.json").read_text(encoding="utf-8"))["Karayel_Tedarik_Sozlesmesi.pdf"][1]
    assert find_quote("Ürünler, sipariş onayından itibaren 30 gün içinde teslim edilir.", page)
    assert find_quote("Yüklenici gecikmeden dolayı sorumlu tutulamaz.", page) is None
    assert find_quote("Ürünler 30 gün içinde teslim edilir ve 24 ay garantilidir.", page) is None


def test_opposite_meaning_is_not_a_fuzzy_match():
    page = "Tek seferde yapılan teslimatlar için kısmi teslimat kabul edilmez."
    assert find_quote("Tek seferde yapılan teslimatlar için kısmi teslimat kabul edilir.", page) is None


def test_empty_quote_is_rejected():
    assert find_quote("  ", PAGE) is None
