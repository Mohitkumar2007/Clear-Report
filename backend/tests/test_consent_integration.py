from datetime import timedelta

from test_phase1_integration import pytestmark  # noqa: F401

from app.core.security import now
from app.services.rag.consent import AUTHORIZATION_SCOPE, POLICY_VERSION, PROVIDER, PURPOSE


async def new_patient(http):
    response = await http.post("/api/v1/patients", json={"label": "SYNTHETIC-CONSENT"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_external_ai_consent_is_owner_scoped_versioned_expiring_and_revocable(harness):
    db, account, _app = harness
    owner, _ = await account()
    stranger, _ = await account()
    try:
        patient = await new_patient(owner)
        other_patient = await new_patient(stranger)
        path = f"/api/v1/patients/{patient}/consents/groq-chat"

        status = await owner.get(path)
        assert status.status_code == 200, status.text
        assert status.json()["granted"] is False
        stale = await owner.post(path, json={"accepted": True, "policy_version": "old-policy"})
        assert stale.status_code == 409

        granted = await owner.post(path, json={"accepted": True, "policy_version": POLICY_VERSION})
        assert granted.status_code == 201, granted.text
        record = await db.consent_records.find_one({"patient_id": patient, "revoked": False})
        assert record["provider"] == PROVIDER
        assert record["purpose"] == PURPOSE
        assert record["authorization_scope"] == AUTHORIZATION_SCOPE
        assert record["policy_version"] == POLICY_VERSION
        assert record["patient_id"] == patient
        assert record["user_id"] == (await db.patients.find_one({"_id": patient}))['owner_id']
        assert record["consented_at"] <= now() < record["expires_at"]
        assert record["revoked"] is False and record["revoked_at"] is None
        assert granted.json()["external_processing_enabled"] is False

        assert (await stranger.get(path)).status_code == 404
        foreign = await stranger.post(f"/api/v1/patients/{other_patient}/consents/groq-chat",
                                      json={"accepted": True, "policy_version": POLICY_VERSION})
        assert foreign.status_code == 201
        assert foreign.json()["granted"] is True
        assert await db.consent_records.count_documents({"patient_id": patient, "revoked": False}) == 1

        assert (await owner.delete(path)).status_code == 204
        record = await db.consent_records.find_one({"patient_id": patient})
        assert record["revoked"] is True and record["revoked_at"] is not None
        assert (await owner.get(path)).json()["granted"] is False

        renewed = await owner.post(path, json={"accepted": True, "policy_version": POLICY_VERSION})
        assert renewed.status_code == 201
        await db.consent_records.update_one({"patient_id": patient, "revoked": False},
                                            {"$set": {"expires_at": now() - timedelta(seconds=1)}})
        assert (await owner.get(path)).json()["granted"] is False
    finally:
        await owner.aclose()
        await stranger.aclose()
