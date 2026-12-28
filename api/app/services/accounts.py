"""Tài khoản phụ huynh/giáo viên, hồ sơ bé, lớp."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.core.security import DEVICE
from app.engine.math_check import strip_accents
from app.engine.safety_guard import has_pii, is_inappropriate
from app.models import ClassMember, DeletionRequest, Family, SchoolClass, User
from app.services.access import active_scopes, pending_deletion, require_guardian
from app.services.container import Container

# Bỏ 0/O, 1/I để bé và phụ huynh gõ mã không nhầm
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _token(app: Container, user: User, profile: dict[str, Any], remember: bool = False) -> dict[str, Any]:
    token, expires = app.security.issue_token(user.id, user.role, remember)
    device = app.security.issue_token(user.id, DEVICE, True)[0] if remember and user.role == "parent" else None
    return {
        **({"device_token": device} if device else {}),
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": expires,
        "role": user.role,
        "profile": {"user_id": str(user.id), "nickname": user.nickname, **profile},
    }


async def register(
    app: Container,
    role: str,
    login_id: str,
    password: str,
    nickname: str,
    real_name: str | None,
    code: str | None,
    remember: bool = False,
) -> dict[str, Any]:
    if role == "teacher":
        expected = app.settings.teacher_invite_code
        if expected is None or not secrets.compare_digest(expected.get_secret_value().encode(), (code or "").encode()):
            raise ApiError("FORBIDDEN_ROLE", {"reason": "teacher_invite_code"})
    _check_nickname(nickname, real_name)
    user = User(
        role=role,
        nickname=nickname,
        login_hmac=app.security.login_hmac(login_id),
        contact_encrypted=app.security.encrypt(login_id.strip()),
        password_hash=await app.security.hash_password(password),
        real_name_encrypted=app.security.encrypt(real_name) if real_name else None,
    )
    try:
        async with app.sessionmaker.begin() as db:
            db.add(user)
            await db.flush()
    except IntegrityError as exc:
        raise ApiError("LOGIN_ID_TAKEN") from exc
    return _token(app, user, {}, remember)


async def login(app: Container, login_id: str, password: str, remember: bool = False) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        user = await db.scalar(select(User).where(User.login_hmac == app.security.login_hmac(login_id)))
    return await _with_password(app, user, password, remember)


async def unlock(app: Container, parent_id: UUID, password: str) -> dict[str, Any]:
    """Máy đã nhớ gia đình: phụ huynh chỉ cần gõ mật khẩu."""
    async with app.sessionmaker() as db:
        user = await db.get(User, parent_id)
    return await _with_password(app, user, password, True)


async def _with_password(app: Container, user: User | None, password: str, remember: bool) -> dict[str, Any]:
    ok = await app.security.verify_password(password, user.password_hash if user else None)
    if not ok or user is None or user.status != "active":
        raise ApiError("INVALID_CREDENTIALS")
    return _token(app, user, {}, remember)


async def child_login(app: Container, parent_id: UUID, student_id: UUID, pin: str | None) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        child = await require_guardian(db, parent_id, student_id)
        if child.status != "active":
            raise ApiError("NOT_FOUND")
        scopes = await active_scopes(db, student_id)
        grade = await _grade(db, student_id)
    if child.pin_hash and not await app.security.verify_password(pin or "", child.pin_hash):
        raise ApiError("INVALID_CREDENTIALS", {"field": "pin"})
    return {**_token(app, child, {"grade": grade}), "consents_active": sorted(scopes)}


async def _grade(db: AsyncSession, student_id: UUID) -> int:
    query = select(SchoolClass.grade).join(ClassMember).where(ClassMember.student_id == student_id)
    return await db.scalar(query.order_by(ClassMember.joined_at.desc()).limit(1)) or 4


async def add_child(
    app: Container,
    parent_id: UUID,
    nickname: str,
    birth_year: int,
    relationship: str,
    real_name: str | None,
    pin: str | None,
) -> dict[str, Any]:
    _check_nickname(nickname, real_name)
    pin_hash = await app.security.hash_password(pin) if pin else None
    async with app.sessionmaker.begin() as db:
        child = User(
            role="student",
            nickname=nickname,
            birth_year=birth_year,
            real_name_encrypted=app.security.encrypt(real_name) if real_name else None,
            pin_hash=pin_hash,
        )
        db.add(child)
        await db.flush()
        db.add(Family(parent_id=parent_id, student_id=child.id, relationship=relationship))
        return _child_view(child, set(), [])


async def list_children(app: Container, parent_id: UUID) -> list[dict[str, Any]]:
    async with app.sessionmaker() as db:
        query = select(User).join(Family, Family.student_id == User.id).where(Family.parent_id == parent_id)
        children = list(await db.scalars(query.where(User.status == "active").order_by(User.created_at)))
        out = []
        for child in children:
            classes = await db.scalars(
                select(SchoolClass).join(ClassMember).where(ClassMember.student_id == child.id).order_by(SchoolClass.name)
            )
            deletion = await pending_deletion(db, child.id)
            out.append(_child_view(child, await active_scopes(db, child.id), list(classes), deletion))
        return out


async def list_profiles(app: Container, parent_id: UUID) -> list[dict[str, Any]]:
    """Vừa đủ để bé chọn đúng tên mình; năm sinh, lớp và mục đồng ý chỉ dành cho phụ huynh đã đăng nhập."""
    return [
        {
            **{key: child[key] for key in ("student_id", "nickname", "has_pin")},
            "ready": "app_use" in child["consents_active"] and not child["deletion_due_at"],
        }
        for child in await list_children(app, parent_id)
    ]


def _child_view(
    child: User, scopes: set[str], classes: list[SchoolClass], deletion: DeletionRequest | None = None
) -> dict[str, Any]:
    return {
        "student_id": str(child.id),
        "nickname": child.nickname,
        "birth_year": child.birth_year,
        "has_pin": child.pin_hash is not None,
        "consents_active": sorted(scopes),
        "classes": [{"name": c.name, "invite_code": c.invite_code} for c in classes],
        "deletion_due_at": deletion.due_at.isoformat() if deletion else None,
    }


def _check_nickname(nickname: str, real_name: str | None) -> None:
    """Biệt danh đi vào prompt, TTS và CSV nên không được là tên thật hay chứa thông tin riêng."""

    def plain(text: str) -> str:
        return " ".join(strip_accents(text).lower().split())

    if real_name and plain(nickname) == plain(real_name):
        raise ApiError("VALIDATION_ERROR", {"field": "nickname"}, "Hãy chọn biệt danh khác tên thật.")
    if has_pii(nickname, []) or is_inappropriate(nickname):
        raise ApiError("VALIDATION_ERROR", {"field": "nickname"}, "Biệt danh này chưa phù hợp, hãy chọn biệt danh khác.")


# ---------- Lớp ----------


async def create_class(app: Container, teacher_id: UUID, name: str, grade: int, series: str) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        row = SchoolClass(
            teacher_id=teacher_id,
            name=name,
            grade=grade,
            textbook_series=series,
            invite_code="".join(secrets.choice(_CODE_ALPHABET) for _ in range(6)),
        )
        db.add(row)
        await db.flush()
        return _class_view(row, 0)


async def list_classes(app: Container, teacher_id: UUID) -> list[dict[str, Any]]:
    async with app.sessionmaker() as db:
        rows = await db.scalars(select(SchoolClass).where(SchoolClass.teacher_id == teacher_id).order_by(SchoolClass.name))
        out = []
        for row in list(rows):
            members = await db.scalars(select(ClassMember.student_id).where(ClassMember.class_id == row.id))
            out.append(_class_view(row, len(members.all())))
        return out


async def class_radar(app: Container, teacher_id: UUID, class_id: UUID) -> dict[str, Any]:
    from app.reporting import radar

    async with app.sessionmaker() as db:
        row = await db.get(SchoolClass, class_id)
        if row is None or row.teacher_id != teacher_id:
            raise ApiError("NOT_FOUND")
        return await radar.class_radar(db, row, datetime.now(UTC))


def _class_view(row: SchoolClass, size: int) -> dict[str, Any]:
    return {
        "class_id": str(row.id),
        "name": row.name,
        "grade": row.grade,
        "textbook_series": row.textbook_series,
        "invite_code": row.invite_code,
        "student_count": size,
    }


async def find_class(db: AsyncSession, invite_code: str) -> tuple[SchoolClass, str]:
    """(lớp, tên người nhận hiển thị nguyên văn trong câu xin đồng ý)."""
    row = await db.scalar(select(SchoolClass).where(SchoolClass.invite_code == invite_code.strip().upper()))
    if row is None:
        raise ApiError("NOT_FOUND", {"field": "invite_code"})
    teacher = await db.get_one(User, row.teacher_id)
    return row, f"{teacher.nickname} — Lớp {row.name}"


async def lookup_class(app: Container, invite_code: str) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        row, recipient = await find_class(db, invite_code)
        return {"class_name": row.name, "grade": row.grade, "recipient_name": recipient}


async def join_class(app: Container, parent_id: UUID, student_id: UUID, invite_code: str) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        await require_guardian(db, parent_id, student_id)
        row, recipient = await find_class(db, invite_code)
        stmt = insert(ClassMember).values(class_id=row.id, student_id=student_id).on_conflict_do_nothing()
        await db.execute(stmt)
        return {"class_name": row.name, "recipient_name": recipient}
