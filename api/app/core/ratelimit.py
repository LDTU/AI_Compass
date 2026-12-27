"""Giới hạn tần suất trong bộ nhớ (cửa sổ trượt). Đủ cho 1 tiến trình api của MVP; chạy nhiều tiến trình
thì giới hạn áp dụng theo từng tiến trình."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from app.core.errors import ApiError


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._sweep_at = 10_000

    def hit(self, key: str, limit: int, window_s: float = 60) -> None:
        now = time.monotonic()
        if len(self._hits) > self._sweep_at:
            self._hits = defaultdict(deque, {k: v for k, v in self._hits.items() if v and v[-1] > now - 86_400})
            self._sweep_at = max(10_000, 2 * len(self._hits))  # dọn cả bảng ở mỗi lần gọi thì chậm dần theo số khóa
        hits = self._hits[key]
        while hits and hits[0] <= now - window_s:
            hits.popleft()
        if len(hits) >= limit:
            raise ApiError("RATE_LIMITED")
        hits.append(now)
