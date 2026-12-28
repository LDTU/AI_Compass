"""Kho câu soạn sẵn (`content/stock_lines.yaml`, §11.3.3). Chọn biến thể tất định theo `seed`."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

_ABOUT_FRACTIONS = re.compile(r"phân số|cái bánh|\btô\b|\bvẽ\b", re.I)
_UPLOADED = re.compile(r"[_-]gv[0-9a-f]{8}(?=[_.-]|$)")


@dataclass(frozen=True)
class StockLine:
    id: str
    category: str
    text: str
    speaker: str = "bo"


class StockLibrary:
    def __init__(self, lines: list[StockLine], voice_id: str = "bo_v1") -> None:
        self._by_id = {line.id: line for line in lines}
        if len(self._by_id) != len(lines):
            raise ValueError("stock_lines.yaml có id trùng nhau")
        self._by_category: dict[str, list[StockLine]] = defaultdict(list)
        for line in lines:
            self._by_category[line.category].append(line)
        self.voice_id = voice_id

    def __len__(self) -> int:
        return len(self._by_id)

    def __iter__(self):
        return iter(self._by_id.values())

    @property
    def categories(self) -> set[str]:
        return set(self._by_category)

    def get(self, line_id: str) -> StockLine:
        return self._by_id[line_id]

    def pick(self, category: str, seed: int, avoid: set[str] = frozenset(), *, any_topic: bool = False) -> StockLine:
        """Xoay vòng biến thể theo `seed` (số thứ tự lượt), né câu vừa dùng nếu còn lựa chọn khác.
        `any_topic`: bài không phải phân số, chỉ lấy câu không nhắc tới phân số hay tô hình."""
        options = self._by_category[category]
        if any_topic:
            options = [line for line in options if not _ABOUT_FRACTIONS.search(line.text)] or options
        if not options:
            raise KeyError(f"Kho câu thiếu nhóm {category!r}")
        ordered = [options[(seed + i) % len(options)] for i in range(len(options))]
        return next((line for line in ordered if line.id not in avoid), ordered[0])

    def audio_ref(self, line: StockLine) -> str:
        return f"/audio/stock/{self.voice_id}/{line.id}.mp3"


def load_library(path: Path, voice_id: str = "bo_v1") -> StockLibrary:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return StockLibrary([StockLine(**row) for row in data["lines"]], voice_id)


@lru_cache(maxsize=4)
def cached_library(path: Path, voice_id: str = "bo_v1") -> StockLibrary:
    return load_library(path, voice_id)


def on_demand(audio_ref: str) -> bool:
    """Bài soạn từ tài liệu tải lên không có tiếng dựng sẵn: máy chủ đọc lúc cần."""
    return bool(_UPLOADED.search(audio_ref))


def ku_audio_ref(ku_code: str) -> str:
    """Audio dựng sẵn cho `knowledge_units.naive_prompt` (giọng Bơ)."""
    return f"/audio/ku/bo_v1/{ku_code}.mp3"


def misconception_audio_ref(code: str) -> str:
    return f"/audio/fake/bo_v1/{code}.mp3"


def ladder_audio_ref(code: str) -> str:
    """Bơ làm thử theo lời bé rồi thấy lạ: nấc 1 của thang cứu trợ."""
    return f"/audio/ladder/bo_v1/{code}.mp3"


def card_audio_ref(card_code: str) -> str:
    """Thẻ Sự Thật dùng giọng người dẫn, khác giọng Bơ."""
    return f"/audio/cards/narrator_v1/{card_code}.mp3"
