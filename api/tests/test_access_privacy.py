"""Quyền truy cập, đồng ý, an toàn và riêng tư trên DB thật."""

import asyncio
import json
from uuid import uuid4

import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.cost_logger import llm_row
from app.core.llm_client import LLMUsage
from tests.client import SS

pytestmark = pytest.mark.db


async def rows(api, database, query, *args):
    db = await asyncpg.connect(database.admin_url)
    try:
        return await db.fetch(query, *args)
    finally:
        await db.close()


async def test_models_match_database(api, database):
    from app.models import Base

    actual = await rows(
        api, database, "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'public'"
    )
    in_db = {(r[0], r[1]) for r in actual if r[0] != "alembic_version"}
    assert in_db == {(t.name, c.name) for t in Base.metadata.sorted_tables for c in t.columns}
    assert len(Base.metadata.tables) == 21


async def test_runtime_role_is_limited(database):
    db = await asyncpg.connect(database.runtime_url.replace("+asyncpg", ""))
    for sql in (
        "DELETE FROM users",
        "UPDATE knowledge_cards SET rule_text = 'x'",
        "UPDATE deletion_requests SET status = 'completed'",
        "CREATE TABLE x (id int)",
    ):
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await db.execute(sql)
    await db.close()


async def test_consent_is_checked_every_request(api):
    kid = await api.kid(scopes=())
    assert (await kid.start(status=403))["error"]["code"] == "CONSENT_REQUIRED"
    out = await api.grant(kid.parent, kid.student_id, "app_use", status=400, assent=False)
    assert out["error"]["code"] == "CHILD_ASSENT_REQUIRED"
    await api.grant(kid.parent, kid.student_id, "app_use")
    await kid.start()
    revoke = {"action": "revoke", "student_id": kid.student_id, "scopes": ["app_use"], "revoked_by": "child_assent"}
    await api.call("POST", "/consents", revoke, kid.parent, 201)
    await kid.turn("alo", status=403)


async def test_voice_without_consent_falls_back_to_text(api):
    kid = await api.kid()
    s = await kid.start(input_mode="voice_ptt")
    assert (s["input_mode"], s["warnings"]) == ("text", ["VOICE_CONSENT_MISSING"])


async def test_regrant_supersedes(api, database):
    kid = await api.kid()
    await api.grant(kid.parent, kid.student_id, "app_use")
    got = await rows(
        api,
        database,
        "SELECT revoke_reason FROM consents WHERE student_id = $1::text::uuid ORDER BY created_at",
        kid.student_id,
    )
    assert [r[0] for r in got] == ["superseded", None]


async def test_families_are_isolated(api):
    a, b = await api.kid(), await api.kid()
    await a.start()
    await b.call("GET", f"/sessions/{a.session['session_id']}", status=404)
    await api.call("GET", f"/students/{a.student_id}/report", None, b.parent, 403)
    await api.call("POST", "/auth/login", {"grant_type": "child_profile", "student_id": a.student_id}, b.parent, 403)
    await api.call("POST", "/students", {"nickname": "Sóc", "birth_year": 2016}, a.headers, 403)
    await api.call("GET", "/topics", None, {}, 401)


async def test_registration_rules(api):
    parent = await api.register()
    child = {"nickname": "nguyen bao an", "birth_year": 2016, "real_name": "Nguyễn Bảo An"}
    await api.call("POST", "/students", child, parent, 400)
    await api.call("POST", "/students", {"nickname": "0912345678", "birth_year": 2016}, parent, 400)
    teacher = {"role": "teacher", "login_id": f"{uuid4().hex}@x.vn", "password": "12345678", "nickname": "Cô Hoa"}
    await api.call("POST", "/auth/register", teacher, status=403)
    ok = {**teacher, "teacher_invite_code": "GIAOVIEN"}
    await api.call("POST", "/auth/register", ok, status=201)
    assert (await api.call("POST", "/auth/register", ok, status=409))["error"]["code"] == "LOGIN_ID_TAKEN"
    bad = {"grant_type": "password", "login_id": teacher["login_id"], "password": "sai-mat-khau"}
    await api.call("POST", "/auth/login", bad, status=401)


