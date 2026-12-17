import io
import wave
from datetime import timedelta

from pydantic import SecretStr
from test_phase1_integration import pytestmark  # noqa: F401

from app.core.security import now
from app.repositories.access import Access
from app.services.speech.consent import STT_POLICY, TTS_POLICY, authorize_sarvam_request


def wav_bytes(seconds=0.1):
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * int(16000 * seconds))
    return output.getvalue()


class FakeStt:
    def __init__(self):
        self.calls = []

    async def transcribe(self, audio, language):
        self.calls.append((audio, language))
        return "Synthetic transcript with a number 123. Review before use."


class FakeTts:
    def __init__(self):
        self.calls = []

    async def synthesize(self, text, language):
        self.calls.append((text, language))
        return wav_bytes()


async def live_speech_settings(app, kind):
    current = app.state.settings
    updates = {
        "provider_privacy_approved": True,
        'provider_mode': 'live', 'external_synthetic_testing_enabled': True,
        'sarvam_approval_reference': 'synthetic-test-approval',
        "sarvam_api_key": SecretStr("synthetic-test-key"),
    }
    updates[f"sarvam_{kind}_enabled"] = True
    app.state.settings = current.model_copy(update=updates)


async def test_stt_validates_audio_authorizes_language_and_requires_revocable_consent(harness):
    db, account, app = harness
    owner, _ = await account()
    stranger, _ = await account()
    try:
        patient = (await owner.post("/api/v1/patients", json={"label":"SYNTHETIC-VOICE-STT"})).json()["id"]
        path = f"/api/v1/patients/{patient}/voice/transcribe"
        fake = FakeStt()
        app.state.sarvam_stt_provider = fake
        await live_speech_settings(app, "stt")
        consent_path = f"/api/v1/patients/{patient}/consents/sarvam-stt"
        consent = await owner.post(consent_path, json={"accepted":True,"policy_version":STT_POLICY})
        assert consent.status_code == 201 and consent.json()["granted"]
        assert await db.patients.find_one({"_id":patient})
        owner_id=(await owner.get("/api/v1/me")).json()["id"]
        test_scope=await Access(db).authorize(owner_id,patient,"read")
        await authorize_sarvam_request(db,test_scope,owner_id,owner_id,"stt")

        invalid = await owner.post(path, params={"language":"en-IN"},
                                   files={"audio":("bad.wav",b"not wav","audio/wav")})
        assert invalid.status_code == 422
        invalid_language = await owner.post(path, params={"language":"ta-IN"},
                                            files={"audio":("sample.wav",wav_bytes(),"audio/wav")})
        assert invalid_language.status_code == 422
        wrong_format = await owner.post(path, params={"language":"en-IN"},
                                        files={"audio":("sample.webm",b"x","audio/webm")})
        assert wrong_format.status_code == 415
        long_audio = await owner.post(path, params={"language":"en-IN"},
                                      files={"audio":("long.wav",wav_bytes(30.1),"audio/wav")})
        assert long_audio.status_code == 422
        oversized = await owner.post(path, params={"language":"en-IN"},
                                     files={"audio":("oversized.wav",b"x"*(5*1024*1024+1),"audio/wav")})
        assert oversized.status_code == 413
        denied = await stranger.post(path, params={"language":"kn-IN"},
                                     files={"audio":("sample.wav",wav_bytes(),"audio/wav")})
        assert denied.status_code == 404
        assert not fake.calls

        for language in ("en-IN", "kn-IN", "hi-IN"):
            response = await owner.post(path, params={"language":language},
                                        files={"audio":("sample.wav",wav_bytes(),"audio/wav")})
            assert response.status_code == 200, response.text
            assert response.json()["requested_language"] == language
            assert response.json()["review_required"] is True
        assert [call[1] for call in fake.calls] == ["en-IN", "kn-IN", "hi-IN"]
        assert await db.messages.count_documents({"patient_id":patient}) == 0
        await db.consent_records.update_one({"patient_id":patient,"provider":"sarvam","purpose":"speech_to_text","revoked":False},
                                            {"$set":{"expires_at":now()-timedelta(seconds=1)}})
        expired = await owner.post(path, params={"language":"en-IN"},
                                   files={"audio":("sample.wav",wav_bytes(),"audio/wav")})
        assert expired.status_code == 403 and expired.json()["error"]["code"] == "EXTERNAL_CONSENT_REQUIRED"
        assert len(fake.calls) == 3
        renewed=await owner.post(consent_path,json={"accepted":True,"policy_version":STT_POLICY})
        assert renewed.status_code == 201 and renewed.json()["granted"]
        await owner.delete(consent_path)
        revoked = await owner.post(path, params={"language":"en-IN"},
                                   files={"audio":("sample.wav",wav_bytes(),"audio/wav")})
        assert revoked.status_code == 403
        assert revoked.json()["error"]["code"] == "EXTERNAL_CONSENT_REQUIRED"
        assert len(fake.calls) == 3
        # Neither patient audio nor transcript is recorded in audit data.
        audits = [row async for row in db.audit_events.find({"patient_id":patient})]
        assert all("transcript" not in str(row).casefold() for row in audits)
    finally:
        await owner.aclose()
        await stranger.aclose()


