"""Góc của Bơ (§11.4.9): Bơ đã học được gì, cấp mấy, có bao nhiêu sao, đang mặc gì."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.engine import rewards
from app.engine.types import CORRECT, Concept, State
from app.models import (
    AiStudent,
    BoItem,
    BoStar,
    Challenge,
    ConceptRow,
    KnowledgeRow,
    KnowledgeUnitRow,
    LearningSession,
    MemoryRow,
    MisconceptionRow,
)
from app.services import knowledge, progress
from app.services.access import require_ready
from app.services.container import Container
from app.services.state import ai_student_for

_REAL = LearningSession.is_demo.is_(False)


async def collect(db: AsyncSession, student_id: UUID, ai_student_id: UUID, session_id: UUID | None = None) -> None:
    """Ghi sao cho những việc đã làm mà chưa có sao. Chạy lại bao nhiêu lần cũng được; sao đã có thì không mất, kể cả khi
    bé bảo Bơ quên phần đó. Phiên trình diễn không có sao."""
    ku_name = func.concat(ConceptRow.code, "/", KnowledgeUnitRow.code)
    learned = await db.scalars(
        select(ku_name)
        .select_from(MemoryRow)
        .join(KnowledgeUnitRow, KnowledgeUnitRow.id == MemoryRow.ku_id)
        .join(ConceptRow, ConceptRow.id == KnowledgeUnitRow.concept_id)
        .join(LearningSession, LearningSession.id == MemoryRow.last_session_id)
        .where(MemoryRow.ai_student_id == ai_student_id, MemoryRow.status == CORRECT, _REAL)
    )
    kept = await db.execute(
        select(ku_name, KnowledgeRow.stability_days)
        .select_from(KnowledgeRow)
        .join(KnowledgeUnitRow, KnowledgeUnitRow.id == KnowledgeRow.ku_id)
        .join(ConceptRow, ConceptRow.id == KnowledgeUnitRow.concept_id)
        .where(KnowledgeRow.ai_student_id == ai_student_id)
    )
    caught = await db.scalars(
        select(func.concat(ConceptRow.code, "/", MisconceptionRow.code))
        .select_from(Challenge)
        .join(LearningSession, LearningSession.id == Challenge.session_id)
        .join(MisconceptionRow, MisconceptionRow.id == Challenge.misconception_id)
        .join(ConceptRow, ConceptRow.id == MisconceptionRow.concept_id)
        .where(LearningSession.student_id == student_id, _REAL, Challenge.caught_level == "caught_and_explained")
    )
    passed_ids = await progress.passed_concepts(db, student_id)
    passed = await db.scalars(select(ConceptRow.code).where(ConceptRow.id.in_(passed_ids)))
    stability = {name: days for name, days in kept}
    due = rewards.stars(set(learned), stability, set(caught), set(passed))
    if due:
        rows = [
            {"ai_student_id": ai_student_id, "reason": reason, "amount": amount, "session_id": session_id}
            for reason, amount in sorted(due.items())
        ]
        await db.execute(insert(BoStar).values(rows).on_conflict_do_nothing())


async def session_stars(db: AsyncSession, s: LearningSession) -> int | None:
    """Buổi này được bao nhiêu sao. Xem lại tổng kết thì vẫn ra đúng số đó. Phiên trình diễn không có sao."""
    if s.is_demo:
        return None
    await collect(db, s.student_id, s.ai_student_id, s.id)
    query = select(func.coalesce(func.sum(BoStar.amount), 0))
    return await db.scalar(query.where(BoStar.ai_student_id == s.ai_student_id, BoStar.session_id == s.id)) or 0


async def wearing(db: AsyncSession, student_id: UUID) -> list[str]:
    query = select(BoItem.item).join(AiStudent, AiStudent.id == BoItem.ai_student_id)
    return sorted(await db.scalars(query.where(AiStudent.student_id == student_id, BoItem.worn)))


async def look(app: Container, student_id: UUID) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        return await _view(app, db, student_id, await _bo(app, db, student_id))


async def buy(app: Container, student_id: UUID, code: str) -> dict[str, Any]:
    """Đổi sao lấy đồ rồi mặc luôn. Bấm hai lần thì lần sau không trừ thêm."""
    item = rewards.ITEMS.get(code)
    if item is None:
        raise ApiError("NOT_FOUND")
    async with app.sessionmaker.begin() as db:
        ai_id = await _bo(app, db, student_id)
        await collect(db, student_id, ai_id)
        if await db.get(BoItem, (ai_id, code)) is None:
            if (left := await _balance(db, ai_id)) < item.price:
                raise ApiError("NOT_ENOUGH_STARS", {"missing": item.price - left})
            db.add(BoItem(ai_student_id=ai_id, item=code, price=item.price, worn=False))
            await db.flush()
            await _wear(db, ai_id, item, True)
        return await _view(app, db, student_id, ai_id)


async def dress(app: Container, student_id: UUID, code: str, worn: bool) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        ai_id = await _bo(app, db, student_id)
        if code not in rewards.ITEMS or await db.get(BoItem, (ai_id, code)) is None:
            raise ApiError("NOT_FOUND")
        await _wear(db, ai_id, rewards.ITEMS[code], worn)
        return await _view(app, db, student_id, ai_id)


async def _bo(app: Container, db: AsyncSession, student_id: UUID) -> UUID:
    """Bơ của bé, đã khóa dòng: hai lần đổi đồ cùng lúc thì lần sau thấy số sao sau lần trước."""
    await require_ready(db, app.settings.policy_version, student_id)
    ai = await ai_student_for(db, student_id)
    await db.get_one(AiStudent, ai.id, with_for_update=True)
    return ai.id


async def _wear(db: AsyncSession, ai_id: UUID, item: rewards.Item, worn: bool) -> None:
    same_slot = [i.code for i in rewards.CATALOG if i.slot == item.slot]
    mine = update(BoItem).where(BoItem.ai_student_id == ai_id).execution_options(synchronize_session=False)
    await db.execute(mine.where(BoItem.item.in_(same_slot)).values(worn=False))
    if worn:
        await db.execute(mine.where(BoItem.item == item.code).values(worn=True))


async def _balance(db: AsyncSession, ai_id: UUID) -> int:
    earned = await db.scalar(select(func.sum(BoStar.amount)).where(BoStar.ai_student_id == ai_id)) or 0
    return earned - (await db.scalar(select(func.sum(BoItem.price)).where(BoItem.ai_student_id == ai_id)) or 0)


async def _view(app: Container, db: AsyncSession, student_id: UUID, ai_id: UUID) -> dict[str, Any]:
    await knowledge.refresh_vectors(app, db, ai_id)
    await knowledge.sync_lessons(app, db, ai_id)
    await collect(db, student_id, ai_id)
    memory = await knowledge.memory_view(db, ai_id)
    passed = await progress.passed_concepts(db, student_id)
    real = (LearningSession.student_id == student_id, _REAL)
    finished = select(func.count()).select_from(LearningSession).where(*real, LearningSession.state == State.SUMMARY)
    caught = select(func.count()).select_from(Challenge).join(LearningSession)
    owned = {row.item: row.worn for row in await db.scalars(select(BoItem).where(BoItem.ai_student_id == ai_id))}
    lessons = await _lessons(app, db, ai_id, passed)
    return {
        "level": progress.bo_level(passed),
        "stars": await _balance(db, ai_id),
        "knowledge": {
            **{key: memory[key] for key in ("total", "sure", "fuzzy", "forgotten")},
            "told": sum(n["source"] == "chat" for n in memory["notes"]),
        },
        "lessons": lessons,
        "counts": {
            "passed": sum(lesson["passed"] for lesson in lessons),
            "caught": await db.scalar(caught.where(*real, Challenge.caught_level == "caught_and_explained")) or 0,
            "sessions": await db.scalar(finished) or 0,
            "reviews": sum(n["reviews"] for n in memory["notes"]),
        },
        "items": [
            {"code": i.code, "slot": i.slot, "price": i.price, "owned": i.code in owned, "worn": owned.get(i.code, False)}
            for i in rewards.CATALOG
        ],
        "earning": {
            "learned": rewards.LEARNED, "kept": rewards.KEPT, "caught": rewards.CAUGHT, "passed": rewards.PASSED,
        },
    }  # fmt: skip


async def _lessons(app: Container, db: AsyncSession, ai_id: UUID, passed: set[UUID]) -> list[dict[str, Any]]:
    query = select(KnowledgeUnitRow.concept_id, func.count()).join(KnowledgeRow, KnowledgeRow.ku_id == KnowledgeUnitRow.id)
    rows = await db.execute(query.where(KnowledgeRow.ai_student_id == ai_id).group_by(KnowledgeUnitRow.concept_id))
    found = {concept_id: n for concept_id, n in rows}
    return by_lesson([await app.content.by_id(i) for i in found.keys() | passed], found, passed)


def by_lesson(concepts: Iterable[Concept], found: Mapping[UUID, int], passed: Collection[UUID]) -> list[dict[str, Any]]:
    """Từng bài Bơ đã học: biết mấy phần trong mấy phần. Bài có nhiều bản nội dung thì gộp làm một, tên theo bản mới nhất."""
    newest_first = sorted(concepts, key=lambda c: [int(x) for x in re.findall(r"\d+", c.content_version)], reverse=True)
    out: dict[str, dict[str, Any]] = {}
    for c in newest_first:
        row = out.setdefault(c.code, {"code": c.code, "name": c.name, "learned": 0, "total": len(c.kus), "passed": False})
        row["learned"] = min(row["total"], row["learned"] + found.get(c.id, 0))
        row["passed"] |= c.id in passed
    order = {c.code: c.order_index for c in reversed(newest_first)}
    return sorted(out.values(), key=lambda row: (order[row["code"]], row["name"]))
