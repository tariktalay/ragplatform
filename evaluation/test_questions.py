import json
import re

import pypdfium2 as pdfium

from app.text.turkish import detect_lang
from evaluation.grade import has_fact
from evaluation.questions import DOCS, ENGLISH, SCANNED, load_questions

ALL = [q for split in ("tuning", "final", "english") for q in load_questions(split)]
TRUTH = json.loads((DOCS.parent / "ground_truth.json").read_text(encoding="utf-8"))


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def test_question_set_is_consistent():
    tuning, final = load_questions("tuning"), load_questions("final")
    assert (len(tuning), len(final)) == (42, 20)
    assert {q.type for q in tuning} - {"overview"} == {q.type for q in final}  # özet soruları sonradan eklendi, son set kilitli
    assert len({q.id for q in tuning + final}) == 62
    assert sum(not q.answerable for q in tuning) == 8
    assert sum(not q.answerable for q in final) == 4
    for q in tuning + final:
        assert q.documents and all((DOCS / d).exists() for d in q.documents), q.id
        assert bool(q.expected) == q.answerable, q.id


def test_english_set_covers_every_document_type_in_english():
    """İlk sette İngilizce sorulan yalnızca üç soru vardı ve hepsi tek bir dijital belgedendi."""
    english = load_questions("english")
    assert len(english) == 32 and {q.id for q in english}.isdisjoint(q.id for q in ALL if q.split != "english")

    def of(test) -> int:
        return sum(bool(test(q)) for q in english)

    assert of(lambda q: not q.answerable) == 6 and of(lambda q: q.lang == "tr") == 6
    assert of(lambda q: q.type == "table" and q.lang == "en") >= 5
    assert of(lambda q: q.answerable and {e.document for e in q.expected} & SCANNED & ENGLISH) >= 6
    for q in english:
        assert all((DOCS / d).exists() for d in q.documents) and bool(q.expected) == q.answerable, q.id


def test_values_of_the_two_pumps_can_not_be_confused():
    """İki kılavuz aynı sohbetteyken yanlış pompanın değeri doğru sayılmamalı."""
    for q in load_questions("english"):
        if {"HP200_Pump_Manual.pdf", "HP350_Pump_Manual.pdf"} <= set(q.documents) and q.facts and len({e.document for e in q.expected}) == 1:
            other = ({"HP200_Pump_Manual.pdf", "HP350_Pump_Manual.pdf"} - {q.expected[0].document}).pop()
            assert not all(has_fact(f, " ".join(TRUTH[other])) for f in q.facts), q.id


def test_grader_finds_the_facts_in_the_source_itself():
    """Belgedeki hâliyle bile tanınmayan bir beklenti, doğru cevabı yanlış sayardı."""
    for q in load_questions("english"):
        if q.lang == "en" and q.type not in ("calculation", "comparison") and {e.document for e in q.expected} <= ENGLISH:
            source = " ".join(TRUTH[e.document][e.page - 1] for e in q.expected)
            assert all(has_fact(f, source) for f in q.facts), (q.id, q.facts)


def test_right_value_in_the_other_language_is_not_wrong():
    """Taban yöntemi İngilizce soruya Türkçe cevap veriyor; "20 gün" ile "20 days" aynı bilgidir. Dil ayrı sayılır (report.py)."""
    pairs = (("days", "gün"), ("hours", "saat"), ("weeks", "hafta"), ("months", "ay"), ("litres", "litre"), ("tonnes", "ton"))
    for q in load_questions("english"):
        for fact in [*q.facts, *(c.value for c in q.cells if c.value)]:
            for en, tr in pairs:
                assert bool(re.search(rf"\d {en}\b", fact)) == bool(re.search(rf"\d {tr}\b", fact)), (q.id, fact)


def test_language_and_scan_lists_match_the_folder():
    assert ENGLISH | SCANNED <= {p.name for p in DOCS.iterdir()}
    for name in ENGLISH:
        assert detect_lang(" ".join(TRUTH[name])) == "en", name
    assert all(detect_lang(" ".join(pages)) == "tr" for name, pages in TRUTH.items() if name not in ENGLISH)


def test_expected_information_is_on_the_stated_page():
    for q in ALL:
        for e in q.expected:
            assert squash(e.quote) in squash(TRUTH[e.document][e.page - 1]), (q.id, e)


def test_comparison_questions_have_a_cell_for_every_pair():
    for q in ALL:
        if q.type != "comparison":
            continue
        headings = {c.heading for c in q.cells}
        assert {(c.heading, c.document) for c in q.cells} == {
            (h, d) for h in headings for d in q.documents
        }, q.id


def test_digital_documents_match_ground_truth_page_count():
    for path in DOCS.glob("*.pdf"):
        assert len(pdfium.PdfDocument(path)) == len(TRUTH[path.name]), path.name
