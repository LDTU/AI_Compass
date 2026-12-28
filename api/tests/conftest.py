from __future__ import annotations

import httpx
import pytest
import pytest_asyncio
from content.build import build_concepts
from content.schema import load_bundle

from app.core.config import Settings
from app.main import create_app
from tests import db as db_tools
from tests.client import Api


@pytest.fixture(scope="session")
def concepts():
    return build_concepts(load_bundle())


@pytest.fixture(scope="session")
def ss(concepts):
    """Khái niệm "So sánh phân số", fixture chuẩn của Phụ lục A."""
    return concepts["so-sanh-phan-so"]


@pytest_asyncio.fixture(scope="session")
async def database():
    if not db_tools.ADMIN_URL:
        pytest.skip("cần TEST_DATABASE_ADMIN_URL")
    db = await db_tools.create()
    yield db
    await db_tools.drop(db)


@pytest_asyncio.fixture(scope="session")
async def api(database):
    """App thật trên DB thật, LLM và giọng nói giả lập."""
    settings = Settings(
        _env_file=None, embed_provider="mock", **{k.lower(): v for k, v in database.env.items() if k != "DATABASE_OWNER_URL"}
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        container = app.state.container
        container.limiter.hit = lambda *a, **k: None  # nhiều test chạy từ cùng một IP
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test/v1", timeout=30) as http:
            yield Api(http, container)
