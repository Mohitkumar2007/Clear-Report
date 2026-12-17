# Troubleshooting

## API says `DATABASE_UNAVAILABLE`

Confirm the existing local MongoDB service is running and `.env` has
`MONGODB_URI=mongodb://127.0.0.1:27017`. Use
`.venv\Scripts\python.exe -m app.db.inspect`; do not install a second server or
change MongoDB service settings as a first step.

## API says `DATABASE_SETUP_REQUIRED`

Run `.venv\Scripts\python.exe -m app.db.bootstrap` from `backend` with the same
`.env`. Bootstrap is scoped to the configured `clearreport` database. A schema
conflict fails visibly; inspect it before considering a migration.

## Upload remains `delivery_pending`

The durable job was stored but the Redis dispatcher could not publish it. Check
the configured `REDIS_URL`, Redis availability, and run the Celery worker plus
`app.workers.dispatch`. A successful upload response does not mean extraction
finished. No Redis server is bundled in native startup.

## Report is review-required or has no measurements

This is expected: scanned OCR/vision and structured medical extraction are
disabled. Native page text is a source for human review, not verified clinical
data. Do not manually treat unreviewed extraction as clinical truth.

## Chat abstains or has no citations

The local model/embedding path may be disabled or BGE weights unavailable; an
empty evidence set must abstain. Inspect scoped chunks and current source
versions. Do not insert synthetic vectors or loosen evidence checks to force an
answer.

## BGE reports unavailable

Install the optional pinned ML dependencies and pinned BGE-M3 revision using
the steps in `phase-3.md`. Ensure the configured local cache contains the model
snapshot and set `ALLOW_LOCAL_EMBEDDINGS=true` only for explicit local synthetic
evaluation. CUDA availability depends on the installed PyTorch build/driver;
`EMBEDDING_DEVICE=auto` falls back to CPU when no compatible GPU is available.

## Playwright cannot find browsers

From `frontend`, set
`$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PWD '.playwright-browsers'` then run
`npx playwright install chromium firefox webkit`. If network or permissions
block installation, report E2E as unavailable; do not count jsdom tests as
browser compatibility.

## Microphone or playback fails

Use localhost/secure context, grant permission only after selecting voice mode,
and verify the browser exposes `getUserMedia` and `MediaRecorder`. The E2E suite
stubs these browser APIs and does not test actual microphone hardware, codecs,
or OS permission dialogs. Text mode remains available. Mock STT does not
transcribe and mock TTS audio is silent by design.

## External provider unexpectedly unavailable

This build is intentionally synthetic-only and mock-first. Missing provider
requests are expected unless explicit operator activation and record-specific
consent are both present. Never toggle synthetic-only or privacy approval to
work around a network error. Follow `private-live-deployment.md` for the
authorized synthetic trial and its running-server check.

If the UI says the AI service could not be reached even though a standalone
provider test succeeded, verify how the server was launched. A Windows
`CodexSandboxOffline` process can serve localhost while external connections
fail. Start `tools\run.exe` from your normal Windows account; the launcher
now blocks that offline startup path. No firewall or network security setting
needs to be disabled. A normal API health result confirms local service
availability, not Groq reachability.

`backend/scripts/check_running_rag.py` explicitly tests the real server with
fresh fabricated records and consent. It fails if the server returns local
fallback instead of a cited Groq answer. Timeout, authentication, rate-limit,
malformed-response and evidence-check failures have separate UI messages.
