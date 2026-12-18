# Phase 5 — voice interaction

**Status: Increments 5.0, 5.1 and 5.2 implemented; Phase 5 remains incomplete.
Sarvam adapters and endpoints exist, but live requests are hard-blocked in the
synthetic-only configuration.**

The owner approved beginning Phase 5 while Phase 4 still has documented summary
and broader browser-review work outstanding. This is a scoped voice-interface
increment only; it does not close the Phase 3 BGE-M3 gate, accept Phase 4, enable
external processing, or authorize real patient data.

## Increment 5.0 — local push-to-talk scaffold

- Added an explicit user-triggered browser microphone request. No permission is
  requested on page load. Capture is bounded to 30 seconds; stopping the capture
  releases microphone tracks.
- Audio remains in component memory for a local preview and can be discarded.
  It is not posted to the API, stored in browser persistence, or sent to a
  provider. The UI labels this clearly.
- Automatic speech recognition is unavailable. The user can type or correct an
  editable transcript and copy it into the existing patient-scoped report
  question form. No guessed transcription is displayed.
- Existing answer text and source citations remain the only response channel.
  Audio synthesis and playback of generated responses have not been added;
  browser speech synthesis is deliberately not used for medication names,
  numbers or units.
- Provider configuration continues to use mock mode and external AI stays
  disabled by default. No Sarvam endpoint is called. Provider privacy approval
  and a reviewed contract remain blockers for any future external speech request.

## Verification

- Frontend voice tests cover no microphone request before explicit action,
  transcript editing/use, automatic stop at 30 seconds, and microphone-track
  release.
- Frontend test suite: **11 passed**; TypeScript and Vite production build:
  **passed**.
- Backend was not changed in this increment. The most recent Phase 4 backend
  verification remains **123 passed** with opt-in MongoDB/Celery integration,
  Ruff passed and `pip check` reported no broken requirements.

At the end of increment 5.0, automatic transcription/synthesis and voice API
routes were not implemented. Increment 5.1 below adds guarded endpoints and
mock-only provider paths; it does not enable live processing or validate speech
quality.

## Increment 5.1 — provider adapters, guarded APIs and playback

- Verified the current Sarvam REST contracts against the official API docs:
  Saaras v4 uses `POST /speech-to-text` with multipart audio, model/mode and an
  `api-subscription-key` header; REST accepts up to 30 seconds and documents WAV,
  WebM and other common formats. Bulbul v4 Flash uses `POST /text-to-speech`,
  accepts up to 2,500 characters and returns base64 audio in an `audios` array.
  English (`en-IN`), Kannada (`kn-IN`) and Hindi (`hi-IN`) are supported by the
  selected models. See [Saaras REST API](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api)
  and [Bulbul REST API overview](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/overview).
- Added isolated `SarvamSttAdapter` and `SarvamTtsAdapter` implementations using
  backend-only credentials. Model settings default to `saaras:v4` and
  `bulbul:v4-flash`; `SARVAM_STT_ENABLED` and `SARVAM_TTS_ENABLED` default false.
  Mock STT returns no inferred text. Mock TTS returns a short silent WAV for
  playback-flow testing. Automated adapter tests use `httpx.MockTransport` and
  synthetic responses; no live Sarvam call was made.
- Added authenticated `POST /api/v1/patients/{patient_id}/voice/transcribe`.
  It requires active patient read authorization, accepts only WAV/PCM 16-bit
  input up to 5 MiB and 30 seconds, checks channel/sample-rate metadata, supports
  the three selected locale codes, limits requests, and returns a transcript
  marked `review_required`. The browser converts its local recording to WAV and
  sends it only after the user requests transcription. It does not submit the
  transcript as a report question; the user must review it and separately submit
  the editable question. Audio exists in memory only and is never persisted.
- Added authenticated
  `POST /api/v1/patients/{patient_id}/voice/synthesize`. The request names a
  stored assistant message and conversation; it cannot supply arbitrary speech
  text. The server checks patient access, conversation ownership, message role,
  answer schema, cited source lineage/current document version, and re-runs the
  evidence validator. It speaks only the stored answer text, preserves that
  string, requires the requested language to match the answer language, and
  limits text to 2,500 characters. It returns no-store WAV audio.
- Added separate, owner-granted/revocable 90-day Sarvam STT and TTS consent
  records with distinct provider, purpose, authorization scope and policy
  version. Immediately before each live adapter call, patient authorization is
  rechecked and the active purpose-specific consent is read last. Revocation or
  expiration prevents the provider from being called. Audit events contain only
  operation labels; audio bytes, transcripts, answer text and keys are not
  included in logs or audit metadata.
