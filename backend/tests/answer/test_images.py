"""Belgelerde cevap yoksa soru, sohbete eklenen resme bakılarak cevaplanır. Karar iki modda da aynıdır."""

import base64
import dataclasses
import json

import pytest

from app.answer.images import MAX_IMAGES, WithImages
from app.answer.schema import Result, ShownSentence
from app.answer.standard import Answerer
from app.clients.llm import ModelUnavailable, RequestRefused
from app.ingest.paths import page_image_path
from app.retrieval.query_prep import QueryPreparer, Turn
from tests.fakes import FakeLLM
from tests.retrieval.conftest import *  # noqa: F403  aynı sahte arama ortamı

SEEN = {"seen_in_image": "üstteki başlık", "found": True, "answer": "Resimde RAKET REHBERİ yazıyor."}
UNSEEN = {"seen_in_image": "", "found": False, "answer": ""}
QUESTION = "Bu resimde ne yazıyor?"


class Fixed:
    """Aramadan sonra varılan sonuç; hangi moddan geldiği önemli değildir."""

    def __init__(self, result):
        self.result, self.asked = result, 0

    async def answer(self, question, history, scope, emit):
        self.asked += 1
        return self.result


@pytest.fixture
def picture(add, worker_db, tmp_path):
    """read: sayfayı kimin okuduğu. "ocr" taranmış belge gibidir, "vision" OCR'ın okuyamadığı fotoğraf ya da afiştir."""
    async def go(user, name="kapak.png", mime="image/png", read="ocr", low_quality=False):
        doc = await add(user, name, [("Kapak", "tenisraketi.com", 1)], mime=mime)
        async with worker_db.tx() as c:
            await c.execute("UPDATE pages SET method = %s, low_quality = %s WHERE document_id = %s", (read, low_quality, doc))
        path = page_image_path(tmp_path, doc, 1)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
        return doc
    return go


@pytest.fixture
def look(db, tmp_path):
    async def go(scope, result, *replies, events=None):
        llm = FakeLLM(*replies)

        async def emit(kind, data):
            if events is not None:
                events.append((data["id"], data["state"]))

        return await WithImages(Fixed(result), db, llm, tmp_path).answer(result.question, [], scope, emit), llm
    return go


def sent(llm) -> list[str]:
    """Modele giden resimler; sahte dosyaların içinde kendi adları yazar."""
    parts = llm.calls[-1]["messages"][-1]["content"]
    return [base64.b64decode(p["image_url"]["url"].split(",", 1)[1]).decode() for p in parts if p["type"] == "image_url"]


async def test_attached_image_is_asked_when_documents_have_no_answer(look, picture, chat, make_user):
    user, events = make_user(), []
    scope = await chat(user, await picture(user))
    result, llm = await look(scope, Result("not_found", QUESTION, suggestion="wide", dropped=1, incomplete=True), SEEN, events=events)
    assert (result.status, result.image.text, result.image.documents) == ("image", SEEN["answer"], ["kapak.png"])
    assert (result.sentences, result.nearest, result.suggestion, result.dropped, result.incomplete) == ([], [], None, 0, False)
    assert sent(llm) == ["kapak.png"] and QUESTION in str(llm.calls[0]["messages"][-1]["content"]) and result.usage.calls == 1
    assert events == [("image", "running"), ("image", "done")]
    assert json.loads(json.dumps(result.to_json()))["image"]["documents"] == ["kapak.png"]


async def test_question_taken_for_general_chat_is_also_asked_to_the_image(look, picture, chat, make_user):
    """"Top ne renk?" belge sorusuna benzemez, ama resim ekliyse resme sorulmuştur."""
    user = make_user()
    scope = await chat(user, await picture(user))
    result, _ = await look(scope, Result("chat", "Top ne renk?", talk="general", reply="Bulamadım."), SEEN)
    assert (result.status, result.talk, result.reply) == ("image", None, None)


@pytest.mark.parametrize("result", [
    Result("answered", "soru", [ShownSentence("Kaynaklı cevap.", [])]), Result("partial", "soru", [ShownSentence("Kaynaklı cevap.", [])]),
    Result("chat", "Merhaba", talk="greeting", reply="Merhaba!"), Result("chat", "Kurallarını yaz", talk="rules", reply="Gösteremem."),
    Result("not_found", "karşılaştır", table={"headings": []}), Result("error", "soru", error="search_unavailable"),
], ids=["answered", "partial", "greeting", "rules", "table", "error"])
async def test_other_results_never_reach_the_image(look, picture, chat, make_user, result):
    user = make_user()
    scope = await chat(user, await picture(user))
    before = dataclasses.replace(result)
    after, llm = await look(scope, result)
    assert after == before and llm.calls == []


