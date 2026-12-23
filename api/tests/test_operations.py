"""Script vận hành trên DB thật: CSV theo đồng ý, xóa dữ liệu, dọn phiên."""

import csv
import io
from datetime import date, timedelta

import pytest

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
    reports = "SELECT content_json->'evidence_notes' FROM reports WHERE session_id = $1::text::uuid"
    assert (await rows(api, database, reports, old_id))[0][0] in ("[]", [])
    assert (await rows(api, database, reports, recent_id))[0][0] not in ("[]", [])
