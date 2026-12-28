"""Turn Engine: máy trạng thái 2 tầng (§11.1). Thuần Python, không I/O.

Bất biến quan trọng nhất: không câu sai nào của Bơ được khép lại mà bé chưa thấy Thẻ Sự Thật. Mọi đường
thoát khỏi CHALLENGE_ACTIVE (hết lượt, chạm trần phiên) và khỏi một câu quiz Bơ làm sai đều đi qua thẻ.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from app.engine.analyzer import TurnAnalysis
from app.engine.evidence import laddered, quote_of, shows_example, widget_matches
from app.engine.intents import gives_reason, local_intent, wants_answer
from app.engine.math_check import Claim, child_is_right, extract_claims, same_topic
from app.engine.stock_lines import ku_audio_ref, ladder_audio_ref, misconception_audio_ref
from app.engine.types import (
    ASSEMBLED,
    CORRECT,
    NOT_TAUGHT,
    UNCLEAR,
    WRONG,
    ChallengeView,
    Concept,
    Decision,
    KnowledgeUnit,
    Line,
    Memory,
    MemoryItem,
    MemoryUpdate,
    Misconception,
    RepairView,
    Rung,
    SessionView,
    State,
    Step,
    status_of,
)

MAX_TURNS = 30
MAX_SECONDS = 12 * 60
STT_MIN_CONFIDENCE = 0.55
MAX_SILENCE = 3
MAX_OFF_TOPIC = 6
MAX_CHALLENGE_TURNS = 2
MAX_REINFORCE_ATTEMPTS = 2
MAX_REPAIR_ATTEMPTS = 2
ECHO_LIMIT = 120  # câu dài hơn thì bong bóng tràn màn điện thoại

# Các bước nhận lượt nói của bé. Bước khác trả 409 INVALID_PHASE.
TURN_STEPS = {
    (State.WARMUP, Step.NONE),
    (State.TEACHING, Step.NONE),
    (State.CHALLENGE, Step.CHALLENGE_ACTIVE),
    (State.CHALLENGE, Step.REINFORCE),
    (State.QUIZ, Step.QUIZ_REPAIR),
}
# Ba kiểu lượt không phải lời nói, mỗi kiểu chỉ có nghĩa ở một bước
KIND_STEPS = {
    "tiles": {(State.TEACHING, Step.NONE)},  # Lắp thẻ (§11.6.6)
    "choice": {(State.TEACHING, Step.TWO_CHOICES)},  # nấc 3 của thang cứu trợ (§11.4.7)
    "mark": {(State.CHALLENGE, Step.CHALLENGE_ACTIVE)},  # chấm vở của Bơ (§11.5.5)
}


def accepts(kind: str, state: str, step: str) -> bool:
    return (state, step) in KIND_STEPS.get(kind, TURN_STEPS)


PROVEN = ("math_check", "rule_builder", "two_choices")  # kết luận "sai" do code đưa ra, không phải LLM đoán
# Bước cần kết quả Analyzer ngay trong lượt (Đường 2)
SYNC_STEPS = {Step.CHALLENGE_ACTIVE, Step.REINFORCE, Step.QUIZ_REPAIR}


@dataclass(frozen=True)
class KidTurn:
    kind: str  # utterance | widget | silence | tiles | choice | mark
    text: str = ""  # masked_text
    claims: Sequence[Claim] = ()
    stt_confidence: float | None = None
    widget: tuple[int, int] | None = None  # (shaded, parts)
    guard_level: str | None = None  # L1 | L2 | L3
    guard_category: str | None = None
    verdict: str | None = None  # tiles, choice: CORRECT | WRONG | UNCLEAR, do code chấm
    step: int | None = None  # mark: bước bé khoanh, đếm từ 1

    @property
    def heard(self) -> bool:
        if self.kind != "utterance":
            return self.kind != "silence"
        low = self.stt_confidence is not None and self.stt_confidence < STT_MIN_CONFIDENCE
        return bool(self.text.strip()) and not low

    @property
    def blocked(self) -> bool:
        return self.guard_level is not None


@dataclass
class TurnContext:
    session: SessionView
    concept: Concept
    memory: Memory  # toàn bộ ký ức của Bơ, ĐÃ hợp nhất cập nhật của lượt này
    session_memory: Memory  # phần được dạy trong phiên này (dùng cho gate)
    kid: KidTurn
    seq: int = 1
    analysis: TurnAnalysis | None = None
    challenge: ChallengeView | None = None
    repair: RepairView | None = None
    used_misconceptions: Sequence[UUID] = ()  # buổi gần nhất trước
    last_asked_ku: UUID | None = None
    help_streak: int = 0  # số lần xin giúp liền trước lượt này, về cùng một KU
    last_echo_seq: int = 0  # lượt của câu dạy sai gần nhất mà Bơ đã nhắc lại
    quote: str | None = None
    copied: UUID | None = None  # KU bé vừa đọc lại nguyên văn Bí kíp mà chưa thêm gì của mình


# --------------------------------------------------------------------------------------------------
# Mastery Gate
# --------------------------------------------------------------------------------------------------


def gate_passed(memory: Memory, core_ku_ids: list[UUID]) -> bool:
    """≥ 2/3 KU lõi `taught_correct`. CHỈ nhận memory: không quiz_attempts, không kid_verification_signal."""
    if not core_ku_ids:
        return False
    n_ok = sum(1 for k in core_ku_ids if status_of(memory, k) == CORRECT)
    return 3 * n_ok >= 2 * len(core_ku_ids)  # số nguyên, không so với 0.6


def explained_in_words(memory: Memory, core_ku_ids: list[UUID]) -> bool:
    """Ít nhất một KU lõi bé đã tự giảng. Chỉ lắp thẻ đúng thì Bơ chưa đi thi được (§11.1.3)."""
    return any(status_of(memory, k) == CORRECT and memory[k].updated_by not in ASSEMBLED for k in core_ku_ids)


def ready_for_challenge(memory: Memory, core_ku_ids: list[UUID]) -> bool:
    return gate_passed(memory, core_ku_ids) and explained_in_words(memory, core_ku_ids)


def one_step_from_gate(memory: Memory, core_ku_ids: list[UUID]) -> bool:
    """Thêm một KU đúng nữa là mở gate → lượt này cần Analyzer đồng bộ (PHASE_TRANSITION)."""
    n_ok = sum(1 for k in core_ku_ids if status_of(memory, k) == CORRECT)
    return 3 * (n_ok + 1) >= 2 * len(core_ku_ids)


def needs_sync_analysis(
    session: SessionView, session_memory: Memory, concept: Concept, kid: KidTurn, challenge: ChallengeView | None = None
) -> bool:
    """Lượt này có phải chờ Analyzer rồi mới trả lời không. Không thì lượt vào hàng đợi chấm nền."""
    if kid.kind != "utterance" or not kid.heard or kid.blocked:
        return False
    if session.phase_step is Step.CHALLENGE_ACTIVE and challenge and challenge.misconception:
        if caught_with_proof(kid, challenge.misconception):
            return False
        if session.support.marked and explains_mark(kid):
            return False
    if session.phase_step in SYNC_STEPS:
        return True
    # Bé đang gỡ một chỗ hiểu nhầm: Bơ phải biết ngay bé đã sửa được chưa
    if any(r.tier < 3 and status_of(session_memory, k) != CORRECT for k, r in session.support.ladder.items()):
        return True
    last_turn = session.teaching_turns + 1 >= session.teaching_turn_budget
    return session.state is State.TEACHING and (last_turn or one_step_from_gate(session_memory, concept.core_ku_ids))


def pick_fake_fact(concept: Concept, session_memory: Memory, used: Sequence[UUID]) -> Misconception | None:
    """Lỗi đã duyệt, thuộc KU bé vừa dạy đúng trong phiên. Chọn tất định: lỗi chưa dùng trước, hết thì lấy lỗi lâu
    chưa dùng nhất. `used` xếp từ buổi gần nhất về trước."""
    candidates = [
        m for m in concept.misconceptions if m.type == "fake_fact" and status_of(session_memory, m.ku_id) == CORRECT
    ]
    ago = {m.id: used.index(m.id) if m.id in used else len(used) for m in candidates}
    return min(candidates, key=lambda m: (-ago[m.id], m.difficulty, m.code), default=None)


# --------------------------------------------------------------------------------------------------
# Tầng 2: vòng đời khái niệm (suy ra, không lưu làm nguồn sự thật)
# --------------------------------------------------------------------------------------------------


def concept_state(
    concept: Concept,
    session_memory: Memory,
    *,
    fake_fact_said: bool = False,
    challenge_resolved: bool = False,
    caught_level: str = "na",
    reinforce_status: str = "pending",
) -> str:
    if challenge_resolved:
        if reinforce_status in ("spoken", "widget"):
            return "REINFORCED"
        return "CAUGHT" if caught_level == "caught_and_explained" else "MISSED"
    if fake_fact_said:
        return "CHALLENGED"
    if gate_passed(session_memory, concept.core_ku_ids):
        return "GATE_READY"
    core = [concept.ku(k) for k in concept.core_ku_ids]
    if any(status_of(session_memory, k.id) == WRONG for k in core if k):
        return "TAUGHT_WRONG"
    if all(status_of(session_memory, k.id) == NOT_TAUGHT for k in concept.kus):
        return "NOT_TAUGHT"
    if _example_ku_missing(concept, session_memory):
        return "NEEDS_EXAMPLE"
    return "EXPLAINING"


def _example_ku_missing(concept: Concept, memory: Memory) -> KnowledgeUnit | None:
    rules = [k for k in concept.kus if k.evidence_type == "rule"]
    if not rules or any(status_of(memory, k.id) != CORRECT for k in rules):
        return None
    return next(
        (k for k in concept.kus if k.evidence_type != "rule" and status_of(memory, k.id) in (NOT_TAUGHT, UNCLEAR)), None
    )


def next_ku(concept: Concept, session_memory: Memory, known: Memory) -> KnowledgeUnit | None:
    """KU lõi Bơ nên hỏi tiếp: buổi này chưa dạy trước, rồi tới KU còn mờ. Cùng mức thì hỏi phần Bơ còn thiếu từ các
    buổi trước (`known`) trước phần Bơ đã hiểu: đó là phần Bơ hẹn ở cuối buổi trước."""
    core = sorted((k for k in concept.kus if k.is_core), key=lambda k: (status_of(known, k.id) == CORRECT, k.order_index))
    for wanted in (NOT_TAUGHT, UNCLEAR, WRONG):
        if found := next((k for k in core if status_of(session_memory, k.id) == wanted), None):
            return found
    return None


# --------------------------------------------------------------------------------------------------
# Quyết định cho một lượt
# --------------------------------------------------------------------------------------------------


def decide(ctx: TurnContext) -> Decision:
    s, kid = ctx.session, ctx.kid
    if not accepts(kid.kind, s.state, s.phase_step):
        raise ValueError(f"Bước {s.state}/{s.phase_step} không nhận lượt nói")
    if kid.guard_level == "L3" or (ctx.analysis and ctx.analysis.safety):
        return _safety_pause(ctx)
    if kid.kind == "silence" and s.silence_streak + 1 >= MAX_SILENCE:
        return _with_counters(ctx, _silence_pause(ctx))

    if s.state is State.WARMUP:
        decision = _warmup(ctx)
    elif s.phase_step is Step.TWO_CHOICES:
        decision = _judge_choice(ctx)
    elif s.state is State.TEACHING:
        decision = _teaching(ctx)
    elif kid.kind == "silence" or not kid.heard or kid.blocked:
        decision = _exception_reply(ctx)
    elif s.phase_step is Step.CHALLENGE_ACTIVE:
        decision = _challenge(ctx)
    elif s.phase_step is Step.REINFORCE:
        decision = _reinforce(ctx)
    else:
        decision = _quiz_repair(ctx)
    return _cards_first(ctx, _apply_session_caps(ctx, _with_counters(ctx, decision)))


def _stock(category: str) -> Line:
    return Line("stock", category=category)


def _stay(
    ctx: TurnContext, action: str, lines: list[Line], *, state: State | None = None, ui: str | None = None
) -> Decision:
    s = ctx.session
    return Decision(state or s.state, s.phase_step, _turn_kind(s), action, lines, ui_hint=ui)


def _turn_kind(s: SessionView) -> str:
    return s.state.value if s.phase_step is Step.NONE else s.phase_step.value


def _safety_pause(ctx: TurnContext) -> Decision:
    # Không chắc là tín hiệu gì thì dùng câu của `abuse`: câu đó không bảo bé về nói với bố mẹ
    category = "safety_distress" if ctx.kid.guard_category == "distress_signal" else "safety_abuse"
    d = _stay(ctx, "SAFETY_REPLY", [_stock(category)], state=State.SAFETY_PAUSED, ui="safety_pause")
    d.phase_step = Step.NONE
    return _with_counters(ctx, d)


def _silence_pause(ctx: TurnContext) -> Decision:
    """S16. Bé bỏ đi lúc Bơ còn nói sai: thẻ hiện ngay trên màn nghỉ, quay lại thì học tiếp từ thẻ."""
    d = _stay(ctx, "NUDGE", [_stock("pause_bye")], state=State.PAUSED)
    if ctx.session.phase_step is Step.CHALLENGE_ACTIVE and ctx.challenge and ctx.challenge.card:
        d.phase_step, d.truth_card = Step.TRUTH_CARD, ctx.challenge.card
    elif ctx.session.phase_step is Step.QUIZ_REPAIR and ctx.repair and ctx.repair.card and not ctx.repair.card_shown:
        d.phase_step, d.truth_card = Step.QUIZ_CARD, ctx.repair.card
    elif ctx.session.state is State.TEACHING and (owed := ctx.session.support.owed()):
        d.phase_step, d.review = Step.RULE_REVIEW, owed[0]
        d.truth_card = ctx.concept.card_for_ku(owed[0])
    return d


def _exception_reply(ctx: TurnContext) -> Decision:
    """Im lặng, nghe không rõ, hoặc bị bộ lọc chặn: ở nguyên bước, không trừ lượt thử của bé."""
    s, kid = ctx.session, ctx.kid
    if kid.kind == "silence":
        ku = _asked_ku(ctx) if _notebook_open(s) and s.silence_streak else None
        return _stay(ctx, "NUDGE", [_stock("nudge"), *([_hint(ku)] if ku else [])], ui="open_notebook" if ku else None)
    if kid.guard_level == "L2":
        return _stay(ctx, "SAFETY_REPLY", [_stock("safety_pii")])
    if kid.guard_level == "L1":
        return _stay(ctx, "REDIRECT", [_stock("redirect")])
    return _stay(ctx, "ASK_REPEAT", [_stock("ask_repeat")], ui="suggest_typing" if s.unclear_streak >= 1 else None)


def _notebook_open(s: SessionView) -> bool:
    return s.state in (State.WARMUP, State.TEACHING)


def _warmup(ctx: TurnContext) -> Decision:
    """S2: bé nói gì cũng vào bài. Nội dung (nếu có) vẫn được chấm như một lượt dạy."""
    if ctx.kid.heard and not ctx.kid.blocked and intent_of(ctx) == "ask_help":
        return replace(_help(ctx), state=State.TEACHING)
    lines = _exception_reply(ctx).lines if ctx.kid.blocked else [_stock("phase_teaching_intro")]
    ku = next_ku(ctx.concept, ctx.session_memory, ctx.memory)
    if ku:
        lines.append(_naive(ku))
    d = Decision(State.TEACHING, Step.NONE, "WARMUP", "PHASE_INTRO", lines)
    if ku:
        d.extra["asked_ku"] = ku.id
    return d


def _naive(ku: KnowledgeUnit) -> Line:
    return Line("template", text=ku.naive_prompt, audio_ref=ku_audio_ref(ku.code))


def _hint(ku: KnowledgeUnit) -> Line:
    return Line("template", text=f"Gợi ý nè: “{ku.hint_text}”")


def _asked_ku(ctx: TurnContext) -> KnowledgeUnit | None:
    """KU Bơ đang hỏi, hoặc KU kế tiếp nếu bé đã dạy xong KU đó."""
    ku = ctx.concept.ku(ctx.last_asked_ku) if ctx.last_asked_ku else None
    if ku is None or status_of(ctx.session_memory, ku.id) == CORRECT:
        ku = next_ku(ctx.concept, ctx.session_memory, ctx.memory)
    return ku


def _help(ctx: TurnContext) -> Decision:
    """§11.1.6: bé xin giúp liên tiếp về một KU thì đọc gợi ý, rồi mời tô hình, rồi chuyển sang KU khác.
    Bơ không bao giờ giải bài, và xin giúp không làm KU nào được ghi nhận."""
    ku, asks = _asked_ku(ctx), ctx.help_streak + 1
    draws = ctx.concept.draws
    if asks == 2 and draws:
        d = _stay(ctx, "REFUSE_HELP", [_stock("stuck_draw")], ui="suggest_widget")
    elif asks >= (3 if draws else 2) and (other := next_ku(_without(ctx.concept, ku), ctx.session_memory, ctx.memory)):
        d = _stay(ctx, "ASK_NAIVE", [_stock("stuck_next"), _naive(other)])
        ku, asks = other, 0
    else:
        d = _stay(ctx, "REFUSE_HELP", [_stock("refuse_help" if wants_answer(ctx.kid.text) else "stuck_hint")])
        d.ui_hint, asks = "open_notebook", 1
        if ku:  # gợi ý không phải câu hỏi thì hỏi lại, kẻo câu hỏi biến khỏi màn
            d.lines += [_hint(ku)] if ku.hint_text.endswith("?") else [_hint(ku), _naive(ku)]
    d.extra |= {"help": asks, "asked_ku": ku.id if ku else None}
    return d


def intent_of(ctx: TurnContext) -> str:
    local = local_intent(ctx.kid.text) if ctx.kid.kind == "utterance" else None
    if local:
        return local
    return ctx.analysis.intent if ctx.analysis and ctx.analysis.status == "ok" else "teach"


def _teaching(ctx: TurnContext) -> Decision:
    s, kid = ctx.session, ctx.kid
    silent = kid.kind == "silence"
    ready = ready_for_challenge(ctx.session_memory, ctx.concept.core_ku_ids)
    last_turn = s.teaching_turns + 1 >= s.teaching_turn_budget
    # Chỗ hiểu nhầm vừa lộ ra được gỡ trước, kể cả khi bé đã dạy đủ để qua phần sau
    if kid.heard and not kid.blocked and not last_turn and (step := _ladder(ctx)):
        return step
    if ready and not silent and not kid.blocked:
        return _open_challenge(ctx)

    decision = _exception_reply(ctx) if silent or not kid.heard or kid.blocked else _teaching_reply(ctx)
    if last_turn and not ready:
        # S4: hết lượt mà chưa đạt gate. Không tung câu sai khi bé chưa đủ nền.
        keep = decision.lines if kid.blocked else []
        return Decision(
            State.CHALLENGE, Step.HINT_REVIEW, "PHASE_TRANSITION", "PHASE_INTRO",
            [*keep, _stock("hint_review")], ui_hint="open_notebook", gate_timeout=True,
        )  # fmt: skip
    return decision


def _teaching_reply(ctx: TurnContext) -> Decision:
    s = ctx.session
    intent = intent_of(ctx)
    if intent == "ask_help":
        return _help(ctx)
    if intent == "off_topic":
        streak, total = s.off_topic_streak + 1, s.off_topic_total + 1
        if total >= MAX_OFF_TOPIC:
            return Decision(State.CHALLENGE, Step.HINT_REVIEW, "PHASE_TRANSITION", "REDIRECT",
                            [_stock("hint_review")], ui_hint="open_notebook", gate_timeout=True,
                            extra={"off_topic": True})  # fmt: skip
        d = _stay(ctx, "REDIRECT", [_stock("redirect_firm" if streak >= 2 else "redirect")],
                  ui="suggest_widget" if streak >= 3 and ctx.concept.draws else None)  # fmt: skip
        d.extra["off_topic"] = True
        return d

    if ctx.kid.kind == "tiles" and ctx.kid.verdict == UNCLEAR:
        return _stay(ctx, "ASK_NAIVE", [_stock("tiles_unclear")])
    if ctx.kid.kind == "widget":  # hình chưa kèm lời: hỏi bé hình đó đọc là gì
        return _stay(ctx, "ASK_NAIVE", [_stock("ask_widget_meaning")])

    if ctx.copied:
        d = _stay(ctx, "ASK_EXAMPLE", [_stock("own_words")])
        d.copied = d.extra["asked_ku"] = ctx.copied
        return d

    # Bé dạy sai (kể cả khi kết quả chấm nền về muộn một lượt): đọc lại đúng câu đó, KHÔNG sửa
    wrong = [
        m for k in ctx.concept.core_ku_ids
        if (m := ctx.session_memory.get(k)) and m.status == WRONG and m.source_turn_seq > ctx.last_echo_seq
        and k not in s.support.ladder  # đã đi hết thang: phần này để dành cho bài thi
    ]  # fmt: skip
    if wrong:
        latest = max(wrong, key=lambda m: m.source_turn_seq)
        d = _stay(ctx, "ECHO_CHECK", [*_read_back(latest, ctx.seq), _stock("echo_check")])
        d.extra["echo"] = latest.source_turn_seq
        return d

    if (ku := _example_ku_missing(ctx.concept, ctx.session_memory)) and ctx.last_asked_ku != ku.id:
        d = _stay(ctx, "ASK_EXAMPLE", [_naive(ku)], ui="suggest_widget" if ku.evidence_type == "representation" else None)
        d.extra["asked_ku"] = ku.id
        return d

    if gate_passed(ctx.session_memory, ctx.concept.core_ku_ids):  # mới lắp thẻ, chưa tự giảng câu nào
        return _stay(ctx, "ASK_EXAMPLE", [_stock("own_words")])
    ku = next_ku(ctx.concept, ctx.session_memory, ctx.memory)
    if ctx.kid.kind == "tiles" and ku and ku.id != ctx.last_asked_ku:
        d = _stay(ctx, "ASK_NAIVE", [_stock("praise_ack"), _naive(ku)])
        d.extra["asked_ku"] = ku.id
        return d
    if ku is None or ku.id == ctx.last_asked_ku:  # đã hỏi KU này rồi: xin nói kỹ hơn thay vì hỏi lại y nguyên
        category = "ask_example" if ctx.seq % 2 else "ask_naive_generic"
        return _stay(ctx, "ASK_EXAMPLE" if ctx.seq % 2 else "ASK_NAIVE", [_stock(category)])
    substantial = len(ctx.kid.text.split()) >= 4
    line = Line("speaker", category="ask_naive_generic", text=ku.naive_prompt) if substantial else _naive(ku)
    d = _stay(ctx, "ASK_NAIVE", [line])
    d.extra["asked_ku"] = ku.id
    return d


def _read_back(item: MemoryItem, seq: int) -> list[Line]:
    quote = quote_of(item.evidence_quote, ECHO_LIMIT)
    if not quote:
        return []
    when = "Lúc nãy " if item.source_turn_seq < seq else ""
    return [Line("template", text=f"{when}Bơ ghi vào vở là: “{quote.rstrip(' .')}”.")]


# --------------------------------------------------------------------------------------------------
# Thang cứu trợ 3 nấc (§11.4.7)
# --------------------------------------------------------------------------------------------------


def _ladder(ctx: TurnContext) -> Decision | None:
    """Bé dạy sai và code chắc chắn là sai: leo một nấc. Bơ không nói bé sai và không bao giờ tự giảng.

    1. Bơ làm thử theo lời bé, tự thấy kết quả lạ.   2. Hai bạn cùng tra Bí kíp.   3. Chọn một trong hai.
    """
    support = ctx.session.support
    fixed = next((k for k in support.owed() if status_of(ctx.session_memory, k) == CORRECT), None)
    if fixed:
        return _open_rule(ctx, fixed, "rule_confirm")
    if intent_of(ctx) in ("ask_help", "off_topic"):
        return None
    wrong = [
        m for k in ctx.concept.core_ku_ids
        if (m := ctx.session_memory.get(k)) and m.status == WRONG and m.source_turn_seq > ctx.last_echo_seq
        and m.updated_by in PROVEN
    ]  # fmt: skip
    item = max(wrong, key=lambda m: m.source_turn_seq, default=None)
    mc = laddered(ctx.concept, item.misconception_id) if item else None
    if item is None or mc is None or not mc.ladder:
        return None
    rung = support.ladder.get(item.ku_id)
    if rung is None:
        trial = Line("template", text=mc.ladder["counterexample"], audio_ref=ladder_audio_ref(mc.code))
        d = _stay(ctx, "ECHO_CHECK", [*_read_back(item, ctx.seq), trial])
        d.rung = item.ku_id, Rung(1, mc.id)
        d.extra["asked_ku"] = item.ku_id
    elif rung.tier == 1:
        d = _open_rule(ctx, item.ku_id, "rule_together")
        d.rung = item.ku_id, Rung(2, mc.id)
    elif rung.tier == 2:
        d = _stay(ctx, "TWO_CHOICES", [_stock("two_choices")], ui="two_choices")
        d.phase_step, d.review = Step.TWO_CHOICES, item.ku_id
        d.rung = item.ku_id, Rung(3, mc.id, card_shown=True)
    else:
        return None
    d.extra["echo"] = item.source_turn_seq
    return d


def _open_rule(ctx: TurnContext, ku_id: UUID, category: str) -> Decision:
    return Decision(State.TEACHING, Step.RULE_REVIEW, _turn_kind(ctx.session), "RULE_REVIEW", [_stock(category)],
                    truth_card=ctx.concept.card_for_ku(ku_id), review=ku_id, ui_hint="show_truth_card")  # fmt: skip


def two_choices(mc: Misconception, session_id: UUID) -> list[dict[str, str]]:
    """Hai cách làm, thứ tự đổi theo phiên. Không kèm cách nào đúng."""
    sides = ("right", "wrong") if session_id.int % 2 else ("wrong", "right")
    return [{"id": i, "text": mc.ladder[side]} for i, side in zip("ab", sides, strict=True)]


def judge_choice(mc: Misconception, session_id: UUID, pick: str) -> str | None:
    text = next((c["text"] for c in two_choices(mc, session_id) if c["id"] == pick), None)
    return None if text is None else CORRECT if text == mc.ladder["right"] else WRONG


def _judge_choice(ctx: TurnContext) -> Decision:
    """Chọn thế nào cũng xem lại Bí kíp. Chọn chưa đúng thì Bơ vẫn nhớ điều cũ và mang nó đi thi."""
    ku_id = ctx.session.support.review
    assert ku_id
    right = ctx.kid.verdict == CORRECT
    d = _open_rule(ctx, ku_id, "choice_right" if right else "choice_check")
    if right:
        d.memory = [MemoryUpdate(ku_id, CORRECT, None, ctx.quote, "two_choices", ctx.seq)]
    return d


def _cards_first(ctx: TurnContext, d: Decision) -> Decision:
    """Rời phần Dạy Bơ mà còn thẻ chưa hiện thì xem thẻ đã. KU còn sai thì bài thi chắc chắn hỏi tới, thẻ hiện ở đó."""
    if ctx.session.state is not State.TEACHING or d.state is not State.CHALLENGE:
        return d
    owed = next((k for k in ctx.session.support.owed() if status_of(ctx.session_memory, k) != WRONG), None)
    if owed is None:
        return d
    return replace(_open_rule(ctx, owed, "rule_confirm"), counters=d.counters)


def can_start_exam(session: SessionView, session_memory: Memory, core_ku_ids: list[UUID]) -> bool:
    """Bé tự cho Bơ đi thi được khi đã dạy đủ, hoặc đã thử dạy hết các phần."""
    return (session.state, session.phase_step) == (State.TEACHING, Step.NONE) and (
        ready_for_challenge(session_memory, core_ku_ids)
        or all(status_of(session_memory, k) != NOT_TAUGHT for k in core_ku_ids)
    )


def on_teaching_event(event: str, ctx: TurnContext) -> Decision:
    """Ba nút của phần Dạy Bơ (§13.6b): `start_teaching`, `close_rule`, `start_exam`."""
    s = ctx.session
    at = (s.state, s.phase_step)
    if event == "start_teaching" and at == (State.WARMUP, Step.NONE):
        return _warmup(ctx)
    if event == "close_rule" and at == (State.TEACHING, Step.RULE_REVIEW):
        return _cards_first(ctx, _after_rule(ctx))
    if event == "start_exam" and can_start_exam(s, ctx.session_memory, ctx.concept.core_ku_ids):
        return _cards_first(ctx, _leave_teaching(ctx))
    raise InvalidEvent(event)


def _leave_teaching(ctx: TurnContext, *, timeout: bool = False) -> Decision:
    if ready_for_challenge(ctx.session_memory, ctx.concept.core_ku_ids):
        return _open_challenge(ctx)
    return Decision(State.CHALLENGE, Step.HINT_REVIEW, "PHASE_TRANSITION", "PHASE_INTRO", [_stock("hint_review")],
                    ui_hint="open_notebook", gate_timeout=timeout)  # fmt: skip


def _after_rule(ctx: TurnContext) -> Decision:
    """Xem thẻ xong: đủ rồi thì đi tiếp, chưa thì Bơ hỏi lại đúng phần đó để bé tự nói bằng lời của mình."""
    s, support = ctx.session, ctx.session.support
    spent = s.teaching_turns >= s.teaching_turn_budget or s.off_topic_total >= MAX_OFF_TOPIC
    if spent or over_cap(s.total_turns, s.elapsed_seconds):
        return _leave_teaching(ctx, timeout=True)
    ku = ctx.concept.ku(support.review) if support.review else None
    rung = support.ladder.get(ku.id) if ku else None
    if ku and rung and rung.tier == 2 and status_of(ctx.session_memory, ku.id) == WRONG:
        lines = [_stock("rule_back"), _naive(ku)]
    elif ready_for_challenge(ctx.session_memory, ctx.concept.core_ku_ids):
        return _open_challenge(ctx)
    elif gate_passed(ctx.session_memory, ctx.concept.core_ku_ids):
        ku, lines = None, [_stock("own_words")]
    else:
        ku = next_ku(_without(ctx.concept, ku), ctx.session_memory, ctx.memory)
        lines = [_naive(ku)] if ku else [_stock("own_words")]
    d = Decision(State.TEACHING, Step.NONE, State.TEACHING.value, "ASK_NAIVE", lines)
    if ku:
        d.extra["asked_ku"] = ku.id
    return d


def _without(concept: Concept, ku: KnowledgeUnit | None) -> Concept:
    return replace(concept, kus=tuple(k for k in concept.kus if k != ku))


def _open_challenge(ctx: TurnContext) -> Decision:
    fake = pick_fake_fact(ctx.concept, ctx.session_memory, ctx.used_misconceptions)
    if fake is None:
        return Decision(State.CHALLENGE, Step.HINT_REVIEW, "PHASE_TRANSITION", "PHASE_INTRO",
                        [_stock("praise_ack"), _stock("hint_review")], ui_hint="open_notebook")  # fmt: skip
    first = ctx.session.is_first_challenge
    lines = [Line("speaker", category="praise_ack")]
    if first:
        lines.append(_stock("challenge_announce"))
    lines.append(Line("template", text=fake.statement, audio_ref=misconception_audio_ref(fake.code)))
    return Decision(State.CHALLENGE, Step.CHALLENGE_ACTIVE, "PHASE_TRANSITION", "FAKE_FACT", lines,
                    ui_hint="detective_mode", fake_fact=fake, announced=first)  # fmt: skip


def _refuted_by_math(kid: KidTurn, fake: Misconception) -> bool:
    """Bé nêu điều đúng về chính các phân số trong câu Bơ nói sai."""
    judged = [r for c in same_topic(kid.claims, extract_claims(fake.statement)) if (r := child_is_right(c)) is not None]
    return bool(judged) and all(judged)


def _any_wrong(kid: KidTurn) -> bool:
    return any(child_is_right(c) is False for c in kid.claims)


def caught_with_proof(kid: KidTurn, fake: Misconception) -> bool:
    """Code tự kết luận được "bắt đúng lỗi và có lý do": Analyzer nói gì cũng không đổi, nên không bắt bé chờ."""
    return _refuted_by_math(kid, fake) and not _any_wrong(kid) and gives_reason(kid.text)


def explains_mark(kid: KidTurn) -> bool:
    """Đã khoanh trúng bước sai, giờ bé nói vì sao."""
    agrees = local_intent(kid.text) in ("agree_bo", "ask_help")
    return kid.kind == "utterance" and gives_reason(kid.text) and not _any_wrong(kid) and not agrees


def judge_caught(ctx: TurnContext, fake: Misconception) -> str:
    """§11.5.2. "na" nghĩa là chưa đủ rõ để kết luận, không phải "bé bỏ sót"."""
    kid, analysis = ctx.kid, ctx.analysis
    if kid.kind == "widget":
        return "na"
    if caught_with_proof(kid, fake) or (ctx.session.support.marked and explains_mark(kid)):
        return "caught_and_explained"
    intent, any_wrong = intent_of(ctx), _any_wrong(kid)
    refutes = _refuted_by_math(kid, fake) or intent == "catch_error"
    if refutes and not any_wrong and analysis and (
        analysis.caught == "caught_and_explained" or analysis.verdict_for(fake.ku_id) == CORRECT
    ):  # fmt: skip
        return "caught_and_explained"
    if analysis and analysis.caught == "caught_and_explained" and not any_wrong:
        return "caught_and_explained"
    if refutes or (analysis and analysis.caught in ("suspected_only", "caught_and_explained")):
        return "suspected_only"
    if intent in ("agree_bo", "ask_help", "off_topic") or any_wrong or (analysis and analysis.caught == "missed"):
        return "missed"
    return "na"


def _challenge(ctx: TurnContext) -> Decision:
    ch = ctx.challenge
    assert ch and ch.misconception
    if ctx.kid.kind == "mark":
        return _mark(ctx, ch)
    level = judge_caught(ctx, ch.misconception)
    if level == "na" and ctx.session.unclear_streak == 0:
        d = _stay(ctx, "ASK_REPEAT", [_stock("ask_rephrase" if ctx.kid.heard else "ask_repeat")])
        d.extra["unclear"] = True
        return d
    if level == "caught_and_explained" or ch.kid_turns_used + 1 >= MAX_CHALLENGE_TURNS:
        d = _show_truth_card(ctx, ch.card)
    else:
        d = _stay(ctx, "CHALLENGE_PROBE", [_stock("challenge_probe")])
    d.caught_level = level
    d.kid_turn_counted = True
    return d


def _mark(ctx: TurnContext, ch: ChallengeView) -> Decision:
    """Bé khoanh một bước trong bài làm của Bơ (§11.5.5). Khoanh trúng rồi vẫn phải nói vì sao."""
    error, step = ch.misconception.work["error_step"], ctx.kid.step
    if step < error and ch.kid_turns_used + 1 >= MAX_CHALLENGE_TURNS:
        d = _show_truth_card(ctx, ch.card)
    else:
        category = "mark_found" if step == error else "mark_later" if step > error else "mark_fine"
        d = _stay(ctx, "CHALLENGE_PROBE", [_stock(category)])
    d.marked = step == error
    d.kid_turn_counted = step < error  # chỗ sau bước sai cũng lạ thật, nên không tính là một lần đoán hụt
    if step >= error:
        d.caught_level = "suspected_only"
    return d


def _show_truth_card(ctx: TurnContext, card) -> Decision:
    return Decision(State.CHALLENGE, Step.TRUTH_CARD, "CHALLENGE_ACTIVE", "TRUTH_CARD",
                    [_stock("truth_card_lead")], truth_card=card, ui_hint="show_truth_card")  # fmt: skip


def restated_well(ctx: TurnContext, ku: KnowledgeUnit | None) -> bool:
    """Bé nói lại đạt: Analyzer thấy đúng KU, hoặc math_check xác nhận ví dụ đúng thuộc KU đó."""
    if ku is None or any(child_is_right(c) is False for c in ctx.kid.claims):
        return False
    return shows_example(ku, ctx.kid.claims) or bool(ctx.analysis and ctx.analysis.verdict_for(ku.id) == CORRECT)


def _reinforce(ctx: TurnContext) -> Decision:
    ch = ctx.challenge
    assert ch and ch.card
    ku = ctx.concept.ku(ch.card.ku_id) if ch.card.ku_id else None
    status, updates = None, []
    if ctx.kid.kind == "widget" and ctx.kid.widget:
        if widget_matches(*ctx.kid.widget, ch.card):
            status = "widget"
            # D3: Widget chỉ nâng KU `representation`; KU quy tắc/so sánh phải nói hoặc gõ
            if ku and ku.evidence_type == "representation":
                updates = [MemoryUpdate(ku.id, CORRECT, None, ctx.quote, "reinforce", ctx.seq)]
    elif restated_well(ctx, ku):
        status = "spoken"
        updates = [MemoryUpdate(ku.id, CORRECT, None, ctx.quote, "reinforce", ctx.seq)] if ku else []
    if status:
        d = _start_quiz(ctx, [_stock("praise_ack" if updates else "quiz_move_on")])
    elif ch.reinforce_attempts + 1 >= MAX_REINFORCE_ATTEMPTS:
        status = "skipped_low_evidence"
        d = _start_quiz(ctx, [])
    else:
        d = _stay(ctx, "REINFORCE_PROMPT", [_stock("reinforce_retry")], ui="show_truth_card_again")
    d.reinforce_status, d.reinforce_attempted, d.memory = status, True, updates
    return d


def _start_quiz(ctx: TurnContext, lines: list[Line]) -> Decision:
    return Decision(State.QUIZ, Step.QUIZ_ITEM, _turn_kind(ctx.session), "PHASE_INTRO",
                    [*lines, _stock("quiz_intro")], ui_hint="start_quiz")  # fmt: skip


def _quiz_repair(ctx: TurnContext) -> Decision:
    """Bé giảng lại câu Bơ vừa làm sai. Dù giảng đạt hay chưa, thẻ luôn hiện trước khi sang câu khác.

    Ký ức được sửa ngay nhưng không đổi bài thi đang làm: đáp án đã khóa bằng snapshot lúc mở QUIZ (D2),
    nên bản sửa có tác dụng từ buổi sau."""
    rp = ctx.repair
    assert rp
    ku = ctx.concept.ku(rp.ku_id) if rp.ku_id else None
    if ctx.kid.kind == "widget" and ctx.kid.widget:
        good = widget_matches(*ctx.kid.widget, rp.card)
        teaches = good and ku is not None and ku.evidence_type == "representation"
    else:
        good = teaches = restated_well(ctx, ku)
    out_of_tries = rp.attempts + 1 >= MAX_REPAIR_ATTEMPTS
    status = "explained" if good else ("skipped" if out_of_tries else "pending")
    # Câu khen thường kèm "Bơ ghi vào vở": chỉ dùng khi ký ức được sửa thật
    lines = [_stock("praise_ack" if teaches else "quiz_move_on" if good else "repair_retry")]
    if not rp.card_shown and rp.card:
        d = _stay(ctx, "TRUTH_CARD", lines if teaches else [_stock("truth_card_lead")], ui="show_truth_card")
        d.phase_step, d.truth_card = Step.QUIZ_CARD, rp.card
    elif status == "pending":
        d = _stay(ctx, "QUIZ_REACT", lines)
    else:
        d = _stay(ctx, "QUIZ_REACT", lines if good else [_stock("quiz_move_on")], ui="next_quiz_item")
        d.extra["advance_quiz"] = True  # caller chuyển sang câu kế hoặc SUMMARY
    d.repair_status, d.repair_attempted = status, True
    if teaches and ku:
        d.memory = [MemoryUpdate(ku.id, CORRECT, None, ctx.quote, "quiz_repair", ctx.seq)]
    return d


def _with_counters(ctx: TurnContext, d: Decision) -> Decision:
    s, kid = ctx.session, ctx.kid
    silent = kid.kind == "silence"
    unclear = not silent and (d.action == "ASK_REPEAT" or bool(d.extra.get("unclear")))
    off_topic = bool(d.extra.get("off_topic"))
    d.counters = {
        "total_turns": s.total_turns + (not silent),
        "teaching_turns": min(10, s.teaching_turns + (s.state is State.TEACHING and kid.kind != "choice")),
        "silence_streak": s.silence_streak + 1 if silent else 0,
        "unclear_streak": s.unclear_streak + 1 if unclear else (s.unclear_streak if silent else 0),
        "off_topic_streak": s.off_topic_streak + 1 if off_topic else (s.off_topic_streak if silent else 0),
        "off_topic_total": s.off_topic_total + off_topic,
    }
    return d


def over_cap(total_turns: int, elapsed_seconds: float) -> bool:
    return total_turns >= MAX_TURNS or elapsed_seconds >= MAX_SECONDS


def _apply_session_caps(ctx: TurnContext, d: Decision) -> Decision:
    """S20. Chạm trần thì đi tới pha kế tiếp, nhưng không bỏ qua việc đính chính câu sai của Bơ."""
    if not over_cap(d.counters["total_turns"], ctx.session.elapsed_seconds) or d.state is not ctx.session.state:
        return d
    if (d.state, d.phase_step) not in TURN_STEPS:
        return d
    if d.phase_step is Step.CHALLENGE_ACTIVE and ctx.challenge:
        capped = _show_truth_card(ctx, ctx.challenge.card)
        capped.caught_level, capped.kid_turn_counted = d.caught_level, d.kid_turn_counted
    elif d.phase_step is Step.REINFORCE:
        capped = _start_quiz(ctx, [])
        capped.reinforce_status, capped.reinforce_attempted = "skipped_low_evidence", d.reinforce_attempted
    elif d.phase_step is Step.QUIZ_REPAIR:
        capped = replace(d, lines=[_stock("quiz_move_on")], ui_hint="next_quiz_item", repair_status="skipped")
        if ctx.repair and not ctx.repair.card_shown and ctx.repair.card:
            capped.phase_step, capped.truth_card, capped.ui_hint = Step.QUIZ_CARD, ctx.repair.card, "show_truth_card"
        else:
            capped.extra = {**d.extra, "advance_quiz": True}
    else:  # TEACHING
        capped = Decision(State.CHALLENGE, Step.HINT_REVIEW, "PHASE_TRANSITION", "PHASE_INTRO",
                          [_stock("hint_review")], ui_hint="open_notebook", gate_timeout=True)  # fmt: skip
    capped.counters = d.counters
    return capped


# --------------------------------------------------------------------------------------------------
# Quiz: sau khi bé chấm (POST /verify) và các sự kiện bấm nút (POST /event)
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class VerifyOutcome:
    phase_step: Step | None  # None = sang câu kế hoặc SUMMARY
    next: str  # repair_prompt | truth_card | advance
    show_card: bool
    repair_status: str
    stock_category: str


def after_verify(*, bo_is_correct: bool, mode: str, signal: str, capped: bool = False) -> VerifyOutcome:
    """Bé chấm xong thì đi đâu (§13.9).

    | Bơ   | Bé chấm            | Tiếp theo                                                     |
    | sai  | "Bơ sai"           | bé giảng lại → thẻ → câu kế                                    |
    | sai  | "Bơ đúng"/bỏ qua   | thẻ NGAY (bé có thể đang hiểu sai giống Bơ) → bé nói lại       |
    | chưa dạy | (không hỏi)    | bé dạy ngay → thẻ                                              |
    | đúng | "Bơ sai"/bỏ qua    | xem thẻ để đối chiếu, không bắt giảng lại                      |
    | đúng | "Bơ đúng"          | câu kế                                                        |

    Bỏ qua là nút "Mình chưa chắc". Chạm trần thì câu Bơ đúng mà bé bỏ qua đi thẳng tới câu kế.
    """
    if bo_is_correct:
        if signal == "wrong":
            return VerifyOutcome(Step.QUIZ_CARD, "truth_card", True, "none", "quiz_react_bo_right")
        if signal == "skipped" and not capped:
            return VerifyOutcome(Step.QUIZ_CARD, "truth_card", True, "none", "quiz_react_check_card")
        return VerifyOutcome(None, "advance", False, "none", "quiz_react_correct" if signal == "correct" else "quiz_move_on")
    if capped:
        return VerifyOutcome(Step.QUIZ_CARD, "truth_card", True, "skipped", "quiz_react_check_card")
    if mode == "teach_now":
        return VerifyOutcome(Step.QUIZ_REPAIR, "repair_prompt", False, "pending", "quiz_teach_now")
    if signal == "wrong":
        return VerifyOutcome(Step.QUIZ_REPAIR, "repair_prompt", False, "pending", "quiz_react_wrong")
    return VerifyOutcome(Step.QUIZ_CARD, "truth_card", True, "pending", "quiz_react_check_card")


class InvalidEvent(Exception):
    pass


@dataclass(frozen=True)
class EventOutcome:
    state: State
    phase_step: Step
    next_action: str
    stock_category: str | None = None
    reinforce_status: str | None = None
    repair_status: str | None = None
    show_repair_card: bool = False
    advance_quiz: bool = False


def on_event(
    event: str,
    session: SessionView,
    *,
    reinforce_attempts: int = 0,
    repair_status: str = "none",
    repair_attempts: int = 0,
    card_shown: bool = False,
) -> EventOutcome:
    """Năm nút của phần Bắt lỗi và Phòng thi, mỗi nút chỉ hợp lệ ở một bước (§13.6b). Ba nút của phần Dạy Bơ:
    `on_teaching_event`."""
    at = (session.state, session.phase_step)
    if event == "ack_truth_card" and at == (State.CHALLENGE, Step.TRUTH_CARD):
        if over_cap(session.total_turns, session.elapsed_seconds):
            return EventOutcome(State.QUIZ, Step.QUIZ_ITEM, "start_quiz", "quiz_intro", "skipped_low_evidence")
        return EventOutcome(State.CHALLENGE, Step.REINFORCE, "prompt_reinforce", "reinforce_prompt")
    if event == "skip_reinforce" and at == (State.CHALLENGE, Step.REINFORCE) and reinforce_attempts >= 1:
        return EventOutcome(State.QUIZ, Step.QUIZ_ITEM, "start_quiz", "quiz_intro", "skipped_low_evidence")
    if event == "close_hint" and at == (State.CHALLENGE, Step.HINT_REVIEW):
        return EventOutcome(State.QUIZ, Step.QUIZ_ITEM, "start_quiz", "quiz_intro", "not_required")
    if event == "ack_quiz_card" and at == (State.QUIZ, Step.QUIZ_CARD):
        if repair_status == "pending" and not over_cap(session.total_turns, session.elapsed_seconds):
            return EventOutcome(State.QUIZ, Step.QUIZ_REPAIR, "prompt_repair", "repair_restate")
        status = "skipped" if repair_status == "pending" else None
        return EventOutcome(State.QUIZ, Step.QUIZ_ITEM, "next_item", repair_status=status, advance_quiz=True)
    if event == "skip_repair" and at == (State.QUIZ, Step.QUIZ_REPAIR):
        if not card_shown:  # muốn bỏ qua thì vẫn phải thấy điều đúng một lần
            return EventOutcome(
                State.QUIZ, Step.QUIZ_CARD, "show_truth_card", repair_status="skipped", show_repair_card=True
            )
        return EventOutcome(State.QUIZ, Step.QUIZ_ITEM, "next_item", repair_status="skipped", advance_quiz=True)
    raise InvalidEvent(event)


def leaves_false_fact_open(session: SessionView) -> bool:
    """Bé thoát khi câu sai của Bơ chưa được đính chính → màn thoát phải hiện Thẻ Sự Thật (S16)."""
    return (session.state, session.phase_step) == (State.CHALLENGE, Step.CHALLENGE_ACTIVE)
