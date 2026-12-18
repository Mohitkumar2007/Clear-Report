# ClearReport

**New: general health information.** Open **Health information** in the private
workspace to explore six attributed MedlinePlus topics with optional Groq
passage selection. It has separate revocable consent and sends no uploaded
reports or conversation history. See [usage, source provenance and limits](docs/public-health-information.md).

**Current private Windows launcher:** run `tools\run.exe`, then open
**http://127.0.0.1:8000**. It serves the built UI and API together. See
[private runtime and live-provider setup](docs/private-live-deployment.md) for
activation, consent, security controls and remaining production restrictions.
External provider defaults remain off in the published source.

Phase 6 engineering integration is underway. Phase 3 BGE, Phase 4 dashboard
acceptance and Phase 5 voice acceptance remain open.

The [simplified prototype workspace](docs/prototype-workspace.md) provides chat,
report upload, original-page viewing and local text search in one workspace.
Start with `tools\run.exe`, open http://127.0.0.1:8000, create a synthetic patient
record and upload `demo/synthetic-demo-report.pdf`. Matching text can be read
without BGE weights. Approved synthetic live mode supports source-checked Groq
answers and Sarvam voice after separate record consent; see the private setup guide.
**Synthetic local development only.** External AI and local BGE embeddings are
disabled by default. Answers remain review-required and are not clinically
validated. No real patient processing is enabled.

Read the [specification](project.md), [phase strategy](docs/implementation-strategy.md),
[threat model](docs/threat-model.md), [Phase 1 behavior](docs/phase-1.md),
[Phase 2 behavior](docs/phase-2.md), [Phase 3 consent, retrieval and safety limits](docs/phase-3.md),
[Phase 4 dashboard increment](docs/phase-4.md), [Phase 5 voice work](docs/phase-5.md),
[Phase 6 integration checkpoint](docs/phase-6.md), and [provider privacy approval checklist](docs/provider-privacy-approval.md).
[Architecture](docs/architecture.md), [API reference](docs/api.md),
[Windows setup](docs/setup-windows.md), [troubleshooting](docs/troubleshooting.md),
[evaluation report](docs/evaluation-report.md), and
[release-readiness checklist](docs/release-readiness.md) document the Phase 6
engineering snapshot.
Verification records list results and remaining limitations for each completed phase.

## Native startup (PowerShell)

Windows launcher files are in `tools/`. From a source checkout, build the
wrappers with `powershell -NoProfile -ExecutionPolicy Bypass -File
tools/build-launchers.ps1`, then run `tools/setup.exe` once and
`tools/run.exe` to start. `tools/run.exe status|stop|restart|logs` manages only
the processes recorded for this workspace. The wrappers invoke the included
PowerShell scripts; they are not a standalone installer and must stay beside
the project tree. No administrator rights, second MongoDB server or public
network binding is used.

Use Python 3.13, Node 24 and the existing local MongoDB. Do not reinstall or
reconfigure MongoDB or require a replica set. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock
.\.venv\Scripts\python.exe -m pip install --no-deps -e ./backend
```

For first setup only, create the ignored environment file and generate a secret:

```powershell
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "from pathlib import Path; import secrets; p=Path('.env'); p.write_text(p.read_text().replace('APP_SECRET=', 'APP_SECRET='+secrets.token_urlsafe(48), 1))"
```

Keep an existing `.env` and secret during subsequent startup. Never commit keys
or report files. Then:

```powershell
.\.venv\Scripts\python.exe -m app.db.inspect
.\.venv\Scripts\python.exe -m app.db.bootstrap
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Bootstrap creates only the implemented collections, validators and indexes in
`clearreport`, idempotently. Schema conflicts stop for an explicit migration.
API startup performs no implicit bootstrap or server reconfiguration.

