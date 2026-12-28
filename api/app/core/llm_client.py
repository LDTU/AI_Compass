"""Cổng ra LLM duy nhất. Engine chỉ biết `LLMClient`; đổi nhà cung cấp không đụng tới lõi.

`anthropic`: Claude qua SDK chính thức. Mặc định dùng model nhỏ/nhanh theo §14.1, tắt thinking và đặt
effort thấp vì lượt chat của trẻ có hạn 2 giây. `openai_compatible`: mọi API kiểu OpenAI
(`/chat/completions`, có `json_schema`). `mock`: chạy offline cho test, CI và phát triển.
"""

from __future__ import annotations

import base64
import json
import time
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import httpx


@dataclass
class LLMUsage:
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    cached_in: int = 0
    latency_ms: int = 0
    status: str = "ok"  # ok | timeout | error | fallback
    cost_usd: float | None = None  # số tiền nhà cung cấp tự báo; có thì dùng thay bảng giá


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

    async def compose_json(
        self,
        *,
        component: str,
        system: str,
        user: str,
        images: Sequence[bytes],
        schema: dict[str, Any],
        max_tokens: int,
        timeout_s: float,
    ) -> LLMResult:
        """Việc dài, không ai chờ từng giây: soạn bài từ tài liệu. `images` là ảnh JPEG của trang nguồn."""
        ...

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

    async def compose_json(self, *, component, system, user, images, schema, max_tokens, timeout_s) -> LLMResult:
        """Model lớn, có suy nghĩ. Bị từ chối nhầm thì `fallbacks` cho model khác làm lại ngay trong lời gọi."""
        started = time.monotonic()
        model = self.model_for(component)
        content: list[dict[str, Any]] = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _b64(image)}}
            for image in images
        ]
        try:
            async with self._client.with_options(timeout=timeout_s).beta.messages.stream(
                model=model,
                max_tokens=max_tokens,
                system=self._system(system),
                messages=[{"role": "user", "content": [*content, {"type": "text", "text": user}]}],
                thinking={"type": "adaptive"},
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                message = await stream.get_final_message()
        except self._sdk.APITimeoutError as exc:
            raise TimeoutError from exc
        except (self._sdk.APIStatusError, self._sdk.APIConnectionError, ValueError) as exc:
            raise LLMError("error", LLMUsage(model, latency_ms=_since(started), status="error")) from exc
        usage = _usage(model, message.usage, started)
        if message.stop_reason != "end_turn":
            usage.status = "error"
            raise LLMError("refused" if message.stop_reason == "refusal" else "error", usage)
        return LLMResult("".join(b.text for b in message.content if b.type == "text"), usage)

    async def aclose(self) -> None:
        await self._client.close()


class OpenAICompatibleClient:
    def __init__(
        self,
        models: dict[str, str],
        *,
        base_url: str,
        api_key: str,
        disable_thinking: bool = True,
        extra: dict[str, Any] | None = None,
    ) -> None:
        """`extra`: tham số riêng của nhà cung cấp, thay cho cách tắt suy luận mặc định bên dưới."""
        if not base_url or not api_key:
            raise RuntimeError("LLM_PROVIDER=openai_compatible cần LLM_BASE_URL và LLM_API_KEY")
        self._http = httpx.AsyncClient(base_url=base_url.rstrip("/") + "/", headers={"Authorization": f"Bearer {api_key}"})
        self._models = models
        # Quy ước của vLLM/SGLang. API của chính OpenAI không nhận tham số này: đặt LLM_DISABLE_THINKING=false
        self._extra: dict[str, Any] = {"chat_template_kwargs": {"enable_thinking": False}} if disable_thinking else {}
        if extra is not None:
            self._extra = extra
        # Phân loại thì không bốc thăm. Model có suy luận từ chối `temperature` nên chỉ gửi khi đã tắt suy luận.
        self._steady: dict[str, Any] = {"temperature": 0} if disable_thinking else {}

    def model_for(self, component: str) -> str:
        return self._models[component]

    def _body(
        self, model: str, system: str, user: str | list[dict[str, Any]], max_tokens: int, **more: Any
    ) -> dict[str, Any]:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        return {"model": model, "max_tokens": max_tokens, "messages": messages, **self._extra, **more}

    async def complete_json(self, *, component, system, user, schema, max_tokens, timeout_s) -> LLMResult:
        started = time.monotonic()
        model = self.model_for(component)
        output = {"type": "json_schema", "json_schema": {"name": component, "strict": True, "schema": schema}}
        body = self._body(model, system, user, max_tokens, response_format=output, **self._steady)
        try:
            response = await self._http.post("chat/completions", json=body, timeout=timeout_s)
            response.raise_for_status()
            data = response.json()
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
        except httpx.TimeoutException as exc:
            raise TimeoutError from exc
        except (httpx.HTTPError, ValueError, LookupError) as exc:
            raise LLMError("error", LLMUsage(model, latency_ms=_since(started), status="error")) from exc
        usage = _openai_usage(model, data.get("usage"), started)
        if choice.get("finish_reason") != "stop":  # length, content_filter…
            usage.status = "error"
            raise LLMError("refused" if choice.get("finish_reason") == "content_filter" else "error", usage)
        return LLMResult(text, usage)

    async def compose_json(self, *, component, system, user, images, schema, max_tokens, timeout_s) -> LLMResult:
        parts = [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_b64(image)}"}} for image in images]
        content = [*parts, {"type": "text", "text": user}] if parts else user
        return await self.complete_json(
            component=component, system=system, user=content, schema=schema, max_tokens=max_tokens, timeout_s=timeout_s
        )

    async def stream_text(self, *, component, system, user, max_tokens, timeout_s, on_usage) -> AsyncIterator[str]:
        started = time.monotonic()
        model = self.model_for(component)
        body = self._body(model, system, user, max_tokens, stream=True, stream_options={"include_usage": True})
        raw_usage, finish = None, None
        try:
            async with self._http.stream("POST", "chat/completions", json=body, timeout=timeout_s) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:") or (payload := line[5:].strip()) == "[DONE]":
                        continue
                    event = json.loads(payload)
                    raw_usage = event.get("usage") or raw_usage
                    for choice in event.get("choices") or []:
                        finish = choice.get("finish_reason") or finish
                        if text := (choice.get("delta") or {}).get("content"):
                            yield text
        except (httpx.HTTPError, ValueError) as exc:
            on_usage(LLMUsage(model, latency_ms=_since(started), status="error"))
            raise LLMError("error") from exc
        usage = _openai_usage(model, raw_usage, started)
        if finish == "content_filter":
            usage.status = "error"
            on_usage(usage)
            raise LLMError("refused", usage)
        on_usage(usage)

    async def aclose(self) -> None:
        await self._http.aclose()


OPENROUTER_URL = "https://openrouter.ai/api/v1"


def make_openrouter(models: dict[str, str], api_key: str, max_price: dict[str, float]) -> OpenAICompatibleClient:
    """`usage.include`: phản hồi kèm số tiền thật. `data_collection: deny`: chỉ đi qua nơi cam kết không giữ lại lời gửi
    lên để huấn luyện. `max_price` (USD cho một triệu token): cùng một model mà nơi đắt nhất gấp hơn 40 lần nơi rẻ nhất, nên
    chọn nơi nhanh nhất trong những nơi vừa giá. Không gửi HTTP-Referer hay X-Title: lời gọi không kèm tên dự án."""
    extra = {
        "reasoning": {"enabled": False},
        "usage": {"include": True},
        "provider": {"data_collection": "deny", "require_parameters": True, "sort": "latency", "max_price": max_price},
    }
    return OpenAICompatibleClient(models, base_url=OPENROUTER_URL, api_key=api_key, extra=extra)


def make_llm(
    provider: str, models: dict[str, str], *, disable_thinking: bool = True, base_url: str = "", api_key: str = ""
) -> LLMClient:
    """Nhà cung cấp thật. `mock` do container tự dựng."""
    if provider == "openai_compatible":
        return OpenAICompatibleClient(models, base_url=base_url, api_key=api_key, disable_thinking=disable_thinking)
    return AnthropicClient(models, disable_thinking=disable_thinking)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _since(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _usage(model: str, usage: Any, started: float) -> LLMUsage:
    cached = usage.cache_read_input_tokens or 0
    written = usage.cache_creation_input_tokens or 0
    return LLMUsage(model, usage.input_tokens + cached + written, usage.output_tokens, cached, _since(started))


def _openai_usage(model: str, usage: dict[str, Any] | None, started: float) -> LLMUsage:
    usage = usage or {}
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    return LLMUsage(
        model, usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0, cached, _since(started),
        cost_usd=usage.get("cost"),
    )  # fmt: skip
