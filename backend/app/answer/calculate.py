"""Hesabı model değil sunucu yapar; girdiler alıntıda yazan sayılardır."""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from app.answer.quoting import find_citation
from app.answer.schema import Calculation
from app.retrieval.core import Evidence
from app.text.numbers import values
from app.text.turkish import fold


@dataclass(frozen=True)
class Calculated:
    ok: bool
    reason: str | None = None
    value: Decimal | None = None
    shown: str = ""
    formula: str = ""
    detail: str = ""
    documents: frozenset[UUID] = frozenset()


def format_number(value: Decimal, lang: str = "tr") -> str:
    if value == value.to_integral_value():
        text = f"{value:,.0f}"
    else:
        text = f"{value.quantize(Decimal('0.01') if abs(value) >= Decimal('0.1') else Decimal('0.0001'), ROUND_HALF_UP):,f}"
    return text if lang == "en" else text.translate(str.maketrans(",.", ".,"))


_SYMBOLS = {"sum": " + ", "difference": " − ", "product": " × ", "ratio": " ÷ ", "percent": " × "}


def calculate(c: Calculation, evidence: dict[str, Evidence], lang: str = "tr") -> Calculated:
    """Hesabı sunucu yapar. Her girdi, alıntısında geçen bir sayı olmak zorundadır."""
    if (len(c.inputs) < 2) or (c.op in ("difference", "ratio", "percent") and len(c.inputs) != 2):
        return Calculated(False, "invalid_calculation")
    numbers: list[Decimal] = []
    is_percent: list[bool] = []
    documents = set()
    for item in c.inputs:
        found = find_citation(item.citation, evidence)
        if isinstance(found, str):
            return Calculated(False, found)
        e, span = found
        documents.add(e.document_id)
        wanted = [{v for v in vs if isinstance(v, Decimal)} for vs in values(item.value)]
        quote = e.text[span.start:span.end]
        quoted = values(quote)
        percents = {v for m in re.finditer(r"(?:%|\byuzde )\s?[\d.,]*\d|\d[\d.,]*\s?(?:%|percent)", fold(quote)) for vs in values(m[0]) for v in vs}
        as_share = {v for w in wanted for v in w if v * 100 in percents}  # "%10" yerine 0,10
        if len(wanted) != 1 or not wanted[0] or not (as_share or any(wanted[0] & q for q in quoted)):
            return Calculated(False, "number_mismatch")
        number = max(as_share or {_as_written(wanted[0], quote, e.lang)})
        if c.op == "percent" and as_share:
            number *= 100
        numbers.append(number)
        is_percent.append(number in percents)
    if c.op in ("product", "percent") and len(documents) > 1:
        # Bir belgedeki adet başka belgedeki fiyatla çarpılmaz. Fark ve oran karşılaştırma için, toplam da tutarlar için serbesttir.
        return Calculated(False, "different_documents")
    if c.op == "percent" and is_percent == [False, True]:
        numbers.reverse()
    a, b = numbers[0], numbers[1]
    if c.op == "ratio" and b == 0:
        return Calculated(False, "invalid_calculation")
    value = {"sum": lambda: sum(numbers), "difference": lambda: a - b, "ratio": lambda: a / b, "percent": lambda: a * b / 100,
             "product": lambda: _product(numbers)}[c.op]()
    shown = format_number(value, lang)
    if c.unit == "%":
        shown = f"%{shown}" if lang == "tr" else f"{shown}%"
    elif c.unit and any(fold(c.unit) in fold(e.text) for e in evidence.values() if e.document_id in documents):
        # Birim çoğu zaman tablonun üstündeki nottadır; belgede hiç geçmeyen birim yazılmaz.
        shown += f" {c.unit}"
    terms = [("%" if c.op == "percent" and i == 0 else "") + format_number(n, lang) for i, n in enumerate(numbers)]
    return Calculated(True, None, value, shown, _SYMBOLS[c.op].join(terms))


def _as_written(candidates: set[Decimal], quote: str, lang: str) -> Decimal:
    """1.250 iki türlü okunabilir: Türkçe belgede bin iki yüz elli, İngilizce belgede bir virgül yirmi beştir; 1,250 tam tersi.
    Modelin yazışına değil, belgede yazana bakılır."""
    for token in re.findall(r"(?<![\d.,])\d{1,3}[.,]\d{3}(?![.,]?\d)", quote):
        if len(candidates) > 1 and values(token) == [{abs(c) for c in candidates}]:
            is_thousands = ("," if lang == "en" else ".") in token
            return (max if is_thousands else min)(candidates, key=abs)
    return max(candidates, key=abs)


def _product(numbers: list[Decimal]) -> Decimal:
    result = Decimal(1)
    for n in numbers:
        result *= n
    return result
