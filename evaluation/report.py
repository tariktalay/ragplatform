"""Ölçüm kayıtlarından belge türüne göre sonuç tablosu yazar (TESTING.md, bölüm 5).

    PYTHONPATH=backend uv run --project backend python -m evaluation.report tuning      (ya da final, english, real, shared)
"""

import json
import sys
from collections.abc import Callable
from pathlib import Path
from statistics import median

from app.text.turkish import detect_lang
from evaluation.questions import ENGLISH, REAL_ENGLISH, REAL_SCANNED, SCANNED, Question, load_questions, subjects

RESULTS = Path(__file__).parent / "results"
ENGLISH, SCANNED = ENGLISH | REAL_ENGLISH, SCANNED | REAL_SCANNED
MODES = {"baseline": "Taban", "standard": "Standart", "agent": "Ajan", "standard-arsiv": "Standart, derin araştırma", "agent-arsiv": "Ajan, derin araştırma"}
LONG = "Faaliyet_Raporu_2025.pdf"  # 40 sayfa; ötekiler 1-3 sayfa
# Bir soru, uyduğu her satırda sayılır: taranmış İngilizce bir tablodan sorulan soru üç satırda birden yer alır.
KINDS: dict[str, Callable[[Question], bool]] = {
    "Türkçe belge": lambda q: bool(subjects(q) - ENGLISH),
    "İngilizce belge": lambda q: bool(subjects(q) & ENGLISH),
    "Taranmış belge ya da fotoğraf": lambda q: bool(subjects(q) & SCANNED),
    "Tablodan okunan bilgi": lambda q: q.type == "table",
    "Karşılaştırma": lambda q: q.type == "comparison",
    "İngilizce soru": lambda q: q.lang == "en",
    "Soru ile belgenin dili farklı": lambda q: bool(subjects(q) - ENGLISH if q.lang == "en" else subjects(q) & ENGLISH),
    "Belgede olmayan bilgi": lambda q: not q.answerable,
}
# Gerçek belgelerle hazırlanan kümede bir soru birkaç özelliği birden taşır (kinds).
REAL_KINDS: dict[str, Callable[[Question], bool]] = {
    **KINDS,
    "Tablodan okunan bilgi": lambda q: "table" in (q.type, *q.kinds),
    "Karşılaştırma": lambda q: "comparison" in (q.type, *q.kinds),
    "Yalnızca resimde duran bilgi": lambda q: "picture" in q.kinds,
    "Grafik": lambda q: "chart" in q.kinds,
    "Yanlış varsayım": lambda q: q.type == "false_premise",
    "Yarısı belgede olmayan soru": lambda q: q.type == "half_missing",
}


def read_run(path: Path) -> list[dict]:
    """Kayıtlar; notlayıcının göremediği hatalar elle.json'daki gerekçeli notla değiştirilir."""
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    by_hand = {x["id"]: x for x in json.loads((RESULTS / "elle.json").read_text(encoding="utf-8")) if x["run"] == path.stem}
    return [{**r, **{k: v for k, v in by_hand.get(r["id"], {}).items() if k in ("grade", "answer_lang")}} for r in rows]


def number(x: float, digits: int = 0) -> str:
    return f"{x:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def share(rows: list[dict]) -> str:
    return f"{sum(r['grade'] == 'correct' for r in rows)}/{len(rows)}" if rows else "yok"


def total(name: str, runs: list[list[dict]], questions: dict[str, Question]) -> str:
    rows = [r for run in runs for r in run]
    absent = [r for r in rows if not questions[r["id"]].answerable]
    cited = [r["cited"] for r in rows if questions[r["id"]].answerable and r["cited"] is not None]
    made_up = str(sum(r["grade"] == "fabricated" for r in absent))
    if any(q.conversation for q in questions.values()):  # cevabı olan soruda belgesiz bilgi: elle okunup elle.json'a yazılır
        made_up += f" / {sum(r['grade'] == 'fabricated' for r in rows) - int(made_up)}"
    return " | ".join([f"| {name}", ", ".join(share(run) for run in runs), f"{sum(cited)}/{len(cited)}" if cited else "yok", share(absent),
                       made_up, str(sum(r["status"] == "error" for r in rows)),
                       f"{number(median(r['seconds'] for r in rows), 1)} / {number(max(r['seconds'] for r in rows), 1)} sn",
                       f"{number(median(r['tokens'] for r in rows))} / {number(max(r['tokens'] for r in rows))} |"])


def in_language(rows: list[dict]) -> str:
    """Cevap sorunun dilinde mi? Notu etkilemez: doğru değer yanlış dilde yazılmışsa bilgi doğrudur, sunum kusurludur."""
    answered = [r for r in rows if r["answer"]]
    return f"{sum((r.get('answer_lang') or detect_lang(r['answer'])) == r['lang'] for r in answered)}/{len(answered)}" if answered else "yok"


def by_length(name: str, rows: list[dict], questions: dict[str, Question]) -> str:
    """Uzun rapor sohbetteyken ve değilken token, süre ve ücret. Karşılaştırma soruları sayılmaz; o fark ayrı satırda."""
    cells = [f"| {name}"]
    for is_long in (False, True):
        g = [r for r in rows if questions[r["id"]].type != "comparison" and (LONG in questions[r["id"]].documents) is is_long]
        cells.append(" | ".join([share(g), number(median(r["tokens"] for r in g)), f"{number(median(r['seconds'] for r in g), 1)} sn", number(1000 * sum(r["usd"] for r in g) / len(g), 2)]))
    return " | ".join(cells) + " |"


def main(split: str) -> None:
    questions = {q.id: q for q in load_questions(split)}
    kinds = REAL_KINDS if split in ("real", "shared") else KINDS
    # Yinelenen koşular aynı adın sonuna -2, -3 eklenerek kaydedilir; hepsi sayılır, seçilmez.
    runs = {name: [read_run(p)
                   for p in (RESULTS / f"{split}-{m}{end}.jsonl" for end in ("", "-2", "-3")) if p.exists()] for m, name in MODES.items()}
    runs = {name: files for name, files in runs.items() if files}
    print("| Yöntem | Doğru, koşu başına | Doğru sayfa | Doğru reddetme | Uydurma | Hata | Süre, ortanca / en uzun | Token, ortanca / en çok |\n|---|---|---|---|---|---|---|---|")
    for name, files in runs.items():
        print(total(name, files, questions))
    print(f"\n| Tür | Soru | {' | '.join(runs)} |\n|---|---|{'---|' * len(runs)}")
    for name, belongs in kinds.items():
        found = [share([r for run in files for r in run if belongs(questions[r["id"]])]) for files in runs.values()]
        print(f"| {name} | {sum(map(belongs, questions.values()))} | {' | '.join(found)} |")
    for lang, name in (("en", "Cevap İngilizce mi (İngilizce soru)"), ("tr", "Cevap Türkçe mi (Türkçe soru)")):
        found = [in_language([r for run in files for r in run if r["lang"] == lang]) for files in runs.values()]
        print(f"| {name} | {sum(q.lang == lang for q in questions.values())} | {' | '.join(found)} |")
    if not any(LONG in q.documents for q in questions.values()):
        return
    print("\n| Yöntem | Kısa belgeler: doğru | token | süre | 1.000 soru, dolar | 40 sayfalık rapor varken: doğru | token | süre | 1.000 soru, dolar |\n|---|---|---|---|---|---|---|---|---|")
    for name, files in runs.items():
        if "derin" not in name:
            print(by_length(name, [r for run in files for r in run], questions))


if __name__ == "__main__":
    main(sys.argv[1])
