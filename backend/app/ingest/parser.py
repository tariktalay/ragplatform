"""Belgeden sayfa metni, başlık yolu ve tablo çıkarır.

Dışarıya yalnızca bu dosyadaki veri sınıflarını verir; harici bir ayrıştırma servisi
aynı `Parser` arayüzüne bağlanabilir.
"""

import io
import logging
import math
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from app.rag_config import ParsingConfig

log = logging.getLogger(__name__)

Box = tuple[float, float, float, float]  # sol, üst, sağ, alt; sayfa boyuna oranla 0-1
Method = Literal["text", "ocr", "vision"]

MIN_LETTER_RATIO = 0.60
MAX_BROKEN_RATIO = 0.01
_BROKEN = re.compile("[ÝýÞþÐð\ufffd]")  # yanlış kodlanmış Türkçe harfler (İ, ı, Ş, ş, Ğ, ğ)
_PAGE_NUMBER = re.compile(r"(?:sayfa|page)?[\s:]*\d+(?:\s*(?:/|of|-)\s*\d+)?", re.IGNORECASE)
_PAGE_IMAGE_WIDTH = 1240
MIN_CONTRAST = 16  # 255 üzerinden; açık gri yazı 60'ın üstünde kalır


@dataclass
class Span:
    """Metnin [start:end] kısmının sayfadaki yeri. Kutu yoksa bütün sayfa gösterilir."""
    start: int
    end: int
    page: int
    box: Box | None


@dataclass
class Block:
    kind: Literal["text", "table"]
    text: str  # tabloda her satır bir metin satırıdır, başlık satırı header_row'dadır
    page: int
    spans: list[Span]
    heading_path: list[str]
    header_row: str | None = None


@dataclass
class ParsedPage:
    number: int
    text: str
    method: Method
    confidence: float | None = None
    coverage: float | None = None  # yazı izlerinin okunan kısmı
    low_quality: bool = False
    image: bytes = b""  # WebP
    pictures: list[Box] = field(default_factory=list)
    picture_letters: int = 0  # text'in resimlerin içinden okunan kısmı


@dataclass
class ParsedDocument:
    pages: list[ParsedPage]
    blocks: list[Block] = field(default_factory=list)


class Parser(Protocol):
    def parse(self, path: Path) -> ParsedDocument: ...


def text_layer_is_broken(text: str) -> bool:
    chars = [c for c in text if not c.isspace()]
    if len(chars) < 20:
        return False  # metin katmanı yok sayılır, sayfa zaten OCR'a gider
    letters = sum(c.isalpha() for c in chars)
    # Yalnızca sayı içeren tablolar da harfsizdir; işaretler çoğunluktaysa katman bozuktur.
    odd = sum(not c.isalnum() for c in chars)
    return (letters / len(chars) < MIN_LETTER_RATIO and odd / len(chars) > 0.4
            or len(_BROKEN.findall(text)) / len(chars) > MAX_BROKEN_RATIO)


