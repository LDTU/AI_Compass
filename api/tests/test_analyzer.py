import asyncio
import json
from uuid import UUID

import pytest

from app.core.llm_client import LLMError, LLMResult, LLMUsage
from app.core.mock_llm import MockLLMClient
from app.engine.analyzer import (
    OUTPUT_SCHEMA,
    TurnAnalysis,
    TurnToAnalyze,
    analyze,
    detect_misconception,
    general_form,
    named_kinds,
)
from app.engine.evidence import analyzer_updates, apply_updates, math_updates
from app.engine.math_check import extract_claims
from app.engine.types import CORRECT, UNCLEAR, WRONG, MemoryItem, MemoryUpdate
from tests.helpers import SID, ku, mc, memory

SAME_DEN = {"compare_same_den", "add_same_den", "sub_same_den"}
OTHER_DEN = {"add_other", "sub_other"}


class Scripted(MockLLMClient):
    """Trả đúng JSON được chỉ định (hoặc ném lỗi)."""

    def __init__(self, reply):
        super().__init__()
        self.reply = reply

    async def complete_json(self, **kw):
        if isinstance(self.reply, Exception):
            raise self.reply
        text = self.reply if isinstance(self.reply, str) else json.dumps({"turns": self.reply})
        return LLMResult(text, LLMUsage("x"))


def out(t=1, ku_=(), intent="teach", caught="na", idea="full", gist=""):
    return {
        "at": t,
        "intent": intent,
        "gist": gist,
        "idea": idea,
        "ku": [dict(zip(("k", "st", "wrong"), k, strict=True)) for k in ku_],
        "caught": caught,
        "safety": False,
    }


async def run(ss, reply, *texts, phase="TEACHING", active=None):
    turns = [TurnToAnalyze(t, extract_claims(t)) for t in texts]
    results, _ = await analyze(Scripted(reply), system_prompt="", concept=ss, phase=phase, turns=turns, active=active)
    return results


@pytest.mark.parametrize(
    ("reply", "status"),
    [
        ("không phải json", "parse_error"),
        ([{"t": 1}], "parse_error"),
        (TimeoutError(), "timeout"),
        (LLMError("refused"), "refused"),
    ],
)
async def test_failures_become_unclear(ss, reply, status):
    (result,) = await run(ss, reply, "abc")
    assert (result.status, result.verdicts) == (status, [])


async def test_batch_keeps_order_and_missing_turn_fails_alone(ss):
    a, b = await run(ss, [out(2, [("K1", CORRECT, None)])], "một", "hai")
    assert (a.status, b.status) == ("parse_error", "ok")
    assert b.verdicts[0].ku_id == ku(ss, "ku_ss_cung_mau_quy_tac").id


async def test_unknown_or_mismatched_codes_are_dropped(ss):
    (r,) = await run(ss, [out(1, [("K5", CORRECT, None), ("K1", WRONG, None)])], "abc")
    assert [(v.status, v.misconception_id) for v in r.verdicts] == [(UNCLEAR, None)]


@pytest.mark.parametrize("idea", ["partial", "none"])
@pytest.mark.parametrize("verdict", [("K1", CORRECT, None), ("K1", WRONG, "M1")])
async def test_half_said_ideas_are_never_judged(ss, idea, verdict):
    (r,) = await run(ss, [out(1, [verdict], idea=idea)], "cùng mẫu thì dễ mà")
    assert [(v.status, v.misconception_id) for v in r.verdicts] == [(UNCLEAR, None)]


@pytest.mark.parametrize(
    ("say", "gist", "status"),
    [
        ("mẫu giống nhau thì so như thường", "cùng mẫu thì so tử số", UNCLEAR),
        ("cứ làm tới khi hết thì thôi", "chia tới khi không chia được", UNCLEAR),
        ("số dưới bằng nhau thì số trên to là to", "cùng mẫu → tử to thì phân số to", CORRECT),
        ("cat banh ra ma mau giong nhau thi tu to la to", "chia bánh, cùng mẫu → tử to thì to", CORRECT),
        ("cả hai đứa cùng gấp lên", "nhân cả tử và mẫu", CORRECT),
        ("3/4 lớn hơn 1/4 vì lấy nhiều miếng hơn", "cùng mẫu → tử to thì to", CORRECT),
    ],
)
async def test_words_the_child_never_said_are_not_judged(ss, say, gist, status):
    (r,) = await run(ss, [out(1, [("K1", CORRECT, None)], gist=gist)], say)
    assert [v.status for v in r.verdicts] == [status]


