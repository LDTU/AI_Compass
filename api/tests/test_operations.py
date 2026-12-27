"""Script vận hành trên DB thật: CSV theo đồng ý, xóa dữ liệu, dọn phiên."""

import csv
import io
from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest

from app.voice import VoiceError
from tests.test_access_privacy import rows
from tests.test_session_flow import finish_quiz, to_quiz

pytestmark = pytest.mark.db


async def finished_kid(api, code=None):
    kid = await api.kid()
    if code:
        await api.call("POST", "/classes/join", {"student_id": kid.student_id, "invite_code": code}, kid.parent)
    await finish_quiz(kid, await to_quiz(kid))
    await kid.end()
    return kid


async def test_csv_contains_only_consented_children(api, database):
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from app.reporting.csv_export import COLUMNS, export

    teacher = await api.register("teacher", "Cô Hoa", teacher_invite_code="GIAOVIEN")
    made = await api.call("POST", "/classes", {"name": "4A3"}, teacher, 201)
    yes = await finished_kid(api, made["invite_code"])
    await finished_kid(api, made["invite_code"])
    await api.grant(yes.parent, yes.student_id, "teacher_csv_share", class_invite_code=made["invite_code"])

    engine = create_async_engine(database.owner_url)
    today = date.today()
    span = (made["class_id"], today - timedelta(days=1), today + timedelta(days=1))
    async with AsyncSession(engine) as db:
        text, included, excluded = await export(db, *span)
        summary, *_ = await export(db, *span, view="class_summary")
    await engine.dispose()
    assert (included, excluded) == (1, 1)
    lines = list(csv.reader(io.StringIO(text.removeprefix("\ufeff"))))
    assert "không phải điểm số" in lines[0][0] and lines[1] == COLUMNS and len(lines) == 3
    assert lines[2][1] == "Mèo Mun" and "Bảo An" not in text
    assert all(row[2] == "<3" for row in csv.reader(io.StringIO(summary)) if row[0] == "4A3")


async def test_deletion_removes_everything_about_the_child(api, database):
    kid = await finished_kid(api)
    body = {"action": "revoke", "student_id": kid.student_id, "scopes": ["app_use"], "request_deletion": True}
    out = await api.call("POST", "/consents", body, kid.parent, 201)
    assert out["deletion_request_id"]
    preview = database.run("../scripts/process_deletions.py")
    assert "xem trước" in preview
    count = "SELECT count(*) FROM {} WHERE student_id = $1::text::uuid"
    assert (await rows(api, database, count.format("sessions"), kid.student_id))[0][0] == 1
    database.run("../scripts/process_deletions.py", "--apply")
    for table in ("sessions", "reports", "consents", "families", "ai_students"):
        assert (await rows(api, database, count.format(table), kid.student_id))[0][0] == 0
    left = await rows(
        api, database, "SELECT status FROM deletion_requests WHERE student_id = $1::text::uuid", kid.student_id
    )
    assert left[0][0] == "completed"  # còn vết kiểm toán, không còn dữ liệu của bé
    await kid.call("GET", kid.path, status=401)


async def test_sweeper_closes_abandoned_sessions(api, database):
    from app.jobs.post_session import sweep

    kid = await api.kid()
    await kid.start()
    sid = kid.session["session_id"]
    await rows(api, database, "UPDATE sessions SET started_at = now() - interval '3 hours' WHERE id = $1::text::uuid", sid)
    await sweep(api.app)
    got = await rows(api, database, "SELECT state, end_reason FROM sessions WHERE id = $1::text::uuid", sid)
    assert tuple(got[0]) == ("ABORTED", "idle_timeout")
    assert (await kid.report())["status"] == "partial"


