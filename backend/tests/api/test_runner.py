import asyncio

import psycopg

from app.answer.schema import ImageAnswer, Result, ShownSentence
from tests.api.test_flow import answered, ask, events, new_chat, place


async def status(db, user, run) -> tuple[str, str | None]:
    async with db.user_tx(user) as c:
        return await (await c.execute("SELECT status, error FROM runs WHERE id = %s", (run,))).fetchone()


async def until(condition, seconds=5):
    async with asyncio.timeout(seconds):
        while not await condition():
            await asyncio.sleep(0.03)


async def test_two_copies_never_take_the_same_question(login, contracts_for, runner):
    c = await login()
    doc = await contracts_for(c.user)
    chats = [await new_chat(c, doc) for _ in range(12)]
    async with runner(answered(doc)) as a, runner(answered(doc)) as b:
        runs = [await ask(c, chat, f"soru {i}") for i, chat in enumerate(chats)]
        for run in runs:
            assert (await events(c, run))[-1][0] == "result"
    asked = [q for r in (a, b) for q, *_ in r.standard.calls]
    assert sorted(asked) == sorted(f"soru {i}" for i in range(12))


async def test_agents_do_not_hold_up_standard_questions(login, contracts_for, runner):
    """Dört ayrı kullanıcının ajan sorusu sürerken standart soru beklemez."""
    async def forever(*_):
        await asyncio.sleep(30)

    people = [await login() for _ in range(5)]
    docs = [await contracts_for(p.user) for p in people]
    async with runner(answered(docs[4]), forever) as r:
        agent_runs = [await ask(p, await new_chat(p, d), agent=True) for p, d in zip(people[:4], docs)]
        await until(lambda: _done(len(r.agent.calls) == 4))
        assert (await events(people[4], await ask(people[4], await new_chat(people[4], docs[4]))))[-1][0] == "result"
        for p, run in zip(people, agent_runs):
            await p.delete(f"/api/runs/{run}")


async def _done(value):
    return value


async def test_one_agent_run_at_a_time_per_user(login, contracts_for, runner):
    running, most = 0, 0

    async def agent(question, history, scope, emit):
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.15)
        running -= 1
        return Result("not_found", question)

    c = await login()
    doc = await contracts_for(c.user)
    async with runner(None, agent), runner(None, agent):  # iki kopya aynı anda da olsa
        runs = [await ask(c, await new_chat(c, doc), agent=True) for _ in range(4)]
        for run in runs:
            assert (await events(c, run))[-1][0] == "result"
    assert most == 1


async def test_questions_in_one_chat_run_in_order(login, contracts_for, runner):
    async def slow(question, history, scope, emit):
        await asyncio.sleep(0.1)
        return Result("answered", question, [ShownSentence(f"{question} cevabı", [place(None)])])

    c = await login()
    chat = await new_chat(c, await contracts_for(c.user))
    async with runner(slow) as r:
        runs = [await ask(c, chat, f"soru {i}") for i in range(3)]
        for run in runs:
            await events(c, run)
    assert [[t.question for t in h] for _, h, _ in r.standard.calls] == [[], ["soru 0"], ["soru 0", "soru 1"]]


async def test_silent_run_is_failed_and_not_repeated(login, contracts_for, runner, runner_db, admin_url):
    c = await login()
    chat = await new_chat(c, await contracts_for(c.user))
    run = await ask(c, chat)
    with psycopg.connect(admin_url, autocommit=True) as conn:  # başka bir kopya aldı ve sustu
        conn.execute("UPDATE runs SET status = 'running', started_at = now(), heartbeat_at = now() - interval '40 seconds' WHERE id = %s", (run,))
    async with runner(answered(None)) as r:
        await until(lambda: _is(runner_db, c.user, run, ("error", "interrupted")))
        assert (await events(c, run))[-1][:2] == ("error", {"code": "interrupted"})
        await asyncio.sleep(0.3)
        assert r.standard.calls == []


async def _is(db, user, run, expected):
    return await status(db, user, run) == expected


async def test_long_run_keeps_its_heartbeat(login, contracts_for, runner, runner_db):
    async def slow(question, *_):
        await asyncio.sleep(1)
        return Result("not_found", question)

    c = await login()
    run = None
    async with runner(slow, max_silence=0.5):
        run = await ask(c, await new_chat(c, await contracts_for(c.user)))
        assert (await events(c, run))[-1][0] == "result"


async def test_shutdown_marks_unfinished_runs(login, contracts_for, runner, runner_db):
    async def forever(*_):
        await asyncio.sleep(30)

    c = await login()
    async with runner(forever) as r:
        run = await ask(c, await new_chat(c, await contracts_for(c.user)))
        await until(lambda: _done(bool(r.standard.calls)))
    assert await status(runner_db, c.user, run) == ("error", "interrupted")


async def test_unexpected_error_is_reported_without_details(login, contracts_for, runner, caplog):
    async def broken(question, *_):
        raise RuntimeError(f"iç ayrıntı: {question}")

    c = await login()
    async with runner(broken):
        got = await events(c, await ask(c, await new_chat(c, await contracts_for(c.user)), "gizli soru"))
    assert got[-1][:2] == ("error", {"code": "internal"})
    assert "gizli soru" not in caplog.text and "RuntimeError" in caplog.text  # günlüğe içerik yazılmaz


