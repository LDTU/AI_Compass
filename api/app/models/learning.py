from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Boolean, Computed, DateTime, FetchedValue, ForeignKey, Integer, Numeric, SmallInteger, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AiStudent(Base):
    __tablename__ = "ai_students"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    display_name: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    persona_version: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class LearningSession(Base):
    __tablename__ = "sessions"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    ai_student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("ai_students.id"))
    concept_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("concepts.id"))
    review_concept_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("concepts.id"))
    class_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("classes.id"))
    content_version: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    resume_state: Mapped[str | None] = mapped_column(Text)
    resume_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    phase_step: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    concept_state: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    input_mode: Mapped[str] = mapped_column(Text)
    gate_timeout: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    teaching_turn_budget: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    teaching_turns: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    total_turns: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    off_topic_streak: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    off_topic_total: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    unclear_streak: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    silence_streak: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    is_first_challenge: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    support_json: Mapped[Any] = mapped_column(JSONB(none_as_null=True), server_default=FetchedValue())
    cost_vnd_accum: Mapped[Decimal] = mapped_column(Numeric(10, 2), server_default=FetchedValue())
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    last_turn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    turn_lock_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_reason: Mapped[str | None] = mapped_column(Text)


class Turn(Base):
    __tablename__ = "turns"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    session_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("sessions.id"))
    seq: Mapped[int] = mapped_column(SmallInteger)
    client_turn_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True))
    speaker: Mapped[str] = mapped_column(Text)
    turn_kind: Mapped[str] = mapped_column(Text)
    input_mode: Mapped[str] = mapped_column(Text)
    masked_text: Mapped[str | None] = mapped_column(Text)
    widget_payload_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    stt_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    action: Mapped[str | None] = mapped_column(Text)
    stock_line_id: Mapped[str | None] = mapped_column(Text)
    analyzer_mode: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    eval_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    reply_to_turn_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("turns.id"))
    reply_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    pii_blocked: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class MemoryRow(Base):
    __tablename__ = "student_memory_items"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    ai_student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("ai_students.id"))
    ku_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("knowledge_units.id"))
    status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    misconception_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("misconceptions.id"))
    evidence_quote: Mapped[str | None] = mapped_column(Text)
    source_turn_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("turns.id"))
    updated_by: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    last_session_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("sessions.id"))
    source_turn_seq: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    version: Mapped[int] = mapped_column(Integer, server_default=FetchedValue())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class Challenge(Base):
    __tablename__ = "challenges"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    session_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("sessions.id"))
    mode: Mapped[str] = mapped_column(Text)
    misconception_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("misconceptions.id"))
    truth_card_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("knowledge_cards.id"))
    announced: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    kid_turns_used: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    caught_level: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    reinforce_status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    reinforce_attempts: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    session_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("sessions.id"))
    quiz_item_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("quiz_items.id"))
    position: Mapped[int] = mapped_column(SmallInteger)
    is_review: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    is_retake: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    bo_selected_option_id: Mapped[str] = mapped_column(Text)
    correct_option_snapshot: Mapped[str] = mapped_column(Text)
    content_version_snapshot: Mapped[str] = mapped_column(Text)
    bo_is_correct: Mapped[bool] = mapped_column(Boolean)
    reason_code: Mapped[str] = mapped_column(Text)
    memory_snapshot_json: Mapped[Any] = mapped_column(JSONB(none_as_null=True))
    explanation_text: Mapped[str | None] = mapped_column(Text)
    explanation_source: Mapped[str] = mapped_column(Text)
    kid_verification_signal: Mapped[str | None] = mapped_column(Text)
    kid_verification_accurate: Mapped[bool | None] = mapped_column(Boolean, Computed("generated in DDL", persisted=True))
    verify_mode: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    truth_card_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("knowledge_cards.id"))
    card_shown_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    repair_status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    repair_attempts: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
