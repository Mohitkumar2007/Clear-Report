import asyncio
from uuid import uuid4

import pymupdf
from test_phase1_integration import pytestmark  # noqa: F401
from test_upload_integration import send

from app.services.storage.private import PrivateStorage
from app.workers import processing
from app.workers.processing import process_job


def synthetic_report():
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((48, 56), "SYNTHETIC REPORT ONLY\nGlucose 7.2 mmol/L\n"
                               "No real patient or medication data is present in this test.")
    payload = document.tobytes()
    document.close()
    return payload


async def test_patient_deletion_tombstones_then_purges_scoped_files_and_derived_records(harness):
    db, account, app = harness
    owner, _ = await account()
    stranger, _ = await account()
    try:
        patient_response = await owner.post("/api/v1/patients", json={"label":"SYNTHETIC-DELETE"})
        patient_id = patient_response.json()["id"]
        uploaded = await send(owner, patient_id, synthetic_report(), str(uuid4()))
        assert uploaded.status_code == 202
        document_id, job_id = uploaded.json()["document_id"], uploaded.json()["job_id"]
        assert (await process_job(db, app.state.settings, job_id))["status"] == "REVIEW_REQUIRED"
        conversation = await owner.post(
            f"/api/v1/patients/{patient_id}/conversations", json={"mode":"patient"},
        )
        message = await owner.post(
            f"/api/v1/conversations/{conversation.json()['id']}/messages",
            json={"question":"What does the synthetic report show?", "mode":"patient"},
        )
        assert message.status_code == 200
        assert await db.sources.count_documents({"patient_id":patient_id}) > 0
        assert await db.document_pages.count_documents({"patient_id":patient_id}) == 1

        # A stranger cannot trigger or observe deletion for another patient's data.
        denied = await stranger.delete(f"/api/v1/patients/{patient_id}")
        assert denied.status_code == 404
        assert await db.patients.find_one({"_id":patient_id,"active":True})

        storage = PrivateStorage(app.state.settings)
        doc_before = await db.documents.find_one({"_id":document_id})
        stored_file = storage.path(doc_before["storage_key"])
        assert stored_file.is_file()
        deleted = await owner.delete(f"/api/v1/patients/{patient_id}")
        assert deleted.status_code == 200, deleted.text
        assert deleted.json() == {"status":"deleted","purge_pending":False}
        assert not stored_file.exists()

        patient = await db.patients.find_one({"_id":patient_id})
        assert patient["active"] is False and patient["label"] == "deleted"
        doc_after = await db.documents.find_one({"_id":document_id})
        assert doc_after["active"] is False and doc_after["storage_key"] == "deleted"
        assert doc_after["sha256"] == "deleted" and doc_after["size_bytes"] == 0
        for collection in ("document_pages","sources","observations","medications","findings",
                           "chunks","summaries","review_events","messages","conversations"):
            assert await db[collection].count_documents({"patient_id":patient_id}) == 0
        assert (await owner.get(f"/api/v1/patients/{patient_id}/dashboard")).status_code == 404
        assert (await owner.get(f"/api/v1/documents/{document_id}/file")).status_code == 404
        assert (await owner.get(f"/api/v1/jobs/{job_id}")).status_code == 404
        repeated = await owner.delete(f"/api/v1/patients/{patient_id}")
        assert repeated.status_code == 200 and repeated.json()["purge_pending"] is False
        assert await db.audit_events.find_one({"_id":f"patient-purge:{patient_id}"})
    finally:
        await owner.aclose()
        await stranger.aclose()


async def test_patient_deletion_racing_active_worker_leaves_no_derived_rows(harness, monkeypatch):
    db, account, app = harness
    owner, _ = await account()
    entered, resume = asyncio.Event(), asyncio.Event()
    original_extract = processing.extract_pdf_native

    async def paused_extract(content, page_number):
        entered.set()
        await resume.wait()
        return await original_extract(content, page_number)

    monkeypatch.setattr(processing, "extract_pdf_native", paused_extract)
    try:
        patient_id = (await owner.post(
            "/api/v1/patients", json={"label": "SYNTHETIC-DELETE-RACE"},
        )).json()["id"]
        uploaded = await send(owner, patient_id, synthetic_report(), str(uuid4()))
        assert uploaded.status_code == 202
        job_id = uploaded.json()["job_id"]
        worker = asyncio.create_task(process_job(db, app.state.settings, job_id))
        await asyncio.wait_for(entered.wait(), timeout=5)

        deletion = await owner.delete(f"/api/v1/patients/{patient_id}")
        assert deletion.status_code == 200
        resume.set()
        assert await asyncio.wait_for(worker, timeout=5) == {"status": "DELETED"}
        for collection in ("document_pages", "sources", "observations", "medications",
                           "findings", "chunks", "summaries"):
            assert await db[collection].count_documents({"patient_id": patient_id}) == 0
        assert (await db.ingestion_jobs.find_one({"_id": job_id}))["state"] == "DELETED"
    finally:
        resume.set()
        await owner.aclose()
