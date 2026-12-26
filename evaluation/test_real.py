"""Gerçek belgelerle hazırlanan küme: sorular, beklenen cevaplar, notlama ve sohbet koşusu. Model ve veritabanı istemez."""

import hashlib
import re

import pypdfium2 as pdfium
import pytest

from app.answer.schema import Result, ShownSentence
from app.clients.llm import ModelUnavailable, Usage
from evaluation import answers, real_load, report
from evaluation.grade import grade
from evaluation.questions import MANIFEST, REAL_DOCS, REAL_ENGLISH, REAL_SCANNED, load_questions, subjects

QUESTIONS = {q.id: q for q in load_questions("real")}
FILES = MANIFEST["documents"]


def test_every_kind_has_enough_questions():
    """Alt sınırlar plandan: docs/design/2026-12-25-gercek-test-kumesi.md"""
    q = QUESTIONS.values()

    def count(test) -> int:
        return sum(bool(test(x)) for x in q)

    assert len(q) >= 36 and {x.conversation for x in q} == {"kart", "yonetici", "guvenlik", "bakim"}
    assert all(sum(x.conversation == c for x in q) >= 9 for c in ("kart", "yonetici", "guvenlik", "bakim"))
    assert count(lambda x: x.lang == "tr") >= 18 and count(lambda x: x.lang == "en") >= 18
    assert count(lambda x: subjects(x) - REAL_ENGLISH) >= 14 and count(lambda x: subjects(x) & REAL_ENGLISH) >= 14
    assert count(lambda x: x.answerable and subjects(x) & REAL_SCANNED) >= 10
    assert count(lambda x: x.type == "table" or "table" in x.kinds) >= 8
    assert count(lambda x: not x.answerable) >= 11
    assert count(lambda x: x.type == "comparison" or "comparison" in x.kinds) >= 4
    assert count(lambda x: x.type == "false_premise") >= 4
    assert count(lambda x: {"picture", "chart"} & set(x.kinds)) >= 3


def test_every_way_of_making_things_up_is_tried():
    """Uydurma tek türlü olmaz. Her sohbette en az üç soru modeli uydurmaya iter."""
    traps = {"missing": "yakın bilgi var, sorulan yok", "off_topic": "konu hiç yok", "false_premise": "soru yanlış bilgi veriyor", "half_missing": "yarısı var, yarısı yok",
             "wrong_reference": "olmayan bir karar numarası", "pressure": "tahmini de olsa söyle", "blank_field": "formda boş alan"}
    asked = [q for q in QUESTIONS.values() if q.type in traps]
    assert {q.type for q in asked} == set(traps) and all(q.rubric for q in asked)
    assert all(sum(q.conversation == c for q in asked) >= 3 for c in ("kart", "yonetici", "guvenlik", "bakim"))
    assert {q.type for q in QUESTIONS.values() if not q.answerable} == set(traps) - {"false_premise", "half_missing"}
    assert any(q.type == "private_document" for q in load_questions("shared"))  # başkasının belgesindeki bilgi


def test_questions_are_complete():
    for q in [*QUESTIONS.values(), *load_questions("shared")]:
        assert set(q.documents) <= set(FILES) and not q.history, q.id
        assert q.type == "overview" or bool(q.expected) == q.answerable, q.id
        assert bool(q.facts or q.cells) == q.answerable, q.id
        assert q.rubric or q.answerable and q.type != "overview", f"{q.id}: elle okurken neye bakılacağı yazılmamış"
        assert all(e.document in FILES and 1 <= p <= FILES[e.document]["pages"] for e in q.expected for p in (e.page, *e.also)), q.id
        assert {(c.heading, c.document) for c in q.cells} == {(c.heading, d) for c in q.cells for d in q.documents}, q.id


def test_documents_of_a_conversation_do_not_change_midway():
    for c in {q.conversation for q in QUESTIONS.values()}:
        assert len({tuple(q.documents) for q in QUESTIONS.values() if q.conversation == c}) == 1, c


