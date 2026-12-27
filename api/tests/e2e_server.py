"""API thật + PostgreSQL thật + LLM giả lập, cho Playwright (web/e2e). Tự xóa DB khi dừng.
Có model giọng nói (scripts/fetch_voice_models.py) thì nghe và nói thật, chưa có thì giả lập.

uv run python -m tests.e2e_server [port]
"""

import asyncio
import sys

import uvicorn

from app.core.config import Settings
from app.core.ratelimit import RateLimiter
from app.main import create_app
from tests import db as db_tools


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
        await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")).serve()
    finally:
        await db_tools.drop(database)


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 8765))
