"""Soru setini gerçek sistemle koşar.

    docker compose run --rm evaluation python -m evaluation.run --stage retrieval
    ... --wide                                 bütün arşivde ara (Derin araştırma)
    ... --set retrieval.neighbors=0            tek ayarı değiştirerek ölç (yinelenebilir)
"""

import argparse
import asyncio
import time
import tomllib
from collections import defaultdict
from dataclasses import dataclass, field, replace
from uuid import UUID

import httpx

from app.clients.embed import Embedder
from app.clients.llm import LLM, Usage
from app.clients.rerank import Reranker, RerankUnavailable
from app.config import get_rag_config, get_settings
from app.db import Database
from app.rag_config import RagConfig
from app.retrieval.core import Retriever, Scope
from app.retrieval.query_prep import QueryPreparer, Turn
from app.text.quotes import find_quote
from evaluation.load import USER, evaluation_user
from evaluation.questions import Question, load_questions


class OneWay(Retriever):
    """Deney: yalnızca anlam ya da yalnızca kelime araması."""
    only: str

    async def _vector_ids(self, *args, **kw):
        return [] if self.only == "keyword" else await super()._vector_ids(*args, **kw)

    async def _keyword(self, *args, **kw):
        return [] if self.only == "vector" else await super()._keyword(*args, **kw)


class NoReranker:
    async def rerank(self, query, texts):
        raise RerankUnavailable("deneyde kapalı")


class CachedReranker:
    """Aynı soru-parça çifti bir kez puanlanır; ayar denemeleri birbirini beklemez."""

    def __init__(self, inner: Reranker):
        self.inner, self.cache = inner, {}

    async def rerank(self, query: str, texts: list[str]) -> list[float]:
        missing = [t for t in dict.fromkeys(texts) if (query, t) not in self.cache]
        if missing:
            for t, score in zip(missing, await self.inner.rerank(query, missing), strict=True):
                self.cache[query, t] = score
        return [self.cache[query, t] for t in texts]


@dataclass
class RetrievalRow:
    question: Question
    in_candidates: list[bool]
    in_top: list[bool]
    first: bool  # sıralamanın birinci parçası beklenen yerlerden biri mi?
    best_score: float
    evidence_tokens: int
    top_ids: list[UUID]
    missing: list[str] = field(default_factory=list)


def changed(cfg: RagConfig, changes: list[str]) -> RagConfig:
    data = cfg.model_dump()
    for change in changes:
        path, value = change.split("=", 1)
        section, key = path.split(".")
        if key not in data[section]:
            raise SystemExit(f"Böyle bir ayar yok: {path}")
        try:
            data[section][key] = tomllib.loads(f"v = {value}")["v"]
        except tomllib.TOMLDecodeError:
            data[section][key] = value
    return RagConfig.model_validate(data)


class Bench:
    """Ölçüm kullanıcısının belgeleriyle sohbet açar. Belge kümesi başına bir sohbet yeter."""

    def __init__(self, db: Database, user: UUID):
        self.db, self.user, self._chats = db, user, {}

    async def scope(self, question: Question, wide: bool) -> Scope:
        key = tuple(sorted(question.documents))
        if key not in self._chats:
            async with self.db.user_tx(self.user) as c:
                row = await (await c.execute("INSERT INTO conversations (user_id, title) VALUES (%s, 'ölçüm') RETURNING id", (self.user,))).fetchone()
                result = await c.execute(
                    """INSERT INTO conversation_documents (conversation_id, document_id, user_id)
                       SELECT %s, id, %s FROM documents WHERE name = ANY(%s) AND owner_id = %s""", (row[0], self.user, list(key), self.user))
                if result.rowcount != len(key):
                    raise SystemExit(f"Belgeler yüklü değil: {key}. Önce evaluation.load çalıştırın.")
            self._chats[key] = row[0]
        return Scope(self.user, self._chats[key], wide or question.wide)

    async def close(self) -> None:
        async with self.db.user_tx(self.user) as c:
            await c.execute("DELETE FROM conversations WHERE id = ANY(%s)", (list(self._chats.values()),))

    async def texts(self, ids: list[UUID]) -> list[tuple[str, str]]:
        async with self.db.user_tx(self.user) as c:
            return await (await c.execute("SELECT d.name, c.text FROM chunks c JOIN documents d ON d.id = c.document_id WHERE c.id = ANY(%s)", (ids,))).fetchall()


