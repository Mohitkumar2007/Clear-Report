"""Explicit live smoke check using generated synthetic data; no accuracy claims.

Requires operator activation first. Creates its own record and purpose-specific
consents, exercises the same API/services, and removes its scoped data afterward.
Outputs contain statuses, timings and sizes only; no keys, report text or transcript.
"""
import asyncio
import json
import time
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
import pymupdf

from app.core.config import ROOT, Settings
from app.main import create_app
from app.services.rag.consent import external_chat_configured
from app.services.rag.groq_chat import GroqChatProvider
from app.services.speech.consent import configured
from app.services.speech.providers import SarvamSttAdapter, SarvamTtsAdapter
from app.workers.processing import process_job


class RecordedProvider:
    def __init__(self, provider, name, report):
        self.provider, self.name, self.report = provider, name, report

    async def invoke(self, method, *args, **kwargs):
        started = time.perf_counter()
        try:
            result = await getattr(self.provider, method)(*args, **kwargs)
        except Exception as error:
            status = None
            cause = error
            while cause is not None:
                if isinstance(cause, httpx.HTTPStatusError):
                    status = cause.response.status_code
                last_type = type(cause).__name__
                cause = cause.__cause__
            self.report[self.name] = {'status': 'failed', 'http_status': status,
                                      'failure_type': last_type,
                                      'latency_ms': round((time.perf_counter() - started) * 1000, 1)}
            raise
        self.report[self.name] = {'status': 'received',
                                 'latency_ms': round((time.perf_counter() - started) * 1000, 1)}
        return result

    async def answer(self, *args, **kwargs):
        return await self.invoke('answer', *args, **kwargs)

    async def transcribe(self, *args, **kwargs):
        return await self.invoke('transcribe', *args, **kwargs)

    async def synthesize(self, *args, **kwargs):
        return await self.invoke('synthesize', *args, **kwargs)


def synthetic_pdf():
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((45, 55), 'SYNTHETIC LIVE TEST ONLY - FICTIONAL REPORT\n'
                     'Glucose 7.2 mmol/L\nAll entries are fabricated for software testing.')
    value = document.tobytes()
    document.close()
    return value


async def cleanup(db, user_id):
    user = await db.users.find_one({'_id': user_id}, {'workspace_id': 1})
    if not user:
        return
    for name in ('patients', 'documents', 'ingestion_jobs', 'audit_events', 'patient_access_grants',
                 'consent_records', 'document_pages', 'sources', 'observations', 'medications',
                 'findings', 'chunks', 'conversations', 'messages', 'review_events', 'summaries'):
        await db[name].delete_many({'workspace_id': user['workspace_id']})
    await db.memberships.delete_many({'workspace_id': user['workspace_id']})
    await db.workspaces.delete_one({'_id': user['workspace_id']})
    await db.sessions.delete_many({'user_id': user_id})
    await db.users.delete_one({'_id': user_id})


