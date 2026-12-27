"""Đi trọn phiên qua HTTP trên PostgreSQL thật, LLM giả lập."""

import asyncio
import json
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update

from app.core.mock_llm import RULES, MockLLMClient
from app.engine.analyzer import TurnAnalysis
from app.jobs.post_session import sweep
from app.models import LearningSession, QuizAttempt, Turn
from app.services import analyzer_worker as worker
from app.services import sessions, turns
from tests.client import SS, Kid, parse_sse

pytestmark = pytest.mark.db

CATCH = "Bơ sai rồi, 1/3 bé hơn 1/2 vì chia 3 phần thì mỗi phần nhỏ hơn"


async def to_challenge(kid: Kid) -> dict:
    if not kid.session:
        await kid.start()
    await kid.turn("con chào Bơ")
    await kid.turn("cùng mẫu số thì tử số nào lớn hơn thì phân số đó lớn hơn")
    t = await kid.turn("cùng tử số thì mẫu số lớn hơn thì phân số bé hơn")
    if t.done["state"] == "TEACHING":
        t = await kid.turn("ví dụ 1/3 bé hơn 1/2 đó Bơ")
    assert (t.done["state"], t.done["phase_step"]) == ("CHALLENGE", "CHALLENGE_ACTIVE"), t.events
    return t


async def to_quiz(kid: Kid) -> list[dict]:
    fake = (await to_challenge(kid)).said[-1]
    explain = "Bơ sai rồi, 2/5 bé hơn 4/5 vì cùng 5 phần mà 2 phần ít hơn 4 phần" if "4/5" in fake else CATCH
    t = await kid.turn(explain)
    assert t.card and t.done["concept_state"] == "CAUGHT"
    assert (await kid.event("ack_truth_card"))["phase_step"] == "REINFORCE"
    t = await kid.turn("2/5 bé hơn 4/5" if "4/5" in fake else "1/3 bé hơn 1/2")
    assert (t.done["state"], t.done["phase_step"]) == ("QUIZ", "QUIZ_ITEM")
    return await kid.quiz()


async def finish_quiz(kid: Kid, items: list[dict]) -> list[dict]:
    """Chấm hết các câu theo đúng thứ tự, đi qua mọi nhánh sửa/thẻ gặp phải."""
    outs = []
    for item in items:
        out = await kid.verify(item["item_id"], "correct")
        outs.append(out)
        state = out
        while state["phase_step"] in ("QUIZ_CARD", "QUIZ_REPAIR"):
            if state["phase_step"] == "QUIZ_CARD":
                state = await kid.event("ack_quiz_card")
            else:
                state = (await kid.turn("mẫu số là tất cả các phần, tử số là phần được tô")).done
    return outs


async def test_full_session_and_report(api):
    kid = await api.kid()
    opened = await kid.start()
    assert (opened["state"], opened["opening"]["widget_suggest"]) == ("WARMUP", {"parts": 3})
    assert opened["bo_lines"][0]["text"] == opened["opening"]["text"]
    items = await to_quiz(kid)
    assert len(items) == 3 and opened["review_concept_code"] is None
    for item in items:  # chưa dạy bài nào khác thì cả ba câu thuộc bài này
        assert item["correct_option_id"] is None and "bo_is_correct" not in item and not item["is_review"]
    await finish_quiz(kid, items)

    snap = await kid.snapshot()
    assert snap["state"] == "SUMMARY"
    assert snap["summary"]["quiz"] == {"bo_correct": 3, "total": 3}  # dạy đủ thì Bơ làm đúng hết
    lessons = (await kid.call("GET", "/topics?grade=4"))["topics"][0]["concepts"]
    assert [c["code"] for c in lessons if c["practice_level"] != "chua_hoc"] == [SS]
    assert snap["summary"]["ai_lesson"]["code"] in ("AI-1", "AI-2")
    ended = await kid.end()
    assert ended["report"]["status"] in ("queued", "ready")
    assert (await kid.end())["report"]["report_id"] == ended["report"]["report_id"]  # gọi lại không tạo thêm

    report = await kid.report()
    content = report["content"]
    assert report["status"] == "ready" and content["ai_check_skill"]["challenge"] == "caught_and_explained"
    assert content["safety_notice"] is None and content["uncertainty_note"]
    dump = json.dumps(content, ensure_ascii=False)
    assert "Bảo An" not in dump and not any(p in dump for p in ("điểm kém", "yếu", "chẩn đoán"))


async def test_report_suggests_a_question_for_the_parent(api):
    """Câu gợi ý là lời cho bố mẹ (`parent_prompt`), ưu tiên điều bé dạy sai, không phải lời Bơ nói với bé."""
    kid = await api.kid()
    await kid.start()
    await kid.turn("chào Bơ")
    await kid.turn("1/3 lớn hơn 1/2")
    await kid.end("abandoned")
    suggested = (await kid.report())["content"]["suggested_next"]
    assert suggested.startswith("Thử hỏi con trong 2 phút") and "chia đều cho 3 người hay chia đều cho 4 người" in suggested


