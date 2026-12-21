"""Alıntının sayfada gerçekten geçtiğini denetler."""

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from app.text.numbers import same_values
from app.text.turkish import fold

MIN_SIMILARITY = 90
MIN_FUZZY_LENGTH = 20
_LINE_HYPHEN = re.compile(r"(?<=[^\W\d_])-[ \t]*\r?\n\s*(?=[^\W\d_])")
_NEGATIVE = re.compile(r"\b(?:degil\w*|yok\w*|hic\w*|not|no|never|\w+(?:maz|mez|mamis\w*|memis\w*|madi\w*|medi\w*|mayan|meyen|amaz|emez))\b")


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    exact: bool


def _normalize(text: str) -> tuple[str, list[int]]:
    """Boşlukları teke indirir, satır sonu tirelemesini siler; her karakterin asıl konumunu tutar."""
    folded, out, index, i = fold(text), [], [], 0
    while i < len(folded):
        if hyphen := _LINE_HYPHEN.match(folded, i):
            i = hyphen.end()
            continue
        if folded[i].isspace():
            if out and out[-1] != " ":
                out.append(" ")
                index.append(i)
        else:
            out.append(folded[i])
            index.append(i)
        i += 1
    return "".join(out), index


def _cuts_number(text: str, start: int, end: int) -> bool:
    """Alıntı, sayfadaki daha uzun bir sayının ortasından mı başlıyor ya da bitiyor?"""
    left = text[start].isdigit() and re.search(r"\d[.,]?$", text[:start])
    right = text[end - 1].isdigit() and re.match(r"[.,]?\d", text[end:])
    return bool(left or right)


def find_quote(quote: str, text: str) -> Span | None:
    q = _normalize(quote)[0].strip().strip('"').strip()
    page, index = _normalize(text)
    if not q or not page:
        return None

    def span(start: int, end: int, exact: bool) -> Span:
        return Span(index[start], index[end - 1] + 1, exact)

    at = page.find(q)
    while at >= 0:
        if not _cuts_number(page, at, at + len(q)):
            return span(at, at + len(q), True)
        at = page.find(q, at + 1)

    if len(q) < MIN_FUZZY_LENGTH or len(q) > len(page):
        return None
    hit = fuzz.partial_ratio_alignment(q, page, score_cutoff=MIN_SIMILARITY)
    if hit is None:
        return None
    start, end = hit.dest_start, hit.dest_end
    while start > 0 and page[start - 1] != " ":
        start -= 1
    while end < len(page) and page[end] != " ":
        end += 1
    window = page[start:end]
    if not same_values(q, window) or len(_NEGATIVE.findall(q)) != len(_NEGATIVE.findall(window)):
        return None
    return span(start, end, False)
