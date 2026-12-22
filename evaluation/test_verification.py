from app.answer.schema import Answer, Calculation
from evaluation.answers import as_shown, unchecked
from evaluation.verification import count


def calculation(op, *values):
    return Calculation(label="Toplam", op=op, unit="TL", inputs=[{"value": v, "citation": {"evidence_id": "K1", "quote": "x"}} for v in values])


def test_draft_is_read_as_the_user_would_have_seen_it():
    sentence = {"text": "Süre 30 gündür.", "citations": [{"evidence_id": "K1", "quote": "30 gün"}]}
    draft = Answer(coverage="partial", sentences=[sentence], calculations=[calculation("sum", "1.000", "250")], missing="Ceza yok.")
    assert as_shown(draft) == {"answer": "Süre 30 gündür.\nToplam: 1.250 TL (hesaplandı: 1.000 ; 250)", "missing": "Ceza yok."}
    assert as_shown(Answer(coverage="none", sentences=[sentence]))["answer"] == ""  # "yok" diyen cevabın cümlesi zaten gösterilmiyor
    assert unchecked(calculation("ratio", "5", "0")).startswith("Toplam: 0") and unchecked(calculation("sum", "5")) == ""


def test_count_pairs_the_two_states_of_the_same_answer():
    def row(id_, before, after, answerable=True):
        return {"id": id_, "answerable": answerable, "grade": after, "draft": {"grade": before} if before else None}

    rows = [row("A1", "correct", "correct"), row("A2", "correct", "refused"), row("A3", "wrong", "correct"), row("A4", "fabricated", "correct", False), row("A5", None, "correct", False)]
    c = count(rows)
    assert (c.before, c.after) == (3, 4)  # yazma adımına gelmeyen A5 iki yanda da aynıdır
    assert c.lost == ["A2"] and c.gained == ["A3", "A4"] and (c.fabricated_before, c.fabricated_after) == (1, 0)
