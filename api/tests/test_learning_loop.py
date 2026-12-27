"""Vòng học ba bước đi qua HTTP: Bí kíp → Dạy Bơ → Bơ đi thi (§11.4.7, §11.4.8, §11.5.5, §11.5.6, §11.6.6)."""

import json

import pytest

from tests.client import Kid

pytestmark = pytest.mark.db

PC = "phep-cong-phan-so"
SAME, OTHER = "ku_cong_cung_mau", "ku_cong_khac_mau"
WRONG_TILE = {"ku_code": SAME, "pick": {"tu": "cong", "mau": "cong"}}
RIGHT_TILE = {"ku_code": SAME, "pick": {"tu": "cong", "mau": "giu"}}
RIGHT_OTHER = {"ku_code": OTHER, "pick": {"dau": "quy_dong", "sau": "tu"}}


async def ready(api, **kw) -> Kid:
    kid = await api.kid()
    await kid.start(PC, **kw)
    assert (await kid.event("start_teaching"))["state"] == "TEACHING"
    return kid


def row(notebook: list[dict], code: str) -> dict:
    return next(r for r in notebook if r["ku_code"] == code)


async def pass_exam(kid: Kid, *, fix: str = "") -> dict:
    """Chấm hết bài thi. `fix`: câu bé giảng lại khi Bơ làm sai."""
    items = (await kid.call("POST", f"{kid.path}/quiz"))["items"]
    for item in items:
        out = await kid.verify(item["item_id"], "correct")
        while out["phase_step"] in ("QUIZ_CARD", "QUIZ_REPAIR"):
            if out["phase_step"] == "QUIZ_CARD":
                out = await kid.event("ack_quiz_card")
            else:
                out = (await kid.turn(fix or "Bơ ơi nhớ kỹ nha")).done
    snap = await kid.snapshot()
    assert snap["state"] == "SUMMARY"
    return snap["summary"]


async def through_challenge(kid: Kid) -> None:
    """Từ lúc Bơ nói sai tới lúc vào thi, bé nói đúng ngay."""
    fact = (await kid.snapshot())["fake_fact"]["text"]
    right = "1/5 + 2/5 = 3/5" if "1/5" in fact else "2/9 + 4/9 = 6/9" if "2/9" in fact else "1/4 + 1/8 = 3/8"
    t = await kid.turn(f"Bơ sai rồi, {right} vì phải đếm các miếng bằng nhau")
    assert t.card, t.events
    await kid.event("ack_truth_card")
    for _ in range(2):
        if (await kid.snapshot())["state"] == "QUIZ":
            return
        await kid.turn("cộng hai phân số thì đếm các miếng bằng nhau thôi Bơ")


# ---------- Thang cứu trợ ----------


async def test_ladder_climbs_one_rung_at_a_time_and_never_tells_the_answer(api):
    kid = await ready(api)
    first = await kid.turn("1/5 + 2/5 = 3/10 nha Bơ")
    assert first.done["action"] == "ECHO_CHECK" and first.card is None
    assert "3/10" in first.said[0] and "1/2 + 1/2 = 2/4" in first.said[1]  # nhắc lại, rồi làm thử thấy lạ
    assert "sai" not in " ".join(first.said).lower()
    assert row(first.done["notebook"], SAME)["applied"] == "1/5 + 2/5 = 3/10"

    second = await kid.turn("3/7 + 2/7 = 5/14 mà")
    assert (second.done["phase_step"], second.card["card_code"]) == ("RULE_REVIEW", "card_cong_cung_mau")
    await kid.turn("con hiểu rồi", status=409)  # đang xem thẻ
    back = await kid.event("close_rule")
    assert (back["phase_step"], back["truth_card"]) == ("NONE", None)
    assert back["bo_lines"][-1]["text"].startswith("Hai phân số giống mẫu số")  # hỏi lại đúng phần đó

    third = await kid.turn("4/9 + 1/9 = 5/18")
    choices = third.done["choices"]
    assert third.done["phase_step"] == "TWO_CHOICES" and [c["id"] for c in choices] == ["a", "b"]
    assert not any({"right", "correct", "wrong"} & set(c) for c in choices)
    assert (await kid.snapshot())["choices"] == choices  # tải lại trang vẫn còn
    pick = next(c["id"] for c in choices if "2/2" in c["text"])
    chosen = await kid.turn(choice=pick)
    assert chosen.card and chosen.done["phase_step"] == "RULE_REVIEW"
    assert row(chosen.done["notebook"], SAME)["display"] == "bo_da_hieu"
    after = await kid.event("close_rule")
    assert after["state"] == "TEACHING" and "khác mẫu số" in after["bo_lines"][-1]["text"]


