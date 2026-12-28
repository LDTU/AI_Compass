from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from starlette.datastructures import UploadFile

from app.core.errors import ApiError
from app.routers.deps import App, Teacher
from app.services import documents

router = APIRouter()


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UploadFields(_Body):
    grade: int = Field(ge=1, le=5)  # khối khác: nới ở đây và ở web/copy/lessons.ts, DB đã nhận tới lớp 12
    textbook_series: Literal["ket-noi-tri-thuc", "chan-troi-sang-tao", "canh-dieu", "khac"]
    rights_confirmed: Literal["true"]


class DraftBody(_Body):
    page_from: int = Field(ge=1)
    page_to: int = Field(ge=1)
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] | None = None


class EditBody(_Body):
    draft: dict[str, Any]
    updated_at: str


class RedraftBody(_Body):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)] | None = None


class ApproveBody(_Body):
    updated_at: str
    parts_checked: list[int] = Field(max_length=4)


class ReportBody(_Body):
    part: int = Field(ge=0, le=4)  # 0: cả bài
    kind: Literal["wrong_math", "unclear", "off_page", "false_alarm", "too_hard", "other"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


@router.post("/documents", status_code=201)
async def upload(request: Request, app: App, who: Teacher):
    app.limiter.hit(f"upload:{who.user_id}", 10, 3600)
    length = request.headers.get("content-length", "")
    if not length.isdigit() or int(length) > documents.MAX_BYTES + 10_000:
        raise ApiError("FILE_TOO_LARGE")
    async with request.form(max_files=1, max_fields=4) as form:
        file = form.get("file")
        try:
            fields = UploadFields.model_validate({k: v for k, v in form.items() if k != "file"})
        except ValidationError as exc:
            raise ApiError("VALIDATION_ERROR", {"field": str(exc.errors()[0]["loc"][0])}) from exc
        if not isinstance(file, UploadFile):
            raise ApiError("VALIDATION_ERROR", {"field": "file"})
        data = await file.read()
        name = file.filename or ""
    return await documents.upload(app, who.user_id, name, data, fields.grade, fields.textbook_series)


@router.get("/documents")
async def list_documents(app: App, who: Teacher):
    return await documents.list_documents(app, who.user_id)


@router.get("/documents/{document_id}")
async def get_document(document_id: UUID, app: App, who: Teacher):
    return await documents.get_document(app, who.user_id, document_id)


@router.delete("/documents/{document_id}", status_code=204)
async def delete_document(document_id: UUID, app: App, who: Teacher):
    await documents.delete_document(app, who.user_id, document_id)


@router.get("/documents/{document_id}/pages/{page}")
async def page_image(document_id: UUID, page: int, app: App, who: Teacher):
    app.limiter.hit(f"page:{who.user_id}", 120)
    image = await documents.page_image(app, who.user_id, document_id, page)
    return Response(image, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.post("/documents/{document_id}/drafts", status_code=202)
async def create_draft(document_id: UUID, body: DraftBody, app: App, who: Teacher):
    return await documents.create_draft(app, who.user_id, document_id, body.page_from, body.page_to, body.title or None)


@router.get("/drafts/{draft_id}")
async def get_draft(draft_id: UUID, app: App, who: Teacher):
    return await documents.get_draft(app, who.user_id, draft_id)


@router.patch("/drafts/{draft_id}")
async def edit_draft(draft_id: UUID, body: EditBody, app: App, who: Teacher):
    return await documents.edit_draft(app, who.user_id, draft_id, body.draft, body.updated_at)


@router.post("/drafts/{draft_id}/redraft", status_code=202)
async def redraft(draft_id: UUID, body: RedraftBody, app: App, who: Teacher):
    return await documents.redraft(app, who.user_id, draft_id, body.note)


@router.post("/drafts/{draft_id}/approve")
async def approve(draft_id: UUID, body: ApproveBody, app: App, who: Teacher):
    return await documents.approve(app, who.user_id, draft_id, body.updated_at, body.parts_checked)


@router.post("/drafts/{draft_id}/withdraw")
async def withdraw(draft_id: UUID, app: App, who: Teacher):
    return await documents.withdraw(app, who.user_id, draft_id)


@router.post("/drafts/{draft_id}/reports", status_code=201)
async def report_problem(draft_id: UUID, body: ReportBody, app: App, who: Teacher):
    app.limiter.hit(f"draft_report:{who.user_id}", 40, 3600)
    await documents.report_problem(app, who.user_id, draft_id, body.part, body.kind, body.note or None)
    return {"received": True}


@router.delete("/drafts/{draft_id}", status_code=204)
async def delete_draft(draft_id: UUID, app: App, who: Teacher):
    await documents.delete_draft(app, who.user_id, draft_id)


@router.get("/drafts/{draft_id}/yaml")
async def as_yaml(draft_id: UUID, app: App, who: Teacher):
    name, data = await documents.as_yaml(app, who.user_id, draft_id)
    headers = {"Content-Disposition": f'attachment; filename="{name}.zip"', "Cache-Control": "no-store"}
    return Response(data, media_type="application/zip", headers=headers)