async def run(audio_path: Path):
    settings = Settings()
    if not (external_chat_configured(settings) and configured(settings, 'stt') and configured(settings, 'tts')):
        raise SystemExit('Activate approved synthetic providers before running this explicit live check.')
    if not audio_path.is_file():
        raise SystemExit('A generated synthetic WAV clip is required; never supply patient audio.')
    report = {'synthetic_only': True, 'live_requests': True, 'clinical_accuracy': 'not_measured'}
    app = create_app(settings.model_copy(update={'serve_frontend': False, 'local_worker_enabled': False}))
    groq = RecordedProvider(GroqChatProvider(settings.groq_api_key.get_secret_value(), settings.groq_chat_model), 'groq', report)
    user_id, patient_id = None, None
    async with app.router.lifespan_context(app):
        app.state.sarvam_stt_provider = RecordedProvider(SarvamSttAdapter(
            settings.sarvam_api_key.get_secret_value(), settings.sarvam_stt_model), 'sarvam_stt', report)
        app.state.sarvam_tts_provider = RecordedProvider(SarvamTtsAdapter(
            settings.sarvam_api_key.get_secret_value(), settings.sarvam_tts_model,
            speakers={'en-IN': settings.sarvam_tts_speaker_en, 'kn-IN': settings.sarvam_tts_speaker_kn,
                      'hi-IN': settings.sarvam_tts_speaker_hi}), 'sarvam_tts', report)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost',
                                     headers={'Origin': settings.allowed_origins[0]}) as client:
            try:
                credentials = {'login': 'synthetic-live-' + uuid4().hex,
                               'password': 'Synthetic-Live-Test-Only-2026!'}
                registered = await client.post('/api/v1/auth/register', json={**credentials, 'role': 'patient'})
                registered.raise_for_status()
                user_id = registered.json()['id']
                login = await client.post('/api/v1/auth/login', json=credentials)
                login.raise_for_status()
                client.headers['X-CSRF-Token'] = login.json()['csrf_token']
                created = await client.post('/api/v1/patients', json={'label': 'SYNTHETIC-LIVE-TEST'})
                created.raise_for_status()
                patient_id = created.json()['id']
                for purpose in ('groq-chat', 'sarvam-stt', 'sarvam-tts'):
                    path = f'/api/v1/patients/{patient_id}/consents/{purpose}'
                    policy = await client.get(path)
                    policy.raise_for_status()
                    consent = await client.post(path, json={'accepted': True,
                                                           'policy_version': policy.json()['policy_version']})
                    consent.raise_for_status()
                uploaded = await client.post(f'/api/v1/patients/{patient_id}/documents',
                    files={'file': ('synthetic-live.pdf', synthetic_pdf(), 'application/pdf')},
                    headers={'Idempotency-Key': str(uuid4())})
                uploaded.raise_for_status()
                await process_job(app.state.db, settings, uploaded.json()['job_id'])
                for _ in range(20):
                    job = await client.get('/api/v1/jobs/' + uploaded.json()['job_id'])
                    if job.json().get('state') not in {'QUEUED', 'EXTRACTING', 'UPLOADED'}:
                        break
                    await asyncio.sleep(.5)
                conversation = await client.post(f'/api/v1/patients/{patient_id}/conversations', json={'mode': 'patient'})
                conversation.raise_for_status()
                conversation_id = conversation.json()['id']
                with patch('app.services.rag.chat.GroqChatProvider', return_value=groq):
                    answer = await client.post(f'/api/v1/conversations/{conversation_id}/messages',
                        json={'question': 'What glucose result is printed?', 'language': 'en-IN', 'mode': 'patient'})
                answer.raise_for_status()
                report['chat'] = {'http_status': answer.status_code,
                                  'answer_status': answer.json()['answer']['status'],
                                  'processing': answer.json().get('processing')}
                groq.name = 'groq_followup'
                with patch('app.services.rag.chat.GroqChatProvider', return_value=groq):
                    followup = await client.post(f'/api/v1/conversations/{conversation_id}/messages',
                        json={'question': 'So how is glucose spike', 'language': 'en-IN', 'mode': 'patient'})
                followup.raise_for_status()
                report['followup_chat'] = {
                    'http_status': followup.status_code,
                    'processing': followup.json().get('processing'),
                    'comparison_limit_explained': 'comparable dated measurements' in followup.json()['answer']['answer'],
                    'citation_count': len(followup.json()['answer']['citations']),
                }
                tts = await client.post(f'/api/v1/patients/{patient_id}/voice/synthesize', json={
                    'conversation_id': conversation_id, 'message_id': answer.json()['assistant_message_id'],
                    'language': 'en-IN'})
                report['tts_api'] = {'http_status': tts.status_code,
                                     'audio_bytes': len(tts.content) if tts.status_code == 200 else 0}
                stt = await client.post(f'/api/v1/patients/{patient_id}/voice/transcribe?language=en-IN',
                    files={'audio': ('synthetic.wav', audio_path.read_bytes(), 'audio/wav')})
                report['stt_api'] = {'http_status': stt.status_code,
                                     'nonempty_transcript': bool(stt.json().get('transcript')) if stt.status_code == 200 else False}
            finally:
                if patient_id:
                    removed = await client.delete(f'/api/v1/patients/{patient_id}')
                    report['synthetic_record_deleted'] = removed.status_code == 200
                if user_id:
                    await cleanup(app.state.db, user_id)
    return report


if __name__ == '__main__':
    result = asyncio.run(run(ROOT / '.local/synthetic-live-test.wav'))
    (ROOT / '.local/live-provider-smoke.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
    success = (result.get('chat', {}).get('processing', {}).get('provider') == 'groq'
               and result.get('followup_chat', {}).get('comparison_limit_explained')
               and result.get('followup_chat', {}).get('citation_count', 0) > 0
               and result.get('tts_api', {}).get('http_status') == 200
               and result.get('stt_api', {}).get('http_status') == 200
               and result.get('stt_api', {}).get('nonempty_transcript')
               and result.get('synthetic_record_deleted'))
    raise SystemExit(0 if success else 1)
