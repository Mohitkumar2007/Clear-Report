# Phase 3 — scoped retrieval and evidence-grounded answers

**Status: engineering acceptance is not yet met. Phase 4 increment 4.1 has started under explicit owner direction.**
Engineering completion and production clinical readiness are distinct gates.
All evaluation records and provider fixtures are synthetic. No clinical
accuracy claim follows from passing tests or valid output schemas.

## Implemented engineering work

- Mongo schema v4 has purpose/provider/patient/actor/scope/policy-version,
  consent, expiry and revocation fields. Owner-only consent endpoints and UI
  support view/grant/revoke. Legacy unscoped consent rows are revoked by the
  explicit migration. Consent expires after 90 days and does not itself enable
  provider processing.
- External processing defaults off. Immediately before each Groq request, the
  service checks operator flags and key, patient read authorization, active
  patient, active document versions and current matching consent. The adapter
  requires a short-lived permit. A revocation after request dispatch cannot
  retract data already sent.
- GPT-OSS-120B Groq adapter is behind both flags, with strict JSON structure,
  bounded question/excerpts, no tools or browsing, injection-resistant
  instructions and sanitized provider errors. Automated tests use mock
  providers/transports; no live provider calls were made. Use only synthetic
  data until privacy approval is explicitly completed and documented.
- Mongo `$text`, Unicode lexical retrieval, compatible dense cosine scores and
  reciprocal-rank fusion are scoped by tenant, patient, active document and
  version. Evidence is lineage-checked. Dense-only candidates are retained for
  cross-language matching. Candidate and request sizes are bounded.
- The response contract carries claim-level citations. The deterministic
  evidence filter checks retrieved citation IDs/pages, exact numeric tokens,
  value/unit pairs, nearby analyte associations, dates, negation tokens, exact
  medication names and directly quoted prescription directions. It recognizes
  only narrow configured terminology variants. Ambiguous claims are rejected
  or abstained. This lexical/structural filter cannot prove semantic entailment,
  clinical significance or correctness. No second LLM is used as a correctness
  oracle.
- Missing weights, local ML dependencies, malformed vectors, expired/revoked
  consent, unauthorized scope, absent evidence, malformed provider output and
  provider failures fail closed. Local embedding weights are never downloaded
  by app startup or chat/ingestion request handling.

## BGE-M3 investigation and setup

### Why it was unavailable

The project venv did not contain `sentence-transformers` or PyTorch. The local
Hugging Face cache contained Qwen2.5-0.5B and `all-MiniLM-L6-v2`, but no
`BAAI/bge-m3` snapshot; `.models` also had no BGE weights. Thus the earlier code
could not load the model even though it had a local-only code path. This
workstation had no `nvidia-smi` executable; without PyTorch, CUDA capability
could not be determined. Device auto-selection is implemented and unit-tested,
but actual GPU availability is unverified.

### Pinned, local-only procedure

