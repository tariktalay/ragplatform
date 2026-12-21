"""Blokları arama parçalarına böler: başlık sınırları korunur, cümle ve tablo satırı bölünmez."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from typing import Literal

from app.ingest.parser import Block, ParsedDocument, Span
from app.rag_config import ChunkingConfig

_ABBREVIATIONS = r"(?:A\.Ş|Ltd|Şti|San|Tic|Dr|Prof|Doç|Av|Sn|Bkz|bkz|vb|vs|vd|No|Nr|Md|md|Mad|Fig|Inc|Co|Mr|Mrs|Ms|e\.g|i\.e|[A-ZÇĞİÖŞÜ])\."
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜ0-9\"“(])|\n+")
_LIST_NUMBER = re.compile(r"\(?\d+(?:\.\d+)*[.)]")


@dataclass
class Chunk:
    kind: Literal["text", "table"]
    text: str
    prefix: str
    page: int
    heading_path: list[str]
    position: int
    token_count: int
    spans: list[Span]


@dataclass
class _Piece:
    """Bölünmeyen en küçük parça: cümle ya da tablo satırı."""
    text: str
    spans: list[Span]
    separator: str  # bir önceki parçayla arasındaki boşluk
    tokens: int


def split_sentences(text: str) -> list[str]:
    return [text[a:b] for a, b in _sentence_ranges(text)]


def _sentence_ranges(text: str) -> list[tuple[int, int]]:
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


def _cut(spans: list[Span], start: int, end: int) -> list[Span]:
    return [Span(max(s.start, start) - start, min(s.end, end) - start, s.page, s.box)
            for s in spans if s.start < end and s.end > start]


def _pieces(block: Block, limit: int, count: Callable[[str], int]) -> list[_Piece]:
    pieces = []
    ranges = _sentence_ranges(block.text) if block.kind == "text" else \
        [(m.start(), m.end()) for m in re.finditer(r"[^\n]+", block.text)]
    for i, (a, b) in enumerate(ranges):
        separator = "\n" if i == 0 or block.kind == "table" else " "
        for n, (x, y) in enumerate(_fit(block.text, a, b, limit, count)):
            piece = block.text[x:y]
            pieces.append(_Piece(piece, _cut(block.spans, x, y), " " if n else separator, count(piece)))
    return pieces


def _fit(text: str, a: int, b: int, limit: int, count: Callable[[str], int]) -> list[tuple[int, int]]:
    """Tek başına sınırı aşan cümle ya da satır sözcük aralarından bölünür."""
    if count(text[a:b]) <= limit:
        return [(a, b)]
    middle = text.rfind(" ", a + 1, (a + b) // 2)
    cut = middle if middle > a else (a + b) // 2
    rest = cut + len(text[cut:b]) - len(text[cut:b].lstrip())
    return _fit(text, a, cut, limit, count) + _fit(text, rest, b, limit, count)


def _join(pieces: list[_Piece], lead: str = "") -> tuple[str, list[Span]]:
    text, spans = lead, []
    for p in pieces:
        if text:
            text += p.separator
        spans += [Span(s.start + len(text), s.end + len(text), s.page, s.box) for s in p.spans]
        text += p.text
    merged: list[Span] = []
    for s in spans:  # aynı paragrafın cümleleri tek yer sayılır
        if merged and (merged[-1].page, merged[-1].box) == (s.page, s.box) and "\n" not in text[merged[-1].end:s.start]:
            merged[-1].end = s.end
        else:
            merged.append(s)
    return text, merged


def _fill(pieces: list[_Piece], limit: int, overlap: int, count: Callable[[str], int], lead: str = "") -> list[list[_Piece]]:
    groups: list[list[_Piece]] = []
    current: list[_Piece] = []
    for piece in pieces:
        if current and count(_join([*current, piece], lead)[0]) > limit:
            groups.append(current)
            current = current[-overlap:] if overlap else []
            if current and count(_join([*current, piece], lead)[0]) > limit:
                current = []
        current = [*current, piece]
    if current:
        groups.append(current)
    return groups


def chunk(doc: ParsedDocument, cfg: ChunkingConfig, name: str, count: Callable[[str], int]) -> list[Chunk]:
    title = re.sub(r"[\s_]+", " ", Path(name).stem).strip()
    chunks: list[Chunk] = []

    def add(kind, pieces: list[_Piece], block: Block, lead: str = "") -> None:
        text, spans = _join(pieces, lead)
        chunks.append(Chunk(kind, text, " > ".join([title, *block.heading_path]) if cfg.context_prefix else "",
                            spans[0].page if spans else block.page, block.heading_path, len(chunks), count(text), spans))

    # Tablo, aynı başlığın metniyle birleşmez.
    def section(numbered: tuple[int, Block]):
        i, block = numbered
        return tuple(block.heading_path), i if block.kind == "table" else -1

    for _, group in groupby(enumerate(doc.blocks), key=section):
        blocks = [b for _, b in group]
        first = blocks[0]
        if first.kind == "table":
            lead = first.header_row or ""
            limit = cfg.table_max_tokens
            if lead and count(lead) > limit // 2:
                lead = ""  # başlığı satırlarından uzun tablo
            pieces = _pieces(first, limit - count(lead) - 2 if lead else limit, count)
            for pieces in _fill(pieces, limit, 0, count, lead):
                add("table", pieces, first, lead)
        else:
            pieces = [p for b in blocks for p in _pieces(b, cfg.text_max_tokens, count)]
            for pieces in _fill(pieces, cfg.text_max_tokens, cfg.overlap_sentences, count):
                add("text", pieces, first)
    return chunks
