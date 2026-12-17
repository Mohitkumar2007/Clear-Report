# Threat model and release boundaries

This matrix records the initial Phase 0 baseline and planned phase gates.
Phases 1 and 2 implement auth, scoped grants/repositories, bounded private
uploads, outbox/lease recovery, page provenance/review, tombstone deletion and
audit. See `phase-1.md` and `phase-2.md`. Real data/live AI stay disabled.

Assets include original files, extracted text, source excerpts, embeddings,
conversation history, voice, identity, credentials and consent/audit history.
All derived report data is sensitive, including vectors and summaries.

Trust boundaries: browser -> API; API -> local database/private storage;
API -> queue/worker; worker -> parser; services -> external AI; model output ->
visible text/audio. Report text and knowledge documents are untrusted data.

| Threat | Control / implementation gate |
| --- | --- |
| Forged IDs, cross-patient results, stale grants | Phase 1: server-derived authorized scope in every repository; deny by default; recheck on jobs, source serving and retrieval; revocation race tests |
| Parser exploits, decompression bombs, traversal | Phase 1–2: signature/MIME/size/page/pixel limits, generated private keys, sandbox CPU/memory/time, unchanged originals, backend-authorized serving |
| PHI in secrets/logs/telemetry | Phase 0: ignored `.env` and file directories, SecretStr, sanitized health errors, no provider requests or access logs in documented startup. Phase 1+: metadata allowlist, no request/prompt/response bodies |
| Embedded prompt instructions and hallucinations | Phase 0 mocks never execute/echo input or invent evidence. Phase 2–3: data-only context, schema/excerpt/numeric/source verification, authorization and abstention, red-team tests; no LLM write tools |
| Unsafe clinical output or false confidence | No clinical endpoint in Phase 0. Phase 2–6: exact printed ranges only, source-linked facts, visible uncertainty, human review, conservative urgent-care messaging for explicit danger, no autonomous decisions |
| External processor disclosure | Phase 0 blocks live mode regardless of keys. Later: consent and vendor policy/contract/retention review, minimize identifiers, private payloads, per-purpose authorization before requests |
| Voice leakage/misrecognition | No Phase 0 recording. Phase 5: explicit push-to-talk, editable transcript, default discard, only validated visible answer synthesized |
| Deletion leaves vectors/history/backups | Phase 1 onward: tombstone immediately revokes all reads/jobs, idempotent cascade jobs and derived-data cleanup. Document backup expiration and test race/retry cases before release |
| Unauthenticated local network exposure | Native servers bind 127.0.0.1; Compose publishes loopback only; explicit CORS; Phase 0 health responses disclose no URI/path/server version. No authentication or sensitive operations yet |
| Resource/cost exhaustion | Phase 1+: rate limits, bounded uploads/jobs/retries and candidate budgets. Phase 0 has no workload submission routes |
| Supply-chain compromise | Commit dependency locks, scan dependencies and review upgrades. Docker build/runtime still needs a running daemon and independent verification |

Phase 0 accepts only synthetic development. Configuration restrictions are not
a de-identification detector and cannot establish compliance. Do not put actual
patient data into the directory or database. No real-data pilot until dedicated
database authentication, encrypted disks/backups, storage permissions, transport
security, consent/rights/retention procedures, clinician verification, incident
response and independent security/clinical review are completed. No legal or
clinical compliance claim is made.
