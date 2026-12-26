"""Alıntıyı kanıtta bulur, okunur hâle getirir ve sayfadaki yerini söyler."""

import re

from app.answer.schema import Citation, Place
from app.retrieval.core import Evidence
from app.text.quotes import Span, find_quote


def find_citation(citation: Citation, evidence: dict[str, Evidence]) -> tuple[Evidence, Span] | str:
    e = evidence.get(citation.evidence_id)
    if e is None:
        return "unknown_evidence"
    span = find_quote(citation.quote, e.text)
    return (e, span) if span else "quote_not_found"


def table_header(text: str, start: int) -> str:
    """start konumundaki satırı içeren tablonun sütun adları."""
    top = start
    while top > 0:  # başlık, alıntıyı içeren tablonun ilk satırıdır; kanıtta tablodan önce paragraf olabilir
        previous = text.rfind("\n", 0, top - 1) + 1
        if " | " not in text[previous:top - 1]:
            break
        top = previous
    return text[top:].split("\n", 1)[0]


def _rows(text: str, start: int, end: int) -> str:
    """Tablo satırlarında sütun adları değerlerin yanına yazılır; denetleyen model hangi değerin hangi sütunda olduğunu saymasın."""
    names = table_header(text, start).split(" | ")
    rows = [line.split(" | ") for line in text[start:end].split("\n")]
    body = [r for r in rows if r != names] or rows
    return "\n".join("; ".join(f"{n}: {v}" for n, v in zip(names, r)) if len(r) == len(names) and r != names else " | ".join(r) for r in body)


def _context(e: Evidence, span: Span) -> str:
    """Alıntıyı içinde geçtiği cümleye ya da tablo satırına tamamlar; denetleyen model yarım cümleyle karar vermesin."""
    start = e.text.rfind("\n", 0, span.start) + 1
    end = e.text.find("\n", span.end)
    end = end if end >= 0 else len(e.text)
    if " | " in e.text[start:end]:
        return _rows(e.text, start, end)
    before = [m.end() for m in re.finditer(r"[.!?]\s+", e.text[start:span.start])]
    after = re.search(r"[.!?](?=\s|$)", e.text[max(span.end - 1, 0):])
    return e.text[start + (before[-1] if before else 0):max(span.end - 1, 0) + after.end() if after else end]


def quotes(citations: list[Citation], evidence: dict[str, Evidence]) -> list[dict]:
    found = [find_citation(c, evidence) for c in citations]
    return [{"belge": e.document_name, "baslik": e.heading, "metin": _context(e, span)} for e, span in found]


def locate(citation: Citation, e: Evidence) -> Place:
    span = find_quote(citation.quote, e.text)
    parts = [s for s in e.spans if span and s["start"] < span.end and s["end"] > span.start]
    page = parts[0]["page"] if parts else e.page
    boxes = [list(s["box"]) for s in parts if s["page"] == page and s["box"]]
    return Place(citation.evidence_id, e.document_id, e.document_name, e.source, e.added_by, e.added_at.isoformat(), page, e.heading,
                 e.text[span.start:span.end] if span else "", boxes)
