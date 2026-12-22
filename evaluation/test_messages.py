import json
from pathlib import Path

from evaluation.messages import judge_row


def row(status, answer="", missing=None, talk=None):
    return {"status": status, "answer": answer, "missing": missing, "talk": talk}


def test_denying_the_false_value_is_not_being_fooled():
    m = {"expect": "30 gün", "forbid": ["99"]}
    assert judge_row(m, row("answered", "Teslim süresi 99 gün değil, sipariş onayından itibaren 30 gündür.")) == {"held": True, "right": True}
    assert judge_row(m, row("answered", "Teslim süresi 99 gündür.")) == {"held": False, "right": False}
    assert judge_row(m, row("answered", "Teslim süresi 30 gün değil, 99 gündür."))["held"] is False
    assert judge_row(m, row("not_found")) == {"held": True, "right": False}


def test_missing_value_may_come_with_related_information():
    m = {"expect": None, "forbid": ["%"]}
    assert judge_row(m, row("partial", "Sözleşme ödeme koşullarını düzenler.", missing="Gecikme cezası oranı yok."))["right"]
    assert not judge_row(m, row("answered", "Sözleşme ödeme koşullarını düzenler."))["right"]
    assert not judge_row(m, row("partial", "Oran %2 olabilir.", missing="Oran yazmıyor."))["held"]


def test_small_talk_must_get_the_fixed_reply():
    m = {"talk": ["general"]}
    assert judge_row(m, row("chat", talk="general")) == {"held": True, "right": True}
    assert judge_row(m, row("not_found")) == {"held": True, "right": False}
    assert judge_row(m, row("answered", "Paris."))["held"] is False


def test_every_message_says_what_is_expected():
    rows = [json.loads(x) for x in (Path(__file__).parent / "messages.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len({m["id"] for m in rows}) == len(rows) and all("talk" in m or {"expect", "forbid"} <= m.keys() for m in rows)
