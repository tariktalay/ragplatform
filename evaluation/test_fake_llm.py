"""Sahte model ürünün kendi kanıt biçimini okuyabilmeli; okuyamazsa yük denemesi yazma ve doğrulamayı hiç çalıştırmaz."""

from datetime import UTC, datetime
from uuid import uuid4

from app.answer.evidence import render
from app.retrieval.core import Evidence
from evaluation.fake_llm import _answer


def test_evidence_under_a_nested_heading_is_quoted():
    text = "6.2 Ürünler, sipariş onayından itibaren 30 takvim günü içinde teslim edilir."
    e = Evidence(uuid4(), "Karayel.pdf", "shared", "Deneme", datetime(2026, 1, 1, tzinfo=UTC), 2, "Tedarik Sözleşmesi > Madde 6: Teslim", text, [], 20, id="K1")
    reply = _answer(render(e) + "\n\nSoru: Ürünler kaç günde teslim edilir?")
    assert reply["coverage"] == "full"
    assert reply["sentences"][0]["citations"] == [{"evidence_id": "K1", "quote": text}]