async def test_wrong_choice_keeps_the_mistake_for_the_exam(api):
    kid = await ready(api)
    for text in ("1/5 + 2/5 = 3/10", "3/7 + 2/7 = 5/14"):
        await kid.turn(text)
    await kid.event("close_rule")
    t = await kid.turn("4/9 + 1/9 = 5/18")
    wrong = next(c["id"] for c in t.done["choices"] if "2/4" in c["text"])
    t = await kid.turn(choice=wrong)
    assert t.card and row(t.done["notebook"], SAME)["display"] == "dang_mo"
    await kid.event("close_rule")
    await kid.turn(tiles=RIGHT_OTHER)
    for _ in range(4):
        if (await kid.snapshot())["state"] != "TEACHING":
            break
        await kid.turn("ví dụ 2/7 + 3/7 = 5/7")
    # Bé tự nghĩ được phép cộng đúng thì phần này lại đúng, không cần thi hỏng nữa
    assert row((await kid.snapshot())["notebook"], SAME)["display"] == "bo_da_hieu"


async def test_child_who_fixes_it_alone_only_checks_the_card(api):
    kid = await ready(api)
    await kid.turn("1/5 + 2/5 = 3/10")
    t = await kid.turn("à không, 1/5 + 2/5 = 3/5 mới phải, mẫu số để nguyên")
    assert t.done["phase_step"] == "RULE_REVIEW" and t.card["card_code"] == "card_cong_cung_mau"
    assert row(t.done["notebook"], SAME)["display"] == "bo_da_hieu"
    # Phép cộng đúng ấy cũng là ví dụ của bé, nên đã đủ hai phần: Bơ tự tin đi tiếp luôn
    after = await kid.event("close_rule")
    assert after["phase_step"] == "CHALLENGE_ACTIVE" and after["fake_fact"]["text"] == after["bo_lines"][-1]["text"]


@pytest.mark.parametrize("reason", ["user_exit", "abandoned"])
async def test_leaving_after_bos_trial_still_shows_the_card(api, reason):
    """Bơ làm thử ra 1/2 + 1/2 = 2/4 là một câu sai: bé rời đi lúc nào cũng phải thấy thẻ."""
    kid = await ready(api)
    await kid.turn("1/5 + 2/5 = 3/10")
    out = await kid.end(reason)
    assert [c["card_code"] for c in out["more_cards"]] == ["card_cong_cung_mau"]


async def test_silence_and_lesson_switch_also_settle_the_trial(api):
    kid = await ready(api)
    await kid.turn("1/5 + 2/5 = 3/10")
    clash = (await kid.start("khai-niem-phan-so", status=409))["error"]["details"]
    assert [c["card_code"] for c in clash["more_cards"]] == ["card_cong_cung_mau"]
    for _ in range(3):
        t = await kid.turn()
    assert (t.done["state"], t.card["card_code"], t.done["more_cards"]) == ("PAUSED", "card_cong_cung_mau", [])
    back = await kid.start(PC, status=200)
    assert (back["state"], back["phase_step"]) == ("TEACHING", "RULE_REVIEW") and back["truth_card"]


# ---------- Lắp thẻ ----------


