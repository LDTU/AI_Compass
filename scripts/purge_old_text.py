"""Xóa lời thoại quá hạn lưu (P15). Chạy hằng ngày bằng role app_owner, cùng lúc với process_deletions.py.

    uv run python ../scripts/purge_old_text.py                        # xem trước, mặc định quá 365 ngày
    uv run python ../scripts/purge_old_text.py --days 90 --apply      # khi kết thúc pilot

Xóa tin trò chuyện cũ, lời của bé và lời Bơ trong các buổi cũ, câu trích trong Sổ tay, trong bài thi của Bơ và trong báo cáo.
Giữ lại tín hiệu luyện tập (đã dạy đúng/sai) vì không chứa lời của bé, và buổi có tín hiệu nguy cấp chưa xem xong
(scripts/list_safety_queue.py).
"""

from __future__ import annotations

from _common import owner_session  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, or_, select, update

from app.models import ChatMessage, LearningSession, MemoryRow, QuizAttempt, Report, SafetyEvent, Turn


async def main(days: int, apply: bool) -> None:
    # Buổi có tín hiệu nguy cấp còn chờ người xem: lời kể là thứ duy nhất để người đó hiểu chuyện gì đã xảy ra
    open_cases = select(SafetyEvent.session_id).where(
        SafetyEvent.session_id.is_not(None),
        SafetyEvent.level == "L3",
        SafetyEvent.review_status.in_(["pending", "escalated"]),
    )
    old = select(LearningSession.id).where(
        LearningSession.ended_at < datetime.now(UTC) - timedelta(days=days), LearningSession.id.not_in(open_cases)
    )
    has_text = or_(Turn.masked_text.is_not(None), Turn.reply_json.is_not(None))
    async with owner_session() as db:
        count = await db.scalar(select(func.count()).select_from(Turn).where(Turn.session_id.in_(old), has_text))
        if apply:
            await db.execute(
                update(Turn).where(Turn.session_id.in_(old), has_text).values(masked_text=None, reply_json=None)
            )
            await db.execute(update(MemoryRow).where(MemoryRow.last_session_id.in_(old)).values(evidence_quote=None))
            await db.execute(
                update(QuizAttempt)
                .where(QuizAttempt.session_id.in_(old), QuizAttempt.explanation_source == "quote")
                .values(explanation_text=None, explanation_source="template")
            )
            await db.execute(
                update(Report)
                .where(Report.session_id.in_(old))
                .values(content_json=Report.content_json.concat({"evidence_notes": [], "radar": []}))
            )
        # Trò chuyện: xóa cả tin. Điều đã ghi vào vở của Bơ thì còn, vì đó là kho tri thức chứ không phải lời thoại
        open_chats = select(SafetyEvent.chat_message_id).where(
            SafetyEvent.chat_message_id.is_not(None),
            SafetyEvent.level == "L3",
            SafetyEvent.review_status.in_(["pending", "escalated"]),
        )
        old_chat = (
            ChatMessage.created_at < datetime.now(UTC) - timedelta(days=days),
            ChatMessage.id.not_in(open_chats),
        )
        messages = await db.scalar(select(func.count()).select_from(ChatMessage).where(*old_chat))
        if apply:
            await db.execute(delete(ChatMessage).where(*old_chat))
        print(
            f"{messages} tin trò chuyện và {count} lượt học quá {days} ngày"
            f"{'' if apply else ' (xem trước, thêm --apply để xóa)'}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.days, args.apply))
