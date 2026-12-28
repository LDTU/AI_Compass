"""Quan hệ gia đình và đồng ý. Đồng ý được kiểm lại ở mỗi request (§13.1)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.models import ClassMember, Consent, DeletionRequest, Family, SchoolClass, User


async def active_consents(db: AsyncSession, student_id: UUID) -> list[Consent]:
    query = select(Consent).where(
        Consent.student_id == student_id, Consent.revoked_at.is_(None), Consent.child_assent_revoked_at.is_(None)
    )
    return list(await db.scalars(query.order_by(Consent.scope, Consent.created_at)))


async def active_scopes(db: AsyncSession, student_id: UUID, version: str | None = None) -> set[str]:
    """`version`: chỉ tính mục đã đồng ý theo bản điều khoản này. Đổi điều khoản thì phải hỏi lại (P22)."""
    return {c.scope for c in await active_consents(db, student_id) if version in (None, c.policy_version)}


async def require_consent(db: AsyncSession, student_id: UUID, scope: str = "app_use") -> None:
    if scope not in await active_scopes(db, student_id):
        raise ApiError("CONSENT_REQUIRED", {"scope": scope, "reason": "missing"})


async def require_ready(db: AsyncSession, version: str, student_id: UUID, *, voice: bool = False) -> None:
    """Đủ đồng ý theo bản điều khoản hiện hành và không có yêu cầu xóa đang chờ."""
    scopes = await active_scopes(db, student_id, version)
    for scope in ["app_use", *(["voice_stt"] if voice else [])]:
        if scope not in scopes:
            reason = "policy_updated" if scope in await active_scopes(db, student_id) else "missing"
            raise ApiError("CONSENT_REQUIRED", {"scope": scope, "reason": reason})
    if pending := await pending_deletion(db, student_id):
        raise ApiError("DELETION_PENDING", {"due_at": pending.due_at.isoformat()})


async def require_guardian(db: AsyncSession, parent_id: UUID, student_id: UUID) -> User:
    if await db.get(Family, (parent_id, student_id)) is None:
        raise ApiError("NOT_GUARDIAN")
    return await db.get_one(User, student_id)


async def lesson_owners(db: AsyncSession, user_id: UUID, role: str) -> set[UUID]:
    """Bài soạn từ tài liệu tải lên là của riêng từng giáo viên: giáo viên thấy bài của mình, bé thấy bài của các thầy cô
    đang dạy lớp mà bé đã vào, bố mẹ thấy như con."""
    if role == "teacher":
        return {user_id}
    query = select(SchoolClass.teacher_id).join(ClassMember, ClassMember.class_id == SchoolClass.id)
    if role == "parent":
        query = query.join(Family, Family.student_id == ClassMember.student_id).where(Family.parent_id == user_id)
    else:
        query = query.where(ClassMember.student_id == user_id)
    return set(await db.scalars(query))


async def pending_deletion(db: AsyncSession, student_id: UUID) -> DeletionRequest | None:
    """Chỉ yêu cầu xóa toàn bộ mới khóa việc học."""
    query = select(DeletionRequest).where(
        DeletionRequest.student_id == student_id,
        DeletionRequest.scope == "all_student_data",
        DeletionRequest.status.in_(["pending", "in_progress"]),
    )
    return await db.scalar(query.order_by(DeletionRequest.due_at).limit(1))
