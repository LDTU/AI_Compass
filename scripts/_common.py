"""Phần dùng chung của các script vận hành. Chạy từ thư mục api: uv run python ../scripts/<tên>.py"""

from __future__ import annotations

import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "api"), str(ROOT)]

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402


@asynccontextmanager
async def owner_session() -> AsyncIterator[AsyncSession]:
    """Một transaction bằng role app_owner (DATABASE_OWNER_URL)."""
    url = os.environ.get("DATABASE_OWNER_URL")
    if not url:
        raise SystemExit("Thiếu DATABASE_OWNER_URL (role app_owner)")
    engine = create_async_engine(url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as db, db.begin():
            yield db
    finally:
        await engine.dispose()
