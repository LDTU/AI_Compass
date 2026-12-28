"""Tài liệu giáo viên tải lên và bản nháp bài học (§11.9): tải, soạn, sửa, duyệt. Đưa bài vào kho là việc của
`authoring/publisher.py`, chạy bằng role khác."""

from __future__ import annotations

import hashlib
import io
import zipfile
from collections.abc import Collection
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from content.schema import dump_bundle
from pydantic import ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.authoring import pdf
from app.authoring.author import Source, Written, mask, write
from app.authoring.draft import LessonDraft, Origin, audit, report, slug, to_bundle
from app.authoring.review import Note, keep_unchanged, review
from app.core import logging as log
from app.core.cost_logger import llm_row
from app.core.errors import ApiError
from app.core.llm_client import LLMError, LLMUsage
from app.models import ContentDraft, DraftReport, SourceDocument, Topic
from app.services.container import Container
from app.services.state import now

MAX_BYTES = 40 * 1024**2
MAX_DOCUMENTS = 20  # mỗi giáo viên
MAX_PAGES = 12  # mỗi bài
GENERATING_LIMIT = timedelta(minutes=20)
SERIES_NAMES = {"ket-noi-tri-thuc": "KNTT", "chan-troi-sang-tao": "CTST", "canh-dieu": "Cánh Diều"}
REVIEW_TIMEOUT_S = 120
EDITABLE = ("audit_failed", "pending_review", "withdrawn")
_PDF_ERRORS = {"password": "PDF_LOCKED", "too_long": "PDF_TOO_LONG"}


# ---------- Tài liệu ----------


async def upload(app: Container, teacher_id: UUID, name: str, data: bytes, grade: int, series: str) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        count = await db.scalar(
            select(func.count()).select_from(SourceDocument).where(SourceDocument.teacher_id == teacher_id)
        )
    if (count or 0) >= MAX_DOCUMENTS:
        raise ApiError("DAILY_LIMIT", {"reason": "documents"})
    try:
        text = await pdf.read(data)
    except pdf.PdfError as exc:
        raise ApiError(_PDF_ERRORS.get(exc.reason, "PDF_UNREADABLE")) from exc
    doc = SourceDocument(
        teacher_id=teacher_id, file_name=pdf.clean(name).replace("\n", " ")[-200:] or "tai-lieu.pdf", grade=grade,
        textbook_series=series, page_count=len(text.pages), pages_json=text.pages, lessons_json=text.lessons, pdf=data,
        rights_confirmed_at=now(),
    )  # fmt: skip
    async with app.sessionmaker.begin() as db:
        db.add(doc)
        await db.flush()
        await db.refresh(doc, ["id", "created_at", "expires_at"])
    return _document(doc) | {"lessons": doc.lessons_json, "scanned_pages": _scanned(text.pages), "ai_mock": mocked(app)}


async def list_documents(app: Container, teacher_id: UUID) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        docs = await db.scalars(
            select(SourceDocument).where(SourceDocument.teacher_id == teacher_id).order_by(SourceDocument.created_at.desc())
        )
        drafts = await db.scalars(
            select(ContentDraft)
            .where(ContentDraft.teacher_id == teacher_id)
            .order_by(ContentDraft.created_at.desc())
            .limit(200)
        )
        return {
            "documents": [_document(d) for d in docs],
            "drafts": [_row(d) for d in drafts],
            "ai_mock": mocked(app),
        }


async def get_document(app: Container, teacher_id: UUID, document_id: UUID) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        doc = await _own(db, SourceDocument, document_id, teacher_id)
        pages = await db.scalar(select(SourceDocument.pages_json).where(SourceDocument.id == doc.id))
    return _document(doc) | {"lessons": doc.lessons_json, "scanned_pages": _scanned(pages), "ai_mock": mocked(app)}


async def delete_document(app: Container, teacher_id: UUID, document_id: UUID) -> None:
    """Bản nháp và bài đã phát hành từ tài liệu này vẫn còn."""
    async with app.sessionmaker.begin() as db:
        await db.delete(await _own(db, SourceDocument, document_id, teacher_id))