@pytest.mark.parametrize(
    ("say", "kinds"),
    [
        ("rút gọn là chia cả hai số cho ước chung", {"reduce"}),
        ("mẫu giống nhau thì tử to hơn là lớn hơn", SAME_DEN),
        ("số ở dưới bằng nhau thì so số ở trên", SAME_DEN),
        ("cùng số trên thì mẫu to là bé", {"compare_same_num"}),
        ("cung tu so thi mau to la be", {"compare_same_num"}),
        ("cùng mau thì tử lớn hơn là lớn hon", SAME_DEN),
        ("cùng mẫu thì nhìn tử, cùng tử thì nhìn mẫu", SAME_DEN | {"compare_same_num"}),
        ("cùng mẫu thì cộng tử giữ nguyên mẫu", SAME_DEN),
        ("khác mẫu thì quy đồng rồi cộng", OTHER_DEN),
        ("không cùng mẫu thì phải làm cho giống nhau", OTHER_DEN),
        ("đổi cho cùng mẫu rồi mới cộng", OTHER_DEN),
        ("đổi hai cái cho giống mẫu rồi trừ", OTHER_DEN),
        ("tử số bằng số phần mình lấy", set()),
        ("chia nhiều người thì miếng nhỏ", set()),
    ],
)
def test_the_child_names_the_case(say, kinds):
    assert named_kinds(say) == kinds


async def test_evidence_goes_to_the_unit_the_child_named(ss, concepts):
    bn = concepts["phan-so-bang-nhau-rut-gon"]
    (r,) = await run(bn, [out(1, [("K2", CORRECT, None), ("K3", CORRECT, None)])], "rút gọn là chia cả hai cho ước chung")
    assert [v.ku_id for v in r.verdicts] == [ku(bn, "ku_rut_gon").id]
    (r,) = await run(ss, [out(1, [("K1", CORRECT, None)])], "cùng tử thì mẫu to là phân số bé")
    assert r.verdicts == []
    # Ví dụ so sánh hợp với cả hai trường hợp; câu không gọi tên trường hợp nào thì giữ kết quả của model
    (r,) = await run(ss, [out(1, [("K3", CORRECT, None)])], "cùng tử thì mẫu to là phân số bé")
    assert len(r.verdicts) == 1


async def test_adding_like_and_unlike_fractions_are_told_apart(concepts):
    add = concepts["phep-cong-phan-so"]
    same, other = ku(add, "ku_cong_cung_mau"), ku(add, "ku_cong_khac_mau")
    both = [out(1, [("K1", CORRECT, None), ("K2", CORRECT, None)])]
    (r,) = await run(add, both, "khác mẫu thì quy đồng rồi mới cộng")
    assert [v.ku_id for v in r.verdicts] == [other.id]
    (r,) = await run(add, both, "cùng mẫu thì cộng tử thôi")
    assert [v.ku_id for v in r.verdicts] == [same.id]


@pytest.mark.parametrize(
    ("lesson", "say", "code"),
    [
        ("phep-cong-phan-so", "1/5 + 2/5 = 3/10", "misc_cong_ca_mau"),
        ("phep-cong-phan-so", "1/2 + 1/6 = 2/8", "misc_cong_khac_mau_ca_mau"),
        ("phep-cong-phan-so", "1/2 + 1/6 = 2/6", "misc_cong_khong_quy_dong"),
        ("phep-tru-phan-so", "5/8 trừ 2/8 bằng 3/16", "misc_tru_ca_mau"),
        ("phep-tru-phan-so", "5/8 trừ 2/8 bằng 3/0", "misc_tru_ca_mau"),
        ("phep-tru-phan-so", "5/6 trừ 1/2 bằng 4/4", "misc_tru_khac_mau_ca_mau"),
        ("phep-tru-phan-so", "3/4 − 1/2 = 2/4", "misc_tru_khong_quy_dong"),
        ("quy-dong-mau-so", "1/2 quy đồng thành 1/6", "misc_qd_giu_tu"),
        ("quy-dong-mau-so", "3/6 lớn hơn 1/2", "misc_qd_doi_gia_tri"),
    ],
)
def test_a_wrong_answer_is_filed_under_the_right_mistake(concepts, lesson, say, code):
    (claim,) = extract_claims(say)
    assert detect_misconception(concepts[lesson], claim).code == code


