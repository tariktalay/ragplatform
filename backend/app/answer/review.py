"""Yazılan cevabı denetletir, geçmeyenler için bir düzeltme turu yapar ve yalnızca geçenleri sonuca yazar. İki mod da bunu kullanır."""

import re
from dataclasses import dataclass
from decimal import Decimal

from app.answer import schema
from app.answer.calculate import Calculated
from app.answer.note import clean_note
from app.answer.quoting import locate
from app.answer.schema import Answer, Calculation, Result, Sentence, ShownSentence, Verdict
from app.answer.subject import Vocabulary
from app.answer.verify import judge_all
from app.clients.llm import LLM, Pool
from app.retrieval.core import Evidence
from app.text.numbers import values
from app.text.sentences import split_sentences
from app.text.turkish import detect_lang

Accepted = tuple[Calculation, Calculated]

_REASONS = {
    "unknown_evidence": "gösterilen kanıt kimliği yok",
    "quote_not_found": "alıntı o kanıtta harfi harfine geçmiyor",
    "number_mismatch": "cümledeki ya da girdideki bir sayı alıntıda geçmiyor. Sayıyı sen hesapladıysan cümleyi bırak, "
                       "işlemi ve girdilerini calculations alanına yaz",
    "not_supported": "alıntı cümlenin söylediğini desteklemiyor",
    "absence_claim": "bir bilginin belgede bulunmadığı alıntıyla kanıtlanamaz; cümle yazma, missing alanında belirt",
    "different_documents": "çarpma ve yüzde yalnızca aynı belgedeki sayılarla yapılır",
    "invalid_calculation": "hesap için en az iki girdi gerekir (ör. percent: yüzde ve uygulandığı tutar); fark, oran ve yüzdede tam iki",
}


@dataclass(frozen=True)
class Round:
    """Bir yazım ve denetimin sonucu: verdicts cümlelerle, calculated hesaplarla aynı sıradadır."""

    answer: Answer
    verdicts: list[Verdict]
    calculated: list[Calculated]

    @property
    def sentences(self) -> list[tuple[Sentence, Verdict]]:
        return list(zip(self.answer.sentences, self.verdicts, strict=True))

    @property
    def calculations(self) -> list[Accepted]:
        return list(zip(self.answer.calculations, self.calculated, strict=True))

    def rejected(self) -> list[dict]:
        """Elenen satırların kaydı; kullanıcıya gösterilmez, ölçümde okunur."""
        return ([{"text": s.text, "reason": v.reason, "quotes": [f"{c.evidence_id}: {c.quote}" for c in s.citations]}
                 for s, v in self.sentences if not v.ok]
                + [{"text": f"hesap: {c.label}", "reason": r.reason, "quotes": [f"{i.value} | {i.citation.evidence_id}: {i.citation.quote}" for i in c.inputs]}
                   for c, r in self.calculations if not r.ok])


async def verify_and_fill(result: Result, answer: Answer, evidence: dict[str, Evidence], llm: LLM, messages: list[dict], lang: str,
                          pool: Pool = "chat", vocabulary: Vocabulary | None = None) -> None:
    """Cümleleri ve hesapları denetler. Geçemeyenler için bir düzeltme hakkı vardır, sonra atılır."""

    async def verified(a: Answer) -> Round:
        _clean(a)
        verdicts, calculated, used = await judge_all(result.question, a.sentences, a.calculations, evidence, llm, lang, pool, vocabulary)
        result.usage += used
        done = Round(a, verdicts, calculated)
        result.rejected += done.rejected()
        return done

    missing = (answer.missing or "").strip()
    first = await verified(answer)
    sentences = [s for s, v in first.sentences if v.ok]
    calculations = [(c, r) for c, r in first.calculations if r.ok]

    problems = _problems(first, missing, result.question)
    empty = not answer.sentences and not answer.calculations
    wrong_numbers = unknown_numbers(result.question, list(evidence.values()))[1] if empty else []
    if problems or wrong_numbers:
        fixed, used = await llm.structured(_correction(messages, answer, problems, wrong_numbers), Answer, pool=pool)
        result.usage += used
        if _has_new_fact(missing, result.question):
            missing = (fixed.missing or "").strip()
        second = await verified(fixed)
        sentences, calculations, result.dropped = _merge(first, second, missing, evidence)

    result.sentences = [ShownSentence(s.text, [locate(c, evidence[c.evidence_id]) for c in s.citations]) for s in sentences]
    result.calculations = [schema.Calculated(c.label, r.shown, r.formula, [locate(i.citation, evidence[i.citation.evidence_id]) for i in c.inputs])
                           for c, r in calculations]
    if not sentences and not calculations and not missing:
        # Model cevabı bulduğunu söylüyor, denetçi "sorulan bu değil" diyor. Bilginin belgede olmadığı kesin değildir.
        result.dropped = max(result.dropped, sum(v.reason == "off_topic" for v in first.verdicts))
    result.missing = _note(first, missing, result.question, evidence, lang, answered=bool(sentences or calculations))
    if not sentences and not calculations:
        result.status = "not_found"
    else:
        result.status = "partial" if result.missing or result.dropped else "answered"


