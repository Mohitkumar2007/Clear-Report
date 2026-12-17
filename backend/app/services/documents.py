from pymongo.errors import DuplicateKeyError

from app.core.errors import reject
from app.core.security import now, uid
from app.repositories.access import Access, PatientRepository
from app.services.storage.private import PrivateStorage


async def ensure_job(db, document):
    moment = now()
    job = {
        "_id": document["job_id"], "workspace_id": document["workspace_id"],
        "patient_id": document["patient_id"], "document_id": document["_id"],
        "document_version": document["document_version"], "requested_by": document["uploaded_by"],
        "state": "QUEUED", "attempts": 0, "delivery_pending": True,
        "lease_until": moment, "lease_token": "none", "next_dispatch_at": moment,
        "page_count": document["page_count"], "pages_processed": 0, "error_code": None,
        "created_at": moment,
    }
    await db.ingestion_jobs.update_one({"_id": job["_id"]}, {"$setOnInsert": job}, upsert=True)
    await db.documents.update_one({"_id": document["_id"], "active": True, "status": "UPLOADED"}, {"$set": {"status": "QUEUED"}})
    return document["job_id"]


class Documents:
    def __init__(self, db, settings, scope):
        self.db, self.settings, self.scope = db, settings, scope
        self.repo = PatientRepository(db, scope)
        self.storage = PrivateStorage(settings)
        self.access = Access(db)

    async def upload(self, upload, idempotency_key):
        await self.repo.check("upload")
        key, size, sha, metadata = await self.storage.stage(upload)
        owns_file = True
        try:
            await self.repo.check("upload")
            await self.access.audit(self.scope, "DOCUMENT_UPLOAD", "new")
            by_key = {**self.scope.filter(), "idempotency_keys": idempotency_key}
            existing = await self.db.documents.find_one(by_key)
            if existing:
                if not existing["active"] or existing["sha256"] != sha:
                    reject("IDEMPOTENCY_CONFLICT", 409)
                await ensure_job(self.db, existing)
                await self.repo.document(existing["_id"], "upload")
                return existing
            document = {
                "_id": uid(), **self.scope.filter(), "uploaded_by": self.scope.actor_id,
                "storage_key": key, "sha256": sha, "media_type": metadata["media_type"],
                "size_bytes": size, "page_count": metadata["page_count"], "document_version": 1,
                "idempotency_keys": [idempotency_key], "active": True, "status": "UPLOADED",
                "job_id": uid(), "purge_pending": False, "created_at": now(),
            }
            # A network failure may hide a successful insert. Preserve bytes until
            # recovery/GC can establish whether durable metadata references them.
            owns_file = False
            try:
                await self.db.documents.insert_one(document)
            except DuplicateKeyError:
                owns_file = True
                document = await self.db.documents.find_one(by_key)
                if document and (not document["active"] or document["sha256"] != sha):
                    reject("IDEMPOTENCY_CONFLICT", 409)
                if not document:
                    document = await self.db.documents.find_one({**self.scope.filter(), "active": True, "sha256": sha})
                    if not document:
                        reject("UPLOAD_CONFLICT", 409)
                    try:
                        await self.db.documents.update_one(
                            {**self.scope.filter(), "_id": document["_id"], "active": True},
                            {"$addToSet": {"idempotency_keys": idempotency_key}},
                        )
                    except DuplicateKeyError:
                        reject("IDEMPOTENCY_CONFLICT", 409)
            await ensure_job(self.db, document)
            await self.repo.document(document["_id"], "upload")
            return document
        finally:
            if owns_file:
                self.storage.remove(key)

    async def metadata(self, document_id):
        document = await self.repo.document(document_id)
        await self.access.audit(self.scope, "DOCUMENT_VIEWED", document_id)
        job = await self.db.ingestion_jobs.find_one({**self.scope.filter(), "_id": document["job_id"]})
        return {
            "id": document["_id"], "job_id": document["job_id"],
            "status": job["state"] if job else document["status"],
            "page_count": document["page_count"], "media_type": document["media_type"],
            "document_version": document["document_version"], "created_at": document["created_at"],
        }

    async def retry(self, document_id):
        document = await self.repo.document(document_id, "upload")
        moment = now()
        result = await self.db.ingestion_jobs.update_one({
            **self.scope.filter(), "_id": document["job_id"] , "state": "FAILED",
            "attempts": {"$lt": self.settings.job_max_attempts},
        }, {"$set": {"state": "QUEUED", "delivery_pending": True, "next_dispatch_at": moment,
                     "lease_until": moment, "lease_token": "none", "error_code": None,
                     "requested_by": self.scope.actor_id}})
        if not result.modified_count:
            reject("RETRY_UNAVAILABLE", 409)
        await self.access.audit(self.scope, "DOCUMENT_RETRIED", document_id)
        return {"document_id": document_id, "job_id": document["job_id"], "status": "QUEUED"}

    async def delete(self, document_id):
        document = await self.repo.document(document_id, "manage")
        await self.access.audit(self.scope, "DOCUMENT_DELETED", document_id)
        await self.db.documents.update_one(
            {**self.scope.filter(), "_id": document_id, "active": True},
            {"$set": {"active": False, "status": "DELETED", "purge_pending": True, "deleted_at": now()}},
        )
        await self.db.ingestion_jobs.update_many(
            {**self.scope.filter(), "document_id": document_id},
            {"$set": {"state": "DELETED", "delivery_pending": False, "lease_until": now()}},
        )
        # Remove all extracted/derived report content immediately after access
        # is tombstoned. Review/audit event metadata remains for accountability.
        for collection in ["document_pages", "sources", "observations", "medications", "findings", "chunks", "summaries"]:
            await self.db[collection].delete_many({
                **self.scope.filter(), "document_id": document_id,
            })
        try:
            self.storage.remove(document["storage_key"])
        except OSError:
            # Durable tombstone prevents access; dispatcher retries physical purge.
            return
        await scrub_deleted(self.db, document_id, self.scope.filter())


async def scrub_deleted(db, document_id, scope_filter):
    await db.documents.update_one({"_id": document_id, **scope_filter, "active": False}, {"$set": {
        "purge_pending": False, "storage_key": "deleted", "sha256": "deleted",
        "size_bytes": 0, "page_count": 0, "media_type": "application/octet-stream",
    }})
    await db.ingestion_jobs.update_many({**scope_filter, "document_id": document_id}, {"$set": {
        "state": "DELETED", "delivery_pending": False, "page_count": 0, "error_code": None,
    }})
