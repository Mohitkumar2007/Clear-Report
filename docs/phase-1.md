# Phase 1 — accounts, scoped uploads and durable jobs

## Implemented behavior

- Argon2id passwords; opaque 30-minute HttpOnly/SameSite=Strict cookie sessions.
  Only keyed hashes of session and CSRF tokens are stored. Login revokes an old
  browser session; logout revokes immediately. Expiry and active account status
  are checked synchronously, independently of TTL cleanup.
- Origin allowlist on mutations, per-session CSRF checks, bounded request bodies,
  per-IP/account auth throttles and per-user upload throttles. Validation errors
  never echo credentials or submitted report text.
- Patient-owned workspaces/memberships. Clinicians cannot self-verify. A grant
  needs a verified active clinician, active membership, read permission, expiry
  within 30 days and no revocation. Only owners manage grants and deletion.
  Optional upload permission is separate from read permission.
- Server-derived scope and centralized repository checks. A metadata-only UUID
  resolver locates scope before content access. Downloads, jobs, uploads, retry,
  deletion and worker processing recheck patient/workspace authorization.
- Explicit additive bootstrap for 11 Phase 1 collections with strict validators
  and scoped unique indexes. Routes preflight schema/index presence before
  writes. No transactions, Atlas, replica set or server reconfiguration.
- One multipart PDF/PNG/JPEG per upload, extension/MIME/signature validation,
  rejection of encrypted/malformed/active PDFs, 20 MB/50 pages/20 million image
  pixel limits. Original bytes use generated private keys. Original filenames
  and filesystem paths are not exposed in metadata or URLs.
- Separate isolated Python validation process with wall-time, CPU and memory
  monitoring; POSIX also uses hard limits. Two upload validations maximum per
  API process. This is development process isolation, **not a complete OS
  security sandbox**. Hardened parser isolation remains required before real
  untrusted records. No OCR, extraction or rendering exists in Phase 1.
- SHA-256 deduplication only within authorized workspace/patient. Scoped unique
  UUID idempotency keys reject different bytes and replays after deletion.
  Duplicate bytes add a key without another file/job. No global existence leak.
- Persistent outbox repairs crashes between document insertion and job creation.
  Celery messages contain a job UUID only. Atomic claims, leases, maximum three
  attempts and lease-token completion prevent duplicate/stale-worker writes.
  Current access, document activity and version are rechecked before completion.
- Worker integrity/metadata validation stops at `REVIEW_REQUIRED` with
  `PHASE2_EXTRACTION_NOT_IMPLEMENTED` at the Phase 1 baseline. Current Phase 2
  behavior is described in `phase-2.md`. Failed jobs may be retried by current
  authorized uploaders while attempts remain.
  Owners can retry jobs requested by a clinician who has since lost access.
- Deletion tombstones access first, cancels jobs, removes bytes and scrubs file
  hash/key/size/page metadata. Dispatcher retries physical purge and sweeps staged
  files older than an hour without database references. Minimal scoped
  idempotency tombstones/audit history remain; account/backup retention is Phase 6.
- Audit contains actor/scope/object IDs, event codes and UTC time, without report
  contents, filenames, voice, prompts, credentials or tokens. Write intent is
  audited before action; it does not alone prove a multi-step write completed.
- React sign-in/registration, role awareness, synthetic patient creation,
  authorized record selection, upload, processing status and private original
  downloads. Full sharing, retry/deletion and dashboard screens remain later UI
  work; those operations are available through the authenticated API now.

## HTTP routes

Base `/api/v1`. Mutations require an exact allowed Origin. Authenticated mutations
also require `X-CSRF-Token` from login and the session cookie. Use one host
consistently (`localhost` or `127.0.0.1`).

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/auth/register` | login, password, role, optional language; no verification/workspace input |
| POST | `/auth/login` | sets cookie; returns CSRF token and expiry |
| POST | `/auth/logout` | CSRF-protected revocation |
| GET | `/me` | safe identity/role fields |
| GET/POST | `/patients` | scoped list / synthetic record creation |
| POST | `/patients/{id}/grants` | clinician_id, aware expires_at, permissions `[read]` or `[read,upload]` |
| DELETE | `/patients/{id}/grants/{grant_id}` | owner-only revocation |
| GET/POST | `/patients/{id}/documents` | scoped list / multipart `file` and UUID `Idempotency-Key` |
| GET | `/documents/{id}` | sanitized metadata/status |
| GET | `/documents/{id}/file` | authorized hash-checked attachment |
| POST | `/documents/{id}/retry` | failed jobs, bounded attempts |
| DELETE | `/documents/{id}` | owner-only tombstone/purge |
| GET | `/jobs/{id}` | stage/progress, safe error and attempt count |
| GET | `/health/live`, `/health/ready` | process or DB/schema/index status; not clinical readiness |

Pagination: `limit` 1–100, `offset` 0–10000. UI shows 30 records. Backend budgets
cap per-account membership/grant enumeration at 200/1000; larger organizations
need a separately tested lookup/pagination design.

## Synthetic clinician verification

Registration or `/me` provides the clinician UUID. A local operator may run:

```powershell
.\.venv\Scripts\python.exe -m app.db.verify_clinician <clinician-uuid>
```

This audited demo operation enables receiving grants. It is not professional
license verification and cannot replace a production identity workflow. Role
alone never confers patient access.

## Standalone consistency and recovery

Users remain `provisioning` until workspace/membership writes complete. Retrying
registration with the correct credentials repairs provisioning without changing
the original role. Documents durably identify missing jobs; job state is the
processing status returned to clients. An interrupted status projection cannot
make content readable. Tombstones block access while cancellation/purge retries.

Dispatcher is a trusted local maintenance process, not an end-user endpoint.
It reads job metadata for recovery; worker file access uses the queued actor's
current authorized scope. No LLM can publish jobs or execute database writes.

## Remaining boundaries

Synthetic-only. Cookies use loopback HTTP in this development configuration;
production needs Secure cookies/TLS, encrypted storage/backups, least-privilege
database permissions, independent verification and session governance. Providers
stay mocks even with keys. These engineering tests make no clinical accuracy,
de-identification, legal compliance or production security claim. Parser sandbox
hardening, retention governance and independent security/clinical review are
required before a real-data pilot. Phase 2 adds page extraction/review; see
`phase-2.md`.
