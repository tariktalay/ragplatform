"""Soru setine gerçek modelle cevap yazdırır, puanlar ve her cevabı dosyaya kaydeder.

    docker compose run --rm evaluation python -m evaluation.answers --mode standard
    ... --mode baseline        tam metni tek istemde modele verir, arama ve doğrulama yoktur
    ... --wide                 bütün arşivde (Derin araştırma)
    ... --only A15,A16         yalnızca bu sorular
    ... --parallel 1           süre ölçümü için sırayla
    ... --split real           gerçek belgelerle dört sohbet; her soru, sistemin önceki cevaplarıyla birlikte sorulur
    ... --split shared         aynı soruların ortak belgelerle turu (önce evaluation.real_load --shared)

Standart modda modelin doğrulamadan önce yazdığı ilk cevap da kaydedilir (draft). Doğrulamanın ne kazandırıp ne kaybettirdiği
ayrı koşuların farkından değil, aynı cevabın iki hâlinden okunur: python -m evaluation.verification
"""

import argparse
import asyncio
import json
import os
import re
import time
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from decimal import Decimal
from pathlib import Path

import httpx
from pydantic import BaseModel

from app.agent.loop import AgentRunner
from app.answer.calculate import format_number
from app.answer.check import ABSENCE
from app.answer.schema import Answer, Calculation
from app.answer.standard import Answerer
from app.clients.embed import Embedder
from app.clients.llm import LLM, InvalidModelOutput, ModelUnavailable
from app.clients.rerank import Reranker
from app.config import get_rag_config, get_settings
from app.db import Database
from app.retrieval.core import Retriever
from app.retrieval.query_prep import QueryPreparer, Turn
from app.runner import HISTORY_LIMIT, _as_text, _split_places
from app.text.numbers import values
from app.text.quotes import find_quote
from app.text.turkish import fold
from evaluation.grade import grade, grade_cells
from evaluation.load import USER, USERS, evaluation_user
from evaluation.questions import Question, load_questions
from evaluation.run import Bench, changed

RESULTS = Path(__file__).parent / "results"

# Alanın adı önce "found" idi; model bazen cevap yerine bu sözcüğü yazıyordu ve bu, tabanın hatası sayılıyordu.
_BASELINE = """Aşağıdaki belgelere göre soruyu kısaca cevapla. Cevap belgelerde yoksa in_documents alanına false yaz."""


class BaselineAnswer(BaseModel):
    in_documents: bool
    answer: str


# Ürünün ABSENCE kuralı kendi yazdığı kalıpları arar; taban "yer almıyor", "doesn't specify" da diyebilir.
_ADMITS = re.compile(
    r"\b(?:yer almiyor|bulunmuyor|yazmiyor|belirtilmiyor|gecmiyor|verilmiyor|cevap verilemez|bos birakil\w+)\b|\b(?:belge|rapor|karar|kanun|form)\w* .{0,60}\byok(?:tur)?\b|"
    r"\b(?:not|cannot|no|none) (?:\w+ ){0,5}?(?:specif|stat|giv|list|contain|mention|includ|provid|say|answer|in the (?:document|form|manual|regulation|report))\w*|"
    r"\b(?:left|is|field) blank\b")


def admits_absence(answer: str) -> str | None:
    """Tabanın ayrı bir "bulunamayan" alanı yok, "belgede yazmıyor" sözünü cevabın içinde söylüyor. Bu uydurma sayılmaz."""
    plain = re.sub(r"n['’]t\b", " not", fold(answer))
    return answer if ABSENCE.search(plain) or _ADMITS.search(plain) else None


def unseen_numbers(answer: str, shown: list[str]) -> list[str]:
    """Cevapta olup modele gösterilen hiçbir metinde geçmeyen sayı ve tarihler. Not değildir; cevabın içindeki uydurmayı elle ararken ilk bakılacak yerdir."""
    known = {v for text in shown for found in values(text) for v in found}
    return [str(max(found, key=str)) for found in values(answer) if not found & known]


