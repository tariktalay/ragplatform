import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.rag_config import RagConfig, load_rag_config

Positive = Annotated[int, Field(ge=1)]


class Settings(BaseSettings):
    """Bağlantılar ve sınırlar. RAG değerleri burada değil, config/rag.toml dosyasındadır."""

    model_config = SettingsConfigDict(extra="ignore", env_ignore_empty=True)  # .env'de boş bırakılan satır buradaki değere döner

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

    # Yerel servisler. .env'de dış adres varsa compose.yaml buraya çıkış servisinin adresini yazar.
    embed_base_url: str = "http://embed/v1"
    embed_model: str = "BAAI/bge-m3"
    embed_dim: int = 1024  # veritabanındaki sütunun boyu; .env'den değişmez
    rerank_base_url: str = "http://rerank"
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_format: Literal["tei", "v1"] = "tei"

    parser_threads: Positive = 4
    max_standard_runs: Positive = 8
    max_agent_runs: Positive = 4

    max_file_mb: Positive = 50
    max_pages: Positive = 300
    max_megapixels: Positive = 40
    session_hours: Positive = 12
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
