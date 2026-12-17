"""Read-only local deployment checks; never calls an external provider."""
import asyncio
import json

from app.core.config import ROOT, Settings
from app.db.bootstrap import schema_ready
from app.db.connection import is_ready, make_client
from app.services.rag.consent import external_chat_configured
from app.services.speech.consent import configured


async def inspect():
    settings = Settings()
    client = make_client(settings)
    try:
        database = await is_ready(client)
        schema = await schema_ready(client.clearreport) if database else False
    finally:
        await client.close()
    return {
        'deployment': 'private_loopback', 'synthetic_only': settings.synthetic_data_only,
        'mongo_reachable': database, 'schema_ready': schema,
        'frontend_build_present': (ROOT / 'frontend/dist/index.html').is_file(),
        'provider_mode': settings.provider_mode,
        'groq': {'key_present': bool(settings.groq_api_key.get_secret_value()),
                 'approval_reference_present': bool(settings.groq_approval_reference.strip()),
                 'configured': external_chat_configured(settings)},
        'sarvam': {'key_present': bool(settings.sarvam_api_key.get_secret_value()),
                   'approval_reference_present': bool(settings.sarvam_approval_reference.strip()),
                   'stt_configured': configured(settings, 'stt'),
                   'tts_configured': configured(settings, 'tts')},
        'clinical_readiness': 'not_established',
        'notes': ['Per-record consent is checked separately immediately before each provider request.',
                  'This check sends no text, audio, keys or records to external services.'],
    }


def main():
    try:
        result = asyncio.run(inspect())
    except ValueError:
        print(json.dumps({'status': 'invalid_configuration', 'action': 'Review backend settings; do not print secrets.'}))
        raise SystemExit(1) from None
    print(json.dumps(result, indent=2))
    if not all(result[key] for key in ('mongo_reachable', 'schema_ready', 'frontend_build_present')):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
