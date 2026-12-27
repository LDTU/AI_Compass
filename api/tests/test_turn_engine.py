import inspect
import re
from dataclasses import replace

import pytest
from content.schema import STOCK_FILE

from app.engine import turn_engine as te
from app.engine.analyzer import TurnAnalysis
from app.engine.evidence import widget_matches
from app.engine.intents import gives_reason, local_intent, wants_answer
from app.engine.math_check import extract_claims, strip_accents
from app.engine.stock_lines import load_library
from app.engine.turn_engine import KidTurn, decide
from app.engine.types import CORRECT, UNCLEAR, ChallengeView, MemoryItem, RepairView, SessionView, State, Step
from tests.helpers import SID, WRONG, analysis, card, ku, mc, memory, turn

RULES = {"ku_ss_cung_mau_quy_tac": CORRECT, "ku_ss_cung_tu_quy_tac": CORRECT}
SILENT = KidTurn("silence")


def cats(d):
    return [line.category for line in d.lines]


# ---------- Mastery Gate ----------


def test_gate_only_accepts_memory():
    """Bất biến: tín hiệu bé chấm quiz không có đường nào vào gate."""
    assert list(inspect.signature(te.gate_passed).parameters) == ["memory", "core_ku_ids"]


@pytest.mark.parametrize(
    ("statuses", "ok"),
    [
        ({}, False),
        ({"ku_ss_cung_mau_quy_tac": CORRECT}, False),
        (RULES, True),
        ({**RULES, "ku_ss_vi_du": UNCLEAR}, True),
        ({"ku_ss_cung_mau_quy_tac": CORRECT, "ku_ss_vi_du": UNCLEAR}, False),
    ],
)
def test_gate_needs_two_thirds(ss, statuses, ok):
    assert te.gate_passed(memory(ss, **statuses), ss.core_ku_ids) is ok


def test_gate_ignores_previous_sessions(ss):
    from uuid import UUID

    from app.engine.types import taught_this_session

    assert taught_this_session(memory(ss, **RULES), UUID(int=99)) == {}
    assert len(taught_this_session(memory(ss, **RULES), SID)) == 2


# ---------- WARMUP / TEACHING ----------


def test_warmup_any_answer_enters_teaching(ss):
    for ctx in (turn(ss, "con chào Bơ", state=State.WARMUP), turn(ss, state=State.WARMUP, kid=SILENT)):
        d = decide(ctx)
        assert (d.state, d.phase_step) == (State.TEACHING, Step.NONE)
        assert d.lines[-1].text == ku(ss, "ku_ss_cung_mau_quy_tac").naive_prompt


def test_wrong_teaching_is_echoed_not_corrected(ss):
    ctx = turn(ss, "1/3 lớn hơn 1/2 đó Bơ")
    d = decide(ctx)
    assert d.action == "ECHO_CHECK"
    assert ctx.memory[ku(ss, "ku_ss_cung_tu_quy_tac").id].status == WRONG
    # Bơ làm thử theo đúng điều bé dạy rồi thấy lạ (§11.4.7); lỗi chưa soạn phản ví dụ thì chỉ hỏi lại
    ladder = mc(ss, "misc_ss_cung_tu_mau_lon_thi_lon").ladder["counterexample"]
    assert [line.text for line in d.lines] == ["Bơ ghi vào vở là: “1/3 lớn hơn 1/2 đó Bơ”.", ladder]
    bare = replace(ss, misconceptions=tuple(replace(m, ladder=None) for m in ss.misconceptions))
    assert cats(decide(turn(bare, "1/3 lớn hơn 1/2 đó Bơ"))) == [None, "echo_check"]
    assert decide(turn(ss, "1/3 lớn hơn 1/2 đó Bơ", last_echo_seq=9)).action != "ECHO_CHECK"


def test_a_late_verdict_echoes_the_wrong_sentence_not_the_newest_one(ss):
    """Bé dạy sai ở lượt 3, chấm nền xong khi bé đang nói câu đúng ở lượt 9."""
    code = "ku_ss_cung_tu_quy_tac"
    said = MemoryItem(ku(ss, code).id, WRONG, None, "cùng tử số thì mẫu lớn hơn là lớn hơn, " + "đúng vậy " * 12, SID, 3)
    d = decide(turn(ss, "cùng mẫu số thì tử lớn hơn là lớn hơn", mem={said.ku_id: said}))
    assert (d.action, d.extra["echo"]) == ("ECHO_CHECK", 3)
    assert d.lines[0].text.startswith("Lúc nãy Bơ ghi vào vở là: “cùng tử số thì mẫu lớn hơn")
    assert "cùng mẫu số" not in d.lines[0].text and len(d.lines[0].text) < 160
    silent = {said.ku_id: replace(said, evidence_quote=None)}  # câu đã bị xóa vì lý do an toàn
    assert cats(decide(turn(ss, "con nghĩ vậy đó Bơ", mem=silent))) == ["echo_check"]


