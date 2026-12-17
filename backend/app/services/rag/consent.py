from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.errors import reject
from app.core.security import now, uid
from app.repositories.access import Access, PatientRepository
from app.services.external_policy import operator_enabled

PROVIDER = "groq"
PURPOSE = "report_qa"
AUTHORIZATION_SCOPE = "authorized_report_excerpts"
POLICY_VERSION = "groq-chat-privacy-2026-12-16-v1"
CONSENT_DAYS = 90


@dataclass(frozen=True)
class ExternalRequestPermit:
    workspace_id: str
    patient_id: str
    actor_id: str
    consent_id: str
    provider: str
    purpose: str
    authorization_scope: str
    policy_version: str
    expires_at: datetime
    issued_at: datetime


def external_chat_configured(settings):
    return bool(
        settings.groq_chat_enabled and operator_enabled(settings, 'groq')
        and settings.groq_api_key.get_secret_value()
    )


async def patient_owner(db, scope, actor_id):
    patient = await db.patients.find_one({
        "workspace_id": scope.workspace_id, "_id": scope.patient_id,
        "owner_id": actor_id, "active": True,
    }, {"_id": 1, "owner_id": 1})
    if not patient:
        reject("PATIENT_OWNER_REQUIRED", 403)
    return patient["owner_id"]


async def consent_state(db, scope, owner_id):
    value = await db.consent_records.find_one({
        **scope.filter(), "user_id": owner_id, "provider": PROVIDER,
        "purpose": PURPOSE, "authorization_scope": AUTHORIZATION_SCOPE,
        "policy_version": POLICY_VERSION, "revoked": False,
        "expires_at": {"$gt": now()},
    }, {"_id": 1, "consented_at": 1, "expires_at": 1})
    return value


async def grant_consent(db, scope, owner_id, policy_version):
    await patient_owner(db, scope, owner_id)
    if policy_version != POLICY_VERSION:
        reject("CONSENT_POLICY_VERSION_STALE", 409)
    active = await consent_state(db, scope, owner_id)
    if active:
        return active
    moment = now()
    await db.consent_records.update_many({
        **scope.filter(), "user_id": owner_id, "provider": PROVIDER,
        "purpose": PURPOSE, "revoked": False,
    }, {"$set": {"revoked": True, "revoked_at": moment}})
    consent_id = uid()
    value = {
        "_id": consent_id, **scope.filter(), "user_id": owner_id,
        "provider": PROVIDER, "purpose": PURPOSE,
        "authorization_scope": AUTHORIZATION_SCOPE, "policy_version": POLICY_VERSION,
        "consented_at": moment, "expires_at": moment + timedelta(days=CONSENT_DAYS),
        "revoked": False, "revoked_at": None, "created_at": moment,
    }
    await db.consent_records.insert_one(value)
    await Access(db).audit(scope, "EXTERNAL_AI_CONSENT_GRANTED", consent_id)
    return value


async def revoke_consent(db, scope, owner_id):
    await patient_owner(db, scope, owner_id)
    moment = now()
    result = await db.consent_records.update_many({
        **scope.filter(), "user_id": owner_id, "provider": PROVIDER,
        "purpose": PURPOSE, "revoked": False,
    }, {"$set": {"revoked": True, "revoked_at": moment}})
    if result.modified_count:
        await Access(db).audit(scope, "EXTERNAL_AI_CONSENT_REVOKED", owner_id)
    return result.modified_count


async def authorize_external_request(db, scope, actor_id, sources, settings, audit_id):
    """Recheck both chart authorization and patient consent immediately before a call."""
    if not external_chat_configured(settings) or not sources:
        return False
    current = await Access(db).authorize(actor_id, scope.patient_id, "read")
    if current.workspace_id != scope.workspace_id:
        return False
    patient = await db.patients.find_one({
        "workspace_id": scope.workspace_id, "_id": scope.patient_id, "active": True,
    }, {"owner_id": 1, 'synthetic_demo': 1})
    if not patient or not patient.get('synthetic_demo'):
        return False
    repo = PatientRepository(db, current)
    for source in sources:
        document = await repo.document(source["document_id"])
        if document["document_version"] != source["document_version"]:
            return False
    await Access(db).audit(current, "EXTERNAL_AI_REQUEST_ATTEMPTED", audit_id)
    # Keep the consent read as the final database operation before the provider call.
    consent = await consent_state(db, current, patient["owner_id"])
    if consent is None:
        return None
    issued_at = now()
    return ExternalRequestPermit(
        workspace_id=current.workspace_id, patient_id=current.patient_id,
        actor_id=actor_id, consent_id=consent["_id"], policy_version=POLICY_VERSION,
        provider=PROVIDER, purpose=PURPOSE, authorization_scope=AUTHORIZATION_SCOPE,
        expires_at=min(consent["expires_at"], issued_at + timedelta(seconds=30)),
        issued_at=issued_at,
    )
