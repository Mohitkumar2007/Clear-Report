# Phase 4 — dashboards and longitudinal record views

**Status: Increments 4.1 and 4.2 implemented; Phase 4 remains incomplete.**
This phase uses synthetic records and mocked providers only. The owner explicitly
directed Phase 4 to start while Phase 3's actual BGE runtime/evaluation gate
remains unresolved; this does not mark Phase 3 accepted or clinically ready.

## Increment 4.1

- Added `GET /api/v1/patients/{patient_id}/dashboard`, a read-only authorized
  projection of the patient's active report timeline, source-linked structured
  observations, medication fields as recorded, findings as written and pages
  that remain unreviewed or need review.
- The endpoint authorizes the active patient grant before reading patient data,
  filters every collection by workspace/patient and active document version,
  checks source/document/version/page lineage, audits dashboard access, then
  rechecks access and document versions before returning. Stale dashboard reads
  fail closed.
- Patient and verified-clinician views use role-appropriate headings and share
  the same source-grounded data. The clinician's patient selector is already
  populated from authorized records only. Evidence buttons open the cited page.
- The UI displays report upload history, printed values/ranges/flags, medication
  fields exactly as recorded, report findings and review status. It does not
  calculate normal ranges, convert units, infer lab statuses, produce a trend
  from unreviewed values, or generate treatment advice. Every row retains the
  review label and source-page link.
- The dashboard says when structured entries or generated summaries are not
  available. No mock summary is presented as a real report summary. External
  provider flags remain false; dashboard requests do not call a provider.

## Increment 4.2 — synthetic longitudinal dashboard and conversation history

- Expanded the authorized dashboard projection with report dates only when
  explicitly stored, and comparison series sourced from current document
  versions. A series requires verified observation rows, exact analyte identity,
  exact units (no conversion), unambiguous ISO report dates, matching laboratory,
  specimen and explicit context. A method field, when present, must also match.
  Duplicate observations per document, malformed numbers, mismatched numeric
  values and rows without valid current source lineage are excluded.
- Comparison points preserve the original written value and report date with a
  citation link back to the source page. Printed ranges are retained only when
  every point has the same explicit range string. The UI renders a reference
  band only for a strictly parseable numeric range in the same exact unit series;
  it labels the band as printed and does not mark normality or compute risk.
- Added a responsive source viewer with original page and extracted text in
  side-by-side desktop columns, review status, extraction method and warnings.
  Smaller viewports stack the columns. Dashboard navigation, measurement search,
  status filters, report search and client-side pagination are available.
- Added interactive, accessible SVG history charts with clickable report-date
  points and table/list citations. If a value cannot be plotted as a simple
  number, the chart abstains and textual citations remain visible. Report
  timeline distinguishes report date from upload date and does not substitute
  the latter for missing report dates.
- Added `GET /api/v1/patients/{patient_id}/conversations` with bounded pagination,
  owner-only conversation listing, mode/verified-clinician checks, active patient
  access checks and an access recheck. UI loads message history and cited evidence
  from the existing scoped message endpoint. New messages continue to use the
  existing mocked/safe-abstention provider path; external processing remains
  disabled by default and no identifiable records are sent.
- Integration coverage now checks conversation access for strangers and after
  grant revocation, plus a synthetic two-report comparison with source citations.
  Unit checks exclude incompatible units/specimen, unreviewed rows and ambiguous
  dates. Existing stale document-version/source lineage checks remain in place.

## Remaining Phase 4 increments and blockers

1. Add reviewed and version-linked summary jobs with clear pending/failed/stale
   states and mocked summary provider tests; invalidate summaries when source
   versions change.
2. Complete broader doctor review workflows and browser-level keyboard/mobile
   coverage for dashboard navigation, chart interactions, empty/error/loading
   states and authorization revocation.

Phase 4 is not complete. Phase 5 was separately approved and increment 5.0 is
documented in `phase-5.md`; this does not accept Phase 4 or close Phase 3.

## Verification

- Dashboard API integration tests exercise owner and verified-clinician access,
  grant revocation, stranger denial, version filtering, source lineage, review
- labels, synthetic observations/medications/findings, conversation listing
  permissions and source-cited longitudinal comparison.
- Comparison unit tests cover strict dates/numbers, verified-only rows, exact
  units, matching lab/specimen/context, method consistency and range handling.
- Frontend tests cover patient/clinician headings, as-written values, review
  labels, source navigation, empty states and report/chat UI rendering.
- Complete backend suite including opt-in MongoDB/Celery tests: **123 passed**.
- Frontend tests: **9 passed**; TypeScript check and Vite production build:
  **passed**. Ruff and `pip check`: **passed**.
- One Starlette/httpx deprecation warning is emitted by `TestClient`; it does
  not fail the suite.

## Safety and deployment limits

The ingestion path does not populate explicit report date/lab/specimen/context
metadata on structured observations, and the existing page review endpoint does
not establish clinical verification of each observation. Thus production
ingestion will generally yield no comparison series until those fields and a
proper field-level clinician review workflow exist. Synthetic rows test the
comparison rules, rendering, scope and provenance only; they do not validate
clinical accuracy. Printed reference ranges are optional and are not inferred.
Summaries and full review workflows remain unimplemented. Phase 3's actual
BGE-M3 generation/evaluation gate and provider privacy approval remain open.
Engineering tests do not establish medical accuracy or production clinical
readiness. Synthetic data and mocked/safe-abstention providers only; no real
patient processing. Phase 5 increment 5.0 is local-only capture and does not
provide speech recognition or synthesis.
