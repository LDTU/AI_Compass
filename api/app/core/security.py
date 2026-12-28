"""Mật khẩu (argon2id), JWT EdDSA, mã hóa cột AES-256-GCM, HMAC tra cứu đăng nhập."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings
from app.core.errors import ApiError

ADULT_TTL = timedelta(hours=12)
CHILD_TTL = timedelta(hours=3)
REMEMBER_TTL = timedelta(days=30)  # người lớn chọn "nhớ trên máy này"
DEVICE = "device"  # thẻ gia đình: chỉ mở được hồ sơ bé, không thay được phụ huynh
ISSUER = "hoc-tro-ai"
_hasher = PasswordHasher()
# Băm sẵn để đăng nhập sai tài khoản tốn thời gian như sai mật khẩu
_DUMMY_HASH = _hasher.hash("không ai dùng mật khẩu này")


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    role: str


def _key(secret, name: str) -> bytes:
    raw = base64.b64decode(secret.get_secret_value())
    if len(raw) != 32:
        raise ValueError(f"{name} phải là 32 byte mã hóa base64")
    return raw


class Security:
    def __init__(self, settings: Settings) -> None:
        self._aes = AESGCM(_key(settings.enc_key, "ENC_KEY"))
        self._hmac = _key(settings.hmac_key, "HMAC_KEY")
        self._private = Ed25519PrivateKey.from_private_bytes(_key(settings.jwt_private_key, "JWT_PRIVATE_KEY"))
        self._public = self._private.public_key()

    # --- mật khẩu / PIN ---
    # Argon2 tốn khoảng 50 ms CPU: chạy ở luồng riêng để lượt nói của bé khác không phải chờ
    @staticmethod
    async def hash_password(password: str) -> str:
        return await asyncio.to_thread(_hasher.hash, password)

    @staticmethod
    async def verify_password(password: str, hashed: str | None) -> bool:
        try:
            return await asyncio.to_thread(_hasher.verify, hashed or _DUMMY_HASH, password) and hashed is not None
        except (VerificationError, InvalidHashError):
            return False

    # --- cột mã hóa ---
    def encrypt(self, text: str) -> bytes:
        nonce = os.urandom(12)
        return nonce + self._aes.encrypt(nonce, text.encode(), None)

    def decrypt(self, blob: bytes | None) -> str | None:
        return self._aes.decrypt(blob[:12], blob[12:], None).decode() if blob else None

    def login_hmac(self, login_id: str) -> bytes:
        return hmac.new(self._hmac, normalize_login(login_id).encode(), hashlib.sha256).digest()

    # --- token ---
    def issue_token(self, user_id: UUID, role: str, remember: bool = False) -> tuple[str, int]:
        ttl = CHILD_TTL if role == "student" else REMEMBER_TTL if remember else ADULT_TTL
        now = datetime.now(UTC)
        claims = {"iss": ISSUER, "sub": str(user_id), "role": role, "iat": now, "exp": now + ttl}
        return jwt.encode(claims, self._private, algorithm="EdDSA"), int(ttl.total_seconds())

    def read_token(self, token: str) -> Principal:
        try:
            claims = jwt.decode(
                token,
                self._public,
                algorithms=["EdDSA"],
                issuer=ISSUER,
                options={"require": ["sub", "exp", "role"]},
            )
            return Principal(UUID(claims["sub"]), claims["role"])
        except (jwt.InvalidTokenError, ValueError) as exc:
            raise ApiError("UNAUTHENTICATED") from exc


def normalize_login(login_id: str) -> str:
    """Email về chữ thường; số điện thoại Việt Nam về dạng 0xxxxxxxxx; tên quản trị viên (không có số) giữ nguyên chữ."""
    value = login_id.strip().lower()
    if "@" in value:
        return value
    digits = re.sub(r"\D", "", value)
    if not digits:
        return value
    return "0" + digits[2:] if digits.startswith("84") else digits
