import asyncio
import math
import secrets
from typing import Annotated

from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Cookie, HTTPException, Response
from pydantic import BaseModel, Field

from app.api.deps import COOKIE, AppSettings, CurrentUser, Db, audit, token_hash
from app.text.turkish import lower_tr
from app.users import hasher

router = APIRouter()

MAX_FAILURES = 5
_NO_USER = hasher.hash(secrets.token_urlsafe(16))  # olmayan kullanıcıda da aynı süre harcanır


class Login(BaseModel):
    username: Annotated[str, Field(max_length=100)]
    password: Annotated[str, Field(max_length=200)]


class Me(BaseModel):
    username: str
    display_name: str
    max_file_mb: int  # arayüz büyük dosyayı göndermeden söyler


def _matches(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


async def _find(db: Db, typed: str, key: str):
    async with db.tx() as c:
        return await (await c.execute(
            """SELECT id, display_name, password_hash, extract(epoch FROM locked_until - now()), username
               FROM users WHERE username IN (%s, %s) ORDER BY username = %s DESC LIMIT 1""", (typed, key, typed))).fetchone()


@router.post("/login")
async def login(body: Login, response: Response, db: Db, settings: AppSettings) -> Me:
    """Deneme girişi: iki alana da ismini yazan girer, hesabı yoksa açılır. Büyük küçük harf fark etmez."""
    typed = " ".join(body.username.replace("\x00", "").split())
    key, password = lower_tr(typed), body.password
    by_name = key != "" and lower_tr(" ".join(password.split())) == key
    if by_name:
        password = key
    user = await _find(db, typed, key)
    if user is None and by_name:
        password_hash = await asyncio.to_thread(hasher.hash, key)
        async with db.tx() as c:
            await c.execute("INSERT INTO users (username, display_name, password_hash) VALUES (%s, %s, %s) ON CONFLICT (username) DO NOTHING",
                            (key, typed, password_hash))
        user = await _find(db, typed, key)
    if user and user[3] and user[3] > 0:
        raise HTTPException(429, "Çok sayıda yanlış deneme oldu. Bir dakika sonra yeniden dene.", {"Retry-After": str(math.ceil(user[3]))})
    ok = await asyncio.to_thread(_matches, user[2] if user else _NO_USER, password)
    async with db.tx() as c:
        if not ok or user is None:
            if user:
                await c.execute(
                    """UPDATE users SET failed_logins = CASE WHEN failed_logins + 1 >= %(max)s THEN 0 ELSE failed_logins + 1 END,
                                        locked_until = CASE WHEN failed_logins + 1 >= %(max)s THEN now() + interval '1 minute' END
                       WHERE id = %(id)s""", {"max": MAX_FAILURES, "id": user[0]})
        else:
            token = secrets.token_urlsafe(32)
            await c.execute("DELETE FROM sessions WHERE expires_at < now()")
            await c.execute("UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = %s", (user[0],))
            await c.execute("INSERT INTO sessions VALUES (%s, %s, now() + make_interval(hours => %s))",
                            (token_hash(token), user[0], settings.session_hours))
            await audit(c, user[0], "login")
    if not ok or user is None:
        raise HTTPException(401, "Kullanıcı adı ya da parola yanlış.")
    response.set_cookie(COOKIE, token, max_age=settings.session_hours * 3600, httponly=True, samesite="lax", secure=settings.cookie_secure)
    return Me(username=user[4], display_name=user[1], max_file_mb=settings.max_file_mb)


@router.post("/logout", status_code=204)
async def logout(response: Response, db: Db, oturum: Annotated[str | None, Cookie()] = None) -> None:
    if oturum:
        async with db.tx() as c:
            await c.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash(oturum),))
    response.delete_cookie(COOKIE, httponly=True, samesite="lax")


@router.get("/me")
async def me(user: CurrentUser, settings: AppSettings) -> Me:
    return Me(username=user.username, display_name=user.display_name, max_file_mb=settings.max_file_mb)
