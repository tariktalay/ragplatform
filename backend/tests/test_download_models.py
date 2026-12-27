import pytest

from app import download_models


@pytest.mark.parametrize("copies, weights", [("1", True), ("0", False)])
def test_search_model_is_downloaded_once_and_without_unused_weights(copies, weights, tmp_path, monkeypatch):
    """COPIES=0: model kurumun sunucusunda. İkinci açılış internet istememeli; kapalı ağda uygulama açılmaz."""
    asked = []

    def download(repo, *, revision, allow_patterns, local_dir):
        asked.append(allow_patterns)
        (local_dir / "onnx").mkdir(parents=True)
        (local_dir / "tokenizer.json").write_text("{}")
        if "onnx/model_int8.onnx" in allow_patterns:
            (local_dir / "onnx/model_int8.onnx").write_text("ağırlık")

    monkeypatch.setattr(download_models, "snapshot_download", download)
    monkeypatch.setenv("EMBED_COPIES", copies)
    for _ in range(2):
        download_models.search_model(tmp_path / "embed", "depo", "sürüm", ["onnx/model_int8.onnx", "*.json"])
    assert len(asked) == 1 and (tmp_path / "embed/tokenizer.json").exists()
    assert (tmp_path / "embed/onnx/model.onnx").exists() == weights
    monkeypatch.setenv("EMBED_COPIES", "1")  # yerel servise dönülürse ağırlık sonradan iner
    download_models.search_model(tmp_path / "embed", "depo", "sürüm", ["onnx/model_int8.onnx", "*.json"])
    assert (tmp_path / "embed/onnx/model.onnx").exists()
