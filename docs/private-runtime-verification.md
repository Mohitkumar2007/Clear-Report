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
| Real Groq/Sarvam content requests | Not run; approval references still pending |
| Python CVE audit | Not available in the project environment; pip check is not a CVE scan |
| Independent clinical accuracy / speech fidelity | Not established |

The final backend run used the project `.venv`, existing MongoDB and synthetic
fixtures; no Mongo server was added or reconfigured. API adapter tests use
mock transports. Static serving tests verify security headers, rejection of
untrusted Host values, and protection from `.env`/private-storage access.
Activation tests verify atomic settings changes, missing approval/key rejection,
key preservation and the synthetic-only boundary.

An earlier isolated test run encountered a Windows temporary-directory permission
error during fixture creation; the affected activation tests were rerun with an
explicit writable temporary directory and passed. The final full run above
completed cleanly. No unavailable check is counted as passed.

The app continues to require per-provider, per-record consent immediately before
external processing. Published defaults are mock mode. BGE, extraction/review,
provider evidence, human speech review and clinical release gates remain open.
