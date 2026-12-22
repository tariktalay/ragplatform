import json
import re

import pypdfium2 as pdfium

from evaluation.questions import DOCS, load_questions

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


def test_expected_information_is_on_the_stated_page():
    for q in load_questions("tuning") + load_questions("final"):
        for e in q.expected:
            assert squash(e.quote) in squash(TRUTH[e.document][e.page - 1]), (q.id, e)


def test_comparison_questions_have_a_cell_for_every_pair():
    for q in load_questions("tuning") + load_questions("final"):
        if q.type != "comparison":
            continue
        headings = {c.heading for c in q.cells}
        assert {(c.heading, c.document) for c in q.cells} == {
            (h, d) for h in headings for d in q.documents
        }, q.id


def test_digital_documents_match_ground_truth_page_count():
    for path in DOCS.glob("*.pdf"):
        assert len(pdfium.PdfDocument(path)) == len(TRUTH[path.name]), path.name
