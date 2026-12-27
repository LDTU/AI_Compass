from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, FetchedValue, ForeignKey, SmallInteger, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    subject_code: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    grade: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    code: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    textbook_series: Mapped[str] = mapped_column(Text)
    content_version: Mapped[str] = mapped_column(Text)
    school_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True))
    source_draft_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True))
    content_sha256: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    is_draft: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())


class ConceptRow(Base):
    __tablename__ = "concepts"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    topic_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("topics.id"))
    code: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    order_index: Mapped[int] = mapped_column(SmallInteger)
    prerequisite_concept_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("concepts.id"))
    anchor_problem: Mapped[str] = mapped_column(Text)
    anchor_widget_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))


class KnowledgeUnitRow(Base):
    __tablename__ = "knowledge_units"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    concept_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("concepts.id"))
    code: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    goal: Mapped[str | None] = mapped_column(Text)
    evidence_type: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    naive_prompt: Mapped[str] = mapped_column(Text)
    hint_text: Mapped[str] = mapped_column(Text)
    parent_prompt: Mapped[str | None] = mapped_column(Text)
    claim_kinds_json: Mapped[Any] = mapped_column(JSONB(none_as_null=True), server_default=FetchedValue())
    rule_builder_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    is_core: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    order_index: Mapped[int] = mapped_column(SmallInteger)


class MisconceptionRow(Base):
    __tablename__ = "misconceptions"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    concept_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("concepts.id"))
    ku_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("knowledge_units.id"))
    code: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(Text)
    statement: Mapped[str] = mapped_column(Text)
    detector_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    difficulty: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    ladder_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    work_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))


class KnowledgeCardRow(Base):
    __tablename__ = "knowledge_cards"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    concept_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("concepts.id"))
    ku_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("knowledge_units.id"))
    code: Mapped[str] = mapped_column(Text)
    rule_text: Mapped[str] = mapped_column(Text)
    example_text: Mapped[str] = mapped_column(Text)
    common_trap: Mapped[str | None] = mapped_column(Text)
    source_ref: Mapped[str] = mapped_column(Text)
    reinforce_widget_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    secret_words_json: Mapped[Any] = mapped_column(JSONB(none_as_null=True), server_default=FetchedValue())
    tts_audio_key: Mapped[str | None] = mapped_column(Text)


class QuizItemRow(Base):
    __tablename__ = "quiz_items"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    concept_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("concepts.id"))
    code: Mapped[str] = mapped_column(Text)
    question_text: Mapped[str] = mapped_column(Text)
    required_ku_ids_json: Mapped[Any] = mapped_column(JSONB(none_as_null=True))
    options_json: Mapped[Any] = mapped_column(JSONB(none_as_null=True))
    correct_option_id: Mapped[str] = mapped_column(Text)
    not_taught_option_id: Mapped[str | None] = mapped_column(Text)
    fallback_wrong_option_id: Mapped[str | None] = mapped_column(Text)
    difficulty: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
