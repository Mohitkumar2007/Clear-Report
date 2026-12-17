from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.v1.accounts import AUTH
from app.api.v1.setup import require_schema
from app.core.errors import reject
from app.core.security import now
from app.repositories.access import Access, PatientRepository
from app.schemas.dashboard import (
    DashboardFinding,
    DashboardMedication,
    DashboardObservation,
    PatientDashboard,
    ReportTimelineItem,
    ReviewQueueItem,
    SourceLink,
)
from app.schemas.extraction import Uncertainty
from app.services.dashboard_comparison import comparable_series
from app.services.synthetic_demo import require_verified_or_owned_demo

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_schema)])
MAX_REPORTS = 1000
MAX_RECORDS = 500
MAX_REVIEW_PAGES = 500


@router.get("/patients/{patient_id}/dashboard", response_model=PatientDashboard)
async def dashboard(patient_id: UUID, request: Request, user=AUTH):
    db = request.app.state.db
    await require_verified_or_owned_demo(db, request.app.state.settings, user, str(patient_id))
    scope = await Access(db).authorize(user["_id"], str(patient_id), "read")
    repo = PatientRepository(db, scope)
    patient = await db.patients.find_one(
        {"workspace_id": scope.workspace_id, "_id": str(patient_id), "active": True},
        {"label": 1},
    )
    if not patient:
        reject("NOT_FOUND")

    documents = [document async for document in db.documents.find(
        {**scope.filter(), "active": True},
        {"_id": 1, "document_version": 1, "created_at": 1, "page_count": 1, "status": 1,
         "report_date_raw": 1},
    ).sort("created_at", -1).limit(MAX_REPORTS)]
    versions = {document["_id"]: document["document_version"] for document in documents}
    report_rows = [{
        "document_id": document["_id"], "document_version": document["document_version"],
        "uploaded_at": document["created_at"], "page_count": document["page_count"],
        "status": document["status"], "report_date_as_written": document.get("report_date_raw"),
    } for document in documents]
    if not versions:
        await Access(db).audit(scope, "PATIENT_DASHBOARD_VIEWED", str(patient_id))
        await repo.check()
        return PatientDashboard(patient_id=str(patient_id), patient_label=patient["label"],
                                generated_at=now(), reports=[], observations=[], medications=[],
                                findings=[], review_queue=[])

    version_filter = [{"document_id": document_id, "document_version": version}
                      for document_id, version in versions.items()]
    collection_filter = {**scope.filter(), "$or": version_filter}
    pages = [page async for page in db.document_pages.find({
        **collection_filter, "review_status": {"$in": ["not_reviewed", "review_required"]},
    }, {"document_id": 1, "document_version": 1, "page_number": 1, "uncertainties": 1})
             .sort([("document_id", 1), ("page_number", 1)]).limit(MAX_REVIEW_PAGES)]

    observations = [item async for item in db.observations.find(
        collection_filter, {"document_id": 1, "document_version": 1, "source_id": 1,
                            "raw_test_name": 1, "value_raw": 1, "numeric_value": 1,
                            "unit_raw": 1, "reference_range_raw": 1, "flag_printed": 1,
                            "review_status": 1, "report_date_raw": 1,
                            "lab_or_facility_raw": 1, "specimen_raw": 1,
                            "context_raw": 1, "method_raw": 1},
    ).sort([("document_id", 1), ("created_at", -1)]).limit(MAX_RECORDS)]
    medications = [item async for item in db.medications.find(
        collection_filter, {"document_id": 1, "document_version": 1, "source_id": 1,
                            "raw_name": 1, "raw_strength": 1, "raw_route": 1,
                            "raw_frequency": 1, "raw_duration": 1, "raw_instructions": 1,
                            "review_status": 1},
    ).sort([("document_id", 1), ("created_at", -1)]).limit(MAX_RECORDS)]
    findings = [item async for item in db.findings.find(
        collection_filter, {"document_id": 1, "document_version": 1, "source_id": 1,
                            "text_as_written": 1, "section": 1, "review_status": 1},
    ).sort([("document_id", 1), ("created_at", -1)]).limit(MAX_RECORDS)]

    source_ids = list(dict.fromkeys(item["source_id"] for rows in
                                    (observations, medications, findings) for item in rows))
    sources = [source async for source in db.sources.find({
        **scope.filter(), "_id": {"$in": source_ids}, "active": True,
    }, {"_id": 1, "document_id": 1, "document_version": 1, "page_number": 1}).limit(MAX_RECORDS * 3)] if source_ids else []
    source_map = {
        source["_id"]: source for source in sources
        if versions.get(source["document_id"]) == source["document_version"]
    }

    def source_link(item):
        source = source_map.get(item["source_id"])
        if (not source or source["document_id"] != item["document_id"]
                or source["document_version"] != item["document_version"]):
            return None
        return SourceLink(source_id=source["_id"], document_id=source["document_id"],
                          document_version=source["document_version"], page=source["page_number"])

    observation_rows = [DashboardObservation(
        test_name=item["raw_test_name"], value_as_written=item.get("value_raw"),
        unit_as_written=item.get("unit_raw"),
        reference_range_as_written=item.get("reference_range_raw"),
        flag_as_written=item.get("flag_printed"), review_status=item["review_status"],
        source=link, report_date_as_written=item.get("report_date_raw"),
        lab_as_written=item.get("lab_or_facility_raw"), specimen_as_written=item.get("specimen_raw"),
    ) for item in observations if (link := source_link(item))]
    medication_rows = [DashboardMedication(
        name_as_written=item.get("raw_name"), strength_as_written=item.get("raw_strength"),
        route_as_written=item.get("raw_route"), frequency_as_written=item.get("raw_frequency"),
        duration_as_written=item.get("raw_duration"),
        instructions_as_written=item.get("raw_instructions"), review_status=item["review_status"],
        source=link,
    ) for item in medications if (link := source_link(item))]
    finding_rows = [DashboardFinding(
        text_as_written=item["text_as_written"], section_as_written=item.get("section"),
        review_status=item["review_status"], source=link,
    ) for item in findings if (link := source_link(item))]
    review_rows = [ReviewQueueItem(
        document_id=page["document_id"], document_version=page["document_version"],
        page=page["page_number"], uncertainties=[
            Uncertainty.model_validate(value) for value in page.get("uncertainties", [])
        ],
    ) for page in pages if versions.get(page["document_id"]) == page["document_version"]]

    await Access(db).audit(scope, "PATIENT_DASHBOARD_VIEWED", str(patient_id))
    await repo.check()
    current_docs = {
        document["_id"]: document["document_version"]
        async for document in db.documents.find({
            **scope.filter(), "_id": {"$in": list(versions)}, "active": True,
        }, {"_id": 1, "document_version": 1}).limit(MAX_REPORTS)
    }
    if current_docs != versions:
        reject("STALE_DASHBOARD", 409)
    return PatientDashboard(
        patient_id=str(patient_id), patient_label=patient["label"], generated_at=now(),
        reports=[ReportTimelineItem(**item) for item in report_rows],
        observations=observation_rows,
        comparisons=comparable_series(observations, {
            source_id: SourceLink(source_id=source_id, document_id=source["document_id"],
                                  document_version=source["document_version"],
                                  page=source["page_number"])
            for source_id, source in source_map.items()
        }), medications=medication_rows,
        findings=finding_rows, review_queue=review_rows,
    )
