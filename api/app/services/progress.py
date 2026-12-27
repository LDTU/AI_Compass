"""Bơ thi đỗ bài nào, lên cấp mấy (§11.4.8). Suy ra từ các bài thi đã làm, không lưu thêm cột nào."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.engine import quiz_engine as qe
from app.engine.types import QuizItem, State
from app.models import LearningSession, QuizAttempt
from app.services.state import Snapshot


def still_wrong(attempts: Sequence[QuizAttempt]) -> list[QuizAttempt]:
    """Câu vòng đầu Bơ làm sai mà thi lại chưa đúng. Câu và lần thi lại của nó dùng chung một thẻ."""
    recovered = {a.truth_card_id for a in attempts if a.is_retake and a.bo_is_correct}
    return [a for a in attempts if not (a.is_retake or a.bo_is_correct or a.truth_card_id in recovered)]


def passed(attempts: Sequence[QuizAttempt]) -> bool:
    """Câu ôn bài cũ không tính: Bơ thi bài hôm nay."""
    own = [a for a in attempts if not a.is_review]
    return bool(own) and not still_wrong(own)


async def passed_concepts(db: AsyncSession, student_id: UUID, *, before: UUID | None = None) -> set[UUID]:
    """Bài Bơ đã thi đỗ ít nhất một lần. Đỗ rồi thì không mất: Bơ không bao giờ tụt cấp."""
    rows = await db.execute(
        select(QuizAttempt, LearningSession.concept_id)
        .join(LearningSession, LearningSession.id == QuizAttempt.session_id)
        .where(
            LearningSession.student_id == student_id,
            LearningSession.id != before,
            LearningSession.is_demo.is_(False),
            LearningSession.state == State.SUMMARY,
        )
    )
    exams: dict[tuple[UUID, UUID], list[QuizAttempt]] = defaultdict(list)
    for attempt, concept_id in rows:
        exams[(attempt.session_id, concept_id)].append(attempt)
    return {concept_id for (_, concept_id), attempts in exams.items() if passed(attempts)}


def bo_level(concepts_passed: set[UUID]) -> int:
    return 1 + len(concepts_passed)


def retake_items(snap: Snapshot) -> list[tuple[QuizAttempt, QuizItem]]:
    """(câu làm sai, câu thi lại). Một buổi chỉ thi lại một vòng, và chỉ những phần bé đã dạy lại cho đúng."""
    if any(a.is_retake for a in snap.attempts):
        return []
    used, out = {a.quiz_item_id for a in snap.attempts}, []
    for a in still_wrong(snap.attempts):
        concept = snap.concept_of(a)
        ku_id = next((c.ku_id for c in concept.cards if c.id == a.truth_card_id), None)
        if item := qe.retake_item(snap.memory, concept, ku_id, used):
            used.add(item.id)
            out.append((a, item))
    return out[: qe.MAX_RETAKE]
