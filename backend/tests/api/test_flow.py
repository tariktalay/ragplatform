import asyncio
import json

import httpx
import psycopg

from app.answer.schema import Place, Result, ShownSentence
from app.clients.llm import Usage
from app.ingest.paths import original_path, page_image_path
from tests.api.conftest import png


def place(document_id, name="Karayel_Sozlesmesi.pdf", quote="Teslim süresi 30 gündür", id_="K1"):
    return Place(id_, document_id, name, "chat", "Deneme", "2026-01-01T00:00:00+00:00", 4, "Madde 6: Teslim", quote, [[0.1, 0.1, 0.9, 0.2]])


def answered(document_id, **changes):
    async def work(question, history, scope, emit):
        await emit("step", {"id": "search", "state": "running"})
        await emit("step", {"id": "search", "state": "done", "sections": 1})
        return Result("answered", question, [ShownSentence("Teslim süresi 30 gündür.", [place(document_id)])], usage=Usage(100, 20, 0.001, 3), **changes)
    return work


async def ask(c, chat, text="Teslim süresi nedir?", **more) -> str:
    r = await c.post(f"/api/chats/{chat}/questions", json={"text": text, **more})
    assert r.status_code == 202, r.text
    return r.json()["run_id"]


async def events(c, run, last=None) -> list[tuple[str, dict, str | None]]:
    out = []
    async with asyncio.timeout(10):
        async with c.stream("GET", f"/api/runs/{run}/events", headers={"Last-Event-ID": last} if last else {}) as r:
            assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
            kind = data = id_ = None
            async for line in r.aiter_lines():
                if line.startswith("event:"):
                    kind = line[6:].strip()
                elif line.startswith("data:"):
                    data = json.loads(line[5:])
                elif line.startswith("id:"):
                    id_ = line[3:].strip()
                elif not line and kind:
                    out.append((kind, data, id_))
                    kind = data = id_ = None
    return out


async def new_chat(c, *documents) -> str:
    return (await c.post("/api/chats", json={"document_ids": [str(d) for d in documents]})).json()["id"]


async def test_question_to_answer(login, contracts_for, runner, runner_db):
    c = await login()
    doc = await contracts_for(c.user)
    chat = await new_chat(c, doc)
    async with runner(answered(doc)) as r:
        run = await ask(c, chat)
        got = await events(c, run)
    assert [k for k, *_ in got if k != "queued"] == ["step", "step", "result"]
    message = got[-1][1]
    assert message["content"]["sentences"][0]["text"] == "Teslim süresi 30 gündür."
    [source] = message["citations"].values()
    assert (source["document_name"], source["page"], source["quote"], source["available"]) == ("Karayel_Sozlesmesi.pdf", 4, "Teslim süresi 30 gündür", True)
    assert message["content"]["sentences"][0]["citations"] == list(message["citations"])
    detail = (await c.get(f"/api/chats/{chat}")).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"] and detail["title"] == "Teslim süresi nedir?" and detail["active_runs"] == []
    async with runner_db.user_tx(c.user) as conn:
        row = await (await conn.execute("SELECT status, usage, settings_profile, finished_at > started_at FROM runs WHERE id = %s", (run,))).fetchone()
        steps = (await (await conn.execute("SELECT count(*) FROM run_steps WHERE run_id = %s", (run,))).fetchone())[0]
    assert row[0] == "done" and row[1]["tokens_in"] == 100 and row[1]["calls"] == 3 and row[2] and row[3] and steps == 2
    assert r.standard.calls[0][2].conversation_id is not None and not r.standard.calls[0][2].wide


async def test_follow_up_sees_the_previous_turn(login, contracts_for, runner):
    c = await login()
    doc = await contracts_for(c.user)
    chat = await new_chat(c, doc)
    async with runner(answered(doc)) as r:
        await events(c, await ask(c, chat))
        await events(c, await ask(c, chat, "peki cezası?", wide=True))
    [turn] = r.standard.calls[1][1]
    assert (turn.question, turn.answer) == ("Teslim süresi nedir?", "Teslim süresi 30 gündür.") and r.standard.calls[1][2].wide


