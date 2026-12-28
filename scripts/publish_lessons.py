"""Phát hành bài giáo viên đã duyệt từ tài liệu tải lên (§11.9.4): ghi YAML vào content/tai-len/ rồi nạp vào kho.
Chạy bằng role app_owner.

    uv run python ../scripts/publish_lessons.py            # một lượt rồi thoát
    uv run python ../scripts/publish_lessons.py --watch    # chạy mãi, dùng trong Docker
"""

from __future__ import annotations

from _common import ROOT  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
import os

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.authoring.publisher import publish_once
from app.core import logging as log
from app.core.config import get_settings
from app.core.security import Security

EVERY_S = 3


async def main(watch: bool) -> None:
    url = os.environ.get("DATABASE_OWNER_URL")
    if not url:
        raise SystemExit("Thiếu DATABASE_OWNER_URL (role app_owner)")
    log.setup()
    engine = create_async_engine(url, pool_pre_ping=True)
    sessions, security = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession), Security(get_settings())
    log.info("publisher_started", watch=watch, folder=str((ROOT / "content" / "tai-len").relative_to(ROOT)))
    while True:
        try:
            count = await publish_once(sessions, security)
        except Exception:
            if not watch:
                raise
            log.exception("publish_failed")
            count = 0
        if not watch:
            print(f"{count} bài")
            break
        await asyncio.sleep(EVERY_S)
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--watch", action="store_true")
    asyncio.run(main(parser.parse_args().watch))