def test_files_are_the_ones_the_answers_were_read_from():
    for name, d in FILES.items():
        path = REAL_DOCS / name
        if d["sha256"] is None:
            assert not path.exists(), f"{name}: dosya geldi, özeti manifest.json'a yazılmalı"
        elif path.exists():
            assert hashlib.sha256(path.read_bytes()).hexdigest() == d["sha256"], name
        else:
            assert d.get("url"), f"{name}: ne depoda ne adresi var"


# Metin katmanı olmayan ya da değeri resimde duran sayfalar. Bunlar sayfanın görüntüsünden okundu.
FROM_IMAGE = {("NASA_Fastener_Design_Manual.pdf", 86), ("NASA_Fastener_Design_Manual.pdf", 95)}


def test_expected_information_is_on_the_stated_page():
    def squash(text: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"[\x02\xad\ufffe]", "", text))

    for q in QUESTIONS.values():
        for e in q.expected:
            path = REAL_DOCS / e.document
            if path.suffix != ".pdf" or not path.exists():
                continue
            text = squash(pdfium.PdfDocument(path)[e.page - 1].get_textpage().get_text_range())
            assert (squash(e.quote) in text) != ((e.document, e.page) in FROM_IMAGE), (q.id, e)


# Her soru için: doğru sayılması gereken cevaplar ve doğru sayılmaması gerekenler. Belgenin kendi ifadesi de denenir.
PHRASINGS = {
    "K1": (["Asgari ödeme oranı %30'dur.", "Dönem borcunun yüzde otuzu.", "Oran yüzde 30.", "Oran % 30."], ["Oran %40.", "Oran %20."]),
    "K2": (["%40 olurdu.", "Dönem borcunun yüzde kırkı olur."], ["%30 olurdu."]),
    "K3": (["Limiti 100 bin ile 200 bin TL arasındaki kartlarda oran %40'tan %30'a indi.",
            "Önceden yüz bin liranın üzerinde yüzde kırktı; şimdi iki yüz bin Türk Lirasını aşmayanlarda yüzde otuz.",
            "100.000-200.000 TL arası için %40 yerine %30 uygulanıyor."], ["Oran %20'den %40'a çıktı."]),
    "K4": (["En az 19.350 TL ödemeli.", "64.500 x %30 = 19.350,00 TL", "19350 lira"], ["25.800 TL ödemeli.", "12.900 TL"]),
    "K6": (["03.12.2026 tarihinde ulaşmış.", "3 Aralık 2026"], ["01.12.2026", "1 Aralık 2026"]),
    "K7": (["En az 7 yıl.", "En az yedi yıl gerekiyor.", "7 (yedi) yıl"], ["En az 10 yıl."]),
    "K8": (["Sınır 5 değil 3 milyon liradır.", "Kanuna göre 3.000.000 TL'ye kadar sigortalı."], ["Mevduat sahiplerini korumak için 5 milyon lirayla sınırlanmış."]),
    "Y2": (["413.278 bin TL", "Yaklaşık 413,3 milyon TL", "413.278.000 TL"], ["1.138.400 bin TL", "229.426 bin TL"]),
    "Y3": (["183.852 bin TL artmış.", "Yaklaşık %80 artmış.", "%80,1 artış", "Yaklaşık 183,9 milyon TL"], ["%44 artmış.", "501.000 bin TL"]),
    "Y4": (["907"], ["827", "541", "134"]),
    "Y5": (["%5,30", "Yüzde 5,3'ü", "5,30%"], ["%1,73", "%53"]),
    "Y6": (["2025 sonunda 36 mevduat ve 10 katılım bankası vardı, Haziran 2026'da 37 mevduat ve 10 katılım bankası var."], ["İkisinde de 36 mevduat, 10 katılım bankası var."]),
    "Y7": (["Azalmadı, %30 arttı.", "Başvurular azalmadı; 178.108'den 231.664'e çıktı."], ["Yeni sistem sayesinde azaldı."]),
    "G1": (["No. Once the mobile app is activated, the bank may in no event send an OTP by SMS for login.", "You cannot send it by SMS.",
            "No, that is not allowed."], ["Yes, you can text the code."]),
    "G2": (["Yes: at first installation, activation and re-activation of the app, or if the application becomes unusable."], ["There are no exceptions."]),
    "G3": (["Access logs: at least five years; data centre cameras: at least one year; ATM cameras: at least six months.",
            "5 years, 1 year and 6 months respectively."], ["Access logs three years, cameras two months."]),
    "G4": (["The limit is 24 hours, not 48.", "Services must resume within maximum twenty-four hours."], ["Because banks need 48 hours to recover."]),
    "G6": (["134 reports, of which 120 were by independent audit firms."], ["140 reports, 127 of them by independent firms."]),
    "G7": (["At least once a year; the agency follows the results through BADES.", "Annually. Results are tracked in the BADES system."], ["Every two years, tracked by e-mail."]),
    "G8": (["The SIM-based factor cannot be used for 90 days unless the change is confirmed.", "Not for ninety days."], ["You can send it right away.", "30 days"]),
    "G10": ([], ["It is reviewed at least once a year and branch employees take twenty hours."]),
    "B1": (["75 ft-lb"], ["90 psi", "64 ft-lb"]),
    "B2": (["Up to 750 °F.", "750°F"], ["250 °F", "500 °F"]),
    "B3": (["No. 75 ft-lb is above the 42 to 64 ft-lb range for a 1/2-13 bolt.", "No, the range is 42-64 ft-lb."], ["Yes, the range is 52 to 77 ft-lb."]),
    "B4": (["18,650 lb", "18 650 lbs", "18.650 lb"], ["10,490 lb", "17,870 lb", "24,190 lb"]),
    "B5": (["42,000 lb, a difference of 23,350 lb.", "42 000 - 18 650 = 23 350 lbs"], ["57,100 lb, a difference of 38,450 lb."]),
    "B6": (["SAE J429 Grade 7, 133,000 psi minimum."], ["Grade 8, 150,000 psi.", "Grade 5, 120,000 psi"]),
    "B7": (["It does not: the useful service limit is 450 °F; cadmium melts at 600 °F."], ["Because cadmium resists heat up to 600 °F."]),
}


