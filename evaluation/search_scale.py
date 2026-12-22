"""Belge sayısı arttıkça arama ne kadar yavaşlıyor? Yalnızca testlerin geçici Postgres'ini kullanır, dil modeli çağırmaz.

    PYTHONPATH=backend uv run --project backend python -m evaluation.search_scale

Metinler test belgelerinin sözcüklerinden rastgele kurulur, vektörler rastgeledir: isabeti değil, yalnızca süreyi ölçer.
Yeniden sıralama süreye dahil değildir; o adım belge sayısından bağımsız olarak hep 30 adaya bakar.
"""

import asyncio
import json
import random
import time
import uuid
from pathlib import Path
from statistics import median

import psycopg

from app.db import Database
from app.migrate import migrate
from app.rag_config import load_rag_config
from app.retrieval.core import Retriever, Scope

ROOT = Path(__file__).parent.parent
SERVER = "postgresql://postgres:test@127.0.0.1:55432/"  # backend/tests/conftest.py açar
PASSWORDS = {"app": "test-app", "runner": "test-runner", "worker": "test-worker"}
SIZES, PER_DOCUMENT, POOL = (2_000, 10_000, 30_000), 20, 1_000
QUERIES = ["Karayel sözleşmesinde gecikme cezası ne kadar?", "Yıllık izin kaç gün ve sonraki yıla devrediyor mu?", "Banyo sıcaklığı kaç derece olmalı?"]


def vector() -> list[float]:
    return [random.gauss(0, 1) for _ in range(1024)]


class RandomEmbedder:
    async def embed(self, texts):
        return [vector() for _ in texts]


async def measure(url: str) -> None:
    words = " ".join(p for pages in json.loads((ROOT / "evaluation/ground_truth.json").read_text(encoding="utf-8")).values() for p in pages).split()
    with psycopg.connect(url, autocommit=True) as c:
        user = c.execute("INSERT INTO users (username, display_name, password_hash) VALUES ('a', 'A', 'x') RETURNING id").fetchone()[0]
        c.execute("CREATE UNLOGGED TABLE pool (n int, t text, v vector(1024), a tsvector, b tsvector)")
        with c.cursor().copy("COPY pool (n, t, v) FROM STDIN") as copy:
            for i in range(POOL):
                copy.write_row((i, " ".join(random.choices(words, k=170)), "[" + ",".join(f"{x:.4f}" for x in vector()) + "]"))
        c.execute("UPDATE pool SET a = to_tsvector('turkish', lower(t)), b = to_tsvector('simple', lower(t))")
        db = Database(url.replace("postgres:test@", "app:test-app@"))
        await db.open()
        retriever = Retriever(db, load_rag_config(ROOT / "config/rag.toml").retrieval, RandomEmbedder(), None)
        params, done = retriever._params(Scope(user, None, True)), 0
        print("| Parça | Yaklaşık belge | Tablo boyu | Anlama göre | Kelimeye göre | Toplam |\n|---|---|---|---|---|---|")
        for size in SIZES:
            c.execute("""WITH d AS (INSERT INTO documents (owner_id, visibility, name, mime, sha256, size_bytes, status, lang, page_count)
                    SELECT %s, 'shared', 'Belge_' || g, 'application/pdf', g::text, 1, 'ready', 'tr', 10 FROM generate_series(%s::int, %s::int) g RETURNING id)
                INSERT INTO chunks (document_id, position, kind, page, prefix, text, token_count, embedding, embedding_model, tsv_stem, tsv_plain)
                SELECT d.id, p, 'text', 1, 'Belge', pool.t, 300, pool.v, 'm', pool.a, pool.b
                FROM (SELECT id, row_number() OVER () r FROM d) d CROSS JOIN generate_series(0, %s) p JOIN pool ON pool.n = (d.r * 20 + p) %% %s""",
                      (user, done // PER_DOCUMENT, size // PER_DOCUMENT - 1, PER_DOCUMENT - 1, POOL))
            done = size
            c.execute("VACUUM ANALYZE chunks")
            c.execute("ANALYZE documents")
            by_vector, by_word = [], []
            for repeat in range(3):
                for q in QUERIES:
                    async with db.user_tx(user) as tx:
                        started = time.perf_counter()
                        await retriever._vector_ids(tx, params, vector())
                        middle = time.perf_counter()
                        await retriever._keyword(tx, params, q)
                    if repeat:  # ilk tur veriyi belleğe alır
                        by_vector.append(middle - started)
                        by_word.append(time.perf_counter() - middle)
            a, b, table = median(by_vector), median(by_word), c.execute("SELECT pg_size_pretty(pg_total_relation_size('chunks'))").fetchone()[0]
            print(f"| {size:,} | {size // PER_DOCUMENT:,} | {table} | {a:.2f} sn | {b:.2f} sn | {a + b:.2f} sn |".replace(".", ";").replace(",", ".").replace(";", ","), flush=True)
        await db.close()


async def main() -> None:
    random.seed(1)
    name = f"olcek_{uuid.uuid4().hex[:6]}"
    with psycopg.connect(SERVER + "postgres", autocommit=True) as c:
        c.execute(f"CREATE DATABASE {name}")
    try:
        migrate(SERVER + name, PASSWORDS)
        await measure(SERVER + name)
    finally:
        with psycopg.connect(SERVER + "postgres", autocommit=True) as c:
            c.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")


if __name__ == "__main__":
    asyncio.run(main())
