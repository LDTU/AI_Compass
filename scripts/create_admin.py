"""Tạo tài khoản quản trị (trang /admin: chi phí AI, mức trần, khóa tài khoản giáo viên và gia đình),
hoặc đặt lại mật khẩu cho tài khoản đã có.

    uv run python ../scripts/create_admin.py quantri@example.com

Trang đăng ký không tạo được vai này. Mật khẩu hỏi lúc chạy, không truyền qua dòng lệnh vì lệnh nằm lại trong lịch sử shell.
Chạy trong Docker: docker compose run --rm migrate python ../scripts/create_admin.py <tên đăng nhập>
`--mat-khau-ngan` bỏ mức 12 ký tự: ai đoán ra cũng xem được chi phí, đổi được mức trần và khóa được tài khoản người khác,
nên chỉ dùng lúc thử hoặc trình diễn.
"""

from __future__ import annotations

from _common import owner_session  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
from getpass import getpass

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import Security
from app.models import User


async def main(login: str, password: str) -> None:
    security = Security(get_settings())
    async with owner_session() as db:
        user = await db.scalar(select(User).where(User.login_hmac == security.login_hmac(login)))
        if user and user.role != "admin":
            raise SystemExit("Địa chỉ này đã là tài khoản phụ huynh hoặc giáo viên. Hãy dùng địa chỉ khác.")
        if user is None:
            db.add(
                user := User(
                    role="admin",
                    nickname="Quản trị",
                    login_hmac=security.login_hmac(login),
                    contact_encrypted=security.encrypt(login.strip()),
                )
            )
        user.password_hash = await security.hash_password(password)
    print("Xong. Đăng nhập ở trang người lớn, trang quản trị nằm ở /admin")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("login", help="email, số điện thoại hoặc một tên không có chữ số")
    parser.add_argument("--mat-khau-ngan", action="store_true", help="cho phép mật khẩu dưới 12 ký tự")
    args = parser.parse_args()
    password = getpass("Mật khẩu (ít nhất 12 ký tự): ")
    if not password or (len(password) < 12 and not args.mat_khau_ngan):
        raise SystemExit("Mật khẩu cần ít nhất 12 ký tự.")
    if password != getpass("Gõ lại mật khẩu: "):
        raise SystemExit("Hai lần gõ không khớp.")
    asyncio.run(main(args.login, password))
