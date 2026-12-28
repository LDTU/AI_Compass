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
from app.engine.evidence import (
    analyzer_updates,
    apply_updates,
    copied_from_guide,
    math_updates,
    own_example_updates,
    printed_example,
    quote_of,
    tile_sentence,
    tile_update,
    without_copies,
)
from app.engine.math_check import Claim, extract_claims, normalize, reading_of
from app.engine.safety_guard import GuardResult, SessionSecrets, redact
from app.engine.stock_lines import on_demand
from app.engine.types import (
    ASSEMBLED,
    CORRECT,
    Concept,
    Decision,
    Line,
    MemoryUpdate,
    RepairView,
    State,
    Step,
    status_of,
    taught_this_session,
)
from app.models import Family, LearningSession, LlmUsage, SafetyEvent, Turn, User
from app.services import analyzer_worker as worker
from app.services import views
from app.services.access import active_scopes
from app.services.container import Container
from app.services.state import (
    LOCK_EXPIRES_S,
    Snapshot,
    add_bo_turn,
    add_challenge,
    apply_decision,
    ensure_open,
    load_memory,
    load_snapshot,
    next_seq,
    note_support,
    now,
    owned_session,
    save_memory,
    settle_card,
    support_of,
    used_misconceptions,
    view,
)
from app.voice import VoiceError, read_out

MAX_AUDIO_BYTES = 1_000_000
MIN_AUDIO_MS, MAX_AUDIO_MS = 400, 15_500
STT_TIMEOUT_S = 6.0
SPEAKER_TIMEOUT_S = 4.0
SPEAKER_ACTIONS = {"ASK_NAIVE", "ASK_EXAMPLE"}
_RESTATING = {Step.REINFORCE: "reinforce", Step.QUIZ_REPAIR: "quiz_repair"}


@dataclass
class TurnInput:
    client_turn_id: UUID
    kind: str  # utterance | widget | silence | tiles | choice | mark
    text: str | None = None
    widget: tuple[int, int] | None = None  # (shaded, parts)
    audio: bytes | None = None
    mime: str = ""
    duration_ms: int = 0
    ku_code: str | None = None  # tiles
    pick: dict[str, str] | None = None  # tiles: ô → thẻ
    choice: str | None = None  # choice: a | b
    step: int | None = None  # mark: đếm từ 1

    @property
    def input_mode(self) -> str:
        if self.kind != "utterance":
            return self.kind
        return "voice_ptt" if self.audio is not None else "text"

    @property
    def payload(self) -> dict[str, Any] | None:
        """Thao tác không phải lời nói, ghi vào `turns.widget_payload_json`."""
        if self.widget:
            return {"parts": self.widget[1], "shaded": self.widget[0]}
        fields = {"ku": self.ku_code, "pick": self.pick, "choice": self.choice, "step": self.step}
        return {k: v for k, v in fields.items() if v is not None} or None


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
        if not te.accepts(turn.kind, s.state, s.phase_step):
            raise ApiError("INVALID_PHASE", {"state": s.state, "phase_step": s.phase_step})
        if turn.kind in te.KIND_STEPS and not _makes_sense(await load_snapshot(db, app, s), turn):
            raise ApiError("VALIDATION_ERROR", {"field": turn.kind})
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


