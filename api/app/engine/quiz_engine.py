"""Quiz tất định (§11.4). Không LLM. `kid_verification_signal` không bao giờ là đầu vào ở đây."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from app.engine.types import CORRECT, NOT_TAUGHT, UNCLEAR, WRONG, Concept, Memory, QuizItem, status_of

MAX_ITEMS = 3
MAX_RETAKE = 2


@dataclass(frozen=True)
class PickedItem:
    item: QuizItem
    is_review: bool


@dataclass(frozen=True)
class BoAnswer:
    option_id: str
    reason_code: str
    ku_id: UUID | None  # KU để trích lời bé, và để chọn Thẻ Sự Thật


def select_quiz_items(
    memory: Memory,
    concept: Concept,
    review: Concept | None = None,
    recent_item_ids: Collection[UUID] = (),
) -> list[PickedItem]:
    """1–2 câu của khái niệm hiện tại + 1 câu ôn (`pick_review`; không có thì thêm câu của khái niệm hiện tại).
    Cùng đầu vào luôn cho cùng kết quả.

    `recent_item_ids` (câu đã ra trong 3 phiên gần nhất) đẩy câu cũ xuống sau câu mới cùng mức ưu tiên,
    để buổi thứ hai của cùng khái niệm không lặp lại y nguyên bộ câu.
    """

    def need(item: QuizItem) -> int:
        """0: lộ lỗi hiểu sai; 1: chưa dạy/chưa rõ; 2: Bơ làm đúng được."""
        statuses = [status_of(memory, k) for k in item.required_ku_ids]
        if WRONG in statuses:
            return 0
        return 1 if NOT_TAUGHT in statuses or UNCLEAR in statuses else 2

    def key(item: QuizItem) -> tuple[int, bool, int, str]:
        return (need(item), item.id in recent_item_ids, item.difficulty, item.code)

    ranked = sorted(concept.quiz_items, key=key)
    # Mỗi phần Bơ đang nhớ sai đều phải vào bài thi: Thẻ Sự Thật của phần đó hiện ở câu thi (§11.4.7)
    must = _cover_wrong(ranked, memory, concept)
    if len(must) >= 2:
        success = [i for i in ranked if need(i) == 2][: MAX_ITEMS - len(must)]
        return [PickedItem(i, False) for i in [*must, *success]]
    picked = _spread_over_kus(ranked, 2)
    # Có ít nhất 1 câu Bơ làm đúng (nếu tồn tại) để bé thấy mình đã dạy thành công
    if len(picked) == 2 and all(need(i) < 2 for i in picked):
        success = next((i for i in ranked if need(i) == 2), None)
        if success:
            picked[1] = success
    result = [PickedItem(i, False) for i in picked]
    if review and review.quiz_items:
        result.append(PickedItem(min(review.quiz_items, key=key), True))
    else:
        rest = [i for i in ranked if i not in picked]
        result += [PickedItem(i, False) for i in _spread_over_kus(rest, 1, taken=picked)]
    return result[:MAX_ITEMS]


def _cover_wrong(ranked: Sequence[QuizItem], memory: Memory, concept: Concept) -> list[QuizItem]:
    must: list[QuizItem] = []
    for ku in sorted(concept.kus, key=lambda k: k.order_index):
        if status_of(memory, ku.id) != WRONG or any(ku.id in i.required_ku_ids for i in must):
            continue
        # Câu chỉ hỏi đúng phần này trước: câu hỏi nhiều phần có thể lộ lỗi của phần khác
        about = sorted((i for i in ranked if ku.id in i.required_ku_ids), key=lambda i: len(i.required_ku_ids))
        must += about[:1]
    return must[:MAX_ITEMS]


def retake_item(memory: Memory, concept: Concept, ku_id: UUID | None, used: Collection[UUID]) -> QuizItem | None:
    """Câu thi lại cho phần Bơ vừa làm sai (§11.4.8): chỉ khi bé đã dạy lại phần đó, và luôn là câu chưa ra."""
    if ku_id is None or status_of(memory, ku_id) != CORRECT:
        return None
    fresh = [i for i in concept.quiz_items if i.required_ku_ids == (ku_id,) and i.id not in used]
    return min(fresh, key=lambda i: (i.difficulty, i.code), default=None)


def _spread_over_kus(ranked: Sequence[QuizItem], count: int, taken: Sequence[QuizItem] = ()) -> list[QuizItem]:
    """Lấy lần lượt theo thứ hạng, ưu tiên câu chạm KU chưa được hỏi."""
    chosen: list[QuizItem] = []
    seen = {k for i in taken for k in i.required_ku_ids}
    for item in ranked:
        if len(chosen) < count and not seen.issuperset(item.required_ku_ids):
            chosen.append(item)
            seen.update(item.required_ku_ids)
    for item in ranked:
        if len(chosen) < count and item not in chosen:
            chosen.append(item)
    return chosen


def pick_review(concept: Concept, lessons: Sequence[Concept], memory: Memory) -> Concept | None:
    """Bài để lấy câu ôn: chỉ bài đứng trước mà bé đã dạy. Ưu tiên bài còn phần sai hoặc mờ, rồi bài tiên quyết,
    rồi bài gần nhất. Chưa dạy bài nào thì không ôn, kẻo Bơ bí ở bài bé chưa học."""

    def rank(lesson: Concept) -> tuple[bool, bool, int]:
        fuzzy = any(status_of(memory, k.id) in (WRONG, UNCLEAR) for k in lesson.kus)
        return (not fuzzy, lesson.id != concept.prerequisite_id, -lesson.order_index)

    taught = [
        lesson
        for lesson in lessons
        if lesson.order_index < concept.order_index and any(status_of(memory, k.id) != NOT_TAUGHT for k in lesson.kus)
    ]
    return min(taught, key=rank, default=None)


def decide_bo_answer(item: QuizItem, memory: Memory, ku_orders: Mapping[UUID, int]) -> BoAnswer:
    required = sorted(item.required_ku_ids, key=lambda k: ku_orders.get(k, 99))
    by_misconception = {
        o.maps_to_misconception_id: o.id for o in item.options if o.maps_to_misconception_id not in (None, NOT_TAUGHT)
    }
    blank = item.not_taught_option_id or item.fallback_wrong_option_id
    if blank is None:
        raise ValueError(f"{item.code}: thiếu not_taught_option_id và fallback_wrong_option_id")

    # 1) Bé dạy SAI → Bơ chọn đúng phương án nhiễu của lỗi đó
    wrong = [m for k in required if (m := memory.get(k)) and m.status == WRONG]
    for m in wrong:
        if (option := by_misconception.get(str(m.misconception_id))) is not None:
            return BoAnswer(option, "TAUGHT_WRONG", m.ku_id)
    if wrong:
        return BoAnswer(blank, "TAUGHT_WRONG_UNMAPPED", wrong[0].ku_id)

    # 2) Dạy ĐỦ và ĐÚNG → Bơ chọn đáp án đúng
    if all(status_of(memory, k) == CORRECT for k in required):
        return BoAnswer(item.correct_option_id, "ALL_TAUGHT", required[0])

    # 3) Chưa dạy / chưa rõ → "Bơ chưa được dạy phần này"
    missing = next((k for k in required if status_of(memory, k) == NOT_TAUGHT), None)
    if missing is not None:
        return BoAnswer(blank, "NOT_TAUGHT", missing)
    unclear = next(k for k in required if status_of(memory, k) != CORRECT)
    return BoAnswer(blank, "UNCLEAR_AS_NOT_TAUGHT", unclear)


def verify_mode(item: QuizItem, answer: BoAnswer) -> str:
    """Khi Bơ nói "chưa được dạy", hỏi bé "Bơ làm đúng hay sai?" là vô nghĩa: Bơ trung thực nên bé bấm
    "đúng" cũng hợp lý. Trường hợp đó chuyển thẳng sang "dạy Bơ ngay", không tính vào kỹ năng kiểm chứng."""
    return "teach_now" if answer.option_id == item.not_taught_option_id else "judge"


def explain(item: QuizItem, answer: BoAnswer, memory: Memory) -> tuple[str, str]:
    """(text, source). Chỉ trích lời bé hoặc câu mẫu; không nêu quy tắc, không lộ đáp án (§11.4.4)."""
    chosen = item.option(answer.option_id).text
    m = memory.get(answer.ku_id) if answer.ku_id else None
    quote = (m.evidence_quote or "").strip().rstrip(".!?…") if m else ""
    if answer.reason_code == "TAUGHT_WRONG" and quote:
        return f"Bơ chọn {chosen} vì bạn nhỏ dạy Bơ: “{_clip(quote)}” đó!", "quote"
    if answer.reason_code == "ALL_TAUGHT" and quote:
        return f"Bơ chọn {chosen} vì bạn nhỏ bảo: “{_clip(quote)}” đó!", "quote"
    if answer.reason_code in ("TAUGHT_WRONG", "ALL_TAUGHT"):
        return f"Bơ chọn {chosen}, Bơ nhớ bạn nhỏ dạy vậy đó!", "template"
    if answer.reason_code == "NOT_TAUGHT":
        return "Phần này Bơ chưa được dạy nên Bơ chưa dám chọn.", "stock"
    return "Phần này Bơ nhớ hơi mờ nên Bơ chưa dám chọn.", "stock"


def _clip(text: str, limit: int = 120) -> str:
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"