async def page_image(app: Container, teacher_id: UUID, document_id: UUID, page: int) -> bytes:
    async with app.sessionmaker() as db:
        doc = await _own(db, SourceDocument, document_id, teacher_id)
        if not 1 <= page <= doc.page_count:
            raise ApiError("NOT_FOUND")
        data = await db.scalar(select(SourceDocument.pdf).where(SourceDocument.id == doc.id))
    try:
        return await pdf.page_image(data, page)
    except pdf.PdfError as exc:
        raise ApiError("PDF_UNREADABLE") from exc


# ---------- Bản nháp ----------


async def create_draft(
    app: Container, teacher_id: UUID, document_id: UUID, page_from: int, page_to: int, title: str | None
) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        doc = await _own(db, SourceDocument, document_id, teacher_id)
        if not 1 <= page_from <= page_to <= doc.page_count or page_to - page_from >= MAX_PAGES:
            raise ApiError("VALIDATION_ERROR", {"field": "pages"})
        await _daily_limit(app, db, teacher_id)
        name = doc.file_name.removesuffix(".pdf")[:70]
        series = SERIES_NAMES.get(doc.textbook_series)
        where = f"trang {page_from}" if page_from == page_to else f"trang {page_from}–{page_to}"
        draft = ContentDraft(
            document_id=doc.id, teacher_id=teacher_id, grade=doc.grade, textbook_series=doc.textbook_series,
            source_label=f"{name}{f' ({series})' if series else ''}, {where} của file", page_from=page_from, page_to=page_to,
        )  # fmt: skip
        db.add(draft)
        await db.flush()
        await db.refresh(draft)
        result = _full(draft)
    app.spawn(_generate(app, draft.id, title=title), "lesson_draft")
    return result


async def get_draft(app: Container, teacher_id: UUID, draft_id: UUID) -> dict[str, Any]:
    async with app.sessionmaker() as db:
        draft = await _own(db, ContentDraft, draft_id, teacher_id)
        code = None
        if draft.status == "published" and draft.draft_json:
            code = _bundle(draft).topic.concepts[0].concept_id
            if await app.content.by_code(code, {teacher_id}) is None:
                app.content.refresh()  # báo "lớp đã thấy bài" thì lớp phải thấy thật
        return _full(draft) | {"concept_code": code}


async def edit_draft(app: Container, teacher_id: UUID, draft_id: UUID, body: dict[str, Any], seen: str) -> dict[str, Any]:
    try:
        lesson = LessonDraft.model_validate(body)
    except ValidationError as exc:
        fields = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]
        raise ApiError("VALIDATION_ERROR", {"fields": fields}) from exc
    async with app.sessionmaker.begin() as db:
        draft = await _locked(db, draft_id, teacher_id, EDITABLE, seen)
        source = await _source_text(db, draft)
        before = LessonDraft.model_validate(draft.draft_json) if draft.draft_json else None
        draft.review_json = keep_unchanged(before, lesson, draft.review_json)
        _apply(draft, Written(lesson, audit(lesson, origin(draft), source)))
        await db.flush()
        await db.refresh(draft)
        return _full(draft)


async def redraft(app: Container, teacher_id: UUID, draft_id: UUID, note: str | None) -> dict[str, Any]:
    """Trả lại cho AI soạn lại, kèm lý do. Bản lỗi mạng thì chạy lại từ đầu, không cần lý do."""
    async with app.sessionmaker.begin() as db:
        draft = await _locked(db, draft_id, teacher_id, (*EDITABLE, "failed", "refused"))
        if draft.status == "failed":
            note = note or draft.request_note
        elif not note:
            raise ApiError("VALIDATION_ERROR", {"field": "note"})
        if draft.document_id is None:
            raise ApiError("NOT_FOUND", {"reason": "document_deleted"})
        await _daily_limit(app, db, teacher_id)
        draft.status, draft.request_note, draft.updated_at = "generating", note, now()
        await db.flush()
        result = _full(draft)
    app.spawn(_generate(app, draft_id), "lesson_draft")
    return result


