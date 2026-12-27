"""Đọc/ghi trạng thái phiên giữa DB và kiểu của engine."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.engine import turn_engine as te
from app.engine.types import (
    Concept,
    Decision,
    Memory,
    MemoryItem,
    Rung,
    SessionView,
    State,
    Step,
    Support,
    taught_this_session,
)
from app.models import AiStudent, Challenge, LearningSession, MemoryRow, QuizAttempt, Turn, User
from app.services.container import Container

LOCK_EXPIRES_S = 30
_CAUGHT_ORDER = ("na", "missed", "suspected_only", "caught_and_explained")


def now() -> datetime:
    return datetime.now(UTC)


def support_of(s: LearningSession) -> Support:
    raw = s.support_json or {}

    def one(key: str) -> UUID | None:
        return UUID(raw[key]) if raw.get(key) else None

    return Support(
        guides={UUID(k) for k in raw.get("guides", [])},
        copied={UUID(k) for k in raw.get("copied", [])},
        ladder={UUID(k): Rung(r["tier"], UUID(r["misc"]), r["card"]) for k, r in raw.get("ladder", {}).items()},
        marked=bool(raw.get("marked")),
        asked=one("asked"),
        review=one("review"),
    )


def save_support(s: LearningSession, support: Support) -> None:
    s.support_json = {
        "guides": sorted(map(str, support.guides)),
        "copied": sorted(map(str, support.copied)),
        "ladder": {
            str(k): {"tier": r.tier, "misc": str(r.misconception_id), "card": r.card_shown}
            for k, r in support.ladder.items()
        },
        "marked": support.marked,
        "asked": str(support.asked) if support.asked else None,
        "review": str(support.review) if support.review else None,
    }


def settle_card(s: LearningSession, ku_id: UUID | None) -> None:
    """Thẻ Sự Thật của KU vừa tới màn hình của bé."""
    support = support_of(s)
    support.settle(ku_id)
    save_support(s, support)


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
        support=support_of(s),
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
            r.ku_id, r.status, r.misconception_id, r.evidence_quote, r.last_session_id, r.source_turn_seq, r.updated_by
        )
        for r in rows
    }  # fmt: skip


async def save_memory(
    db: AsyncSession,
    ai_student_id: UUID,
    before: Memory,
    after: Memory,
    turn_id: UUID | None,
) -> None:
    for ku_id, item in after.items():
        if before.get(ku_id) == item:
            continue
        values = {
            "status": item.status,
            "misconception_id": item.misconception_id,
            "evidence_quote": item.evidence_quote,
            "source_turn_id": turn_id,
            "updated_by": item.updated_by,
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
    def support(self) -> Support:
        return support_of(self.session)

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


async def used_misconceptions(db: AsyncSession, s: LearningSession) -> list[UUID]:
    """Những câu Bơ đã nói sai ở các buổi trước, buổi gần nhất trước. Phiên trình diễn không xét, để lần tập nào cũng
    giống nhau."""
    if s.is_demo:
        return []
    used = await db.scalars(
        select(Challenge.misconception_id)
        .join(LearningSession, LearningSession.id == Challenge.session_id)
        .where(
            LearningSession.student_id == s.student_id,
            LearningSession.id != s.id,
            LearningSession.is_demo.is_(False),
            Challenge.misconception_id.is_not(None),
        )
        .order_by(LearningSession.started_at.desc())
    )
    return list(used)


# ---------- Đưa quyết định của engine vào DB ----------


def note_support(snap: Snapshot, d: Decision, *, card_seen: bool = True) -> None:
    support = snap.support
    if d.rung:
        ku_id, rung = d.rung
        support.ladder[ku_id] = rung
    if d.copied:
        support.copied.add(d.copied)
    if "asked_ku" in d.extra:
        support.asked = d.extra["asked_ku"]
    support.marked = support.marked or d.marked
    support.review = d.review or support.review
    if d.truth_card and card_seen:
        support.settle(d.truth_card.ku_id)
    save_support(snap.session, support)


def apply_decision(db: AsyncSession, snap: Snapshot, d: Decision) -> str | None:
    """Ghi vào các dòng `sessions`, `challenges`, `quiz_attempts`. Trả kết quả của `advance_quiz` nếu có sang câu."""
    s = snap.session
    for name, value in d.counters.items():
        setattr(s, name, value)
    s.gate_timeout = s.gate_timeout or d.gate_timeout
    if d.state is State.PAUSED:
        s.resume_state = s.state
        s.resume_expires_at = now() + timedelta(hours=24)
    s.state, s.phase_step = d.state, d.phase_step
    if d.state is State.SAFETY_PAUSED:
        s.ended_at, s.end_reason = now(), "safety_pause"
    note_support(snap, d)

    if snap.challenge is None and d.state is State.CHALLENGE:
        add_challenge(db, snap, d)
    elif ch := snap.challenge:
        if d.caught_level:
            ch.caught_level = max(ch.caught_level, d.caught_level, key=_CAUGHT_ORDER.index)
        ch.kid_turns_used += d.kid_turn_counted
        ch.reinforce_attempts += d.reinforce_attempted
        if d.reinforce_status:
            ch.reinforce_status, ch.resolved_at = d.reinforce_status, now()

    attempt = snap.current_attempt
    if attempt and d.truth_card and d.phase_step is Step.QUIZ_CARD:
        attempt.card_shown_at = now()
    if attempt and (d.repair_attempted or d.repair_status):
        attempt.repair_attempts = min(2, attempt.repair_attempts + d.repair_attempted)
        attempt.repair_status = d.repair_status or attempt.repair_status
        if d.extra.get("advance_quiz"):
            return advance_quiz(snap)
    return None


def add_challenge(db: AsyncSession, snap: Snapshot, d: Decision) -> None:
    fake = d.fake_fact
    card = snap.concept.card_for_ku(fake.ku_id) if fake else None
    snap.challenge = Challenge(
        session_id=snap.session.id,
        mode="fake_fact" if fake else "hint_review",
        misconception_id=fake.id if fake else None,
        truth_card_id=card.id if card else None,
        announced=d.announced,
        kid_turns_used=0,
        caught_level="na",
        reinforce_status="pending",
        reinforce_attempts=0,
    )
    db.add(snap.challenge)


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
