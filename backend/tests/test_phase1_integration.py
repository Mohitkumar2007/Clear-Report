import os
from datetime import timedelta
from uuid import uuid4

import pytest
from pymongo.errors import WriteError

from app.core.security import now
from app.db.bootstrap import bootstrap

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("CLEARREPORT_INTEGRATION") != "1", reason="Requires opt-in local MongoDB"
)]


async def test_bootstrap_is_idempotent_and_rejects_invalid_records(harness):
    db, _, _ = harness
    first = await bootstrap(db)
    assert await bootstrap(db) == first
    with pytest.raises(WriteError):
        await db.documents.insert_one({"_id": str(uuid4()), "workspace_id": "synthetic"})


async def test_authentication_csrf_and_patient_grants(harness):
    db, account, _ = harness
    owner, _owner_id = await account()
    stranger, _ = await account()
    doctor, doctor_id = await account("clinician")
    try:
        patient = (await owner.post("/api/v1/patients", json={"label": "SYNTHETIC-A"})).json()["id"]
        assert (await stranger.get("/api/v1/patients")).json()["items"] == []
        assert (await doctor.get("/api/v1/patients")).json()["items"] == []
        grant = {"clinician_id": doctor_id, "expires_at": (now() + timedelta(hours=1)).isoformat()}
        endpoint = f"/api/v1/patients/{patient}/grants"
        assert (await stranger.post(endpoint, json=grant)).status_code == 404
        assert (await owner.post(endpoint, json=grant)).status_code == 422
        await db.users.update_one({"_id": doctor_id}, {"$set": {"clinician_verified": True}})
        response = await owner.post(endpoint, json=grant)
        assert response.status_code == 201, response.text
        grant_id = response.json()["id"]
        assert len((await doctor.get("/api/v1/patients")).json()["items"]) == 1
        await db.patient_access_grants.update_one({"_id": grant_id}, {"$set": {"expires_at": now() - timedelta(seconds=1)}})
        assert (await doctor.get("/api/v1/patients")).json()["items"] == []
        await db.patient_access_grants.update_one({"_id": grant_id}, {"$set": {"expires_at": now() + timedelta(hours=1)}})
        assert (await owner.delete(endpoint + "/" + grant_id)).status_code == 204
        assert (await doctor.get("/api/v1/patients")).json()["items"] == []
        headers = {"X-CSRF-Token": "invalid"}
        assert (await owner.post("/api/v1/patients", json={"label": "SYNTHETIC-B"}, headers=headers)).status_code == 403
        assert (await owner.post("/api/v1/patients", json={"label": "SYNTHETIC-B"}, headers={"Origin": "https://evil.example"})).status_code == 403
        assert (await owner.post("/api/v1/patients", json={"label": "Real Name"})).status_code == 422
        token = owner.cookies.get("clearreport_session")
        assert (await owner.post("/api/v1/auth/logout")).status_code == 204
        owner.cookies.set("clearreport_session", token, domain="localhost.local", path="/api/v1")
        assert (await owner.get("/api/v1/me")).status_code == 401
    finally:
        await owner.aclose()
        await stranger.aclose()
        await doctor.aclose()
