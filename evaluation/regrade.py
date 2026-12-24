"""Kayıtlı cevapları bugünkü notlama kuralıyla yeniden notlar. Modele istek atmaz, cevap metnine dokunmaz.

Notlayıcıda ya da beklenen bilgide bir kusur düzeltilince bütün yöntemler aynı kuralla, aynı cevaplar üzerinden yeniden sayılır;
yeniden koşmak, düzeltmenin etkisini modelin koşular arası oynamasıyla karıştırırdı.

    PYTHONPATH=backend uv run --project backend python -m evaluation.regrade english            değişecekleri gösterir
    PYTHONPATH=backend uv run --project backend python -m evaluation.regrade english --write    kayıtlara yazar
"""

import json
import sys

from evaluation.answers import RESULTS, score
from evaluation.questions import load_questions


def main(split: str, write: bool) -> int:
    questions = {q.id: q for q in load_questions(split)}
    changed = 0
    for path in sorted(RESULTS.glob(f"{split}-*.jsonl")):
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for row in rows:
            before = row["grade"]
            score(questions[row["id"]], row, agent="-agent" in path.stem)
            if row["grade"] != before:
                changed += 1
                print(f"{path.stem} {row['id']}: {before} -> {row['grade']}  {row['answer'][:160]!r}")
        if write:
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{split}: {changed} not {'değişti' if write else 'değişecek'}")
    return changed


if __name__ == "__main__":
    main(sys.argv[1], "--write" in sys.argv[2:])