async def baseline(bench: Bench, llm: LLM, q: Question, turns: list[Turn] | None = None) -> dict:
    async with bench.db.user_tx(bench.user) as c:
        rows = await (await c.execute(
            """SELECT d.name, string_agg(p.text, E'\\n\\n' ORDER BY p.number) FROM documents d JOIN pages p ON p.document_id = d.id
               WHERE d.name = ANY(%s) AND d.owner_id = %s GROUP BY d.name ORDER BY d.name""", (q.documents, bench.user))).fetchall()
    documents = "\n\n".join(f"# {name}\n{text}" for name, text in rows)
    history = f"Önceki soru: {q.history[-1]}\n" if q.history else ""
    if turns:
        history = "Önceki konuşma:\n" + "\n".join(f"Soru: {t.question}\nCevap: {t.answer}" for t in turns) + "\n\n"
    reply, usage = await llm.structured([{"role": "system", "content": _BASELINE},
                                         {"role": "user", "content": f"{documents}\n\n{history}Soru: {q.text}"}], BaselineAnswer, pool="chat")
    answer = reply.answer if reply.in_documents else ""
    return {"status": "answered" if answer else "not_found", "answer": answer, "missing": admits_absence(answer), "usage": usage,
            "said": answer or "Cevap belgelerde yok.", "unseen": unseen_numbers(answer, [documents, history, q.text])}


_draft: ContextVar[list[Answer]] = ContextVar("draft")


class RecordingLLM(LLM):
    """Cevap modelinin yazdığını doğrulamadan önce kopyalar."""

    async def structured(self, messages, schema, **kw):
        reply, usage = await super().structured(messages, schema, **kw)
        if schema is Answer and (seen := _draft.get(None)) is not None:
            seen.append(reply.model_copy(deep=True))
        return reply, usage


def unchecked(c: Calculation) -> str:
    """Hesabı girdilerin alıntısına bakmadan yapar; doğrulama olmasaydı kullanıcı bunu görürdü."""
    numbers = [max((v for v in vs if isinstance(v, Decimal)), default=Decimal(0)) for i in c.inputs for vs in values(i.value)[:1]]
    if len(numbers) < 2:
        return ""
    a, b = numbers[:2]
    result = {"sum": sum(numbers), "difference": a - b, "product": a * b, "ratio": a / b if b else Decimal(0), "percent": a * b / 100}[c.op]
    return f"{c.label}: {format_number(result)} {c.unit or ''} (hesaplandı: {' ; '.join(i.value for i in c.inputs)})"


def as_shown(draft: Answer) -> dict:
    """İlk cevabın doğrulamasız görüneceği hâli. "none" diyen cevapta cümle zaten gösterilmiyor."""
    if draft.coverage == "none":
        return {"answer": "", "missing": draft.missing}
    return {"answer": "\n".join([s.text for s in draft.sentences] + list(filter(None, map(unchecked, draft.calculations)))), "missing": draft.missing}


async def ours(bench: Bench, answerer: Answerer | AgentRunner, q: Question, wide: bool, turns: list[Turn] | None = None) -> dict:
    steps, started = defaultdict(float), {}
    tools: list[str] = []
    searched: dict = {}

    async def emit(kind: str, data: dict) -> None:
        if data["state"] == "running":
            started.setdefault(data["id"], time.monotonic())
        else:
            steps[data["id"]] = round(steps[data["id"]] + time.monotonic() - started.pop(data["id"]), 2)
            if data["id"] == "tool":
                tools.append(f"{data['name']}: {data['input']}")
            searched.update({k: data[k] for k in ("queries", "sections", "documents") if k in data and data["id"] in ("prepare", "search")})

    drafts: list[Answer] = []
    _draft.set(drafts)
    r = await answerer.answer(q.text, [Turn(h) for h in q.history] if turns is None else turns, await bench.scope(q, wide), emit)
    lines = [s.text for s in r.sentences] + [f"{c.label}: {c.shown} (hesaplandı: {c.formula})" for c in r.calculations]
    places = [p for s in [*r.sentences, *r.calculations] for p in s.citations]
    table = None
    if r.table:
        names = {d["id"]: d["name"] for d in r.table["documents"]}
        table = [{"heading": c["heading"], "document": names[c["document_id"]], "status": c["status"], "value": c["value"], "condition": c["condition"]}
                 for c in r.table["cells"]]
        lines += [f"{c['heading']} / {c['document']}: {c['value'] or c['status']}{f' ({c['condition']})' if c['condition'] else ''}" for c in table]
        places += [p for c in r.table["cells"] if c["status"] == "found" for p in c["citations"]]
    shown = [f"{e.document_name.replace('_', ' ')} {e.heading} {e.text}" for e in r.evidence] + [q.text] + [f"{t.question} {t.answer}" for t in turns or []]
    written = [s.text for s in r.sentences] + [f"{c['value'] or ''} {c['condition'] or ''}" for c in table or []]  # hesaplar sayılmaz, sonucu sunucu çıkarır
    return {"said": _as_text(_split_places(r)[0]), "unseen": unseen_numbers("\n".join(written), shown), "status": r.status, "talk": r.talk, "answer": "\n".join(lines), "missing": r.missing, "dropped": r.dropped, "suggestion": r.suggestion,
            "error": r.error, "incomplete": r.incomplete, "question": r.question, "steps": steps, "searched": searched, "tools": tools, "table": table, "usage": r.usage, "rejected": r.rejected,
            "draft": as_shown(drafts[0]) if drafts and isinstance(answerer, Answerer) else None,
            "citations": [{"document": p.document_name, "page": p.page, "quote": p.quote} for p in places],
            "nearest": [f"{p.document_name} s.{p.page}" for p in r.nearest],
            "evidence_hit": [any(e.document_name == x.document and find_quote(x.quote.replace(" | ", " "), e.text.replace(" | ", " ")) is not None
                                 for e in r.evidence) for x in q.expected]}


