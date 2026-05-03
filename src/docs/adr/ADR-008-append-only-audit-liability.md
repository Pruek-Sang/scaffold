---
title: "ADR-008: Append-Only Audit and Liability Events"
status: accepted
date: 2026-05-02
tags: [adr, audit, liability, append-only, legal]
---

# ADR-008: Append-Only Audit and Liability Events

## Status

Accepted

## Context

SCAFFOLD produces engineering calculations, BOQs, and export documents that may be used for real construction. If data is silently deleted or modified, the system cannot:

- Defend its output in a dispute ("what did the system actually compute?").
- Prove that a particular disclaimer was shown and accepted.
- Reconstruct the state of a project at the time of export.
- Track admin actions that might affect project data.

The existing Supabase audit (ACA Mozart project) showed missing audit trails and risky RLS patterns. SCAFFOLD must start with audit by design.

## Decision

Two append-only tables for governance:

1. **`audit_events`** — tracks all data mutations (INSERT, UPDATE, soft-DELETE) on project-affecting tables. Records `before_json` and `after_json` snapshots.
2. **`liability_events`** — tracks legal touchpoints: disclaimer shown, disclaimer accepted, preliminary warning acknowledged, export with warnings, engineer review required, result status changes.

Both tables are **INSERT-only**. No UPDATE, no DELETE, no TRUNCATE. Application code must never modify or remove rows from these tables.

## Consequences

### Positive

- Complete data lineage for every project mutation.
- Legal defense: can prove what was shown, accepted, and exported.
- Admin actions are traceable to a specific user, IP, and user agent.
- No risk of accidental or malicious data tampering going undetected.

### Negative

- Storage grows with every mutation (acceptable — audit rows are small JSON records).
- Application must write audit events explicitly — no blanket trigger that would cause recursion or performance issues.
- GDPR-style "right to deletion" cannot be fully satisfied for audit records (design choice: we retain for legal protection).

### Neutral

- `audit_events` is NOT a replacement for application-level change tracking (e.g., spec versioning is covered by `project_specs` versions, not audit events). Audit events are for mutations that do not have their own versioning mechanism.
- `liability_events` records are timestamped with `created_at` and linked to `design_run_id` for full traceability.

## Implementation Notes

```sql
audit_events (
    id UUID PK,
    project_id UUID FK,
    actor_user_id UUID,
    event_type TEXT,           -- 'entity_created', 'entity_updated', 'entity_deactivated'
    entity_type TEXT,          -- 'rooms', 'electrical_loads', 'plumbing_fixtures', etc.
    entity_id UUID,
    before_json JSONB,
    after_json JSONB,
    metadata JSONB,            -- {reason, source, context}
    ip_address TEXT,
    user_agent TEXT,
    created_at TIMESTAMPTZ
);

liability_events (
    id UUID PK,
    project_id UUID FK,
    design_run_id UUID FK,     -- nullable (some events happen before a run)
    user_id UUID,
    event_type TEXT,           -- 'disclaimer_shown', 'disclaimer_accepted',
                               -- 'preliminary_warning_shown', 'export_with_warnings',
                               -- 'engineer_review_required', 'result_status_changed'
    disclaimer_version TEXT,
    content_snapshot JSONB,    -- what the user saw
    accepted_at TIMESTAMPTZ,
    ip_address TEXT,
    user_agent TEXT,
    created_at TIMESTAMPTZ
);
```

- DB function `log_audit_event()` for controlled insert.
- DB function `record_liability_event()` for controlled insert.
- Application-level audit logging in service layer, not repository layer (services have context on why a mutation happened).
