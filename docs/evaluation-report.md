# Phase 6 evaluation report

**Scope:** synthetic records and local development only. These measurements do
not establish clinical accuracy or a production service-level objective.

## Retrieval quality

The 60-question multilingual synthetic dataset currently produces lexical-only
Recall@5 **0.6667**, Precision@5 **0.1333**, MRR **0.4328**, nDCG@5 **0.4908**,
and citation-lineage accuracy **1.0000**. Ranking latency measured in the
in-memory evaluator averaged **0.2031 ms** (p95 **0.3709 ms**). This latency
excludes MongoDB, embedding generation, API/network overhead and rendering.

Vector-only and hybrid retrieval are **unavailable** because this environment
has no installed PyTorch, Sentence Transformers or Hugging Face Hub package and
no pinned BGE-M3 weights. No vector/hybrid result or 1024-dimensional inference
is claimed. See [`phase-3.md`](phase-3.md) for reproducible installation and
cache instructions; Phase 3 evaluation acceptance remains open.

## Local synthetic integration timings

One local sample on the current Windows/Mongo environment, digital one-page
synthetic PDF, mock providers, no OCR, no embeddings, and direct worker call:

| Measurement | Result |
| --- | ---: |
| Upload + file validation | 309.874 ms |
| Native text worker + Mongo writes | 284.241 ms |
| Dashboard API | 31.698 ms |
| Chat API (safe abstention) | 20.628 ms |
| Retrieval request + Mongo query | 5.171 ms |
| Scoped Mongo find (20 repeats), mean / p95 | 0.581 / 0.804 ms |
| Python process RSS after run | 94.14 MB |

These are one-run observations, not representative benchmarks. The worker was
called directly, so Redis/Celery dispatch latency is not included. OCR,
provider response, BGE inference and concurrent load are not measured.

## Browser and voice

Playwright E2E: **9 passed** across Chromium, Firefox and WebKit. API, microphone,
MediaRecorder, audio and providers are mocked. Tests cover patient/clinician
layouts, synthetic source viewer, chart rendering, Kannada transcript confirmation,
citations, permission denial and microphone-track cleanup. They do not validate
hardware codecs, real permission prompts, real audio playback fidelity or live
provider performance.

The 36-case synthetic voice review set has a documented two-reviewer procedure,
but human review has not been conducted. Mock STT/TTS cannot measure real
accuracy; no Sarvam fidelity score is reported.

## Engineering checks

- Backend unit and opt-in MongoDB/Celery suite: **131 passed**.
- Ruff: **passed**; `pip check`: **No broken requirements found**.
- Python vulnerability audit: **unavailable** (`pip-audit` is absent and the
  package index is unreachable); this is not a pass.
- Frontend unit tests: **17 passed**; TypeScript + Vite production build:
  **passed**.
- `npm audit --audit-level=low`: **0 vulnerabilities**.
- Playwright browser suite: **9 passed** (3 scenarios × Chromium, Firefox,
  WebKit). Browser media/APIs are mocked.
