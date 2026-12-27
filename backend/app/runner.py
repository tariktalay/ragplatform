"""Soru işleyici: sıradaki soruları alır, cevaplatır, sonucu yazar.

İnternet isteğinden ayrı bir süreçtir: `api` yeniden başlasa da süren soru etkilenmez. Birden çok kopya çalışabilir.
Kullanıcı kimliğini yalnızca aldığı sorudan öğrenir; bütün okumaları o kullanıcının yetkisiyle yapar.
"""

import asyncio
import contextlib
import logging
import traceback
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import timedelta
from typing import Any, Protocol
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from app.answer.schema import Place, Result
from app.clients.embed import EmbeddingModelChanged, check_embedding_model
from app.config import Settings
from app.db import Database, listen
from app.rag_config import RagConfig
from app.retrieval.core import Scope
from app.retrieval.query_prep import Turn

log = logging.getLogger(__name__)

HISTORY_LIMIT = 6
MAX_NAMES_SHOWN = 5


class Answers(Protocol):
    async def answer(self, question: str, history: list[Turn], scope: Scope, emit: Any) -> Result: ...


@dataclass(frozen=True)
class Run:
    id: UUID
    user_id: UUID
    conversation_id: UUID
    question: str
    wide: bool


class Stop(Exception):
    """Soru cevaplanmadan biter; kodu kullanıcıya açıklanır."""


