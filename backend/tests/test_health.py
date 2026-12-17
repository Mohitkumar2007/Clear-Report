from unittest.mock import AsyncMock, patch

import httpx
from pymongo.errors import ServerSelectionTimeoutError

from app.db.connection import is_ready
from app.main import create_app


async def test_liveness_readiness_and_private_routes(settings):
    fake = AsyncMock()
    with (
        patch("app.main.make_client", return_value=fake),
        patch("app.main.schema_ready", return_value=True),
        patch("app.api.v1.setup.schema_ready", return_value=True),
    ):
        app = create_app(settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
                response = await client.get("/api/v1/health/live")
                assert response.json()["synthetic_only"] is True
                assert response.headers["cache-control"] == "no-store"
                assert (await client.get("/api/v1/health/ready")).status_code == 200
                assert (await client.get("/api/v1/documents/forged-id")).status_code == 401
                assert (await client.post("/api/v1/voice/transcribe", headers={"Origin": "http://localhost:5173"})).status_code == 404
                fake.admin.command.side_effect = ServerSelectionTimeoutError("SECRET_URI")
                response = await client.get("/api/v1/health/ready")
                assert response.status_code == 503
                assert response.json() == {"error": {"code": "DATABASE_UNAVAILABLE"}}
                assert "SECRET_URI" not in response.text
        fake.close.assert_awaited_once()


async def test_cors_denies_untrusted_origin(settings):
    with (
        patch("app.main.make_client", return_value=AsyncMock()),
        patch("app.api.v1.setup.schema_ready", return_value=True),
    ):
        app = create_app(settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
                response = await client.get("/api/v1/health/live", headers={"Origin": "https://evil.example"})
                assert "access-control-allow-origin" not in response.headers


async def test_readiness_returns_false_on_database_failure():
    fake = AsyncMock()
    fake.admin.command.side_effect = ServerSelectionTimeoutError("sensitive")
    assert await is_ready(fake) is False