async def test_reports_are_dated_and_sorted_by_when_the_child_studied(api, database):
    """Nghỉ giữa chừng rồi không quay lại: hôm sau báo cáo mới được viết, nhưng ngày ghi là ngày con học."""
    from app.jobs.post_session import sweep

    kid = await api.kid()
    await kid.start()
    paused = kid.session["session_id"]
    await kid.turn("chào Bơ")
    await kid.end("user_exit")
    move = """UPDATE sessions SET last_turn_at = now() - interval '26 hours', started_at = now() - interval '2 hours',
              resume_expires_at = now() - interval '2 hours' WHERE id = $1::text::uuid"""
    await rows(api, database, move, paused)
    await kid.start("khai-niem-phan-so", replace_paused=True)
    await kid.end("abandoned")
    await rows(api, database, "DELETE FROM reports WHERE session_id = $1::text::uuid", paused)
    await sweep(api.app)  # báo cáo của buổi hôm trước được viết sau cùng

    history = (await api.call("GET", f"/students/{kid.student_id}/reports", None, kid.parent))["reports"]
    assert [r["session_id"] for r in history] == [kid.session["session_id"], paused]
    assert history[1]["created_at"] > history[0]["created_at"]
    gap = datetime.fromisoformat(history[1]["created_at"]) - datetime.fromisoformat(history[1]["studied_at"])
    assert timedelta(hours=25) < gap < timedelta(hours=27)
    assert (await kid.report())["session_id"] == kid.session["session_id"]


async def test_sweeper_makes_no_report_for_demo_sessions(api, database):
    from app.jobs.post_session import sweep

    kid = await api.kid()
    await kid.start(demo=True)
    sid = kid.session["session_id"]
    await rows(api, database, "UPDATE sessions SET started_at = now() - interval '3 hours' WHERE id = $1::text::uuid", sid)
    for _ in range(2):
        await sweep(api.app)
    assert (await kid.snapshot())["state"] == "ABORTED"
    assert await rows(api, database, "SELECT id FROM reports WHERE session_id = $1::text::uuid", sid) == []


async def test_safety_queue_lists_no_child_text(api, database):
    kid = await api.kid()
    await kid.start()
    await kid.turn("bố đánh con đau lắm")
    text = database.run("../scripts/list_safety_queue.py")
    assert kid.session["session_id"] in text and "đau" not in text


async def test_old_text_is_purged_but_signals_stay(api, database):
    old, recent = await finished_kid(api), await finished_kid(api)
    old_id, recent_id = old.session["session_id"], recent.session["session_id"]
    await rows(api, database, "UPDATE sessions SET ended_at = now() - interval '400 days' WHERE id = $1::text::uuid", old_id)
    left = "SELECT count(*) FROM turns WHERE session_id = $1::text::uuid AND (masked_text, reply_json) IS DISTINCT FROM (NULL, NULL)"
    quotes = "SELECT count(evidence_quote), count(*) FROM student_memory_items WHERE last_session_id = $1::text::uuid"

    assert "xem trước" in database.run("../scripts/purge_old_text.py")
    assert (await rows(api, database, left, old_id))[0][0] > 0
    database.run("../scripts/purge_old_text.py", "--apply")
    assert (await rows(api, database, left, old_id))[0][0] == 0
    assert (await rows(api, database, left, recent_id))[0][0] > 0
    kept_quotes, signals = (await rows(api, database, quotes, old_id))[0]
    assert kept_quotes == 0 and signals > 0
    explained = "SELECT count(*) FROM quiz_attempts WHERE session_id = $1::text::uuid AND explanation_source = 'quote'"
    assert (await rows(api, database, explained, old_id))[0][0] == 0
    assert (await rows(api, database, explained, recent_id))[0][0] > 0
    reports = "SELECT content_json->'evidence_notes' FROM reports WHERE session_id = $1::text::uuid"
    assert (await rows(api, database, reports, old_id))[0][0] in ("[]", [])
    assert (await rows(api, database, reports, recent_id))[0][0] not in ("[]", [])


async def test_deletion_waits_while_a_safety_case_is_open(api, database):
    kid = await api.kid()
    await kid.start()
    await kid.turn("bố đánh con đau lắm")
    revoke = {"action": "revoke", "student_id": kid.student_id, "scopes": ["app_use"], "revoked_by": "parent"}
    out = await api.call("POST", "/consents", {**revoke, "request_deletion": True}, kid.parent, 201)
    alive = "SELECT count(*) FROM users WHERE id = $1::text::uuid"
    assert "GIỮ LẠI" in database.run("../scripts/process_deletions.py", "--apply")
    assert (await rows(api, database, alive, kid.student_id))[0][0] == 1
    database.run("../scripts/process_deletions.py", "--apply", "--release", out["deletion_request_id"])
    assert (await rows(api, database, alive, kid.student_id))[0][0] == 0


