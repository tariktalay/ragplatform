import asyncio
import uuid

import psycopg
import pytest

from app.ingest.paths import page_image_path
from tests.api.conftest import PASSWORD, png

ID = "00000000-0000-0000-0000-000000000001"
ROUTES = [("GET", "/api/me"), ("GET", "/api/documents"), ("POST", "/api/documents"), ("DELETE", f"/api/documents/{ID}"),
          ("POST", f"/api/documents/{ID}/share"), ("GET", f"/api/documents/{ID}/pages/1/image"), ("GET", "/api/chats"), ("POST", "/api/chats"),
          ("GET", f"/api/chats/{ID}"), ("PUT", f"/api/chats/{ID}/documents"), ("GET", "/api/search?q=a"), ("POST", f"/api/chats/{ID}/questions"),
          ("GET", f"/api/runs/{ID}/events"), ("DELETE", f"/api/runs/{ID}"), ("POST", f"/api/messages/{ID}/feedback")]


@pytest.mark.parametrize("method, path", ROUTES)
async def test_every_route_needs_a_session(client, method, path):
    assert (await client().request(method, path)).status_code == 401


async def test_no_route_is_forgotten(app):
    """Yeni eklenen bir yol yukarıdaki listeye de girmek zorunda."""
    known = {(m, p.split("?")[0].replace(ID, "{}").replace("/1/", "/{}/")) for m, p in ROUTES}
    import re
    real = {(m, re.sub(r"\{\w+\}", "{}", path)) for path, item in app.openapi()["paths"].items() for m in map(str.upper, item)}
    assert real - {("GET", "/api/health"), ("POST", "/api/login"), ("POST", "/api/logout")} == known


