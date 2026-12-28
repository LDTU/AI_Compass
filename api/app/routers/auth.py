from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Request

from app.routers.deps import AnyUser, App, Household, Parent, Teacher, client_ip, household
from app.routers.schemas import ChildBody, ClassBody, GrantBody, JoinClassBody, LoginBody, RegisterBody, RevokeBody
from app.services import accounts, consents

router = APIRouter()


@router.post("/auth/register", status_code=201)
async def register(body: RegisterBody, app: App, request: Request):
    app.limiter.hit(f"register:{client_ip(request)}", 10, 3600)
    return await accounts.register(
        app,
        body.role,
        body.login_id,
        body.password,
        body.nickname,
        body.real_name,
        body.teacher_invite_code,
        body.remember,
    )


@router.post("/auth/login")
async def login(body: LoginBody, app: App, request: Request):
    app.limiter.hit(f"login:{client_ip(request)}", 10)
    if body.grant_type == "password":
        # Dò mật khẩu một tài khoản từ nhiều IP. Băm để login không nằm lại trong bộ nhớ
        app.limiter.hit(f"account:{app.security.login_hmac(body.login_id or '').hex()}", 20, 900)
        return await accounts.login(app, body.login_id or "", body.password or "", body.remember)
    who = await household(request, app)
    if body.grant_type == "unlock":
        app.limiter.hit(f"unlock:{who.user_id}", 20, 900)
        return await accounts.unlock(app, who.user_id, body.password or "")
    app.limiter.hit(f"pin:{body.student_id}", 5)  # PIN 4 số: chặn dò
    return await accounts.child_login(app, who.user_id, body.student_id, body.pin)


@router.get("/auth/profiles")
async def profiles(app: App, who: Household):
    return {"students": await accounts.list_profiles(app, who.user_id)}


@router.post("/students", status_code=201)
async def add_child(body: ChildBody, app: App, who: Parent):
    return await accounts.add_child(
        app, who.user_id, body.nickname, body.birth_year, body.relationship, body.real_name, body.pin
    )


@router.get("/students")
async def list_children(app: App, who: Parent):
    return {"students": await accounts.list_children(app, who.user_id)}


@router.post("/classes", status_code=201)
async def create_class(body: ClassBody, app: App, who: Teacher):
    return await accounts.create_class(app, who.user_id, body.name, body.grade, body.textbook_series)


@router.get("/classes")
async def list_classes(app: App, who: Teacher):
    return {"classes": await accounts.list_classes(app, who.user_id)}


@router.get("/classes/{class_id}/radar")
async def class_radar(class_id: UUID, app: App, who: Teacher):
    return await accounts.class_radar(app, who.user_id, class_id)


@router.get("/classes/lookup")
async def lookup_class(invite_code: str, app: App, who: AnyUser):
    app.limiter.hit(f"lookup:{who.user_id}", 20)  # mã lớp ngắn: chặn dò
    return await accounts.lookup_class(app, invite_code)


@router.post("/classes/join")
async def join_class(body: JoinClassBody, app: App, who: Parent):
    app.limiter.hit(f"lookup:{who.user_id}", 20)
    return await accounts.join_class(app, who.user_id, body.student_id, body.invite_code)


@router.post("/consents", status_code=201)
async def post_consents(body: Annotated[GrantBody | RevokeBody, Body(discriminator="action")], app: App, who: Parent):
    if isinstance(body, RevokeBody):
        return await consents.revoke(
            app, who.user_id, body.student_id, body.scopes, body.revoked_by == "child_assent", body.request_deletion
        )
    scopes = [
        consents.ScopeGrant(
            s.scope,
            bool(s.child_assent and s.child_assent.assented),
            s.child_assent.method if s.child_assent else None,
            s.class_invite_code,
        )
        for s in body.scopes
    ]
    return {"consents": await consents.grant(app, who.user_id, body.student_id, body.policy_version, scopes)}


@router.get("/consents")
async def get_consents(student_id: UUID, app: App, who: Parent):
    return await consents.list_for(app, who.user_id, student_id)
