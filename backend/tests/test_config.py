"""Ayarlar .env'den değişir: compose.yaml her birini ilgili servise ulaştırmalı, boş bırakılan varsayılana dönmeli."""

import json
import os
import re
import subprocess

import pytest
from pydantic import ValidationError

from app.config import Settings
from gateway.main import Settings as GatewaySettings
from tests.conftest import ROOT

NEEDED = {"LLM_BASE_URL": "https://llm.example/v1", "LLM_MODEL": "m", "POSTGRES_PASSWORD": "a", "APP_DB_PASSWORD": "b",
          "RUNNER_DB_PASSWORD": "c", "WORKER_DB_PASSWORD": "d"}
ADDRESSES = {"llm_base_url", "helper_base_url", "embed_base_url", "rerank_base_url"}  # uygulama çıkış servisine gider, gerçek adresi yalnız o bilir
FIXED = {"database_url", "files_dir", "models_dir", "rag_config", "embed_dim"}  # kapsayıcının yolları ve şemadaki vektör boyu
GATEWAY_FIXED = {"usage_file", "rate_limit_waits", "timeout_seconds"}
APP = {f.upper() for f in Settings.model_fields.keys() - ADDRESSES - FIXED}
GATEWAY = {f.upper() for f in GatewaySettings.model_fields.keys() - GATEWAY_FIXED}


def services(tmp_path, **env) -> dict[str, dict]:
    file = tmp_path / "deneme.env"
    file.write_text("".join(f"{k}={v}\n" for k, v in (NEEDED | env).items()), encoding="utf-8")
    out = subprocess.run(["docker", "compose", "--env-file", file, "-f", ROOT / "compose.yaml", "--profile", "tools", "config", "--format", "json"],
                         env={k: os.environ[k] for k in ("PATH", "HOME") if k in os.environ}, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)["services"]


def as_read_by(service: dict, cls, monkeypatch):
    """Servisin, compose'un verdiği ortamla açılınca göreceği ayarlar."""
    for name in cls.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    for name, value in service["environment"].items():
        monkeypatch.setenv(name, value or "")
    return cls()


def test_every_setting_reaches_the_services_that_use_it(tmp_path):
    mark = {name: f"isaret-{name.lower()}" for name in APP | GATEWAY}
    found = services(tmp_path, **mark)
    for service in ("api", "runner", "worker", "evaluation"):
        assert {n for n in APP if found[service]["environment"].get(n) != mark[n]} == set(), service
    assert {n for n in GATEWAY if found["llm-gateway"]["environment"].get(n) != mark[n]} == set()


def test_every_setting_is_listed_in_the_example_file():
    listed = set(re.findall(r"^([A-Z_]+)=", (ROOT / ".env.example").read_text(encoding="utf-8"), re.M))
    assert (APP | GATEWAY) - listed == set()


def test_the_example_file_shows_the_real_defaults():
    """Örnekteki değer koddakinden farklı olsaydı satırı silmek ayarı sessizce değiştirirdi."""
    fields = {n.upper(): f.default for cls in (GatewaySettings, Settings) for n, f in cls.model_fields.items()}
    lines = re.findall(r"^([A-Z_]+)=(.+)$", (ROOT / ".env.example").read_text(encoding="utf-8"), re.M)
    shown = {name: value for name, value in lines if name in fields and name != "LLM_BASE_URL"}
    assert shown == {name: str(fields[name]).lower() if isinstance(fields[name], bool) else str(fields[name]) for name in shown}


def test_settings_left_out_keep_their_defaults(tmp_path, monkeypatch):
    found = services(tmp_path)
    app, gateway = (as_read_by(found[s], cls, monkeypatch) for s, cls in (("runner", Settings), ("llm-gateway", GatewaySettings)))
    assert (app.embed_base_url, app.embed_model) == ("http://embed/v1", "BAAI/bge-m3")
    assert (app.rerank_base_url, app.rerank_format) == ("http://rerank", "tei")
    assert (app.max_file_mb, app.max_pages, app.max_standard_runs, app.helper_model) == (50, 300, 8, None)
    assert (gateway.pool_chat, gateway.pool_agent, gateway.embed_base_url) == (8, 4, "")
    assert [found[s]["deploy"]["replicas"] for s in ("embed", "rerank")] == [1, 1]


def test_outside_search_models_are_reached_through_the_gateway_only(tmp_path, monkeypatch):
    found = services(tmp_path, EMBED_BASE_URL="http://vllm.kurum:8001/v1", EMBED_API_KEY="arama-gizli", EMBED_COPIES="0",
                     RERANK_BASE_URL="http://vllm.kurum:8002/v1", RERANK_API_KEY="sira-gizli", RERANK_MODEL="kurum/sirala")
    for service in ("runner", "worker"):
        app = as_read_by(found[service], Settings, monkeypatch)
        assert (app.embed_base_url, app.rerank_base_url) == ("http://llm-gateway:8080/embed/v1", "http://llm-gateway:8080/rerank")
        assert (app.rerank_format, app.rerank_model) == ("v1", "kurum/sirala")
    gateway = as_read_by(found["llm-gateway"], GatewaySettings, monkeypatch)
    assert (gateway.embed_base_url, gateway.rerank_base_url) == ("http://vllm.kurum:8001/v1", "http://vllm.kurum:8002/v1")
    assert [name for name, s in found.items() if "gizli" in json.dumps(s)] == ["llm-gateway"]
    assert found["embed"]["deploy"]["replicas"] == 0


@pytest.mark.parametrize("name", ["MAX_STANDARD_RUNS", "MAX_AGENT_RUNS", "MAX_FILE_MB", "MAX_PAGES", "MAX_MEGAPIXELS", "SESSION_HOURS", "PARSER_THREADS"])
def test_a_limit_that_would_stop_the_service_is_rejected_by_name(name, monkeypatch):
    """0 yazılınca servis açılır ama hiçbir soru cevaplanmazdı."""
    monkeypatch.setenv(name, "0")
    with pytest.raises(ValidationError, match=name.lower()):
        Settings()


@pytest.mark.parametrize("name", ["POOL_CHAT", "POOL_AGENT", "POOL_VISION", "POOL_SEARCH"])
def test_a_pool_without_room_is_rejected_by_name(name, monkeypatch):
    """0 yazılınca o yoldan giden her istek sonsuza kadar beklerdi."""
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")
    monkeypatch.setenv(name, "0")
    with pytest.raises(ValidationError, match=name.lower()):
        GatewaySettings()


def test_the_web_server_lets_the_largest_allowed_file_through(tmp_path):
    """Dosya sınırı büyütülünce istek api'ye varmadan kesilmemeli."""
    found = services(tmp_path, MAX_FILE_MB="120")
    assert found["web"]["environment"]["MAX_FILE_MB"] == "120"
    script = ROOT / "web/body-limit.envsh"
    for env, limit in (({"MAX_FILE_MB": "120"}, "122"), ({"MAX_FILE_MB": ""}, str(Settings.model_fields["max_file_mb"].default + 2))):
        shown = subprocess.run(["sh", "-c", f". '{script}'; echo $MAX_BODY_MB"], env=env, capture_output=True, text=True)
        assert shown.stdout.strip() == limit
    assert "client_max_body_size ${MAX_BODY_MB}m;" in (ROOT / "web/nginx.conf").read_text(encoding="utf-8")