In a second terminal:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. Create a synthetic patient account (password at least
12 characters), create a label such as `SYNTHETIC-DEMO`, select the record and
upload a synthetic PDF, PNG or JPEG. Sessions expire after 30 minutes. Refreshing
the app restores a still-valid session and a session-bound CSRF token from the
backend; credentials/tokens are never stored in browser local/session storage.
Restoring does not extend the session or bypass expiry or revocation.

## Processing queue

With a local Redis service available at the configured URL, run these in separate
terminals from the root:

```powershell
.\.venv\Scripts\celery.exe -A app.workers.tasks:celery worker --pool=solo --concurrency=1 --loglevel=WARNING
.\.venv\Scripts\python.exe -m app.workers.dispatch
```

Windows solo mode is for local development; Linux containers are the alternative.
The dispatcher repairs interrupted document/job writes, publishes UUID-only
messages and recovers expired leases. If Redis is down, uploads remain durably
queued with `delivery_pending`. The worker extracts native PDF text by page,
retains exact source spans and renders protected page images. Scanned/low-text
pages remain `REVIEW_REQUIRED` because vision extraction is disabled. Native
pages require human review; no structured values are inferred or marked ready.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m pip check
npm --prefix frontend test
npm --prefix frontend run build
```

Unit/component tests need no database, model weights, keys or network. To include
integration tests against the existing local `clearreport`, explicitly opt in:

```powershell
$env:CLEARREPORT_INTEGRATION='1'
.\.venv\Scripts\python.exe -m pytest backend/tests -q
Remove-Item Env:CLEARREPORT_INTEGRATION
```

Integration tests bootstrap schema, use unique synthetic accounts and remove
their own scoped records without dropping databases. Rate-limit rows expire
through TTL. Celery tests use a real solo worker and in-memory test transport;
live Redis transport and Docker runtime require separate verification.

## Optional Docker development

With Docker Desktop running, reachable existing host MongoDB and `.env`:

```powershell
docker compose config --quiet
docker compose build
docker compose run --rm api python -m app.db.bootstrap
docker compose up
```

Compose runs API, Vite, Redis, worker and dispatcher with shared private storage;
there is no MongoDB container. Services use `host.docker.internal:27017` and
publish host ports to loopback only. If host MongoDB is unreachable from Docker,
use native startup; do not expose or reconfigure it. These are development
images. Do not delete the private volume to troubleshoot startup.

## Playwright browser tests

See [`docs/setup-windows.md`](docs/setup-windows.md#playwright-browsers) for
PowerShell instructions, including an ignored project-local browser cache. The
suite uses synthetic API routes and mocked microphone/audio/provider behavior;
it does not establish hardware or speech fidelity.

## Current engineering status

- Backend + opt-in MongoDB/Celery integration: 176 tests passed.
- Ruff, `pip check`, frontend unit tests (30), production build, npm audit
  (zero findings), and Playwright (9 across Chromium/Firefox/WebKit) passed.
- Lexical-only RAG was measured on 60 synthetic queries. BGE-M3 weights are
  unavailable here; vector/hybrid metrics and embedding inference are open.
- Native PDF integration reaches a review-required state. Local text search can
  show cited original passages without BGE. OCR and structured extraction remain
  unavailable; absent evidence causes abstention.
- Published provider flags remain off; synthetic-only mode is a hard gate.
  The owner's private installation now permits synthetic live Groq/Sarvam testing
  after record consent. Real patient data and clinical use remain blocked.
- The interface uses a soft dark theme. The actual port-8000 server and an
  explicitly consented browser flow now verify Groq connectivity; standalone
  adapter tests alone do not prove that the running app can reach providers.

See [`docs/release-readiness.md`](docs/release-readiness.md) for blockers and
[`docs/evaluation-report.md`](docs/evaluation-report.md) for measurements. Passing
engineering checks does not establish clinical accuracy or deployment readiness.

The [private runtime verification](docs/private-runtime-verification.md) records
the latest exact test counts, excluded checks and provider activation blockers.
