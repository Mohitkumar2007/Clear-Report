# Phase gates and implementation strategy

The owner-requested 18 December general-health increment is documented in
[public health information](public-health-information.md). It adds a separate
six-topic public-source library with Groq passage selection and a new consent
purpose. Public education is not inserted into patient evidence or the
clinically reviewed knowledge collection. Existing phase acceptance gates
remain open; published external-provider defaults remain disabled.

## Specification and inspected baseline

The only original repository file was `ClearReport_Project_Plan.md` (v1.1,
16 December 2026). It was read completely and copied byte-for-byte to
`project.md`, the canonical implementation specification. No application, Git
repository, credentials or existing tests were present.

The workstation has Python 3.13.11 (used for this project), Node 24.14.1,
npm 11.11.0 and approximately 16 GB RAM. MongoDB's installed binary is under
Server/8.2; read-only diagnostics confirmed the running server is 8.2.6,
standalone (no replica set), using `python -m app.db.inspect`.
Docker CLI is installed but the daemon was
unavailable during Phase 0. No database install, server changes, schema writes,
replica set, Atlas or mongot are needed for Phase 0.

## Architecture and non-negotiable boundaries

React/TypeScript/Vite/Tailwind -> FastAPI -> centralized authorized repositories
using PyMongo Async -> existing local `clearreport` MongoDB. Celery/Redis workers
will process private files. PyMuPDF/native text and Groq Qwen page extraction
produce immutable, versioned evidence. Local BGE-M3 produces 1024-dimensional
vectors; authorized candidate filtering precedes NumPy cosine search. Structured
lookups plus lexical retrieval and rank fusion feed Groq GPT-OSS. Evidence and
safety validation precede visible answers and Sarvam speech. No unvalidated
medical token streaming. Provider models remain configurable.

Patient and clinician views share the same scoped evidence. Authenticated
membership and active, unexpired patient grants must authorize every object,
page, job, citation, retrieval, chat and voice operation. Frontend identifiers
never establish authority. No LLM receives database credentials or write tools.

Real data and external AI are blocked in Phase 0. Later enabling them requires
implemented consent checks and owner review of provider terms, retention,
clinical governance, local privacy obligations and infrastructure controls.
No diagnosis, individualized dosage, medication changes, raw image interpretation,
automatic medical web search or emergency monitoring belongs in this MVP.

## Incremental delivery and tests

| Phase | Implementation | Required gate before proceeding |
| --- | --- | --- |
| 0 | Config, API/frontend scaffold, mock interfaces, synthetic fixture, optional Docker, read-only DB diagnostics, threat model | Config rejection/redaction, mock abstention, no fabricated evidence, health availability/failure, UI states, frontend build and native smoke test |
| 1 | Auth/session revocation, workspace membership and patient grants; scoped repositories; idempotent schema/index bootstrap; private upload and Celery jobs | Cross-patient/workspace/expired/revoked/forged-ID tests; scoped bootstrap twice; signature/size/encryption/path checks; job idempotency/retry; original-file protection |
| 2 | Native page text, bounded page rendering, extraction contracts, uncertainty, source viewer and audited corrections | Exact string/number/unit provenance; rotated/corrupted/partial/illegible fixtures; injection attempts; authorized source access; correction lineage and stale-index invalidation |
| 3 | Structured observations/medications/findings, BGE-M3, scoped NumPy cosine and lexical search, fusion, GPT-OSS structured answers, evidence validator | Scope enforced before candidate read and citation fetch; 1024 finite normalized vectors and bounded resources; retrieval gold tests; numeric/quote/source fidelity; abstention and treatment-refusal tests |
| 4 | Patient/clinician dashboards, asynchronous summaries and comparable trends | Roles and visibility; no unsupported normal ranges or implicit conversions; source/version-linked summaries, stale summary invalidation; accessible UI and Playwright flows |
| 5 | Sarvam push-to-talk STT, editable transcript, validated-response-only TTS, English/Kannada/Hindi | Explicit mic consent, <=30-second limits, supported audio formats, transcript edit flow, mixed-language entity checks, authorization, discard audio and stop/replay/text fallback |
| 6 | Expanded evaluation, audit/deletion/retention hardening, outage recovery and deployment documentation | 50–100 synthetic/de-identified fixtures; all specification section 13 adversarial cases; measured targets, complete deletion propagation, security review and independent clinician evaluation |