async def test_tiles_teach_bo_but_do_not_replace_the_childs_own_words(api):
    kid = await ready(api)
    sent = (await kid.snapshot())["builders"]
    assert [b["ku_code"] for b in sent] == [SAME, OTHER]
    assert "outcomes" not in json.dumps(sent) and "misc_" not in json.dumps(sent)

    t = await kid.turn(tiles=RIGHT_TILE)
    learned = row(t.done["notebook"], SAME)
    assert learned["quote"] == "Cộng hai phân số cùng mẫu số: hai tử số thì cộng lại, mẫu số thì giữ nguyên."
    assert learned["applied"] == "1/5 + 2/5 = 3/5"
    t = await kid.turn(tiles=RIGHT_OTHER)
    assert t.done["state"] == "TEACHING" and not t.done["can_start_exam"]  # đủ 2/3 nhưng bé chưa tự giảng câu nào
    t = await kid.turn("ví dụ 2/7 + 3/7 = 5/7 nha Bơ")
    assert (t.done["state"], t.done["phase_step"]) == ("CHALLENGE", "CHALLENGE_ACTIVE")


async def test_unclear_tiles_get_another_try(api):
    kid = await ready(api)
    t = await kid.turn(tiles={"ku_code": SAME, "pick": {"tu": "giu", "mau": "giu"}})
    assert t.done["action"] == "ASK_NAIVE" and t.done["state"] == "TEACHING"
    assert row(t.done["notebook"], SAME)["applied"] is None


@pytest.mark.parametrize(
    "act",
    [
        {"tiles": {"ku_code": SAME, "pick": {"tu": "cong"}}},
        {"tiles": {"ku_code": SAME, "pick": {"tu": "cong", "mau": "xoa"}}},
        {"tiles": {"ku_code": "ku_cong_vi_du", "pick": {"tu": "cong"}}},
    ],
)
async def test_made_up_tiles_are_refused(api, act):
    kid = await ready(api)
    assert (await kid.turn(status=400, **act)).events[0][1]["error"]["code"] == "VALIDATION_ERROR"


async def test_each_gesture_only_works_in_its_own_step(api):
    kid = await ready(api)
    await kid.turn(mark=1, status=409)
    await kid.turn(choice="a", status=409)
    await kid.event("close_rule", status=409)
    await kid.event("start_exam", status=409)  # chưa dạy gì
    await kid.event("start_teaching", status=409)


# ---------- Bí kíp ----------


async def test_reading_the_guide_aloud_is_not_teaching(api):
    kid = await ready(api)
    guide = await kid.call("POST", f"{kid.path}/guide/{SAME}")
    assert guide["secret_words"] and all(w in guide["rule_text"] for w in guide["secret_words"])
    assert "misc" not in json.dumps(guide)
    t = await kid.turn(guide["rule_text"])
    assert t.done["action"] == "ASK_EXAMPLE" and row(t.done["notebook"], SAME)["display"] != "bo_da_hieu"
    t = await kid.turn("2/9 + 5/9 = 7/9 nè Bơ")  # ví dụ của riêng bé
    assert row(t.done["notebook"], SAME)["display"] == "bo_da_hieu"


async def test_guide_is_closed_during_the_exam(api):
    kid = await ready(api)
    await kid.call("POST", f"{kid.path}/guide/khong_co", status=404)
    await kid.turn(tiles=RIGHT_TILE)
    await kid.turn(tiles=RIGHT_OTHER)
    await kid.turn("ví dụ 2/7 + 3/7 = 5/7")
    await kid.call("POST", f"{kid.path}/guide/{SAME}", status=409)


# ---------- Chấm vở ----------


async def to_work(api) -> Kid:
    kid = await ready(api)
    await kid.turn(tiles=RIGHT_TILE)
    await kid.turn(tiles=RIGHT_OTHER)
    t = await kid.turn("ví dụ 2/7 + 3/7 = 5/7")
    assert len(t.done["fake_fact"]["work"]["steps"]) == 3 and t.done["fake_fact"]["marked_step"] is None
    assert "error_step" not in json.dumps(t.done)
    return kid


async def test_marking_bos_work_then_saying_why(api):
    kid = await to_work(api)
    later = await kid.turn(mark=3)
    assert later.done["phase_step"] == "CHALLENGE_ACTIVE" and later.card is None
    found = await kid.turn(mark=2)
    assert found.done["fake_fact"]["marked_step"] == 2
    t = await kid.turn("vì mẫu số là số miếng của cả cái bánh, đâu có tăng lên")
    assert t.card and t.done["concept_state"] == "CAUGHT"


