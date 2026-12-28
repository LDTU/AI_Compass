from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request

from app.core.errors import ApiError
from app.core.security import DEVICE, Principal
from app.models import User
from app.services.container import Container


def get_app(request: Request) -> Container:
    return request.app.state.container


App = Annotated[Container, Depends(get_app)]


async def _signed_in(request: Request, app: Container, stands_for: dict[str, str]) -> Principal:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ApiError("UNAUTHENTICATED")
    who = app.security.read_token(token)
    async with app.sessionmaker() as db:
        user = await db.get(User, who.user_id)
    # Tài khoản bị khóa hoặc đã xóa thì token cũ mất hiệu lực ngay
    if user is None or user.status != "active" or user.role != stands_for.get(who.role, who.role):
        raise ApiError("UNAUTHENTICATED")
    return who


async def principal(request: Request, app: App) -> Principal:
    """Thẻ gia đình không khớp vai nào trong bảng users nên bị từ chối ở đây: chỉ `household` nhận nó."""
    return await _signed_in(request, app, {})


async def household(request: Request, app: App) -> Principal:
    """Phụ huynh, hoặc máy đã được phụ huynh cho nhớ. Chỉ dùng cho việc chọn hồ sơ bé."""
    who = await _signed_in(request, app, {DEVICE: "parent"})
    if who.role not in ("parent", DEVICE):
        raise ApiError("FORBIDDEN_ROLE")
    return who


def role(*allowed: str) -> Callable:
    async def check(who: Annotated[Principal, Depends(principal)]) -> Principal:
        if who.role not in allowed:
            raise ApiError("FORBIDDEN_ROLE")
        return who

    return check


AnyUser = Annotated[Principal, Depends(principal)]
Household = Annotated[Principal, Depends(household)]
Student = Annotated[Principal, Depends(role("student"))]
Parent = Annotated[Principal, Depends(role("parent"))]
Teacher = Annotated[Principal, Depends(role("teacher"))]
Admin = Annotated[Principal, Depends(role("admin"))]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
