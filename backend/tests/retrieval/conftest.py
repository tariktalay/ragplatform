import math
import re
import uuid
import zlib

import pytest

from app.config import Settings
from app.ingest.accept import Accepted, create_document
from app.ingest.chunker import chunk
from app.ingest.parser import Block, ParsedDocument, ParsedPage, Span
from app.ingest.worker import Job, Worker
from app.rag_config import load_rag_config
from app.retrieval.core import Retriever, Scope
from app.text.turkish import fold
from tests.conftest import ROOT


def trigram_vector(text: str) -> list[float]:
    """Sabit sahte vektör: ortak harf üçlüsü çoksa yakın."""
    v = [0.0] * 1024
    for word in re.findall(r"\w+", fold(text)):
        padded = f" {word} "
        for i in range(len(padded) - 2):
            v[zlib.crc32(padded[i:i + 3].encode()) % 1024] += 1
    norm = math.sqrt(sum(x * x for x in v)) or 1
    return [x / norm for x in v]


class FakeEmbedder:
    async def embed(self, texts):
        return [trigram_vector(t) for t in texts]


class FakeReranker:
    down = False

    async def rerank(self, query, texts):
        from app.clients.rerank import RerankUnavailable
        if self.down:
            raise RerankUnavailable("kapalı")
        q = trigram_vector(query)
        return [sum(a * b for a, b in zip(q, trigram_vector(t))) for t in texts]


@pytest.fixture(scope="session")
def rag():
    return load_rag_config(ROOT / "config/rag.toml")


@pytest.fixture
def reranker():
    return FakeReranker()


@pytest.fixture
def make_retriever(db, rag, reranker):
    def make(**changes):
        cfg = rag.model_copy(update={"retrieval": rag.retrieval.model_copy(update=changes)})
        return Retriever(db, cfg.retrieval, FakeEmbedder(), reranker)
    return make


@pytest.fixture
def retriever(make_retriever):
    return make_retriever()


def text_block(text, heading, page=1):
    return Block("text", text, page, [Span(0, len(text), page, (0.1, 0.1, 0.9, 0.2))], [heading])


@pytest.fixture
def add(db, worker_db, rag, tmp_path):
    """Belgeyi gerçek kayıt yolundan geçirir; yalnızca ayrıştırma ve model sahtedir."""
    async def go(user, name, sections, visibility="private", mime="application/pdf"):
        blocks = [text_block(t, h, p) for h, t, p in sections]
        doc = ParsedDocument([ParsedPage(n, "\n".join(b.text for b in blocks if b.page == n), "text")
                              for n in range(1, max(b.page for b in blocks) + 1)], blocks)
        async with db.user_tx(user) as c:
            doc_id, _ = await create_document(c, user, Accepted(name, mime, uuid.uuid4().hex, 1, b""), visibility)
        async with worker_db.tx() as c:
            job = (await (await c.execute(
                "UPDATE ingestion_jobs SET status='running' WHERE document_id=%s RETURNING id", (doc_id,))).fetchone())[0]
        worker = Worker(worker_db, Settings(files_dir=tmp_path), rag, None, None, None, None)
        chunks = chunk(doc, rag.chunking, name, lambda t: len(t.split()))
        vectors = await FakeEmbedder().embed([f"{c.prefix}\n{c.text}" for c in chunks])
        await worker._save(Job(job, doc_id, 1), doc, chunks, vectors)
        return doc_id
    return go


@pytest.fixture
def chat(db):
    async def go(user, *documents):
        async with db.user_tx(user) as c:
            conv = (await (await c.execute("INSERT INTO conversations (user_id, title) VALUES (%s, 't') RETURNING id", (user,))).fetchone())[0]
            for d in documents:
                await c.execute("INSERT INTO conversation_documents (conversation_id, document_id, user_id) VALUES (%s,%s,%s)", (conv, d, user))
        return Scope(user, conv, False)
    return go


KARAYEL = [("Madde 1: Taraflar", "Bu sözleşme Alıcı ile Yüklenici arasında imzalanmıştır.", 1),
           ("Madde 4: Bedel", "Birim fiyat 1.250,50 TL olarak belirlenmiştir.", 2),
           ("Madde 6: Teslim", "Teslim süresi, sipariş onayından itibaren 30 gündür.", 4),
           ("Madde 7: Ceza", "Gecikme hâlinde her gün için ceza uygulanır.", 4),
           ("Madde 9: Garanti", "Garanti süresi 24 aydır.", 5)]
POYRAZ = [("Madde 6: Teslim", "Teslim süresi, avans ödemesinden itibaren 45 gündür.", 1),
          ("Madde 8: Garanti", "Garanti süresi 18 aydır.", 2)]


@pytest.fixture
async def contracts(add, chat, make_user):
    user = make_user()
    k = await add(user, "Karayel_Sozlesmesi.pdf", KARAYEL)
    p = await add(user, "Poyraz_Sozlesmesi.pdf", POYRAZ)
    return user, k, p, await chat(user, k, p)