async def test_question_waits_for_the_document_and_starts_by_itself(login, runner, worker_db):
    c = await login()
    doc = (await c.post("/api/documents", files={"file": ("a.png", png(), "image/png")})).json()["id"]
    chat = await new_chat(c, doc)
    async with runner(answered(None)) as r:
        waiting = asyncio.create_task(events(c, await ask(c, chat)))
        await asyncio.sleep(0.4)
        assert r.standard.calls == [] and not waiting.done()
        async with worker_db.tx() as conn:
            await conn.execute("UPDATE documents SET status = 'ready' WHERE id = %s", (doc,))
            await conn.execute("SELECT pg_notify('runs', '')")
        got = await waiting
    assert got[0][:2] == ("queued", {"reason": "documents"}) and got[-1][0] == "result"


async def test_failed_document_ends_the_question_with_a_reason(login, runner, worker_db):
    c = await login()
    doc = (await c.post("/api/documents", files={"file": ("a.png", png(), "image/png")})).json()["id"]
    chat = await new_chat(c, doc)
    async with worker_db.tx() as conn:
        await conn.execute("UPDATE documents SET status = 'error', error = 'okunamadı' WHERE id = %s", (doc,))
    async with runner(answered(None)) as r:
        got = await events(c, await ask(c, chat))
    assert got[-1][:2] == ("error", {"code": "documents_failed"}) and r.standard.calls == []


async def test_stop_closes_the_run_and_gives_the_question_back(login, contracts_for, runner, runner_db):
    c = await login()
    doc = await contracts_for(c.user)
    chat = await new_chat(c, doc)
    closed = asyncio.Event()

    async def slow(question, history, scope, emit):
        try:
            await asyncio.sleep(30)  # açık model isteği
        except asyncio.CancelledError:
            closed.set()
            raise

    async with runner(slow, heartbeat=5) as r:  # iptal, kalp atışını beklemeden bildirimle gelir
        run = await ask(c, chat)
        while not r.standard.calls:
            await asyncio.sleep(0.02)
        listening = asyncio.create_task(events(c, run))
        reply = await c.delete(f"/api/runs/{run}")
        assert reply.json() == {"question": "Teslim süresi nedir?"}
        await asyncio.wait_for(closed.wait(), 2)
        assert (await listening)[-1][:2] == ("error", {"code": "cancelled"})
    assert (await c.get(f"/api/chats/{chat}")).json()["messages"] == []


async def test_queued_question_can_be_stopped_too(login, contracts_for):
    c = await login()
    chat = await new_chat(c, await contracts_for(c.user))
    run = await ask(c, chat)
    assert (await c.delete(f"/api/runs/{run}")).status_code == 200
    assert (await events(c, run))[-1][:2] == ("error", {"code": "cancelled"})


async def test_run_survives_a_lost_connection_and_resumes_where_it_was(login, contracts_for, runner, live):
    c = await login()
    doc = await contracts_for(c.user)
    chat = await new_chat(c, doc)
    go = asyncio.Event()

    async def staged(question, history, scope, emit):
        for i in range(4):
            await emit("step", {"id": "tool", "state": "done", "n": i})
            if i == 1:
                await go.wait()
        return Result("answered", question, [ShownSentence("Tamam.", [place(doc)])])

    async with runner(staged), httpx.AsyncClient(base_url=live, cookies={"oturum": c.cookies["oturum"]}) as real:
        run = await ask(c, chat)
        seen = []
        async with real.stream("GET", f"/api/runs/{run}/events") as r:
            async for line in r.aiter_lines():
                if line.startswith("id:"):
                    seen.append(line[3:].strip())
                if len(seen) == 2:
                    break  # bağlantı koptu
        go.set()
        got = await events(real, run, last=seen[-1])
    assert [d["n"] for k, d, _ in got if k == "step"] == [2, 3] and got[-1][0] == "result"


