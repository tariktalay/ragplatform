import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

DOCS = Path(__file__).parent / "documents"
QUESTIONS = Path(__file__).parent / "questions.jsonl"


@dataclass(frozen=True)
class Expected:
    document: str
    page: int
    quote: str


@dataclass(frozen=True)
class ExpectedCell:
    heading: str
    document: str
    value: str | None  # None: belgede yok; "a|b": ikisinden biri yeter


@dataclass(frozen=True)
class Question:
    id: str
    split: Literal["tuning", "final"]
    type: str
    lang: Literal["tr", "en"]
    text: str
    documents: list[str]
    answerable: bool
    expected: list[Expected] = field(default_factory=list)
    facts: list[str] = field(default_factory=list)  # hepsi cevapta geçmeli; "a|b": biri yeter
    cells: list[ExpectedCell] = field(default_factory=list)
    history: list[str] = field(default_factory=list)
    wide: bool = False


def load_questions(split: Literal["tuning", "final"]) -> list[Question]:
    result = []
    for line in QUESTIONS.read_text(encoding="utf-8").splitlines():
        raw = json.loads(line)
        if raw["split"] != split:
            continue
        raw["expected"] = [Expected(**e) for e in raw.get("expected", [])]
        raw["cells"] = [ExpectedCell(**c) for c in raw.get("cells", [])]
        result.append(Question(**raw))
    return result
