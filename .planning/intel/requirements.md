# Requirements (Extracted)

> Summarized requirement groups from `.planning/REQUIREMENTS.md`.
> Full UAT criteria in the main REQUIREMENTS document.

| Group | Count | Key Focus |
|-------|-------|-----------|
| DB Foundation | 9 | Neon, schemas, UUID, TIMESTAMPTZ, Alembic, seed scripts |
| Price/Reference Seed | 7 | Versioned price_books, source metadata, confidence/status, BOQ snapshots |
| BIM Core | 7 | Room-first, project_specs SOT, assumptions table, LOD progression |
| Catalog/Type Catalog | 5 | catalog_entries (kind+JSONB), shared columns, app validation |
| BOQ Snapshotting | 5 | Price freeze at run time, quantity_traces, snapshot JSONB |
| Audit/Legal | 6 | Append-only events, service-layer logging, QR trace, engineer sign-off |
| Validation/Results | 6 | Immutable design_runs, calc_results, validation rules, deterministic engine |
| UI/Workspace | 5 | Object-oriented UX, 4 views, 3-tier RBAC, Type Catalog selector |
| AI Governance | 7 | 4 tiers, rule-based governance, token quotas, AI liability constraints |
| Operational | 8 | RBAC, auth, engineer license, 2FA, PDPA, i18n, error codes, observability |

**Top 10 Critical Requirements:**
1. R-001: Neon PostgreSQL with asyncpg driver
2. R-002: Three schema namespaces: bim, admin, audit
3. R-017: Room as primary BIM unit
4. R-018: project_specs as versioned source of truth
5. R-024: Single catalog_entries table with kind + JSONB
6. R-026: JSONB for catalog ONLY — runtime stays relational
7. R-029: BOQ unit_price_thb snapshotted at run time (authoritative)
8. R-034: audit_events INSERT-only
9. R-040: design_runs immutable (queued→running→completed/failed)
10. R-044: Validation engine is deterministic code (NOT LLM)
