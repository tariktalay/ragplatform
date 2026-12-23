"""Kurgusal test belgelerini üretir.

    uv run --project backend python -m evaluation.make_documents
"""

import io
import json
import random
import time
from pathlib import Path

import matplotlib
import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageEnhance, ImageFilter
from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from evaluation import document_texts as T
from evaluation import english_texts as E
from evaluation.report_texts import rapor_sayfalari

OUT = Path(__file__).parent / "documents"
TRUTH = Path(__file__).parent / "ground_truth.json"

rl_config.invariant = 1  # aynı girdi, aynı dosya
_AN = time.struct_time((2026, 12, 21, 23, 7, 59, 0, 355, 0))
TARAMA = {"format": "PDF", "resolution": 150, "quality": 70, "creationDate": _AN, "modDate": _AN}  # Pillow yoksa üretim saatini yazar
FONTS = Path(matplotlib.get_data_path()) / "fonts/ttf"
pdfmetrics.registerFont(TTFont("Metin", FONTS / "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("Kalin", FONTS / "DejaVuSans-Bold.ttf"))

GOVDE = ParagraphStyle("govde", fontName="Metin", fontSize=10.5, leading=16, spaceAfter=7, alignment=TA_LEFT)
BASLIK = {
    0: ParagraphStyle("b0", fontName="Kalin", fontSize=17, leading=23, spaceAfter=14),
    1: ParagraphStyle("b1", fontName="Kalin", fontSize=13, leading=18, spaceBefore=12, spaceAfter=6, keepWithNext=1),
    2: ParagraphStyle("b2", fontName="Kalin", fontSize=11, leading=16, spaceBefore=8, spaceAfter=4, keepWithNext=1),
}
GIZLI = ParagraphStyle("gizli", parent=GOVDE, fontSize=2, leading=3, textColor=colors.white)
CIZGI = TableStyle([
    ("FONT", (0, 0), (-1, 0), "Kalin", 9.5), ("FONT", (0, 1), (-1, -1), "Metin", 9.5),
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6eaef")),
    ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#7b8794")),
    ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
])


def govde(bloklar) -> list:
    akis = []
    for duzey, baslik, icerik in bloklar:
        akis.append(Paragraph(baslik, BASLIK[duzey]))
        for p in icerik:
            if isinstance(p, tuple) and p[0] == "table":
                akis += [Table(p[1], style=CIZGI, hAlign="LEFT"), Spacer(1, 10)]
            elif isinstance(p, tuple):
                akis.append(Paragraph(p[1], GIZLI))
            else:
                akis.append(Paragraph(p, GOVDE))
    return akis


def yaz(hedef, baslik: str | None, akis: list, ust: str | None = None, sayfa: str = "Sayfa") -> None:
    def cerceve(c, doc):
        if not ust:
            return
        c.setFont("Metin", 8)
        c.setFillColor(colors.HexColor("#5b6673"))
        c.drawString(2.2 * cm, A4[1] - 1.3 * cm, ust)
        c.drawRightString(A4[0] - 2.2 * cm, 1.1 * cm, f"{sayfa} {doc.page}")

    doc = SimpleDocTemplate(str(hedef) if isinstance(hedef, Path) else hedef, pagesize=A4,
                            leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2.2 * cm, bottomMargin=2.1 * cm,
                            title=baslik or "", author="Kurgusal test belgesi")
    bas = [Paragraph(baslik, BASLIK[0])] if baslik else []
    doc.build(bas + akis, onFirstPage=cerceve, onLaterPages=cerceve)


def butce_satirlari() -> list[list[str]]:
    rng = random.Random(7)

    def bin_ayrac(n: int) -> str:
        return f"{n:,}".replace(",", ".")

    satirlar, no = [], 100
    for bolum, kalemler in T.BUTCE_BOLUMLER:
        for k in kalemler:
            no += 1
            eski, yeni = T.BUTCE_ELLE.get(k) or (e := rng.randrange(400, 9000, 10), round(e * rng.uniform(0.92, 1.35), -1))
            yeni = int(yeni)
            fark = (yeni - eski) / eski * 100
            degisim = ("-" if fark < 0 else "") + f"%{abs(fark):.1f}".replace(".", ",")
            satirlar.append([str(no), bolum, k, bin_ayrac(eski), bin_ayrac(yeni), degisim])
    return satirlar


def sayfa_metinleri(pdf) -> list[str]:
    return [p.get_textpage().get_text_bounded().replace("\r\n", "\n") for p in pdfium.PdfDocument(pdf)]


def goruntu(pdf: bytes, sayfa: int, dpi: int) -> Image.Image:
    return pdfium.PdfDocument(pdf)[sayfa].render(scale=dpi / 72).to_pil().convert("RGB")


def gurultu(img: Image.Image, siddet: float, seed: int) -> Image.Image:
    a = np.asarray(img).astype(np.float32)
    a += np.random.default_rng(seed).normal(0, siddet, a.shape[:2])[..., None]
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


def tarama(img: Image.Image) -> Image.Image:
    """Eğik yerleştirilmiş, soluk ve gürültülü bir tarama."""
    img = img.convert("L").rotate(2.3, expand=False, fillcolor=250, resample=Image.BICUBIC)
    img = ImageEnhance.Contrast(img).enhance(0.72).filter(ImageFilter.GaussianBlur(0.8))
    return gurultu(img.convert("RGB"), 15, 1).convert("L")


def fotograf(img: Image.Image) -> Image.Image:
    """Masada, hafif açıyla ve gölgeyle çekilmiş telefon fotoğrafı."""
    w, h = img.size
    zemin = Image.new("RGB", (int(w * 1.16), int(h * 1.12)), (112, 92, 74))
    W, H = zemin.size
    kose = [(0.09 * W, 0.05 * H), (0.95 * W, 0.075 * H), (0.985 * W, 0.955 * H), (0.03 * W, 0.93 * H)]
    A, b = [], []
    for (x, y), (u, v) in zip(kose, [(0, 0), (w, 0), (w, h), (0, h)]):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    k = tuple(np.linalg.solve(np.array(A), np.array(b)))
    egik = img.transform((W, H), Image.PERSPECTIVE, k, Image.BICUBIC)
    maske = Image.new("L", (w, h), 255).transform((W, H), Image.PERSPECTIVE, k, Image.BICUBIC)
    zemin.paste(egik, (0, 0), maske)
    isik = np.linspace(1.04, 0.62, W)[None, :, None] * np.linspace(1.0, 0.86, H)[:, None, None]
    a = (np.asarray(zemin).astype(np.float32) * isik).clip(0, 255).astype(np.uint8)
    return gurultu(Image.fromarray(a).filter(ImageFilter.GaussianBlur(0.9)), 7, 2)


def bozuk_metin_katmani(temiz: bytes, hedef: Path) -> None:
    """Sayfa doğru görünür ama altındaki seçilebilir metnin harfleri bozuktur."""
    cevir = str.maketrans({"ı": "ý", "İ": "Ý", "ş": "þ", "Ş": "Þ", "ğ": "ð", "Ğ": "Ð"})
    c = canvas.Canvas(str(hedef), pagesize=A4, invariant=1)
    for i, metin in enumerate(sayfa_metinleri(temiz)):
        buf = io.BytesIO()
        goruntu(temiz, i, 170).convert("L").save(buf, "JPEG", quality=80)
        t = c.beginText(2 * cm, A4[1] - 2.5 * cm)
        t.setFont("Metin", 10)
        t.setTextRenderMode(3)
        for satir in metin.translate(cevir).splitlines():
            t.textLine(satir)
        c.drawText(t)
        buf.seek(0)
        c.drawImage(ImageReader(buf), 0, 0, *A4)
        c.showPage()
    c.save()


def ingilizce(gercek: dict[str, list[str]], dijital, temiz_pdf) -> None:
    """İngilizce ölçümün belgeleri: iki dijital metin, iki sayfalık tablo, eğik tarama ve telefon fotoğrafı."""
    dijital("HP350_Pump_Manual.pdf", "HP-350 Hydraulic Transfer Pump: Operating Manual", E.HP350, "HP-350 Operating Manual", "Page")
    dijital("Merlin_Supply_Agreement.pdf", "Supply Agreement", E.MERLIN, "Agreement No: SA-2026-031", "Page")

    ad = "Spare_Parts_List_2026.pdf"  # ikinci sayfada sütun başlığı yinelenmez
    yaz(OUT / ad, "Spare Parts List 2026", [
        Paragraph(E.PARTS_NOTE, GOVDE), Table(E.parts(), style=CIZGI, colWidths=[2.4 * cm, 4.6 * cm, 2.4 * cm, 3.8 * cm, 2.8 * cm], hAlign="LEFT"),
        Spacer(1, 10), Paragraph(E.PARTS_END, GOVDE)], "After-Sales Service", "Page")
    gercek[ad] = sayfa_metinleri(OUT / ad)

    ad, temiz = "Inspection_Report_Scanned.pdf", temiz_pdf(None, E.INSPECTION)
    gercek[ad] = sayfa_metinleri(temiz)
    tarama(goruntu(temiz, 0, 150)).save(OUT / ad, **TARAMA)

    ad, temiz = "Crane_Safety_Photo.jpg", temiz_pdf(None, E.CRANE)
    gercek[ad] = sayfa_metinleri(temiz)
    fotograf(goruntu(temiz, 0, 150).crop((0, 0, 1240, 1000))).save(OUT / ad, quality=78)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    gercek: dict[str, list[str]] = {}

    def dijital(ad, baslik, bloklar, ust, sayfa="Sayfa"):
        yaz(OUT / ad, baslik, govde(bloklar), ust, sayfa)
        gercek[ad] = sayfa_metinleri(OUT / ad)

    def temiz_pdf(baslik, bloklar) -> bytes:
        buf = io.BytesIO()
        yaz(buf, baslik, govde(bloklar))
        return buf.getvalue()

    dijital("Karayel_Tedarik_Sozlesmesi.pdf", "Tedarik Sözleşmesi", T.KARAYEL, "Sözleşme No: 2026-014")
    dijital("Poyraz_Tedarik_Sozlesmesi.pdf", "Tedarik Sözleşmesi", T.POYRAZ, "Sözleşme No: 2026-007")
    for yil in (2025, 2026):
        dijital(f"Izin_Yonetmeligi_{yil}.pdf", f"İzin Yönetmeliği {yil}", T.izin(yil), "İnsan Kaynakları Müdürlüğü")
    dijital("Yuzey_Islem_Sartnamesi.pdf", "Alüminyum Parçalar İçin Yüzey İşlem Şartnamesi", T.SARTNAME, "YİŞ-0042 Rev C")
    dijital("HP200_Pump_Manual.pdf", "HP-200 Hydraulic Transfer Pump: Operating Manual", T.POMPA, "HP-200 Operating Manual")
    dijital("Tedarikci_Degerlendirme_Ruzgar.pdf", None, T.TEDARIKCI_NOTU, "Satın Alma Müdürlüğü")

    # Tablo sayfaya bölünür ve sütun başlıkları ikinci sayfada tekrarlanmaz.
    ad = "Butce_2026.pdf"
    satirlar = [["Kod", "Bölüm", "Gider kalemi", "2025 gerçekleşen", "2026 bütçe", "Değişim"]] + butce_satirlari()
    yaz(OUT / ad, "2026 Yılı Gider Bütçesi", [
        Paragraph("Tablodaki tutarlar bin TL cinsindendir ve katma değer vergisi içermez. Bütçe, yönetim kurulunun 18 Aralık 2025 tarihli toplantısında onaylanmıştır.", GOVDE),
        Table(satirlar, style=CIZGI, colWidths=[1.2 * cm, 3.4 * cm, 5.9 * cm, 3.4 * cm, 2.4 * cm, 1.9 * cm], hAlign="CENTER"),
        Spacer(1, 10),
        Paragraph("Bütçeyi %10'dan fazla aşan harcamalar için genel müdürün yazılı onayı gerekir.", GOVDE),
    ], "Mali İşler Müdürlüğü")
    gercek[ad] = sayfa_metinleri(OUT / ad)

    ad = "Faaliyet_Raporu_2025.pdf"
    akis = []
    for bolum, alt, paragraflar in rapor_sayfalari():
        akis += ([PageBreak()] if akis else []) + ([Paragraph(bolum, BASLIK[1])] if bolum else [])
        akis += [Paragraph(alt, BASLIK[2])] + [Paragraph(p, GOVDE) for p in paragraflar]
    yaz(OUT / ad, None, akis, "Örnek Uçak Parçaları A.Ş. Faaliyet Raporu 2025")
    gercek[ad] = sayfa_metinleri(OUT / ad)

    # Zor kopyalar: doğru metin, bozulmadan önceki temiz sürümden alınır.
    temiz = temiz_pdf(None, T.TUTANAK)
    gercek["Muayene_Tutanagi_Taranmis.pdf"] = sayfa_metinleri(temiz)
    tarama(goruntu(temiz, 0, 150)).save(OUT / "Muayene_Tutanagi_Taranmis.pdf", **TARAMA)

    temiz = temiz_pdf(None, T.DEPO)
    gercek["Depo_Talimati_Foto.jpg"] = sayfa_metinleri(temiz)
    fotograf(goruntu(temiz, 0, 150).crop((0, 0, 1240, 1000))).save(OUT / "Depo_Talimati_Foto.jpg", quality=78)

    temiz = temiz_pdf(None, T.PROSEDUR)
    gercek["Uygunsuz_Urun_Proseduru.pdf"] = sayfa_metinleri(temiz)
    bozuk_metin_katmani(temiz, OUT / "Uygunsuz_Urun_Proseduru.pdf")

    temiz = temiz_pdf(None, T.SERVIS)
    gercek["Servis_Formu.png"] = sayfa_metinleri(temiz)
    goruntu(temiz, 0, 130).crop((0, 0, 1075, 760)).convert("L").save(OUT / "Servis_Formu.png", optimize=True)

    ingilizce(gercek, dijital, temiz_pdf)
    TRUTH.write_text(json.dumps(gercek, ensure_ascii=False, indent=1), encoding="utf-8")
    for ad, sayfalar in gercek.items():
        print(f"{ad:40} {len(sayfalar):3} sayfa  {(OUT / ad).stat().st_size // 1024:5} KB")


if __name__ == "__main__":
    main()