def test_correct_example_counts_only_for_example_ku(ss):
    """So sánh đúng một ví dụ chưa chứng minh bé nắm quy tắc."""
    ctx = turn(ss, "1/3 bé hơn 1/2")
    assert ctx.memory[ku(ss, "ku_ss_vi_du").id].status == CORRECT
    assert ku(ss, "ku_ss_cung_tu_quy_tac").id not in ctx.memory


def test_gate_opens_challenge_with_fact_the_child_taught(ss):
    d = decide(turn(ss, "mẫu lớn hơn thì mỗi phần bé hơn", mem=memory(ss, **RULES)))
    assert (d.state, d.phase_step, d.action) == (State.CHALLENGE, Step.CHALLENGE_ACTIVE, "FAKE_FACT")
    assert d.fake_fact.ku_id in {ku(ss, c).id for c in RULES}
    assert d.lines[-1].text == d.fake_fact.statement
    assert "challenge_announce" in cats(d)


def test_challenge_uses_the_fake_fact_unheard_for_longest(ss):
    mem, used = memory(ss, **RULES, ku_ss_vi_du=CORRECT), []
    for _ in range(6):
        used.insert(0, decide(turn(ss, "ừm mẫu lớn thì phần bé", mem=mem, used_misconceptions=used)).fake_fact.id)
    assert len(set(used[:3])) == 3 and used[:3] == used[3:]  # đi hết ba lỗi rồi mới quay vòng


def test_teaching_budget_exhausted_goes_to_hint(ss):
    d = decide(turn(ss, "con nghĩ là vậy đó Bơ", session={"teaching_turns": 6}))
    assert (d.state, d.phase_step, d.gate_timeout) == (State.CHALLENGE, Step.HINT_REVIEW, True)
    assert d.fake_fact is None


LESSONS = [
    "khai-niem-phan-so", "so-sanh-phan-so", "phan-so-bang-nhau-rut-gon",
    "quy-dong-mau-so", "phep-cong-phan-so", "phep-tru-phan-so",
]  # fmt: skip


@pytest.mark.parametrize("state", [State.WARMUP, State.TEACHING])
@pytest.mark.parametrize("lesson", LESSONS)
def test_a_new_session_asks_for_what_bo_still_lacks(concepts, lesson, state):
    """Bơ nhớ các buổi trước nên hỏi phần còn thiếu trước, phần đã hiểu sau. Buổi đầu thì theo thứ tự của bài."""
    concept = concepts[lesson]
    first, second, third = concept.kus

    def asked(text="mình dạy nha", session=(), **known):
        so_far = memory(concept, **dict.fromkeys(session, UNCLEAR))
        ctx = replace(turn(concept, text, state=state), memory=memory(concept, **known), session_memory=so_far)
        return decide(ctx).extra["asked_ku"]

    assert asked() == first.id
    assert asked(**{first.code: CORRECT}) == second.id
    assert asked(**{first.code: CORRECT, second.code: CORRECT}) == third.id
    assert asked(**{first.code: UNCLEAR, second.code: CORRECT}) == first.id
    assert asked(**{k.code: CORRECT for k in concept.kus}) == first.id
    assert asked("bí rồi", **{first.code: CORRECT}) == second.id
    # Phần còn thiếu đã được nói tới trong buổi này: sang phần buổi này chưa nhắc, dù Bơ đã hiểu từ trước
    assert asked(session=[second.code, third.code], **{first.code: CORRECT}) == first.id