- Live configuration requires the feature flag, provider privacy approval, an
  API key and synthetic-only mode to be disabled. This codebase currently pins
  `synthetic_data_only=True`, so live calls remain impossible even when flags or
  keys are present. This preserves the explicit synthetic-data boundary; a
  separately reviewed deployment configuration is still required before any
  real provider traffic.
- Added user controls for language selection, transcript editing, and generated
  audio play/pause/stop/replay. Browser controls also provide volume/mute and
  text remains visible as the fallback. STT and TTS consent statuses are shown
  separately. No browser-side API keys or direct provider requests are used.

### Increment 5.1 verification

- Full backend suite with opt-in local MongoDB/Celery integration: **128 passed**
  in the final full run. That run included language selection, unsupported and
  malformed audio, duration/size limits, unauthorized patient access, STT
  consent expiration and revocation, separate TTS consent, stored-response-only
  synthesis, safe provider failures and mock-provider flows.
- Frontend tests: **14 passed**; TypeScript and Vite production build: **passed**.
- Ruff: **passed**. `pip check`: **No broken requirements found**.
- One existing Starlette/httpx `TestClient` deprecation warning remains.

## Increment 5.2 — end-to-end mocked voice conversation

- Added a voice mode alongside text mode. It carries the selected English,
  Kannada or Hindi locale through transcription and the patient-scoped RAG
  request. A transcript is editable and is submitted only after the user chooses
  **Confirm transcript and ask**. Medication names and numbers remain subject
  to that explicit review; transcription never silently submits a question.
- The confirmed question follows the existing authorized retrieval and evidence
  validation path. The validated, stored assistant response is then sent by ID
  to the synthesis endpoint, which rechecks its source lineage and current
  document versions. The UI keeps text and citations visible and prepares mock
  audio. Playback remains a user action to respect browser autoplay policies.
- Added visible recording, transcribing, thinking, speaking and ready-to-play
  states, cancel recording, cancel transcription, retry transcription, retry
  speech generation, play, pause, stop and replay. A request mutex prevents
  duplicate submissions. One player is used at a time. Patient/conversation
  changes invalidate pending audio responses; patient changes remount voice
  capture so a local draft cannot carry to another record.
- Capture stops its microphone tracks when stopped, cancelled, timed out or
  unmounted. Temporary preview URLs are revoked after transcription, on discard
  and on unmount. Failed transcription keeps the local clip only for retry or
  explicit discard. The backend remains the only route to a provider; mock mode
  and `synthetic_data_only=True` remain the defaults and hard live-processing
  gate.
- Added 36 synthetic voice fidelity prompts in
  [`voice-cases.json`](evaluation/voice-cases.json), with ten base cases per
  supported locale plus six Kannada/Hindi mixed-language cases, covering medical
  terms, medication names, quantities, decimals, dates,
  negation, measurement units, mixed-language phrasing and unanswerable asks.
  Dataset integrity is checked automatically. These are text prompts and
  expected read-aloud strings, not recorded audio or a Sarvam benchmark.

### Human fidelity review procedure

1. Use only the synthetic cases in `docs/evaluation/voice-cases.json`. Do not
   record a patient, family member or real report. Have a fluent reviewer for
   the target language read each prompt naturally, including the mixed-language
   cases, into the supported browser microphone.
2. Record the locale, browser/version, OS, microphone type, date, case ID and
   whether capture/transcription completed. Compare the returned transcript with
   the exact prompt. Record insertions, omissions, substitutions and language
   switching. Independently verify medication names, every digit/decimal,
   negation and unit. A second fluent reviewer adjudicates disagreements.
3. For speech output, mocks are not suitable because mock TTS intentionally
   returns silent audio. Only after provider privacy approval, use a separately
   approved evaluation environment with synthetic text and listen once without
   reading and once while following the text. Record pronunciation, omissions,
   added words and numeric/unit mismatches per case. Two fluent reviewers must
   agree before any result is considered usable even as a nonclinical fidelity
   result.
4. Preserve only case IDs and reviewer findings; do not save microphone audio or
   spoken transcripts in ordinary logs. Report counts and disagreements by
   locale and category. Any medication, negation, value or unit mismatch fails
   that case. This procedure has not yet been performed, so no transcription or
   speech-fidelity accuracy is claimed.

### Increment 5.2 verification and compatibility

