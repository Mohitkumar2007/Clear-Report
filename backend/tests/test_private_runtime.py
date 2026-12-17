from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.main import create_app


async def test_private_build_serves_ui_and_security_headers_without_development_docs(settings):
    settings.serve_frontend = True
    with patch('app.main.make_client', return_value=AsyncMock()):
        app = create_app(settings)
        async with (app.router.lifespan_context(app),
                    httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client):
                ui = await client.get('/')
                assert ui.status_code == 200
                assert 'id="root"' in ui.text and '/@vite/client' not in ui.text
                assert "frame-ancestors 'none'" in ui.headers['content-security-policy']
                assert ui.headers['x-frame-options'] == 'DENY'
                assert (await client.get('/docs')).status_code == 404
                assert (await client.get('/.env')).status_code == 404
                assert (await client.get('/private_uploads')).status_code == 404
                assert (await client.get('/api/v1/health/live', headers={'Host': 'evil.example'})).status_code == 400


@pytest.mark.parametrize('provider', ['groq', 'sarvam'])
def test_operator_activation_needs_mode_approval_reference_and_key(settings, provider):
    from pydantic import SecretStr

    from app.services.rag.consent import external_chat_configured
    from app.services.speech.consent import configured
    settings.provider_mode = 'live'
    settings.external_synthetic_testing_enabled = True
    settings.provider_privacy_approved = True
    settings.groq_chat_enabled = True
    settings.sarvam_stt_enabled = True
    settings.groq_api_key = SecretStr('synthetic-key')
    settings.sarvam_api_key = SecretStr('synthetic-key')
    assert not external_chat_configured(settings) and not configured(settings, 'stt')
    if provider == 'groq':
        settings.groq_approval_reference = 'synthetic-approval'
        assert external_chat_configured(settings)
        settings.provider_privacy_approved = False
        assert not external_chat_configured(settings)
    else:
        settings.sarvam_approval_reference = 'synthetic-approval'
        assert configured(settings, 'stt')
        settings.external_synthetic_testing_enabled = False
        assert not configured(settings, 'stt')
