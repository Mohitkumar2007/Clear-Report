# Local setup on Windows PowerShell

This runs the development API and UI against the existing MongoDB service and
the `clearreport` database. It does not install or reconfigure MongoDB. Keep
synthetic-only and provider flags at their defaults. Never put real patient data
or provider secrets in this development environment.

## Python/API

From repository root, with Python 3.13 and the existing local Mongo service:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock
.\.venv\Scripts\python.exe -m pip install --no-deps -e ./backend
Copy-Item .env.example .env # first setup only; keep existing .env afterward
```

Set a random local `APP_SECRET` in `.env` (at least 32 random bytes); leave
`PROVIDER_MODE=mock`, `SYNTHETIC_DATA_ONLY=true`, Groq/Sarvam enabled flags
false, `PROVIDER_PRIVACY_APPROVED=false` and `ALLOW_LOCAL_EMBEDDINGS=false`.
Default Mongo settings point at `mongodb://127.0.0.1:27017`, database
`clearreport`. Do not run a second Mongo server. Inspect and initialize only
this application's collections/indexes:

```powershell
.\.venv\Scripts\python.exe -m app.db.inspect
.\.venv\Scripts\python.exe -m app.db.bootstrap
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Health checks: `http://127.0.0.1:8000/api/v1/health/live` and `/ready`. Ready
requires Mongo and the ClearReport schema. It does not certify Redis, model,
OCR or provider readiness.

## Frontend and mocked demo

In another terminal:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Register a synthetic-only account and create a
patient label such as `SYNTHETIC-DEMO`. For a populated demo, use the Playwright
E2E fixture: it supplies two synthetic reports, historical glucose rows, a
synthetic prescription, review warning, source-backed mock response and a
Kannada voice flow through intercepted API routes. This fixture is ephemeral
test data, not seeded into MongoDB and not a clinician-reviewed medical example.

## Optional BGE-M3 local evaluation

Follow the pinned revision, dependency and cache instructions in
[`phase-3.md`](phase-3.md#bge-m3-investigation-and-setup). Model download is a
separate explicit step; app startup never downloads weights. Run the synthetic
retrieval CLI in `backend` after installing the documented optional ML extra:

```powershell
..\.venv\Scripts\python.exe -m app.services.rag.evaluate_cli --require-bge
```

Without the model, only lexical metrics run and vector/hybrid report unavailable.

## Optional worker queue

`tools/run.exe` now enables an opt-in local worker which processes durable Mongo
jobs directly using the same leases and recovery rules. This handles native PDF
text without Redis for the prototype. The following Celery/Redis instructions
are the alternative queue mode, not required when using the launcher.

The API persists upload jobs even if Redis is absent; dispatch remains pending.
For asynchronous processing, configure an already available Redis endpoint and
run the Celery worker and dispatcher commands in `README.md`. The app does not
install a Redis or MongoDB server. Scanned-page OCR/vision and structured
clinical extraction remain unavailable in this build.

## Playwright browsers

Install frontend dependencies, then install browser binaries into an ignored
workspace cache (useful where the standard user cache is restricted):

```powershell
Set-Location frontend
npm ci
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PWD '.playwright-browsers'
npx playwright install chromium firefox webkit
npm run test:e2e
Remove-Item Env:PLAYWRIGHT_BROWSERS_PATH
```

If browser installation is unavailable, do not report browser tests as passed.
Record the error and run frontend unit tests separately. Playwright documents
[browser installation](https://playwright.dev/docs/browsers) and
[test configuration](https://playwright.dev/docs/test-configuration).

Run separate Playwright invocations sequentially: they share the development
server and artifact directories. For an explicitly authorized synthetic live
browser check, start the private app from your normal Windows account, then:

```powershell
$env:CLEARREPORT_LIVE_E2E = '1'
$env:CLEARREPORT_EXTERNAL_E2E = '1'
npx playwright test local-prototype.spec.mjs --project=chromium
Remove-Item Env:CLEARREPORT_LIVE_E2E
Remove-Item Env:CLEARREPORT_EXTERNAL_E2E
```

Keep `PLAYWRIGHT_BROWSERS_PATH` set to the installed cache for that command.
The external opt-in grants Groq consent only to its fresh fictional test record
and requires the running server to return a cited Groq response. It does not
enable providers or modify consent on existing patient records.

## Test commands

See `README.md` for unit tests. Integration tests use only unique synthetic
records in the existing `clearreport` database and require explicit opt-in via
`CLEARREPORT_INTEGRATION=1`. Tests do not drop the database.

## Setup and maintenance launchers

From the project checkout, compile the small Windows wrappers once with the
installed .NET Framework compiler:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build-launchers.ps1
```

Then run `tools/setup.exe` once and `tools/run.exe` to start the API and UI.
The launchers are local wrappers around `scripts/windows/setup.ps1` and
`scripts/windows/run.ps1`; they are not a standalone installer and need the
project files alongside `tools/`.

```powershell
.\tools\run.exe status
.\tools\run.exe restart
.\tools\run.exe logs
.\tools\run.exe stop
```

`run.exe` binds only to 127.0.0.1, writes runtime state/logs under ignored
`.local/`, and stops only the exact executable PIDs and start times it recorded.
Setup requires the existing MongoDB Windows service to be running and never
installs or reconfigures MongoDB. PowerShell execution policy is bypassed only
for the bundled local launcher script; review that script before distributing
the project.
