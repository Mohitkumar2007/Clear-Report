import asyncio
import os
from datetime import timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pymupdf
from kombu.exceptions import OperationalError
from test_phase1_integration import pytestmark  # noqa: F401
from test_storage import pdf_bytes

from app.core.security import now
from app.services.storage.private import PrivateStorage
from app.workers.dispatch import dispatch_once
from app.workers.processing import process_job


async def new_patient(http):
    result = await http.post("/api/v1/patients", json={"label": "SYNTHETIC-UPLOAD"})
    assert result.status_code == 201, result.text
    return result.json()["id"]


async def send(http, patient, data=None, key=None):
    return await http.post(f"/api/v1/patients/{patient}/documents", files={
        "file": ("synthetic.pdf", data if data is not None else pdf_bytes(), "application/pdf"),
    }, headers={"Idempotency-Key": key or str(uuid4())})


def native_pdf():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), "SYNTHETIC REPORT\nGlucose 12.30 mmol/L\nPrinted range: 10.00–15.00 mmol/L")
    result = doc.tobytes()
    doc.close()
    return result


async def test_upload_scope_dedup_private_serving_and_deletion(harness):
    db, account, app = harness
    owner, _ = await account()
    stranger, _ = await account()
    try:
        patient = await new_patient(owner)
        other_patient = await new_patient(stranger)
        original = pdf_bytes()
        key = str(uuid4())
        first = await send(owner, patient, original, key)
        assert first.status_code == 202, first.text
        value = first.json()
        document_id, job_id = value["document_id"], value["job_id"]
        replay = await send(owner, patient, original, key)
        assert replay.json() == value
        dedup_key = str(uuid4())
        dedup = await send(owner, patient, original, dedup_key)
        assert dedup.json() == value
        assert (await send(owner, patient, pdf_bytes(2), dedup_key)).status_code == 409
        isolated = await send(stranger, other_patient, original)
        assert isolated.status_code == 202
        assert isolated.json()["document_id"] != document_id
        assert (await stranger.get(f"/api/v1/documents/{document_id}")).status_code == 404
        assert (await stranger.get(f"/api/v1/jobs/{job_id}")).status_code == 404
        assert (await stranger.get(f"/api/v1/documents/{document_id}/file")).status_code == 404
        assert (await send(stranger, patient)).status_code == 404
        response = await owner.get(f"/api/v1/documents/{document_id}/file")
        assert response.content == original
        assert response.headers["content-disposition"].startswith("attachment")
        metadata = (await owner.get(f"/api/v1/documents/{document_id}")).json()
        assert not {"storage_key", "sha256", "workspace_id"} & metadata.keys()
        assert len((await owner.get(f"/api/v1/patients/{patient}/documents")).json()["items"]) == 1
        record = await db.documents.find_one({"_id": document_id})
        assert len(list(app.state.settings.document_storage_root.iterdir())) == 2
        assert (await owner.delete(f"/api/v1/documents/{document_id}")).status_code == 204
        assert not PrivateStorage(app.state.settings).path(record["storage_key"]).exists()
        tombstone = await db.documents.find_one({"_id": document_id})
        assert tombstone["sha256"] == "deleted"
        assert tombstone["storage_key"] == "deleted"
        assert (await owner.get(f"/api/v1/documents/{document_id}/file")).status_code == 404
        assert (await owner.get(f"/api/v1/jobs/{job_id}")).status_code == 404
        assert (await process_job(db, app.state.settings, job_id))["status"] == "ignored"
        assert (await send(owner, patient, original, key)).status_code == 409
    finally:
        await owner.aclose()
        await stranger.aclose()


