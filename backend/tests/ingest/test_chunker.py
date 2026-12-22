import pytest

from app.ingest.chunker import chunk
from app.ingest.parser import Block, ParsedDocument, Span
from app.text.sentences import split_sentences

SENTENCE = "Bu madde kapsamında yapılan işler, {} numaralı kayda göre denetlenir ve sonucu yazılı olarak bildirilir."


def text(content, heading=("Madde 1",), page=1):
    return Block("text", content, page, [Span(0, len(content), page, (0.1, 0.1, 0.9, 0.2))], list(heading))


def table(rows, header="Kod | Tutar", page=1):
    lines, spans, at = [], [], 0
    for r in rows:
        spans.append(Span(at, at + len(r), page, (0.1, 0.1, 0.9, 0.2)))
        lines.append(r)
        at += len(r) + 1
    return Block("table", "\n".join(lines), page, spans, ["Tablo"], header)


@pytest.fixture
def run(cfg, count_tokens):
    def go(*blocks, **changes):
        return chunk(ParsedDocument([], list(blocks)), cfg.chunking.model_copy(update=changes), "Ornek_Belge.pdf", count_tokens)
    return go


def test_sentences_do_not_break_on_turkish_abbreviations_and_numbers():
    s = 'Örnek A.Ş. ile Karayel Ltd. Şti. anlaştı. Tutar 1.250,50 TL\'dir. Tarih 01.03.2026. Bkz. Madde 5. 6.2 Teslim yapılır.'
    assert split_sentences(s) == ["Örnek A.Ş. ile Karayel Ltd. Şti. anlaştı.", "Tutar 1.250,50 TL'dir.", "Tarih 01.03.2026.",
                                  "Bkz. Madde 5.", "6.2 Teslim yapılır."]


def test_limits_and_sentence_boundaries(run, count_tokens):
    chunks = run(text(" ".join(SENTENCE.format(i) for i in range(60))))
    assert len(chunks) > 3
    assert all(count_tokens(c.text) <= 300 and c.text.endswith("bildirilir.") for c in chunks)
    assert all(c.token_count == count_tokens(c.text) for c in chunks)


def test_short_paragraphs_of_one_heading_are_joined_but_headings_are_not_mixed(run):
    chunks = run(text("Bir.", ["A"]), text("İki.", ["A"]), text("Üç.", ["B"]))
    assert [(c.text, c.heading_path) for c in chunks] == [("Bir.\nİki.", ["A"]), ("Üç.", ["B"])]
    assert [c.position for c in chunks] == [0, 1]


def test_small_table_stays_whole_and_big_table_repeats_header(run, count_tokens):
    assert len(run(table([f"{i} | {i * 1000}" for i in range(10)]))) == 1
    chunks = run(table([f"{i} | {i * 1000} TL" for i in range(300)]))
    assert len(chunks) > 2 and all(c.text.startswith("Kod | Tutar\n") and count_tokens(c.text) <= 450 for c in chunks)
    rows = [r for c in chunks for r in c.text.split("\n")[1:]]
    assert rows == [f"{i} | {i * 1000} TL" for i in range(300)]


def test_overlap_repeats_last_sentence_only_when_asked(run):
    body = text(" ".join(SENTENCE.format(i) for i in range(30)))
    for overlap in (0, 1):
        first, second = run(body, overlap_sentences=overlap)[:2]
        repeated = second.text.startswith(split_sentences(first.text)[-1])
        assert repeated is bool(overlap)


def test_prefix_has_readable_file_name_and_heading_path(run):
    c = run(text("Metin.", ["Bölüm 3", "Madde 6"]))[0]
    assert c.prefix == "Ornek Belge > Bölüm 3 > Madde 6"
    assert run(text("Metin."), context_prefix=False)[0].prefix == ""


def test_spans_point_at_the_page_and_place_of_each_part(run):
    c = run(text("Birinci sayfadaki cümle.", page=1), text("İkinci sayfadaki cümle.", page=2))[0]
    assert [(c.text[s.start:s.end], s.page) for s in c.spans] == [("Birinci sayfadaki cümle.", 1), ("İkinci sayfadaki cümle.", 2)]
    t = run(table([f"{i} | {i * 1000} TL" for i in range(300)]))[1]
    assert all(t.text[s.start:s.end].endswith("TL") for s in t.spans) and len(t.spans) == t.text.count("\n")


def test_paragraph_crossing_pages_keeps_both_pages(run):
    s = " ".join(SENTENCE.format(i) for i in range(20))
    half = s.index(SENTENCE.format(10))
    block = Block("text", s, 1, [Span(0, half, 1, (0, .8, 1, .9)), Span(half, len(s), 2, (0, .1, 1, .2))], ["A"])
    chunks = run(block)
    assert chunks[0].page == 1 and chunks[-1].page == 2
    for c in chunks:
        for sp in c.spans:
            numbers = [int(w) for w in c.text[sp.start:sp.end].split() if w.isdigit()]
            assert all((n < 10) == (sp.page == 1) for n in numbers)


def test_sentence_longer_than_the_limit_is_still_cut(run, count_tokens):
    chunks = run(text("kelime " * 900))
    assert all(count_tokens(c.text) <= 300 for c in chunks) and sum(c.text.count("kelime") for c in chunks) == 900
