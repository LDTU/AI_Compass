"""Lớp học: giáo viên tạo lớp, giao bài, xem học sinh; phụ huynh cho con vào và rời lớp.

Vào lớp chỉ cho giáo viên thấy biệt danh của bé. Tiến độ học cần đồng ý `teacher_csv_share` riêng (§13.3)."""

from __future__ import annotations

import secrets
from collections.abc import Collection
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.models import ClassMember, Consent, SchoolClass, User
from app.reporting import csv_export, radar
from app.services.access import pending_deletion, require_guardian
from app.services.container import Container

# Bỏ 0/O, 1/I để bé và phụ huynh gõ mã không nhầm
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_CLASSES = 30  # ai cũng tự tạo được tài khoản giáo viên


def _new_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))


def _view(row: SchoolClass, size: int) -> dict[str, Any]:
    return {
        "class_id": str(row.id),
        "name": row.name,
        "grade": row.grade,
        "textbook_series": row.textbook_series,
        "invite_code": row.invite_code,
        "assigned_concept_code": row.assigned_concept_code,
        "student_count": size,
    }


def _recipient(teacher: User, row: SchoolClass) -> str:
    """Tên người nhận, hiển thị nguyên văn trong câu xin đồng ý."""
    return f"{teacher.nickname} — Lớp {row.name}"


async def _own(db: AsyncSession, teacher_id: UUID, class_id: UUID) -> SchoolClass:
    row = await db.get(SchoolClass, class_id)
    if row is None or row.teacher_id != teacher_id:
        raise ApiError("NOT_FOUND")
    return row


async def _size(db: AsyncSession, class_id: UUID) -> int:
    return await db.scalar(select(func.count()).select_from(ClassMember).where(ClassMember.class_id == class_id)) or 0


# ---------- Giáo viên ----------


async def create(app: Container, teacher_id: UUID, name: str, grade: int, series: str) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        mine = select(func.count()).select_from(SchoolClass).where(SchoolClass.teacher_id == teacher_id)
        if (await db.scalar(mine) or 0) >= MAX_CLASSES:
            raise ApiError("DAILY_LIMIT", {"reason": "classes"}, f"Mỗi giáo viên tạo được tối đa {MAX_CLASSES} lớp.")
        row = SchoolClass(teacher_id=teacher_id, name=name, grade=grade, textbook_series=series, invite_code=_new_code())
        db.add(row)
        await db.flush()
        return _view(row, 0)


async def list_for_teacher(app: Container, teacher_id: UUID) -> list[dict[str, Any]]:
    async with app.sessionmaker() as db:
        rows = await db.scalars(select(SchoolClass).where(SchoolClass.teacher_id == teacher_id).order_by(SchoolClass.name))
        return [_view(row, await _size(db, row.id)) for row in list(rows)]


async def edit(app: Container, teacher_id: UUID, class_id: UUID, changes: dict[str, Any]) -> dict[str, Any]:
    """`changes` chỉ có những mục giáo viên gửi lên; `assigned_concept_code = None` là thôi giao bài."""
    if code := changes.get("assigned_concept_code"):
        if await app.content.by_code(code, {teacher_id}) is None:
            raise ApiError("NOT_FOUND", {"field": "assigned_concept_code"})
    async with app.sessionmaker.begin() as db:
        row = await _own(db, teacher_id, class_id)
        if changes.pop("new_code", False):
            row.invite_code = _new_code()
        for field, value in changes.items():
            setattr(row, field, value)
        await db.flush()
        return _view(row, await _size(db, row.id))


async def remove(app: Container, teacher_id: UUID, class_id: UUID) -> None:
    async with app.sessionmaker.begin() as db:
        row = await _own(db, teacher_id, class_id)
        members = set(await db.scalars(select(ClassMember.student_id).where(ClassMember.class_id == class_id)))
        await _drop_members(db, row, members)
        await db.delete(row)


async def remove_student(app: Container, teacher_id: UUID, class_id: UUID, student_id: UUID) -> None:
    async with app.sessionmaker.begin() as db:
        await _drop_members(db, await _own(db, teacher_id, class_id), {student_id})


async def _drop_members(db: AsyncSession, row: SchoolClass, students: Collection[UUID]) -> None:
    """Ra khỏi lớp cuối cùng của một giáo viên thì đồng ý chia sẻ cho người đó cũng hết: vào lại phải hỏi lại."""
    await db.execute(delete(ClassMember).where(ClassMember.class_id == row.id, ClassMember.student_id.in_(students)))
    still = select(ClassMember.student_id).join(SchoolClass).where(SchoolClass.teacher_id == row.teacher_id)
    await db.execute(
        update(Consent)
        .where(
            Consent.scope == "teacher_csv_share",
            Consent.recipient_teacher_id == row.teacher_id,
            Consent.student_id.in_(students),
            Consent.revoked_at.is_(None),
            Consent.student_id.not_in(still),
        )
        .values(revoked_at=datetime.now(UTC), revoke_reason="left_class")
        .execution_options(synchronize_session=False)
    )


