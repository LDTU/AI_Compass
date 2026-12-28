"""Tải model lúc build, ghim đúng phiên bản. Lúc chạy thì không ra Internet (HF_HUB_OFFLINE=1): bộ giải mã kèm mã Python
riêng, bản mới trên mạng không được tự lọt vào."""

from __future__ import annotations

from pathlib import Path

from huggingface_hub import snapshot_download

PINNED = {
    "OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano": "6aa02b01e445cc585582cf0ba480bc3ea6c8dd68",
    "pnnbao-ump/VieNeu-TTS-v3-Turbo": "b5daee790bf7f94da74232259b4d8388dd2b80a7",
}
if __name__ == "__main__":
    for repo, commit in PINNED.items():
        folder = Path(snapshot_download(repo, revision=commit, ignore_patterns=["gguf/*", "onnx*", "samples/*"]))
        refs = folder.parents[1] / "refs"
        refs.mkdir(exist_ok=True)
        (refs / "main").write_text(commit)  # vieneu hỏi "main": trỏ về đúng bản đã ghim
