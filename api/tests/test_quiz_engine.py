import inspect
from dataclasses import replace

import pytest

from app.engine import quiz_engine as qe
from app.engine.types import CORRECT, UNCLEAR, WRONG
from tests.helpers import mc, memory

RULES = {"ku_ss_cung_mau_quy_tac": CORRECT, "ku_ss_cung_tu_quy_tac": CORRECT}


def answer(ss, code, mem):
    item = next(i for i in ss.quiz_items if i.code == code)
    return item, qe.decide_bo_answer(item, mem, {k.id: k.order_index for k in ss.kus})


def test_bo_answers_from_what_was_taught(ss):
    item, a = answer(ss, "q_ss_cung_tu_01", memory(ss, **RULES))
    assert (a.option_id, a.reason_code) == (item.correct_option_id, "ALL_TAUGHT")


@pytest.mark.parametrize("misc", ["misc_ss_cung_tu_mau_lon_thi_lon", "misc_ss_cung_tu_nhin_tu"])
def test_bo_repeats_the_childs_mistake(ss, misc):
    item, a = answer(ss, "q_ss_cung_tu_01", memory(ss, ku_ss_cung_tu_quy_tac=(WRONG, misc)))
    assert a.reason_code == "TAUGHT_WRONG"
    assert item.option(a.option_id).maps_to_misconception_id == str(mc(ss, misc).id)


@pytest.mark.parametrize(
    ("statuses", "reason"),
    [
        ({}, "NOT_TAUGHT"),
        ({"ku_ss_cung_tu_quy_tac": UNCLEAR}, "UNCLEAR_AS_NOT_TAUGHT"),
        ({"ku_ss_cung_tu_quy_tac": (WRONG, "misc_ss_mau_lon_hon_thi_lon_hon")}, "TAUGHT_WRONG_UNMAPPED"),
    ],
)
def test_blank_answers_never_reveal_or_guess(ss, statuses, reason):
    mem = memory(ss, **statuses)
    item, a = answer(ss, "q_ss_cung_tu_01", mem)
    assert (a.option_id, a.reason_code) == (item.not_taught_option_id, reason)
    assert qe.verify_mode(item, a) == "teach_now"
    text, _ = qe.explain(item, a, mem)
    assert item.option(item.correct_option_id).text not in text


def test_every_distractor_is_reachable(concepts):
    for concept in concepts.values():
        kus = {k.id: k for k in concept.kus}
        for item in concept.quiz_items:
            for option in item.options:
                if option.maps_to_misconception_id in (None, "not_taught"):
                    continue
                m = next(m for m in concept.misconceptions if str(m.id) == option.maps_to_misconception_id)
                mem = memory(concept, **{kus[m.ku_id].code: (WRONG, m.code)})
                a = qe.decide_bo_answer(item, mem, {})
                assert a.option_id == option.id, item.code


def test_selection_is_deterministic_and_covers_success(ss, concepts):
    review = concepts["khai-niem-phan-so"]
    mem = memory(ss, ku_ss_cung_mau_quy_tac=CORRECT)
    first = qe.select_quiz_items(mem, ss, review)
    assert first == qe.select_quiz_items(mem, ss, review)
    assert [p.is_review for p in first] == [False, False, True]
    picked = {p.item.code for p in first}
    assert picked & {"q_ss_cung_mau_01", "q_ss_cung_mau_02"}  # có câu Bơ làm đúng được


def test_review_only_revisits_lessons_the_child_has_taught(concepts):
    c1, c2, c3, c4, c5, c6 = concepts.values()

    def review(concept, *taught):
        found = qe.pick_review(concept, list(concepts.values()), {k: m for part in taught for k, m in part.items()})
        return found and found.code

    good = {c.code: memory(c, **{c.kus[0].code: CORRECT}) for c in concepts.values()}
    assert review(c2) is None and review(c1, good[c1.code]) is None
    assert review(c2, good[c3.code]) is None  # học trước bài sau thì bài đó không phải bài ôn
    assert review(c2, good[c1.code]) == c1.code
    assert review(c6, good[c1.code], good[c3.code]) == c3.code  # bài tiên quyết chưa học: lấy bài gần nhất
    assert review(c6, good[c1.code], good[c5.code]) == c5.code
    for status in (UNCLEAR, (WRONG, c1.misconceptions[0].code)):
        assert review(c6, memory(c1, **{c1.kus[0].code: status}), good[c5.code]) == c1.code
    fuzzy = [memory(c, **{c.kus[0].code: UNCLEAR}) for c in (c4, c5)]
    assert review(c6, *fuzzy) == c5.code
    assert review(replace(c6, prerequisite_id=c4.id), *fuzzy) == c4.code


def test_recent_items_are_rotated_out(ss):
    mem = memory(ss, **RULES)
    first = {p.item.id for p in qe.select_quiz_items(mem, ss)}
    second = {p.item.id for p in qe.select_quiz_items(mem, ss, recent_item_ids=first)}
    assert not first & second


def test_no_verification_signal_in_quiz_inputs():
    for fn in (qe.select_quiz_items, qe.pick_review, qe.decide_bo_answer):
        assert not any("signal" in p or "verif" in p for p in inspect.signature(fn).parameters)
