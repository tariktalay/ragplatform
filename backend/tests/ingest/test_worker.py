import asyncio
import os
import time
from pathlib import Path

import httpx
import openai
import psycopg
import pytest

from app.clients.embed import Embedder
from app.config import Settings
from app.ingest.accept import Accepted, create_document
from app.ingest.parser import Block, ParsedDocument, ParsedPage, Span
from app.ingest.paths import original_path
from app.ingest.reindex import reindex
from app.ingest.worker import ParseFailed, ParserProcess, ServiceUnavailable, Worker, waiting_embed

TEXT = "Ürünler, sipariş onayından itibaren 30 gün içinde teslim edilir."


def parsed(text=TEXT):
    block = Block("text", text, 1, [Span(0, len(text), 1, (0.1, 0.1, 0.9, 0.2))], ["Madde 6: Teslim"])
    return ParsedDocument([ParsedPage(1, text, "text", image=b"RIFFx")], [block])


class FileParser:
    """Dosyanın içindeki sözcüğe göre davranır; gerçek alt süreçte çalışır."""

    def parse(self, path: Path):
        command = path.read_text()
        if command == "çök":
            os._exit(9)
        if command == "takıl":
            time.sleep(60)
        if command == "uzun":
            time.sleep(1.5)
        if command == "hata":
            raise ValueError("bozuk dosya")
        return parsed(f"{TEXT} pid={os.getpid()}")


@pytest.fixture(scope="module")
def process():
    p = ParserProcess(FileParser, timeout=20)
    yield p
    p.close()


async def embed(texts):
    return [[1.0] + [0.0] * 1023 for _ in texts]


async def read_image(image):
    raise AssertionError("çağrılmamalı")


@pytest.fixture
def make_worker(worker_db, cfg, tmp_path):
    def make(process, embed=embed, **kw):
        return Worker(worker_db, Settings(files_dir=tmp_path), cfg, process, embed, read_image, lambda t: len(t.split()), **kw)
    return make


@pytest.fixture
async def upload(db, worker_db, make_user, tmp_path):
    async with worker_db.tx() as c:  # başka testlerin bıraktığı işler sıraya karışmasın
        await c.execute("UPDATE ingestion_jobs SET status = 'done' WHERE status IN ('queued', 'running')")

    async def go(content, name="Karayel_Tedarik_Sozlesmesi.pdf", pages=1):
        user = make_user()
        async with db.user_tx(user) as c:
            doc, _ = await create_document(c, user, Accepted(name, "application/pdf", content, pages, b""), "private")
        path = original_path(tmp_path, doc)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return user, doc
    return go


async def one(database, sql, *args):
    async with database.tx() as c:
        return await (await c.execute(sql, args)).fetchone()


async def test_document_becomes_searchable(make_worker, worker_db, upload, process, cfg, tmp_path):
    _, doc = await upload("iyi")
    assert await make_worker(process).run_once() is True
    assert await one(worker_db, "SELECT status, lang, page_count, index_profile, error FROM documents WHERE id=%s", doc) \
        == ("ready", "tr", 1, cfg.index_profile(), None)
    page, prefix, spans, model = await one(worker_db, "SELECT page, prefix, spans, embedding_model FROM chunks WHERE document_id=%s", doc)
    assert (page, prefix, model) == (1, "Karayel Tedarik Sozlesmesi > Madde 6: Teslim", "BAAI/bge-m3")
    assert spans[0]["page"] == 1 and spans[0]["box"] == [0.1, 0.1, 0.9, 0.2]
    assert (tmp_path / "pages" / str(doc) / "1.webp").read_bytes() == b"RIFFx"
    for query, column, language in (("süresi & teslimi", "tsv_stem", "turkish"), ("urunler & karayel", "tsv_plain", "simple")):
        hit = await one(worker_db, f"SELECT count(*) FROM chunks WHERE document_id=%s AND {column} @@ to_tsquery('{language}', %s)",
                        doc, query.replace("süresi & ", ""))
        assert hit == (1,), query
    assert await one(worker_db, "SELECT value FROM app_meta WHERE key='embedding'") == ("BAAI/bge-m3|1024",)
    assert await make_worker(process).run_once() is False


