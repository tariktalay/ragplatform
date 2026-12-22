import dataclasses
import re

import pytest

from app.agent.loop import AgentRunner
from app.rag_config import AgentConfig
from app.retrieval.query_prep import QueryPreparer
from tests.fakes import FakeLLM
from tests.retrieval.conftest import *  # noqa: F403  aynı sahte arama ortamı

K, P = "Karayel_Sozlesmesi.pdf", "Poyraz_Sozlesmesi.pdf"  # araçlarda ada göre B1 ve B2


def evidence_id(messages, document, text) -> str:
    """Modelin yaptığını yapar: gösterilen kanıtlarda aradığını bulup kimliğini kullanır."""
    shown = "\n".join(m["content"] for m in messages)
    for id_, name, body in re.findall(r'<kanit id="(K\d+)" belge="([^"]+)"[^>]*>\n(.*?)\n</kanit>', shown, re.S):
        if name == document and text in body:
            return id_
    raise AssertionError(f"kanıt gösterilmedi: {document}: {text}")


def search(*queries, **more):
    return [("search", {"queries": list(queries), **more})]


def submit(*sentences, missing=None):
    """sentences: (cümle, belge, alıntı)"""
    return lambda messages: [("submit_answer", {
        "coverage": "full", "calculations": [], "missing": missing,
        "sentences": [{"text": t, "citations": [{"evidence_id": evidence_id(messages, d, q), "quote": q}]} for t, d, q in sentences]})]


def judged(*values):
    return {"results": [{"n": i, "supported": v} for i, v in enumerate(values, 1)]}


@pytest.fixture
def limits(rag):
    def make(**changes) -> AgentConfig:
        return rag.agent.model_copy(update=changes)
    return make


@pytest.fixture
def run(make_retriever, rag, contracts, limits):
    async def go(*replies, question="Teslim süreleri nedir?", history=(), events=None, wide=False, delay=0, llm=None, scope=None, threshold=0.0, **changes):
        llm = llm or FakeLLM(*replies, delay=delay)

        async def emit(kind, data):
            if events is not None:
                events.append((kind, data))

        runner = AgentRunner(make_retriever(answer_threshold=threshold), QueryPreparer(llm, rag.retrieval), llm, limits(**changes))
        return await runner.answer(question, list(history), scope or dataclasses.replace(contracts[3], wide=wide), emit), llm
    return go
