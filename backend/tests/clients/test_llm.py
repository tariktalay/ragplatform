import json

import httpx
import pytest
from pydantic import BaseModel

from app.clients.llm import LLM, BudgetExceeded, InvalidModelOutput, ModelUnavailable
from app.config import Settings

MESSAGES = [{"role": "user", "content": "soru"}]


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


@pytest.mark.parametrize("status, error", [(400, ModelUnavailable), (402, BudgetExceeded)])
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


async def test_second_attempt_waits_a_little(monkeypatch):
    """Kısa bağlantı kopmasında hemen yinelenen istek de aynı kopmaya düşer."""
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr("app.clients.llm.asyncio.sleep", sleep)
    server = Server(httpx.ConnectError("yok"), reply(GOOD))
    result, _ = await llm(server).structured(MESSAGES, Reply, pool="chat")
    assert result.items and len(waits) == 1 and 0.5 <= waits[0] <= 3
