"""Arama çekirdeği. İki mod da aynı işlevleri kullanır.

Kapsamı model değil sunucu belirler: her sorgu kullanıcının kimliğiyle açılan işlemde çalışır,
veritabanı kuralları görünmeyen satırı hiç döndürmez.
"""

import logging
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

import httpx
import openai
from psycopg.rows import class_row

from app.clients.embed import Embedder
from app.clients.rerank import Reranker, RerankUnavailable
from app.db import Database
from app.rag_config import RetrievalConfig
from app.text.turkish import fold, lower_tr

log = logging.getLogger(__name__)

Source = Literal["chat", "mine", "shared"]
MAX_PAGES_PER_READ = 5
MAX_FIND_RESULTS = 10
MAX_OVERVIEW_DOCUMENTS = 5
MAX_COMPARABLE = 10  # karşılaştırmada modele adı gösterilen belge
MAX_GROUPED_RERANK = 60  # karşılaştırmada sıralamaya giden toplam parça; CPU'da parça başına ~0,16 sn


class SearchUnavailable(Exception):
    """Arama modeli yanıt vermiyor."""


@dataclass(frozen=True)
class Scope:
    user_id: UUID
    conversation_id: UUID | None
    wide: bool  # Derin araştırma: sohbettekiler, kullanıcının belgeleri ve ortak belgeler


@dataclass
class DocumentInfo:
    id: UUID
    name: str
    source: Source
    added_by: str
    added_at: datetime
    page_count: int | None


@dataclass
class Evidence:
    document_id: UUID
    document_name: str
    source: Source
    added_by: str
    added_at: datetime
    page: int
    heading: str
    text: str
    spans: list[dict[str, Any]]
    token_count: int
    score: float | None = None
    chunk_ids: list[UUID] = field(default_factory=list)
    id: str = ""  # cevap üretilirken verilir: K1, K2...
    lang: str = "tr"


@dataclass
class SearchResult:
    items: list[Evidence]
    candidate_ids: list[UUID]  # sıralamaya girmeden önceki sıra
    top_ids: list[UUID]  # sıralamadan sonra seçilen parçalar
    reranked: bool


@dataclass
class Ranked:
    id: UUID
    page: int
    score: float


@dataclass
class _Chunk:
    id: UUID
    document_id: UUID
    document_name: str
    source: Source
    added_by: str
    added_at: datetime
    position: int
    kind: str
    page: int
    heading_path: list[str]
    prefix: str
    text: str
    token_count: int
    spans: list[dict[str, Any]]
    lang: str


_SCOPE = """scope AS MATERIALIZED (
    SELECT d.id, d.name, d.created_at, d.owner_id, d.page_count, coalesce(d.lang, 'tr') AS lang,
           CASE WHEN chat.document_id IS NOT NULL THEN 'chat' WHEN d.visibility = 'shared' THEN 'shared' ELSE 'mine' END AS source
    FROM documents d
    LEFT JOIN conversation_documents chat ON chat.document_id = d.id AND chat.conversation_id = %(conversation)s
    WHERE d.status = 'ready' AND (%(wide)s OR chat.document_id IS NOT NULL)
      AND (%(documents)s::uuid[] IS NULL OR d.id = ANY(%(documents)s::uuid[])))"""

_CHUNK = """SELECT c.id, c.document_id, s.name AS document_name, s.source, u.display_name AS added_by, s.created_at AS added_at,
                   c.position, c.kind, c.page, c.heading_path, c.prefix, c.text, c.token_count, c.spans, s.lang
            FROM chunks c JOIN scope s ON s.id = c.document_id JOIN users u ON u.id = s.owner_id"""

_VECTOR = f"""WITH {_SCOPE}
    SELECT c.id FROM chunks c JOIN scope s ON s.id = c.document_id
    ORDER BY c.embedding <=> %(vector)s::vector, c.id LIMIT %(limit)s"""