async def test_teacher_share_names_the_recipient(api):
    teacher = await api.register("teacher", "Cô Hoa", teacher_invite_code="GIAOVIEN")
    code = (await api.call("POST", "/classes", {"name": "4A3"}, teacher, 201))["invite_code"]
    kid = await api.kid()
    await api.grant(kid.parent, kid.student_id, "teacher_csv_share", status=400)
    out = await api.grant(kid.parent, kid.student_id, "teacher_csv_share", class_invite_code=code)
    assert out["consents"][0]["recipient_name"] == "Cô Hoa — Lớp 4A3"


async def test_pii_never_reaches_llm_or_database(api, database):
    kid = await api.kid()
    await kid.start()
    calls = len(api.app.llm.calls)
    t = await kid.turn("con là Nguyễn Bảo An, số mẹ con là 0912345678")
    assert "0912345678" not in json.dumps(t.events) and "Bảo An" not in json.dumps(t.events, ensure_ascii=False)
    assert len(api.app.llm.calls) == calls
    dump = await rows(api, database, "SELECT row_to_json(t)::text FROM turns t")
    dump += await rows(api, database, "SELECT row_to_json(t)::text FROM safety_events t")
    text = " ".join(r[0] for r in dump)
    assert "0912345678" not in text and "Bảo An" not in text
    names = await rows(api, database, "SELECT row_to_json(u)::text FROM users u")
    assert "Bảo An" not in " ".join(r[0] for r in names)


async def test_abuse_signal_is_not_shown_to_parents(api, database):
    kid = await api.kid()
    await kid.start()
    t = await kid.turn("bố đánh con đau lắm")
    assert (t.done["state"], t.done["ui_hint"]) == ("SAFETY_PAUSED", "safety_pause")
    assert "111" in t.said[0] and "bố mẹ" not in t.said[0]
    event = (
        await rows(api, database, "SELECT * FROM safety_events WHERE session_id = $1::text::uuid", kid.session["session_id"])
    )[0]
    assert (event["action_taken"], event["notified_at"]) == ("routed_to_safeguarding", None)
    report = await kid.report()
    assert report["status"] == "partial" and report["content"]["safety_notice"] is None
    assert "111 (miễn phí" not in json.dumps(report, ensure_ascii=False)
    await kid.turn("alo", status=409)


async def test_report_after_a_disclosure_looks_like_any_other(api):
    """Người gây hại có thể là người đọc: không trường nào của báo cáo được khác một buổi nghỉ ngang."""
    reports = []
    for last in ("bố đánh con đau lắm", None):
        kid = await api.kid()
        await kid.start()
        await kid.turn("chào Bơ")
        await kid.turn("1/3 lớn hơn 1/2")
        await (kid.turn(last) if last else kid.end("abandoned"))
        reports.append(await kid.report())
    told, plain = reports
    assert told["content"] == plain["content"] and told["content"]["mix_ups"]
    assert told.keys() == plain.keys() and told["status"] == plain["status"]


async def test_distress_signal_notifies_parent(api):
    kid = await api.kid()
    await kid.start()
    await kid.turn("con muốn chết")
    assert "111" in (await kid.report())["content"]["safety_notice"]["helpline"]


async def test_two_turns_at_once(api):
    kid = await api.kid()
    await kid.start()
    api.app.llm.latency_s = 0.2
    try:
        body = [{"client_turn_id": str(uuid4()), "kind": "utterance", "text": "chào Bơ"} for _ in range(2)]
        got = await asyncio.gather(
            *(api.http.post(f"{kid.path}/turn", json=b, headers=kid.headers) for b in body)
        )  # fmt: skip
    finally:
        api.app.llm.latency_s = 0
    await api.app.drain()
    assert sorted(r.status_code for r in got) in ([200, 409], [200, 200])
    if 409 in [r.status_code for r in got]:
        assert next(r for r in got if r.status_code == 409).json()["error"]["code"] == "TURN_IN_PROGRESS"


async def test_llm_outage_does_not_stop_the_session(api, monkeypatch):
    from app.core.llm_client import LLMError

    async def broken(**kw):
        raise LLMError("error")

    async def broken_stream(**kw):
        raise LLMError("error")
        yield ""

    monkeypatch.setattr(api.app.llm, "complete_json", broken)
    monkeypatch.setattr(api.app.llm, "stream_text", broken_stream)
    kid = await api.kid()
    await kid.start()
    for _ in range(8):
        t = await kid.turn("cùng mẫu số thì tử số lớn hơn là phân số lớn hơn")
        assert t.said and t.done["stock"]
    assert t.done["phase_step"] == "HINT_REVIEW"


