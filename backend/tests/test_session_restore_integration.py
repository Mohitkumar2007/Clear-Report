from datetime import timedelta

from test_phase1_integration import pytestmark  # noqa: F401

from app.core.security import now


async def test_session_restore_keeps_tabs_working_and_requires_active_session_and_csrf(harness):
    db, account, _ = harness
    owner, owner_id = await account()
    stranger, _ = await account()
    try:
        session_before = await db.sessions.find_one({'user_id': owner_id})
        restored = await owner.get('/api/v1/auth/session')
        assert restored.status_code == 200
        assert restored.headers['cache-control'] == 'no-store'
        payload = restored.json()
        assert payload['user']['id'] == owner_id
        restored_csrf = payload['csrf_token']
        assert (await owner.get('/api/v1/auth/session')).json()['csrf_token'] == restored_csrf
        session_after = await db.sessions.find_one({'_id': session_before['_id']})
        assert session_before == session_after  # No lifetime extension or CSRF rotation.

        # The original tab and a restored tab can both mutate without invalidating each other.
        for number, headers in enumerate(({'X-CSRF-Token': restored_csrf}, {})):
            response = await owner.post('/api/v1/patients',
                                        json={'label': f'SYNTHETIC-RESTORE-{number}'}, headers=headers)
            assert response.status_code == 201
        invalid = await owner.post('/api/v1/patients', json={'label': 'SYNTHETIC-DENIED'},
                                   headers={'X-CSRF-Token': 'forged'})
        assert invalid.status_code == 403
        reused = await stranger.post('/api/v1/patients', json={'label': 'SYNTHETIC-DENIED'},
                                     headers={'X-CSRF-Token': restored_csrf})
        assert reused.status_code == 403
        cross_origin = await owner.get('/api/v1/auth/session', headers={'Origin': 'https://evil.example'})
        assert cross_origin.status_code == 403
        cross_site = await owner.get('/api/v1/auth/session', headers={'Sec-Fetch-Site': 'cross-site'})
        assert cross_site.status_code == 403
        await db.sessions.update_one({'_id': session_before['_id']}, {
            '$set': {'expires_at': now() - timedelta(seconds=1)},
        })
        assert (await owner.get('/api/v1/auth/session')).status_code == 401
        await db.sessions.update_one({'_id': session_before['_id']}, {
            '$set': {'expires_at': now() + timedelta(minutes=1), 'revoked': True},
        })
        assert (await owner.get('/api/v1/auth/session')).status_code == 401
        assert (await owner.post('/api/v1/patients', json={'label': 'SYNTHETIC-DENIED'},
                                 headers={'X-CSRF-Token': restored_csrf})).status_code == 401
    finally:
        await owner.aclose()
        await stranger.aclose()
