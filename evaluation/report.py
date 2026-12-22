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
LONG = "Faaliyet_Raporu_2025.pdf"  # 40 sayfa; ötekiler 1-3 sayfa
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


def share(rows: list[dict]) -> str:
    return f"{sum(r['grade'] == 'correct' for r in rows)}/{len(rows)}" if rows else "yok"


def total(name: str, runs: list[list[dict]], questions: dict[str, Question]) -> str:
    rows = [r for run in runs for r in run]
    absent = [r for r in rows if not questions[r["id"]].answerable]
    cited = [r["cited"] for r in rows if questions[r["id"]].answerable and r["cited"] is not None]
    return " | ".join([f"| {name}", ", ".join(share(run) for run in runs), f"{sum(cited)}/{len(cited)}" if cited else "yok", share(absent),
                       str(sum(r["grade"] == "fabricated" for r in rows)), str(sum(r["status"] == "error" for r in rows)),
                       f"{number(median(r['seconds'] for r in rows), 1)} sn", f"{number(median(r['tokens'] for r in rows))} |"])


def by_length(name: str, rows: list[dict], questions: dict[str, Question]) -> str:
    """Uzun rapor sohbetteyken ve değilken token, süre ve ücret. Karşılaştırma soruları sayılmaz; o fark ayrı satırda."""
    cells = [f"| {name}"]
    for is_long in (False, True):
        g = [r for r in rows if questions[r["id"]].type != "comparison" and (LONG in questions[r["id"]].documents) is is_long]
        cells.append(" | ".join([share(g), number(median(r["tokens"] for r in g)), f"{number(median(r['seconds'] for r in g), 1)} sn", number(1000 * sum(r["usd"] for r in g) / len(g), 2)]))
    return " | ".join(cells) + " |"


def main(split: str) -> None:
    questions = {q.id: q for q in load_questions(split)}
    # Yinelenen koşular aynı adın sonuna -2, -3 eklenerek kaydedilir; hepsi sayılır, seçilmez.
    runs = {name: [[json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]
                   for p in (RESULTS / f"{split}-{m}{end}.jsonl" for end in ("", "-2", "-3")) if p.exists()] for m, name in MODES.items()}
    runs = {name: files for name, files in runs.items() if files}
    print("| Yöntem | Doğru, koşu başına | Doğru sayfa | Doğru reddetme | Uydurma | Hata | Ortanca süre | Ortanca token |\n|---|---|---|---|---|---|---|---|")
    for name, files in runs.items():
        print(total(name, files, questions))
    print(f"\n| Belge türü | {' | '.join(runs)} |\n|---|{'---|' * len(runs)}")
    for k in KINDS:
        found = [share([r for run in files for r in run if kind(questions[r["id"]]) == k]) for files in runs.values()]
        print(f"| {k} | {' | '.join(found)} |")
    print("\n| Yöntem | Kısa belgeler: doğru | token | süre | 1.000 soru, dolar | 40 sayfalık rapor varken: doğru | token | süre | 1.000 soru, dolar |\n|---|---|---|---|---|---|---|---|---|")
    for name, files in runs.items():
        if "derin" not in name:
            print(by_length(name, [r for run in files for r in run], questions))


if __name__ == "__main__":
    main(sys.argv[1])
