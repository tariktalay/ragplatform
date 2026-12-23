"""Model denetimi, çalışan modeli geçirmeli; bir yeteneği eksik modeli o işin adıyla bildirmeli."""

import json

import httpx
import pytest

from app.config import Settings
from app.rag_config import load_rag_config
from app.text.turkish import fold
from evaluation import fake_llm
from evaluation.model_check import gateway_up, run_checks
from evaluation.questions import DOCS

CFG = load_rag_config(DOCS.parents[1] / "config/rag.toml")


def search_server(path: str, body: dict, size: int, scale: float) -> httpx.Response:
    """Ortak sözcük sayısına bakan arama ve sıralama modeli."""
    def common(a: str, b: str) -> int:
        return len({w[:5] for w in fold(a).split()} & {w[:5] for w in fold(b).split()})

    if path.endswith("/embeddings"):
        words = sorted({w[:5] for t in body["input"] for w in fold(t).split()})
        rows = [[float(any(w[:5] == x for w in fold(t).split())) for x in words] for t in body["input"]]
        return httpx.Response(200, json={"object": "list", "model": "m", "usage": {"prompt_tokens": 1, "total_tokens": 1}, "data": [
            {"object": "embedding", "index": i, "embedding": (r + [0.0] * size)[:size]} for i, r in enumerate(rows)]})
    return httpx.Response(200, json=[{"index": i, "score": scale * common(body["query"], t)} for i, t in enumerate(body["texts"])])


async def outcomes(monkeypatch, refuses=lambda body: False, size: int = 1024, scale: float = 0.3) -> dict[str, bool]:
    monkeypatch.setattr(fake_llm, "SECONDS", 0)
    inner = httpx.ASGITransport(app=fake_llm.app)

    async def server(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if not request.url.path.endswith("/chat/completions"):
            return search_server(request.url.path, body, size, scale)
        if refuses(body):
            return httpx.Response(400, json={"error": "desteklenmiyor"})
        async with httpx.AsyncClient(transport=inner, base_url="http://sahte") as c:
            return httpx.Response(200, json=(await c.post("/v1/chat/completions", json=body)).json())

    async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as http:
        return {o.name: o.ok for o in await run_checks(Settings(llm_model="sahte"), CFG, http)}


async def test_working_jobs_pass_and_a_careless_model_is_noticed(monkeypatch):
    """Sahte model soruyu tamamlamaz, her cümleyi onaylar ve görüntü okumaz; denetim üçünü de yakalamalı."""
    assert await outcomes(monkeypatch) == {"Sorgu hazırlama": False, "Doğrulama": False, "Standart mod": True, "Ajan modu": True, "Görüntü okuma": False,
                                           "Arama modeli": True, "Sıralama modeli": True}


async def test_a_search_model_with_another_vector_size_is_noticed(monkeypatch):
    result = await outcomes(monkeypatch, size=2560)
    assert not result["Arama modeli"] and result["Sıralama modeli"]


async def test_a_ranking_model_whose_scores_do_not_fit_the_threshold_is_noticed(monkeypatch):
    """Eşik (rag.toml, answer_threshold) kullanılan modelin puanlarına göre seçildi; başka ölçekte her soru "belgede yok" olurdu."""
    result = await outcomes(monkeypatch, scale=0.001)
    assert not result["Sıralama modeli"] and result["Arama modeli"]


@pytest.mark.parametrize("field, lost", [("tools", {"Ajan modu"}), ("temperature", {"Standart mod", "Ajan modu"})])
async def test_an_unsupported_field_is_reported_for_the_jobs_that_need_it(monkeypatch, field, lost):
    result = await outcomes(monkeypatch, lambda body: field in body)
    assert {name for name in ("Standart mod", "Ajan modu") if not result[name]} == lost


async def test_a_model_without_json_schema_can_not_answer(monkeypatch):
    result = await outcomes(monkeypatch, lambda body: body.get("response_format", {}).get("type") == "json_schema")
    assert not result["Standart mod"] and not result["Ajan modu"]


async def test_a_stopped_gateway_is_not_blamed_on_the_model():
    def closed(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("kapalı")

    async with httpx.AsyncClient(transport=httpx.MockTransport(closed)) as http:
        assert not await gateway_up(Settings(), http)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200 if r.url.path == "/health" else 500))) as http:
        assert await gateway_up(Settings(), http)
