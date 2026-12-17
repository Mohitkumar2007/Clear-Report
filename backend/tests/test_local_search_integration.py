from uuid import uuid4

import pymupdf
from test_phase1_integration import pytestmark  # noqa: F401
from test_upload_integration import send

from app.workers.processing import process_job


async def test_native_pdf_lexical_search_without_bge_keeps_scope_and_versions(harness):
    db, account, app = harness
    owner, _ = await account()
    stranger, _ = await account()
    try:
        patient_id = (await owner.post('/api/v1/patients', json={'label': 'SYNTHETIC-SEARCH'})).json()['id']
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text((40, 50), 'SYNTHETIC TEST REPORT ONLY\nGlucose 7.2 mmol/L\n'
                         'All entries are fabricated for software testing.')
        content = pdf.tobytes()
        pdf.close()
        upload = await send(owner, patient_id, content, str(uuid4()))
        document_id = upload.json()['document_id']
        await process_job(db, app.state.settings, upload.json()['job_id'])
        assert await db.chunks.count_documents({'patient_id': patient_id}) == 0
        conversation_id = (await owner.post(
            f'/api/v1/patients/{patient_id}/conversations', json={'mode': 'patient'},
        )).json()['id']
        endpoint = f'/api/v1/conversations/{conversation_id}/messages'
        result = await owner.post(endpoint, json={'question': 'Find glucose', 'mode': 'patient'})
        assert result.status_code == 200
        payload = result.json()
        assert payload['answer']['status'] == 'review_required'
        assert payload['answer']['answer'] == 'Glucose 7.2 mmol/L'
        assert payload['answer']['citations']
        assert 'Glucose 7.2 mmol/L' in payload['retrieved_evidence'][0]['text']
        assert payload['retrieved_evidence'][0]['source_ids']
        normal = await owner.post(endpoint, json={'question': 'So is the glucose level normal?'})
        assert normal.status_code == 200
        assert 'can’t determine' in normal.json()['answer']['answer']
        assert 'reference range' in normal.json()['answer']['answer']
        followup = await owner.post(endpoint, json={'question': 'Is that normal?'})
        assert followup.status_code == 200
        assert 'can’t determine' in followup.json()['answer']['answer']
        assert followup.json()['retrieved_evidence'][0]['text'] == 'Glucose 7.2 mmol/L'
        assert (await stranger.post(endpoint, json={'question': 'glucose'})).status_code == 404
        missing = await owner.post(endpoint, json={'question': 'potassium'})
        assert missing.json()['retrieved_evidence'] == []
        assert missing.json()['answer']['status'] == 'insufficient_evidence'
        unsupported = await owner.post(endpoint, json={'question': 'Should I take glucose?'})
        assert unsupported.json()['answer']['status'] == 'unsupported_request'
        await db.documents.update_one({'_id': document_id}, {'$set': {'document_version': 2}})
        stale = await owner.post(endpoint, json={'question': 'glucose'})
        assert stale.json()['retrieved_evidence'] == []
    finally:
        await owner.aclose()
        await stranger.aclose()
