"""Trò chuyện với Bơ và trang quản trị trên DB thật, LLM giả lập."""

import json
from datetime import datetime
from uuid import uuid4

import pytest

from app.core.cost_logger import VN_TIME
from app.core.llm_client import LLMError
from app.services.admin import forecast
from tests.test_access_privacy import rows
from tests.test_operations import finished_kid

pytestmark = pytest.mark.db


async def say(kid, text, status=200, **kw):
    body = {"client_id": str(uuid4()), "text": text, **kw}
    return await kid.call("POST", "/chat/turn", body, status)


async def run(api, database, query, *args):
    return await rows(api, database, query, *args)


async def age(api, database, days):
    """Lùi ngày ôn của mọi ghi chú, như thể đã lâu không ai hỏi Bơ."""
    await run(
        api, database, f"UPDATE bo_knowledge SET last_reviewed_at = last_reviewed_at - interval '{days} days', "
        f"learned_at = learned_at - interval '{days} days'"
    )  # fmt: skip


def spoken(reply):
    return " ".join(m["text"] for m in reply["messages"] if m["speaker"] == "bo")


def shown(reply):
    return [m["card"] for m in reply["messages"] if m["speaker"] == "card"]


async def lesson_note(kid):
    memory = (await kid.call("GET", "/chat"))["memory"]
    return next(n for n in memory["notes"] if n["source"] == "lesson")


async def test_finished_lesson_goes_into_memory_with_its_date(api):
    kid = await finished_kid(api)
    opened = await kid.call("GET", "/chat")
    notes = opened["memory"]["notes"]
    assert notes and all(n["source"] == "lesson" and n["status"] == "verified" and n["days"] == 0 for n in notes)
    assert opened["memory"]["sure"] == len(notes) and opened["owed_card"] is None
    again = await kid.call("GET", "/chat")
    assert [n["id"] for n in again["memory"]["notes"]] == [n["id"] for n in notes]


async def test_child_teaches_then_asks(api):
    kid = await api.kid()
    taught = await say(kid, "Con bạch tuộc có ba trái tim")
    assert taught["learned"]["source"] == "chat" and taught["memory"]["total"] == 1
    asked = await say(kid, "Con bạch tuộc có mấy trái tim?")
    assert "ba trái tim" in spoken(asked) and asked["stance"] == "tra_loi"
    note = asked["messages"][0]["note"]
    assert note["days"] == 0 and note["learned_on"]
    unknown = await say(kid, "Thủ đô nước Pháp là gì?")
    assert unknown["stance"] == "chua_biet"
    await kid.call("DELETE", f"/chat/notes/{note['id']}")
    assert (await kid.call("GET", "/chat"))["memory"]["total"] == 0


async def test_forgotten_lesson_is_wrong_until_pointed_out(api, database):
    kid = await finished_kid(api)
    note = await lesson_note(kid)
    await age(api, database, 9)
    wrong = await say(kid, "Trả bài cho tớ nghe coi", note_id=note["id"])
    assert wrong["stance"] == "tra_loi" and not shown(wrong) and wrong["messages"][0]["note"]["days"] == 9
    held = await say(kid, "Sai rồi!")
    assert held["stance"] == "giu_y" and not shown(held)
    caught = await say(kid, "Sai, vì bài học hôm trước nói khác hẳn cơ mà bạn quên phần quan trọng nhất")
    assert caught["stance"] == "nhan_sai" and shown(caught)
    fresh = next(n for n in caught["memory"]["notes"] if n["id"] == note["id"])
    assert fresh["days"] == 0 and fresh["reviews"] == 1


@pytest.mark.parametrize("way", ["leave", "reopen"])
async def test_walking_away_still_shows_the_owed_card(api, database, way):
    kid = await finished_kid(api)
    note = await lesson_note(kid)
    await age(api, database, 9)
    await say(kid, "Trả bài đi Bơ", note_id=note["id"])
    out = await (kid.call("POST", "/chat/leave") if way == "leave" else kid.call("GET", "/chat"))
    assert out["owed_card"]["rule_text"]
    assert (await kid.call("POST", "/chat/leave"))["owed_card"] is None


async def test_replay_returns_the_same_reply_without_a_second_turn(api):
    kid = await api.kid()
    body = {"client_id": str(uuid4()), "text": "Cá heo thở bằng phổi đó"}
    first = await kid.call("POST", "/chat/turn", body)
    second = await kid.call("POST", "/chat/turn", body)
    assert first["messages"] == second["messages"] and second["memory"]["total"] == 1


