import json

import pytest

from evaluation.answers import RESULTS, require_writable, score
from evaluation.questions import load_questions


@pytest.mark.parametrize("split", ["tuning", "final", "english", *(s for s in ("real", "shared") if list(RESULTS.glob(f"{s}-*.jsonl")))])
def test_every_stored_grade_comes_from_todays_grader(split):
    """Notlayıcı değişip eski kayıtlar yenilenmezse kümeler ve yöntemler ayrı kurallarla karşılaştırılmış olur."""
    questions = {q.id: q for q in load_questions(split)}
    paths = sorted(RESULTS.glob(f"{split}-*.jsonl"))
    assert paths
    for path in paths:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        assert {r["id"] for r in rows} == set(questions), path.name
        for row in rows:
            stored = row["grade"], row.get("cells"), row["cited"]
            score(questions[row["id"]], row, agent="-agent" in path.stem)
            assert (row["grade"], row.get("cells"), row["cited"]) == stored, (path.name, row["id"])


def test_hand_corrections_point_at_real_answers_and_change_something():
    for x in json.loads((RESULTS / "elle.json").read_text(encoding="utf-8")):
        rows = {r["id"]: r for r in map(json.loads, (RESULTS / f"{x['run']}.jsonl").read_text(encoding="utf-8").splitlines())}
        assert x["why"] and ("answer_lang" in x or x["grade"] != rows[x["id"]]["grade"]), x


def test_a_paid_run_does_not_start_when_the_results_cannot_be_saved(tmp_path, monkeypatch):
    require_writable(tmp_path / "yeni")
    assert (tmp_path / "yeni").is_dir()
    monkeypatch.setattr("os.access", lambda *_: False)
    with pytest.raises(SystemExit, match="--user"):
        require_writable(tmp_path)