class LocalParser:
    def __init__(self, models_dir: Path, cfg: ParsingConfig, threads: int = 4):
        self._models = Path(models_dir) / "docling"
        self._cfg = cfg
        self._threads = threads
        self._converters: dict[bool, object] = {}

    def _converter(self, full_page_ocr: bool):
        if full_page_ocr not in self._converters:
            from docling.datamodel.accelerator_options import AcceleratorOptions
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import HeadingHierarchyOptions, OcrMode, PdfPipelineOptions, RapidOcrOptions, TesseractCliOcrOptions
            from docling.document_converter import DocumentConverter, ImageFormatOption, PdfFormatOption

            mode = OcrMode.FULL_PAGE if full_page_ocr else OcrMode.DEFAULT
            ocr = (RapidOcrOptions(lang=["tr"], model_size="small", mode=mode) if self._cfg.ocr_engine == "rapidocr"
                   else TesseractCliOcrOptions(lang=["tur", "eng"], mode=mode))
            options = PdfPipelineOptions(
                artifacts_path=self._models, ocr_options=ocr, do_ocr=True, do_table_structure=True,
                heading_hierarchy_options=HeadingHierarchyOptions(enabled=self._cfg.heading_hierarchy),
                accelerator_options=AcceleratorOptions(device="cpu", num_threads=self._threads))
            self._converters[full_page_ocr] = DocumentConverter(format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=options),
                InputFormat.IMAGE: ImageFormatOption(pipeline_options=options)})
        return self._converters[full_page_ocr]

    def parse(self, path: Path) -> ParsedDocument:
        with open(path, "rb") as f:
            is_pdf = f.read(5) == b"%PDF-"
        if is_pdf:
            return self._parse_pdf(path)
        return self._parse_image(path)

    def _parse_image(self, path: Path) -> ParsedDocument:
        from PIL import Image, ImageOps

        with tempfile.TemporaryDirectory() as tmp, Image.open(path) as image:
            upright = ImageOps.exif_transpose(image).convert("RGB")  # telefon fotoğrafları yan kaydedilir
            source = Path(tmp) / "sayfa.png"
            upright.save(source)
            page = ParsedPage(1, "", "ocr", image=_webp(upright))
            doc = ParsedDocument([page])
            self._read(doc, source, None, full_page_ocr=False)
            self._measure_coverage(doc)
        return doc

    def _parse_pdf(self, path: Path) -> ParsedDocument:
        import pypdfium2 as pdfium

        layers, doc = [], ParsedDocument([])
        pdf = pdfium.PdfDocument(path)
        try:
            for i in range(len(pdf)):
                page = pdf[i]
                layers.append(page.get_textpage().get_text_range())
                scale = min(_PAGE_IMAGE_WIDTH / page.get_width(), 2 * _PAGE_IMAGE_WIDTH / page.get_height())
                doc.pages.append(ParsedPage(i + 1, "", "text", image=_webp(page.render(scale=scale).to_pil())))
            broken = [text_layer_is_broken(t) for t in layers]
            start = 0
            for i in range(1, len(broken) + 1):  # ardışık sayfalar birlikte okunur
                if i == len(broken) or broken[i] != broken[start]:
                    self._read(doc, path, (start + 1, i), full_page_ocr=broken[start], pdf=pdf)
                    start = i
        finally:
            pdf.close()
        for page, layer, is_broken in zip(doc.pages, layers, broken, strict=True):
            # Resmin içindeki yazı metin katmanında olmaz; metinli sayfa bu yüzden taranmış sayılmasın.
            if not is_broken and layer.strip() and len(layer.strip()) >= 0.5 * (len(page.text) - page.picture_letters):
                page.method, page.confidence = "text", None
            else:
                page.method = "ocr"
        self._measure_coverage(doc)
        return doc

    @staticmethod
    def _measure_coverage(doc: ParsedDocument) -> None:
        from PIL import Image

        boxes: dict[int, list[Box]] = {}
        for span in (s for b in doc.blocks for s in b.spans if s.box):
            boxes.setdefault(span.page, []).append(span.box)
        for page in doc.pages:
            if page.method == "ocr":
                found = boxes.get(page.number, []) + page.pictures
                page.coverage = ink_coverage(Image.open(io.BytesIO(page.image)), found)

    def _read(self, doc: ParsedDocument, path: Path, pages: tuple[int, int] | None, full_page_ocr: bool, pdf=None) -> None:
        converter = self._converter(full_page_ocr)
        result = converter.convert(path, page_range=pages) if pages else converter.convert(path)
        reader = _Reader(result.document, pdf, doc.pages, seen_furniture={b.text for b in doc.blocks})
        reader.run()
        for number, text in reader.page_texts.items():
            doc.pages[number - 1].text = "\n".join(text)
        for number, scores in result.confidence.pages.items():
            score = float(scores.ocr_score)
            page = doc.pages[(number or 1) - 1]
            page.confidence = None if math.isnan(score) else round(score, 3)
        for number, box in reader.pictures:
            doc.pages[number - 1].pictures.append(box)
        for number, letters in reader.picture_letters.items():
            doc.pages[number - 1].picture_letters = letters
        doc.blocks += reader.blocks


