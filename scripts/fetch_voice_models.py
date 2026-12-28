"""Tải model nghe, nói tiếng Việt cho VOICE_PROVIDER=local và model embedding cho trí nhớ của Bơ (khoảng 700 MB, một lần).

    python3 scripts/fetch_voice_models.py [thư mục đích]     # mặc định api/.models

Chỉ dùng thư viện chuẩn để chạy được trước khi cài gì. Nguồn và giấy phép đọc ở trang gốc ngày 25/12/2026:
- Nghe: `zzasdf/viet_iter3_pseudo_label` trên Hugging Face (Apache-2.0), bản int8 do dự án sherpa-onnx đóng gói.
- Nói: Piper `vi_VN-vais1000-medium`, học từ VAIS-1000 (CC BY 4.0) trên nền Hi-Fi TTS (CC BY 4.0). Phải ghi công.
- Embedding: `BAAI/bge-m3` (MIT), bản int8 ONNX do `Xenova/bge-m3` đóng gói.
- Bảng âm tiết `lexicon-vi.txt` của dự án sherpa-onnx (Apache-2.0), nhờ nó mà không cần espeak-ng (GPL).
"""

from __future__ import annotations

import hashlib
import io
import json
import struct
import sys
import tarfile
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parents[1] / "api" / ".models"
SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
STT_NAME = "sherpa-onnx-zipformer-vi-int8-2025-04-20"
STT = (
    f"{SHERPA}/asr-models/{STT_NAME}.tar.bz2",
    "48d0fdc9b3515eb9b00c4dfec2883207ee5ebe5c95b1959e7afce87fc3391938",
)
STT_FILES = {  # tên trong gói → tên app/voice/local.py dùng
    "encoder-epoch-12-avg-8.int8.onnx": "encoder.int8.onnx",
    "decoder-epoch-12-avg-8.onnx": "decoder.onnx",
    "joiner-epoch-12-avg-8.int8.onnx": "joiner.int8.onnx",
    "tokens.txt": "tokens.txt",
    "bpe.model": "bpe.model",
}
PIPER = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/6f75de497640247e030d7607ac2a5fe335b6f8e9"
    "/vi/vi_VN/vais1000/medium/vi_VN-vais1000-medium.onnx"
)
TTS_MODEL = (PIPER, "0567643f67b8329a46b3f0b549befc58e1e7e21ef558677768068d23a41d8471")
TTS_CONFIG = (f"{PIPER}.json", "19240ab1eb13e5eb9c7dd00f9d1de5db08ff88d591c5008cbd24f1a25f51e13a")
LEXICON = (
    f"{SHERPA}/tts-models/lexicon-vi.txt",
    "c9ba2697952d3bc68d3edb4faa83e6ba93d1d7ec799ee18db1c7b89d4163cddb",
)


BGE = "https://huggingface.co/Xenova/bge-m3/resolve/4de13258303883538bd53b696b452bf8099f0858"
EMBED_MODEL = (
    f"{BGE}/onnx/model_int8.onnx",
    "a206e10e995aa2a833924bcd725ba5dd6c3425cd34bac3cf2b5677cd2a1c51d6",
)
EMBED_PIECES = (f"{BGE}/sentencepiece.bpe.model", "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865")


def download(source: tuple[str, str]) -> bytes:
    url, sha256 = source
    print(f"Đang tải {url}")
    with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310 (địa chỉ viết cứng ở trên)
        data = response.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise SystemExit("File tải về không khớp mã kiểm tra, không dùng")
    return data


# ---------- protobuf tối thiểu ----------


def _varint(data: bytes, i: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[i]
        value, shift, i = value | (byte & 0x7F) << shift, shift + 7, i + 1
        if byte < 0x80:
            return value, i


def _fields(data: bytes) -> Iterator[tuple[int, bytes]]:
    """Các trường kiểu bytes và số thực trong một thông điệp protobuf."""
    i = 0
    while i < len(data):
        key, i = _varint(data, i)
        size = {1: 8, 5: 4}.get(key & 7, 0)
        if key & 7 == 2:
            size, i = _varint(data, i)
        elif not size:
            _, i = _varint(data, i)
            continue
        yield key >> 3, data[i : i + size]
        i += size


def _field(number: int, data: bytes) -> bytes:
    size, out = len(data), bytearray([number << 3 | 2])
    while size > 0x7F:
        out.append(size & 0x7F | 0x80)
        size >>= 7
    return bytes([*out, size]) + data


def bpe_vocab(model: bytes) -> str:
    """`bpe.model` → danh sách mảnh từ kèm điểm, dạng sherpa-onnx cần để nhấn từ khóa."""
    lines = []
    for number, value in _fields(model):
        if number == 1:
            piece = dict(_fields(value))
            lines.append(f"{piece[1].decode()}\t{struct.unpack('<f', piece.get(2, bytes(4)))[0]}\n")
    return "".join(lines)


def with_metadata(onnx: bytes, config: dict) -> bytes:
    """File Piper gốc thiếu các mục mà sherpa-onnx cần đọc. `metadata_props` (trường 14) là trường lặp nên nối đuôi được."""
    meta = {
        "model_type": "vits", "comment": "piper", "language": "Vietnamese", "voice": "vi", "has_espeak": "1",
        "n_speakers": str(config["num_speakers"]), "sample_rate": str(config["audio"]["sample_rate"]),
    }  # fmt: skip
    return onnx + b"".join(_field(14, _field(1, k.encode()) + _field(2, v.encode())) for k, v in meta.items())


# ---------- ba model ----------


def stt_files() -> dict[str, bytes]:
    files = {}
    with tarfile.open(fileobj=io.BytesIO(download(STT)), mode="r:bz2") as tar:
        for name, ours in STT_FILES.items():
            member = tar.extractfile(f"{STT_NAME}/{name}")
            if member is None:
                raise SystemExit(f"Thiếu {name} trong gói tải về")
            files[ours] = member.read()
    return files | {"bpe.vocab": bpe_vocab(files["bpe.model"]).encode()}


def tts_files() -> dict[str, bytes]:
    config = json.loads(download(TTS_CONFIG))
    tokens = "".join(f"{sound} {ids[0]}\n" for sound, ids in config["phoneme_id_map"].items() if len(sound) == 1)
    return {
        "model.onnx": with_metadata(download(TTS_MODEL), config),
        "tokens.txt": tokens.encode(),
        "lexicon-vi.txt": download(LEXICON),
    }


def embed_files() -> dict[str, bytes]:
    return {"model.onnx": download(EMBED_MODEL), "sentencepiece.bpe.model": download(EMBED_PIECES)}


def install(target: Path, source: str, files: Callable[[], dict[str, bytes]]) -> None:
    """`source.txt` ghi sau cùng: tải dở hoặc đổi model thì lần sau tải lại."""
    mark = target / "source.txt"
    if mark.exists() and mark.read_text() == source:
        print(f"Đã có model ở {target}")
        return
    contents = files()
    target.mkdir(parents=True, exist_ok=True)
    mark.unlink(missing_ok=True)
    for name, data in contents.items():
        (target / name).write_bytes(data)
    mark.write_text(source)
    print(f"Xong: {target}")


def main(root: Path) -> None:
    install(root / "stt", STT[1], stt_files)
    install(root / "tts", f"{TTS_MODEL[1]} {LEXICON[1]}", tts_files)
    install(root / "embed", f"{EMBED_MODEL[1]} {EMBED_PIECES[1]}", embed_files)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DIR)
