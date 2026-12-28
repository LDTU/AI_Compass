"""Kiểm toán rồi phát hành nội dung YAML vào kho tĩnh (chạy bằng role app_owner).

    uv run python ../scripts/seed_content.py --approver <login giáo viên>          # nội dung đã duyệt
    uv run python ../scripts/seed_content.py --allow-draft                         # bản nháp, chỉ cho dev/demo

Nội dung đã phát hành là bất biến: cùng content_version mà nội dung khác đi thì dừng, phải tăng phiên bản.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "api"), str(ROOT)]

from content.audit import audit_bundle, audit_stock, audit_together  # noqa: E402
from content.schema import load_all, load_stock  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from app.authoring.seeding import SeedError, seed  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.security import Security  # noqa: E402


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--allow-draft", action="store_true", help="cho phép nạp nội dung giáo viên chưa duyệt")
    parser.add_argument("--approver", help="login của giáo viên đã duyệt")
    args = parser.parse_args()

    bundles, stock = load_all(), load_stock()
    findings = [f for b in bundles for f in audit_bundle(b)] + audit_together(bundles) + audit_stock(stock)
    if blocking := [f for f in findings if f.blocking]:
        print(*blocking, sep="\n")
        raise SeedError("Kiểm toán không đạt, chưa nạp gì.")
    drafts = {b.topic.topic: b.is_draft or not stock.teacher_approved for b in bundles}
    draft = any(drafts.values())
    if draft and not args.allow_draft:
        raise SeedError("Có nội dung giáo viên chưa duyệt (teacher_approved: false). Môi trường thử: thêm --allow-draft.")
    settings = get_settings()
    if draft and settings.app_env == "prod":
        raise SeedError("APP_ENV=prod không nhận bản nháp: nạp vào thì bài đang chạy bị tắt và bé không còn bài nào.")

    engine = create_async_engine(os.environ["DATABASE_OWNER_URL"])
    async with AsyncSession(engine, expire_on_commit=False) as db, db.begin():
        for bundle in bundles:
            t = bundle.topic
            result = await seed(db, bundle, Security(settings), args.approver, draft=drafts[t.topic])
            print(f"{t.topic} {t.content_version}{' (bản nháp)' if drafts[t.topic] else ''}: {result}")
    await engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