async def test_outbox_outage_duplicate_delivery_retry_and_integrity(harness):
    db, account, app = harness
    owner, _ = await account()
    try:
        patient = await new_patient(owner)
        value = (await send(owner, patient)).json()
        job_id, document_id = value["job_id"], value["document_id"]
        # Recover the exact interrupted document -> job boundary.
        await db.ingestion_jobs.delete_one({"_id": job_id})
        await db.documents.update_one({"_id": document_id}, {"$set": {"status": "UPLOADED"}})
        offline = AsyncMock(side_effect=OperationalError("broker unavailable"))
        assert await dispatch_once(db, app.state.settings, offline) == 0
        job = await db.ingestion_jobs.find_one({"_id": job_id})
        assert job["delivery_pending"] is True
        await db.ingestion_jobs.update_one({"_id": job_id}, {"$set": {"next_dispatch_at": now()}})
        publisher = AsyncMock()
        assert await dispatch_once(db, app.state.settings, publisher) == 1
        publisher.assert_awaited_once_with(job_id)
        results = await asyncio.gather(
            process_job(db, app.state.settings, job_id), process_job(db, app.state.settings, job_id),
        )
        assert sorted(r["status"] for r in results) == ["REVIEW_REQUIRED", "ignored"]
        job = (await owner.get(f"/api/v1/jobs/{job_id}")).json()
        assert job["attempts"] == 1 and job["pages_processed"] == 1
        assert job["error_code"] == "VISION_PROVIDER_UNAVAILABLE"
        page = await db.document_pages.find_one({"document_id": document_id, "page_number": 1})
        assert page["review_status"] == "review_required"
        assert page["raw_text"] == ""
        assert (await owner.get(f"/api/v1/documents/{document_id}/pages/1")).json()["review_status"] == "review_required"
        assert (await owner.get(f"/api/v1/documents/{document_id}/pages/1/image")).headers["content-type"] == "image/png"
        assert (await owner.post(f"/api/v1/documents/{document_id}/retry")).status_code == 409
        record = await db.documents.find_one({"_id": document_id})
        storage = PrivateStorage(app.state.settings)
        original = storage.read(record["storage_key"])
        storage.path(record["storage_key"]).write_bytes(b"tampered synthetic bytes")
        await db.ingestion_jobs.update_one({"_id": job_id}, {"$set": {
            "state": "EXTRACTING", "lease_until": now() - timedelta(seconds=1),
        }})
        await dispatch_once(db, app.state.settings, publisher)
        assert (await db.ingestion_jobs.find_one({"_id": job_id}))["state"] == "QUEUED"
        assert (await process_job(db, app.state.settings, job_id))["status"] == "FAILED"
        assert (await owner.get(f"/api/v1/documents/{document_id}/file")).status_code == 503
        assert (await owner.get(f"/api/v1/jobs/{job_id}")).json()["error_code"] == "STORAGE_INTEGRITY_ERROR"
        storage.path(record["storage_key"]).write_bytes(original)
        assert (await owner.post(f"/api/v1/documents/{document_id}/retry")).status_code == 202
        assert (await process_job(db, app.state.settings, job_id))["status"] == "REVIEW_REQUIRED"
        await db.ingestion_jobs.update_one({"_id": job_id}, {"$set": {"state": "FAILED"}})
        assert (await owner.post(f"/api/v1/documents/{document_id}/retry")).status_code == 409
        # Exhausted leases cannot loop forever or revive a document as READY.
        await db.ingestion_jobs.update_one({"_id": job_id}, {"$set": {
            "state": "EXTRACTING", "lease_until": now() - timedelta(seconds=1),
        }})
        await dispatch_once(db, app.state.settings, publisher)
        assert (await db.ingestion_jobs.find_one({"_id": job_id}))["error_code"] == "ATTEMPTS_EXHAUSTED"
        orphan = storage.path(uuid4().hex)
        orphan.write_bytes(b"synthetic orphan")
        old = now().timestamp() - 7200
        os.utime(orphan, (old, old))
        await dispatch_once(db, app.state.settings, publisher)
        assert not orphan.exists()
        assert storage.read(record["storage_key"]) == original
    finally:
        await owner.aclose()


async def test_revocation_blocks_files_jobs_and_queued_worker(harness):
    db, account, app = harness
    owner, _ = await account()
    doctor, doctor_id = await account("clinician")
    try:
        await db.users.update_one({"_id": doctor_id}, {"$set": {"clinician_verified": True}})
        patient = await new_patient(owner)
        endpoint = f"/api/v1/patients/{patient}/grants"
        response = await owner.post(endpoint, json={"clinician_id": doctor_id,
            "expires_at": (now() + timedelta(hours=1)).isoformat(), "permissions": ["read", "upload"]})
        grant_id = response.json()["id"]
        value = (await send(doctor, patient)).json()
        job_id, doc_id = value["job_id"], value["document_id"]
        assert (await doctor.get(f"/api/v1/documents/{doc_id}/file")).status_code == 200
        assert (await doctor.delete(f"/api/v1/documents/{doc_id}")).status_code == 404
        await owner.delete(endpoint + "/" + grant_id)
        for path in [f"documents/{doc_id}", f"documents/{doc_id}/file", f"jobs/{job_id}"]:
            assert (await doctor.get("/api/v1/" + path)).status_code == 404
        assert (await process_job(db, app.state.settings, job_id))["status"] == "FAILED"
        assert (await owner.get(f"/api/v1/jobs/{job_id}")).json()["error_code"] == "ACCESS_REVOKED"
        assert (await owner.post(f"/api/v1/documents/{doc_id}/retry")).status_code == 202
        assert (await process_job(db, app.state.settings, job_id))["status"] == "REVIEW_REQUIRED"
    finally:
        await owner.aclose()
        await doctor.aclose()


