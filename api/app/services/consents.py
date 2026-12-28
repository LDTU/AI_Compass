"""Đồng ý nhiều lớp (§13.3): phụ huynh đồng ý theo từng mục đích, bé từ 7 tuổi đồng ý riêng từng mục."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.models import Consent, DeletionRequest, User
from app.services.access import active_consents, pending_deletion, require_guardian
from app.services.classes import find
from app.services.container import Container
from app.services.state import now

ASSENT_AGE = 7


@dataclass(frozen=True)
class ScopeGrant:
    scope: str
    assented: bool
    method: str | None = None
    class_invite_code: str | None = None


def consent_view(c: Consent) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "scope": c.scope,
        "recipient_name": c.recipient_name,
        "policy_version": c.policy_version,
        "parent_consent_at": c.parent_consent_at.isoformat(),
        "child_assent_at": c.child_assent_at.isoformat() if c.child_assent_at else None,
    }


async def grant(
    app: Container, parent_id: UUID, student_id: UUID, policy_version: str, scopes: list[ScopeGrant]
) -> list[dict[str, Any]]:
    if policy_version != app.settings.policy_version:
        raise ApiError("VALIDATION_ERROR", {"field": "policy_version", "current": app.settings.policy_version})
    async with app.sessionmaker.begin() as db:
        await require_guardian(db, parent_id, student_id)
        child = await db.get_one(User, student_id, with_for_update=True)  # hai lần bấm cùng lúc: lần sau chờ lần trước
        if pending := await pending_deletion(db, student_id):
            raise ApiError("DELETION_PENDING", {"due_at": pending.due_at.isoformat()})
        # Tuổi suy từ năm sinh đã khai, không tin số tuổi client gửi lên. Lấy tuổi lớn nhất có thể trong năm,
        # để không bỏ sót việc hỏi ý kiến bé.
        age = min(15, max(5, now().year - (child.birth_year or now().year)))
        rows = []
        for item in scopes:
            if age >= ASSENT_AGE and not item.assented:
                raise ApiError("CHILD_ASSENT_REQUIRED", {"scope": item.scope})
            teacher_id = recipient = None
            if item.scope == "teacher_csv_share":
                if not item.class_invite_code:
                    raise ApiError("RECIPIENT_REQUIRED")
                school_class, recipient = await find(db, item.class_invite_code)
                teacher_id = school_class.teacher_id
            await _supersede(db, student_id, item.scope, teacher_id)
            row = Consent(
                user_id=parent_id,
                student_id=student_id,
                scope=item.scope,
                recipient_teacher_id=teacher_id,
                recipient_name=recipient,
                child_age_at_consent=age,
                child_assent_at=now() if item.assented else None,
                child_assent_method=item.method if item.assented else None,
                policy_version=policy_version,
                parent_consent_at=now(),
            )
            db.add(row)
            rows.append(row)
        await db.flush()
        return [consent_view(r) for r in rows]


async def _supersede(db: AsyncSession, student_id: UUID, scope: str, teacher_id: UUID | None) -> None:
    """Đóng bản đồng ý cũ của cùng mục đích và người nhận trước khi ghi bản mới."""
    for old in await active_consents(db, student_id):
        if old.scope == scope and old.recipient_teacher_id == teacher_id:
            old.revoked_at, old.revoke_reason = now(), "superseded"
    await db.flush()


async def revoke(
    app: Container,
    parent_id: UUID,
    student_id: UUID,
    scopes: list[str],
    by_child: bool,
    request_deletion: bool,
    consent_id: UUID | None = None,
) -> dict[str, Any]:
    if request_deletion and "app_use" not in scopes:
        raise ApiError("VALIDATION_ERROR", {"field": "scopes", "reason": "app_use_required_for_deletion"})
    async with app.sessionmaker.begin() as db:
        await require_guardian(db, parent_id, student_id)
        revoked = []
        for row in await active_consents(db, student_id):
            # Rút app_use thì mọi mục đích khác cũng hết căn cứ
            if row.scope not in scopes and "app_use" not in scopes:
                continue
            if consent_id and "app_use" not in scopes and row.id != consent_id:  # chỉ rút phần chia sẻ cho một giáo viên
                continue
            if by_child:
                if row.child_assent_at is None:
                    continue
                row.child_assent_revoked_at = now()
            else:
                row.revoked_at, row.revoke_reason = now(), "parent"
            revoked.append(row.scope)
        result: dict[str, Any] = {"revoked": sorted(set(revoked))}
        if request_deletion and (revoked or not by_child):  # con chưa từng đồng ý thì không có gì để con rút
            pending = await pending_deletion(db, student_id)
            if pending is None:
                pending = DeletionRequest(student_id=student_id, requested_by=parent_id)
                db.add(pending)
                await db.flush()
                await db.refresh(pending)
            result |= {"deletion_request_id": str(pending.id), "due_at": pending.due_at.isoformat()}
        return result


async def list_for(app: Container, parent_id: UUID, student_id: UUID) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        await require_guardian(db, parent_id, student_id)
        rows = await active_consents(db, student_id)
        pending = await pending_deletion(db, student_id)
        return {
            "policy_version": app.settings.policy_version,
            "consents": [consent_view(r) for r in rows],
            "deletion_due_at": pending.due_at.isoformat() if pending else None,
        }
