---
title: "ADR-010: UUID Strategy — v4 with gen_random_uuid()"
status: accepted
date: 2026-05-02
tags: [adr, uuid, primary-key, identity]
---

# ADR-010: UUID Strategy — v4 with `gen_random_uuid()`

## Status

Accepted

## Context

SCAFFOLD requires primary keys that are:

- Globally unique across distributed systems (backend workers, future Go gateway, AutoCAD plugin, export services).
- Safe for client-side generation (AutoCAD plugin may create drawing objects offline).
- Not sequential (avoid enumeration attacks on project/spec IDs).
- Compatible with PostgreSQL UUID type.

Options considered:

| Option | Pros | Cons |
|--------|------|------|
| `SERIAL` (auto-increment int) | Simple, small (4 bytes), fast | Sequential, guessable, not distributed-safe |
| `BIGSERIAL` (auto-increment bigint) | Simple, larger range | Same sequential/guessability issues |
| UUID v4 (random) | Globally unique, not guessable, distributed-safe | 16 bytes, no natural sort order |
| UUID v7 (time-ordered) | Sortable by creation time, globally unique | PostgreSQL < 17 has no built-in v7 generator; requires extension or app-level generation |
| ULID / Snowflake | Sortable, compact | Non-standard, requires library dependency |

## Decision

Use **UUID v4** generated via PostgreSQL built-in `gen_random_uuid()` as the default PRIMARY KEY for all tables. This is consistent, secure, and requires no extensions beyond `pgcrypto` (which provides `gen_random_uuid()` as a wrapper).

Key details:

- Default expression: `id UUID PRIMARY KEY DEFAULT gen_random_uuid()`
- All FK columns use `UUID` type (not TEXT).
- No SERIAL or BIGSERIAL for primary keys.

## Consequences

### Positive

- `gen_random_uuid()` is built-in PostgreSQL — no extension required since PG 13+ (it's in core `pgcrypto` or direct `gen_random_uuid()` in PG 13+).
- Safe for client-side generation if needed (AutoCAD plugin can generate v4 UUIDs).
- Not sequentially guessable — a user cannot enumerate projects by incrementing IDs.
- Consistent type across all tables — simplifies ORM mapping.

### Negative

- 16 bytes per PK/FK vs. 4/8 bytes for SERIAL/BIGSERIAL — storage difference is negligible at MVP scale (~170 rows per project, ~250 catalog rows).
- No natural ordering — cannot sort by PK to get creation order (use `created_at` column instead).
- Index performance is slightly worse than sequential integers due to random insert distribution (acceptable at MVP volumes; see mitigation below).

### Neutral

- UUID v7 may become the standard in future PostgreSQL versions. If PG adds native v7 support, SCAFFOLD can adopt it for new tables. Existing v4 PKs remain valid — no migration needed.
- Use `created_at` for ordering, not PK.

## Implementation Notes

```sql
-- Standard PK pattern for all tables
id UUID PRIMARY KEY DEFAULT gen_random_uuid()

-- FK pattern
project_id UUID REFERENCES bim.projects(id) ON DELETE CASCADE
```

- For JSON serialization, UUIDs are sent as strings (standard JSON UUID representation).
- Python SQLAlchemy: `from sqlalchemy.dialects.postgresql import UUID` — define column as `Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)`.
- Index mitigation: use `FILLFACTOR = 90` on tables with high insert rates to reduce page splits. At MVP scale this is unnecessary.