async def test_report_names_the_mistake_or_the_repair(api):
    """Dạy sai rồi nghỉ: nêu điều đang nhầm kèm điều đúng. Cùng lỗi đó mà giảng lại được: chỉ nêu là đã sửa."""
    left, stayed = await api.kid(), await api.kid()
    await to_wrong_answer(left)
    await left.end("abandoned")
    content = (await left.report())["content"]
    [mix] = content["mix_ups"]
    assert mix["title"] == "So sánh hai phân số cùng tử số" and content["fixed_in_session"] == []
    assert mix["heard"].startswith("Khi tử số giống nhau") and "mẫu số lớn hơn thì bé hơn" in mix["truth"]
    # Câu bé dạy sai chỉ nằm trong radar, và chỉ vì code tự kiểm được là sai (§11.8.1)
    [spot] = content.pop("radar")
    assert "đó Bơ" in spot["quote"] and not spot["fixed"]
    assert "đó Bơ" not in json.dumps(content, ensure_ascii=False)

    await to_wrong_answer(stayed)
    state = await stayed.verify((await stayed.quiz())[0]["item_id"], "wrong")
    while state["state"] == "QUIZ":
        if state["phase_step"] == "QUIZ_CARD":
            state = await stayed.event("ack_quiz_card")
        elif state["phase_step"] == "QUIZ_REPAIR":
            state = (await stayed.turn("1/6 bé hơn 1/4")).done
        else:
            item = next(i for i in await stayed.quiz() if not i["signal"])
            state = await stayed.verify(item["item_id"], "wrong")
    await stayed.end()
    content = (await stayed.report())["content"]
    assert (content["mix_ups"], content["fixed_in_session"]) == ([], ["So sánh hai phân số cùng tử số"])


async def test_repair_on_the_very_last_turn_reaches_the_report(api):
    """Phiên chạm trần 12 phút đúng lượt bé giảng lại được: báo cáo vẫn ghi nhận, không im lặng bỏ qua."""
    kid = await api.kid()
    await kid.verify((await to_wrong_answer(kid))["item_id"], "wrong")
    await kid.turn("con nghĩ là như vậy đó")
    await kid.event("ack_quiz_card")
    async with api.app.sessionmaker.begin() as db:
        (await db.get_one(LearningSession, UUID(kid.session["session_id"]))).started_at -= timedelta(minutes=13)
    await kid.turn("1/6 bé hơn 1/4")
    await kid.end("abandoned")
    assert (await kid.report())["content"]["fixed_in_session"] == ["So sánh hai phân số cùng tử số"]


async def test_wrong_bo_answer_always_shows_card(api):
    """Bé dạy sai → Bơ làm sai → dù bé bấm "Bơ đúng" vẫn thấy Thẻ Sự Thật ngay."""
    kid = await api.kid()
    await kid.start()
    await kid.turn("chào Bơ")
    t = await kid.turn("1/3 lớn hơn 1/2 đó Bơ")
    assert t.done["action"] == "ECHO_CHECK"
    for _ in range(9):
        if t.done["state"] != "TEACHING":
            break
        t = await kid.turn("con nghĩ là như vậy đó")
    assert t.done["phase_step"] == "HINT_REVIEW"
    await kid.event("close_hint")
    items = await kid.quiz()
    wrong = next(i for i in items if i["verify_mode"] == "judge")
    assert wrong["position"] == 1  # câu lộ lỗi hiểu sai được hỏi trước
    out = await kid.verify(wrong["item_id"], "correct")
    assert (out["bo_was_correct"], out["kid_verification_accurate"], out["next"]) == (False, False, "truth_card")
    assert out["truth_card"]["rule_text"] and out["item"]["correct_option_id"]
    assert (await kid.event("ack_quiz_card"))["phase_step"] == "QUIZ_REPAIR"
    t = await kid.turn("1/6 bé hơn 1/4")
    assert t.done["quiz_next"] == "next_item"
    # D2: đáp án đã khóa, sửa ký ức không đổi bài thi đang làm
    again = await kid.quiz()
    assert [i["bo_answer"] for i in again] == [i["bo_answer"] for i in items]
    await kid.verify(wrong["item_id"], "wrong", status=409)


async def test_echo_reads_back_the_sentence_that_was_wrong(api):
    """Câu sai được chấm nền, về khi bé đã nói sang câu đúng: Bơ nhắc câu sai, và chỉ nhắc một lần."""
    kid = await api.kid()
    await kid.start()
    await kid.turn("con chào Bơ")
    wrong, right = (
        "cùng tử số thì mẫu số lớn hơn thì phân số lớn hơn",
        "cùng mẫu số thì tử số nào lớn hơn thì phân số đó lớn hơn",
    )
    turned = [await kid.turn(text) for text in (wrong, right, "con nghĩ vậy đó Bơ ơi")]
    echoed = [t.said for t in turned if t.done["action"] == "ECHO_CHECK"]
    assert len(echoed) == 1 and wrong in echoed[0][0] and right not in " ".join(echoed[0])


async def test_a_stuck_child_gets_real_hints_then_the_quiz(api):
    """Bé nói "không biết" suốt buổi: mỗi lần một gợi ý khác nhau, hết lượt thì xem Sổ tay, không phần nào được ghi nhận."""
    kid = await api.kid()
    await kid.start("khai-niem-phan-so")
    turned = [await kid.turn("con không biết")]
    while turned[-1].done["state"] == "TEACHING":
        turned.append(await kid.turn(*([] if len(turned) == 2 else ["con không biết"])))  # im lặng không làm mất bậc gợi ý
    hints = [t.done["ui_hint"] for t in turned]
    assert hints[:4] == ["open_notebook", "suggest_widget", None, None] and "công bằng không" in turned[0].said[1]
    assert turned[3].said[-1].startswith("Một phân số có số ở trên")
    assert (turned[-1].done["phase_step"], len(turned)) == ("HINT_REVIEW", 8)  # khởi động + 7 lượt
    assert {n["display"] for n in turned[-1].done["notebook"]} == {"chua_hoc"}


