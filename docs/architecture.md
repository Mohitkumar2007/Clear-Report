# ClearReport architecture (Phase 6 engineering snapshot)

ClearReport is a local, synthetic-data engineering prototype. This describes
implemented pathways and explicit gates; it is not a clinical architecture
approval.

## Components and data flow

```text
React + Vite (5173)
  | same-origin development proxy / authenticated session + CSRF
FastAPI (8000) -- PyMongo Async --> existing MongoDB database `clearreport`
  |                                  | scoped records, indexes, audit metadata
  | upload UUID job                  | source/page/report/chat records
  v                                  v
private local file store       authorized dashboard and retrieval services
  |                                  |
Celery dispatcher/worker <--- Redis  | lexical search + optional local BGE-M3
                                     | evidence validation, safe abstention
                                     v
                               cited text response
                                     |
                         optional guarded speech endpoints
```

At present, external providers are mocked and feature flags are false. The
synthetic-only setting blocks live provider use. OCR/vision extraction and
structured clinical extraction are not active: native text pages are retained
for human review, and absent retrieval evidence causes abstention. BGE-M3 is an
optional local model, not downloaded by application startup.

## Authorization and trust boundaries

- Passwords are hashed; session and CSRF material is kept in secure cookies and
  server-side hashed session records. Mutations require origin and CSRF checks.
- Service/repository methods derive workspace and patient scope from the
  authenticated actor and active grant. A supplied object ID alone never grants
  access. Citations, files, jobs, pages, conversations and voice endpoints
  recheck patient authorization.
- Uploads are bounded, MIME/signature checked, stored outside the web root, and
  processed from UUID-only jobs. Scanned pages do not receive guessed text.
- Consent is provider/purpose/patient scoped and revocable. The live provider
  gate checks feature flag, privacy approval, key, active patient access and
  active consent immediately before dispatch. Dispatch cannot be recalled after
  data leaves the process.
- Evidence citations must resolve to active source/document versions. Numeric,
  unit, date, negation, medicine and instruction checks are conservative
  lexical/structural checks, not proof of clinical entailment.
- Patient deletion first tombstones the patient, revokes grants/consents and
  purges scoped derived data and source files. Unpurged source files remain
  access-blocked and report `purge_pending` for retry.

## Main modules

| Area | Location |
| --- | --- |
| API and middleware | `backend/app/main.py`, `backend/app/api/v1/` |
| Auth and scope | `backend/app/core/`, `backend/app/repositories/access.py` |
| Mongo schema/indexes | `backend/app/db/bootstrap.py` |
| Upload, storage and workers | `backend/app/services/storage/`, `backend/app/workers/` |
| Retrieval and evidence | `backend/app/services/rag/`, `backend/app/services/evidence/` |
| Provider adapters | `backend/app/services/providers/`, `backend/app/services/speech/` |
| Dashboard and voice UI | `frontend/src/` |
| Synthetic retrieval / voice fixtures | `evaluation/`, `docs/evaluation/` |

The MongoDB server is an existing standalone service. The project neither
creates a second Mongo server nor requires a replica set. Redis is a separate,
optional worker dependency; API readiness does not imply queue delivery.
