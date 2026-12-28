"""Quy đổi chi phí sang VND và cầu dao ngân sách (§5.7, S20)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.llm_client import LLMUsage
from app.models import LlmUsage

VN_TIME = timezone(timedelta(hours=7))  # trần tháng tính theo lịch Việt Nam

# Ước lượng trần cho call kế tiếp: dự trữ trước khi gọi, không phải trừ sau
_RESERVE_TOKENS = {
    "analyzer": (2_000, 200),
    "bo_speaker": (1_500, 120),
    "content_authoring": (20_000, 12_000),
    "content_review": (20_000, 4_000),
    "bo_chat": (2_500, 300),
}


@dataclass
class Budget:
    """Ngân sách còn lại của phiên trong một lượt. Hết ngân sách thì Bơ chỉ dùng câu soạn sẵn."""

    settings: Settings
    session_spent: float
    family_spent: float
    added: float = 0.0
    family_cap: float | None = None  # quản trị viên đã đổi mức trần (services/limits.py)

    def allows(self, component: str, *, audio_ms: int = 0, chars: int = 0) -> bool:
        s = self.settings
        if component in _RESERVE_TOKENS:
            estimate = _price(s, component, *_RESERVE_TOKENS[component])
        elif component == "stt":
            estimate = s.stt_vnd_per_minute * audio_ms / 60_000
        else:
            estimate = s.tts_vnd_per_1k_chars * chars / 1000
        return (
            self.session_spent + self.added + estimate <= s.session_cost_cap_vnd
            and self.family_spent + self.added + estimate
            <= (s.family_monthly_cap_vnd if self.family_cap is None else self.family_cap)
        )


def token_cost(s: Settings, tokens_in: int, tokens_out: int) -> float:
    usd = (tokens_in * s.llm_price_in_usd_per_mtok + tokens_out * s.llm_price_out_usd_per_mtok) / 1_000_000
    return usd * s.usd_vnd


def _price(s: Settings, component: str, tokens_in: int, tokens_out: int) -> float:
    """Bảng giá theo việc: soạn bài và trò chuyện chạy model khác nên giá khác. Qua OpenRouter thì mọi việc chung một mức
    giá trần. Chỉ dùng để ước lượng trước khi gọi, và khi nhà cung cấp không báo số tiền."""
    chat = (s.chat_price_in_usd_per_mtok, s.chat_price_out_usd_per_mtok)
    authoring = (s.llm_authoring_price_in_usd_per_mtok, s.llm_authoring_price_out_usd_per_mtok)
    own = {
        "content_authoring": authoring,
        "content_review": authoring,
        "bo_chat": chat,
    }.get(component)
    if s.llm_provider == "openrouter":
        own = chat
    if own is None:
        return token_cost(s, tokens_in, tokens_out)
    return (tokens_in * own[0] + tokens_out * own[1]) / 1_000_000 * s.usd_vnd


def this_month() -> datetime:
    return datetime.now(VN_TIME).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def system_spent(db: AsyncSession) -> float:
    query = select(func.coalesce(func.sum(LlmUsage.cost_vnd), 0)).where(LlmUsage.created_at >= this_month())
    return float(await db.scalar(query) or 0)


async def family_spent(db: AsyncSession, family_id: UUID | None) -> float:
    if family_id is None:
        return 0.0
    query = select(func.coalesce(func.sum(LlmUsage.cost_vnd), 0))
    return float(await db.scalar(query.where(LlmUsage.family_id == family_id, LlmUsage.created_at >= this_month())) or 0)


def llm_row(s: Settings, component: str, mode: str, usage: LLMUsage) -> LlmUsage:
    tokens = usage.tokens_in, usage.tokens_out
    if usage.status == "timeout" and not any(tokens):  # bị ngắt nên không có số liệu: tính theo mức dự trữ, thà dư
        tokens = _RESERVE_TOKENS[component]
    if usage.model.startswith("mock-"):
        cost = 0.0
    elif usage.cost_usd is not None:
        cost = usage.cost_usd * s.usd_vnd
    else:
        cost = _price(s, component, *tokens)
    return LlmUsage(
        component=component,
        call_mode=mode,
        model_or_provider=usage.model,
        tokens_in=tokens[0],
        tokens_out=tokens[1],
        cache_hit=usage.cached_in > 0,
        request_status=usage.status,
        latency_ms=usage.latency_ms,
        cost_vnd=Decimal(str(round(cost, 2))),
        cost_usd=None if usage.cost_usd is None else Decimal(str(round(usage.cost_usd, 8))),
    )


def voice_row(
    s: Settings, component: str, provider: str, *, audio_ms: int = 0, chars: int = 0, status: str = "ok"
) -> LlmUsage:
    cost = s.stt_vnd_per_minute * audio_ms / 60_000 if component == "stt" else s.tts_vnd_per_1k_chars * chars / 1000
    return LlmUsage(
        component=component,
        call_mode="sync",
        model_or_provider=provider,
        audio_ms=audio_ms or None,
        tts_chars=chars or None,
        request_status=status,
        cost_vnd=Decimal(str(round(cost, 2))),
    )
