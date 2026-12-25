"""Nội dung báo cáo từ dữ liệu một buổi, không cần DB."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.models import LearningSession, QuizAttempt, User
from app.reporting.reporter import FORBIDDEN_PHRASES, build_report
from app.services.state import Snapshot
from tests.helpers import CORRECT, SID, WRONG, card, ku, mc, memory

SAME_DEN, SAME_NUM, EXAMPLE = "ku_ss_cung_mau_quy_tac", "ku_ss_cung_tu_quy_tac", "ku_ss_vi_du"
BIGGER_DEN = "misc_ss_cung_tu_mau_lon_thi_lon"


def attempt(concept, *wrong, repair="explained", review=False):
    return QuizAttempt(
        is_review=review,
        reason_code="TAUGHT_WRONG",
        repair_status=repair,
        kid_verification_accurate=None,
        memory_snapshot_json={str(ku(concept, k).id): {"status": WRONG, "misconception_id": None} for k in wrong},
    )


def report(concept, mem, *attempts, review=None):
    end = datetime(2026, 12, 22, 12, tzinfo=UTC)
    s = LearningSession(id=SID, started_at=end - timedelta(minutes=7), last_turn_at=end, gate_timeout=False)
    content = build_report(Snapshot(s, User(nickname="Mèo Mun"), concept, review, mem, None, list(attempts)), None, [])
    dump = json.dumps(content, ensure_ascii=False)
    assert not any(phrase in dump for phrase in FORBIDDEN_PHRASES)
    return content


def test_mistake_left_uncorrected_is_named_with_the_rule(ss):
    c = report(ss, memory(ss, **{SAME_NUM: (WRONG, BIGGER_DEN), SAME_DEN: CORRECT}))
    title = ku(ss, SAME_NUM).title
    assert c["mix_ups"] == [
        {"title": title, "heard": mc(ss, BIGGER_DEN).statement, "truth": card(ss, "card_ss_cung_tu").rule_text}
    ]
    assert c["fixed_in_session"] == []
    assert SAME_NUM not in json.dumps(c, ensure_ascii=False)  # `memory` ghi mã phần vào lời bé: câu dạy sai không được trích


def test_mistake_the_child_repaired_is_only_reported_as_repaired(ss):
    c = report(ss, memory(ss, **{SAME_NUM: CORRECT}), attempt(ss, SAME_NUM), attempt(ss, SAME_NUM))
    assert (c["mix_ups"], c["fixed_in_session"]) == ([], [ku(ss, SAME_NUM).title])


@pytest.mark.parametrize("repair", ["explained", "skipped"])
def test_still_wrong_is_never_called_repaired(ss, repair):
    """Tô hình đúng thì vòng sửa khép là `explained` nhưng quy tắc vẫn còn sai trong ký ức."""
    c = report(ss, memory(ss, **{SAME_NUM: (WRONG, BIGGER_DEN)}), attempt(ss, SAME_NUM, repair=repair))
    assert len(c["mix_ups"]) == 1 and c["fixed_in_session"] == []


def test_taught_right_from_the_start_says_nothing_about_mistakes(ss):
    c = report(ss, memory(ss, **{SAME_NUM: CORRECT, SAME_DEN: CORRECT, EXAMPLE: CORRECT}))
    assert (c["mix_ups"], c["fixed_in_session"]) == ([], [])


@pytest.mark.parametrize(
    ("unit", "recorded", "heard"),
    [
        (SAME_NUM, "misc_ss_mau_lon_hon_thi_lon_hon", BIGGER_DEN),  # lời của Bơ → lỗi chung cùng loại
        (EXAMPLE, "misc_ss_ff_vi_du", None),  # phần này không có lỗi chung nào cùng loại
        (EXAMPLE, None, None),
    ],
)
def test_bo_own_words_are_never_attributed_to_the_child(ss, unit, recorded, heard):
    [mix] = report(ss, memory(ss, **{unit: (WRONG, recorded)}))["mix_ups"]
    assert mix["heard"] == (mc(ss, heard).statement if heard else None) and mix["truth"]


def test_mistakes_without_a_known_kind_are_not_guessed(concepts):
    lesson = concepts["quy-dong-mau-so"]
    [mix] = report(lesson, memory(lesson, ku_qd_mau_chung=(WRONG, "misc_qd_ff_mau_be")))["mix_ups"]
    assert mix["heard"] is None


def test_part_without_its_own_card_shows_no_rule(ss):
    lesson = replace(ss, cards=tuple(c for c in ss.cards if c.code != "card_ss_cung_tu"))
    [mix] = report(lesson, memory(ss, **{SAME_NUM: (WRONG, BIGGER_DEN)}))["mix_ups"]
    assert mix["truth"] is None and mix["heard"]


def test_review_question_names_parts_of_its_own_lesson(ss, concepts):
    before = concepts["khai-niem-phan-so"]
    mem = memory(before, ku_ps_tu_mau=CORRECT, ku_ps_bieu_dien=(WRONG, "misc_ps_dem_phan_trang"))
    c = report(ss, mem, attempt(before, "ku_ps_tu_mau", review=True), review=before)
    assert c["fixed_in_session"] == [ku(before, "ku_ps_tu_mau").title]
    assert [m["title"] for m in c["mix_ups"]] == [ku(before, "ku_ps_bieu_dien").title]


def test_same_quote_is_printed_once(ss):
    mem = {
        k: replace(m, evidence_quote="1/3 bé hơn 1/2")
        for k, m in memory(ss, **{SAME_NUM: CORRECT, EXAMPLE: CORRECT}).items()
    }
    assert report(ss, mem)["evidence_notes"] == ["“1/3 bé hơn 1/2”"]


def test_lesson_text_quoted_in_reports_has_no_judging_words(concepts):
    """Báo cáo in nguyên văn các câu này nên chúng cũng qua lint cụm cấm (§11.8.1)."""
    for c in concepts.values():
        said = [k.title for k in c.kus] + [k.parent_prompt or "" for k in c.kus]
        said += [m.statement for m in c.misconceptions] + [k.rule_text for k in c.cards]
        assert [t for t in said if any(p in t.lower() for p in FORBIDDEN_PHRASES)] == []
