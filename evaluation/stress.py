"""Yük denemesi: çok sayıda kullanıcı aynı anda sorar, önce belge işlenmezken, sonra 300 sayfalık belge işlenirken.

    docker compose -p belge-kapali -f compose.yaml -f compose.airgap.yaml run --rm evaluation python -m evaluation.stress

Yalnızca sahte modelle çalıştırılır: parolası bilinen kullanıcılar oluşturur ve gerçek modelde boşuna para harcar.
"""

import argparse
import asyncio
import io
import json
import os
import statistics
import sys
import time

import httpx
import psycopg
import pypdfium2 as pdfium

from app.users import create_user
from evaluation.questions import DOCS

BASE = os.environ.get("STRESS_URL", "http://web:8080")
PASSWORD = "yuk-denemesi-parolasi"  # yalnızca bu denemenin geçici veritabanında
SHARED = ["Karayel_Tedarik_Sozlesmesi.pdf", "Izin_Yonetmeligi_2026.pdf", "Yuzey_Islem_Sartnamesi.pdf", "Faaliyet_Raporu_2025.pdf"]
QUESTIONS = ["Karayel sözleşmesinde teslim süresi kaç gün?", "Garanti süresi kaç ay?", "Kullanılmayan yıllık izin sonraki yıla devredilir mi?",
             "Gecikme durumunda ceza oranı nedir?", "Sınıf 2 kaplamada banyo sıcaklığı nedir?"]


def big_pdf(pages: int) -> bytes:
    """Test belgelerinin metin sayfalarını art arda ekler."""
    out = pdfium.PdfDocument.new()
    while len(out) < pages:
        for name in SHARED:
            source = pdfium.PdfDocument(DOCS / name)
            out.import_pages(source, list(range(min(len(source), pages - len(out)))))
    buffer = io.BytesIO()
    out.save(buffer)
    return buffer.getvalue()


async def login(name: str) -> httpx.AsyncClient:
    c = httpx.AsyncClient(base_url=BASE, timeout=600)
    (await c.post("/api/login", json={"username": name, "password": PASSWORD})).raise_for_status()
    return c


async def upload(c: httpx.AsyncClient, name: str, data: bytes, shared: bool) -> str:
    r = await c.post("/api/documents", params={"shared": shared}, files={"file": (name, data)})
    r.raise_for_status()
    return r.json()["id"]


async def status(c: httpx.AsyncClient, document: str) -> str:
    return next(d["status"] for d in (await c.get("/api/documents")).json() if d["id"] == document)


async def leave(c: httpx.AsyncClient, document: str, *states: str) -> str:
    """Belge bu durumlardan çıkana kadar bekler, yeni durumunu verir."""
    while (now := await status(c, document)) in states:  # noqa: ASYNC110
        await asyncio.sleep(0.5)
    return now


async def ask(c: httpx.AsyncClient, documents: list[str], question: str, agent: bool) -> tuple[str, float]:
    chat = (await c.post("/api/chats", json={"document_ids": documents})).json()["id"]
    started = time.monotonic()
    r = await c.post(f"/api/chats/{chat}/questions", json={"text": question, "agent": agent})
    r.raise_for_status()
    async with c.stream("GET", f"/api/runs/{r.json()['run_id']}/events") as events:
        async for _ in events.aiter_lines():
            pass  # arayüz gibi akış bitene kadar dinler
    seconds = time.monotonic() - started
    messages = (await c.get(f"/api/chats/{chat}")).json()["messages"]
    content = messages[-1].get("content") if messages[-1]["role"] == "assistant" else None
    return (content or {}).get("status", "cevap yok"), seconds


async def wave(people: list[httpx.AsyncClient], documents: list[str], agents: int) -> list[tuple[str, float]]:
    return await asyncio.gather(*(ask(c, documents, QUESTIONS[i % len(QUESTIONS)], i < agents) for i, c in enumerate(people)))


def show(label: str, results: list[tuple[str, float]]) -> float:
    seconds = sorted(s for _, s in results)
    middle = statistics.median(seconds)
    counts = {k: sum(s == k for s, _ in results) for k in sorted({s for s, _ in results})}
    print(f"{label}: ortanca {middle:.1f} sn, en uzun {seconds[-1]:.1f} sn, sonuçlar {json.dumps(counts, ensure_ascii=False)}", flush=True)
    return middle


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--people", type=int, default=50)
    p.add_argument("--agents", type=int, default=5, help="ajan moduyla soran kullanıcı sayısı")
    p.add_argument("--pages", type=int, default=300)
    p.add_argument("--rounds", type=int, default=2, help="her durumda kaç dalga soru sorulacağı")
    a = p.parse_args()

    names = [f"yuk{i}" for i in range(a.people)]
    with psycopg.connect(os.environ["ADMIN_DATABASE_URL"], autocommit=True) as c:
        if c.execute("SELECT count(*) FROM users WHERE username NOT LIKE 'yuk%'").fetchone()[0]:
            sys.exit("Bu veritabanında gerçek kullanıcılar var. Yük denemesi yalnızca ayrı kurulumda çalışır.")
        for name in names:
            create_user(c, name, name, PASSWORD)
    people = [await login(n) for n in names]
    documents = [await upload(people[0], n, (DOCS / n).read_bytes(), True) for n in SHARED]
    if {await leave(people[0], d, "queued", "processing") for d in documents} != {"ready"}:
        sys.exit("Örnek belgeler işlenemedi.")

    warm = await wave(people[:4], documents, 0)  # ısınma, sayılmaz
    if not {"answered", "partial"} & {s for s, _ in warm}:
        sys.exit(f"Cevabı belgelerde olan sorular cevapsız kaldı, deneme yazma ve doğrulamayı yüklemiyor: {warm}")
    calm = show(f"Belge işlenmezken {a.rounds}×{a.people} soru", [r for _ in range(a.rounds) for r in await wave(people, documents, a.agents)])

    big, started = await upload(people[1], "Yuk_Denemesi.pdf", big_pdf(a.pages), False), time.monotonic()
    await leave(people[1], big, "queued")
    busy, overlapped = [], True
    for _ in range(a.rounds):
        busy += await wave(people, documents, a.agents)
        overlapped = overlapped and await status(people[1], big) == "processing"
    loaded = show(f"{a.pages} sayfa işlenirken {a.rounds}×{a.people} soru", busy)
    print(f"oran {loaded / calm:.2f}; belge bütün soru dalgaları boyunca işleniyordu: {'evet' if overlapped else 'hayır'}", flush=True)
    print(f"{a.pages} sayfalık belge: {await leave(people[1], big, 'queued', 'processing')}, {time.monotonic() - started:.0f} sn", flush=True)
    for c in people:
        await c.aclose()


if __name__ == "__main__":
    asyncio.run(main())
