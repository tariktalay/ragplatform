"""Arama, sıralama, düzen ve OCR modellerini /models altına indirir.

İnternete çıkan tek kurulum adımıdır. Dosyalar varsa hiçbir şey indirmez; kapalı ağa
models/ klasörü olduğu gibi taşınır. Sürümler sabittir.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

# (hedef, depo, sürüm, dosyalar). Ağırlıklar int8: CPU'da asıl sürümden 6-7 kat hızlı.
SEARCH_MODELS = [
    ("embed", "Xenova/bge-m3", "4de1325830", ["onnx/model_int8.onnx", "*.json"]),
    ("rerank", "onnx-community/bge-reranker-v2-m3-ONNX", "6f5ff65298", ["onnx/model_int8.onnx", "*.json"]),
]


def search_model(target: Path, repo: str, revision: str, files: list[str]) -> None:
    # COPIES=0: model kurumun sunucusunda; yalnızca parça boyunu sayan sözlük gerekir, ağırlık inmez.
    weights = os.environ.get(f"{target.name.upper()}_COPIES") != "0"
    if (target / ("onnx/model.onnx" if weights else "tokenizer.json")).exists():
        return
    tmp = target.with_suffix(".tmp")
    snapshot_download(repo, revision=revision, allow_patterns=files if weights else ["*.json"], local_dir=tmp)
    if weights:
        (tmp / "onnx/model_int8.onnx").rename(tmp / "onnx/model.onnx")
    # Parçalarımız 512 token'ı aşmaz. Sınır konmazsa servis 8.192 token için bellek ayırır.
    (tmp / "sentence_bert_config.json").write_text(json.dumps({"max_seq_length": 512, "do_lower_case": False}))
    if target.name == "embed":
        (tmp / "1_Pooling").mkdir(exist_ok=True)
        (tmp / "1_Pooling/config.json").write_text(json.dumps(
            {"word_embedding_dimension": 1024, "pooling_mode_cls_token": True, "pooling_mode_mean_tokens": False}))
    shutil.rmtree(tmp / ".cache", ignore_errors=True)
    shutil.rmtree(target, ignore_errors=True)
    tmp.rename(target)


def docling_models(target: Path) -> None:
    """Docling'in kendi komutu düzen ve tablo modellerini ikişer sürümle indirir (fazladan 316 MB); yalnızca kullanılanlar alınır.

    Docling yükseltilince sürüm ve klasör adları değişebilir: klasörü silip yeniden indir, tests/ingest/test_parser.py'yi koş.
    """
    from docling.datamodel.pipeline_options import LayoutObjectDetectionOptions

    layout = LayoutObjectDetectionOptions().model_spec
    for repo, revision, unused in ((layout.repo_id, layout.revision, None), ("docling-project/docling-models", "v2.3.0", ["*/fast/*"])):
        snapshot_download(repo, revision=revision, ignore_patterns=unused, local_dir=target / repo.replace("/", "--"))
    subprocess.run(["docling-tools", "models", "download", "rapidocr", "--rapidocr-backend-lang", "onnxruntime:tr", "-q", "-o", str(target)], check=True)


def main(root: Path) -> None:
    for name, repo, revision, files in SEARCH_MODELS:
        search_model(root / name, repo, revision, files)
        print(f"{name}: hazır", flush=True)
    docling = root / "docling"
    if not (docling / ".tamam").exists():
        docling_models(docling)
        (docling / ".tamam").touch()
    print("docling: hazır", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "/models"))
