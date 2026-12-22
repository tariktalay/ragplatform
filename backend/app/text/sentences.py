"""Metni cümlelere böler; kısaltmalarda ve madde numaralarında bölmez."""

import re

_ABBREVIATIONS = r"(?:A\.Ş|Ltd|Şti|San|Tic|Dr|Prof|Doç|Av|Sn|Bkz|bkz|vb|vs|vd|No|Nr|Md|md|Mad|Fig|Inc|Co|Mr|Mrs|Ms|e\.g|i\.e|[A-ZÇĞİÖŞÜ])\."
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜ0-9\"“(])|\n+")
_LIST_NUMBER = re.compile(r"\(?\d+(?:\.\d+)*[.)]")


def split_sentences(text: str) -> list[str]:
    return [text[a:b] for a, b in sentence_ranges(text)]


def sentence_ranges(text: str) -> list[tuple[int, int]]:
    ranges, start = [], 0
    for m in _SENTENCE_END.finditer(text):
        before = text[start:m.start()]
        if "\n" not in m.group() and (_LIST_NUMBER.fullmatch(before.strip())
                                      or re.search(rf"(?:^|[\s(\"]){_ABBREVIATIONS}$", before)):
            continue
        if before.strip():
            ranges.append((start, m.start()))
        start = m.end()
    if text[start:].strip():
        ranges.append((start, start + len(text[start:].rstrip())))
    return ranges
