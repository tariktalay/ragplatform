import json

import httpx
import pytest
from pydantic import BaseModel

from app.clients.llm import LLM, BudgetExceeded, InvalidModelOutput, ModelUnavailable
from app.config import Settings

MESSAGES = [{"role": "user", "content": "soru"}]
TOOL = [{"type": "function", "function": {"name": "search"}}]


class Item(BaseModel):
    name: str
    note: str | None = None


class Reply(BaseModel):
    items: list[Item]


GOOD = '{"items": [{"name": "a", "note": null}]}'


def reply(content=None, tool_calls=None, status=200):
    body = {"id": "x", "object": "chat.completion", "created": 1, "model": "m",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": content, "tool_calls": tool_calls}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "cost": 0.001}}
    return httpx.Response(status, json=body)


class Server:
    """Sırayla verilen yanıtları döndürür, gelen istekleri saklar."""

    def __init__(self, *responses):
        self.responses, self.requests = list(responses), []

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append((request, json.loads(request.content)))
        r = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(r, Exception):
            raise r
        return r


def llm(server, **settings) -> LLM:
    http = httpx.AsyncClient(transport=httpx.MockTransport(server))
    return LLM(Settings(llm_model="ana", **settings), http)


async def test_main_asks_for_strict_schema_and_reports_usage():
    server = Server(reply(GOOD))
    result, usage = await llm(server).structured(MESSAGES, Reply, pool="chat")
    request, body = server.requests[0]
    assert result == Reply(items=[Item(name="a")])
    assert (usage.tokens_in, usage.tokens_out, usage.usd, usage.calls) == (10, 5, 0.001, 1)
    assert request.headers["x-pool"] == "chat" and request.url.path == "/llm/v1/chat/completions"
    fmt = body["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    item = fmt["json_schema"]["schema"]["$defs"]["Item"]
    assert item["required"] == ["name", "note"] and item["additionalProperties"] is False


async def test_helper_asks_for_json_object_and_does_not_retry():
    server = Server(reply("bozuk"))
    with pytest.raises(InvalidModelOutput):
        await llm(server, helper_model="kucuk").structured(MESSAGES, Reply, pool="chat", role="helper")
    request, body = server.requests[0]
    assert len(server.requests) == 1
    assert body["response_format"] == {"type": "json_object"} and body["model"] == "kucuk"
    assert request.url.path == "/helper/v1/chat/completions"


@pytest.mark.parametrize("role", ["helper", "verifier"])
async def test_empty_helper_and_verifier_use_the_main_model(role):
    server = Server(reply(GOOD))
    await llm(server).structured(MESSAGES, Reply, pool="chat", role=role)
    request, body = server.requests[0]
    assert body["model"] == "ana" and request.url.path == "/llm/v1/chat/completions"


async def test_main_gets_one_chance_to_fix_its_output():
    server = Server(reply('{"items": "bozuk"}'), reply(GOOD))
    result, usage = await llm(server).structured(MESSAGES, Reply, pool="chat")
    assert result.items[0].name == "a" and usage.calls == 2
    assert '{"items": "bozuk"}' in json.dumps(server.requests[1][1]["messages"]).replace('\\"', '"')
    server = Server(reply("bozuk"))
    with pytest.raises(InvalidModelOutput):
        await llm(server).structured(MESSAGES, Reply, pool="chat")
    assert len(server.requests) == 2


async def test_network_error_is_tried_twice():
    server = Server(httpx.ConnectError("yok"), reply(GOOD))
    assert (await llm(server).structured(MESSAGES, Reply, pool="chat"))[0].items
    server = Server(httpx.ConnectError("yok"))
    with pytest.raises(ModelUnavailable):
        await llm(server).structured(MESSAGES, Reply, pool="chat")
    assert len(server.requests) == 2


@pytest.mark.parametrize("status, error", [(401, ModelUnavailable), (402, BudgetExceeded), (404, ModelUnavailable)])
async def test_client_errors_are_not_retried(status, error):
    server = Server(httpx.Response(status, json={"error": "x"}))
    with pytest.raises(error):
        await llm(server).structured(MESSAGES, Reply, pool="chat")
    assert len(server.requests) == 1


async def test_tool_turn_parses_calls_and_marks_broken_arguments():
    calls = [{"id": "1", "type": "function", "function": {"name": "search", "arguments": '{"queries": ["a"]}'}},
             {"id": "2", "type": "function", "function": {"name": "search", "arguments": "{bozuk"}}]
    server = Server(reply(None, calls))
    turn = await llm(server).with_tools(MESSAGES, [{"type": "function", "function": {"name": "search"}}], pool="agent")
    assert [(c.id, c.name, c.arguments) for c in turn.calls] == [("1", "search", {"queries": ["a"]}), ("2", "search", None)]
    assert turn.message["role"] == "assistant" and len(turn.message["tool_calls"]) == 2
    assert server.requests[0][0].headers["x-pool"] == "agent"


async def test_helper_only_gets_its_extra_settings():
    """Küçük modellerin çoğu varsayılan olarak "düşünür"; kısa işte bu kapatılabilmeli."""
    server = Server(reply(GOOD))
    client = llm(server, helper_model="kucuk", helper_extra_body='{"reasoning": {"enabled": false}}')
    await client.structured(MESSAGES, Reply, pool="chat", role="helper")
    await client.structured(MESSAGES, Reply, pool="chat")
    assert server.requests[0][1]["reasoning"] == {"enabled": False} and "reasoning" not in server.requests[1][1]
    server = Server(reply(GOOD))  # yardımcı model yoksa iş ana modele gider, ek ayar gitmez
    await llm(server, helper_extra_body='{"reasoning": {"enabled": false}}').structured(MESSAGES, Reply, pool="chat", role="helper")
    assert "reasoning" not in server.requests[0][1]


async def test_without_extra_settings_the_request_has_only_the_known_fields():
    """Ölçümler bu istekle yapıldı; buraya eklenen alan eski ve yeni sonuçları karşılaştırılamaz yapar."""
    server = Server(reply(GOOD))
    client = llm(server)
    await client.structured(MESSAGES, Reply, pool="chat")
    await client.with_tools(MESSAGES, TOOL, pool="agent")
    await client.read_image("oku", "data:image/png;base64,AA==")
    structured, tools, image = [body for _, body in server.requests]
    assert set(structured) == {"model", "messages", "response_format", "temperature"} and structured["temperature"] == 0
    assert set(tools) == {"model", "messages", "tools", "temperature"} and tools["temperature"] == 0
    assert set(image) == {"model", "messages"}


@pytest.mark.parametrize("role", ["main", "verifier", "helper"])
async def test_main_server_gets_its_extra_settings_in_every_role(role):
    """null yazılan alan istekten çıkar: OpenAI'nin düşünen modelleri temperature alanını hiç kabul etmiyor."""
    server = Server(reply(GOOD))
    client = llm(server, llm_extra_body='{"temperature": null, "reasoning_effort": "none"}')
    await client.structured(MESSAGES, Reply, pool="chat", role=role)
    await client.with_tools(MESSAGES, TOOL, pool="agent")
    await client.read_image("oku", "data:image/png;base64,AA==")
    for _, body in server.requests:
        assert "temperature" not in body and body["reasoning_effort"] == "none"


async def test_separate_helper_does_not_get_the_main_settings():
    server = Server(reply(GOOD))
    client = llm(server, helper_model="kucuk", llm_extra_body='{"reasoning_effort": "none"}', helper_extra_body='{"temperature": null}')
    await client.structured(MESSAGES, Reply, pool="chat", role="helper")
    body = server.requests[0][1]
    assert "reasoning_effort" not in body and "temperature" not in body


@pytest.mark.parametrize("name", ["llm_extra_body", "helper_extra_body"])
@pytest.mark.parametrize("value", ["{bozuk", "[1]", '"metin"'])
def test_broken_extra_settings_stop_the_service_with_the_name_of_the_setting(name, value):
    with pytest.raises(ValueError, match=name.upper()):
        Settings(**{name: value})


REFUSED = httpx.Response(400, json={"error": "response_format"})


def formats(server) -> list[str]:
    return [body.get("response_format", {}).get("type", "yok") for _, body in server.requests]


async def test_helper_moves_to_json_schema_when_json_object_is_refused():
    """GPT, Gemini ve Claude json_object kabul etmiyor; öğrenilen biçim sonraki isteklerde baştan kullanılır."""
    server = Server(REFUSED, reply(GOOD))
    client = llm(server)
    for _ in range(2):
        result, _ = await client.structured(MESSAGES, Reply, pool="chat", role="helper")
        assert result.items[0].name == "a"
    assert formats(server) == ["json_object", "json_schema", "json_schema"]


async def test_model_without_any_json_format_gets_the_schema_in_the_prompt():
    server = Server(REFUSED, reply(f"Elbette:\n```json\n{GOOD}\n```"))
    client = llm(server)
    messages = [{"role": "system", "content": "kurallar"}, *MESSAGES]
    for _ in range(2):
        result, _ = await client.structured(messages, Reply, pool="chat")
        assert result.items[0].name == "a"
    assert formats(server) == ["json_schema", "yok", "yok"]
    system, user = server.requests[1][1]["messages"]  # bazı modeller ikinci bir sistem mesajını kabul etmez
    assert system["content"].startswith("kurallar\n") and '"additionalProperties": false' in system["content"] and user == MESSAGES[0]
    assert messages[0]["content"] == "kurallar"


async def test_format_is_not_blamed_when_every_form_is_refused():
    """Ret başka bir nedenden gelmiş olabilir (ör. çok uzun istek); sonraki istek yine en sağlam biçimle başlar."""
    server = Server(REFUSED)
    client = llm(server)
    for _ in range(2):
        with pytest.raises(ModelUnavailable):
            await client.structured(MESSAGES, Reply, pool="chat")
    assert formats(server) == ["json_schema", "yok"] * 3 * 2  # üç uyarlamanın her biri iki biçimle denenir


async def test_broken_output_in_the_prompt_form_still_gets_one_correction():
    server = Server(REFUSED, reply("JSON yazamam"), reply(GOOD))
    result, usage = await llm(server).structured(MESSAGES, Reply, pool="chat")
    assert result.items[0].name == "a" and usage.calls == 2 and formats(server) == ["json_schema", "yok", "yok"]


async def test_second_attempt_waits_a_little(monkeypatch):
    """Kısa bağlantı kopmasında hemen yinelenen istek de aynı kopmaya düşer."""
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr("app.clients.llm.asyncio.sleep", sleep)
    server = Server(httpx.ConnectError("yok"), reply(GOOD))
    result, _ = await llm(server).structured(MESSAGES, Reply, pool="chat")
    assert result.items and len(waits) == 1 and 0.5 <= waits[0] <= 3


class Strict:
    """OpenAI'nin düşünen modelleri gibi: düşünme açıkken temperature ve araç kabul etmez. can_stop: düşünme kapatılabiliyor mu?"""

    def __init__(self, can_stop: bool):
        self.can_stop, self.requests = can_stop, []

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        stopped = body.get("reasoning_effort") == "none"
        refused = "temperature" in body and not stopped or stopped and not self.can_stop or self.can_stop and "tools" in body and not stopped
        return httpx.Response(400, json={"error": "x"}) if refused else reply(GOOD)


@pytest.mark.parametrize("can_stop", [True, False])
async def test_thinking_model_works_without_extra_settings(can_stop):
    server = Strict(can_stop)
    client = llm(server)
    assert (await client.structured(MESSAGES, Reply, pool="chat"))[0].items
    assert server.requests[-1]["response_format"]["type"] == "json_schema"  # biçim suçlanıp bırakılmaz
    before = len(server.requests)
    await client.with_tools(MESSAGES, TOOL, pool="agent")
    await client.structured(MESSAGES, Reply, pool="chat")
    assert len(server.requests) == before + 2  # kabul edilen istek hatırlanır, her soruda yeniden aranmaz


async def test_the_users_own_setting_is_never_replaced():
    server = Strict(can_stop=True)
    with pytest.raises(ModelUnavailable):
        await llm(server, llm_extra_body='{"temperature": 1, "reasoning_effort": "high"}').with_tools(MESSAGES, TOOL, pool="agent")
    assert [(b["temperature"], b["reasoning_effort"]) for b in server.requests] == [(1, "high")]


async def test_refused_image_is_sent_once():
    server = Server(httpx.Response(400, json={"error": "x"}))
    with pytest.raises(ModelUnavailable):
        await llm(server).read_image("oku", "data:image/png;base64,AA==")
    assert len(server.requests) == 1
