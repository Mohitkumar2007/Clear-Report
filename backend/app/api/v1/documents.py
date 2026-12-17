import asyncio
import hashlib
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import Response as RawResponse
from starlette.datastructures import UploadFile

from app.api.v1.accounts import AUTH
from app.api.v1.setup import require_schema
from app.core.errors import reject
from app.core.security import now, uid
from app.repositories.access import Access, PatientRepository
from app.schemas.extraction import ReviewRequest
from app.services.accounts import Accounts
from app.services.documents import Documents
from app.services.ingestion.pages import render_page
from app.services.rag.chunking import index_document
from app.services.rag.embeddings import EmbeddingUnavailable

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_schema)])


async def service(request, user, document_id, permission="read"):
    db = request.app.state.db
    scope = await Access(db).object_scope("documents", document_id, user["_id"], permission)
    return Documents(db, request.app.state.settings, scope)


@router.post("/patients/{patient_id}/documents", status_code=202)
async def upload(patient_id: UUID, request: Request, user=AUTH):
    db, settings = request.app.state.db, request.app.state.settings
    scope = await Access(db).authorize(user["_id"], str(patient_id), "upload")
    await Accounts(db, settings).limit("upload-user:" + user["_id"], maximum=10)
    try:
        idempotency_key = str(UUID(request.headers.get("Idempotency-Key", "")))
    except ValueError:
        reject("IDEMPOTENCY_KEY_REQUIRED", 422)
    async with request.form(max_files=1, max_fields=0, max_part_size=65536) as form:
        values = form.getlist("file")
        if len(form.multi_items()) != 1 or len(values) != 1 or not isinstance(values[0], UploadFile):
            reject("ONE_FILE_REQUIRED", 422)
        async with request.app.state.upload_slots:
            document = await Documents(db, settings, scope).upload(values[0], idempotency_key)
    return {"document_id": document["_id"], "job_id": document["job_id"], "status_url": f"/api/v1/jobs/{document['job_id']}"}


@router.get("/documents/{document_id}")
async def metadata(document_id: UUID, request: Request, user=AUTH):
    return await (await service(request, user, str(document_id))).metadata(str(document_id))


@router.get("/patients/{patient_id}/documents")
async def list_documents(patient_id: UUID, request: Request, limit: int = 30, offset: int = 0, user=AUTH):
    if not 1 <= limit <= 100 or not 0 <= offset <= 10000:
        reject("INVALID_PAGINATION", 422)
    db = request.app.state.db
    scope = await Access(db).authorize(user["_id"], str(patient_id))
    docs = Documents(db, request.app.state.settings, scope)
    items = [await docs.metadata(document["_id"]) async for document in db.documents.find(
        {**scope.filter(), "active": True}, {"_id": 1}
    ).sort("created_at", -1).skip(offset).limit(limit)]
    return {"items": items, "limit": limit, "offset": offset}


@router.get("/documents/{document_id}/file")
async def download(document_id: UUID, request: Request, user=AUTH):
    docs = await service(request, user, str(document_id))
    document = await docs.repo.document(str(document_id))
    await docs.access.audit(docs.scope, "ORIGINAL_DOWNLOADED", str(document_id))
    content = docs.storage.read(document["storage_key"])
    if hashlib.sha256(content).hexdigest() != document["sha256"]:
        reject("STORAGE_INTEGRITY_ERROR", 503)
    await docs.repo.document(str(document_id))
    return Response(content, media_type="application/octet-stream", headers={
        "Content-Disposition": 'attachment; filename="report"', "Content-Security-Policy": "sandbox",
    })


@router.get("/jobs/{job_id}")
async def job(job_id: UUID, request: Request, user=AUTH):
    db = request.app.state.db
    scope = await Access(db).object_scope("ingestion_jobs", str(job_id), user["_id"])
    value = await PatientRepository(db, scope).job(str(job_id))
    await Access(db).audit(scope, "JOB_VIEWED", str(job_id))
    return {"id": value["_id"], "document_id": value["document_id"], "state": value["state"],
            "attempts": value["attempts"], "page_count": value["page_count"],
            "pages_processed": value["pages_processed"], "error_code": value["error_code"],
            "delivery_pending": value["delivery_pending"]}