async def test_deleting_a_document_erases_its_quotes_and_files(login, contracts_for, runner, settings):
    c = await login()
    doc = await contracts_for(c.user)
    for path in (original_path(settings.files_dir, doc), page_image_path(settings.files_dir, doc, 1)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    chat = await new_chat(c, doc)
    async with runner(answered(doc, nearest=[place(doc, quote="Yakındaki gizli bölüm", id_="K2")])):
        await events(c, await ask(c, chat))
    assert "Yakındaki gizli bölüm" in (await c.get(f"/api/chats/{chat}")).text
    assert (await c.delete(f"/api/documents/{doc}")).status_code == 204
    detail = await c.get(f"/api/chats/{chat}")
    message = detail.json()["messages"][1]
    assert "Yakındaki gizli bölüm" not in detail.text and message["content"]["sentences"][0]["text"] == "Teslim süresi 30 gündür."
    assert all(s["quote"] == "" and s["available"] is False and s["document_name"] for s in message["citations"].values())
    assert not original_path(settings.files_dir, doc).exists() and not page_image_path(settings.files_dir, doc, 1).exists()


async def test_upload_twice_returns_the_same_document(login, settings):
    c = await login()
    a = await c.post("/api/documents", files={"file": ("a.png", png(7), "image/png")})
    b = await c.post("/api/documents", files={"file": ("b.png", png(7), "image/png")})
    assert (a.status_code, b.status_code) == (201, 200) and a.json()["id"] == b.json()["id"]
    assert original_path(settings.files_dir, a.json()["id"]).read_bytes() == png(7)
    [listed] = [d for d in (await c.get("/api/documents")).json() if d["mine"]]  # ortak listede başka testlerin belgesi olabilir
    assert (listed["name"], listed["status"], listed["mine"], listed["shared"]) == ("a.png", "queued", True, False)


async def test_actions_are_audited_without_content(login, contracts_for, admin_url):
    c = await login()
    doc = (await c.post("/api/documents", files={"file": ("gizli-ad.png", png(9), "image/png")})).json()["id"]
    await c.post(f"/api/documents/{doc}/share")
    chat = await new_chat(c, await contracts_for(c.user))
    await ask(c, chat, "gizli soru metni")
    await c.delete(f"/api/documents/{doc}")
    with psycopg.connect(admin_url) as conn:
        rows = conn.execute("SELECT action, target_id::text, detail::text FROM audit_log WHERE user_id = %s ORDER BY id", (c.user,)).fetchall()
    assert [r[0] for r in rows] == ["login", "document_added", "document_shared", "question", "document_deleted"]
    assert rows[1][1] == rows[4][1] == doc and "gizli" not in str(rows)


async def test_feedback_and_search(login, contracts_for, runner):
    c = await login()
    doc = await contracts_for(c.user)
    chat = await new_chat(c, doc)
    async with runner(answered(doc)):
        message = (await events(c, await ask(c, chat, "Titanyum parçaların TESLİM süresi")))[-1][1]
    for value in (1, -1, 0):
        assert (await c.post(f"/api/messages/{message['id']}/feedback", json={"value": value})).status_code == 204
    assert (await c.post(f"/api/messages/{message['id']}/feedback", json={"value": 5})).status_code == 422
    found = (await c.get("/api/search", params={"q": "teslim suresi"})).json()  # Türkçe karakter ve büyük harf önemsiz
    assert [x["id"] for x in found["chats"]] == [chat]
    assert [d["id"] for d in (await c.get("/api/search", params={"q": "karayel"})).json()["documents"]] == [str(doc)]


async def test_chat_documents_can_be_changed(login, contracts_for):
    c = await login()
    a, b = await contracts_for(c.user), await contracts_for(c.user, "Ek.pdf")
    chat = await new_chat(c, a)
    assert (await c.put(f"/api/chats/{chat}/documents", json={"document_ids": [str(b)]})).status_code == 204
    assert [d["id"] for d in (await c.get(f"/api/chats/{chat}")).json()["documents"]] == [str(b)]


async def test_shared_documents_do_not_push_own_documents_out_of_the_list(login, monkeypatch):
    """Liste sınırlıdır; ortak belgeler çoğalınca kullanıcının kendi belgesi kaybolmaz."""
    monkeypatch.setattr("app.api.documents.LIST_LIMIT", 2)
    c, other = await login(), await login()
    mine = (await c.post("/api/documents", files={"file": ("benim.png", png(17), "image/png")})).json()["id"]
    for i in (18, 19, 20):
        await other.post("/api/documents?shared=true", files={"file": (f"ortak{i}.png", png(i), "image/png")})
    listed = (await c.get("/api/documents")).json()
    assert len(listed) == 2 and mine in {d["id"] for d in listed}
    assert [d["name"] for d in listed] == ["ortak20.png", "benim.png"]  # sıra yine en yeniden eskiye


async def test_failed_document_can_be_uploaded_again(login, worker_db):
    c = await login()
    first = (await c.post("/api/documents", files={"file": ("a.png", png(11), "image/png")})).json()["id"]
    async with worker_db.tx() as conn:
        await conn.execute("UPDATE documents SET status = 'error', error = 'okunamadı' WHERE id = %s", (first,))
    again = await c.post("/api/documents", files={"file": ("a.png", png(11), "image/png")})
    assert again.status_code == 201 and again.json()["status"] == "queued" and again.json()["id"] != first


async def test_partly_unreadable_chat_is_answered_with_a_note(login, contracts_for, runner, worker_db):
    c = await login()
    good = await contracts_for(c.user)
    bad = (await c.post("/api/documents", files={"file": ("bozuk.png", png(12), "image/png")})).json()["id"]
    async with worker_db.tx() as conn:
        await conn.execute("UPDATE documents SET status = 'error', error = 'okunamadı' WHERE id = %s", (bad,))
    async with runner(answered(good)):
        got = await events(c, await ask(c, await new_chat(c, good, bad)))
    assert got[-1][0] == "result" and got[-1][1]["content"]["unread_documents"] == ["bozuk.png"]


async def _unread_page(worker_db, doc):
    async with worker_db.tx() as conn:
        await conn.execute("UPDATE documents SET status = 'ready' WHERE id = %s", (doc,))
        await conn.execute("INSERT INTO pages (document_id, number, text, method, low_quality) VALUES (%s, 1, 'x', 'ocr', true), (%s, 2, 'x', 'ocr', false)", (doc, doc))
        await conn.execute("UPDATE ingestion_jobs SET status = 'done' WHERE document_id = %s", (doc,))


async def test_pages_that_could_not_be_read_are_reported(login, contracts_for, runner, worker_db):
    """Kötü okunan sayfa sessizce geçilirse "belgelerinde yok" cevabı yanlış olabilir."""
    c = await login()
    good = await contracts_for(c.user)
    bad = (await c.post("/api/documents", files={"file": ("silik.png", png(15), "image/png")})).json()["id"]
    await _unread_page(worker_db, bad)
    listed = {d["id"]: d["unread_pages"] for d in (await c.get("/api/documents")).json()}
    assert listed[bad] == 1 and listed[str(good)] == 0
    async with runner(answered(good)):
        got = await events(c, await ask(c, await new_chat(c, good, bad)))
        wide = await events(c, await ask(c, await new_chat(c, good), wide=True))
        clean = await events(c, await ask(c, await new_chat(c, good)))
    assert got[-1][1]["content"]["partly_read_documents"] == ["silik.png"] == wide[-1][1]["content"]["partly_read_documents"]
    assert "partly_read_documents" not in clean[-1][1]["content"]


async def test_uploading_a_badly_read_document_again_reads_it_again(login, worker_db):
    """Görsel model o sırada çalışmıyor olabilir; aynı dosyayı yeniden yüklemek belgeyi bir kez daha işler."""
    c = await login()

    async def upload():
        return await c.post("/api/documents", files={"file": ("silik.png", png(16), "image/png")})

    async def waiting():
        async with worker_db.tx() as conn:
            return (await (await conn.execute("SELECT count(*) FROM ingestion_jobs WHERE document_id = %s AND status = 'queued'", (doc,))).fetchone())[0]

    doc = (await upload()).json()["id"]
    await _unread_page(worker_db, doc)
    assert (await upload()).json()["id"] == doc and await waiting() == 1
    await upload()
    assert await waiting() == 1  # sıradayken ikinci kez eklenmez


async def test_wide_answer_names_the_documents_still_being_processed(login, contracts_for, runner):
    """İşlenmekte olan belge aranamaz; "belgelerinde yok" denirse bunun nedeni belgenin sırada olması olabilir."""
    c, other = await login(), await login()
    good = await contracts_for(c.user)
    await c.post("/api/documents", files={"file": ("sırada.png", png(13), "image/png")})
    await other.post("/api/documents", files={"file": ("baskasinin.png", png(14), "image/png")})
    async with runner(answered(good)):
        wide = await events(c, await ask(c, await new_chat(c, good), wide=True))
        narrow = await events(c, await ask(c, await new_chat(c, good)))
    assert wide[-1][1]["content"]["pending_documents"] == ["sırada.png"]
    assert "pending_documents" not in narrow[-1][1]["content"]


async def test_edited_question_replaces_the_old_turn(login, contracts_for, runner):
    c = await login()
    doc = await contracts_for(c.user)
    chat = await new_chat(c, doc)
    async with runner(answered(doc)) as r:
        first = await ask(c, chat, "eski soru")
        await events(c, first)
        await events(c, await ask(c, chat, "yeni soru", replaces=first))
    detail = (await c.get(f"/api/chats/{chat}")).json()
    assert [m["content"].get("text") for m in detail["messages"]] == ["yeni soru", None] and detail["title"] == "yeni soru"
    assert r.standard.calls[1][1] == []  # eski tur geçmişe de girmez


async def test_waiting_questions_are_limited(login, contracts_for):
    c = await login()
    chat = await new_chat(c, await contracts_for(c.user))
    for _ in range(20):
        await ask(c, chat)
    assert (await c.post(f"/api/chats/{chat}/questions", json={"text": "bir tane daha"})).status_code == 429


async def test_stopping_closes_the_open_model_request(settings):
    """Gerçek istemciyle: soru durunca modele açık istek de kapanır, model boşa üretmez."""
    from app.answer.schema import Answer
    from app.clients.llm import LLM

    opened, closed = asyncio.Event(), asyncio.Event()

    async def model(reader, writer):
        await reader.readuntil(b"\r\n\r\n")
        opened.set()
        while await reader.read(65536):
            pass
        closed.set()
        writer.close()

    async with await asyncio.start_server(model, "127.0.0.1", 0) as server, httpx.AsyncClient() as http:
        address = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1"
        llm = LLM(settings.model_copy(update={"llm_base_url": address, "helper_base_url": address}), http)
        task = asyncio.create_task(llm.structured([{"role": "user", "content": "soru"}], Answer, pool="chat"))
        await asyncio.wait_for(opened.wait(), 5)
        task.cancel()
        await asyncio.wait_for(closed.wait(), 2)


async def test_question_remembers_the_documents_added_with_it(login, contracts_for):
    """Ek, gönderilince sorunun üstünde görünür; sonraki soruda yeniden görünmez ama sohbette kalır."""
    c, other = await login(), await login()
    mine, second = await contracts_for(c.user), await contracts_for(c.user, "Poyraz.pdf")
    outside, hidden = await contracts_for(c.user, "Sohbette_yok.pdf"), await contracts_for(other.user, "Gizli.pdf")
    chat = await new_chat(c, mine, second)
    await ask(c, chat, documents=[str(d) for d in (second, hidden, outside, mine)])
    await ask(c, chat, "Garanti?")
    detail = (await c.get(f"/api/chats/{chat}")).json()
    assert [m["content"]["documents"] for m in detail["messages"]] == [
        [{"id": str(second), "name": "Poyraz.pdf"}, {"id": str(mine), "name": "Karayel_Sozlesmesi.pdf"}], []]
    assert len(detail["documents"]) == 2
