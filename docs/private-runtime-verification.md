# Private runtime verification — 17 December 2026

This is an engineering checkpoint, not clinical production approval.

| Check | Exact result |
| --- | --- |
| Backend suite, opt-in existing MongoDB + Celery integrations | 160 passed |
| Ruff | Passed |
| Project virtual environment `pip check` | No broken requirements found |
| Frontend unit tests | 21 passed |
| TypeScript + Vite production build | Passed |
| npm audit | 0 vulnerabilities |
| Mocked Chromium/Firefox/WebKit regression | 9 passed |
| Actual private runtime on port 8000, Patient + Clinician upload/conversation/source flow | 2 passed |
| Publication inventory scan | Passed; real local key values and private artifacts excluded |
| Real Groq report Q&A | Synthetic live request returned HTTP 200; deterministic evidence checks passed |
| Real Sarvam TTS | Synthetic live request returned HTTP 200; 188,204 audio bytes in final run |
| Real Sarvam STT | Generated synthetic English clip returned HTTP 200; nonempty transcript |
| Python CVE audit | Not available in the project environment; pip check is not a CVE scan |
| Independent clinical accuracy / speech fidelity | Not established |

The final backend run used the project `.venv`, existing MongoDB and synthetic
fixtures; no Mongo server was added or reconfigured. API adapter tests use
mock transports. Static serving tests verify security headers, rejection of
untrusted Host values, and protection from `.env`/private-storage access.
Activation tests verify atomic settings changes, missing approval/key rejection,
key preservation and the synthetic-only boundary. Provider routing regression
assertions verify that stored history identifies successful Groq output and
labels consent denial, expiry/revocation and provider-failure fallbacks honestly.

An earlier isolated test run encountered a Windows temporary-directory permission
error during fixture creation; the affected activation tests were rerun with an
explicit writable temporary directory and passed. The final full run above
completed cleanly. No unavailable check is counted as passed.

The owner explicitly instructed live activation after declaring completed
provider reviews. That chat attestation is recorded as the local synthetic-trial
reference; it is not independently verified approval evidence. A generated
fictional PDF and offline synthesized English audio were used for the live
check. Test-owned records and account were removed. No patient records or human
microphone audio were sent. Both explicit live runs succeeded. Final-run provider
timings were 1,520.9 ms for Groq, 1,450.7 ms for TTS and 1,359.3 ms for STT.
These calls do not measure medical or
speech accuracy, multilingual fidelity, sustained performance or reliability.

The app continues to require per-provider, per-record consent immediately before
external processing. Published defaults are mock mode. BGE, extraction/review,
independent provider evidence, human speech review and clinical release gates
remain open. Full production completion is not claimed.

During this update, the first regression run exposed a UUID/string mismatch in
a newly added test assertion (159 passed, 1 failed). The corrected full suite
passed all 160 tests. An initial browser launch used the wrong cache path;
the rerun with `frontend/.playwright-browsers` passed all nine mocked tests.
The final results above refer to the successful corrected runs.