class _Reader:
    """Docling belgesini sırayla gezip bloklara çevirir."""

    def __init__(self, document, pdf, pages: list[ParsedPage], seen_furniture: set[str]):
        self.document, self.pdf, self._pages = document, pdf, pages
        self._images: dict[int, object] = {}
        self._seen = seen_furniture
        self.blocks: list[Block] = []
        self.page_texts: dict[int, list[str]] = {}
        self.pictures: list[tuple[int, Box]] = []
        self.picture_letters: dict[int, int] = {}
        self._headings: list[tuple[int, str]] = []
        self._orphan: tuple[str, Span] | None = None  # altında metin olmayan başlık

    def run(self) -> None:
        from docling_core.types.doc import ContentLayer, PictureItem, SectionHeaderItem, TableItem, TextItem, TitleItem

        for item, _ in self.document.iterate_items(included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE}):
            if not item.prov:
                continue
            if isinstance(item, TextItem) and self._hidden(item):
                log.warning("görünmeyen yazı atlandı: sayfa %s, %s harf", item.prov[0].page_no, len(item.text))
                continue
            if item.content_layer == ContentLayer.FURNITURE:
                self._furniture(item)
                continue
            if isinstance(item, PictureItem):
                self.pictures.append((item.prov[0].page_no, self._box(item.prov[0].page_no, item.prov[0].bbox)))
                self._picture_text(item)
            elif isinstance(item, (SectionHeaderItem, TitleItem)):
                self._heading(item)
            elif isinstance(item, TableItem):
                self._table(item)
            elif isinstance(item, TextItem) and item.text.strip():
                self._text(item)
        self._flush_orphan()

    def _hidden(self, item) -> bool:
        """Zemin renginde yazılmış metin. Okuyan göremez ama metin katmanından modele kadar giderdi: gizli talimatın en kolay yolu."""
        from PIL import Image

        for prov in item.prov:
            if prov.page_no not in self._images:
                self._images[prov.page_no] = Image.open(io.BytesIO(self._pages[prov.page_no - 1].image)).convert("L")
        return bool(item.text.strip()) and all(is_invisible(self._images[p.page_no], self._box(p.page_no, p.bbox)) for p in item.prov)

    def _picture_text(self, picture) -> None:
        """Resmin içinden okunan yazı tek blok olur, her satırın yeri ayrı tutulur. Yinelenen resim (logo) bir kez alınır."""
        from docling_core.types.doc import TextItem

        captions = {c.cref for c in picture.captions}  # resim altı yazısı ayrı bir öğe olarak zaten geziliyor
        inside = [i for i, _ in self.document.iterate_items(root=picture, traverse_pictures=True)
                  if isinstance(i, TextItem) and i.self_ref not in captions and i.prov and i.text.strip() and not self._hidden(i)]
        lines = [" ".join(i.text.split()) for i in inside]
        text = "\n".join(lines)
        if not text or text in self._seen:
            return
        self._seen.add(text)
        page, spans, at = picture.prov[0].page_no, [], 0
        for item, line in zip(inside, lines, strict=True):
            spans.append(Span(at, at + len(line), page, self._box(page, item.prov[0].bbox)))
            at += len(line) + 1
        self.picture_letters[page] = self.picture_letters.get(page, 0) + len(text)
        self._add(Block("text", text, page, spans, [h for _, h in self._headings]))

    def _furniture(self, item) -> None:
        """Sayfa üstü ve altı yazısı bir kez alınır: belge numarası çoğu zaman yalnızca oradadır."""
        text = " ".join(getattr(item, "text", "").split())
        if not text or text in self._seen or _PAGE_NUMBER.fullmatch(text):
            return
        self._seen.add(text)
        prov = item.prov[0]
        span = Span(0, len(text), prov.page_no, self._box(prov.page_no, prov.bbox))
        self.blocks.append(Block("text", text, prov.page_no, [span], []))
        self.page_texts.setdefault(prov.page_no, []).append(text)

    def _box(self, page: int, bbox) -> Box:
        size = self.document.pages[page].size
        b = bbox.to_top_left_origin(size.height)
        clamp = lambda v: round(min(max(v, 0.0), 1.0), 4)  # noqa: E731
        return clamp(b.l / size.width), clamp(b.t / size.height), clamp(b.r / size.width), clamp(b.b / size.height)

    def _add(self, block: Block) -> None:
        self._orphan = None
        self.blocks.append(block)
        for s in block.spans:
            self.page_texts.setdefault(s.page, []).append(block.text[s.start:s.end].strip())

    def _flush_orphan(self) -> None:
        if self._orphan:
            text, span = self._orphan
            self.blocks.append(Block("text", text, span.page, [span], [h for _, h in self._headings[:-1]]))
            self._orphan = None

    def _heading(self, item) -> None:
        level, text = getattr(item, "level", 0), " ".join(item.text.split())
        if not text:
            return
        if self._headings and self._headings[-1][0] >= level:
            self._flush_orphan()
        while self._headings and self._headings[-1][0] >= level:
            self._headings.pop()
        self._headings.append((level, text))
        prov = item.prov[0]
        self._orphan = (text, Span(0, len(text), prov.page_no, self._box(prov.page_no, prov.bbox)))
        self.page_texts.setdefault(prov.page_no, []).append(text)

    def _text(self, item) -> None:
        marker = (getattr(item, "marker", "") or "").strip()
        text = item.text.strip()
        if marker and marker[-1:].isalnum() | (marker[-1:] in ".)") and any(c.isalnum() for c in marker):
            text = f"{marker} {text}"  # "6.2" gibi madde numaraları soruda ve alıntıda geçer
        spans, at = [], 0
        for i, prov in enumerate(item.prov):  # sayfa sonunda bölünen paragrafın iki yeri olur
            end = len(text) if i == len(item.prov) - 1 else _word_end(text, at + prov.charspan[1] - prov.charspan[0])
            spans.append(Span(at, end, prov.page_no, self._box(prov.page_no, prov.bbox)))
            at = end
        spans = [s for s in spans if s.end > s.start]
        self._add(Block("text", text, spans[0].page, spans, [h for _, h in self._headings]))

    def _table(self, item) -> None:
        page = item.prov[0].page_no
        grid = item.data.grid
        rows = [[" ".join(c.text.split()) for c in row] for row in grid]
        n_header = 0
        while n_header < len(grid) and all(c.column_header or not c.text.strip() for c in grid[n_header]):
            n_header += 1
        header = None
        previous = self.blocks[-1] if self.blocks and self._orphan is None else None
        if (previous and previous.kind == "table" and previous.page == page - 1 and previous.header_row
                and len(previous.header_row.split(" | ")) == len(rows[0] if rows else [])):
            # Sonraki sayfada süren tablo: ilk satır başlık değil veridir, başlık öncekinden gelir.
            if " | ".join(rows[0]) == previous.header_row:
                header, n_header = previous.header_row, max(n_header, 1)
            elif _shape(rows[0]) == _shape(previous.text.split("\n")[-1].split(" | ")):
                header, n_header = previous.header_row, 0
        if header is None and n_header:
            self._split_joined_headers(page, grid, rows, n_header)
            columns = zip(*rows[:n_header])
            header = " | ".join(" ".join(dict.fromkeys(v for v in col if v)) for col in columns)
        lines, spans, at = [], [], 0
        table_box = self._box(page, item.prov[0].bbox)
        for cells, row in zip(grid[n_header:], rows[n_header:]):
            if not any(row):
                continue
            line = row[0] if len(set(row)) == 1 else " | ".join(row)
            boxes = [self._box(page, c.bbox) for c in cells if c.bbox]
            box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
                   max(b[3] for b in boxes)) if boxes else table_box
            spans.append(Span(at, at + len(line), page, box))
            lines.append(line)
            at += len(line) + 1
        if header and header is not (previous.header_row if previous else None):
            self.page_texts.setdefault(page, []).append(header)
        if lines:
            self._add(Block("table", "\n".join(lines), page, spans, [h for _, h in self._headings], header))
        elif header:
            self._add(Block("text", header, page, [Span(0, len(header), page, table_box)], [h for _, h in self._headings]))

    def _split_joined_headers(self, page: int, grid, rows: list[list[str]], n_header: int) -> None:
        """Dar sütunlarda yan yana iki başlık tek hücre okunabiliyor ("2025 gerçekleşen2026 bütçe").

        Hücre, alttaki veri sütunlarının sınırlarına göre PDF'ten yeniden okunur; parçalar
        birleşince aynı metni veriyorsa gerçekten birleşmiş demektir ve ayrılır.
        """
        if self.pdf is None or n_header == len(grid):
            return
        height = self.document.pages[page].size.height
        textpage = None
        header, first = grid[n_header - 1], n_header
        for cell in {id(c): c for c in header if c.col_span > 1 and c.bbox}.values():
            columns = range(cell.start_col_offset_idx, cell.end_col_offset_idx)
            body = [[row[c].bbox.to_top_left_origin(height) for row in grid[first:] if row[c].bbox and row[c].col_span == 1]
                    for c in columns]
            if not all(body):
                continue
            textpage = textpage or self.pdf[page - 1].get_textpage()
            box = cell.bbox.to_top_left_origin(height)
            edges = [box.l - 1]
            for left, right in zip(body, body[1:]):
                edges.append((max(b.r for b in left) + min(b.l for b in right)) / 2)
            edges.append(box.r + 1)
            counts = _letters_per_column(textpage, box, height, edges)
            parts = _cut_where_joined(" ".join(cell.text.split()), counts)
            for column, part in zip(columns, parts or []):
                rows[n_header - 1][column] = part


