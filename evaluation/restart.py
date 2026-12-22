"""Ajan çalışırken sohbet servisi yeniden başlarsa ne olur? evaluation/restart.sh bunu kapalı ağ kurulumunda çağırır."""

import asyncio
import json
import os
import sys

import httpx
import psycopg

from app.users import create_user
from evaluation.questions import DOCS
from evaluation.stress import PASSWORD, leave, login, upload

NAME, QUESTION = "Karayel_Tedarik_Sozlesmesi.pdf", "Karayel sözleşmesinde teslim süresi kaç gün?"


async def follow(c: httpx.AsyncClient, run: str, after: int, enough: int | None = None) -> list[int]:
    """Adım numaralarını toplar; bağlantı kopana, koşu bitene ya da `enough` adım gelene kadar."""
    seen = []
    try:
        async with c.stream("GET", f"/api/runs/{run}/events", headers={"Last-Event-ID": str(after)} if after else {}) as r:
            r.raise_for_status()
            async for line in r.aiter_lines():
                if line.startswith("id:"):
                    seen.append(int(line[3:]))
                if enough and len(seen) >= enough:
                    break
    except httpx.HTTPError as e:
        print(f"  bağlantı koptu: {type(e).__name__}", flush=True)
    return seen


async def main() -> None:
    with psycopg.connect(os.environ["ADMIN_DATABASE_URL"], autocommit=True) as db:
        if db.execute("SELECT count(*) FROM users WHERE username NOT LIKE 'yuk%'").fetchone()[0]:
            sys.exit("Bu veritabanında gerçek kullanıcılar var. Deneme yalnızca ayrı kurulumda çalışır.")
        create_user(db, "yuk0", "yuk0", PASSWORD)
    c = await login("yuk0")
    document = await upload(c, NAME, (DOCS / NAME).read_bytes(), False)
    if await leave(c, document, "queued", "processing") != "ready":
        sys.exit("Belge işlenemedi.")
    chat = (await c.post("/api/chats", json={"document_ids": [document]})).json()["id"]
    run = (await c.post(f"/api/chats/{chat}/questions", json={"text": QUESTION, "agent": True})).json()["run_id"]
    first = await follow(c, run, 0, enough=2)
    print(f"  ilk adımlar: {first}", flush=True)
    print("HAZIR", flush=True)  # restart.sh bunu görünce api'yi yeniden başlatır
    await asyncio.sleep(3)
    for _ in range(120):
        try:
            if (await c.get("/api/me")).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        await asyncio.sleep(0.5)
    rest = await follow(c, run, first[-1])
    message = (await c.get(f"/api/chats/{chat}")).json()["messages"][-1]
    steps = first + rest
    print(f"  yeniden bağlanınca gelen adımlar: {rest}")
    print(json.dumps({"adimlar_eksiksiz_ve_yinelenmeden": steps == list(range(steps[0], steps[0] + len(steps))), "cevap": (message.get("content") or {}).get("status")}, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