Audit metadata, privacy boundaries and deletion-aware designs start in Phase 1;
Phase 6 completes and evaluates them. They are not optional final additions.
At every phase: test the current modules, document results and limitations, and
stop for phase review before starting the next phase, as specified in section 15.
Phases 0-2 were completed and reviewed. Phase 3 was approved and is in progress.
Its scoped Mongo retrieval, revocable provider-specific consent, disabled-by-
default GPT-OSS gate, mocked provider adapter, synthetic retrieval metrics and
claim-level lexical support checks are implemented. Unit and opt-in integration
checks have passed for the current checkpoint. BGE weights are not available,
provider privacy approval remains an external blocker, and lexical validation
does not establish clinical correctness. See `phase-3.md` for measured results
and limitations. The synthetic question set is now 60 multilingual questions;
lexical metrics are measured, while actual BGE vector/hybrid metrics remain
blocked because model runtime and weights are not installed. The BGE fetcher,
pin, local cache path, CPU/GPU selection and offline inference path are
implemented, but actual embedding generation still needs verification. Phase 3
engineering acceptance is not met. On the owner's explicit latest direction,
Phase 4 increments 4.1 and 4.2 are underway with synthetic-only
patient/clinician dashboards, a scoped read-only API projection, source/version
checks, conservative verified-observation comparison, interactive history
charts, side-by-side report viewing and owner-scoped conversation history. The
Phase 4 summary and broader browser review workflows remain outstanding. On
  the owner's explicit approval, Phase 5 increments 5.0 through 5.2 now provide
  push-to-talk capture, authenticated guarded STT/TTS endpoints, separate
  revocable Sarvam consent, and an end-to-end mocked voice conversation with
  transcript confirmation and user-controlled playback. The synthetic-only hard
  block prevents live provider traffic; privacy approval, human fidelity review
  and browser compatibility remain outstanding. This does
not close the Phase 3 BGE or Phase 4 acceptance gates, or authorize real patient
processing. See `phase-4.md` and `phase-5.md`.

## Phase 6 engineering integration checkpoint

The owner approved Phase 6 engineering integration, QA and local deployment
readiness. This checkpoint adds a retryable owner-only patient deletion path,
synthetic upload-to-dashboard/chat performance instrumentation, Playwright
cross-browser E2E configuration, and architecture/API/Windows setup/troubleshoot/
evaluation/release documentation. The synthetic workflow was exercised against
the existing local MongoDB. Real OCR, structured medical extraction and BGE
retrieval are not enabled, so the data path correctly ends in review-required
and safe abstention when no evidence chunks exist.

Phase 6 verification: backend with opt-in MongoDB/Celery integration 131 passed;
Ruff and `pip check` passed; frontend 17 passed and production build passed;
npm audit reported zero vulnerabilities; Playwright 9 passed across Chromium,
Firefox and WebKit with mocked API/audio/microphone. The Python vulnerability
audit could not run because `pip-audit` is not installed and the package index
is unreachable from this environment. No dependency findings should be inferred
from `pip check`.

Lexical-only evaluation ran on 60 synthetic queries. BGE vector and hybrid
metrics, model inference latency, OCR, real browser media behavior, human voice
fidelity review, independent security review, and clinical accuracy are not
established. Phase 3, Phase 4 and Phase 5 acceptance remain open. Phase 6 does
not authorize public deployment or real records. A subsequent explicit owner
instruction activated private synthetic-only Groq and Sarvam trials with
per-record consent. The live smoke check returned a source-checked answer,
speech audio and a nonempty transcript; it does not establish clinical accuracy.
See `private-live-deployment.md` and `private-runtime-verification.md`, plus
`phase-6.md`, `evaluation-report.md` and `release-readiness.md`.

