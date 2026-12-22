"""Dil modeline çıkan tek kapı.

Yalnızca sohbet tamamlama yolunu geçirir, API anahtarını ekler, iş türlerine ayrı
eşzamanlılık payı verir ve harcama sınırını uygular. İstek içeriğini kaydetmez.
"""

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic_settings import BaseSettings

log = logging.getLogger("gateway")


class Settings(BaseSettings):
    llm_base_url: str
    llm_api_key: str = ""
    llm_model: str = ""
    helper_base_url: str = ""
    helper_api_key: str = ""
    pool_chat: int = 8
    pool_agent: int = 4
    pool_vision: int = 2
    timeout_seconds: float = 120
    rate_limit_waits: tuple[float, ...] = (2, 4, 8)  # model sunucusu 429 verince bekleme süreleri
    usage_file: Path = Path("/data/usage.jsonl")
    # Milyon token başına dolar; yalnızca yanıtta ücret yoksa tahmin için kullanılır.
    llm_price_in: float = 0
    llm_price_out: float = 0
    llm_budget_usd: float = 0  # 0: sınır yok


def _spent(path: Path) -> float:
    if not path.exists():
        return 0.0
    return sum(json.loads(line)["usd"] for line in path.read_text().splitlines() if line)


def create_app(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    s = settings or Settings()
    client = httpx.AsyncClient(transport=transport, timeout=httpx.Timeout(s.timeout_seconds, connect=10))
    pools = {"chat": asyncio.Semaphore(s.pool_chat), "agent": asyncio.Semaphore(s.pool_agent),
             "vision": asyncio.Semaphore(s.pool_vision)}
    main = (s.llm_base_url, s.llm_api_key)
    helper = (s.helper_base_url, s.helper_api_key) if s.helper_base_url else main
    spent = _spent(s.usage_file)
    unpriced = False  # harcama sınırı var ama ücret bilinmiyor

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await client.aclose()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def record(upstream: str, pool: str, seconds: float, body: dict) -> None:
        nonlocal spent, unpriced
        usage = body.get("usage") or {}
        tokens_in, tokens_out = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
        usd = usage.get("cost")
        if usd is None:
            if s.llm_budget_usd and not (s.llm_price_in or s.llm_price_out) and not unpriced:
                unpriced = True
                log.error("LLM_BUDGET_USD is set but the model server reports no cost: set LLM_PRICE_IN and LLM_PRICE_OUT, or set the budget to 0")
            usd = (tokens_in * s.llm_price_in + tokens_out * s.llm_price_out) / 1e6
        spent += usd
        s.usage_file.parent.mkdir(parents=True, exist_ok=True)
        with s.usage_file.open("a") as f:
            f.write(json.dumps({"at": int(time.time()), "upstream": upstream, "pool": pool, "in": tokens_in,
                                "out": tokens_out, "usd": usd, "seconds": round(seconds, 2)}) + "\n")

    @app.get("/health")
    async def health():
        return {"ok": True, "spent_usd": round(spent, 6)}

    @app.post("/{upstream}/v1/chat/completions")
    async def chat(upstream: str, request: Request) -> Response:
        if upstream not in ("llm", "helper"):
            return JSONResponse({"error": "unknown upstream"}, 404)
        pool = request.headers.get("x-pool", "chat")
        if pool not in pools:
            return JSONResponse({"error": "unknown pool"}, 400)
        if s.llm_budget_usd and (spent >= s.llm_budget_usd or unpriced):  # izlenemeyen sınır, sınır yokmuş gibi geçilmez
            return JSONResponse({"error": "budget_exceeded"}, 402)
        base, key = main if upstream == "llm" else helper
        payload = await request.json()
        if upstream == "helper" and not s.helper_base_url and s.llm_model:
            payload["model"] = s.llm_model

        async def forward() -> httpx.Response:
            async with pools[pool]:
                for wait in (*s.rate_limit_waits, None):
                    reply = await client.post(f"{base.rstrip('/')}/chat/completions", json=payload,
                                              headers={"Authorization": f"Bearer {key}"} if key else {})
                    if reply.status_code != 429 or wait is None:
                        return reply
                    # Sunucunun istediği süre daha kısaysa ona uyulur; uzunsa kullanıcı o kadar bekletilmez.
                    asked = reply.headers.get("retry-after", "")
                    await asyncio.sleep(min(wait, float(asked)) if asked.isdigit() else wait)

        started = time.monotonic()
        task = asyncio.create_task(forward())
        try:
            # İstemci vazgeçerse model isteği de kapanır.
            while not (await asyncio.wait({task}, timeout=0.5))[0]:
                if await request.is_disconnected():
                    task.cancel()
                    log.info("client left upstream=%s pool=%s", upstream, pool)
                    return Response(status_code=499)
            upstream_response = task.result()
        except httpx.TimeoutException:
            return JSONResponse({"error": "upstream_timeout"}, 504)
        except httpx.HTTPError as e:
            log.warning("upstream unreachable: %s", type(e).__name__)
            return JSONResponse({"error": "upstream_unreachable"}, 502)
        finally:
            task.cancel()
        seconds = time.monotonic() - started
        log.log(logging.INFO if upstream_response.is_success else logging.WARNING,
                "upstream=%s pool=%s status=%s seconds=%.2f", upstream, pool, upstream_response.status_code, seconds)
        if upstream_response.is_success:
            body = upstream_response.json()
            record(upstream, pool, seconds, body)
            return JSONResponse(body)
        # Hata metni anahtarı ya da istek içeriğini geri yansıtabilir; yalnızca kodu aktarılır.
        return JSONResponse({"error": "upstream_error", "status": upstream_response.status_code},
                            upstream_response.status_code)

    return app
