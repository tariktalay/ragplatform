"""İngilizce belge taranmış olsaydı ne kadarı doğru okunurdu? Dil modeli çağırmaz.

    PYTHONPATH=backend uv run --project backend python -m evaluation.ocr_english

Test setindeki İngilizce kılavuz dijitaldir; sayfaları görüntüye çevrilip OCR'a verilir: bir kez temiz (200 dpi),
bir kez 1,5 derece eğik, 110 dpi ve hafif bulanık.
"""

import json
import re
import tempfile
from collections import Counter
from pathlib import Path

import pypdfium2 as pdfium
from PIL import ImageFilter

from app.ingest.parser import LocalParser
from app.ingest.vision import is_unreliable
from app.rag_config import load_rag_config

ROOT, NAME = Path(__file__).parent.parent, "HP200_Pump_Manual.pdf"


def words(text: str) -> Counter[str]:
    return Counter(re.findall(r"[\w.,%°/-]+", re.sub(r"[\s|]+", " ", text)))


def main() -> None:
    cfg = load_rag_config(ROOT / "config/rag.toml").parsing
    truth = json.loads((ROOT / "evaluation/ground_truth.json").read_text(encoding="utf-8"))[NAME]
    parser, manual = LocalParser(ROOT / "models", cfg, 4), pdfium.PdfDocument(ROOT / "evaluation/documents" / NAME)
    print("| Sayfa | Görüntü | Doğru okunan sözcük | Görüntü modeline gider mi? | Eksik ya da yanlış |\n|---|---|---|---|---|")
    with tempfile.TemporaryDirectory() as folder:
        for i in range(len(manual)):
            clean = manual[i].render(scale=200 / 72).to_pil().convert("L")
            poor = clean.rotate(1.5, expand=True, fillcolor=255).resize([int(x * 0.55) for x in clean.size]).filter(ImageFilter.GaussianBlur(0.6))
            for label, image in (("temiz", clean), ("eğik ve düşük çözünürlük", poor)):
                image.save(path := Path(folder) / "sayfa.png")
                page = parser.parse(path).pages[0]
                expected = words(truth[i])
                lost = expected - words(page.text)
                right, total = expected.total() - lost.total(), expected.total()
                print(f"| {i + 1} | {label} | {right}/{total} (%{100 * right / total:.0f}) | {'evet' if is_unreliable(page, cfg) else 'hayır'} | {', '.join(lost) or 'yok'} |", flush=True)


if __name__ == "__main__":
    main()
