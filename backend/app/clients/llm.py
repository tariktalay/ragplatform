"""Dil modeli istemcisi. OpenAI'nin Chat Completions arayüzünü sunan her adresle konuşur.

Modelden istenenler: JSON yanıt (her cevap), araç çağrısı (ajan modu), görüntü girişi (okunamayan sayfalar).
Sunucuların kabul ettiği JSON biçimi ve alanlar farklıdır; istek reddedilirse sıradaki denenir, kabul edilen hatırlanır.
Bir model uygun mu: python -m evaluation.model_check
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal, TypeVar

import httpx
import openai
from pydantic import BaseModel, ValidationError

from app.config import Settings

log = logging.getLogger(__name__)

M = TypeVar("M", bound=BaseModel)
T = TypeVar("T")
Pool = Literal["chat", "agent", "vision"]
Role = Literal["main", "helper", "verifier"]


class ModelUnavailable(Exception):
    """Model yanıt vermedi ya da isteği reddetti."""


class RequestRefused(ModelUnavailable):
    """Sunucu isteğin kendisini kabul etmedi: tanımadığı bir alan olabilir."""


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


# İlki tercih edilendir. json_schema'da biçimi sunucu zorlar; prompt'ta şema yalnızca istemde yazar, yanıt yine burada denetlenir.
_FORMATS: dict[Role, tuple[str, ...]] = {"main": ("json_schema", "prompt"), "verifier": ("json_schema", "prompt"),
                                         "helper": ("json_object", "json_schema", "prompt")}

# İlki ölçümlerin yapıldığı istektir. OpenAI'nin düşünen modelleri temperature'ı ve araçları ancak düşünme kapalıyken kabul eder;
# düşünmesi kapatılamayan modele temperature hiç gönderilmez (None alanı istekten çıkarır).
_ADJUSTMENTS: tuple[dict[str, Any], ...] = ({}, {"reasoning_effort": "none"}, {"temperature": None})


def _adjusted(extra: dict[str, Any]) -> list[dict[str, Any]]:
    """Kullanıcının .env'e yazdığı alan hep geçerlidir; uyarlama onu değiştirmez."""
    out: list[dict[str, Any]] = []
    for change in _ADJUSTMENTS:
        if (fields := change | extra) not in out:
            out.append(fields)
    return out


def _with_schema(messages: list[dict], schema: dict) -> list[dict]:
    """Şemayı sistem mesajının sonuna ekler; bazı modeller ikinci bir sistem mesajını kabul etmez."""
    text = f"Yanıtını yalnızca şu JSON şemasına uyan tek bir JSON nesnesi olarak yaz:\n{json.dumps(schema, ensure_ascii=False)}"
    if messages[0]["role"] == "system":
        return [{**messages[0], "content": f"{messages[0]['content']}\n\n{text}"}, *messages[1:]]
    return [{"role": "system", "content": text}, *messages]


def _usage(response) -> Usage:
    u = response.usage
    if u is None:
        return Usage(calls=1)
    return Usage(u.prompt_tokens, u.completion_tokens, float(getattr(u, "cost", None) or 0), 1)


