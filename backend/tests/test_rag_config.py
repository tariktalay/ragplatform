import re

import pytest

from app import rag_config
from app.rag_config import load_rag_config
from tests.conftest import ROOT

DEFAULT = ROOT / "config" / "rag.toml"


def changed(tmp_path, pattern: str, replacement: str):
    text, n = re.subn(pattern, replacement, DEFAULT.read_text(encoding="utf-8"), count=1)
    assert n == 1
    path = tmp_path / "rag.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_default_file_has_the_designed_values():
    c = load_rag_config(DEFAULT)
    assert (c.chunking.text_max_tokens, c.chunking.table_max_tokens, c.chunking.overlap_sentences) == (300, 450, 0)
    assert (c.retrieval.candidates_per_search, c.retrieval.rerank_candidates, c.retrieval.top_k) == (30, 12, 6)
    assert (c.retrieval.evidence_max_tokens, c.retrieval.rrf_k, c.retrieval.original_query_weight) == (3000, 60, 2)
    assert (c.agent.max_tool_calls, c.agent.max_seconds, c.agent.max_tokens) == (8, 120, 60000)


def test_unknown_setting_is_rejected_by_name(tmp_path):
    with pytest.raises(ValueError, match="top_kk"):
        load_rag_config(changed(tmp_path, r"top_k = 6", "top_kk = 6"))


def test_out_of_range_value_is_rejected_by_name(tmp_path):
    with pytest.raises(ValueError, match="top_k"):
        load_rag_config(changed(tmp_path, r"top_k = 6", "top_k = 0"))


def test_question_and_chunk_must_fit_the_reranker(tmp_path):
    with pytest.raises(ValueError, match="table_max_tokens"):
        load_rag_config(changed(tmp_path, r"table_max_tokens = 450", "table_max_tokens = 500"))


def test_only_document_settings_change_the_index_profile(tmp_path):
    base = load_rag_config(DEFAULT)
    top_k = load_rag_config(changed(tmp_path, r"top_k = 6", "top_k = 8"))
    assert top_k.index_profile() == base.index_profile() and top_k.run_profile() != base.run_profile()
    size = load_rag_config(changed(tmp_path, r"text_max_tokens = 300", "text_max_tokens = 200"))
    assert size.index_profile() != base.index_profile() and size.run_profile() != base.run_profile()


def test_change_in_the_parser_code_makes_old_documents_stale(monkeypatch):
    """Ayar aynı kalsa da ayrıştırma düzelince `reindex` eski belgeleri bulmalı; yoksa gizli yazı onlarda kalır."""
    c = load_rag_config(DEFAULT)
    before = c.index_profile()
    monkeypatch.setattr(rag_config, "PARSER_VERSION", rag_config.PARSER_VERSION + 1)
    assert c.index_profile() != before
