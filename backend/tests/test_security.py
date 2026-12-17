from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.core.security import HASHER, digest, verify_password
from app.repositories.access import Access, PatientRepository, Scope


def test_password_and_token_protection():
    encoded = HASHER.hash("synthetic-password-123")
    assert "synthetic-password" not in encoded
    assert verify_password(encoded, "synthetic-password-123")
    assert not verify_password(encoded, "wrong-password")
    assert digest("secret-a", "token") != digest("secret-b", "token")


@pytest.mark.parametrize("failure", ["user", "patient", "membership", "workspace", "grant", "unverified"])
async def test_access_fails_closed(failure):
    db = AsyncMock()
    db.users.find_one.return_value = {"role": "clinician", "clinician_verified": failure != "unverified"}
    db.patients.find_one.return_value = {"workspace_id": "w", "owner_id": "other"}
    db.memberships.find_one.return_value = {"status": "active"}
    db.workspaces.find_one.return_value = {"status": "active"}
    db.patient_access_grants.find_one.return_value = {"permissions": ["read"]}
    mapping = {"user": "users", "patient": "patients", "membership": "memberships",
               "workspace": "workspaces", "grant": "patient_access_grants"}
    if failure in mapping:
        getattr(db, mapping[failure]).find_one.return_value = None
    with pytest.raises(HTTPException) as error:
        await Access(db).authorize("actor", "p")
    assert error.value.status_code == 404


async def test_repository_cannot_fetch_content_with_revoked_access():
    db = AsyncMock()
    db.users.find_one.return_value = None
    repo = PatientRepository(db, Scope("workspace", "patient", "actor"))
    with pytest.raises(HTTPException):
        await repo.document("forged")
    db.documents.find_one.assert_not_called()
