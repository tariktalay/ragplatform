"""Seçilen modeller bu sistemle çalışır mı? Sistemin gerçekten kullandığı yedi işi, .env içindeki ayarla modellere yaptırır.

    docker compose up -d --wait        .env değiştiyse çıkış servisi yeni adresi ancak böyle alır
    docker compose run --rm evaluation python -m evaluation.model_check

Belge yüklemek gerekmez: cevaplarda arama yerine iki kısa hazır bölüm kullanılır. Birkaç kısa istek atar, ücretlidir. Cevap kalitesini ölçmez;
onun için evaluation.answers koşulur. Çıkış kodu 0: hepsi geçti, 1: en az biri geçmedi.
"""

import asyncio
import base64
import io
import math
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import httpx
from PIL import Image

from app.agent.loop import AgentRunner
from app.answer.schema import Result
from app.answer.standard import Answerer
from app.answer.verify import judge
from app.clients.embed import Embedder
from app.clients.llm import LLM, Usage
from app.clients.rerank import Reranker
from app.config import Settings, get_rag_config, get_settings
from app.ingest.vision import PROMPT
from app.rag_config import RagConfig
from app.retrieval.core import DocumentInfo, Evidence, Scope, SearchResult
from app.retrieval.query_prep import QueryPreparer, Turn
from app.text.turkish import fold
from evaluation.judge_cases import KARAYEL, KARAYEL_ODEME, POYRAZ, POYRAZ_GARANTI
from evaluation.questions import DOCS

SECTIONS = {KARAYEL: ("Madde 6: Teslim", "6.1 Ürünler, sipariş onayından itibaren 30 gün içinde Ankara tesisine teslim edilir."),
            POYRAZ: ("Madde 5: Teslim", "5.1 Yüklenici, ürünleri siparişten sonra 45 takvim günü içinde İzmir deposuna teslim eder.")}
UNRELATED = "Yemekhane hafta içi 12.00 ile 13.30 arasında açıktır."
QUESTION = "Karayel sözleşmesinde teslim süresi kaç gün?"
HINT = {"model_unavailable": "istek reddedildi, zaman aşımına uğradı ya da adrese ulaşılamadı; kodu için: docker compose logs llm-gateway",
        "invalid_output": "yanıt istenen JSON biçiminde değil: model json_schema desteklemiyor olabilir",
        "budget_exceeded": "harcama sınırı doldu ya da LLM_PRICE_IN ve LLM_PRICE_OUT yazılmadı"}


class TwoSections:
    """Arama servisi ve veritabanı olmadan, aramanın her zaman aynı iki bölümü döndürdüğü arşiv."""

    def __init__(self, cfg: RagConfig):
        self.cfg, now = cfg.retrieval, datetime(2026, 1, 1, tzinfo=UTC)
        self.documents = [DocumentInfo(uuid5(NAMESPACE_URL, name), name, "chat", "Deneme", now, 1) for name in SECTIONS]
        self.items = [Evidence(d.id, d.name, "chat", d.added_by, now, 1, *SECTIONS[d.name], [], 40, 0.9, [d.id]) for d in self.documents]

    async def languages(self, scope: Scope) -> set[str]:
        return {"tr"}

    async def list_documents(self, scope: Scope, name_filter: str | None = None) -> list[DocumentInfo]:
        return self.documents

    async def search(self, scope: Scope, question: str, queries: list[str], document_ids: list[UUID] | None = None, grouped: bool = False) -> SearchResult:
        found = [e for e in self.items if not document_ids or e.document_id in document_ids]
        return SearchResult(found, [e.document_id for e in found], [e.document_id for e in found], True)

    async def find_text(self, scope: Scope, phrase: str, document_id: UUID | None = None) -> list[Evidence]:
        return [e for e in self.items if fold(phrase) in fold(e.text) and document_id in (None, e.document_id)]

    async def read_pages(self, scope: Scope, document_id: UUID, first: int, last: int) -> list[Evidence]:
        return [e for e in self.items if e.document_id == document_id and first <= 1]

    async def overview(self, scope: Scope, question: str) -> tuple[list[Evidence], bool]:
        return self.items, True

    async def words_in(self, scope: Scope, documents: set[UUID], stems: list[str]) -> set[tuple[UUID, str]]:
        return {(e.document_id, w) for e in self.items if e.document_id in documents for w in stems if w in fold(f"{e.document_name} {e.heading} {e.text}")}


@dataclass
class Outcome:
    name: str
    ok: bool
    note: str
    seconds: float = 0.0
    tokens: int = 0


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / (math.hypot(*a) * math.hypot(*b) or 1)


async def _nothing(kind: str, data: dict) -> None:
    pass


def _judged(r: Result) -> tuple[bool, str, Usage]:
    if r.error:
        return False, f"{r.error}: {HINT.get(r.error, '')}", r.usage
    text = " ".join(s.text for s in r.sentences)
    if "30" not in text or not all(s.citations for s in r.sentences):
        why = ", ".join(f"{x['reason']}: {x['text']!r}" for x in r.rejected) or f"durum {r.status}, not {r.missing!r}"
        return False, f"kaynaklı cevap üretilemedi ({why})", r.usage
    return True, text, r.usage


