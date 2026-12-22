"""Kapalı ağ ve yük denemeleri için sahte dil modeli. OpenAI uyumlu yanıt verir, kural ile çalışır, cevap kalitesini ölçmez.

Gösterilen kanıtlarda soruya en çok benzeyen cümleyi olduğu gibi alıntılar. FAKE_SECONDS: her yanıttan önce beklenen süre.
"""

import asyncio
import json
import os
import re

from fastapi import FastAPI, Request

SECONDS = float(os.environ.get("FAKE_SECONDS", "2"))
app = FastAPI()


def _words(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"\w{4,}", text.lower())}


def _question(shown: str) -> str:
    return (re.findall(r"[^\n:>]+\?", shown) or [shown[-300:]])[-1].strip()


def _answer(shown: str) -> dict:
    question, best = _words(_question(shown)), (0, "", "")
    for id_, body in re.findall(r'<kanit id="(K\d+)"[^\n]*>\n(.*?)\n</kanit>', shown, re.S):
        for sentence in re.split(r"(?<=[.!?])\s+|\n", body):
            score = len(question & _words(sentence))
            if score > best[0] and len(sentence) > 20:
                best = (score, id_, sentence.strip())
    if not best[0]:
        return {"coverage": "none", "sentences": [], "calculations": [], "missing": "Sahte model bir cümle bulamadı."}
    return {"coverage": "full", "calculations": [], "missing": None,
            "sentences": [{"text": best[2], "citations": [{"evidence_id": best[1], "quote": best[2]}]}]}


def _structured(name: str, shown: str, last: str) -> dict:
    if name in ("_Support", "_Relevance"):
        return {"results": [{"n": r["n"], "supported": True, "relevant": True} for r in json.loads(last)["satirlar"]]}
    if name == "_Prepared":
        return {"needs_history": False, "question": _question(last), "queries": [], "kind": "single"}
    return _answer(shown) if name == "Answer" else {"queries": []}


@app.get("/health")
async def health() -> dict:
    return {"ok": True}


@app.post("/v1/chat/completions")
async def chat(request: Request) -> dict:
    body = await request.json()
    await asyncio.sleep(SECONDS)
    messages = body["messages"]
    texts = [m["content"] if isinstance(m.get("content"), str) else "" for m in messages]
    message: dict = {"role": "assistant", "content": ""}
    if body.get("tools"):
        searched = any(m["role"] == "tool" for m in messages)
        name = "submit_answer" if searched else "search"
        user = next(t for m, t in zip(messages, texts) if m["role"] == "user")
        args = _answer("\n".join(texts[1:])) if searched else {"queries": [_question(user)], "documents": None, "per_document": False}
        message["tool_calls"] = [{"id": f"c{len(messages)}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]
    elif isinstance(messages[-1].get("content"), list):
        message["content"] = "Sahte model: görüntü okunmadı."
    else:
        name = body.get("response_format", {}).get("json_schema", {}).get("name", "_Prepared")
        message["content"] = json.dumps(_structured(name, "\n".join(texts[1:]), texts[-1]), ensure_ascii=False)
    return {"id": "sahte", "object": "chat.completion", "created": 0, "model": body["model"],
            "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
            "usage": {"prompt_tokens": sum(map(len, texts)) // 4, "completion_tokens": len(json.dumps(message)) // 4, "total_tokens": 0, "cost": 0}}
