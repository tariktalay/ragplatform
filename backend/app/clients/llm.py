"""Dil modeli istemcisi. OpenAI uyumlu her sunucuyla (Wiro, vLLM) aynı çalışır."""

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any, Literal, TypeVar

import httpx
import openai
from pydantic import BaseModel, ValidationError

from app.config import Settings

T = TypeVar("T", bound=BaseModel)
Pool = Literal["chat", "agent", "vision"]
Role = Literal["main", "helper", "verifier"]


class ModelUnavailable(Exception):
    """Model yanıt vermedi ya da isteği reddetti."""


class BudgetExceeded(ModelUnavailable):
    """Harcama sınırı doldu."""


class InvalidModelOutput(Exception):
    """Model istenen biçimde yanıt üretemedi."""


@dataclass
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    usd: float = 0.0
    calls: int = 0

    @property
    def tokens(self) -> int:
        return self.tokens_in + self.tokens_out

    def __iadd__(self, other: "Usage") -> "Usage":
        self.tokens_in += other.tokens_in
        self.tokens_out += other.tokens_out
        self.usd += other.usd
        self.calls += other.calls
        return self


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] | None  # None: model geçersiz JSON yazdı


@dataclass
class ToolTurn:
    message: dict[str, Any]
    calls: list[ToolCall]
    usage: Usage = field(default_factory=Usage)


def strict_schema(node: Any) -> Any:
    """Pydantic şemasını katı biçime çevirir: her alan zorunlu, fazladan alan yasak."""
    if isinstance(node, list):
        return [strict_schema(n) for n in node]
    if not isinstance(node, dict):
        return node
    out = {k: ({n: strict_schema(p) for n, p in v.items()} if k in ("properties", "$defs") else strict_schema(v))
           for k, v in node.items() if k not in ("default", "title") or not isinstance(v, (str, int, float, bool, type(None), list))}
    if "properties" in out:
        out["required"] = list(out["properties"])
        out["additionalProperties"] = False
    return out


def _usage(response) -> Usage:
    u = response.usage
    if u is None:
        return Usage(calls=1)
    return Usage(u.prompt_tokens, u.completion_tokens, float(getattr(u, "cost", None) or 0), 1)


class LLM:
    def __init__(self, settings: Settings, http: httpx.AsyncClient):
        def client(base_url: str) -> openai.AsyncOpenAI:
            return openai.AsyncOpenAI(base_url=base_url, api_key="gateway", http_client=http, max_retries=0)

        self._helper_extra = json.loads(settings.helper_extra_body or "{}") if settings.helper_model else {}
        main = client(settings.llm_base_url)
        self._targets = {
            "main": (main, settings.llm_model),
            "helper": (client(settings.helper_base_url), settings.helper_model) if settings.helper_model
            else (main, settings.llm_model),
            "verifier": (main, settings.verifier_model or settings.llm_model),
        }

    async def _create(self, role: Role, pool: Pool, timeout: float, attempts: int, **kwargs):
        client, model = self._targets[role]
        for attempt in range(1, attempts + 1):
            if attempt > 1:
                await asyncio.sleep(1.5)  # hemen yinelenen istek aynı kısa kesintiye düşer
            try:
                return await client.chat.completions.create(
                    model=model, timeout=timeout, extra_headers={"X-Pool": pool},
                    extra_body=self._helper_extra if role == "helper" else None, **kwargs)
            except openai.APIStatusError as e:
                if e.status_code == 402:
                    raise BudgetExceeded("Harcama sınırı doldu") from e
                if attempt == attempts or e.status_code < 500 and e.status_code != 429:
                    raise ModelUnavailable(f"Model isteği reddetti ({e.status_code})") from e
            except openai.APIConnectionError as e:
                if attempt == attempts:
                    raise ModelUnavailable("Modele ulaşılamadı") from e

    async def structured(self, messages: list[dict], schema: type[T], *, pool: Pool, role: Role = "main",
                         timeout: float = 60) -> tuple[T, Usage]:
        usage = Usage()
        if role == "helper":
            response_format: dict = {"type": "json_object"}
        else:
            response_format = {"type": "json_schema", "json_schema": {
                "name": schema.__name__, "strict": True, "schema": strict_schema(schema.model_json_schema())}}
        messages = list(messages)
        for _ in range(1 if role == "helper" else 2):
            response = await self._create(role, pool, timeout, 1 if role == "helper" else 2,
                                          messages=messages, response_format=response_format, temperature=0)
            usage += _usage(response)
            content = response.choices[0].message.content or ""
            try:
                return schema.model_validate_json(content), usage
            except ValidationError as e:
                error = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:5])
                messages += [{"role": "assistant", "content": content},
                             {"role": "user", "content": f"Yanıt şemaya uymuyor ({error}). Yalnızca düzeltilmiş JSON yaz."}]
        raise InvalidModelOutput(error)

    async def with_tools(self, messages: list[dict], tools: list[dict], *, pool: Pool, timeout: float = 60) -> ToolTurn:
        response = await self._create("main", pool, timeout, 2, messages=messages, tools=tools, temperature=0)
        message = response.choices[0].message
        calls = []
        for call in message.tool_calls or []:
            try:
                arguments = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                arguments = None
            calls.append(ToolCall(call.id, call.function.name, arguments if isinstance(arguments, dict) else None))
        raw = {"role": "assistant", "content": message.content or ""}
        if message.tool_calls:
            raw["tool_calls"] = [{"id": c.id, "type": "function",
                                  "function": {"name": c.function.name, "arguments": c.function.arguments}}
                                 for c in message.tool_calls]
        return ToolTurn(raw, calls, _usage(response))

    async def read_image(self, prompt: str, image_url: str, *, timeout: float = 90) -> tuple[str, Usage]:
        response = await self._create("main", "vision", timeout, 2, messages=[{"role": "user", "content": [
            {"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": image_url}}]}])
        return response.choices[0].message.content or "", _usage(response)
