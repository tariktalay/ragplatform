"""Testlerdeki sahte dil modeli: sırayla verilen yanıtları döndürür, istekleri saklar."""

import asyncio

from app.clients.llm import ToolCall, ToolTurn, Usage


class FakeLLM:
    def __init__(self, *replies, delay: float = 0):
        self.replies, self.calls, self.delay = list(replies), [], delay
        self.paired, self._judged = [], None  # destek ve ilgi kararı aynı yanıttan beslenir

    def _next(self, messages):
        if not self.replies:
            raise AssertionError("beklenmeyen model çağrısı")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply(messages) if callable(reply) else reply  # kanıt kimlikleri koşu sırasında belli olur

    async def structured(self, messages, schema, *, pool, role="main", timeout=60):
        call = {"messages": messages, "schema": schema.__name__, "pool": pool, "role": role, "timeout": timeout}
        relevance = schema.__name__ == "_Relevance"
        (self.paired if relevance else self.calls).append(call)
        await asyncio.sleep(self.delay)
        reply = self._judged if relevance else self._next(messages)
        if schema.__name__ == "_Support":
            self._judged = reply
        return (schema.model_validate(reply) if isinstance(reply, dict) else reply), Usage(100, 20, 0.0001, 1)

    async def with_tools(self, messages, tools, *, pool, timeout=60):
        self.calls.append({"messages": list(messages), "tools": tools, "pool": pool})
        await asyncio.sleep(self.delay)
        reply = self._next(messages)
        if isinstance(reply, str):
            return ToolTurn({"role": "assistant", "content": reply}, [], Usage(100, 20, 0.0001, 1))
        calls = [ToolCall(f"c{len(self.calls)}_{i}", name, args) for i, (name, args) in enumerate(reply)]
        message = {"role": "assistant", "content": "", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": "{}"}} for c in calls]}
        return ToolTurn(message, calls, Usage(100, 20, 0.0001, 1))

    def text(self, i=-1) -> str:
        return "\n".join(m["content"] for m in self.calls[i]["messages"])
