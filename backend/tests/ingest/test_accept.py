import io
import zipfile

import pypdfium2 as pdfium
import pytest
from PIL import Image

from app.ingest.accept import Accepted, Rejected, accept, create_document
from tests.conftest import ROOT

DOCS = ROOT / "evaluation/documents"


def pdf(pages: int) -> bytes:
    doc = pdfium.PdfDocument.new()
    for _ in range(pages):
        doc.new_page(200, 200)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def png(width: int, height: int) -> bytes:
    out = io.BytesIO()
    Image.new("1", (width, height)).save(out, "PNG")
    return out.getvalue()


def zip_file() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("a.txt", "a")
    return out.getvalue()


@pytest.mark.parametrize("name, mime, pages", [
    ("Karayel_Tedarik_Sozlesmesi.pdf", "application/pdf", 3), ("Depo_Talimati_Foto.jpg", "image/jpeg", 1),
    ("Servis_Formu.png", "image/png", 1),
])
def test_supported_files_are_accepted(name, mime, pages):
    got = accept((DOCS / name).read_bytes(), name)
    assert isinstance(got, Accepted) and (got.mime, got.page_count, got.name) == (mime, pages, name)


@pytest.mark.parametrize("data, reason", [
    (zip_file, "Yalnızca PDF, JPG ve PNG"), (lambda: pdf(301), "301 sayfa"), (lambda: png(8200, 5000), "41 megapiksel"),
    (lambda: b"%PDF-1.7\n" + b"0" * (51 * 1024 * 1024), "50 MB"), (lambda: b"%PDF-1.7 bozuk", "açılamadı"), (lambda: b"", "boş"),
], ids=["zip", "sayfa", "megapiksel", "boyut", "bozuk", "bos"])
def test_each_rejection_has_its_own_reason(data, reason):
    with pytest.raises(Rejected, match=reason):
        accept(data(), "belge.pdf")


def test_password_protected_pdf_is_rejected():
    # reportlab yalnızca test belgelerini üretmek için kurulu
    from reportlab.lib.pdfencrypt import StandardEncryption
    from reportlab.pdfgen.canvas import Canvas
    out = io.BytesIO()
    c = Canvas(out, encrypt=StandardEncryption("parola"))
    c.drawString(50, 50, "gizli")
    c.save()
    with pytest.raises(Rejected, match="parolalı"):
        accept(out.getvalue(), "a.pdf")


def test_name_cannot_carry_a_path_or_control_characters():
    data = (DOCS / "Servis_Formu.png").read_bytes()
    assert accept(data, "../../etc/pass\nwd\x00.png").name == "passwd.png"
    assert accept(data, "  ").name == "belge"
    assert len(accept(data, "a" * 500 + ".png").name) <= 200


async def test_same_file_of_same_user_opens_one_job(db, two_users):
    a, b = two_users
    file = accept(pdf(1), "a.pdf")
    async with db.user_tx(a) as c:
        first, created = await create_document(c, a, file, "private")
        again, created_again = await create_document(c, a, file, "private")
        jobs = (await (await c.execute("SELECT count(*) FROM ingestion_jobs WHERE document_id = %s", (first,))).fetchone())[0]
    assert (created, created_again, again, jobs) == (True, False, first, 1)
    async with db.user_tx(b) as c:
        other, created = await create_document(c, b, file, "private")
    assert created and other != first
