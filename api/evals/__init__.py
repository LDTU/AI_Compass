"""Bộ đo cho các phần gọi LLM. Cấu hình lấy từ cùng các biến `.env` với ứng dụng."""

import os

from app.core.config import Settings
from app.core.llm_client import LLMClient, make_llm, make_openrouter


def _default(name: str):
    return Settings.model_fields[name].default


def default_model(variable: str, fallback: str) -> str:
    """Model mà ứng dụng sẽ dùng cho việc này (xem `Settings.models`)."""
    env = os.environ
    chosen = env.get(variable) or fallback
    if env.get("LLM_PROVIDER") == "openrouter" and "/" not in chosen:
        return env.get("CHAT_MODEL") or _default("chat_model")
    return chosen


def live_client(models: dict[str, str]) -> LLMClient:
    env = os.environ
    provider = env.get("LLM_PROVIDER", "anthropic")
    if provider == "openrouter":
        price = {
            "prompt": float(env.get("CHAT_PRICE_IN_USD_PER_MTOK") or _default("chat_price_in_usd_per_mtok")),
            "completion": float(env.get("CHAT_PRICE_OUT_USD_PER_MTOK") or _default("chat_price_out_usd_per_mtok")),
        }
        return make_openrouter(models, env.get("OPENROUTER_KEY", ""), price)
    return make_llm(
        provider,
        models,
        disable_thinking=env.get("LLM_DISABLE_THINKING", "true") != "false",
        base_url=env.get("LLM_BASE_URL", ""),
        api_key=env.get("LLM_API_KEY", ""),
    )
