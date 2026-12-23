"""API thật + PostgreSQL thật + LLM và giọng nói giả lập, cho Playwright (web/e2e). Tự xóa DB khi dừng.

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
        app = create_app(Settings(_env_file=None, **env))
        RateLimiter.hit = lambda *a, **k: None  # mọi test chạy từ cùng một IP
        await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")).serve()
    finally:
        await db_tools.drop(database)


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 8765))
