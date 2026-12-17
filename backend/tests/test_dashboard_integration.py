from datetime import timedelta
from uuid import uuid4

from test_phase1_integration import pytestmark  # noqa: F401
from test_upload_integration import native_pdf, process_job, send

from app.core.security import now


async def test_patient_dashboard_is_scoped_source_linked_and_review_labeled(harness):
    from app.repositories.access import Access

    db, account, app = harness
    owner, _ = await account()
    clinician, clinician_id = await account("clinician")
    stranger, _ = await account()
    try:
        patient = (await owner.post("/api/v1/patients", json={
            "label": "SYNTHETIC-DASHBOARD",
        })).json()["id"]
        upload = await send(owner, patient, native_pdf())
        document_id, job_id = upload.json()["document_id"], upload.json()["job_id"]
        assert (await process_job(db, app.state.settings, job_id))["status"] == "REVIEW_REQUIRED"
        source = await db.sources.find_one({
            "patient_id": patient, "document_id": document_id,
            "exact_excerpt": "Glucose 12.30 mmol/L",
        })
        assert source
        scope = await Access(db).authorize((await db.patients.find_one({"_id": patient}))[
            "owner_id"], patient)
        moment = now()
        await db.observations.insert_one({
            "_id": str(uuid4()), **scope.filter(), "document_id": document_id,
            "document_version": 1, "source_id": source["_id"],
            "raw_test_name": "Glucose", "value_raw": "12.30", "numeric_value": 12.3,
            "unit_raw": "mmol/L", "reference_range_raw": None, "flag_printed": None,
            "review_status": "review_required", "created_at": moment,
        })
        await db.medications.insert_one({
            "_id": str(uuid4()), **scope.filter(), "document_id": document_id,
            "document_version": 1, "source_id": source["_id"], "raw_name": "Examplemed",
            "raw_strength": "10 mg", "raw_route": None, "raw_frequency": None,
            "raw_duration": None, "raw_instructions": None, "review_status": "review_required",
            "created_at": moment,
        })
        await db.findings.insert_one({
            "_id": str(uuid4()), **scope.filter(), "document_id": document_id,
            "document_version": 1, "source_id": source["_id"],
            "text_as_written": "Glucose 12.30 mmol/L", "section": None,
            "review_status": "review_required", "created_at": moment,
        })
        # Old-version data and another patient's row must not appear on this dashboard.
        await db.observations.insert_one({
            "_id": str(uuid4()), **scope.filter(), "document_id": document_id,
            "document_version": 2, "source_id": source["_id"], "raw_test_name": "Stale result",
            "value_raw": "999", "numeric_value": 999, "unit_raw": "mg/dL",
            "review_status": "review_required", "created_at": moment,
        })
        dashboard_response = await owner.get(f"/api/v1/patients/{patient}/dashboard")
        assert dashboard_response.status_code == 200, dashboard_response.text
        payload = dashboard_response.json()
        assert payload["patient_label"] == "SYNTHETIC-DASHBOARD"
        assert payload["summary_status"] == "not_available"
        assert payload["reports"][0]["document_id"] == document_id
        assert payload["observations"] == [{
            "test_name": "Glucose", "value_as_written": "12.30", "unit_as_written": "mmol/L",
            "reference_range_as_written": None, "flag_as_written": None,
            "review_status": "review_required",
            "report_date_as_written": None, "lab_as_written": None, "specimen_as_written": None,
            "source": {"source_id": source["_id"], "document_id": document_id,
                       "document_version": 1, "page": 1},
        }]
        assert payload["medications"][0]["instructions_as_written"] is None
        assert payload["findings"][0]["text_as_written"] == "Glucose 12.30 mmol/L"
        assert payload["review_queue"][0]["document_id"] == document_id
        assert (await stranger.get(f"/api/v1/patients/{patient}/dashboard")).status_code == 404
        assert (await clinician.get(f"/api/v1/patients/{patient}/dashboard")).status_code == 403

        assert (await owner.post(f"/api/v1/patients/{patient}/grants", json={
            "clinician_id": clinician_id,
            "expires_at": (now() + timedelta(hours=1)).isoformat(),
            "permissions": ["read"],
        })).status_code == 422  # unverified clinicians cannot receive records
        await db.users.update_one({"_id": clinician_id}, {"$set": {"clinician_verified": True}})
        grant = await owner.post(f"/api/v1/patients/{patient}/grants", json={
            "clinician_id": clinician_id,
            "expires_at": (now() + timedelta(hours=1)).isoformat(),
            "permissions": ["read"],
        })
        assert grant.status_code == 201
        doctor_dashboard = await clinician.get(f"/api/v1/patients/{patient}/dashboard")
        assert doctor_dashboard.status_code == 200
        assert doctor_dashboard.json()["observations"][0]["source"]["page"] == 1
        doctor_conversation = await clinician.post(
            f"/api/v1/patients/{patient}/conversations", json={"mode": "doctor"}
        )
        assert doctor_conversation.status_code == 201
        listed = await clinician.get(f"/api/v1/patients/{patient}/conversations")
        assert listed.status_code == 200
        assert [row["id"] for row in listed.json()["items"]] == [doctor_conversation.json()["id"]]
        assert (await stranger.get(f"/api/v1/patients/{patient}/conversations")).status_code == 404
        assert (await owner.delete(
            f"/api/v1/patients/{patient}/grants/{grant.json()['id']}"
        )).status_code == 204
        assert (await clinician.get(f"/api/v1/patients/{patient}/dashboard")).status_code == 404
        assert (await clinician.get(f"/api/v1/patients/{patient}/conversations")).status_code == 404
    finally:
        await owner.aclose()
        await clinician.aclose()
        await stranger.aclose()