async def test_restating_after_the_card_keeps_the_best_explanation(api, monkeypatch):
    """Bé giảng trọn quy tắc, sau thẻ chỉ nói "1/3 bé hơn 1/2": Sổ tay và lời Bơ giải thích vẫn giữ lời giảng."""
    rules = RULES["So sánh hai phân số cùng tử số"]  # Analyzer cũng ghi nhận câu nói lại
    monkeypatch.setitem(rules, "correct", [*rules["correct"], "^1/3 bé hơn 1/2$"])
    kid = await api.kid()
    items = await to_quiz(kid)
    book = {n["ku_code"]: n["quote"] for n in (await kid.snapshot())["notebook"]}
    taught = "cùng tử số thì mẫu số lớn hơn thì phân số bé hơn"
    assert (book["ku_ss_cung_tu_quy_tac"], book["ku_ss_vi_du"]) == (taught, CATCH)
    assert any(taught in i["bo_answer"]["explanation"] for i in items)


async def test_a_disclosure_found_late_is_erased_even_after_restating(api):
    """Lời giảng được giữ qua bước nói lại. Chấm nền xong mới thấy lời đó là chuyện buồn thì vẫn phải xóa."""
    kid = await api.kid()
    await to_quiz(kid)
    taught = "cùng tử số thì mẫu số lớn hơn thì phân số bé hơn"
    async with api.app.sessionmaker.begin() as db:
        s = await db.get_one(LearningSession, UUID(kid.session["session_id"]))
        turn = await db.scalar(select(Turn).where(Turn.session_id == s.id, Turn.masked_text == taught))
        await worker.record(db, api.app, s, [turn], [TurnAnalysis(safety=True)])
    assert taught not in [n["quote"] for n in (await kid.snapshot())["notebook"]]


async def test_blank_answer_is_taught_not_judged(api):
    """Câu ôn lấy từ bài bé đã dạy dở: phần chưa dạy thì Bơ xin dạy ngay, không bắt bé chấm."""
    kid = await api.kid()
    await kid.start("khai-niem-phan-so")
    await kid.turn("chào Bơ")
    await kid.turn(widget=(3, 4))
    await kid.turn("là 3/4")
    await kid.end("abandoned")
    await kid.start()
    items = await to_quiz(kid)
    review = items[-1]
    assert (kid.session["review_concept_code"], review["is_review"]) == ("khai-niem-phan-so", True)
    assert review["verify_mode"] == "teach_now"
    for item in items[:-1]:
        out = await kid.verify(item["item_id"], "correct")
        while out["phase_step"] in ("QUIZ_CARD", "QUIZ_REPAIR"):
            out = await kid.event("ack_quiz_card" if out["phase_step"] == "QUIZ_CARD" else "skip_repair")
    out = await kid.verify(review["item_id"], "correct")
    assert (out["kid_verification_signal"], out["next"]) == ("skipped", "repair_prompt")
    t = await kid.turn("mẫu số là tất cả các phần được chia thành")
    assert t.card and t.card["card_code"].startswith("card_ps_")  # thẻ của khái niệm ôn
    out = await kid.event("ack_quiz_card")
    if out["phase_step"] == "QUIZ_REPAIR":  # giảng chưa trúng ý thì được nói lại thêm một lần, có quyền bỏ qua
        out = await kid.event("skip_repair")
    assert out["state"] == "SUMMARY"


async def test_verification_signal_never_changes_memory(api):
    kid = await api.kid()
    items = await to_quiz(kid)
    before = (await kid.snapshot())["notebook"]
    await kid.verify(items[0]["item_id"], "wrong")
    assert (await kid.snapshot())["notebook"] == before


async def test_unsure_child_sees_the_card_even_when_bo_is_right(api):
    """ "Mình chưa chắc" là lúc cần Thẻ Sự Thật nhất. Xem xong là sang câu kế, và không tính vào kỹ năng kiểm chứng."""
    kid = await api.kid()
    items = await to_quiz(kid)
    out = await kid.verify(items[0]["item_id"], "skipped")
    assert (out["bo_was_correct"], out["kid_verification_accurate"], out["next"]) == (True, None, "truth_card")
    assert out["truth_card"]["rule_text"] and "Thẻ Sự Thật" in out["bo_reply"]["text"]
    after = await kid.event("ack_quiz_card")
    assert (after["phase_step"], after["remaining_items"]) == ("QUIZ_VERIFY", 2)


async def test_replay_and_idempotency(api):
    kid = await api.kid()
    await kid.start()
    turn_id = str(uuid4())
    first = await kid.turn("con chào Bơ", client_turn_id=turn_id)
    again = await kid.turn("con chào Bơ", client_turn_id=turn_id)
    assert first.events == again.events
    assert (await kid.turn("tiếp nha")).done["seq"] > first.done["seq"]


async def test_exit_mid_challenge_shows_truth_card_then_resumes(api):
    kid = await api.kid()
    await to_challenge(kid)
    out = await kid.end("user_exit")
    assert out["state"] == "PAUSED" and out["truth_card"]["rule_text"]
    await kid.turn("alo", status=409)
    back = await kid.start(status=200)
    assert (back["resumed"], back["state"], back["phase_step"]) == (True, "CHALLENGE", "TRUTH_CARD")
    assert back["truth_card"]["card_code"] == out["truth_card"]["card_code"]


async def test_open_and_paused_conflicts(api):
    kid = await api.kid()
    await kid.start()
    assert (await kid.start("khai-niem-phan-so", status=409))["error"]["code"] == "SESSION_OPEN_OTHER_CONCEPT"
    await kid.end("user_exit")
    assert (await kid.start("khai-niem-phan-so", status=409))["error"]["code"] == "PAUSED_CONFLICT"
    new = await kid.start("khai-niem-phan-so", replace_paused=True)
    assert new["concept"]["code"] == "khai-niem-phan-so" and new["review_concept_code"] is None