- Frontend unit/integration suite: **17 passed**, including a full mocked
  capture → transcription → explicit confirmation → conversation → TTS path,
  playback controls, cancellation, permission denial and track cleanup.
- Backend suite with opt-in local MongoDB/Celery integration: **129 passed**;
  Ruff, `pip check` and TypeScript/Vite production build passed. Replacing the
  two health tests that used Starlette `TestClient` with async `httpx.ASGITransport`
  removed the warning without dependency changes. Versions remain Starlette
  1.10.0 and httpx 0.29.0.
- Browser binaries and Playwright/Puppeteer are not available in this workspace
  (`msedge`, Chrome, Firefox and Chromium were not found on PATH; frontend has
  no browser automation dependency). Permission, recorder, playback and error
  behavior are therefore verified in mocked Vitest/jsdom tests only. Actual
  browser/version compatibility remains unverified and blocks Phase 5
  acceptance; no browser matrix is claimed.
- Tests use synthetic records and mocked adapters. No live Sarvam request or
  real patient audio was used. Mock STT deliberately returns no inferred
  transcript; test harness responses exercise the rest of the interaction.

### Remaining Phase 5 acceptance work

- Obtain and record provider privacy/contract review before any deployment can
  disable synthetic-only mode or enable live STT/TTS. Do not test with real
  patient audio until separately approved.
- Run the human fidelity review above with synthetic speech and available target
  browsers; record actual browser/version results. Mock language plumbing does
  not establish ASR quality or clinical safety.
- Validate pronunciation and numeric fidelity with human review before any
  spoken clinical use. TTS output itself has no independent clinical validation;
  its visible source answer must remain available for comparison.
- Run browser-level tests for playback transport failures and microphone
  lifecycle once browser automation is available. Backend authorization checks
  stop requests revoked before the provider call; an in-flight external request
  cannot be recalled after transmission.

## Separate phase blockers

- **Phase 3:** BGE-M3 local weight availability and actual 1024-dimensional
  embedding evaluation remain unresolved. The Phase 3 retrieval-evaluation gate
  is open.
- **Phase 4:** ingestion metadata, observation-level review and remaining summary
  / dashboard acceptance workflows remain open. Phase 4 has not been accepted.
- **Phase 5:** provider privacy/contract review, human speech-fidelity review and
  real-browser compatibility remain outstanding. External processing stays
  disabled. Phase 5 is incomplete, and Phase 6 has not started.

These software tests do not establish transcription accuracy, speech fidelity,
medical accuracy or production clinical readiness. Phase 6 requires separate
owner approval.

## Subsequent controlled live integration - 17 December 2026

The earlier disabled-provider and Phase 6-not-started statements describe the
5.2 checkpoint. Phase 6 was subsequently authorized. The owner later declared
completed provider reviews and explicitly instructed private live activation.
The chat declaration is recorded as the operator reference for synthetic
testing only; published defaults remain mocked. Per-record, provider-specific
revocable consent remains mandatory.

Two live synthetic smoke runs succeeded with the configured Sarvam models;
the final run returned HTTP 200 for STT (nonempty transcript) and TTS (188,204
WAV bytes). The clip was generated offline, and temporary audio and test-owned
records were deleted. No genuine transcription accuracy, pronunciation,
multilingual speech fidelity or real microphone compatibility is established.
Phase 5 acceptance remains open. See `private-runtime-verification.md` and
`private-live-deployment.md` for exact current results and restrictions.

## Confirmed transcript to spoken reply - 18 December 2026

Voice mode now attempts playback when the confirmed question has received an
answer and the existing authorized synthesis endpoint returns audio. The
transcript still requires explicit confirmation. A browser autoplay rejection
leaves the audio available with a clear instruction to press Play. Manual audio
preparation in text mode does not start playback automatically.

The player distinguishes Sarvam speech from silent mock audio using the backend
response header. The capture panel explains the record/transcribe/confirm flow
and missing STT consent; the privacy shortcut also appears for missing speech
consent. Changing conversation mode invalidates pending speech responses, and
stale synthesis failures no longer overwrite the current conversation state.
Provider authorization, source validation, separate STT/TTS consent and the
synthetic-only restriction remain enforced by the existing backend.

Frontend verification: 32 tests passed, including simulated Sarvam and mock
response headers, automatic playback, blocked-autoplay fallback, explicit
transcript confirmation and playback controls. The production build passed.
All nine mocked browser tests passed across Chromium, Firefox and WebKit.
These automated checks use mocked audio/providers and do not measure real
microphone compatibility, pronunciation or medical accuracy.
