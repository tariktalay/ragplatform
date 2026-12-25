"""Test belgelerini gerçek sisteme yükler, işlenmesini bekler ve çıkan metni kaynağıyla karşılaştırır.

    docker compose run --rm evaluation python -m evaluation.load
"""

import asyncio
import json
import os
import re
import time
from typing import Literal
from uuid import UUID

import psycopg

from app.config import Settings, get_settings
from app.db import Database
from app.ingest.accept import accept, create_document
from app.ingest.worker import original_path
from app.text.turkish import fold
from evaluation.questions import DOCS

TRUTH = json.loads((DOCS.parent / "ground_truth.json").read_text(encoding="utf-8"))
USER = "olcum"
USERS = {"real": "gercek", "shared": "gercek_soran"}  # öteki kümeler USER ile sorulur


def evaluation_user(name: str = USER) -> UUID:
    with psycopg.connect(os.environ["ADMIN_DATABASE_URL"], autocommit=True) as c:
        c.execute("INSERT INTO users (username, display_name, password_hash) VALUES (%s, 'Ölçüm', '!') "
                  "ON CONFLICT (username) DO NOTHING", (name,))
        return c.execute("SELECT id FROM users WHERE username = %s", (name,)).fetchone()[0]


def _numbers(text: str) -> list[str]:
    return [n.strip(".,:") for n in re.findall(r"%?\d[\d.,:]*", text)]


def page_error(got: str, truth: str, repeated: set[str]) -> tuple[float, int, int]:
    """Harf hatası oranı, kaybolan sayı ve toplam sayı. Sayfa numarası ve yinelenen üst bilgi bilerek alınmaz."""
    from rapidfuzz.distance import Levenshtein

    lines = truth.splitlines()
    kept = [x for i, x in enumerate(lines) if not x.startswith(("Sayfa ", "Page ")) and not (i < 2 and x in repeated)]
    repeated |= set(lines[:1])

    def plain(s: str) -> str:
        return "".join(c for c in fold(s) if c.isalnum() or c == "%")

    found = _numbers(got)
    expected = _numbers("\n".join(kept))
    lost = sum(1 for n in set(expected) if n not in found)
    return Levenshtein.normalized_distance(plain(got), plain("\n".join(kept))), lost, len(set(expected))


async def upload(db: Database, settings: Settings, user: UUID, name: str, data: bytes, visibility: Literal["private", "shared"] = "private") -> UUID:
    file = accept(data, name)
    async with db.user_tx(user) as c:
        document, created = await create_document(c, user, file, visibility)
        if created:
            target = original_path(settings.files_dir, document)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(file.data)
    return document


async def wait_until_read(db: Database, user: UUID) -> int:
    while True:
        async with db.user_tx(user) as c:
            rows = await (await c.execute("SELECT id, status FROM documents")).fetchall()
        if not any(r[1] in ("queued", "processing") for r in rows):
            return len(rows)
        await asyncio.sleep(1)


async def main() -> None:
    settings = get_settings()
    user = evaluation_user()
    db = Database(settings.database_url, max_size=2)
    await db.open()
    started = time.monotonic()
    names = {}
    for path in sorted(DOCS.iterdir()):
        if path.suffix in (".pdf", ".jpg", ".png"):
            names[await upload(db, settings, user, path.name, path.read_bytes())] = path.name
    print(f"{await wait_until_read(db, user)} belge, {time.monotonic() - started:.0f} sn")
    async with db.user_tx(user) as c:
        for document, name in names.items():
            status, chunks = await (await c.execute(
                "SELECT status, (SELECT count(*) FROM chunks WHERE document_id = d.id) FROM documents d WHERE id = %s", (document,))).fetchone()
            pages = await (await c.execute(
                "SELECT text, method, confidence FROM pages WHERE document_id = %s ORDER BY number", (document,))).fetchall()
            repeated: set[str] = set()
            errors = [page_error(p[0], t, repeated) for p, t in zip(pages, TRUTH[name])]
            print(f"{name:42} {status:6} {len(pages):3} sayfa {chunks:4} parça  {'/'.join(sorted({p[1] for p in pages})):7}"
                  f" harf hatası %{100 * sum(e[0] for e in errors) / max(len(errors), 1):.1f}"
                  f"  kaybolan sayı {sum(e[1] for e in errors)}/{sum(e[2] for e in errors)}")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