async def approve(app: Container, teacher_id: UUID, draft_id: UUID, seen: str, parts: list[int]) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        draft = await _locked(db, draft_id, teacher_id, ("pending_review", "audit_failed"), seen)
        if draft.status != "pending_review" or draft.audit_status != "passed":
            raise ApiError("DRAFT_HAS_ERRORS")
        if set(parts) != set(range(1, len(draft.draft_json["parts"]) + 1)):
            raise ApiError("PARTS_NOT_CHECKED")
        draft.status, draft.reviewed_by = "approved", teacher_id
        draft.reviewed_at = draft.updated_at = now()
        await db.flush()
        log.info("lesson_approved", draft_id=draft.id)
        return _full(draft)


async def withdraw(app: Container, teacher_id: UUID, draft_id: UUID) -> dict[str, Any]:
    """Thu hồi bài đã duyệt: lớp không thấy nữa, giáo viên sửa rồi duyệt lại được."""
    async with app.sessionmaker.begin() as db:
        draft = await _locked(db, draft_id, teacher_id, ("approved", "published"))
        draft.status, draft.reviewed_by, draft.reviewed_at, draft.updated_at = "withdrawn", None, None, now()
        await db.flush()
        return _full(draft)


async def delete_draft(app: Container, teacher_id: UUID, draft_id: UUID) -> None:
    async with app.sessionmaker.begin() as db:
        draft = await _locked(db, draft_id, teacher_id, ("failed", "refused", "generating", *EDITABLE))
        if draft.published_topic_id and await db.scalar(select(Topic.is_active).where(Topic.id == draft.published_topic_id)):
            raise ApiError("DRAFT_LOCKED")  # tiến trình phát hành chưa kịp gỡ bài: xóa bản nháp thì bài kẹt lại trong kho
        await db.delete(draft)


async def report_problem(app: Container, teacher_id: UUID, draft_id: UUID, part: int, kind: str, note: str | None) -> None:
    """Giáo viên báo chỗ hỏng. Chép lại đúng nội dung lúc đó, vì bản nháp có thể được sửa hoặc xóa trước khi đội xem."""
    async with app.sessionmaker.begin() as db:
        draft = await _own(db, ContentDraft, draft_id, teacher_id)
        parts = (draft.draft_json or {}).get("parts", [])
        if part > len(parts):
            raise ApiError("VALIDATION_ERROR", {"field": "part"})
        snapshot = {
            "grade": draft.grade,
            "status": draft.status,
            "ai_version": draft.ai_version,
            "text": parts[part - 1] if part else draft.draft_json,
            "findings": [f for f in draft.audit_report_json or [] if not part or f["part"] == part],
            "review": [n for n in draft.review_json or [] if not part or n["part"] == part],
            "refusal": [draft.refusal_code, draft.refusal_note] if draft.refusal_code else None,
        }
        note = mask(note)[:500] if note else None
        db.add(
            DraftReport(draft_id=draft.id, teacher_id=teacher_id, part=part, kind=kind, note=note, snapshot_json=snapshot)
        )
    log.info("lesson_problem_reported", draft_id=draft_id, kind=kind)


async def as_yaml(app: Container, teacher_id: UUID, draft_id: UUID) -> tuple[str, bytes]:
    async with app.sessionmaker() as db:
        draft = await _own(db, ContentDraft, draft_id, teacher_id)
        if not draft.draft_json or draft.audit_status != "passed":
            raise ApiError("DRAFT_HAS_ERRORS")
        bundle = _bundle(draft)
    folder, out = slug(bundle.topic.topic_name), io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in dump_bundle(bundle, f"Nguồn: {draft.source_label}").items():
            archive.writestr(f"{folder}/{name}", text)
    return folder, out.getvalue()


# ---------- Soạn ----------