async def test_model_failure_is_kept_in_the_chat(login, contracts_for, runner, runner_db):
    c = await login()
    doc = await contracts_for(c.user)
    chat = await new_chat(c, doc)

    async def down(question, *_):
        return Result("error", question, error="model_unavailable", nearest=[place(doc)])

    async with runner(down):
        run = await ask(c, chat)
        got = await events(c, run)
    assert got[-1][0] == "result" and got[-1][1]["content"]["error"] == "model_unavailable"
    assert await status(runner_db, c.user, run) == ("error", "model_unavailable")


async def test_changed_embedding_model_stops_the_search(login, contracts_for, runner, admin_url):
    c = await login()
    chat = await new_chat(c, await contracts_for(c.user))
    with psycopg.connect(admin_url, autocommit=True) as conn:
        old = conn.execute("SELECT value FROM app_meta WHERE key = 'embedding'").fetchone()
        conn.execute("INSERT INTO app_meta VALUES ('embedding', 'baska') ON CONFLICT (key) DO UPDATE SET value = excluded.value")
        try:
            async with runner(answered(None)) as r:
                assert (await events(c, await ask(c, chat)))[-1][:2] == ("error", {"code": "reindex_needed"}) and r.standard.calls == []
        finally:
            conn.execute("DELETE FROM app_meta WHERE key = 'embedding'")
            if old:
                conn.execute("INSERT INTO app_meta VALUES ('embedding', %s)", old)


async def test_runner_sees_nothing_without_taking_a_question(runner_db, login, contracts_for):
    c = await login()
    await contracts_for(c.user)
    async with runner_db.tx() as conn:
        for table in ("documents", "chunks", "messages", "runs"):
            assert (await (await conn.execute(f"SELECT count(*) FROM {table}")).fetchone())[0] == 0


async def test_steps_never_carry_unverified_text(login, contracts_for, make_retriever, rag, runner_db, settings):
    """Gerçek cevaplayıcıyla: elenen cümle ne adımlarda ne kayıtta görünür."""
    from app.answer.standard import Answerer
    from app.retrieval.query_prep import QueryPreparer
    from app.runner import Runner
    from tests.answer.test_standard import PREP, QUOTE, answer, judged
    from tests.fakes import FakeLLM

    c = await login()
    chat = await new_chat(c, await contracts_for(c.user))
    wrong = ("Uydurma cümle 45 gündür.", "K1", QUOTE)
    llm = FakeLLM(PREP, answer(("Teslim süresi 30 gündür.", "K1", QUOTE), wrong), judged(True), answer(wrong))
    retriever = make_retriever(query_prep="always", answer_threshold=0.0)
    r = Runner(runner_db, settings, rag, Answerer(retriever, QueryPreparer(llm, retriever.cfg), llm), None, poll=0.1)
    task = asyncio.create_task(r.serve())
    try:
        got = await events(c, await ask(c, chat, PREP["question"]))
    finally:
        r.stop()
        await task
    assert got[-1][0] == "result" and "Uydurma" not in str(got) and "Uydurma" not in (await c.get(f"/api/chats/{chat}")).text


async def test_small_talk_is_stored_but_not_remembered_as_a_question(login, contracts_for, runner):
    """"Merhaba" sonraki soruyu takip sorusu yapmaz; yoksa her soru önce geçmişle birleştirilirdi."""
    async def reply(question, history, scope, emit):
        if question == "Merhaba":
            return Result("chat", question, talk="greeting", reply="Merhaba!")
        return Result("answered", question, [ShownSentence("cevap", [place(None)])])

    c = await login()
    chat = await new_chat(c, await contracts_for(c.user))
    async with runner(reply) as r:
        kind, message, *_ = (await events(c, await ask(c, chat, "Merhaba")))[-1]
        assert kind == "result" and (message["content"]["status"], message["content"]["reply"]) == ("chat", "Merhaba!")
        await events(c, await ask(c, chat, "soru 1"))
        await events(c, await ask(c, chat, "soru 2"))
    assert [[t.question for t in h] for _, h, _ in r.standard.calls] == [[], [], ["soru 1"]]


async def test_answer_from_an_image_is_stored_and_remembered(login, contracts_for, runner, admin_url):
    """Takip sorusu resimden gelen cevabı da bilir. Bakılan resim için "okunamayan sayfası var" notu düşülmez."""
    async def reply(question, history, scope, emit):
        return Result("image", question, image=ImageAnswer("Kapakta bir raket var.", ["Karayel_Sozlesmesi.pdf"]))

    c = await login()
    doc = await contracts_for(c.user)
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute("UPDATE pages SET low_quality = true WHERE document_id = %s AND number = 1", (doc,))
    chat = await new_chat(c, doc)
    async with runner(reply) as r:
        kind, message, *_ = (await events(c, await ask(c, chat, "Resimde ne var?")))[-1]
        await events(c, await ask(c, chat, "Rengi ne?"))
    content = message["content"]
    assert kind == "result" and content["status"] == "image" and "partly_read_documents" not in content
    assert content["image"] == {"text": "Kapakta bir raket var.", "documents": ["Karayel_Sozlesmesi.pdf"]}
    assert [(t.question, t.answer) for t in r.standard.calls[1][1]] == [("Resimde ne var?", "Kapakta bir raket var.")]
