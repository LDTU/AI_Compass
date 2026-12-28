from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core import errors, logging
from app.core.config import Settings, get_settings
from app.core.db import make_engine, make_sessionmaker
from app.jobs.post_session import sweep_forever
from app.routers import admin, auth, chat, classes, corner, documents, reports, sessions
from app.services.container import build_container


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.setup()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(settings.database_url)
        container = build_container(settings, make_sessionmaker(engine))
        app.state.container = container
        sweeper = asyncio.create_task(sweep_forever(container), name="sweeper")
        logging.info("api_started", env=settings.app_env, llm=settings.llm_provider, voice=settings.voice_provider)
        yield
        sweeper.cancel()
        with suppress(asyncio.CancelledError):
            await sweeper
        await container.drain()
        await container.llm.aclose()
        await container.chat_llm.aclose()
        await engine.dispose()

    docs = {} if settings.app_env != "prod" else {"docs_url": None, "redoc_url": None, "openapi_url": None}
    app = FastAPI(title="Học Trò AI", version="0.1.0", lifespan=lifespan, **docs)
    errors.install(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After", "X-Estimated-Duration-Seconds"],
    )
    for module in (auth, classes, sessions, chat, corner, reports, documents, admin):
        app.include_router(module.router, prefix="/v1")

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        async with app.state.container.sessionmaker() as db:
            await db.execute(text("SELECT 1"))
        return {"status": "ok"}

    return app
