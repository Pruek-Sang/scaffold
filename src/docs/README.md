# docs/ — Architecture Decision Records & Design Docs

## What Goes Here?
- **ADR** (Architecture Decision Records) — Why we chose X over Y
- **API Contracts** — OpenAPI/Swagger specifications
- **Data Models** — Entity-Relationship Diagrams (ERD)
- **Sequence Diagrams** — Complex flows (e.g., auth, payment)
- **Runbooks** — Operational procedures (incident response, deployment)

## Key Agent Governance Docs

- `src/docs/governance/constitution.md` — operational constitution.
- `src/docs/governance/skill.md` — subsystem execution playbook.
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md` — required evidence packet for code/config deliverables.
- `src/docs/governance/FIRST_PASS_DEFINITION_OF_DONE.md` — first-pass quality bar.
- `src/docs/governance/AGENT_DELIVERY_GOVERNANCE.md` — worker to reviewer to Cipher flow.

## Phase 28I Continuation

- [MUJI · Active relay board and checkpoint index](outputs/ACTIVE_RELAY_BOARD.md#muji-relay) · [Implementation plan](outputs/muji-relay/IMPLEMENT_PLAN.md) · [Developer handoff](outputs/muji-relay/HANDOFF.md) · [Review guide](outputs/muji-relay/REVIEW_GUIDE.md)

- [Phase 1–4 Handoff · 2026-12-12](outputs/PHASE28I_PHASE_1_4_HANDOFF_20261212.md)
- [Phase 1–4 Walkthrough and acceptance checks](outputs/PHASE28I_PHASE_1_4_WALKTHROUGH_20261212.md)

## ADR Template
```markdown
# ADR-001: Use PostgreSQL over MongoDB

## Status
Accepted (2026-04-29)

## Context
We need a primary database for the electrical design system...

## Decision
Use PostgreSQL 16 with async SQLAlchemy...

## Consequences
- ✅ ACID compliance for financial calculations
- ✅ JSON support for flexible schema
- ❌ Requires migration management (Alembic)
```

## Current Design Handoffs

- `src/docs/antigravity/DOCUMENT_GEOMETRY_RUNTIME_MODEL_HANDOFF.md` - proposed BIM geometry runtime model for wall/opening/device/roof/site/foundation source data.
