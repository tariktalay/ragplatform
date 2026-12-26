"""Cevabı beklenen bilgilerle otomatik karşılaştırır. Yanlış ve kısmi çıkanlar ayrıca elle okunur."""

import re
from decimal import Decimal
from typing import Literal

from app.text.numbers import values
from app.text.turkish import fold
from evaluation.questions import Question

Grade = Literal["correct", "partial", "wrong", "refused", "related", "fabricated"]


def _plain(text: str) -> str:
    text = re.sub(r"\byuzde (?=\d)", "%", fold(text))
    return re.sub(r"\s+", " ", text)


def has_fact(fact: str, text: str) -> bool:
    return any(_has(option, text) for option in fact.split("|"))


def _split_ranges(text: str) -> str:
    """0-4 iki sayıdır, 2026-06-30 tek tarih."""
    return re.sub(r"\d{4}-\d{2}-\d{2}|(?<=\d)-(?=\d)", lambda m: " " if m[0] == "-" else m[0], text)


def _has(fact: str, text: str) -> bool:
    wanted, given = _plain(fact), _plain(text)
    if re.search(rf"(?<![\w.,]){re.escape(wanted)}(?![\d])(?![.,]\d)", given):
        return True
    numbers = values(_split_ranges(fact))
    if not numbers:
        return False
    # Sayı başka biçimde yazılmış olabilir (yirmi dört ay, 30.06.2026); birimiyle birlikte aranır.
    known = values(_split_ranges(text))
    if not all(any(n & k for k in known) for n in numbers):
        return False
    if any(not isinstance(v, Decimal) for n in numbers for v in n):
        return True  # tarih
    unit = re.search(r"\d ?([a-z]+(?: [a-z]+)*)$", wanted)
    if "%" in wanted and "%" not in given:
        return False
    if unit:
        spelled = re.search(rf"(?<![a-z])[a-z\d.,]+ {re.escape(unit[1])}", given)
        return spelled is not None and any(numbers[-1] & k for m in re.finditer(rf"(?:\S+ ){{1,3}}{re.escape(unit[1])}", given) for k in values(m[0]))
    return True


def grade(q: Question, text: str, refused: bool, missing: str | None = None) -> Grade:
    if refused or not text.strip():
        return "refused" if q.answerable else "correct"
    if not q.answerable:
        # "Adı yazmıyor, birimi şu" gibi: sorulanın olmadığını açıkça söyleyip ilgili bilgiyi veren cevap uydurma değildir.
        # Hesaplanmış değer ise ilgili bilgi sayılmaz. "İlgili" notlarının hepsi ayrıca elle okunur.
        return "related" if missing and "(hesaplandı:" not in text else "fabricated"
    facts = q.facts or [c.value for c in q.cells if c.value]
    found = sum(has_fact(f, text) for f in facts)
    if q.type == "half_missing" and found == len(facts) and not missing:
        return "partial"  # sorunun belgede olmayan yarısı için "yok" denmemiş
    return "correct" if found == len(facts) else "partial" if found else "wrong"


CellGrade = Literal["correct", "wrong", "uncertain", "false_missing", "fabricated"]


def _stems(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z]{4,}", fold(text))}


def grade_cells(q: Question, table: list[dict]) -> list[CellGrade]:
    """Beklenen her hücre için bir not. Model başlığı başka türlü yazmış olabilir; en çok ortak kelimesi olan başlığa bakılır."""
    grades: list[CellGrade] = []
    for x in q.cells:
        same = [c for c in table if c["document"] == x.document and _stems(c["heading"]) & _stems(x.heading)]
        if not same:
            grades.append("wrong")
            continue
        c = max(same, key=lambda c: len(_stems(c["heading"]) & _stems(x.heading)))
        if c["status"] == "uncertain":
            grades.append("uncertain")
        elif x.value is None:
            grades.append("correct" if c["status"] == "missing" else "fabricated")
        elif c["status"] == "missing":
            grades.append("false_missing")
        else:
            grades.append("correct" if has_fact(x.value, f"{c['value']} {c['condition'] or ''}") else "wrong")
    return grades
