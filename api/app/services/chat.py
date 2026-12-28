"""Trò chuyện với Bơ (§11.10): bé nhắn hoặc nói một câu, Bơ trả lời bằng đúng những gì bé đã dạy.

Một lượt: nghe → che thông tin riêng, lọc rủi ro → tìm top-k trong kho tri thức → một lời gọi LLM → `bo_chat.decide` quyết
định → ghi tất cả trong một transaction. Không giữ kết nối DB trong lúc chờ LLM.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import logging as log
from app.core.cost_logger import VN_TIME, llm_row, system_spent, voice_row
from app.core.errors import ApiError
from app.core.llm_client import LLMError, LLMUsage
from app.engine import bo_chat as bc
from app.engine.math_check import extract_claims
from app.engine.recall import FORGOTTEN
from app.engine.safety_guard import GuardResult, SessionSecrets, redact
from app.engine.turn_engine import STT_MIN_CONFIDENCE
from app.engine.types import KnowledgeCard
from app.models import AiStudent, BoChat, ChatMessage, KnowledgeCardRow, KnowledgeRow, LlmUsage, SafetyEvent, User
from app.services import knowledge, limits, views
from app.services.access import active_scopes, pending_deletion
from app.services.analyzer_worker import family_of
from app.services.container import Container
from app.services.state import LOCK_EXPIRES_S, now
from app.services.turns import STT_TIMEOUT_S, real_names
from app.voice import VoiceError, read_out

SHOWN = 40  # số tin cũ hiện lại khi mở trang
_GUARD_LINES = {"L2": "safety_pii", "distress_signal": "safety_distress", "abuse_signal": "safety_abuse"}


@dataclass
class Saying:
    client_id: UUID
    text: str | None = None
    note_id: UUID | None = None  # bé bấm hỏi đúng một điều trong vở của Bơ
    audio: bytes | None = None
    mime: str = ""
    duration_ms: int = 0


# ---------- mở trang, rời trang ----------


async def _student(db: AsyncSession, app: Container, student_id: UUID, *, voice: bool = False) -> User:
    if not (app.settings.chat_ready and (await limits.load(db, app.settings)).chat_enabled):
        raise ApiError("CHAT_CLOSED")
    scopes = await active_scopes(db, student_id, app.settings.policy_version)
    for scope in ["app_use", *(["voice_stt"] if voice else [])]:
        if scope not in scopes:
            reason = "policy_updated" if scope in await active_scopes(db, student_id) else "missing"
            raise ApiError("CONSENT_REQUIRED", {"scope": scope, "reason": reason})
    if pending := await pending_deletion(db, student_id):
        raise ApiError("DELETION_PENDING", {"due_at": pending.due_at.isoformat()})
    return await db.get_one(User, student_id)


async def _chat(db: AsyncSession, student_id: UUID) -> BoChat:
    """Cuộc trò chuyện của bé, đã khóa dòng; lần đầu thì tạo."""
    await db.execute(insert(AiStudent).values(student_id=student_id).on_conflict_do_nothing(index_elements=["student_id"]))
    ai_id = await db.scalar(select(AiStudent.id).where(AiStudent.student_id == student_id))
    await db.execute(insert(BoChat).values(ai_student_id=ai_id).on_conflict_do_nothing(index_elements=["ai_student_id"]))
    return (await db.scalars(select(BoChat).where(BoChat.ai_student_id == ai_id).with_for_update())).one()


async def open_chat(app: Container, student_id: UUID) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        await _student(db, app, student_id)
        chat = await _chat(db, student_id)
        await knowledge.refresh_vectors(app, db, chat.ai_student_id)
        await knowledge.sync_lessons(app, db, chat.ai_student_id)
        owed = await _settle(app, db, chat)
        recent = await db.scalars(
            select(ChatMessage).where(ChatMessage.chat_id == chat.id).order_by(ChatMessage.seq.desc()).limit(SHOWN)
        )
        messages = [await _message(app, db, m) for m in reversed(list(recent)) if m.masked_text or m.speaker == "card"]
        memory = await knowledge.memory_view(db, chat.ai_student_id)
        voice = "voice_stt" in await active_scopes(db, student_id, app.settings.policy_version)
        return {"messages": messages, "owed_card": owed, "memory": memory, "voice": voice}


async def leave(app: Container, student_id: UUID) -> dict[str, Any]:
    """Bé bấm thoát lúc Bơ còn nói sai: thẻ hiện ngay trên màn thoát."""
    async with app.sessionmaker.begin() as db:
        return {"owed_card": await _settle(app, db, await _chat(db, student_id))}


async def _settle(app: Container, db: AsyncSession, chat: BoChat) -> dict[str, Any] | None:
    """Câu sai Bơ nói mà chưa được đính chính → Thẻ Sự Thật. Lượt đang chạy thì để lượt đó tự lo."""
    standing = bc.Standing.from_json(chat.standing_json)
    if standing is None or (chat.turn_lock_at and now() - chat.turn_lock_at < timedelta(seconds=LOCK_EXPIRES_S)):
        return None
    chat.standing_json = None
    if not standing.wrong:
        return None
    row = await db.get(KnowledgeRow, standing.note_id)
    part = await knowledge.lesson_part(app, db, row.ku_id) if row and row.ku_id else None
    if row is None or part is None or part.card is None:
        return None
    knowledge.mark_reviewed(row, now())
    db.add(ChatMessage(chat_id=chat.id, seq=await _next_seq(db, chat.id), speaker="card", truth_card_id=part.card.id))
    return views.truth_card(part.card)


async def _next_seq(db: AsyncSession, chat_id: UUID) -> int:
    return (await db.scalar(select(func.max(ChatMessage.seq)).where(ChatMessage.chat_id == chat_id)) or 0) + 1


async def _message(app: Container, db: AsyncSession, m: ChatMessage) -> dict[str, Any]:
    note = await db.get(KnowledgeRow, m.knowledge_id) if m.knowledge_id else None
    card = await _card(app, db, m.truth_card_id) if m.truth_card_id else None
    return {
        "id": str(m.id),
        "speaker": m.speaker,
        "text": m.masked_text,
        "card": views.truth_card(card) if card else None,
        "note": knowledge.view(note, now()) if note else None,
        "stance": (m.reply_json or {}).get("stance") if m.speaker == "bo" else None,
    }


async def _card(app: Container, db: AsyncSession, card_id: UUID) -> KnowledgeCard:
    concept = await app.content.by_id((await db.get_one(KnowledgeCardRow, card_id)).concept_id)
    return next(c for c in concept.cards if c.id == card_id)


async def forget(app: Container, student_id: UUID, note_id: UUID) -> dict[str, Any]:
    """Bé bảo Bơ gạch một điều bé đã kể. Phần của bài học thì sửa trong buổi học, không xóa ở đây."""
    async with app.sessionmaker.begin() as db:
        chat = await _chat(db, student_id)
        row = await db.get(KnowledgeRow, note_id)
        if row is None or row.ai_student_id != chat.ai_student_id or row.source != "chat":
            raise ApiError("NOT_FOUND")
        await db.delete(row)
        await db.flush()
        return {"memory": await knowledge.memory_view(db, chat.ai_student_id)}


async def read_message(app: Container, student_id: UUID, message_id: UUID) -> bytes:
    """Tiếng của một câu Bơ vừa nói. Không có thì trả rỗng: chữ vẫn ở trên màn."""
    async with app.sessionmaker() as db:
        await _student(db, app, student_id)
        text = await db.scalar(
            select(ChatMessage.masked_text)
            .join(BoChat, BoChat.id == ChatMessage.chat_id)
            .join(AiStudent, AiStudent.id == BoChat.ai_student_id)
            .where(ChatMessage.id == message_id, ChatMessage.speaker == "bo", AiStudent.student_id == student_id)
        )
        if text is None:
            raise ApiError("NOT_FOUND")
        family = await family_of(db, student_id)
        budget = await limits.budget(db, app.settings, family)
    if not budget.allows("tts", chars=len(text)):
        return b""
    try:
        audio, status = await read_out(app.voice, text, app.settings.voice_id), "ok"
    except VoiceError:
        audio, status = b"", "error"
    if audio or status == "error":
        async with app.sessionmaker.begin() as db:
            row = voice_row(app.settings, "tts", app.voice.name, chars=len(text), status=status)
            row.family_id = family
            db.add(row)
    return audio


# ---------- một lượt ----------


async def say(app: Container, student_id: UUID, saying: Saying) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        await _student(db, app, student_id, voice=saying.audio is not None)
        chat = await _chat(db, student_id)
        replay = await db.scalar(
            select(ChatMessage).where(ChatMessage.chat_id == chat.id, ChatMessage.client_id == saying.client_id)
        )
        if replay is not None:
            return {**(replay.reply_json or {}), "memory": await knowledge.memory_view(db, chat.ai_student_id)}
        locked_at = now()
        claimed = await db.execute(
            update(BoChat)
            .where(
                BoChat.id == chat.id,
                or_(BoChat.turn_lock_at.is_(None), BoChat.turn_lock_at < locked_at - timedelta(seconds=LOCK_EXPIRES_S)),
            )
            .values(turn_lock_at=locked_at)
        )
        if claimed.rowcount != 1:
            raise ApiError("TURN_IN_PROGRESS")
        chat_id = chat.id
    # Chạy ở task riêng: bé tắt màn hình giữa chừng thì lượt vẫn được ghi trọn vẹn
    task = app.spawn(_run(app, student_id, chat_id, saying, locked_at), "chat")
    return await asyncio.shield(task)


async def _run(app: Container, student_id: UUID, chat_id: UUID, saying: Saying, locked_at: datetime) -> dict[str, Any]:
    try:
        return await _Turn(app, student_id, chat_id, saying, locked_at).run()
    except Exception as exc:
        async with app.sessionmaker.begin() as db:
            mine = (BoChat.id == chat_id, BoChat.turn_lock_at == locked_at)
            await db.execute(update(BoChat).where(*mine).values(turn_lock_at=None))
        if isinstance(exc, ApiError):
            raise
        log.exception("chat_turn_failed", chat_id=chat_id)
        raise ApiError("PROVIDER_UNAVAILABLE") from exc


class _Turn:
    def __init__(self, app: Container, student_id: UUID, chat_id: UUID, saying: Saying, locked_at: datetime) -> None:
        self.app, self.student_id, self.chat_id = app, student_id, chat_id
        self.saying, self.locked_at = saying, locked_at
        self.started = time.monotonic()
        self.usage: list[LlmUsage] = []

    async def run(self) -> dict[str, Any]:
        app = self.app
        async with app.sessionmaker() as db:
            chat = await db.get_one(BoChat, self.chat_id)
            student = await db.get_one(User, self.student_id)
            self.ai_id, self.names = chat.ai_student_id, await real_names(db, app, student)
            self.family = await family_of(db, self.student_id)
            self.budget = await limits.budget(db, app.settings, self.family)
            over = await self._over_cap(db, await limits.load(db, app.settings))
            standing = bc.Standing.from_json(chat.standing_json)
            history = await self._history(db)
            seq = await _next_seq(db, chat.id)

        raw, confidence = await self._listen()
        guard = redact(raw, SessionSecrets(self.names)) if raw else GuardResult("")
        said = guard.masked_text
        if not raw or (confidence is not None and confidence < STT_MIN_CONFIDENCE):
            unclear = bc.Outcome("small_talk", "tro_chuyen", [self._stock("ask_repeat", seq)], standing)
            return await self._commit(said, None, unclear)
        if guard.level == "L3":
            blocked = self._blocked(guard.category or "distress_signal", seq, standing)
            return await self._commit(said, guard, blocked, closed="safety")
        if guard.level == "L2":
            return await self._commit(said, guard, self._blocked("L2", seq, standing))
        if guard.level:
            aside = app.chat_lines["change_subject"]
            say = bc.Say(aside[seq % len(aside)])
            return await self._commit(said, guard, bc.Outcome("blocked", "an_toan", [say], standing))

        async with app.sessionmaker() as db:
            near = await knowledge.search(db, app.embedder, self.ai_id, said)
            notes = [await knowledge.to_note(app, db, row) for row, _ in near]
            asked = await self._pinned(db)
            pinned = await knowledge.to_note(app, db, asked) if asked else None
            behind = await db.get(KnowledgeRow, standing.note_id) if standing else None
            standing_note = await knowledge.to_note(app, db, behind) if behind else None
        if pinned:  # điều bé chọn luôn nằm trong tầm nhìn của LLM
            notes = [pinned, *(n for n in notes if n.id != pinned.id)][: bc.TOP_K]
        turn = bc.Turn(
            said=said, claims=extract_claims(raw), notes=notes, standing=standing if standing_note else None,
            standing_note=standing_note, lines=app.chat_lines, seed=seq, names=self.names,
            history=[h.noi for h in history], pinned=pinned,
        )  # fmt: skip
        if over:
            return await self._commit(said, None, bc.tired(turn), closed="limit")
        scripted = pinned is not None and pinned.level == FORGOTTEN  # Bơ quên thì nói câu soạn sẵn, khỏi gọi LLM
        verdict = None if scripted else await self._ask_llm(student.nickname, turn, history)
        if verdict and verdict.safety:
            guard = GuardResult(said, [], "L3", "abuse_signal", "CHAT_SAFETY")
            return await self._commit(said, guard, self._blocked("abuse_signal", seq, standing), closed="safety")
        return await self._commit(said, None, bc.decide(turn, verdict), near=near)

    # ---------- từng bước ----------

    async def _over_cap(self, db: AsyncSession, caps: limits.Limits) -> bool:
        midnight = datetime.now(VN_TIME).replace(hour=0, minute=0, second=0, microsecond=0)
        mine = (ChatMessage.chat_id == self.chat_id, ChatMessage.speaker == "kid", ChatMessage.created_at >= midnight)
        today = await db.scalar(select(func.count()).select_from(ChatMessage).where(*mine)) or 0
        return today >= caps.chat_daily_turns or await system_spent(db) >= caps.system_monthly_cap_vnd

    async def _history(self, db: AsyncSession) -> list[bc.Said]:
        rows = await db.scalars(
            select(ChatMessage)
            .where(ChatMessage.chat_id == self.chat_id, ChatMessage.speaker != "card", ChatMessage.masked_text.is_not(None))
            .order_by(ChatMessage.seq.desc())
            .limit(bc.HISTORY)
        )
        fresh = [m for m in rows if now() - m.created_at < timedelta(hours=1) and m.intent != "blocked"]
        return [bc.Said(ai="bé" if m.speaker == "kid" else "Bơ", noi=m.masked_text or "") for m in reversed(fresh)]

    async def _listen(self) -> tuple[str, float | None]:
        saying, app = self.saying, self.app
        if saying.audio is None:
            return (saying.text or "").strip(), None
        if not self.budget.allows("stt", audio_ms=saying.duration_ms):
            return "", 0.0
        try:
            async with asyncio.timeout(STT_TIMEOUT_S):
                result = await app.voice.transcribe(saying.audio, saying.mime, saying.duration_ms)
        except (TimeoutError, VoiceError):
            return "", 0.0
        finally:
            saying.audio = b""  # không giữ audio lâu hơn mức cần thiết (P6)
        self.usage.append(voice_row(app.settings, "stt", app.voice.name, audio_ms=result.audio_ms))
        return result.text.strip(), round(result.confidence, 3)

    async def _pinned(self, db: AsyncSession) -> KnowledgeRow | None:
        row = await db.get(KnowledgeRow, self.saying.note_id) if self.saying.note_id else None
        return row if row and row.ai_student_id == self.ai_id else None

    async def _ask_llm(self, nickname: str, turn: bc.Turn, history: list[bc.Said]) -> bc.Verdict | None:
        app, s = self.app, self.app.settings
        if not self.budget.allows("bo_chat"):
            return None
        context = bc.build_context(nickname, turn.said, turn.notes, turn.standing, bc.must_hold(turn), history)
        model = app.chat_llm.model_for("bo_chat")
        try:
            async with asyncio.timeout(s.chat_timeout_s):
                result = await app.chat_llm.complete_json(
                    component="bo_chat", system=app.chat_prompt, user=context.model_dump_json(exclude_none=True),
                    schema=bc.SCHEMA, max_tokens=400, timeout_s=s.chat_timeout_s,
                )  # fmt: skip
        except (TimeoutError, LLMError) as exc:
            failed = "timeout" if isinstance(exc, TimeoutError) else "error"
            usage = getattr(exc, "usage", None) or LLMUsage(model, status=failed)
            self.usage.append(llm_row(s, "bo_chat", "sync", usage))
            log.warning("chat_llm_fallback", chat_id=self.chat_id, status=usage.status)
            return None
        verdict = bc.parse_verdict(result.text)
        if verdict is None:
            result.usage.status = "error"
        self.usage.append(llm_row(s, "bo_chat", "sync", result.usage))
        return verdict

    def _stock(self, category: str, seed: int) -> bc.Say:
        return bc.Say(self.app.stock.pick(category, seed, any_topic=True).text)

    def _blocked(self, kind: str, seed: int, standing: bc.Standing | None) -> bc.Outcome:
        return bc.Outcome("blocked", "an_toan", [self._stock(_GUARD_LINES[kind], seed)], standing)

    # ---------- ghi ----------

    async def _commit(
        self, said: str, guard: GuardResult | None, out: bc.Outcome, *, near=(), closed: str | None = None
    ) -> dict[str, Any]:
        app, at = self.app, now()
        async with app.sessionmaker.begin() as db:
            chat = await db.get_one(BoChat, self.chat_id, with_for_update=True)
            if chat.turn_lock_at != self.locked_at:  # khóa đã hết hạn và lượt gửi lại đang chạy: nhường lượt đó
                raise ApiError("TURN_IN_PROGRESS")
            learned = None
            if out.fact:
                learned = await knowledge.add_fact(db, app.embedder, self.ai_id, out.fact, list(near))
            if out.reviewed and (row := await db.get(KnowledgeRow, out.reviewed)):
                knowledge.mark_reviewed(row, at)
            seq = await _next_seq(db, chat.id)
            kid = ChatMessage(
                id=uuid4(), chat_id=chat.id, seq=seq, client_id=self.saying.client_id, speaker="kid",
                input_mode="text" if self.saying.audio is None else "voice", masked_text=said or None,
                intent=out.intent, knowledge_id=learned.id if learned else None,
            )  # fmt: skip
            db.add(kid)
            rows = [await self._row(db, chat.id, seq + i, item, out.stance) for i, item in enumerate(out.items, 1)]
            db.add_all(rows)
            await db.flush()
            chat.standing_json = out.standing.to_json() if out.standing else None
            chat.turn_lock_at, chat.last_at = None, at
            for usage in self.usage:
                usage.family_id = self.family
                db.add(usage)
            if guard and guard.level:
                db.add(_safety_event(guard, kid.id))
            await db.flush()
            reply = {
                "heard": {"id": str(kid.id), "text": said},
                "messages": [await _message(app, db, m) for m in rows],
                "stance": out.stance,
                "learned": knowledge.view(learned, at) if learned else None,
                "memory": await knowledge.memory_view(db, self.ai_id),
                "closed": closed,
            }
            kid.reply_json = {**reply, "memory": None}  # phát lại thì đọc trí nhớ lúc đó
        took = int((time.monotonic() - self.started) * 1000)
        log.info("chat_turn", chat_id=self.chat_id, intent=out.intent, stance=out.stance, ms=took)
        return reply

    async def _row(self, db: AsyncSession, chat_id: UUID, seq: int, item: bc.Say | bc.ShowCard, stance: str) -> ChatMessage:
        if isinstance(item, bc.ShowCard):
            part = await knowledge.lesson_part(self.app, db, item.ku_id)
            assert part is not None and part.card is not None  # `to_note` chỉ giữ `ku_id` khi có thẻ
            return ChatMessage(id=uuid4(), chat_id=chat_id, seq=seq, speaker="card", truth_card_id=part.card.id)
        return ChatMessage(
            id=uuid4(), chat_id=chat_id, seq=seq, speaker="bo", masked_text=item.text, knowledge_id=item.note_id,
            reply_json={"stance": stance},
        )  # fmt: skip


def _safety_event(guard: GuardResult, message_id: UUID) -> SafetyEvent:
    action = {"L1": "stock_redirect", "L2": "masked_blocked_llm"}.get(guard.level or "")
    if action is None:
        action = "routed_to_safeguarding" if guard.category == "abuse_signal" else "parent_notified"
    return SafetyEvent(
        chat_message_id=message_id, stage="input", level=guard.level, category=guard.category or "pii",
        matched_rule=guard.matched_rule or ",".join(guard.pii_hits) or "L1", action_taken=action,
    )  # fmt: skip