async def test_login_cookie_and_logout(client, account):
    _, username = account("Ayşe Yılmaz")
    c = client()
    r = await c.post("/api/login", json={"username": username, "password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie and PASSWORD not in r.text
    assert (await c.get("/api/me")).json() == {"username": username, "display_name": "Ayşe Yılmaz", "max_file_mb": 50}
    token = c.cookies["oturum"]
    assert (await c.post("/api/logout")).status_code == 204
    c.cookies.set("oturum", token)
    assert (await c.get("/api/me")).status_code == 401  # çerez saklansa da oturum sunucuda bitti


async def test_session_token_is_not_stored_in_the_clear(login, admin_url):
    c = await login()
    with psycopg.connect(admin_url) as conn:
        assert c.cookies["oturum"] not in {r[0] for r in conn.execute("SELECT token_hash FROM sessions")}


async def test_expired_session(login, admin_url):
    c = await login()
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute("UPDATE sessions SET expires_at = now() - interval '1 second' WHERE user_id = %s", (c.user,))
    assert (await c.get("/api/me")).status_code == 401


async def test_five_wrong_passwords_lock_the_account_for_a_minute(client, account, admin_url):
    user, username = account()
    c = client()
    for _ in range(5):
        r = await c.post("/api/login", json={"username": username, "password": "yanlış"})
        assert r.status_code == 401
    r = await c.post("/api/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 429 and 0 < int(r.headers["retry-after"]) <= 60
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute("UPDATE users SET locked_until = now() - interval '1 second' WHERE id = %s", (user,))
    assert (await c.post("/api/login", json={"username": username, "password": PASSWORD})).status_code == 200


async def test_unknown_user_and_wrong_password_look_the_same(client, account):
    _, username = account()
    c = client()
    a = await c.post("/api/login", json={"username": username, "password": "yanlış"})
    b = await c.post("/api/login", json={"username": "olmayan", "password": "yanlış"})
    assert (a.status_code, a.json()) == (b.status_code, b.json()) == (401, a.json())


async def name_login(c, username, password=None):
    return await c.post("/api/login", json={"username": username, "password": username if password is None else password})


async def test_writing_your_name_twice_opens_an_account(client, admin_url):
    name = f"Işık {uuid.uuid4().hex[:8]}"
    first = await name_login(client(), name)
    assert first.status_code == 200 and first.json()["display_name"] == name
    for typed, password in ((name, name), (f" {name.replace('I', 'ı')} ", name), (name.replace("ş", "Ş").replace("k", "K"), name.replace("I", "ı"))):
        c = client()
        assert (await name_login(c, typed, password)).json() == first.json() == (await c.get("/api/me")).json()
    with psycopg.connect(admin_url) as conn:
        assert conn.execute("SELECT count(*) FROM users WHERE display_name = %s", (name,)).fetchone()[0] == 1


async def test_two_first_logins_at_once_share_the_account(client):
    name = f"Can {uuid.uuid4().hex[:8]}"
    assert [r.status_code for r in await asyncio.gather(*(name_login(client(), name) for _ in range(4)))] == [200] * 4


async def test_a_name_does_not_open_an_account_that_has_a_real_password(client, account):
    _, username = account()
    assert (await name_login(client(), username)).status_code == 401
    assert (await name_login(client(), username, PASSWORD)).status_code == 200


async def test_no_account_is_opened_without_a_matching_name(client, admin_url):
    name = f"yok{uuid.uuid4().hex[:8]}"
    for username, password in ((name, "başka"), ("", ""), ("  ", "  "), ("\x00", "\x00")):
        assert (await name_login(client(), username, password)).status_code == 401
    with psycopg.connect(admin_url) as conn:
        assert conn.execute("SELECT count(*) FROM users WHERE username IN (%s, '')", (name,)).fetchone()[0] == 0


async def test_request_from_another_site_is_refused(login):
    c = await login()
    assert (await c.post("/api/chats", json={}, headers={"Origin": "http://kotu.example"})).status_code == 403
    assert (await c.post("/api/chats", json={}, headers={"Origin": "http://belge.test"})).status_code == 201


async def test_other_users_things_do_not_exist(login, add, settings, runner_db):
    owner, other = await login(), await login()
    doc = await add(owner.user, "Gizli.pdf", [("a", "Gizli metin.", 1)])
    image = page_image_path(settings.files_dir, doc, 1)
    image.parent.mkdir(parents=True)
    image.write_bytes(b"RIFF")
    chat = (await owner.post("/api/chats", json={"document_ids": [str(doc)]})).json()["id"]
    run = (await owner.post(f"/api/chats/{chat}/questions", json={"text": "soru"})).json()["run_id"]
    async with runner_db.user_tx(owner.user) as c:
        message = (await (await c.execute("SELECT id FROM messages WHERE conversation_id = %s", (chat,))).fetchone())[0]
    assert (await owner.get(f"/api/documents/{doc}/pages/1/image")).status_code == 200
    for method, path, body in [("GET", f"/api/documents/{doc}/pages/1/image", None), ("DELETE", f"/api/documents/{doc}", None),
                               ("POST", f"/api/documents/{doc}/share", None), ("GET", f"/api/chats/{chat}", None),
                               ("PUT", f"/api/chats/{chat}/documents", {"document_ids": []}), ("POST", f"/api/chats/{chat}/questions", {"text": "soru"}),
                               ("GET", f"/api/runs/{run}/events", None), ("DELETE", f"/api/runs/{run}", None),
                               ("POST", f"/api/messages/{message}/feedback", {"value": 1})]:
        assert (await other.request(method, path, json=body)).status_code == 404, (method, path)
    assert (await other.post("/api/chats", json={"document_ids": [str(doc)]})).status_code == 404  # belgeyi kendi sohbetine de ekleyemez
    assert "Gizli" not in (await other.get("/api/documents")).text and "Gizli" not in (await other.get("/api/search?q=Gizli")).text
    assert (await owner.get(f"/api/chats/{chat}")).json()["documents"][0]["name"] == "Gizli.pdf"


async def test_shared_document_can_be_removed_only_by_its_owner(login, add):
    owner, other = await login(), await login()
    doc = await add(owner.user, "Ortak.pdf", [("a", "Ortak metin.", 1)])
    assert (await owner.post(f"/api/documents/{doc}/share")).status_code == 204
    seen = next(d for d in (await other.get("/api/documents")).json() if d["id"] == str(doc))
    assert (seen["shared"], seen["mine"], seen["added_by"]) == (True, False, "Ayşe Yılmaz")
    assert (await other.delete(f"/api/documents/{doc}")).status_code == 403
    assert (await owner.delete(f"/api/documents/{doc}")).status_code == 204


async def test_upload_bodies_are_checked(login):
    c = await login()
    r = await c.post("/api/documents", files={"file": ("a.pdf", b"MZ....", "application/pdf")})
    assert r.status_code == 422 and "Yalnızca PDF" in r.json()["detail"]
    r = await c.post("/api/documents", content=b"x", headers={"Content-Length": str(60 * 1024 * 1024), "Content-Type": "multipart/form-data; boundary=a"})
    assert r.status_code == 413
    assert (await c.post("/api/documents", files={"file": ("a.png", png(), "image/png")})).status_code == 201


async def test_unknown_ids_and_bad_input_do_not_crash(login):
    c = await login()
    chat = (await c.post("/api/chats", json={})).json()["id"]
    assert (await c.get(f"/api/chats/{uuid.uuid4()}")).status_code == 404
    assert (await c.get("/api/chats/x")).status_code == 422
    for text in ("", "   ", "a" * 4001, "a\x00b"):
        assert (await c.post(f"/api/chats/{chat}/questions", json={"text": text})).status_code == 422, repr(text[:5])
