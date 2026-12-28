from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, Boolean, DateTime, FetchedValue, ForeignKey, Identity, Integer, Numeric, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SafetyEvent(Base):
    __tablename__ = "safety_events"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    session_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("sessions.id"))
    turn_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("turns.id"))
    chat_message_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("chat_messages.id"))
    stage: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    matched_rule: Mapped[str] = mapped_column(Text)
    action_taken: Mapped[str] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    reviewer_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    session_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("sessions.id"))
    template_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    content_json: Mapped[Any] = mapped_column(JSONB(none_as_null=True))
    shared_with_teacher_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class LlmUsage(Base):
    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    family_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True))
    session_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("sessions.id"))
    turn_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("turns.id"))
    component: Mapped[str] = mapped_column(Text)
    call_mode: Mapped[str] = mapped_column(Text)
    model_or_provider: Mapped[str] = mapped_column(Text)
    tokens_in: Mapped[int] = mapped_column(Integer, server_default=FetchedValue())
    tokens_out: Mapped[int] = mapped_column(Integer, server_default=FetchedValue())
    audio_ms: Mapped[int | None] = mapped_column(Integer)
    tts_chars: Mapped[int | None] = mapped_column(Integer)
    cache_hit: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    request_status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    cost_vnd: Mapped[Decimal] = mapped_column(Numeric(10, 2), server_default=FetchedValue())
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value_json: Mapped[Any] = mapped_column(JSONB)
    updated_by: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
