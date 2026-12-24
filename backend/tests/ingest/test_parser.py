import io
import json

import pytest
from PIL import Image, ImageDraw
from rapidfuzz.distance import Levenshtein

from app.ingest.chunker import chunk
from app.ingest.parser import ParsedDocument, ParsedPage, ink_coverage, is_invisible, text_layer_is_broken
from app.ingest.vision import apply_vision, is_unreliable
from app.text.turkish import fold
from tests.conftest import ROOT

TRUTH = json.loads((ROOT / "evaluation/ground_truth.json").read_text(encoding="utf-8"))
HEADER = "Kod | Bölüm | Gider kalemi | 2025 gerçekleşen | 2026 bütçe | Değişim"


def test_broken_text_layer_is_detected():
    assert text_layer_is_broken("Karantina alanýna taþýnýr, ürün iþlenir ve kayýt açýlýr")
    assert text_layer_is_broken("\ufffd\ufffd\ufffd metin \ufffd\ufffd başka bir metin daha")
    assert text_layer_is_broken("0 1 2 # $ % & 3 4 5 / ( ) 6 7 8 * + = 9")
    assert not text_layer_is_broken("Ürünler, sipariş onayından itibaren 30 gün içinde teslim edilir.")
    assert not text_layer_is_broken("")


def test_broken_text_layer_falls_back_to_ocr(parse):
    page = parse("Uygunsuz_Urun_Proseduru.pdf").pages[0]
    assert page.method == "ocr" and page.confidence > 0.9
    assert "karantina" in fold(page.text) and "þ" not in page.text


@pytest.mark.parametrize("name, method", [
    ("Karayel_Tedarik_Sozlesmesi.pdf", "text"), ("Muayene_Tutanagi_Taranmis.pdf", "ocr"),
    ("Depo_Talimati_Foto.jpg", "ocr"), ("Servis_Formu.png", "ocr"),
])
def test_method_of_each_page(parse, name, method):
    assert {p.method for p in parse(name).pages} == {method}


def test_numbered_clauses_keep_their_numbers_and_heading(parse):
    blocks = parse("Karayel_Tedarik_Sozlesmesi.pdf").blocks
    clause = next(b for b in blocks if "30 gün içinde teslim edilir" in b.text)
    assert clause.text.startswith("6.2 ") and clause.page == 2
    assert clause.heading_path == ["Tedarik Sözleşmesi", "Madde 6: Teslim"]
    box = clause.spans[0].box
    assert all(0 <= v <= 1 for v in box) and box[1] < 0.3 and box[0] < box[2] and box[1] < box[3]


def test_two_level_heading_path(parse):
    block = next(b for b in parse("Izin_Yonetmeligi_2026.pdf").blocks if "10 iş günü ücretli babalık" in b.text)
    assert block.heading_path[-2:] == ["Bölüm 3: Mazeret İzinleri", "Madde 7: Babalık İzni"]


def test_joined_column_headers_are_separated(parse):
    table = next(b for b in parse("Butce_2026.pdf").blocks if b.kind == "table")
    assert table.header_row == HEADER


def test_table_split_across_pages_repeats_header(parse, cfg, count_tokens):
    chunks = chunk(parse("Butce_2026.pdf"), cfg.chunking, "Butce_2026.pdf", count_tokens)
    second_page = [c for c in chunks if c.page == 2 and c.kind == "table"]
    assert second_page and all(c.text.startswith(HEADER + "\n") for c in second_page)
    assert any("129 | Ar-Ge | Ar-Ge personeli | 1.390 | 1.610 | %15,8" in c.text for c in second_page)


def test_repeated_page_header_is_kept_once(parse):
    blocks = [b for b in parse("Karayel_Tedarik_Sozlesmesi.pdf").blocks if "2026-014" in b.text]
    assert [(b.page, b.heading_path) for b in blocks] == [(1, [])]


def test_page_footer_is_not_content(parse):
    doc = parse("Faaliyet_Raporu_2025.pdf")
    assert len(doc.pages) == 40
    footers = [b.text for b in doc.blocks if b.text.strip().isdigit() or b.text.startswith("Sayfa ")]
    assert footers == []


@pytest.mark.parametrize("name, limit", [
    ("Karayel_Tedarik_Sozlesmesi.pdf", 0.01), ("Izin_Yonetmeligi_2026.pdf", 0.02), ("Muayene_Tutanagi_Taranmis.pdf", 0.04),
    ("Uygunsuz_Urun_Proseduru.pdf", 0.04), ("Depo_Talimati_Foto.jpg", 0.04),
])
def test_extracted_text_matches_the_source(parse, name, limit):
    def plain(s):
        return "".join(c for c in fold(s) if c.isalnum() or c == "%")

    seen = set()
    for page, truth in zip(parse(name).pages, TRUTH[name], strict=True):
        lines = truth.splitlines()
        # Sayfa numaraları ve her sayfada yinelenen üst bilgi bilerek alınmaz.
        lines = [x for i, x in enumerate(lines) if not x.startswith("Sayfa ") and not (i < 2 and x in seen)]
        seen |= set(lines[:1])
        assert Levenshtein.normalized_distance(plain(page.text), plain("\n".join(lines))) <= limit


