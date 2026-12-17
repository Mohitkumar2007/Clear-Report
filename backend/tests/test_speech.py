import base64
import io
import wave

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.services.speech.consent import configured
from app.services.speech.providers import SarvamSttAdapter, SarvamTtsAdapter, SpeechProviderError


def wav_bytes(seconds=1):
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * int(16000 * seconds))
    return output.getvalue()


@pytest.mark.asyncio
async def test_sarvam_adapters_use_current_rest_contract_and_backend_key():
    key = "synthetic-sarvam-key"
    payload = base64.b64encode(wav_bytes(0.1)).decode()

    def handler(request):
        assert request.headers["api-subscription-key"] == key
        body = request.content
        if request.url.path.endswith("speech-to-text"):
            assert b"saaras:v4" in body and b"kn-IN" in body and b"transcribe" in body
            return httpx.Response(200, json={"transcript": "synthetic Kannada phrase", "language_code": "kn-IN"})
        assert request.url.path.endswith("text-to-speech")
        assert b"bulbul:v4-flash" in body and b"kn-IN" in body
        assert b"synthetic response" in body
        return httpx.Response(200, json={"audios": [payload]})

    transport = httpx.MockTransport(handler)
    stt = SarvamSttAdapter(key, "saaras:v4", transport=transport)
    tts = SarvamTtsAdapter(key, "bulbul:v4-flash", transport=transport)
    assert await stt.transcribe(wav_bytes(0.1), "kn-IN") == "synthetic Kannada phrase"
    assert await tts.synthesize("synthetic response", "kn-IN") == wav_bytes(0.1)


@pytest.mark.asyncio
async def test_sarvam_adapter_sanitizes_api_failures():
    def failed(_request):
        return httpx.Response(503, json={"error": "private provider detail"})

    adapter = SarvamSttAdapter("synthetic-key", "saaras:v4", httpx.MockTransport(failed))
    with pytest.raises(SpeechProviderError, match="speech transcription unavailable"):
        await adapter.transcribe(wav_bytes(0.1), "en-IN")

    async def malformed(_request):
        return httpx.Response(200, json={"transcript": 55})

    malformed_adapter = SarvamSttAdapter(
        "synthetic-key", "saaras:v4", httpx.MockTransport(malformed)
    )
    with pytest.raises(SpeechProviderError, match="invalid speech response"):
        await malformed_adapter.transcribe(wav_bytes(0.1), "en-IN")


def test_external_sarvam_flags_are_off_by_default_and_synthetic_mode_is_hard_block():
    settings = Settings(_env_file=None, app_secret="synthetic-test-secret-with-more-than-32-chars")
    assert not configured(settings, "stt")
    assert not configured(settings, "tts")
    enabled = settings.model_copy(update={
        "sarvam_stt_enabled": True, "provider_privacy_approved": True,
        "sarvam_api_key": SecretStr("synthetic-key"),
    })
    assert not configured(enabled, "stt")
