"""Mức trần và công tắc mà quản trị viên chỉnh lúc chạy (§11.10.6). Chưa chỉnh thì lấy từ .env."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.cost_logger import Budget, family_spent
from app.models import AppSetting


@dataclass(frozen=True)
class Limits:
    chat_enabled: bool
    chat_daily_turns: int
    family_monthly_cap_vnd: float
    system_monthly_cap_vnd: float


async def load(db: AsyncSession, settings: Settings) -> Limits:
    saved = {row.key: row.value_json for row in await db.scalars(select(AppSetting))}
    return Limits(**{key: saved.get(key, getattr(settings, key)) for key in Limits.__dataclass_fields__})


async def save(db: AsyncSession, changes: dict[str, Any], admin_id: UUID) -> None:
    for key, value in changes.items():
        row = insert(AppSetting).values(key=key, value_json=value, updated_by=admin_id)
        same = {"value_json": row.excluded.value_json, "updated_by": admin_id, "updated_at": func.now()}
        await db.execute(row.on_conflict_do_update(index_elements=["key"], set_=same))


def view(limits: Limits) -> dict[str, Any]:
    return asdict(limits)


async def budget(db: AsyncSession, settings: Settings, family_id: UUID | None, session_spent: float = 0) -> Budget:
    cap = (await load(db, settings)).family_monthly_cap_vnd
    return Budget(settings, session_spent, await family_spent(db, family_id), family_cap=cap)
