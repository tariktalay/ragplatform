"""Eksik notunun denetimi. Not alıntısızdır, bu yüzden bilgi taşıyamaz: yalnızca sorulan şeyin bulunmadığını söyleyebilir."""

import re

from app.answer.subject import word_stem
from app.text.turkish import fold

_CLAUSE = re.compile(r"\s*;\s*|(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ\"“'])")
_SUFFIX = re.compile(r"(?<=\w)'\w{1,6}\b")

# "Bulunmuyor", "yer almamaktadır", "belirtilmemiş". Başka fiillerin olumsuzu ("feshedilmemiş", "verilmemiş") bilgi verebilir, sayılmaz.
_NEGATIVE = r"(?:a?m[ae](?:z|mis|mak|mek|di)|m[iu]yor)\w*"
_STATEMENT = re.compile(rf"(?:{_NEGATIVE}|\bdegil\w*|(?:mekte|makta|mis|mus)(?:[dt][iu]r)?)\W*$")  # yargı bildiren cümle sonu
_VERB = re.compile(rf"(?:bulun|al|belirt(?:il)?|rastlan|yaz(?:il)?|gec|dogrulan){_NEGATIVE}")
_ABSENT = re.compile(rf"\byok(?:tur)?\b|\b(?:mevcut|yazili) degil|\b(?:yer al|bulun|belirt(?:il)?|rastlan|yaz(?:il)?|gec|dogrulan){_NEGATIVE}|"
                     r"\bnot (?:\w+ )?(?:mention|specif|found|state|contain)|\bno (?:information|mention)\b|\bthere is no\b")
# Tek başına bilgi taşımayan adlar; ek alabildikleri için baş tarafıyla aranır.
_NOUNS = ("belge", "kanit", "kaynak", "dosya", "bolum", "madde", "hukum", "hukm", "bilgi", "kayit", "kayd", "ifade", "duzenleme", "ayrinti", "veri", "konu",
          "sozlesme", "sartname", "yonetmeli", "talimat", "tutana", "rapor", "kilavuz", "tablo", "butce", "tedarik",
          "sure", "oran", "tutar", "miktar", "sayi", "tarih", "yil", "gun", "kalem", "deger", "gerekce", "neden", "kisi",
          "sorulan", "sorunun", "istenen", "saglanan", "sunulan", "ayrilan", "herhangi", "hicbir", "ilgili", "iliskin", "hakkinda", "mevcut", "yazili", "acikca",
          "tamaminda", "arasinda", "icinde",
          "document", "evidence", "source", "file", "section", "clause", "information", "mention", "specif", "state", "provi", "inclu", "contain", "found",
          "given", "question", "asked", "part", "value", "reason")
_SMALL = frozenset("yer bir bu bunu buna bunun bunlar boyle o ait dair icin ve veya ya da de ile her iki hic olarak adi adli yok yoktur degil kismi "
                   "the a an of in on for to is are was were be been any no not it its this that these there does do and or by with about".split())


def clean_note(note: str, question: str, names: list[str], lang: str) -> str:
    """Notun bilgi taşımayan cümleciklerini döndürür; hiçbiri yoksa boş döner.

    Sorunun ve belge adlarının sözcükleri serbesttir. Yokluk bildirmeyen cümlecik kullanıcının kendi sözleriyle de bir bilgi
    öne sürebilir ("sözleşme feshedildi"); o yüzden sunucunun "bulunamadı" kalıbına alınır, yargı bildiriyorsa atılır."""
    known = _words(f"{question} {' '.join(names)}")
    stems = {word_stem(w) for w in known if len(w) >= 3 and not any(ch.isdigit() for ch in w)}
    kept = []
    for clause in filter(None, (c.strip() for c in _CLAUSE.split(note.strip()))):
        if not all(w in known or w in _SMALL or _VERB.fullmatch(w) or (not any(ch.isdigit() for ch in w) and (w.startswith(_NOUNS) or _same_word(w, stems)))
                   for w in _words(clause)):
            continue
        if _ABSENT.search(fold(clause)):
            kept.append(clause if clause[-1] in ".!?" else clause + ".")
        elif not _STATEMENT.search(fold(clause)):
            kept.append(f"“{clause.rstrip('.!? ')}”: " + ("not found in the documents." if lang == "en" else "belgelerde bulunamadı."))
    return " ".join(kept)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", _SUFFIX.sub("", fold(text))))



def _same_word(word: str, stems: set[str]) -> bool:
    """Ekleri farklı aynı sözcük: "süresi" ile "süreleri", "kâr" ile "kârı"."""
    stem = word_stem(word)
    return len(stem) >= 3 and any(stem[:4] == s[:4] or s.startswith(stem) or stem.startswith(s) for s in stems)