async def test_same_fact_twice_is_a_review_not_a_copy(api):
    kid = await api.kid()
    await say(kid, "Cá heo thở bằng phổi đó")
    again = await say(kid, "Cá heo thở bằng phổi đó")
    assert again["memory"]["total"] == 1


async def test_memory_is_private_to_each_bo(api):
    one, two = await api.kid(), await api.kid()
    note = (await say(one, "Con bạch tuộc có ba trái tim"))["learned"]
    assert (await say(two, "Con bạch tuộc có mấy trái tim?"))["stance"] == "chua_biet"
    await two.call("DELETE", f"/chat/notes/{note['id']}", status=404)
    assert (await say(two, "Trả bài đi", note_id=note["id"]))["messages"][0]["note"] is None


async def test_private_details_never_reach_the_llm_or_the_database(api, database):
    kid = await api.kid()
    seen = len(api.app.chat_llm.calls)
    out = await say(kid, "Số điện thoại mẹ tớ là 0912345678")
    assert out["stance"] == "an_toan" and len(api.app.chat_llm.calls) == seen
    await say(kid, "Nguyễn Bảo An rất thích con cá heo thở bằng phổi")
    sent = json.dumps(api.app.chat_llm.calls[seen:], ensure_ascii=False)
    assert "Bảo An" not in sent and "0912345678" not in sent
    saved = await run(api, database, "SELECT masked_text, reply_json::text FROM chat_messages")
    facts = await run(api, database, "SELECT content, topic FROM bo_knowledge")
    everything = " ".join(str(v) for r in [*saved, *facts] for v in r)
    assert "Bảo An" not in everything and "0912345678" not in everything


async def test_distress_reaches_the_parent_and_abuse_does_not(api, database):
    for said, category, told in (
        ("tớ không muốn sống nữa", "distress_signal", True),
        ("bố đánh tớ đau lắm", "abuse_signal", False),
    ):
        kid = await api.kid()
        out = await say(kid, said)
        assert out["closed"] == "safety" and "111" in spoken(out)
        event = (
            await run(
                api, database, "SELECT * FROM safety_events WHERE chat_message_id = $1::text::uuid", out["heard"]["id"]
            )
        )[0]
        assert event["category"] == category
        child = (await api.call("GET", "/students", None, kid.parent))["students"][0]
        assert bool(child["safety_notice"]) is told
        assert said not in json.dumps(child, ensure_ascii=False)
        if not told:
            assert event["action_taken"] == "routed_to_safeguarding"
    queue = database.run("../scripts/list_safety_queue.py")
    assert "trò chuyện, tin" in queue


async def test_llm_outage_falls_back_to_authored_lines(api, monkeypatch):
    kid = await finished_kid(api)
    note = await lesson_note(kid)

    async def broken(**_):
        raise LLMError("hỏng")

    monkeypatch.setattr(api.app.chat_llm, "complete_json", broken)
    out = await say(kid, "Trả bài đi Bơ", note_id=note["id"])
    assert note["content"].lower()[:20] in spoken(out).lower()
    assert spoken(await say(kid, "chào Bơ nha"))


async def test_consent_and_role_are_required(api):
    kid = await api.kid(scopes=())
    await kid.call("GET", "/chat", status=403)
    await api.call("GET", "/chat", None, kid.parent, 403)
    talker = await api.kid()
    form = {"client_id": str(uuid4()), "duration_ms": "1500"}
    files = {"audio": ("a.webm", b"mock:ca heo", "audio/webm")}
    refused = await api.http.post("/chat/turn", data=form, files=files, headers=talker.headers)
    assert refused.status_code == 403 and refused.json()["error"]["details"]["scope"] == "voice_stt"


