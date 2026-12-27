"""Kiểm toán rồi phát hành nội dung YAML vào kho tĩnh (chạy bằng role app_owner).

    uv run python ../scripts/seed_content.py --approver <login giáo viên>          # nội dung đã duyệt
    uv run python ../scripts/seed_content.py --allow-draft                         # bản nháp, chỉ cho dev/demo

Nội dung đã phát hành là bất biến: cùng content_version mà nội dung khác đi thì dừng, phải tăng phiên bản.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "api"), str(ROOT)]

from content.audit import audit_bundle, audit_stock  # noqa: E402
from content.build import build_concepts, content_id  # noqa: E402
from content.schema import Bundle, load_bundle, load_stock  # noqa: E402
from sqlalchemy import select, update  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.security import Security  # noqa: E402
from app.models import (  # noqa: E402
    ConceptRow,
    KnowledgeCardRow,
    KnowledgeUnitRow,
    MisconceptionRow,
    QuizItemRow,
    Topic,
    User,
)

DRAFT_LOGIN = "draft-approver@localhost"


class SeedError(SystemExit):
    pass


async def seed(db: AsyncSession, bundle: Bundle, security: Security, login: str | None, *, draft: bool) -> str:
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
    approver_id = await approver(db, security, login, draft=draft)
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


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--allow-draft", action="store_true", help="cho phép nạp nội dung giáo viên chưa duyệt")
    parser.add_argument("--approver", help="login của giáo viên đã duyệt")
    args = parser.parse_args()

    bundle, stock = load_bundle(), load_stock()
    findings = audit_bundle(bundle) + audit_stock(stock)
    if blocking := [f for f in findings if f.blocking]:
        print(*blocking, sep="\n")
        raise SeedError("Kiểm toán không đạt, chưa nạp gì.")
    draft = bundle.is_draft or not stock.teacher_approved
    if draft and not args.allow_draft:
        raise SeedError("Có nội dung giáo viên chưa duyệt (teacher_approved: false). Môi trường thử: thêm --allow-draft.")
    settings = get_settings()
    if draft and settings.app_env == "prod":
        raise SeedError("APP_ENV=prod không nhận bản nháp: nạp vào thì bài đang chạy bị tắt và bé không còn bài nào.")

    engine = create_async_engine(os.environ["DATABASE_OWNER_URL"])
    async with AsyncSession(engine, expire_on_commit=False) as db, db.begin():
        result = await seed(db, bundle, Security(settings), args.approver, draft=draft)
    await engine.dispose()
    print(f"{bundle.topic.topic} {bundle.topic.content_version}{' (bản nháp)' if draft else ''}: {result}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
