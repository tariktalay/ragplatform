import asyncio
import shutil
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.datastructures import UploadFile

from app.api.deps import AppSettings, CurrentUser, Db, audit, not_found
from app.ingest.accept import Rejected, accept, create_document
from app.ingest.paths import original_path, page_image_path

router = APIRouter()

LIST_LIMIT = 500  # arayüz de bilir: web/src/text.ts


class Document(BaseModel):
    id: UUID
    name: str
    mime: str
    status: Literal["queued", "processing", "ready", "error"]
    error: str | None
    page_count: int | None
    vision_pages: int  # görsel modelle okunan sayfa sayısı
    unread_pages: int  # ne OCR'ın ne görsel modelin güvenle okuyabildiği sayfa sayısı
    shared: bool
    mine: bool
    added_by: str
    added_at: datetime


COLUMNS = """d.id, d.name, d.mime, d.status, d.error, d.page_count, d.visibility = 'shared' AS shared, d.owner_id = current_user_id() AS mine,
             u.display_name AS added_by, d.created_at AS added_at,
             (SELECT count(*) FROM pages p WHERE p.document_id = d.id AND p.method = 'vision') AS vision_pages,
             (SELECT count(*) FROM pages p WHERE p.document_id = d.id AND p.low_quality) AS unread_pages"""


async def list_documents(c, where: str = "true", params: dict | None = None, limit: int = 500) -> list[Document]:
    """En yeniden eskiye. Sınır aşılırsa önce kullanıcının kendi belgeleri kalır: ortak belgeler çoğalınca onlar kaybolmasın."""
    cursor = await c.execute(
        f"""SELECT * FROM (SELECT {COLUMNS} FROM documents d JOIN users u ON u.id = d.owner_id WHERE {where}
                           ORDER BY d.owner_id = current_user_id() DESC, d.created_at DESC LIMIT {limit}) x ORDER BY added_at DESC""", params or {})
    names = [d.name for d in cursor.description]
    return [Document(**dict(zip(names, row, strict=True))) for row in await cursor.fetchall()]


@router.get("/documents")
async def documents(user: CurrentUser, db: Db) -> list[Document]:
    async with db.user_tx(user.id) as c:
        return await list_documents(c, limit=LIST_LIMIT)


@router.post("/documents", status_code=201)
async def upload(request: Request, response: Response, user: CurrentUser, db: Db, settings: AppSettings,
                 shared: Annotated[bool, Query()] = False) -> Document:
    # Gövde elle okunur: oturumu olmayanın dosyası hiç alınmaz.
    async with request.form(max_files=1, max_fields=1) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(422, "Dosya seçilmedi.")
        data, name = await file.read(settings.max_file_mb * 1024 * 1024 + 1), file.filename or ""
    try:
        accepted = await asyncio.to_thread(accept, data, name)
    except Rejected as e:
        raise HTTPException(422, str(e)) from None
    async with db.user_tx(user.id) as c:
        # Daha önce okunamamış aynı dosya yeniden yüklenirse baştan işlenir.
        failed = await (await c.execute("DELETE FROM documents WHERE owner_id = %s AND sha256 = %s AND status = 'error' RETURNING id",
                                        (user.id, accepted.sha256))).fetchone()
        id_, created = await create_document(c, user.id, accepted, "shared" if shared else "private")
        if created:
            path = original_path(settings.files_dir, id_)
            await asyncio.to_thread(_write, path, accepted.data)
            await audit(c, user.id, "document_added", id_, shared=shared)
        [document] = await list_documents(c, "d.id = %(id)s", {"id": id_})
    if failed:
        await asyncio.to_thread(_remove_files, settings, failed[0])
    if not created:
        response.status_code = 200
    return document


def _write(path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _remove_files(settings, document_id: UUID) -> None:
    original_path(settings.files_dir, document_id).unlink(missing_ok=True)
    shutil.rmtree(page_image_path(settings.files_dir, document_id, 1).parent, ignore_errors=True)


async def _require_owner(c, document_id: UUID, user_id: UUID) -> None:
    row = await (await c.execute("SELECT owner_id FROM documents WHERE id = %s", (document_id,))).fetchone()
    if row is None:
        raise not_found()
    if row[0] != user_id:
        raise HTTPException(403, "Ortak belgeyi yalnızca ekleyen kaldırabilir.")


@router.delete("/documents/{document_id}", status_code=204)
async def delete(document_id: UUID, user: CurrentUser, db: Db, settings: AppSettings) -> None:
    async with db.user_tx(user.id) as c:
        await _require_owner(c, document_id, user.id)
        await c.execute("DELETE FROM documents WHERE id = %s", (document_id,))
        await audit(c, user.id, "document_deleted", document_id)
        await c.execute("SELECT pg_notify('runs', '')")  # bu belgeyi bekleyen soru varsa artık beklemesin
    await asyncio.to_thread(_remove_files, settings, document_id)


@router.post("/documents/{document_id}/share", status_code=204)
async def share(document_id: UUID, user: CurrentUser, db: Db) -> None:
    async with db.user_tx(user.id) as c:
        await _require_owner(c, document_id, user.id)
        await c.execute("UPDATE documents SET visibility = 'shared' WHERE id = %s", (document_id,))
        await audit(c, user.id, "document_shared", document_id)


@router.get("/documents/{document_id}/pages/{number}/image", response_class=FileResponse)
async def page_image(document_id: UUID, number: int, user: CurrentUser, db: Db, settings: AppSettings) -> FileResponse:
    async with db.user_tx(user.id) as c:
        if not await (await c.execute("SELECT 1 FROM documents WHERE id = %s", (document_id,))).fetchone():
            raise not_found()
    path = page_image_path(settings.files_dir, document_id, number)
    if not path.is_file():
        raise not_found()
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "private, no-store"})
