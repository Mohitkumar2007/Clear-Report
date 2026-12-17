"""Purpose-specific consent for the separate Sarvam speech operations."""

from datetime import timedelta

from app.core.errors import reject
from app.core.security import now, uid
from app.repositories.access import Access
from app.services.external_policy import operator_enabled
from app.services.rag.consent import patient_owner

PROVIDER = "sarvam"
STT_PURPOSE = "speech_to_text"
STT_SCOPE = "patient_question_audio"
STT_POLICY = "sarvam-stt-2026-12-16-v1"
TTS_PURPOSE = "text_to_speech"
TTS_SCOPE = "validated_assistant_response_audio"
TTS_POLICY = "sarvam-tts-2026-12-16-v1"
CONSENT_DAYS = 90
PURPOSES = {
    "stt": (STT_PURPOSE, STT_SCOPE, STT_POLICY),
    "tts": (TTS_PURPOSE, TTS_SCOPE, TTS_POLICY),
}


def configured(settings, kind: str) -> bool:
    enabled = settings.sarvam_stt_enabled if kind == "stt" else settings.sarvam_tts_enabled
    return bool(enabled and operator_enabled(settings, 'sarvam')
                and settings.sarvam_api_key.get_secret_value())


async def current_consent(db, scope, owner_id, kind: str):
    purpose, authorization_scope, policy = PURPOSES[kind]
    return await db.consent_records.find_one({
        **scope.filter(), "user_id": owner_id, "provider": PROVIDER,
        "purpose": purpose, "authorization_scope": authorization_scope,
        "policy_version": policy, "revoked": False, "expires_at": {"$gt": now()},
    }, {"_id": 1, "consented_at": 1, "expires_at": 1})


async def grant(db, scope, owner_id, kind: str, policy_version: str):
    await patient_owner(db, scope, owner_id)
    purpose, authorization_scope, policy = PURPOSES[kind]
    if policy_version != policy:
        reject("CONSENT_POLICY_VERSION_STALE", 409)
    existing = await current_consent(db, scope, owner_id, kind)
    if existing:
        return existing
    moment = now()
    await db.consent_records.update_many({
        **scope.filter(), "user_id": owner_id, "provider": PROVIDER,
        "purpose": purpose, "revoked": False,
    }, {"$set": {"revoked": True, "revoked_at": moment}})
    consent_id = uid()
    record = {
        "_id": consent_id, **scope.filter(), "user_id": owner_id,
        "provider": PROVIDER, "purpose": purpose,
        "authorization_scope": authorization_scope, "policy_version": policy,
        "consented_at": moment, "expires_at": moment + timedelta(days=CONSENT_DAYS),
        "revoked": False, "revoked_at": None, "created_at": moment,
    }
    await db.consent_records.insert_one(record)
    await Access(db).audit(scope, "SPEECH_CONSENT_GRANTED", consent_id)
    return record


async def revoke(db, scope, owner_id, kind: str):
    await patient_owner(db, scope, owner_id)
    purpose = PURPOSES[kind][0]
    moment = now()
    result = await db.consent_records.update_many({
        **scope.filter(), "user_id": owner_id, "provider": PROVIDER,
        "purpose": purpose, "revoked": False,
    }, {"$set": {"revoked": True, "revoked_at": moment}})
    if result.modified_count:
        await Access(db).audit(scope, "SPEECH_CONSENT_REVOKED", purpose)


async def authorize_sarvam_request(db, scope, actor_id: str, owner_id: str, kind: str):
    """Reauthorize patient access, then make the active consent read the final DB op."""
    current = await Access(db).authorize(actor_id, scope.patient_id, "read")
    if current.workspace_id != scope.workspace_id:
        reject("NOT_FOUND")
    patient = await db.patients.find_one({
        '_id': current.patient_id, 'workspace_id': current.workspace_id,
        'owner_id': owner_id, 'active': True, 'synthetic_demo': True,
    }, {'_id': 1})
    if not patient:
        reject('SYNTHETIC_DEMO_REQUIRED', 403)
    await Access(db).audit(current, "SPEECH_PROVIDER_REQUEST_ATTEMPTED", kind)
    consent = await current_consent(db, current, owner_id, kind)
    if consent is None:
        reject("EXTERNAL_CONSENT_REQUIRED", 403)
    return consent
