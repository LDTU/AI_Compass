"""Radar chỗ hay nhầm (§11.8.1, §11.8.4): bé nhầm ở phần nào, nhầm kiểu gì, đã sửa được chưa.

Chỉ trích lời bé khi chính code kiểm ra câu đó sai (phép tính sai, hoặc cách lắp thẻ đã được chốt là sai). Phần do LLM
đoán là sai thì chỉ nêu câu soạn sẵn, vì trích nhầm một câu đúng của con còn tệ hơn không trích."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.evidence import math_updates, tile_update
from app.engine.math_check import extract_claims
from app.engine.types import CORRECT, WRONG, Concept, MemoryUpdate, status_of
from app.models import ClassMember, Consent, LearningSession, Report, SafetyEvent, SchoolClass, Turn
from app.services.state import Snapshot

TAUGHT_IN = ("WARMUP", "TEACHING")
SMALL_GROUP = 3
CLASS_DAYS = 30


def proven_mistakes(concept: Concept, turn: Turn) -> list[MemoryUpdate]:
    """Điều sai trong một lượt của bé mà code tự kiểm được. Lượt lắp thẻ thì xét cách lắp."""
    done = turn.widget_payload_json or {}
    if turn.input_mode == "tiles":
        ku = next((k for k in concept.kus if k.code == done.get("ku") and k.rule_builder), None)
        fits = ku and any(o["pick"] == done.get("pick") for o in ku.rule_builder["outcomes"])
        found = [tile_update(concept, ku, done["pick"], turn.seq)] if ku and fits else []
    elif done:  # tô hình, chọn một trong hai, chấm vở: không phải lời dạy
        return []
    else:
        found = math_updates(concept, extract_claims(turn.masked_text or ""), turn.masked_text, turn.seq)
    return [u for u in found if u.status == WRONG]


def build_radar(snap: Snapshot, turns: Iterable[Turn], private: Collection[UUID] = ()) -> list[dict[str, Any]]:
    """`private`: lượt có tín hiệu an toàn, không trích dù trong đó có phép tính sai."""
    latest: dict[UUID, tuple[MemoryUpdate, Turn]] = {}
    for turn in sorted(turns, key=lambda t: t.seq):
        if turn.speaker != "kid" or turn.turn_kind not in TAUGHT_IN or turn.pii_blocked or turn.id in private:
            continue
        for u in proven_mistakes(snap.concept, turn):
            latest[u.ku_id] = (u, turn)

    out = []
    for concept in filter(None, (snap.concept, snap.review_concept)):
        for ku in concept.kus:
            status = status_of(snap.session_memory, ku.id)
            proof, turn = latest.get(ku.id, (None, None))
            if proof is None and status != WRONG:
                continue
            misc = proof.misconception_id if proof else snap.session_memory[ku.id].misconception_id
            rung = snap.support.ladder.get(ku.id)
            out.append(
                {
                    "title": ku.title,
                    # Câu Bơ nói sai (`fake_fact`) là lời của Bơ, không gán cho bé
                    "heard": next(
                        (m.statement for m in concept.misconceptions if m.id == misc and m.type != "fake_fact"), None
                    ),
                    "quote": turn.masked_text if turn else None,
                    "by_tiles": bool(turn and turn.input_mode == "tiles"),
                    "truth": next((c.rule_text for c in concept.cards if c.ku_id == ku.id), None),
                    "fixed": status == CORRECT,
                    "learn_together": bool(rung and rung.tier == 3),
                }
            )
    return out


async def session_radar(db: AsyncSession, snap: Snapshot) -> list[dict[str, Any]]:
    sid = snap.session.id
    turns = await db.scalars(select(Turn).where(Turn.session_id == sid, Turn.speaker == "kid"))
    private = await db.scalars(select(SafetyEvent.turn_id).where(SafetyEvent.session_id == sid))
    return build_radar(snap, turns, set(private))


# ---------- Cả lớp, cho giáo viên ----------


async def class_radar(db: AsyncSession, school_class: SchoolClass, now: datetime) -> dict[str, Any]:
    """Đếm theo lớp, không tên và không lời của em nào. Nhóm dưới 3 em thì không hiện số, vì có thể đoán ra là ai."""
    members = set(await db.scalars(select(ClassMember.student_id).where(ClassMember.class_id == school_class.id)))
    rows = await db.execute(
        select(Report.student_id, Report.content_json)
        .join(LearningSession, LearningSession.id == Report.session_id)
        .where(
            Report.student_id.in_(members),
            Report.status.in_(["ready", "partial"]),
            LearningSession.is_demo.is_(False),
            LearningSession.started_at >= now - timedelta(days=CLASS_DAYS),
            Report.student_id.in_(
                select(Consent.student_id).where(
                    Consent.scope == "teacher_csv_share",
                    Consent.recipient_teacher_id == school_class.teacher_id,
                    Consent.revoked_at.is_(None),
                    Consent.child_assent_revoked_at.is_(None),
                )
            ),
        )
        .order_by(LearningSession.started_at)
    )
    learned: dict[str, set[UUID]] = defaultdict(set)
    names: dict[str, str] = {}
    mixed: dict[tuple[str, str], dict[UUID, dict[str, Any]]] = defaultdict(dict)
    for student, content in rows:
        code = content["concept"]["code"]
        learned[code].add(student)
        names[code] = content["concept"]["name"]
        for r in content.get("radar", []):
            mixed[code, r["title"]][student] = r  # buổi mới nhất của em đó
    lessons = []
    for code, students in learned.items():
        parts = [_part(title, by) for (c, title), by in mixed.items() if c == code and len(by) >= SMALL_GROUP]
        parts.sort(key=lambda p: (-p["students"], p["title"]))
        enough = len(students) >= SMALL_GROUP
        hidden = sum(c == code and len(by) < SMALL_GROUP for (c, _), by in mixed.items())
        lessons.append(
            {
                "code": code,
                "name": names[code],
                "students": len(students) if enough else None,
                "parts": parts if enough else [],
                "has_small_groups": enough and hidden > 0,
            }
        )
    lessons.sort(key=lambda x: (-(x["students"] or 0), x["name"]))
    shared = set().union(*learned.values()) if learned else set()
    return {
        "class_name": school_class.name,
        "days": CLASS_DAYS,
        "small_group": SMALL_GROUP,
        "members": len(members),
        "students": len(shared) if len(shared) >= SMALL_GROUP else None,
        "lessons": lessons,
    }


def _part(title: str, by_student: dict[UUID, dict[str, Any]]) -> dict[str, Any]:
    def count(n: int) -> int | None:
        return n if n == 0 or n >= SMALL_GROUP else None

    rows = list(by_student.values())
    common = Counter(r["heard"] for r in rows if r["heard"]).most_common(1)
    return {
        "title": title,
        "students": len(rows),
        "still_mixed": count(sum(not r["fixed"] for r in rows)),
        "heard": common[0][0] if common and common[0][1] >= SMALL_GROUP else None,
        "truth": rows[-1]["truth"],
    }
