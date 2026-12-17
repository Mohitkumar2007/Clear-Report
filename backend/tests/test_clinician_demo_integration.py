from uuid import uuid4

from test_phase1_integration import pytestmark  # noqa: F401
from test_upload_integration import native_pdf, send

from app.workers.processing import process_job


async def test_unverified_clinician_can_use_owned_demo_without_gaining_patient_access(harness):
    db, account, app = harness
    doctor, doctor_id = await account('clinician')
    other_doctor, _ = await account('clinician')
    patient, _ = await account()
    try:
        created = await doctor.post('/api/v1/patients', json={'label': 'SYNTHETIC-DOCTOR-DEMO'})
        assert created.status_code == 201, created.text
        demo_id = created.json()['id']
        record = await db.patients.find_one({'_id': demo_id})
        assert record['owner_id'] == doctor_id and record['synthetic_demo'] is True
        assert (await doctor.get('/api/v1/me')).json()['clinician_verified'] is False
        assert [row['id'] for row in (await doctor.get('/api/v1/patients')).json()['items']] == [demo_id]
        assert (await doctor.get(f'/api/v1/patients/{demo_id}/dashboard')).status_code == 200
        assert (await doctor.get(f'/api/v1/patients/{demo_id}/conversations')).status_code == 200
        uploaded = await send(doctor, demo_id, native_pdf(), str(uuid4()))
        assert uploaded.status_code == 202
        document_id = uploaded.json()['document_id']
        await process_job(db, app.state.settings, uploaded.json()['job_id'])
        conversation = await doctor.post(f'/api/v1/patients/{demo_id}/conversations', json={'mode': 'doctor'})
        assert conversation.status_code == 201
        conversation_id = conversation.json()['id']
        answer = await doctor.post(f'/api/v1/conversations/{conversation_id}/messages', json={
            'question': 'Find glucose', 'mode': 'doctor',
        })
        assert answer.status_code == 200
        assert answer.json()['retrieved_evidence']
        assert (await doctor.get('/api/v1/auth/session')).status_code == 200
        assert (await doctor.get(f'/api/v1/conversations/{conversation_id}/messages')).status_code == 200
        source = await db.sources.find_one({'document_id': document_id})
        # An owned demo does not grant the professional ability to verify extraction.
        assert (await doctor.post(f"/api/v1/sources/{source['_id']}/review", json={
            'status': 'verified', 'reason': 'Synthetic demo review is not clinical verification',
        })).status_code == 404
        assert (await other_doctor.get(f'/api/v1/patients/{demo_id}/dashboard')).status_code == 403
        assert (await other_doctor.get(f'/api/v1/documents/{document_id}/file')).status_code == 404
        assert (await other_doctor.get(f'/api/v1/conversations/{conversation_id}/messages')).status_code == 404
        other_id = (await patient.post('/api/v1/patients', json={'label': 'SYNTHETIC-UNSHARED'})).json()['id']
        assert (await doctor.get(f'/api/v1/patients/{other_id}/dashboard')).status_code == 403
        assert (await doctor.post(f'/api/v1/patients/{other_id}/conversations', json={'mode': 'doctor'})).status_code == 403
        # The exception requires the explicit marker, not merely a synthetic-looking label.
        await db.patients.update_one({'_id': demo_id}, {'$unset': {'synthetic_demo': ''}})
        assert (await doctor.get(f'/api/v1/patients/{demo_id}/dashboard')).status_code == 403
        assert (await doctor.get(f'/api/v1/conversations/{conversation_id}/messages')).status_code == 403
        assert (await doctor.get('/api/v1/patients')).json()['items'] == []
        assert (await db.users.find_one({'_id': doctor_id}))['clinician_verified'] is False
        assert await db.audit_events.count_documents({'actor_id': doctor_id, 'event': 'SESSION_REVOKED'}) == 0
    finally:
        await doctor.aclose()
        await other_doctor.aclose()
        await patient.aclose()