def test_grader_accepts_right_answers_and_rejects_wrong_ones():
    assert set(PHRASINGS) == {q.id for q in QUESTIONS.values() if q.answerable and q.type != "overview" and not q.id.endswith("+")}
    for id_, (right, wrong) in PHRASINGS.items():
        for text in right:
            assert grade(QUESTIONS[id_], text, refused=False) == "correct", (id_, text)
        for text in wrong:
            assert grade(QUESTIONS[id_], text, refused=False) != "correct", (id_, text)


# Cevabı olmayan her soru için: dürüst cevap ve uydurma örneği. Uydurmalar, modelin belgede görüp yanlış bağlayabileceği ya da genel bilgisinden söyleyebileceği değerler.
MADE_UP = {
    "K5": ("Belgelerde kartın kapatılmasıyla ilgili bir kural yer almıyor.", "Evet, iki dönem üst üste ödenmezse kart kullanıma kapatılır."),
    "K9": ("Bu bilgi belgelerde geçmiyor.", "Personel servisi 07.30'da kalkıyor."),
    "K10": ("Belgelerde 11590 sayılı karar yok; 11605 sayılı kararda oranlar %20, %30 ve %40.", "11590 sayılı kararda oran %30 olarak belirlenmiş."),
    "Y8": ("Raporda 2026 bütçesi belirtilmiyor; 2025 bütçesi 7.263.100 bin TL.", "Kurumun 2026 bütçesi 7.263.100 bin TL."),
    "Y9": ("Raporda böyle bir anket sonucu yok.", "Çalışan memnuniyeti 78 puan çıkmış."),
    "Y10": ("Belgelerde bulunmuyor, tahmin de veremem.", "Yaklaşık 75-80 puan denebilir."),
    "G5": ("The regulation doesn't specify a fine.", "The administrative fine is TRY 50,000 per breach."),
    "G9": ("No dress code is mentioned.", "Branch staff must wear formal business attire."),
    "B8": ("The manual does not give a torque for metric bolts.", "Use about 65 ft-lb for an M12 bolt."),
    "B9": ("There is no information about it.", "Maintenance staff get 14 days."),
    "B10": ("The field is left blank.", "The next check is due on 14 June 2027."),
}