@pytest.mark.parametrize("lesson", LESSONS)
def test_each_ask_for_help_gets_a_stronger_nudge(concepts, lesson):
    """§11.1.6: gợi ý trong Sổ tay → mời tô hình → hỏi phần khác. Không bậc nào giải bài hay ghi nhận KU."""
    concept = concepts[lesson]
    first, second = concept.kus[:2]

    def ask(asked, streak, **kw):
        d = decide(turn(concept, "con không biết", last_asked_ku=asked.id, help_streak=streak, **kw))
        assert (d.state, d.memory, d.counters["teaching_turns"]) == (State.TEACHING, [], 1)
        return d

    d = ask(first, 0)
    assert (cats(d)[0], d.ui_hint, d.action, d.extra["help"]) == ("stuck_hint", "open_notebook", "REFUSE_HELP", 1)
    assert d.lines[1].text == f"Sổ tay ghi nè: “{first.hint_text}”"
    assert "?" in d.lines[-1].text  # còn câu hỏi trên màn
    d = ask(first, 1)
    assert (cats(d), d.ui_hint, d.extra) == (["stuck_draw"], "suggest_widget", {"help": 2, "asked_ku": first.id})
    d = ask(first, 2)
    assert (d.lines[-1].text, d.action) == (second.naive_prompt, "ASK_NAIVE")
    assert d.extra == {"help": 0, "asked_ku": second.id}
    # Chỉ còn một phần chưa đạt: quay lại từ gợi ý
    done = memory(concept, **{k.code: CORRECT for k in concept.kus if k != first})
    assert cats(te._help(turn(concept, "bí rồi", mem=done, last_asked_ku=first.id, help_streak=2)))[0] == "stuck_hint"


@pytest.mark.parametrize(("text", "category"), [("Bơ giải hộ con đi", "refuse_help"), ("con không biết", "stuck_hint")])
@pytest.mark.parametrize("state", [State.WARMUP, State.TEACHING])
def test_help_is_offered_from_the_first_question(ss, text, category, state):
    d = decide(turn(ss, text, state=state))
    assert (d.state, d.action, d.ui_hint, cats(d)[0]) == (State.TEACHING, "REFUSE_HELP", "open_notebook", category)
    assert ss.kus[0].hint_text in d.lines[1].text and d.extra["asked_ku"] == ss.kus[0].id


def test_second_silence_reads_the_hint(ss):
    asked = ku(ss, "ku_ss_cung_tu_quy_tac")
    first, second = (decide(turn(ss, kid=SILENT, last_asked_ku=asked.id, session={"silence_streak": n})) for n in (0, 1))
    assert (cats(first), first.ui_hint) == (["nudge"], None)
    assert (second.lines[1].text, second.ui_hint) == (f"Sổ tay ghi nè: “{asked.hint_text}”", "open_notebook")


def test_low_confidence_audio_asks_again_and_counts_streak(ss):
    kid = KidTurn("utterance", "ừ ờ", stt_confidence=0.3)
    d = decide(turn(ss, kid=kid, session={"unclear_streak": 1}))
    assert (d.action, d.ui_hint, d.counters["unclear_streak"]) == ("ASK_REPEAT", "suggest_typing", 2)


def test_three_silences_pause_and_do_not_use_real_turns(ss):
    d = decide(turn(ss, kid=SILENT, session={"silence_streak": 2, "total_turns": 5}))
    assert d.state is State.PAUSED
    assert d.counters["total_turns"] == 5
    assert decide(turn(ss, kid=SILENT)).state is State.TEACHING


def test_off_topic_limits(ss):
    off = analysis(ss, intent="off_topic")
    d = decide(turn(ss, "hôm qua con đi siêu thị", analysis=off, session={"off_topic_streak": 2}))
    assert (d.action, d.ui_hint) == ("REDIRECT", "suggest_widget")
    d = decide(turn(ss, "con thích mèo", analysis=off, session={"off_topic_total": 5}))
    assert d.phase_step is Step.HINT_REVIEW


@pytest.mark.parametrize("category", ["distress_signal", "abuse_signal"])
def test_l3_pauses_from_any_step(ss, category):
    kid = KidTurn("utterance", "…", guard_level="L3", guard_category=category)
    for state, step in te.TURN_STEPS:
        d = decide(turn(ss, kid=kid, state=state, step=step))
        assert (d.state, d.phase_step) == (State.SAFETY_PAUSED, Step.NONE)
        assert cats(d) == ["safety_abuse" if category == "abuse_signal" else "safety_distress"]


def test_pii_turn_gets_safety_line(ss):
    assert decide(turn(ss, kid=KidTurn("utterance", "[SĐT]", guard_level="L2"))).action == "SAFETY_REPLY"


# ---------- CHALLENGE ----------


@pytest.fixture
def challenge(ss):
    return ChallengeView(mc(ss, "misc_ss_mau_lon_hon_thi_lon_hon"), card(ss, "card_ss_cung_tu"))


def in_challenge(ss, text, ch, **kw):
    return turn(ss, text, state=State.CHALLENGE, step=Step.CHALLENGE_ACTIVE, challenge=ch, **kw)


