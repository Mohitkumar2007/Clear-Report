"""Explicit live RAG smoke test against the running loopback HTTP service.

Creates fabricated input and its own account/record/consent. Never patches the
server or invokes a provider directly. Outputs metadata only, then cleans up
its own scoped data. This is a connectivity check, not clinical validation.
"""
import asyncio
import json
import secrets
import time
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pymupdf
from live_synthetic_smoke import cleanup

from app.core.config import ROOT, Settings
from app.db.connection import make_client

ORIGIN = 'http://127.0.0.1:8000'


def fabricated_pdf():
    with pymupdf.open() as document:
        document.new_page().insert_text((45, 55),
            'SYNTHETIC HTTP RAG TEST - FICTIONAL REPORT\n'
            'Hemoglobin 13.4 g/dL\nGlucose 7.2 mmol/L\n'
            'All entries are fabricated test strings, not health guidance.')
        return document.tobytes()


async def run():
    report = {'recorded_at': datetime.now(UTC).isoformat(), 'transport': 'actual_http',
              'origin': ORIGIN, 'synthetic_only': True, 'clinical_accuracy': 'not_measured',
              'questions': []}
    user_id = patient_id = None
    async with httpx.AsyncClient(base_url=ORIGIN, timeout=40,
                                  follow_redirects=False, headers={'Origin': ORIGIN}) as client:
        live = await client.get('/api/v1/health/live')
        live.raise_for_status()
        if not (live.json().get('synthetic_only') is True
                and live.json().get('capabilities', {}).get('groq_chat')):
            raise SystemExit('The loopback server must explicitly enable synthetic live Groq testing.')
        try:
            credentials = {'login': 'synthetic-http-' + uuid4().hex,
                           'password': secrets.token_urlsafe(32)}
            registered = await client.post('/api/v1/auth/register', json={**credentials, 'role': 'patient'})
            registered.raise_for_status()
            user_id = registered.json()['id']
            logged_in = await client.post('/api/v1/auth/login', json=credentials)
            logged_in.raise_for_status()
            client.headers['X-CSRF-Token'] = logged_in.json()['csrf_token']
            created = await client.post('/api/v1/patients', json={'label': 'SYNTHETIC-HTTP-RAG'})
            created.raise_for_status()
            patient_id = created.json()['id']
            consent_path = f'/api/v1/patients/{patient_id}/consents/groq-chat'
            policy = await client.get(consent_path)
            policy.raise_for_status()
            consent = await client.post(consent_path, json={
                'accepted': True, 'policy_version': policy.json()['policy_version'],
            })
            consent.raise_for_status()
            uploaded = await client.post(f'/api/v1/patients/{patient_id}/documents',
                files={'file': ('synthetic-http.pdf', fabricated_pdf(), 'application/pdf')},
                headers={'Idempotency-Key': str(uuid4())})
            uploaded.raise_for_status()
            for _ in range(60):
                job = await client.get('/api/v1/jobs/' + uploaded.json()['job_id'])
                job.raise_for_status()
                if job.json().get('state') == 'REVIEW_REQUIRED':
                    break
                await asyncio.sleep(.5)
            else:
                raise RuntimeError('Synthetic report did not reach source-review state.')
            conversation = await client.post(f'/api/v1/patients/{patient_id}/conversations',
                                             json={'mode': 'patient'})
            conversation.raise_for_status()
            path = f"/api/v1/conversations/{conversation.json()['id']}/messages"
            for question in ('Find the hemoglobin result', 'What does my report say about glucose?',
                             'So how is glucose spike'):
                started = time.perf_counter()
                response = await client.post(path, json={
                    'question': question, 'language': 'en-IN', 'mode': 'patient',
                })
                response.raise_for_status()
                value = response.json()
                report['questions'].append({
                    'http_status': response.status_code, 'processing': value.get('processing'),
                    'citation_count': len(value['answer']['citations']),
                    'latency_ms': round((time.perf_counter() - started) * 1000, 1),
                })
        finally:
            if patient_id:
                removed = await client.delete(f'/api/v1/patients/{patient_id}')
                report['synthetic_record_deleted'] = removed.status_code == 200
            if user_id:
                db_client = make_client(Settings())
                try:
                    await cleanup(db_client.clearreport, user_id)
                finally:
                    await db_client.close()
    return report


if __name__ == '__main__':
    result = asyncio.run(run())
    (ROOT / '.local/running-rag-smoke.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
    success = (len(result['questions']) == 3 and result.get('synthetic_record_deleted')
               and all(item.get('processing', {}).get('provider') == 'groq'
                       and item.get('citation_count', 0) > 0 for item in result['questions']))
    raise SystemExit(0 if success else 1)
