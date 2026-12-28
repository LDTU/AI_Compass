"""Góc của Bơ (§11.4.9): sao, đồ, tổng kiến thức."""

from __future__ import annotations

import asyncio
import inspect
import re
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.engine import rewards
from app.services import corner
from tests.test_access_privacy import rows
from tests.test_operations import finished_kid
from tests.test_session_flow import finish_quiz, to_quiz

WEB = Path(__file__).parents[2] / "web"


def test_stars_follow_the_work():
    out = rewards.stars({"a/ku_1", "a/ku_2"}, {"a/ku_1": 8, "a/ku_2": 2, "a/ku_9": 60}, {"a/misc_x"}, {"a"})
    assert out == {
        "ku:a/ku_1": 5, "ku:a/ku_2": 5, "keep:a/ku_1:4": 2, "keep:a/ku_1:8": 2, "catch:a/misc_x": 10, "pass:a": 20,
    }  # fmt: skip
    longest = rewards.stars({"k"}, {"k": 60}, set(), set())
    assert sum(longest.values()) == 5 + 5 * 2 and "keep:k:60" in longest


def test_pressing_buttons_never_earns_stars():
    assert set(inspect.signature(rewards.stars).parameters) == {"learned", "stability", "caught", "passed"}


def test_a_republished_lesson_is_listed_once():
    old = SimpleNamespace(id=uuid4(), code="a", name="Tên cũ", order_index=1, content_version="0.9.0", kus=(1, 2))
    new = SimpleNamespace(id=uuid4(), code="a", name="Tên mới", order_index=1, content_version="0.10.0", kus=(1, 2, 3))
    assert corner.by_lesson([old, new], {old.id: 2, new.id: 1}, {old.id}) == [
        {"code": "a", "name": "Tên mới", "learned": 3, "total": 3, "passed": True}
    ]


def test_every_item_has_a_name_and_a_picture():
    names, art = (WEB / "copy/corner.ts").read_text(), (WEB / "public/bo.svg").read_text()
    for item in rewards.CATALOG:
        assert f'"{item.code}"' in names and re.search(rf'id="{item.code}(-sau)?"', art), item.code
    assert "#" not in re.sub(r'(href="#[^"]*"|url\(#[^)]*\))', "", art)  # màu lấy từ tokens.css


@pytest.mark.db
async def test_a_first_lesson_brings_stars_and_knowledge(api):
    kid = await finished_kid(api)
    seen = await kid.call("GET", "/bo")
    known = seen["knowledge"]
    assert known["total"] == known["sure"] > 0 and known["told"] == 0
    lesson = seen["lessons"][0]
    assert lesson["learned"] == known["total"] <= lesson["total"]
    assert seen["counts"]["sessions"] == 1 and seen["counts"]["reviews"] == 0
    assert seen["level"] == seen["counts"]["passed"] + 1
    earned = 5 * known["total"] + 20 * seen["counts"]["passed"] + 10 * min(1, seen["counts"]["caught"])
    assert seen["stars"] == earned
    assert (await kid.call("GET", "/bo"))["stars"] == earned  # mở lại không thêm sao


@pytest.mark.db
async def test_the_summary_tells_how_many_stars_this_lesson_brought(api):
    kid = await api.kid()
    await finish_quiz(kid, await to_quiz(kid))
    summary = (await kid.snapshot())["summary"]
    assert summary["stars"] > 0
    assert (await kid.snapshot())["summary"]["stars"] == summary["stars"]
    await kid.end()
    assert (await kid.call("GET", "/bo"))["stars"] == summary["stars"]


async def give(api, database, kid, amount):
    await kid.call("GET", "/bo")
    await rows(
        api, database, "INSERT INTO bo_stars (ai_student_id, reason, amount) SELECT id, 'pass:thu', $2 FROM ai_students "
        "WHERE student_id = $1::text::uuid", kid.student_id, amount,
    )  # fmt: skip


@pytest.mark.db
async def test_dressing_up(api, database):
    kid = await api.kid()
    poor = await kid.call("POST", "/bo/items", {"item": "mu-len"}, 409)
    assert (poor["error"]["code"], poor["error"]["details"]) == ("NOT_ENOUGH_STARS", {"missing": 20})
    await give(api, database, kid, 70)

    def worn(seen):
        return [i["code"] for i in seen["items"] if i["worn"]]

    first = await kid.call("POST", "/bo/items", {"item": "mu-len"})
    assert first["stars"] == 50 and worn(first) == ["mu-len"]
    assert (await kid.call("POST", "/bo/items", {"item": "mu-len"}))["stars"] == 50  # bấm hai lần không trừ thêm
    await kid.call("POST", "/bo/items", {"item": "co-no"})
    hat = await kid.call("POST", "/bo/items", {"item": "mu-non-la"})
    assert hat["stars"] == 5 and set(worn(hat)) == {"mu-non-la", "co-no"}  # mỗi chỗ một món
    back = await kid.call("PATCH", "/bo/items/mu-len", {"worn": True})
    assert set(worn(back)) == {"mu-len", "co-no"} and back["stars"] == 5
    assert worn(await kid.call("PATCH", "/bo/items/mu-len", {"worn": False})) == ["co-no"]

    await kid.call("PATCH", "/bo/items/kinh-ram", {"worn": True}, 404)  # chưa có
    await kid.call("POST", "/bo/items", {"item": "vuong-mien"}, 404)
    child = {"grant_type": "child_profile", "student_id": kid.student_id}
    assert (await api.call("POST", "/auth/login", child, kid.parent))["profile"]["wears"] == ["co-no"]
    await api.call("GET", "/bo", None, kid.parent, 403)


@pytest.mark.db
async def test_two_purchases_at_once_cannot_overspend(api, database):
    kid = await api.kid()
    await give(api, database, kid, 25)

    async def buy(item):
        response = await api.http.request("POST", "/bo/items", json={"item": item}, headers=kid.headers)
        return response.status_code

    assert sorted(await asyncio.gather(buy("co-khan"), buy("choi-bong-bay"))) == [200, 409]
    assert (await kid.call("GET", "/bo"))["stars"] == 0


@pytest.mark.db
async def test_stars_stay_when_bo_forgets(api, database):
    kid = await finished_kid(api)
    before = (await kid.call("GET", "/bo"))["stars"]
    await rows(api, database, "UPDATE student_memory_items SET status = 'not_taught', misconception_id = NULL")
    after = await kid.call("GET", "/bo")
    assert after["stars"] == before > 0 and after["knowledge"]["total"] == 0


@pytest.mark.db
async def test_rehearsals_and_told_facts_bring_no_stars(api):
    kid = await api.kid()
    await kid.start(demo=True)
    await kid.call(
        "POST", "/chat/turn", {"client_id": "00000000-0000-4000-8000-000000000001", "text": "Con bạch tuộc có ba trái tim"}
    )
    seen = await kid.call("GET", "/bo")
    assert seen["stars"] == 0 and seen["knowledge"]["told"] == 1 and seen["counts"]["sessions"] == 0


@pytest.mark.db
async def test_corner_needs_consent(api):
    kid = await api.kid()
    revoke = {"action": "revoke", "student_id": kid.student_id, "scopes": ["app_use"]}
    await api.call("POST", "/consents", revoke, kid.parent, 201)
    assert (await kid.call("GET", "/bo", status=403))["error"]["code"] == "CONSENT_REQUIRED"
