import httpx

from app.config import Settings

BATCH = 32


class RerankUnavailable(Exception):
    pass


class Reranker:
    """TEI'nin kendi biçimini ve vLLM, Jina, Cohere'in kullandığı /v1/rerank biçimini konuşur."""

    def __init__(self, settings: Settings, http: httpx.AsyncClient):
        self._http = http
        self._v1 = settings.rerank_format == "v1"
        self._model = settings.rerank_model
        self._url = settings.rerank_base_url.rstrip("/") + "/rerank"
        self._headers = {"Authorization": f"Bearer {settings.rerank_api_key}"} if settings.rerank_api_key else {}

    async def rerank(self, query: str, texts: list[str]) -> list[float]:
        scores: list[float] = []
        for i in range(0, len(texts), BATCH):
            scores += await self._batch(query, texts[i:i + BATCH])
        return scores

    async def _batch(self, query: str, texts: list[str]) -> list[float]:
        if self._v1:
            body = {"model": self._model, "query": query, "documents": texts, "top_n": len(texts)}
        else:
            body = {"query": query, "texts": texts, "truncate": True}
        try:
            response = await self._http.post(self._url, json=body, headers=self._headers, timeout=60)
            response.raise_for_status()
            data = response.json()
            by_index = {r["index"]: float(r["relevance_score"]) for r in data["results"]} if self._v1 \
                else {r["index"]: float(r["score"]) for r in data}
            return [by_index[i] for i in range(len(texts))]
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
            raise RerankUnavailable(type(e).__name__) from e