async def test_code_beats_llm(ss):
    ku2 = ku(ss, "ku_ss_cung_tu_quy_tac")
    (r,) = await run(ss, [out(1, [("K2", CORRECT, None)])], "1/3 lớn hơn 1/2")
    assert r.verdict_for(ku2.id) == WRONG
    (r,) = await run(ss, [out(1, [("K2", WRONG, "M1")])], "1/3 bé hơn 1/2")
    assert r.verdict_for(ku2.id) == UNCLEAR
    # Lời trích để bác bỏ không phải bé dạy sai
    (r,) = await run(ss, [out(1, [("K2", CORRECT, None)])], "Bơ bảo 1/3 lớn hơn 1/2 là sai")
    assert r.verdict_for(ku2.id) == CORRECT


@pytest.mark.parametrize(
    ("lesson", "alias", "code", "say", "verdict"),
    [
        ("phan-so-bang-nhau-rut-gon", "K2", "ku_bang_nhau_chia", "chia tử số thôi, 6/8 = 3/8", WRONG),
        ("phan-so-bang-nhau-rut-gon", "K1", "ku_bang_nhau_nhan", "1/4 bằng 2/4", WRONG),
        ("quy-dong-mau-so", "K3", "ku_qd_thuc_hien", "2/3 bằng 2/9", WRONG),
        # So sánh hai phân số cùng tử số mà bảo bằng nhau vẫn là chuyện của phần "cùng tử số"
        ("so-sanh-phan-so", "K2", "ku_ss_cung_tu_quy_tac", "cùng tử số thì 1/3 bằng 1/2", WRONG),
        ("so-sanh-phan-so", "K2", "ku_ss_cung_tu_quy_tac", "1/2 bằng 2/4", CORRECT),
    ],
)
async def test_code_checks_claims_that_two_fractions_are_equal(concepts, lesson, alias, code, say, verdict):
    concept = concepts[lesson]
    (r,) = await run(concept, [out(1, [(alias, CORRECT, None)])], say)
    assert r.verdict_for(ku(concept, code).id) == verdict


@pytest.mark.parametrize(
    ("say", "taught"),
    [("1/2 quy đồng thành 3/6", True), ("1/2 = 3/6", True), ("1/2 không bằng 1/6", False), ("1/2 không bằng 2/3", False)],
)
def test_two_unequal_fractions_are_not_an_example_of_equal_ones(concepts, say, taught):
    """ "1/2 không bằng 1/6" là đúng, nhưng bé chưa quy đồng được phân số nào."""
    concept = concepts["quy-dong-mau-so"]
    done = {u.ku_id: u.status for u in math_updates(concept, extract_claims(say), say, 1)}
    assert done == ({ku(concept, "ku_qd_thuc_hien").id: CORRECT} if taught else {})


async def test_caught_only_in_challenge(ss):
    reply = [out(1, caught="caught_and_explained")]
    assert (await run(ss, reply, "abc"))[0].caught == "na"
    active = mc(ss, "misc_ss_mau_lon_hon_thi_lon_hon")
    kw = {"phase": "CHALLENGE_ACTIVE", "active": active}
    assert (await run(ss, reply, "chia nhiều phần thì nhỏ", **kw))[0].caught == "caught_and_explained"
    assert (await run(ss, reply, "1/3 lớn hơn 1/2", **kw))[0].caught == "suspected_only"


async def test_slow_llm_times_out(ss):
    turns = [TurnToAnalyze("abc")]
    llm = MockLLMClient(latency_s=1)
    async with asyncio.timeout(0.5):
        (r,), usage = await analyze(llm, system_prompt="", concept=ss, phase="TEACHING", turns=turns, timeout_s=0.02)
    assert (r.status, usage.status) == ("timeout", "timeout")


# ---------- Hợp nhất bộ nhớ ----------


