"""Bơ thuộc bài tới đâu (§11.10.3). Ôn cách quãng: càng ôn nhiều lần, Bơ càng nhớ lâu. Hàm thuần, không I/O."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

VN = timezone(timedelta(hours=7))
FIRST_DAYS, LONGEST_DAYS = 2, 60

SURE, FUZZY, FORGOTTEN = "nho_ro", "mang_mang", "quen"


def days_between(earlier: datetime, later: datetime) -> int:
    """Số ngày theo lịch Việt Nam: học tối qua thì sáng nay là một ngày."""
    return max(0, (later.astimezone(VN).date() - earlier.astimezone(VN).date()).days)


def level(days: int, stability: int) -> str:
    """Trong `stability` ngày đầu Bơ nhớ rõ, thêm từng ấy ngày nữa thì mang máng, sau đó quên."""
    if days < stability:
        return SURE
    return FUZZY if days < 2 * stability else FORGOTTEN


def strength(days: int, stability: int) -> int:
    """0–100, để vẽ thanh trí nhớ."""
    return max(0, round(100 * (1 - days / (2 * stability))))


def after_review(days: int, stability: int) -> int:
    """Ôn lại từ hôm sau trở đi thì nhớ lâu gấp đôi. Hỏi đi hỏi lại trong cùng một ngày không tính."""
    return min(LONGEST_DAYS, stability * 2) if days >= 1 else stability