async def _generate(app: Container, draft_id: UUID, title: str | None = None) -> None:
    s, usages, checks, notes = app.settings, [], [], None
    async with app.sessionmaker() as db:
        draft = await db.get_one(ContentDraft, draft_id)
        doc = await db.get(SourceDocument, draft.document_id) if draft.document_id else None
        if doc is None:
            return
        columns = select(SourceDocument.pages_json, SourceDocument.pdf).where(SourceDocument.id == doc.id)
        pages, data = (await db.execute(columns)).one()
    started = draft.updated_at
    numbers = range(draft.page_from, draft.page_to + 1)
    source = Source({n: pages[n - 1] for n in numbers}, title=title)
    previous = LessonDraft.model_validate(draft.draft_json) if draft.draft_json else None
    try:
        wants = s.author_images
        for n in numbers:
            if wants == "all" or (wants == "scanned" and pdf.is_scanned(pages[n - 1])):
                source.images.append(await pdf.page_image(data, n))
        written = await write(
            app.llm, app.author_prompt, source, origin(draft), timeout_s=s.llm_authoring_timeout_s,
            on_usage=usages.append, previous=previous, note=draft.request_note,
        )  # fmt: skip
        if written.draft:
            notes = await review(
                app.llm, app.reviewer_prompt, source, origin(draft), written.draft,
                timeout_s=min(REVIEW_TIMEOUT_S, s.llm_authoring_timeout_s), on_usage=checks.append,
            )  # fmt: skip
            if notes is None:
                log.warning("lesson_review_failed", draft_id=draft_id)
    except (LLMError, TimeoutError, pdf.PdfError) as exc:
        log.warning("lesson_draft_failed", draft_id=draft_id, reason=type(exc).__name__)
        if isinstance(exc, LLMError) and exc.usage:
            usages.append(exc.usage)
        elif isinstance(exc, TimeoutError):
            usages.append(LLMUsage(app.llm.model_for("content_authoring"), status="timeout"))
        written = Written(None, [])
    async with app.sessionmaker.begin() as db:
        db.add_all(llm_row(s, "content_authoring", "async", u) for u in usages)
        db.add_all(llm_row(s, "content_review", "async", u) for u in checks)
        draft = await db.get(ContentDraft, draft_id, with_for_update=True)
        if draft is None or draft.status != "generating" or draft.updated_at != started:
            return  # đã xóa, hoặc đã quá hạn và giáo viên bấm soạn lại
        if written.draft:
            draft.review_json, draft.ai_version = notes, ai_version(app)
        elif written.refusal:
            draft.ai_version = ai_version(app)
        _apply(draft, written)


def ai_version(app: Container) -> str:
    """Model và mã lời dặn đã soạn bài, để gom lỗi theo từng bản lời dặn."""
    return f"{app.llm.model_for('content_authoring')} {hashlib.sha256(app.author_prompt.encode()).hexdigest()[:8]}"[:200]


def is_mock(model: str | None) -> bool:
    return bool(model and model.startswith("mock-"))


def mocked(app: Container) -> bool:
    """AI giả lập thì mọi bài soạn ra đều là bài mẫu: phải nói rõ trên màn hình."""
    return is_mock(app.llm.model_for("content_authoring"))


def _apply(draft: ContentDraft, written: Written) -> None:
    draft.updated_at = now()
    draft.refusal_code, draft.refusal_note = written.refusal, written.about if written.refusal else None
    if written.refusal:
        draft.status = "refused"
        return
    if written.draft is None:
        draft.status = "failed"  # giữ nguyên bản cũ (nếu có) để giáo viên không mất chữ
        return
    draft.draft_json = written.draft.model_dump()
    draft.audit_report_json = report(written.findings, tag(draft))
    draft.audit_status = "passed" if written.passed else "failed"
    draft.status = "pending_review" if written.passed else "audit_failed"
    draft.request_note = None


async def count_drafts(db: AsyncSession, since: datetime) -> int:
    """Số bài đã nhờ AI soạn, cho trang chi phí. Chỉ đếm, không đọc nội dung."""
    return await db.scalar(select(func.count()).select_from(ContentDraft).where(ContentDraft.created_at >= since)) or 0


async def count_by_teacher(db: AsyncSession, teachers: Collection[UUID]) -> dict[UUID, dict[str, int]]:
    """Mỗi giáo viên có bao nhiêu bài ở từng trạng thái, cho trang quản trị. Chỉ đếm, không đọc nội dung."""
    query = select(ContentDraft.teacher_id, ContentDraft.status, func.count()).where(ContentDraft.teacher_id.in_(teachers))
    out: dict[UUID, dict[str, int]] = {}
    for teacher_id, status, n in await db.execute(query.group_by(ContentDraft.teacher_id, ContentDraft.status)):
        out.setdefault(teacher_id, {})[status] = n
    return out