def contains(quote: str, text: str) -> bool:
    # Beklenen alıntı tablo satırıysa sütun ayracı farklı yazılmış olabilir.
    return find_quote(quote, text) is not None or find_quote(quote.replace(" | ", " "), text.replace(" | ", " ")) is not None


class CachedPreparer:
    """Hazırlanan sorgular saklanır: ayar denemeleri aynı sorgularla koşar ve ücret bir kez ödenir."""

    def __init__(self, inner: QueryPreparer):
        self.inner, self.cache = inner, {}
        self.seconds: list[float] = []
        self.usage = Usage()

    async def prepare(self, question: str, history: list[Turn], languages: set[str]):
        key = (question, *(t.question for t in history))
        if key not in self.cache:
            started = time.monotonic()
            self.cache[key], used = await self.inner.prepare(question, history, languages)
            self.seconds.append(time.monotonic() - started)
            self.usage += used
        return self.cache[key], Usage()

    async def rewrite(self, question: str, tried: list[str]):
        return await self.inner.rewrite(question, tried)

    async def warm(self, bench: "Bench", retriever: Retriever, questions: list[Question], wide: bool) -> None:
        """Uzak model çağrıları dörderli yapılır; ölçüm sırayla beklemez."""
        gate = asyncio.Semaphore(4)

        async def one(q: Question, languages: set[str]) -> None:
            async with gate:
                await self.prepare(q.text, [Turn(h) for h in q.history], languages)

        await asyncio.gather(*[one(q, await retriever.languages(await bench.scope(q, wide))) for q in questions])

    def report(self) -> str:
        seconds = sorted(self.seconds)
        return (f"sorgu hazırlama: {len(seconds)} çağrı, ortanca {seconds[len(seconds) // 2]:.1f} sn, en uzun {seconds[-1]:.1f} sn, "
                f"{self.usage.usd:.4f} dolar; yedeğe düşen {sum(p.fallback for p in self.cache.values())}")


async def retrieval_stage(bench: Bench, retriever: Retriever, questions: list[Question], wide: bool,
                          preparer: CachedPreparer | None = None) -> list[RetrievalRow]:
    rows = []
    for q in questions:
        scope = await bench.scope(q, wide)
        if wide:  # saf arşiv araması ölçülür; sohbetteki belgelere ayrılan yer sonucu olduğundan iyi göstermesin
            scope = replace(scope, conversation_id=None)
        text, queries = " ".join([*q.history[-1:], q.text]) if q.history else q.text, []
        if preparer:
            prepared, _ = await preparer.prepare(q.text, [Turn(h) for h in q.history], await retriever.languages(scope))
            queries = prepared.queries
            if q.history:
                text, queries = prepared.question, [q.text, *queries]
        result = await retriever.search(scope, text, queries)
        candidates = await bench.texts(result.candidate_ids)
        found = [(e.document_name, e.text) for e in result.items]
        in_candidates = [any(n == x.document and contains(x.quote, t) for n, t in candidates) for x in q.expected]
        in_top = [any(n == x.document and contains(x.quote, t) for n, t in found) for x in q.expected]
        first = await bench.texts(result.top_ids[:1])
        missing = [f"{'aday değil' if not c else 'sıralamada elendi'}: {x.document} s.{x.page} “{x.quote}”"
                   for x, c, t in zip(q.expected, in_candidates, in_top) if not t]
        is_first = any(n == x.document and contains(x.quote, t) for n, t in first for x in q.expected)
        rows.append(RetrievalRow(q, in_candidates, in_top, is_first, max((e.score or 0 for e in result.items), default=0),
                                 sum(e.token_count for e in result.items), result.top_ids, missing))
    return rows


def print_retrieval(rows: list[RetrievalRow], label: str, details: bool) -> None:
    answerable = [r for r in rows if r.question.answerable and r.question.expected]
    total = sum(len(r.in_top) for r in answerable)
    by_type: dict[str, list[RetrievalRow]] = defaultdict(list)
    for r in answerable:
        by_type[r.question.type].append(r)
    print(f"\n== {label}: ilk 30'da {sum(sum(r.in_candidates) for r in answerable)}/{total}, "
          f"birinci sırada {sum(r.first for r in answerable)}/{len(answerable)} soru, "
          f"kanıtta {sum(sum(r.in_top) for r in answerable)}/{total} beklenen yer; "
          f"tam bulunan soru {sum(all(r.in_top) for r in answerable)}/{len(answerable)}; "
          f"ortalama kanıt {sum(r.evidence_tokens for r in rows) / len(rows):.0f} token")
    if not details:
        return
    for kind, group in sorted(by_type.items()):
        print(f"  {kind:14} aday {sum(all(r.in_candidates) for r in group)}/{len(group)}  kanıt {sum(all(r.in_top) for r in group)}/{len(group)}")
    for r in answerable:
        for m in r.missing:
            print(f"  {r.question.id} {r.question.text!r}: {m}")
    print("  en düşük cevaplı puanlar:", [(r.question.id, round(r.best_score, 4)) for r in sorted(answerable, key=lambda r: r.best_score)[:6]])
    print("  cevapsız soruların puanları:", [(r.question.id, round(r.best_score, 4)) for r in sorted(rows, key=lambda r: -r.best_score) if not r.question.answerable])


