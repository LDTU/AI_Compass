"""Tải model nghe tiếng Việt cho VOICE_PROVIDER=local (khoảng 26 MB, một lần).

    python3 scripts/fetch_stt_model.py [thư mục đích]     # mặc định api/.models/stt

Chỉ dùng thư viện chuẩn để chạy được trước khi cài gì. Model: Zipformer-30M-RNNT-6000h (Hugging Face `hynt`),
bản đóng gói của dự án sherpa-onnx. Rà lại giấy phép ở trang gốc trước khi dùng thương mại.
"""

from __future__ import annotations

import hashlib
import io
import struct
import sys
import tarfile
import urllib.request
from collections.abc import Iterator
from pathlib import Path

NAME = "sherpa-onnx-zipformer-vi-30M-int8-2026-02-09"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{NAME}.tar.bz2"
SHA256 = "da8b637947091829d7ee9eda23da2a4ec7caa399233a3f4e34eb719fb2ea6b9b"
FILES = ("encoder.int8.onnx", "decoder.onnx", "joiner.int8.onnx", "tokens.txt", "bpe.model")
VOCAB = "bpe.vocab"
DEFAULT_DIR = Path(__file__).resolve().parents[1] / "api" / ".models" / "stt"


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


def bpe_vocab(model: bytes) -> str:
    """`bpe.model` → danh sách mảnh từ kèm điểm, dạng sherpa-onnx cần để nhấn từ khóa."""
    lines = []
    for number, value in _fields(model):
        if number == 1:
            piece = dict(_fields(value))
            lines.append(f"{piece[1].decode()}\t{struct.unpack('<f', piece.get(2, bytes(4)))[0]}\n")
    return "".join(lines)


def main(target: Path) -> None:
    if all((target / name).exists() for name in (*FILES, VOCAB)):
        print(f"Đã có model ở {target}")
        return
    print(f"Đang tải {URL}")
    with urllib.request.urlopen(URL, timeout=60) as response:
        archive = response.read()
    if hashlib.sha256(archive).hexdigest() != SHA256:
        raise SystemExit("File tải về không khớp mã kiểm tra, không dùng")
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:bz2") as tar:
        for name in FILES:
            member = tar.extractfile(f"{NAME}/{name}")
            if member is None:
                raise SystemExit(f"Thiếu {name} trong gói tải về")
            (target / name).write_bytes(member.read())
    (target / VOCAB).write_text(bpe_vocab((target / "bpe.model").read_bytes()), encoding="utf-8")
    print(f"Xong: {target}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DIR)
