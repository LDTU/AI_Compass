from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, FetchedValue, ForeignKey, LargeBinary, SmallInteger, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, deferred, mapped_column

from app.models.base import Base


class SourceDocument(Base):
    __tablename__ = "source_documents"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    teacher_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    file_name: Mapped[str] = mapped_column(Text)
    grade: Mapped[int] = mapped_column(SmallInteger)
    textbook_series: Mapped[str] = mapped_column(Text)
    page_count: Mapped[int] = mapped_column(SmallInteger)
    pages_json: Mapped[Any] = deferred(mapped_column(JSONB(none_as_null=True)))
    lessons_json: Mapped[Any] = mapped_column(JSONB(none_as_null=True))
    pdf: Mapped[bytes] = deferred(mapped_column(LargeBinary))  # vài chục MB: chỉ đọc khi cần
    rights_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class ContentDraft(Base):
    __tablename__ = "content_drafts"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    document_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("source_documents.id"))
    teacher_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    grade: Mapped[int] = mapped_column(SmallInteger)
    textbook_series: Mapped[str] = mapped_column(Text)
    source_label: Mapped[str] = mapped_column(Text)
    page_from: Mapped[int] = mapped_column(SmallInteger)
    page_to: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    audit_status: Mapped[str | None] = mapped_column(Text)
    draft_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    audit_report_json: Mapped[Any] = mapped_column(JSONB(none_as_null=True), server_default=FetchedValue())
    review_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    refusal_code: Mapped[str | None] = mapped_column(Text)
    refusal_note: Mapped[str | None] = mapped_column(Text)
    ai_version: Mapped[str | None] = mapped_column(Text)
    request_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_topic_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("topics.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class DraftReport(Base):
    __tablename__ = "draft_reports"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    draft_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("content_drafts.id"))
    teacher_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("users.id"))
    part: Mapped[int] = mapped_column(SmallInteger)
    kind: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    snapshot_json: Mapped[Any] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
