from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.routers.deps import Admin, App
from app.routers.schemas import FindPeopleBody, LimitsBody, LockBody
from app.services import admin, people

router = APIRouter()


@router.get("/admin/costs")
async def costs(app: App, who: Admin, days: Annotated[int, Query(ge=1, le=90)] = 30):
    return await admin.costs(app, days)


@router.patch("/admin/limits")
async def change_limits(body: LimitsBody, app: App, who: Admin):
    return {"limits": await admin.change_limits(app, who.user_id, body.model_dump(exclude_none=True))}


@router.post("/admin/people")
async def find_people(body: FindPeopleBody, app: App, who: Admin):
    """POST chứ không GET: ô tìm có thể là email, mà địa chỉ GET thì nằm lại trong log truy cập."""
    return await people.find(app, body.role, body.find)


@router.patch("/admin/people/{user_id}")
async def lock_account(user_id: UUID, body: LockBody, app: App, who: Admin):
    return await people.lock(app, who.user_id, user_id, body.locked)
