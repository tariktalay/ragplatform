"""Modelsiz denetim: alıntı kanıtta mı, cümledeki her sayı alıntıda mı, "belgede yok" deniyor mu?"""

import re
from collections.abc import Iterable
from decimal import Decimal

from app.answer.quoting import find_citation, table_header
from app.answer.schema import Sentence, Verdict
from app.retrieval.core import Evidence
from app.text.numbers import Value, values
from app.text.turkish import fold

_REFERENCE = re.compile(r"\b(madde|bolum|ek|kisim|section|article|clause|chapter|sayfa|page)\s+(\d+(?:\.\d+)*)|\b(\d+(?:\.\d+)*)\.? (?:numarali |nolu |no'?lu )?(?:madde|bolum|sayfa)\w*")
_LABEL = re.compile(r"\b(?:sinif|tip|tur|seri|kademe|seviye|grup|faz|asama|adim|form|revizyon|class|type|grade|level|group|phase|stage|step|revision) (\d+)\b")
_CODE = re.compile(r"\b(?:[a-z]+-?\d[\w-]*|\d+-[a-z]\w*)")

# Ürün ve belge kodları (HP200, MT-2026-118) miktar değildir; para birimine bitişik yazılan tutar miktardır.
QUOTED_CODE = re.compile(r"\b(?!(?:TL|USD|EUR)\d)[A-ZÇĞİÖŞÜ]+-?\d[\w-]*")

# "Belgede yok" bir alıntıyla kanıtlanamaz: alıntı, belgenin geri kalanında ne olmadığını göstermez.
# "90 gün değil": cümle bu sayıyı ileri sürmüyor, reddediyor. Doğru söyleyip söylemediğine denetleyen model bakar.
_DENIED = re.compile(r"%?\d[\d.,]*%?(?:\s[^\W\d][^\s\d,;.]*){0,2}\s+degil\b|\bnot\s+%?\d[\d.,]*\d")
ABSENCE = re.compile(
    r"\b(?:bulunma(?:mak|mis|z|di)|bulunamadi|yer alma(?:mak|mis|z|di)|rastlanma|belirtilme(?:mis|mek|z)|duzenlenme(?:mis|mek)|"
    r"yazma(?:mak|mis)|sunulma(?:mis|mak)|verilme(?:mis|mek)|dogrulanama(?:mis|mak)|mevcut degil|(?:hukum|bilgi|madde|kayit|duzenleme) yok)\w*|"
    r"\b(?:not|no) (?:\w+ )?(?:mention|specif|found|stated|provided|included|information|provision)\w*")


def _plain(text: str) -> str:
    return "".join(c for c in fold(text) if c.isalnum())


def _strip_references(text: str, cited: list[Evidence]) -> str | None:
    """Madde, sayfa ve parça numaraları alıntıda değil, alıntının yerinde aranır. Yanlışsa None döner."""
    text = fold(text)
    places = [f"{e.document_name.replace('_', ' ')} {e.heading} {e.text}" for e in cited]
    pages = {str(p) for e in cited for p in [e.page, *(s["page"] for s in e.spans)]}

    for m in _REFERENCE.finditer(text):
        number, is_page = m[2] or m[3], (m[1] or m[0]).startswith(("sayfa", "page")) or "sayfa" in m[0]
        known = number in pages if is_page else any(re.search(rf"(?<![\d.]){re.escape(number)}(?!\d|\.\d)", p) for p in places)
        if not known:
            return None
    text = _REFERENCE.sub(" ", text)
    everything = fold("\n".join(places))
    text = _LABEL.sub(lambda m: " " if re.search(rf"\b{re.escape(m[0])}\b", everything) else m[0], text)
    codes = " ".join(_plain(p) for p in places)
    return _CODE.sub(lambda m: " " if _plain(m[0]) in codes else m[0], text)


# "5 yıldan 15 yıla kadar", "18-22 °C", "5 ile 10 arası", "5 to 15 years"
_RANGE = re.compile(r"(\d[\d.,]*)(?:\s?(?:-|–|\b(?:ile|ila|to)\b)\s?|(?:['’]|\s\w+)?(?:dan|den|tan|ten)\s)(\d[\d.,]*)")


def _in_range(number: set[Value], quote: str) -> bool:
    """Sayı, alıntıda yazan bir aralığa düşüyor mu?"""
    def one(vs: Iterable[Value]) -> set[Decimal]:
        return {v for v in vs if isinstance(v, Decimal)}
    ends = [[one(v for vs in values(x) for v in vs) for x in m.groups()] for m in _RANGE.finditer(fold(quote))]
    return any(a < n < b for low, high in ends for a in low for b in high for n in one(number))


def check(sentence: Sentence, evidence: dict[str, Evidence], absence_known: bool = False, question: str = "") -> Verdict:
    """Modelsiz denetim: kanıt getirildi mi, alıntı orada mı, sayılar alıntıda var mı?
    absence_known: sunucu o bilgiyi belgede kendisi arayıp bulamadı; "yok" demek serbesttir.
    question: sorudaki sayı ("12 yıldır çalışan") yalnızca alıntıdaki bir aralığa düşüyorsa cümlede geçebilir."""
    asked = values(question)
    known: list[set[Value]] = []
    cited: list[Evidence] = []
    quoted = ""
    for citation in sentence.citations:
        found = find_citation(citation, evidence)
        if isinstance(found, str):
            return Verdict(False, found)
        e, span = found
        cited.append(e)
        quoted += " " + fold(e.text[span.start:span.end])
        quote = e.text[span.start:span.end]
        known += values(QUOTED_CODE.sub(" ", quote)) + [v for v in asked if _in_range(v, quote)]
        line = e.text.rfind("\n", 0, span.start) + 1
        if " | " in e.text[line:].split("\n", 1)[0]:
            known += values(table_header(e.text, line))  # "2025 yılında": yıl satırda değil sütun adında yazar
        # Belge adındaki ve başlıktaki yıl cümlede geçebilir ("2026 yönetmeliğine göre").
        known += [v for v in values(f"{e.document_name.replace('_', ' ').replace('.', ' ')} {e.heading}")
                  if any(isinstance(x, Decimal) and 1900 <= x <= 2100 for x in v)]
    if not absence_known and ABSENCE.search(fold(sentence.text)) and not ABSENCE.search(quoted):
        return Verdict(False, "absence_claim")
    rest = _strip_references(sentence.text, cited)
    if rest is None:
        return Verdict(False, "number_mismatch", "madde ya da sayfa numarası")
    if unknown := [v for v in values(_DENIED.sub(" ", rest)) if not any(v & k for k in known)]:
        return Verdict(False, "number_mismatch", ", ".join(str(max(v)) for v in unknown))
    return Verdict(True)
