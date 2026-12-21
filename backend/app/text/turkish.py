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
