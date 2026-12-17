"""Sarvam REST adapters and deterministic mock implementations.

Adapters never log audio, text, provider bodies, or API credentials.
"""

import base64
import io
import wave

import httpx

from app.core.http import bounded_post


class SpeechProviderError(RuntimeError):
    """Sanitized provider or response failure."""


class SarvamSttAdapter:
    endpoint = "https://api.sarvam.ai/speech-to-text"

    def __init__(self, api_key: str, model: str, transport=None):
        self.api_key, self.model, self.transport = api_key, model, transport

    async def transcribe(self, audio: bytes, language: str) -> str:
        try:
            async with httpx.AsyncClient(timeout=25, follow_redirects=False, transport=self.transport) as client:
                payload = await bounded_post(client,
                    self.endpoint,
                    maximum=128 * 1024,
                    headers={"api-subscription-key": self.api_key},
                    data={"model": self.model, "mode": "transcribe", "language_code": language},
                    files={"file": ("recording.wav", audio, "audio/wav")},
                )
            transcript = payload.get("transcript") if isinstance(payload, dict) else None
            if not isinstance(transcript, str) or len(transcript) > 8000:
                raise SpeechProviderError("invalid speech response")
            return transcript
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise SpeechProviderError("speech transcription unavailable") from error


class SarvamTtsAdapter:
    endpoint = "https://api.sarvam.ai/text-to-speech"

    def __init__(self, api_key: str, model: str, transport=None, speakers=None):
        self.api_key, self.model, self.transport = api_key, model, transport
        self.speakers = speakers or {'en-IN': 'aparna_en_edtech', 'kn-IN': 'chaitra_kn_narration',
                                    'hi-IN': 'anand_hi_documentary'}

    async def synthesize(self, text: str, language: str) -> bytes:
        if not text.strip() or len(text) > 2500 or language not in self.speakers:
            raise SpeechProviderError('unsupported speech input')
        try:
            async with httpx.AsyncClient(timeout=25, follow_redirects=False, transport=self.transport) as client:
                payload = await bounded_post(client,
                    self.endpoint,
                    maximum=14 * 1024 * 1024,
                    headers={"api-subscription-key": self.api_key},
                    json={"text": text, "language_code": language, "model": self.model,
                          'speaker': self.speakers[language], 'speech_sample_rate': 24000,
                          "output_audio_codec": "wav", "enable_preprocessing": False},
                )
            audios = payload.get("audios") if isinstance(payload, dict) else None
            if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
                raise SpeechProviderError("invalid speech response")
            if len(audios[0]) > 14 * 1024 * 1024:
                raise SpeechProviderError("speech audio exceeds size limit")
            audio = base64.b64decode(audios[0], validate=True)
            if not audio.startswith(b"RIFF") or len(audio) > 10 * 1024 * 1024:
                raise SpeechProviderError("invalid speech audio")
            try:
                with wave.open(io.BytesIO(audio), 'rb') as wav:
                    if wav.getnframes() <= 0 or wav.getnchannels() not in {1, 2}:
                        raise SpeechProviderError('invalid speech audio')
            except (wave.Error, EOFError) as error:
                raise SpeechProviderError('invalid speech audio') from error
            return audio
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise SpeechProviderError("speech synthesis unavailable") from error


class MockSttAdapter:
    """Mock adapter makes no inference from input audio."""

    async def transcribe(self, audio: bytes, language: str) -> str:
        return ""


class MockTtsAdapter:
    """Return a brief silent WAV so local playback flow can be tested safely."""

    async def synthesize(self, text: str, language: str) -> bytes:
        output = io.BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(b"\x00\x00" * 1600)
        return output.getvalue()
