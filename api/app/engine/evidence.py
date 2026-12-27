"""Từ bằng chứng của một lượt (mệnh đề toán + Analyzer) ra cập nhật bộ nhớ (§11.2.3, §11.2.6)."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from difflib import SequenceMatcher
from fractions import Fraction
from uuid import UUID

from app.engine.analyzer import TurnAnalysis, claims_for_ku, detect_misconception
from app.engine.math_check import Claim, Stance, child_is_right, claim_kind, extract_claims
from app.engine.types import (
    ASSEMBLED,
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
    Misconception,
)

QUOTE_LIMIT = 160
COPY_MIN_WORDS, COPY_RATIO = 6, 0.9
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
    # Cùng một lượt mà code đã tìm ra lỗi thì Analyzer không đổi lỗi đó thành phỏng đoán của mình
    if same_session and u.turn_seq == current.source_turn_seq and current.status == u.status == WRONG:
        if current.updated_by != "analyzer" and u.updated_by == "analyzer":
            return current
    # Đã giảng bằng lời thì lắp thẻ thêm không làm mất lời giảng đó
    if same_session and current.status == u.status == CORRECT and u.updated_by in ASSEMBLED:
        if current.updated_by not in ASSEMBLED:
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
        updated_by=u.updated_by,
    )


def rule_card(concept: Concept, ku_id: UUID) -> KnowledgeCard | None:
    """Thẻ của đúng KU này, không mượn thẻ của phần khác."""
    return next((c for c in concept.cards if c.ku_id == ku_id), None)


def copied_from_guide(concept: Concept, text: str, guides: Iterable[UUID]) -> UUID | None:
    """KU mà bé vừa đọc lại gần như nguyên văn Bí kíp. Đọc lại thì chưa phải là dạy: Bơ xin thêm ví dụ của bé."""
    said = _words(text)
    if len(said) < COPY_MIN_WORDS:
        return None
    for ku_id in guides:
        card = rule_card(concept, ku_id)
        if card is None:
            continue
        match = SequenceMatcher(None, said, _words(card.rule_text), autojunk=False)
        if sum(b.size for b in match.get_matching_blocks()) >= COPY_RATIO * len(said):
            return ku_id
    return None


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def own_claims(concept: Concept, ku_id: UUID, claims: Sequence[Claim], seen: Collection[UUID]) -> list[Claim]:
    """Mệnh đề bé tự nghĩ ra. Phép tính in trên thẻ chỉ bị loại khi bé đã thấy thẻ đó (`seen`)."""
    card = rule_card(concept, ku_id) if ku_id in seen else None
    printed = {str(c) for c in extract_claims(card.example_text)} if card else set()
    return [c for c in claims if str(c) not in printed]


def without_copies(
    concept: Concept, updates: Iterable[MemoryUpdate], text: str, claims: Sequence[Claim], guides: Collection[UUID]
) -> list[MemoryUpdate]:
    """Bỏ các ghi nhận "đúng" chỉ dựa vào chữ hoặc phép tính có sẵn trong Bí kíp bé đã mở."""
    copied = copied_from_guide(concept, text, guides)

    def kept(u: MemoryUpdate) -> bool:
        if u.status != CORRECT or u.ku_id not in guides:
            return True
        if u.ku_id == copied and not own_claims(concept, u.ku_id, claims, guides):
            return False
        ku = concept.ku(u.ku_id)
        if u.updated_by != "math_check" or ku is None:
            return True
        return shows_example(ku, own_claims(concept, u.ku_id, claims, guides))

    return [u for u in updates if kept(u)]


def printed_example(concept: Concept, claims: Sequence[Claim], guides: Collection[UUID]) -> UUID | None:
    """KU mà bé chỉ nêu lại đúng ví dụ in trên thẻ."""
    for ku_id in guides:
        ku = concept.ku(ku_id)
        if ku and shows_example(ku, claims) and not own_claims(concept, ku_id, claims, guides):
            return ku_id
    return None


def own_example_updates(
    concept: Concept,
    claims: Sequence[Claim],
    quote: str | None,
    seq: int,
    ku_ids: Iterable[UUID],
    seen: Collection[UUID],
) -> list[MemoryUpdate]:
    """Một phép tính đúng do bé tự nghĩ thường chưa đủ cho KU quy tắc. Nó đủ khi bé đã nêu quy tắc theo cách khác:
    lắp thẻ đúng, đọc lại Bí kíp, hoặc vừa thấy phép tính theo quy tắc cũ của mình ra kết quả lạ."""
    if any(child_is_right(c) is False for c in claims):
        return []
    out = []
    for ku_id in ku_ids:
        ku = concept.ku(ku_id)
        if ku and shows_example(ku, own_claims(concept, ku_id, claims, seen)):
            out.append(MemoryUpdate(ku_id, CORRECT, None, quote, "math_check", seq))
    return out


# ---------- Lắp thẻ, thang cứu trợ ----------


def tile_sentence(ku: KnowledgeUnit, pick: Mapping[str, str]) -> str | None:
    """Câu bé vừa lắp. None nếu thẻ không có thật hoặc còn ô trống."""
    if not ku.rule_builder:
        return None
    words = {
        slot["id"]: option["text"]
        for slot in ku.rule_builder["slots"]
        for option in slot["options"]
        if pick.get(slot["id"]) == option["id"]
    }
    if set(words) != set(pick) or len(words) != len(ku.rule_builder["slots"]):
        return None
    return ku.rule_builder["frame"].format(**words)


def tile_update(concept: Concept, ku: KnowledgeUnit, pick: Mapping[str, str], seq: int) -> MemoryUpdate:
    """Kết luận do người soạn chốt sẵn cho từng cách lắp (A19), không ai phải đoán."""
    result = next(o["result"] for o in ku.rule_builder["outcomes"] if o["pick"] == dict(pick))
    quote = tile_sentence(ku, pick)
    if result in ("correct", "unclear"):
        return MemoryUpdate(ku.id, CORRECT if result == "correct" else UNCLEAR, None, quote, "rule_builder", seq)
    mc = next(m for m in concept.misconceptions if m.code == result)
    return MemoryUpdate(ku.id, WRONG, mc.id, quote, "rule_builder", seq)


def applied_example(concept: Concept, item: MemoryItem | None) -> str | None:
    """Phép tính Bơ sẽ làm ra nếu theo đúng điều đang nhớ, để bé nhìn vào "não" mà tự thấy."""
    ku = concept.ku(item.ku_id) if item else None
    if ku is None or not ku.rule_builder or item.status not in (CORRECT, WRONG):
        return None
    mc = concept.misconception(item.misconception_id) if item.misconception_id else None
    wanted = "correct" if item.status == CORRECT else mc.code if mc else None
    fits = [o for o in ku.rule_builder["outcomes"] if o["result"] == wanted]
    # Hai cách lắp có thể cùng một lỗi: lấy đúng cách bé đã lắp nếu có
    fits.sort(key=lambda o: tile_sentence(ku, o["pick"]) != item.evidence_quote)
    return fits[0]["check"] if fits else None


def laddered(concept: Concept, misconception_id: UUID | None) -> Misconception | None:
    """Lỗi hiểu sai có thang cứu trợ. Bé nói y câu sai của Bơ thì lấy thang của lỗi cùng kiểu, cùng KU."""
    mc = concept.misconception(misconception_id) if misconception_id else None
    if mc is None or mc.ladder:
        return mc
    twins = (m for m in concept.misconceptions if m.ku_id == mc.ku_id and m.ladder and m.detector_kind)
    return next((m for m in twins if m.detector_kind == mc.detector_kind), None)


def widget_matches(shaded: int, parts: int, card: KnowledgeCard | None) -> bool:
    """Bé tô lại phân số của thẻ. Thẻ so sánh vẽ hai thanh nên thanh nào cũng được; thẻ cộng, trừ thì phải là kết quả."""
    if card is None or not card.reinforce_widget:
        return False
    target = card.reinforce_widget
    claims = extract_claims(card.example_text)
    sums = any(c.kind in ("add", "sub") for c in claims)
    sides = [f.value for c in claims if c.op in ("<", ">") and not sums for f in (c.left, c.right) if f]
    return Fraction(shaded, parts) in (Fraction(target["target_shaded"], target["parts"]), *sides)
