from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.extraction import Uncertainty


class DashboardContract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceLink(DashboardContract):
    source_id: str
    document_id: str
    document_version: int
    page: int


class ReportTimelineItem(DashboardContract):
    document_id: str
    document_version: int
    uploaded_at: datetime
    page_count: int
    status: str
    report_date_as_written: str | None = None


class DashboardObservation(DashboardContract):
    test_name: str
    value_as_written: str | None
    unit_as_written: str | None
    reference_range_as_written: str | None
    flag_as_written: str | None
    review_status: str
    source: SourceLink
    report_date_as_written: str | None = None
    lab_as_written: str | None = None
    specimen_as_written: str | None = None


class ComparisonPoint(DashboardContract):
    report_date_as_written: str
    value_as_written: str
    unit_as_written: str
    source: SourceLink


class ComparisonSeries(DashboardContract):
    test_name_as_written: str
    unit_as_written: str
    lab_as_written: str
    specimen_as_written: str
    points: list[ComparisonPoint]
    reference_range_as_written: str | None = None


class DashboardMedication(DashboardContract):
    name_as_written: str | None
    strength_as_written: str | None
    route_as_written: str | None
    frequency_as_written: str | None
    duration_as_written: str | None
    instructions_as_written: str | None
    review_status: str
    source: SourceLink


class DashboardFinding(DashboardContract):
    text_as_written: str
    section_as_written: str | None
    review_status: str
    source: SourceLink


class ReviewQueueItem(DashboardContract):
    document_id: str
    document_version: int
    page: int
    uncertainties: list[Uncertainty]


class PatientDashboard(DashboardContract):
    patient_id: str
    patient_label: str
    generated_at: datetime
    reports: list[ReportTimelineItem]
    observations: list[DashboardObservation]
    comparisons: list[ComparisonSeries] = []
    medications: list[DashboardMedication]
    findings: list[DashboardFinding]
    review_queue: list[ReviewQueueItem]
    summary_status: Literal["not_available"] = "not_available"