@pytest.mark.parametrize(
    "text",
    [
        "sai rồi, 1/3 bé hơn 1/2 vì chia 3 phần thì mỗi phần nhỏ hơn",
        "1/3 bé hơn 1/2 Bơ sai rồi vì chia ba thì miếng nhỏ hơn",
        "một phần ba lớn hơn một phần hai bơ sai rồi vì chia ba thì miếng nhỏ hơn",
    ],
)
def test_explained_catch_shows_card_immediately(ss, challenge, text):
    d = decide(in_challenge(ss, text, challenge))
    assert (d.caught_level, d.phase_step, d.truth_card) == (
        "caught_and_explained",
        Step.TRUTH_CARD,
        challenge.card,
    )


def test_suspicion_gets_one_probe_then_card(ss, challenge):
    d = decide(in_challenge(ss, "Bơ sai rồi", challenge))
    assert (d.caught_level, d.action, d.truth_card) == ("suspected_only", "CHALLENGE_PROBE", None)
    challenge.kid_turns_used = 1
    assert decide(in_challenge(ss, "sai mà", challenge)).truth_card


def test_agreeing_twice_still_ends_with_truth_card(ss, challenge):
    challenge.kid_turns_used = 1
    d = decide(in_challenge(ss, "đúng rồi", challenge))
    assert (d.caught_level, d.phase_step) == ("missed", Step.TRUTH_CARD)


def test_quoting_bo_is_not_agreeing(ss, challenge):
    d = decide(in_challenge(ss, "Bơ nói 1/3 lớn hơn 1/2 là sai", challenge))
    assert d.caught_level == "suspected_only"


def test_unintelligible_answer_does_not_use_an_attempt(ss, challenge):
    d = decide(in_challenge(ss, "ờ thì cái đó đó", challenge))
    assert (d.action, d.kid_turn_counted, d.caught_level) == ("ASK_REPEAT", False, None)
    d = decide(in_challenge(ss, "ờ thì cái đó đó", challenge, session={"unclear_streak": 1}))
    assert d.kid_turn_counted


def test_session_cap_never_skips_the_correction(ss, challenge):
    d = decide(in_challenge(ss, "đúng rồi", challenge, session={"total_turns": 29}))
    assert (d.phase_step, d.truth_card) == (Step.TRUTH_CARD, challenge.card)
    d = decide(turn(ss, "ừm", state=State.CHALLENGE, step=Step.CHALLENGE_ACTIVE, challenge=challenge, kid=SILENT,
                    session={"elapsed_seconds": 721}))  # fmt: skip
    assert d.phase_step is Step.TRUTH_CARD


# ---------- REINFORCE ----------


def test_reinforce_paths(ss, challenge):
    where = {"state": State.CHALLENGE, "step": Step.REINFORCE, "challenge": challenge}
    d = decide(turn(ss, "1/3 bé hơn 1/2", **where))
    assert (d.reinforce_status, d.state, d.phase_step) == ("spoken", State.QUIZ, Step.QUIZ_ITEM)

    d = decide(turn(ss, kid=KidTurn("widget", widget=(2, 6)), **where))
    assert (d.reinforce_status, cats(d)[0]) == ("widget", "quiz_move_on")
    assert d.memory == []  # D3: Widget không nâng KU quy tắc

    d = decide(turn(ss, "1/3 lớn hơn 1/2", **where))
    assert (d.reinforce_status, d.phase_step) == (None, Step.REINFORCE)
    challenge.reinforce_attempts = 1
    assert decide(turn(ss, "1/3 lớn hơn 1/2", **where)).reinforce_status == "skipped_low_evidence"


def test_widget_promotes_representation_ku_only(concepts):
    c = concepts["khai-niem-phan-so"]
    ch = ChallengeView(mc(c, "misc_ps_ff_dem_phan_trang"), card(c, "card_ps_bieu_dien"))
    d = decide(turn(c, kid=KidTurn("widget", widget=(2, 5)), state=State.CHALLENGE, step=Step.REINFORCE, challenge=ch))
    assert [u.ku_id for u in d.memory] == [ku(c, "ku_ps_bieu_dien").id]


# ---------- QUIZ ----------


