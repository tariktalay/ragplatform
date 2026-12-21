import unicodedata

_LOWER_TR = str.maketrans({"I": "ı", "İ": "i"})
_PLAIN = {"ı": "i", "İ": "i", "ł": "l", "ø": "o", "ß": "s", "’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"}


def lower_tr(s: str) -> str:
    return s.translate(_LOWER_TR).lower()


def _fold_char(ch: str) -> str:
    if ch in _PLAIN:
        return _PLAIN[ch]
    base = unicodedata.normalize("NFD", ch)[0].lower()
    return base if len(base) == 1 else ch


def fold(s: str) -> str:
    """Küçük harf ve sade Latin. Karakter sayısı değişmez, konumlar asıl metinle aynı kalır."""
    return "".join(map(_fold_char, s))


_TR_WORDS = frozenset("ve bir bu ile için olarak en da de göre veya ya olan kadar her değil sonra içinde".split())
_EN_WORDS = frozenset("the of and to is in for with on at be this that are by from or as not an".split())


def detect_lang(text: str) -> str:
    words = [w.strip(".,;:()\"'") for w in lower_tr(text).split()]
    tr, en = sum(w in _TR_WORDS for w in words), sum(w in _EN_WORDS for w in words)
    return "en" if en > tr else "tr"
