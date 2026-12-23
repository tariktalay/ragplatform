"""Model denetimi, çalışan modeli geçirmeli; bir yeteneği eksik modeli o işin adıyla bildirmeli."""

import json

import httpx
import pytest

from app.config import Settings
from app.rag_config import load_rag_config
from evaluation import fake_llm
from evaluation.model_check import gateway_up, run_checks
from evaluation.questions import DOCS

CFG = load_rag_config(DOCS.parents[1] / "config/rag.toml")


async def outcomes(monkeypatch, refuses=lambda body: False) -> dict[str, bool]:
    monkeypatch.setattr(fake_llm, "SECONDS", 0)
    inner = httpx.ASGITransport(app=fake_llm.app)

    async def server(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if refuses(body):
            return httpx.Response(400, json={"error": "desteklenmiyor"})
        async with httpx.AsyncClient(transport=inner, base_url="http://sahte") as c:
            return httpx.Response(200, json=(await c.post("/v1/chat/completions", json=body)).json())

    async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as http:
        return {o.name: o.ok for o in await run_checks(Settings(llm_model="sahte"), CFG, http)}


async def test_working_jobs_pass_and_a_careless_model_is_noticed(monkeypatch):
    """Sahte model soruyu tamamlamaz, her cümleyi onaylar ve görüntü okumaz; denetim üçünü de yakalamalı."""
    assert await outcomes(monkeypatch) == {"Sorgu hazırlama": False, "Doğrulama": False, "Standart mod": True, "Ajan modu": True, "Görüntü okuma": False}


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