async def test_two_misses_open_the_card(api):
    kid = await to_work(api)
    assert (await kid.turn(mark=1)).card is None
    assert (await kid.turn(mark=1)).card
    await kid.turn(mark=2, status=409)


# ---------- Bơ đi thi, thi lại, lên cấp ----------


async def test_bo_fails_because_of_the_child_then_retakes_and_levels_up(api):
    kid = await ready(api)
    assert (await kid.turn(tiles=WRONG_TILE)).done["action"] == "ECHO_CHECK"
    assert (await kid.turn(tiles=RIGHT_OTHER)).done["can_start_exam"] is False
    t = await kid.turn("ví dụ 1/2 + 1/4 = 3/4 nha Bơ")
    assert t.done["phase_step"] == "CHALLENGE_ACTIVE" and t.card is None  # thẻ còn nợ sẽ hiện ở câu thi
    await through_challenge(kid)

    items = (await kid.call("POST", f"{kid.path}/quiz"))["items"]
    blamed = [i for i in items if "vì bạn nhỏ dạy Bơ" in i["bo_answer"]["explanation"]]
    assert blamed and "mẫu số thì cộng lại" in blamed[0]["bo_answer"]["explanation"]
    summary = await pass_exam(kid, fix="cùng mẫu số thì cộng tử số, giữ nguyên mẫu số, 1/5 + 2/5 = 3/5")
    exam = summary["exam"]
    assert (exam["passed"], exam["can_retake"], exam["bo_level"]) == (False, True, 1)

    again = await kid.call("POST", f"{kid.path}/retake")
    assert again["state"] == "QUIZ" and all(i["is_retake"] and i["position"] == n for n, i in enumerate(again["items"], 1))
    assert not {i["item_id"] for i in again["items"]} & {i["item_id"] for i in items}
    for item in again["items"]:
        out = await kid.verify(item["item_id"], "correct")
        assert out["bo_was_correct"], out
    done = (await kid.snapshot())["summary"]
    assert done["exam"] == {"passed": True, "retaken": True, "can_retake": False, "bo_level": 2, "level_up": True}
    assert done["quiz"]["bo_correct"] == done["quiz"]["total"]
    await kid.call("POST", f"{kid.path}/retake", status=409)

    await kid.end()
    topics = await kid.call("GET", "/topics")
    lessons = {c["code"]: c["passed"] for t in topics["topics"] for c in t["concepts"]}
    assert topics["bo_level"] == 2 and lessons[PC] and sum(lessons.values()) == 1


async def test_exam_waits_until_every_part_was_tried(api):
    kid = await ready(api)
    t = await kid.turn("1/5 + 2/5 = 3/10")
    assert not t.done["can_start_exam"]
    await kid.turn(tiles={"ku_code": OTHER, "pick": {"dau": "de_yen", "sau": "ca_hai"}})
    t = await kid.turn("2/9 + 3/9 = 5/9")
    assert (await kid.snapshot())["can_start_exam"] or t.done["phase_step"] == "RULE_REVIEW"


# ---------- Phiên trình diễn ba phút ----------


async def test_demo_can_open_at_the_teaching_step(api):
    kid = await api.kid()
    opened = await kid.start(PC, demo=True, demo_from="teaching")
    assert (opened["state"], opened["can_start_exam"]) == ("TEACHING", True)
    assert [r["display"] for r in opened["notebook"]] == ["chua_hoc", "bo_da_hieu", "bo_da_hieu"]
    assert opened["bo_lines"][0]["audio_ref"].endswith(f"{SAME}.mp3")
    t = await kid.turn(tiles=WRONG_TILE)
    assert t.done["action"] == "ECHO_CHECK"
    go = await kid.event("start_exam")
    assert go["fake_fact"]["work"]
    t = await kid.turn(mark=1)
    await kid.turn("vì hai miếng to nhỏ khác nhau thì đâu có đếm chung được")
    snap = await kid.snapshot()
    assert snap["phase_step"] == "TRUTH_CARD", snap
