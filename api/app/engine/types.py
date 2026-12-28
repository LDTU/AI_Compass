"""Kiểu dữ liệu của lõi. Không import DB hay I/O, để engine test được với dữ liệu giả lập."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any
from uuid import UUID

NOT_TAUGHT = "not_taught"
CORRECT = "taught_correct"
WRONG = "taught_wrong"
UNCLEAR = "unclear"


class State(StrEnum):
    WARMUP = "WARMUP"
    TEACHING = "TEACHING"
    CHALLENGE = "CHALLENGE"
    QUIZ = "QUIZ"
    SUMMARY = "SUMMARY"
    PAUSED = "PAUSED"
    SAFETY_PAUSED = "SAFETY_PAUSED"
    ABORTED = "ABORTED"


class Step(StrEnum):
    NONE = "NONE"
    CHALLENGE_ANNOUNCE = "CHALLENGE_ANNOUNCE"
    CHALLENGE_ACTIVE = "CHALLENGE_ACTIVE"
    TRUTH_CARD = "TRUTH_CARD"
    REINFORCE = "REINFORCE"
    HINT_REVIEW = "HINT_REVIEW"
    QUIZ_ITEM = "QUIZ_ITEM"
    QUIZ_VERIFY = "QUIZ_VERIFY"
    QUIZ_REPAIR = "QUIZ_REPAIR"
    QUIZ_CARD = "QUIZ_CARD"
    RULE_REVIEW = "RULE_REVIEW"
    TWO_CHOICES = "TWO_CHOICES"


# ---------- Nội dung tĩnh ----------


@dataclass(frozen=True)
class KnowledgeUnit:
    id: UUID
    code: str
    title: str
    naive_prompt: str
    hint_text: str
    evidence_type: str = "rule"  # rule | comparison | representation
    claim_kinds: tuple[str, ...] = ()
    is_core: bool = True
    order_index: int = 1
    parent_prompt: str | None = None  # nội dung phát hành trước 0.3.0 chưa có
    rule_builder: Mapping[str, Any] | None = None  # {"frame", "slots", "outcomes"} (§11.6.6)


@dataclass(frozen=True)
class Misconception:
    id: UUID
    code: str
    ku_id: UUID
    type: str  # misunderstanding | fake_fact
    statement: str
    detector_kind: str | None = None
    difficulty: int = 1
    ladder: Mapping[str, str] | None = None  # {"counterexample", "right", "wrong"} (§11.4.7)
    work: Mapping[str, Any] | None = None  # {"problem", "steps", "error_step"} (§11.5.5)


@dataclass(frozen=True)
class KnowledgeCard:
    id: UUID
    code: str
    ku_id: UUID | None
    rule_text: str
    example_text: str
    common_trap: str | None
    source_ref: str
    reinforce_widget: Mapping[str, int] | None = None  # {"parts", "target_shaded"}
    secret_words: tuple[str, ...] = ()  # chữ "mực tàng hình" trong Bí kíp, là đoạn con của rule_text


@dataclass(frozen=True)
class QuizOption:
    id: str
    text: str
    maps_to_misconception_id: str | None = None  # UUID dạng chuỗi | "not_taught" | None


@dataclass(frozen=True)
class QuizItem:
    id: UUID
    code: str
    concept_id: UUID
    question_text: str
    required_ku_ids: tuple[UUID, ...]
    options: tuple[QuizOption, ...]
    correct_option_id: str
    not_taught_option_id: str | None
    fallback_wrong_option_id: str | None = None
    difficulty: int = 1

    def option(self, option_id: str) -> QuizOption:
        return next(o for o in self.options if o.id == option_id)


@dataclass(frozen=True)
class Concept:
    id: UUID
    code: str
    name: str
    order_index: int
    anchor_problem: str
    kus: tuple[KnowledgeUnit, ...]
    misconceptions: tuple[Misconception, ...]
    cards: tuple[KnowledgeCard, ...]
    quiz_items: tuple[QuizItem, ...]
    prerequisite_id: UUID | None = None
    anchor_widget: Mapping[str, int] | None = None
    content_version: str = "0.0.0"

    @property
    def draws(self) -> bool:
        """Bài phân số: có thanh tô hình. Bài khác thì Bơ không mời bé tô, và không nhắc tới phân số."""
        return any(k.claim_kinds for k in self.kus)

    @property
    def core_ku_ids(self) -> list[UUID]:
        return [k.id for k in self.kus if k.is_core]

    def ku(self, ku_id: UUID) -> KnowledgeUnit | None:
        return next((k for k in self.kus if k.id == ku_id), None)

    def misconception(self, mc_id: UUID) -> Misconception | None:
        return next((m for m in self.misconceptions if m.id == mc_id), None)

    def card_for_ku(self, ku_id: UUID | None) -> KnowledgeCard | None:
        return next((c for c in self.cards if c.ku_id == ku_id), None) or next(iter(self.cards), None)


# ---------- Bộ nhớ của Bơ ----------


@dataclass(frozen=True)
class MemoryItem:
    ku_id: UUID
    status: str = NOT_TAUGHT
    misconception_id: UUID | None = None
    evidence_quote: str | None = None
    last_session_id: UUID | None = None
    source_turn_seq: int = 0
    updated_by: str = "analyzer"


Memory = Mapping[UUID, MemoryItem]


def status_of(memory: Memory, ku_id: UUID) -> str:
    """Không có dòng = chưa được dạy (không tạo sẵn dòng `not_taught`, nhật ký A10)."""
    item = memory.get(ku_id)
    return item.status if item else NOT_TAUGHT


def taught_this_session(memory: Memory, session_id: UUID) -> dict[UUID, MemoryItem]:
    """Chỉ những gì bé dạy TRONG phiên này. Mastery Gate dùng tập này, nếu không thì buổi thứ hai của
    cùng khái niệm sẽ mở gate trước khi bé nói câu nào (§11.1.3)."""
    return {k: m for k, m in memory.items() if m.last_session_id == session_id}


@dataclass(frozen=True)
class MemoryUpdate:
    ku_id: UUID
    status: str
    misconception_id: UUID | None = None
    evidence_quote: str | None = None
    updated_by: str = "analyzer"
    turn_seq: int = 0


# Ghi nhận từ thẻ lắp hay hai lựa chọn là thật, nhưng chưa phải lời bé tự giảng (§11.6.6)
ASSEMBLED = ("rule_builder", "two_choices")

# ---------- Phiên & lượt ----------


@dataclass(frozen=True)
class Rung:
    """Bé đang ở nấc nào của thang cứu trợ với một KU (§11.4.7)."""

    tier: int  # 1 Bơ làm thử rồi thấy lạ · 2 cùng tra Bí kíp · 3 chọn một trong hai
    misconception_id: UUID
    card_shown: bool = False  # Bơ đã nói một phép tính sai mà Thẻ Sự Thật chưa hiện thì đây là món nợ


@dataclass
class Support:
    """`sessions.support_json`: những gì phiên cần nhớ mà không thuộc trí nhớ của Bơ."""

    guides: set[UUID] = field(default_factory=set)  # KU bé đã xem Bí kíp hoặc thẻ trong lúc dạy
    copied: set[UUID] = field(default_factory=set)  # KU bé vừa đọc lại nguyên văn Bí kíp
    ladder: dict[UUID, Rung] = field(default_factory=dict)
    marked: bool = False  # bé đã khoanh trúng bước sai của Bơ
    asked: UUID | None = None  # KU Bơ đang hỏi
    review: UUID | None = None  # KU của thẻ hoặc hai lựa chọn đang mở

    def owed(self) -> list[UUID]:
        return [ku_id for ku_id, rung in self.ladder.items() if not rung.card_shown]

    def settle(self, ku_id: UUID | None) -> None:
        """Thẻ của KU vừa hiện, bất kể vì chuyện gì: hết nợ, và từ đây đọc lại thẻ không tính là tự giảng."""
        if ku_id is None:
            return
        self.guides.add(ku_id)
        if rung := self.ladder.get(ku_id):
            self.ladder[ku_id] = replace(rung, card_shown=True)


@dataclass
class SessionView:
    """Phần của `sessions` mà engine cần đọc."""

    id: UUID
    state: State = State.WARMUP
    phase_step: Step = Step.NONE
    concept_state: str = "NOT_TAUGHT"
    teaching_turns: int = 0
    teaching_turn_budget: int = 7
    total_turns: int = 0
    off_topic_streak: int = 0
    off_topic_total: int = 0
    unclear_streak: int = 0
    silence_streak: int = 0
    is_first_challenge: bool = True
    elapsed_seconds: float = 0.0
    support: Support = field(default_factory=Support)


@dataclass
class ChallengeView:
    misconception: Misconception | None = None
    card: KnowledgeCard | None = None
    kid_turns_used: int = 0
    reinforce_attempts: int = 0
    caught_level: str = "na"


@dataclass
class RepairView:
    """Câu quiz đang ở vòng sửa."""

    card: KnowledgeCard | None = None
    ku_id: UUID | None = None
    card_shown: bool = False
    attempts: int = 0


@dataclass
class Line:
    """Một câu sẽ phát ra. `stock` tra kho câu soạn sẵn, `template` phát nguyên văn text đã duyệt,
    `speaker` gọi LLM (rơi về stock nếu LLM lỗi hoặc hết ngân sách)."""

    source: str  # stock | template | speaker
    category: str | None = None
    text: str | None = None
    audio_ref: str | None = None
    speaker: str = "bo"


@dataclass
class Decision:
    state: State
    phase_step: Step
    turn_kind: str
    action: str
    lines: list[Line] = field(default_factory=list)
    truth_card: KnowledgeCard | None = None
    ui_hint: str | None = None
    gate_timeout: bool = False
    fake_fact: Misconception | None = None
    announced: bool = False
    # Kết quả thử thách / chốt kiến thức / vòng sửa quiz, None = không đổi
    caught_level: str | None = None
    kid_turn_counted: bool = False
    reinforce_status: str | None = None
    reinforce_attempted: bool = False
    repair_status: str | None = None
    repair_attempted: bool = False
    memory: list[MemoryUpdate] = field(default_factory=list)
    # Phần đổi của `Support`, None = không đổi. Dịch vụ áp lên bản mới nhất trong DB
    rung: tuple[UUID, Rung] | None = None
    marked: bool = False
    copied: UUID | None = None
    review: UUID | None = None
    counters: dict[str, int] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)
