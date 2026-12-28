"""Chi phí AI cho quản trị viên (§11.10.6). Chỉ có số: không có lời bé, không có tên; mỗi gia đình là một mã ngắn."""

from __future__ import annotations

from calendar import monthrange
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import case, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import logging as log
from app.core.cost_logger import VN_TIME, this_month
from app.models import BoChat, ChatMessage, KnowledgeRow, LlmUsage
from app.services import documents, limits
from app.services.container import Container

_U = LlmUsage
_COST = func.coalesce(func.sum(_U.cost_vnd), 0)
_SUMS = {
    "calls": func.count(),
    "tokens_in": func.coalesce(func.sum(_U.tokens_in), 0),
    "tokens_out": func.coalesce(func.sum(_U.tokens_out), 0),
    "audio_ms": func.coalesce(func.sum(_U.audio_ms), 0),
    "tts_chars": func.coalesce(func.sum(_U.tts_chars), 0),
    "errors": func.count(case((_U.request_status != "ok", 1))),
    "latency_ms": func.percentile_cont(0.5).within_group(_U.latency_ms),
    "cost_vnd": _COST,
}
_LESSON = ("analyzer", "bo_speaker", "quiz_phrasing")


async def costs(app: Container, days: int) -> dict[str, Any]:
    midnight = datetime.now(VN_TIME).replace(hour=0, minute=0, second=0, microsecond=0)
    since = midnight - timedelta(days=days - 1)
    month = this_month()
    async with app.sessionmaker() as db:
        spent = await _spent(db, month)
        out = {
            "days": days,
            "since": since.date().isoformat(),
            "today_vnd": await _spent(db, midnight),
            "month_vnd": spent,
            "last_month_vnd": await _spent(db, (month - timedelta(days=1)).replace(day=1), month),
            "forecast_vnd": forecast(spent, datetime.now(VN_TIME)),
            "total_vnd": await _spent(db),
            "units": await _units(db, since),
            "range": (await _grouped(db, since))[0],
            "by_day": await _by_day(db, since, days),
            "by_model": await _grouped(db, since, _U.component, _U.model_or_provider),
            "families": await _families(app, db),
            "activity": await _activity(db, midnight),
            "limits": limits.view(await limits.load(db, app.settings)),
        }
    out["has_key"] = app.settings.openrouter_key is not None
    out["lesson_mock"] = app.settings.llm_provider == "mock"
    out["usd_vnd"] = app.settings.usd_vnd
    out["chat_model"] = app.chat_llm.model_for("bo_chat")
    out["embed_model"] = app.embedder.name
    return out


async def _spent(db: AsyncSession, since: datetime | None = None, until: datetime | None = None) -> float:
    query = select(_COST)
    if since:
        query = query.where(_U.created_at >= since)
    if until:
        query = query.where(_U.created_at < until)
    return float(await db.scalar(query) or 0)


def forecast(spent: float, at: datetime) -> float | None:
    """Tiền cả tháng nếu cứ dùng như từ đầu tháng tới giờ. Hai ngày đầu tháng thì chưa đủ để đoán."""
    passed = at.day - 1 + (at.hour * 60 + at.minute) / 1440
    return None if passed < 2 else round(spent / passed * monthrange(at.year, at.month)[1], 2)


async def _units(db: AsyncSession, since: datetime) -> dict[str, int]:
    """Số lần làm từng việc, để chia ra tiền trung bình. Chỉ đếm buổi học và lượt trò chuyện có gọi AI."""
    turns, sessions = (
        await db.execute(
            select(
                func.count(case((_U.component == "bo_chat", 1))),
                func.count(distinct(case((_U.component.in_(_LESSON), _U.session_id)))),
            ).where(_U.created_at >= since)
        )
    ).one()
    return {"chat": turns, "lesson": sessions, "authoring": await documents.count_drafts(db, since)}


async def _grouped(db: AsyncSession, since: datetime, *keys: Any) -> list[dict[str, Any]]:
    query = select(*keys, *(column.label(name) for name, column in _SUMS.items())).where(_U.created_at >= since)
    rows = (await db.execute(query.group_by(*keys).order_by(_COST.desc(), func.count().desc()))).mappings().all()
    return [
        {
            **{k: v for k, v in row.items() if k not in ("cost_vnd", "latency_ms")},
            "cost_vnd": float(row["cost_vnd"]),
            "latency_ms": None if row["latency_ms"] is None else round(row["latency_ms"]),
        }
        for row in rows
    ]


async def _by_day(db: AsyncSession, since: datetime, days: int) -> list[dict[str, Any]]:
    """Đủ mọi ngày trong khoảng, ngày không dùng thì bằng 0: thiếu ngày làm biểu đồ co lại và đọc sai."""
    date = func.date(func.timezone("Asia/Ho_Chi_Minh", _U.created_at))
    tokens = func.sum(_U.tokens_in + _U.tokens_out)
    query = select(date, _U.component, _COST, tokens).where(_U.created_at >= since).group_by(date, _U.component)
    out = {
        (since + timedelta(days=i)).date(): {"costs": {}, "tokens": 0, "calls": 0} for i in range(days)
    }  # fmt: skip
    for at, component, cost, used in (await db.execute(query)).all():
        if at in out:
            out[at]["costs"][component] = float(cost)
            out[at]["tokens"] += int(used)
    return [{"date": at.isoformat(), "costs": v["costs"], "tokens": v["tokens"]} for at, v in out.items()]


async def _families(app: Container, db: AsyncSession) -> list[dict[str, Any]]:
    """Mười gia đình dùng nhiều nhất tháng này, để thấy ai sắp chạm trần."""
    query = select(_U.family_id, func.count(), _COST).where(_U.created_at >= this_month(), _U.family_id.is_not(None))
    rows = await db.execute(query.group_by(_U.family_id).order_by(_COST.desc()).limit(10))
    return [{"code": family_code(app, key), "calls": calls, "cost_vnd": float(cost)} for key, calls, cost in rows]


def family_code(app: Container, family_id: UUID) -> str:
    return app.security.login_hmac(f"family:{family_id}").hex()[:6].upper()


async def _activity(db: AsyncSession, midnight: datetime) -> dict[str, int]:
    kid = (ChatMessage.speaker == "kid", ChatMessage.created_at >= midnight)
    children, messages, voice = (
        await db.execute(
            select(
                func.count(distinct(BoChat.id)),
                func.count(ChatMessage.id),
                func.count(case((ChatMessage.input_mode == "voice", 1))),
            )
            .select_from(ChatMessage)
            .join(BoChat, BoChat.id == ChatMessage.chat_id)
            .where(*kid)
        )
    ).one()
    notes = await db.scalar(select(func.count()).select_from(KnowledgeRow))
    return {"children_today": children, "messages_today": messages, "voice_today": voice, "notes": notes or 0}


async def change_limits(app: Container, admin_id: UUID, changes: dict[str, Any]) -> dict[str, Any]:
    async with app.sessionmaker.begin() as db:
        await limits.save(db, changes, admin_id)
        log.info("limits_changed", keys=",".join(sorted(changes)))
        return limits.view(await limits.load(db, app.settings))
