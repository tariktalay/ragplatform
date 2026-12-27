from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from psycopg.types.json import Jsonb
from pydantic import AfterValidator, BaseModel, Field

from app.api.deps import CurrentUser, Db, audit, not_found
from app.api.documents import Document, list_documents

router = APIRouter()

MAX_WAITING = 20  # bir kişinin aynı anda bekleyen ve süren soruları
NEW_CHAT = "Yeni sohbet"


def _question(text: str) -> str:
    text = text.strip()
    if not text or "\x00" in text:
        raise ValueError("Soru boş olamaz.")
    return text


class DocumentIds(BaseModel):
    document_ids: Annotated[list[UUID], Field(max_length=50)] = []


class NewQuestion(BaseModel):
    text: Annotated[str, Field(max_length=4000), AfterValidator(_question)]
    wide: bool = False
    agent: bool = False
    documents: Annotated[list[UUID], Field(max_length=50)] = []  # bu soruyla eklenenler; yalnızca gösterilir, aramayı etkilemez
    replaces: UUID | None = None  # düzenlenen ya da yeniden denenen sorunun koşusu; eski soru ve cevabı kalkar


class Feedback(BaseModel):
    value: Literal[-1, 0, 1]


class Created(BaseModel):
    id: UUID


class Started(BaseModel):
    run_id: UUID


class Chat(BaseModel):
    id: UUID
    title: str
    updated_at: datetime


class Cited(BaseModel):
    document_id: UUID | None
    document_name: str
    page: int
    heading: str
    quote: str
    boxes: list[list[float]]
    available: bool  # false: belge silindi
    shared: bool
    added_by: str | None
    added_at: datetime | None
    vision: bool  # sayfa görsel modelle okundu


class Message(BaseModel):
    id: UUID
    run_id: UUID | None
    role: Literal["user", "assistant"]
    content: dict[str, Any]
    citations: dict[UUID, Cited] = {}
    feedback: Literal[-1, 1] | None
    error: str | None = None  # sorunun cevapsız bitme nedeni
    seconds: float | None = None
    tokens: int | None = None


class ActiveRun(BaseModel):
    id: UUID
    status: Literal["queued", "running"]


class ChatDetail(Chat):
    documents: list[Document]
    messages: list[Message]
    active_runs: list[ActiveRun]


class Found(BaseModel):
    chats: list[Chat]
    documents: list[Document]


async def load_messages(c, where: str, params: tuple) -> list[Message]:
    rows = await (await c.execute(
        f"""SELECT m.id, m.run_id, m.role, m.content, m.feedback, r.status, r.error, extract(epoch FROM r.finished_at - r.started_at), r.usage
            FROM messages m LEFT JOIN runs r ON r.id = m.run_id WHERE {where} ORDER BY m.created_at, m.role DESC""", params)).fetchall()
    messages = {}
    for id_, run_id, role, content, feedback, status, error, seconds, usage in rows:
        m = messages[id_] = Message(id=id_, run_id=run_id, role=role, content=content, feedback=feedback)
        if role == "user" and status == "error":
            m.error = error
        if role == "assistant" and usage:
            m.seconds, m.tokens = float(seconds), usage["tokens_in"] + usage["tokens_out"]
    cited = await (await c.execute(
        """SELECT s.message_id, s.id, s.document_id, s.document_name, s.page, s.heading, s.quote, s.boxes, d.id IS NOT NULL,
                  coalesce(d.visibility = 'shared', false), u.display_name, d.created_at, coalesce(p.method = 'vision', false)
           FROM citations s LEFT JOIN documents d ON d.id = s.document_id LEFT JOIN users u ON u.id = d.owner_id
                            LEFT JOIN pages p ON p.document_id = d.id AND p.number = s.page
           WHERE s.message_id = ANY(%s)""", (list(messages),))).fetchall()
    fields = list(Cited.model_fields)
    for message_id, id_, *values in cited:
        messages[message_id].citations[id_] = Cited(**dict(zip(fields, values, strict=True)))
    return list(messages.values())


async def _own_chat(c, chat_id: UUID) -> None:
    if not await (await c.execute("SELECT 1 FROM conversations WHERE id = %s FOR UPDATE", (chat_id,))).fetchone():
        raise not_found()


async def _set_documents(c, chat_id: UUID, user_id: UUID, documents: list[UUID]) -> None:
    visible = await (await c.execute("SELECT count(*) FROM documents WHERE id = ANY(%s)", (documents,))).fetchone()
    if visible[0] != len(set(documents)):
        raise not_found()
    await c.execute("DELETE FROM conversation_documents WHERE conversation_id = %s", (chat_id,))
    await c.execute("INSERT INTO conversation_documents (conversation_id, document_id, user_id) SELECT %s, unnest(%s::uuid[]), %s",
                    (chat_id, list(set(documents)), user_id))
    await c.execute("SELECT pg_notify('runs', '')")  # çıkarılan belgeyi bekleyen soru varsa artık beklemesin


@router.get("/chats")
async def chats(user: CurrentUser, db: Db) -> list[Chat]:
    async with db.user_tx(user.id) as c:
        rows = await (await c.execute(
            """SELECT id, title, updated_at FROM conversations v WHERE EXISTS (SELECT 1 FROM messages WHERE conversation_id = v.id)
               ORDER BY updated_at DESC LIMIT 100""")).fetchall()
    return [Chat(id=i, title=t, updated_at=u) for i, t, u in rows]


