"""Radar chỗ hay nhầm: của con cho bố mẹ (§11.8.1), của lớp cho giáo viên (§11.8.4)."""

import json

import pytest

from tests.test_access_privacy import rows
from tests.test_learning_loop import PC, SAME, WRONG_TILE, ready, row

pytestmark = pytest.mark.db


async def report_of(kid) -> dict:
    await kid.end("abandoned")
    return (await kid.report())["content"]


async def test_parent_sees_the_childs_own_words_and_how_it_ended(api):
    kid = await ready(api)
    await kid.turn("1/5 + 2/5 = 3/10 nha Bơ")
    await kid.turn("à không, 1/5 + 2/5 = 3/5 mới phải, mẫu số để nguyên")
    [r] = (await report_of(kid))["radar"]
    assert r["quote"] == "1/5 + 2/5 = 3/10 nha Bơ" and not r["by_tiles"]
    assert (r["fixed"], r["learn_together"]) == (True, False)
    assert r["heard"] and r["truth"].startswith("Hai phân số cùng mẫu số")


async def test_three_rungs_mean_learn_it_together(api):
    kid = await ready(api)
    await kid.turn(tiles=WRONG_TILE)
    await kid.turn("3/7 + 2/7 = 5/14")
    await kid.event("close_rule")
    t = await kid.turn(tiles=WRONG_TILE)
    pick = next(c["id"] for c in t.done["choices"] if "2/2" in c["text"])
    assert row((await kid.turn(choice=pick)).done["notebook"], SAME)["display"] == "bo_da_hieu"
    [r] = (await report_of(kid))["radar"]
    assert r["learn_together"] and r["by_tiles"] and "mẫu số thì cộng lại" in r["quote"]


async def test_a_guess_by_the_model_is_never_quoted(api, database):
    """Chỉ Analyzer cho là sai: nêu lỗi chung, không đưa câu của con ra làm bằng chứng."""
    kid = await ready(api)
    await kid.turn("con dạy Bơ nha")
    await rows(
        api, database,
        "INSERT INTO student_memory_items (ai_student_id, ku_id, status, misconception_id, evidence_quote, updated_by, "
        "last_session_id, source_turn_seq) SELECT s.ai_student_id, m.ku_id, 'taught_wrong', m.id, 'câu của con', "
        "'analyzer', s.id, 1 FROM sessions s, misconceptions m "
        "WHERE s.id = $1::text::uuid AND m.code = 'misc_cong_khong_quy_dong'", kid.session["session_id"],
    )  # fmt: skip
    content = await report_of(kid)
    assert content["radar"] and all(r["quote"] is None and not r["learn_together"] for r in content["radar"])
    assert "câu của con" not in json.dumps(content, ensure_ascii=False)


async def test_child_screen_never_gets_the_radar_except_on_stage(api):
    from tests.test_learning_loop import RIGHT_OTHER, pass_exam, through_challenge

    kid = await ready(api)
    await kid.turn(tiles=WRONG_TILE)
    await kid.turn(tiles=RIGHT_OTHER)
    await kid.turn("ví dụ 1/2 + 1/4 = 3/4 nha Bơ")
    await through_challenge(kid)
    summary = await pass_exam(kid)
    assert summary["demo_radar"] is None and "radar" not in {k for k in summary if k != "demo_radar"}

    stage = await api.kid()
    await stage.start(PC, demo=True, demo_from="teaching")
    await stage.turn(tiles=WRONG_TILE)
    await stage.event("start_exam")
    await through_challenge(stage)
    assert (await pass_exam(stage))["demo_radar"][0]["title"]


async def test_class_radar_counts_only_shared_children_and_hides_small_groups(api, database):
    teacher = await api.register("teacher", "Cô Hoa", teacher_invite_code="GIAOVIEN")
    made = await api.call("POST", "/classes", {"name": "4A3"}, teacher, 201)
    path, code = f"/classes/{made['class_id']}/radar", made["invite_code"]

    async def child(text: str, *, share: bool = True):
        kid = await ready(api)
        await api.call("POST", "/classes/join", {"student_id": kid.student_id, "invite_code": code}, kid.parent)
        if share:
            await api.grant(kid.parent, kid.student_id, "teacher_csv_share", class_invite_code=code)
        await kid.turn(text)
        await report_of(kid)
        return kid

    for _ in range(2):
        await child("1/5 + 2/5 = 3/10")
    await child("1/5 + 2/5 = 3/10", share=False)
    few = await api.call("GET", path, None, teacher)
    assert (few["students"], few["members"], few["lessons"][0]["students"], few["lessons"][0]["parts"]) == (
        None,
        3,
        None,
        [],
    )

    last = await child("1/5 + 2/5 = 3/10")
    await child("1/4 + 1/8 = 2/12")
    out = await api.call("GET", path, None, teacher)
    [lesson] = out["lessons"]
    assert (out["students"], lesson["code"], lesson["students"], lesson["has_small_groups"]) == (4, PC, 4, True)
    [part] = lesson["parts"]
    assert (part["students"], part["still_mixed"]) == (3, 3) and part["heard"] and part["truth"]
    dump = json.dumps(out, ensure_ascii=False)
    assert "3/10" not in dump and "Mèo Mun" not in dump and last.student_id not in dump

    other = await api.register("teacher", "Thầy Nam", teacher_invite_code="GIAOVIEN")
    await api.call("GET", path, None, other, status=404)
    await api.call("GET", path, None, last.parent, status=403)
