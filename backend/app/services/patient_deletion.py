"""Owner-only, retryable patient-record tombstoning and purge orchestration."""

from app.core.errors import reject
from app.core.security import now
from app.repositories.access import Access, Scope
from app.services.documents import scrub_deleted
from app.services.storage.private import PrivateStorage

DERIVED_COLLECTIONS = (
    "document_pages", "sources", "observations", "medications", "findings",
    "chunks", "summaries", "review_events", "messages", "conversations",
)


async def delete_patient(db, settings, actor, patient_id: str):
    """Block reads first, then idempotently purge scoped derived data and files.

    A repeated owner request resumes a partially completed purge. Document
    tombstones with failed physical purges remain for the normal dispatcher.
    """
    patient = await db.patients.find_one({
        "_id": patient_id, "workspace_id": actor["workspace_id"], "owner_id": actor["_id"],
    }, {"_id": 1, "workspace_id": 1, "owner_id": 1, "active": 1})
    membership = await db.memberships.find_one({
        "workspace_id": actor["workspace_id"], "user_id": actor["_id"],
        "role": "owner", "status": "active",
    })
    if not patient or not membership:
        reject("NOT_FOUND")
    if patient["active"]:
        scope = await Access(db).authorize(actor["_id"], patient_id, "manage")
        moment = now()
        await Access(db).audit(scope, "PATIENT_DELETION_STARTED", patient_id)
        tombstone = await db.patients.update_one({
            "_id": patient_id, "workspace_id": scope.workspace_id,
            "owner_id": actor["_id"], "active": True,
        }, {"$set": {"active": False, "label": "deleted", "deleted_at": moment}})
        if not tombstone.matched_count:
            current = await db.patients.find_one({
                "_id": patient_id, "workspace_id": scope.workspace_id,
                "owner_id": actor["_id"], "active": True,
            }, {"_id": 1})
            if current:
                reject("PATIENT_DELETION_NOT_STARTED", 409)
    else:
        scope = Scope(patient["workspace_id"], patient_id, actor["_id"])

    scope_filter = scope.filter()
    moment = now()
    # Tombstoning revokes all future data/API access before cleanup begins.
    await db.patient_access_grants.update_many(
        {**scope_filter, "revoked": False},
        {"$set": {"revoked": True, "revoked_at": moment}},
    )
    await db.consent_records.update_many(
        {**scope_filter, "revoked": False},
        {"$set": {"revoked": True, "revoked_at": moment}},
    )
    await db.ingestion_jobs.update_many(scope_filter, {"$set": {
        "state": "DELETED", "delivery_pending": False, "lease_until": moment,
    }})
    documents = [item async for item in db.documents.find(scope_filter, {
        "_id": 1, "storage_key": 1, "active": 1,
    })]
    await db.documents.update_many(
        {**scope_filter, "active": True},
        {"$set": {"active": False, "status": "DELETED", "purge_pending": True,
                  "deleted_at": moment}},
    )
    for collection in DERIVED_COLLECTIONS:
        await db[collection].delete_many(scope_filter)

    storage = PrivateStorage(settings)
    for document in documents:
        key = document.get("storage_key")
        if key == "deleted":
            continue
        try:
            storage.remove(key)
        except OSError:
            # The patient and document tombstones block access; dispatcher retries.
            continue
        await scrub_deleted(db, document["_id"], scope_filter)

    # Audit records retain operation metadata only; report text and filenames
    # are never placed in audit payloads.
    await db.audit_events.update_one({"_id": f"patient-purge:{patient_id}"}, {"$setOnInsert": {
        "_id": f"patient-purge:{patient_id}", "created_at": now(),
        "actor_id": actor["_id"], **scope_filter,
        "event": "PATIENT_DELETION_COMPLETED", "object_id": patient_id,
    }}, upsert=True)
    return {"status": "deleted", "purge_pending": await db.documents.count_documents({
        **scope_filter, "active": False, "purge_pending": True,
    }) > 0}
