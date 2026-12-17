import asyncio
from uuid import UUID

from celery import Celery
from pymongo.errors import PyMongoError

from app.core.config import Settings
from app.db.connection import make_client
from app.workers.processing import process_job

settings = Settings()
celery = Celery("clearreport", broker=settings.redis_url.get_secret_value())
celery.conf.update(
    task_serializer="json", accept_content=["json"], result_serializer="json",
    task_ignore_result=True, task_acks_late=True, worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True, broker_connection_timeout=1,
    broker_transport_options={"socket_connect_timeout": 1, "socket_timeout": 1},
    task_publish_retry=False, worker_hijack_root_logger=False,
    worker_redirect_stdouts=False, task_default_queue="clearreport_ingestion",
)


async def run(job_id):
    client = make_client(settings)
    try:
        return await process_job(client.clearreport, settings, job_id)
    finally:
        await client.close()


@celery.task(name="clearreport.validate_upload")
def validate_upload(job_id):
    try:
        job_id = str(UUID(job_id))
    except (ValueError, TypeError):
        return {"status": "ignored"}
    try:
        return asyncio.run(run(job_id))
    except PyMongoError:
        # Durable dispatcher re-delivers unclaimed or expired-lease jobs.
        return {"status": "database_unavailable"}
