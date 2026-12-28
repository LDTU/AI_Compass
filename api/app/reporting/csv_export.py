"""Bảng tiến độ cho giáo viên: file CSV (§11.8.3) và danh sách lớp trên trang giáo viên (§11.8.5). Chỉ gồm bé có đồng ý
`teacher_csv_share` cho đúng giáo viên này."""

from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.types import CORRECT
from app.models import (
    AiStudent,
    Challenge,
    ClassMember,
    ConceptRow,
    Consent,
    KnowledgeUnitRow,
    LearningSession,
    MemoryRow,
    MisconceptionRow,
    QuizAttempt,
    SchoolClass,
    User,
)

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
SMALL_GROUP = 3
COLUMNS = [
    "class_name", "student_nickname", "concept_code", "content_version", "core_ku_taught_correct", "core_ku_total",
    "practice_level", "ku_need_practice", "misconception_codes", "challenge_caught_level", "reinforce_status",
    "quiz_bo_correct", "quiz_total", "kid_verification_accurate_count", "kid_verification_total", "gate_timeout",
    "sessions_completed", "last_session_date",
]  # fmt: skip


async def sharing(db: AsyncSession, students: Collection[UUID], teachers: Collection[UUID]) -> set[tuple[UUID, UUID]]:
    """Các cặp (bé, giáo viên) mà cả bố mẹ và bé đang đồng ý chia sẻ tiến độ."""
    query = select(Consent.student_id, Consent.recipient_teacher_id).where(
        Consent.scope == "teacher_csv_share",
        Consent.recipient_teacher_id.in_(teachers),
        Consent.revoked_at.is_(None),
        Consent.child_assent_revoked_at.is_(None),
        Consent.student_id.in_(students),
    )
    return {(student, teacher) for student, teacher in await db.execute(query)}


async def class_members(db: AsyncSession, school_class: SchoolClass) -> tuple[set[UUID], set[UUID]]:
    """(cả lớp, các bé có đồng ý chia sẻ)."""
    members = set(await db.scalars(select(ClassMember.student_id).where(ClassMember.class_id == school_class.id)))
    return members, {student for student, _ in await sharing(db, members, {school_class.teacher_id})}


async def _finished(
    db: AsyncSession, students: Collection[UUID], *when: Any
) -> dict[tuple[UUID, UUID], list[LearningSession]]:
    """Các buổi đã học xong, gom theo (bé, bài)."""
    query = select(LearningSession).where(
        LearningSession.student_id.in_(students),
        LearningSession.end_reason == "completed",
        LearningSession.is_demo.is_(False),
        *when,
    )
    grouped = defaultdict(list)
    for s in await db.scalars(query.order_by(LearningSession.started_at)):
        grouped[(s.student_id, s.concept_id)].append(s)
    return grouped


async def progress(db: AsyncSession, school_class: SchoolClass) -> dict[UUID, list[dict[str, Any]]]:
    """Tiến độ từng bài của các bé đồng ý chia sẻ, bài học gần nhất đứng đầu. Không điểm số, không lời bé."""
    _, allowed = await class_members(db, school_class)
    out: dict[UUID, list[dict[str, Any]]] = {student: [] for student in allowed}
    finished = await _finished(db, allowed)
    for (student_id, concept_id), group in sorted(finished.items(), key=lambda x: x[1][-1].started_at, reverse=True):
        p = await _practice(db, student_id, concept_id)
        out[student_id].append(
            {
                "code": p.concept.code,
                "name": p.concept.name,
                "level": p.level,
                "understood": len(p.good),
                "parts": len(p.core),
                "practice": [k.title for k in p.fuzzy],
                "sessions": len(group),
                "last_at": group[-1].started_at.isoformat(),
            }
        )
    return out