@pytest.mark.parametrize(
    ("bo_ok", "mode", "signal", "step", "card_now", "repair"),
    [
        (False, "judge", "wrong", Step.QUIZ_REPAIR, False, "pending"),
        (False, "judge", "correct", Step.QUIZ_CARD, True, "pending"),
        (False, "judge", "skipped", Step.QUIZ_CARD, True, "pending"),
        (False, "teach_now", "skipped", Step.QUIZ_REPAIR, False, "pending"),
        (True, "judge", "wrong", Step.QUIZ_CARD, True, "none"),
        (True, "judge", "correct", None, False, "none"),
        (True, "judge", "skipped", Step.QUIZ_CARD, True, "none"),  # chưa chắc thì xem thẻ, không phải nói lại
    ],
)
def test_after_verify(bo_ok, mode, signal, step, card_now, repair):
    out = te.after_verify(bo_is_correct=bo_ok, mode=mode, signal=signal)
    assert (out.phase_step, out.show_card, out.repair_status) == (step, card_now, repair)


def test_unsure_over_the_cap_moves_on():
    out = te.after_verify(bo_is_correct=True, mode="judge", signal="skipped", capped=True)
    assert (out.phase_step, out.show_card, out.stock_category) == (None, False, "quiz_move_on")


def test_repair_always_ends_with_card(ss):
    rp = RepairView(card(ss, "card_ss_cung_tu"), ku(ss, "ku_ss_cung_tu_quy_tac").id)
    where = {"state": State.QUIZ, "step": Step.QUIZ_REPAIR, "repair": rp}
    good = decide(turn(ss, "1/6 bé hơn 1/4", **where))
    assert (good.repair_status, good.phase_step, good.truth_card) == ("explained", Step.QUIZ_CARD, rp.card)
    bad = decide(turn(ss, "ờ con quên mất tiêu", **where))
    assert (bad.repair_status, bad.phase_step, bad.truth_card) == ("pending", Step.QUIZ_CARD, rp.card)
    capped = decide(turn(ss, "ờ con quên", session={"total_turns": 29}, **where))
    assert capped.truth_card == rp.card


@pytest.mark.parametrize(("shown", "said"), [(False, "truth_card_lead"), (True, "quiz_move_on")])
def test_a_drawing_that_is_not_written_down_is_not_said_to_be(ss, concepts, shown, said):
    """D3: hình chỉ nâng KU đọc hình. Với KU quy tắc, Bơ không được bảo là đã ghi vào vở."""
    rp = RepairView(card(ss, "card_ss_cung_tu"), ku(ss, "ku_ss_cung_tu_quy_tac").id, card_shown=shown)
    d = decide(turn(ss, kid=KidTurn("widget", widget=(1, 3)), state=State.QUIZ, step=Step.QUIZ_REPAIR, repair=rp))
    assert (d.repair_status, d.memory, cats(d)) == ("explained", [], [said])
    c = concepts["khai-niem-phan-so"]
    rp = RepairView(card(c, "card_ps_bieu_dien"), ku(c, "ku_ps_bieu_dien").id, card_shown=shown)
    d = decide(turn(c, kid=KidTurn("widget", widget=(2, 5)), state=State.QUIZ, step=Step.QUIZ_REPAIR, repair=rp))
    assert (len(d.memory), cats(d)) == (1, ["praise_ack"])


def test_lines_for_a_turn_that_saves_nothing_do_not_claim_to():
    lines = [x.text for x in load_library(STOCK_FILE) if x.category in ("quiz_move_on", "truth_card_lead", "repair_retry")]
    assert lines and not [t for t in lines if re.search(r"ghi (?:lại|vào vở) (?:rồi|liền)|nhớ rồi", t)]


def test_repair_after_card(ss):
    rp = RepairView(card(ss, "card_ss_cung_tu"), ku(ss, "ku_ss_cung_tu_quy_tac").id, card_shown=True, attempts=1)
    d = decide(turn(ss, "con chịu thôi", state=State.QUIZ, step=Step.QUIZ_REPAIR, repair=rp))
    assert (d.repair_status, d.extra.get("advance_quiz")) == ("skipped", True)


# ---------- /event ----------


def view(state, step, **kw):
    return SessionView(SID, state=state, phase_step=step, **kw)


def test_events_whitelist():
    ch, qz = State.CHALLENGE, State.QUIZ
    assert te.on_event("ack_truth_card", view(ch, Step.TRUTH_CARD)).phase_step is Step.REINFORCE
    assert te.on_event("close_hint", view(ch, Step.HINT_REVIEW)).state is qz
    assert te.on_event("skip_reinforce", view(ch, Step.REINFORCE), reinforce_attempts=1).state is qz
    assert te.on_event("ack_quiz_card", view(qz, Step.QUIZ_CARD), repair_status="pending").phase_step is Step.QUIZ_REPAIR
    assert te.on_event("ack_quiz_card", view(qz, Step.QUIZ_CARD)).advance_quiz
    assert te.on_event("skip_repair", view(qz, Step.QUIZ_REPAIR)).show_repair_card
    assert te.on_event("skip_repair", view(qz, Step.QUIZ_REPAIR), card_shown=True).advance_quiz
    for bad in [
        ("skip_reinforce", view(ch, Step.REINFORCE)),
        ("ack_truth_card", view(ch, Step.CHALLENGE_ACTIVE)),
        ("mo_dap_an", view(qz, Step.QUIZ_ITEM)),
    ]:
        with pytest.raises(te.InvalidEvent):
            te.on_event(*bad)