def cites_expected(q: Question, row: dict) -> bool | None:
    """Beklenen her belge ve sayfa kaynaklarda gösterilmiş mi?"""
    if not q.answerable or "citations" not in row or not row["answer"]:
        return None
    shown = {(c["document"], c["page"]) for c in row["citations"]}
    return all(any((x.document, page) in shown for page in (x.page, *x.also)) for x in q.expected)


def conversations(questions: list[Question]) -> list[list[Question]]:
    """Aynı sohbetin soruları bir arada ve sırayla; sohbeti olmayan soru tek başına."""
    groups: dict[str, list[Question]] = {}
    for q in questions:
        groups.setdefault(q.conversation or q.id, []).append(q)
    return list(groups.values())


async def converse(group: list[Question], ask: Callable[[Question, list[Turn] | None], Awaitable[dict]]) -> list[dict]:
    """Bir sohbetin sorularını sırayla sorar. Geçmiş, uygulamanınki gibi kurulur (app/runner.py, _prepare): sistemin kendi cevapları,
    en çok HISTORY_LIMIT tur; sohbet mesajı ve yarıda kalan soru sayılmaz."""
    rows, turns = [], []
    for q in group:
        try:
            row = await ask(q, turns[-HISTORY_LIMIT:] if q.conversation else None)
        except (ModelUnavailable, InvalidModelOutput) as e:
            row = {"status": "error", "answer": "", "error": type(e).__name__, "usage": None}
        said = row.pop("said", None)
        if said is not None and row["status"] != "chat":
            turns.append(Turn(q.text, said))
        rows.append({"id": q.id, **row})
    return rows


def score(q: Question, row: dict, agent: bool) -> None:
    """Notları kaydın üstüne yazar. Koşu sırasında ve evaluation.regrade ile sonradan aynı kural çalışır."""
    row["grade"] = "wrong" if row["status"] == "error" else grade(q, row["answer"], refused=not row["answer"], missing=row.get("missing"))
    if row.get("draft"):
        row["draft"]["grade"] = grade(q, row["draft"]["answer"], refused=not row["draft"]["answer"], missing=row["draft"]["missing"])
    row["cited"] = cites_expected(q, row)
    if q.cells and agent:
        row["cells"] = grade_cells(q, row.get("table") or [])
        if row["status"] != "error":
            row["grade"] = "correct" if set(row["cells"]) == {"correct"} else "partial" if "correct" in row["cells"] else "wrong"


def summary(rows: list[dict]) -> str:
    def line(name: str, group: list[dict]) -> str:
        g = Counter(r["grade"] for r in group)
        cited = [r["cited"] for r in group if r["cited"] is not None]
        seconds = sorted(r["seconds"] for r in group)
        return (f"{name:14} doğru {g['correct']:2}/{len(group):2}  kısmi {g['partial']}  yanlış {g['wrong']}  gereksiz red {g['refused']}  "
                f"ilgili bilgi {g['related']}  uydurma {g['fabricated']}  kaynak {sum(cited)}/{len(cited)}  ortanca {seconds[len(seconds) // 2]:.1f} sn  "
                f"token {sum(r['tokens'] for r in group) // len(group)}  hata {sum(r['status'] == 'error' for r in group)}")

    groups = defaultdict(list)
    for r in rows:
        groups[r["type"]].append(r)
    cells = Counter(c for r in rows for c in r.get("cells") or [])
    return "\n".join([*[line(k, v) for k, v in sorted(groups.items())], line("TOPLAM", rows),
                      *([line("karşılaştırmasız", rest)] if (rest := [r for r in rows if r["type"] != "comparison"]) else []),
                      *([f"hücreler: doğru {cells['correct']}/{cells.total()}, " + ", ".join(f"{k} {v}" for k, v in cells.items() if k != "correct")] if cells else []),
                      f"ücret {sum(r['usd'] for r in rows):.4f} dolar, elenen cümle {sum(r.get('dropped') or 0 for r in rows)}"])


