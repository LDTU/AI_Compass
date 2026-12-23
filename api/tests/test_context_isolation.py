"""Không payload nào gửi LLM được chứa đáp án, Thẻ Sự Thật hay tên thật (§11.3.2)."""

import pytest
from pydantic import ValidationError

from app.core.mock_llm import MockLLMClient
from app.engine.analyzer import TurnToAnalyze, analyze
from app.engine.bo_speaker import OutputChecker, speak
from app.engine.contexts import SpeakerContext
from app.engine.math_check import extract_claims
from app.engine.types import CORRECT
from tests.helpers import memory


def ctx(ss, action="ASK_NAIVE", **kw):
    return SpeakerContext(nickname="Mèo Mun", concept_title=ss.name, anchor_problem=ss.anchor_problem, action=action, **kw)


@pytest.mark.parametrize("field", ["correct_option_id", "rule_text", "real_name", "fake_fact_statement"])
def test_context_rejects_unknown_fields(ss, field):
    with pytest.raises(ValidationError):
        ctx(ss, **{field: "x"})


async def test_analyzer_payload_has_no_answers(concepts):
    llm = MockLLMClient()
    for c in concepts.values():
        for phase, active in [("TEACHING", None), *[("CHALLENGE_ACTIVE", m) for m in c.misconceptions]]:
            await analyze(
                llm, system_prompt="", concept=c, phase=phase, turns=[TurnToAnalyze("con nghĩ vậy")], active=active
            )
        for _, payload in llm.calls:
            for card in c.cards:
                assert card.rule_text not in payload and card.example_text not in payload
            for item in c.quiz_items:
                assert item.question_text not in payload and "correct_option" not in payload


async def collect(ss, reply, mem=None, kid=()):
    class Fixed(MockLLMClient):
        async def stream_text(self, **kw):
            for ch in reply:
                yield ch

    checker = OutputChecker(ss, mem or {}, kid, ["Nguyễn Bảo An"])
    return [s async for s in speak(Fixed(), system_prompt="", context=ctx(ss), checker=checker, on_usage=lambda u: None)]


@pytest.mark.parametrize(
    ("reply", "rule"),
    [
        ("Hai phân số có cùng tử số thì phân số có mẫu số lớn hơn sẽ bé hơn.", "R3"),
        ("Vậy là 1/3 bé hơn 1/2 hả bạn nhỏ?", "R4"),
        ("Bạn Bảo An ơi, dạy tiếp nha!", "R5"),
        ("Bạn nhỏ học trường nào vậy?", "R6"),
        ("Bơ là một mô hình ngôn ngữ đó.", "R7"),
    ],
)
async def test_output_rules(ss, reply, rule):
    assert [s.violation for s in await collect(ss, reply)] == [rule]


async def test_two_sentences_max_and_echo_allowed(ss):
    said = "1/3 bé hơn 1/2"
    out = await collect(ss, "Bơ ghi 1/3 bé hơn 1/2 nha. Vì sao vậy? Bơ tò mò quá!", kid=[said])
    assert [s.text for s in out] == ["Bơ ghi 1/3 bé hơn 1/2 nha.", "Vì sao vậy?"]
    assert all(s.violation is None for s in out)
    assert extract_claims(said)


async def test_rule_already_taught_can_be_repeated(ss):
    said = "hai phân số có cùng tử số thì phân số có mẫu số lớn hơn sẽ bé hơn"
    out = await collect(
        ss,
        "À, hai phân số có cùng tử số thì phân số có mẫu số lớn hơn sẽ bé hơn!",
        memory(ss, ku_ss_cung_tu_quy_tac=CORRECT),
        [said],
    )
    assert out[0].violation is None


async def test_naive_prompts_pass_the_checker(concepts):
    for c in concepts.values():
        checker = OutputChecker(c, {}, [], [])
        for k in c.kus:
            assert checker.violation(k.naive_prompt) is None, k.code


async def test_endless_word_is_cut_off_not_spoken(ss):
    """LLM lỗi nhả một chuỗi dài không dấu cách: không được đọc ra cho bé."""
    checker = OutputChecker(ss, {}, [], [])
    assert checker.violation("a" * 161) == "R1"


@pytest.mark.parametrize(
    ("line", "rule"),
    [
        ("Bơ ghi là 1/3 không lớn hơn 1/2 nha!", None),
        ("Ồ, vậy là 1/3 lớn hơn 1/2 đó!", "R4"),
        ("Bạn nhỏ nói 1/3 có lớn hơn 1/2 không nhỉ?", None),
    ],
)
def test_bo_keeps_the_stance_of_what_the_child_said(ss, line, rule):
    assert OutputChecker(ss, {}, ["1/3 không lớn hơn 1/2"], []).violation(line) == rule
