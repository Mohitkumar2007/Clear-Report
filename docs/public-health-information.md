# General health information — private prototype

Added 18 December 2026 following the owner's request for general information
from public sources, explained using Groq. This is a separate **Health
information** navigation item. It is not access to worldwide patient records,
an unrestricted web search or a replacement for the report conversation.

## Use

1. Open the private app at `http://127.0.0.1:8000`, refresh with Ctrl+F5 and select
   an authorized synthetic record.
2. Open **Health information** and choose a topic. Search filters the local
   topic list; search text is not sent to a server or provider.
3. If Groq is configured, the record owner can select **Consent to Groq general
   health**. Existing report or speech consent does not grant this new purpose.
4. Choose **Explain with Groq**. Each displayed passage links to its original
   MedlinePlus article. **Revoke general-health consent** cancels the current UI
   request and clears its result. An already transmitted request cannot be recalled.

The starter library covers blood glucose, HbA1c, hemoglobin, creatinine,
cholesterol and lab reference ranges. English excerpts are displayed unchanged.
Free-form health questions, multilingual educational explanations, medication
information and voice playback of this library are not implemented.

## Evidence and limitations

The backend uses a small versioned set of public source passages, accessed on
2026-12-18. It does not query arbitrary URLs at runtime, search other patients,
read uploaded report contents or pass conversation history to Groq. Source
metadata records publisher, URL, jurisdiction, language, snapshot date, content
hash and reuse terms. Snapshots older than 90 days block explanation requests
until a maintainer rechecks the sources and updates the snapshot. The original
source links remain visible. The stored hash fingerprints our selected text;
it is not verification that a live website remains unchanged.

Groq selects an extractive explanation from the three supplied passages. The
backend accepts only `[0,2]` or `[0,1,2]`, retaining the introductory explanation
and its interpretation context. It renders the catalog passages, not generated
medical prose, URLs, numerical values or treatment instructions. This is an
honest, limited use of an LLM for passage selection. It is not open-ended
reasoning or a claim that an LLM verified clinical correctness.

The passages have not undergone independent clinical review by ClearReport.
They are labeled accordingly and are not inserted into the reviewed
`medical_knowledge` collection or patient sources, observations, ranges or
conversation history. They cannot be used by report chat to classify a personal
result as normal/abnormal or recommend treatment. Clinical deployment remains
blocked pending appropriate independent review and approval.

Sources:

- [Blood glucose](https://medlineplus.gov/bloodglucose.html)
- [HbA1c test](https://medlineplus.gov/lab-tests/hemoglobin-a1c-hba1c-test/)
- [Hemoglobin test](https://medlineplus.gov/lab-tests/hemoglobin-test/)
- [Creatinine test](https://medlineplus.gov/lab-tests/creatinine-test/)
- [Cholesterol levels](https://medlineplus.gov/lab-tests/cholesterol-levels/)
- [Understanding lab results](https://medlineplus.gov/lab-tests/how-to-understand-your-lab-results/)

Source: MedlinePlus, National Library of Medicine. NLM identifies its health
topic summaries and Medical Test information as public-domain material under
its [reuse policy](https://medlineplus.gov/about/using/usingcontent/). The library
does not include licensed A.D.A.M. encyclopedia or drug-monograph content.

## Provider and privacy controls

`GROQ_HEALTH_ENABLED=false` is the committed default. Enabling it requires
`GROQ_CHAT_ENABLED=true` and all existing Groq operator gates, backend key,
approval reference and synthetic-only configuration. This computer's ignored
local configuration enables the feature under the owner's existing private
synthetic testing authorization. No existing user's consent was created or
changed automatically. No provider keys enter the browser or repository.

Consent is stored in MongoDB with patient/workspace scope, granting owner,
provider `groq`, purpose `general_health_education`, scope
`public_topic_and_public_passages_only`, policy
`groq-public-health-2026-12-18-v1`, timestamp, expiration and revocation fields.
Only the owner can manage it. Authorization and current consent are checked
immediately before the external call and again before returning its result.
Report/speech consent remains independent. Requests are limited to 12 per
authenticated user per minute using the existing MongoDB limiter.

The provider payload contains only the selected catalog question and public
passages. Scope IDs stay inside the backend permit. No question, passage,
answer or provider response body is recorded in audit events; only fixed
operation labels and scoped identifiers are recorded. JSON accepts a bounded
catalog `topic_id` only and rejects extra fields or user-supplied URLs. Existing
session, CSRF, origin and no-store protections apply to every new endpoint.

Provider failures, malformed output, missing context and fabricated IDs return
attributed local passages with an explicit fallback label. Missing/revoked
consent denies the live request; access loss denies all endpoints. Local-only
mode shows source passages without making an external call.

## API

All routes are under `/api/v1/patients/{patient_id}/health-information`:

| Method / suffix | Behavior |
| --- | --- |
| GET | Source catalog, freshness, owner controls and purpose-specific consent state |
| POST | `{ "topic_id": "glucose" }`; returns cited educational passages and processing status |
| POST `/consent` | `{ "accepted": true, "policy_version": "…" }`; owner-only grant |
| DELETE `/consent` | Owner-only revocation |

## Verification

- Complete backend suite, including opt-in MongoDB/Celery integration:
  **198 passed**. Includes purpose isolation, expiration/revocation, denied
  cross-patient requests, revoked clinician access during a call, CSRF, invalid
  inputs, prompt-like extra fields, expired snapshots, rate limiting, invalid
  provider selections and local fallback.
- Frontend suite: **38 passed**, including separate consent, duplicate
  submission prevention, revoked-consent and unmount cancellation, stale result
  suppression, source links and honest provider status.
- Browser suite: **12 passed** across Chromium, Firefox and WebKit. Includes
  the new flow and a 390px-wide layout overflow check, using mocked providers.
- TypeScript/Vite production build, Ruff and `pip check`: passed.
- Explicit actual-HTTP check through the running port-8000 server: Groq returned
  a valid three-passage selection with HTTP 200 in **2864.6 ms**; revocation
  then produced HTTP 403. Only public passages were sent. Its temporary
  synthetic account, record and consent were removed. This single-request
  measurement is not a performance benchmark or clinical accuracy assessment.

To repeat the explicit live check from the project root in normal PowerShell:

```powershell
.\.venv\Scripts\python.exe backend\scripts\check_public_health.py
```

This makes a real provider request only when the private runtime is configured
for this feature. Metadata is saved in ignored `.local/public-health-smoke.json`.
The automated suites use mocked providers. Phase 3 BGE-M3, Phase 4 extraction
and observation-review, and Phase 5 human speech-fidelity gates remain open.
