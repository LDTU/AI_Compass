"""Phát hành bài giáo viên đã duyệt: kiểm toán lại, ghi bốn file YAML, đưa vào kho tĩnh. Chạy bằng role `app_owner`
trong tiến trình riêng (`scripts/publish_lessons.py`); API không có quyền ghi kho."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from content.schema import CONTENT_DIR, UPLOADED_DIR, Bundle, write_bundle
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.authoring.draft import LessonDraft, audit, report, to_bundle
from app.authoring.seeding import seed
from app.core import logging as log
from app.core.security import Security
from app.models import ContentDraft, Topic
from app.services.documents import origin, tag


async def publish_once(sessions: async_sessionmaker[AsyncSession], security: Security, root: Path | None = None) -> int:
    """Số bài vừa phát hành hoặc gỡ. Mỗi bài một transaction: bài này hỏng không giữ chân bài khác."""
    root = root or CONTENT_DIR / UPLOADED_DIR
    done = 0
    async with sessions() as db:
        approved = list(await db.scalars(select(ContentDraft.id).where(ContentDraft.status == "approved")))
        gone = list(
            await db.scalars(
                select(ContentDraft.id)
                .join(Topic, Topic.id == ContentDraft.published_topic_id)
                .where(Topic.is_active, ContentDraft.status.not_in(["approved", "published"]))
            )
        )
    for draft_id in approved:
        async with sessions.begin() as db:
            draft = await db.get(ContentDraft, draft_id, with_for_update=True)
            if draft and draft.status == "approved":
                await _publish(db, draft, security, root)
                done += 1
    for draft_id in gone:
        async with sessions.begin() as db:
            draft = await db.get(ContentDraft, draft_id, with_for_update=True)
            if draft and draft.status not in ("approved", "published") and draft.published_topic_id:
                topic = await db.get_one(Topic, draft.published_topic_id)
                topic.is_active = False
                shutil.rmtree(_folder(root, topic.code), ignore_errors=True)
                log.info("lesson_withdrawn", draft_id=draft_id)
                done += 1
    return done


async def _publish(db: AsyncSession, draft: ContentDraft, security: Security, root: Path) -> None:
    lesson = LessonDraft.model_validate(draft.draft_json)
    found = audit(lesson, origin(draft))
    if any(f.blocking for f in found):  # luật kiểm toán vừa siết thêm sau lúc duyệt
        draft.audit_report_json = report(found, tag(draft))
        draft.audit_status, draft.status = "failed", "audit_failed"
        draft.reviewed_by = draft.reviewed_at = None
        log.warning("lesson_publish_blocked", draft_id=draft.id)
        return
    bundle = to_bundle(lesson, origin(draft))
    # Kho bất biến: sửa rồi duyệt lại là phiên bản mới
    before = await db.scalar(select(func.count()).select_from(Topic).where(Topic.code == bundle.topic.topic))
    bundle.topic.content_version = f"1.{before or 0}.0"
    _write(bundle, draft, root)
    await seed(db, bundle, security, None, draft=False, owner_id=draft.reviewed_by, draft_id=draft.id)
    topic = await db.scalar(select(Topic).where(Topic.code == bundle.topic.topic, Topic.is_active))
    draft.published_topic_id, draft.status = topic.id, "published"
    log.info("lesson_published", draft_id=draft.id, version=bundle.topic.content_version)


def _folder(root: Path, topic_code: str) -> Path:
    return root / topic_code


def _write(bundle: Bundle, draft: ContentDraft, root: Path) -> None:
    folder = _folder(root, bundle.topic.topic)
    note = f"{bundle.topic.topic_name}\nNguồn: {draft.source_label}\nSoạn từ tài liệu tải lên, giáo viên đã duyệt."
    write_bundle(bundle, folder, note)
    if hasattr(os, "geteuid") and os.geteuid() == 0:  # chạy bằng root trong Docker: trả file về cho chủ thư mục
        owner = root.stat()
        for path in (folder, *folder.iterdir()):
            os.chown(path, owner.st_uid, owner.st_gid)