async def sweep(app: Container) -> None:
    """Tài liệu hết hạn thì xóa; lần soạn bị ngắt giữa chừng (máy chủ khởi động lại) thì báo để giáo viên bấm lại."""
    async with app.sessionmaker.begin() as db:
        await db.execute(delete(SourceDocument).where(SourceDocument.expires_at < now()))
        await db.execute(
            update(ContentDraft)
            .where(ContentDraft.status == "generating", ContentDraft.updated_at < now() - GENERATING_LIMIT)
            .values(status="failed", updated_at=now())
        )


# ---------- Phần chung ----------


def tag(draft: ContentDraft) -> str:
    """Có trong mọi mã của bài. `gv` + 8 ký tự hex là dấu hiệu "bài tải lên" (`stock_lines.on_demand`)."""
    return f"gv{draft.id.hex[:8]}"


def origin(draft: ContentDraft) -> Origin:
    return Origin(tag(draft), draft.grade, draft.textbook_series, draft.source_label, approved=draft.reviewed_by is not None)


def _bundle(draft: ContentDraft):
    return to_bundle(LessonDraft.model_validate(draft.draft_json), origin(draft))


async def _own(db: AsyncSession, model: type, key: UUID, teacher_id: UUID, *, lock: bool = False) -> Any:
    row = await db.get(model, key, with_for_update=lock)
    if row is None or row.teacher_id != teacher_id:
        raise ApiError("NOT_FOUND")
    return row


async def _locked(
    db: AsyncSession, draft_id: UUID, teacher_id: UUID, allowed: tuple[str, ...], seen: str | None = None
) -> ContentDraft:
    """`seen`: `updated_at` mà giáo viên đang nhìn. Khác đi tức là bài đã đổi ở tab khác: không duyệt thứ chưa đọc."""
    draft = await _own(db, ContentDraft, draft_id, teacher_id, lock=True)
    if draft.status not in allowed:
        raise ApiError("DRAFT_LOCKED", {"status": draft.status})
    if seen is not None and seen != draft.updated_at.isoformat():
        raise ApiError("DRAFT_CHANGED")
    return draft


async def _daily_limit(app: Container, db: AsyncSession, teacher_id: UUID) -> None:
    recent = await db.scalar(
        select(func.count())
        .select_from(ContentDraft)
        .where(ContentDraft.teacher_id == teacher_id, ContentDraft.created_at > now() - timedelta(days=1))
    )
    if (recent or 0) >= app.settings.drafts_per_day:
        raise ApiError("DAILY_LIMIT", {"reason": "drafts"})
    app.limiter.hit(f"draft:{teacher_id}", app.settings.drafts_per_day, 86_400)  # tính cả lần soạn lại và bản đã xóa


async def _source_text(db: AsyncSession, draft: ContentDraft) -> str:
    pages = await db.scalar(select(SourceDocument.pages_json).where(SourceDocument.id == draft.document_id))
    return "\n".join((pages or [])[draft.page_from - 1 : draft.page_to])


def _scanned(pages: list[str]) -> list[int]:
    return [n for n, text in enumerate(pages, 1) if pdf.is_scanned(text)]


def _document(d: SourceDocument) -> dict[str, Any]:
    return {
        "document_id": str(d.id), "file_name": d.file_name, "grade": d.grade, "textbook_series": d.textbook_series,
        "page_count": d.page_count, "created_at": d.created_at.isoformat(), "expires_at": d.expires_at.isoformat(),
    }  # fmt: skip


def _row(d: ContentDraft) -> dict[str, Any]:
    return {
        "draft_id": str(d.id), "document_id": str(d.document_id) if d.document_id else None, "status": d.status,
        "title": d.draft_json["title"] if d.draft_json else None, "source_label": d.source_label, "grade": d.grade,
        "page_from": d.page_from, "page_to": d.page_to, "updated_at": d.updated_at.isoformat(),
    }  # fmt: skip


def _full(d: ContentDraft) -> dict[str, Any]:
    review: list[Note] | None = d.review_json
    return _row(d) | {
        "draft": d.draft_json, "findings": d.audit_report_json or [], "review": review, "request_note": d.request_note,
        "refusal": {"code": d.refusal_code, "note": d.refusal_note} if d.refusal_code else None,
        "mock": is_mock(d.ai_version),
    }  # fmt: skip