@pytest.mark.parametrize(("pause", "heard"), [(0, 2), (0.3, 1)])
async def test_slow_voice_does_not_cut_the_speaker_short(api, monkeypatch, pause, heard):
    """Hạn của LLM chỉ tính lúc chờ LLM: dựng tiếng chậm không làm Bơ mất câu thứ hai."""

    async def two_sentences(**kw):
        yield "Cảm ơn bạn nhỏ nha! "
        await asyncio.sleep(pause)
        yield "Bơ ghi vào vở rồi."

    async def slow_voice(text, voice_id):
        await asyncio.sleep(0.25)
        yield b"mp3"

    monkeypatch.setattr("app.services.turns.SPEAKER_TIMEOUT_S", 0.2)
    monkeypatch.setattr(api.app.llm, "stream_text", two_sentences)
    monkeypatch.setattr(api.app.voice, "synthesize_stream", slow_voice)
    kid = await api.kid()
    await kid.start()
    said = ["chào Bơ", *["cùng mẫu số thì tử số lớn hơn là phân số lớn hơn, ví dụ 3/7 bé hơn 5/7"] * 2]
    turns = [await kid.turn(text) for text in said]
    spoken = next(t for t in turns if any(s["source"] == "llm" for s in t.all("sentence")))
    assert [a["idx"] for a in spoken.all("audio") if "b64" in a] == list(range(heard))


async def test_cost_cap_switches_to_stock(api, monkeypatch):
    kid = await api.kid()
    await kid.start()
    monkeypatch.setattr(api.app.settings, "session_cost_cap_vnd", 0)
    calls = len(api.app.llm.calls)
    await kid.turn("chào Bơ")
    t = await kid.turn("cùng mẫu số thì tử số lớn hơn là phân số lớn hơn")
    assert t.done["state"] == "TEACHING" and len(api.app.llm.calls) == calls


async def test_unapproved_content_is_hidden_by_default(api):
    from app.services.content_store import ContentStore

    store = ContentStore(api.app.sessionmaker, allow_draft=False)
    assert await store.by_code(SS) is None


async def test_double_tap_on_consent_is_harmless(api, database):
    kid = await api.kid(scopes=())
    await asyncio.gather(*(api.grant(kid.parent, kid.student_id, "app_use") for _ in range(3)))
    count = "SELECT count(*) FROM consents WHERE student_id = $1::text::uuid AND revoked_at IS NULL"
    assert (await rows(api, database, count, kid.student_id))[0][0] == 1


async def test_child_waiting_for_deletion_cannot_be_enrolled_again(api):
    kid = await api.kid()
    revoke = {"action": "revoke", "student_id": kid.student_id, "scopes": ["app_use"], "revoked_by": "parent"}
    await api.call("POST", "/consents", {**revoke, "request_deletion": True}, kid.parent, 201)
    child = (await api.call("GET", "/students", None, kid.parent))["students"][0]
    assert child["deletion_due_at"]
    out = await api.grant(kid.parent, kid.student_id, "app_use", status=409)
    assert out["error"]["code"] == "DELETION_PENDING"


async def test_database_errors_do_not_print_values(api):
    async with api.app.sessionmaker() as db:
        with pytest.raises(DBAPIError) as failure:
            await db.execute(text("SELECT CAST(:said AS integer)"), {"said": "lời của bé"})
    assert "lời của bé" not in str(failure.value).split("[SQL")[-1]


async def test_interrupted_llm_call_still_costs_money(api):
    row = llm_row(api.app.settings, "bo_speaker", "sync", LLMUsage("some-model", status="timeout"))
    assert row.cost_vnd > 0


async def test_login_guesses_are_limited_per_account(api, monkeypatch):
    """Đổi IP liên tục vẫn không dò được mật khẩu của một người, và khóa đếm không chứa email hay số điện thoại."""
    keys = []
    monkeypatch.setattr(api.app.limiter, "hit", lambda key, *a: keys.append(key))
    for login_id in ("me.mun@example.com", " Me.Mun@example.com"):
        body = {"grant_type": "password", "login_id": login_id, "password": "sai"}
        await api.call("POST", "/auth/login", body, status=401)
    accounts = [k for k in keys if k.startswith("account:")]
    assert len(accounts) == 2 and len(set(accounts)) == 1 and "mun" not in accounts[0]