class Runner:
    def __init__(self, db: Database, settings: Settings, rag: RagConfig, standard: Answers, agent: Answers,
                 poll: float = 5, heartbeat: float = 5, max_silence: float = 30, drain: float = 20):
        self.db, self.settings, self.rag = db, settings, rag
        self.standard, self.agent = standard, agent
        self.poll, self.heartbeat, self.max_silence, self.drain = poll, heartbeat, max_silence, drain
        self._stopping = asyncio.Event()
        self._work = {"standard": asyncio.Event(), "agent": asyncio.Event()}
        self._active: dict[UUID, asyncio.Task] = {}

    def stop(self) -> None:
        """Yeni soru alınmaz; sürenlere bitmeleri için kısa bir süre tanınır."""
        self._stopping.set()
        self._wake()

    def _wake(self) -> None:
        for event in self._work.values():
            event.set()

    async def serve(self) -> None:
        helpers = [asyncio.create_task(c) for c in (listen(self.db.url, ("runs", "run_cancel"), self._heard), self._fail_silent())]
        try:
            await asyncio.gather(self._dispatch("standard", self.standard, self.settings.max_standard_runs),
                                 self._dispatch("agent", self.agent, self.settings.max_agent_runs))
            if self._active:
                await asyncio.wait(self._active.values(), timeout=self.drain)
            for task in list(self._active.values()):
                task.cancel()
            await asyncio.gather(*self._active.values(), return_exceptions=True)
        finally:
            for task in helpers:
                task.cancel()
            await asyncio.gather(*helpers, return_exceptions=True)

    def _heard(self, channel: str, payload: str) -> None:
        if channel == "run_cancel" and payload:
            if task := self._active.get(UUID(payload)):
                task.cancel()
        else:
            self._wake()

    async def _dispatch(self, kind: str, answers: Answers, slots: int) -> None:
        free = asyncio.Semaphore(slots)
        work = self._work[kind]
        while True:
            await free.acquire()
            work.clear()  # sıraya bakmadan önce temizlenir; bakarken gelen haber kaybolmaz
            if self._stopping.is_set():
                return
            run = None
            try:
                run = await self._claim(kind)
            except psycopg.Error as e:
                log.warning("soru alınamadı: %s", type(e).__name__)
            if run is None:
                free.release()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(work.wait(), self.poll)
                continue
            task = asyncio.create_task(self._run(run, answers))
            self._active[run.id] = task

            def done(_, run_id=run.id):
                self._active.pop(run_id, None)
                free.release()

            task.add_done_callback(done)

    async def _claim(self, kind: str) -> Run | None:
        async with self.db.tx() as c:
            run_id, user_id = await (await c.execute("SELECT * FROM claim_run(%s)", (kind,))).fetchone()
        if run_id is None:
            return None
        async with self.db.user_tx(user_id) as c:
            row = await (await c.execute("SELECT conversation_id, question, wide FROM runs WHERE id = %s", (run_id,))).fetchone()
        return Run(run_id, user_id, *row) if row else None

    async def _run(self, run: Run, answers: Answers) -> None:
        beat = asyncio.create_task(self._beat(run, asyncio.current_task()))
        try:
            notes, history = await self._prepare(run)
            result = await answers.answer(run.question, history, Scope(run.user_id, run.conversation_id, run.wide), self._emitter(run))
            await self._save(run, result, notes)
        except asyncio.CancelledError:
            # Kullanıcı durdurduysa durum zaten 'cancelled' olmuştur ve bu yazma bir şey değiştirmez.
            await self._fail(run, "interrupted")
        except Stop as e:
            await self._fail(run, str(e))
        except Exception as e:  # günlüğe hatanın yeri yazılır, metni yazılmaz: içinde belge ya da soru olabilir
            log.error("soru %s cevaplanamadı: %s\n%s", run.id, type(e).__name__, "".join(traceback.format_tb(e.__traceback__)))
            await self._fail(run, "internal")
        finally:
            beat.cancel()

    async def _prepare(self, run: Run) -> tuple[dict[str, list[str]], list[Turn]]:
        """Cevabın yanında söylenecek bakılmamış belgeler ve önceki konuşma."""
        async with self.db.user_tx(run.user_id) as c:
            try:
                await check_embedding_model(c, self.settings)
            except EmbeddingModelChanged:
                raise Stop("reindex_needed") from None
            documents = await (await c.execute(
                """SELECT d.name, d.status FROM conversation_documents cd JOIN documents d ON d.id = cd.document_id
                   WHERE cd.conversation_id = %s ORDER BY d.name""", (run.conversation_id,))).fetchall()
            unread = [name for name, status in documents if status == "error"]
            if unread and len(unread) == len(documents) and not run.wide:
                raise Stop("documents_failed")
            pending = [r[0] for r in await (await c.execute(
                "SELECT name FROM documents WHERE status IN ('queued', 'processing') ORDER BY created_at DESC LIMIT %s",
                (MAX_NAMES_SHOWN,))).fetchall()] if run.wide else []
            partly = [r[0] for r in await (await c.execute(
                """SELECT name FROM documents d WHERE status = 'ready' AND EXISTS (SELECT 1 FROM pages p WHERE p.document_id = d.id AND p.low_quality)
                     AND (%(wide)s OR id IN (SELECT document_id FROM conversation_documents WHERE conversation_id = %(chat)s))
                   ORDER BY created_at DESC LIMIT %(limit)s""",
                {"wide": run.wide, "chat": run.conversation_id, "limit": MAX_NAMES_SHOWN})).fetchall()]
            rows = await (await c.execute(
                """SELECT r.question, m.content FROM messages m JOIN runs r ON r.id = m.run_id
                   WHERE m.conversation_id = %s AND m.role = 'assistant' AND m.content->>'status' <> 'chat'
                   ORDER BY m.created_at DESC LIMIT %s""",
                (run.conversation_id, HISTORY_LIMIT))).fetchall()
        notes = {"unread_documents": unread, "pending_documents": pending, "partly_read_documents": partly}
        return {k: v for k, v in notes.items() if v}, [Turn(question, _as_text(content)) for question, content in reversed(rows)]

    def _emitter(self, run: Run):
        lock, seq = asyncio.Lock(), 0

        async def emit(kind: str, data: dict[str, Any]) -> None:
            nonlocal seq
            async with lock:
                seq += 1
                async with self.db.user_tx(run.user_id) as c:
                    await c.execute("INSERT INTO run_steps (run_id, user_id, seq, type, data) VALUES (%s, %s, %s, %s, %s)",
                                    (run.id, run.user_id, seq, kind, Jsonb(data)))
                    await c.execute("SELECT pg_notify('run_events', %s)", (str(run.id),))
        return emit

    async def _save(self, run: Run, result: Result, notes: dict[str, list[str]]) -> None:
        usage = {**asdict(result.usage), "rejected": dict(Counter(x["reason"] for x in result.rejected))}
        content, places = _split_places(result)
        if result.talk in (None, "general", "no_documents"):  # selama "şu belge okunamadı" notu eklenmez
            seen = result.image.documents if result.image else []  # yazısı okunamamış olsa da resmin kendisine bakıldı
            content |= {k: left for k, names in notes.items() if (left := [n for n in names if n not in seen])}
        async with self.db.user_tx(run.user_id) as c:
            saved = await (await c.execute(
                """UPDATE runs SET status = %s, error = %s, usage = %s, settings_profile = %s, finished_at = now()
                   WHERE id = %s AND status = 'running' RETURNING 1""",
                ("error" if result.status == "error" else "done", result.error, Jsonb(usage), self.rag.run_profile(), run.id))).fetchone()
            if not saved:  # son anda durduruldu
                return
            message = (await (await c.execute(
                "INSERT INTO messages (conversation_id, user_id, run_id, role, content) VALUES (%s, %s, %s, 'assistant', %s) RETURNING id",
                (run.conversation_id, run.user_id, run.id, Jsonb(content)))).fetchone())[0]
            for id_, p in places.items():
                # Belge cevap yazılırken silindiyse alıntısı da kaydedilmez.
                await c.execute(
                    """INSERT INTO citations (id, message_id, user_id, document_id, document_name, page, heading, quote, boxes)
                       SELECT %(id)s, %(message)s, %(user)s, d.id, %(name)s, %(page)s,
                              CASE WHEN d.id IS NULL THEN '' ELSE %(heading)s END, CASE WHEN d.id IS NULL THEN '' ELSE %(quote)s END,
                              CASE WHEN d.id IS NULL THEN '[]' ELSE %(boxes)s END
                       FROM (SELECT 1) one LEFT JOIN documents d ON d.id = %(document)s""",
                    {"id": id_, "message": message, "user": run.user_id, "name": p.document_name, "page": p.page, "heading": p.heading,
                     "quote": p.quote, "boxes": Jsonb(p.boxes), "document": p.document_id})
            await c.execute("UPDATE conversations SET updated_at = now() WHERE id = %s", (run.conversation_id,))
            await self._announce_end(c, run.id)

    async def _fail(self, run: Run, code: str) -> None:
        try:
            async with self.db.user_tx(run.user_id) as c:
                await c.execute("UPDATE runs SET status = 'error', error = %s, finished_at = now() WHERE id = %s AND status = 'running'",
                                (code, run.id))
                await self._announce_end(c, run.id)
        except psycopg.Error as e:  # kalp atışı kesilen soruyu başka kopya kapatır
            log.warning("soru %s kapatılamadı: %s", run.id, type(e).__name__)

    @staticmethod
    async def _announce_end(c, run_id: UUID) -> None:
        # 'runs': aynı sohbetteki sonraki soru ya da aynı kişinin sıradaki ajan sorusu artık alınabilir.
        await c.execute("SELECT pg_notify('run_events', %s), pg_notify('runs', '')", (str(run_id),))

    async def _beat(self, run: Run, task: asyncio.Task) -> None:
        """Sorunun sürdüğünü bildirir. Soru başka yerden bitirildiyse çalışmayı keser."""
        while True:
            await asyncio.sleep(self.heartbeat)
            try:
                async with self.db.user_tx(run.user_id) as c:
                    alive = await (await c.execute("UPDATE runs SET heartbeat_at = now() WHERE id = %s AND status = 'running' RETURNING 1",
                                                   (run.id,))).fetchone()
            except psycopg.Error as e:
                log.warning("kalp atışı yazılamadı: %s", type(e).__name__)
                continue
            if not alive:
                task.cancel()
                return

    async def _fail_silent(self) -> None:
        while True:
            try:
                async with self.db.tx() as c:
                    failed = await (await c.execute("SELECT fail_stale_runs(%s)", (timedelta(seconds=self.max_silence),))).fetchall()
                    for (run_id,) in failed:
                        log.warning("soru %s yarıda kaldı", run_id)
                        await self._announce_end(c, run_id)
            except psycopg.Error as e:
                log.warning("yarıda kalan sorulara bakılamadı: %s", type(e).__name__)
            await asyncio.sleep(min(10, self.max_silence / 3))


