import hashlib
from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException
from pymongo import ReturnDocument

from app.core.security import now, uid
from app.repositories.access import Access, PatientRepository, Scope
from app.schemas.providers import PageExtraction
from app.services.ingestion.pages import extract_pdf_native, process_page, render_page
from app.services.rag.chunking import index_document
from app.services.rag.embeddings import EmbeddingUnavailable
from app.services.storage.private import PrivateStorage


async def process_job(db, settings, job_id):
    locator = await db.ingestion_jobs.find_one({"_id": job_id}, {
        "workspace_id": 1, "patient_id": 1, "document_id": 1, "document_version": 1,
    })
    if not locator:
        return {"status": "ignored"}
    moment, lease = now(), uid()
    job = await db.ingestion_jobs.find_one_and_update({
        **locator, "state": "QUEUED", "attempts": {"$lt": settings.job_max_attempts},
    }, {"$set": {"state": "EXTRACTING", "lease_token": lease, "lease_until": moment + timedelta(seconds=60),
                 "delivery_pending": False}, "$inc": {"attempts": 1}}, return_document=ReturnDocument.AFTER)
    if not job:
        return {"status": "ignored"}
    scope = Scope(job["workspace_id"], job["patient_id"], job["requested_by"])
    repo = PatientRepository(db, scope)
    terminal, error_code = "REVIEW_REQUIRED", None
    try:
        document = await repo.document(job["document_id"], "upload")
        if document["document_version"] != job["document_version"]:
            terminal, error_code = "FAILED", "STALE_DOCUMENT_VERSION"
        else:
            storage = PrivateStorage(settings)
            content = storage.read(document["storage_key"])
            if hashlib.sha256(content).hexdigest() != document["sha256"]:
                terminal, error_code = "FAILED", "STORAGE_INTEGRITY_ERROR"
            else:
                metadata = await storage.validate(document["storage_key"])
                if metadata["page_count"] != document["page_count"] or metadata["media_type"] != document["media_type"]:
                    terminal, error_code = "FAILED", "STORAGE_INTEGRITY_ERROR"
                else:
                    for page_number in range(1, document["page_count"] + 1):
                        await repo.document(job["document_id"], "upload")
                        if metadata["media_type"] == "application/pdf":
                            native = await extract_pdf_native(content, page_number)
                        else:
                            native = ""
                        if len(native.strip()) >= 40:
                            method = "native_text"
                            output = None
                        else:
                            method = "vision"
                            render_page(content, metadata["media_type"], page_number)
                            output = PageExtraction(page_number=page_number, text="", review_required=True,
                                                   uncertainties=["Vision extraction provider is not configured."])
                        page, page_sources, structured = process_page(
                            document, page_number, native, method, output,
                            "pymupdf-native-text-v1" if method == "native_text" else "mock-vision-v1",
                        )
                        value = page.model_dump()
                        value["_id"] = f"{document['_id']}:{document['document_version']}:{page_number}"
                        value["document_id"] = document["_id"]
                        await db.document_pages.update_one({"_id": value["_id"], **scope.filter()},
                                                           {"$setOnInsert": value}, upsert=True)
                        for collection, field in [("observations", "observations"),
                                                  ("medications", "medications"), ("findings", "findings")]:
                            for record in structured[field]:
                                if record["source_id"] not in page_sources and not await db.sources.find_one({
                                    **scope.filter(), "_id": record["source_id"],
                                    "document_id": document["_id"], "document_version": document["document_version"],
                                }):
                                    continue
                                item_id = str(uuid5(NAMESPACE_URL,
                                    f"clearreport:{collection}:{document['_id']}:{document['document_version']}:{page_number}:{record['source_id']}"))
                                await db[collection].update_one({"_id": item_id, **scope.filter()}, {"$setOnInsert": {
                                    "_id": item_id, **scope.filter(), "document_id": document["_id"],
                                    "document_version": document["document_version"], "source_id": record["source_id"],
                                    **record, "review_status": "review_required", "created_at": now(),
                                }}, upsert=True)
                        if native:
                            import re
                            excerpts = [line.strip() for line in re.split(r"\r?\n", native) if line.strip()]
                            for index, excerpt in enumerate(excerpts):
                                # Store page-bounded literal spans; never derive coordinates.
                                for start in range(0, len(excerpt), 4000):
                                    exact = excerpt[start:start + 4000]
                                    source_id = str(uuid5(NAMESPACE_URL,
                                        f"clearreport:{document['_id']}:{document['document_version']}:{page_number}:{index}:{start}"))
                                    await db.sources.update_one({"_id": source_id, **scope.filter()}, {"$setOnInsert": {
                                        "_id": source_id, **scope.filter(), "document_id": document["_id"],
                                        "document_version": document["document_version"], "page_number": page_number,
                                        "exact_excerpt": exact, "coordinates": None, "active": True,
                                        "created_at": now(),
                                    }}, upsert=True)
                        await db.ingestion_jobs.update_one({"_id": job_id, "lease_token": lease},
                            {"$set": {"pages_processed": page_number}})
                    needs_vision = False
                    for page_number in range(1, document["page_count"] + 1):
                        page_record = await db.document_pages.find_one({
                            "_id": f"{document['_id']}:{document['document_version']}:{page_number}",
                            "extraction_method": "vision",
                        })
                        needs_vision = needs_vision or page_record is not None
                    error_code = "VISION_PROVIDER_UNAVAILABLE" if needs_vision else "HUMAN_REVIEW_REQUIRED"
                    try:
                        await index_document(db, settings, scope, document)
                    except EmbeddingUnavailable:
                        if error_code is None:
                            error_code = "EMBEDDING_MODEL_UNAVAILABLE"
                    if not settings.allow_local_embeddings and error_code is None:
                        error_code = "EMBEDDING_MODEL_DISABLED"
                    terminal = "REVIEW_REQUIRED"
        # Recheck grants, user state, deletion and document version before committing.
        current = await repo.document(job["document_id"], "upload")
        if current["document_version"] != job["document_version"]:
            terminal, error_code = "FAILED", "STALE_DOCUMENT_VERSION"
        await Access(db).audit(scope, "INGESTION_ENVELOPE_VALIDATED", job_id)
    except HTTPException as error:
        terminal = "FAILED"
        error_code = "ACCESS_REVOKED" if error.status_code == 404 else error.detail["code"]
    except OSError:
        terminal, error_code = "FAILED", "STORAGE_UNAVAILABLE"
    # Deletion may race a worker that already acquired its lease. Access checks
    # prevent reads, and this final sweep removes any page/source rows written
    # between the owner's tombstone and the deletion service's first purge.
    patient = await db.patients.find_one({
        "_id": job["patient_id"], "workspace_id": job["workspace_id"], "active": True,
    }, {"_id": 1})
    if not patient:
        for collection in ("document_pages", "sources", "observations", "medications",
                           "findings", "chunks", "summaries"):
            await db[collection].delete_many({**scope.filter(), "document_id": job["document_id"]})
        await db.ingestion_jobs.update_one({"_id": job_id}, {"$set": {
            "state": "DELETED", "delivery_pending": False, "lease_until": now(),
            "error_code": None,
        }})
        return {"status": "DELETED"}
    updated = await db.ingestion_jobs.update_one({
        **scope.filter(), "_id": job_id, "state": "EXTRACTING", "lease_token": lease,
    }, {"$set": {"state": terminal, "error_code": error_code, "lease_until": now()}})
    if updated.modified_count:
        await db.documents.update_one({
            **scope.filter(), "_id": job["document_id"], "active": True,
            "document_version": job["document_version"],
        }, {"$set": {"status": terminal}})
    return {"status": terminal}