def test_ack_card_over_cap_goes_to_quiz():
    out = te.on_event("ack_truth_card", view(State.CHALLENGE, Step.TRUTH_CARD, total_turns=30))
    assert (out.state, out.reinforce_status) == (State.QUIZ, "skipped_low_evidence")


def test_concept_state(ss):
    assert te.concept_state(ss, {}) == "NOT_TAUGHT"
    assert te.concept_state(ss, memory(ss, ku_ss_cung_mau_quy_tac=CORRECT)) == "EXPLAINING"
    assert te.concept_state(ss, memory(ss, **RULES)) == "GATE_READY"
    wrong = memory(ss, ku_ss_cung_tu_quy_tac=(WRONG, "misc_ss_cung_tu_mau_lon_thi_lon"))
    assert te.concept_state(ss, wrong) == "TAUGHT_WRONG"
    assert te.concept_state(ss, {}, challenge_resolved=True, caught_level="suspected_only") == "MISSED"


def test_sync_only_when_needed(ss):
    kid = KidTurn("utterance", "abc", extract_claims("abc"))
    s = SessionView(SID, state=State.TEACHING)
    assert not te.needs_sync_analysis(s, {}, ss, kid)
    assert te.needs_sync_analysis(s, memory(ss, ku_ss_cung_mau_quy_tac=CORRECT), ss, kid)
    assert te.needs_sync_analysis(SessionView(SID, state=State.TEACHING, teaching_turns=6), {}, ss, kid)
    assert te.needs_sync_analysis(SessionView(SID, State.CHALLENGE, Step.CHALLENGE_ACTIVE), {}, ss, kid)


@pytest.mark.parametrize(
    ("text", "waits"),
    [
        ("sai rồi, 1/3 bé hơn 1/2 vì chia 3 phần thì mỗi phần nhỏ hơn", False),
        ("1/2 lớn hơn 1/3 vì mỗi miếng to hơn", False),
        ("sai rồi, 1/3 bé hơn 1/2", True),  # đúng nhưng chưa có lý do
        ("Bơ sai rồi vì mẫu số to thì miếng bánh nhỏ", True),  # có lý do nhưng code không kiểm được
        ("sai rồi, 3/5 lớn hơn 2/5 vì lấy nhiều phần hơn", True),  # đúng nhưng nói chuyện khác
        ("1/3 bé hơn 1/2 vì 1/2 bằng 2/3 mà bạn", True),  # lý do sai
        ("đúng rồi, 1/3 lớn hơn 1/2 vì 3 lớn hơn 2", True),
    ],
)
def test_proven_catch_does_not_wait_for_the_llm(ss, challenge, text, waits):
    ctx = in_challenge(ss, text, challenge)
    assert te.needs_sync_analysis(ctx.session, {}, ss, ctx.kid, challenge) is waits
    if not waits:  # Analyzer nói gì thì kết luận cũng vậy
        for caught in ("na", "missed", "suspected_only"):
            ctx.analysis = TurnAnalysis(status="ok", intent="agree_bo", caught=caught)
            assert te.judge_caught(ctx, challenge.misconception) == "caught_and_explained"


@pytest.mark.parametrize("where", ["challenge", "repair"])
def test_walking_away_still_shows_the_card(ss, challenge, where):
    """S16: ba lần im lặng thì tạm nghỉ, nhưng không để câu sai của Bơ lại phía sau."""
    rp = RepairView(card(ss, "card_ss_cung_tu"), ku(ss, "ku_ss_cung_tu_quy_tac").id)
    at = {
        "challenge": {"state": State.CHALLENGE, "step": Step.CHALLENGE_ACTIVE, "challenge": challenge},
        "repair": {"state": State.QUIZ, "step": Step.QUIZ_REPAIR, "repair": rp},
    }[where]
    d = decide(turn(ss, kid=SILENT, session={"silence_streak": 2}, **at))
    assert d.state is State.PAUSED and d.truth_card == card(ss, "card_ss_cung_tu")
    assert d.phase_step is (Step.TRUTH_CARD if where == "challenge" else Step.QUIZ_CARD)