async def stability(bench: Bench, retriever: Retriever, questions: list[Question], wide: bool, repeat: int, new_preparer) -> None:
    """Aynı soru birkaç kez hazırlanıp aranınca ilk sıradaki parçalar ne kadar aynı kalıyor?"""
    tops: list[list[set[UUID]]] = []
    for i in range(repeat):
        preparer = new_preparer()
        await preparer.warm(bench, retriever, questions, wide)
        rows = await retrieval_stage(bench, retriever, questions, wide, preparer)
        print_retrieval(rows, f"tekrar {i + 1}", details=False)
        print(preparer.report())
        tops.append([set(r.top_ids) for r in rows])
    pairs = [(x, y) for i in range(repeat) for j in range(i + 1, repeat) for x, y in zip(tops[i], tops[j])]
    print(f"\nilk sıradaki parçaların ortak kısmı: %{100 * sum(len(x & y) / len(x | y) for x, y in pairs) / len(pairs):.0f}")


async def main() -> None:
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--split", choices=["tuning", "final", "english"], default="tuning")
    args.add_argument("--stage", choices=["retrieval"], default="retrieval")
    args.add_argument("--wide", action="store_true")
    args.add_argument("--user", default=USER, help="ölçüm kullanıcısı; evaluation.archive variant ile açılanlar: olcum_<ad>")
    args.add_argument("--set", action="append", default=[], metavar="bölüm.ayar=değer")
    args.add_argument("--compare", action="append", default=[], metavar="ayar=değer[,ayar=değer]", help="her biri ayrı koşu; ayrıca: hazırlama, vector, keyword, sıralama-yok")
    args.add_argument("--repeat", type=int, default=0, help="sorgu hazırlamayı N kez yineleyip kararlılığını ölç")
    args.add_argument("--limit", type=int, default=0, help="yalnızca ilk N soru")
    a = args.parse_args()
    settings, base = get_settings(), changed(get_rag_config(), a.set)
    questions = load_questions(a.split)[:a.limit or None]
    db = Database(settings.database_url, max_size=4)
    await db.open()
    bench = Bench(db, evaluation_user(a.user))
    async with httpx.AsyncClient() as http:
        embedder, reranker = Embedder(settings, http), CachedReranker(Reranker(settings, http))
        preparer = CachedPreparer(QueryPreparer(LLM(settings, http), base.retrieval, timeout=30))
        try:
            if a.repeat:
                await stability(bench, Retriever(db, base.retrieval, embedder, reranker), questions, a.wide, a.repeat,
                                lambda: CachedPreparer(QueryPreparer(LLM(settings, http), base.retrieval, timeout=30)))
                return
            if any("hazırlama" in v for v in a.compare):
                await preparer.warm(bench, Retriever(db, base.retrieval, embedder, reranker), questions, a.wide)
            for variant in ["", *a.compare]:
                parts = [v for v in variant.split(",") if v]
                cfg = changed(base, [v for v in parts if "." in v])
                retriever = Retriever(db, cfg.retrieval, embedder, NoReranker() if "sıralama-yok" in parts else reranker)
                if only := next((v for v in parts if v in ("vector", "keyword")), None):
                    retriever.__class__, retriever.only = OneWay, only
                rows = await retrieval_stage(bench, retriever, questions, a.wide, preparer if "hazırlama" in parts else None)
                print_retrieval(rows, (variant or "seçili ayar") + (" (bütün arşiv)" if a.wide else ""), details=not variant)
            if preparer.seconds:
                print("\n" + preparer.report())
                for (question, *_), p in preparer.cache.items():
                    print(f"  [{p.kind}] {question!r} -> {p.question!r} {p.queries}")
        finally:
            await bench.close()
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