# Postgres'in ts_rank'i bütün kelimeleri eşit sayar. Burada her kelimenin puanı nadirliğiyle çarpılır;
# nadirlik yalnızca bu kullanıcının bu soruda görebildiği parçalardan hesaplanır.
_KEYWORD = f"""WITH {_SCOPE},
    visible AS MATERIALIZED (SELECT c.id, c.page, c.tsv_stem, c.tsv_plain FROM chunks c JOIN scope s ON s.id = c.document_id),
    lexemes AS (
        SELECT DISTINCT true AS stem, lexeme FROM unnest(to_tsvector('turkish', %(lower)s) || to_tsvector('english', %(lower)s))
        UNION SELECT false, lexeme FROM unnest(to_tsvector('simple', %(folded)s))),
    terms AS (
        SELECT stem, lexeme, ('''' || replace(replace(lexeme, '\\', '\\\\'), '''', '''''') || '''')::tsquery AS query FROM lexemes),
    hits AS (
        SELECT v.id, v.page, t.stem, t.lexeme, ts_rank(%(weights)s::real[], CASE WHEN t.stem THEN v.tsv_stem ELSE v.tsv_plain END, t.query, 1) AS rank
        FROM terms t JOIN visible v ON CASE WHEN t.stem THEN v.tsv_stem ELSE v.tsv_plain END @@ t.query),
    weights AS (
        SELECT stem, lexeme, CASE WHEN %(rarity)s
            THEN ln(1 + ((SELECT count(*) FROM visible) - count(*) + 0.5) / (count(*) + 0.5)) ELSE 1 END AS weight
        FROM hits GROUP BY stem, lexeme)
    SELECT id, page, sum(rank * weight)::float8 AS score
    FROM hits JOIN weights USING (stem, lexeme) GROUP BY id, page ORDER BY score DESC, id LIMIT %(limit)s"""

_FOLDED_TEXT = """translate(lower(translate(c.text, 'IİÇĞÖŞÜÂÎÛ', 'iiçğöşüâîû')), 'ıçğöşüâîû', 'icgosuaiu')"""