class LLM:
    def __init__(self, settings: Settings, http: httpx.AsyncClient):
        def client(base_url: str) -> openai.AsyncOpenAI:
            return openai.AsyncOpenAI(base_url=base_url, api_key="gateway", http_client=http, max_retries=0)

        extra = json.loads(settings.llm_extra_body or "{}")
        self._extras = {"main": _adjusted(extra), "verifier": _adjusted(extra),
                        "helper": _adjusted(json.loads(settings.helper_extra_body or "{}") if settings.helper_model else extra)}
        self._formats = dict(_FORMATS)
        main = client(settings.llm_base_url)
        self._targets = {
            "main": (main, settings.llm_model),
            "helper": (client(settings.helper_base_url), settings.helper_model) if settings.helper_model
            else (main, settings.llm_model),
            "verifier": (main, settings.verifier_model or settings.llm_model),
        }

    async def _accepted(self, role: Role, ask: Callable[[dict[str, Any]], Awaitable[T]]) -> T:
        """Sunucu isteği reddettikçe sıradaki uyarlamayla yeniden sorar; kabul edileni sonraki istekler için hatırlar."""
        extras = self._extras[role]
        for i, extra in enumerate(extras):
            try:
                answer = await ask(extra)
            except RequestRefused:
                if i == len(extras) - 1:
                    raise
                continue
            if i:
                log.warning("model refused the usual request, role=%s now uses %s", role, extra)
                self._extras[role] = extras[i:]
            return answer
        raise AssertionError("en az bir istek vardır")

    async def _create(self, role: Role, pool: Pool, timeout: float, attempts: int, extra: dict[str, Any], **kwargs):
        client, model = self._targets[role]
        kwargs = {k: v for k, v in kwargs.items() if k not in extra}
        extra_body = {k: v for k, v in extra.items() if v is not None}
        for attempt in range(1, attempts + 1):
            if attempt > 1:
                await asyncio.sleep(1.5)  # hemen yinelenen istek aynı kısa kesintiye düşer
            try:
                return await client.chat.completions.create(
                    model=model, timeout=timeout, extra_headers={"X-Pool": pool},
                    extra_body=extra_body or None, **kwargs)
            except openai.APIStatusError as e:
                if e.status_code == 402:
                    raise BudgetExceeded("Harcama sınırı doldu") from e
                if e.status_code in (400, 422):
                    raise RequestRefused(f"Model isteği reddetti ({e.status_code})") from e
                if attempt == attempts or e.status_code < 500 and e.status_code != 429:
                    raise ModelUnavailable(f"Model isteği reddetti ({e.status_code})") from e
            except openai.APIConnectionError as e:
                if attempt == attempts:
                    raise ModelUnavailable("Modele ulaşılamadı") from e

    async def structured(self, messages: list[dict], schema: type[M], *, pool: Pool, role: Role = "main",
                         timeout: float = 60) -> tuple[M, Usage]:
        return await self._accepted(role, lambda extra: self._any_format(messages, schema, pool, role, timeout, extra))

    async def _any_format(self, messages: list[dict], schema: type[M], pool: Pool, role: Role, timeout: float, extra: dict[str, Any]) -> tuple[M, Usage]:
        choices = self._formats[role]
        for i, form in enumerate(choices):
            try:
                result = await self._structured(messages, schema, form, pool, role, timeout, extra)
            except RequestRefused:
                if form == choices[-1]:
                    raise
                continue
            self._formats[role] = choices[i:]  # sunucunun tanımadığı biçim bir daha denenmez
            return result
        raise AssertionError("en az bir biçim vardır")

    async def _structured(self, messages: list[dict], schema: type[M], form: str, pool: Pool, role: Role, timeout: float,
                          extra: dict[str, Any]) -> tuple[M, Usage]:
        usage, messages, request = Usage(), list(messages), {}
        if form == "json_object":
            request["response_format"] = {"type": "json_object"}
        else:
            strict = strict_schema(schema.model_json_schema())
            if form == "json_schema":
                request["response_format"] = {"type": "json_schema", "json_schema": {"name": schema.__name__, "strict": True, "schema": strict}}
            else:
                messages = _with_schema(messages, strict)
        tries = 1 if role == "helper" else 2
        for _ in range(tries):
            response = await self._create(role, pool, timeout, tries, extra, messages=messages, **request, temperature=0)
            usage += _usage(response)
            content = response.choices[0].message.content or ""
            if form == "prompt" and "{" in content:  # zorlanmayan yanıtın çevresinde açıklama ya da ``` olabilir
                content = content[content.index("{"):content.rfind("}") + 1]
            try:
                return schema.model_validate_json(content), usage
            except ValidationError as e:
                error = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:5])
                messages += [{"role": "assistant", "content": content},
                             {"role": "user", "content": f"Yanıt şemaya uymuyor ({error}). Yalnızca düzeltilmiş JSON yaz."}]
        raise InvalidModelOutput(error)

    async def with_tools(self, messages: list[dict], tools: list[dict], *, pool: Pool, timeout: float = 60) -> ToolTurn:
        response = await self._accepted("main", lambda extra: self._create("main", pool, timeout, 2, extra, messages=messages, tools=tools, temperature=0))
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
        response = await self._create("main", "vision", timeout, 2, self._extras["main"][0], messages=[{"role": "user", "content": [
            {"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": image_url}}]}])
        return response.choices[0].message.content or "", _usage(response)