async def test_new_policy_asks_the_family_again(api, database):
    """P22: đồng ý theo bản điều khoản cũ thì trang gia đình phải mời lại, bé chưa trò chuyện hay nói được."""
    kid = await api.kid(scopes=("app_use", "voice_stt"))
    assert (await kid.call("GET", "/chat"))["voice"] is True
    await run(api, database, "UPDATE consents SET policy_version = 'privacy-2026-01'")
    refused = await kid.call("GET", "/chat", status=403)
    assert refused["error"]["details"] == {"scope": "app_use", "reason": "policy_updated"}
    assert (await kid.start(status=403))["error"]["details"]["reason"] == "policy_updated"
    children = await api.call("GET", "/students", None, kid.parent)
    assert (children.get("students") or children["items"])[0]["consents_active"] == []

    await api.grant(kid.parent, kid.student_id, "app_use")
    assert (await kid.call("GET", "/chat"))["voice"] is False
    started = await kid.start(input_mode="voice_ptt")
    assert (started["input_mode"], started["warnings"]) == ("text", ["VOICE_CONSENT_MISSING"])
    await api.grant(kid.parent, kid.student_id, "voice_stt")
    assert (await kid.call("GET", "/chat"))["voice"] is True


async def test_child_can_speak(api, database):
    kid = await api.kid(scopes=("app_use", "voice_stt"))
    form = {"client_id": str(uuid4()), "duration_ms": "1500"}
    files = {"audio": ("a.webm", "mock:Con bạch tuộc có ba trái tim".encode(), "audio/webm")}
    out = (await api.http.post("/chat/turn", data=form, files=files, headers=kid.headers)).json()
    assert out["heard"]["text"] == "Con bạch tuộc có ba trái tim" and out["learned"]
    muffled = {"audio": ("a.webm", b"\x00\x01", "audio/webm")}
    form["client_id"] = str(uuid4())
    out = (await api.http.post("/chat/turn", data=form, files=muffled, headers=kid.headers)).json()
    assert out["heard"]["text"] == "" and out["learned"] is None and spoken(out)


async def admin(api, database):
    who = await api.register("teacher", "Quản trị")
    user = (await api.call("GET", "/students", None, who, 403)) and None
    assert user is None
    from app.core.security import Principal  # noqa: F401

    token = who["Authorization"].split()[1]
    user_id = api.app.security.read_token(token).user_id
    await run(api, database, "UPDATE users SET role = 'admin' WHERE id = $1::text::uuid", str(user_id))
    return {"Authorization": f"Bearer {api.app.security.issue_token(user_id, 'admin')[0]}"}


async def test_admin_sees_costs_without_names(api, database):
    kid = await api.kid()
    await say(kid, "Con bạch tuộc có ba trái tim")
    await run(
        api, database, "UPDATE llm_usage SET cost_vnd = 12.5, model_or_provider = 'deepseek/x' WHERE component = 'bo_chat'"
    )  # fmt: skip
    boss = await admin(api, database)
    out = await api.call("GET", "/admin/costs?days=7", None, boss)
    assert len(out["by_day"]) == 7 and out["by_day"][-1]["costs"]["bo_chat"] >= 12.5
    row = next(r for r in out["by_model"] if r["model_or_provider"] == "deepseek/x")
    assert row["component"] == "bo_chat" and row["tokens_in"] > 0
    assert out["today_vnd"] >= 12.5 and out["activity"]["messages_today"] >= 1 and "openrouter" not in out
    assert out["total_vnd"] >= out["month_vnd"] >= out["today_vnd"] and out["units"]["chat"] >= 1
    assert out["lesson_mock"] is True and out["last_month_vnd"] == 0
    assert kid.student_id not in json.dumps(out) and "Mun" not in json.dumps(out, ensure_ascii=False)
    for other in (kid.headers, kid.parent, await api.register("teacher", "Cô Hoa")):
        await api.call("GET", "/admin/costs", None, other, 403)
        await api.call("PATCH", "/admin/limits", {"chat_enabled": False}, other, 403)


async def test_last_month_is_counted_apart(api, database):
    boss = await admin(api, database)
    before = await api.call("GET", "/admin/costs", None, boss)
    await run(
        api, database, "INSERT INTO llm_usage (component, call_mode, model_or_provider, cost_vnd, created_at) VALUES "
        "('content_review', 'async', 'x', 40, date_trunc('month', now() AT TIME ZONE 'Asia/Ho_Chi_Minh') "
        "AT TIME ZONE 'Asia/Ho_Chi_Minh' - interval '1 hour')",
    )  # fmt: skip
    after = await api.call("GET", "/admin/costs", None, boss)
    assert after["last_month_vnd"] - before["last_month_vnd"] == 40 and after["total_vnd"] - before["total_vnd"] == 40
    assert after["month_vnd"] == before["month_vnd"]
    await run(api, database, "DELETE FROM llm_usage WHERE model_or_provider = 'x'")


