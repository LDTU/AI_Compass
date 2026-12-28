from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.routers.deps import Admin, App
from app.routers.schemas import LimitsBody
from app.services import admin

router = APIRouter()


@router.get("/admin/costs")
async def costs(app: App, who: Admin, days: Annotated[int, Query(ge=1, le=90)] = 30):
    return await admin.costs(app, days)


@router.patch("/admin/limits")
async def change_limits(body: LimitsBody, app: App, who: Admin):
    return {"limits": await admin.change_limits(app, who.user_id, body.model_dump(exclude_none=True))}