async def test_native_page_citation_and_audited_review(harness):
    db, account, app = harness
    owner, _ = await account()
    clinician, clinician_id = await account("clinician")
    try:
        await db.users.update_one({"_id": clinician_id}, {"$set": {"clinician_verified": True}})
        patient = await new_patient(owner)
        grant_url = f"/api/v1/patients/{patient}/grants"
        grant = await owner.post(grant_url, json={
            "clinician_id": clinician_id,
            "expires_at": (now() + timedelta(hours=1)).isoformat(),
            "permissions": ["read"],
        })
        assert grant.status_code == 201, grant.text
        result = await send(owner, patient, native_pdf())
        doc_id, job_id = result.json()["document_id"], result.json()["job_id"]
        assert (await process_job(db, app.state.settings, job_id))["status"] == "REVIEW_REQUIRED"
        page = await owner.get(f"/api/v1/documents/{doc_id}/pages/1")
        assert page.status_code == 200
        assert "Glucose 12.30 mmol/L" in page.json()["raw_text"]
        assert page.json()["review_status"] == "not_reviewed"
        source = await db.sources.find_one({"document_id": doc_id, "exact_excerpt": "Glucose 12.30 mmol/L"})
        assert source and source["coordinates"] is None
        source_id = source["_id"]
        review = await clinician.post(f"/api/v1/sources/{source_id}/review", json={
            "status": "corrected", "reason": "Synthetic review fixture correction",
            "corrected_text": "Glucose 12.30 mmol/L (synthetic reviewer note)",
        })
        assert review.status_code == 201, review.text
        updated = await owner.get(f"/api/v1/documents/{doc_id}/pages/1")
        assert updated.json()["raw_text"].startswith("SYNTHETIC REPORT")
        assert "synthetic reviewer note" in updated.json()["normalized_text"]
        event = await db.review_events.find_one({"_id": review.json()["review_event_id"]})
        assert event["before"]["text"] == page.json()["normalized_text"]
        assert event["after"]["text"] == updated.json()["normalized_text"]
        assert (await owner.get(f"/api/v1/documents/{doc_id}/pages/1/image")).headers["content-type"] == "image/png"
        assert (await clinician.get(f"/api/v1/documents/{doc_id}/pages/1")).status_code == 200
        assert (await clinician.post(f"/api/v1/sources/{source_id}/review", json={
            "status": "verified", "reason": "Second synthetic review",
        })).status_code == 201
        assert (await owner.delete(f"/api/v1/documents/{doc_id}")).status_code == 204
        assert await db.document_pages.find_one({"document_id": doc_id}) is None
        assert await db.sources.find_one({"document_id": doc_id}) is None
        assert (await clinician.post(f"/api/v1/sources/{source_id}/review", json={
            "status": "verified", "reason": "Review after deletion should fail",
        })).status_code == 404
    finally:
        await owner.aclose()
        await clinician.aclose()