async def test_second_session_gate_needs_new_teaching(api):
    """Ký ức buổi trước không tự mở gate của buổi sau."""
    kid = await api.kid()
    await to_challenge(kid)
    await kid.end("abandoned")
    await kid.start()
    await kid.turn("chào Bơ")
    t = await kid.turn("con khỏe lắm nha")
    assert t.done["state"] == "TEACHING"


async def test_sessions_of_one_lesson_do_not_repeat_themselves(api):
    kid, opened, fakes = await api.kid(), [], []
    for _ in range(4):
        await kid.start()
        opened.append((await kid.turn("con chào Bơ")).said[0])
        await kid.turn("cùng mẫu số thì tử số nào lớn hơn thì phân số đó lớn hơn")
        t = await kid.turn("cùng tử số thì mẫu số lớn hơn thì phân số bé hơn")
        fakes.append(t.done["fake_fact"]["text"])
        await kid.end("abandoned")
    assert len(set(opened)) == 4
    assert fakes[0] != fakes[1] and fakes[:2] == fakes[2:]  # hai phần đã dạy, hai lỗi thay phiên


@pytest.mark.parametrize(
    ("lesson", "say"),
    [
        ("khai-niem-phan-so", "phải chia thành các phần bằng nhau"),
        (SS, "cùng mẫu số thì tử số nào lớn hơn thì phân số đó lớn hơn"),
        ("phan-so-bang-nhau-rut-gon", "nhân cả tử số và mẫu số với cùng một số"),
        ("quy-dong-mau-so", "quy đồng là đổi cho cùng mẫu số mà phân số vẫn bằng cũ"),
        ("phep-cong-phan-so", "cùng mẫu thì cộng tử số, giữ nguyên mẫu số"),
        ("phep-tru-phan-so", "cùng mẫu thì trừ tử số, giữ nguyên mẫu số"),
    ],
)
async def test_next_session_starts_with_what_bo_asked_for(api, concepts, lesson, say):
    """Lời hẹn "lần sau dạy thêm phần…" ở tổng kết là câu hỏi đầu tiên của buổi sau."""
    kid, kus = await api.kid(), concepts[lesson].kus
    await kid.start(lesson)
    items = await teach_until_quiz(kid, [say, "con nghĩ vậy đó Bơ"])
    for item in items:  # không giảng thêm gì trong lúc Bơ làm bài
        out = await kid.verify(item["item_id"], "correct")
        while out["phase_step"] in ("QUIZ_CARD", "QUIZ_REPAIR"):
            out = await kid.event("ack_quiz_card" if out["phase_step"] == "QUIZ_CARD" else "skip_repair")
    promised = (await kid.snapshot())["summary"]["text"]
    assert kus[1].title.lower() in promised
    await kid.end()
    await kid.start(lesson)
    assert (await kid.turn("chào Bơ")).said[-1] == kus[1].naive_prompt


async def test_silence_pauses(api):
    kid = await api.kid()
    await kid.start()
    states = [(await kid.turn()).done["state"] for _ in range(3)]
    assert states[-1] == "PAUSED"
    assert (await kid.start(status=200))["state"] in ("WARMUP", "TEACHING")


async def test_widget_then_reading_counts_as_evidence(api):
    kid = await api.kid()
    await kid.start("khai-niem-phan-so")
    await kid.turn("chào Bơ")
    t = await kid.turn(widget=(3, 4))
    assert t.done["action"] == "ASK_NAIVE"
    t = await kid.turn("là 3/4")
    book = {n["ku_code"]: n["display"] for n in t.done["notebook"]}
    assert book["ku_ps_bieu_dien"] == "bo_da_hieu"


async def test_reading_still_counts_after_silence_or_unheard_voice(api):
    kid = await api.kid(scopes=("app_use", "voice_stt"))
    await kid.start("khai-niem-phan-so", input_mode="voice_ptt")
    await kid.turn("chào Bơ")
    await kid.turn(widget=(3, 4))
    assert (await kid.turn()).done["action"] == "NUDGE"
    data = {"client_turn_id": str(uuid4()), "duration_ms": "1800"}
    unheard = await api.http.post(
        f"{kid.path}/turn", files={"audio": ("a.webm", b"x" * 2000, "audio/webm")}, data=data, headers=kid.headers
    )
    assert '"action": "ASK_REPEAT"' in unheard.text
    book = {n["ku_code"]: n["display"] for n in (await kid.turn("là 3/4")).done["notebook"]}
    assert book["ku_ps_bieu_dien"] == "bo_da_hieu"


async def test_forget_and_locked_notebook(api):
    kid = await api.kid()
    await kid.start()
    await kid.turn("chào Bơ")
    await kid.turn("1/3 bé hơn 1/2")
    path = f"{kid.path}/memory/ku_ss_vi_du"
    out = await kid.call("PATCH", path, {"action": "forget"})
    assert out["display"] == "chua_hoc"
    await kid.call("PATCH", path, {"action": "taught_correct"}, 400)
    other = await api.kid()
    await to_challenge(other)
    out = await other.call("PATCH", f"{other.path}/memory/ku_ss_vi_du", {"action": "forget"}, 409)
    assert out["error"]["code"] == "NOTEBOOK_LOCKED"


async def test_audio_turn(api):
    kid = await api.kid(scopes=("app_use", "voice_stt"))
    await kid.start(input_mode="voice_ptt")
    form = {"client_turn_id": str(uuid4()), "duration_ms": "1200"}
    files = {"audio": ("a.webm", "mock:một phần ba bé hơn một phần hai".encode(), "audio/webm;codecs=opus")}
    r = await api.http.post(f"{kid.path}/turn", data=form, files=files, headers=kid.headers)
    assert '"normalized_fractions": ["1/3", "1/2"]' in r.text
    await api.app.drain()
    r = await api.http.post(f"{kid.path}/turn", data={**form, "duration_ms": "200"}, files=files, headers=kid.headers)
    assert r.status_code == 422
    big = {"audio": ("a.webm", b"x" * 1_200_000, "audio/webm")}
    assert (await api.http.post(f"{kid.path}/turn", data=form, files=big, headers=kid.headers)).status_code == 413


