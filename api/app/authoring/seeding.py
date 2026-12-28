"""Đưa một bộ nội dung đã kiểm toán vào kho tĩnh. Cần role `app_owner`: API không gọi module này."""

from __future__ import annotations

import hashlib
from uuid import UUID

from content.build import build_concepts, content_id
from content.schema import Bundle
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Security
from app.models import ConceptRow, KnowledgeCardRow, KnowledgeUnitRow, MisconceptionRow, QuizItemRow, Topic, User

DRAFT_LOGIN = "draft-approver@localhost"


class SeedError(SystemExit):
    pass


async def seed(
    db: AsyncSession, bundle: Bundle, security: Security, login: str | None, *, draft: bool,
    owner_id: UUID | None = None, draft_id: UUID | None = None,
) -> str:  # fmt: skip
    """`owner_id`, `draft_id`: bài soạn từ tài liệu của một giáo viên, chỉ các lớp của giáo viên đó thấy."""
    t = bundle.topic
    same_topic = (Topic.code == t.topic, Topic.grade == t.grade, Topic.textbook_series == t.textbook_series)
    digest = hashlib.sha256(bundle.model_dump_json().encode()).hexdigest()
    topic_id = content_id(bundle, "topic")
    existing = await db.get(Topic, topic_id)
    if existing:
        if existing.content_sha256 != digest:
            raise SeedError(f"Phiên bản {t.content_version} đã phát hành với nội dung khác. Hãy tăng content_version.")
        if existing.is_active:
            return "đã có sẵn, không đổi"
        await db.execute(update(Topic).where(*same_topic).values(is_active=False))
        existing.is_active = True
        return "đã có sẵn, bật lại"
    approver_id = owner_id or await approver(db, security, login, draft=draft)
    await db.execute(update(Topic).where(*same_topic).values(is_active=False))
    db.add(
        Topic(
            id=topic_id,
            subject_code=t.subject,
            grade=t.grade,
            code=t.topic,
            name=t.topic_name,
            textbook_series=t.textbook_series,
            content_version=t.content_version,
            content_sha256=digest,
            approved_by=approver_id,
            is_active=True,
            is_draft=draft,
            source_draft_id=draft_id,
        )
    )
    await db.flush()
    goals = {k.ku_id: k.goal for c in t.concepts for k in c.knowledge_units}
    for c in build_concepts(bundle).values():
        db.add(
            ConceptRow(
                id=c.id, topic_id=topic_id, code=c.code, name=c.name, order_index=c.order_index,
                prerequisite_concept_id=c.prerequisite_id, anchor_problem=c.anchor_problem,
                anchor_widget_json=c.anchor_widget,
            )
        )  # fmt: skip
        await db.flush()
        db.add_all(
            KnowledgeUnitRow(
                id=k.id, concept_id=c.id, code=k.code, title=k.title, goal=goals[k.code], evidence_type=k.evidence_type,
                naive_prompt=k.naive_prompt, hint_text=k.hint_text, parent_prompt=k.parent_prompt,
                claim_kinds_json=list(k.claim_kinds), is_core=k.is_core, order_index=k.order_index,
                rule_builder_json=k.rule_builder,
            )
            for k in c.kus
        )  # fmt: skip
        await db.flush()
        db.add_all(
            MisconceptionRow(
                id=m.id, concept_id=c.id, ku_id=m.ku_id, code=m.code, type=m.type, statement=m.statement,
                detector_json={"kind": m.detector_kind} if m.detector_kind else None, difficulty=m.difficulty,
                ladder_json=m.ladder, work_json=m.work,
            )
            for m in c.misconceptions
        )  # fmt: skip
        db.add_all(
            KnowledgeCardRow(
                id=k.id, concept_id=c.id, ku_id=k.ku_id, code=k.code, rule_text=k.rule_text, example_text=k.example_text,
                common_trap=k.common_trap, source_ref=k.source_ref,
                reinforce_widget_json=dict(k.reinforce_widget) if k.reinforce_widget else None,
                secret_words_json=list(k.secret_words),
            )
            for k in c.cards
        )  # fmt: skip
        db.add_all(
            QuizItemRow(
                id=q.id, concept_id=c.id, code=q.code, question_text=q.question_text,
                required_ku_ids_json=[str(k) for k in q.required_ku_ids],
                options_json=[
                    {"id": o.id, "text": o.text, "maps_to_misconception_id": o.maps_to_misconception_id} for o in q.options
                ],
                correct_option_id=q.correct_option_id, not_taught_option_id=q.not_taught_option_id,
                fallback_wrong_option_id=q.fallback_wrong_option_id, difficulty=q.difficulty,
            )
            for q in c.quiz_items
        )  # fmt: skip
        await db.flush()
    return "đã phát hành"


async def approver(db: AsyncSession, security: Security, login: str | None, *, draft: bool):
    if login:
        user = await db.scalar(select(User).where(User.login_hmac == security.login_hmac(login), User.role == "teacher"))
        if user is None:
            raise SeedError("Không tìm thấy tài khoản giáo viên duyệt (--approver)")
        return user.id
    if not draft:
        raise SeedError("Nội dung đã duyệt phải ghi người duyệt: --approver <login giáo viên>")
    # Người đứng tên cho bản nháp: tài khoản đã khóa, không đăng nhập được
    key = security.login_hmac(DRAFT_LOGIN)
    user = await db.scalar(select(User).where(User.login_hmac == key))
    if user is None:
        user = User(role="admin", nickname="Bản nháp (chưa duyệt)", login_hmac=key, password_hash="!", status="disabled")  # noqa: S106
        db.add(user)
        await db.flush()
    return user.id
