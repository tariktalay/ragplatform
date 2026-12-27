"""config/rag.toml: RAG değerlerinin tek kaynağı. Yanlış değer servisi açtırmaz."""

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

# app/ingest içindeki kod belgeden çıkan metni değiştirince artırılır. 2: görünmeyen yazı elenir.
# 3: resmin içindeki yazı ve altında metin olmayan başlık saklanır
PARSER_VERSION = 3
RERANKER_LIMIT = 512
QUESTION_AND_PREFIX_TOKENS = 50  # soru, dosya adı ve başlık için ayrılan pay


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ParsingConfig(_Section):
    ocr_engine: Literal["rapidocr", "tesseract"]
    vision_fallback: bool
    min_ocr_confidence: Annotated[float, Field(ge=0, le=1)]
    min_ocr_coverage: Annotated[float, Field(ge=0, le=1)]
    heading_hierarchy: bool


class ChunkingConfig(_Section):
    # 462'nin üstünde sıralama modeli parçanın sonunu görmez; 512 yalnızca deney içindir.
    text_max_tokens: Annotated[int, Field(ge=50, le=512)]
    table_max_tokens: Annotated[int, Field(ge=50, le=512)]
    overlap_sentences: Annotated[int, Field(ge=0, le=3)]
    context_prefix: bool

    @field_validator("table_max_tokens")
    @classmethod
    def _fits_reranker(cls, value: int) -> int:
        if value + QUESTION_AND_PREFIX_TOKENS > RERANKER_LIMIT:
            raise ValueError(f"soru ve künyeyle birlikte {RERANKER_LIMIT} token'ı aşıyor")
        return value


class RetrievalConfig(_Section):
    query_prep: Literal["always", "history", "off"]
    max_queries: Annotated[int, Field(ge=1, le=5)]
    original_query_weight: Annotated[float, Field(gt=0, le=10)]
    candidates_per_search: Annotated[int, Field(ge=1, le=200)]
    keyword_rarity: bool
    heading_weight: Annotated[float, Field(ge=1, le=10)]
    rrf_k: Annotated[int, Field(ge=1, le=1000)]
    rerank_candidates: Annotated[int, Field(ge=1, le=100)]
    top_k: Annotated[int, Field(ge=1, le=20)]
    neighbors: Annotated[int, Field(ge=0, le=2)]
    evidence_max_tokens: Annotated[int, Field(ge=300, le=20000)]
    evidence_order: Literal["edges", "score"]
    answer_threshold: Annotated[float, Field(ge=0, le=1)]
    grouped_candidates: Annotated[int, Field(ge=1, le=50)]
    grouped_results: Annotated[int, Field(ge=1, le=10)]
    compare_per_document: bool


class AgentConfig(_Section):
    max_tool_calls: Annotated[int, Field(ge=1, le=50)]
    max_seconds: Annotated[int, Field(ge=5, le=900)]
    max_tokens: Annotated[int, Field(ge=1000, le=1_000_000)]
    coverage_threshold: Annotated[float, Field(ge=0, le=1)]


class RagConfig(_Section):
    parsing: ParsingConfig
    chunking: ChunkingConfig
    retrieval: RetrievalConfig
    agent: AgentConfig

    def index_profile(self) -> str:
        """Belgenin hangi ayar ve ayrıştırıcıyla işlendiğini gösterir; değişince `reindex` belgeyi yeniler."""
        return _digest(self.model_dump(include={"parsing", "chunking"}) | {"parser": PARSER_VERSION})

    def run_profile(self) -> str:
        return _digest(self.model_dump())


def _digest(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:12]


def load_rag_config(path: Path) -> RagConfig:
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    try:
        return RagConfig.model_validate(raw)
    except ValidationError as e:
        lines = [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]
        raise ValueError(f"{path} geçersiz. " + "; ".join(lines)) from None
