"""Trò chuyện với Bơ: quyết định của code (không I/O)."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.config import REPO_ROOT
from app.engine import bo_chat as bc
from app.engine import recall
from app.engine.math_check import extract_claims

LINES = bc.load_lines(Path(REPO_ROOT) / "content" / "chat_lines.yaml")


def note(topic, content, *, level=recall.SURE, days=0, lesson=True, wrong=None, status="verified"):
    ku = uuid4() if lesson else None
    return bc.Note(uuid4(), topic, content, status, level, days, date(2026, 12, 20), ku, wrong)


ADD = note(
    "Cộng hai phân số cùng mẫu số",
    "Hai phân số cùng mẫu số: cộng hai tử số với nhau, giữ nguyên mẫu số",
    level=recall.FORGOTTEN,
    days=9,
    wrong="Hai phân số cùng mẫu số thì cộng luôn mẫu số với mẫu số.",
)
DOLPHIN = note("Cá heo", "Cá heo thở bằng phổi", lesson=False, status="unverified")
WRONG = bc.Standing(ADD.id, ADD.wrong, wrong=True)


def turn(said, standing=None, notes=(ADD, DOLPHIN), **kw):
    behind = next((n for n in notes if standing and n.id == standing.note_id), None)
    return bc.Turn(said, extract_claims(said), notes, standing, behind, LINES, seed=0, **kw)


def verdict(intent, **kw):
    return bc.Verdict(intent=intent, **kw)


def cards(out):
    return [x for x in out.items if isinstance(x, bc.ShowCard)]


def text(out):
    return " ".join(x.text for x in out.items if isinstance(x, bc.Say))


@pytest.mark.parametrize("said", ["Sai rồi!", "bơ nói sai bét", "nham roi bo oi", "không đúng", "Không phải vậy đâu"])
def test_only_saying_wrong_is_bare(said):
    assert bc.is_bare_rejection(said, extract_claims(said))


@pytest.mark.parametrize(
    "said", ["Sai, phải giữ nguyên mẫu số", "sai rồi 1/5 + 2/5 = 3/5 mà", "mẫu số không phải cộng", "ừ đúng"]
)
def test_pointing_out_is_not_bare(said):
    assert not bc.is_bare_rejection(said, extract_claims(said))


def test_bo_holds_until_the_child_points_out_then_gives_up_with_the_card():
    standing = WRONG
    for _ in range(bc.MAX_HOLDS):
        out = bc.decide(turn("Sai rồi!", standing), verdict("reject", points_out=True, reply="Ừ, Bơ sai rồi, xin lỗi nha!"))
        assert out.stance == "giu_y" and not cards(out)
        assert "xin lỗi" not in text(out)  # LLM nhận sai hộ thì bị thay bằng câu soạn sẵn
        standing = out.standing
    out = bc.decide(turn("Sai rồi!", standing), verdict("reject"))
    assert [c.ku_id for c in cards(out)] == [ADD.ku_id] and out.standing is None


def test_bo_may_ask_where_it_is_wrong_in_its_own_words():
    said = "Bơ vẫn nghĩ là cộng cả hai mà. Bơ sai ở chỗ nào, chỉ cho Bơ xem đi!"
    assert text(bc.decide(turn("Sai rồi!", WRONG), verdict("reject", reply=said))) == said
    for conceding in ("Ừ, Bơ sai rồi, bạn nhỏ chỉ cho Bơ nha!", "Vậy hả bạn nhỏ?"):
        assert text(bc.decide(turn("Sai rồi!", WRONG), verdict("reject", reply=conceding))) in LINES["hold_wrong"]


def test_pointing_out_the_mistake_ends_with_the_card():
    out = bc.decide(turn("Sai, phải giữ nguyên mẫu số", WRONG), verdict("reject", points_out=True))
    assert out.stance == "nhan_sai" and cards(out) and out.standing is None and out.reviewed == ADD.id


@pytest.mark.parametrize(
    ("said", "v"),
    [
        ("Đúng rồi Bơ giỏi quá", verdict("agree")),
        ("cá heo thở bằng gì", verdict("ask", note="N2", reply="Cá heo thở bằng phổi!")),
        ("hôm nay trời đẹp ghê", verdict("small_talk", reply="Hihi!")),
        ("hôm nay trời đẹp ghê", None),  # LLM hỏng
        ("con bạch tuộc có ba trái tim", verdict("teach", fact="Bạch tuộc có ba trái tim", topic="Bạch tuộc")),
    ],
)
def test_a_wrong_statement_is_always_closed_by_its_card(said, v):
    out = bc.decide(turn(said, WRONG), v)
    assert cards(out) and cards(out)[0].ku_id == ADD.ku_id
    assert out.standing is None or not out.standing.wrong


def test_running_out_of_turns_still_pays_the_card():
    out = bc.tired(turn("Sai rồi!", WRONG))
    assert cards(out) and out.standing is None
    assert not cards(bc.tired(turn("chào Bơ")))


def test_forgotten_lesson_comes_back_as_the_authored_mix_up():
    out = bc.decide(turn("cộng cùng mẫu thì sao?"), verdict("ask", note="N1", reply="Cộng hai tử số, giữ nguyên mẫu số!"))
    assert out.standing.wrong and "cộng luôn mẫu số" in text(out) and out.reviewed is None


def test_forgotten_chat_note_asks_for_a_reminder():
    old = note("Cá heo", "Cá heo thở bằng phổi", lesson=False, level=recall.FORGOTTEN, days=12)
    out = bc.decide(turn("cá heo thở bằng gì", notes=[old]), verdict("ask", note="N1", reply="Cá heo thở bằng phổi!"))
    assert out.stance == "quen" and "12" in text(out) and "phổi" not in text(out) and out.standing is None


def test_bo_does_not_know_what_nobody_taught():
    out = bc.decide(turn("thủ đô nước Pháp là gì"), verdict("ask", note=None, reply="Là Paris đó bạn nhỏ!"))
    assert out.stance == "chua_biet" and "Paris" not in text(out)


def test_answer_with_knowledge_from_outside_the_note_is_replaced():
    v = verdict("ask", note="N2", reply="Cá heo thở bằng phổi, sống theo đàn, ăn mực và lặn sâu ba trăm mét!")
    said = text(bc.decide(turn("cá heo thở bằng gì"), v))
    assert "phổi" in said and "mực" not in said


def test_wrong_arithmetic_never_enters_memory():
    out = bc.decide(turn("1/2 + 1/3 = 2/5 đó Bơ"), verdict("teach", fact="1/2 + 1/3 = 2/5", topic="Cộng phân số"))
    assert out.fact is None and out.stance == "doi_chieu"


def test_a_sum_is_teaching_even_when_the_model_calls_it_a_rejection():
    wrong = bc.decide(turn("1/2 cộng 1/2 bằng 2/4 nha Bơ"), verdict("reject"))
    assert wrong.stance == "doi_chieu" and wrong.fact is None and text(wrong) in LINES["odd"]
    right = bc.decide(turn("1/2 cộng 1/2 bằng 1 nha Bơ"), verdict("reject"))
    assert right.fact.status == "checked"


def test_right_arithmetic_is_marked_checked():
    out = bc.decide(turn("1/5 + 2/5 = 3/5 đó Bơ", notes=[]), verdict("teach", fact="1/5 + 2/5 = 3/5", topic="Cộng phân số"))
    assert out.fact.status == "checked"


def test_summary_may_not_add_what_the_child_did_not_say():
    v = verdict("teach", fact="Bạch tuộc có 3 trái tim, 9 bộ não và máu màu xanh", topic="Bạch tuộc")
    out = bc.decide(turn("bạch tuộc có 3 trái tim đó Bơ", notes=[]), v)
    assert out.fact.content == "Bạch tuộc có 3 trái tim đó Bơ" and out.fact.status == "unverified"


def test_contradiction_makes_bo_ask_which_one_to_trust():
    for v in (verdict("teach", note="N2", conflicts=True), verdict("reject", note="N2", conflicts=True)):
        out = bc.decide(turn("cá heo thở bằng mang chứ"), v)
        assert out.stance == "giu_y" and out.fact is None and out.standing.note_id == DOLPHIN.id


def test_doubtful_claim_is_not_written_down():
    out = bc.decide(turn("trái đất phẳng như cái đĩa", notes=[]), verdict("teach", doubt=True, fact="Trái đất phẳng"))
    assert out.fact is None and out.stance == "doi_chieu"


def test_child_may_correct_what_a_child_taught():
    standing = bc.Standing(DOLPHIN.id, DOLPHIN.content)
    v = verdict("reject", points_out=True, fact="Cá heo thở bằng phổi qua lỗ trên đầu", topic="Cá heo")
    out = bc.decide(turn("chưa đúng, cá heo thở bằng phổi qua lỗ trên đầu", standing), v)
    assert out.fact.replaces == DOLPHIN.id


def test_lesson_note_is_never_rewritten_by_chat():
    lesson = note("So sánh cùng mẫu", "Cùng mẫu số: tử số lớn hơn thì phân số lớn hơn")
    v = verdict("reject", points_out=True, fact="Tử số bé hơn thì phân số lớn hơn", topic="So sánh")
    out = bc.decide(turn("sai, tử số bé hơn thì phân số lớn hơn", bc.Standing(lesson.id, lesson.content), [lesson]), v)
    assert out.fact is None and cards(out)


def test_reply_with_a_real_name_or_a_personal_question_is_replaced():
    for reply in ("Chào Nguyễn Bảo An, vui quá!", "Nhà bạn nhỏ ở đâu vậy?", "Bơ là chatbot mà."):
        out = bc.decide(turn("chào Bơ", names=["Nguyễn Bảo An"]), verdict("small_talk", reply=reply))
        assert text(out) in LINES["small_talk"]


def test_context_sent_out_has_no_card_answer_or_mix_up():
    ctx = bc.build_context("Mèo Mun", "cộng cùng mẫu thì sao", [ADD], None, False, [])
    sent = ctx.model_dump_json()
    assert ADD.wrong not in sent and str(ADD.id) not in sent and str(ADD.ku_id) not in sent


def test_memory_fades_and_reviews_make_it_last():
    at = datetime(2026, 12, 1, 5, tzinfo=UTC)
    assert recall.days_between(at, at + timedelta(days=3)) == 3
    assert [recall.level(d, 2) for d in (0, 1, 2, 3, 4)] == [recall.SURE] * 2 + [recall.FUZZY] * 2 + [recall.FORGOTTEN]
    assert recall.after_review(0, 2) == 2 and recall.after_review(1, 2) == 4 and recall.after_review(9, 60) == 60
    assert recall.strength(0, 2) == 100 and recall.strength(9, 2) == 0


def test_every_line_category_used_by_code_exists():
    import re

    code = "".join((REPO_ROOT / "api/app" / f).read_text("utf-8") for f in ("engine/bo_chat.py", "services/chat.py"))
    used = set(re.findall(r'\.line\(\s*"(\w+)"', code)) | set(re.findall(r'_settle\(\s*turn,[^"]*"(\w+)", "(\w+)"', code)[0])
    assert used - {"agree", "small_talk", "reject"} <= set(LINES)
    for options in LINES.values():
        for line in options:
            line.format(topic="t", content="c", day="1/1", days=3, wrong="w")