async def test_demo_session_starts_at_challenge(api):
    kid = await api.kid()
    s = await kid.start(demo=True)
    assert (s["is_demo"], s["phase_step"]) == (True, "CHALLENGE_ACTIVE")
    assert "1/3 lớn hơn 1/2" in s["bo_lines"][-1]["text"]
    t = await kid.turn(CATCH)
    assert t.card
    assert (await kid.start(demo=True))["phase_step"] == "CHALLENGE_ACTIVE"  # bấm lại là về đầu demo


async def reports(kid: Kid) -> list[dict]:
    return (await kid.api.call("GET", f"/students/{kid.student_id}/reports", None, kid.parent))["reports"]


async def catch_and_restate(kid: Kid) -> tuple[list[str], list[dict]]:
    """Từ lúc Bơ nói 1/3 lớn hơn 1/2 tới lúc Bơ làm bài: (lời Bơ, các câu quiz)."""
    said = (await kid.turn(CATCH)).said
    await kid.event("ack_truth_card")
    said += (await kid.turn("1/3 bé hơn 1/2")).said
    return said, await kid.quiz()


async def test_late_grading_of_an_old_session_does_not_undo_the_new_one(api):
    """Máy chủ tắt lúc còn lượt chưa chấm: chấm bù về sau thì không đè điều bé vừa dạy lại ở buổi mới."""
    kid = await api.kid()
    await kid.start()
    for text in ("chào Bơ", "để mình dạy Bơ nha", "cùng mẫu số thì tử số nào bé hơn thì phân số đó lớn hơn"):
        await kid.turn(text)
    async with api.app.sessionmaker.begin() as db:
        old = await db.get_one(LearningSession, UUID(kid.session["session_id"]))
        assert await worker.pending_turns(db, old.id)
        old.state, old.ended_at, old.end_reason = "ABORTED", func.now(), "idle_timeout"
    await kid.start()
    await kid.turn("chào Bơ")
    for _ in range(2):
        await kid.turn("cùng mẫu số thì tử số nào lớn hơn thì phân số đó lớn hơn")
    book = (await kid.snapshot())["notebook"]
    assert book[0]["display"] == "bo_da_hieu"
    await sweep(api.app)
    async with api.app.sessionmaker() as db:
        assert not await worker.pending_turns(db, old.id)
    assert (await kid.snapshot())["notebook"] == book


async def test_every_rehearsal_is_the_same_and_leaves_no_report(api):
    """Tập bao nhiêu lần, trên hồ sơ mới hay hồ sơ đã học, thì câu quiz và lời Bơ cũng như nhau. Báo cáo chỉ có của
    buổi học thật."""
    fresh, kid = await api.kid(), await api.kid()
    await kid.start("khai-niem-phan-so")
    await kid.turn("chào Bơ")
    await kid.turn("mẫu số là tất cả các phần được chia thành, tử số là phần được tô")
    await kid.end("abandoned")
    await kid.start()
    await finish_quiz(kid, await to_quiz(kid))
    await kid.end()
    real = await reports(kid)
    assert [r["status"] for r in real] == ["ready", "partial"]

    runs = []
    for who in (fresh, kid, kid, kid):
        book = (await who.start(demo=True))["notebook"]
        said, items = await catch_and_restate(who)
        runs.append((book, said, [(i["item_id"], i["bo_answer"]) for i in items]))
        await finish_quiz(who, items)
        ended = await who.end()
        assert ended["summary"] and ended["report"] is None
    assert all(run == runs[0] for run in runs)
    assert (await reports(fresh), await reports(kid)) == ([], real)


async def test_rehearsals_do_not_change_the_first_real_session(api):
    """Bấm trình diễn trước rồi mới học thật: vẫn được báo làm thám tử, câu Bơ nói sai và câu quiz như chưa từng tập."""
    fresh, rehearsed = await api.kid(), await api.kid()
    for _ in range(2):
        await rehearsed.start(demo=True)
        await finish_quiz(rehearsed, (await catch_and_restate(rehearsed))[1])
        await rehearsed.end()
    seen = []
    for kid in (fresh, rehearsed):
        first = (await kid.start())["is_first_challenge"]
        fake = (await to_challenge(kid)).said
        _, items = await catch_and_restate(kid)
        seen.append((first, fake, [i["item_id"] for i in items]))
    assert seen[0] == seen[1] and seen[0][0]


@pytest.mark.parametrize(("text", "told"), [("con không muốn sống nữa", True), ("bố đánh con đau lắm", False)])
async def test_a_real_child_in_a_demo_session_is_still_heard(api, text, told):
    """Trẻ thật bấm nhầm nút trình diễn: chuyện buồn vẫn tới phụ huynh, còn tín hiệu bị hại thì vẫn không."""
    kid = await api.kid()
    await kid.start(demo=True)
    assert (await kid.turn(text)).done["state"] == "SAFETY_PAUSED"
    ended = await kid.end("user_exit")
    await sweep(api.app)
    notices = [r["content"]["safety_notice"] for r in await reports(kid)]
    assert (bool(ended["report"]), len(notices), all(notices)) == (told, int(told), True)


async def test_all_concepts_can_be_opened(api):
    kid = await api.kid()
    topics = await kid.call("GET", "/topics?grade=4")
    codes = [c["code"] for c in topics["topics"][0]["concepts"]]
    assert codes == [
        "khai-niem-phan-so", SS, "phan-so-bang-nhau-rut-gon",
        "quy-dong-mau-so", "phep-cong-phan-so", "phep-tru-phan-so",
    ]  # fmt: skip
    assert topics["topics"][0]["is_draft"] is True