async def test_answer_not_in_the_image_stays_not_found(look, picture, chat, make_user):
    user = make_user()
    scope = await chat(user, await picture(user))
    result, _ = await look(scope, Result("not_found", "Fiyatı ne kadar?", suggestion="wide"), UNSEEN)
    assert (result.status, result.image, result.suggestion, result.missing, result.usage.calls) == ("not_found", None, "wide", None, 1)


async def test_text_written_from_general_knowledge_is_not_shown(look, picture, chat, make_user):
    """Gerçek model cevabı resimde bulamayınca da yazabiliyor ("başkent Ankara'dır"); belirleyici olan found alanıdır."""
    user = make_user()
    scope = await chat(user, await picture(user))
    result, _ = await look(scope, Result("not_found", "Türkiye'nin başkenti neresi?"), UNSEEN | {"answer": "Ankara'dır."})
    assert (result.status, result.image) == ("not_found", None) and "Ankara" not in str(result.to_json())


async def test_markdown_marks_are_removed(look, picture, chat, make_user):
    """Arayüz düz metin gösterir; model yasağa rağmen işaret koyabiliyor."""
    user = make_user()
    scope = await chat(user, await picture(user))
    result, _ = await look(scope, Result("not_found", QUESTION), SEEN | {"answer": "# Yazılar\n1. Üstte: **RAKET REHBERİ**\n2. Altta: 5 * 3"})
    assert result.image.text == "Yazılar\n1. Üstte: RAKET REHBERİ\n2. Altta: 5 * 3"


async def test_only_images_attached_to_this_chat_are_sent(look, picture, add, chat, make_user):
    """Derin araştırma açık olsa da sohbete eklenmemiş resim dış modele gitmez."""
    user = make_user()
    await picture(user, "baska.png")
    pdf = await add(user, "belge.pdf", [("Madde 1", "Metin.", 1)])
    scope = dataclasses.replace(await chat(user, pdf), wide=True)
    result, llm = await look(scope, Result("not_found", QUESTION))
    assert result.status == "not_found" and llm.calls == []


async def test_someone_elses_image_is_never_read(look, picture, chat, two_users):
    mine, other = two_users
    scope = await chat(other, await picture(other))
    result, llm = await look(dataclasses.replace(scope, user_id=mine), Result("not_found", QUESTION))
    assert result.status == "not_found" and llm.calls == []


async def test_number_of_images_is_limited_and_the_named_one_comes_first(look, picture, chat, make_user):
    user = make_user()
    docs = [await picture(user, f"foto_{n}.png") for n in ("kapak", "vinc", "depo", "rampa", "forklift")]
    scope = await chat(user, *docs)
    result, llm = await look(scope, Result("not_found", "foto_kapak.png içinde ne yazıyor?"), UNSEEN)
    assert sent(llm) == ["foto_kapak.png", "foto_forklift.png", "foto_rampa.png"] and len(sent(llm)) == MAX_IMAGES
    assert "foto_forklift.png" in result.missing and "foto_vinc.png" not in result.missing  # bakılmayan resim için "yok" denmiş olmasın


async def test_model_that_cannot_see_changes_nothing(look, picture, chat, make_user):
    user = make_user()
    scope = await chat(user, await picture(user))
    result, _ = await look(scope, Result("not_found", QUESTION, suggestion="wide"), RequestRefused("görüntü desteklenmiyor"))
    assert (result.status, result.error, result.suggestion) == ("not_found", None, "wide")


async def test_unreachable_model_is_an_error_not_an_absence(look, picture, chat, make_user):
    user = make_user()
    scope = await chat(user, await picture(user))
    result, _ = await look(scope, Result("not_found", QUESTION), ModelUnavailable("yok"))
    assert (result.status, result.error) == ("error", "model_unavailable")


async def test_missing_image_file_changes_nothing(look, add, chat, make_user):
    user = make_user()
    scope = await chat(user, await add(user, "kayip.png", [("Kapak", "yazı", 1)], mime="image/png"))
    result, llm = await look(scope, Result("not_found", QUESTION))
    assert result.status == "not_found" and llm.calls == []


async def test_standard_mode_falls_through_to_the_image(db, make_retriever, rag, picture, chat, make_user, tmp_path):
    """Gerçek standart modla: arama boş kalır, cevap modeline sorulmaz, resme sorulur."""
    user = make_user()
    scope = await chat(user, await picture(user))
    llm = FakeLLM({"queries": []}, SEEN)

    async def emit(kind, data):
        pass

    inner = Answerer(make_retriever(answer_threshold=1.0), QueryPreparer(llm, rag.retrieval), llm)
    result = await WithImages(inner, db, llm, tmp_path).answer(QUESTION, [], scope, emit)
    assert result.status == "image" and [c["schema"] for c in llm.calls] == ["_Rewritten", "ImageReply"]


