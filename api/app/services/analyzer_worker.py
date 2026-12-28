"""Chấm nền các lượt TEACHING theo cặp (nhật ký D1), và lượt bắt lỗi mà code đã tự kết luận được.

Hàng đợi chính là bảng `turns`: lượt bé có `analyzer_mode='async'` và `eval_json IS NULL` là đang chờ.
Tiến trình chết giữa chừng thì không mất việc. Mỗi phiên chỉ có một người chấm tại một thời điểm.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import and_, or_, select, update

from app.core.cost_logger import llm_row
from app.engine.analyzer import TurnAnalysis, TurnToAnalyze, analyze
from app.engine.evidence import analyzer_updates, apply_updates, quote_of, without_copies
from app.engine.math_check import extract_claims
from app.engine.types import Concept, State, Step
from app.models import Family, LearningSession, MemoryRow, SafetyEvent, Turn
from app.services import limits
from app.services.container import Container
from app.services.state import add_bo_turn, load_memory, load_snapshot, now, save_memory, support_of

BATCH = 2


def to_analyze(turn: Turn) -> TurnToAnalyze:
    # Lượt bị chặn vì PII không vào hàng đợi, nên masked_text của các lượt này giữ nguyên phân số
    return TurnToAnalyze(turn.masked_text or "", extract_claims(turn.masked_text or ""))


async def pending_turns(db, session_id: UUID) -> Sequence[Turn]:
    query = select(Turn).where(
        Turn.session_id == session_id, Turn.speaker == "kid", Turn.analyzer_mode == "async", Turn.eval_json.is_(None)
    )
    return (await db.scalars(query.order_by(Turn.seq))).all()


async def record(db, app: Container, s: LearningSession, turns: Sequence[Turn], results: Sequence[TurnAnalysis]) -> None:
    """Ghi kết quả chấm và hợp nhất vào bộ nhớ theo thứ tự lượt."""
    before = await load_memory(db, s.ai_student_id)
    memory = before
    # Chấm bù cho buổi đã đóng (máy chủ khởi động lại): không đè điều bé đã dạy lại ở buổi sau
    later = select(LearningSession.id).where(
        LearningSession.student_id == s.student_id, LearningSession.started_at > s.started_at
    )
    newer = set(await db.scalars(later)) if s.ended_at else set()
    retaught = {ku_id for ku_id, item in before.items() if item.last_session_id in newer}
    for turn, result in zip(turns, results, strict=True):
        turn.eval_json = {**(turn.eval_json or {}), **result.to_json()}
        if result.safety:
            await _stop_for_safety(db, app, s, turn)
            continue
        found = analyzer_updates(result, quote_of(turn.masked_text), turn.seq)
        if turn.turn_kind in (State.WARMUP, State.TEACHING):
            concept, text = await app.content.by_id(s.concept_id), turn.masked_text or ""
            found = without_copies(concept, found, text, extract_claims(text), support_of(s).guides)
        updates = [u for u in found if u.ku_id not in retaught]
        after = apply_updates(memory, updates, s.id)
        await save_memory(db, s.ai_student_id, memory, after, turn.id)
        memory = after


async def _stop_for_safety(db, app: Container, s: LearningSession, turn: Turn) -> None:
    """Lời bé kể không được thành "bằng chứng" trong Sổ tay: báo cáo trích Sổ tay, mà người đọc báo cáo có thể
    chính là người gây hại (§11.7.2)."""
    # Tìm cả theo lời: Sổ tay có thể còn giữ câu này trong khi `source_turn_id` đã sang lượt bé nói lại
    kept = and_(MemoryRow.ai_student_id == s.ai_student_id, MemoryRow.evidence_quote == quote_of(turn.masked_text))
    await db.execute(update(MemoryRow).where(or_(MemoryRow.source_turn_id == turn.id, kept)).values(evidence_quote=None))
    db.add(
        SafetyEvent(
            session_id=s.id, turn_id=turn.id, stage="analyzer", level="L3", category="abuse_signal",
            matched_rule="ANALYZER_SAFETY", action_taken="routed_to_safeguarding",
        )
    )  # fmt: skip
    if s.ended_at is None:
        s.state, s.phase_step = State.SAFETY_PAUSED, Step.NONE
        s.ended_at, s.end_reason = now(), "safety_pause"
        line = app.stock.pick("safety_abuse", turn.seq)
        await add_bo_turn(db, s.id, State.TEACHING, "SAFETY_REPLY", line.text, stock_line_id=line.id)


async def drain_session(app: Container, session_id: UUID, *, minimum: int = 1) -> None:
    """Chấm hết các lượt đang chờ. `minimum=2` để chờ đủ cặp rồi mới gọi LLM."""
    async with app.analyzer_locks[session_id]:
        while True:
            async with app.sessionmaker() as db:
                s = await db.get(LearningSession, session_id)
                if s is None:
                    return
                batch = (await pending_turns(db, session_id))[:BATCH]
                if len(batch) < minimum or not batch:
                    return
                concept: Concept = await app.content.by_id(s.concept_id)
                family = await family_of(db, s.student_id)
                budget = await limits.budget(db, app.settings, family, float(s.cost_vnd_accum))
            usage = None
            if budget.allows("analyzer"):
                results, usage = await analyze(
                    app.llm,
                    system_prompt=app.analyzer_prompt,
                    concept=concept,
                    phase=State.TEACHING,
                    turns=[to_analyze(t) for t in batch],
                    timeout_s=app.settings.analyzer_background_timeout_s,
                )
            else:
                results = [TurnAnalysis(status="error") for _ in batch]
            async with app.sessionmaker.begin() as db:
                s = await db.get_one(LearningSession, session_id, with_for_update=True)
                turns = [await db.get_one(Turn, t.id) for t in batch]
                await record(db, app, s, turns, results)
                if usage:
                    row = llm_row(app.settings, "analyzer", "async", usage)
                    row.session_id, row.family_id, row.turn_id = session_id, family, batch[-1].id
                    db.add(row)
                    s.cost_vnd_accum += row.cost_vnd
                await db.flush()
                if s.state == State.TEACHING:
                    (await load_snapshot(db, app, s)).refresh_concept_state()
                rebuild = s.ended_at is not None and any(r.safety for r in results)
            if rebuild:
                from app.jobs.post_session import create_report

                app.spawn(create_report(app, session_id), "report")


async def flush(app: Container, session_id: UUID, timeout_s: float = 4.0) -> None:
    """Chờ chấm xong trước một quyết định lớn (mở quiz, tổng kết). Quá hạn thì đi tiếp với cái đang có.
    Hạn dài hơn `analyzer_background_timeout_s` để không bỏ lỡ lời gọi sắp xong."""
    # Không hủy lời gọi LLM đang dở: vẫn mất tiền mà lượt đó lại phải chấm lại
    await asyncio.wait({app.spawn(drain_session(app, session_id), "analyzer")}, timeout=timeout_s)


async def family_of(db, student_id: UUID) -> UUID | None:
    """Mã hộ để cộng trần tháng: phụ huynh đầu tiên của bé."""
    query = select(Family.parent_id).where(Family.student_id == student_id).order_by(Family.created_at, Family.parent_id)
    return await db.scalar(query.limit(1))
