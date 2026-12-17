# Private Windows runtime and controlled live providers

The owner requested private operation on this Windows computer, stated that
provider privacy reviews were completed, and explicitly instructed activation.
On 17 December 2026 the local configuration recorded that project-chat owner
attestation as the operator reference for **synthetic live testing only**.
Groq chat and Sarvam STT/TTS are enabled locally; published defaults remain off.
This is an owner declaration, not independently verified contractual or clinical
approval. Installed keys remain backend-only. This build rejects real-data mode.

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

Start the launcher from your normal Windows account. A persistent process
inherits the account's network restrictions. The launcher rejects startup from
the offline automation account that previously allowed localhost access while
blocking external provider connections. It does not change firewall settings
or request administrator privileges. The UI uses a soft dark slate theme.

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
Consequently, readiness and configured-provider flags do not prove connectivity.

To explicitly test the **running server** with a newly generated fictional PDF,
its own temporary account/record and separate Groq consent:

```powershell
.\.venv\Scripts\python.exe backend/scripts/check_running_rag.py
```

This intentionally makes live synthetic Groq requests through port 8000, waits
for the actual worker, requires every returned answer to identify Groq and carry
citations, and removes its own test record and account. It never enables flags
or grants consent to existing records. Output is metadata only; failure exits
nonzero. The older ASGI smoke test below verifies adapters in its own process
and cannot establish the persistent server's network access.

## Explicit activation on another installation

Keep `GROQ_API_KEY` and `SARVAM_API_KEY` in the ignored backend `.env`. Do not put
keys in frontend code, Git, screenshots, issue text or chat. After the accountable
owner supplies accountable approval references for the intended synthetic trial:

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

The conversation identifies successful Groq responses separately from local
lookups. Missing consent, provider failure, abstention and unsupported provider
output use a labeled local fallback. Turning a flag on never guarantees that a
particular response came from an external model.

## Live synthetic check on this computer

The explicit live check on 17 December 2026 used a generated fictional PDF and
an offline computer-generated English WAV clip. It created its own account,
record and separate consents, then deleted that record and scoped test account.

| Request | Observed result | Provider latency |
| --- | --- | --- |
| Groq report question | HTTP 200; answer passed deterministic source/citation checks | 1,213.1 ms |
| Groq spike follow-up | HTTP 200; one checked citation and comparison limitation | 1,327.2 ms |
| Sarvam TTS | HTTP 200; 172,844 audio bytes | 891.9 ms |
| Sarvam STT | HTTP 200; nonempty transcript | 673.8 ms |

These are the latest successful run's individual connectivity observations,
not accuracy, pronunciation, load or service-level measurements. No real patient
data was transmitted.
`powershell -NoProfile -File scripts/windows/check-live.ps1` intentionally makes
live requests and requires explicit provider activation. It generates the
fictional English clip offline with Windows System.Speech and removes that
temporary WAV in a finally block. It refuses to overwrite an existing clip.
It is excluded from the automated test suite and exits nonzero if a provider
check fails. Its metadata report contains no report text, transcript, audio or
credentials. Human voice and pronunciation testing remain separate work.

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
