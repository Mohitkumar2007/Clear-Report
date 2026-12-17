from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Source(StrictModel):
    id: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    exact_excerpt: str = Field(min_length=1, max_length=4000)
    coordinates: list[float] | None = None


class Observation(StrictModel):
    raw_test_name: str = Field(min_length=1, max_length=200)
    value_raw: str | None = Field(default=None, max_length=200)
    numeric_value: float | None = None
    unit_raw: str | None = Field(default=None, max_length=80)
    reference_range_raw: str | None = Field(default=None, max_length=200)
    flag_printed: str | None = Field(default=None, max_length=40)
    source_id: str
    review_status: Literal["not_reviewed", "review_required"] = "review_required"


class Medication(StrictModel):
    raw_name: str | None = Field(default=None, max_length=200)
    raw_strength: str | None = Field(default=None, max_length=100)
    raw_route: str | None = Field(default=None, max_length=100)
    raw_frequency: str | None = Field(default=None, max_length=200)
    raw_duration: str | None = Field(default=None, max_length=100)
    raw_instructions: str | None = Field(default=None, max_length=1000)
    source_id: str
    review_status: Literal["not_reviewed", "review_required"] = "review_required"


class Finding(StrictModel):
    text_as_written: str = Field(min_length=1, max_length=4000)
    section: str | None = Field(default=None, max_length=100)
    source_id: str


class Uncertainty(StrictModel):
    field: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=500)
    source_id: str


class PageRecord(StrictModel):
    document_id: str
    workspace_id: str
    patient_id: str
    document_version: int = Field(ge=1)
    page_number: int = Field(ge=1)
    extraction_method: Literal["native_text", "vision", "failed"]
    raw_text: str
    normalized_text: str
    review_status: Literal["not_reviewed", "review_required", "verified", "failed"]
    uncertainties: list[Uncertainty]
    provider_version: str
    created_at: object

    @field_validator("created_at")
    @classmethod
    def aware_datetime(cls, value):
        from datetime import datetime
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise ValueError("created_at must be timezone-aware")
        return value


class ReviewRequest(StrictModel):
    status: Literal["verified", "corrected"]
    reason: str = Field(min_length=8, max_length=500)
    corrected_text: str | None = Field(default=None, max_length=100000)