async def export(db: AsyncSession, class_id: UUID, start: date, end: date, view: str = "student") -> tuple[str, int, int]:
    """(nội dung CSV, số bé có trong file, số bé bị loại vì chưa đồng ý)."""
    school_class = await db.get_one(SchoolClass, class_id)
    teacher = await db.get_one(User, school_class.teacher_id)
    members, allowed = await class_members(db, school_class)
    low, high = (datetime.combine(d, time.min, TZ) for d in (start, end + timedelta(days=1)))
    grouped = await _finished(db, allowed, LearningSession.started_at >= low, LearningSession.started_at < high)

    rows, needs, wrongs = [], defaultdict(set), defaultdict(Counter)
    for (student_id, concept_id), group in grouped.items():
        row, fuzzy, wrong = await _row(db, school_class.name, student_id, concept_id, group)
        rows.append(row)
        for code in fuzzy:
            needs[code].add(student_id)
        for ku_code, mc_code in wrong:
            wrongs[ku_code][mc_code] += 1

    out = io.StringIO()
    out.write("\ufeff")  # BOM để Excel đọc đúng tiếng Việt
    who = f"Chỉ gồm HS có phụ huynh đồng ý chia sẻ cho {teacher.nickname}."
    note = f"Tín hiệu luyện tập theo khái niệm (không phải điểm số). {who}"
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow([f"# {note}"])
    if view == "class_summary":
        writer.writerow(["class_name", "ku_code", "students_need_practice", "top_misconception_code"])
        for code in sorted(needs):
            count = len(needs[code])
            top = wrongs[code].most_common(1)
            small = count < SMALL_GROUP  # ít hơn 3 em thì có thể đoán ra là ai
            common = top[0][0] if top and top[0][1] >= SMALL_GROUP else ""
            writer.writerow([_safe(school_class.name), code, f"<{SMALL_GROUP}" if small else count, common])
    else:
        writer.writerow(COLUMNS)
        writer.writerows(sorted(rows))
    return out.getvalue(), len({s for s, _ in grouped}), len(members - allowed)


@dataclass(frozen=True)
class _Practice:
    concept: ConceptRow
    core: list[KnowledgeUnitRow]
    good: list[KnowledgeUnitRow]
    fuzzy: list[KnowledgeUnitRow]
    memory: dict[UUID, MemoryRow]
    level: str


async def _practice(db: AsyncSession, student_id: UUID, concept_id: UUID) -> _Practice:
    """Bơ đang nhớ gì về các phần chính của một bài."""
    concept = await db.get_one(ConceptRow, concept_id)
    kus = list(await db.scalars(select(KnowledgeUnitRow).where(KnowledgeUnitRow.concept_id == concept_id)))
    ai_id = await db.scalar(select(AiStudent.id).where(AiStudent.student_id == student_id))
    memory = {m.ku_id: m for m in await db.scalars(select(MemoryRow).where(MemoryRow.ai_student_id == ai_id))}
    core = sorted((k for k in kus if k.is_core), key=lambda k: k.order_index)
    good = [k for k in core if k.id in memory and memory[k.id].status == CORRECT]
    fuzzy = [k for k in core if k not in good]
    level = "chua_hoc" if not any(k.id in memory for k in core) else "bo_da_hieu" if not fuzzy else "dang_mo"
    return _Practice(concept, core, good, fuzzy, memory, level)


async def _row(db: AsyncSession, class_name: str, student_id: UUID, concept_id: UUID, group: list[LearningSession]):
    last = group[-1]
    student = await db.get_one(User, student_id)
    p = await _practice(db, student_id, concept_id)
    fuzzy, wrong = [k.code for k in p.fuzzy], []
    for k in p.core:
        if (m := p.memory.get(k.id)) and m.misconception_id:
            wrong.append((k.code, (await db.get_one(MisconceptionRow, m.misconception_id)).code))
    challenge = await db.scalar(select(Challenge).where(Challenge.session_id == last.id))
    quiz = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(QuizAttempt.bo_is_correct),
                func.count(QuizAttempt.kid_verification_accurate),
                func.count().filter(QuizAttempt.kid_verification_accurate.is_(True)),
            ).where(QuizAttempt.session_id == last.id, QuizAttempt.is_retake.is_(False))  # tín hiệu của lần thi đầu
        )
    ).one()
    row = [
        _safe(class_name), _safe(student.nickname), p.concept.code, last.content_version, len(p.good),
        len(p.core), p.level,
        ";".join(fuzzy), ";".join(code for _, code in wrong), challenge.caught_level if challenge else "na",
        challenge.reinforce_status if challenge else "", quiz[1], quiz[0], quiz[3], quiz[2],
        str(last.gate_timeout).lower(), len(group), last.started_at.astimezone(TZ).date().isoformat(),
    ]  # fmt: skip
    return row, fuzzy, wrong


def _safe(text: str) -> str:
    """Biệt danh do người dùng gõ: chặn Excel hiểu thành công thức."""
    return "'" + text if text[:1] in "=+-@\t\r" else text
