# Release-readiness checklist

**Phase 6 is local engineering readiness work, not a production release.**
Published defaults disable external processing. The owner's private Windows
installation enables synthetic-only Groq and Sarvam trials after explicit
record consent. No real patient data or clinical use is authorized.

| Gate | Status | Evidence / remaining work |
| --- | --- | --- |
| Synthetic full-path integration | Partial / blocked | Upload/native PDF/Mongo/dashboard/source-grounded chat exercised; live Groq/STT/TTS checks succeeded. OCR, structured extraction and BGE embeddings remain unavailable. |
| Cross-patient authorization | Tested, not independent audit | Backend unit/integration tests cover account, document, dashboard, chat, consent, voice and deletion scopes, including active-worker deletion race; independent penetration review remains needed. |
| Revocation and deletion | Implemented; integration covered | Owner-only deletion tombstones before cleanup; cross-patient/retry path covered in the 130-test suite. Filesystem errors can leave blocked `purge_pending` rows requiring dispatcher retry. |
| BGE-M3 evaluation | **Open** | No local model dependencies/weights in this environment; vector and hybrid metrics not measured. |
| Phase 4 dashboard acceptance | **Open** | Browser E2E passed across three engines, but observation-level clinician verification, data-producing extraction, summary workflows and acceptance remain incomplete. |
| Phase 5 voice acceptance | **Open** | Mock E2E and actual synthetic STT/TTS requests pass; real microphone hardware and human speech fidelity review remain absent. |
| External provider approval | Owner attestation for synthetic trials; independent evidence open | Owner declared completed reviews and explicitly instructed activation. Chat reference recorded locally; contractual/privacy/clinical evidence not independently verified. Synthetic-only guard remains active. |
| Security/dependency review | Partial | Ruff and pip check passed; npm audit found 0 vulnerabilities. Python CVE scan unavailable because `pip-audit` is absent and package-index access is blocked; no independent security assessment. |
| Performance | Preliminary | Single local synthetic timings only; no concurrency/production SLO, OCR or BGE inference measurement. |
| Clinical accuracy | **Not established** | No independent clinician validation; schema checks and software tests are not clinical evidence. |
| Public/production deployment | **Not authorized** | No deployment, real records, clinical use, or disabling synthetic-only mode. |

## Required before any production clinical use

- Close Phase 3, Phase 4 and Phase 5 acceptance criteria independently.
- Complete provider privacy/contract approval, governance and security review.
- Implement and validate OCR/structured extraction and field-level clinician
  review; test source lineage, stale-data invalidation and full deletion.
- Conduct independent multilingual clinical and usability validation with an
  approved protocol; define service, backup, retention and incident procedures.
- Obtain explicit separate authorization for any production deployment and
  patient-data processing.