def test_wrong_claim_is_recorded_without_llm(ss):
    (u,) = math_updates(ss, extract_claims("1/3 lớn hơn 1/2"), "…", 1)
    assert (u.ku_id, u.status) == (ku(ss, "ku_ss_cung_tu_quy_tac").id, WRONG)
    assert math_updates(ss, extract_claims("1/3 lớn hơn 1/2 đúng không?"), "…", 1) == []


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ((CORRECT, 3), (UNCLEAR, 4), CORRECT),
        ((WRONG, 3), (CORRECT, 4), CORRECT),
        ((CORRECT, 4), (WRONG, 3), CORRECT),  # kết quả lượt cũ về muộn
        ((WRONG, 4), (CORRECT, 4), WRONG),  # cùng lượt: code thắng Analyzer
    ],
)
def test_merge_is_monotonic(ss, first, second, expected):
    k = ku(ss, "ku_ss_cung_tu_quy_tac")
    m = mc(ss, "misc_ss_cung_tu_mau_lon_thi_lon").id

    def upd(s):
        return MemoryUpdate(k.id, s[0], m if s[0] == WRONG else None, "q", "analyzer", s[1])

    mem = apply_updates(apply_updates({}, [upd(first)], SID), [upd(second)], SID)
    assert mem[k.id].status == expected
    assert (mem[k.id].misconception_id is not None) == (expected == WRONG)


@pytest.mark.parametrize(
    ("before", "quote", "source", "session", "kept"),
    [
        (CORRECT, "lời giảng", "reinforce", SID, "lời giảng"),
        (CORRECT, "lời giảng", "quiz_repair", SID, "lời giảng"),
        (CORRECT, None, "reinforce", SID, "nói lại"),
        (CORRECT, "lời giảng", "analyzer", SID, "nói lại"),  # vẫn đang dạy: lời mới thay lời cũ
        (CORRECT, "lời giảng", "reinforce", UUID(int=2), "nói lại"),  # lời của buổi trước
        (UNCLEAR, "lời giảng", "reinforce", SID, "nói lại"),
        (WRONG, "lời giảng", "quiz_repair", SID, "nói lại"),
    ],
)
def test_restating_does_not_replace_the_explanation(ss, before, quote, source, session, kept):
    k = ku(ss, "ku_ss_cung_tu_quy_tac").id
    old = {k: MemoryItem(k, before, None, quote, SID, 3)}
    new = apply_updates(old, [MemoryUpdate(k, CORRECT, None, "nói lại", source, 9)], session)[k]
    assert (new.status, new.evidence_quote, new.source_turn_seq) == (CORRECT, kept, 9)


def test_new_session_overrides_old_turn_numbers(ss):
    old = memory(ss, ku_ss_cung_tu_quy_tac=CORRECT)
    k = ku(ss, "ku_ss_cung_tu_quy_tac").id
    old = apply_updates(old, [MemoryUpdate(k, CORRECT, None, "q", "analyzer", 20)], SID)
    new = apply_updates(old, [MemoryUpdate(k, UNCLEAR, None, "q", "analyzer", 2)], UUID(int=2))
    assert new[k].status == CORRECT


def test_failed_analysis_changes_nothing():
    assert analyzer_updates(TurnAnalysis(status="timeout"), "q", 1) == []


def test_wrong_teaching_is_stored_as_an_error_the_quiz_can_show(concepts):
    """LLM có thể chọn câu cố ý sai của Bơ (`fake_fact`). Quiz không có phương án nào gắn với nó."""
    for concept in concepts.values():
        shown = {o.maps_to_misconception_id for q in concept.quiz_items for o in q.options}
        for m in concept.misconceptions:
            assert str(general_form(concept, m).id) in shown, m.code
            assert general_form(concept, m).ku_id == m.ku_id


async def test_extra_units_never_cost_the_safety_signal(ss):
    many = [("K1", UNCLEAR, None), ("K2", UNCLEAR, None), ("K3", CORRECT, None)]
    (r,) = await run(ss, [out(1, many, gist="dài " * 100) | {"safety": True}], "abc")
    assert (r.status, r.safety, len(r.verdicts)) == ("ok", True, 2)


def test_field_order_makes_the_model_think_before_judging():
    """Nhà cung cấp sinh khóa theo thứ tự khai trong schema, hoặc theo chữ cái như Agnes: cả hai đều phải để model
    viết lại ý của bé, xét đủ ý, rồi mới chọn KU; và quyết định đúng/sai trước khi chọn mã lỗi."""
    turn = OUTPUT_SCHEMA["properties"]["turns"]["items"]["properties"]
    for order in (list(turn), sorted(turn)):
        assert order.index("at") < order.index("gist") < order.index("idea") < order.index("ku")
    ku_fields = turn["ku"]["items"]["properties"]
    assert list(ku_fields) == sorted(ku_fields) == ["k", "st", "wrong"]