def _makes_sense(snap: Snapshot, turn: TurnInput) -> bool:
    """Thẻ, bước và lựa chọn phải có thật trong bài. Máy chủ không tin mã client gửi lên."""
    if turn.kind == "tiles":
        ku = next((k for k in snap.concept.kus if k.code == turn.ku_code), None)
        return ku is not None and tile_sentence(ku, turn.pick or {}) is not None
    if turn.kind == "mark":
        challenge = snap.challenge_view()
        work = challenge.misconception.work if challenge and challenge.misconception else None
        return bool(work) and 1 <= (turn.step or 0) <= len(work["steps"])
    return turn.choice in ("a", "b") and views.open_ladder(snap) is not None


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
            if not te.accepts(self.turn.kind, s.state, s.phase_step):  # bé vừa bấm nghỉ ngay sau khi gửi
                raise ApiError("INVALID_PHASE")
            snap = await load_snapshot(db, app, s)
            self.family_id = await worker.family_of(db, s.student_id)
            self.budget = Budget(app.settings, float(s.cost_vnd_accum), await family_spent(db, self.family_id))
            self.names = await _real_names(db, app, snap.student)
            history = await _history(db, s)

        raw, confidence = await self._listen()
        guard = redact(raw, SessionSecrets(self.names)) if raw else GuardResult("")
        kid, claims = self._kid_turn(raw, confidence, guard, history.last_widget)
        if self.turn.kind == "tiles":
            kid = replace(kid, text=_sentence(snap.concept, self.turn))
        elif self.turn.kind == "choice" and (mc := views.open_ladder(snap)):
            verdict = te.judge_choice(mc, self.session_id, self.turn.choice or "")
            kid = replace(kid, verdict=verdict, text=mc.ladder["right" if verdict == CORRECT else "wrong"])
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
        quote = quote_of(kid.text)
        tile, copied = self._assembled(snap, seq), None
        if tile or self.turn.kind == "choice":
            kid, updates = replace(kid, verdict=tile.status if tile else kid.verdict), []
        else:
            updates = [] if kid.blocked or not kid.heard else math_updates(snap.active_concept, claims, quote, seq)
        updates += [tile] if tile else analyzer_updates(analysis, quote, seq)
        if kid.kind == "utterance" and snap.session.state in (State.WARMUP, State.TEACHING):
            updates, copied = self._own_words(snap, kid.text, claims, updates, quote, seq)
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
            copied=copied if copied and status_of(memory, copied) != CORRECT else None,
        )
        decision = te.decide(ctx)
        self._note_safety(guard, decision, analysis)
        await self._speak(snap, decision, ctx, history)
        if decision.truth_card:
            await self.emit("truth_card", views.truth_card(decision.truth_card))
        done = await self._commit(ctx, decision, mode, updates)
        await self.emit("done", done, keep=False)
        self._after(done, mode)

    # ---------- lắp thẻ, đọc lại Bí kíp ----------

    def _assembled(self, snap: Snapshot, seq: int) -> MemoryUpdate | None:
        if self.turn.kind != "tiles":
            return None
        ku = next(k for k in snap.concept.kus if k.code == self.turn.ku_code)
        return tile_update(snap.concept, ku, self.turn.pick or {}, seq)

    def _own_words(
        self, snap: Snapshot, text: str, claims: list[Claim], updates: list[MemoryUpdate], quote: str | None, seq: int
    ) -> tuple[list[MemoryUpdate], UUID | None]:
        """Lời đọc lại từ Bí kíp không tính là dạy; ví dụ bé tự nghĩ thì tính (§11.5.6)."""
        concept, support, memory = snap.concept, snap.support, snap.session_memory
        read_out_loud = copied_from_guide(concept, text, support.guides)
        kept = without_copies(concept, updates, text, claims, support.guides)
        shown = {k for k, m in memory.items() if m.status == CORRECT and m.updated_by in ASSEMBLED}
        struggling = {k for k in support.ladder if status_of(memory, k) != CORRECT}
        stated = support.copied | shown | struggling | ({read_out_loud} if read_out_loud else set())
        own = own_example_updates(concept, claims, quote, seq, stated, seen=support.guides | shown)
        return [*kept, *own], read_out_loud or printed_example(concept, claims, support.guides)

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
            step=self.turn.step,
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
                await self._say_static(snap, d, line, history)

    async def _say_static(self, snap: Snapshot, d: Decision, line: Line, history: _History) -> None:
        if line.source == "template" and line.text:
            await self._say(line.text, "template", audio_ref=line.audio_ref, action=d.action)
            return
        seed = history.next_seq + history.past_sessions  # mỗi buổi mở đầu bằng một câu khác
        any_topic = not snap.concept.draws
        stock = self.app.stock.pick(line.category or "", seed, history.recent_stock, any_topic=any_topic)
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
                await self._say_static(snap, d, fallback, history)
            else:
                await self._say_static(snap, d, Line("stock", category=line.category), history)

    async def _say(
        self, text: str, source: str, *, action: str, audio_ref: str | None = None, stock_line_id: str | None = None
    ) -> None:
        idx = len(self.spoken)
        self.spoken.append({"text": text, "action": action, "stock_line_id": stock_line_id, "source": source})
        data = {"idx": idx, "speaker": "bo", "source": source, "text": text}
        if stock_line_id:
            data["stock_line_id"] = stock_line_id
        await self.emit("sentence", data)
        if audio_ref and not on_demand(audio_ref):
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
                widget_payload_json=turn.payload,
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
            await save_memory(db, s.ai_student_id, snap.memory, after, kid_turn.id)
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
            quiz_next = None if left else apply_decision(db, snap, d)
            if left:
                note_support(snap, d, card_seen=False)
            if left and d.fake_fact and s.state == State.PAUSED and snap.challenge is None:
                # Bé đóng trang đúng lúc Bơ nói câu sai: lần sau mở lại phải gặp Thẻ Sự Thật trước
                add_challenge(db, snap, d)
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
            more_cards = views.owed_cards(snap) if s.state == State.PAUSED else []
            for ku_id in snap.support.owed() if more_cards else ():
                settle_card(s, ku_id)

            done = {
                "turn_id": str(kid_turn.id),
                "seq": seq,
                "turn_kind": d.turn_kind,
                "action": d.action,
                "state": s.state,
                "phase_step": s.phase_step,
                "concept_state": s.concept_state,
                "notebook": views.notebook(snap.concept, after, snap.support),
                "ui_hint": d.ui_hint,
                "quiz_next": quiz_next,
                "quiz": views.quiz(snap) if quiz_next else None,
                "remaining_items": snap.remaining_items,
                "more_cards": more_cards,
                **views.live(snap),
                "latency_ms": kid_turn.latency_ms,
                "analyzer_mode": mode,
                "stock": bool(self.spoken) and all(x["source"] != "llm" for x in self.spoken),
            }
            kid_turn.reply_json = {
                "events": [*self.events, ("done", done)],
                "echo": d.extra.get("echo"),
                "help": d.extra.get("help"),
            }
        if s.cost_vnd_accum > app.settings.session_cost_warn_vnd:
            log.warning("session_cost_high", session_id=s.id, cost_vnd=float(s.cost_vnd_accum))
        return done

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
    answered = next((t for t in kid if t.widget_payload_json or t.id not in no_answer), None)
    widget = answered.widget_payload_json if answered and answered.input_mode == "widget" else None
    others = (LearningSession.student_id == s.student_id, LearningSession.id != s.id, LearningSession.is_demo.is_(False))
    past = 0 if s.is_demo else await db.scalar(select(func.count()).select_from(LearningSession).where(*others))
    return _History(
        next_seq=turns[0].seq + 1 if turns else 1,
        last_widget=(widget["shaded"], widget["parts"]) if widget else None,
        last_asked_ku=support_of(s).asked,
        help_streak=next((r.get("help") or 0 for t, r in zip(kid, replies, strict=True) if t.input_mode != "silence"), 0),
        last_echo_seq=max((r["echo"] for r in replies if r.get("echo")), default=0),
        recent_stock={t.stock_line_id for t in turns[:8] if t.stock_line_id},
        past_sessions=past,
        used_misconceptions=await used_misconceptions(db, s),
    )


def _sentence(concept: Concept, turn: TurnInput) -> str:
    ku = next(k for k in concept.kus if k.code == turn.ku_code)
    return tile_sentence(ku, turn.pick or {}) or ""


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
