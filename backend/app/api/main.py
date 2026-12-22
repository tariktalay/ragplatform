"""İnternet arayüzü. Model çağırmaz, belge açmaz: soruyu sıraya koyar, adımları iletir."""

import asyncio
import contextlib
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders

from app.api import auth, chats, documents, runs
from app.config import Settings, get_settings
from app.db import Database, listen


class Guard:
    """Başka siteden gelen ve fazla büyük istekler gövdesi okunmadan reddedilir. Akışı bozmamak için düz ASGI."""

    def __init__(self, app, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        if scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            origin, length = headers.get("origin"), headers.get("content-length", "0")
            if origin and urlsplit(origin).netloc != headers.get("host"):
                return await JSONResponse({"detail": "Bu istek başka bir siteden geldi."}, 403)(scope, receive, send)
            if "transfer-encoding" in headers or not length.isdecimal() or int(length) > self.max_bytes:
                return await JSONResponse({"detail": "Dosya çok büyük."}, 413)(scope, receive, send)

        async def with_header(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["X-Content-Type-Options"] = "nosniff"
            await send(message)

        await self.app(scope, receive, with_header)


def create_app(settings: Settings | None = None, db: Database | None = None) -> FastAPI:
    """db verilirse (testlerde) açılıp kapatılması çağırana aittir."""
    settings = settings or get_settings()
    own = db is None

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        app.state.db = db or Database(settings.database_url)
        app.state.run_events = runs.RunEvents()
        if own:
            await app.state.db.open()
        listener = asyncio.create_task(listen(app.state.db.url, ("run_events",), app.state.run_events.heard))
        try:
            yield
        finally:
            listener.cancel()
            await asyncio.gather(listener, return_exceptions=True)
            if own:
                await app.state.db.close()

    app = FastAPI(title="Belge Analiz", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    app.add_middleware(Guard, max_bytes=(settings.max_file_mb + 1) * 1024 * 1024)

    @app.get("/api/health")
    async def health():
        return {"ok": True}

    for module in (auth, documents, chats, runs):
        app.include_router(module.router, prefix="/api")
    return app
