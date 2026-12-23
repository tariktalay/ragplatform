from functools import lru_cache

import pytest
from tokenizers import Tokenizer

from app.rag_config import load_rag_config
from tests.conftest import ROOT

DOCS = ROOT / "evaluation/documents"


@pytest.fixture(scope="session")
def cfg():
    return load_rag_config(ROOT / "config/rag.toml")


def _models():
    """Modeller depoda değil; ./baslat.sh indirir. Yokken bu testler hata vermez, nedeni yazılarak atlanır."""
    if not (ROOT / "models/embed/tokenizer.json").exists():
        pytest.skip("models/ klasörü yok: önce ./baslat.sh")
    return ROOT / "models"


@pytest.fixture(scope="session")
def count_tokens():
    tokenizer = Tokenizer.from_file(str(_models() / "embed/tokenizer.json"))
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids)


@pytest.fixture(scope="session")
def parse(cfg):
    pytest.importorskip("docling", reason="docling kurulu değil: uv run --group ingest ...")
    from app.ingest.parser import LocalParser

    parser = LocalParser(_models(), cfg.parsing)
    return lru_cache(maxsize=None)(lambda name: parser.parse(DOCS / name))
