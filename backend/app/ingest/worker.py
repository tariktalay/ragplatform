"""Belge işleme servisi: sıradan iş alır, ayrıştırır, parçalar, vektörlerini üretir ve kaydeder."""

import asyncio
import base64
import logging
import multiprocessing
import shutil
import signal
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path
from uuid import UUID

import openai
import psycopg
from psycopg.types.json import Jsonb

from app.clients.embed import Embedder, check_embedding_model, embedding_signature
from app.config import Settings
from app.db import Database
from app.ingest.chunker import Chunk, chunk
from app.ingest.parser import LocalParser, ParsedDocument, Parser
from app.ingest.paths import original_path, page_image_path
from app.ingest.vision import apply_vision
from app.rag_config import RagConfig
from app.text.turkish import detect_lang, fold, lower_tr

log = logging.getLogger("worker")

MAX_ATTEMPTS = 2
HEARTBEAT_SECONDS = 10
ABANDONED_AFTER = "60 seconds"


class ParseFailed(Exception):
    pass


class ServiceUnavailable(Exception):
    """Arama modeli yanıt vermiyor ya da adresi, anahtarı yanlış. Belgenin suçu değildir, deneme hakkından düşülmez."""


_NOT_THE_DOCUMENT = (openai.APIConnectionError, openai.InternalServerError, openai.RateLimitError,
                     openai.AuthenticationError, openai.PermissionDeniedError, openai.NotFoundError)


def waiting_embed(embedder: Embedder) -> Callable[[list[str]], Awaitable[list[list[float]]]]:
    async def embed(texts: list[str]) -> list[list[float]]:
        try:
            return await embedder.embed(texts)
        except _NOT_THE_DOCUMENT as e:
            raise ServiceUnavailable(f"embed ({type(e).__name__})") from e

    return embed


def _parse_loop(factory: Callable[[], Parser], pipe) -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    with suppress(OSError), open("/proc/self/oom_score_adj", "w") as f:
        f.write("1000")  # bellek biterse worker değil bu süreç sonlandırılsın
    parser = factory()
    while (path := pipe.recv()) is not None:
        try:
            pipe.send(parser.parse(path))
        except Exception as e:
            pipe.send(ParseFailed(f"{type(e).__name__}: {e}"[:300]))


class ParserProcess:
    """Ayrıştırmayı ayrı süreçte yapar. Çöken ya da takılan belge yalnızca o süreci düşürür.

    Süreç belgeler arasında açık kalır, çünkü modellerin yüklenmesi 5-10 saniye sürer;
    20 belgede bir yenilenir.
    """

    def __init__(self, factory: Callable[[], Parser], timeout: float = 600, seconds_per_page: float = 30, max_documents: int = 20):
        self._factory, self._timeout, self._per_page, self._max = factory, timeout, seconds_per_page, max_documents
        self._process = self._pipe = None
        self._count = 0
        self._lock = asyncio.Lock()

    def _start(self) -> None:
        context = multiprocessing.get_context("spawn")
        self._pipe, child = context.Pipe()
        self._process = context.Process(target=_parse_loop, args=(self._factory, child), daemon=True)
        self._process.start()
        child.close()
        self._count = 0

    def close(self) -> None:
        if self._process:
            self._process.kill()
            self._process.join()
            self._pipe.close()
            self._process = None

    def _run(self, path: Path, pages: int) -> ParsedDocument:
        if self._process is None or not self._process.is_alive() or self._count >= self._max:
            self.close()
            self._start()
        self._count += 1
        try:
            self._pipe.send(path)
            if not self._pipe.poll(max(self._timeout, pages * self._per_page)):  # taranmış sayfanın OCR'ı 10-13 saniye sürüyor
                self.close()
                raise ParseFailed("süre doldu")
            result = self._pipe.recv()
        except (EOFError, OSError):
            self.close()
            raise ParseFailed("ayrıştırma süreci çöktü") from None
        if isinstance(result, ParseFailed):
            raise result
        return result

    async def parse(self, path: Path, pages: int = 1) -> ParsedDocument:
        async with self._lock:
            return await asyncio.to_thread(self._run, path, pages)


@dataclass(frozen=True)
class Job:
    id: UUID
    document_id: UUID
    attempts: int


