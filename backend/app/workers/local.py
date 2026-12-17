"""Opt-in single-process local queue runner; reuses durable job leases and checks."""
import asyncio
import logging

from app.workers.dispatch import dispatch_once
from app.workers.processing import process_job


async def run_local_worker(db, settings):
    async def process(job_id):
        await process_job(db, settings, job_id)

    while True:
        try:
            # Reuse outbox, expired-lease recovery and pending-file purge logic.
            await dispatch_once(db, settings, process)
            await asyncio.sleep(2)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - isolate worker failures; log no exception payloads
            # Never log document bodies, transcripts, connection strings or keys.
            logging.getLogger(__name__).warning("LOCAL_PROCESSING_UNAVAILABLE")
            await asyncio.sleep(5)