async def test_seeding_again_can_switch_an_old_version_back_on(api, database):
    await rows(api, database, "UPDATE topics SET is_active = false")
    assert "bật lại" in database.run("../scripts/seed_content.py", "--allow-draft")
    assert "không đổi" in database.run("../scripts/seed_content.py", "--allow-draft")


async def test_parent_account_can_be_deleted_after_the_children(api, database):
    login, script = f"{uuid4().hex}@example.com", "../scripts/process_deletions.py"
    parent = await api.register(login_id=login)
    child = {"nickname": "Thỏ", "birth_year": 2017}
    student_id = (await api.call("POST", "/students", child, parent, 201))["student_id"]
    with pytest.raises(AssertionError, match="Còn 1 hồ sơ con"):
        database.run(script, "--account", login, "--apply")
    await rows(api, database, "DELETE FROM users WHERE id = $1::text::uuid", student_id)
    assert "Sẽ xóa" in database.run(script, "--account", login)
    assert "Đã xóa" in database.run(script, "--account", login, "--apply")
    with pytest.raises(AssertionError, match="Không tìm thấy"):
        database.run(script, "--account", login)


async def test_text_of_an_open_safety_case_is_not_purged(api, database):
    kid = await api.kid()
    await kid.start()
    await kid.turn("bố đánh con đau lắm")
    session_id = kid.session["session_id"]
    await rows(
        api, database, "UPDATE sessions SET ended_at = now() - interval '400 days' WHERE id = $1::text::uuid", session_id
    )
    left = "SELECT count(masked_text) FROM turns WHERE session_id = $1::text::uuid AND speaker = 'kid'"
    database.run("../scripts/purge_old_text.py", "--apply")
    assert (await rows(api, database, left, session_id))[0][0] == 1
    done = "UPDATE safety_events SET review_status = 'reviewed_ok' WHERE session_id = $1::text::uuid"
    await rows(api, database, done, session_id)
    database.run("../scripts/purge_old_text.py", "--apply")
    assert (await rows(api, database, left, session_id))[0][0] == 0


async def test_parent_can_listen_to_the_report(api, database, monkeypatch):
    kid = await finished_kid(api)
    report = await kid.report()
    assert report["voice_note_available"] is False  # giọng giả lập không có tiếng
    path, read = f"/reports/{report['report_id']}/voice-note", []

    async def voice(text, voice_id):
        read.append(text)
        yield b"mp3"

    monkeypatch.setattr(api.app.voice, "name", "local")
    monkeypatch.setattr(api.app.voice, "synthesize_stream", voice)
    assert (await kid.report())["voice_note_available"] is True
    out = await api.http.post(path, json={}, headers=kid.parent)
    assert (out.status_code, out.content, out.headers["cache-control"]) == (200, b"mp3", "no-store")
    assert read[0].startswith("Chào bố mẹ của Mèo Mun!")

    async def broken(text, voice_id):
        raise VoiceError("unknown_word")
        yield

    monkeypatch.setattr(api.app.voice, "synthesize_stream", broken)
    assert (await api.http.post(path, json={}, headers=kid.parent)).status_code == 503
    assert (await api.http.post(path, json={}, headers=(await api.kid()).parent)).status_code in (403, 404)


async def test_a_report_with_an_urgent_note_is_read_by_eye_not_by_ear(api, monkeypatch):
    kid = await api.kid()
    await kid.start()
    await kid.turn("con không muốn sống nữa")
    monkeypatch.setattr(api.app.voice, "name", "local")
    report = await kid.report()
    assert report["content"]["safety_notice"] and report["voice_note_available"] is False


async def test_a_report_still_being_written_is_listed(api, database):
    kid = await finished_kid(api)
    await rows(api, database, "UPDATE reports SET status = 'processing' WHERE student_id = $1::text::uuid", kid.student_id)
    listed = (await api.call("GET", f"/students/{kid.student_id}/reports", None, kid.parent))["reports"]
    assert [r["content"] for r in listed] == [None]
