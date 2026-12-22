"""Doğrulama ne kazandırıyor, ne kaybettiriyor? Aynı cevabın doğrulamadan önceki ve sonraki notunu karşılaştırır (TESTING.md, bölüm 5).

"Sonra", denetimi ve onun istediği düzeltme turunu birlikte kapsar: ilk hâlinde boş olan bir cevap bu turda dolabilir.

    PYTHONPATH=backend uv run --project backend python -m evaluation.verification
"""

import json
from collections import Counter
from dataclasses import dataclass, field

from evaluation.questions import load_questions

FILES = {"Standart": "tuning-standard", "Standart, derin araştırma": "tuning-standard-arsiv"}


@dataclass
class Count:
    before: int = 0
    after: int = 0
    fabricated_before: int = 0
    fabricated_after: int = 0
    lost: list[str] = field(default_factory=list)  # doğruydu, doğrulamadan sonra değil
    gained: list[str] = field(default_factory=list)
    before_seconds: list[float] = field(default_factory=list)


def count(rows: list[dict]) -> Count:
    c = Count()
    for r in rows:
        # Yazma adımına gelmeyen soruda (zayıf arama) doğrulanacak bir şey yoktur; iki hâl aynıdır.
        before, after = (r["draft"] or r)["grade"], r["grade"]
        c.before += before == "correct"
        c.after += after == "correct"
        c.fabricated_before += before == "fabricated"
        c.fabricated_after += after == "fabricated"
        if before == "correct" != after:
            c.lost.append(r["id"])
        elif after == "correct" != before:
            c.gained.append(r["id"])
    return c


def main() -> None:
    from evaluation.answers import RESULTS

    answerable = {q.id: q.answerable for q in load_questions("tuning") + load_questions("final")}
    print("| Mod | Cevap | Doğru, önce | Doğru, sonra | Uydurma, önce | Uydurma, sonra | Düzelen | Bozulan | Doğrulamanın süredeki payı |\n|---|---|---|---|---|---|---|---|---|")
    details = []
    for name, file in FILES.items():
        rows = [json.loads(x) | {} for end in ("", "-2", "-3") if (p := RESULTS / f"{file}{end}.jsonl").exists() for x in p.read_text(encoding="utf-8").splitlines()]
        for r in rows:
            r["answerable"] = answerable[r["id"]]
        c = count(rows)
        share = sum(r.get("steps", {}).get("verify", 0) for r in rows) / sum(r["seconds"] for r in rows)
        print(f"| {name} | {len(rows)} | {c.before} | {c.after} | {c.fabricated_before} | {c.fabricated_after} | {len(c.gained)} | {len(c.lost)} | %{100 * share:.0f} |")
        details.append(f"{name}: düzelen {dict(Counter(c.gained))}, bozulan {dict(Counter(c.lost))}")
    print("\n" + "\n".join(details))


if __name__ == "__main__":
    main()
