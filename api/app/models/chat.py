from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, FetchedValue, ForeignKey, Integer, SmallInteger, Text, cast
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, deferred, mapped_column
from sqlalchemy.types import UserDefinedType

from app.models.base import Base


class Vector(UserDefinedType):
    """Kiểu `vector` của pgvector. Gửi lên dạng chữ rồi ép kiểu trong SQL, khỏi phải đăng ký codec cho từng kết nối."""

    cache_ok = True

    def __init__(self, dims: int) -> None:
        self.dims = dims

    def get_col_spec(self, **_: Any) -> str:
        return f"vector({self.dims})"

    def bind_processor(self, dialect):
        return lambda value: None if value is None else "[" + ",".join(f"{x:.7g}" for x in value) + "]"

    def bind_expression(self, bindvalue):
        return cast(cast(bindvalue, Text), self)


class KnowledgeRow(Base):
    __tablename__ = "bo_knowledge"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    ai_student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("ai_students.id"))
    source: Mapped[str] = mapped_column(Text)
    ku_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("knowledge_units.id"))
    topic: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    embedding: Mapped[Any] = deferred(mapped_column(Vector(1024)))
    embed_model: Mapped[str] = mapped_column(Text)
    learned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    last_reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    review_count: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())
    stability_days: Mapped[int] = mapped_column(SmallInteger, server_default=FetchedValue())


class BoChat(Base):
    __tablename__ = "bo_chats"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    ai_student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("ai_students.id"))
    standing_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    turn_lock_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class BoStar(Base):
    __tablename__ = "bo_stars"

    ai_student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("ai_students.id"), primary_key=True)
    reason: Mapped[str] = mapped_column(Text, primary_key=True)
    amount: Mapped[int] = mapped_column(SmallInteger)
    session_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("sessions.id"))
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class BoItem(Base):
    __tablename__ = "bo_items"

    ai_student_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("ai_students.id"), primary_key=True)
    item: Mapped[str] = mapped_column(Text, primary_key=True)
    price: Mapped[int] = mapped_column(SmallInteger)
    worn: Mapped[bool] = mapped_column(Boolean, server_default=FetchedValue())
    bought_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, server_default=FetchedValue())
    chat_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), ForeignKey("bo_chats.id"))
    seq: Mapped[int] = mapped_column(Integer)
    client_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True))
    speaker: Mapped[str] = mapped_column(Text)
    input_mode: Mapped[str] = mapped_column(Text, server_default=FetchedValue())
    masked_text: Mapped[str | None] = mapped_column(Text)
    intent: Mapped[str | None] = mapped_column(Text)
    knowledge_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("bo_knowledge.id"))
    truth_card_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), ForeignKey("knowledge_cards.id"))
    reply_json: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