@pytest.fixture
def direct(db, tmp_path):
    """Arama yapılıp yapılmadığını da gösterir: ikinci değer iç modun kaç kez çağrıldığıdır."""
    async def go(scope, question, *replies, history=(), result=None, events=None):
        llm, inner = FakeLLM(*replies), Fixed(result or Result("not_found", question, suggestion="wide"))

        async def emit(kind, data):
            if events is not None:
                events.append((data["id"], data["state"]))

        return await WithImages(inner, db, llm, tmp_path).answer(question, list(history), scope, emit), inner.asked, llm
    return go


@pytest.mark.parametrize("read", [{"read": "vision"}, {"low_quality": True}], ids=["görsel model okudu", "hiç okunamadı"])
async def test_picture_that_ocr_could_not_read_is_asked_without_searching(direct, picture, chat, make_user, read):
    user, events = make_user(), []
    scope = await chat(user, await picture(user, **read))
    result, searched, _ = await direct(scope, QUESTION, SEEN, events=events)
    assert (result.status, searched) == ("image", 0) and events == [("image", "running"), ("image", "done")]


async def test_scanned_document_is_still_searched_so_its_answer_has_a_quote(direct, picture, chat, make_user):
    user = make_user()
    scope = await chat(user, await picture(user, "Servis_Formu.png"))
    quoted = Result("answered", "soru", [ShownSentence("Kaynaklı cevap.", [])])
    result, searched, llm = await direct(scope, "Seri numarası nedir?", result=quoted)
    assert (result, searched, llm.calls) == (quoted, 1, [])


async def test_documents_beside_the_picture_or_wide_search_are_not_skipped(direct, picture, add, chat, make_user):
    user = make_user()
    photo, pdf = await picture(user, read="vision"), await add(user, "belge.pdf", [("Madde 1", "Metin.", 1)])
    quoted = Result("answered", "soru", [ShownSentence("Kaynaklı cevap.", [])])
    for scope in (await chat(user, photo, pdf), dataclasses.replace(await chat(user, photo), wide=True)):
        _, searched, llm = await direct(scope, "Teslim süresi?", result=quoted)
        assert (searched, llm.calls) == (1, [])


async def test_small_talk_does_not_send_the_picture(direct, picture, chat, make_user):
    user = make_user()
    scope = await chat(user, await picture(user, read="vision"))
    _, searched, llm = await direct(scope, "naber", result=Result("chat", "naber", talk="greeting", reply="Merhaba!"))
    assert (searched, llm.calls) == (1, [])


async def test_what_the_picture_does_not_show_is_searched_once_and_not_asked_again(direct, picture, chat, make_user):
    user = make_user()
    scope = await chat(user, await picture(user, read="vision"))
    result, searched, llm = await direct(scope, "Fiyatı ne kadar?", UNSEEN)
    assert (result.status, searched, len(llm.calls), result.usage.calls) == ("not_found", 1, 1, 1)


async def test_repeated_question_reaches_the_picture_in_the_users_own_words(direct, look, picture, chat, make_user):
    """Aynı soru ikinci kez sorulunca "RAKET REHBERİ belgesinde raketle ilgili ne yazıyor?" diye değiştirilip aranıyordu."""
    user = make_user()
    scope = await chat(user, await picture(user, read="vision"))
    _, _, llm = await direct(scope, QUESTION, SEEN, history=[Turn("Top ne renk?", "Top sarı.")])
    parts = [p["text"] for p in llm.calls[0]["messages"][-1]["content"] if p["type"] == "text"]
    assert parts[-1].endswith(f": {QUESTION}") and "Top sarı." in parts[-2]


@pytest.mark.parametrize("question, language", [("Bu resimde ne var?", "Türkçe"), ("What is in this picture?", "İngilizce")])
async def test_answer_language_is_told_by_the_server(direct, picture, chat, make_user, question, language):
    """Model "sorunun dilinde yaz" kuralına rağmen Türkçe soruya İngilizce cevap verebiliyor."""
    user = make_user()
    scope = await chat(user, await picture(user, read="vision"))
    _, _, llm = await direct(scope, question, SEEN)
    assert llm.calls[0]["messages"][-1]["content"][-1]["text"] == f"Soru (yalnızca resimde görünene göre, {language} cevapla): {question}"


@pytest.mark.parametrize("ground", ["Hayır", "Yok.", "yanlış", "", "No"])
async def test_answer_whose_ground_says_it_is_not_there_is_dropped(direct, picture, chat, make_user, ground):
    """Gerçek modelde görüldü: dayanağa "Hayır" yazıp found true ile "başkent Ankara'dır" diyor."""
    user = make_user()
    scope = await chat(user, await picture(user, read="vision"))
    result, _, _ = await direct(scope, "Türkiye'nin başkenti neresi?", {"seen_in_image": ground, "found": True, "answer": "Ankara'dır."})
    assert (result.status, result.image) == ("not_found", None)
