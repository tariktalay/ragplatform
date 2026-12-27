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
from app.retrieval.query_prep import QueryPreparer
from tests.fakes import FakeLLM
from tests.retrieval.conftest import *  # noqa: F403  aynı sahte arama ortamı

SEEN = {"seen_in_image": "üstteki başlık", "found": True, "answer": "Resimde RAKET REHBERİ yazıyor."}
UNSEEN = {"seen_in_image": "", "found": False, "answer": ""}
QUESTION = "Bu resimde ne yazıyor?"


class Fixed:
    """Aramadan sonra varılan sonuç; hangi moddan geldiği önemli değildir."""

    def __init__(self, result):
        self.result = result

    async def answer(self, question, history, scope, emit):
        return self.result


@pytest.fixture
def picture(add, tmp_path):
    async def go(user, name="kapak.png", mime="image/png"):
        doc = await add(user, name, [("Kapak", "tenisraketi.com", 1)], mime=mime)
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