async def students(app: Container, teacher_id: UUID, class_id: UUID) -> list[dict[str, Any]]:
    """Danh sách lớp. `lessons` là null khi gia đình chưa đồng ý chia sẻ tiến độ."""
    async with app.sessionmaker() as db:
        row = await _own(db, teacher_id, class_id)
        query = select(User, ClassMember.joined_at).join(ClassMember, ClassMember.student_id == User.id)
        rows = await db.execute(query.where(ClassMember.class_id == class_id, User.status == "active"))
        progress = await csv_export.progress(db, row)
        out = [
            {
                "student_id": str(kid.id),
                "nickname": kid.nickname,
                "joined_at": joined_at.isoformat(),
                "lessons": progress.get(kid.id),
            }
            for kid, joined_at in rows
            if await pending_deletion(db, kid.id) is None
        ]
        return sorted(out, key=lambda s: s["nickname"].casefold())


async def class_radar(app: Container, teacher_id: UUID, class_id: UUID) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        return await radar.class_radar(db, await _own(db, teacher_id, class_id), datetime.now(UTC))


# ---------- Phụ huynh ----------


async def find(db: AsyncSession, invite_code: str) -> tuple[SchoolClass, str]:
    """(lớp, tên người nhận)."""
    row = await db.scalar(select(SchoolClass).where(SchoolClass.invite_code == invite_code.strip().upper()))
    teacher = await db.get_one(User, row.teacher_id) if row else None
    if row is None or teacher is None or teacher.status != "active":  # giáo viên bị khóa thì lớp không nhận thêm em nào
        raise ApiError("NOT_FOUND", {"field": "invite_code"})
    return row, _recipient(teacher, row)


async def lookup(app: Container, invite_code: str) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        row, recipient = await find(db, invite_code)
        teacher = await db.get_one(User, row.teacher_id)
        return {
            "class_id": str(row.id), "class_name": row.name, "grade": row.grade, "teacher_name": teacher.nickname,
            "recipient_name": recipient,
        }  # fmt: skip


async def join(app: Container, parent_id: UUID, student_id: UUID, invite_code: str) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        await require_guardian(db, parent_id, student_id)
        if pending := await pending_deletion(db, student_id):
            raise ApiError("DELETION_PENDING", {"due_at": pending.due_at.isoformat()})
        row, recipient = await find(db, invite_code)
        await db.execute(insert(ClassMember).values(class_id=row.id, student_id=student_id).on_conflict_do_nothing())
        return {"class_id": str(row.id), "class_name": row.name, "recipient_name": recipient}


async def leave(app: Container, parent_id: UUID, student_id: UUID, class_id: UUID) -> None:
    async with app.sessionmaker.begin() as db:
        await require_guardian(db, parent_id, student_id)
        if await db.get(ClassMember, (class_id, student_id)) is None:
            raise ApiError("NOT_FOUND")
        await _drop_members(db, await db.get_one(SchoolClass, class_id), {student_id})


async def of_child(db: AsyncSession, student_id: UUID) -> list[dict[str, Any]]:
    """Các lớp của một bé, cho bố mẹ: ai dạy, đã chia sẻ tiến độ cho người đó chưa."""
    query = (
        select(SchoolClass, User)
        .join_from(SchoolClass, ClassMember, ClassMember.class_id == SchoolClass.id)
        .join(User, User.id == SchoolClass.teacher_id)
    )
    rows = (await db.execute(query.where(ClassMember.student_id == student_id).order_by(SchoolClass.name))).all()
    shared = await csv_export.sharing(db, {student_id}, {teacher.id for _, teacher in rows})
    return [
        {
            "class_id": str(row.id),
            "name": row.name,
            "invite_code": row.invite_code,
            "teacher_name": teacher.nickname,
            "recipient_name": _recipient(teacher, row),
            "shared": (student_id, teacher.id) in shared,
        }
        for row, teacher in rows
    ]


async def assigned_lessons(db: AsyncSession, user_id: UUID, role: str) -> list[str]:
    """Mã các bài đang được giao cho lớp của bé."""
    if role != "student":
        return []
    query = select(SchoolClass.assigned_concept_code).join(ClassMember).where(ClassMember.student_id == user_id)
    return sorted({code for code in await db.scalars(query) if code})