@router.get("/documents/{document_id}/pages/{page_number}")
async def source_page(document_id: UUID, page_number: int, request: Request, user=AUTH):
    docs = await service(request, user, str(document_id))
    document = await docs.repo.document(str(document_id))
    if not 1 <= page_number <= document["page_count"]:
        reject("INVALID_PAGE", 404)
    page = await docs.db.document_pages.find_one({
        **docs.scope.filter(), "document_id": str(document_id),
        "document_version": document["document_version"], "page_number": page_number,
    })
    if not page:
        reject("PAGE_NOT_PROCESSED", 409)
    await docs.access.audit(docs.scope, "SOURCE_PAGE_VIEWED", page["_id"])
    return {"document_id": str(document_id), "page_number": page_number,
            "review_status": page["review_status"], "extraction_method": page["extraction_method"],
            "raw_text": page["raw_text"], "normalized_text": page["normalized_text"],
            "uncertainties": page["uncertainties"],
            "viewer_url": f"/api/v1/documents/{document_id}/pages/{page_number}/image"}


@router.get("/documents/{document_id}/pages/{page_number}/image")
async def source_image(document_id: UUID, page_number: int, request: Request, user=AUTH):
    docs = await service(request, user, str(document_id))
    document = await docs.repo.document(str(document_id))
    if not 1 <= page_number <= document["page_count"]:
        reject("INVALID_PAGE", 404)
    content = docs.storage.read(document["storage_key"])
    if hashlib.sha256(content).hexdigest() != document["sha256"]:
        reject("STORAGE_INTEGRITY_ERROR", 503)
    image = await asyncio.to_thread(render_page, content, document["media_type"], page_number)
    await docs.access.audit(docs.scope, "SOURCE_IMAGE_VIEWED", f"{document_id}:{page_number}")
    return RawResponse(image, media_type="image/png", headers={"Cache-Control": "no-store",
        "Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff"})


@router.post("/sources/{source_id}/review", status_code=201)
async def review_source(source_id: UUID, body: ReviewRequest, request: Request, user=AUTH):
    db = request.app.state.db
    locator = await db.sources.find_one({"_id": str(source_id)}, {
        "workspace_id": 1, "patient_id": 1, "document_id": 1, "document_version": 1,
    })
    if not locator:
        reject("NOT_FOUND")
    scope = await Access(db).authorize(user["_id"], locator["patient_id"], "read")
    if scope.workspace_id != locator["workspace_id"] or user["role"] != "clinician" or not user["clinician_verified"]:
        reject("NOT_FOUND")
    source = await db.sources.find_one({"_id": str(source_id), **scope.filter(), "active": True})
    if not source:
        reject("NOT_FOUND")
    document = await PatientRepository(db, scope).document(locator["document_id"])
    if document["document_version"] != locator["document_version"]:
        reject("NOT_FOUND")
    page = await PatientRepository(db, scope).db.document_pages.find_one({
        **scope.filter(), "document_id": locator["document_id"],
        "document_version": locator["document_version"], "page_number": source["page_number"],
    })
    if not page or body.status == "corrected" and not body.corrected_text:
        reject("REVIEW_REJECTED", 422)
    replacement = body.corrected_text if body.status == "corrected" else page["normalized_text"]
    event_id = uid()
    await Access(db).audit(scope, "SOURCE_REVIEW_SUBMITTED", str(source_id))
    await db.review_events.insert_one({
        "_id": event_id, **scope.filter(), "document_id": locator["document_id"],
        "document_version": locator["document_version"], "source_id": str(source_id),
        "actor_id": user["_id"], "reason": body.reason,
        "before": {"review_status": page["review_status"], "text": page["normalized_text"]},
        "after": {"review_status": body.status, "text": replacement}, "created_at": now(),
    })
    await db.document_pages.update_one({"_id": page["_id"], **scope.filter()}, {"$set": {
        "normalized_text": replacement, "review_status": "verified" if body.status == "verified" else "review_required",
    }})
    await db.sources.update_one({"_id": str(source_id), **scope.filter()}, {"$set": {"review_event_id": event_id}})
    # Corrections invalidate every cached chunk for this exact version. Rebuild only
    # with explicitly enabled local weights; no external index/provider is invoked.
    await db.chunks.delete_many({**scope.filter(), "document_id": locator["document_id"],
                                 "document_version": locator["document_version"]})
    if request.app.state.settings.allow_local_embeddings:
        try:
            await index_document(db, request.app.state.settings, scope, document)
        except EmbeddingUnavailable:
            pass
    return {"review_event_id": event_id, "source_id": str(source_id),
            "status": body.status, "review_required": body.status == "corrected"}


@router.post("/documents/{document_id}/retry", status_code=202)
async def retry(document_id: UUID, request: Request, user=AUTH):
    return await (await service(request, user, str(document_id), "upload")).retry(str(document_id))


@router.delete("/documents/{document_id}", status_code=204)
async def delete(document_id: UUID, request: Request, user=AUTH):
    await (await service(request, user, str(document_id), "manage")).delete(str(document_id))