@pytest.mark.parametrize(("mime", "outcome"), [("image/jpeg", ("ready", 0)), ("application/pdf", ("processing", 0))])
async def test_photo_without_any_text_is_accepted_but_an_empty_pdf_is_not(make_worker, worker_db, upload, admin_url, tmp_path, mime, outcome):
    """Yazısız fotoğrafta aranacak bir şey yoktur ama resmin kendisi sorulabilir."""
    import psycopg

    class Empty:
        async def parse(self, path, pages):
            return ParsedDocument([ParsedPage(1, "", "ocr", coverage=1.0, image=b"RIFFx")], [])

    async def no_embedding(texts):
        assert texts, "boş istek"
        return []

    _, doc = await upload("foto")
    with psycopg.connect(admin_url, autocommit=True) as c:
        c.execute("UPDATE documents SET mime = %s WHERE id = %s", (mime, doc))
    await make_worker(Empty(), embed=no_embedding).run_once()
    assert await one(worker_db, "SELECT status, (SELECT count(*) FROM chunks WHERE document_id = d.id) FROM documents d WHERE id = %s", doc) == outcome
    assert (tmp_path / "pages" / str(doc) / "1.webp").exists() is (outcome[0] == "ready")


async def test_two_workers_never_take_the_same_job(make_worker, worker_db, upload, process):
    docs = {(await upload(f"iyi {i}"))[1] for i in range(6)}
    workers = [make_worker(process), make_worker(process)]
    claims = await asyncio.gather(*(w._claim() for w in workers * 3))
    assert {c.document_id for c in claims} == docs


async def test_crash_is_retried_once_then_reported_and_worker_survives(make_worker, worker_db, upload, process):
    _, bad = await upload("çök")
    worker = make_worker(process)
    await worker.run_once()
    assert (await one(worker_db, "SELECT status FROM documents WHERE id=%s", bad))[0] != "error"
    await worker.run_once()
    status, error = await one(worker_db, "SELECT status, error FROM documents WHERE id=%s", bad)
    assert status == "error" and "işlenemedi" in error
    _, good = await upload("iyi")
    await worker.run_once()
    assert (await one(worker_db, "SELECT status FROM documents WHERE id=%s", good))[0] == "ready"


async def test_parser_process_reports_errors_and_timeouts_and_is_reused(tmp_path, process):
    def file(content):
        path = tmp_path / content
        path.write_text(content)
        return path

    with pytest.raises(ParseFailed, match="ValueError"):
        await process.parse(file("hata"))
    first, second = await process.parse(file("iyi")), await process.parse(file("iyi"))
    assert first.pages[0].text == second.pages[0].text  # aynı süreç: modeller yeniden yüklenmez
    short = ParserProcess(FileParser, timeout=1.5)
    with pytest.raises(ParseFailed, match="süre"):
        await short.parse(file("takıl"))
    short.close()


async def test_long_documents_get_more_time(make_worker, worker_db, upload):
    """Taranmış 300 sayfa tek sayfayla aynı süreye sığmaz; süre sayfa sayısıyla uzar."""
    patient = ParserProcess(FileParser, timeout=0.2, seconds_per_page=5)
    worker = make_worker(patient)
    _, long = await upload("uzun", pages=4)
    await worker.run_once()
    assert (await one(worker_db, "SELECT status FROM documents WHERE id=%s", long))[0] == "ready"
    patient.close()
    hasty = ParserProcess(FileParser, timeout=0.2, seconds_per_page=0)
    _, long = await upload("uzun", pages=4)
    await make_worker(hasty).run_once()
    assert (await one(worker_db, "SELECT error FROM ingestion_jobs WHERE document_id=%s", long))[0] == "süre doldu"
    hasty.close()


async def test_abandoned_job_is_taken_again(make_worker, worker_db, upload, process):
    _, doc = await upload("iyi")
    worker = make_worker(process)
    job = await worker._claim()
    assert job.document_id == doc and await worker._claim() is None
    async with worker_db.tx() as c:
        await c.execute("UPDATE ingestion_jobs SET heartbeat_at = now() - interval '5 minutes' WHERE id=%s", (job.id,))
    assert (await worker._claim()).document_id == doc


