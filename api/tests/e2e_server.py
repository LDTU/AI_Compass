"""API thật + PostgreSQL thật + LLM giả lập, cho Playwright (web/e2e). Tự xóa DB khi dừng.
Có model giọng nói (scripts/fetch_voice_models.py) thì nghe và nói thật, chưa có thì giả lập.

uv run python -m tests.e2e_server [port]
"""

import asyncio
import sys
import tempfile
from pathlib import Path

import uvicorn
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.authoring.publisher import publish_once
from app.core.config import Settings
from app.core.ratelimit import RateLimiter
from app.core.security import Security
from app.main import create_app
from tests import db as db_tools


async def publish_forever(owner_url: str, settings: Settings) -> None:
    """Thay cho scripts/publish_lessons.py --watch, ghi YAML ra thư mục tạm."""
    sessions = async_sessionmaker(create_async_engine(owner_url), expire_on_commit=False, class_=AsyncSession)
    with tempfile.TemporaryDirectory() as folder:
        while True:
            await publish_once(sessions, Security(settings), Path(folder))
            await asyncio.sleep(0.3)


async def main(port: int) -> None:
    if not db_tools.ADMIN_URL:
        raise SystemExit("cần TEST_DATABASE_ADMIN_URL")
    database = await db_tools.create()
    try:
        env = {k.lower(): v for k, v in database.env.items() if k != "DATABASE_OWNER_URL"}
        settings = Settings(_env_file=None, **env)
        if (settings.voice_models / "tts").exists():
            settings.voice_provider = "local"
        app = create_app(settings)
        RateLimiter.hit = lambda *a, **k: None  # mọi test chạy từ cùng một IP
        publisher = asyncio.create_task(publish_forever(database.owner_url, settings))
        await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")).serve()
        publisher.cancel()
    finally:
        await db_tools.drop(database)


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 8765))
