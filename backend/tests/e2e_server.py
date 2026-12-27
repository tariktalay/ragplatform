"""Uçtan uca arayüz testlerinin sunucusu (web/tests): gerçek api, runner, worker ve veritabanı; yalnız modeller sahtedir.

    cd backend && uv run python -m tests.e2e_server 4181

Sahte dil modeli kuralla çalışır: soruda geçen sözcüğe göre, kendisine gösterilen kanıttan alıntı yapar.
"""

import asyncio
import json
import re
import sys
import tempfile
from functools import partial
from pathlib import Path

import httpx
import psycopg
import uvicorn

from app.agent.loop import AgentRunner
from app.answer.images import WithImages
from app.answer.standard import Answerer
from app.api.main import create_app
from app.clients.llm import ToolCall, ToolTurn, Usage
from app.config import Settings
from app.db import Database
from app.ingest.parser import LocalParser
from app.ingest.worker import ParserProcess, Worker
from app.migrate import migrate
from app.rag_config import load_rag_config
from app.retrieval.core import Retriever
from app.retrieval.query_prep import QueryPreparer
from app.runner import Runner
from app.users import create_user
from tests.conftest import PASSWORDS, ROOT, _admin_url, role_url
from tests.retrieval.conftest import FakeEmbedder, FakeReranker

PASSWORD = "deneme-parolasi-1"  # yalnızca bu geçici veritabanında
USED = Usage(900, 120, 0.0, 1)
KARAYEL, POYRAZ = "Karayel_Tedarik_Sozlesmesi.pdf", "Poyraz_Tedarik_Sozlesmesi.pdf"
FACTS = {  # sorudaki sözcük: (cümle, alıntı)
    "teslim": ("Ürünler, sipariş onayından itibaren 30 gün içinde teslim edilir.", "sipariş onayından itibaren 30 gün içinde teslim edilir"),
    "garanti": ("Ürünler, kabul tarihinden itibaren 24 ay garantilidir.", "kabul tarihinden itibaren 24 ay garantilidir"),
    "izin": ("Kullanılmayan iznin en fazla 10 iş günü sonraki yıla devredilir.", "en fazla 10 iş günü bir sonraki yıla devredilir"),
    "parça": ("Toplam 12 adet parça kabul edildi.", "Toplam 12 adet parça kabul edildi"),
}
CELLS = {("Teslim süresi", KARAYEL): ("30 gün", "sipariş onayından itibaren", "sipariş onayından itibaren 30 gün içinde teslim edilir"),
         ("Teslim süresi", POYRAZ): ("45 takvim günü", "avans hesaba geçince", "geçmesinden itibaren 45 takvim günü içinde teslim edilir"),
         ("Garanti süresi", KARAYEL): ("24 ay", "kabul tarihinden itibaren", "kabul tarihinden itibaren 24 ay garantilidir"),
         ("Garanti süresi", POYRAZ): ("18 ay", "teslim tarihinden itibaren", "teslim tarihinden itibaren 18 aydır")}


def cite(messages: list[dict], quote: str, document: str | None = None) -> list[dict]:
    shown = "\n".join(m["content"] or "" for m in messages)
    for id_, name, body in re.findall(r'<kanit id="(K\d+)" belge="([^"]+)"(?: \w+="[^"]*")*>\n(.*?)\n</kanit>', shown, re.S):
        if quote in " ".join(body.split()) and document in (None, name):
            return [{"evidence_id": id_, "quote": quote}]
    return []


