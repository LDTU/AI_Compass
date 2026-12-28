"""Đổi câu chữ thành vector cho kho tri thức của Bơ (§11.10.2). Chạy trên CPU của máy chủ này, không gửi đi đâu.

`local`: bge-m3 của BAAI (MIT), bản lượng tử int8. `mock`: băm từ không dấu, tất định, cho test và máy chưa tải model.
Cả hai cùng số chiều nên dùng chung một cột; `name` được ghi theo từng dòng để đổi model thì tính lại.
"""

from __future__ import annotations

import asyncio
import re
import zlib
from pathlib import Path
from typing import Protocol

import numpy as np

from app.engine.math_check import strip_accents

DIMS = 1024


class Embedder(Protocol):
    name: str

    async def embed(self, text: str) -> list[float]: ...


class MockEmbedder:
    name = "mock-embed"

    async def embed(self, text: str) -> list[float]:
        vector = np.zeros(DIMS)
        vector[0] = 0.01  # câu không có chữ nào vẫn phải ra vector có độ dài
        for word in re.findall(r"\w+", strip_accents(text).lower()):
            vector[zlib.crc32(word.encode()) % DIMS] += 1
        return (vector / np.linalg.norm(vector)).tolist()


class BgeEmbedder:
    name = "bge-m3-int8"
    _MAX_TOKENS = 128  # câu dài nhất gửi vào là lời bé, 500 ký tự

    def __init__(self, folder: Path) -> None:
        import onnxruntime as ort
        import sentencepiece as spm

        ort.disable_telemetry_events()  # mặc định thư viện gửi số liệu sử dụng về Microsoft
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self._model = ort.InferenceSession(str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"])
        self._pieces = spm.SentencePieceProcessor(model_file=str(folder / "sentencepiece.bpe.model"))

    async def embed(self, text: str) -> list[float]:
        return await asyncio.to_thread(self._embed, text)

    def _embed(self, text: str) -> list[float]:
        # XLM-R đánh số lệch một so với sentencepiece: 0 <s>, 2 </s>, 3 <unk>
        body = [piece + 1 if piece else 3 for piece in self._pieces.encode(text)][: self._MAX_TOKENS - 2]
        ids = np.array([[0, *body, 2]], dtype=np.int64)
        hidden = self._model.run(None, {"input_ids": ids, "attention_mask": np.ones_like(ids)})[0][0]
        first = hidden[0]  # bge-m3 lấy vector ở <s>, không lấy trung bình
        return (first / np.linalg.norm(first)).tolist()


def make_embedder(provider: str, models: Path) -> Embedder:
    """`auto`: có model trong thư mục thì dùng, chưa tải thì dùng bản băm từ để máy phát triển vẫn chạy được."""
    folder = models / "embed"
    ready = (folder / "source.txt").exists()
    if provider == "local" and not ready:
        raise RuntimeError(f"Chưa có model embedding ở {folder}. Chạy: python3 scripts/fetch_voice_models.py")
    return BgeEmbedder(folder) if ready and provider != "mock" else MockEmbedder()