def _problems(first: Round, missing: str, question: str) -> list[str]:
    """Modele düzeltmesi için gösterilecek satırlar."""
    problems = []
    for s, v in first.sentences:
        if not _needs_no_fix(v, missing, first.calculated):
            detail = ("alıntıda olmayan sayı: " if v.reason == "number_mismatch" else "") + v.detail if v.detail else ""
            problems.append(f"- Cümle: {s.text!r}: {_REASONS[v.reason]}{f' ({detail})' if detail else ''}.")
    problems += [f"- Hesap: {c.label!r}: {_REASONS[r.reason]}. Her girdinin alıntısı, o sayının yazdığı satırın kendisidir."
                 for c, r in first.calculations if not _needs_no_fix(r, missing, first.calculated)]
    if _has_new_fact(missing, question):
        problems.append(f"- missing alanı: {missing!r}: belgedeki bir bilgiyi alıntısız yazıyor. O bilgiyi alıntısıyla cümle olarak yaz; "
                        "missing alanında yalnızca neyin bulunmadığını söyle, sayı yazma.")
    return problems


def _correction(messages: list[dict], answer: Answer, problems: list[str], wrong_numbers: list[str]) -> list[dict]:
    if problems:
        return [*messages, {"role": "assistant", "content": answer.model_dump_json()}, {"role": "user", "content":
                "Şunlar denetimden geçmedi:\n" + "\n".join(problems) + "\nYalnızca bunları düzeltip aynı şemayla yaz. "
                "Kanıtta dayanağı olmayanı hiç yazma; kalan cümleleri yineleme."}]
    # Cevap boş ve soruda belgede geçmeyen bir sayı var: yanlış varsayım modeli durdurmuş olabilir.
    return [*messages[:-1], {"role": "user", "content": messages[-1]["content"] +
            f"\nSoruyu, içinde {', '.join(wrong_numbers)} sayısı yokmuş gibi oku: belgede bu konuda hangi değer yazıyor? Alıntısıyla yaz."}]


def _merge(first: Round, second: Round, missing: str, evidence: dict[str, Evidence]) -> tuple[list[Sentence], list[Accepted], int]:
    """İlk turda geçenler ile düzeltilenleri birleştirir. Üçüncü değer, yine de gösterilemeyen satır sayısıdır."""
    # Yabancı bulunan belge ve sorulmadığı söylenen cümle, düzeltme turunda da geri gelemez.
    foreign = {d for v in [*first.verdicts, *first.calculated] for d in v.documents}
    unasked = {s.text for s, v in first.sentences if v.reason == "off_topic"}
    corrected = [s for s, v in second.sentences
                 if v.ok and s.text not in unasked and not foreign & {evidence[c.evidence_id].document_id for c in s.citations}]
    kept = [s if v.ok else None for s, v in first.sentences]
    known = {s.text for s in kept if s}
    at = next((i for i, s in enumerate(kept) if s is None), len(kept))
    kept[at:at] = [s for s in corrected if s.text not in known]

    calculations = [(c, r) for c, r in first.calculations if r.ok]
    fixed = [(c, r) for c, r in second.calculations
             if r.ok and not foreign & {evidence[i.citation.evidence_id].document_id for i in c.inputs}]
    shown = {r.shown for _, r in calculations}
    calculations += [(c, r) for c, r in fixed if r.shown not in shown]

    def unfixed(checked: list, calculated: list[Calculated]) -> int:
        return sum(not _needs_no_fix(v, missing, calculated) for v in checked)

    # Kabul edilen cümle yalnızca yan bilgi olabilir; ikinci turda da elenen cümle bu yüzden ayrıca sayılır.
    dropped = (max(0, unfixed(first.verdicts, first.calculated) - len(corrected), unfixed(second.verdicts, second.calculated))
               + max(0, unfixed(first.calculated, first.calculated) - len(fixed)))
    return [s for s in kept if s], calculations, dropped


