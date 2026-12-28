from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter

from app.routers.deps import AnyUser, App, Parent, Teacher
from app.routers.schemas import ClassBody, EditClassBody, JoinClassBody, LeaveClassBody
from app.services import classes

router = APIRouter()


@router.post("/classes", status_code=201)
async def create(body: ClassBody, app: App, who: Teacher):
    return await classes.create(app, who.user_id, body.name, body.grade, body.textbook_series)


@router.get("/classes")
async def list_classes(app: App, who: Teacher):
    return {"classes": await classes.list_for_teacher(app, who.user_id)}


# Hai đường dẫn cố định phải đứng trước `/classes/{class_id}`
@router.get("/classes/lookup")
async def lookup(invite_code: str, app: App, who: AnyUser):
    app.limiter.hit(f"lookup:{who.user_id}", 20)  # mã lớp ngắn: chặn dò
    return await classes.lookup(app, invite_code)


@router.post("/classes/join")
async def join(body: JoinClassBody, app: App, who: Parent):
    app.limiter.hit(f"lookup:{who.user_id}", 20)
    return await classes.join(app, who.user_id, body.student_id, body.invite_code)


@router.post("/classes/{class_id}/leave", status_code=204)
async def leave(class_id: UUID, body: LeaveClassBody, app: App, who: Parent):
    await classes.leave(app, who.user_id, body.student_id, class_id)


@router.patch("/classes/{class_id}")
async def edit(class_id: UUID, body: EditClassBody, app: App, who: Teacher):
    return await classes.edit(app, who.user_id, class_id, body.model_dump(exclude_unset=True))


@router.delete("/classes/{class_id}", status_code=204)
async def remove(class_id: UUID, app: App, who: Teacher):
    await classes.remove(app, who.user_id, class_id)


@router.get("/classes/{class_id}/students")
async def students(class_id: UUID, app: App, who: Teacher):
    return {"students": await classes.students(app, who.user_id, class_id)}


@router.delete("/classes/{class_id}/students/{student_id}", status_code=204)
async def remove_student(class_id: UUID, student_id: UUID, app: App, who: Teacher):
    await classes.remove_student(app, who.user_id, class_id, student_id)


@router.get("/classes/{class_id}/radar")
async def class_radar(class_id: UUID, app: App, who: Teacher):
    return await classes.class_radar(app, who.user_id, class_id)