class RuleLLM:
    async def structured(self, messages, schema, **_):
        await asyncio.sleep(0.15)  # canlı adımlar ekranda görülebilsin
        text = messages[-1]["content"]
        if schema.__name__ in ("_Support", "_Relevance"):
            reply = {"results": [{"n": r["n"], "supported": True} for r in json.loads(text)["satirlar"]]}
        elif schema.__name__ == "ImageReply":
            seen = "renk" in text[-1]["text"] and any(part["type"] == "image_url" for part in text)
            reply = {"seen_in_image": "top" if seen else "", "found": seen, "answer": "Top kırmızı." if seen else ""}
        elif schema.__name__ == "_Prepared":
            reply = {"question": re.findall(r"[^\n:>]+\?", text)[-1].strip(), "queries": [], "kind": "single"}
        elif schema.__name__ == "Answer":
            question = text.rsplit("Soru:", 1)[1].lower()
            if "bekle" in question:
                await asyncio.sleep(60)
            facts = [f for word, f in FACTS.items() if word in question and cite(messages, f[1])]
            reply = {"coverage": "full" if facts else "none", "missing": None, "calculations": [],
                     "sentences": [{"text": t, "citations": cite(messages, q)} for t, q in facts]}
        else:
            reply = {name: [] for name in schema.model_fields}
        return schema.model_validate(reply), USED

    async def with_tools(self, messages, tools, **_):
        await asyncio.sleep(0.3)
        headings = ["Teslim süresi", "Garanti süresi", "Gizli hüküm"]
        if not any(m["role"] == "tool" for m in messages):
            name, args = "search", {"queries": headings, "documents": ["B1", "B2"], "per_document": True}
        else:
            codes = dict(re.findall(r"(B\d+)\W+([\w.]+\.pdf)", "\n".join(m["content"] or "" for m in messages)))
            name, args = "submit_comparison", {"headings": headings, "documents": list(codes), "summary": [], "cells": [
                {"heading": h, "document": code, "status": "found", "value": x[0], "condition": x[1], "citations": cite(messages, x[2], d)}
                if (x := CELLS.get((h, d))) else {"heading": h, "document": code, "status": "missing", "value": None, "condition": None, "citations": []}
                for h in headings for code, d in codes.items()]}
        call = ToolCall("c1", name, args)
        message = {"role": "assistant", "content": "", "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}
        return ToolTurn(message, [call], USED)


async def read_image(_image: bytes) -> str:
    raise RuntimeError("testte görsel model yok")


async def upload(http: httpx.AsyncClient, username: str, names: list[str], shared: bool) -> None:
    http.cookies.clear()
    (await http.post("/api/login", json={"username": username, "password": PASSWORD})).raise_for_status()
    for name in names:
        data = (ROOT / "evaluation/documents" / name).read_bytes()
        (await http.post("/api/documents", params={"shared": shared}, files={"file": (name, data)})).raise_for_status()


async def main(port: int) -> None:
    if not (ROOT / "models/embed/tokenizer.json").exists():
        sys.exit("Arayüz testleri gerçek belge işler; models/ klasörü yok. Önce ./baslat.sh çalıştır.")
    base = _admin_url()
    name = f"e2e_{port}"
    for _ in range(60):
        try:
            with psycopg.connect(base, autocommit=True) as c:
                c.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
                c.execute(f"CREATE DATABASE {name}")
            break
        except psycopg.OperationalError:
            await asyncio.sleep(0.5)
    admin = base.rsplit("/", 1)[0] + "/" + name
    migrate(admin, PASSWORDS)
    with psycopg.connect(admin, autocommit=True) as c:
        for username, display in (("ayse", "Ayşe Yılmaz"), ("can", "Can Demir"), ("yeni", "Elif Kaya"), ("liste", "Deniz Ak")):
            create_user(c, username, display, PASSWORD)

    rag = load_rag_config(ROOT / "config/rag.toml")
    rag = rag.model_copy(update={"retrieval": rag.retrieval.model_copy(update={"answer_threshold": 0.0}),
                                 "agent": rag.agent.model_copy(update={"coverage_threshold": 1.0})})  # sahte sıralama puanları başka ölçekte
    with tempfile.TemporaryDirectory() as files:
        settings = Settings(files_dir=Path(files), models_dir=ROOT / "models")
        databases = {role: Database(role_url(admin, role), max_size=8) for role in ("app", "runner", "worker")}
        for d in databases.values():
            await d.open()
        llm = RuleLLM()
        retriever = Retriever(databases["runner"], rag.retrieval, FakeEmbedder(), FakeReranker())
        preparer = QueryPreparer(llm, rag.retrieval)
        modes = (Answerer(retriever, preparer, llm), AgentRunner(retriever, preparer, llm, rag.agent))
        runner = Runner(databases["runner"], settings, rag, *(WithImages(m, databases["runner"], llm, settings.files_dir) for m in modes), poll=0.5)
        process = ParserProcess(partial(LocalParser, settings.models_dir, rag.parsing, 4))
        worker = Worker(databases["worker"], settings, rag, process, FakeEmbedder().embed, read_image, lambda t: len(t.split()), retry_wait=0)
        app = create_app(settings, databases["app"])
        ready = asyncio.Event()

        @app.get("/ready")
        async def is_ready():
            await ready.wait()
            return {}

        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", timeout_graceful_shutdown=1))
        background = [asyncio.create_task(x) for x in (runner.serve(), worker.run_forever())]
        serving = asyncio.create_task(server.serve())
        try:
            while not server.started:
                await asyncio.sleep(0.05)
            async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as http:
                await upload(http, "can", ["Izin_Yonetmeligi_2026.pdf"], shared=True)
                await upload(http, "ayse", [KARAYEL, POYRAZ], shared=False)
                while any(d["status"] != "ready" for d in (await http.get("/api/documents")).json()):
                    await asyncio.sleep(0.2)
            ready.set()
            await serving
        finally:
            runner.stop()
            for t in background[1:]:
                t.cancel()
            await asyncio.gather(*background, return_exceptions=True)
            process.close()
            for d in databases.values():
                await d.close()


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1])))
