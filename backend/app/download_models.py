"""Arama, sıralama, düzen ve OCR modellerini /models altına indirir.

İnternete çıkan tek kurulum adımıdır. Dosyalar varsa hiçbir şey indirmez; kapalı ağa
models/ klasörü olduğu gibi taşınır. Sürümler sabittir.
"""

import json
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
    if (target / "onnx/model.onnx").exists():
        return
    tmp = target.with_suffix(".tmp")
    snapshot_download(repo, revision=revision, allow_patterns=files, local_dir=tmp)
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


def main(root: Path) -> None:
    for name, repo, revision, files in SEARCH_MODELS:
        search_model(root / name, repo, revision, files)
        print(f"{name}: hazır", flush=True)
    docling = root / "docling"
    if not (docling / ".tamam").exists():
        subprocess.run(["docling-tools", "models", "download", "layout", "tableformer", "rapidocr",
                        "--rapidocr-backend-lang", "onnxruntime:tr", "-q", "-o", str(docling)], check=True)
        (docling / ".tamam").touch()
    print("docling: hazır", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "/models"))
