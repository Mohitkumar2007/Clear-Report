# Phase 2 — page extraction, provenance and review

## Implemented

- PyMuPDF native text extraction for digital PDFs, one page at a time; exact
  extracted text is retained without whitespace, decimal, unit or punctuation
  normalization. Native text pages with fewer than 40 non-whitespace characters
  route to the scanned-page path.
- Scanned/low-text PDF pages and uploaded PNG/JPEG are rendered to bounded PNG
  page images (300 DPI maximum, 20 million pixel budget) and marked
  `review_required`. The real Groq adapter is not enabled. The mock returns no
  OCR text and records `VISION_PROVIDER_UNAVAILABLE`; it never invents text.
- Versioned page records retain workspace/patient/document scope, page index,
  raw/normalized text, method, uncertainty and provider version. Native source
  excerpts map back to exact retained text, use stable UUIDs and carry null
  coordinates. No coordinates are inferred.
- Strict Pydantic extraction shapes cover sources, observations, medication
  fields, findings and uncertainty. Future provider output is revalidated;
  page, source, test name, verbatim medication fields and numeric tokens must
  match. Decimal boundaries prevent `12.3` being accepted from `12.30`.
  Proposed structured values remain `review_required`.
- Authenticated patient-scoped page text and PNG endpoints recheck grant,
  document version and file hash. Responses disable caching; page images use
  sandbox CSP and `nosniff`.
- Verified clinicians with active patient grants can verify/correct source text.
  Review events preserve actor, reason, before/after text and version. Corrections
  update normalized page text without mutating raw text or original file.
- Jobs save page progress idempotently, recheck scope between pages and at
  completion, and stop at `REVIEW_REQUIRED`. They do not infer structured values,
  create summaries or mark a clinical document READY.
- MongoDB bootstrap adds scoped `document_pages`, `sources`, `observations`,
  `medications`, `findings`, `review_events` validators and indexes. Bootstrap is
  additive; validator changes require explicit migration.

## Provider privacy boundary

Current Groq documentation describes Qwen 3.8 27B as a preview vision model,
supports up to three images (20 MB per image URL request), and offers JSON schema
mode. The page pipeline is one page per unit. No provider SDK or external request
is made in Phase 2. Real patient images must not be sent until consent, provider
data terms, retention/ZDR controls and applicable governance are reviewed. Model
availability and limits can change.

Sources: [Groq Qwen model](https://console.groq.com/docs/model/qwen/qwen3.8-27b),
[Groq vision](https://console.groq.com/docs/vision),
[Groq structured outputs](https://console.groq.com/docs/structured-outputs),
[PyMuPDF documentation and licensing](https://pymupdf.readthedocs.io/en/latest/).
PyMuPDF has AGPL/commercial licensing; review before distribution.

## Limits

Scans do not have OCR. No Qwen request, confidence calibration, structured
observation/medication production, dual-engine reconciliation or clinician-
confirmed dataset exists. Native extraction only means text was available to
the parser; it does not mean content is accurate or reviewed. Corrections are
page-text-only; field-specific review and derived-index invalidation belong to
later gates. Parser processes are not a hardened OS sandbox. All demos remain
synthetic.
