# PDPA Compliance Checklist

Status: framework only. This checklist documents the Level 3 compliance surface
for future implementation and must not be treated as proof of legal compliance.

## Scope

- Thailand Personal Data Protection Act, B.E. 2562 (2019).
- SCAFFOLD user accounts, project data, generated documents, live-test evidence,
  RAG corpora, logs, and review packets.
- Legal review, DPO appointment, and policy publication are outside automated
  test authority.

## Current Technical Guardrails

- No production-like live test URL without explicit override.
- Throwaway email domains required for live test accounts.
- RAG corpus boundary tests must reject runtime user data and evidence folders.
- Review packets must redact secrets and list unverified items.

## Future Endpoint Coverage

- User data export endpoint.
- User deletion or erasure request endpoint.
- Consent versioning readback endpoint.
- Test-account teardown endpoint with non-production guard.
- Evidence retention prune endpoint or job.

## Future Compliance Tests

- User can export own data and cannot export another user's data.
- Soft delete and hard delete workflow preserve audit requirements.
- Consent records are versioned and immutable after acceptance.
- PII is not sent to third-party logs or model providers without approved basis.
- Breach simulation produces incident evidence without exposing secrets.

## Required Human Governance

- DPO designated.
- Privacy policy and terms of service published in Thai and English.
- Data processing agreement available for business customers.
- Cross-border transfer review completed when external processors are used.
- Quarterly PDPA compliance review scheduled.