class Retriever:
    def __init__(self, db: Database, cfg: RetrievalConfig, embedder: Embedder, reranker: Reranker):
        self.db, self.cfg, self.embedder, self.reranker = db, cfg, embedder, reranker

    @staticmethod
    def _params(scope: Scope, documents: list[UUID] | None = None, **extra) -> dict[str, Any]:
        return {"conversation": scope.conversation_id, "wide": scope.wide, "documents": documents, **extra}

    # Araçlar -----------------------------------------------------------------------------

    async def list_documents(self, scope: Scope, name_filter: str | None = None) -> list[DocumentInfo]:
        async with self.db.user_tx(scope.user_id) as c, c.cursor(row_factory=class_row(DocumentInfo)) as cur:
            await cur.execute(f"""WITH {_SCOPE} SELECT s.id, s.name, s.source, u.display_name AS added_by, s.created_at AS added_at,
                                  s.page_count FROM scope s JOIN users u ON u.id = s.owner_id ORDER BY s.name""", self._params(scope))
            documents = await cur.fetchall()
        wanted = fold(name_filter or "").split()
        return [d for d in documents if all(w in fold(d.name) for w in wanted)]

    async def languages(self, scope: Scope) -> set[str]:
        """Kapsamdaki belgelerin dilleri. Boşsa aranacak belge yoktur."""
        async with self.db.user_tx(scope.user_id) as c:
            rows = await c.execute(f"""WITH {_SCOPE} SELECT DISTINCT coalesce(d.lang, 'tr') FROM documents d JOIN scope s ON s.id = d.id""",
                                   self._params(scope))
            return {r[0] for r in await rows.fetchall()}

    async def find_text(self, scope: Scope, phrase: str, document_id: UUID | None = None) -> list[Evidence]:
        """Birebir geçen ifadeyi bulur: parça numarası, madde adı gibi."""
        phrase = " ".join(fold(phrase).split())
        if not any(ch.isalnum() for ch in phrase):
            return []
        params = self._params(scope, [document_id] if document_id else None, phrase=phrase, limit=MAX_FIND_RESULTS)
        async with self.db.user_tx(scope.user_id) as c, c.cursor(row_factory=class_row(_Chunk)) as cur:
            await cur.execute(f"""WITH {_SCOPE} {_CHUNK} WHERE position(%(phrase)s in {_FOLDED_TEXT}) > 0
                                  ORDER BY s.name, c.position LIMIT %(limit)s""", params)
            return [_merge([k]) for k in await cur.fetchall()]

    async def words_in(self, scope: Scope, documents: set[UUID], stems: list[str]) -> set[tuple[UUID, str]]:
        """Verilen sözcük başlarından hangileri belgelerin herhangi bir yerinde geçiyor? stems: app.answer.subject.word_stem çıktısı."""
        text = _FOLDED_TEXT.replace("c.text", "c.prefix || ' ' || c.text")
        async with self.db.user_tx(scope.user_id) as c:
            rows = await c.execute(f"""WITH {_SCOPE} SELECT s.id, w FROM scope s CROSS JOIN unnest(%(stems)s::text[]) w
                                       WHERE EXISTS (SELECT 1 FROM chunks c WHERE c.document_id = s.id AND position(w in replace({text}, '-', '')) > 0)""",
                                   self._params(scope, list(documents), stems=stems))
            return {(d, w) for d, w in await rows.fetchall()}

    async def read_pages(self, scope: Scope, document_id: UUID, first: int, last: int) -> list[Evidence]:
        params = self._params(scope, [document_id], first=first, last=last)
        async with self.db.user_tx(scope.user_id) as c, c.cursor(row_factory=class_row(_Chunk)) as cur:
            await cur.execute(f"""WITH {_SCOPE} {_CHUNK} WHERE c.page BETWEEN %(first)s AND %(last)s ORDER BY c.position""", params)
            chunks = await cur.fetchall()
        by_page: dict[int, list[_Chunk]] = defaultdict(list)
        for k in chunks:
            by_page[k.page].append(k)
        return [_merge(by_page[p], with_headings=True) for p in sorted(by_page)[:MAX_PAGES_PER_READ]]

    async def overview(self, scope: Scope, question: str) -> tuple[list[Evidence], bool]:
        """"Bu belge ne anlatıyor?" gibi soruların kanıtı. Böyle bir soru hiçbir parçaya benzemez, bu yüzden benzerlikle aranmaz:
        belgenin başından sonuna, her başlıktan başlayarak bütçe kadar parça alınır. İkinci değer, belgenin tamamının sığıp sığmadığıdır."""
        documents = await self.list_documents(scope)
        chosen = _mentioned(question, documents) or [d for d in documents if d.source == "chat"]
        chosen = chosen[:MAX_OVERVIEW_DOCUMENTS]
        if not chosen:
            return [], True
        params = self._params(scope, [d.id for d in chosen])
        async with self.db.user_tx(scope.user_id) as c, c.cursor(row_factory=class_row(_Chunk)) as cur:
            await cur.execute(f"WITH {_SCOPE} {_CHUNK} ORDER BY c.position", params)
            chunks = await cur.fetchall()
        items, complete = [], True
        for d in chosen:
            own = [k for k in chunks if k.document_id == d.id]
            picked = _spread(own, self.cfg.evidence_max_tokens // len(chosen))
            complete &= len(picked) == len(own)
            groups: list[list[_Chunk]] = []
            for k in picked:
                if groups and groups[-1][-1].position == k.position - 1 and groups[-1][-1].heading_path == k.heading_path:
                    groups[-1].append(k)
                else:
                    groups.append([k])
            items += [_merge(g) for g in groups]
        return items, complete

    async def comparable(self, scope: Scope, question: str) -> list[DocumentInfo]:
        """Karşılaştırılıyor olabilecek belgeler: önce soruda adı geçenler, sonra sohbete eklenenler."""
        documents = await self.list_documents(scope)
        named = _mentioned(question, documents)
        return [*named, *(d for d in documents if d.source == "chat" and d not in named)][:MAX_COMPARABLE]

    async def search(self, scope: Scope, question: str, queries: list[str], document_ids: list[UUID] | None = None,
                     grouped: bool = False, budget: int | None = None) -> SearchResult:
        """budget yalnız grouped aramada: her başlık ve belge çiftinin en iyisi her zaman girer, sonrakiler bütçe kadar."""
        if grouped:
            return await self._grouped(scope, queries or [question], document_ids, budget)
        texts = _unique([question, *queries])
        weights = [self.cfg.original_query_weight] + [1.0] * (len(texts) - 1)
        vectors = await self._embed(texts)
        async with self.db.user_tx(scope.user_id) as c:
            order = await self._fuse(c, self._params(scope, document_ids), texts, weights, vectors)
            in_chat: list[UUID] = []
            if scope.wide and scope.conversation_id:
                in_chat = await self._fuse(c, self._params(replace(scope, wide=False), document_ids), texts, weights, vectors)
            order = list(dict.fromkeys([*in_chat[:self.cfg.rerank_candidates // 2], *order]))
            chunks = _without_copies(await self._load(c, scope, order))
        ranked, scores = await self._rerank(question, chunks[:self.cfg.rerank_candidates])
        top = self._select(ranked, scores) if in_chat else ranked[:self.cfg.top_k]
        items = await self._with_neighbors(scope, top, scores)
        return SearchResult(items, order, [k.id for k in top], scores is not None)

    async def _fuse(self, c, params: dict, texts: list[str], weights: list[float], vectors: list[list[float]]) -> list[UUID]:
        fused: dict[UUID, float] = defaultdict(float)
        for text, weight, vector in zip(texts, weights, vectors, strict=True):
            for ranking in (await self._vector_ids(c, params, vector), [r.id for r in await self._keyword(c, params, text)]):
                for rank, chunk_id in enumerate(ranking, 1):
                    fused[chunk_id] += weight / (self.cfg.rrf_k + rank)
        return sorted(fused, key=lambda i: (-fused[i], str(i)))[:self.cfg.candidates_per_search]

    def _select(self, ranked: list[_Chunk], scores: dict[UUID, float] | None) -> list[_Chunk]:
        """Bütün arşivde ararken sonuçların üçte biri, konuyla ilgiliyse, sohbete eklenen belgelere ayrılır.
        "Bu sözleşmede" denince benzer onlarca sözleşme arasında kaybolmasınlar."""
        reserved = [k for k in ranked if k.source == "chat" and (scores is None or scores[k.id] >= self.cfg.answer_threshold)]
        reserved = reserved[:max(1, self.cfg.top_k // 3)]
        chosen = {k.id for k in reserved}
        for k in ranked:
            if len(chosen) >= self.cfg.top_k:
                break
            chosen.add(k.id)
        return [k for k in ranked if k.id in chosen]

    async def keyword_ranking(self, scope: Scope, text: str) -> list[Ranked]:
        async with self.db.user_tx(scope.user_id) as c:
            return await self._keyword(c, self._params(scope), text)

    # Adımlar -----------------------------------------------------------------------------

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        try:
            return await self.embedder.embed(texts)
        except (openai.OpenAIError, httpx.HTTPError) as e:
            raise SearchUnavailable(type(e).__name__) from e

    async def _vector_ids(self, c, params: dict, vector: list[float], limit: int | None = None) -> list[UUID]:
        rows = await c.execute(_VECTOR, {**params, "vector": vector, "limit": limit or self.cfg.candidates_per_search})
        return [r[0] for r in await rows.fetchall()]

    async def _keyword(self, c, params: dict, text: str, limit: int | None = None) -> list[Ranked]:
        async with c.cursor(row_factory=class_row(Ranked)) as cur:
            await cur.execute(_KEYWORD, {**params, "lower": lower_tr(text), "folded": fold(text), "rarity": self.cfg.keyword_rarity,
                                         "weights": [1 / self.cfg.heading_weight] * 3 + [1.0],
                                         "limit": limit or self.cfg.candidates_per_search})
            return await cur.fetchall()

    async def _load(self, c, scope: Scope, ids: list[UUID]) -> list[_Chunk]:
        async with c.cursor(row_factory=class_row(_Chunk)) as cur:
            await cur.execute(f"WITH {_SCOPE} {_CHUNK} WHERE c.id = ANY(%(ids)s)", self._params(scope, ids=ids))
            by_id = {k.id: k for k in await cur.fetchall()}
        return [by_id[i] for i in ids if i in by_id]

    async def _rerank(self, question: str, chunks: list[_Chunk]) -> tuple[list[_Chunk], dict[UUID, float] | None]:
        if not chunks:
            return [], {}
        try:
            values = await self.reranker.rerank(question, [f"{k.prefix}\n{k.text}".strip() for k in chunks])
        except RerankUnavailable as e:
            log.warning("rerank unavailable: %s", e)
            return chunks, None
        scores = {k.id: v for k, v in zip(chunks, values, strict=True)}
        return sorted(chunks, key=lambda k: -scores[k.id]), scores

    async def _with_neighbors(self, scope: Scope, top: list[_Chunk], scores: dict[UUID, float] | None) -> list[Evidence]:
        """Bulunan parçanın aynı başlıktaki komşularını ekler. Bütçe önce bulunan parçalara harcanır."""
        chosen = {(k.document_id, k.position): k for k in top}
        budget = self.cfg.evidence_max_tokens - sum(k.token_count for k in top)
        wanted = {(k.document_id, k.position + step * side): k for step in range(1, self.cfg.neighbors + 1)
                  for k in top for side in (1, -1)}
        wanted = {key: k for key, k in wanted.items() if key not in chosen}
        if wanted and budget > 0:
            async with self.db.user_tx(scope.user_id) as c, c.cursor(row_factory=class_row(_Chunk)) as cur:
                await cur.execute(f"""WITH {_SCOPE} {_CHUNK} WHERE (c.document_id, c.position) IN
                                      (SELECT * FROM unnest(%(docs)s::uuid[], %(positions)s::int[]))""",
                                  self._params(scope, docs=[d for d, _ in wanted], positions=[p for _, p in wanted]))
                found = {(k.document_id, k.position): k for k in await cur.fetchall()}
            for key, origin in wanted.items():
                k = found.get(key)
                if k and k.heading_path == origin.heading_path and k.token_count <= budget:
                    chosen[key] = k
                    budget -= k.token_count
        groups: list[list[_Chunk]] = []
        for key in sorted(chosen, key=lambda x: (str(x[0]), x[1])):  # art arda gelen parçalar tek kanıt olur
            k = chosen[key]
            last = groups[-1][-1] if groups else None
            if last and last.document_id == k.document_id and last.position == k.position - 1 and last.heading_path == k.heading_path:
                groups[-1].append(k)
            else:
                groups.append([k])
        rank = {k.id: i for i, k in enumerate(top)}
        best = [min((k for k in g if k.id in rank), key=lambda k: rank[k.id], default=None) for g in groups]
        items = [(rank[b.id], _merge(g, main=b, score=scores.get(b.id) if scores is not None else None))
                 for g, b in zip(groups, best) if b]
        return [e for _, e in sorted(items, key=lambda x: x[0])]

    async def _grouped(self, scope: Scope, queries: list[str], document_ids: list[UUID] | None, budget: int | None = None) -> SearchResult:
        """Her başlık ve her belge için ayrı arama; karşılaştırmada hiçbir belge ötekinin gölgesinde kalmaz."""
        queries = _unique(queries)
        vectors = await self._embed(queries)
        documents = [d for d in await self.list_documents(scope) if document_ids is None or d.id in document_ids]
        per_pair = min(self.cfg.grouped_candidates, max(2, MAX_GROUPED_RERANK // max(1, len(documents) * len(queries))))
        pairs: list[tuple[str, list[_Chunk]]] = []
        async with self.db.user_tx(scope.user_id) as c:
            for document in documents:
                params = self._params(scope, [document.id])
                for query, vector in zip(queries, vectors, strict=True):
                    fused: dict[UUID, float] = defaultdict(float)
                    for ranking in (await self._vector_ids(c, params, vector, 2 * self.cfg.grouped_candidates),
                                    [r.id for r in await self._keyword(c, params, query, 2 * self.cfg.grouped_candidates)]):
                        for rank, chunk_id in enumerate(ranking, 1):
                            fused[chunk_id] += 1 / (self.cfg.rrf_k + rank)
                    order = sorted(fused, key=lambda i: (-fused[i], str(i)))[:per_pair]
                    pairs.append((query, await self._load(c, scope, order)))
        chosen: dict[UUID, tuple[_Chunk, float | None]] = {}
        candidates: list[UUID] = []
        by_pair: list[list[_Chunk]] = []
        reranked = True
        for query, chunks in pairs:
            candidates += [k.id for k in chunks if k.id not in candidates]
            ranked, scores = await self._rerank(query, chunks) if reranked else (chunks, None)
            reranked = scores is not None
            by_pair.append(ranked[:self.cfg.grouped_results])
            for k in by_pair[-1]:
                score = scores[k.id] if scores is not None else None
                if k.id not in chosen or (score or 0) > (chosen[k.id][1] or 0):
                    chosen[k.id] = (k, score)
        if budget is not None:
            order = {d.id: i for i, d in enumerate(documents)}
            kept = _within(by_pair, budget)
            chosen = dict(sorted(((i, c) for i, c in chosen.items() if i in kept), key=lambda x: (order[x[1][0].document_id], x[1][0].position)))
        return SearchResult([_merge([k], score=s) for k, s in chosen.values()], candidates, list(chosen), reranked)


def _within(by_pair: list[list[_Chunk]], budget: int) -> set[UUID]:
    kept: set[UUID] = set()
    for rank in range(max(map(len, by_pair), default=0)):
        for k in [chunks[rank] for chunks in by_pair if len(chunks) > rank]:
            if k.id not in kept and (rank == 0 or k.token_count <= budget):
                kept.add(k.id)
                budget -= k.token_count
    return kept


def _words(text: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", fold(text)) if len(w) >= 4}


def _mentioned(question: str, documents: list[DocumentInfo]) -> list[DocumentInfo]:
    """Soruda adı geçen belgeler. Birden çok belgede ortak olan kelime ("sözleşmesi") ayırt edici sayılmaz."""
    names = [_words(d.name.rsplit(".", 1)[0]) for d in documents]
    asked = _words(question)
    common = {w for w in set().union(*names) if sum(w in n for n in names) > 1} if len(documents) > 1 else set()
    return [d for d, n in zip(documents, names) if n - common and asked & (n - common)]


def _spread(chunks: list[_Chunk], budget: int) -> list[_Chunk]:
    """Önce her başlığın ilk parçası, sığmıyorsa belgeye eşit aralıkla yayılmış olanlar; yer kalırsa ötekiler."""
    if sum(k.token_count for k in chunks) <= budget:
        return chunks
    openings = [k for i, k in enumerate(chunks) if not i or chunks[i - 1].heading_path != k.heading_path]
    average = max(1, sum(k.token_count for k in openings) // len(openings))
    wanted = max(1, min(len(openings), budget // average))
    even = [openings[round(i * (len(openings) - 1) / max(1, wanted - 1))] for i in range(wanted)]
    picked: dict[int, _Chunk] = {}
    for k in [*even, *openings, *chunks]:
        if k.position not in picked and k.token_count <= budget:
            picked[k.position] = k
            budget -= k.token_count
    return [picked[p] for p in sorted(picked)]


def _unique(texts: Iterable[str]) -> list[str]:
    """Aynı sorgular bir kez aranır; asıl soru her zaman ilk sırada kalır."""
    seen: dict[str, str] = {}
    for t in texts:
        if t.strip():
            seen.setdefault(fold(t).strip(), t.strip())
    return list(seen.values()) or [""]


def _without_copies(chunks: list[_Chunk]) -> list[_Chunk]:
    """Aynı belgenin kopyaları tek sayılır. Başka belgede geçen aynı cümle ayrı kanıttır."""
    seen: set[tuple[str, str]] = set()
    return [k for k in chunks if (key := (k.prefix, k.text)) not in seen and not seen.add(key)]


def _merge(chunks: list[_Chunk], main: _Chunk | None = None, score: float | None = None, with_headings: bool = False) -> Evidence:
    main = main or chunks[0]
    text, spans, heading = "", [], None
    header = chunks[0].text.split("\n", 1)[0] if chunks[0].kind == "table" else None
    for i, k in enumerate(chunks):
        if with_headings and k.heading_path and k.heading_path != heading:
            text += ("\n" if text else "") + k.heading_path[-1]
            heading = k.heading_path
        body, cut = k.text, 0
        if i and k.kind == "table" and header and body.startswith(header + "\n"):
            cut = len(header) + 1  # tablonun başlığı birleşen parçada bir kez yazılır
        offset = len(text) + (1 if text else 0) - cut
        text += ("\n" if text else "") + body[cut:]
        spans += [{**s, "start": s["start"] + offset, "end": s["end"] + offset} for s in k.spans if s["end"] > cut]
    return Evidence(main.document_id, main.document_name, main.source, main.added_by, main.added_at, main.page,
                    " > ".join(main.heading_path), text, spans, sum(k.token_count for k in chunks), score, [k.id for k in chunks], lang=main.lang)
