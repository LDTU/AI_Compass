"""Alembic chạy bằng role app_owner (DATABASE_OWNER_URL). DDL là SQL thuần, chép từ plan §12.2."""

import asyncio
import os

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine


def run(connection) -> None:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


async def main() -> None:
    engine = create_async_engine(os.environ["DATABASE_OWNER_URL"])
    async with engine.connect() as connection:
        await connection.run_sync(run)
    await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Chưa hỗ trợ --sql: migration nạp trực tiếp file trong migrations/sql")
asyncio.run(main())
