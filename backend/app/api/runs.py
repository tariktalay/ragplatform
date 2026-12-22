import asyncio
import contextlib
from collections import defaultdict
from collections.abc import AsyncIterable, Iterator
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel

from app.api.chats import load_messages
from app.api.deps import CurrentUser, Db, not_found

router = APIRouter()

RECHECK = 5  # saniye; bildirim kaçsa da ekran en çok bu kadar geride kalır


class RunEvents:
    """Veritabanından gelen haberi, o koşuyu izleyen bağlantılara iletir. Tek bağlantı bütün izleyenlere yeter."""

    def __init__(self):
        self._watching: dict[str, set[asyncio.Event]] = defaultdict(set)

    def heard(self, _channel: str, run_id: str) -> None:
        for key in [run_id] if run_id else list(self._watching):
            for event in self._watching.get(key, ()):
                event.set()

    @contextlib.contextmanager
    def watch(self, run_id: UUID) -> Iterator[asyncio.Event]:
        key, event = str(run_id), asyncio.Event()
        self._watching[key].add(event)
        try:
            yield event
        finally:
            self._watching[key].discard(event)
            if not self._watching[key]:
                del self._watching[key]


class Stopped(BaseModel):
    question: str


async def own_run(run_id: UUID, user: CurrentUser, db: Db) -> UUID:
    async with db.user_tx(user.id) as c:
        if not await (await c.execute("SELECT 1 FROM runs WHERE id = %s", (run_id,))).fetchone():
            raise not_found()
    return run_id


OwnRun = Annotated[UUID, Depends(own_run)]


@router.get("/runs/{run_id}/events", response_class=EventSourceResponse)
async def events(run: OwnRun, user: CurrentUser, db: Db, request: Request,
                 last_event_id: Annotated[str | None, Header()] = None) -> AsyncIterable[ServerSentEvent]:
    """Adımları sırayla, en sonda sonucu gönderir. Bağlantı koşudan bağımsızdır: kopan istemci kaldığı yerden sürdürür."""
    last = int(last_event_id) if last_event_id and last_event_id.isdecimal() else 0
    waiting_for = None
    with request.app.state.run_events.watch(run) as news:
        while True:
            news.clear()  # okumadan önce: okurken gelen haber kaybolmaz
            async with db.user_tx(user.id) as c:
                # Önce durum: sonuç göründüyse bütün adımlar da yazılmıştır.
                state = await (await c.execute(
                    """SELECT r.status, r.error, EXISTS (SELECT 1 FROM conversation_documents cd JOIN documents d ON d.id = cd.document_id
                                                         WHERE cd.conversation_id = r.conversation_id AND d.status IN ('queued', 'processing'))
                       FROM runs r WHERE r.id = %s""", (run,))).fetchone()
                steps = await (await c.execute(
                    "SELECT seq, type, data FROM run_steps WHERE run_id = %s AND seq > %s ORDER BY seq", (run, last))).fetchall()
                finished = state is None or state[0] not in ("queued", "running")
                answer = await load_messages(c, "m.run_id = %s AND m.role = 'assistant'", (run,)) if finished else []
            if state and state[0] == "queued" and waiting_for != (reason := "documents" if state[2] else "turn"):
                waiting_for = reason
                yield ServerSentEvent(event="queued", data={"reason": reason})
            for seq, kind, data in steps:
                last = seq
                yield ServerSentEvent(event=kind, data=data, id=str(seq))
            if finished:
                yield _end(state, answer)
                return
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(news.wait(), RECHECK)


def _end(state: tuple | None, answer: list) -> ServerSentEvent:
    if answer:
        return ServerSentEvent(event="result", data=answer[0].model_dump(mode="json"))
    code: Any = "cancelled" if state is None or state[0] == "cancelled" else state[1] or "internal"
    return ServerSentEvent(event="error", data={"code": code})


@router.delete("/runs/{run_id}")
async def stop(run: OwnRun, user: CurrentUser, db: Db) -> Stopped:
    """Soruyu durdurur ve metnini geri verir; soru sohbetten kalkar."""
    async with db.user_tx(user.id) as c:
        row = await (await c.execute(
            "UPDATE runs SET status = 'cancelled', finished_at = now() WHERE id = %s AND status IN ('queued', 'running') RETURNING question",
            (run,))).fetchone()
        if row is None:
            raise HTTPException(409, "Bu soru zaten bitti.")
        await c.execute("DELETE FROM messages WHERE run_id = %s", (run,))
        await c.execute("SELECT pg_notify('run_cancel', %(id)s), pg_notify('run_events', %(id)s), pg_notify('runs', '')", {"id": str(run)})
    return Stopped(question=row[0])
