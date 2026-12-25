import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

DOCS = Path(__file__).parent / "documents"
QUESTIONS = Path(__file__).parent / "questions.jsonl"
REAL = Path(__file__).parent / "real"  # gerçek belgeler: ayrı klasör, ayrı kullanıcı, ayrı sonuç dosyaları
REAL_DOCS = REAL / "documents"
# english: sonradan eklendi, ötekilerin sonuçlarıyla toplanmaz. real: gerçek belgelerle dört sohbet. shared: aynı soruların ortak belgelerle turu.
Split = Literal["tuning", "final", "english", "real", "shared"]

ENGLISH = {"HP200_Pump_Manual.pdf", "HP350_Pump_Manual.pdf", "Merlin_Supply_Agreement.pdf", "Spare_Parts_List_2026.pdf",
           "Inspection_Report_Scanned.pdf", "Crane_Safety_Photo.jpg"}
SCANNED = {"Muayene_Tutanagi_Taranmis.pdf", "Servis_Formu.png", "Depo_Talimati_Foto.jpg", "Inspection_Report_Scanned.pdf", "Crane_Safety_Photo.jpg",
           "Uygunsuz_Urun_Proseduru.pdf"}  # sonuncunun metni seçilebilir ama bozuktur; o da OCR ile okunur

MANIFEST = json.loads((REAL / "manifest.json").read_text(encoding="utf-8"))
REAL_ENGLISH = {name for name, d in MANIFEST["documents"].items() if d["lang"] == "en"}
REAL_SCANNED = {name for name, d in MANIFEST["documents"].items() if d["scan"]}


@dataclass(frozen=True)
class Expected:
    document: str
    page: int
    quote: str
    also: tuple[int, ...] = ()  # aynı bilginin yazdığı öteki sayfalar; onları göstermek de doğrudur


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
    conversation: str = ""  # aynı adı taşıyan sorular tek sohbette, dosyadaki sırayla sorulur
    kinds: list[str] = field(default_factory=list)  # türün söylemediği özellikler: table, comparison, picture, chart
    rubric: str = ""  # cevabı elle okurken neye bakılacağı; cevaplar görülmeden yazıldı


def subjects(q: Question) -> set[str]:
    """Sorunun cevabının bulunduğu belgeler; cevabı olmayan soruda sohbetteki belgelerin hepsi."""
    return {e.document for e in q.expected} or set(q.documents)


def load_questions(split: Split) -> list[Question]:
    if split == "shared":
        attached = MANIFEST["shared_round"]["conversations"]
        return [replace(q, split="shared", documents=attached[q.conversation], wide=True) for q in _read(REAL / "questions.jsonl", "real") if q.conversation in attached]
    if split == "real":
        return [q for q in _read(REAL / "questions.jsonl", "real") if q.conversation != "ortak"]  # o soru yalnızca ortak belge turunda
    return _read(QUESTIONS, split)


def _read(path: Path, split: Split) -> list[Question]:
    result = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = json.loads(line)
        if raw["split"] != split:
            continue
        raw["expected"] = [Expected(**{**e, "also": tuple(e.get("also", ()))}) for e in raw.get("expected", [])]
        raw["cells"] = [ExpectedCell(**c) for c in raw.get("cells", [])]
        result.append(Question(**raw))
    return result