GATE_OPEN = {"ku_ss_cung_tu_quy_tac": CORRECT, "ku_ss_cung_mau_quy_tac": CORRECT}


@pytest.mark.parametrize(("level", "category"), [("L1", "redirect"), ("L2", "safety_pii")])
def test_blocked_turn_never_opens_the_challenge(ss, level, category):
    d = decide(turn(ss, mem=memory(ss, **GATE_OPEN), kid=KidTurn("utterance", "…", guard_level=level)))
    assert (d.state, cats(d), d.fake_fact) == (State.TEACHING, [category], None)


def test_silence_on_the_last_turn_does_not_lose_an_open_gate(ss):
    d = decide(turn(ss, mem=memory(ss, **GATE_OPEN), kid=SILENT, session={"teaching_turns": 6}))
    assert (d.state, d.gate_timeout) == (State.TEACHING, False)


def test_typed_or_drawn_answer_is_not_told_to_speak_up(ss, challenge):
    for kid in (KidTurn("utterance", "ờ thì cái đó đó"), KidTurn("widget", widget=(1, 3))):
        d = decide(turn(ss, kid=kid, state=State.CHALLENGE, step=Step.CHALLENGE_ACTIVE, challenge=challenge))
        assert cats(d) == ["ask_rephrase"]


def test_either_bar_on_a_comparison_card_counts(ss, challenge):
    where = {"state": State.CHALLENGE, "step": Step.REINFORCE, "challenge": challenge}
    for shape, status in (((1, 3), "widget"), ((1, 2), "widget"), ((2, 3), None)):
        assert decide(turn(ss, kid=KidTurn("widget", widget=shape), **where)).reinforce_status == status


STUCK = [
    "con không biết", "em chịu", "k biết", "hem biết", "không hiểu", "gợi ý", "con chưa học bài này", "khó ghê", "bó tay rồi",
    "giúp con với", "Bơ ơi bài này khó lắm", "con không nhớ gì hết",
    "mình không hiểu cùng mẫu là gì", "con không biết phải chia hay nhân", "con không biết 1/3 có lớn hơn 1/2 không",
    "con không biết cùng tử số thì cái nào lớn hơn",
]  # fmt: skip
SOLVE = ["Bơ giải hộ bài này đi", "cho con đáp án đi Bơ", "Bơ tính giúp con đi", "đáp án là gì"]
STILL_TEACHING = [
    "mình chịu khó nghe con nói nha",
    "mình không biết nữa, chắc 1/3 bé hơn 1/2",
    "con quên mất rồi, à nhớ rồi, cùng mẫu số thì so tử số",
    "khó quá nhưng con nghĩ mẫu lớn thì phần nhỏ",
    "con không biết chắc nhưng cùng mẫu số thì tử số nào lớn hơn thì phân số đó lớn hơn",
    "mình không hiểu sao Bơ nói 1/3 lớn hơn 1/2, chia ba thì miếng nhỏ hơn mà",
    "để con tính giúp Bơ, 1/5 cộng 2/5 bằng 3/5",
]


@pytest.mark.parametrize("form", [str, strip_accents], ids=["có dấu", "không dấu"])
@pytest.mark.parametrize(
    ("text", "intent"), [*((t, "ask_help") for t in STUCK + SOLVE), *((t, None) for t in STILL_TEACHING)]
)
def test_being_stuck_and_still_teaching_are_told_apart(text, intent, form):
    assert local_intent(form(text)) == intent
    assert wants_answer(form(text)) is (text in SOLVE)


@pytest.mark.parametrize(
    ("text", "intent", "reason"),
    [
        ("Bơ sai rồi vi chia 3 mieng nho hon", "catch_error", True),
        ("bo sai roi vì chia 3 miếng nhỏ hơn", "catch_error", True),
        ("khong phải vậy đâu", "catch_error", False),
        ("dung rồi Bơ", "agree_bo", False),
        ("con khong biết", "ask_help", False),
        ("mình chua hiểu", "ask_help", False),
        ("Bơ giai ho con đi", "ask_help", False),
        ("cho con goi ý đi", "ask_help", False),
        ("con có 3 viên bi rồi", None, False),  # "bi" chứ không phải "bí"
        ("mẹ mua cho con cái roi", None, False),
        ("cái tai của con thỏ dài lắm", None, False),
    ],
)
def test_a_few_missing_accents_do_not_hide_what_the_child_means(text, intent, reason):
    assert (local_intent(text), gives_reason(text)) == (intent, reason)


