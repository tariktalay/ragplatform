import uuid

import psycopg
import pytest

TABLES = ("documents", "pages", "chunks", "conversations", "messages", "citations",
          "conversation_documents", "runs", "run_steps")


async def count(conn, table: str) -> int:
    return (await (await conn.execute(f"SELECT count(*) FROM {table}")).fetchone())[0]


async def add_document(db, worker_db, owner, visibility="private") -> uuid.UUID:
    async with db.user_tx(owner) as c:
        row = await (await c.execute(
            "INSERT INTO documents (owner_id, visibility, name, mime, sha256, size_bytes)"
            " VALUES (%s, %s, 'a.pdf', 'application/pdf', %s, 1) RETURNING id",
            (owner, visibility, uuid.uuid4().hex))).fetchone()
    async with worker_db.tx() as c:
        await c.execute("INSERT INTO pages (document_id, number, text, method) VALUES (%s, 1, 'metin', 'text')", row)
        await c.execute(
            "INSERT INTO chunks (document_id, position, kind, page, text, prefix, embedding, embedding_model)"
            " VALUES (%s, 0, 'text', 1, 'metin', 'a.pdf', %s::vector, 'm')", (row[0], "[" + ",".join(["0"] * 1024) + "]"))
    return row[0]


async def add_conversation(db, owner, document_id):
    async with db.user_tx(owner) as c:
        conv = (await (await c.execute(
            "INSERT INTO conversations (user_id, title) VALUES (%s, 'b') RETURNING id", (owner,))).fetchone())[0]
        await c.execute("INSERT INTO conversation_documents (conversation_id, document_id, user_id) VALUES (%s, %s, %s)",
                        (conv, document_id, owner))
        run = (await (await c.execute(
            "INSERT INTO runs (user_id, conversation_id, question) VALUES (%s, %s, 's') RETURNING id", (owner, conv))).fetchone())[0]
        await c.execute("INSERT INTO run_steps (run_id, user_id, seq, type, data) VALUES (%s, %s, 1, 'search', '{}')", (run, owner))
        msg = (await (await c.execute(
            "INSERT INTO messages (conversation_id, user_id, role, content) VALUES (%s, %s, 'assistant', '{}') RETURNING id",
            (conv, owner))).fetchone())[0]
        await c.execute(
            "INSERT INTO citations (id, message_id, user_id, document_id, document_name, page, quote)"
            " VALUES (%s, %s, %s, %s, 'a.pdf', 1, 'gizli alıntı')", (uuid.uuid4(), msg, owner, document_id))
    return conv, run, msg


async def test_user_cannot_read_others_private_rows(db, worker_db, two_users):
    a, b = two_users
    doc = await add_document(db, worker_db, a, "private")
    for user, expected in ((a, 1), (b, 0)):
        async with db.user_tx(user) as c:
            got = (await (await c.execute("SELECT count(*) FROM documents WHERE id = %s", (doc,))).fetchone())[0]
            assert got == expected


async def test_private_pages_and_chunks_are_hidden_without_a_join(db, worker_db, two_users):
    a, b = two_users
    doc = await add_document(db, worker_db, a, "private")
    for user, expected in ((a, 1), (b, 0)):
        async with db.user_tx(user) as c:
            for table in ("pages", "chunks"):
                got = (await (await c.execute(f"SELECT count(*) FROM {table} WHERE document_id = %s", (doc,))).fetchone())[0]
                assert got == expected, (table, user == a)


async def test_shared_document_is_readable_but_only_owner_changes_it(db, worker_db, two_users):
    a, b = two_users
    doc = await add_document(db, worker_db, a, "shared")
    async with db.user_tx(b) as c:
        assert (await (await c.execute("SELECT count(*) FROM documents WHERE id = %s", (doc,))).fetchone())[0] == 1
        assert (await c.execute("UPDATE documents SET visibility = 'private' WHERE id = %s", (doc,))).rowcount == 0
        assert (await c.execute("DELETE FROM documents WHERE id = %s", (doc,))).rowcount == 0
    async with db.user_tx(a) as c:
        assert (await c.execute("DELETE FROM documents WHERE id = %s", (doc,))).rowcount == 1


async def test_user_cannot_insert_a_document_for_someone_else(db, two_users):
    a, b = two_users
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        async with db.user_tx(b) as c:
            await c.execute("INSERT INTO documents (owner_id, name, mime, sha256, size_bytes) VALUES (%s, 'x', 'y', 'z', 1)", (a,))


async def test_conversations_and_runs_are_owner_only(db, worker_db, two_users):
    a, b = two_users
    doc = await add_document(db, worker_db, a, "shared")
    await add_conversation(db, a, doc)
    for table in ("conversations", "messages", "citations", "conversation_documents", "runs", "run_steps"):
        async with db.user_tx(b) as c:
            assert await count(c, table) == 0, table
        async with db.user_tx(a) as c:
            assert await count(c, table) == 1, table


async def test_user_cannot_attach_a_document_they_cannot_read(db, worker_db, two_users):
    a, b = two_users
    doc = await add_document(db, worker_db, a, "private")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        await add_conversation(db, b, doc)


async def test_missing_user_id_returns_nothing(db, worker_db, two_users):
    a, _ = two_users
    doc = await add_document(db, worker_db, a, "shared")
    await add_conversation(db, a, doc)
    async with db.tx() as c:
        for table in TABLES:
            assert await count(c, table) == 0, table


async def test_user_id_does_not_leak_to_the_next_transaction(db, worker_db, two_users):
    a, _ = two_users
    await add_document(db, worker_db, a, "private")
    for _ in range(12):  # havuzdaki bütün bağlantılar denensin
        async with db.user_tx(a) as c:
            assert await count(c, "documents") >= 1
        async with db.tx() as c:
            assert await count(c, "documents") == 0


async def test_audit_log_is_append_only(db, two_users):
    a, _ = two_users
    async with db.user_tx(a) as c:
        await c.execute("INSERT INTO audit_log (user_id, action) VALUES (%s, 'login')", (a,))
    for sql in ("UPDATE audit_log SET action = 'x'", "DELETE FROM audit_log"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with db.user_tx(a) as c:
                await c.execute(sql)


async def test_deleting_a_document_erases_its_quotes_from_every_users_answers(db, worker_db, two_users):
    a, b = two_users
    doc = await add_document(db, worker_db, a, "shared")
    _, _, message = await add_conversation(db, b, doc)
    async with db.user_tx(a) as c:
        await c.execute("DELETE FROM documents WHERE id = %s", (doc,))
    async with db.user_tx(b) as c:
        row = await (await c.execute("SELECT document_id, quote, document_name FROM citations WHERE message_id = %s", (message,))).fetchone()
    assert row == (None, "", "a.pdf")


async def test_app_role_cannot_claim_runs_or_write_chunks(db, worker_db, two_users):
    a, _ = two_users
    doc = await add_document(db, worker_db, a)
    for sql, args in (("SELECT * FROM claim_run('standard')", None),
                      ("DELETE FROM chunks WHERE document_id = %s", (doc,)),
                      ("UPDATE pages SET text = 'x' WHERE document_id = %s", (doc,))):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with db.user_tx(a) as c:
                await c.execute(sql, args)