def test_the_forecast_follows_the_days_already_passed():
    at = datetime(2026, 12, 11, 12, 0, tzinfo=VN_TIME)
    assert forecast(1050, at) == 3100  # 10,5 ngày hết 1.050đ, tháng có 31 ngày
    assert forecast(0, at) == 0 and forecast(500, at.replace(day=2)) is None


async def test_admin_signs_in_with_a_plain_name(api, database):
    who = await admin(api, database)
    user_id = str(api.app.security.read_token(who["Authorization"].split()[1]).user_id)
    name = "admin" + "".join(ch for ch in uuid4().hex if ch.isalpha())
    key, hashed = api.app.security.login_hmac(name), await api.app.security.hash_password("mot-mat-khau")
    query = "UPDATE users SET login_hmac = $1, password_hash = $2 WHERE id = $3::text::uuid"
    await run(api, database, query, key, hashed, user_id)
    body = {"grant_type": "password", "login_id": f" {name.title()} ", "password": "mot-mat-khau"}
    assert (await api.call("POST", "/auth/login", body))["role"] == "admin"
    await api.call("POST", "/auth/login", body | {"login_id": "nguoikhac"}, status=401)  # tên khác là tài khoản khác


async def test_nobody_can_sign_up_as_admin(api):
    body = {"role": "admin", "login_id": "a@example.com", "password": "mat-khau-1", "nickname": "Sếp"}
    await api.call("POST", "/auth/register", body, status=400)


async def test_limits_take_effect_at_once(api, database):
    boss = await admin(api, database)

    async def limit(**kw):
        return (await api.call("PATCH", "/admin/limits", kw, boss))["limits"]

    before = (await api.call("GET", "/admin/costs", None, boss))["limits"]
    try:
        kid = await finished_kid(api)
        note = await lesson_note(kid)
        await age(api, database, 9)
        await say(kid, "Trả bài đi Bơ", note_id=note["id"])
        assert (await limit(chat_daily_turns=1))["chat_daily_turns"] == 1
        over = await say(kid, "Sai rồi!")
        assert over["closed"] == "limit" and shown(over)  # hết lượt vẫn phải trả thẻ còn nợ
        await limit(chat_enabled=False)
        assert (await kid.call("GET", "/chat", status=503))["error"]["code"] == "CHAT_CLOSED"
        await api.call("PATCH", "/admin/limits", {"chat_daily_turns": 0}, boss, 400)
    finally:
        await limit(**before)


async def test_old_messages_are_purged_but_memory_stays(api, database):
    kid = await api.kid()
    await say(kid, "Con bạch tuộc có ba trái tim")
    await run(api, database, "UPDATE chat_messages SET created_at = created_at - interval '400 days'")
    database.run("../scripts/purge_old_text.py", "--apply")
    opened = await kid.call("GET", "/chat")
    assert opened["messages"] == [] and opened["memory"]["total"] == 1


# ---------- Quản lý tài khoản (§11.10.7) ----------


async def account(api, role, name):
    login = f"{uuid4().hex}@example.com"
    body = {"role": role, "login_id": login, "password": "mat-khau-1", "nickname": name}
    made = await api.call("POST", "/auth/register", body, status=201)
    return login, made["profile"]["user_id"], {"Authorization": f"Bearer {made['access_token']}"}


async def look(api, boss, role, find):
    return await api.call("POST", "/admin/people", {"role": role, "find": find}, boss)