async def test_dashboard_exposes_comparable_verified_measurements_with_original_citations(harness):
    from app.repositories.access import Access

    db, account, app = harness
    owner, _ = await account()
    try:
        patient = (await owner.post("/api/v1/patients", json={"label": "SYNTHETIC-LAB-HISTORY"})).json()["id"]
        for index, report_date in enumerate(("2026-01-02", "2026-02-02")):
            uploaded = await send(owner, patient, native_pdf())
            document_id, job_id = uploaded.json()["document_id"], uploaded.json()["job_id"]
            await process_job(db, app.state.settings, job_id)
            source = await db.sources.find_one({"patient_id": patient, "document_id": document_id,
                                                "exact_excerpt": "Glucose 12.30 mmol/L"})
            patient_row = await db.patients.find_one({"_id": patient})
            scope = await Access(db).authorize(patient_row["owner_id"], patient)
            await db.observations.insert_one({
                "_id": str(uuid4()), **scope.filter(), "document_id": document_id,
                "document_version": 1, "source_id": source["_id"], "raw_test_name": "Glucose",
                "value_raw": f"{5 + index}.0", "numeric_value": 5.0 + index, "unit_raw": "mmol/L",
                "reference_range_raw": "3.9-6.1", "flag_printed": None, "review_status": "verified",
                "report_date_raw": report_date, "lab_or_facility_raw": "Synthetic lab",
                "specimen_raw": "Serum", "context_raw": "fasting", "method_raw": "Synthetic method",
                "created_at": now(),
            })
        response = await owner.get(f"/api/v1/patients/{patient}/dashboard")
        assert response.status_code == 200, response.text
        series, = response.json()["comparisons"]
        assert series["test_name_as_written"] == "Glucose"
        assert series["unit_as_written"] == "mmol/L"
        assert series["reference_range_as_written"] == "3.9-6.1"
        assert [point["report_date_as_written"] for point in series["points"]] == ["2026-01-02", "2026-02-02"]
        assert all(point["source"]["page"] == 1 for point in series["points"])
    finally:
        await owner.aclose()
