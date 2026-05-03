# Constraints (Extracted)

> Technical and domain constraints derived from source docs.

## Technical Constraints

| ID | Constraint | Source | Impact |
|----|-----------|--------|--------|
| C-001 | No JSON blob for BIM core runtime data | ADR-012 | Runtime must be fully relational per discipline |
| C-002 | No LLM authority for pass/fail on compliance | v2 Handoff C.3 | Validation engine is deterministic code |
| C-003 | No LLM output for final engineering numbers | v2 Handoff C.3 | Python calculators only |
| C-004 | All AI edits must pass Governance Layer | v2 Handoff Part F | Tier 4 pre-validates every operation |
| C-005 | Chat messages are NOT source of truth | ADR-002 | project_specs is the canonical SOT |
| C-006 | Design runs are immutable — no UPDATE after completion | ADR-005 | New row per calculation |
| C-007 | Audit tables are INSERT-only (no DELETE/UPDATE/TRUNCATE) | ADR-008 | Legal/liability requirement |
| C-008 | BOQ prices frozen at run time — never updated retroactively | ADR-006 | price_snapshot is authoritative, not FK |
| C-009 | Binary files (PDF, DXF, images) stored in R2/S3, not DB | ADR-001 | File metadata only in DB |
| C-010 | No hardcoded secrets — all via .env | AGENTS.md | Security requirement |
| C-011 | JSONB for catalog reference data ONLY | ADR-012 | Runtime data must not use JSONB |

## Domain Constraints

| ID | Constraint | Source | Impact |
|----|-----------|--------|--------|
| C-101 | Thai residential only, ≤3 floors | v1 D8 | Niche focus |
| C-102 | 4 disciplines only: Arch, Elec, San, Civil | v2 Handoff | No HVAC in MVP |
| C-103 | Building ≤3 floors | v1 D8 | Structural scope |
| C-104 | Thai engineering standards (วสท., มอก., มยผ.) | v2 Appendix B | RAG content must be Thai standards |
| C-105 | Engineer sign-off transfers liability | v2.1 N.2 | Liability event required per sign-off |
| C-106 | Document exports need watermark + QR + PRELIMINARY label | v2 Appendix E.5 | Legal requirement |
| C-107 | Audit log retention: 5–10 years (legal requirement) | v2.1 H.5 | Storage and retention policy |

## Operational Constraints

| ID | Constraint | Source | Impact |
|----|-----------|--------|--------|
| C-201 | Auth: custom JWT RS256, NOT Supabase Auth | ADR-001 | Must implement JWT infrastructure |
| C-202 | Engineer license verification required | v2.1 I.3 | admin.engineer_licenses table needed |
| C-203 | PDPA-sensitive data (name, email, license) requires consent tracking | v2.1 N.1 | admin.user_consents table |
| C-204 | i18n architecture framed from Wave 1 (Thai-first) | v2.1 L.1 | react-i18next from day 1 |
| C-205 | DR plan deferred until production users exist | v2.1 H.1 | No DR infra until activation triggers met |
