"""Từ bằng chứng của một lượt (mệnh đề toán + Analyzer) ra cập nhật bộ nhớ (§11.2.3, §11.2.6)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from fractions import Fraction
from uuid import UUID

from app.engine.analyzer import TurnAnalysis, claims_for_ku, detect_misconception
from app.engine.math_check import Claim, Stance, child_is_right, claim_kind, extract_claims
from app.engine.types import (
    CORRECT,
    NOT_TAUGHT,
    UNCLEAR,
    WRONG,
    Concept,
    KnowledgeCard,
    KnowledgeUnit,
    Memory,
    MemoryItem,
    MemoryUpdate,
)

QUOTE_LIMIT = 160
# KU loại này được chứng minh bằng một ví dụ đúng. KU `rule` thì không: "3/4 > 1/4 vì 4 là số chẵn" có
# kết quả đúng nhưng lý do sai, nên một phép so sánh đúng không đủ để ghi `taught_correct`.
EXAMPLE_TYPES = ("comparison", "representation")
RESTATED = ("reinforce", "quiz_repair")  # nguồn của lời bé nói lại sau khi xem thẻ


def quote_of(masked_text: str | None, limit: int = QUOTE_LIMIT) -> str | None:
    text = " ".join((masked_text or "").split())
    if not text:
        return None
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def shows_example(ku: KnowledgeUnit, claims: Sequence[Claim]) -> bool:
    """Bé nêu một ví dụ đúng thuộc KU. "1/2 không bằng 1/6" thì đúng, nhưng chưa cho thấy hai phân số nào bằng nhau."""
    return any(
        child_is_right(c) and not (c.stance is Stance.DENIED and claim_kind(c) == "equal" and "equal" in ku.claim_kinds)
        for c in claims_for_ku(ku, claims)
    )


def math_updates(concept: Concept, claims: Sequence[Claim], quote: str | None, seq: int) -> list[MemoryUpdate]:
    """Cập nhật tất định, có ngay trong lượt, không chờ Analyzer."""
    out: dict[UUID, MemoryUpdate] = {}
    for claim in claims:
        if child_is_right(claim) is False and (mc := detect_misconception(concept, claim)):
            out[mc.ku_id] = MemoryUpdate(mc.ku_id, WRONG, mc.id, quote, "math_check", seq)
    if any(child_is_right(c) is False for c in claims):
        return list(out.values())  # câu có mệnh đề sai thì không ghi nhận phần đúng
    for ku in concept.kus:
        if ku.evidence_type in EXAMPLE_TYPES and shows_example(ku, claims):
            out[ku.id] = MemoryUpdate(ku.id, CORRECT, None, quote, "math_check", seq)
    return list(out.values())


def analyzer_updates(analysis: TurnAnalysis | None, quote: str | None, seq: int) -> list[MemoryUpdate]:
    if analysis is None or analysis.status != "ok":
        return []
    return [MemoryUpdate(v.ku_id, v.status, v.misconception_id, quote, "analyzer", seq) for v in analysis.verdicts]


def apply_updates(memory: Memory, updates: Iterable[MemoryUpdate], session_id: UUID) -> dict[UUID, MemoryItem]:
    """Upsert đơn điệu theo số lượt: kết quả chấm của lượt cũ không ghi đè lượt mới (nhật ký D1)."""
    result = dict(memory)
    for u in updates:
        current = result.get(u.ku_id) or MemoryItem(u.ku_id)
        merged = merge(current, u, session_id)
        if merged is not current:
            result[u.ku_id] = merged
    return result


def merge(current: MemoryItem, u: MemoryUpdate, session_id: UUID) -> MemoryItem:
    same_session = current.last_session_id == session_id
    if same_session and u.turn_seq < current.source_turn_seq:
        return current
    # `unclear` chỉ ghi đè `not_taught`; không bao giờ kéo lùi điều đã rõ
    if u.status == UNCLEAR and current.status in (CORRECT, WRONG, UNCLEAR):
        return current
    # Cùng một lượt: kết quả tất định "sai" thắng Analyzer "đúng"
    if same_session and u.turn_seq == current.source_turn_seq and current.status == WRONG and u.status == CORRECT:
        return current
    quote = u.evidence_quote
    if same_session and current.status == u.status == CORRECT and u.updated_by in RESTATED:
        quote = current.evidence_quote or quote  # câu nói lại ngắn không thay lời giảng
    return MemoryItem(
        ku_id=u.ku_id,
        status=u.status,
        misconception_id=u.misconception_id if u.status == WRONG else None,
        evidence_quote=quote if u.status != NOT_TAUGHT else None,
        last_session_id=session_id,
        source_turn_seq=u.turn_seq,
    )


def widget_matches(shaded: int, parts: int, card: KnowledgeCard | None) -> bool:
    """Bé tô lại phân số của thẻ. Thẻ so sánh vẽ hai thanh nên thanh nào cũng được; thẻ cộng, trừ thì phải là kết quả."""
    if card is None or not card.reinforce_widget:
        return False
    target = card.reinforce_widget
    claims = extract_claims(card.example_text)
    sums = any(c.kind in ("add", "sub") for c in claims)
    sides = [f.value for c in claims if c.op in ("<", ">") and not sums for f in (c.left, c.right) if f]
    return Fraction(shaded, parts) in (Fraction(target["target_shaded"], target["parts"]), *sides)
