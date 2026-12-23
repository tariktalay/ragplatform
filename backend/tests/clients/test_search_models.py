import json

import httpx
import pytest

from app.clients.embed import Embedder, EmbeddingModelChanged, check_embedding_model
from app.clients.rerank import Reranker, RerankUnavailable
from app.config import Settings


def http(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_embeddings_keep_input_order_across_batches():
    async def handler(request):
        texts = json.loads(request.content)["input"]
        assert len(texts) <= 32
        data = [{"object": "embedding", "index": i, "embedding": [float(t)]} for i, t in enumerate(texts)]
        return httpx.Response(200, json={"object": "list", "model": "m", "data": data[::-1], "usage": {"prompt_tokens": 1, "total_tokens": 1}})

    vectors = await Embedder(Settings(), http(handler)).embed([str(i) for i in range(70)])
    assert vectors == [[float(i)] for i in range(70)]


async def test_both_rerank_formats_return_scores_in_input_order():
    scores = {"a": 0.1, "b": 0.9, "c": 0.5}
    bodies = []

    async def tei(request):
        bodies.append(json.loads(request.content))
        ranked = sorted(enumerate(bodies[-1]["texts"]), key=lambda x: -scores[x[1]])
        return httpx.Response(200, json=[{"index": i, "score": scores[t]} for i, t in ranked])

    async def v1(request):
        bodies.append(json.loads(request.content))
        ranked = sorted(enumerate(bodies[-1]["documents"]), key=lambda x: -scores[x[1]])
        return httpx.Response(200, json={"results": [{"index": i, "relevance_score": scores[t]} for i, t in ranked]})

    texts = ["a", "b", "c"]
    one = await Reranker(Settings(rerank_format="tei"), http(tei)).rerank("s", texts)
    two = await Reranker(Settings(rerank_format="v1", rerank_model="m"), http(v1)).rerank("s", texts)
    assert one == two == [0.1, 0.9, 0.5]
    assert {"query", "texts"} <= bodies[0].keys()
    assert bodies[1] == {"model": "m", "query": "s", "documents": texts, "top_n": 3}


@pytest.mark.parametrize("response", [httpx.ConnectError("yok"), httpx.Response(500, text="x"), httpx.Response(200, json=[{"index": 0}])])
async def test_broken_reranker_is_reported_not_guessed(response):
    async def handler(request):
        if isinstance(response, Exception):
            raise response
        return response

    with pytest.raises(RerankUnavailable):
        await Reranker(Settings(), http(handler)).rerank("s", ["a", "b"])


async def test_changed_embedding_model_stops_the_service(db, worker_db):
    async with worker_db.tx() as c:
        await c.execute("INSERT INTO app_meta VALUES ('embedding', 'eski-model|1024') ON CONFLICT (key) DO UPDATE SET value = excluded.value")
    async with db.tx() as c:
        await check_embedding_model(c, Settings(embed_model="eski-model"))
        for changed in (Settings(embed_model="yeni-model"), Settings(embed_model="eski-model", embed_dim=768)):
            with pytest.raises(EmbeddingModelChanged, match="docker compose run --rm worker python -m app.ingest.reindex --all"):
                await check_embedding_model(c, changed)
    async with worker_db.tx() as c:
        await c.execute("UPDATE app_meta SET value = 'BAAI/bge-m3|1024' WHERE key = 'embedding'")
