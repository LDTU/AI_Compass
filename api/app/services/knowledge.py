"""Kho tri thức của Bơ (§11.10.2): mỗi dòng một điều ngắn gọn kèm vector, ngày học và ngày ôn gần nhất.

Hai đường vào: bài học (KU bé đã dạy đúng, ghi bằng chữ của bài đã soạn) và trò chuyện (điều bé kể, đã che thông tin
riêng). Kho này không đụng tới `student_memory_items`: nói chuyện với Bơ không mở gate, không đổi bài thi và báo cáo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.embedder import Embedder
from app.engine import recall
from app.engine.bo_chat import TOP_K, NewFact, Note
from app.engine.math_check import normalize, strip_accents
from app.engine.types import CORRECT, Concept, KnowledgeCard, KnowledgeUnit
from app.models import KnowledgeRow, KnowledgeUnitRow, MemoryRow
from app.services.container import Container
from app.services.state import now

MAX_NOTES = 300  # quá số này thì bỏ điều bé kể mà lâu chưa ôn nhất
_WORDS_WEIGHT = 0.3  # câu không dấu: trùng từ hiếm được cộng tới chừng này
_SAME = 0.955  # đo với bge-m3: hai điều khác nghĩa giống nhau tới 0,943 (cộng / trừ hai phân số cùng mẫu)


def searchable(topic: str, content: str) -> str:
    return f"{topic}. {content}" if topic.lower() not in content.lower() else content


@dataclass(frozen=True)
class LessonPart:
    """Phần nội dung bài học đứng sau một ghi chú."""

    concept: Concept
    ku: KnowledgeUnit
    card: KnowledgeCard | None

    @property
    def wrong(self) -> str | None:
        """Câu Bơ nói khi nhớ nhầm. Chỉ dùng khi có thẻ của đúng phần này để đính chính."""
        if self.card is None or self.card.ku_id != self.ku.id:
            return None
        mine = [m for m in self.concept.misconceptions if m.ku_id == self.ku.id]
        return next((m.statement for m in mine if m.type == "misunderstanding"), None)


async def lesson_part(app: Container, db: AsyncSession, ku_id: UUID) -> LessonPart | None:
    concept_id = await db.scalar(select(KnowledgeUnitRow.concept_id).where(KnowledgeUnitRow.id == ku_id))
    if concept_id is None:
        return None
    concept = await app.content.by_id(concept_id)
    ku = concept.ku(ku_id)
    return LessonPart(concept, ku, concept.card_for_ku(ku_id)) if ku else None


async def sync_lessons(app: Container, db: AsyncSession, ai_student_id: UUID) -> int:
    """Chép những phần bé đã dạy đúng vào kho, bỏ phần Bơ không còn hiểu đúng. Chạy lại bao nhiêu lần cũng được."""
    query = select(MemoryRow.ku_id, MemoryRow.status, MemoryRow.updated_at, KnowledgeUnitRow)
    rows = (
        await db.execute(
            query.join(KnowledgeUnitRow, KnowledgeUnitRow.id == MemoryRow.ku_id)
            .where(MemoryRow.ai_student_id == ai_student_id)
            .order_by(MemoryRow.updated_at)
        )
    ).all()
    notes = await db.execute(
        select(KnowledgeRow, KnowledgeUnitRow.code)
        .join(KnowledgeUnitRow, KnowledgeUnitRow.id == KnowledgeRow.ku_id)
        .where(KnowledgeRow.ai_student_id == ai_student_id)
    )
    known = {code: note for note, code in notes}
    added = 0
    for ku_id, status, updated_at, ku in rows:
        note = known.get(ku.code)  # bài ra bản mới thì KU có id khác, `code` giữ nguyên
        if status != CORRECT:
            if note is not None and note.ku_id == ku_id:
                await db.delete(note)
                del known[ku.code]
            continue
        if note is None:
            content = (ku.goal or ku.title).rstrip(".")
            db.add(
                note := KnowledgeRow(
                    ai_student_id=ai_student_id, source="lesson", ku_id=ku_id, topic=ku.title, content=content,
                    status="verified", embedding=await app.embedder.embed(searchable(ku.title, content)),
                    embed_model=app.embedder.name, learned_at=updated_at, last_reviewed_at=updated_at,
                    stability_days=recall.FIRST_DAYS, review_count=0,
                )
            )  # fmt: skip
            known[ku.code] = note
            added += 1
        elif updated_at > note.last_reviewed_at:  # học lại bài này
            mark_reviewed(note, updated_at)
            note.ku_id = ku_id
    await db.flush()
    return added


def mark_reviewed(note: KnowledgeRow, at: datetime) -> None:
    days = recall.days_between(note.last_reviewed_at, at)
    note.stability_days = recall.after_review(days, note.stability_days)
    note.last_reviewed_at = at
    note.review_count = min(30_000, note.review_count + 1)


async def refresh_vectors(app: Container, db: AsyncSession, ai_student_id: UUID) -> None:
    """Đổi model embedding thì vector cũ và mới không so được với nhau: tính lại."""
    stale = await db.scalars(
        select(KnowledgeRow).where(
            KnowledgeRow.ai_student_id == ai_student_id, KnowledgeRow.embed_model != app.embedder.name
        )
    )
    for note in stale:
        note.embedding = await app.embedder.embed(searchable(note.topic, note.content))
        note.embed_model = app.embedder.name


def _tokens(said: str) -> set[str]:
    """Từ không dấu, phân số đã về dạng số: "một phần ba" và "1/3" là một."""
    return set(re.findall(r"\w+", strip_accents(normalize(said)[0]).lower()))


async def search(db: AsyncSession, embedder: Embedder, ai_student_id: UUID, said: str) -> list[tuple[KnowledgeRow, float]]:
    """Top-k gần nghĩa nhất. Câu không dấu thì model đọc kém hẳn, nên xếp lại có cộng điểm trùng từ. Số đo ở §11.10.2."""
    vector = await embedder.embed(said)
    literal = "[" + ",".join(f"{x:.7g}" for x in vector) + "]"
    accented = strip_accents(said) != said
    near = (
        await db.execute(
            text(
                "SELECT id, 1 - (embedding <=> CAST(CAST(:q AS text) AS vector)) AS score FROM bo_knowledge "
                "WHERE ai_student_id = :owner AND embed_model = :model "
                "ORDER BY embedding <=> CAST(CAST(:q AS text) AS vector) LIMIT :n"
            ),
            {"q": literal, "owner": ai_student_id, "model": embedder.name, "n": TOP_K if accented else 2 * MAX_NOTES},
        )
    ).all()
    rows = {r.id: r for r in await db.scalars(select(KnowledgeRow).where(KnowledgeRow.id.in_([i for i, _ in near])))}
    if accented:
        return [(rows[i], score) for i, score in near]
    wanted = _tokens(said)
    words = {i: _tokens(searchable(rows[i].topic, rows[i].content)) for i, _ in near}
    rare = {w: 1 / sum(w in found for found in words.values()) for w in wanted if any(w in f for f in words.values())}
    total = sum(rare.values()) or 1

    def rank(pair) -> float:
        note_id, score = pair
        return score + _WORDS_WEIGHT * sum(v for w, v in rare.items() if w in words[note_id]) / total

    return [(rows[i], score) for i, score in sorted(near, key=rank, reverse=True)[:TOP_K]]


async def add_fact(
    db: AsyncSession, embedder: Embedder, ai_student_id: UUID, fact: NewFact, known: list[tuple[KnowledgeRow, float]]
) -> KnowledgeRow:
    """Ghi điều bé vừa kể. Trùng với điều đã có thì tính là ôn lại, không ghi thành hai dòng."""
    at = now()
    vector = await embedder.embed(searchable(fact.topic, fact.content))
    if fact.replaces and (old := await db.get(KnowledgeRow, fact.replaces)):
        old.topic, old.content, old.status = fact.topic, fact.content, fact.status
        old.embedding, old.embed_model = vector, embedder.name
        old.learned_at = at
        mark_reviewed(old, at)
        return old
    same = (n.id for n, score in known if _same(n.content, fact.content, score))
    if (twin_id := next(same, None)) and (twin := await db.get(KnowledgeRow, twin_id)):
        mark_reviewed(twin, at)
        return twin
    db.add(
        note := KnowledgeRow(
            ai_student_id=ai_student_id, source="chat", topic=fact.topic, content=fact.content, status=fact.status,
            embedding=vector, embed_model=embedder.name, learned_at=at, last_reviewed_at=at,
            stability_days=recall.FIRST_DAYS, review_count=0,
        )
    )  # fmt: skip
    await db.flush()
    await _trim(db, ai_student_id)
    return note


def _same(a: str, b: str, score: float) -> bool:
    if strip_accents(a).lower() == strip_accents(b).lower():
        return True
    return score >= _SAME and re.findall(r"\d+", a) == re.findall(r"\d+", b)


async def _trim(db: AsyncSession, ai_student_id: UUID) -> None:
    keep = (
        select(KnowledgeRow.id)
        .where(KnowledgeRow.ai_student_id == ai_student_id, KnowledgeRow.source == "chat")
        .order_by(KnowledgeRow.last_reviewed_at.desc())
        .limit(MAX_NOTES)
    )
    owned = KnowledgeRow.ai_student_id == ai_student_id
    await db.execute(delete(KnowledgeRow).where(owned, KnowledgeRow.source == "chat", KnowledgeRow.id.not_in(keep)))


async def to_note(app: Container, db: AsyncSession, row: KnowledgeRow, at: datetime | None = None) -> Note:
    days = recall.days_between(row.last_reviewed_at, at or now())
    part = await lesson_part(app, db, row.ku_id) if row.ku_id else None
    return Note(
        id=row.id, topic=row.topic, content=row.content, status=row.status, days=days,
        level=recall.level(days, row.stability_days), learned_on=row.learned_at.astimezone(recall.VN).date(),
        ku_id=row.ku_id if part and part.card else None, wrong=part.wrong if part else None,
    )  # fmt: skip


def view(row: KnowledgeRow, at: datetime) -> dict[str, Any]:
    days = recall.days_between(row.last_reviewed_at, at)
    return {
        "id": str(row.id),
        "source": row.source,
        "topic": row.topic,
        "content": row.content,
        "status": row.status,
        "level": recall.level(days, row.stability_days),
        "strength": recall.strength(days, row.stability_days),
        "days": days,
        "learned_on": row.learned_at.astimezone(recall.VN).date().isoformat(),
        "reviews": row.review_count,
    }


async def memory_view(db: AsyncSession, ai_student_id: UUID) -> dict[str, Any]:
    """Bơ thuộc bài tới đâu: điều sắp quên đứng trước, kèm số ngày chưa ôn."""
    at = now()
    rows = await db.scalars(select(KnowledgeRow).where(KnowledgeRow.ai_student_id == ai_student_id))
    notes = sorted((view(r, at) for r in rows), key=lambda n: (n["strength"], n["topic"]))
    levels = [n["level"] for n in notes]
    return {
        "notes": notes,
        "total": len(notes),
        "sure": levels.count(recall.SURE),
        "fuzzy": levels.count(recall.FUZZY),
        "forgotten": levels.count(recall.FORGOTTEN),
        "longest_days": max((n["days"] for n in notes), default=0),
        "idle_days": min((n["days"] for n in notes), default=0),
    }
