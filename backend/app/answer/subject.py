"""Yabancı özne denetimi: değer, sorulan nesneyi hiç anmayan bir belgeden mi alınmış?"""

import re
from collections import defaultdict
from collections.abc import Awaitable, Callable
from uuid import UUID

from app.answer.check import QUOTED_CODE
from app.answer.quoting import quotes
from app.answer.schema import Sentence
from app.retrieval.core import Evidence
from app.text.numbers import values
from app.text.turkish import fold

# "Bu parçaların birim fiyatı": cümle nesnenin adını yazmıyor ama sorudakini kastediyor.
_POINTS_BACK = re.compile(r"\b(?:bu|soz konusu|ilgili|anilan)\s+(?:parca|urun|malzeme|kalem|siparis|mal(?:in|lar)?\b|cihaz|ekipman)|"
                          r"\b(?:this|these|the said)\s+(?:part|product|item|material|order|service|device)")

# (belge, sözcük) çiftlerinden belgede gerçekten geçenleri döndürür; belgenin tamamına bakar.
Vocabulary = Callable[[set[UUID], list[str]], Awaitable[set[tuple[UUID, str]]]]


def word_stem(word: str) -> str:
    """Ekleri atmak yerine sözcüğün başına bakılır: "braketlerinin" -> "brake". Kodlar tireleri atılmış hâliyle aranır."""
    word = searchable(word)
    return word if any(ch.isdigit() for ch in word) else word[:5]


def searchable(text: str) -> str:
    return fold(text).replace("-", "")


def _value_documents(sentence: Sentence, evidence: dict[str, Evidence]) -> set[UUID]:
    """Cümledeki değerlerin alındığı belgeler: sayının yalnızca o belgenin alıntısında bulunduğu belge; sayı yoksa hepsi."""
    texts: dict[UUID, str] = defaultdict(str)
    for c, q in zip(sentence.citations, quotes(sentence.citations, evidence), strict=True):
        texts[evidence[c.evidence_id].document_id] += " " + q["metin"]
    having = [{d for d, t in texts.items() if any(n & q for q in values(t))} for n in values(QUOTED_CODE.sub(" ", sentence.text))]
    return {next(iter(h)) for h in having if len(h) == 1} or set(texts)


async def foreign_subject(question: str, sentence: Sentence, evidence: dict[str, Evidence], vocabulary: Vocabulary, lang: str) -> tuple[str, UUID] | None:
    """Sorudaki nesne, bir değerin alındığı belgede hiç geçmiyor ama başka bir belgede geçiyorsa adını ve o belgeyi döndürür.

    Model, bir belgedeki parçaya başka belgedeki fiyatı bağlayabiliyor; denetleyen küçük model de bunu çoğu kez kaçırıyor.
    Cümle nesneyi anmasa da verdiği değer sorunun cevabı diye okunur; soru değerin belgesini adıyla anıyorsa sorun yoktur.
    Her değer belgesine ayrı bakılır: iki belgeyi birleştiren cümlede ad birinde geçse de değer ötekinden gelebilir.
    Doğru cümleleri elememek için dar tutuldu: ad ya bir koddur ya da yan yana iki sözcüktür ve belgeyle soru aynı dildedir."""
    cited = [evidence[c.evidence_id] for c in sentence.citations]
    names = searchable(" ".join(e.document_name for e in cited))
    words = re.findall(r"\w+(?:-\w+)*", question)
    text = {word_stem(w) for w in re.findall(r"\w+(?:-\w+)*", sentence.text)}
    has_value = bool(values(QUOTED_CODE.sub(" ", sentence.text)))
    for document in sorted(_value_documents(sentence, evidence), key=str):
        source = next(e for e in cited if e.document_id == document)
        if source.lang != lang:
            continue
        others = searchable("\n".join(e.text for e in evidence.values() if e.document_id != document))
        asked_there = any(len(w) >= 4 and word_stem(w) in searchable(source.document_name) for w in words)
        implied = _POINTS_BACK.search(fold(sentence.text)) or (has_value and not asked_there)
        said = text | {word_stem(w) for w in words} if implied else text
        usable = [len(w) >= 4 and not w.isdecimal() and (stem := word_stem(w)) in said and stem in others and stem not in names for w in words]
        groups = [(w,) for w, ok in zip(words, usable, strict=True) if ok and any(ch.isdigit() for ch in w)]
        groups += [(v, w) for v, w, a, b in zip(words, words[1:], usable, usable[1:], strict=False)
                   if a and b and re.search(rf"\b{re.escape(word_stem(v))}\w*\s+{re.escape(word_stem(w))}", others)]
        if not groups:
            continue
        known = await vocabulary({document}, sorted({word_stem(w) for g in groups for w in g}))
        if foreign := [g for g in groups if not any((document, word_stem(w)) in known for w in g)]:
            return " ".join(dict.fromkeys(w for g in foreign for w in g)), document
    return None
