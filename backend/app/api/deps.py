"""Bütün yolların ortak parçaları: oturum, veritabanı, denetim kaydı."""

import hashlib
from dataclasses import dataclass
from typing import Annotated, Any
from uuid import UUID

from fastapi import Cookie, Depends, HTTPException, Request
from psycopg.types.json import Jsonb

from app.config import Settings
from app.db import Database

COOKIE = "oturum"


def get_db(request: Request) -> Database:
    return request.app.state.db


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


Db = Annotated[Database, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]


@dataclass(frozen=True)
class User:
    id: UUID
    username: str
    display_name: str


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def current_user(db: Db, oturum: Annotated[str | None, Cookie()] = None) -> User:
    if oturum:
        async with db.tx() as c:
            row = await (await c.execute(
                """SELECT u.id, u.username, u.display_name FROM sessions s JOIN users u ON u.id = s.user_id
                   WHERE s.token_hash = %s AND s.expires_at > now()""", (token_hash(oturum),))).fetchone()
        if row:
            return User(*row)
    raise HTTPException(401, "Giriş yapman gerekiyor.")


CurrentUser = Annotated[User, Depends(current_user)]


def not_found() -> HTTPException:
    """Başkasına ait olanla hiç var olmayan aynı cevabı alır."""
    return HTTPException(404, "Bulunamadı.")


async def audit(c, user_id: UUID, action: str, target: UUID | None = None, **detail: Any) -> None:
    """Kim, ne zaman, neyi yaptı. Soru metni ve belge adı yazılmaz."""
    await c.execute("INSERT INTO audit_log (user_id, action, target_id, detail) VALUES (%s, %s, %s, %s)", (user_id, action, target, Jsonb(detail)))
