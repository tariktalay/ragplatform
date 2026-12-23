import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.rag_config import RagConfig, load_rag_config


class Settings(BaseSettings):
    """Bağlantılar ve sınırlar. RAG değerleri burada değil, config/rag.toml dosyasındadır."""

    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = ""
    files_dir: Path = Path("/data/files")
    models_dir: Path = Path("/models")
    rag_config: Path = Path("/config/rag.toml")

    # Dil modelleri yalnızca çıkış servisi üzerinden çağrılır; anahtarlar burada yoktur.
    llm_base_url: str = "http://llm-gateway:8080/llm/v1"
    llm_model: str = "alibaba/qwen-4-35b-a3b"
    llm_extra_body: str = ""  # isteğe eklenecek alanlar (JSON), ör. düşünmeyi kapatmak; adı sunucudan sunucuya değişir. null alanı çıkarır
    helper_base_url: str = "http://llm-gateway:8080/helper/v1"
    helper_model: str | None = None
    helper_extra_body: str = ""  # aynısı, yardımcı model için
    verifier_model: str | None = None

    embed_base_url: str = "http://embed/v1"
    embed_api_key: str = ""
    embed_model: str = "BAAI/bge-m3"
    embed_dim: int = 1024
    rerank_base_url: str = "http://rerank"
    rerank_api_key: str = ""
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_format: Literal["tei", "v1"] = "tei"

    parser_threads: int = 4
    max_standard_runs: int = 8
    max_agent_runs: int = 4

    max_file_mb: int = 50
    max_pages: int = 300
    max_megapixels: int = 40
    session_hours: int = 12
    cookie_secure: bool = False  # HTTPS arkasında true yapılır

    @field_validator("helper_model", "verifier_model", mode="before")
    @classmethod
    def _empty_is_none(cls, value):
        return value or None

    @field_validator("llm_extra_body", "helper_extra_body")
    @classmethod
    def _json_object(cls, value: str, info: ValidationInfo) -> str:
        """Bozuk ayar ilk soruda değil, servis açılırken ve adıyla görülsün."""
        try:
            valid = isinstance(json.loads(value or "{}"), dict)
        except json.JSONDecodeError:
            valid = False
        if not valid:
            raise ValueError(f'{(info.field_name or "").upper()} bir JSON nesnesi olmalı, ör. {{"reasoning_effort": "none"}}')
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_rag_config() -> RagConfig:
    return load_rag_config(get_settings().rag_config)
