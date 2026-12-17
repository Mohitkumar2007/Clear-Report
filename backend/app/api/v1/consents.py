from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from app.api.v1.accounts import AUTH
from app.api.v1.setup import require_schema
from app.core.errors import reject
from app.repositories.access import Access
from app.schemas.providers import ExternalAiConsentRequest, SpeechConsentRequest
from app.services.rag.consent import (
    AUTHORIZATION_SCOPE,
    POLICY_VERSION,
    PROVIDER,
    PURPOSE,
    consent_state,
    external_chat_configured,
    grant_consent,
    patient_owner,
    revoke_consent,
)
from app.services.speech import consent as speech_consent

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_schema)])


async def owner_scope(request, user, patient_id):
    scope = await Access(request.app.state.db).authorize(user["_id"], str(patient_id), "read")
    owner_id = await patient_owner(request.app.state.db, scope, user["_id"])
    return scope, owner_id


@router.get("/patients/{patient_id}/consents/groq-chat")
async def get_groq_chat_consent(patient_id: UUID, request: Request, user=AUTH):
    db = request.app.state.db
    scope, owner_id = await owner_scope(request, user, str(patient_id))
    consent = await consent_state(db, scope, owner_id)
    return {
        "granted": consent is not None,
        "provider": PROVIDER,
        "purpose": PURPOSE,
        "authorization_scope": AUTHORIZATION_SCOPE,
        "policy_version": POLICY_VERSION,
        "consented_at": consent["consented_at"] if consent else None,
        "expires_at": consent["expires_at"] if consent else None,
        "external_processing_enabled": external_chat_configured(request.app.state.settings),
    }


@router.post("/patients/{patient_id}/consents/groq-chat", status_code=201)
async def grant_groq_chat_consent(patient_id: UUID, body: ExternalAiConsentRequest,
                                  request: Request, user=AUTH):
    db = request.app.state.db
    scope, owner_id = await owner_scope(request, user, str(patient_id))
    consent = await grant_consent(db, scope, owner_id, body.policy_version)
    return {
        "granted": True, "provider": PROVIDER, "purpose": PURPOSE,
        "authorization_scope": AUTHORIZATION_SCOPE, "policy_version": POLICY_VERSION,
        "consented_at": consent["consented_at"], "expires_at": consent["expires_at"],
        "external_processing_enabled": external_chat_configured(request.app.state.settings),
    }


@router.delete("/patients/{patient_id}/consents/groq-chat", status_code=204)
async def delete_groq_chat_consent(patient_id: UUID, request: Request, user=AUTH):
    db = request.app.state.db
    scope, owner_id = await owner_scope(request, user, str(patient_id))
    await revoke_consent(db, scope, owner_id)
    return Response(status_code=204)


async def speech_consent_response(request, db, scope, owner_id, kind):
    purpose, authorization_scope, policy = speech_consent.PURPOSES[kind]
    consent = await speech_consent.current_consent(db, scope, owner_id, kind)
    return {
        "granted": consent is not None, "provider": speech_consent.PROVIDER,
        "purpose": purpose, "authorization_scope": authorization_scope,
        "policy_version": policy,
        "consented_at": consent["consented_at"] if consent else None,
        "expires_at": consent["expires_at"] if consent else None,
        "external_processing_enabled": speech_consent.configured(request.app.state.settings, kind),
    }


async def get_speech_consent(kind, patient_id, request, user):
    db = request.app.state.db
    scope = await Access(db).authorize(user["_id"], str(patient_id), "read")
    patient = await db.patients.find_one({
        "workspace_id": scope.workspace_id, "_id": scope.patient_id, "active": True,
    }, {"owner_id": 1})
    if not patient:
        reject("NOT_FOUND")
    owner_id = patient["owner_id"]
    return await speech_consent_response(request, db, scope, owner_id, kind)


async def grant_speech_consent(kind, patient_id, body: SpeechConsentRequest, request, user):
    db = request.app.state.db
    scope, owner_id = await owner_scope(request, user, str(patient_id))
    await speech_consent.grant(db, scope, owner_id, kind, body.policy_version)
    return await speech_consent_response(request, db, scope, owner_id, kind)


async def delete_speech_consent(kind, patient_id, request, user):
    db = request.app.state.db
    scope, owner_id = await owner_scope(request, user, str(patient_id))
    await speech_consent.revoke(db, scope, owner_id, kind)
    return Response(status_code=204)


@router.get("/patients/{patient_id}/consents/sarvam-stt")
async def get_sarvam_stt_consent(patient_id: UUID, request: Request, user=AUTH):
    return await get_speech_consent("stt", patient_id, request, user)


@router.post("/patients/{patient_id}/consents/sarvam-stt", status_code=201)
async def grant_sarvam_stt_consent(patient_id: UUID, body: SpeechConsentRequest,
                                  request: Request, user=AUTH):
    return await grant_speech_consent("stt", patient_id, body, request, user)


@router.delete("/patients/{patient_id}/consents/sarvam-stt", status_code=204)
async def delete_sarvam_stt_consent(patient_id: UUID, request: Request, user=AUTH):
    return await delete_speech_consent("stt", patient_id, request, user)


@router.get("/patients/{patient_id}/consents/sarvam-tts")
async def get_sarvam_tts_consent(patient_id: UUID, request: Request, user=AUTH):
    return await get_speech_consent("tts", patient_id, request, user)


@router.post("/patients/{patient_id}/consents/sarvam-tts", status_code=201)
async def grant_sarvam_tts_consent(patient_id: UUID, body: SpeechConsentRequest,
                                  request: Request, user=AUTH):
    return await grant_speech_consent("tts", patient_id, body, request, user)


@router.delete("/patients/{patient_id}/consents/sarvam-tts", status_code=204)
async def delete_sarvam_tts_consent(patient_id: UUID, request: Request, user=AUTH):
    return await delete_speech_consent("tts", patient_id, request, user)
