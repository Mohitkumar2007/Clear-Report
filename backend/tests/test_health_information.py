import json
from dataclasses import replace
from datetime import timedelta
from urllib.parse import urlsplit

import httpx
import pytest
from pydantic import ValidationError

from app.core.security import now
from app.services.health_information import (
    AUTHORIZATION_SCOPE,
    POLICY_VERSION,
    PURPOSE,
    PublicHealthGroq,
    configured,
    validate_selection,
)
from app.services.health_library import SNAPSHOT_DATE, TOPICS, snapshot_current, source_metadata
from app.services.rag.consent import ExternalRequestPermit


def permit():
    moment = now()
    return ExternalRequestPermit('private-workspace', 'private-patient', 'private-actor',
                                 'private-consent', 'groq', PURPOSE, AUTHORIZATION_SCOPE,
                                 POLICY_VERSION, moment + timedelta(seconds=30), moment)


async def test_public_provider_sends_only_catalog_content_and_requires_its_own_permit(settings):
    seen = []

    def transport(request):
        body = json.loads(request.content)
        seen.append(body)
        assert 'private-' not in request.content.decode()
        supplied = json.loads(body['messages'][1]['content'])
        assert set(supplied) == {'question', 'passages'}
        assert supplied['question'] == TOPICS['glucose']['question']
        return httpx.Response(200, json={'choices': [{'message': {'content': '{"passage_ids":[0,1,2]}'}}]})

    provider = PublicHealthGroq(settings, httpx.MockTransport(transport))
    assert await provider.explain('glucose', permit()) == [0, 1, 2]
    for invalid in [None, replace(permit(), purpose='report_qa'),
                    replace(permit(), expires_at=now()-timedelta(seconds=1)),
                    replace(permit(), issued_at=now()-timedelta(seconds=31)),
                    replace(permit(), policy_version='stale')]:
        with pytest.raises(ValueError):
            await provider.explain('glucose', invalid)
    assert len(seen) == 1


@pytest.mark.parametrize('ids', [[0, 2], [0, 1, 2]])
def test_valid_selections_keep_intro_and_context(ids):
    validate_selection(ids)


@pytest.mark.parametrize('ids', [[0], [0, 0, 2], [0, 9, 2], [2, 0], [False, 2],
                                ['0', 2], {'passage_ids': [0, 2]}, [0, 1]])
def test_invalid_selection_cannot_insert_claims_or_remove_context(ids):
    with pytest.raises(ValueError):
        validate_selection(ids)


async def test_malformed_provider_content_is_rejected(settings):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={
        'choices': [{'message': {'content': '{"passage_ids":[0,2],"advice":"take medicine"}'}}],
    }))
    with pytest.raises(ValidationError):
        await PublicHealthGroq(settings, transport).explain('glucose', permit())


def test_library_metadata_and_expiration(settings):
    assert not configured(settings)
    assert not settings.groq_health_enabled
    assert snapshot_current(SNAPSHOT_DATE)
    assert not snapshot_current(SNAPSHOT_DATE + timedelta(days=91))
    assert not snapshot_current(SNAPSHOT_DATE - timedelta(days=1))
    assert len(TOPICS) == 6
    for topic in TOPICS:
        source = source_metadata(topic)
        assert urlsplit(source['url']).hostname == 'medlineplus.gov'
        assert source['clinically_reviewed_by_clearreport'] is False
        assert len(source['snapshot_sha256']) == 64
        assert len(TOPICS[topic]['passages']) == 3


def test_public_feature_cannot_bypass_groq_configuration(settings):
    with pytest.raises(ValidationError):
        type(settings)(_env_file=None, app_secret='test-only-generated-secret-1234567890',
                       groq_health_enabled=True)
