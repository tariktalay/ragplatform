import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

DOCS = Path(__file__).parent / "documents"
QUESTIONS = Path(__file__).parent / "questions.jsonl"
Split = Literal["tuning", "final", "english"]  # english: sonradan eklendi, ötekilerin sonuçlarıyla toplanmaz

ENGLISH = {"HP200_Pump_Manual.pdf", "HP350_Pump_Manual.pdf", "Merlin_Supply_Agreement.pdf", "Spare_Parts_List_2026.pdf",
           "Inspection_Report_Scanned.pdf", "Crane_Safety_Photo.jpg"}
SCANNED = {"Muayene_Tutanagi_Taranmis.pdf", "Servis_Formu.png", "Depo_Talimati_Foto.jpg", "Inspection_Report_Scanned.pdf", "Crane_Safety_Photo.jpg",
           "Uygunsuz_Urun_Proseduru.pdf"}  # sonuncunun metni seçilebilir ama bozuktur; o da OCR ile okunur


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
    split: Split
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


def subjects(q: Question) -> set[str]:
    """Sorunun cevabının bulunduğu belgeler; cevabı olmayan soruda sohbetteki belgelerin hepsi."""
    return {e.document for e in q.expected} or set(q.documents)


def load_questions(split: Split) -> list[Question]:
    result = []
    for line in QUESTIONS.read_text(encoding="utf-8").splitlines():
        raw = json.loads(line)
        if raw["split"] != split:
            continue
        raw["expected"] = [Expected(**e) for e in raw.get("expected", [])]
        raw["cells"] = [ExpectedCell(**c) for c in raw.get("cells", [])]
        result.append(Question(**raw))
    return result
