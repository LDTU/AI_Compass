"""Tài khoản phụ huynh/giáo viên và hồ sơ bé."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.core.security import DEVICE
from app.engine.math_check import strip_accents
from app.engine.safety_guard import has_pii, is_inappropriate
from app.models import (
    AiStudent,
    BoChat,
    ChatMessage,
    ClassMember,
    DeletionRequest,
    Family,
    SafetyEvent,
    SchoolClass,
    User,
)
from app.reporting.reporter import CHAT_NOTICE
from app.services import classes, corner
from app.services.access import active_scopes, pending_deletion, require_guardian
from app.services.container import Container
from app.services.state import now

NOTICE_FOR = timedelta(days=14)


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
    remember: bool = False,
) -> dict[str, Any]:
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
    if ok and user and user.status == "disabled":
        raise ApiError("ACCOUNT_LOCKED")  # chỉ nói khi mật khẩu đúng, để người lạ không dò được tài khoản nào có thật
    if not ok or user is None or user.status != "active":
        raise ApiError("INVALID_CREDENTIALS")
    return _token(app, user, {}, remember)


async def child_login(app: Container, parent_id: UUID, student_id: UUID, pin: str | None) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        child = await require_guardian(db, parent_id, student_id)
        if child.status != "active":
            raise ApiError("NOT_FOUND")
        scopes = await active_scopes(db, student_id, app.settings.policy_version)
        grade = await _grade(db, student_id)
        wears = await corner.wearing(db, student_id)
    if child.pin_hash and not await app.security.verify_password(pin or "", child.pin_hash):
        raise ApiError("INVALID_CREDENTIALS", {"field": "pin"})
    return {**_token(app, child, {"grade": grade, "wears": wears}), "consents_active": sorted(scopes)}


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
        return _child_view(child, relationship, set(), [])


async def edit_child(app: Container, parent_id: UUID, student_id: UUID, changes: dict[str, Any]) -> dict[str, Any]:
    """`changes` chỉ có những mục bố mẹ gửi lên. `real_name` hoặc `pin` là None thì bỏ mục đó."""
    pin_hash = await app.security.hash_password(changes["pin"]) if changes.get("pin") else None
    async with app.sessionmaker.begin() as db:
        child = await require_guardian(db, parent_id, student_id)
        if child.status != "active":
            raise ApiError("NOT_FOUND")
        real_name = changes.get("real_name")
        if "real_name" not in changes and child.real_name_encrypted:
            real_name = app.security.decrypt(child.real_name_encrypted)
        _check_nickname(changes.get("nickname", child.nickname), real_name)
        child.nickname = changes.get("nickname", child.nickname)
        child.birth_year = changes.get("birth_year", child.birth_year)
        if "real_name" in changes:
            child.real_name_encrypted = app.security.encrypt(real_name) if real_name else None
        if "pin" in changes:
            child.pin_hash = pin_hash
        family = await db.get_one(Family, (parent_id, student_id))
        family.relationship = changes.get("relationship", family.relationship)
        await db.flush()
        return await _full_child(app, db, child, family.relationship)


async def list_children(app: Container, parent_id: UUID) -> list[dict[str, Any]]:
    async with app.sessionmaker.begin() as db:
        query = select(User, Family.relationship).join(Family, Family.student_id == User.id)
        rows = await db.execute(
            query.where(Family.parent_id == parent_id, User.status == "active").order_by(User.created_at)
        )
        return [await _full_child(app, db, child, relationship) for child, relationship in rows.all()]


async def _full_child(app: Container, db: AsyncSession, child: User, relationship: str) -> dict[str, Any]:
    scopes = await active_scopes(db, child.id, app.settings.policy_version)
    deletion = await pending_deletion(db, child.id)
    joined = await classes.of_child(db, child.id)
    return _child_view(child, relationship, scopes, joined, deletion, await _chat_notice(db, child.id))


async def _chat_notice(db: AsyncSession, student_id: UUID) -> dict[str, str] | None:
    """Con nói điều đáng lo lúc trò chuyện với Bơ. Trò chuyện không có báo cáo buổi học nên lời báo nằm ở trang gia đình.
    Chỉ `distress_signal`; `abuse_signal` không bao giờ tới đây (§11.7.2)."""
    query = (
        select(SafetyEvent)
        .join(ChatMessage, ChatMessage.id == SafetyEvent.chat_message_id)
        .join(BoChat, BoChat.id == ChatMessage.chat_id)
        .join(AiStudent, AiStudent.id == BoChat.ai_student_id)
        .where(
            AiStudent.student_id == student_id,
            SafetyEvent.level == "L3",
            SafetyEvent.category == "distress_signal",
            SafetyEvent.review_status != "false_positive",
            SafetyEvent.created_at > now() - NOTICE_FOR,
        )
        .order_by(SafetyEvent.created_at.desc())
    )
    events = list(await db.scalars(query))
    for event in events:
        event.notified_at = event.notified_at or now()
    return {**CHAT_NOTICE, "at": events[0].created_at.isoformat()} if events else None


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
    child: User,
    relationship: str,
    scopes: set[str],
    joined: list[dict[str, Any]],
    deletion: DeletionRequest | None = None,
    safety_notice: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "student_id": str(child.id),
        "nickname": child.nickname,
        "birth_year": child.birth_year,
        "relationship": relationship,
        "has_pin": child.pin_hash is not None,
        "has_real_name": child.real_name_encrypted is not None,
        "consents_active": sorted(scopes),
        "classes": joined,
        "deletion_due_at": deletion.due_at.isoformat() if deletion else None,
        "safety_notice": safety_notice,
    }


def _check_nickname(nickname: str, real_name: str | None) -> None:
    """Biệt danh đi vào prompt, TTS và CSV nên không được là tên thật hay chứa thông tin riêng."""

    def plain(text: str) -> str:
        return " ".join(strip_accents(text).lower().split())

    if real_name and plain(nickname) == plain(real_name):
        raise ApiError("VALIDATION_ERROR", {"field": "nickname"}, "Hãy chọn biệt danh khác tên thật.")
    if has_pii(nickname, []) or is_inappropriate(nickname):
        raise ApiError("VALIDATION_ERROR", {"field": "nickname"}, "Biệt danh này chưa phù hợp, hãy chọn biệt danh khác.")
