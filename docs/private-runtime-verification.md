# Private runtime verification — 17 December 2026

This is an engineering checkpoint, not clinical production approval.

| Check | Exact result |
| --- | --- |
| Backend suite, opt-in existing MongoDB + Celery integrations | 172 passed |
| Ruff | Passed |
| Project virtual environment `pip check` | No broken requirements found |
| Frontend unit tests | 30 passed |
| TypeScript + Vite production build | Passed |
| npm audit | 0 vulnerabilities |
| Mocked Chromium/Firefox/WebKit regression | 9 passed |
| Actual private runtime on port 8000, Patient + Clinician upload/conversation/source flow | 2 passed |
| Publication inventory scan | Passed; real local key values and private artifacts excluded |
| Real Groq report Q&A | Synthetic live request returned HTTP 200; deterministic evidence checks passed |
| Real Sarvam TTS | Synthetic live request returned HTTP 200; 172,844 audio bytes in latest run |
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
microphone audio were sent. Three explicit live runs succeeded. Latest-run provider
timings were 1,213.1 ms for Groq lookup, 1,327.2 ms for the spike follow-up,
891.9 ms for TTS and 673.8 ms for STT.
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

## Spike follow-up regression

The reported follow-up was previously treated as another value lookup because
the interpretation matcher did not recognize spike/rise language. It now
returns a fixed application explanation that this lookup cannot establish a
spike or change without comparable dated measurements and context. Literal
report claims retain their numerical/unit checks and source citations. A
single-analyte pronoun follow-up uses that conversation's analyte for retrieval
and provider input; ambiguous earlier questions do not transfer an analyte.

The Groq prompt now explicitly requires the rendered answer to equal its
claim texts joined in order, matching the existing validator contract. No
evidence check was relaxed. Unvalidated provider notes and follow-up questions
are replaced by an application review notice. Provider timeouts, connection,
authentication, rate-limit and malformed-response failures have fixed sanitized
codes; evidence rejection and abstention have distinct UI labels. Legacy
stored responses keep their older generic failure label.

The live synthetic question followed by “So how is glucose spike” returned
HTTP 200 through Groq with evidence checks, one citation and the comparison
limitation. Tests also cover unsupported numerical output, mismatched rendered
claims, timeout, abstention, missing/revoked consent and preservation of the
quoted result. No patient's existing consent or messages were modified.
Normality questions also retain the local reference-range/context limitation
when Groq returns a valid literal result. After that final display adjustment,
the 34 targeted provider, local-answer and consented-follow-up tests passed.
