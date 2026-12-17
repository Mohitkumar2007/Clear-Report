"""Measure the local synthetic upload-to-chat path without external providers."""

import asyncio
import json
import statistics
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import httpx
import psutil
import pymupdf

from app.core.config import Settings
from app.main import create_app
from app.repositories.access import Access
from app.services.rag.chat import GroundedChat
from app.workers.processing import process_job


def synthetic_pdf():
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((48, 56), "SYNTHETIC DEMONSTRATION REPORT — NOT A REAL PATIENT\n"
                     "Report date: 2026-10-05\nGlucose: 7.2 mmol/L\n"
                     "Synthetic medication entry: Example compound 250 mg\n"
                     "All values and medication names in this fixture are fabricated.")
    result = document.tobytes()
    document.close()
    return result


async def cleanup(db, user_id):
    user = await db.users.find_one({"_id": user_id}, {"workspace_id": 1})
    if not user:
        return
    workspace_id = user["workspace_id"]
    for name in ["patients", "documents", "ingestion_jobs", "audit_events",
                 "patient_access_grants", "consent_records", "document_pages", "sources",
                 "observations", "medications", "findings", "chunks", "conversations",
                 "messages", "review_events", "summaries"]:
        await db[name].delete_many({"workspace_id": workspace_id})
    await db.memberships.delete_many({"workspace_id": workspace_id})
    await db.workspaces.delete_many({"_id": workspace_id})
    await db.sessions.delete_many({"user_id": user_id})
    await db.users.delete_many({"_id": user_id})


async def run():
    with tempfile.TemporaryDirectory(prefix="clearreport-phase6-") as storage:
        settings = Settings().model_copy(update={"document_storage_root": Path(storage)})
        app = create_app(settings)
        origin = {"Origin": "http://localhost:5173"}
        user_id = None
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://localhost",
                                         headers=origin) as client:
                login = "synthetic-benchmark-" + uuid4().hex
                password = "Synthetic-Benchmark-Only-2026!"
                registered = await client.post("/api/v1/auth/register", json={
                    "login": login, "password": password, "role": "patient",
                })
                if registered.status_code != 201:
                    raise RuntimeError("Synthetic benchmark account setup failed")
                user_id = registered.json()["id"]
                authenticated = await client.post("/api/v1/auth/login", json={
                    "login": login, "password": password,
                })
                if authenticated.status_code != 200:
                    raise RuntimeError("Synthetic benchmark login failed")
                csrf = authenticated.json()["csrf_token"]
                client.headers["X-CSRF-Token"] = csrf
                created_patient = await client.post("/api/v1/patients", json={
                    "label": "SYNTHETIC-PERFORMANCE-ONLY",
                })
                if created_patient.status_code != 201:
                    raise RuntimeError("Synthetic benchmark patient setup failed")
                patient_id = created_patient.json()["id"]

                upload_start = time.perf_counter()
                uploaded = await client.post(
                    f"/api/v1/patients/{patient_id}/documents",
                    files={"file": ("synthetic-report.pdf", synthetic_pdf(), "application/pdf")},
                    headers={"Idempotency-Key": str(uuid4()), "X-CSRF-Token": csrf,
                             **origin},
                )
                upload_ms = (time.perf_counter() - upload_start) * 1000
                if uploaded.status_code != 202:
                    raise RuntimeError("Synthetic benchmark upload failed")
                upload_result = uploaded.json()

                worker_start = time.perf_counter()
                worker_result = await process_job(app.state.db, settings, upload_result["job_id"])
                worker_ms = (time.perf_counter() - worker_start) * 1000

                account = await app.state.db.users.find_one({"_id": user_id}, {"workspace_id": 1})
                query_filter = {"workspace_id": account["workspace_id"],
                                "patient_id": patient_id, "_id": upload_result["document_id"]}
                mongo_ms = []
                for _ in range(20):
                    started = time.perf_counter()
                    await app.state.db.documents.find_one(query_filter, {"_id": 1, "status": 1})
                    mongo_ms.append((time.perf_counter() - started) * 1000)

                dashboard_start = time.perf_counter()
                dashboard = await client.get(f"/api/v1/patients/{patient_id}/dashboard")
                dashboard_ms = (time.perf_counter() - dashboard_start) * 1000

                conversation = await client.post(
                    f"/api/v1/patients/{patient_id}/conversations",
                    json={"mode": "patient"},
                )
                chat_start = time.perf_counter()
                chat = await client.post(
                    f"/api/v1/conversations/{conversation.json()['id']}/messages",
                    json={"question": "What synthetic glucose value is printed?",
                          "mode": "patient", "language": "en-IN"},
                )
                chat_ms = (time.perf_counter() - chat_start) * 1000

                account = await app.state.db.users.find_one({"_id": user_id}, {"workspace_id": 1})
                owner_scope = await Access(app.state.db).authorize(user_id, patient_id)
                retrieval_start = time.perf_counter()
                visible, _sources = await GroundedChat(
                    app.state.db, settings, owner_scope,
                ).retrieve("glucose 7.2 mmol/L")
                retrieval_ms = (time.perf_counter() - retrieval_start) * 1000
                resident_mb = psutil.Process().memory_info().rss / (1024 * 1024)

                result = {
                    "synthetic_only": True,
                    "provider_mode": settings.provider_mode,
                    "local_embeddings_enabled": settings.allow_local_embeddings,
                    "workflow": {
                        "upload_status": uploaded.status_code,
                        "worker_status": worker_result["status"],
                        "dashboard_status": dashboard.status_code,
                        "chat_status": chat.status_code,
                        "chat_answer_status": chat.json()["answer"]["status"],
                        "visible_retrieval_chunks": len(visible),
                        "embedding_stage": "disabled-by-default; BGE weights not assumed",
                    },
                    "latency_ms": {
                        "upload_and_file_validation": round(upload_ms, 3),
                        "worker_native_text_and_mongo_processing": round(worker_ms, 3),
                        "dashboard_api": round(dashboard_ms, 3),
                        "chat_request_end_to_end": round(chat_ms, 3),
                        "retrieval_request_and_mongo": round(retrieval_ms, 3),
                        "single_scoped_document_find_avg_20": round(statistics.mean(mongo_ms), 3),
                        "single_scoped_document_find_p95_20": round(sorted(mongo_ms)[18], 3),
                    },
                    "process_resident_memory_mb_after": round(resident_mb, 2),
                    "notes": [
                        "Local timing sample; not a service-level objective or population benchmark.",
                        "Digital PDF native text path only; scanned-image OCR is unavailable and abstains.",
                        "Structured clinical extraction is not performed by the mock provider.",
                        "Without BGE chunks the RAG path correctly returns no evidence and abstains.",
                        "Celery broker dispatch is not measured; this script calls the worker function directly.",
                    ],
                }
                print(json.dumps(result, indent=2))
            if user_id:
                await cleanup(app.state.db, user_id)


if __name__ == "__main__":
    asyncio.run(run())
