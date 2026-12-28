"""Sao và đồ của Bơ (§11.4.9). Hàm thuần, không I/O.

Sao chỉ tới từ việc học mà code tự xác nhận được: Bơ hiểu đúng một phần, Bơ nhớ lâu hơn nhờ ôn cách ngày, Bơ thi đỗ, bé chỉ
ra được vì sao Bơ sai. Mỗi việc một lần, nên làm đi làm lại không thêm sao. Nút "Bơ đúng / Bơ sai" và điều bé tự kể lúc trò
chuyện không có sao: bấm bừa hay kể bừa cũng được thì sao hết ý nghĩa.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from app.engine.recall import FIRST_DAYS, LONGEST_DAYS

LEARNED, KEPT, CAUGHT, PASSED = 5, 2, 10, 20


@dataclass(frozen=True)
class Item:
    code: str
    price: int

    @property
    def slot(self) -> str:
        """Mỗi chỗ mặc một món: `mu`, `kinh`, `co`, `choi`."""
        return self.code.split("-", 1)[0]


# Tên ở web/copy/corner.ts, hình ở web/public/bo.svg. Bài học đầu tiên được chừng 40 sao: đủ đổi một hai món.
CATALOG = (
    Item("mu-len", 20), Item("mu-non-la", 30), Item("mu-hoa", 40), Item("mu-cu-nhan", 80),
    Item("kinh-tron", 20), Item("kinh-ram", 45),
    Item("co-no", 15), Item("co-khan", 25), Item("co-ao-choang", 70),
    Item("choi-bong", 15), Item("choi-bong-bay", 25), Item("choi-dieu", 50),
)  # fmt: skip
ITEMS = {item.code: item for item in CATALOG}


def stars(
    learned: Collection[str], stability: Mapping[str, int], caught: Collection[str], passed: Collection[str]
) -> dict[str, int]:
    """Việc đã làm → số sao. Mọi tham số dùng mã trong nội dung bài, nên bài ra bản mới không phát sao lần hai.

    `stability`: phần của bài → số ngày Bơ nhớ rõ (§11.10.3); mỗi lần số này gấp đôi là một lần được sao."""
    out = {f"ku:{ku}": LEARNED for ku in learned}
    for ku, days in stability.items():
        step = FIRST_DAYS
        while ku in learned and step < min(days, LONGEST_DAYS):
            step = min(LONGEST_DAYS, step * 2)
            out[f"keep:{ku}:{step}"] = KEPT
    out |= {f"catch:{code}": CAUGHT for code in caught}
    return out | {f"pass:{code}": PASSED for code in passed}
