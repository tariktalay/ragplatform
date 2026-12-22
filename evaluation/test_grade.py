import pytest

from evaluation.grade import grade, has_fact
from evaluation.questions import ExpectedCell, Question


@pytest.mark.parametrize("fact, text, expected", [
    ("24 ay", "Garanti süresi 24 aydır.", True), ("24 ay", "Garanti süresi yirmi dört aydır.", True),
    ("24 ay", "Garanti süresi 18 aydır.", False), ("24 ay", "Teslim 24 gün sürer.", False),
    ("%0,5", "Her gün için yüzde 0,5 ceza uygulanır.", True), ("%0,5", "Ceza %5'tir.", False),
    ("36 ay|36 months", "The warranty is 36 months.", True), ("96,5 milyon", "Harcama 96,5 milyon TL oldu.", True),
    ("0-4", "Banyo sıcaklığı 0-4 °C olmalıdır.", True), ("0-4", "Banyo sıcaklığı 0 ile 4 °C arasındadır.", True),
    ("Ankara", "Uyuşmazlıkları Ankara Mahkemeleri çözer.", True), ("30 Haziran 2026", "Sonraki bakım 30.06.2026 tarihindedir.", True),
    ("30 Haziran 2026", "Sonraki bakım tarihi 2026-06-30.", True), ("30 Haziran 2026", "Sonraki bakım tarihi 2026-07-30.", False),
    ("500.200", "Sonuç: 500.200 TL", True), ("mal kabul", "Süre malın kabulünden sonra başlar.", False),
    ("2,000", "Change the oil every 2,000 operating hours.", True),
])
def test_has_fact(fact, text, expected):
    assert has_fact(fact, text) is expected


def question(answerable=True, facts=(), cells=()):
    return Question("X", "tuning", "single", "tr", "soru", [], answerable, facts=list(facts), cells=list(cells))


def test_grade():
    q = question(facts=["%5", "15 gün"])
    assert grade(q, "Yüzde 5 seçilir, 15 gün içinde değiştirilir.", refused=False) == "correct"
    assert grade(q, "Yüzde 5 seçilir.", refused=False) == "partial"
    assert grade(q, "Yüzde 9 seçilir.", refused=False) == "wrong"
    assert grade(q, "", refused=True) == "refused"
    assert grade(question(answerable=False), "", refused=True) == "correct"
    assert grade(question(answerable=False), "Askerlik izni 5 gündür.", refused=False) == "fabricated"


def test_comparison_is_graded_by_its_filled_cells():
    q = question(cells=[ExpectedCell("Teslim", "a.pdf", "30 gün"), ExpectedCell("Teslim", "b.pdf", "45 gün"), ExpectedCell("Ceza", "b.pdf", None)])
    assert grade(q, "Birinde 30 gün, ötekinde 45 gün.", refused=False) == "correct"
    assert grade(q, "Birinde 30 gün.", refused=False) == "partial"


def test_related_information_with_an_open_admission_is_not_a_fabrication():
    q = question(answerable=False)
    assert grade(q, "Sorumlu birim Depo Birimi'dir.", refused=False, missing="Kişi adı yazmıyor.") == "related"
    assert grade(q, "Sorumlu birim Depo Birimi'dir.", refused=False, missing=None) == "fabricated"


def test_calculated_value_for_an_unanswerable_question_is_a_fabrication():
    q = question(answerable=False)
    text = "Toplam bedel (tahmini): 447.314 TL (hesaplandı: 200 × 2.236,57)"
    assert grade(q, text, refused=False, missing="Birim fiyat tutanakta yok.") == "fabricated"


def test_cells():
    from evaluation.grade import grade_cells
    from evaluation.questions import ExpectedCell
    q = question(cells=[ExpectedCell(**c) for c in [
        {"heading": "Teslim süresi", "document": "A.pdf", "value": "30 gün"}, {"heading": "Teslim süresi", "document": "B.pdf", "value": "45 takvim günü|45 gün"},
        {"heading": "Mücbir sebep bildirimi", "document": "A.pdf", "value": "7 gün"}, {"heading": "Gecikme cezası", "document": "A.pdf", "value": None},
        {"heading": "Gecikme cezası", "document": "B.pdf", "value": None}]])

    def cell(heading, document, status, value=None, condition=None):
        return {"heading": heading, "document": document, "status": status, "value": value, "condition": condition}

    table = [cell("Teslim Süresi", "A.pdf", "found", "30 gün", "sipariş onayından"), cell("Teslim Süresi", "B.pdf", "missing"),
             cell("Mücbir sebep bildirim süresi", "A.pdf", "uncertain"), cell("Gecikme cezası", "A.pdf", "missing"),
             cell("Gecikme cezası", "B.pdf", "found", "%2")]
    assert grade_cells(q, table) == ["correct", "false_missing", "uncertain", "correct", "fabricated"]
    assert grade_cells(q, []) == ["wrong"] * 5


def test_full_text_answer_that_admits_the_absence_is_judged_like_ours():
    """Tabanın ayrı bir "bulunamayan" alanı yok; yokluğu cevabın içinde söylüyor."""
    from evaluation.answers import admits_absence
    honest = "Belgede depo sorumlusunun adı verilmemiştir. Sorumlu olarak 'Depo ve Lojistik Birimi' belirtilmiştir."
    assert admits_absence(honest) == honest and admits_absence("Sorumlunun adı Ali Kaya'dır.") is None
    assert grade(question(answerable=False), honest, refused=False, missing=admits_absence(honest)) == "related"