@router.post("/chats", status_code=201)
async def new_chat(body: DocumentIds, user: CurrentUser, db: Db) -> Created:
    async with db.user_tx(user.id) as c:
        id_ = (await (await c.execute("INSERT INTO conversations (user_id, title) VALUES (%s, %s) RETURNING id", (user.id, NEW_CHAT))).fetchone())[0]
        await _set_documents(c, id_, user.id, body.document_ids)
    return Created(id=id_)


@router.get("/chats/{chat_id}")
async def chat(chat_id: UUID, user: CurrentUser, db: Db) -> ChatDetail:
    async with db.user_tx(user.id) as c:
        row = await (await c.execute("SELECT title, updated_at FROM conversations WHERE id = %s", (chat_id,))).fetchone()
        if row is None:
            raise not_found()
        active = await (await c.execute(
            "SELECT id, status FROM runs WHERE conversation_id = %s AND status IN ('queued', 'running') ORDER BY created_at", (chat_id,))).fetchall()
        return ChatDetail(
            id=chat_id, title=row[0], updated_at=row[1], messages=await load_messages(c, "m.conversation_id = %s", (chat_id,)),
            documents=await list_documents(c, "d.id IN (SELECT document_id FROM conversation_documents WHERE conversation_id = %(chat)s)", {"chat": chat_id}),
            active_runs=[ActiveRun(id=i, status=s) for i, s in active])


@router.put("/chats/{chat_id}/documents", status_code=204)
async def set_documents(chat_id: UUID, body: DocumentIds, user: CurrentUser, db: Db) -> None:
    async with db.user_tx(user.id) as c:
        await _own_chat(c, chat_id)
        await _set_documents(c, chat_id, user.id, body.document_ids)


@router.post("/chats/{chat_id}/questions", status_code=202)
async def ask(chat_id: UUID, body: NewQuestion, user: CurrentUser, db: Db) -> Started:
    async with db.user_tx(user.id) as c:
        await _own_chat(c, chat_id)
        waiting = (await (await c.execute("SELECT count(*) FROM runs WHERE status IN ('queued', 'running')")).fetchone())[0]
        if waiting >= MAX_WAITING:
            raise HTTPException(429, "Bekleyen çok sayıda sorun var. Biri bitince yeniden dene.")
        if body.replaces:
            await c.execute(
                """DELETE FROM messages WHERE conversation_id = %s AND run_id = %s
                   AND run_id IN (SELECT id FROM runs WHERE status NOT IN ('queued', 'running'))""", (chat_id, body.replaces))
        await c.execute(
            """UPDATE conversations SET updated_at = now(),
                   title = CASE WHEN EXISTS (SELECT 1 FROM messages WHERE conversation_id = %(id)s) THEN title ELSE %(title)s END
               WHERE id = %(id)s""", {"id": chat_id, "title": " ".join(body.text.split())[:80]})
        run = (await (await c.execute(
            # clock_timestamp: aynı sohbetin soruları kilit sırasıyla sıralanır, işlem başlangıcıyla değil.
            """INSERT INTO runs (user_id, conversation_id, question, wide, agent, created_at) VALUES (%s, %s, %s, %s, %s, clock_timestamp())
               RETURNING id""", (user.id, chat_id, body.text, body.wide, body.agent))).fetchone())[0]
        added = await (await c.execute(
            """SELECT d.id, d.name FROM conversation_documents cd JOIN documents d ON d.id = cd.document_id
               WHERE cd.conversation_id = %(chat)s AND d.id = ANY(%(ids)s) ORDER BY array_position(%(ids)s, d.id)""",
            {"chat": chat_id, "ids": body.documents})).fetchall()
        content = {"text": body.text, "wide": body.wide, "agent": body.agent, "documents": [{"id": str(i), "name": name} for i, name in added]}
        await c.execute("INSERT INTO messages (conversation_id, user_id, run_id, role, content, created_at) VALUES (%s, %s, %s, 'user', %s, clock_timestamp())",
                        (chat_id, user.id, run, Jsonb(content)))
        await audit(c, user.id, "question", run, wide=body.wide, agent=body.agent)
        await c.execute("SELECT pg_notify('runs', '')")
    return Started(run_id=run)


@router.post("/messages/{message_id}/feedback", status_code=204)
async def feedback(message_id: UUID, body: Feedback, user: CurrentUser, db: Db) -> None:
    async with db.user_tx(user.id) as c:
        updated = await c.execute("UPDATE messages SET feedback = %s WHERE id = %s AND role = 'assistant'", (body.value or None, message_id))
        if not updated.rowcount:
            raise not_found()


# Türkçe karakter ve büyük harf farkı aramada önemsizdir; app.text.turkish.fold ile aynı eşleme.
_FOLDED = "lower(translate({}, 'ÇĞIİÖŞÜÂÎÛçğıöşüâîû', 'CGIIOSUAIUcgiosuaiu'))"


@router.get("/search")
async def search(q: Annotated[str, Query(max_length=200)], user: CurrentUser, db: Db) -> Found:
    q = q.replace("\x00", "").strip()
    if not q:
        return Found(chats=[], documents=[])
    needle = _FOLDED.format("%(q)s::text")
    async with db.user_tx(user.id) as c:
        rows = await (await c.execute(
            f"""SELECT id, title, updated_at FROM conversations v
                WHERE EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = v.id AND m.role = 'user'
                              AND strpos({_FOLDED.format("m.content->>'text'")}, {needle}) > 0)
                ORDER BY updated_at DESC LIMIT 20""", {"q": q})).fetchall()
        documents = await list_documents(c, f"strpos({_FOLDED.format('d.name')}, {needle}) > 0", {"q": q}, limit=20)
    return Found(chats=[Chat(id=i, title=t, updated_at=u) for i, t, u in rows], documents=documents)
