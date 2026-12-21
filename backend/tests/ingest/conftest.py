from functools import lru_cache

import pytest
from tokenizers import Tokenizer

from app.rag_config import load_rag_config
from tests.conftest import ROOT

DOCS = ROOT / "evaluation/documents"


@pytest.fixture(scope="session")
def cfg():
    return load_rag_config(ROOT / "config/rag.toml")


@pytest.fixture(scope="session")
def count_tokens():
    tokenizer = Tokenizer.from_file(str(ROOT / "models/embed/tokenizer.json"))
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids)


@pytest.fixture(scope="session")
def parse(cfg):
    pytest.importorskip("docling")
    from app.ingest.parser import LocalParser

    parser = LocalParser(ROOT / "models", cfg.parsing)
    return lru_cache(maxsize=None)(lambda name: parser.parse(DOCS / name))
