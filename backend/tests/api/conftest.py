import asyncio
import io
import uuid
from contextlib import asynccontextmanager

import httpx
import psycopg
import pytest
import uvicorn
from PIL import Image

from app.api.main import create_app
from app.config import Settings
from app.db import Database
from app.runner import Runner
from app.users import create_user
from tests.conftest import role_url
from tests.retrieval.conftest import *  # noqa: F403  aynı sahte arama ortamı

PASSWORD = "deneme-parolasi-1"  # yalnızca bu testin veritabanında


@pytest.fixture
def settings(tmp_path):
    return Settings(files_dir=tmp_path)


@pytest.fixture
async def app(db, settings):
    app = create_app(settings, db)
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture
async def client(app):
    """Her çağrı ayrı bir tarayıcıdır."""
    opened = []

    def make() -> httpx.AsyncClient:
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://belge.test")
        opened.append(c)
        return c

    yield make
    for c in opened:
        await c.aclose()


@pytest.fixture
def account(admin_url):
    def make(display_name="Ayşe Yılmaz") -> tuple[uuid.UUID, str]:
        username = f"k{uuid.uuid4().hex[:10]}"
        with psycopg.connect(admin_url, autocommit=True) as c:
            return create_user(c, username, display_name, PASSWORD), username
    return make


@pytest.fixture
def login(client, account):
    """Giriş yapmış yeni bir kullanıcı."""
    async def go(display_name="Ayşe Yılmaz") -> httpx.AsyncClient:
        user, username = account(display_name)
        c = client()
        r = await c.post("/api/login", json={"username": username, "password": PASSWORD})
        assert r.status_code == 200, r.text
        c.user = user
        return c
    return go


def png(color=0) -> bytes:
    out = io.BytesIO()
    Image.new("L", (40 + color, 40), color).save(out, "PNG")
    return out.getvalue()


@pytest.fixture
async def runner_db(admin_url):
    database = Database(role_url(admin_url, "runner"), max_size=12)
    await database.open()
    yield database
    await database.close()


class Script:
    """Sahte cevaplayıcı: verilen fonksiyonu çalıştırır, çağrıları saklar."""

    def __init__(self, work):
        self.work, self.calls = work, []

    async def answer(self, question, history, scope, emit):
        self.calls.append((question, history, scope))
        return await self.work(question, history, scope, emit)


@pytest.fixture
def runner(runner_db, settings, rag):
    """İki kipin de sahte olduğu işleyici. running(): arka planda çalıştırır."""
    @asynccontextmanager
    async def running(standard=None, agent=None, **options):
        r = Runner(runner_db, settings, rag, Script(standard), Script(agent), **{"poll": 0.1, "heartbeat": 0.1, "max_silence": 30, "drain": 0.2, **options})
        task = asyncio.create_task(r.serve())
        try:
            yield r
        finally:
            r.stop()
            await asyncio.wait_for(task, 5)
    return running


@pytest.fixture
async def live(app):
    """Bağlantı kopması gibi durumlar için gerçek sunucu."""
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning", lifespan="off"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    await task


@pytest.fixture
def contracts_for(add):
    async def go(user, name="Karayel_Sozlesmesi.pdf"):
        return await add(user, name, KARAYEL)  # noqa: F405
    return go


@pytest.fixture(autouse=True)
def empty_queues(admin_url):
    """Bekleyen soru ve belge başka testin işleyicisine düşmesin."""
    yield
    with psycopg.connect(admin_url, autocommit=True) as c:
        c.execute("DELETE FROM documents WHERE index_profile IS NULL")
        c.execute("UPDATE runs SET status = 'cancelled' WHERE status IN ('queued', 'running')")
