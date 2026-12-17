import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import ROOT, Settings


@pytest.mark.parametrize("override", [
    {"app_secret": ""}, {"mongodb_database": "other"},
    {"mongodb_uri": "mongodb://remote.example:27017"},
    {"mongodb_uri": "mongodb://localhost/other"},
    {"provider_mode": "unknown"}, {"synthetic_data_only": False},
    {'groq_chat_enabled': True}, {'sarvam_stt_enabled': True},
    {'provider_mode': 'live', 'groq_chat_enabled': True, 'provider_privacy_approved': True,
     'external_synthetic_testing_enabled': True},
    {"embedding_dimension": 3}, {"vector_search_backend": "atlas"},
    {"max_pages": 51}, {"max_upload_mb": 21},
    {"allowed_origins": ["*"]}, {"allowed_origins": ["http://localhost:5173/path"]},
    {"document_storage_root": ROOT / "frontend" / "public" / "reports"},
])
def test_rejects_unsafe_config(override):
    values = {"app_secret": "test-only-generated-secret-1234567890", **override}
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)


def test_secrets_are_redacted(settings):
    settings.groq_api_key = SecretStr("test-api-secret")
    assert "test-only-generated" not in repr(settings)
    # SecretStr remains redacted under JSON serialization too.
    assert "test-api-secret" not in settings.model_dump_json()


def test_defaults(settings):
    assert settings.embedding_dimension == 1024
    assert settings.provider_mode == "mock"
    assert settings.groq_chat_enabled is False
    assert settings.provider_privacy_approved is False
    assert settings.document_storage_root.is_absolute()


def test_env_example_parses_with_generated_secret(tmp_path):
    sample = (ROOT / ".env.example").read_text(encoding="utf-8")
    env = tmp_path / ".env"
    env.write_text(sample.replace("APP_SECRET=", "APP_SECRET=test-generated-secret-1234567890000", 1))
    settings = Settings(_env_file=env)
    assert settings.synthetic_data_only is True
    assert settings.embedding_dimension == 1024
    assert settings.groq_chat_enabled is False
    assert settings.provider_privacy_approved is False