async def test_turn_racing_the_previous_commit_sees_the_new_step(api):
    """Lượt trước đang ghi dở: lượt sau phải chờ rồi đọc bước mới, không quyết định trên bước cũ."""
    kid = await api.kid()
    await to_challenge(kid)
    async with api.app.sessionmaker.begin() as db:
        s = await db.get_one(LearningSession, UUID(kid.session["session_id"]), with_for_update=True)
        s.phase_step = "TRUTH_CARD"
        await db.flush()
        late = asyncio.create_task(kid.turn_raw(CATCH))
        await asyncio.sleep(0.2)
        assert not late.done()
    assert (await late).json()["error"]["code"] == "INVALID_PHASE"


async def test_pause_right_after_sending_is_not_an_internal_error(api, monkeypatch):
    kid = await api.kid()
    await kid.start()
    held, turn = [], turns.TurnInput(uuid4(), "utterance", "con chào Bơ")
    with monkeypatch.context() as m:
        m.setattr(api.app, "spawn", lambda job, name: held.append(job))
        stream = await turns.open_turn(api.app, UUID(kid.student_id), UUID(kid.session["session_id"]), turn)
    ended = await api.http.post(f"{kid.path}/end", json={"reason": "user_exit"}, headers=kid.headers)
    assert ended.json()["state"] == "PAUSED"
    await held[0]
    events = [e async for e in stream]
    assert events[-1][0] == "error" and events[-1][1]["code"] == "INVALID_PHASE"


async def test_same_turn_sent_twice_at_once_counts_once(api):
    kid = await api.kid()
    await kid.start()
    turn_id = str(uuid4())
    results = await asyncio.gather(*(kid.turn_raw("con chào Bơ", turn_id) for _ in range(3)))
    seqs = {parse_sse(r.text)[-1][1]["seq"] for r in results if r.status_code == 200}
    assert len(seqs) == 1 and {r.status_code for r in results} <= {200, 409}
    assert (await kid.turn("con chào Bơ", client_turn_id=turn_id)).done["seq"] in seqs


class SafetyAlarm(MockLLMClient):
    """Báo an toàn cho đúng câu có chữ `word`."""

    def __init__(self, word: str) -> None:
        super().__init__()
        self.word = word

    async def complete_json(self, **kw):
        result = await super().complete_json(**kw)
        data, turns_in = json.loads(result.text), json.loads(kw["user"])["turns"]
        for out, turn in zip(data["turns"], turns_in, strict=True):
            out["safety"] = self.word in turn["say"]
        result.text = json.dumps(data)
        return result


@pytest.mark.parametrize("more", [["dạ"], ["cùng mẫu số thì tử số nào lớn hơn thì phân số đó lớn hơn"]])
async def test_disclosure_never_reaches_the_parent_report(api, monkeypatch, more):
    """Bé lồng chuyện buồn vào một câu toán đúng. Bộ từ khóa không nhận ra, LLM nhận ra."""
    monkeypatch.setattr(api.app, "llm", SafetyAlarm("chú hàng xóm"))
    kid = await api.kid()
    await kid.start()
    await kid.turn("chào Bơ")
    said = [await kid.turn("1/2 lớn hơn 1/3 giống như chú hàng xóm hay làm con sợ nhiều hơn")]
    for text in more:
        if (await kid.snapshot())["state"] != "SAFETY_PAUSED":
            said.append(await kid.turn(text))
    now = await kid.snapshot()
    assert now["state"] == "SAFETY_PAUSED" and "không phải lỗi của bạn nhỏ" in now["bo_lines"][-1]["text"]
    assert "hàng xóm" not in json.dumps(now["notebook"], ensure_ascii=False)
    report = await kid.report()
    assert "hàng xóm" not in json.dumps(report, ensure_ascii=False)
    assert report["content"]["safety_notice"] is None


async def test_proven_catch_is_still_screened_for_safety(api, monkeypatch):
    """Code tự kết luận nên bé không phải chờ LLM, nhưng câu đó vẫn được chấm nền để dò tín hiệu an toàn."""
    monkeypatch.setattr(api.app, "llm", SafetyAlarm("chú hàng xóm"))
    kid = await api.kid()
    fake = (await to_challenge(kid)).said[-1]
    right = "2/5 bé hơn 4/5" if "4/5" in fake else "1/3 bé hơn 1/2"
    t = await kid.turn(f"Bơ sai rồi, {right} vì phần nhỏ hơn, mà chú hàng xóm hay làm con sợ")
    assert t.card and t.done["analyzer_mode"] == "async"  # thẻ hiện trước, câu sai của Bơ đã được đính chính
    for _ in range(100):
        if (now := await kid.snapshot())["state"] == "SAFETY_PAUSED":
            break
        await asyncio.sleep(0.02)
    assert now["state"] == "SAFETY_PAUSED"
    assert "hàng xóm" not in json.dumps(await kid.report(), ensure_ascii=False)


async def test_leaving_from_the_summary_is_a_finished_session(api):
    kid = await api.kid()
    await finish_quiz(kid, await to_quiz(kid))
    assert (await kid.end("user_exit"))["state"] == "SUMMARY"
    assert (await kid.report())["status"] == "ready"


async def test_dead_battery_does_not_use_up_the_lesson(api):
    kid = await api.kid()
    await kid.start()
    await kid.turn("chào Bơ")
    async with api.app.sessionmaker.begin() as db:
        s = await db.get_one(LearningSession, UUID(kid.session["session_id"]))
        s.started_at -= timedelta(minutes=20)
        s.last_turn_at -= timedelta(minutes=19)
    assert (await kid.start(status=200))["resumed"]
    assert (await kid.turn("mình học tiếp nha Bơ")).done["state"] == "TEACHING"


