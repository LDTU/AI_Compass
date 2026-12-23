"""Đọc/ghi trạng thái phiên giữa DB và kiểu của engine."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.engine import turn_engine as te
from app.engine.types import (
    Concept,
    Memory,
    MemoryItem,
    MemoryUpdate,
    SessionView,
    State,
    Step,
    taught_this_session,
)
from app.models import AiStudent, Challenge, LearningSession, MemoryRow, QuizAttempt, Turn, User
from app.services.container import Container

LOCK_EXPIRES_S = 30


def now() -> datetime:
    return datetime.now(UTC)


def view(s: LearningSession) -> SessionView:
    return SessionView(
        id=s.id,
        state=State(s.state),
        phase_step=Step(s.phase_step),
        concept_state=s.concept_state,
        teaching_turns=s.teaching_turns,
        teaching_turn_budget=s.teaching_turn_budget,
        total_turns=s.total_turns,
        off_topic_streak=s.off_topic_streak,
        off_topic_total=s.off_topic_total,
        unclear_streak=s.unclear_streak,
        silence_streak=s.silence_streak,
        is_first_challenge=s.is_first_challenge,
        elapsed_seconds=(now() - s.started_at).total_seconds(),
    )


async def owned_session(db: AsyncSession, session_id: UUID, student_id: UUID, *, lock: bool = False) -> LearningSession:
    query = select(LearningSession).where(LearningSession.id == session_id, LearningSession.student_id == student_id)
    row = await db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise ApiError("NOT_FOUND")
    return row


def ensure_open(s: LearningSession) -> None:
    if s.ended_at is not None or s.state in (State.ABORTED, State.SAFETY_PAUSED):
        raise ApiError("SESSION_ENDED", {"state": s.state})


def ensure_idle(s: LearningSession) -> None:
    """Không cho đổi trạng thái khi một lượt đang xử lý ở request khác."""
    if s.turn_lock_at and (now() - s.turn_lock_at).total_seconds() < LOCK_EXPIRES_S:
        raise ApiError("TURN_IN_PROGRESS")


# ---------- Bộ nhớ của Bơ ----------


async def load_memory(db: AsyncSession, ai_student_id: UUID) -> dict[UUID, MemoryItem]:
    rows = await db.scalars(select(MemoryRow).where(MemoryRow.ai_student_id == ai_student_id))
    return {
        r.ku_id: MemoryItem(
            r.ku_id, r.status, r.misconception_id, r.evidence_quote, r.last_session_id, r.source_turn_seq
        )
        for r in rows
    }  # fmt: skip


async def save_memory(
    db: AsyncSession,
    ai_student_id: UUID,
    before: Memory,
    after: Memory,
    updates: Iterable[MemoryUpdate],
    turn_id: UUID | None,
) -> None:
    sources = {u.ku_id: u.updated_by for u in updates}
    for ku_id, item in after.items():
        if before.get(ku_id) == item:
            continue
        values = {
            "status": item.status,
            "misconception_id": item.misconception_id,
            "evidence_quote": item.evidence_quote,
            "source_turn_id": turn_id,
            "updated_by": sources.get(ku_id, "analyzer"),
            "last_session_id": item.last_session_id,
            "source_turn_seq": item.source_turn_seq,
            "updated_at": now(),
        }
        stmt = insert(MemoryRow).values(ai_student_id=ai_student_id, ku_id=ku_id, **values)
        await db.execute(
            stmt.on_conflict_do_update(
                index_elements=["ai_student_id", "ku_id"], set_={**values, "version": MemoryRow.version + 1}
            )
        )


async def ai_student_for(db: AsyncSession, student_id: UUID) -> AiStudent:
    await db.execute(insert(AiStudent).values(student_id=student_id).on_conflict_do_nothing(index_elements=["student_id"]))
    return (await db.scalars(select(AiStudent).where(AiStudent.student_id == student_id))).one()


# ---------- Ảnh chụp một phiên ----------


@dataclass
class Snapshot:
    session: LearningSession
    student: User
    concept: Concept
    review_concept: Concept | None
    memory: dict[UUID, MemoryItem]
    challenge: Challenge | None
    attempts: list[QuizAttempt]

    @property
    def session_memory(self) -> dict[UUID, MemoryItem]:
        return taught_this_session(self.memory, self.session.id)

    @property
    def current_attempt(self) -> QuizAttempt | None:
        return next((a for a in self.attempts if a.resolved_at is None), None)

    def concept_of(self, attempt: QuizAttempt) -> Concept:
        return self.review_concept if attempt.is_review and self.review_concept else self.concept

    @property
    def active_concept(self) -> Concept:
        """Khái niệm đang nói tới: ở vòng sửa câu ôn thì là khái niệm của câu ôn."""
        attempt = self.current_attempt
        repairing = self.session.phase_step in (Step.QUIZ_REPAIR, Step.QUIZ_CARD)
        return self.concept_of(attempt) if repairing and attempt else self.concept

    @property
    def remaining_items(self) -> int:
        return sum(a.resolved_at is None for a in self.attempts)

    def challenge_view(self) -> te.ChallengeView | None:
        ch = self.challenge
        if ch is None or ch.misconception_id is None:
            return None
        return te.ChallengeView(
            misconception=self.concept.misconception(ch.misconception_id),
            card=next((c for c in self.concept.cards if c.id == ch.truth_card_id), None),
            kid_turns_used=ch.kid_turns_used,
            reinforce_attempts=ch.reinforce_attempts,
            caught_level=ch.caught_level,
        )

    def refresh_concept_state(self) -> None:
        ch = self.challenge
        fake = ch is not None and ch.mode == "fake_fact"
        resolved = fake and self.session.phase_step != Step.CHALLENGE_ACTIVE
        self.session.concept_state = te.concept_state(
            self.concept,
            self.session_memory,
            fake_fact_said=fake,
            challenge_resolved=resolved,
            caught_level=ch.caught_level if ch else "na",
            reinforce_status=ch.reinforce_status if ch else "pending",
        )


async def load_snapshot(db: AsyncSession, app: Container, s: LearningSession) -> Snapshot:
    attempts = await db.scalars(select(QuizAttempt).where(QuizAttempt.session_id == s.id).order_by(QuizAttempt.position))
    return Snapshot(
        session=s,
        student=await db.get_one(User, s.student_id),
        concept=await app.content.by_id(s.concept_id),
        review_concept=await app.content.by_id(s.review_concept_id) if s.review_concept_id else None,
        memory=await load_memory(db, s.ai_student_id),
        challenge=await db.scalar(select(Challenge).where(Challenge.session_id == s.id)),
        attempts=list(attempts),
    )


async def next_seq(db: AsyncSession, session_id: UUID) -> int:
    return (await db.scalar(select(func.coalesce(func.max(Turn.seq), 0)).where(Turn.session_id == session_id)) or 0) + 1


async def add_bo_turn(db: AsyncSession, session_id: UUID, kind: str, action: str, text: str, **kw) -> Turn:
    turn = Turn(
        id=uuid4(),
        session_id=session_id,
        seq=await next_seq(db, session_id),
        speaker=kw.pop("speaker", "bo"),
        turn_kind=kind,
        input_mode="none",
        masked_text=text,
        action=action,
        **kw,
    )
    db.add(turn)
    await db.flush()
    return turn


def advance_quiz(snap: Snapshot) -> str:
    """Khép câu hiện tại, sang câu kế hoặc SUMMARY. Trả `next_item` | `summary`."""
    attempt = snap.current_attempt
    if attempt is not None:
        attempt.resolved_at = now()
    if snap.current_attempt is not None:
        snap.session.phase_step = Step.QUIZ_VERIFY
        return "next_item"
    snap.session.state, snap.session.phase_step = State.SUMMARY, Step.NONE
    return "summary"
