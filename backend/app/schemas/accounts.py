from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Credentials(Input):
    login: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9@._+\-]+$")
    password: SecretStr

    @field_validator("login")
    @classmethod
    def normalize_login(cls, value):
        return value.casefold()

    @field_validator("password")
    @classmethod
    def password_length(cls, value):
        if not 12 <= len(value.get_secret_value()) <= 128:
            raise ValueError("Password must have 12–128 characters")
        return value


class Registration(Credentials):
    role: Literal["patient", "clinician"] = "patient"
    language: Literal["en-IN", "kn-IN", "hi-IN"] = "en-IN"


class PatientInput(Input):
    # Do not collect names, DOBs or contact details in synthetic development.
    label: str = Field(min_length=1, max_length=60, pattern=r"^SYNTHETIC-[A-Za-z0-9 _-]+$")


class GrantInput(Input):
    clinician_id: UUID
    expires_at: datetime
    permissions: list[Literal["read", "upload"]] = ["read"]

    @field_validator("expires_at")
    @classmethod
    def bounded_expiry(cls, value):
        if value.tzinfo is None or not datetime.now(UTC) < value <= datetime.now(UTC) + timedelta(days=30):
            raise ValueError("Grant expiry must be timezone-aware, future and within 30 days")
        return value

    @field_validator("permissions")
    @classmethod
    def requires_read(cls, value):
        if "read" not in value:
            raise ValueError("Read permission is required")
        return sorted(set(value))
