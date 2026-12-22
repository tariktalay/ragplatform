"""Ölçüm kayıtlarından belge türüne göre sonuç tablosu yazar (TESTING.md, bölüm 5).

    uv run --project backend python -m evaluation.report tuning
"""

import json
import sys
from pathlib import Path
from statistics import median

from evaluation.questions import Question, load_questions

RESULTS = Path(__file__).parent / "results"
MODES = {"baseline": "Taban", "standard": "Standart", "agent": "Ajan", "standard-arsiv": "Standart, derin araştırma", "agent-arsiv": "Ajan, derin araştırma"}
SCANNED = {"Muayene_Tutanagi_Taranmis.pdf", "Servis_Formu.png", "Depo_Talimati_Foto.jpg"}
KINDS = ["Türkçe", "İngilizce", "Taranmış", "Tablolu", "Karşılaştırma"]


def kind(q: Question) -> str:
    """Her soru tek satırda sayılır; en ayırt edici özellik önce gelir."""
    if q.type == "comparison":
        return "Karşılaştırma"
    if q.type == "table":
        return "Tablolu"
    if {e.document for e in q.expected} & SCANNED:
        return "Taranmış"
    return "İngilizce" if q.lang == "en" else "Türkçe"


def number(x: float, digits: int = 0) -> str:
    return f"{x:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def cells(rows: list[dict], questions: dict[str, Question]) -> str:
    answerable = [r for r in rows if questions[r["id"]].answerable]
    absent = [r for r in rows if not questions[r["id"]].answerable]
    cited = [r["cited"] for r in answerable if r["cited"] is not None]
    share = [(sum(r["grade"] == "correct" for r in answerable), len(answerable)), (sum(cited), len(cited)), (sum(r["grade"] == "correct" for r in absent), len(absent))]
    shown = [f"{a}/{b}" if b else "yok" for a, b in share]
    return " | ".join([*shown, f"{number(median(r['seconds'] for r in rows), 1)} sn", number(median(r["tokens"] for r in rows))])


def main(split: str) -> None:
    questions = {q.id: q for q in load_questions(split)}
    print("| Belge türü | Yöntem | Doğru cevap | Doğru sayfa | Doğru reddetme | Ortanca süre | Ortanca token |\n|---|---|---|---|---|---|---|")
    runs = {m: [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()] for m in MODES if (p := RESULTS / f"{split}-{m}.jsonl").exists()}
    for k in [*KINDS, "**Toplam**"]:
        for mode, rows in runs.items():
            if group := [r for r in rows if k == "**Toplam**" or kind(questions[r["id"]]) == k]:
                print(f"| {k} | {MODES[mode]} | {cells(group, questions)} |")


if __name__ == "__main__":
    main(sys.argv[1])
