"""Hàng đợi an toàn trẻ em cho người phụ trách (docs/safeguarding-runbook.md).

    uv run python ../scripts/list_safety_queue.py
    uv run python ../scripts/list_safety_queue.py --resolve <event_id> --status escalated

Chỉ có mã luật và mã phiên, không có lời của bé. `abuse_signal` KHÔNG được chuyển cho phụ huynh.
"""

from __future__ import annotations

from _common import owner_session  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
from uuid import UUID

from sqlalchemy import select

from app.models import SafetyEvent


async def main(args: argparse.Namespace) -> None:
    async with owner_session() as db:
        if args.resolve:
            event = await db.get_one(SafetyEvent, args.resolve)
            event.review_status = args.status
            print(f"{event.id}: {args.status}")
            return
        open_status = SafetyEvent.review_status.in_(["pending", "escalated"])
        query = select(SafetyEvent).where(open_status, SafetyEvent.level == "L3")
        events = list(await db.scalars(query.order_by(SafetyEvent.created_at)))
        for e in events:
            where = f"trò chuyện, tin {e.chat_message_id}" if e.chat_message_id else f"phiên {e.session_id}"
            note = " · ĐANG THEO DÕI" if e.review_status == "escalated" else ""
            print(f"{e.created_at:%Y-%m-%d %H:%M} · {e.category} · {e.matched_rule} · {where} · {e.id}{note}")
        waiting = sum(e.review_status == "pending" for e in events)
        print(f"{waiting} mục chờ xem, {len(events) - waiting} mục đang theo dõi")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--resolve", type=UUID)
    parser.add_argument("--status", choices=["reviewed_ok", "escalated", "false_positive"])
    args = parser.parse_args()
    if args.resolve and not args.status:
        parser.error("--resolve cần --status: reviewed_ok, escalated hoặc false_positive")
    asyncio.run(main(args))
