"""Durable upload/job outbox recovery. Run separately from the API and worker."""
import asyncio
import re
from datetime import timedelta

from kombu.exceptions import OperationalError
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

from app.core.config import Settings
from app.core.security import now
from app.db.connection import make_client
from app.services.documents import ensure_job, scrub_deleted
from app.services.storage.private import PrivateStorage


async def dispatch_once(db, settings, publish):
    moment = now()
    # Complete document -> job writes interrupted on standalone MongoDB.
    async for document in db.documents.find({"active": True, "status": "UPLOADED"}).limit(32):
        await ensure_job(db, document)
    # A killed worker's lease is recoverable; maximum attempts still applies.
    await db.ingestion_jobs.update_many({
        "state": "EXTRACTING", "lease_until": {"$lte": moment}, "attempts": {"$lt": settings.job_max_attempts},
    }, {"$set": {"state": "QUEUED", "delivery_pending": True, "next_dispatch_at": moment}})
    await db.ingestion_jobs.update_many({
        "state": {"$in": ["EXTRACTING", "QUEUED"]}, "lease_until": {"$lte": moment},
        "attempts": {"$gte": settings.job_max_attempts},
    }, {"$set": {"state": "FAILED", "delivery_pending": False, "error_code": "ATTEMPTS_EXHAUSTED"}})
    storage = PrivateStorage(settings)
    # A process can die after staging bytes but before inserting metadata.
    # Never remove recent staging files or anything with a database reference.
    if storage.root.is_dir():
        for path in storage.root.iterdir():
            if (path.is_symlink() or not re.fullmatch(r"[0-9a-f]{32}", path.name)
                    or not path.is_file()):
                continue
            try:
                aged = path.stat().st_mtime < moment.timestamp() - 3600
            except FileNotFoundError:
                continue
            if aged and not await db.documents.find_one({"storage_key": path.name}, {"_id": 1}):
                storage.remove(path.name)
    async for document in db.documents.find({"active": False, "purge_pending": True}).limit(32):
        await db.ingestion_jobs.update_many({
            "workspace_id": document["workspace_id"], "patient_id": document["patient_id"], "document_id": document["_id"],
        }, {"$set": {"state": "DELETED", "delivery_pending": False}})
        try:
            storage.remove(document["storage_key"])
            await scrub_deleted(db, document["_id"], {
                "workspace_id": document["workspace_id"], "patient_id": document["patient_id"],
            })
        except OSError:
            pass
    sent = 0
    async for job in db.ingestion_jobs.find({"state": "QUEUED", "next_dispatch_at": {"$lte": moment}}).limit(32):
        try:
            await publish(job["_id"])
        except (OperationalError, RedisError, OSError):
            await db.ingestion_jobs.update_one({"_id": job["_id"], "state": "QUEUED"}, {"$set": {
                "delivery_pending": True, "next_dispatch_at": moment + timedelta(seconds=5),
            }})
            continue
        await db.ingestion_jobs.update_one({"_id": job["_id"], "state": "QUEUED"}, {"$set": {
            "delivery_pending": False, "next_dispatch_at": moment + timedelta(seconds=30),
        }})
        sent += 1
    return sent


async def main():
    from app.workers.tasks import validate_upload

    settings = Settings()
    client = make_client(settings)

    async def publish(job_id):
        await asyncio.to_thread(validate_upload.apply_async, args=[job_id], task_id=job_id)

    try:
        while True:
            try:
                await dispatch_once(client.clearreport, settings, publish)
            except PyMongoError:
                # No connection strings or document data in operational output.
                print("DATABASE_UNAVAILABLE", flush=True)
            await asyncio.sleep(2)
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
