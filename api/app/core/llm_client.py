"""Cổng ra LLM duy nhất. Engine chỉ biết `LLMClient`; đổi nhà cung cấp không đụng tới lõi.

`anthropic`: Claude qua SDK chính thức. Mặc định dùng model nhỏ/nhanh theo §14.1, tắt thinking và đặt
effort thấp vì lượt chat của trẻ có hạn 1,2 giây. `mock`: chạy offline cho test, CI và phát triển.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass
class LLMUsage:
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    cached_in: int = 0
    latency_ms: int = 0
    status: str = "ok"  # ok | timeout | error | fallback


@dataclass
class LLMResult:
    text: str
    usage: LLMUsage


class LLMError(Exception):
    def __init__(self, status: str, usage: LLMUsage | None = None) -> None:
        super().__init__(status)
        self.status = status  # refused | error
        self.usage = usage


class LLMClient(Protocol):
    def model_for(self, component: str) -> str: ...

    async def complete_json(
        self,
        *,
        component: str,
        system: str,
        user: str,
        schema: dict[str, Any],
        max_tokens: int,
        timeout_s: float,
    ) -> LLMResult: ...

    def stream_text(
        self,
        *,
        component: str,
        system: str,
        user: str,
        max_tokens: int,
        timeout_s: float,
        on_usage: Callable[[LLMUsage], None],
    ) -> AsyncIterator[str]: ...

    async def aclose(self) -> None: ...


class AnthropicClient:
    def __init__(self, models: dict[str, str], *, disable_thinking: bool = True) -> None:
        import anthropic

        self._sdk = anthropic
        # Không tự thử lại: retry sẽ vượt hạn giờ của lượt. Đường lui là stock line.
        self._client = anthropic.AsyncAnthropic(max_retries=0)
        self._models = models
        self._extra: dict[str, Any] = {"output_config": {"effort": "low"}}
        if disable_thinking:
            self._extra["thinking"] = {"type": "disabled"}

    def model_for(self, component: str) -> str:
        return self._models[component]

    def _system(self, text: str) -> list[dict[str, Any]]:
        return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]

    async def complete_json(self, *, component, system, user, schema, max_tokens, timeout_s) -> LLMResult:
        started = time.monotonic()
        model = self.model_for(component)
        extra = {
            **self._extra,
            "output_config": {
                **self._extra["output_config"],
                "format": {"type": "json_schema", "schema": schema},
            },
        }
        try:
            message = await self._client.with_options(timeout=timeout_s).messages.create(
                model=model,
                max_tokens=max_tokens,
                system=self._system(system),
                messages=[{"role": "user", "content": user}],
                **extra,
            )
        except self._sdk.APITimeoutError as exc:
            raise TimeoutError from exc
        except (self._sdk.APIStatusError, self._sdk.APIConnectionError) as exc:
            raise LLMError("error", LLMUsage(model, latency_ms=_since(started), status="error")) from exc
        usage = _usage(model, message.usage, started)
        if message.stop_reason != "end_turn":  # refusal, max_tokens, schema_enforcement_failed…
            usage.status = "error"
            raise LLMError("refused" if message.stop_reason == "refusal" else "error", usage)
        return LLMResult("".join(b.text for b in message.content if b.type == "text"), usage)

    async def stream_text(self, *, component, system, user, max_tokens, timeout_s, on_usage) -> AsyncIterator[str]:
        started = time.monotonic()
        model = self.model_for(component)
        try:
            async with self._client.with_options(timeout=timeout_s).messages.stream(
                model=model,
                max_tokens=max_tokens,
                system=self._system(system),
                messages=[{"role": "user", "content": user}],
                **self._extra,
            ) as stream:
                async for text in stream.text_stream:
                    yield text
                final = await stream.get_final_message()
        except (self._sdk.APIStatusError, self._sdk.APIConnectionError) as exc:
            on_usage(LLMUsage(model, latency_ms=_since(started), status="error"))
            raise LLMError("error") from exc
        usage = _usage(model, final.usage, started)
        if final.stop_reason == "refusal":
            usage.status = "error"
            on_usage(usage)
            raise LLMError("refused", usage)
        on_usage(usage)

    async def aclose(self) -> None:
        await self._client.close()


def _since(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _usage(model: str, usage: Any, started: float) -> LLMUsage:
    cached = usage.cache_read_input_tokens or 0
    written = usage.cache_creation_input_tokens or 0
    return LLMUsage(model, usage.input_tokens + cached + written, usage.output_tokens, cached, _since(started))
