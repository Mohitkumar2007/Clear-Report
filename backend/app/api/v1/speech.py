"""Authenticated, patient-scoped Sarvam speech routes with mock defaults."""

import io
import wave
from uuid import UUID

from fastapi import APIRouter, Depends, Request, UploadFile
from fastapi.responses import Response
from pydantic import ValidationError

from app.api.v1.accounts import AUTH
from app.api.v1.setup import require_schema
from app.core.errors import reject
from app.repositories.access import Access, PatientRepository
from app.schemas.providers import Answer, SpeechSynthesisRequest, SpeechTranscription
from app.services.accounts import Accounts
from app.services.rag.evidence import validate_answer
from app.services.speech.consent import authorize_sarvam_request, configured
from app.services.speech.providers import SarvamSttAdapter, SarvamTtsAdapter, SpeechProviderError

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_schema)])
MAX_AUDIO_BYTES = 5 * 1024 * 1024
MAX_STT_SECONDS = 30
MAX_TTS_CHARACTERS = 2500
SUPPORTED_AUDIO_TYPES = {"audio/wav", "audio/x-wav"}
LANGUAGES = {"en-IN", "kn-IN", "hi-IN"}


def validate_wav(audio: bytes):
    if not audio or len(audio) > MAX_AUDIO_BYTES:
        reject("INVALID_AUDIO_SIZE", 413 if len(audio) > MAX_AUDIO_BYTES else 422)
    try:
        with wave.open(io.BytesIO(audio), "rb") as wav:
            duration = wav.getnframes() / wav.getframerate()
            if (wav.getcomptype() != "NONE" or wav.getsampwidth() != 2
                    or wav.getnchannels() not in {1, 2}
                    or wav.getframerate() not in {8000, 16000, 22050, 44100, 48000}
                    or duration <= 0 or duration > MAX_STT_SECONDS):
                reject("INVALID_AUDIO_FORMAT_OR_DURATION", 422)
    except (wave.Error, EOFError, ZeroDivisionError):
        reject("INVALID_AUDIO_FORMAT_OR_DURATION", 422)


@router.post("/patients/{patient_id}/voice/transcribe", response_model=SpeechTranscription)
async def transcribe(patient_id: UUID, request: Request, audio: UploadFile,
                     language: str = "en-IN", user=AUTH):
    if language not in LANGUAGES:
        reject("UNSUPPORTED_LANGUAGE", 422)
    if audio.content_type not in SUPPORTED_AUDIO_TYPES:
        reject("UNSUPPORTED_AUDIO_FORMAT", 415)
    db, settings = request.app.state.db, request.app.state.settings
    await Accounts(db, settings).limit("speech-stt:" + user["_id"], maximum=10)
    scope = await Access(db).authorize(user["_id"], str(patient_id), "read")
    content = await audio.read(MAX_AUDIO_BYTES + 1)
    await audio.close()
    validate_wav(content)
    live = settings.sarvam_stt_enabled
    if live and not configured(settings, "stt"):
        reject("SARVAM_STT_DISABLED_OR_UNAPPROVED", 503)
    if live:
        patient = await db.patients.find_one({
            "workspace_id": scope.workspace_id, "_id": scope.patient_id, "active": True,
        }, {"owner_id": 1})
        if not patient:
            reject("NOT_FOUND")
        # Final authorization and consent reads occur immediately before the
        # provider adapter call; payloads and transcript never enter audit logs.
        await authorize_sarvam_request(db, scope, user["_id"], patient["owner_id"], "stt")
        provider = getattr(request.app.state, "sarvam_stt_provider", None) or SarvamSttAdapter(
            settings.sarvam_api_key.get_secret_value(), settings.sarvam_stt_model)
    else:
        provider = request.app.state.speech_stt_provider
    try:
        transcript = await provider.transcribe(content, language)
    except SpeechProviderError:
        reject("SPEECH_PROVIDER_UNAVAILABLE", 503)
    await PatientRepository(db, scope).check()
    return SpeechTranscription(transcript=transcript, detected_language=None,
                               requested_language=language, status="transcribed" if live else "mocked")


@router.post("/patients/{patient_id}/voice/synthesize")
async def synthesize(patient_id: UUID, body: SpeechSynthesisRequest, request: Request, user=AUTH):
    db, settings = request.app.state.db, request.app.state.settings
    await Accounts(db, settings).limit("speech-tts:" + user["_id"], maximum=10)
    scope = await Access(db).authorize(user["_id"], str(patient_id), "read")
    repo = PatientRepository(db, scope)
    conversation = await db.conversations.find_one({
        **scope.filter(), "_id": str(body.conversation_id), "owner_id": user["_id"], "active": True,
    }, {"_id": 1})
    if not conversation:
        reject("NOT_FOUND")
    message = await db.messages.find_one({
        **scope.filter(), "_id": str(body.message_id), "conversation_id": str(body.conversation_id),
        "owner_id": user["_id"], "role": "assistant",
    }, {"payload": 1})
    if not message or not isinstance(message.get("payload", {}).get("answer"), dict):
        reject("VALIDATED_ASSISTANT_RESPONSE_REQUIRED", 422)
    try:
        answer = Answer.model_validate(message["payload"]["answer"])
    except ValidationError:
        reject("VALIDATED_ASSISTANT_RESPONSE_REQUIRED", 422)
    if answer.language != body.language or len(answer.answer) > MAX_TTS_CHARACTERS:
        reject("SPEECH_TEXT_NOT_SUPPORTED", 422)
    citations = answer.citations
    source_ids = list(dict.fromkeys(item.source_id for item in citations))
    source_rows = [row async for row in db.sources.find({
        **scope.filter(), "_id": {"$in": source_ids}, "active": True,
    }, {"_id": 1, "document_id": 1, "document_version": 1, "page_number": 1,
        "exact_excerpt": 1}).limit(40)] if source_ids else []
    valid_sources = []
    for source in source_rows:
        document = await repo.document(source["document_id"])
        if document["document_version"] == source["document_version"]:
            valid_sources.append(source)
    answer = validate_answer(answer, valid_sources)
    live = settings.sarvam_tts_enabled
    if live and not configured(settings, "tts"):
        reject("SARVAM_TTS_DISABLED_OR_UNAPPROVED", 503)
    if live:
        patient = await db.patients.find_one({
            "workspace_id": scope.workspace_id, "_id": scope.patient_id, "active": True,
        }, {"owner_id": 1})
        if not patient:
            reject("NOT_FOUND")
        await authorize_sarvam_request(db, scope, user["_id"], patient["owner_id"], "tts")
        provider = getattr(request.app.state, "sarvam_tts_provider", None) or SarvamTtsAdapter(
            settings.sarvam_api_key.get_secret_value(), settings.sarvam_tts_model,
            speakers={'en-IN': settings.sarvam_tts_speaker_en,
                      'kn-IN': settings.sarvam_tts_speaker_kn, 'hi-IN': settings.sarvam_tts_speaker_hi})
    else:
        provider = request.app.state.speech_tts_provider
    try:
        audio = await provider.synthesize(answer.answer, body.language)
    except SpeechProviderError:
        reject("SPEECH_PROVIDER_UNAVAILABLE", 503)
    await repo.check()
    return Response(audio, media_type="audio/wav", headers={
        "Cache-Control": "no-store", "Content-Disposition": "inline; filename=answer.wav",
        "X-Speech-Mode": "sarvam" if live else "mocked",
    })