async def test_heartbeat_survives_a_database_error(make_worker, worker_db, upload, process, monkeypatch):
    """Tek bir bağlantı hatası kalp atışını susturursa süren belge ikinci işleyiciye de verilirdi."""
    await upload("iyi")
    worker = make_worker(process)
    job = await worker._claim()
    monkeypatch.setattr("app.ingest.worker.HEARTBEAT_SECONDS", 0.02)
    real, failures = worker_db.tx, iter([True])

    def flaky():
        if next(failures, False):
            raise psycopg.OperationalError("bağlantı koptu")
        return real()

    async with worker_db.tx() as c:
        await c.execute("UPDATE ingestion_jobs SET heartbeat_at = now() - interval '5 minutes' WHERE id=%s", (job.id,))
    monkeypatch.setattr(worker_db, "tx", flaky)
    beat = asyncio.create_task(worker._heartbeat(job))
    await asyncio.sleep(0.5)
    assert not beat.done()
    beat.cancel()
    monkeypatch.undo()
    assert (await one(worker_db, "SELECT heartbeat_at > now() - interval '1 minute' FROM ingestion_jobs WHERE id=%s", job.id))[0]
    async with worker_db.tx() as c:
        await c.execute("UPDATE ingestion_jobs SET status = 'done' WHERE id=%s", (job.id,))


async def test_unavailable_service_does_not_use_up_attempts(make_worker, worker_db, upload, process):
    async def down(texts):
        raise ServiceUnavailable("embed")

    _, doc = await upload("iyi")
    worker = make_worker(process, embed=down, retry_wait=0)
    for _ in range(4):
        await worker.run_once()
    assert (await one(worker_db, "SELECT status FROM documents WHERE id=%s", doc))[0] == "processing"
    await make_worker(process).run_once()
    assert (await one(worker_db, "SELECT status FROM documents WHERE id=%s", doc))[0] == "ready"


async def test_reindex_keeps_old_version_searchable_until_new_one_is_ready(make_worker, worker_db, upload, process, cfg):
    _, doc = await upload("iyi")
    await make_worker(process).run_once()
    new_cfg = cfg.model_copy(update={"chunking": cfg.chunking.model_copy(update={"text_max_tokens": 200})})
    async with worker_db.tx() as c:
        # Başka testlerin sırada bıraktığı belgeler sayıma karışmasın.
        await c.execute("UPDATE documents SET status = 'error' WHERE status = 'queued'")
        assert await reindex(c, cfg, Settings()) == 0
        assert await reindex(c, new_cfg, Settings()) >= 1
        assert await reindex(c, new_cfg, Settings()) == 0  # sırada olan yeniden eklenmez
    assert await one(worker_db, "SELECT status, (SELECT count(*) FROM chunks WHERE document_id = d.id) FROM documents d WHERE id=%s", doc) == ("ready", 1)
    worker = make_worker(process)
    worker.cfg = new_cfg
    while await worker.run_once():
        assert (await one(worker_db, "SELECT status FROM documents WHERE id=%s", doc))[0] == "ready"
    assert await one(worker_db, "SELECT index_profile, status FROM documents WHERE id=%s", doc) == (new_cfg.index_profile(), "ready")


async def test_document_deleted_while_processing_leaves_nothing_behind(make_worker, db, worker_db, upload, process, tmp_path):
    user, doc = await upload("iyi")

    async def embed_after_delete(texts):
        async with db.user_tx(user) as c:
            await c.execute("DELETE FROM documents WHERE id=%s", (doc,))
        return await embed(texts)

    await make_worker(process, embed=embed_after_delete).run_once()
    assert await one(worker_db, "SELECT count(*) FROM chunks WHERE document_id=%s", doc) == (0,)
    assert not (tmp_path / "pages" / str(doc)).exists()


@pytest.mark.parametrize("status, error", [(401, ServiceUnavailable), (404, ServiceUnavailable), (503, ServiceUnavailable), (400, openai.BadRequestError)])
async def test_a_wrong_address_or_key_is_not_blamed_on_the_document(status, error):
    """Ayar düzelene kadar belge sırada bekler; "dosyanı denetle" denip hataya düşmez."""
    reply = httpx.MockTransport(lambda r: httpx.Response(status, json={"error": "x"}, headers={"x-should-retry": "false"}))
    async with httpx.AsyncClient(transport=reply) as http:
        with pytest.raises(error):
            await waiting_embed(Embedder(Settings(), http))(["metin"])