async def test_tts_uses_only_scoped_stored_assistant_answer_and_separate_consent(harness):
    db, account, app = harness
    owner, _ = await account()
    stranger, _ = await account()
    try:
        patient = (await owner.post("/api/v1/patients", json={"label":"SYNTHETIC-VOICE-TTS"})).json()["id"]
        fake_stt = FakeStt()
        fake_tts = FakeTts()
        app.state.sarvam_stt_provider = fake_stt
        app.state.sarvam_tts_provider = fake_tts
        await live_speech_settings(app, "stt")
        await live_speech_settings(app, "tts")
        stt_consent_path=f"/api/v1/patients/{patient}/consents/sarvam-stt"
        assert (await owner.post(stt_consent_path,json={"accepted":True,"policy_version":STT_POLICY})).status_code == 201
        stt_response=await owner.post(
            f"/api/v1/patients/{patient}/voice/transcribe", params={"language":"hi-IN"},
            files={"audio":("sample.wav",wav_bytes(),"audio/wav")},
        )
        assert stt_response.status_code == 200
        transcript=stt_response.json()["transcript"]
        assert transcript and stt_response.json()["review_required"] is True
        conversation = await owner.post(f"/api/v1/patients/{patient}/conversations",
                                        json={"mode":"patient"})
        assert conversation.status_code == 201
        conversation_id = conversation.json()["id"]
        message = await owner.post(f"/api/v1/conversations/{conversation_id}/messages",
                                   json={"question":transcript,"mode":"patient","language":"hi-IN"})
        assert message.status_code == 200, message.text
        message_id = message.json()["assistant_message_id"]
        submitted = await db.messages.find_one({"conversation_id":conversation_id,"role":"user"})
        assert submitted["payload"]["question"] == transcript
        assert await db.conversations.find_one({"_id":conversation_id,"patient_id":patient})
        assert await db.messages.find_one({"_id":message_id,"patient_id":patient})
        consent_path = f"/api/v1/patients/{patient}/consents/sarvam-tts"
        consent = await owner.post(consent_path,json={"accepted":True,"policy_version":TTS_POLICY})
        assert consent.status_code == 201
        endpoint=f"/api/v1/patients/{patient}/voice/synthesize"
        body={"conversation_id":conversation_id,"message_id":message_id,"language":"hi-IN"}
        response=await owner.post(endpoint,json=body)
        assert response.status_code == 200, response.text
        assert response.headers["content-type"] == "audio/wav"
        assert response.headers["cache-control"] == "no-store"
        assert fake_tts.calls == [(message.json()["answer"]["answer"],"hi-IN")]
        assert (await stranger.post(endpoint,json=body)).status_code == 404
        wrong_language={**body,"language":"en-IN"}
        assert (await owner.post(endpoint,json=wrong_language)).status_code == 422
        await owner.delete(consent_path)
        revoked=await owner.post(endpoint,json=body)
        assert revoked.status_code == 403
        assert revoked.json()["error"]["code"] == "EXTERNAL_CONSENT_REQUIRED"
        assert len(fake_tts.calls) == 1
        stored=await db.messages.find_one({"_id":message_id})
        assert stored and stored["role"] == "assistant"
    finally:
        await owner.aclose()
        await stranger.aclose()
