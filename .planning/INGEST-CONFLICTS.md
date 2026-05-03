# Ingest Conflicts Report

> Analysis of contradictions found during GSD document ingestion.
> Buckets: BLOCKERS, WARNINGS, INFO.

---

## BLOCKERS (0)

No LOCKED-vs-LOCKED contradictions found. All source documents follow the conflict resolution policy defined in `SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md`:

| Situation | Rule |
|-----------|------|
| v2 contradicts v1 | v2 wins |
| Appendix contradicts v2 main handoff | v2 main handoff wins |
| v2.1 contradicts v2 or Appendix | v2 main handoff wins for architecture |
| DB Handoff contradicts v2 | v2 wins for architecture/UX |
| DB Handoff contradicts ADR | ADR wins |
| Any question not covered | Add to Open Decisions |

All ingested ADRs (ADR-001 through ADR-012) are canonical and consistent with each other and with v2 Handoff.

---

## WARNINGS (2)

### W-001: DB Handoff — Clean Draft Without Formal Review

**Severity:** WARNING
**Source:** `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` header
**Detail:** The DB Handoff is explicitly marked "CLEAN DRAFT — FORMAL REVIEW BYPASSED". While the content is internally coherent and consistent with ADRs, the review bypass means:
- DB decision matrix items (D01–D14) should be treated as recommendations, not final decisions
- `source_table` allow-list mechanism (Issue 1 in Phase B Brief) still unresolved
- Geometry strategy alternatives (Issue U01) documented but not resolved
- No SQL from this document has been validated against a running database

**Action:** During Phase 1 SQL discussion, explicitly confirm each DB Handoff recommendation before implementing.

### W-002: Excluded Duplicate v2 Edit File

**Severity:** WARNING
**Source:** Manifest excluded file: `SCAFFOLD_BIM_NATIVE_HANDOFF_v2  edit .md`
**Detail:** A working copy of `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` exists with identical content but a different filename (space before "edit"). It is excluded from ingestion per SOURCE_OF_TRUTH.md §"DO NOT USE as Source of Truth". This file should not be deleted unless the project owner explicitly requests it — it may be the engineer's working copy.

**Action:** No action required. Continue using canonical `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md`.

---

## INFO (0)

No informational notes.
