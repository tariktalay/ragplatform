"""Yüklenen dosyanın kabulü. Tür, dosyanın adına değil içeriğine bakılarak belirlenir."""

import hashlib
import io
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID

import pypdfium2 as pdfium
from PIL import Image

from app.config import get_settings

_pdfium_lock = threading.Lock()  # PDFium aynı anda iki iş parçacığından çağrılamaz
_SIGNATURES = {b"%PDF-": "application/pdf", b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png"}


class Rejected(Exception):
    """Dosya kabul edilmedi; mesaj kullanıcıya gösterilir."""


@dataclass(frozen=True)
class Accepted:
    name: str
    mime: str
    sha256: str
    page_count: int
    data: bytes


def _clean_name(name: str) -> str:
    name = re.sub(r"[\x00-\x1f\x7f]", "", re.split(r"[\\/]", name)[-1]).strip()
    if len(name) > 200:
        suffix = Path(name).suffix[:10]
        name = name[:200 - len(suffix)] + suffix
    return name or "belge"


def _pdf_pages(data: bytes) -> int:
    with _pdfium_lock:
        try:
            doc = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as e:
            if "password" in str(e).lower():
                raise Rejected("Dosya parolalı. Parolasını kaldırıp yeniden yükleyin.") from None
            raise Rejected("Dosya açılamadı, bozuk olabilir.") from None
        try:
            return len(doc)
        finally:
            doc.close()


def accept(data: bytes, name: str) -> Accepted:
    limits = get_settings()
    if not data:
        raise Rejected("Dosya boş.")
    if len(data) > limits.max_file_mb * 1024 * 1024:
        raise Rejected(f"Dosya {limits.max_file_mb} MB sınırını aşıyor.")
    mime = next((m for sig, m in _SIGNATURES.items() if data.startswith(sig)), None)
    if mime is None:
        raise Rejected("Yalnızca PDF, JPG ve PNG yüklenebilir.")
    pages = 1
    if mime == "application/pdf":
        pages = _pdf_pages(data)
        if pages == 0:
            raise Rejected("Dosyada sayfa yok.")
        if pages > limits.max_pages:
            raise Rejected(f"Belge {pages} sayfa; sınır {limits.max_pages} sayfa.")
    else:
        try:
            with Image.open(io.BytesIO(data)) as image:  # yalnızca başlık okunur, görüntü açılmaz
                megapixels = image.width * image.height / 1e6
        except Exception:
            raise Rejected("Dosya açılamadı, bozuk olabilir.") from None
        if megapixels > limits.max_megapixels:
            raise Rejected(f"Görsel {megapixels:.0f} megapiksel; sınır {limits.max_megapixels} megapiksel.")
    return Accepted(_clean_name(name), mime, hashlib.sha256(data).hexdigest(), pages, data)


async def create_document(conn, user_id: UUID, file: Accepted, visibility: Literal["private", "shared"]) -> tuple[UUID, bool]:
    """Belgeyi kaydeder ve işleme sırasına koyar. Aynı kullanıcının aynı dosyası varsa onu döndürür."""
    row = await (await conn.execute(
        """INSERT INTO documents (owner_id, visibility, name, mime, sha256, size_bytes, page_count)
           VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (owner_id, sha256) DO NOTHING RETURNING id""",
        (user_id, visibility, file.name, file.mime, file.sha256, len(file.data), file.page_count))).fetchone()
    if row is None:
        row = await (await conn.execute(
            "SELECT id FROM documents WHERE owner_id = %s AND sha256 = %s", (user_id, file.sha256))).fetchone()
        # Bazı sayfaları okunamadıysa (görsel model o sırada çalışmıyor olabilir) belge bir kez daha işlenir.
        retried = await conn.execute(
            """INSERT INTO ingestion_jobs (document_id) SELECT %(id)s
               WHERE EXISTS (SELECT 1 FROM pages WHERE document_id = %(id)s AND low_quality)
                 AND NOT EXISTS (SELECT 1 FROM ingestion_jobs WHERE document_id = %(id)s AND status IN ('queued', 'running'))""", {"id": row[0]})
        if retried.rowcount:
            await conn.execute("SELECT pg_notify('ingestion', '')")
        return row[0], False
    await conn.execute("INSERT INTO ingestion_jobs (document_id) VALUES (%s)", (row[0],))
    await conn.execute("SELECT pg_notify('ingestion', '')")
    return row[0], True
