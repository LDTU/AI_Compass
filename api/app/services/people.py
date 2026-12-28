"""Quản trị viên xem và khóa tài khoản người lớn (§11.10.7).

Chỉ thấy tên hiển thị của người lớn và liên hệ đã che. Không có biệt danh, năm sinh hay lời của bé; tín hiệu an toàn
cũng không có ở đây, việc đó đi theo hàng đợi riêng (§11.7)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import logging as log
from app.core.cost_logger import this_month
from app.core.errors import ApiError
from app.models import ClassMember, Consent, DeletionRequest, Family, LearningSession, LlmUsage, SchoolClass, User
from app.services import documents
from app.services.admin import family_code
from app.services.container import Container

SHOWN = 100


async def find(app: Container, role: str, wanted: str) -> dict[str, Any]:
    """Mới tạo đứng trước. `wanted`: một phần tên, hoặc cả email hay số điện thoại (liên hệ mã hóa, không dò từng phần)."""
    query = select(User).where(User.role == role)
    if wanted:
        match = User.nickname.icontains(wanted, autoescape=True)
        query = query.where(match | (User.login_hmac == app.security.login_hmac(wanted)))
    async with app.sessionmaker() as db:
        total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
        users = list(await db.scalars(query.order_by(User.created_at.desc(), User.id).limit(SHOWN)))
        ids = [u.id for u in users]
        more = await (_teaching(db, ids) if role == "teacher" else _children(app, db, ids))
        people = [_view(app, user) | more[user.id] for user in users]
    return {"total": total, "people": people}


def _view(app: Container, user: User) -> dict[str, Any]:
    return {
        "user_id": str(user.id),
        "name": user.nickname,
        "contact": masked(app.security.decrypt(user.contact_encrypted) or ""),
        "joined_at": user.created_at.isoformat(),
        "locked": user.status == "disabled",
    }


def masked(contact: str) -> str:
    """Đủ để nhận ra người đang gọi tới, không đủ để liên hệ hay đăng nhập thay."""
    name, at, domain = contact.partition("@")
    if at:
        return f"{name[: min(2, len(name) - 1)]}***@{domain}"
    digits = "".join(ch for ch in contact if ch.isdigit())
    return f"{digits[:3]}***{digits[-2:]}" if len(digits) >= 9 else "***"


async def _teaching(db: AsyncSession, ids: Collection[UUID]) -> dict[UUID, dict[str, Any]]:
    out: dict[UUID, dict[str, Any]] = {i: {"classes": [], "lessons": {}} for i in ids}
    query = select(SchoolClass, func.count(ClassMember.student_id)).outerjoin(ClassMember)
    query = query.where(SchoolClass.teacher_id.in_(ids)).group_by(SchoolClass.id).order_by(SchoolClass.name)
    for row, size in (await db.execute(query)).all():
        out[row.teacher_id]["classes"].append({"name": row.name, "grade": row.grade, "students": size})
    for teacher_id, counts in (await documents.count_by_teacher(db, ids)).items():
        out[teacher_id]["lessons"] = counts
    return out


async def _children(app: Container, db: AsyncSession, ids: Collection[UUID]) -> dict[UUID, dict[str, Any]]:
    kids: dict[UUID, list[UUID]] = defaultdict(list)
    query = select(Family.parent_id, Family.student_id).join(User, User.id == Family.student_id)
    for parent_id, student_id in await db.execute(query.where(Family.parent_id.in_(ids)).order_by(User.created_at, User.id)):
        kids[parent_id].append(student_id)
    every = {kid for mine in kids.values() for kid in mine}

    learned = select(LearningSession.student_id, func.count(), func.max(LearningSession.started_at))
    learned = learned.where(LearningSession.student_id.in_(every), LearningSession.is_demo.is_(False))
    sessions = {kid: (n, at) for kid, n, at in await db.execute(learned.group_by(LearningSession.student_id))}
    classes: dict[UUID, list[str]] = defaultdict(list)
    query = select(ClassMember.student_id, SchoolClass.name).join(SchoolClass).order_by(SchoolClass.name)
    for kid, name in await db.execute(query.where(ClassMember.student_id.in_(every))):
        classes[kid].append(name)
    agreed = set(
        await db.scalars(
            select(Consent.student_id).where(
                Consent.student_id.in_(every),
                Consent.scope == "app_use",
                Consent.policy_version == app.settings.policy_version,
                Consent.revoked_at.is_(None),
                Consent.child_assent_revoked_at.is_(None),
            )
        )
    )
    waiting = select(DeletionRequest.student_id, func.min(DeletionRequest.due_at)).where(
        DeletionRequest.student_id.in_(every),
        DeletionRequest.scope == "all_student_data",
        DeletionRequest.status.in_(["pending", "in_progress"]),
    )
    deleting = {kid: due for kid, due in await db.execute(waiting.group_by(DeletionRequest.student_id))}
    paid = select(LlmUsage.family_id, func.sum(LlmUsage.cost_vnd)).where(
        LlmUsage.family_id.in_(ids), LlmUsage.created_at >= this_month()
    )
    costs = {parent_id: float(cost) for parent_id, cost in await db.execute(paid.group_by(LlmUsage.family_id))}

    def child(kid: UUID) -> dict[str, Any]:
        count, last = sessions.get(kid, (0, None))
        due = deleting.get(kid)
        return {
            "sessions": count,
            "last_at": last.isoformat() if last else None,
            "classes": classes[kid],
            "agreed": kid in agreed,
            "deletion_due_at": due.isoformat() if due else None,
        }

    return {
        i: {"code": family_code(app, i), "month_vnd": costs.get(i, 0.0), "children": [child(k) for k in kids[i]]}
        for i in ids
    }


async def lock(app: Container, admin_id: UUID, user_id: UUID, locked: bool) -> dict[str, Any]:
    """Khóa thì người lớn mất phiên đăng nhập ngay và không đăng nhập lại được. Không đụng tới hồ sơ bé: bé đang học dở
    vẫn học nốt được, vì cắt ngang lúc Bơ vừa nói sai thì bé không thấy Thẻ Sự Thật."""
    async with app.sessionmaker.begin() as db:
        user = await db.get(User, user_id, with_for_update=True)
        if user is None or user.role not in ("parent", "teacher") or user.status == "pending_deletion":
            raise ApiError("NOT_FOUND")
        user.status = "disabled" if locked else "active"
    log.info("account_locked" if locked else "account_unlocked", user_id=str(user_id), by=str(admin_id))
    return {"locked": locked}
