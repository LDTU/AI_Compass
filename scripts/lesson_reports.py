"""Gom lỗi giáo viên báo ở bài soạn từ tài liệu (§11.9.7), theo nhóm. Chạy bằng role app_owner.

uv run python ../scripts/lesson_reports.py                 # lỗi chưa xử lý, gom theo loại
uv run python ../scripts/lesson_reports.py --json          # nguyên dữ liệu, để đưa vào bộ trang mẫu
uv run python ../scripts/lesson_reports.py --done 3f2a…    # đánh dấu đã sửa (mã đầy đủ hoặc 8 ký tự đầu)
"""

from __future__ import annotations

from _common import owner_session  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
import json
from itertools import groupby

from sqlalchemy import Text, cast, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DraftReport

KINDS = {
    "wrong_math": "Sai Toán",
    "unclear": "Khó hiểu, vô nghĩa",
    "off_page": "Không có trong trang đã chọn",
    "false_alarm": "Máy báo nhầm",
    "too_hard": "Không hợp lớp",
    "other": "Khác",
}


async def pending(db: AsyncSession) -> list[dict]:
    rows = await db.execute(select(DraftReport.__table__).where(DraftReport.resolved_at.is_(None)))
    order = list(KINDS)
    return sorted((dict(r) for r in rows.mappings()), key=lambda r: (order.index(r["kind"]), r["created_at"]))


async def resolve(db: AsyncSession, ids: list[str]) -> int:
    key = cast(DraftReport.id, Text)
    match = or_(*(key.startswith(i.lower(), autoescape=True) for i in ids))
    done = await db.execute(
        update(DraftReport).where(match, DraftReport.resolved_at.is_(None)).values(resolved_at=func.now())
    )
    return done.rowcount


def show(rows: list[dict]) -> str:
    lines = [f"{len(rows)} lỗi chưa xử lý"]
    for kind, group in groupby(rows, key=lambda r: r["kind"]):
        items = list(group)
        lines.append(f"\n{KINDS[kind]}: {len(items)}")
        for r in items:
            shot, text = r["snapshot_json"], r["snapshot_json"].get("text") or {}
            where = f"phần {r['part']}" if r["part"] else "cả bài"
            head = f"{str(r['id'])[:8]}  {r['created_at']:%d/%m/%Y}  lớp {shot['grade']}, {where}"
            lines.append(f"  {head}: {text.get('title') or 'trang bị AI từ chối'}")
            lines += [f"      Giáo viên: {r['note']}"] if r["note"] else []
            lines += [f"      Quy tắc: {text['rule']}"] if "rule" in text else []
            lines += [f"      Máy kiểm: {f['message']}" for f in shot["findings"] if kind == "false_alarm"]
            lines += [f"      AI soát: {n['message']}" for n in shot["review"] if kind == "false_alarm"]
            lines.append(f"      Soạn bằng: {shot['ai_version'] or 'không rõ'}")
    return "\n".join(lines)


async def main(args: argparse.Namespace) -> None:
    if args.done and any(len(i) < 8 for i in args.done):
        raise SystemExit("Mã cần ít nhất 8 ký tự")
    async with owner_session() as db:
        if args.done:
            print(f"Đã đánh dấu {await resolve(db, args.done)} lỗi")
            return
        rows = await pending(db)
    print(json.dumps(rows, ensure_ascii=False, indent=1, default=str) if args.json else show(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--done", nargs="+", metavar="MÃ")
    asyncio.run(main(parser.parse_args()))
