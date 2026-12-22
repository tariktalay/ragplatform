"""Ölçüm arşivleri.

    python -m evaluation.archive filler --count 150      benzer ama ilgisiz kurgusal belgeler (ortak liste)
    python -m evaluation.archive filler --count 0        dolgu belgelerini siler
    python -m evaluation.archive variant kucuk --set chunking.text_max_tokens=200
                                                         aynı belgeler, başka parça ayarı, ayrı ölçüm kullanıcısı
Çalışırken worker servisi durdurulmuş olmalı; yoksa dosyası olmayan bu belgeleri o da almaya çalışır:
    docker compose stop worker

Ayrıştırma sonucu evaluation/parsed.json dosyasından okunur; o dosyayı bilgisayarda
`python -m evaluation.archive export` üretir (Docling gerektirir).
"""

import argparse
import asyncio
import hashlib
import json
import os
import random
from dataclasses import asdict
from pathlib import Path
from uuid import UUID

import httpx
from tokenizers import Tokenizer

from app.clients.embed import Embedder
from app.config import get_rag_config, get_settings
from app.db import Database
from app.ingest.accept import Accepted, create_document
from app.ingest.chunker import chunk
from app.ingest.parser import Block, ParsedDocument, ParsedPage, Span
from app.ingest.worker import Job, Worker
from app.rag_config import RagConfig
from evaluation.load import DOCS, evaluation_user

PARSED = Path(__file__).parent / "parsed.json"
FILLER_USER = "dolgu"

_FIRST = "Akasya Bozkır Çınar Doruk Ekinoks Fırtına Göktepe Hisar Ilgaz Kızılırmak Lale Meltem Nehir Orkide Pınar Sarp Toros Ufuk Yakamoz Zirve".split()
_SECOND = "Makina Kimya Döküm Elektronik Kompozit Kalıp Lojistik Boya Kablo Optik".split()
_SUBJECTS = ["çelik cıvata üretimi", "kompozit panel üretimi", "talaşlı imalat hizmeti", "ısıl işlem hizmeti", "kablo demeti üretimi",
             "ölçüm cihazı kalibrasyonu", "ambalaj ve taşıma hizmeti", "kimyasal malzeme tedariki"]
_CITIES = ["Kayseri", "Bursa", "İzmir", "Konya", "Gaziantep", "Kocaeli"]


def _contract(r: random.Random, name: str) -> list[tuple[str, str]]:
    n = r.choice
    days = lambda: n([7, 10, 14, 20, 25, 35, 40, 50, 75, 90, 120])  # noqa: E731
    return [
        ("Taraflar", f"Bu sözleşme, Örnek Uçak Parçaları A.Ş. ile {name} arasında imzalanmıştır. {name} bundan sonra Yüklenici olarak anılır."),
        ("Sözleşmenin Konusu", f"Sözleşmenin konusu {n(_SUBJECTS)} ve ürünlerin {n(_CITIES)} tesisine teslimidir."),
        ("Bedel", f"Birim fiyat {r.randint(100, 9000)},{r.randint(10, 99)} TL'dir. Fiyat {n([6, 9, 12, 18])} ay boyunca sabittir."),
        ("Ödeme Koşulları", f"Alıcı, bedeli fatura tarihinden itibaren {days()} gün içinde öder. Avans oranı %{n([5, 10, 15, 25, 30])} olarak uygulanır."),
        ("Teslim", f"Ürünler, sipariş tarihinden itibaren {days()} gün içinde teslim edilir. Kısmi teslimat Alıcı'nın onayına bağlıdır."),
        ("Gecikme Cezası", f"Geciken her gün için bedelin %{n(['0,1', '0,2', '0,3', '0,8', '1'])}'i oranında ceza uygulanır. Üst sınır %{n([5, 8, 12, 15])}'tir."),
        ("Garanti", f"Ürünler teslimden itibaren {n([6, 12, 30, 36, 48, 60])} ay garantilidir. Arızalı parçalar {days()} gün içinde değiştirilir."),
        ("Gizlilik", f"Taraflar öğrendikleri bilgileri sözleşme bittikten sonra {n([1, 2, 4, 7, 10])} yıl gizli tutar."),
        ("Mücbir Sebep", f"Mücbir sebep {n([2, 4, 6, 9, 14])} gün içinde karşı tarafa yazılı olarak bildirilir."),
        ("Fesih", f"Taraflar {days()} gün önceden bildirerek sözleşmeyi feshedebilir. Uyuşmazlıklarda {n(_CITIES)} Mahkemeleri yetkilidir."),
    ]


def _instruction(r: random.Random, name: str) -> list[tuple[str, str]]:
    n = r.choice
    return [
        ("Amaç", f"Bu talimat, {name} atölyesindeki {n(_SUBJECTS)} sırasında uyulacak kuralları belirler."),
        ("Ortam Koşulları", f"Atölye sıcaklığı {r.randint(16, 20)} ile {r.randint(21, 28)} °C arasında, bağıl nem %{r.randint(35, 75)}'in altında tutulur."),
        ("Muayene", f"Her partiden {r.randint(3, 30)} parça ölçülür. Ölçüm sonuçları {n([2, 3, 6, 8, 15])} yıl saklanır."),
        ("Bakım", f"Tezgâh yağı {r.randint(3, 40) * 100} saatte bir değiştirilir, filtreler {n([2, 4, 6, 8])} haftada bir temizlenir."),
        ("İzin ve Vardiya", f"Vardiya {n(['07.30', '08.15', '16.00'])}'da başlar. İzin talepleri {n([5, 8, 12, 20])} iş günü önce yapılır."),
        ("Uygunsuzluk", f"Uygunsuz parça {n([1, 4, 8, 24])} saat içinde ayrılır, rapor {n([2, 5, 7])} iş günü içinde hazırlanır."),
    ]