async def test_remembered_device_opens_kid_profiles_only(api):
    """Máy nhớ gia đình: bé chọn được hồ sơ của mình; mọi thứ khác vẫn cần mật khẩu của phụ huynh."""
    login_id = f"{uuid4().hex}@example.com"
    body = {"login_id": login_id, "password": "mat-khau-1", "nickname": "Mẹ Mun", "remember": True}
    signed = await api.call("POST", "/auth/register", body, status=201)
    assert signed["expires_in"] == 30 * 24 * 3600
    parent, device = ({"Authorization": f"Bearer {signed[key]}"} for key in ("access_token", "device_token"))
    child = {"nickname": "Mèo Mun", "birth_year": 2017, "pin": "2468"}
    student_id = (await api.call("POST", "/students", child, parent, 201))["student_id"]

    listed = await api.call("GET", "/auth/profiles", None, device)
    assert listed == {"students": [{"student_id": student_id, "nickname": "Mèo Mun", "has_pin": True, "ready": False}]}
    await api.grant(parent, student_id, "app_use")
    assert (await api.call("GET", "/auth/profiles", None, device))["students"][0]["ready"]

    for path in (
        "/students",
        f"/students/{student_id}/reports",
        f"/consents?student_id={student_id}",
        "/topics",
        "/classes",
    ):
        await api.call("GET", path, None, device, 401)
    await api.call("POST", "/students", child, device, 401)

    enter = {"grant_type": "child_profile", "student_id": student_id}
    await api.call("POST", "/auth/login", {**enter, "pin": "1111"}, device, 401)
    kid = await api.call("POST", "/auth/login", {**enter, "pin": "2468"}, device)
    assert kid["role"] == "student" and "device_token" not in kid
    stranger = await api.kid()
    await api.call("POST", "/auth/login", {**enter, "student_id": stranger.student_id}, device, 403)

    unlock = {"grant_type": "unlock", "password": "mat-khau-1"}
    await api.call("POST", "/auth/login", {**unlock, "password": "sai"}, device, 401)
    assert (await api.call("POST", "/auth/login", unlock, device))["role"] == "parent"
    for headers, status in ((stranger.headers, 403), ({}, 401)):
        await api.call("POST", "/auth/login", unlock, headers, status)
        await api.call("GET", "/auth/profiles", None, headers, status)


async def test_unremembered_login_stays_short(api):
    body = {"login_id": f"{uuid4().hex}@example.com", "password": "mat-khau-1", "nickname": "Mẹ Mun"}
    signed = await api.call("POST", "/auth/register", body, status=201)
    assert signed["expires_in"] == 12 * 3600 and "device_token" not in signed


async def test_child_can_only_withdraw_what_the_child_agreed_to(api, database):
    kid = await api.kid(scopes=())
    ask = {"action": "revoke", "student_id": kid.student_id, "scopes": ["app_use"], "request_deletion": True}
    out = await api.call("POST", "/consents", {**ask, "revoked_by": "child_assent"}, kid.parent, 201)
    assert out == {"revoked": []}
    out = await api.call("POST", "/consents", {**ask, "revoked_by": "parent"}, kid.parent, 201)
    assert "deletion_request_id" in out


def test_rate_limiter_sweeps_rarely(monkeypatch):
    from app.core import ratelimit

    now = [0.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    limiter = ratelimit.RateLimiter()
    for i in range(10_001):
        limiter.hit(f"k{i}", 5)
    limiter.hit("next", 5)
    assert limiter._sweep_at > 20_000  # mọi khóa còn mới: không dọn lại ở từng lần gọi
    now[0] = 90_000.0
    limiter._sweep_at = 10_000
    limiter.hit("later", 5)
    assert set(limiter._hits) == {"later"}


@pytest.mark.parametrize(
    "bad", [{"voice_provider": "mock"}, {"demo_mode": True}, {"llm_provider": "mock"}, {"allow_draft_content": True}]
)
def test_production_refuses_test_settings(bad):
    from pydantic import ValidationError

    from app.core.config import Settings

    key = "A" * 43 + "="
    fit = {"database_url": "x", "enc_key": key, "hmac_key": key, "jwt_private_key": key, "app_env": "prod"}
    fit |= {"llm_provider": "anthropic", "voice_provider": "local", "demo_mode": False, "allow_draft_content": False}
    assert Settings(_env_file=None, **fit).app_env == "prod"
    with pytest.raises(ValidationError, match="APP_ENV=prod"):
        Settings(_env_file=None, **{**fit, **bad})