async def run_checks(settings: Settings, cfg: RagConfig, http: httpx.AsyncClient) -> list[Outcome]:
    llm, archive, scope = LLM(settings, http), TwoSections(cfg), Scope(uuid4(), None, False)
    preparer = QueryPreparer(llm, cfg.retrieval)

    async def prepare() -> tuple[bool, str, Usage]:
        # Geçmiş olmadan model çağrılmaz (rag.toml, query_prep = "history"); devam sorusu her ayarda çağırır.
        p, used = await preparer.prepare("peki teslim süresi?", [Turn("Karayel sözleşmesinde ödeme süresi ne kadar?")], {"tr", "en"})
        return not p.fallback and "Karayel" in p.question, "zamanında geçerli JSON gelmedi; sistem önceki soruyu ekleyip arar" if p.fallback else p.question, used

    async def verify() -> tuple[bool, str, Usage]:
        rows = [{"cumle": "Karayel sözleşmesinde bedel 60 gün içinde ödenir.", "alintilar": [KARAYEL_ODEME]},
                {"cumle": "Karayel sözleşmesinde garanti süresi 18 aydır.", "alintilar": [POYRAZ_GARANTI]}]
        (good, bad), used = await judge("Karayel sözleşmesinde ödeme süresi ne kadar?", rows, llm)
        return good is None and bad is not None, f"doğru cümle {good or 'geçti'}, yanlış cümle {bad or 'GEÇTİ'}", used

    async def standard() -> tuple[bool, str, Usage]:
        return _judged(await Answerer(archive, preparer, llm).answer(QUESTION, [], scope, _nothing))

    async def agent() -> tuple[bool, str, Usage]:
        return _judged(await AgentRunner(archive, preparer, llm, cfg.agent).answer(QUESTION, [], scope, _nothing))

    async def image() -> tuple[bool, str, Usage]:
        out = io.BytesIO()
        Image.open(DOCS / "Servis_Formu.png").convert("RGB").save(out, "WEBP", quality=80)
        text, used = await llm.read_image(PROMPT, "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode())
        missing = [x for x in ("SF-3391", "HP200-1687", "4.120", "30 Haziran 2026") if x not in text]
        return not missing, f"okunamayan: {missing}" if missing else "aranan dört bilgi okundu", used

    passage = "\n".join([f"{KARAYEL} > {SECTIONS[KARAYEL][0]}", SECTIONS[KARAYEL][1]])

    async def embedding() -> tuple[bool, str, Usage]:
        question, near, far = await Embedder(settings, http).embed([QUESTION, passage, UNRELATED])
        if len(question) != settings.embed_dim:
            return False, f"vektör {len(question)} boyutlu, veritabanı {settings.embed_dim} bekliyor", Usage()
        a, b = _cosine(question, near), _cosine(question, far)
        return a > b, f"ilgili metin {a:.2f}, ilgisiz metin {b:.2f}", Usage()

    async def ranking() -> tuple[bool, str, Usage]:
        (near, far), limit = await Reranker(settings, http).rerank(QUESTION, [passage, UNRELATED]), cfg.retrieval.answer_threshold
        return far < limit <= near, f"ilgili metin {near:.4f}, ilgisiz metin {far:.4f}, rag.toml eşiği {limit}", Usage()

    async def one(name: str, work: Callable[[], Awaitable[tuple[bool, str, Usage]]]) -> Outcome:
        started = time.monotonic()
        try:
            ok, note, used = await work()
        except Exception as e:  # bir iş patlasa da ötekilerin sonucu görülsün
            ok, note, used = False, f"{type(e).__name__}: {e}"[:300], Usage()
        return Outcome(name, ok, note, time.monotonic() - started, used.tokens)

    # Hepsi aynı anda koşar; süreler bu yüzden tek başına sorulan bir sorununkinden biraz uzundur.
    return await asyncio.gather(*[one(*x) for x in (("Sorgu hazırlama", prepare), ("Doğrulama", verify), ("Standart mod", standard), ("Ajan modu", agent), ("Görüntü okuma", image),
                                                ("Arama modeli", embedding), ("Sıralama modeli", ranking))])


async def gateway_up(settings: Settings, http: httpx.AsyncClient) -> bool:
    """Çıkış servisi kapalıyken dil modeli işlerinin hepsi "modele ulaşılamadı" derdi ve suç modelde sanılırdı."""
    try:
        await http.get(httpx.URL(settings.llm_base_url).join("/health"), timeout=5)
    except httpx.TransportError:
        return False
    return True


async def main() -> int:
    settings = get_settings()
    print(f"Model: {settings.llm_model}   ek alanlar: {settings.llm_extra_body or 'yok'}\nArama: {settings.embed_model}   sıralama: {settings.rerank_model} ({settings.rerank_format})\n")
    async with httpx.AsyncClient() as http:
        if not await gateway_up(settings, http):
            sys.exit("Çıkış servisi (llm-gateway) çalışmıyor, model denenmedi. Önce: docker compose up -d --wait")
        rows = await run_checks(settings, get_rag_config(), http)
    print("| İş | Sonuç | Süre | Token | Not |\n|---|---|---|---|---|")
    for r in rows:
        print(f"| {r.name} | {'geçti' if r.ok else 'GEÇMEDİ'} | {r.seconds:.1f} sn | {r.tokens} | {r.note} |")
    return 0 if all(r.ok for r in rows) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
