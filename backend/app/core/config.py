from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Local synthetic development cannot enable external processing by setting a key."""

    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", extra="forbid", hide_input_in_errors=True
    )
    app_secret: SecretStr
    mongodb_uri: SecretStr = SecretStr("mongodb://127.0.0.1:27017")
    mongodb_database: Literal["clearreport"] = "clearreport"
    document_storage_root: Path = ROOT / "private_uploads"
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173",
                                  'http://localhost:8000', 'http://127.0.0.1:8000']
    provider_mode: Literal['mock', 'live'] = 'mock'
    serve_frontend: bool = False
    external_synthetic_testing_enabled: bool = False
    groq_approval_reference: str = Field(default='', max_length=300)
    sarvam_approval_reference: str = Field(default='', max_length=300)
    synthetic_data_only: Literal[True] = True
    vector_search_backend: Literal["numpy"] = "numpy"
    redis_url: SecretStr = SecretStr("redis://127.0.0.1:6379/0")
    groq_api_key: SecretStr = SecretStr("")
    groq_chat_model: str = "openai/gpt-oss-120b"
    groq_chat_enabled: bool = False
    groq_health_enabled: bool = False
    provider_privacy_approved: bool = False
    groq_vision_model: str = "qwen/qwen3.8-27b"
    sarvam_api_key: SecretStr = SecretStr("")
    sarvam_stt_model: str = "saaras:v4"
    sarvam_tts_model: str = "bulbul:v4-flash"
    sarvam_stt_enabled: bool = False
    sarvam_tts_enabled: bool = False
    sarvam_tts_speaker_en: str = 'aparna_en_edtech'
    sarvam_tts_speaker_kn: str = 'chaitra_kn_narration'
    sarvam_tts_speaker_hi: str = 'anand_hi_documentary'
    embedding_model: str = "BAAI/bge-m3"
    allow_local_embeddings: bool = False
    local_worker_enabled: bool = False
    embedding_dimension: Literal[1024] = 1024
    embedding_device: Literal["auto", "cpu", "cuda"] = "auto"
    max_upload_mb: int = Field(default=20, ge=1, le=20)
    max_pages: int = Field(default=50, ge=1, le=50)
    session_minutes: int = Field(default=30, ge=1, le=30)
    max_image_pixels: int = Field(default=20_000_000, ge=1, le=20_000_000)
    parser_timeout_seconds: int = Field(default=10, ge=1, le=15)
    parser_memory_mb: int = Field(default=384, ge=128, le=512)
    job_max_attempts: int = Field(default=3, ge=1, le=3)

    @model_validator(mode='after')
    def live_processing_requirements(self):
        if self.groq_health_enabled and not self.groq_chat_enabled:
            raise ValueError('Public health explanations require the approved Groq configuration')
        enabled = self.groq_chat_enabled or self.sarvam_stt_enabled or self.sarvam_tts_enabled
        if enabled and not (self.provider_mode == 'live' and self.provider_privacy_approved
                            and self.external_synthetic_testing_enabled):
            raise ValueError('Live providers require live mode, privacy approval and explicit synthetic testing enablement')
        if self.groq_chat_enabled and not (self.groq_approval_reference.strip()
                                          and self.groq_api_key.get_secret_value()):
            raise ValueError('Groq requires a backend key and documented approval reference')
        if (self.sarvam_stt_enabled or self.sarvam_tts_enabled) and not (
            self.sarvam_approval_reference.strip() and self.sarvam_api_key.get_secret_value()
        ):
            raise ValueError('Sarvam requires a backend key and documented approval reference')
        return self

    @field_validator("synthetic_data_only", mode="before")
    @classmethod
    def parse_synthetic_flag(cls, value):
        return True if value == "true" else value

    @field_validator("embedding_dimension", mode="before")
    @classmethod
    def parse_dimension(cls, value):
        return 1024 if value == "1024" else value

    @field_validator("app_secret")
    @classmethod
    def strong_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32 or value.get_secret_value() == "x" * 32:
            raise ValueError("APP_SECRET must be a generated secret of at least 32 characters")
        return value

    @field_validator("mongodb_uri")
    @classmethod
    def local_database(cls, value: SecretStr) -> SecretStr:
        uri = urlsplit(value.get_secret_value())
        if uri.scheme != "mongodb" or uri.hostname not in {
            "127.0.0.1", "localhost", "::1", "host.docker.internal"
        }:
            raise ValueError("Phase 0 requires loopback or Docker's explicit host alias")
        if "," in uri.netloc or uri.path not in {"", "/", "/clearreport"}:
            raise ValueError("Phase 0 requires a single local clearreport database")
        return value

    @field_validator("document_storage_root")
    @classmethod
    def private_path(cls, value: Path) -> Path:
        path = (ROOT / value).resolve()
        public = (ROOT / "frontend").resolve()
        if path == ROOT or path == public or public in path.parents:
            raise ValueError("Document storage must be outside the frontend and repository root")
        return path

    @field_validator("allowed_origins")
    @classmethod
    def explicit_local_origins(cls, values: list[str]) -> list[str]:
        for value in values:
            origin = urlsplit(value)
            if (
                origin.scheme != "http"
                or origin.hostname not in {"localhost", "127.0.0.1", "::1"}
                or origin.username or origin.password or origin.path or origin.query or origin.fragment
            ):
                raise ValueError("Phase 0 permits only explicit local HTTP origins")
        return values