## Dependencies and known gaps (Phase 0 baseline)

Phase 0 installs only FastAPI, Pydantic settings, PyMongo Async, Uvicorn and test
tools, plus the React build/test stack. No API keys, patient files, model weights
or GPU are necessary. Mock extraction returns empty content with uncertainty;
mock chat always abstains; embeddings and voice explicitly report unavailable.
These stubs test wiring, not clinical safety or model quality.

Phase-specific dependencies are listed in the project specification. The Phase
3 optional ML extra pins Sentence Transformers, PyTorch, Transformers,
Tokenizers and Hugging Face Hub separately from core runtime dependencies. BGE
weights are fetched by the pinned synthetic-only setup script and are never
downloaded during app execution. Verify actual BGE memory, CPU/GPU behavior and
latency before accepting the dense retrieval gate. Redis remains independently
configured for workers; it is not required for local retrieval evaluation.

No real clinical workflows, authorization system, upload route, retrieval,
evidence checker, production hardening or clinical validation exists yet.
This describes the Phase 0 baseline. See `phase-1.md`, `phase-2.md` and
`phase-3.md` for current authentication, processing, provenance and retrieval.

## MongoDB target design

The Phase 3 subset is bootstrapped/tested in `clearreport`; see
`app/db/bootstrap.py` and `phase-3.md`. Medical knowledge and summaries remain
future targets, not implemented ahead of their phase gates.

Use UUID strings consistently and timezone-aware UTC timestamps. Collection
validators require scope IDs, source lineage/version and typed lifecycle fields.
Validate referenced ownership in the service; do not rely on foreign keys or
multi-document transactions. Use explicit migrations for validator changes;
never silently weaken existing validators. Restrict bootstrap to `clearreport`.

Collections: users, workspaces, memberships, patients, patient_access_grants,
consent_records, documents, ingestion_jobs, document_pages, sources,
observations, medications, findings, chunks, medical_knowledge, summaries,
review_events, conversations, messages, audit_events.

| Collections | Proposed indexes / invariants |
| --- | --- |
| users; memberships | Unique normalized login; unique `(workspace_id,user_id)` membership |
| patients; grants; consents | Workspace patient lookup; `(workspace_id,patient_id,user_id,status,expires_at)` grants; versioned purpose/vendor consent and revocation |
| documents | `(workspace_id,patient_id,report_date)`; unique active scoped hash with partial index; tombstones excluded |
| ingestion_jobs | Unique `(workspace_id,patient_id,document_id,document_version,idempotency_key)`; status/lease/retry lookup |
| document_pages | `(workspace_id,patient_id,document_id,document_version)` and unique page per scoped version |
| sources; chunks | `(workspace_id,patient_id,document_id,document_version)`; active source lineage and version; 1024 numeric embeddings on chunks |
| observations; medications; findings | Scoped document/source/version; dated observations; scoped normalized test/name lookup with verbatim originals |
| summaries; review_events | Scoped version lineage; invalidate cached summaries on correction/deletion |
| conversations; messages | Owner and workspace/patient scope; scoped conversation/time pagination |
| audit_events | Scope/actor/event/time with minimal metadata; no report/prompt/audio bodies |
| medical_knowledge | Unique reviewed publisher/source/version with license, jurisdiction and review date |

No automatic TTL deletion for grants or clinical records: access checks compare
expiry synchronously. TTL may be used for future ephemeral session artifacts
only after retention semantics are specified. No native vector index is assumed.
Index bootstrap must be additive/idempotent and fail visibly on conflicts;
integration tests will use only synthetic scoped records in `clearreport`.

## Documentation consulted for Phase 0

- [PyMongo Async migration and lifecycle](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/reference/migration/): one async client per event loop, awaited I/O and close; no Motor.
- [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/lifespan/): client allocation and cleanup in lifespan.

Recheck Groq, Sarvam and embedding model documentation in their integration
phases. No provider availability or clinical correctness is asserted by Phase 0.
