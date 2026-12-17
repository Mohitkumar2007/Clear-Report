# Phase 1 verification — 16 December 2026

Phase 1 is implemented after owner approval of Phase 0. Phase 2 has not begun.
Tests concern engineering behavior with synthetic data, not clinical validity or
production/privacy compliance.

| Check | Result |
| --- | --- |
| Backend full suite, opt-in local MongoDB | 66 passed: 55 unit tests and 11 integration tests |
| Frontend component suite | 6 passed |
| TypeScript/Vite production build | Passed |
| Ruff | Passed |
| Python dependency consistency | `pip check` passed; lock updated |
| Frontend advisory audit | `npm audit`: zero reported vulnerabilities |
| Bootstrap | Run repeatedly against existing `clearreport`; 11 Phase 1 collections, schema v1, scoped indexes; conflicts fail rather than modifying validators |
| Database | Existing MongoDB 8.2.6 standalone; no installation, configuration, topology or other database changes |
| Celery task integration | Real solo worker, in-memory test transport, MongoDB and private file validation; reached REVIEW_REQUIRED exactly once |
| Native HTTP | API liveness reports Phase 1/mock/synthetic; schema readiness passes; Vite HTTP 200 and API proxy readiness passes |
| Compose configuration | Passed `docker compose config --quiet` |
| Redis transport and Docker runtime | Not verified: no local Redis listener and Docker daemon unavailable; no additional MongoDB instance started |

## Security and failure cases exercised

- Argon2 password verification and keyed token protection; no token/password echo.
- Expired sessions, disabled users, CSRF/Origin rejection, logout revocation,
  rate limits, oversized request rejection and sanitized validation errors.
- Interrupted registration recovery with original role preserved.
- Unverified clinicians, cross-workspace/patient identifiers, expired/revoked
  grants, missing/disabled memberships, and revocation while a worker is running.
- Protected original downloads, private keys, byte preservation, MIME/signature
  mismatch, traversal filenames/keys, empty/corrupt/encrypted PDF, truncated image,
  page/pixel/byte limits and parser memory-limit termination.
- Same-scope hash deduplication, cross-patient independence, idempotency replay
  and key conflict, without duplicate private files.
- Interrupted document/job creation, broker outage, duplicate/concurrent delivery,
  stale lease recovery, bounded retries, exhausted attempts and integrity failure.
- Tombstone deletion, original removal, sensitive metadata scrubbing, denial of
  file/job reads after deletion, and cleanup of an aged unreferenced staged file.
- UI sign-in, authorized patient selection, synthetic upload/status, private file
  links, sanitized errors and patient-view clearing after session expiry.

## Limitations retained for review

One test-client deprecation warning remains from Starlette's httpx compatibility
path; tests pass. Installing pip-audit for a Python vulnerability scan was blocked
by network socket restrictions; no successful Python advisory scan is claimed.
The dependency consistency check is not a vulnerability assessment.

Redis transport, container image builds and container filesystem behavior need
verification when those services are available. The worker was exercised with
Celery's real execution machinery using a memory broker, and broker-failure
recovery was tested separately. Process-monitored parser isolation on Windows is
not a hardened OS sandbox. Real data remains disallowed.

The UI covers the basic Phase 1 workflow. Grant management and retry/deletion
are authenticated API operations pending their later dashboard screens. No
extraction, source viewer, embedding/retrieval, medical response, speech or live
provider request is implemented. There are no numeric/clinical accuracy claims.

Audit/idempotency tombstones remain intentionally; account-wide retention,
backup expiration and derived clinical-data deletion require their later phase
implementation before any real-data pilot.

Review [Phase 1 behavior and setup](phase-1.md) and [README](../README.md) before
approving Phase 2, as required by `project.md` section 15.