async def test_patient_scoped_chat_abstains_and_returns_only_authorized_evidence(harness):
    import numpy as np

    db, account, app = harness
    owner, _ = await account()
    stranger, stranger_id = await account()
    try:
        patient = await new_patient(owner)
        other_patient = await new_patient(stranger)
        upload = await send(owner, patient, native_pdf())
        document_id = upload.json()["document_id"]
        assert (await process_job(db, app.state.settings, upload.json()["job_id"]))["status"] == "REVIEW_REQUIRED"
        source_excerpt = "Glucose 12.30 mmol/L"
        from app.repositories.access import Access
        from app.services.rag.chat import GroundedChat
        owner_id = (await db.patients.find_one({"_id": patient}))['owner_id']
        scope = await Access(db).authorize(owner_id, patient)
        source = None
        async for item in db.sources.find({"document_id": document_id}):
            if source_excerpt in item["exact_excerpt"]:
                source = item
                break
        vector = np.zeros(1024, dtype=np.float32)
        vector[0] = 1
        owner_chunk_id = str(uuid4())
        await db.chunks.insert_one({
            "_id": owner_chunk_id, **scope.filter(), "document_id": document_id,
            "document_version": 1, "page_number": 1, "source_ids": [source["_id"]],
            "text": source_excerpt, "embedding_model": "synthetic-test-vector",
            "embedding": vector.tolist(), "review_status": "not_reviewed", "active": True,
            "created_at": now(),
        })
        mongo_keyword_hits = [item["_id"] async for item in db.chunks.find({
            **scope.filter(), "document_id": document_id, "active": True,
            "$text": {"$search": "glucose", "$language": "none"},
        }, {"_id": 1})]
        assert owner_chunk_id in mongo_keyword_hits
        chat = GroundedChat(db, app.state.settings, scope)
        conversation = await chat.create(scope.actor_id, "patient")
        from app.schemas.providers import ChatRequest
        answer = await chat.message(conversation["id"], scope.actor_id,
                                    ChatRequest(question="What glucose result is printed?", mode="patient"))
        assert answer.answer.status == "review_required"
        assert answer.answer.citations
        assert answer.answer.answer == source_excerpt
        assert len(answer.retrieved_evidence) == 1
        assert answer.retrieved_evidence[0]["text"] == source_excerpt
        assert answer.retrieved_evidence[0]["source_ids"] == [source["_id"]]
        history = await db.messages.find({"conversation_id": conversation["id"]}).to_list()
        assert len(history) == 2
        other_upload = await send(stranger, other_patient, native_pdf())
        assert (await process_job(db, app.state.settings, other_upload.json()["job_id"]))["status"] == "REVIEW_REQUIRED"
        other_doc = other_upload.json()["document_id"]
        other_source = await db.sources.find_one({"document_id": other_doc,
                                                   "exact_excerpt": source_excerpt})
        stranger_scope = await Access(db).authorize(stranger_id, other_patient)
        other_vector = np.zeros(1024, dtype=np.float32)
        other_vector[0] = 1
        await db.chunks.insert_one({
            "_id": str(uuid4()), **stranger_scope.filter(), "document_id": other_doc,
            "document_version": 1, "page_number": 1, "source_ids": [other_source["_id"]],
            "text": source_excerpt, "embedding_model": "synthetic-test-vector",
            "embedding": other_vector.tolist(), "review_status": "not_reviewed", "active": True,
            "created_at": now(),
        })
        owner_evidence, _ = await chat.retrieve("glucose")
        assert all(other_source["_id"] not in item["source_ids"] for item in owner_evidence)
        stranger_scope = await Access(db).authorize(stranger_id, other_patient)
        isolated = await GroundedChat(db, app.state.settings, stranger_scope).retrieve("glucose")
        assert isolated[0] and all(item["source_ids"] == [other_source["_id"]]
                                   for item in isolated[0])
    finally:
        await owner.aclose()
        await stranger.aclose()