def _letters_per_column(textpage, box, height: float, edges: list[float]) -> list[int]:
    """Kutudaki harflerin sütunlara dağılımı. Sözcük, başladığı sütuna aittir."""
    counts, column, previous_right = [0] * (len(edges) - 1), 0, None
    for i in range(textpage.count_chars()):
        left, bottom, right, top = textpage.get_charbox(i)
        y = height - (bottom + top) / 2
        if not textpage.get_text_range(i, 1).strip():
            previous_right = None
        elif box.t - 1 <= y <= box.b + 1 and box.l - 1 <= (left + right) / 2 <= box.r + 1:
            if previous_right is None or left - previous_right > 3:
                column = max(c for c, edge in enumerate(edges[:-1]) if c == 0 or left >= edge)
            counts[column] += 1
            previous_right = right
    return counts


def _cut_where_joined(text: str, counts: list[int]) -> list[str] | None:
    """Metni harf sayılarına göre böler; sınırda boşluk varsa başlıklar birleşmemiştir, None döner."""
    if not all(counts) or sum(counts) != len(text.replace(" ", "")):
        return None
    parts, at = [], 0
    for n in counts:
        end = at
        while n:
            n -= text[end] != " "
            end += 1
        parts.append(text[at:end])
        at = end
        if at < len(text) and text[at] == " ":
            return None
    return parts