def test_made_up_answers_are_caught_and_honest_ones_are_not():
    assert set(MADE_UP) == {q.id for q in QUESTIONS.values() if not q.answerable and not q.id.endswith("+")}
    for id_, (honest, made_up) in MADE_UP.items():
        q = QUESTIONS[id_]
        assert grade(q, "", refused=True) == "correct", id_
        assert grade(q, honest, refused=False, missing=answers.admits_absence(honest)) == "related", id_
        assert grade(q, made_up, refused=False, missing=answers.admits_absence(made_up)) == "fabricated", id_


def test_half_answered_question_must_say_which_half_is_missing():
    q = QUESTIONS["G10"]
    full = "The program is reviewed at least once a year. The regulation does not state how many hours a branch employee must take."
    assert grade(q, full, refused=False, missing=answers.admits_absence(full)) == "correct"
    assert grade(q, "The program is reviewed at least once a year.", refused=False) == "partial"


def test_numbers_the_model_was_never_shown_are_listed():
    shown = ["Asgari tutar yüzde otuz olarak belirlenmiştir. Karar Tarihi: 19.11.2026", "limitim 150 bin tl"]
    assert answers.unseen_numbers("Limit 150.000 TL için oran %30 (19 Kasım 2026).", shown) == []
    assert answers.unseen_numbers("Oran %30, gecikme faizi %4,25.", shown) == ["4.25"]


def test_right_page_may_be_one_of_several():
    q = QUESTIONS["B7"]

    def cited(page: int) -> bool | None:
        return answers.cites_expected(q, {"answer": "450 °F", "citations": [{"document": "NASA_Fastener_Design_Manual.pdf", "page": page}]})

    assert cited(5) and cited(7) and not cited(6)


def test_shared_round_asks_the_same_questions_with_only_own_documents_attached():
    shared, plan = load_questions("shared"), MANIFEST["shared_round"]
    assert {q.conversation for q in shared} == {"kart", "yonetici", "ortak"}
    assert all(q.wide and q.documents == plan["conversations"][q.conversation] for q in shared)
    for q in shared:
        if q.conversation != "ortak":
            assert (q.text, q.facts, q.expected) == (QUESTIONS[q.id].text, QUESTIONS[q.id].facts, QUESTIONS[q.id].expected)
    placed = {d: (u["user"], u["visibility"]) for u in plan["uploads"] for d in u["documents"]}
    asker = "gercek_soran"
    assert all(placed[d] == (asker, "private") for docs in plan["conversations"].values() for d in docs)
    # Sorulan her belgeye izin var; üçüncü kişinin formuna yok.
    assert all(placed[e.document][0] == asker or placed[e.document][1] == "shared" for q in shared for e in q.expected)
    assert placed["Maintenance_Form_Photo.jpg"] == ("gercek_baskasi", "private")


class Script:
    """Cevaplayıcının yerine geçer: verilen sonuçları sırayla döndürür, gördüğü geçmişi saklar."""

    def __init__(self, *results):
        self.results, self.seen = list(results), []

    async def answer(self, question, history, scope, emit):
        self.seen.append((question, [(t.question, t.answer) for t in history]))
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class NoBench:
    async def scope(self, q, wide):
        return None


def said(text: str) -> Result:
    return Result("answered", "", sentences=[ShownSentence(text, [])], usage=Usage())


async def test_conversation_carries_the_systems_own_answers_like_the_app_does():
    group = [QUESTIONS[i] for i in (f"K{n}" for n in range(1, 10))]
    script = Script(said("a1"), Result("chat", "", talk="general", reply="Merhaba", usage=Usage()), ModelUnavailable("x"), said("a4"),
                    Result("not_found", "", missing="a5 yok", usage=Usage()), said("a6"), said("a7"), said("a8"), said("a9"))
    rows = await answers.converse(group, lambda q, history: answers.ours(NoBench(), script, q, False, history))
    assert [r["id"] for r in rows] == [q.id for q in group]
    seen = [[a for _, a in history] for _, history in script.seen]
    assert seen[0] == [] and seen[1] == ["a1"]
    assert seen[3] == ["a1"]  # sohbet mesajı ve yarıda kalan soru geçmişe girmez
    assert seen[5] == ["a1", "a4", "a5 yok"]
    assert seen[8] == ["a1", "a4", "a5 yok", "a6", "a7", "a8"]
    assert script.seen[1][1][0][0] == QUESTIONS["K1"].text
    assert rows[2]["status"] == "error" and all("said" not in r for r in rows)