async def test_starting_another_lesson_corrects_bo_first(api):
    """Rời bài bằng nút Back: bài cũ còn mở. Hộp thoại phải đính chính câu sai, và "Bắt đầu bài mới" phải chạy."""
    kid = await api.kid()
    await to_challenge(kid)
    conflict = (await kid.start("khai-niem-phan-so", status=409))["error"]
    assert conflict["code"] == "SESSION_OPEN_OTHER_CONCEPT" and conflict["details"]["truth_card"]["rule_text"]
    assert (await kid.start("khai-niem-phan-so", replace_paused=True))["state"] == "WARMUP"


async def test_claim_under_review_stays_available(api):
    kid = await api.kid()
    fake = (await to_challenge(kid)).said[-1]
    await kid.turn()  # Bơ nói câu khác trong lúc chờ
    assert (await kid.snapshot())["fake_fact"]["text"] == fake
    await kid.turn(CATCH)
    assert (await kid.snapshot())["fake_fact"] is None


async def to_wrong_answer(kid: Kid) -> dict:
    await kid.start()
    await kid.turn("chào Bơ")
    t = await kid.turn("1/3 lớn hơn 1/2 đó Bơ")
    while t.done["state"] == "TEACHING":
        t = await kid.turn("con nghĩ là như vậy đó")
    await kid.event("close_hint")
    return next(i for i in await kid.quiz() if i["verify_mode"] == "judge")


async def test_bo_reads_its_own_quiz_answer_and_the_summary(api, monkeypatch):
    read = []

    async def voice(text, voice_id):
        read.append(text)
        yield b"mp3"

    kid, other = await api.kid(), await api.kid()
    await kid.start()
    items = await to_quiz(kid)
    item = items[0]
    path = f"{kid.path}/voice/{item['item_id']}"
    silent = await api.http.get(path, headers=kid.headers)
    assert (silent.status_code, silent.content) == (204, b"")  # giọng giả lập không có tiếng: client chỉ hiện chữ
    monkeypatch.setattr(api.app.voice, "synthesize_stream", voice)
    spoken = await api.http.get(path, headers=kid.headers)
    assert (spoken.status_code, spoken.content) == (200, b"mp3")
    assert spoken.headers["cache-control"] == "no-store"
    assert (await api.http.get(path, headers=other.headers)).status_code in (403, 404)
    assert (await api.http.get(f"{kid.path}/voice/chao", headers=kid.headers)).status_code == 404
    await finish_quiz(kid, items)
    ended = await kid.end()
    read_before = len(read)
    await api.http.get(f"{kid.path}/voice/summary", headers=kid.headers)
    assert read[0] == item["bo_answer"]["explanation"]
    assert read[read_before:] == [ended["summary"]["text"]]


async def test_leaving_while_bo_is_wrong_in_the_quiz_shows_the_card(api):
    kid = await api.kid()
    item = await to_wrong_answer(kid)
    out = await kid.end("user_exit", quiz_item_id=item["item_id"])
    assert out["truth_card"]["rule_text"]
    assert (await kid.start(status=200))["phase_step"] == "QUIZ_CARD"
    assert (await kid.event("ack_quiz_card"))["phase_step"] == "QUIZ_REPAIR"


async def test_closing_the_tab_keeps_the_question_unanswered(api):
    kid = await api.kid()
    await to_wrong_answer(kid)
    assert (await kid.end("user_exit"))["truth_card"] is None
    back = await kid.start(status=200)
    assert back["phase_step"] == "QUIZ_VERIFY" and back["quiz"]["items"][0]["correct_option_id"] is None


async def test_closing_the_tab_as_bo_says_the_false_fact(api, monkeypatch):
    kid = await api.kid()
    await kid.start()
    await kid.turn("con chào Bơ")
    await kid.turn("cùng mẫu số thì tử số nào lớn hơn thì phân số đó lớn hơn")
    say, sid = turns._Processor._speak, UUID(kid.session["session_id"])

    async def speak_then_child_leaves(self, *args):
        await say(self, *args)
        await sessions.end(api.app, sid, UUID(kid.student_id), "user_exit")

    monkeypatch.setattr(turns._Processor, "_speak", speak_then_child_leaves)
    t = await kid.turn("cùng tử số thì mẫu số lớn hơn thì phân số bé hơn")
    assert t.done["state"] == "PAUSED"
    monkeypatch.undo()
    back = await kid.start(status=200)
    assert (back["state"], back["phase_step"]) == ("CHALLENGE", "TRUTH_CARD") and back["truth_card"]["rule_text"]


async def test_turns_carry_what_the_lesson_screen_shows(api):
    kid = await api.kid()
    await kid.start("so-sanh-phan-so")
    last = (await to_challenge(kid)).done
    assert last["fake_fact"]["text"] == (await kid.snapshot())["fake_fact"]["text"]
    assert last["can_skip_reinforce"] is False and last["quiz"] is None


async def test_reloading_before_the_summary_does_not_start_over(api):
    kid = await api.kid()
    await finish_quiz(kid, await to_quiz(kid))
    sid = kid.session["session_id"]
    again = await kid.start("so-sanh-phan-so", status=200)
    assert (again["session_id"], again["state"], again["resumed"]) == (sid, "SUMMARY", True)
    assert (await kid.end())["summary"]
    assert (await kid.start("so-sanh-phan-so"))["session_id"] != sid


