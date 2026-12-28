"""Các phụ thuộc dùng chung của tiến trình API, dựng một lần khi khởi động."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID
from weakref import WeakValueDictionary

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import logging as log
from app.core.config import REPO_ROOT, Settings
from app.core.llm_client import LLMClient, make_llm
from app.core.mock_llm import MockLLMClient
from app.core.ratelimit import RateLimiter
from app.core.security import Security
from app.engine.stock_lines import StockLibrary, load_library
from app.services.content_store import ContentStore
from app.voice import VoiceProvider, make_voice

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"


class SessionLocks:
    """Một khóa cho mỗi phiên, tự mất khi không còn ai giữ."""

    def __init__(self) -> None:
        self._locks: WeakValueDictionary[UUID, asyncio.Lock] = WeakValueDictionary()

    def __getitem__(self, session_id: UUID) -> asyncio.Lock:
        lock = self._locks.get(session_id)
        if lock is None:
            self._locks[session_id] = lock = asyncio.Lock()
        return lock


@dataclass
class Container:
    settings: Settings
    sessionmaker: async_sessionmaker[AsyncSession]
    security: Security
    llm: LLMClient
    voice: VoiceProvider
    stock: StockLibrary
    content: ContentStore
    limiter: RateLimiter = field(default_factory=RateLimiter)
    analyzer_locks: SessionLocks = field(default_factory=lambda: SessionLocks())
    _tasks: set[asyncio.Task] = field(default_factory=set)
    analyzer_prompt: str = (PROMPTS / "analyzer_v2.txt").read_text(encoding="utf-8")
    author_prompt: str = (PROMPTS / "author_v1.txt").read_text(encoding="utf-8")
    reviewer_prompt: str = (PROMPTS / "reviewer_v1.txt").read_text(encoding="utf-8")
    speaker_prompt: str = (PROMPTS / "bo_speaker_v1.txt").read_text(encoding="utf-8")

    def spawn(self, coro: Coroutine, name: str) -> asyncio.Task:
        """Chạy nền trong tiến trình; giữ tham chiếu để task không bị thu gom và lỗi không bị nuốt."""
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._finished)
        return task

    def _finished(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (exc := task.exception()):
            try:
                raise exc
            except Exception:
                log.exception("background_task_failed", task=task.get_name())

    async def drain(self) -> None:
        """Chờ việc nền xong (test và lúc tắt máy)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)


def make_client(settings: Settings) -> LLMClient:
    """LLM thật theo cấu hình; `mock` do người gọi tự xử lý."""
    return make_llm(
        settings.llm_provider,
        {
            "analyzer": settings.llm_analyzer_model,
            "bo_speaker": settings.llm_speaker_model,
            "content_authoring": settings.authoring_model,
            "content_review": settings.review_model,
        },
        disable_thinking=settings.llm_disable_thinking,
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key.get_secret_value() if settings.llm_api_key else "",
    )


def build_container(settings: Settings, sessionmaker: async_sessionmaker[AsyncSession]) -> Container:
    llm = MockLLMClient() if settings.llm_provider == "mock" else make_client(settings)
    return Container(
        settings=settings,
        sessionmaker=sessionmaker,
        security=Security(settings),
        llm=llm,
        voice=make_voice(settings.voice_provider, settings.voice_models, settings.bo_voice_url),
        stock=load_library(REPO_ROOT / "content" / "stock_lines.yaml", settings.voice_id),
        content=ContentStore(sessionmaker, allow_draft=settings.allow_draft_content),
    )
