# Phase 6 — integration, QA and local deployment readiness

**Status: engineering checkpoint complete for the work listed below; overall
Phase 6 acceptance remains open. No clinical, provider or production approval is
implied.** Synthetic records only. No public deployment or live provider calls.

The owner subsequently authorized private synthetic live-provider trials.
The 18 December [general health information increment](public-health-information.md)
adds a separate, consent-gated public-source library: 198 backend tests, 38
frontend tests and 12 mocked browser tests passed. An actual-HTTP Groq check
with public passages succeeded. This does not close the remaining clinical,
retrieval, extraction or speech-fidelity gates.

The later [prototype workspace repair](prototype-workspace.md) simplifies the
UI and adds opt-in local job processing and a literal text-search fallback.
The latest backend suite is 132 passed. The historical benchmark and evaluations
below were not rerun in that UI increment; BGE/clinical acceptance stays open.

## Work completed

- Exercised synthetic upload → native PDF text extraction → MongoDB page/source
  records → authorized dashboard → chat retrieval → evidence validation. With
  no enabled OCR/structured extraction/BGE chunks, the report remains
  `REVIEW_REQUIRED` and chat abstains. No evidence was fabricated to make the
  demo appear complete.
- Added an owner-only patient deletion API. It blocks access first by
  tombstoning the patient, revokes active grants and provider consents, marks
  jobs deleted, removes scoped derived records and attempts original-file
  removal. Failed physical file removal stays blocked with `purge_pending` so it
  can be retried. A synthetic Mongo integration test verifies stranger denial,
  file purge, derived-record purge, inaccessible routes and idempotent retry.
  A worker-side tombstone recheck and concurrent deletion test also ensure an
  already-running extraction cannot leave page/source rows after deletion.
- Added a synthetic benchmark script. It creates a temporary account, uploads a
  generated PDF, invokes the worker directly, measures dashboard/chat/retrieval,
  reports RSS, and removes workspace-scoped records. It does not call external
  providers or measure broker dispatch.
- Configured Playwright Chromium, Firefox and WebKit projects with mocked API,
  microphone, recorder and audio. Three scenarios cover patient dashboard,
  source view, chart, Kannada transcript review, source-cited mock conversation,
  permission denial/typed fallback, microphone track cleanup, and clinician UI.
- Added Windows setup, API, architecture, troubleshooting, evaluation and
  release-readiness documentation. Synthetic E2E routes provide sample
  patient/report/prescription/lab/source/conversation data; this ephemeral UI
  fixture is not written to MongoDB.
- Added Windows `tools/setup.exe` and `tools/run.exe` wrappers. Setup installs
  project dependencies and bootstraps only the existing `clearreport` database;
  run supports start/status/stop/restart/logs and manages only the process IDs,
  executable paths and start times it recorded. The launchers bind loopback and
  require the project tree and PowerShell scripts beside `tools/`.
- Security review confirmed central patient-scoped access checks across routes,
  bounded upload/audio request sizes, private storage, session/CSRF and origin
  checks, scoped revocable consent, sanitized API errors, and deletion
  tombstones. Automated scope tests exist; this is not an independent
  penetration test. Python dependency CVE scan remains unavailable.

## Measurements

See [`evaluation-report.md`](evaluation-report.md) for dataset metrics and full
caveats. One isolated local sample: upload 309.874 ms; worker 284.241 ms;
dashboard 31.698 ms; chat safe-abstention request 20.628 ms; retrieval request
5.171 ms; 20-repeat scoped Mongo find mean/p95 0.581/0.804 ms; process RSS
94.14 MB.
These are single-run synthetic measurements, not SLOs. BGE inference, OCR,
concurrency and live Celery dispatch were not measured.

## Verification results

- Backend suite with opt-in local MongoDB/Celery integration: **131 passed**.
- Ruff: **passed**. `pip check`: **No broken requirements found**.
- Frontend Vitest: **17 passed**. TypeScript and Vite production build:
  **passed**.
- npm audit: **0 vulnerabilities**.
- Playwright: **9 passed** across Chromium, Firefox and WebKit. Microphone,
  MediaRecorder, audio output and API are mocked; genuine hardware compatibility
  is not verified.
- Python CVE scan: **not run**. `pip-audit` is absent and package-index access
  was blocked. `pip check` verifies dependency consistency, not vulnerabilities.
- BGE evaluation ran lexical-only; vector/hybrid explicitly returned
  unavailable because pinned model weights are missing.

## Outstanding acceptance gates

1. **Phase 3 remains open:** install pinned BGE-M3 runtime/weights, verify actual
   1024-dimensional generation and CPU/GPU behavior, then measure vector and
   hybrid retrieval and latency on the synthetic set. Instructions are in
   `phase-3.md` and `setup-windows.md`.
2. **Phase 4 remains open:** implement data-producing OCR/structured extraction,
   field-level clinician verification, stale summary lifecycle and remaining
   review workflows. Dashboard E2E does not satisfy these gates.
3. **Phase 5 remains open:** conduct the documented human voice fidelity review
   with synthetic prompts and test actual browser permission/codec/playback
   behavior where hardware is available. Local synthetic live calls now succeed
   under the owner's recorded project-chat attestation; independent approval
   evidence, human fidelity review and clinical accuracy remain unestablished.
4. Run a Python vulnerability scan when an approved tool/database is available,
   address findings, and conduct independent security assessment.
5. Improve benchmarks with repeat runs, representative fixtures and measured
   queue/OCR/BGE latency before setting operational targets.

These checks do not establish medical accuracy, clinical benefit or production
readiness. External processing is disabled by default and synthetic-only mode
is a hard setting. No Phase 7 or public deployment has started.

## Private runtime and interface follow-up

The persistent server's failed Groq connection was traced to its offline
automation Windows account. It now runs from the normal Windows account, and
the launcher blocks that offline startup path. A new explicit HTTP smoke test
exercises the actual server with its own fabricated records and consent; three
questions returned cited Groq answers. The real-browser opt-in also asserts a
Groq response, rather than accepting a local fallback as proof of LLM access.

The UI now has a soft dark theme, visible provider-failure notices and automatic
conversation scrolling to new replies. Numerical, unit, citation and clinical
interpretation safeguards remain active. Latest backend/integration: 176 passed;
frontend unit: 30 passed; build, Ruff and pip check passed. Exact browser and
live-check details are in `private-runtime-verification.md`. Outstanding BGE,
extraction, human fidelity, clinical and independent approval gates remain open.
