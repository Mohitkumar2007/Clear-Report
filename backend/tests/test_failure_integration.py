from datetime import timedelta
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import HTTPException
from test_phase1_integration import pytestmark  # noqa: F401
from test_upload_integration import new_patient, send

from app.core.security import digest, now
from app.services.accounts import Accounts
from app.workers.processing import process_job


async def test_session_expiry_disabled_account_and_rate_limit(harness):
    db, account, app = harness
    http, user_id = await account()
    try:
        token_hash = digest(app.state.settings.app_secret.get_secret_value(), http.cookies.get('clearreport_session'))
        session = await db.sessions.find_one({"token_hash": token_hash})
        await db.sessions.update_one({"_id": session["_id"]}, {"$set": {"expires_at": now() - timedelta(seconds=1)}})
        assert (await http.get('/api/v1/me')).status_code == 401
        await db.sessions.update_one({"_id": session["_id"]}, {"$set": {"expires_at": now() + timedelta(hours=1)}})
        await db.users.update_one({"_id": user_id}, {"$set": {"status": "disabled"}})
        assert (await http.get('/api/v1/me')).status_code == 401
        service = Accounts(db, app.state.settings)
        await service.limit('synthetic-limit-' + user_id, maximum=1)
        with pytest.raises(HTTPException) as error:
            await service.limit('synthetic-limit-' + user_id, maximum=1)
        assert error.value.status_code == 429
    finally:
        await http.aclose()


async def test_workspace_membership_and_mid_job_revocation(harness, monkeypatch):
    db, account, app = harness
    owner, owner_id = await account()
    try:
        patient = await new_patient(owner)
        value = (await send(owner, patient)).json()
        job_id = value['job_id']
        from app.services.storage.private import PrivateStorage
        actual = PrivateStorage.validate

        async def revoke_after_validation(storage, key):
            result = await actual(storage, key)
            await db.memberships.update_many({"user_id": owner_id}, {"$set": {"status": "disabled"}})
            return result

        monkeypatch.setattr(PrivateStorage, 'validate', revoke_after_validation)
        assert (await process_job(db, app.state.settings, job_id))['status'] == 'FAILED'
        assert (await db.ingestion_jobs.find_one({"_id": job_id}))['error_code'] == 'ACCESS_REVOKED'
        assert (await owner.get(f'/api/v1/jobs/{job_id}')).status_code == 404
    finally:
        await owner.aclose()


async def test_schema_conflict_does_not_silently_reconfigure():
    from app.db.bootstrap import bootstrap
    db = AsyncMock()
    db.name = 'clearreport'

    async def rows():
        yield {"name": "users", "options": {"validator": {"unexpected": True}}}

    db.list_collections.return_value = rows()
    with pytest.raises(RuntimeError, match='explicit migration required'):
        await bootstrap(db)
    db.create_collection.assert_not_awaited()
    db.command.assert_not_awaited()


async def test_request_limits_and_validation_do_not_echo_secrets(harness):
    _, _, app = harness
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
        assert (await client.post('/api/v1/auth/register', json={})).status_code == 403
        response = await client.post('/api/v1/auth/register', json={"password": "DO_NOT_ECHO"}, headers={"Origin": "http://localhost:5173"})
        assert response.status_code == 422
        assert 'DO_NOT_ECHO' not in response.text
        response = await client.post('/api/v1/auth/register', content=b'x' * 65537, headers={"Origin": "http://localhost:5173"})
        assert response.status_code == 413


async def test_interrupted_account_provisioning_recovers_without_role_escalation(harness):
    db, account, _ = harness
    http, user_id = await account()
    try:
        user = await db.users.find_one({'_id': user_id})
        await db.users.update_one({'_id': user_id}, {'$set': {'status': 'provisioning'}})
        await db.workspaces.delete_one({'_id': user['workspace_id']})
        await db.memberships.delete_many({'user_id': user_id})
        assert (await http.get('/api/v1/me')).status_code == 401
        payload = {'login': user['login'], 'password': 'synthetic-password-1234', 'role': 'clinician'}
        bad = await http.post('/api/v1/auth/register', json={**payload, 'password': 'wrong-password-123'})
        assert bad.status_code == 409
        recovered = await http.post('/api/v1/auth/register', json=payload)
        assert recovered.status_code == 201, recovered.text
        assert recovered.json()['id'] == user_id
        assert recovered.json()['role'] == 'patient'
        assert (await http.get('/api/v1/me')).status_code == 200
    finally:
        await http.aclose()
