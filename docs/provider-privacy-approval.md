# External AI provider privacy approval checklist

**Local synthetic live testing is activated by owner attestation.** The owner
stated that provider reviews were complete, selected private Windows operation
and explicitly instructed activation. The project-chat declaration dated
17 December 2026 is recorded as the local operator reference for synthetic
Groq and Sarvam testing. Published defaults remain off. The declaration does
not independently verify any checklist item below or approve real patient data.
See `private-live-deployment.md` for the limited activation and live check.

This checklist
is a gate for future owner/legal/privacy/security review; completing a software
checkbox or setting `PROVIDER_PRIVACY_APPROVED=true` does not create approval.
Continue to use synthetic data only. Mocked providers remain the default;
explicitly activated synthetic testing does not approve clinical use.

## Provider and contract

- [ ] Identify exact legal entity, service/model, account and deployment region.
- [ ] Review terms, data processing agreement, confidentiality obligations and
  any required healthcare-specific addendum; confirm applicable India privacy
  and cross-border processing requirements with qualified counsel.
- [ ] Confirm provider and subprocessors cannot train on prompts, outputs or
  uploaded content; document any exception and technical setting.
- [ ] Confirm retention for inference, abuse/security review, support tickets,
  backups and logs; configure the strictest approved retention/zero-retention
  controls where available and verify their scope.
- [ ] Confirm data residency, transfer mechanism, deletion guarantees, breach
  notification, audit rights, encryption and access-control statements.
- [ ] Record the approved purpose, eligible data classes, provider/version,
  region, retention, patient notice/consent text, effective date and renewal/
  revocation route.

## Data and clinical governance

- [ ] Approve a field-level data-flow map for prompt, evidence excerpts,
  responses, citations, request metadata and audit events.
- [ ] Minimize and de-identify fields before any external transfer where feasible;
  document residual re-identification risk. Do not send raw files/images by
  default.
- [ ] Approve a patient-facing notice and explicit, purpose/provider-scoped,
  revocable consent; define what happens to in-flight work on revocation.
- [ ] Obtain clinical safety/governance review of intended use, prohibitions,
  review-required labels, abstention, escalation and adverse-event handling.
- [ ] Validate evidence-grounding on an appropriately governed corpus with
  independent clinical reviewers before any clinical-use claim or reliance.

## Security and operations

- [ ] Threat-model egress, tenant isolation, access grants, prompt injection,
  provider compromise, key exposure, logging and support access.
- [ ] Verify no identifiers/prompts/excerpts are written to application logs,
  traces, analytics, crash reports or third-party monitoring.
- [ ] Verify secrets management, key rotation, egress allowlisting, rate limits,
  request size limits, outage behavior, kill switch and audit review.
- [ ] Test consent expiration/revocation, unauthorized patient access, deletion,
  provider refusal, malformed responses and retries using synthetic data.
- [ ] Obtain written owner approval naming the deployment environment, data
  class, provider/model, purpose and approval date. Keep a rollback owner and
  immediate disable procedure.

On new installations keep `GROQ_CHAT_ENABLED=false` and
`PROVIDER_PRIVACY_APPROVED=false` until the accountable operator explicitly
authorizes the permitted synthetic trial and records its reference. Do not use
identifiable patient records for provider tests or evaluation. Real-data release
requires independent evidence and the applicable privacy/clinical approvals.
