"""Lớp học: giáo viên quản lý lớp và giao bài; phụ huynh sửa hồ sơ con, cho con vào và rời lớp."""

import json

import pytest

from tests.client import SS
from tests.test_operations import finished_kid

pytestmark = pytest.mark.db


async def school(api, teacher_name: str = "Cô Hoa", name: str = "4A3"):
    who = await api.register("teacher", teacher_name)
    return who, await api.call("POST", "/classes", {"name": name}, who, 201)


async def join(api, kid, invite_code: str, status: int = 200):
    body = {"student_id": kid.student_id, "invite_code": invite_code}
    return await api.call("POST", "/classes/join", body, kid.parent, status)


async def share(api, kid, invite_code: str):
    return await api.grant(kid.parent, kid.student_id, "teacher_csv_share", class_invite_code=invite_code)


async def child_of(api, kid) -> dict:
    [child] = (await api.call("GET", "/students", None, kid.parent))["students"]
    return child


async def roster(api, who, made) -> list[dict]:
    return (await api.call("GET", f"/classes/{made['class_id']}/students", None, who))["students"]


async def test_parent_edits_a_profile(api):
    kid = await api.kid()
    path = f"/students/{kid.student_id}"
    before = await child_of(api, kid)
    assert (before["has_real_name"], before["has_pin"], before["relationship"]) == (True, False, "guardian")

    after = await api.call("PATCH", path, {"nickname": "Sóc Nâu", "birth_year": 2016, "pin": "2468"}, kid.parent)
    assert (after["nickname"], after["birth_year"], after["has_pin"], after["has_real_name"]) == (
        "Sóc Nâu",
        2016,
        True,
        True,
    )
    assert after["consents_active"] == before["consents_active"]
    # tên thật đang lưu vẫn được đem so với biệt danh mới
    await api.call("PATCH", path, {"nickname": "nguyen bao an"}, kid.parent, 400)
    assert (await child_of(api, kid))["nickname"] == "Sóc Nâu"

    cleared = await api.call("PATCH", path, {"pin": None, "real_name": None, "relationship": "mother"}, kid.parent)
    assert (cleared["has_pin"], cleared["has_real_name"], cleared["relationship"]) == (False, False, "mother")

    stranger = await api.register()
    await api.call("PATCH", path, {"nickname": "Khác"}, stranger, 403)
    await api.call("PATCH", path, {"nickname": "Khác"}, kid.headers, 403)


async def test_joining_shows_only_the_nickname_until_the_family_agrees(api):
    who, made = await school(api)
    kid = await finished_kid(api)
    found = await api.call("GET", f"/classes/lookup?invite_code={made['invite_code'].lower()}", None, kid.parent)
    assert (found["class_name"], found["teacher_name"]) == ("4A3", "Cô Hoa")
    await join(api, kid, "ZZZZZZ", 404)
    await join(api, kid, made["invite_code"])
    await join(api, kid, made["invite_code"])  # bấm hai lần không sao

    [joined] = (await child_of(api, kid))["classes"]
    assert (joined["name"], joined["teacher_name"], joined["shared"]) == ("4A3", "Cô Hoa", False)
    [row] = await roster(api, who, made)
    assert (row["nickname"], row["lessons"]) == ("Mèo Mun", None)
    assert "Bảo An" not in json.dumps(row, ensure_ascii=False)

    await share(api, kid, made["invite_code"])
    assert (await child_of(api, kid))["classes"][0]["shared"]
    [row] = await roster(api, who, made)
    [lesson] = row["lessons"]
    assert (lesson["code"], lesson["sessions"]) == (SS, 1) and lesson["parts"] >= lesson["understood"] > 0
    assert set(lesson) == {"code", "name", "level", "understood", "parts", "practice", "sessions", "last_at"}
    assert (await api.call("GET", "/classes", None, who))["classes"][0]["student_count"] == 1