The downloader pins the public model repository to immutable revision
`5617a9f61b028005a4858fdac845db406aefb181`, fetches only Sentence Transformers
model/tokenizer files, and writes a SHA-256 manifest. The model artifact is
ignored by Git under `.models/`. App inference resolves the same path and passes
`local_files_only=True`; it has no runtime network fallback. The model card
documents the Sentence Transformers usage and 1024 dimension; the local loading
API supports explicit device and local-only options ([BGE-M3 model card](https://huggingface.co/BAAI/bge-m3),
[Sentence Transformers loading API](https://www.sbert.net/docs/package_reference/base/model.html)).

From repository root, in an environment with access to the package index and
Hugging Face Hub:

```powershell
# CPU-capable optional runtime; versions are pinned in backend/pyproject.toml.
.\.venv\Scripts\python.exe -m pip install -e "backend[ml]"

# Fetch the pinned public weights once; this does not use patient data.
.\.venv\Scripts\python.exe backend/scripts/download_bge_m3.py

# Verify actual local inference with synthetic English, Kannada and Hindi text.
.\.venv\Scripts\python.exe -m app.services.rag.embedding_smoke --device cpu

# Optional CUDA: first install the matching pinned PyTorch CUDA wheel using the
# official selector, then run pip install -e "backend[ml]" and use --device cuda.
# See https://pytorch.org/get-started/locally/ for the compatible CUDA command.
.\.venv\Scripts\python.exe -m app.services.rag.embedding_smoke --device cuda
```

`EMBEDDING_DEVICE=auto` uses CUDA when PyTorch reports it available, otherwise
CPU. `cpu` forces CPU. `cuda` explicitly fails with `EmbeddingUnavailable` if
CUDA is unavailable. `BGE_M3_MODEL_PATH` can point to a managed local snapshot;
the default is the pinned ignored `.models` directory. Configure
`ALLOW_LOCAL_EMBEDDINGS=true` only for synthetic evaluation until separate data
governance allows any broader use.

The venv does not currently have the optional ML runtime or weights. A package
install was attempted but canceled during large PyTorch dependency downloads;
the observed transfer rate was about 150–175 kB/s. Direct access to
`huggingface.co:443` is blocked in this environment, so the pinned multi-gigabyte
snapshot could not be fetched. **Actual BGE 1024-dimensional generation has not
yet been verified.** Mocked adapter tests verify shape, normalization,
local-only load flags and CPU/GPU selection behavior, not model inference.

## Retrieval evaluation

The generated dataset `evaluation/phase3_synthetic.json` contains 18 fabricated
chunks from multiple documents and patients, and **60 labeled questions**: 20
per language (English, Kannada and Hindi), with laboratory, prescription,
report-text/prompt-injection and unanswerable categories. Six questions are
unanswerable, including missing medication directions and absent laboratory
tests. Recreate it with:

```powershell
.\.venv\Scripts\python.exe backend/scripts/build_phase3_eval.py
```

Run the evaluation:

```powershell
.\.venv\Scripts\python.exe -m app.services.rag.evaluate_cli
```

The CLI always reports lexical-only results. When BGE weights are available it
embeds every synthetic query/chunk with the actual model, then reports
vector-only and hybrid metrics, embedding-generation time and retrieval
latency. If weights are missing those two strategies are explicitly marked
unavailable; deterministic hash vectors are used only by unit tests to exercise
the evaluator mechanics and are never substituted into this CLI report.

Current measured run, K=5:

| Strategy | Recall@5 | Precision@5 | MRR | nDCG@5 | Citation lineage accuracy | Avg retrieval latency | p95 latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Lexical-only | 0.667 | 0.133 | 0.433 | 0.491 | 1.000 | 0.114 ms | 0.187 ms |
| BGE vector-only | Not measured: weights unavailable | — | — | — | — | — | — |
| BGE hybrid | Not measured: weights unavailable | — | — | — | — | — | — |

Aggregate retrieval metrics include all 60 questions; unanswerable questions
have zero relevant chunks and therefore score zero recall/precision/MRR/nDCG.
Lexical-only stratified results are:

| Query group | Count | Recall@5 | Precision@5 | MRR | nDCG@5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| English | 20 | 0.900 | 0.180 | 0.742 | 0.783 |
| Kannada | 20 | 0.550 | 0.110 | 0.278 | 0.345 |
| Hindi | 20 | 0.550 | 0.110 | 0.278 | 0.345 |
| Laboratory | 45 | 0.733 | 0.147 | 0.490 | 0.551 |
| Medication | 6 | 0.667 | 0.133 | 0.400 | 0.462 |
| Report text / injection fixture | 3 | 1.000 | 0.200 | 0.500 | 0.620 |
| Unanswerable lab / medication | 6 | 0.000 | 0.000 | 0.000 | 0.000 |

The current latency measures in-memory ranking only (no Mongo round trip, model embedding,
network, ingestion or application overhead). Citation accuracy means only that
each retrieved source ID maps to the expected document/version/page in this
synthetic catalog. It does not mean a passage medically supports an answer.
This small fixture is a software evaluation, not representative of real report
distribution, OCR quality or clinical use.

## Evidence validation and privacy gate

The evidence verifier is intentionally conservative. It rejects altered dates,
unsupported value/unit or analyte/value pairs, changes to supported negation,
unseen medication-name tokens and generated prescription directions unless the
direction text is present verbatim in the cited excerpt. Token overlap does not
prove semantic support; arbitrary synonymy, scope, temporal association and
clinical meaning remain unresolved. Keep answers review-required and do not
represent this as a clinical safety validation.

The provider approval checklist is [docs/provider-privacy-approval.md](provider-privacy-approval.md).
It covers contract, retention, location, subprocessors, de-identification,
consent, clinical governance, egress/logging and incident response. No real
patient data may be transmitted before that review is explicitly completed.
Both `GROQ_CHAT_ENABLED` and `PROVIDER_PRIVACY_APPROVED` remain false by default;
setting a flag alone is not approval.

## Engineering acceptance and clinical deployment status

| Acceptance item | Status |
| --- | --- |
| Patient-scoped Mongo retrieval and consent checks | Implemented; integration-tested with synthetic records |
| External AI disabled by default; mocked adapter | Implemented; no live requests |
| Claim citations and numeric/unit/date/negation/medication safeguards | Implemented with deterministic adversarial tests; no semantic proof |
| 50–100 multilingual synthetic questions; lexical evaluation and requested metrics | Met: 60 questions; current lexical metrics recorded above |
| Actual BGE-M3 download, local load and 1024-dimension generation | **Blocked: optional runtime and model weights absent; actual inference unverified** |
| Vector-only and hybrid actual BGE evaluation | **Blocked by missing model weights** |
| Automated software suites and build | Passed: backend 105 passed, 14 skipped; MongoDB/Celery 14 passed; frontend 6 passed and production build passed; Ruff and `pip check` passed |

Engineering Phase 3 acceptance is therefore **not met**: actual local BGE
inference and vector/hybrid evaluation remain blocked. The owner explicitly
directed a synthetic-only start to Phase 4 dashboards; this narrow Phase 4
increment does not close Phase 3 or authorize real patient processing. Phase 3
acceptance remains outstanding. Production clinical readiness also remains
blocked on provider/privacy approvals, appropriate clinical governance and
independent evaluation. No medical accuracy or deployment readiness is claimed.

### Latest software verification

- Backend suite: **105 passed, 14 skipped** using the project `.venv`; skips
  require explicit integration opt-in.
- Opt-in MongoDB/Celery integration suite: **14 passed** using synthetic data.
- Ruff: **passed**; `pip check`: **passed**.
- Frontend tests: **6 passed**; TypeScript check and Vite production build:
  **passed**.
- Actual BGE smoke command correctly reports unavailable pinned model weights;
  this is an open engineering acceptance blocker, not a passing embedding test.
