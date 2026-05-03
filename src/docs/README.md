# docs/ — Architecture Decision Records & Design Docs

## What Goes Here?
- **ADR** (Architecture Decision Records) — Why we chose X over Y
- **API Contracts** — OpenAPI/Swagger specifications
- **Data Models** — Entity-Relationship Diagrams (ERD)
- **Sequence Diagrams** — Complex flows (e.g., auth, payment)
- **Runbooks** — Operational procedures (incident response, deployment)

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
