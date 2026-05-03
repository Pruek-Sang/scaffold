---
title: "ADR-002: Project Spec Source of Truth — Versioned project_specs"
status: accepted
date: 2026-05-02
tags: [adr, spec, versioning, source-of-truth]
---

# ADR-002: Project Spec Source of Truth — Versioned `project_specs`

## Status

Accepted

## Context

SCAFFOLD accepts user input via multiple modes (Smart Brief, Advanced Spec Import, Schedule Editor, Drawing Builder). These inputs must be compiled into a canonical project specification that is the **single source of truth** for all downstream calculations, exports, and audits.

The concern was: if chat messages or raw prompts become the source of truth, the system cannot reliably version, diff, or audit changes. Previous experience (Mozart) showed that session-based JSONB state was flexible but lacked versioning and traceability.

## Decision

The `project_specs` table is the single source of truth for project specification. Each mutation creates a new version. Chat messages, raw prompts, and intermediate drafts are inputs to the spec compiler — they are **never** authoritative.

**Key rule:** Message ≠ Spec. Prompt ≠ Spec. Draft ≠ Spec. Only `project_specs` is the spec.

## Consequences

### Positive

- Every spec change is versioned and traceable.
- Design runs reference a specific spec version — results are reproducible.
- Audit can reconstruct the exact spec state at any point in time.
- Multiple design runs can be compared against different spec versions.

### Negative

- Slightly more complex write path: every mutation to the project specification must create a new `project_specs` row.
- Need for a `next_project_spec_version()` DB function to auto-increment version.
- LLM-compiled drafts must be confirmed by user before becoming a spec version.

### Neutral

- Spec JSON (HouseSpec) is stored as a full snapshot per version — not a diff. This simplifies reads at the cost of storage (acceptable for lightweight project data).

## Implementation Notes

```sql
-- Core columns
project_specs (
    id UUID PK,
    project_id UUID FK,
    version INT NOT NULL,
    spec_json JSONB NOT NULL,        -- full HouseSpec snapshot
    source_type TEXT,                -- 'brief', 'advanced_import', 'schedule_edit', 'drawing_edit'
    source_message_id UUID,          -- optional link to originating message
    created_by UUID,
    created_at TIMESTAMPTZ
);
```

- Create DB function `next_project_spec_version(project_id)` for safe version increment.
- Generate spec_version by `SELECT COALESCE(MAX(version), 0) + 1 FROM project_specs WHERE project_id = :pid`.
- The `assumptions` and `missing_inputs` tables complement `project_specs` — they track metadata about spec fields, not the spec itself.