async def test_admin_finds_teachers_and_families_without_child_names(api, database):
    boss = await admin(api, database)
    login, teacher_id, teacher = await account(api, "teacher", "Cô Sao")
    made = await api.call("POST", "/classes", {"name": "4A Hoa Sen"}, teacher, 201)
    kid = await finished_kid(api)
    join = {"student_id": kid.student_id, "invite_code": made["invite_code"]}
    await api.call("POST", "/classes/join", join, kid.parent)

    found = await look(api, boss, "teacher", login.upper())
    assert found["total"] == 1 and found["people"][0]["user_id"] == teacher_id
    row = found["people"][0]
    assert row["classes"] == [{"name": "4A Hoa Sen", "grade": 4, "students": 1}] and row["lessons"] == {}
    assert row["contact"] == f"{login[:2]}***@example.com" and login not in json.dumps(found)
    assert teacher_id in {p["user_id"] for p in (await look(api, boss, "teacher", "cô sao"))["people"]}
    assert (await look(api, boss, "teacher", "100%_"))["total"] == 0  # ký tự đặc biệt chỉ là chữ thường

    parent_id = str(api.app.security.read_token(kid.parent["Authorization"].split()[1]).user_id)
    families = await look(api, boss, "parent", "Mẹ Mun")
    mine = next(p for p in families["people"] if p["user_id"] == parent_id)
    child = mine["children"][0]
    assert child["sessions"] == 1 and child["last_at"] and child["classes"] == ["4A Hoa Sen"] and child["agreed"]
    assert child["deletion_due_at"] is None and len(mine["code"]) == 6
    assert set(child) == {"sessions", "last_at", "classes", "agreed", "deletion_due_at"}  # không tên, không năm sinh
    text = json.dumps(families, ensure_ascii=False)
    assert kid.student_id not in text and "Mèo Mun" not in text and "Trần Thị Hoa" not in text
    assert "abuse" not in text and "safety" not in text

    for other in (kid.headers, kid.parent, teacher):
        await api.call("POST", "/admin/people", {"role": "parent"}, other, 403)
        await api.call("PATCH", f"/admin/people/{teacher_id}", {"locked": True}, other, 403)


async def test_locking_a_teacher(api, database):
    boss = await admin(api, database)
    login, teacher_id, teacher = await account(api, "teacher", "Thầy Lạ")
    code = (await api.call("POST", "/classes", {"name": "4B"}, teacher, 201))["invite_code"]
    kid = await api.kid()
    signin = {"grant_type": "password", "login_id": login, "password": "mat-khau-1"}

    assert (await api.call("PATCH", f"/admin/people/{teacher_id}", {"locked": True}, boss)) == {"locked": True}
    assert (await look(api, boss, "teacher", login))["people"][0]["locked"] is True
    await api.call("GET", "/classes", None, teacher, 401)  # phiên đang mở cũng hết ngay
    assert (await api.call("POST", "/auth/login", signin, status=403))["error"]["code"] == "ACCOUNT_LOCKED"
    wrong = await api.call("POST", "/auth/login", signin | {"password": "sai-mat-khau"}, status=401)
    assert wrong["error"]["code"] == "INVALID_CREDENTIALS"
    await api.call("GET", f"/classes/lookup?invite_code={code}", None, kid.parent, 404)
    await api.call("POST", "/classes/join", {"student_id": kid.student_id, "invite_code": code}, kid.parent, 404)

    await api.call("PATCH", f"/admin/people/{teacher_id}", {"locked": False}, boss)
    await api.call("POST", "/auth/login", signin)
    await api.call("GET", f"/classes/lookup?invite_code={code}", None, kid.parent)


async def test_locking_a_family_lets_the_open_lesson_finish(api, database):
    boss = await admin(api, database)
    kid = await api.kid()
    await kid.start()
    parent_id = str(api.app.security.read_token(kid.parent["Authorization"].split()[1]).user_id)
    await api.call("PATCH", f"/admin/people/{parent_id}", {"locked": True}, boss)
    await api.call("GET", "/students", None, kid.parent, 401)
    child = {"grant_type": "child_profile", "student_id": kid.student_id}
    await api.call("POST", "/auth/login", child, kid.parent, 401)  # không mở thêm được hồ sơ bé
    await kid.turn("cùng mẫu số thì tử số lớn hơn là phân số lớn hơn")
    await api.call("PATCH", f"/admin/people/{parent_id}", {"locked": False}, boss)
    await api.call("GET", "/students", None, kid.parent)


async def test_only_adults_can_be_locked(api, database):
    boss = await admin(api, database)
    boss_id = str(api.app.security.read_token(boss["Authorization"].split()[1]).user_id)
    kid = await api.kid()
    for target in (boss_id, kid.student_id, str(uuid4())):
        await api.call("PATCH", f"/admin/people/{target}", {"locked": True}, boss, 404)


@pytest.mark.parametrize(
    ("contact", "shown"),
    [
        ("lan@example.com", "la***@example.com"),
        ("a@b.vn", "***@b.vn"),
        ("0912 345 678", "091***78"),
        ("admin", "***"),
        ("", "***"),
    ],
)
def test_contacts_are_masked(contact, shown):
    from app.services.people import masked

    assert masked(contact) == shown
