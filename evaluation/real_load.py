"""Gerçek belgeleri hazırlar ve yükler. Sorular evaluation.answers --split real / shared ile sorulur.

    PYTHONPATH=backend uv run --project backend python -m evaluation.real_load fetch     bilgisayarda: eksik belgeleri adresinden indirir
    ... evaluation python -m evaluation.real_load load                                   kapsayıcıda: tek kullanıcının kişisel belgeleri
    ... evaluation python -m evaluation.real_load load --shared                          ortak belge turu: üç kullanıcı, manifest.json'daki paylaşım

Her dosyanın özeti manifest.json ile karşılaştırılır; tutmazsa iş durur, çünkü beklenen cevaplar o dosyadan okundu.
Kurulum ayrı bir Compose projesidir (evaluation/real/compose.yaml): ortak belgeler eski kümelerin sonucunu değiştirmesin.
"""

import argparse
import asyncio
import hashlib
import os
from datetime import date
from pathlib import Path

import httpx
import psycopg

from app.config import get_settings
from app.db import Database
from evaluation.load import USERS, evaluation_user, upload, wait_until_read
from evaluation.questions import MANIFEST, REAL_DOCS

FILES = MANIFEST["documents"]


def problem(name: str, data: bytes | None) -> str | None:
    """Dosya, cevapların okunduğu dosya değilse nedeni."""
    wanted = FILES[name]["sha256"]
    if data is None:
        return "dosya yok" + (" (önce fetch)" if FILES[name].get("url") else "")
    if wanted is None:
        return "özeti manifest.json'da yazmıyor"
    if hashlib.sha256(data).hexdigest() != wanted:
        return "özeti tutmuyor, içerik değişmiş"
    return None


def read(name: str, folder: Path = REAL_DOCS) -> bytes | None:
    return (folder / name).read_bytes() if (folder / name).exists() else None


def require_files(names: list[str]) -> None:
    if found := [f"{n}: {p}" for n in names if (p := problem(n, read(n)))]:
        raise SystemExit("Yükleme başlamadı.\n" + "\n".join(found))


def fetch(get=None, folder: Path = REAL_DOCS) -> None:
    get = get or (lambda url: httpx.get(url, follow_redirects=True, timeout=120).raise_for_status().content)
    failed = []
    for name, d in FILES.items():
        if not d.get("url"):
            continue
        if problem(name, read(name, folder)) is None:
            print(f"{name}: var")
            continue
        data = get(d["url"])
        if reason := problem(name, data):
            failed.append(f"{name}: {reason} ({d['url']})")
            continue
        (folder / name).write_bytes(data)
        print(f"{name}: indirildi")
    if failed:
        raise SystemExit("\n".join(failed))


async def load(shared: bool) -> None:
    uploads = MANIFEST["shared_round"]["uploads"] if shared else [{"user": USERS["real"], "visibility": "private", "documents": list(FILES)}]
    require_files(sorted({n for u in uploads for n in u["documents"]}))
    settings = get_settings()
    db = Database(settings.database_url, max_size=2)
    await db.open()
    for u in uploads:
        user = evaluation_user(u["user"])
        for name in u["documents"]:
            document = await upload(db, settings, user, name, read(name), u["visibility"])
            if u.get("added"):  # modele giden tarih yükleme günüdür; eski karar bilerek sonradan yüklenmiş gibi yapılır
                with psycopg.connect(os.environ["ADMIN_DATABASE_URL"], autocommit=True) as c:
                    c.execute("UPDATE documents SET created_at = %s WHERE id = %s", (date.fromisoformat(u["added"]), document))
    for name in dict.fromkeys(u["user"] for u in uploads):
        user = evaluation_user(name)
        await wait_until_read(db, user)
        async with db.user_tx(user) as c:
            rows = await (await c.execute(
                """SELECT d.name, d.status, d.visibility, count(p.number), count(*) FILTER (WHERE p.low_quality), string_agg(DISTINCT p.method, '/')
                   FROM documents d LEFT JOIN pages p ON p.document_id = d.id WHERE d.owner_id = %s GROUP BY d.id ORDER BY d.name""", (user,))).fetchall()
        for document, status, visibility, pages, unread, methods in rows:
            print(f"{name:16} {document:42} {status:6} {visibility:8} {pages:3} sayfa, okunamayan {unread}, {methods}")
    await db.close()


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("command", choices=["fetch", "load"])
    args.add_argument("--shared", action="store_true")
    a = args.parse_args()
    fetch() if a.command == "fetch" else asyncio.run(load(a.shared))
