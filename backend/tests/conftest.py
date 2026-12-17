import pytest

from app.core.config import Settings


@pytest.fixture
def settings():
    return Settings(_env_file=None, app_secret="test-only-generated-secret-1234567890")

from uuid import uuid4

import httpx
import pytest_asyncio

from app.db.bootstrap import bootstrap
from app.db.connection import make_client
from app.main import create_app


@pytest_asyncio.fixture
async def harness(settings, tmp_path):
    settings.document_storage_root = tmp_path
    client = make_client(settings)
    db = client.clearreport
    await bootstrap(db)
    tracked_users = []
    app = create_app(settings)
    origin = {"Origin": "http://localhost:5173"}

    async def account(role="patient"):
        transport = httpx.ASGITransport(app=app, client=("synthetic-" + uuid4().hex, 123))
        http = httpx.AsyncClient(transport=transport, base_url="http://localhost", headers=origin)
        login = f"synthetic-{uuid4().hex}"
        response = await http.post("/api/v1/auth/register", json={
            "login": login, "password": "synthetic-password-1234", "role": role,
        })
        assert response.status_code == 201, response.text
        user_id = response.json()["id"]
        tracked_users.append(user_id)
        response = await http.post("/api/v1/auth/login", json={"login": login, "password": "synthetic-password-1234"})
        assert response.status_code == 200, response.text
        http.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        return http, user_id

    async with app.router.lifespan_context(app):
        try:
            yield db, account, app
        finally:
            workspaces = [u["workspace_id"] async for u in db.users.find({"_id": {"$in": tracked_users}})]
            for collection in ["patients", "documents", "ingestion_jobs", "audit_events", "patient_access_grants", "consent_records",
                               "document_pages", "sources", "observations", "medications", "findings", "chunks",
                               "conversations", "messages", "review_events", "summaries"]:
                await db[collection].delete_many({"workspace_id": {"$in": workspaces}})
            await db.memberships.delete_many({"$or": [{"workspace_id": {"$in": workspaces}}, {"user_id": {"$in": tracked_users}}]})
            await db.workspaces.delete_many({"_id": {"$in": workspaces}})
            await db.sessions.delete_many({"user_id": {"$in": tracked_users}})
            await db.users.delete_many({"_id": {"$in": tracked_users}})
            await client.close()