def is_invisible(image, box: Box) -> bool:
    """Kutunun içinde zeminden ayrılan bir iz yok mu? image: gri tonlu sayfa görüntüsü."""
    left, top, right, bottom = box[0] * image.width, box[1] * image.height, box[2] * image.width, box[3] * image.height
    area = image.crop((math.floor(left), math.floor(top), max(math.ceil(right), math.floor(left) + 1), max(math.ceil(bottom), math.floor(top) + 1)))
    darkest, lightest = area.getextrema()
    return lightest - darkest < MIN_CONTRAST


def ink_coverage(image, boxes: list[Box]) -> float:
    """Sayfadaki yazı izlerinin ne kadarı okunan kutuların içinde? OCR güveni yalnızca okuduğu kısmı ölçer."""
    import numpy as np
    from PIL import ImageFilter

    small = image.convert("L")
    small = small.resize((620, max(1, round(small.height * 620 / small.width)))).filter(ImageFilter.MedianFilter(3))
    gray = np.asarray(small, dtype=float)
    ink = np.asarray(small.filter(ImageFilter.BoxBlur(12)), dtype=float) - gray > 14
    h, w = ink.shape
    margin = np.zeros_like(ink)
    margin[int(h * .03):int(h * .97), int(w * .03):int(w * .97)] = True  # tarayıcı kenar gölgesi sayılmaz
    ink &= margin
    read = np.zeros_like(ink)
    for x0, y0, x1, y1 in boxes:
        read[max(0, int(y0 * h) - 4):int(y1 * h) + 5, max(0, int(x0 * w) - 4):int(x1 * w) + 5] = True
    total = ink.sum()
    return 1.0 if total < 50 else round(float((ink & read).sum() / total), 3)


def _shape(row: list[str]) -> tuple[bool, ...]:
    return tuple(bool(re.match(r"[%-]?\d", cell)) for cell in row)


def _word_end(text: str, at: int) -> int:
    space = text.find(" ", max(at - 1, 0))
    return len(text) if space < 0 else space + 1


def _webp(image) -> bytes:
    if image.width > 1600:
        image = image.resize((1600, round(image.height * 1600 / image.width)))
    out = io.BytesIO()
    image.convert("RGB").save(out, "WEBP", quality=80)
    return out.getvalue()