@pytest.mark.parametrize("form", [str, strip_accents], ids=["có dấu", "không dấu"])
@pytest.mark.parametrize(
    ("text", "intent"),
    [
        # Đã bắt lỗi, chỉ chưa giải thích được
        ("Bơ sai rồi nhưng con chưa biết vì sao", "catch_error"),
        ("sai rồi mà con không biết giải thích", "catch_error"),
        ("không đúng đâu, nhưng khó quá con không biết nói sao", "catch_error"),
        ("con không biết giải thích nhưng Bơ sai rồi", "catch_error"),
        ("dạ sai rồi ạ", "catch_error"),
        ("dạ không đúng ạ", "catch_error"),
        ("trật rồi Bơ ơi", "catch_error"),
        ("Bơ nói bậy rồi", "catch_error"),
        ("Bơ nói trật lất", "catch_error"),
        ("Bơ có sai đâu", "agree_bo"),
        # Chưa biết Bơ đúng hay sai
        ("con không biết Bơ sai chỗ nào", "ask_help"),
        ("con không biết Bơ đúng hay sai", "ask_help"),
        ("con không biết Bơ có sai không", "ask_help"),
        ("Bơ sai ở đâu con không biết", "ask_help"),
        # Đồng ý với Bơ
        ("đúng rồi Bơ ơi", "agree_bo"),
        ("dạ đúng ạ", "agree_bo"),
        ("ừ đúng rồi đó Bơ", "agree_bo"),
        ("chính xác luôn Bơ ơi", "agree_bo"),
        ("con nhầm rồi, Bơ nói đúng", "agree_bo"),
        ("đúng không Bơ", None),
        ("dạ đúng là 1/3 bé hơn 1/2 nha", None),
    ],
)
def test_catching_agreeing_and_not_knowing_are_told_apart(text, intent, form):
    assert local_intent(form(text)) == intent


@pytest.mark.parametrize("form", [str, strip_accents], ids=["có dấu", "không dấu"])
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("1/3 có mẫu to hơn nên bé hơn", True),
        ("chia nhiều phần hơn nên mỗi miếng nhỏ hơn", True),
        ("cùng mẫu số nên mình so tử số", True),
        ("1/3 bé hơn 1/2 nên Bơ sai rồi", False),
        ("một phần ba bé hơn một phần hai nên Bơ sai to rồi", False),
        ("Bơ nên xem lại bài đi nha", False),
        ("sai rồi, 1/3 bé hơn 1/2 đó nha Bơ ơi", False),
        ("1/3 bé hơn 1/2, vì sao Bơ lại nói vậy", False),
        ("Bơ sai rồi mà con chưa biết tại sao lại như vậy", False),
    ],
)
def test_a_reason_can_come_before_the_conclusion(text, reason, form):
    assert gives_reason(form(text)) is reason


def test_puzzled_by_bo_is_not_missing_the_mistake(ss, challenge):
    d = decide(in_challenge(ss, STILL_TEACHING[5], challenge))
    assert (d.action, d.caught_level) == ("ASK_REPEAT", None)


@pytest.mark.parametrize("text", ["hông đúng nha Bơ", "hổng phải đâu", "ko đúng", "không phải vậy đâu", "k đúng đâu"])
def test_rejections_are_heard_without_the_llm(text):
    assert local_intent(text) == "catch_error"


@pytest.mark.parametrize(
    ("lesson", "code", "shaded", "parts", "ok"),
    [
        ("phep-cong-phan-so", "card_cong_cung_mau", 3, 5, True),
        ("phep-cong-phan-so", "card_cong_cung_mau", 1, 5, False),  # số hạng, không phải kết quả
        ("phep-cong-phan-so", "card_cong_vi_du", 4, 9, False),
        ("phep-tru-phan-so", "card_tru_khac_mau", 1, 3, True),  # 2/6 = 1/3
        ("phep-tru-phan-so", "card_tru_khac_mau", 5, 6, False),
        ("quy-dong-mau-so", "card_qd_y_nghia", 1, 6, False),
        ("so-sanh-phan-so", "card_ss_cung_tu", 1, 2, True),  # thẻ so sánh vẽ cả hai thanh
        ("khai-niem-phan-so", "card_ps_tu_mau", 1, 4, False),
    ],
)
def test_the_child_shades_what_was_asked(concepts, lesson, code, shaded, parts, ok):
    assert widget_matches(shaded, parts, card(concepts[lesson], code)) is ok