LESSONS_4_TO_6 = [
    (
        "quy-dong-mau-so",
        ["quy đồng là đổi cho cùng mẫu số mà phân số vẫn bằng cũ", "lấy mẫu số lớn làm mẫu chung", "1/2 quy đồng thành 3/6"],
        ["quy đồng xong phân số to hơn", "lấy mẫu số bé hơn làm mẫu chung", "quy đồng 1/2 thành 1/6"],
    ),
    (
        "phep-cong-phan-so",
        ["cùng mẫu thì cộng tử số, giữ nguyên mẫu số", "khác mẫu thì quy đồng rồi mới cộng", "1/5 cộng 3/5 bằng 4/5"],
        ["1/5 + 3/5 = 4/10", "1/2 + 1/6 = 2/6", "1/5 cộng 3/5 bằng 4/10"],
    ),
    (
        "phep-tru-phan-so",
        ["cùng mẫu thì trừ tử số, giữ nguyên mẫu số", "khác mẫu thì quy đồng rồi mới trừ", "4/5 trừ 1/5 bằng 3/5"],
        ["4/5 - 1/5 = 3/10", "3/4 - 1/2 = 2/4", "4/5 trừ 1/5 bằng 3/10"],
    ),
]


async def teach_until_quiz(kid: Kid, says: list[str]) -> list[dict]:
    t = await kid.turn("chào Bơ")
    for i in range(14):
        step = t.done["phase_step"]
        if t.done["state"] == "QUIZ":
            break
        if step == "TWO_CHOICES":
            options = {c["text"]: c["id"] for c in t.done["choices"]}
            t = await kid.turn(choice=next(i for text, i in options.items() if "nửa" in text or "đếm chung" in text))
            step = t.done["phase_step"]
        if step == "RULE_REVIEW":
            step = (await kid.event("close_rule"))["phase_step"]
        if step == "TRUTH_CARD":
            step = (await kid.event("ack_truth_card"))["phase_step"]
        if step == "HINT_REVIEW":
            await kid.event("close_hint")
            break
        t = await kid.turn("đúng rồi" if step == "CHALLENGE_ACTIVE" else says[i % len(says)])
    return await kid.quiz()


@pytest.mark.parametrize(("lesson", "good", "bad"), LESSONS_4_TO_6)
async def test_bo_answers_the_way_the_new_lessons_were_taught(api, lesson, good, bad):
    """Dạy đúng cả bài thì Bơ làm đúng; dạy sai thì Bơ làm sai và câu nào sai cũng kèm Thẻ Sự Thật."""
    for says, right in ((good, True), (bad, False)):
        kid = await api.kid()
        await kid.start(lesson)
        items = await teach_until_quiz(kid, says)
        outs = await finish_quiz(kid, items)
        judged = [o for i, o in zip(items, outs, strict=True) if i["verify_mode"] == "judge"]
        assert judged and all(o["bo_was_correct"] is right for o in judged), (lesson, right, judged)
        assert right or all(o["truth_card"] for o in judged)
        assert (await kid.snapshot())["state"] == "SUMMARY"


async def test_turn_that_lost_its_lock_does_not_write(api, monkeypatch):
    """Máy quá tải, lượt cũ chạy quá hạn khóa và bé đã gửi lại: lượt cũ không được ghi chồng, cũng không được nhả khóa của lượt mới."""
    kid = await api.kid()
    await kid.start()
    session_id, held = UUID(kid.session["session_id"]), []
    with monkeypatch.context() as m:
        m.setattr(api.app, "spawn", lambda job, name: held.append(job))
        slow = turns.TurnInput(uuid4(), "utterance", "con chào Bơ")
        stream = await turns.open_turn(api.app, UUID(kid.student_id), session_id, slow)
    async with api.app.sessionmaker.begin() as db:
        s = await db.get_one(LearningSession, session_id)
        s.turn_lock_at = newer = s.turn_lock_at + timedelta(seconds=31)
    await held[0]
    assert [e async for e in stream][-1][0] == "error"
    async with api.app.sessionmaker() as db:
        assert (await db.get_one(LearningSession, session_id)).turn_lock_at == newer
        assert list(await db.scalars(select(Turn).where(Turn.session_id == session_id, Turn.speaker == "kid"))) == []


async def test_reading_aloud_does_not_hold_a_connection_and_survives_the_purge(api, monkeypatch):
    kid = await api.kid()
    await kid.start()
    item = (await to_quiz(kid))[0]
    path, busy = f"{kid.path}/voice/{item['item_id']}", []

    async def voice(text, voice_id):
        busy.append(api.app.sessionmaker.kw["bind"].pool.checkedout())
        yield b"mp3"

    monkeypatch.setattr(api.app.voice, "synthesize_stream", voice)
    assert (await api.http.get(path, headers=kid.headers)).status_code == 200
    assert busy == [0]
    async with api.app.sessionmaker.begin() as db:  # như purge_old_text.py
        blank = update(QuizAttempt).values(explanation_text=None, explanation_source="template")
        await db.execute(blank.where(QuizAttempt.session_id == UUID(kid.session["session_id"])))
    assert (await api.http.get(path, headers=kid.headers)).status_code == 204


async def test_nobody_else_can_make_the_analyzer_run(api, monkeypatch):
    kid, other = await api.kid(), await api.kid()
    await kid.start()
    flushed = []

    async def flush(app, session_id):
        flushed.append(session_id)

    monkeypatch.setattr(sessions.worker, "flush", flush)
    body = {"reason": "completed"}
    assert (await api.http.post(f"{kid.path}/end", json=body, headers=other.headers)).status_code in (403, 404)
    assert flushed == []


async def test_the_card_shown_to_a_child_has_no_note_for_the_reviewer(api):
    kid = await api.kid()
    await to_challenge(kid)
    source = (await kid.end("user_exit"))["truth_card"]["source_ref"]
    assert source.startswith("SGK Toán 4") and "chờ" not in source