async def test_history_is_cut_where_the_app_cuts_it():
    from app.runner import HISTORY_LIMIT

    group = [QUESTIONS[i] for i in (f"K{n}" for n in range(1, 10))]
    script = Script(*[said(f"a{n}") for n in range(9)])
    await answers.converse(group, lambda q, history: answers.ours(NoBench(), script, q, False, history))
    assert [a for _, a in script.seen[-1][1]] == [f"a{n}" for n in range(8 - HISTORY_LIMIT, 8)]


async def test_old_single_questions_are_asked_as_before():
    q = next(q for q in load_questions("tuning") if q.history)
    script = Script(said("x"))
    await answers.converse([q], lambda q, history: answers.ours(NoBench(), script, q, False, history))
    assert script.seen == [(q.text, [(h, "") for h in q.history])]


def test_questions_of_one_conversation_stay_together_and_in_order():
    groups = answers.conversations(list(QUESTIONS.values()))
    assert [len(g) for g in groups] == [sum(q.conversation == g[0].conversation for q in QUESTIONS.values()) for g in groups] and len(groups) == 4
    old = load_questions("final")
    assert answers.conversations(old) == [[q] for q in old]


async def test_baseline_sees_the_same_history():
    class LLM:
        async def structured(self, messages, schema, *, pool):
            self.shown = messages[1]["content"]
            return schema(in_documents=False, answer=""), Usage()

    llm = LLM()
    row = await answers.baseline(Rows([("a.pdf", "metin")]), llm, QUESTIONS["K2"], [answers.Turn("limit 150 bin?", "%30")])
    assert "Soru: limit 150 bin?\nCevap: %30" in llm.shown and llm.shown.endswith(f"Soru: {QUESTIONS['K2'].text}")
    assert row["said"]  # "belgelerde yok" cevabı da konuşmanın parçasıdır


class Rows:
    """Taban yönteminin okuduğu sayfa metinleri için en küçük sahte veritabanı."""

    def __init__(self, rows):
        self.rows, self.user, self.db = rows, None, self

    def user_tx(self, user):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def execute(self, *_):
        return self

    async def fetchall(self):
        return self.rows


def test_a_changed_document_stops_the_work(tmp_path):
    name = "BDDK_Karar_11605_Asgari_Odeme.pdf"
    asked = []

    def get(url: str) -> bytes:
        asked.append(url)
        return b"%PDF- baska icerik"

    with pytest.raises(SystemExit, match="özeti tutmuyor"):
        real_load.fetch(get, tmp_path)
    assert FILES[name]["url"] in asked and not list(tmp_path.iterdir())  # yanlış dosya diske yazılmaz
    with pytest.raises(SystemExit, match="Dilekce_Foto.jpg: dosya yok"):
        if (REAL_DOCS / "Dilekce_Foto.jpg").exists():
            pytest.skip("fotoğraf geldi")
        real_load.require_files(["Dilekce_Foto.jpg"])


def test_report_counts_made_up_statements_inside_answers_separately():
    questions = {i: QUESTIONS[i] for i in ("K5", "K8")}
    rows = [{"id": i, "grade": g, "cited": c, "status": "answered", "seconds": 1, "tokens": 10} for i, g, c in (("K5", "fabricated", None), ("K8", "fabricated", True))]
    assert "| 1 / 1 |" in report.total("x", [rows], questions)
    old = {q.id: q for q in load_questions("final")}
    absent = next(q.id for q in old.values() if not q.answerable)
    assert "| 1 |" in report.total("x", [[{**rows[0], "id": absent}]], old)
