from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field

from app.api.v1.accounts import AUTH
from app.api.v1.setup import require_schema
from app.repositories.access import Access
from app.schemas.providers import Contract, ExternalAiConsentRequest
from app.services import health_information as service
from app.services.accounts import Accounts
from app.services.health_library import ATTRIBUTION, TOPICS, snapshot_current, source_metadata
from app.services.synthetic_demo import require_verified_or_owned_demo

router = APIRouter(prefix='/api/v1/patients/{patient_id}/health-information',
                   dependencies=[Depends(require_schema)])


class TopicRequest(Contract):
    topic_id: str = Field(min_length=1, max_length=40, pattern=r'^[a-z0-9-]+$')


async def scope_for(request, user, patient_id):
    db, settings = request.app.state.db, request.app.state.settings
    await require_verified_or_owned_demo(db, settings, user, str(patient_id))
    return await Access(db).authorize(user['_id'], str(patient_id), 'read')


@router.get('')
async def library(patient_id: UUID, request: Request, user=AUTH):
    scope = await scope_for(request, user, patient_id)
    consent = await service.consent_status(request.app.state.db, scope, request.app.state.settings)
    await Access(request.app.state.db).authorize(user['_id'], str(patient_id), 'read')
    return {
        'topics': [{**source_metadata(key), 'question': topic['question']}
                   for key, topic in TOPICS.items()],
        'consent': consent, 'attribution': ATTRIBUTION, 'sources_current': snapshot_current(),
    }


@router.post('')
async def explain_topic(patient_id: UUID, body: TopicRequest, request: Request, user=AUTH):
    scope = await scope_for(request, user, patient_id)
    await Accounts(request.app.state.db, request.app.state.settings).limit(
        f'public-health:{user["_id"]}', maximum=12,
    )
    return await service.explain(request.app.state.db, scope, request.app.state.settings,
                                 body.topic_id,
                                 getattr(request.app.state, 'public_health_provider', None))


@router.post('/consent', status_code=201)
async def grant(patient_id: UUID, body: ExternalAiConsentRequest, request: Request, user=AUTH):
    scope = await scope_for(request, user, patient_id)
    await service.change_consent(request.app.state.db, scope, True, body.policy_version)
    return await service.consent_status(request.app.state.db, scope, request.app.state.settings)


@router.delete('/consent', status_code=204)
async def revoke(patient_id: UUID, request: Request, user=AUTH):
    scope = await scope_for(request, user, patient_id)
    await service.change_consent(request.app.state.db, scope, False)
    return Response(status_code=204)
