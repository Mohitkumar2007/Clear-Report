from pydantic import SecretStr
from test_phase1_integration import pytestmark  # noqa: F401
from test_upload_integration import native_pdf, new_patient, send

from app.repositories.access import Access
from app.schemas.providers import Answer, ChatRequest, Citation
from app.services.rag.chat import GroundedChat
from app.services.rag.consent import POLICY_VERSION
from app.services.rag.groq_chat import GroqChatUnavailable
from app.workers.processing import process_job


async def test_spike_followup_preserves_evidence_and_distinguishes_provider_failures(harness):
    db, account, app = harness
    owner, owner_id = await account()
    try:
        patient = await new_patient(owner)
        uploaded = await send(owner, patient, native_pdf())
        await process_job(db, app.state.settings, uploaded.json()['job_id'])
        scope = await Access(db).authorize(owner_id, patient)
        settings = app.state.settings
        settings.provider_mode = 'live'
        settings.groq_chat_enabled = True
        settings.provider_privacy_approved = True
        settings.external_synthetic_testing_enabled = True
        settings.groq_api_key = SecretStr('synthetic-test-key')
        settings.groq_approval_reference = 'synthetic-test-approval'

        class Provider:
            def __init__(self):
                self.failure = None
                self.questions = []

            async def answer(self, question, language, evidence, permit=None):
                self.questions.append(question)
                assert permit.patient_id == patient
                if self.failure == 'timeout':
                    raise GroqChatUnavailable('sanitized failure', 'PROVIDER_TIMEOUT')
                if self.failure == 'abstain':
                    return Answer(answer='Not established.', language=language,
                                  status='insufficient_evidence')
                row = next(item for item in evidence if 'Glucose 12.30 mmol/L' == item['text'])
                citation = Citation(source_id=row['source_ids'][0], page=row['page'])
                text = 'Glucose 72 mmol/L' if self.failure == 'unsupported_value' else row['text']
                rendered = 'The result is ' + text if self.failure == 'claim_mismatch' else text
                return Answer(answer=rendered, language=language, status='answered',
                              claims=[{'text': text, 'citations': [citation]}], citations=[citation],
                              uncertainties=['UNVALIDATED_PROVIDER_ADVICE'],
                              follow_up_questions=['UNVALIDATED_PROVIDER_QUESTION'])

        provider = Provider()
        chat = GroundedChat(db, settings, scope, provider)
        conversation_id = (await chat.create(owner_id, 'patient'))['id']
        lookup = await chat.message(conversation_id, owner_id, ChatRequest(question='Find glucose'))
        assert lookup.processing['status'] == 'consent_required' and not provider.questions
        consent_path = f'/api/v1/patients/{patient}/consents/groq-chat'
        assert (await owner.post(consent_path, json={
            'accepted': True, 'policy_version': POLICY_VERSION,
        })).status_code == 201
        request = ChatRequest(question='So how is glucose spike')
        accepted = await chat.message(conversation_id, owner_id, request)
        assert accepted.processing['provider'] == 'groq'
        assert 'can’t confirm' in accepted.answer.answer
        assert '12.30 mmol/L' in accepted.answer.answer
        assert accepted.answer.status == 'review_required'
        assert accepted.answer.citations
        assert 'UNVALIDATED_PROVIDER' not in accepted.answer.model_dump_json()
        normal = await chat.message(conversation_id, owner_id, ChatRequest(question='Is glucose normal?'))
        assert normal.processing['provider'] == 'groq'
        assert 'reference range' in normal.answer.answer
        assert 'can’t determine' in normal.answer.answer
        for failure, status in [('unsupported_value', 'provider_rejected'),
                                ('claim_mismatch', 'provider_rejected'),
                                ('timeout', 'provider_unavailable'),
                                ('abstain', 'provider_abstained')]:
            provider.failure = failure
            result = await chat.message(conversation_id, owner_id, request)
            assert result.processing['status'] == status
            assert 'can’t confirm' in result.answer.answer
            assert 'comparable dated measurements' in result.answer.answer
            assert '72 mmol/L' not in result.answer.answer
            assert result.answer.claims[0].text == 'Glucose 12.30 mmol/L'
            assert result.retrieved_evidence[0]['text'] == 'Glucose 12.30 mmol/L'
        provider.failure = None
        followup = await chat.message(conversation_id, owner_id, ChatRequest(question='Is it rising?'))
        assert provider.questions[-1] == 'Is it rising? glucose'
        assert 'can’t confirm' in followup.answer.answer
        calls = len(provider.questions)
        assert (await owner.delete(consent_path)).status_code == 204
        revoked = await chat.message(conversation_id, owner_id, request)
        assert revoked.processing['status'] == 'consent_required'
        assert len(provider.questions) == calls
    finally:
        await owner.aclose()
