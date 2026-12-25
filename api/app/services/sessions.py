"""Vòng đời phiên học ngoài lượt nói: mở, xem lại, sự kiện nút bấm, quiz, Sổ tay, kết thúc."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cost_logger import Budget, family_spent, voice_row
from app.core.errors import ApiError
from app.engine import quiz_engine as qe
from app.engine import turn_engine as te
from app.engine.stock_lines import misconception_audio_ref
from app.engine.types import CORRECT, NOT_TAUGHT, Concept, MemoryItem, State, Step
from app.models import (
    Challenge,
    ClassMember,
    LearningSession,
    MemoryRow,
    QuizAttempt,
    Report,
    SchoolClass,
    Turn,
)
from app.reporting.reporter import TEMPLATE_VERSION
from app.services import analyzer_worker as worker
from app.services import views
from app.services.access import active_consents, require_consent
from app.services.container import Container
from app.services.state import (
    Snapshot,
    add_bo_turn,
    advance_quiz,
    ai_student_for,
    ensure_idle,
    ensure_open,
    load_memory,
    load_snapshot,
    next_seq,
    now,
    owned_session,
    save_memory,
    view,
)
from app.voice import VoiceError, read_out

RESUME_WINDOW = timedelta(hours=24)
RECENT_SESSIONS = 3
ABSENT = timedelta(minutes=2)  # không có động tĩnh lâu hơn mức này thì coi là bé đã rời máy
AI_LESSONS = {1: "AI-1", 2: "AI-2", 3: "AI-3"}


# ---------- Mở phiên ----------


async def create(
    app: Container,
    student_id: UUID,
    concept_code: str,
    input_mode: str,
    class_invite_code: str | None,
    replace_paused: bool,
    demo: bool,
) -> tuple[dict[str, Any], bool]:
    """Trả (dữ liệu, đã tạo mới)."""
    warnings: list[str] = []
    ended: list[UUID] = []
    async with app.sessionmaker.begin() as db:
        consents = {c.scope: c for c in await active_consents(db, student_id)}
        if "app_use" not in consents:
            raise ApiError("CONSENT_REQUIRED", {"scope": "app_use", "reason": "missing"})
        if consents["app_use"].policy_version != app.settings.policy_version:
            raise ApiError("CONSENT_REQUIRED", {"scope": "app_use", "reason": "policy_updated"})
        if input_mode == "voice_ptt" and "voice_stt" not in consents:
            input_mode = "text"
            warnings.append("VOICE_CONSENT_MISSING")
        concept = await app.content.by_code(concept_code)
        if concept is None:
            raise ApiError("NOT_FOUND", {"concept_code": concept_code})
        ai = await ai_student_for(db, student_id)
        await db.get_one(type(ai), ai.id, with_for_update=True)  # nối tiếp các request mở phiên của cùng một bé

        open_ones = await db.scalars(
            select(LearningSession)
            .where(LearningSession.student_id == student_id, LearningSession.ended_at.is_(None))
            .with_for_update()
        )
        for s in list(open_ones):
            if s.state == State.SUMMARY:
                if s.concept_id == concept.id and not (demo or s.is_demo):  # tải lại trang trước khi xem tổng kết
                    return await describe(db, app, s, warnings=warnings, resumed=True), False
                _close(s, State.SUMMARY, "completed")
            elif s.state == State.PAUSED and s.resume_expires_at and s.resume_expires_at < now():
                _close(s, State.ABORTED, "idle_timeout")
            elif s.is_demo:
                _close(s, State.ABORTED, "abandoned")
            elif s.concept_id == concept.id and not demo:
                if s.state == State.PAUSED:
                    _resume(s)
                elif now() - (s.last_turn_at or s.started_at) > ABSENT:
                    _skip_idle_time(s)  # máy tắt đột ngột: quãng vắng mặt không tính vào 12 phút (S16b)
                s.input_mode = input_mode
                await db.flush()
                return await describe(db, app, s, warnings=warnings, resumed=True), False
            elif replace_paused:
                _close(s, State.ABORTED, "abandoned")
            else:
                code = "PAUSED_CONFLICT" if s.state == State.PAUSED else "SESSION_OPEN_OTHER_CONCEPT"
                raise ApiError(code, await _conflict(db, app, s))
            ended.append(s.id)
        await db.flush()

        first = await db.scalar(
            select(Challenge.id)
            .join(LearningSession, LearningSession.id == Challenge.session_id)
            .where(
                LearningSession.student_id == student_id,
                LearningSession.is_demo.is_(False),
                Challenge.mode == "fake_fact",
            )
            .limit(1)
        )
        lessons = next((t.concepts for t in await app.content.topics() if concept in t.concepts), ())
        # Phiên trình diễn không ôn bài khác: câu hỏi phải giống nhau ở mọi lần tập
        review = None if demo else qe.pick_review(concept, lessons, await load_memory(db, ai.id))
        s = LearningSession(
            student_id=student_id,
            ai_student_id=ai.id,
            concept_id=concept.id,
            review_concept_id=review.id if review else None,
            class_id=await _class_for(db, student_id, class_invite_code, warnings),
            content_version=concept.content_version,
            input_mode=input_mode,
            is_first_challenge=first is None,
        )
        if demo:
            if not app.settings.demo_mode:
                raise ApiError("FEATURE_DISABLED")
            s.is_demo = True
        db.add(s)
        await db.flush()
        await db.refresh(s)
        if demo:
            await _seed_demo(db, s, concept)
        else:
            await add_bo_turn(
                db, s.id, "WARMUP", "PHASE_INTRO", concept.anchor_problem, stock_line_id=f"anchor_{concept.code}"
            )
        result = await describe(db, app, s, warnings=warnings, resumed=False)
    from app.jobs.post_session import create_report

    for session_id in ended:
        app.spawn(create_report(app, session_id), "report")
    return result, True


async def _conflict(db: AsyncSession, app: Container, s: LearningSession) -> dict[str, Any]:
    snap = await load_snapshot(db, app, s)
    details: dict[str, Any] = {
        "session_id": str(s.id),
        "concept_code": snap.concept.code,
        "concept_name": snap.concept.name,
        "truth_card": None,
    }
    # Bé có thể bỏ hẳn bài cũ từ hộp thoại này: câu Bơ nói sai trong bài đó phải được đính chính tại đây
    ch, attempt = snap.challenge_view(), snap.current_attempt
    if s.phase_step in (Step.CHALLENGE_ACTIVE, Step.TRUTH_CARD) and ch and ch.card:
        details["truth_card"] = views.truth_card(ch.card)
    elif s.phase_step in (Step.QUIZ_REPAIR, Step.QUIZ_CARD) and attempt:
        details["truth_card"] = _attempt_card(snap, attempt)
    return details


async def _class_for(db: AsyncSession, student_id: UUID, invite_code: str | None, warnings: list[str]) -> UUID | None:
    if not invite_code:
        return None
    query = (
        select(SchoolClass.id)
        .join(ClassMember, ClassMember.class_id == SchoolClass.id)
        .where(SchoolClass.invite_code == invite_code, ClassMember.student_id == student_id)
    )
    class_id = await db.scalar(query)
    if class_id is None:
        warnings.append("CLASS_NOT_JOINED")
    return class_id


async def _seed_demo(db: AsyncSession, s: LearningSession, concept: Concept) -> None:
    """Phiên sân khấu (§21): đã đạt gate, Bơ vừa nói sai, chờ bé bắt lỗi. Mọi phần của bài về cùng một trạng thái để
    lần tập trước không đổi câu hỏi và lời Bơ giải thích của lần này."""
    fake = min((m for m in concept.misconceptions if m.type == "fake_fact"), key=lambda m: (m.difficulty, m.code))
    memory = await load_memory(db, s.ai_student_id)
    taught = dict(memory)
    for ku in concept.kus:
        known = ku.evidence_type == "rule" or ku.id == fake.ku_id
        taught[ku.id] = MemoryItem(ku.id, CORRECT if known else NOT_TAUGHT, None, None, s.id, 0)
    await save_memory(db, s.ai_student_id, memory, taught, [], None)
    card = concept.card_for_ku(fake.ku_id)
    db.add(
        Challenge(
            session_id=s.id,
            mode="fake_fact",
            misconception_id=fake.id,
            truth_card_id=card.id if card else None,
            announced=True,
        )
    )
    s.state, s.phase_step, s.concept_state = State.CHALLENGE, Step.CHALLENGE_ACTIVE, "CHALLENGED"
    await add_bo_turn(db, s.id, "PHASE_TRANSITION", "FAKE_FACT", fake.statement)


def _resume(s: LearningSession) -> None:
    s.state, s.resume_state, s.resume_expires_at = s.resume_state or State.TEACHING, None, None
    if s.last_turn_at:
        _skip_idle_time(s)
    s.silence_streak = 0


def _skip_idle_time(s: LearningSession) -> None:
    """`started_at` là mốc tính thời gian học: dời đi đúng khoảng nghỉ để buổi học tiếp không bị tính quá 12 phút."""
    s.started_at += now() - (s.last_turn_at or s.started_at)
    s.last_turn_at = now()


def _close(s: LearningSession, state: State, reason: str) -> None:
    s.state, s.phase_step, s.ended_at, s.end_reason = state, Step.NONE, now(), reason


# ---------- Xem lại phiên (mở lại trang, đổi thiết bị) ----------


async def get(app: Container, student_id: UUID, session_id: UUID) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        await require_consent(db, student_id)
        s = await owned_session(db, session_id, student_id)
        return await describe(db, app, s, resumed=False)


async def describe(
    db: AsyncSession, app: Container, s: LearningSession, *, resumed: bool, warnings: list[str] | None = None
) -> dict[str, Any]:
    snap = await load_snapshot(db, app, s)
    concept = snap.concept
    out: dict[str, Any] = {
        "session_id": str(s.id),
        "resumed": resumed,
        "is_demo": s.is_demo,
        "nickname": snap.student.nickname,
        "state": s.state,
        "phase_step": s.phase_step,
        "concept_state": s.concept_state,
        "input_mode": s.input_mode,
        "concept": {"code": concept.code, "name": concept.name},
        "content_version": s.content_version,
        "teaching_turn_budget": s.teaching_turn_budget,
        "teaching_turns": s.teaching_turns,
        "is_first_challenge": s.is_first_challenge,
        "review_concept_code": snap.review_concept.code if snap.review_concept else None,
        "notebook": views.notebook(concept, snap.memory),
        "opening": {
            "text": concept.anchor_problem,
            "audio_ref": f"/audio/anchor/{app.settings.voice_id}/{concept.code}.mp3",
            "widget_suggest": dict(concept.anchor_widget) if concept.anchor_widget else None,
        },
        "bo_lines": await _last_lines(db, app, snap),
        "fake_fact": views.open_false_fact(snap),
        "truth_card": None,
        "can_skip_reinforce": views.can_skip_reinforce(snap),
        "quiz": views.quiz(snap) if snap.attempts else None,
        "summary": None,
        "warnings": warnings or [],
    }
    if s.phase_step == Step.TRUTH_CARD or s.phase_step == Step.REINFORCE:
        challenge = snap.challenge_view()
        if challenge and challenge.card:
            out["truth_card"] = views.truth_card(challenge.card)
    attempt = snap.current_attempt
    if attempt and attempt.card_shown_at and s.phase_step in (Step.QUIZ_CARD, Step.QUIZ_REPAIR):
        out["truth_card"] = _attempt_card(snap, attempt)
    if s.state == State.SUMMARY:
        out["summary"] = await _summary(db, app, snap)
    return out


async def _last_lines(db: AsyncSession, app: Container, snap: Snapshot) -> list[dict[str, Any]]:
    """Những câu Bơ nói gần nhất, để màn hình mở lại không trống."""
    turns = list(
        await db.scalars(
            select(Turn).where(Turn.session_id == snap.session.id).order_by(Turn.seq.desc()).limit(6)
        )
    )  # fmt: skip
    lines: list[dict[str, Any]] = []
    for turn in turns:
        if turn.speaker == "kid":
            break
        if turn.speaker == "bo":
            lines.append({"text": turn.masked_text, "audio_ref": _audio_of(app, snap, turn)})
    return lines[::-1]


def _audio_of(app: Container, snap: Snapshot, turn: Turn) -> str | None:
    if turn.stock_line_id:
        if turn.stock_line_id.startswith("anchor_"):
            return f"/audio/anchor/{app.settings.voice_id}/{snap.concept.code}.mp3"
        try:
            return app.stock.audio_ref(app.stock.get(turn.stock_line_id))
        except KeyError:
            return None
    fake = next((m for m in snap.concept.misconceptions if m.statement == turn.masked_text), None)
    return misconception_audio_ref(fake.code) if fake else None


# ---------- /event ----------


async def handle_event(app: Container, student_id: UUID, session_id: UUID, event: str) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        await require_consent(db, student_id)
        s = await owned_session(db, session_id, student_id, lock=True)
        ensure_open(s)
        ensure_idle(s)
        snap = await load_snapshot(db, app, s)
        attempt = snap.current_attempt
        try:
            out = te.on_event(
                event,
                view(s),
                reinforce_attempts=snap.challenge.reinforce_attempts if snap.challenge else 0,
                repair_status=attempt.repair_status if attempt else "none",
                repair_attempts=attempt.repair_attempts if attempt else 0,
                card_shown=bool(attempt and attempt.card_shown_at),
            )
        except te.InvalidEvent as exc:
            raise ApiError("INVALID_PHASE", {"state": s.state, "phase_step": s.phase_step}) from exc

        s.state, s.phase_step = out.state, out.phase_step
        if out.reinforce_status and snap.challenge:
            snap.challenge.reinforce_status, snap.challenge.resolved_at = out.reinforce_status, now()
        if out.repair_status and attempt:
            attempt.repair_status = out.repair_status
        result: dict[str, Any] = {
            "session_id": str(s.id),
            "next_action": out.next_action,
            "bo_reply": None,
            "truth_card": None,
        }
        if out.show_repair_card and attempt:
            attempt.card_shown_at = now()
            result["truth_card"] = _attempt_card(snap, attempt)
        if out.advance_quiz:
            result["next_action"] = advance_quiz(snap)
        category = out.stock_category or ("quiz_move_on" if out.advance_quiz else None)
        if category:
            result["bo_reply"] = await _stock_reply(db, app, s, category, "QUIZ_REACT" if attempt else "REINFORCE_PROMPT")
        snap.refresh_concept_state()
        await db.flush()
        result |= {"state": s.state, "phase_step": s.phase_step, "remaining_items": snap.remaining_items}
        if snap.attempts:
            result["quiz"] = views.quiz(snap)
        return result


async def _stock_reply(db: AsyncSession, app: Container, s: LearningSession, category: str, action: str) -> dict[str, Any]:
    line = app.stock.pick(category, await next_seq(db, s.id))
    kind = "QUIZ" if s.state == State.QUIZ else "SUMMARY" if s.state == State.SUMMARY else "REINFORCE"
    await add_bo_turn(db, s.id, kind, action, line.text, stock_line_id=line.id)
    return views.spoken(app.stock, line)


def _attempt_card(snap: Snapshot, attempt: QuizAttempt) -> dict[str, Any] | None:
    card = next((c for c in snap.concept_of(attempt).cards if c.id == attempt.truth_card_id), None)
    return views.truth_card(card) if card else None


# ---------- Quiz ----------


async def open_quiz(app: Container, student_id: UUID, session_id: UUID) -> dict[str, Any]:
    # Chấm nốt các lượt đang chờ trước khi khóa ký ức của Bơ vào bài thi
    async with app.sessionmaker() as db:
        await require_consent(db, student_id)
        s = await owned_session(db, session_id, student_id)
        ensure_open(s)
        if s.state != State.QUIZ:
            raise ApiError("INVALID_PHASE", {"state": s.state, "phase_step": s.phase_step})
    await worker.flush(app, session_id)

    async with app.sessionmaker.begin() as db:
        s = await owned_session(db, session_id, student_id, lock=True)
        ensure_open(s)
        snap = await load_snapshot(db, app, s)
        if not snap.attempts:
            snap.attempts = await _create_attempts(db, snap)
            s.phase_step = Step.QUIZ_VERIFY
        return {
            "state": s.state,
            "phase_step": s.phase_step,
            **views.quiz(snap),
        }


async def _create_attempts(db: AsyncSession, snap: Snapshot) -> list[QuizAttempt]:
    s = snap.session
    recent = (
        select(LearningSession.id)
        .where(LearningSession.student_id == s.student_id, LearningSession.id != s.id, LearningSession.is_demo.is_(False))
        .order_by(LearningSession.started_at.desc())
        .limit(RECENT_SESSIONS)
    )
    seen = select(QuizAttempt.quiz_item_id).where(QuizAttempt.session_id.in_(recent))
    recent_items = set() if s.is_demo else set(await db.scalars(seen))
    picked = qe.select_quiz_items(snap.memory, snap.concept, snap.review_concept, recent_items)
    attempts = []
    for position, pick in enumerate(picked, 1):
        concept = snap.review_concept if pick.is_review and snap.review_concept else snap.concept
        item = pick.item
        answer = qe.decide_bo_answer(item, snap.memory, {k.id: k.order_index for k in concept.kus})
        text, source = qe.explain(item, answer, snap.memory)
        card = concept.card_for_ku(answer.ku_id or item.required_ku_ids[0])
        attempts.append(
            QuizAttempt(
                session_id=s.id,
                quiz_item_id=item.id,
                position=position,
                is_review=pick.is_review,
                bo_selected_option_id=answer.option_id,
                correct_option_snapshot=item.correct_option_id,
                content_version_snapshot=concept.content_version,
                bo_is_correct=answer.option_id == item.correct_option_id,
                reason_code=answer.reason_code,
                memory_snapshot_json={
                    str(k): {"status": m.status, "misconception_id": str(m.misconception_id) if m.misconception_id else None}
                    for k in item.required_ku_ids
                    if (m := snap.memory.get(k))
                },
                explanation_text=text,
                explanation_source=source,
                verify_mode=qe.verify_mode(item, answer),
                truth_card_id=card.id if card else None,
                repair_status="none",
                repair_attempts=0,
            )
        )
    db.add_all(attempts)
    await db.flush()
    return attempts


async def verify(app: Container, student_id: UUID, session_id: UUID, item_ref: str, signal: str) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        await require_consent(db, student_id)
        s = await owned_session(db, session_id, student_id, lock=True)
        ensure_open(s)
        ensure_idle(s)
        snap = await load_snapshot(db, app, s)

        def matches(a: QuizAttempt) -> bool:
            return item_ref in (_item_code(snap, a), str(a.quiz_item_id))

        attempt = next((a for a in snap.attempts if matches(a)), None)
        if attempt is None:
            raise ApiError("NOT_FOUND")
        if attempt.verified_at is not None:
            raise ApiError("ALREADY_VERIFIED")
        if s.phase_step != Step.QUIZ_VERIFY or attempt is not snap.current_attempt:
            raise ApiError("INVALID_PHASE", {"state": s.state, "phase_step": s.phase_step})

        if attempt.verify_mode == "teach_now":
            signal = "skipped"  # Bơ không chọn đáp án nào thì không có gì để bé chấm đúng/sai
        v = view(s)
        capped = te.over_cap(v.total_turns, v.elapsed_seconds)
        out = te.after_verify(
            bo_is_correct=attempt.bo_is_correct, mode=attempt.verify_mode, signal=signal, capped=capped
        )  # fmt: skip
        attempt.kid_verification_signal, attempt.verified_at = signal, now()
        attempt.repair_status = out.repair_status
        if out.show_card:
            attempt.card_shown_at = now()
        reply = await _stock_reply(db, app, s, out.stock_category, "QUIZ_REACT")
        step = out.next
        if out.phase_step is None:
            step = advance_quiz(snap)
        else:
            s.phase_step = out.phase_step
        await db.flush()
        return {
            "item_id": item_ref,
            "kid_verification_signal": signal,
            "bo_was_correct": attempt.bo_is_correct,
            "kid_verification_accurate": None if signal == "skipped" else (signal == "correct") == attempt.bo_is_correct,
            "next": step,
            "truth_card": _attempt_card(snap, attempt) if out.show_card else None,
            "bo_reply": reply,
            "remaining_items": snap.remaining_items,
            "state": s.state,
            "phase_step": s.phase_step,
            "item": views.quiz_item(attempt, snap.concept_of(attempt)),
        }


# ---------- Sổ tay ----------


async def forget(app: Container, student_id: UUID, session_id: UUID, ku_ref: str) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        await require_consent(db, student_id)
        s = await owned_session(db, session_id, student_id, lock=True)
        ensure_open(s)
        ensure_idle(s)
        if s.state not in (State.TEACHING, State.SUMMARY):
            raise ApiError("NOTEBOOK_LOCKED")
        snap = await load_snapshot(db, app, s)
        ku = next((k for k in snap.concept.kus if ku_ref in (k.code, str(k.id))), None)
        if ku is None:
            raise ApiError("NOT_FOUND")
        row = await db.scalar(select(MemoryRow).where(MemoryRow.ai_student_id == s.ai_student_id, MemoryRow.ku_id == ku.id))
        if row is not None:
            row.status, row.misconception_id, row.evidence_quote = NOT_TAUGHT, None, None
            row.updated_by, row.updated_at, row.version = "student_notebook_fix", now(), row.version + 1
            row.last_session_id, row.source_turn_seq = s.id, await next_seq(db, s.id)
        line = app.stock.pick("notebook_forgot", await next_seq(db, s.id))
        await add_bo_turn(db, s.id, "NOTEBOOK_FIX", "PHASE_INTRO", line.text, stock_line_id=line.id)
        snap.memory = await load_memory(db, s.ai_student_id)
        snap.refresh_concept_state()
        return {
            "ku_code": ku.code,
            "status": NOT_TAUGHT,
            "display": "chua_hoc",
            "updated_by": "student_notebook_fix",
            "bo_reply": views.spoken(app.stock, line),
            "notebook": views.notebook(snap.concept, snap.memory),
        }


# ---------- Kết thúc ----------


async def end(
    app: Container, session_id: UUID, student_id: UUID, reason: str, quiz_item_id: str | None = None
) -> dict[str, Any]:
    from app.jobs.post_session import HAS_REPORT, create_report

    if reason == "completed":
        async with app.sessionmaker() as db:
            await owned_session(db, session_id, student_id)
        await worker.flush(app, session_id)
    async with app.sessionmaker.begin() as db:
        s = await owned_session(db, session_id, student_id, lock=True)
        snap = await load_snapshot(db, app, s)
        card = None
        if s.ended_at is None:
            if s.state == State.SUMMARY:  # đã xem tổng kết: bấm nút nào để rời đi cũng là học xong
                _close(s, State.SUMMARY, "completed")
            elif reason == "completed":
                raise ApiError("INVALID_PHASE", {"state": s.state, "phase_step": s.phase_step})
            else:
                card = _close_false_fact(snap) or _close_wrong_answer(snap, quiz_item_id)
                if reason == "abandoned":
                    _close(s, State.ABORTED, "abandoned")
                elif s.state != State.PAUSED:
                    s.resume_state, s.state = s.state, State.PAUSED
                    s.resume_expires_at = now() + RESUME_WINDOW
                    s.last_turn_at = now()
        ended = s.ended_at is not None
        report = await db.scalar(select(Report).where(Report.session_id == s.id))
        due = select(LearningSession.id).where(LearningSession.id == s.id, HAS_REPORT)
        if ended and report is None and await db.scalar(due):
            report = Report(
                student_id=s.student_id, session_id=s.id, template_version=TEMPLATE_VERSION, status="queued", content_json={}
            )
            db.add(report)
            await db.flush()
        result = {
            "session_id": str(s.id),
            "state": s.state,
            "truth_card": card,
            "resume_expires_at": s.resume_expires_at.isoformat()
            if s.state == State.PAUSED and s.resume_expires_at
            else None,
            "summary": await _summary(db, app, snap) if s.state == State.SUMMARY else None,
            "report": {"report_id": str(report.id), "status": report.status} if report else None,
        }
    if ended:
        app.spawn(create_report(app, session_id), "report")
    return result


def _close_false_fact(snap: Snapshot) -> dict[str, Any] | None:
    """Bé rời đi khi câu sai của Bơ chưa được đính chính: màn thoát phải hiện Thẻ Sự Thật (S16)."""
    s, challenge = snap.session, snap.challenge_view()
    if s.state == State.PAUSED or not te.leaves_false_fact_open(view(s)) or not (challenge and challenge.card):
        return None
    s.phase_step = Step.TRUTH_CARD
    return views.truth_card(challenge.card)


def _close_wrong_answer(snap: Snapshot, seen_item: str | None) -> dict[str, Any] | None:
    """Như trên, cho câu quiz Bơ làm sai. Câu bé chưa chấm thì chỉ đính chính khi client báo bé đang nhìn câu đó:
    đóng trang nhầm rồi mở lại vẫn được tự chấm."""
    s, a = snap.session, snap.current_attempt
    if s.state != State.QUIZ or a is None or a.bo_is_correct or a.verify_mode != "judge" or a.card_shown_at:
        return None
    if s.phase_step == Step.QUIZ_VERIFY and seen_item == _item_code(snap, a):
        a.kid_verification_signal, a.verified_at = "skipped", now()
    elif s.phase_step != Step.QUIZ_REPAIR:
        return None
    s.phase_step, a.repair_status, a.card_shown_at = Step.QUIZ_CARD, "pending", now()
    return _attempt_card(snap, a)


def _item_code(snap: Snapshot, attempt: QuizAttempt) -> str:
    return next(i.code for i in snap.concept_of(attempt).quiz_items if i.id == attempt.quiz_item_id)


async def _summary(db: AsyncSession, app: Container, snap: Snapshot) -> dict[str, Any]:
    taught = [k for k in snap.concept.kus if k.id in snap.session_memory]
    learned = sum(snap.memory[k.id].status == CORRECT for k in taught)
    fuzzy = [k.title.lower() for k in snap.concept.kus if (m := snap.memory.get(k.id)) is None or m.status != CORRECT]
    # Tên từng phần đã có trong Sổ tay ngay bên dưới, câu này chỉ đếm
    parts = [
        f"Hôm nay Bơ học được {learned} điều bạn nhỏ dạy!" if learned else "Hôm nay Bơ được nghe bạn nhỏ kể nhiều điều hay."
    ]
    if fuzzy:
        parts.append(f"Lần sau bạn nhỏ dạy thêm cho Bơ phần: {fuzzy[0]} nha!")
    line = app.stock.pick("summary_frame", snap.session.total_turns)
    return {
        "text": " ".join(parts),
        "closing": views.spoken(app.stock, line),
        "notebook": views.notebook(snap.concept, snap.memory),
        "ai_lesson": ai_lesson(app, snap),
        "quiz": {"bo_correct": sum(a.bo_is_correct for a in snap.attempts), "total": len(snap.attempts)},
    }


async def read_aloud(app: Container, student_id: UUID, session_id: UUID, line: str) -> bytes:
    """Tiếng cho hai câu ghép riêng từng bé nên không dựng sẵn được: lời Bơ giải thích đáp án và câu tổng kết.
    Chữ lấy từ phiên, không nhận từ client."""
    async with app.sessionmaker() as db:
        await require_consent(db, student_id)
        s = await owned_session(db, session_id, student_id)
        snap = await load_snapshot(db, app, s)
        if line == "summary":
            text: str | None = (await _summary(db, app, snap))["text"]
        else:
            attempt = next((a for a in snap.attempts if _item_code(snap, a) == line), None)
            if attempt is None:
                raise ApiError("NOT_FOUND")
            text = attempt.explanation_text
        family = await worker.family_of(db, student_id)
        budget = Budget(app.settings, float(s.cost_vnd_accum), await family_spent(db, family))
    if not text or not budget.allows("tts", chars=len(text)):  # lời quá hạn lưu thì đã xóa (P15)
        return b""
    try:
        audio, status = await read_out(app.voice, text, app.settings.voice_id), "ok"
    except VoiceError:
        audio, status = b"", "error"
    row = voice_row(app.settings, "tts", app.voice.name, chars=len(text), status=status)
    row.session_id, row.family_id = session_id, family
    async with app.sessionmaker.begin() as db:
        db.add(row)
        spent = LearningSession.cost_vnd_accum + row.cost_vnd
        await db.execute(update(LearningSession).where(LearningSession.id == session_id).values(cost_vnd_accum=spent))
    return audio


def ai_lesson(app: Container, snap: Snapshot) -> dict[str, Any] | None:
    """ "Góc AI hôm nay" (§1.5.4): chọn theo khoảnh khắc có thật trong phiên, không có thì để trống."""
    fixed = any(a.reason_code.startswith("TAUGHT_WRONG") and a.repair_status == "explained" for a in snap.attempts)
    if fixed:
        number = 2
    elif snap.challenge and snap.challenge.mode == "fake_fact":
        number = 1
    elif any(a.kid_verification_accurate for a in snap.attempts):
        number = 3
    else:
        return None
    line = app.stock.pick(f"ai_lesson_{number}", snap.session.total_turns)
    return {"code": AI_LESSONS[number], **views.spoken(app.stock, line)}
