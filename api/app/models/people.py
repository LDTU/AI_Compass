from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, FetchedValue, ForeignKey, LargeBinary, SmallInteger, Text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    role: Mapped[str] = mapped_column(Text)
    nickname: Mapped[str] = mapped_column(Text)
    real_name_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    login_hmac: Mapped[bytes | None] = mapped_column(LargeBinary)
    contact_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    password_hash: Mapped[str | None] = mapped_column(Text)
    pin_hash: Mapped[str | None] = mapped_column(Text)
    birth_year: Mapped[int | None] = mapped_column(SmallInteger)
    school_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True))
    status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class Family(Base):
    __tablename__ = "families"

    parent_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    relationship: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class SchoolClass(Base):
    __tablename__ = "classes"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    teacher_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    school_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True))
    name: Mapped[str] = mapped_column(Text)
    grade: Mapped[int] = mapped_column(SmallInteger)
    textbook_series: Mapped[str] = mapped_column(Text)
    invite_code: Mapped[str] = mapped_column(Text)
    assigned_concept_code: Mapped[str | None] = mapped_column(Text)  # bài đang giao, nằm đầu màn chọn bài của bé
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class ClassMember(Base):
    __tablename__ = "class_members"

    class_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("classes.id"), primary_key=True)
    student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class Consent(Base):
    __tablename__ = "consents"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    user_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    scope: Mapped[str] = mapped_column(Text)
    recipient_teacher_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    recipient_name: Mapped[str | None] = mapped_column(Text)
    child_age_at_consent: Mapped[int] = mapped_column(SmallInteger)
    child_assent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    child_assent_method: Mapped[str | None] = mapped_column(Text)
    child_assent_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parent_consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    policy_version: Mapped[str] = mapped_column(Text)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoke_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class DeletionRequest(Base):
    __tablename__ = "deletion_requests"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True))
    requested_by: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True))
    scope: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)
