"""Dựng một DB tạm thật (PostgreSQL 16) cho test tích hợp: 2 role, migration, seed bản nháp."""

from __future__ import annotations

import base64
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import asyncpg

API = Path(__file__).resolve().parents[1]
ADMIN_URL = os.environ.get("TEST_DATABASE_ADMIN_URL", "")  # vd postgresql://postgres@127.0.0.1:5432/postgres
PASSWORD = "test-only"


def key(byte: int) -> str:
    return base64.b64encode(bytes([byte]) * 32).decode()


@dataclass
class TestDb:
    name: str
    owner_url: str
    runtime_url: str
    admin_url: str

    @property
    def env(self) -> dict[str, str]:
        return {
            "APP_ENV": "test",
            "DATABASE_URL": self.runtime_url,
            "DATABASE_OWNER_URL": self.owner_url,
            "ENC_KEY": key(1),
            "HMAC_KEY": key(2),
            "JWT_PRIVATE_KEY": key(3),
            "ALLOW_DRAFT_CONTENT": "true",
            "DEMO_MODE": "true",
            "CORS_ORIGINS": "http://localhost:3000",
        }

    def run(self, *args: str) -> str:
        done = subprocess.run(
            [sys.executable, *args], cwd=API, env={**os.environ, **self.env}, capture_output=True, text=True, check=False
        )
        assert done.returncode == 0, done.stdout + done.stderr
        return done.stdout


async def create() -> TestDb:
    name = f"hta_test_{uuid4().hex[:10]}"
    admin = await asyncpg.connect(ADMIN_URL)
    await admin.execute("SELECT pg_advisory_lock(20415)")  # hai lượt pytest chạy song song cùng sửa role
    for role in ("app_owner", "app_runtime"):
        if not await admin.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", role):
            await admin.execute(f"CREATE ROLE {role} LOGIN")
        await admin.execute(f"ALTER ROLE {role} PASSWORD '{PASSWORD}'")
    await admin.execute(f"CREATE DATABASE {name}")
    await admin.close()
    base = ADMIN_URL.rsplit("/", 1)[0]
    db = await asyncpg.connect(f"{base}/{name}")
    await db.execute(
        "GRANT USAGE, CREATE ON SCHEMA public TO app_owner; GRANT USAGE ON SCHEMA public TO app_runtime; "
        "CREATE EXTENSION vector"
    )
    await db.close()
    host = base.split("@")[-1]
    test_db = TestDb(
        name,
        f"postgresql+asyncpg://app_owner:{PASSWORD}@{host}/{name}",
        f"postgresql+asyncpg://app_runtime:{PASSWORD}@{host}/{name}",
        f"{base}/{name}",
    )
    test_db.run("-m", "alembic", "upgrade", "head")
    test_db.run("../scripts/seed_content.py", "--allow-draft")
    return test_db


async def drop(db: TestDb) -> None:
    admin = await asyncpg.connect(ADMIN_URL)
    await admin.execute(f"DROP DATABASE {db.name} WITH (FORCE)")
    await admin.close()
