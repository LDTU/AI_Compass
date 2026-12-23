"""Thực hiện yêu cầu xóa dữ liệu của phụ huynh (P14). Chạy hằng ngày bằng role app_owner.

uv run python ../scripts/process_deletions.py            # xem trước, không xóa gì
uv run python ../scripts/process_deletions.py --apply
"""

from __future__ import annotations

from _common import owner_session  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update

from app.models import Consent, DeletionRequest, User


async def main(apply: bool) -> None:
    async with owner_session() as db:
        query = select(DeletionRequest).where(DeletionRequest.status.in_(["pending", "in_progress"]))
        requests = list(await db.scalars(query.order_by(DeletionRequest.due_at).with_for_update(skip_locked=True)))
        for request in requests:
            late = datetime.now(UTC) > request.due_at
            print(f"{request.id} · {request.scope} · hạn {request.due_at:%Y-%m-%d}{' · QUÁ HẠN' if late else ''}")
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
    asyncio.run(main(parser.parse_args().apply))
