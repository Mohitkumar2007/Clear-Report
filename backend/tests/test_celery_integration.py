import asyncio

from celery.contrib.testing.worker import start_worker
from test_phase1_integration import pytestmark  # noqa: F401
from test_upload_integration import new_patient, send


async def test_real_celery_solo_worker_with_in_memory_transport(harness, monkeypatch):
    from app.workers import tasks

    db, account, app = harness
    owner, _ = await account()
    try:
        patient = await new_patient(owner)
        value = (await send(owner, patient)).json()
        monkeypatch.setattr(tasks, 'settings', app.state.settings)
        monkeypatch.setitem(tasks.celery.conf, 'broker_url', 'memory://')
        with start_worker(tasks.celery, pool='solo', perform_ping_check=False, shutdown_timeout=10):
            await asyncio.to_thread(tasks.validate_upload.apply_async, args=[value['job_id']])
            async with asyncio.timeout(10):
                while True:
                    job = await db.ingestion_jobs.find_one({'_id': value['job_id']})
                    if job['state'] == 'REVIEW_REQUIRED':
                        break
                    await asyncio.sleep(0.05)
        assert job['attempts'] == 1
        assert job['error_code'] == 'VISION_PROVIDER_UNAVAILABLE'
    finally:
        await owner.aclose()