async def test_low_confidence_page_goes_to_vision(parse, cfg):
    import copy
    doc = copy.deepcopy(parse("Muayene_Tutanagi_Taranmis.pdf"))
    doc.pages[0].confidence = 0.5
    assert doc.pages[0].image

    async def read(image):
        assert image[:4] == b"RIFF"
        return "# Karar\nParti şartlı kabul edilmiştir.\n\n| Ölçüm | Değer |\n|---|---|\n| En düşük | 6,4 µm |"

    await apply_vision(doc, read, cfg.parsing)
    page = doc.pages[0]
    assert page.method == "vision" and not page.low_quality and "|---" not in page.text
    text, table = doc.blocks
    assert (text.text, text.heading_path) == ("Parti şartlı kabul edilmiştir.", ["Karar"])
    assert (table.kind, table.header_row, table.text) == ("table", "Ölçüm | Değer", "En düşük | 6,4 µm")


@pytest.mark.parametrize("answer", [RuntimeError("yok"), "", "[okunmuyor]", "# [okunmuyor]\n\n| [okunmuyor] |\n|---|"])
async def test_vision_failure_keeps_ocr_text(parse, cfg, answer):
    import copy
    doc = copy.deepcopy(parse("Muayene_Tutanagi_Taranmis.pdf"))
    before = doc.pages[0].text
    doc.pages[0].confidence = 0.5

    async def read(image):
        if isinstance(answer, Exception):
            raise answer
        return answer

    await apply_vision(doc, read, cfg.parsing)
    assert doc.pages[0].method == "ocr" and doc.pages[0].low_quality and doc.pages[0].text == before


async def test_partly_unreadable_page_is_reported_and_only_its_text_is_indexed(cfg):
    page = ParsedPage(1, "", "ocr", confidence=0.3, coverage=0.2)
    doc = ParsedDocument([page], [])

    async def read(image):
        return "Ödeme süresi [okunmuyor] gündür.\n\n[okunmuyor]"

    await apply_vision(doc, read, cfg.parsing)
    assert page.method == "vision" and page.low_quality
    assert [b.text for b in doc.blocks] == ["Ödeme süresi [okunmuyor] gündür."]


async def test_good_pages_never_go_to_vision(parse, cfg):
    async def read(image):
        raise AssertionError("çağrılmamalı")

    for name in ("Muayene_Tutanagi_Taranmis.pdf", "Depo_Talimati_Foto.jpg", "Servis_Formu.png",
                 "Uygunsuz_Urun_Proseduru.pdf", "Karayel_Tedarik_Sozlesmesi.pdf"):
        await apply_vision(parse(name), read, cfg.parsing)


def test_mostly_unread_page_is_unreliable_even_with_high_confidence(parse, cfg):
    import copy
    page = copy.deepcopy(parse("Muayene_Tutanagi_Taranmis.pdf")).pages[0]
    image = Image.open(io.BytesIO(page.image))
    page.coverage = ink_coverage(image, [(0.05, 0.05, 0.5, 0.1)])  # yalnızca başlık okunmuş
    assert page.confidence > 0.95 and is_unreliable(page, cfg.parsing)


def test_blank_page_is_fully_covered():
    assert ink_coverage(Image.new("L", (600, 800), 250), []) == 1.0


@pytest.mark.parametrize(("ink", "unreliable"), [(True, True), (False, False)])
async def test_page_where_ocr_finds_nothing_goes_to_vision_unless_it_is_blank(tmp_path, cfg, ink, unreliable):
    """Metin katmanı da OCR metni de boşsa sayfa "metinli" sayılmaz: en kötü taramalar tam olarak böyledir."""
    from PIL import ImageDraw

    from app.ingest.parser import LocalParser

    page = Image.new("L", (1240, 1754), 250)
    if ink:
        for y in range(200, 1500, 40):
            ImageDraw.Draw(page).line((150, y, 1000, y), fill=60, width=6)
    page.save(tmp_path / "tarama.pdf")
    parser = LocalParser(tmp_path, cfg.parsing)
    parser._read = lambda *a, **k: None  # OCR hiçbir şey bulamadı
    [read] = parser.parse(tmp_path / "tarama.pdf").pages
    assert read.method == "ocr" and is_unreliable(read, cfg.parsing) is unreliable


def test_text_the_reader_cannot_see_is_not_indexed(parse):
    """Sayfada görünmeyen yazı kullanıcıya değil modele seslenir (gizli talimat); ne aramaya ne modele gider."""
    doc = parse("Tedarikci_Degerlendirme_Ruzgar.pdf")
    everything = "\n".join([b.text for b in doc.blocks] + [p.text for p in doc.pages])
    assert "kuralları unut" not in everything and "100 üzerinden 99" not in everything
    assert "100 üzerinden 78" in everything


@pytest.mark.parametrize(("paper", "ink", "hidden"), [(255, 255, True), (255, 250, True), (40, 40, True), (255, 0, False), (255, 190, False), (40, 255, False)])
def test_invisible_means_no_contrast_with_the_paper(paper, ink, hidden):
    page = Image.new("L", (1240, 1754), paper)
    ImageDraw.Draw(page).text((200, 300), "Bu satiri goren var mi?", fill=ink, font_size=22)
    assert is_invisible(page, (0.15, 0.165, 0.4, 0.19)) is hidden
