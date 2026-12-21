import os
import subprocess
import time
import uuid
from pathlib import Path

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[2]
CONTAINER = "belge-analiz-test-db"
PASSWORDS = {"app": "test-app", "runner": "test-runner", "worker": "test-worker"}


def _admin_url() -> str:
    """Testler için ayrı bir Postgres kapsayıcısı; açık kalır ki sonraki koşu hızlı olsun."""
    if url := os.environ.get("TEST_POSTGRES_URL"):
        return url
    running = subprocess.run(["docker", "ps", "-q", "-f", f"name=^{CONTAINER}$"], capture_output=True, text=True)
    if not running.stdout.strip():
        subprocess.run(
            ["docker", "run", "-d", "--rm", "--name", CONTAINER, "-e", "POSTGRES_PASSWORD=test",
             "-p", "127.0.0.1:55432:5432", "--tmpfs", "/var/lib/postgresql", "pgvector/pgvector:pg18"],
            check=True, capture_output=True,
        )
    return "postgresql://postgres:test@127.0.0.1:55432/postgres"


@pytest.fixture(scope="session")
def admin_url():
    from app.migrate import migrate

    base = _admin_url()
    for _ in range(60):
        try:
            with psycopg.connect(base, autocommit=True) as c:
                name = f"test_{uuid.uuid4().hex[:10]}"
                c.execute(f"CREATE DATABASE {name}")
            break
        except psycopg.OperationalError:
            time.sleep(0.5)
    url = base.rsplit("/", 1)[0] + "/" + name
    migrate(url, PASSWORDS)
    yield url
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f"DROP DATABASE {name} WITH (FORCE)")


def role_url(admin_url: str, role: str) -> str:
    host = admin_url.split("@", 1)[1]
    return f"postgresql://{role}:{PASSWORDS[role]}@{host}"


@pytest.fixture(scope="session")
async def db(admin_url):
    from app.db import Database

    database = Database(role_url(admin_url, "app"))
    await database.open()
    yield database
    await database.close()


@pytest.fixture(scope="session")
async def worker_db(admin_url):
    from app.db import Database

    database = Database(role_url(admin_url, "worker"))
    await database.open()
    yield database
    await database.close()


@pytest.fixture
def make_user(admin_url):
    def make(name: str | None = None) -> uuid.UUID:
        with psycopg.connect(admin_url, autocommit=True) as c:
            return c.execute(
                "INSERT INTO users (username, display_name, password_hash) VALUES (%s, %s, 'x') RETURNING id",
                (uuid.uuid4().hex, name or "Deneme Kullanıcısı"),
            ).fetchone()[0]

    return make


@pytest.fixture
def two_users(make_user):
    return make_user("Birinci"), make_user("İkinci")
