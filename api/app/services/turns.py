"""Một lượt nói: audio/chữ/Widget → kiểm toán học → lọc an toàn → engine → Bơ trả lời qua SSE.

Trạng thái được đọc trong một transaction ngắn, gọi LLM khi không giữ kết nối, rồi ghi tất cả trong một
transaction. `sessions.turn_lock_at` bảo đảm mỗi phiên chỉ có một lượt đang chạy.
"""

from __future__ import annotations

import asyncio
import base64
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update

from app.core import logging as log
from app.core.cost_logger import Budget, family_spent, llm_row, voice_row
from app.core.errors import ApiError
from app.core.llm_client import LLMError, LLMUsage
from app.engine import turn_engine as te
from app.engine.analyzer import TurnAnalysis, TurnToAnalyze, analyze
from app.engine.bo_speaker import OutputChecker, speak
from app.engine.contexts import SpeakerContext
from app.engine.evidence import analyzer_updates, apply_updates, math_updates, quote_of
from app.engine.math_check import Claim, extract_claims, normalize, reading_of
from app.engine.safety_guard import GuardResult, SessionSecrets, redact
from app.engine.types import CORRECT, Decision, Line, RepairView, State, Step, taught_this_session
from app.models import Challenge, Family, LearningSession, LlmUsage, SafetyEvent, Turn, User
from app.services import analyzer_worker as worker
from app.services import views
from app.services.access import active_scopes
from app.services.container import Container
from app.services.state import (
    LOCK_EXPIRES_S,
    Snapshot,
    add_bo_turn,
    advance_quiz,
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

MAX_AUDIO_BYTES = 1_000_000
MIN_AUDIO_MS, MAX_AUDIO_MS = 400, 15_500
STT_TIMEOUT_S = 6.0
SPEAKER_TIMEOUT_S = 4.0
SPEAKER_ACTIONS = {"ASK_NAIVE", "ASK_EXAMPLE"}
_CAUGHT_ORDER = ["na", "missed", "suspected_only", "caught_and_explained"]
_RESTATING = {Step.REINFORCE: "reinforce", Step.QUIZ_REPAIR: "quiz_repair"}


@dataclass
class TurnInput:
    client_turn_id: UUID
    kind: str  # utterance | widget | silence
    text: str | None = None
    widget: tuple[int, int] | None = None  # (shaded, parts)
    audio: bytes | None = None
    mime: str = ""
    duration_ms: int = 0

    @property
    def input_mode(self) -> str:
        if self.kind != "utterance":
            return self.kind
        return "voice_ptt" if self.audio is not None else "text"


Event = tuple[str, dict[str, Any]]


async def open_turn(app: Container, student_id: UUID, session_id: UUID, turn: TurnInput) -> AsyncIterator[Event]:
    """Kiểm điều kiện (ném ApiError trước khi mở stream) rồi trả về luồng sự kiện."""
    async with app.sessionmaker.begin() as db:
        # Khóa dòng phiên: lượt trước đang ghi thì chờ nó xong rồi mới đọc trạng thái, không quyết định trên bước cũ
        s = await owned_session(db, session_id, student_id, lock=True)
        scopes = await active_scopes(db, student_id)
        for scope in ["app_use", *(["voice_stt"] if turn.audio is not None else [])]:
            if scope not in scopes:
                raise ApiError("CONSENT_REQUIRED", {"scope": scope, "reason": "missing"})
        replay = await db.scalar(
            select(Turn).where(Turn.session_id == session_id, Turn.client_turn_id == turn.client_turn_id)
        )
        if replay is not None:
            return _replay(replay.reply_json or {})
        ensure_open(s)
        if (s.state, s.phase_step) not in te.TURN_STEPS:
            raise ApiError("INVALID_PHASE", {"state": s.state, "phase_step": s.phase_step})
        locked_at = now()
        expired = locked_at - timedelta(seconds=LOCK_EXPIRES_S)
        claimed = await db.execute(
            update(LearningSession)
            .where(
                LearningSession.id == session_id,
                or_(LearningSession.turn_lock_at.is_(None), LearningSession.turn_lock_at < expired),
            )
            .values(turn_lock_at=locked_at)
        )
        if claimed.rowcount != 1:
            raise ApiError("TURN_IN_PROGRESS")

    queue: asyncio.Queue[Event | None] = asyncio.Queue()
    # Chạy ở task riêng: bé tắt màn hình giữa chừng thì lượt vẫn được ghi trọn vẹn
    app.spawn(_run(app, session_id, turn, queue, locked_at), "turn")
    return _drain(queue)


async def _replay(reply: dict[str, Any]) -> AsyncIterator[Event]:
    for name, data in reply.get("events", []):
        yield name, data


async def _drain(queue: asyncio.Queue[Event | None]) -> AsyncIterator[Event]:
    while (event := await queue.get()) is not None:
        yield event


async def _run(
    app: Container, session_id: UUID, turn: TurnInput, queue: asyncio.Queue[Event | None], locked_at: datetime
) -> None:
    try:
        await _Processor(app, session_id, turn, queue, locked_at).run()
    except Exception as exc:
        if isinstance(exc, ApiError):
            code = exc.code
        else:
            log.exception("turn_failed", session_id=session_id)
            code = "PROVIDER_UNAVAILABLE" if isinstance(exc, VoiceError) else "INTERNAL"
        line = app.stock.pick("error_sorry", turn.client_turn_id.int)
        await queue.put(("error", {"code": code, "message": line.text, "retryable": True}))
        async with app.sessionmaker.begin() as db:
            mine = (LearningSession.id == session_id, LearningSession.turn_lock_at == locked_at)
            await db.execute(update(LearningSession).where(*mine).values(turn_lock_at=None))
    finally:
        await queue.put(None)


@dataclass
class _Processor:
    app: Container
    session_id: UUID
    turn: TurnInput
    queue: asyncio.Queue[Event | None]
    locked_at: datetime
    started: float = field(default_factory=time.monotonic)
    turn_id: UUID = field(default_factory=uuid4)
    usage: list[LlmUsage] = field(default_factory=list)
    safety: list[SafetyEvent] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    safety_noted: bool = False
    spoken: list[dict[str, Any]] = field(default_factory=list)  # câu Bơ đã phát, để ghi `turns`

    async def emit(self, name: str, data: dict[str, Any], *, keep: bool = True) -> None:
        if keep:
            self.events.append((name, data))
        await self.queue.put((name, data))

    async def run(self) -> None:
        app = self.app
        async with app.sessionmaker() as db:
            s = await db.get_one(LearningSession, self.session_id)
            if (s.state, s.phase_step) not in te.TURN_STEPS:  # bé vừa bấm nghỉ ngay sau khi gửi
                raise ApiError("INVALID_PHASE")
            snap = await load_snapshot(db, app, s)
            self.family_id = await worker.family_of(db, s.student_id)
            self.budget = Budget(app.settings, float(s.cost_vnd_accum), await family_spent(db, self.family_id))
            self.names = await _real_names(db, app, snap.student)
            history = await _history(db, s)

        raw, confidence = await self._listen()
        guard = redact(raw, SessionSecrets(self.names)) if raw else GuardResult("")
        kid, claims = self._kid_turn(raw, confidence, guard, history.last_widget)
        if self.turn.kind == "utterance":
            fractions = [] if guard.pii_hits else [str(f) for f in normalize(raw)[1]]
            await self.emit(
                "transcript",
                {
                    "turn_id": str(self.turn_id),
                    "masked_text": guard.masked_text,
                    "normalized_fractions": fractions,
                    "stt_confidence": confidence,
                },
            )

        analysis, mode = await self._analyze(snap, kid, history)
        seq = history.next_seq
        quote = quote_of(guard.masked_text)
        updates = [] if kid.blocked or not kid.heard else math_updates(snap.active_concept, claims, quote, seq)
        updates += analyzer_updates(analysis, quote, seq)
        # Bé nói lại sau khi xem thẻ: ghi đúng nguồn để câu ngắn này không thay lời giảng (`evidence.merge`)
        if source := _RESTATING.get(snap.session.phase_step):
            updates = [replace(u, updated_by=source) if u.status == CORRECT else u for u in updates]
        if analysis and analysis.safety:  # lời kể chuyện buồn không vào Sổ tay, vì báo cáo phụ huynh trích Sổ tay
            updates, quote = [], None
        memory = apply_updates(snap.memory, updates, self.session_id)
        ctx = te.TurnContext(
            session=view(snap.session),
            concept=snap.active_concept,
            memory=memory,
            session_memory=taught_this_session(memory, self.session_id),
            kid=kid,
            seq=seq,
            analysis=analysis,
            challenge=snap.challenge_view(),
            repair=_repair_view(snap),
            used_misconceptions=history.used_misconceptions,
            last_asked_ku=history.last_asked_ku,
            help_streak=history.help_streak,
            last_echo_seq=history.last_echo_seq,
            quote=quote,
        )
        decision = te.decide(ctx)
        self._note_safety(guard, decision, analysis)
        await self._speak(snap, decision, ctx, history)
        if decision.truth_card:
            await self.emit("truth_card", views.truth_card(decision.truth_card))
        done = await self._commit(ctx, decision, mode, updates)
        await self.emit("done", done, keep=False)
        self._after(done, mode)

    # ---------- nghe ----------

    async def _listen(self) -> tuple[str, float | None]:
        turn, app = self.turn, self.app
        if turn.kind != "utterance":
            return "", None
        if turn.audio is None:
            return (turn.text or "").strip(), None
        if not self.budget.allows("stt", audio_ms=turn.duration_ms):
            return "", 0.0  # hết ngân sách: Bơ mời bé gõ hoặc tô hình
        try:
            async with asyncio.timeout(STT_TIMEOUT_S):
                result = await app.voice.transcribe(turn.audio, turn.mime, turn.duration_ms)
        except (TimeoutError, VoiceError) as exc:
            raise VoiceError("stt") from exc
        finally:
            turn.audio = b""  # không giữ audio lâu hơn mức cần thiết (P6)
        self._add_usage(voice_row(app.settings, "stt", app.voice.name, audio_ms=result.audio_ms))
        return result.text.strip(), round(result.confidence, 3)

    def _kid_turn(
        self, raw: str, confidence: float | None, guard: GuardResult, last_widget: tuple[int, int] | None
    ) -> tuple[te.KidTurn, list[Claim]]:
        claims = extract_claims(raw) if raw else []
        if raw and last_widget and not claims:
            reading = reading_of(last_widget, raw)
            claims = [reading] if reading else []
        kid = te.KidTurn(
            kind=self.turn.kind,
            text=guard.masked_text,
            claims=claims,
            stt_confidence=confidence,
            widget=self.turn.widget,
            guard_level=guard.level,
            guard_category=guard.category,
        )
        return kid, claims

    # ---------- chấm ----------

    async def _analyze(self, snap: Snapshot, kid: te.KidTurn, history: _History) -> tuple[TurnAnalysis | None, str]:
        app, s = self.app, view(snap.session)
        if kid.kind != "utterance" or not kid.heard or kid.blocked:
            return None, "none"
        if not te.needs_sync_analysis(s, snap.session_memory, snap.active_concept, kid, snap.challenge_view()):
            return None, "async"  # vẫn chấm nền: Analyzer còn là lớp dò tín hiệu an toàn thứ hai
        if not self.budget.allows("analyzer"):
            return None, "none"
        phase, active = str(s.phase_step if s.phase_step is not Step.NONE else s.state), None
        if s.phase_step is Step.CHALLENGE_ACTIVE and (ch := snap.challenge_view()):
            active = ch.misconception
        # Lượt đang chờ chấm nền đi ké vào call này, khỏi tốn thêm một call
        lock = app.analyzer_locks[self.session_id]
        waiting: Turn | None = None
        async with lock:
            if s.state is State.TEACHING:
                async with app.sessionmaker() as db:
                    # Chờ khóa xong thì chấm nền vừa ghi thêm: đọc lại ký ức, đừng xét gate trên bản cũ
                    snap.memory = await load_memory(db, snap.session.ai_student_id)
                    waiting = next(iter(reversed(await worker.pending_turns(db, self.session_id))), None)
            batch = [worker.to_analyze(waiting)] if waiting else []
            results, usage = await analyze(
                app.llm,
                system_prompt=app.analyzer_prompt,
                concept=snap.active_concept,
                phase=phase,
                turns=[*batch, TurnToAnalyze(kid.text, kid.claims)],
                active=active,
                timeout_s=app.settings.analyzer_timeout_s,
            )
            if usage:
                self._add_usage(llm_row(app.settings, "analyzer", "sync", usage))
            if waiting and results[0].status == "ok":
                async with app.sessionmaker.begin() as db:
                    session = await db.get_one(LearningSession, self.session_id, with_for_update=True)
                    await worker.record(db, app, session, [await db.get_one(Turn, waiting.id)], results[:1])
                    await db.flush()
                    snap.memory = await load_memory(db, session.ai_student_id)
                if results[0].safety:  # lượt trước mới là lượt đáng lo; `record` đã ghi sự kiện cho lượt đó
                    self.safety_noted = True
                    return replace(results[-1], safety=True), "sync"
        return results[-1], "sync"

    # ---------- nói ----------

    async def _speak(self, snap: Snapshot, d: Decision, ctx: te.TurnContext, history: _History) -> None:
        for line in d.lines:
            if line.source == "speaker":
                await self._speak_llm(snap, d, line, ctx, history)
            else:
                await self._say_static(d, line, history)

    async def _say_static(self, d: Decision, line: Line, history: _History) -> None:
        if line.source == "template" and line.text:
            await self._say(line.text, "template", audio_ref=line.audio_ref, action=d.action)
            return
        seed = history.next_seq + history.past_sessions  # mỗi buổi mở đầu bằng một câu khác
        stock = self.app.stock.pick(line.category or "", seed, history.recent_stock)
        await self._say(
            stock.text, "stock", audio_ref=self.app.stock.audio_ref(stock), action=d.action, stock_line_id=stock.id
        )

    async def _speak_llm(self, snap: Snapshot, d: Decision, line: Line, ctx: te.TurnContext, history: _History) -> None:
        said = [m.evidence_quote for m in ctx.session_memory.values() if m.evidence_quote][-5:]
        last = None if ctx.kid.blocked else ctx.kid.text or None
        checker = OutputChecker(snap.active_concept, ctx.memory, [*said, *([last] if last else [])], self.names)
        count = len(self.spoken)
        if self.budget.allows("bo_speaker"):
            context = SpeakerContext(
                nickname=snap.student.nickname,
                concept_title=snap.concept.name,
                anchor_problem=snap.concept.anchor_problem,
                action=d.action if d.action in SPEAKER_ACTIONS else "UNDERSTOOD",
                kid_said_summary=said,
                last_kid_utterance=last,
                naive_prompt=line.text,
            )
            usages: list[LLMUsage] = []
            failed = False
            try:
                async with asyncio.timeout(SPEAKER_TIMEOUT_S) as limit:
                    async for sentence in speak(
                        self.app.llm,
                        system_prompt=self.app.speaker_prompt,
                        context=context,
                        checker=checker,
                        on_usage=usages.append,
                        timeout_s=SPEAKER_TIMEOUT_S,
                    ):
                        if sentence.violation:
                            category = "output_leak" if sentence.violation in ("R3", "R4") else "output_rule"
                            self._add_safety("output", "L1", category, sentence.violation, "sentence_replaced")
                            break
                        # Thời gian dựng tiếng không tính vào hạn của LLM
                        left = (limit.when() or 0) - (now := asyncio.get_running_loop().time)()
                        limit.reschedule(None)
                        await self._say(sentence.text, "llm", action=d.action)
                        limit.reschedule(now() + left)
            except (TimeoutError, LLMError) as exc:
                failed = isinstance(exc, LLMError)
                log.warning("speaker_fallback", session_id=self.session_id)
            if not usages and not failed:  # ngắt giữa chừng: nhà cung cấp vẫn tính tiền nhưng không kịp báo số token
                usages = [LLMUsage(self.app.llm.model_for("bo_speaker"), status="timeout")]
            for usage in usages:
                self._add_usage(llm_row(self.app.settings, "bo_speaker", "sync", usage))
        if len(self.spoken) == count:  # LLM không nói được câu nào dùng được
            if line.text:
                fallback = Line("template", text=line.text)
                await self._say_static(d, fallback, history)
            else:
                await self._say_static(d, Line("stock", category=line.category), history)

    async def _say(
        self, text: str, source: str, *, action: str, audio_ref: str | None = None, stock_line_id: str | None = None
    ) -> None:
        idx = len(self.spoken)
        self.spoken.append({"text": text, "action": action, "stock_line_id": stock_line_id, "source": source})
        data = {"idx": idx, "speaker": "bo", "source": source, "text": text}
        if stock_line_id:
            data["stock_line_id"] = stock_line_id
        await self.emit("sentence", data)
        if audio_ref:
            await self.emit("audio", {"idx": idx, "audio_ref": audio_ref})
        elif self.budget.allows("tts", chars=len(text)):
            await self._synthesize(idx, text)

    async def _synthesize(self, idx: int, text: str) -> None:
        voice, settings = self.app.voice, self.app.settings
        try:
            audio = await read_out(voice, text, settings.voice_id)
        except VoiceError:
            self._add_usage(voice_row(settings, "tts", voice.name, chars=len(text), status="error"))
            return  # mất tiếng thì vẫn còn chữ
        if audio:
            self._add_usage(voice_row(settings, "tts", voice.name, chars=len(text)))
            data = {"idx": idx, "format": "mp3", "b64": base64.b64encode(audio).decode()}
            await self.emit("audio", data, keep=False)  # phát lại lượt cũ thì chỉ cần chữ

    # ---------- ghi ----------

    async def _commit(self, ctx: te.TurnContext, d: Decision, mode: str, updates: list) -> dict[str, Any]:
        app, turn = self.app, self.turn
        async with app.sessionmaker.begin() as db:
            s = await db.get_one(LearningSession, self.session_id, with_for_update=True)
            if s.turn_lock_at != self.locked_at:  # máy quá tải, khóa đã hết hạn và lượt gửi lại đang chạy: nhường lượt đó
                raise ApiError("TURN_IN_PROGRESS")
            snap = await load_snapshot(db, app, s)
            # Bé có thể đã bấm thoát trong lúc Bơ nói: giữ PAUSED/ABORTED, chỉ ghi lại lượt
            moved = s.state != ctx.session.state or s.phase_step != ctx.session.phase_step
            left = moved and d.state is not State.SAFETY_PAUSED
            seq = await next_seq(db, s.id)
            kid_turn = Turn(
                id=self.turn_id,
                session_id=s.id,
                seq=seq,
                client_turn_id=turn.client_turn_id,
                speaker="kid",
                turn_kind=d.turn_kind,
                input_mode=turn.input_mode,
                masked_text=ctx.kid.text or None,
                widget_payload_json={"parts": turn.widget[1], "shaded": turn.widget[0]} if turn.widget else None,
                stt_confidence=ctx.kid.stt_confidence,
                analyzer_mode=mode,
                eval_json=ctx.analysis.to_json() if ctx.analysis else None,
                pii_blocked=ctx.kid.guard_level == "L2",
                latency_ms=int((time.monotonic() - self.started) * 1000),
            )
            db.add(kid_turn)
            await db.flush()

            all_updates = [*updates, *d.memory]
            after = apply_updates(snap.memory, all_updates, s.id)
            await save_memory(db, s.ai_student_id, snap.memory, after, all_updates, kid_turn.id)
            snap.memory = after

            for line in self.spoken:
                await add_bo_turn(
                    db, s.id, d.turn_kind, line["action"], line["text"],
                    stock_line_id=line["stock_line_id"], reply_to_turn_id=kid_turn.id,
                )  # fmt: skip
            if d.truth_card:
                await add_bo_turn(
                    db, s.id, "TRUTH_CARD", "TRUTH_CARD", d.truth_card.rule_text,
                    speaker="system", stock_line_id=d.truth_card.code, reply_to_turn_id=kid_turn.id,
                )  # fmt: skip
            quiz_next = None if left else self._apply(db, snap, d)
            if left and d.fake_fact and s.state == State.PAUSED and snap.challenge is None:
                # Bé đóng trang đúng lúc Bơ nói câu sai: lần sau mở lại phải gặp Thẻ Sự Thật trước
                self._add_challenge(db, snap, d)
                s.resume_state, s.phase_step = State.CHALLENGE, Step.TRUTH_CARD
            s.last_turn_at, s.turn_lock_at = now(), None
            for row in self.usage:
                row.session_id, row.turn_id, row.family_id = s.id, kid_turn.id, self.family_id
                s.cost_vnd_accum += row.cost_vnd
                db.add(row)
            for event in self.safety:
                event.session_id, event.turn_id = s.id, kid_turn.id
                db.add(event)
            snap.refresh_concept_state()

            done = {
                "turn_id": str(kid_turn.id),
                "seq": seq,
                "turn_kind": d.turn_kind,
                "action": d.action,
                "state": s.state,
                "phase_step": s.phase_step,
                "concept_state": s.concept_state,
                "notebook": views.notebook(snap.concept, after),
                "ui_hint": d.ui_hint,
                "quiz_next": quiz_next,
                "quiz": views.quiz(snap) if quiz_next else None,
                "remaining_items": snap.remaining_items,
                "fake_fact": views.open_false_fact(snap),
                "can_skip_reinforce": views.can_skip_reinforce(snap),
                "latency_ms": kid_turn.latency_ms,
                "analyzer_mode": mode,
                "stock": bool(self.spoken) and all(x["source"] != "llm" for x in self.spoken),
            }
            asked = d.extra.get("asked_ku")
            kid_turn.reply_json = {
                "events": [*self.events, ("done", done)],
                "asked_ku": str(asked) if asked else None,
                "echo": d.extra.get("echo"),
                "help": d.extra.get("help"),
            }
        if s.cost_vnd_accum > app.settings.session_cost_warn_vnd:
            log.warning("session_cost_high", session_id=s.id, cost_vnd=float(s.cost_vnd_accum))
        return done

    def _apply(self, db, snap: Snapshot, d: Decision) -> str | None:
        """Đưa quyết định của engine vào các dòng `sessions`, `challenges`, `quiz_attempts`."""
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

        if snap.challenge is None and d.state is State.CHALLENGE:
            self._add_challenge(db, snap, d)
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

    def _add_challenge(self, db, snap: Snapshot, d: Decision) -> None:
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

    def _after(self, done: dict[str, Any], mode: str) -> None:
        app = self.app
        if mode == "async":
            minimum = worker.BATCH if done["state"] == State.TEACHING else 1
            app.spawn(worker.drain_session(app, self.session_id, minimum=minimum), "analyzer")
        if done["state"] == State.SAFETY_PAUSED:
            from app.jobs.post_session import create_report

            app.spawn(create_report(app, self.session_id), "report")

    # ---------- phụ trợ ----------

    def _add_usage(self, row: LlmUsage) -> None:
        self.usage.append(row)
        self.budget.added += float(row.cost_vnd)

    def _add_safety(self, stage: str, level: str, category: str, rule: str, action: str) -> None:
        self.safety.append(SafetyEvent(stage=stage, level=level, category=category, matched_rule=rule, action_taken=action))

    def _note_safety(self, guard: GuardResult, d: Decision, analysis: TurnAnalysis | None) -> None:
        if guard.level == "L3":
            abuse = guard.category == "abuse_signal"
            action = "routed_to_safeguarding" if abuse else "parent_notified"
            self._add_safety("input", "L3", guard.category or "distress_signal", guard.matched_rule or "L3", action)
        elif guard.level:
            action = "masked_blocked_llm" if guard.level == "L2" else "stock_redirect"
            rule = guard.matched_rule or ",".join(guard.pii_hits) or "L1"
            self._add_safety("input", guard.level, guard.category or "pii", rule, action)
        elif analysis and analysis.safety and not self.safety_noted:
            # LLM không phân biệt được chắc chắn bé bị hại bởi ai: đưa vào hàng đợi người đọc, không báo phụ huynh
            self._add_safety("analyzer", "L3", "abuse_signal", "ANALYZER_SAFETY", "routed_to_safeguarding")
        if d.extra.get("off_topic") and d.counters["off_topic_streak"] == 3:
            self._add_safety("analyzer", "L2", "off_topic_limit", "OFF_TOPIC_3", "stock_redirect")


# ---------- đọc lịch sử cần cho quyết định ----------


@dataclass
class _History:
    next_seq: int
    last_widget: tuple[int, int] | None
    last_asked_ku: UUID | None
    help_streak: int
    last_echo_seq: int
    recent_stock: set[str]
    past_sessions: int
    used_misconceptions: list[UUID]  # buổi gần nhất trước


async def _history(db, s: LearningSession) -> _History:
    turns = list(await db.scalars(select(Turn).where(Turn.session_id == s.id).order_by(Turn.seq.desc()).limit(40)))
    kid = [t for t in turns if t.speaker == "kid"]
    replies = [t.reply_json or {} for t in kid]
    # Bé im lặng hay Bơ nghe chưa rõ thì chưa có lời mới: hình tô trước đó vẫn là chuyện đang nói
    no_answer = {t.reply_to_turn_id for t in turns if t.action in ("NUDGE", "ASK_REPEAT")}
    widget = next((t.widget_payload_json for t in kid if t.widget_payload_json or t.id not in no_answer), None)
    asked = next((r["asked_ku"] for r in replies if r.get("asked_ku")), None)
    others = (LearningSession.student_id == s.student_id, LearningSession.id != s.id, LearningSession.is_demo.is_(False))
    past = 0 if s.is_demo else await db.scalar(select(func.count()).select_from(LearningSession).where(*others))
    used = await db.scalars(
        select(Challenge.misconception_id)
        .join(LearningSession, LearningSession.id == Challenge.session_id)
        .where(*others, Challenge.misconception_id.is_not(None))
        .order_by(LearningSession.started_at.desc())
    )
    return _History(
        next_seq=turns[0].seq + 1 if turns else 1,
        last_widget=(widget["shaded"], widget["parts"]) if widget else None,
        last_asked_ku=UUID(asked) if asked else None,
        help_streak=next((r.get("help") or 0 for t, r in zip(kid, replies, strict=True) if t.input_mode != "silence"), 0),
        last_echo_seq=max((r["echo"] for r in replies if r.get("echo")), default=0),
        recent_stock={t.stock_line_id for t in turns[:8] if t.stock_line_id},
        past_sessions=past,
        used_misconceptions=list(used),
    )


def _repair_view(snap: Snapshot) -> RepairView | None:
    attempt = snap.current_attempt
    if attempt is None:
        return None
    card = next((c for c in snap.concept_of(attempt).cards if c.id == attempt.truth_card_id), None)
    ku_id = card.ku_id if card else None
    return RepairView(card, ku_id, attempt.card_shown_at is not None, attempt.repair_attempts)


async def _real_names(db, app: Container, student: User) -> list[str]:
    """Tên thật của bé và phụ huynh, chỉ giải mã trong RAM để che và để chặn ở đầu ra."""
    parents = select(User).join(Family, Family.parent_id == User.id).where(Family.student_id == student.id)
    people = [student, *(await db.scalars(parents))]
    return [name for p in people if (name := app.security.decrypt(p.real_name_encrypted))]
