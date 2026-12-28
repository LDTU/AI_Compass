from __future__ import annotations

from fastapi import APIRouter

from app.routers.deps import App, Student
from app.routers.schemas import BuyBody, WearBody
from app.services import corner

router = APIRouter()


@router.get("/bo")
async def look(app: App, who: Student):
    app.limiter.hit(f"corner:{who.user_id}", 60)
    return await corner.look(app, who.user_id)


@router.post("/bo/items")
async def buy(body: BuyBody, app: App, who: Student):
    app.limiter.hit(f"corner:{who.user_id}", 60)
    return await corner.buy(app, who.user_id, body.item)


@router.patch("/bo/items/{item}")
async def wear(item: str, body: WearBody, app: App, who: Student):
    app.limiter.hit(f"corner:{who.user_id}", 60)
    return await corner.dress(app, who.user_id, item, body.worn)