def _split_places(result: Result) -> tuple[dict[str, Any], dict[UUID, Place]]:
    """Alıntıları cevaptan ayırır: cevapta yalnızca kimlikleri kalır, aynı alıntı bir kez yazılır."""
    places: dict[UUID, Place] = {}
    ids: dict[tuple, UUID] = {}

    def keep(place: Place) -> str:
        key = (place.document_id, place.page, place.quote)
        if key not in ids:
            ids[key] = uuid4()
            places[ids[key]] = place
        return str(ids[key])

    def walk(value: Any) -> Any:
        if isinstance(value, Place):
            return keep(value)
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        if hasattr(value, "__dataclass_fields__"):
            return {k: walk(getattr(value, k)) for k in value.__dataclass_fields__}
        return str(value) if isinstance(value, UUID) else value

    hidden = ("question", "evidence", "rejected", "usage")
    return walk({k: v for k, v in result.__dict__.items() if k not in hidden}), places


def _as_text(content: dict[str, Any]) -> str:
    """Önceki cevabın kısa hâli; takip sorusunun neye baktığını anlamaya yeter."""
    if image := content.get("image"):
        return image["text"]
    parts = [s["text"] for s in content.get("sentences", [])] + [f"{c['label']}: {c['shown']}" for c in content.get("calculations", [])]
    if table := content.get("table"):
        names = {d["id"]: d["name"] for d in table["documents"]}
        parts += [f"{c['heading']} / {names[c['document_id']]}: {c['value']}" for c in table["cells"] if c["value"]]
    return " ".join(parts) or content.get("missing") or ""


async def main() -> None:
    import signal

    import httpx

    from app.agent.loop import AgentRunner
    from app.answer.images import WithImages
    from app.answer.standard import Answerer
    from app.clients.embed import Embedder
    from app.clients.llm import LLM
    from app.clients.rerank import Reranker
    from app.config import get_rag_config, get_settings
    from app.retrieval.core import Retriever
    from app.retrieval.query_prep import QueryPreparer

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings, cfg = get_settings(), get_rag_config()
    db = Database(settings.database_url, max_size=settings.max_standard_runs + settings.max_agent_runs + 4)
    await db.open()
    async with httpx.AsyncClient() as http:
        retriever = Retriever(db, cfg.retrieval, Embedder(settings, http), Reranker(settings, http))
        llm = LLM(settings, http)
        preparer = QueryPreparer(llm, cfg.retrieval)
        standard, agent = (WithImages(mode, db, llm, settings.files_dir)
                           for mode in (Answerer(retriever, preparer, llm), AgentRunner(retriever, preparer, llm, cfg.agent)))
        runner = Runner(db, settings, cfg, standard, agent)
        for sig in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_running_loop().add_signal_handler(sig, runner.stop)
        try:
            await runner.serve()
        finally:
            await db.close()


if __name__ == "__main__":
    asyncio.run(main())
