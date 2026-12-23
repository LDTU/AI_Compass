"""Tạo .env cho máy phát triển từ .env.example, với khóa bí mật sinh ngẫu nhiên. Không ghi đè .env đang có."""

from __future__ import annotations

import base64
import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    target = ROOT / ".env"
    if target.exists():
        raise SystemExit(".env đã có, không ghi đè")
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    text = re.sub(r"<32-byte-base64>", lambda _: base64.b64encode(secrets.token_bytes(32)).decode(), text)
    passwords: dict[str, str] = {}
    text = re.sub(r"<(\w+-password)>", lambda m: passwords.setdefault(m[1], secrets.token_hex(16)), text)
    target.touch(mode=0o600)
    target.write_text(text, encoding="utf-8")
    print("Đã tạo .env")


if __name__ == "__main__":
    main()
