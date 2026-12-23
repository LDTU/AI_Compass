"""Xuất CSV lớp cho giáo viên champion, đóng ZIP mã hóa AES. Gửi mật khẩu qua kênh khác với file.

uv run python ../scripts/export_champion_csv.py --invite-code 4A3XK9 --from 2027-02-01 --to 2027-02-14 --out lop.zip
"""

from __future__ import annotations

from _common import owner_session  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
import secrets
from datetime import date
from pathlib import Path

import pyzipper
from sqlalchemy import select

from app.models import SchoolClass
from app.reporting.csv_export import export


async def main(args: argparse.Namespace) -> None:
    async with owner_session() as db:
        class_id = await db.scalar(select(SchoolClass.id).where(SchoolClass.invite_code == args.invite_code.upper()))
        if class_id is None:
            raise SystemExit("Không có lớp với mã này")
        text, included, excluded = await export(db, class_id, args.start, args.end, args.view)
    password = secrets.token_urlsafe(12)
    with pyzipper.AESZipFile(args.out, "w", compression=pyzipper.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as archive:
        archive.setpassword(password.encode())
        archive.writestr(f"lop_{args.start}_{args.end}_{args.view}.csv", text.encode("utf-8"))
    print(f"{args.out}: {included} bé; {excluded} bé không có trong file vì gia đình chưa đồng ý chia sẻ")
    print(f"Mật khẩu (gửi qua kênh khác): {password}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--invite-code", required=True)
    parser.add_argument("--from", dest="start", type=date.fromisoformat, required=True)
    parser.add_argument("--to", dest="end", type=date.fromisoformat, required=True)
    parser.add_argument("--view", choices=["student", "class_summary"], default="student")
    parser.add_argument("--out", type=Path, required=True)
    asyncio.run(main(parser.parse_args()))
