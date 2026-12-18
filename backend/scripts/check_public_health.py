"""Explicit live public-source smoke test against the real loopback service.

Creates and deletes its own synthetic account/record/consent. Sends no private
medical content. This checks integration, not clinical accuracy.
"""

import asyncio
import json
import secrets
import time
from uuid import uuid4

import httpx
from live_synthetic_smoke import cleanup

from app.core.config import ROOT, Settings
from app.db.connection import make_client


async def run():
    origin = 'http://127.0.0.1:8000'
    user_id = None
    report = {'transport': 'actual_http', 'private_content_sent': False,
              'clinical_accuracy': 'not_measured'}
    async with httpx.AsyncClient(base_url=origin, headers={'Origin': origin},
                                  timeout=40, follow_redirects=False) as http:
        try:
            credentials = {'login': 'synthetic-health-' + uuid4().hex,
                           'password': secrets.token_urlsafe(32)}
            registered = await http.post('/api/v1/auth/register', json={**credentials, 'role': 'patient'})
            registered.raise_for_status()
            user_id = registered.json()['id']
            logged_in = await http.post('/api/v1/auth/login', json=credentials)
            logged_in.raise_for_status()
            http.headers['X-CSRF-Token'] = logged_in.json()['csrf_token']
            created = await http.post('/api/v1/patients', json={'label': 'SYNTHETIC-PUBLIC-HEALTH'})
            created.raise_for_status()
            patient_id = created.json()['id']
            path = f'/api/v1/patients/{patient_id}/health-information'
            library = await http.get(path)
            library.raise_for_status()
            assert library.json()['consent']['external_processing_enabled']
            granted = await http.post(path+'/consent', json={
                'accepted': True, 'policy_version': library.json()['consent']['policy_version'],
            })
            granted.raise_for_status()
            started = time.perf_counter()
            response = await http.post(path, json={'topic_id': 'glucose'})
            response.raise_for_status()
            value = response.json()
            report.update(status=response.status_code, processing=value['processing'],
                          latency_ms=round((time.perf_counter()-started)*1000, 1),
                          paragraphs=len(value['paragraphs']), source=value['source']['id'])
            assert value['processing'] == 'groq', 'Provider fell back; not a successful live check'
            revoked = await http.delete(path+'/consent')
            revoked.raise_for_status()
            denied = await http.post(path, json={'topic_id': 'glucose'})
            assert denied.status_code == 403
            report['revoked_consent_denied'] = True
        finally:
            if user_id:
                client = make_client(Settings())
                try:
                    await cleanup(client.clearreport, user_id)
                finally:
                    await client.close()
                report['test_account_removed'] = True
            output = ROOT / '.local' / 'public-health-smoke.json'
            output.parent.mkdir(exist_ok=True)
            output.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
            print(json.dumps(report))


if __name__ == '__main__':
    asyncio.run(run())