def require_writable(folder: Path = RESULTS) -> None:
    """Koşu ücretlidir; sonucun yazılamayacağı koşu bittikten sonra değil, başlamadan anlaşılsın."""
    folder.mkdir(exist_ok=True)
    if not os.access(folder, os.W_OK):
        raise SystemExit(f"{folder} klasörüne yazılamıyor. Linux'ta komuta kendi kullanıcını ekle: "
                         'docker compose run --rm --user "$(id -u):$(id -g)" evaluation ...')


async def main() -> None:
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--split", choices=["tuning", "final", "english", "real", "shared"], default="tuning")
    args.add_argument("--mode", choices=["baseline", "standard", "agent"], default="standard")
    args.add_argument("--wide", action="store_true")
    args.add_argument("--only", default="")
    args.add_argument("--parallel", type=int, default=4)
    args.add_argument("--set", action="append", default=[], metavar="bölüm.ayar=değer")
    args.add_argument("--rejected", action="store_true", help="elenen cümleleri nedeniyle yaz")
    args.add_argument("--name", default="", help="sonuç dosyasının adı")
    a = args.parse_args()
    if a.split == "shared" and a.mode == "baseline":
        raise SystemExit("Ortak belge turunda taban yok: taban arama yapmaz, eklenmemiş belgeyi göremez.")
    require_writable()
    settings, cfg = get_settings(), changed(get_rag_config(), a.set)
    questions = [q for q in load_questions(a.split) if not a.only or q.id in a.only.split(",")]
    db = Database(settings.database_url, max_size=a.parallel + 2)
    await db.open()
    bench = Bench(db, evaluation_user(USERS.get(a.split, USER)))
    gate = asyncio.Semaphore(a.parallel)
    async with httpx.AsyncClient() as http:
        llm = RecordingLLM(settings, http)
        retriever = Retriever(db, cfg.retrieval, Embedder(settings, http), Reranker(settings, http))
        preparer = QueryPreparer(llm, cfg.retrieval)
        answerer = AgentRunner(retriever, preparer, llm, cfg.agent) if a.mode == "agent" else Answerer(retriever, preparer, llm)

        seconds: dict[str, float] = {}

        async def ask(q: Question, turns: list[Turn] | None) -> dict:
            async with gate:
                started = time.monotonic()
                try:
                    return await (baseline(bench, llm, q, turns) if a.mode == "baseline" else ours(bench, answerer, q, a.wide, turns))
                finally:
                    seconds[q.id] = round(time.monotonic() - started, 2)

        async def talk(group: list[Question]) -> list[dict]:
            rows = []
            for q, row in zip(group, await converse(group, ask), strict=True):
                usage = row.pop("usage")
                rows.append({"id": q.id, "type": q.type, "lang": q.lang, "text": q.text, **row, "seconds": seconds[q.id],
                             "tokens": usage.tokens if usage else 0, "usd": usage.usd if usage else 0})
                score(q, rows[-1], agent=a.mode == "agent")
            return rows

        for q in questions:  # sohbetler önceden açılır, aynı anda iki kez açılmasın
            await bench.scope(q, a.wide)
        try:
            rows = [r for rows in await asyncio.gather(*[talk(g) for g in conversations(questions)]) for r in rows]
        finally:
            await bench.close()
    await db.close()
    name = a.name or f"{a.split}-{a.mode}{'-arsiv' if a.wide else ''}"
    (RESULTS / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(summary(rows))
    for r in rows:
        if r["grade"] != "correct" or r["cited"] is False:
            print(f"\n[{r['grade']}{'' if r['cited'] is not False else ', kaynak eksik'}] {r['id']} {r['text']}\n  durum {r['status']} {r.get('error') or ''} "
                  f"kanıtta {r.get('evidence_hit')} elenen {r.get('dropped')}\n  {r['answer'][:600]!r}\n  eksik: {r.get('missing')}")
        if a.rejected:
            for x in r.get("rejected") or []:
                print(f"  - {r['id']} {x['reason']}: {x['text']!r} <- {x['quotes']}")


if __name__ == "__main__":
    asyncio.run(main())