async def test_leaving_a_class_ends_the_sharing(api):
    who, made = await school(api)
    second = await api.call("POST", "/classes", {"name": "4A4"}, who, 201)
    kid, other = await api.kid(), await api.kid()
    for c in (made, second):
        await join(api, kid, c["invite_code"])
    await share(api, kid, made["invite_code"])
    leave, body = "/classes/{}/leave", {"student_id": kid.student_id}
    await api.call("POST", leave.format(made["class_id"]), body, other.parent, 403)

    # còn lớp khác của cùng giáo viên thì vẫn chia sẻ
    await api.call("POST", leave.format(second["class_id"]), body, kid.parent, 204)
    assert (await child_of(api, kid))["classes"][0]["shared"]
    await api.call("POST", leave.format(made["class_id"]), body, kid.parent, 204)
    assert (await child_of(api, kid))["classes"] == [] and await roster(api, who, made) == []
    await api.call("POST", leave.format(made["class_id"]), body, kid.parent, 404)

    await join(api, kid, made["invite_code"])  # vào lại thì phải xin đồng ý lại
    assert not (await child_of(api, kid))["classes"][0]["shared"]


async def test_revoking_one_teacher_keeps_the_other(api):
    _, hoa = await school(api)
    _, nam = await school(api, "Thầy Nam", "CLB Toán")
    kid = await api.kid()
    for c in (hoa, nam):
        await join(api, kid, c["invite_code"])
        await share(api, kid, c["invite_code"])
    given = (await api.call("GET", f"/consents?student_id={kid.student_id}", None, kid.parent))["consents"]
    target = next(c for c in given if (c["recipient_name"] or "").startswith("Cô Hoa"))
    body = {"action": "revoke", "student_id": kid.student_id, "scopes": ["teacher_csv_share"]}
    await api.call("POST", "/consents", {**body, "consent_id": target["id"]}, kid.parent, 201)
    assert {c["name"]: c["shared"] for c in (await child_of(api, kid))["classes"]} == {"4A3": False, "CLB Toán": True}


async def test_teacher_manages_only_their_own_class(api):
    who, made = await school(api)
    stranger, _ = await school(api, "Thầy Nam")
    kid = await api.kid()
    await join(api, kid, made["invite_code"])
    path = f"/classes/{made['class_id']}"
    for method, end, body in (
        ("PATCH", "", {"name": "X"}),
        ("DELETE", "", None),
        ("GET", "/students", None),
        ("DELETE", f"/students/{kid.student_id}", None),
    ):
        await api.call(method, path + end, body, stranger, 404)
        await api.call(method, path + end, body, kid.parent, 403)

    edited = await api.call("PATCH", path, {"name": "4A5", "grade": 5, "new_code": True}, who)
    assert (edited["name"], edited["grade"], edited["student_count"]) == ("4A5", 5, 1)
    assert edited["invite_code"] != made["invite_code"]
    await join(api, await api.kid(), made["invite_code"], 404)

    await share(api, kid, edited["invite_code"])
    await api.call("DELETE", f"{path}/students/{kid.student_id}", None, who, 204)
    assert await roster(api, who, made) == [] and (await child_of(api, kid))["classes"] == []

    await join(api, kid, edited["invite_code"])
    await api.call("DELETE", path, None, who, 204)
    assert (await child_of(api, kid))["classes"] == []
    assert (await api.call("GET", "/classes", None, who))["classes"] == []


async def test_assigned_lesson_reaches_the_class(api):
    who, made = await school(api)
    kid, outside = await api.kid(), await api.kid()
    await join(api, kid, made["invite_code"])
    path = f"/classes/{made['class_id']}"
    await api.call("PATCH", path, {"assigned_concept_code": "khong-co-bai-nay"}, who, 404)
    out = await api.call("PATCH", path, {"assigned_concept_code": SS}, who)
    assert (out["assigned_concept_code"], out["name"]) == (SS, "4A3")
    assert (await kid.call("GET", "/topics"))["assigned"] == [SS]
    for headers in (outside.headers, kid.parent, who):
        assert (await api.call("GET", "/topics", None, headers))["assigned"] == []
    await api.call("PATCH", path, {"assigned_concept_code": None}, who)
    assert (await kid.call("GET", "/topics"))["assigned"] == []