def filler_document(i: int) -> tuple[str, ParsedDocument]:
    r = random.Random(i)
    company = f"{_FIRST[i % len(_FIRST)]} {_SECOND[(i // len(_FIRST)) % len(_SECOND)]}"
    contract = i % 3 != 2
    sections = _contract(r, company) if contract else _instruction(r, company)
    title = "Tedarik Sözleşmesi" if contract else "Atölye Talimatı"
    blocks = [Block("text", t, 1 + k // 5, [Span(0, len(t), 1 + k // 5, None)], [title, f"Madde {k + 1}: {h}"]) for k, (h, t) in enumerate(sections)]
    pages = [ParsedPage(p, "\n".join(b.text for b in blocks if b.page == p), "text") for p in sorted({b.page for b in blocks})]
    return f"{company.replace(' ', '_')}_{'Sozlesmesi' if contract else 'Talimati'}_{i}.pdf", ParsedDocument(pages, blocks)


async def store(db: Database, worker: Worker, embedder: Embedder, count, user: UUID, name: str, doc: ParsedDocument, visibility: str) -> int:
    key = hashlib.sha256(f"{user}{name}".encode()).hexdigest()
    async with db.user_tx(user) as c:
        await c.execute("DELETE FROM documents WHERE owner_id = %s AND sha256 = %s", (user, key))
        document, _ = await create_document(c, user, Accepted(name, "application/pdf", key, len(doc.pages), b""), visibility)
        job = (await (await c.execute("SELECT id FROM ingestion_jobs WHERE document_id = %s", (document,))).fetchone())[0]
    chunks = chunk(doc, worker.cfg.chunking, name, count)
    vectors = await embedder.embed([f"{k.prefix}\n{k.text}".strip() for k in chunks])
    await worker._save(Job(job, document, 1), doc, chunks, vectors)
    return len(chunks)


def load_parsed() -> dict[str, ParsedDocument]:
    def block(b: dict) -> Block:
        return Block(**{**b, "spans": [Span(**s) for s in b["spans"]]})

    raw = json.loads(PARSED.read_text(encoding="utf-8"))
    return {name: ParsedDocument([ParsedPage(**p) for p in d["pages"]], [block(b) for b in d["blocks"]]) for name, d in raw.items()}


def export() -> None:
    from app.ingest.parser import LocalParser

    root = Path(__file__).parents[1]
    from app.rag_config import load_rag_config
    parser = LocalParser(root / "models", load_rag_config(root / "config/rag.toml").parsing)
    out = {}
    for path in sorted(DOCS.iterdir()):
        if path.suffix in (".pdf", ".jpg", ".png"):
            doc = parser.parse(path)
            out[path.name] = {"pages": [{k: v for k, v in asdict(p).items() if k not in ("image", "pictures")} for p in doc.pages],
                              "blocks": [asdict(b) for b in doc.blocks]}
    PARSED.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(len(out), "belge")


async def main() -> None:
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = args.add_subparsers(dest="command", required=True)
    sub.add_parser("export")
    f = sub.add_parser("filler")
    f.add_argument("--count", type=int, default=150)
    v = sub.add_parser("variant")
    v.add_argument("name")
    v.add_argument("--set", action="append", default=[])
    a = args.parse_args()
    if a.command == "export":
        return export()

    from evaluation.run import changed

    settings = get_settings()
    cfg: RagConfig = changed(get_rag_config(), getattr(a, "set", []))
    tokenizer = Tokenizer.from_file(str(settings.models_dir / "embed/tokenizer.json"))
    count = lambda t: len(tokenizer.encode(t, add_special_tokens=False).ids)  # noqa: E731
    db, worker_db = Database(settings.database_url, max_size=2), Database(os.environ["WORKER_DATABASE_URL"], max_size=2)
    await db.open()
    await worker_db.open()
    worker = Worker(worker_db, settings, cfg, None, None, None, count)
    user = evaluation_user(FILLER_USER if a.command == "filler" else f"olcum_{a.name}")
    async with db.user_tx(user) as c:
        await c.execute("DELETE FROM documents WHERE owner_id = %s", (user,))
    async with httpx.AsyncClient() as http:
        embedder = Embedder(settings, http)
        documents = [filler_document(i) for i in range(a.count)] if a.command == "filler" else list(load_parsed().items())
        total = 0
        for name, doc in documents:
            total += await store(db, worker, embedder, count, user, name, doc, "shared" if a.command == "filler" else "private")
    print(len(documents), "belge", total, "parça")
    await db.close()
    await worker_db.close()


if __name__ == "__main__":
    asyncio.run(main())
