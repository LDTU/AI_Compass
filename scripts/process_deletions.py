"""Thực hiện yêu cầu xóa dữ liệu của phụ huynh (P14). Chạy hằng ngày bằng role app_owner.

uv run python ../scripts/process_deletions.py            # xem trước, không xóa gì
uv run python ../scripts/process_deletions.py --apply

Xóa tài khoản phụ huynh khi họ yêu cầu, sau khi mọi hồ sơ con đã xóa xong:

uv run python ../scripts/process_deletions.py --account <email hoặc SĐT> --apply

Bé còn mục an toàn đang chờ người xem thì GIỮ LẠI: xóa hồ sơ sẽ xóa luôn dấu vết, mà người yêu cầu xóa có thể
chính là người gây hại. Đã hỏi cố vấn pháp lý xong thì chạy riêng yêu cầu đó: `--apply --release <mã yêu cầu>`.
"""

from __future__ import annotations

from _common import owner_session  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, func, or_, select, update

from app.core.config import get_settings
from app.core.security import Security
from app.models import (
    AiStudent,
    BoChat,
    ChatMessage,
    Consent,
    DeletionRequest,
    Family,
    LearningSession,
    SafetyEvent,
    User,
)


async def open_safety(db, student_id: UUID) -> int:
    query = (
        select(func.count())
        .select_from(SafetyEvent)
        .outerjoin(LearningSession, LearningSession.id == SafetyEvent.session_id)
        .outerjoin(ChatMessage, ChatMessage.id == SafetyEvent.chat_message_id)
        .outerjoin(BoChat, BoChat.id == ChatMessage.chat_id)
        .outerjoin(AiStudent, AiStudent.id == BoChat.ai_student_id)
    )
    return await db.scalar(
        query.where(
            or_(LearningSession.student_id == student_id, AiStudent.student_id == student_id),
            SafetyEvent.level == "L3",
            SafetyEvent.review_status.in_(["pending", "escalated"]),
        )
    )


async def delete_account(login: str, apply: bool) -> None:
    async with owner_session() as db:
        key = Security(get_settings()).login_hmac(login)
        parent = await db.scalar(select(User).where(User.login_hmac == key, User.role == "parent"))
        if parent is None:
            raise SystemExit("Không tìm thấy tài khoản phụ huynh này")
        children = await db.scalar(select(func.count()).select_from(Family).where(Family.parent_id == parent.id))
        if children:
            raise SystemExit(f"Còn {children} hồ sơ con. Phụ huynh gửi yêu cầu xóa từng hồ sơ trong ứng dụng trước.")
        if apply:
            await db.execute(delete(User).where(User.id == parent.id))
        print("Đã xóa tài khoản" if apply else "Sẽ xóa 1 tài khoản (xem trước, thêm --apply để thực hiện)")


async def main(apply: bool, release: UUID | None) -> None:
    async with owner_session() as db:
        query = select(DeletionRequest).where(DeletionRequest.status.in_(["pending", "in_progress"]))
        requests = list(await db.scalars(query.order_by(DeletionRequest.due_at).with_for_update(skip_locked=True)))
        for request in requests:
            late = datetime.now(UTC) > request.due_at
            print(f"{request.id} · {request.scope} · hạn {request.due_at:%Y-%m-%d}{' · QUÁ HẠN' if late else ''}")
            if request.scope == "all_student_data" and request.id != release and await open_safety(db, request.student_id):
                print("  GIỮ LẠI: còn mục an toàn đang xử lý, xem docs/safeguarding-runbook.md")
                continue
            if not apply:
                continue
            if request.scope == "all_student_data":
                # CASCADE xóa phiên, lượt nói, ký ức, báo cáo, đồng ý. `llm_usage` còn lại, đã gỡ liên kết phiên.
                await db.execute(delete(User).where(User.id == request.student_id, User.role == "student"))
            else:
                await db.execute(
                    update(Consent)
                    .where(
                        Consent.student_id == request.student_id,
                        Consent.scope == "teacher_csv_share",
                        Consent.revoked_at.is_(None),
                    )
                    .values(revoked_at=func.now(), revoke_reason="parent")
                )
            request.status, request.completed_at = "completed", datetime.now(UTC)
        print(f"{len(requests)} yêu cầu{'' if apply else ' (xem trước, thêm --apply để thực hiện)'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--account", help="email hoặc SĐT của phụ huynh muốn xóa tài khoản")
    parser.add_argument("--release", type=UUID, help="mã yêu cầu vẫn xóa dù còn mục an toàn")
    args = parser.parse_args()
    asyncio.run(delete_account(args.account, args.apply) if args.account else main(args.apply, args.release))
