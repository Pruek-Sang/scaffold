---
title: "ADR-001: Primary Database — Neon PostgreSQL"
status: accepted
date: 2026-05-02
tags: [adr, database, neon, postgresql]
---

# ADR-001: Primary Database — Neon PostgreSQL

## Status

Accepted

## Context

SCAFFOLD needs a primary application database for CRUD operations, relational BIM data, versioned specs, catalog, price books, and lightweight vector search. Two options were evaluated:

- **Supabase**: Full platform (Postgres + Auth + Storage + Realtime + Edge Functions + pgvector). Rich feature set but opinionated on auth/storage.
- **Neon**: Serverless Postgres with pgvector. Lightweight, backend-controlled, no lock-in to platform services.

SCAFFOLD's backend is FastAPI-controlled. Auth is handled by FastAPI/Better Auth, not Supabase Auth. File storage goes to R2/S3, not Supabase Storage. Realtime is not required for MVP. The Supabase audit of existing projects (Sigma-Alpha, ACA-Mozart) revealed 14 ERROR-level security findings that would need redesign before reuse.

## Decision

Use **Neon PostgreSQL** as the primary application database. Supabase projects are treated as read-only reference/legacy sources only.

## Consequences

### Positive

- Backend has full control over connection lifecycle, migrations (Alembic), and schema design.
- No lock-in to Supabase auth/storage/realtime — each service is independently replaceable.
- 0.5 GB free tier is sufficient for MVP: catalog (~250 rows), projects (~170 rows each), embeddings (lightweight).
- pgvector is available for lightweight RAG/document chunk search.
- Migration path to self-hosted Postgres is trivial if needed.

### Negative

- Must separately implement auth (FastAPI + JWT) and file storage (R2/S3/MinIO).
- No built-in Realtime — if needed later, add via WebSocket or polling.
- No Supabase dashboard — admin operations require custom admin UI or direct SQL.

### Neutral

- Embeddings + vector index are the primary storage consumer; monitor as document corpus grows.
- If vector search grows beyond 10k chunks, consider dedicated vector DB (e.g., pgvector still fine with HNSW index).

## Implementation Notes

- Database host, port, credentials via `.env` (not hardcoded).
- Use `asyncpg` driver with SQLAlchemy async engine — already wired in `src/backend/app/core/database.py`.
- Migrations via Alembic (`src/database/migrations/`).
- Seed scripts in `src/database/seeds/`.
- Do not store binary files (PDF, DXF, images, IFC) in Neon — store in R2/S3, keep metadata + path in DB.
