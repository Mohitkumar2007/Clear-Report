# Simplified local prototype workspace

The interface now opens on a report conversation, with a compact record selector
and persistent navigation. Upload is next to chat. Reports opens the original
page and text; Overview contains measurements/history; Privacy & settings holds
provider consent controls. Phone layouts collapse the sidebar into navigation.

## Changes that fix the local journey

- The first authorized record is selected after sign-in. Record creation is
  visible when there are no records, or from New record. A user can type `Demo`;
  the UI adds the required `SYNTHETIC-` prefix.
- `run.exe` enables `LOCAL_WORKER_ENABLED=true` in its child process. This
  optional worker reuses the Mongo job outbox, leases, authorization, storage
  checks, retry limits and purge handling; Redis is not required for this local
  mode. Native PDF extraction remains review-required. Scanned OCR is absent.
- The UI polls pending uploads and updates reports and overview automatically.
  Page navigation supports multi-page PDFs. Stale source requests are discarded
  when the record or source request changes.
- When no vector chunks exist, a bounded, patient-scoped lexical fallback reads
  current native-text pages. Only literal passages with active source lineage
  are returned. Report text is displayed as an excerpt and linked to its page.
  No vectors, reference ranges, prescriptions or clinical claims are invented.
- A match returns `review_required`, not a generated medical answer. Missing
  evidence abstains; treatment decisions are refused. English/Kannada/Hindi
  status messages do not translate the report itself. BGE multilingual semantic
  retrieval and real speech remain unavailable and their acceptance gates stay
  open. External provider settings remain disabled.

## Focused conversation responses

The local responder now recognizes a narrow set of analytes (glucose, HbA1c,
hemoglobin, creatinine, sodium and potassium). A value question returns only
matching, verbatim source rows with citations. Normal/high/low questions receive
an explicit interpretation limit: unreviewed text does not establish normality;
an applicable lab range and test context need clinician confirmation. No global
reference interval or diagnosis is supplied. Fictional content is labeled.

Short interpretation follow-ups such as `Is that normal?` can inherit one
unambiguous analyte from up to six prior user questions in the same authorized,
owner-scoped conversation. The system retrieves current evidence again; it never
uses an old assistant answer as evidence or carries patient data across records.
Numerical/analyte/unit validation runs on quoted claims even when their response
is review-required. Review-required citations are revalidated for speech too.

This remains a deterministic lookup and conservative response system, with
limited phrasing support. It is not a general medical conversational model.
Latest verification: **149 backend tests passed**, Ruff and pip check passed;
the real Chromium upload/conversation test covers the value question, the
normality question and an abbreviated follow-up, along with source navigation.

## Use

1. Open http://127.0.0.1:5173 and sign in/create a synthetic Patient account.
2. Create a record with a fictional label such as `Demo`.
3. Upload `demo/synthetic-demo-report.pdf` and confirm synthetic content.
4. Wait for Needs review. Ask `What does my report say about glucose?`.
5. Read the original excerpt and select View cited page 1. Use Next page to
   inspect page 2. Choose Overview or Privacy & settings only when needed.

The existing session lasts 30 minutes. Reloading restores an active cookie
session and a session-bound CSRF token through `GET /api/v1/auth/session`.
The endpoint rejects cross-site reads, expired/revoked sessions and disabled
users, and does not extend expiry or rotate another tab's valid token.
Credentials and CSRF tokens are not saved in browser storage. A rejected CSRF
token displays an error without logging out the same authenticated user; if
another tab changed the account, the old record view is cleared.

Vite ignores Playwright reports, test results and browser binaries. A development
log showed `page reload playwright-report/index.html`: test report generation
had reloaded the application and erased its memory-only login state. The
regression test now writes such an artifact and verifies no navigation or draft
loss, and explicitly reloads after record creation and upload to verify cookie
session restoration.

Session-fix verification: **150 backend tests**, **20 frontend tests**, Ruff,
pip check and TypeScript/Vite build passed. The browser checks are described
below; earlier counts below describe the original UI checkpoint.

## Clinician demo creation repair

The remaining create-button logout was a separate, reproducible role-specific
bug: the clinician action labeled `Create synthetic patient account` called
logout and opened registration. Recent audit metadata showed clinician sign-ins
followed immediately by `SESSION_REVOKED`; the old patient-only E2E creation flow
did not exercise that action.

Both roles now create synthetic records directly in their existing owner
workspace. The account stays signed in and its role is preserved. New records
receive a server-set `synthetic_demo: true` marker; the client cannot choose an
owner/workspace or submit that marker. Only in synthetic mode, an unverified
clinician may use dashboard/chat for an explicitly marked record they own.
The exception does not verify the clinician, allow extraction review, grant
access to another account's records, or enable providers. Patient grants,
membership and document scope checks remain enforced. Unmarked records do not
qualify for this exception.

Verification: **151 backend tests**, **21 frontend tests**, Ruff, pip check and
production build passed. The 9 mocked browser regression scenarios passed; the
real local create/upload/search flow is now parameterized for both Patient and
Clinician roles instead of Patient alone; **2 real-server Chromium flows passed**
(one per role), including session restoration, upload and cited report lookup.
Use either role for a synthetic demo; no account switching is needed.

## Verification

- Backend unit and opt-in Mongo/Celery tests: **132 passed**. New integration
  coverage checks native-PDF search without BGE, other-patient denial, missing
  evidence, treatment refusal and superseded document versions.
- Ruff and pip check: passed.
- Frontend: **17 passed**; TypeScript/Vite build passed.
- Browser mocked regression: **9 passed** across Chromium, Firefox and WebKit.
- Separate opt-in Chromium test against actual local API/Mongo/local worker:
  **1 passed**. It creates an account and record, uploads the fabricated PDF,
  waits for processing, searches glucose, opens the source, navigates to page 2,
  checks a 390px layout and deletes its synthetic patient record afterward.

Run the browser regression and real-server check sequentially (they share the
Playwright output directory). The real-server check requires `run.exe` started:

```powershell
Set-Location frontend
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PWD '.playwright-browsers'
npx playwright test e2e/phase6.spec.mjs
$env:CLEARREPORT_LIVE_E2E = '1'
npx playwright test e2e/local-prototype.spec.mjs --project=chromium
Remove-Item Env:CLEARREPORT_LIVE_E2E
```

Stop the local prototype before backend integration tests: the local worker
and test harness share the existing database but use different private storage
directories. Resume the prototype afterward. No model evaluation was performed
for this UI increment. No phase acceptance or clinical readiness is implied.