class Worker:
    def __init__(self, db: Database, settings: Settings, cfg: RagConfig, process: ParserProcess,
                 embed: Callable[[list[str]], Awaitable[list[list[float]]]], read_image: Callable[[bytes], Awaitable[str]],
                 count_tokens: Callable[[str], int], retry_wait: float = 10):
        self.db, self.settings, self.cfg, self.process = db, settings, cfg, process
        self.embed, self.read_image, self.count_tokens, self.retry_wait = embed, read_image, count_tokens, retry_wait

    async def _claim(self) -> Job | None:
        async with self.db.tx() as c:
            row = await (await c.execute(
                f"""UPDATE ingestion_jobs SET status = 'running', attempts = attempts + 1, heartbeat_at = now()
                    WHERE id = (SELECT id FROM ingestion_jobs
                                WHERE status = 'queued'
                                   OR (status = 'running' AND heartbeat_at < now() - interval '{ABANDONED_AFTER}')
                                ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED)
                    RETURNING id, document_id, attempts""")).fetchone()
            if row is None:
                return None
            # Yeniden işlenen belge hazır kalır, eski parçalarıyla aranmaya devam eder.
            await c.execute("UPDATE documents SET status = 'processing' WHERE id = %s AND status <> 'ready'", (row[1],))
            await self._announce(c, row[1])
        return Job(*row)

    async def run_once(self) -> bool:
        job = await self._claim()
        if job is None:
            return False
        heartbeat = asyncio.create_task(self._heartbeat(job))
        started = time.monotonic()
        try:
            if job.attempts > MAX_ATTEMPTS:
                raise ParseFailed("işlem iki kez yarıda kaldı")
            await self._process(job)
            log.info("document=%s ready seconds=%.1f", job.document_id, time.monotonic() - started)
        except ServiceUnavailable as e:
            log.warning("document=%s waiting for %s", job.document_id, e)
            async with self.db.tx() as c:
                await c.execute("UPDATE ingestion_jobs SET status = 'queued', attempts = attempts - 1 WHERE id = %s", (job.id,))
            await asyncio.sleep(self.retry_wait)
        except Exception as e:
            log.warning("document=%s attempt=%s failed: %s", job.document_id, job.attempts, type(e).__name__)
            await self._fail(job, str(e))
        finally:
            heartbeat.cancel()
        return True

    async def _heartbeat(self, job: Job) -> None:
        while True:
            await asyncio.sleep(HEARTBEAT_SECONDS)
            try:
                async with self.db.tx() as c:
                    await c.execute("UPDATE ingestion_jobs SET heartbeat_at = now() WHERE id = %s", (job.id,))
            except psycopg.Error as e:  # bir sonraki atış yazılırsa iş başka işleyiciye geçmez
                log.warning("document=%s heartbeat failed: %s", job.document_id, type(e).__name__)

    async def _fail(self, job: Job, reason: str) -> None:
        final = job.attempts >= MAX_ATTEMPTS
        async with self.db.tx() as c:
            await c.execute("UPDATE ingestion_jobs SET status = %s, error = %s WHERE id = %s",
                            ("error" if final else "queued", reason[:500], job.id))
            if final:
                await c.execute("UPDATE documents SET status = 'error', error = %s WHERE id = %s AND status <> 'ready'",
                                ("Belge işlenemedi. Dosyanın açıldığını denetleyip yeniden yükleyin.", job.document_id))
                await self._announce(c, job.document_id)

    async def _process(self, job: Job) -> None:
        async with self.db.tx() as c:
            row = await (await c.execute("SELECT name, page_count, mime FROM documents WHERE id = %s", (job.document_id,))).fetchone()
        if row is None:
            return
        doc = await self.process.parse(original_path(self.settings.files_dir, job.document_id), row[1] or 1)
        await apply_vision(doc, self.read_image, self.cfg.parsing)
        chunks = chunk(doc, self.cfg.chunking, row[0], self.count_tokens)
        if not chunks and not row[2].startswith("image/"):  # yazısız fotoğraf aranamaz ama resmin kendisi sorulabilir
            raise ParseFailed("belgede okunabilir metin yok")
        vectors = await self.embed([f"{c.prefix}\n{c.text}".strip() for c in chunks]) if chunks else []
        await asyncio.to_thread(self._write_images, job.document_id, doc)
        if not await self._save(job, doc, chunks, vectors):
            await asyncio.to_thread(shutil.rmtree, page_image_path(self.settings.files_dir, job.document_id, 1).parent, True)

    def _write_images(self, document_id: UUID, doc: ParsedDocument) -> None:
        for page in doc.pages:
            path = page_image_path(self.settings.files_dir, document_id, page.number)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(page.image)

    async def _save(self, job: Job, doc: ParsedDocument, chunks: list[Chunk], vectors: list[list[float]]) -> bool:
        """Belge bu arada silindiyse False döner."""
        document_id = job.document_id
        lang = detect_lang(" ".join(p.text for p in doc.pages))
        stem = "english" if lang == "en" else "turkish"
        async with self.db.tx() as c:
            # Silinen belgenin iş kaydı da onunla silinmiştir.
            if not await (await c.execute("SELECT 1 FROM documents WHERE id = %s FOR UPDATE", (document_id,))).fetchone():
                return False
            await c.execute("DELETE FROM chunks WHERE document_id = %s", (document_id,))
            await c.execute("DELETE FROM pages WHERE document_id = %s", (document_id,))
            async with c.cursor() as cur:
                await cur.executemany(
                    "INSERT INTO pages (document_id, number, text, method, confidence, low_quality) VALUES (%s,%s,%s,%s,%s,%s)",
                    [(document_id, p.number, _clean(p.text), p.method, p.confidence, p.low_quality) for p in doc.pages])
                await cur.executemany(
                    f"""INSERT INTO chunks (document_id, position, kind, page, heading_path, prefix, text, token_count, spans,
                                            embedding, embedding_model, tsv_stem, tsv_plain)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector,%s,
                                setweight(to_tsvector('{stem}', %s), 'A') || to_tsvector('{stem}', %s),
                                setweight(to_tsvector('simple', %s), 'A') || to_tsvector('simple', %s))""",
                    [(document_id, k.position, k.kind, k.page, [_clean(h) for h in k.heading_path], _clean(k.prefix), _clean(k.text),
                      k.token_count, Jsonb([asdict(s) for s in k.spans]), v, self.settings.embed_model,
                      lower_tr(_clean(k.prefix)), lower_tr(_clean(k.text)), fold(_clean(k.prefix)), fold(_clean(k.text)))
                     for k, v in zip(chunks, vectors, strict=True)])
            await c.execute(
                "UPDATE documents SET status = 'ready', error = NULL, lang = %s, page_count = %s, index_profile = %s WHERE id = %s",
                (lang, len(doc.pages), self.cfg.index_profile(), document_id))
            await c.execute("INSERT INTO app_meta VALUES ('embedding', %s) ON CONFLICT (key) DO NOTHING",
                            (embedding_signature(self.settings),))
            await c.execute("UPDATE ingestion_jobs SET status = 'done', error = NULL WHERE id = %s", (job.id,))
            await self._announce(c, document_id)
        return True

    async def _announce(self, c, document_id: UUID) -> None:
        await c.execute("SELECT pg_notify('documents', %s), pg_notify('runs', '')", (str(document_id),))

    async def run_forever(self) -> None:
        async def loop() -> None:
            while True:
                try:
                    if not await self.run_once():
                        await asyncio.sleep(1)
                except Exception:
                    log.exception("worker loop")
                    await asyncio.sleep(5)

        await loop()


