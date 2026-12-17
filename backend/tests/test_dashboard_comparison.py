from uuid import uuid4

from app.repositories.access import Scope
from app.schemas.dashboard import SourceLink
from app.services.dashboard_comparison import comparable_series


def test_comparisons_require_verified_exact_context_and_explicit_dates():
    scope = Scope("workspace", "patient", "actor")
    rows = []
    links = {}
    for index, date in enumerate(("2026-01-02", "2026-02-02")):
        source_id, document_id = str(uuid4()), str(uuid4())
        links[source_id] = SourceLink(source_id=source_id, document_id=document_id,
                                      document_version=1, page=1)
        rows.append({**scope.filter(), "source_id": source_id, "document_id": document_id,
                     "document_version": 1, "raw_test_name": "Glucose", "value_raw": str(5 + index),
                     "numeric_value": 5 + index, "unit_raw": "mmol/L", "reference_range_raw": "3.9-6.1",
                     "review_status": "verified", "report_date_raw": date,
                     "lab_or_facility_raw": "Synthetic Lab", "specimen_raw": "Serum",
                     "context_raw": "fasting", "method_raw": "method A"})
    results = comparable_series(rows, links)
    assert len(results) == 1
    assert [point.value_as_written for point in results[0].points] == ["5", "6"]
    assert [point.report_date_as_written for point in results[0].points] == ["2026-01-02", "2026-02-02"]
    assert results[0].reference_range_as_written == "3.9-6.1"
    assert all(point.source.source_id in links for point in results[0].points)


def test_comparisons_reject_unverified_incompatible_or_ambiguous_rows():
    links = {}
    rows = []
    for index, (unit, specimen, date, status) in enumerate([
        ("mg/dL", "Serum", "2026-01-02", "verified"),
        ("mmol/L", "Serum", "2026-02-02", "verified"),
        ("mmol/L", "Plasma", "2026-03-02", "verified"),
        ("mmol/L", "Serum", "02/04/2026", "verified"),
        ("mmol/L", "Serum", "2026-04-02", "review_required"),
    ]):
        source_id, document_id = str(uuid4()), str(uuid4())
        links[source_id] = SourceLink(source_id=source_id, document_id=document_id,
                                      document_version=1, page=1)
        rows.append({"source_id": source_id, "document_id": document_id, "document_version": 1,
                     "raw_test_name": "Glucose", "value_raw": "5", "numeric_value": 5,
                     "unit_raw": unit, "review_status": status, "report_date_raw": date,
                     "lab_or_facility_raw": "Synthetic Lab", "specimen_raw": specimen,
                     "context_raw": "fasting", "method_raw": "method A"})
    assert comparable_series(rows, links) == []
