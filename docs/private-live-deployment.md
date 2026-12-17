# Private Windows runtime and controlled live providers

The owner requested private operation on this Windows computer and stated that
provider privacy reviews are completed. **The approval reference and permitted
data class have not yet been supplied.** Installed keys are backend-only; their
values are not printed or published. Actual live configuration remains off until
the references are recorded. This build continues to reject real-data mode.

## Run privately

```powershell
.\tools\setup.exe
.\tools\run.exe
```

Open **http://127.0.0.1:8000**. `run.exe` now serves the built UI and API from
one loopback service. Vite and Node are not needed while it runs; Node is needed
to install/build the frontend. Use `run.exe stop`, `restart`, `status` and `logs`.
For source development only: stop the service, then `run.exe dev` starts Vite at
5173. Existing MongoDB is reused; no Mongo server is installed or reconfigured.

The private runtime disables interactive API docs, checks the Host header, uses
strict origin/CSRF/session checks, and adds CSP, no-frame and browser-permission
headers. Upload/audio limits, private storage, rate limits, synthetic scope,
revocable consent and evidence validation remain enforced. Provider bodies have
size bounds, timeouts, no redirects and sanitized failures. No provider error
body, audio, transcript, key or report text is logged.

This loopback HTTP configuration is for this computer only. Do not bind to a LAN
address or expose the port publicly. It is not an HTTPS/multi-user server profile.

## Check configuration without sending anything

```powershell
.\.venv\Scripts\python.exe -m app.ops.preflight
```

This checks Mongo/schema, frontend build, credential presence and approval gates.
It reports booleans, never secret values, and makes no provider calls.

## Explicit activation after approval references are provided

Keep `GROQ_API_KEY` and `SARVAM_API_KEY` in the ignored backend `.env`. Do not put
keys in frontend code, Git, screenshots, issue text or chat. After the accountable
owner supplies real approval references for the intended synthetic trial:

```powershell
.\.venv\Scripts\python.exe backend/scripts/configure_live.py --groq-approval "YOUR-GROQ-APPROVAL-REFERENCE" --sarvam-approval "YOUR-SARVAM-APPROVAL-REFERENCE"
.\tools\run.exe restart
```

The command validates and atomically updates `.env`, preserves the keys, records
only operator references under ignored `.local/`, and keeps
`SYNTHETIC_DATA_ONLY=true`. It does not create legal approval, grant record
consent or send a request. Mock mode remains the repository default.

In the UI select a newly created synthetic record and open Privacy & settings.
Grant Groq report-Q&A, Sarvam STT and Sarvam TTS consent separately. An owner can
revoke each independently. Immediately before a call, the backend rechecks
access, active/current sources, operator gates, synthetic record marker and the
relevant unexpired consent. Consent cannot retract an already-dispatched request.
Older records missing the server marker do not qualify for live requests.

To disable all external processing:

```powershell
.\.venv\Scripts\python.exe backend/scripts/configure_live.py --disable
.\tools\run.exe restart
```

## Models and current API compatibility

- Groq `openai/gpt-oss-120b` supports strict JSON-schema output. Validation still
  checks claims/citations and rejects unsupported values; schema success is not
  evidence of clinical accuracy. See [Groq structured outputs](https://console.groq.com/docs/structured-outputs).
- Sarvam `saaras:v4` uses multipart STT with explicit mode/language. Clips remain
  limited to 30 seconds and are reviewed before submission. See [STT REST](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api).
- `bulbul:v4-flash` uses explicit speakers and WAV output with preprocessing off:
  English `aparna_en_edtech`, Kannada `chaitra_kn_narration`, Hindi
  `anand_hi_documentary`. Each is configurable; no pronunciation quality is
  established by choosing a voice. See [TTS REST](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/rest-api)
  and [voice catalog](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/voices).

## Remaining production restrictions

Clinical production readiness has not been established. BGE inference/evaluation,
OCR/structured extraction, clinician field review, speech fidelity, independent
clinical/security review, provider approval evidence, backup/restore and formal
operating procedures remain acceptance gates. The lexical fallback provides
original excerpts; it does not replace model validation. PyMuPDF distribution
licensing also requires review before distributing an application commercially.
No public deployment or real-patient processing was performed.