def _clean(text: str) -> str:
    return text.replace("\x00", "")  # Postgres metinde NUL kabul etmez


async def main() -> None:
    import httpx
    from tokenizers import Tokenizer

    from app.clients.llm import LLM
    from app.config import get_rag_config, get_settings
    from app.ingest.vision import PROMPT

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings, cfg = get_settings(), get_rag_config()
    db = Database(settings.database_url, max_size=4)
    await db.open()
    async with db.tx() as c:
        await check_embedding_model(c, settings)
    async with httpx.AsyncClient() as http:
        embedder, llm = Embedder(settings, http), LLM(settings, http)
        tokenizer = Tokenizer.from_file(str(settings.models_dir / "embed/tokenizer.json"))

        async def read_image(image: bytes) -> str:
            url = "data:image/webp;base64," + base64.b64encode(image).decode()
            return (await llm.read_image(PROMPT, url))[0]

        process = ParserProcess(partial(LocalParser, settings.models_dir, cfg.parsing, settings.parser_threads))
        try:
            await Worker(db, settings, cfg, process, waiting_embed(embedder), read_image,
                         lambda t: len(tokenizer.encode(t, add_special_tokens=False).ids)).run_forever()
        finally:
            process.close()
            await db.close()


if __name__ == "__main__":
    asyncio.run(main())
