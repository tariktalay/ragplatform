"""Gerçek modelle, elle koşulur:

    docker compose run -d --rm --name canli-gateway -p 127.0.0.1:18080:8080 llm-gateway
    LIVE_GATEWAY=http://127.0.0.1:18080 uv run --project backend pytest -m live -q
"""

import os

import httpx
import pytest

from app.clients.llm import LLM
from app.config import Settings
from app.retrieval.query_prep import QueryPreparer, Turn
from app.text.turkish import fold

pytestmark = pytest.mark.live


@pytest.fixture
async def prepare(rag):
    base = os.environ["LIVE_GATEWAY"]
    async with httpx.AsyncClient() as http:
        llm = LLM(Settings(llm_base_url=f"{base}/llm/v1", helper_base_url=f"{base}/helper/v1"), http)

        async def go(question, history, languages):
            prepared, _ = await QueryPreparer(llm, rag.retrieval.model_copy(update={"query_prep": "always"}), timeout=30).prepare(question, history, languages)
            assert not prepared.fallback
            return prepared
        yield go


DELIVERY = Turn("Karayel sözleşmesinde teslim süresi nedir?", "Teslim süresi, sipariş onayından itibaren 30 gündür.")


async def test_follow_up_becomes_standalone(prepare):
    p = await prepare("peki cezası?", [DELIVERY], {"tr"})
    assert "karayel" in fold(p.question) and "ceza" in fold(p.question)


@pytest.mark.parametrize("question", ["peki yıllık izin kaç gün?", "peki yıllık izin talebi kaç gün önce girilmeli?",
                                      "Kimyasal depoda nem en fazla kaç olabilir?", "HP-200 pompasının ağırlığı ne kadar?"])
async def test_topic_change_drops_old_topic(prepare, question):
    p = await prepare(question, [DELIVERY], {"tr"})
    assert "karayel" not in fold(" ".join([p.question, *p.queries]))


@pytest.mark.parametrize("question", ["ne zaman başlıyor?", "bunun istisnası var mı?", "Poyraz'da nasıl?"])
async def test_incomplete_question_is_completed(prepare, question):
    p = await prepare(question, [DELIVERY], {"tr"})
    assert "teslim" in fold(p.question)
    assert ("poyraz" if "Poyraz" in question else "karayel") in fold(p.question)


async def test_other_language_query_is_added(prepare):
    p = await prepare("Pompanın azami basıncı nedir?", [], {"tr", "en"})
    assert any("pressure" in q.lower() for q in p.queries)


async def test_comparison_is_recognised(prepare):
    assert (await prepare("Karayel ve Poyraz sözleşmelerini garanti açısından karşılaştır", [], {"tr"})).kind == "comparison"
    assert (await prepare("Karayel garantisi kaç ay?", [], {"tr"})).kind == "single"