def _note(first: Round, missing: str, question: str, evidence: dict[str, Evidence], lang: str, answered: bool) -> str | None:
    """"Bulunamayan" satırı: modelin temizlenmiş notu ve sorulan nesneye bağlanamayan belgeler."""
    if missing:
        missing = clean_note(missing, question, [e.document_name for e in evidence.values()], lang)
        if not missing and answered:
            missing = "Part of the question was not found in the documents." if lang == "en" else "Sorunun bir kısmı belgelerde bulunamadı."
    unrelated = {(v.detail, e.document_name) for v in [*first.verdicts, *first.calculated] if v.reason == "foreign_subject"
                 for e in evidence.values() if e.document_id in v.documents}
    notes = [f'"{name}" does not appear in {document}; its content could not be tied to what you asked.' if lang == "en" else
             f'"{name}" adı {document} belgesinde geçmiyor; oradaki bilginin sorduğun şeye ait olduğu doğrulanamadı.' for name, document in sorted(unrelated)]
    return " ".join([*([missing] if missing else []), *notes]) or None


def _has_new_fact(missing: str, question: str) -> bool:
    """Eksik notu alıntısızdır, denetlenemez. Bu yüzden içinde soruda geçmeyen bir sayı olamaz."""
    asked = values(question)
    return any(not any(v & k for k in asked) for v in values(missing))


def _needs_no_fix(v: Verdict | Calculated, missing: str, calculated: list[Calculated]) -> bool:
    """Soruyla ilgisiz satır ve başka belgedeki nesneye bağlanan değer düzeltilmez, atılır: model adı "bu kalem" diye saklayıp
    aynı bağı yeniden kurabiliyor. Notta zaten söylenen "belgede yok" ve hesap satırının zaten gösterdiği sonuç da öyle."""
    if v.ok or v.reason in ("off_topic", "foreign_subject") or (v.reason == "absence_claim" and missing):
        return True
    results = {str(r.value.normalize()) for r in calculated if r.ok}
    unknown = [str(Decimal(n).normalize()) for n in getattr(v, "detail", "").split(", ") if re.fullmatch(r"-?[\d.]+", n)]
    return bool(unknown) and set(unknown) <= results


def unknown_numbers(question: str, items: list[Evidence]) -> tuple[list[str], list[str]]:
    """Soruda geçip kanıtlarda geçmeyen (yıllar, öteki sayılar). Yanlış varsayım çoğu zaman böyle bir sayıdır."""
    known = [v for e in items for v in values(f"{e.document_name.replace('_', ' ').replace('.', ' ')} {e.heading} {e.text}")]
    unknown = [str(max(v)) for v in values(question) if not any(v & k for k in known)]
    years = [n for n in unknown if re.fullmatch(r"(?:19|20)\d\d", n)]
    return years, [n for n in unknown if n not in years]


_EVIDENCE_MARK = re.compile(r"\s*[\[(]K\d+(?:\s*[,;]\s*K\d+)*[\])]")


def _parts(text: str) -> list[str]:
    """Cümleler ve noktalı virgülle bağlanmış yan cümleler; her biri tek başına okunacak biçimde yazılır."""
    parts = []
    for sentence in split_sentences(text):
        for clause in sentence.split("; "):
            clause = clause.strip()
            if clause:
                first = "İ" if clause[0] == "i" and detect_lang(text) == "tr" else clause[0].upper()
                parts.append(first + clause[1:] + ("" if clause[-1] in ".!?…:" else "."))
    return parts


def _clean(answer: Answer) -> None:
    # Girdisi olmayan ya da tek sayıyı "toplayan" satır hesap değildir.
    answer.calculations = [c for c in answer.calculations if len(c.inputs) > (1 if c.op == "sum" else 0)]
    # Tek alana birkaç cümle yazılmışsa ayrılır: birinin kusuru ötekini düşürmesin.
    answer.sentences = [Sentence(text=part.strip(), citations=s.citations) for s in answer.sentences
                        for part in _parts(_EVIDENCE_MARK.sub("", s.text))]