async def test_groq_request_rechecks_privacy_flag_consent_and_revocation(harness):
    import numpy as np
    from pydantic import SecretStr

    from app.repositories.access import Access
    from app.schemas.providers import Answer, ChatRequest, Citation
    from app.services.rag.chat import GroundedChat
    from app.services.rag.consent import POLICY_VERSION
    from app.services.rag.groq_chat import GroqChatUnavailable

    db, account, app = harness
    owner, _ = await account()
    clinician, clinician_id = await account("clinician")
    try:
        await db.users.update_one({"_id": clinician_id}, {"$set": {"clinician_verified": True}})
        patient = await new_patient(owner)
        upload = await send(owner, patient, native_pdf())
        document_id, job_id = upload.json()["document_id"], upload.json()["job_id"]
        assert (await process_job(db, app.state.settings, job_id))["status"] == "REVIEW_REQUIRED"
        source = await db.sources.find_one({"document_id": document_id,
                                            "exact_excerpt": "Glucose 12.30 mmol/L"})
        assert source
        vector = np.zeros(1024, dtype=np.float32)
        vector[0] = 1
        scope = await Access(db).authorize((await db.patients.find_one({"_id": patient}))['owner_id'], patient)
        await db.chunks.insert_one({
            "_id": str(uuid4()), **scope.filter(), "document_id": document_id,
            "document_version": 1, "page_number": 1, "source_ids": [source["_id"]],
            "text": source["exact_excerpt"], "embedding_model": "synthetic-test-vector",
            "embedding": vector.tolist(), "review_status": "not_reviewed", "active": True,
            "created_at": now(),
        })

        class MockProvider:
            def __init__(self):
                self.calls = 0
                self.fail = False

            async def answer(self, question, language, evidence, permit=None):
                self.calls += 1
                if self.fail:
                    raise GroqChatUnavailable("synthetic provider failure")
                assert permit is not None
                assert permit.patient_id == patient
                assert permit.actor_id in {scope.actor_id, clinician_id}
                assert question == "What glucose result is printed?"
                assert evidence == [{"page": 1, "text": "Glucose 12.30 mmol/L",
                                    "source_ids": [source["_id"]]}]
                citation = Citation(source_id=source["_id"], page=1)
                return Answer(answer="Glucose 12.30 mmol/L", language=language,
                              citations=[citation],
                              claims=[{"text": "Glucose 12.30 mmol/L", "citations": [citation]}],
                              status="answered", review_required=True)

        app.state.settings.groq_chat_enabled = True
        app.state.settings.provider_mode = 'live'
        app.state.settings.external_synthetic_testing_enabled = True
        app.state.settings.groq_approval_reference = 'synthetic-test-approval'
        app.state.settings.provider_privacy_approved = False
        app.state.settings.groq_api_key = SecretStr("synthetic-test-key")
        provider = MockProvider()
        chat = GroundedChat(db, app.state.settings, scope, provider)
        conversation = await chat.create(scope.actor_id, "patient")
        request = ChatRequest(question="What glucose result is printed?", mode="patient")

        blocked = await chat.message(conversation["id"], scope.actor_id, request)
        assert blocked.answer.status == "review_required" and provider.calls == 0
        assert blocked.processing == {'provider': 'local', 'status': 'local_lookup'}

        app.state.settings.provider_privacy_approved = True
        consent_path = f"/api/v1/patients/{patient}/consents/groq-chat"
        unsupported = await chat.message(conversation["id"], scope.actor_id,
                                         ChatRequest(question="What dose should I take?", mode="patient"))
        assert unsupported.answer.status == "unsupported_request" and provider.calls == 0
        consent = await owner.post(consent_path, json={"accepted": True, "policy_version": POLICY_VERSION})
        assert consent.status_code == 201, consent.text
        allowed = await chat.message(conversation["id"], scope.actor_id, request)
        assert allowed.answer.status == "answered" and provider.calls == 1
        assert allowed.processing == {'provider': 'groq', 'status': 'evidence_validated'}
        saved = await db.messages.find_one({'_id': str(allowed.assistant_message_id)})
        assert saved['payload']['processing'] == allowed.processing
        provider.fail = True
        unavailable = await chat.message(conversation["id"], scope.actor_id, request)
        assert unavailable.answer.status == "review_required" and provider.calls == 2
        assert unavailable.processing == {'provider': 'local', 'status': 'provider_unavailable',
                                          'reason': 'PROVIDER_UNAVAILABLE'}
        provider.fail = False

        await db.consent_records.update_one({"patient_id": patient, "revoked": False},
                                            {"$set": {"expires_at": now() - timedelta(seconds=1)}})
        expired = await chat.message(conversation["id"], scope.actor_id, request)
        assert expired.answer.status == "review_required" and provider.calls == 2
        assert expired.processing['status'] == 'consent_required'
        renewed = await owner.post(consent_path, json={"accepted": True, "policy_version": POLICY_VERSION})
        assert renewed.status_code == 201
        allowed_again = await chat.message(conversation["id"], scope.actor_id, request)
        assert allowed_again.answer.status == "answered" and provider.calls == 3

        grant_path = f"/api/v1/patients/{patient}/grants"
        grant = await owner.post(grant_path, json={
            "clinician_id": clinician_id,
            "expires_at": (now() + timedelta(hours=1)).isoformat(),
            "permissions": ["read"],
        })
        assert grant.status_code == 201, grant.text
        clinician_scope = await Access(db).authorize(clinician_id, patient, "read")
        clinician_chat = GroundedChat(db, app.state.settings, clinician_scope, provider)
        clinician_conversation = await clinician_chat.create(clinician_id, "doctor")
        clinician_answer = await clinician_chat.message(
            clinician_conversation["id"], clinician_id,
            ChatRequest(question="What glucose result is printed?", mode="doctor"),
        )
        assert clinician_answer.answer.status == "answered" and provider.calls == 4
        assert (await owner.delete(f"{grant_path}/{grant.json()['id']}")).status_code == 204
        from fastapi import HTTPException
        try:
            await clinician_chat.message(
                clinician_conversation["id"], clinician_id,
                ChatRequest(question="What glucose result is printed?", mode="doctor"),
            )
        except HTTPException as error:
            assert error.status_code == 404
        else:
            raise AssertionError("revoked clinician access was accepted")
        assert provider.calls == 4

        assert (await owner.delete(consent_path)).status_code == 204
        revoked = await chat.message(conversation["id"], scope.actor_id, request)
        assert revoked.answer.status == "review_required" and provider.calls == 4
        assert revoked.processing == {'provider': 'local', 'status': 'consent_required'}
    finally:
        await owner.aclose()
        await clinician.aclose()
