# Phase 2 verification — 16 December 2026

Phase 2 was implemented after owner approval of Phase 1. Phase 3 has not begun.
Fixtures and integration accounts are synthetic; these are engineering checks,
not clinical safety, accuracy or compliance validation.

| Check | Result |
| --- | --- |
| Backend full suite with opt-in existing MongoDB | 76 passed |
| Focused Phase 2 extraction contracts | 9 passed |
| Native PDF provenance and audited clinician review | Passed against existing MongoDB |
| Frontend tests | 6 passed |
| TypeScript/Vite build | Passed |
| Ruff and pip dependency consistency | Passed |
| npm audit | Advisory endpoint unavailable during this phase; the unchanged frontend lock had zero reported vulnerabilities in Phase 1 audit |
| Bootstrap | Additive schema version 2; 17 collections; repeated bootstrap/readiness passed |
| Existing MongoDB | 8.2.6 standalone; no server/database configuration change |
| Groq provider calls | None; mock extraction abstains on scan pages |
| Docker/Redis runtime | Not rechecked; Phase 1 environment limitations remain |

Checks cover native text, bounded rendering, page/document/version mapping,
injection text retention, excerpt and numeric fidelity, invalid citations, scan
abstention, protected source access, clinician-only corrections, cross-patient
access, original preservation and Phase 1 account/job regressions.

## Remaining limitations

Starlette's test client emits its httpx deprecation warning. Python package
vulnerability scanning was not completed because installing the scanner was
blocked by network socket restrictions. PyMuPDF license review is required
before distribution. Groq preview access, privacy contracts/ZDR and live
extraction are unvalidated. No real-report accuracy or clinical field extraction
evaluation has occurred. OCR and structured clinical fields are not implemented;
all pages remain subject to review. No diagnosis or treatment output exists.

Read [Phase 2 behavior](phase-2.md) before approving Phase 3, as required by
`project.md` section 15.
