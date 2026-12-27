import asyncio
import json
import logging

import httpx
import pytest

from gateway.main import Settings, create_app

BODY = {"model": "m", "messages": [{"role": "user", "content": "gizli belge metni"}]}
OK = {"choices": [{"message": {"content": "tamam"}}], "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000}}


def make(handler, tmp_path, **settings):
    values = dict(llm_base_url="https://llm.example/v1", llm_api_key="cok-gizli", usage_file=tmp_path / "usage.jsonl",
                  llm_price_in=0.06, llm_price_out=0.36)
    app = create_app(Settings(**(values | settings)), transport=httpx.MockTransport(handler))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://gw")


async def ok(request):
    return httpx.Response(200, json=OK)


@pytest.mark.parametrize("path", ["/llm/v1/embeddings", "/llm/v1/models", "/other/v1/chat/completions", "/llm/v1/chat/completions/../models"])
async def test_only_allowed_path_passes(path, tmp_path):
    async with make(ok, tmp_path) as c:
        assert (await c.post(path, json=BODY)).status_code == 404


async def test_key_is_added_upstream_and_never_returned_or_logged(tmp_path, caplog):
    seen = {}

    async def handler(request):
        seen["auth"], seen["url"] = request.headers["authorization"], str(request.url)
        return httpx.Response(401, json={"error": "bad key cok-gizli"})

    with caplog.at_level(logging.DEBUG):
        async with make(handler, tmp_path) as c:
            r = await c.post("/llm/v1/chat/completions", json=BODY, headers={"Authorization": "Bearer istemci"})
    assert seen == {"auth": "Bearer cok-gizli", "url": "https://llm.example/v1/chat/completions"}
    assert r.status_code == 401 and "cok-gizli" not in r.text
    assert any(x.levelno == logging.WARNING and "401" in x.getMessage() for x in caplog.records)
    assert "cok-gizli" not in caplog.text and "gizli belge metni" not in caplog.text


async def test_full_vision_pool_does_not_block_chat(tmp_path):
    release = asyncio.Event()

    async def handler(request):
        if json.loads(request.content)["model"] == "gorsel":
            await release.wait()
        return httpx.Response(200, json=OK)

    async with make(handler, tmp_path) as c:
        vision = [asyncio.create_task(c.post("/llm/v1/chat/completions", json=BODY | {"model": "gorsel"}, headers={"X-Pool": "vision"}))
                  for _ in range(4)]
        await asyncio.sleep(0.05)
        r = await asyncio.wait_for(c.post("/llm/v1/chat/completions", json=BODY, headers={"X-Pool": "chat"}), 1)
        assert r.status_code == 200 and not any(t.done() for t in vision)
        release.set()
        assert all(x.status_code == 200 for x in await asyncio.gather(*vision))


async def test_unknown_pool_is_rejected(tmp_path):
    async with make(ok, tmp_path) as c:
        assert (await c.post("/llm/v1/chat/completions", json=BODY, headers={"X-Pool": "vip"})).status_code == 400


async def test_empty_helper_goes_to_the_main_model(tmp_path):
    hosts = []

    async def handler(request):
        hosts.append((request.url.host, json.loads(request.content)["model"]))
        return httpx.Response(200, json=OK)

    async with make(handler, tmp_path, llm_model="ana") as c:
        await c.post("/helper/v1/chat/completions", json=BODY | {"model": "kucuk"})
    async with make(handler, tmp_path, llm_model="ana", helper_base_url="https://helper.example/v1") as c:
        await c.post("/helper/v1/chat/completions", json=BODY | {"model": "kucuk"})
    assert hosts == [("llm.example", "ana"), ("helper.example", "kucuk")]


async def test_budget_stops_requests_before_the_limit_is_passed(tmp_path):
    async with make(ok, tmp_path, llm_budget_usd=0.8) as c:  # her çağrı 0,42 dolar
        codes = [(await c.post("/llm/v1/chat/completions", json=BODY)).status_code for _ in range(3)]
    assert codes == [200, 200, 402]
    async with make(ok, tmp_path, llm_budget_usd=0.8) as c:  # yeniden başlayınca da hatırlar
        assert (await c.post("/llm/v1/chat/completions", json=BODY)).status_code == 402


async def test_budget_is_not_silently_ignored_when_the_price_is_unknown(tmp_path, caplog):
    """Sunucu ücret bildirmiyor, fiyat da yazılmamış: harcama hep 0 görünür, sınır hiç çalışmazdı."""
    unpriced = dict(llm_budget_usd=5, llm_price_in=0, llm_price_out=0)
    async with make(ok, tmp_path, **unpriced) as c:
        codes = [(await c.post("/llm/v1/chat/completions", json=BODY)).status_code for _ in range(2)]
    assert codes == [200, 402] and "LLM_PRICE_IN" in caplog.text
    async with make(ok, tmp_path, **(unpriced | {"llm_budget_usd": 0})) as c:  # sınır istenmiyorsa fiyat da gerekmez
        assert [(await c.post("/llm/v1/chat/completions", json=BODY)).status_code for _ in range(2)] == [200, 200]


async def test_unreachable_upstream_gives_a_clear_error(tmp_path):
    async def handler(request):
        raise httpx.ConnectError("no route")

    async with make(handler, tmp_path) as c:
        assert (await c.post("/llm/v1/chat/completions", json=BODY)).status_code == 502


async def test_rate_limited_request_waits_in_its_place_and_is_repeated(tmp_path):
    """Sağlayıcı "çok istek" derse kullanıcı hemen hata görmez; başka istek de bu sürede araya girip kotayı doldurmaz."""
    replies = [httpx.Response(429, headers={"retry-after": "0"}), httpx.Response(429), httpx.Response(200, json=OK)]
    seen = []

    async def handler(request):
        seen.append(json.loads(request.content)["model"])
        return replies.pop(0) if seen[-1] == "m" else httpx.Response(200, json=OK)

    async with make(handler, tmp_path, pool_chat=1, rate_limit_waits=(0.05, 0.05)) as c:
        first = asyncio.create_task(c.post("/llm/v1/chat/completions", json=BODY))
        await asyncio.sleep(0.02)
        second = asyncio.create_task(c.post("/llm/v1/chat/completions", json=BODY | {"model": "sonraki"}))
        assert (await first).status_code == 200 and (await second).status_code == 200
    assert seen == ["m", "m", "m", "sonraki"]


async def test_rate_limit_is_reported_when_it_does_not_pass(tmp_path):
    count = 0

    async def handler(request):
        nonlocal count
        count += 1
        return httpx.Response(429, headers={"retry-after": "3600"})

    async with make(handler, tmp_path, rate_limit_waits=(0.01, 0.01)) as c:
        assert (await asyncio.wait_for(c.post("/llm/v1/chat/completions", json=BODY), 2)).status_code == 429
    assert count == 3


SEARCH = dict(embed_base_url="http://vllm:8001/v1", embed_api_key="arama-gizli", rerank_base_url="http://vllm:8002/v1/", rerank_api_key="sira-gizli")


async def test_search_models_get_their_own_address_and_key(tmp_path):
    seen = []

    async def handler(request):
        seen.append((str(request.url), request.headers["authorization"], json.loads(request.content)))
        return httpx.Response(200, json=[{"index": 0, "score": 0.5}])  # TEI sıralaması nesne değil liste döndürür

    async with make(handler, tmp_path, **SEARCH) as c:
        for path in ("/embed/v1/embeddings", "/rerank/rerank"):
            r = await c.post(path, json={"query": "s"}, headers={"Authorization": "Bearer istemci"})
            assert r.status_code == 200 and r.json() == [{"index": 0, "score": 0.5}]
    assert seen == [("http://vllm:8001/v1/embeddings", "Bearer arama-gizli", {"query": "s"}),
                    ("http://vllm:8002/v1/rerank", "Bearer sira-gizli", {"query": "s"})]


@pytest.mark.parametrize("path", ["/embed/v1/embeddings", "/rerank/rerank"])
async def test_search_path_is_closed_when_no_address_is_given(path, tmp_path):
    async with make(ok, tmp_path) as c:
        assert (await c.post(path, json={})).status_code == 404


async def test_search_is_not_stopped_by_the_language_model_budget_but_its_cost_counts(tmp_path):
    """Sınır dolunca kullanıcı "arama çalışmıyor" değil, gerçek nedeni görmeli; onu dil modeli isteği söyler."""
    async def handler(request):
        return httpx.Response(200, json={"data": [], "usage": {"prompt_tokens": 5, "cost": 0.5}} if "embeddings" in str(request.url) else OK)

    async with make(handler, tmp_path, llm_budget_usd=0.8, **SEARCH) as c:
        assert [(await c.post("/embed/v1/embeddings", json={})).status_code for _ in range(3)] == [200, 200, 200]
        assert (await c.post("/llm/v1/chat/completions", json=BODY)).status_code == 402


async def test_free_search_does_not_trip_the_unknown_price_guard(tmp_path):
    async def handler(request):
        return httpx.Response(200, json={"data": [], "usage": {"prompt_tokens": 5}} if "embeddings" in str(request.url) else OK)

    async with make(handler, tmp_path, llm_budget_usd=5, llm_price_in=0, llm_price_out=0, **SEARCH) as c:
        assert (await c.post("/embed/v1/embeddings", json={})).status_code == 200
        assert (await c.post("/llm/v1/chat/completions", json=BODY)).status_code == 200
    assert not [line for line in (tmp_path / "usage.jsonl").read_text().splitlines() if '"search"' in line]


async def test_full_search_pool_does_not_block_chat(tmp_path):
    release = asyncio.Event()

    async def handler(request):
        if "embeddings" in str(request.url):
            await release.wait()
        return httpx.Response(200, json=OK)

    async with make(handler, tmp_path, pool_search=1, **SEARCH) as c:
        search = [asyncio.create_task(c.post("/embed/v1/embeddings", json={})) for _ in range(3)]
        await asyncio.sleep(0.05)
        assert (await asyncio.wait_for(c.post("/llm/v1/chat/completions", json=BODY), 1)).status_code == 200
        assert not any(t.done() for t in search)
        release.set()
        assert all(r.status_code == 200 for r in await asyncio.gather(*search))


@pytest.mark.parametrize("written, asked", [
    ("http://localhost:11434/v1", "http://host.docker.internal:11434/v1/chat/completions"),
    ("http://127.0.0.1:8000/v1/", "http://host.docker.internal:8000/v1/chat/completions"),
    ("https://localhost.example.com/v1", "https://localhost.example.com/v1/chat/completions"),
])
async def test_localhost_means_the_users_computer(written, asked, tmp_path):
    """Kapsayıcının içinde localhost kapsayıcının kendisidir; .env'e yazan ise kendi bilgisayarındaki modeli kasteder."""
    seen = []

    async def handler(request):
        seen.append(str(request.url))
        return httpx.Response(200, json=OK)

    async with make(handler, tmp_path, llm_base_url=written) as c:
        assert (await c.post("/llm/v1/chat/completions", json=BODY)).status_code == 200
    assert seen == [asked]
