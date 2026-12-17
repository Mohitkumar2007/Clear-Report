# API reference (implemented routes)

Base path: `/api/v1`. The authoritative interactive schema is served at
`/docs` by the local development API. All application routes require a session
except health checks, registration and login. Mutating requests require a valid
CSRF token and allowed `Origin`; responses are marked `no-store`. FastAPI's
interactive `/docs`, `/redoc` and `/openapi.json` schema endpoints are available
in this local development app and are not application data APIs.

| Method | Route | Purpose / scope |
| --- | --- | --- |
| GET | `/health/live` | Process status and synthetic/mock mode |
| GET | `/health/ready` | Mongo connection and bootstrapped schema check |
| POST | `/auth/register`, `/auth/login` | Create account / issue session and CSRF token |
| GET | `/auth/session` | Restore current authenticated profile and session-bound CSRF token; no session extension or mutation |
| POST | `/auth/logout` | Revoke current session |
| GET | `/me` | Current user profile and role |
| GET, POST | `/patients` | List accessible patients / create owner patient |
| DELETE | `/patients/{patient_id}` | Owner-only tombstone and retryable scoped purge |
| POST, DELETE | `/patients/{patient_id}/grants[/{grant_id}]` | Grant/revoke clinician access |
| POST | `/patients/{patient_id}/documents` | Bounded, idempotent report upload |
| GET | `/patients/{patient_id}/documents` | Scoped document list |
| GET | `/documents/{document_id}` | Scoped document metadata |
| GET | `/documents/{document_id}/file` | Scoped private original file |
| GET | `/jobs/{job_id}` | Scoped processing status |
| GET | `/documents/{document_id}/pages/{page_number}` | Page text, warnings and review state |
| GET | `/documents/{document_id}/pages/{page_number}/image` | Protected rendered page |
| POST | `/sources/{source_id}/review` | Record authorized source review/correction |
| POST | `/documents/{document_id}/retry` | Retry eligible processing |
| DELETE | `/documents/{document_id}` | Scoped document tombstone |
| GET | `/patients/{patient_id}/dashboard` | Scoped reports, observations, medications, findings, comparisons |
| GET, POST | `/patients/{patient_id}/conversations` | List/create owner conversations |
| GET, POST | `/conversations/{conversation_id}/messages` | Read history / ask a cited, validated question |
| GET, POST, DELETE | `/patients/{patient_id}/consents/{groq-chat,sarvam-stt,sarvam-tts}` | Read/grant/revoke purpose-specific consent |
| POST | `/patients/{patient_id}/voice/transcribe` | Authenticated, bounded audio transcription; review required |
| POST | `/patients/{patient_id}/voice/synthesize` | Speak a stored validated assistant message by ID |

Exact JSON models, status codes and error schemas are in FastAPI OpenAPI. Do not
send real reports or audio: external providers are disabled and synthetic-only
mode is hard-coded for this engineering build. The mock STT returns no inferred
transcript; callers must confirm/edit before submitting a question.

In synthetic-only mode both account roles can create an owned demo record.
Unverified clinicians can use dashboard/chat only for server-marked synthetic
records in their own workspace; this does not enable verification/review powers
or access to records owned by another account.
