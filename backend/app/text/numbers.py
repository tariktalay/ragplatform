"""Metindeki sayı ve tarihleri, yazılışından bağımsız değerlere çevirir."""

import re
from datetime import date
from decimal import Decimal

from app.text.turkish import fold

Value = Decimal | date

_MONTHS = {m: i for names in (
    "ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik",
    "january february march april may june july august september october november december",
) for i, m in enumerate(names.split(), 1)}

_WORDS = {w: v for w, v in zip(
    "sifir bir iki uc dort bes alti yedi sekiz dokuz on yirmi otuz kirk elli altmis yetmis seksen doksan".split(),
    [*range(11), *range(20, 100, 10)])}
_WORDS |= {w: v for w, v in zip(
    "one two three four five six seven eight nine ten eleven twelve".split(), range(1, 13))}
_WORDS |= {w: v for w, v in zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10))}
_SCALES = {"yuz": 100, "hundred": 100, "bin": 1000, "thousand": 1000, "milyon": 10**6, "million": 10**6,
           "milyar": 10**9, "billion": 10**9}
# Sözcükle yazılan sayı yalnızca bir birimin önünde sayılır; "bir sözleşme" ya da "on the" sayı değildir.
_UNITS = r"(?:is gun|takvim gun|gun|ay|yil|hafta|saat|dakika|saniye|kez|kere|business day|calendar day|working day|" \
         r"day|month|year|week|hour|minute|second|time|percent)"

_DATE = re.compile(
    r"(?<!\d)(?:(?P<d1>\d{1,2}) (?P<m1>%(m)s) (?P<y1>\d{4})|(?P<m2>%(m)s) (?P<d2>\d{1,2}),? (?P<y2>\d{4})"
    r"|(?P<d3>\d{1,2})[./](?P<m3>\d{1,2})[./](?P<y3>\d{4})|(?P<y4>\d{4})-(?P<m4>\d{2})-(?P<d4>\d{2}))(?!\d)"
    % {"m": "|".join(_MONTHS)})
_NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")
_WORD_NUMBER = re.compile(r"\b(?:%s)(?: (?:%s))*\b" % (("|".join([*_WORDS, *_SCALES]),) * 2))
_SCALE_AFTER = re.compile(r"\s+(bin|milyon|milyar|thousand|million|billion)\b")


def _numeric(token: str) -> set[Decimal]:
    if ":" in token:
        parts = token.split(":")
        return {Decimal(f"{int(parts[0])}.{parts[1]}")} if len(parts) == 2 and parts[1].isdigit() else set()
    seps = [c for c in token if c in ".,"]
    if not seps:
        return {Decimal(token)}
    last = seps[-1]
    head, tail = token.rsplit(last, 1)
    plain = re.sub(r"[.,]", "", token)
    if len(set(seps)) == 2:  # 1.250,50 ya da 1,250.50
        return {Decimal(re.sub(r"[.,]", "", head) + "." + tail)}
    if len(seps) > 1:  # 5.002.000
        return {Decimal(plain)}
    decimal = Decimal(head + "." + tail)
    if len(tail) == 3 and not head.startswith("0") and len(head) <= 3:
        return {Decimal(plain), decimal}  # 1.250: bin iki yüz elli de olabilir, bir virgül yirmi beş de
    return {decimal}


def _word_value(phrase: str) -> Decimal:
    total = current = 0
    for w in phrase.split():
        if w in _WORDS:
            current += _WORDS[w]
        elif _SCALES[w] == 100:
            current = (current or 1) * 100
        else:
            total += (current or 1) * _SCALES[w]
            current = 0
    return Decimal(total + current)


def values(s: str) -> list[set[Value]]:
    """Her sayı ya da tarih geçişi için olası değerler kümesi, metindeki sırayla."""
    text = re.sub(r"\s", " ", fold(s))
    found: list[tuple[int, set[Value]]] = []

    def blank(match: re.Match) -> str:
        return "\x00" * len(match.group())

    def on_date(m: re.Match) -> str:
        g = {k[0]: v for k, v in m.groupdict().items() if v}
        month = _MONTHS.get(g["m"]) or int(g["m"])
        try:
            found.append((m.start(), {date(int(g["y"]), month, int(g["d"]))}))
        except ValueError:
            return m.group()
        return blank(m)

    text = _DATE.sub(on_date, text)

    for m in _NUMBER.finditer(text):
        before, after = text[m.start() - 1:m.start()], text[m.end():m.end() + 1]
        if before.isalpha() and after.isalpha() and not re.match(_UNITS, text[m.end():]):
            continue  # tes1im: OCR hatası, sayı değil; "geç45gün" ise boşluğu yutulmuş bir sayıdır
        candidates = _numeric(m.group())
        if scale := _SCALE_AFTER.match(text, m.end()):
            candidates = {c * _SCALES[scale.group(1)] for c in candidates}
        if re.search(r"(?:(?:^|[\s(])-%?|\beksi %?|\bminus )$", text[:m.start()]):
            candidates = {-c for c in candidates}
        if candidates:
            found.append((m.start(), candidates))

    for m in _WORD_NUMBER.finditer(text):
        percent = re.search(r"\byuzde $", text[:m.start()])
        if re.search(r"\d ?$", text[:m.start()]) or not (percent or re.match(rf" {_UNITS}", text[m.end():])):
            continue
        found.append((m.start(), {_word_value(m.group())}))
    for m in re.finditer(r"\byuzde (%s)\w+" % "|".join(sorted(_WORDS, key=len, reverse=True)), text):
        if not _WORD_NUMBER.fullmatch(m.group().split()[1]):  # yüzde yetmişi
            found.append((m.start(1), {Decimal(_WORDS[m.group(1)])}))

    return [v for _, v in sorted(found, key=lambda f: f[0])]


def same_values(a: str, b: str) -> bool:
    x, y = values(a), values(b)
    return len(x) == len(y) and all(p & q for p, q in zip(x, y))
