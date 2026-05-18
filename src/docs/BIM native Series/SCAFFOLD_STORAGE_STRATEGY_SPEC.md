# SCAFFOLD Storage Strategy Specification

> **File:** `SCAFFOLD_STORAGE_STRATEGY_SPEC.md`
> **Purpose:** Define database, object store, CDN, backup, and data residency strategy
> **Companion to:** `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` (backend) + `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` (schema details) + all other service specs
> **Audience:** Backend engineers, infrastructure engineers, DBAs
> **Version:** 1.0 (2026-05)

---

## Table of Contents

```
0. How to Read
1. Storage Philosophy (5 principles)
2. Storage Layers Overview
3. Primary Database (PostgreSQL)
4. Cache Layer (Redis)
5. Object Storage (S3-Compatible)
6. CDN Strategy
7. Search & Vector Storage
8. Time-Series Storage
9. Data Residency & Compliance
10. Encryption Strategy
11. Backup & Restore
12. Data Lifecycle & Tiering
13. Migration Strategy
14. Capacity Planning
15. Cost Model
16. Versioning
```

---

## 0. How to Read

This document defines **where data lives** and **how it moves** in SCAFFOLD. Every service consults this for storage decisions.

Reading paths:
- New service implementer: Sections 1-3, 5
- DBA: Sections 3, 11
- Infra engineer: Sections 6, 10, 12
- Compliance: Sections 9, 10, 11

---

## 1. Storage Philosophy

### 1.1 Five Principles

#### Principle 1: One source of truth per data class

```
BIM model state:    PostgreSQL    (transactional)
Generated files:    S3            (immutable)
Cache:              Redis         (ephemeral)
Audit log:          PostgreSQL    (append-only, partitioned)
Telemetry:          Time-series   (separate)
Search indexes:     Derived       (rebuildable)
```

No data class lives in two places authoritatively. Derived data is always rebuildable.

#### Principle 2: Encryption everywhere

```
At rest:     All storage encrypted (LUKS, KMS, etc.)
In transit:  TLS 1.3 only
In memory:   No special protection; protected by VM boundary
Backups:     Same encryption as primary
```

#### Principle 3: Audit log is immutable

The audit log is append-only. No updates, no deletes. Ever.

```
INSERT permitted
UPDATE → BLOCKED (DB constraint)
DELETE → BLOCKED (DB constraint)
Schema migration that touches audit: REQUIRES legal review
```

#### Principle 4: Data residency = Thailand by default

```
Default:  Thailand (Bangkok region)
Override: Customer-specific deployment to other regions
LLM transit:  Per agreement, may transit international
              (with PII redaction)
Backups:  Same residency as primary
```

#### Principle 5: Recovery > Speed

```
Optimize for:
✓ RPO < 1 hour
✓ RTO < 4 hours
✓ Data loss = unacceptable
✓ Audit integrity = mandatory

Sometimes accept slower writes for durability.
```

---

## 2. Storage Layers Overview

### 2.1 Layer Map

```
┌──────────────────────────────────────────────────────────────┐
│                      APPLICATION LAYER                       │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│    ┌─────────────┐   ┌──────────────┐   ┌─────────────┐    │
│    │  Frontend   │   │ AI Service   │   │  Workers    │    │
│    └──────┬──────┘   └──────┬───────┘   └──────┬──────┘    │
│           │                 │                  │           │
└───────────┼─────────────────┼──────────────────┼───────────┘
            │                 │                  │
┌───────────┼─────────────────┼──────────────────┼───────────┐
│           │     CACHE LAYER (Redis)            │           │
│           ▼                 ▼                  ▼           │
│    ┌─────────────────────────────────────────────────┐    │
│    │  Session • Memo • Pub/Sub • Queue • Locks       │    │
│    └─────────────────────────────────────────────────┘    │
└────────────────────────────────────────────────────────────┘
            │                 │                  │
┌───────────┼─────────────────┼──────────────────┼───────────┐
│           │     PRIMARY DB (PostgreSQL)        │           │
│           ▼                 ▼                  ▼           │
│    ┌─────────────────────────────────────────────────┐    │
│    │  BIM models • Audit • Users • Catalog • Convs   │    │
│    └─────────────────────────────────────────────────┘    │
│         │ Logical replication                              │
│         ▼                                                  │
│    ┌───────────┐  ┌───────────┐                            │
│    │  Replica  │  │  Replica  │ (read-only)                │
│    └───────────┘  └───────────┘                            │
└────────────────────────────────────────────────────────────┘
            │                 │                  │
┌───────────┼─────────────────┼──────────────────┼───────────┐
│           │     OBJECT STORE (S3-compatible)   │           │
│           ▼                 ▼                  ▼           │
│    ┌─────────────────────────────────────────────────┐    │
│    │  PDFs • XLSX • DXF • Images • Backups            │    │
│    └─────────────────────────────────────────────────┘    │
│         │                                                  │
│         ▼ Cross-region replication                         │
│    ┌───────────┐                                           │
│    │  Backup   │                                           │
│    │  Region   │                                           │
│    └───────────┘                                           │
└────────────────────────────────────────────────────────────┘
            │                 │                  │
┌───────────┼─────────────────┼──────────────────┼───────────┐
│           │     CDN (Cloudflare)               │           │
│           ▼                 ▼                  ▼           │
│    ┌─────────────────────────────────────────────────┐    │
│    │  Frontend assets • Public docs • Public catalog │    │
│    └─────────────────────────────────────────────────┘    │
└────────────────────────────────────────────────────────────┘
            │                 │                  │
┌───────────┼─────────────────┼──────────────────┼───────────┐
│           │  VECTOR DB (RAG)                   │           │
│           ▼                 ▼                  ▼           │
│    ┌─────────────────────────────────────────────────┐    │
│    │  Formula embeddings • Standards • Catalog       │    │
│    └─────────────────────────────────────────────────┘    │
└────────────────────────────────────────────────────────────┘
```

### 2.2 Per-Data-Class Mapping

| Data Class | Primary Store | Cache | Backup | TTL |
|---|---|---|---|---|
| BIM model state | PostgreSQL | Redis | Cross-region | Forever |
| Audit log | PostgreSQL (partitioned) | — | Cross-region + cold tier | 7 years |
| User profile | PostgreSQL | Redis (15 min) | Cross-region | Forever |
| Engineer profile | PostgreSQL | Redis (15 min) | Cross-region | Forever |
| Generated docs | S3 | CDN | Cross-region | Versioned |
| Templates | Git + S3 | In-process | Git history | Forever |
| Catalog (type) | PostgreSQL | Redis (1h) | Cross-region | Forever |
| Conversations | PostgreSQL + Redis | Redis | Cross-region | Forever (project lifetime) |
| Calc cache | Redis L1 + L2 | — | — | 24h - forever |
| Validation cache | Redis | — | — | Until model change |
| Vector embeddings | Vector DB | — | Snapshot to S3 | Rebuildable |
| Session tokens | Redis | — | — | 1 hour |
| Refresh tokens | PostgreSQL | — | Cross-region | 30 days |
| Telemetry | Time-series DB | — | Cold tier | 90 days |
| Logs | Log aggregator | — | Cold tier | 90 days hot, 7y cold |

---

## 3. Primary Database (PostgreSQL)

### 3.1 Choice: PostgreSQL 16+

```
Considered:
- PostgreSQL: rich types, JSONB, partitioning, mature  ← CHOSEN
- MySQL: weaker JSON, less suited to complex queries
- CockroachDB: distributed-first, expensive at our scale
- MongoDB: BIM model fits relational+JSONB better
```

Extensions used:
- `postgis` — spatial data (object geometry)
- `pgvector` — embeddings (alternative to standalone vector DB)
- `pg_partman` — automated partition management
- `pgaudit` — fine-grained audit logging
- `pg_stat_statements` — query analysis

### 3.2 Topology

```
┌──────────────┐
│   Primary    │  (write-receiver)
│  (Bangkok)   │
└──────┬───────┘
       │ logical replication
       ├──────────────┬──────────────┐
       ▼              ▼              ▼
   ┌──────────┐  ┌──────────┐  ┌──────────┐
   │ Replica1 │  │ Replica2 │  │ Replica3 │  (read-only)
   └──────────┘  └──────────┘  └──────────┘
       │              │              │
       └──────────────┴──────────────┘
           Read traffic (load-balanced)
       
   ┌──────────────┐
   │ DR Standby   │  (different region)
   │  (Singapore) │
   └──────────────┘
       Promoted on regional failure
```

### 3.3 Sizing

```
Initial (Phase 1):
   Primary:  4 vCPU, 16 GB RAM, 500 GB SSD
   Replicas: 2 × (4 vCPU, 16 GB RAM, 500 GB SSD)
   DR:       4 vCPU, 16 GB RAM, 500 GB SSD
   
Growth target (Year 1):
   1000 projects × 5 MB avg = 5 GB models
   100K calc audit/day × 365 = ~50 GB
   10K conversations × 50 KB = 500 MB
   
   Total: ~100 GB working set
   Headroom: 5×
   
Year 2+:
   Vertical scale first (32 vCPU, 128 GB RAM)
   Read replicas: add as needed
   Sharding: only if exceeding single-primary limits
```

### 3.4 Schema Organization

(Per `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` for full schema)

```
Top-level schemas:
- public:         user-facing tables
- audit:          append-only audit log
- catalog:        type catalog (read-heavy)
- ai:             conversation history (heavy churn)
- ops:            internal metadata (jobs, etc.)
- migrations:     schema version tracking
```

### 3.5 Partitioning

Large tables partition by month:

```sql
-- audit log partitioned by month
CREATE TABLE audit.events (
    id UUID PRIMARY KEY,
    timestamp TIMESTAMPTZ NOT NULL,
    project_id UUID,
    ...
) PARTITION BY RANGE (timestamp);

CREATE TABLE audit.events_2026_05 PARTITION OF audit.events
    FOR VALUES FROM ('2026-05-01') TO ('2026-06-01');

-- Auto-managed by pg_partman
SELECT partman.create_parent(
    p_parent_table => 'audit.events',
    p_control => 'timestamp',
    p_type => 'range',
    p_interval => 'monthly',
    p_premake => 3  -- create 3 future partitions
);
```

Calc audit, validation log, conversation_messages — all partitioned monthly.

### 3.6 Indexing Strategy

```sql
-- BIM objects
CREATE INDEX idx_objects_project ON public.bim_objects(project_id);
CREATE INDEX idx_objects_kind ON public.bim_objects(kind);
CREATE INDEX idx_objects_geom ON public.bim_objects USING GIST(geometry);
CREATE INDEX idx_objects_modified ON public.bim_objects(updated_at);

-- Audit
CREATE INDEX idx_audit_project_time ON audit.events(project_id, timestamp DESC);
CREATE INDEX idx_audit_run ON audit.events(run_id);
CREATE INDEX idx_audit_actor ON audit.events(actor_id, timestamp DESC);

-- Conversations
CREATE INDEX idx_conv_project ON ai.conversations(project_id);
CREATE INDEX idx_conv_user ON ai.conversations(user_id);
CREATE INDEX idx_conv_messages_conv ON ai.messages(conversation_id, timestamp);

-- Catalog
CREATE INDEX idx_catalog_kind ON catalog.entries(kind);
CREATE INDEX idx_catalog_code ON catalog.entries(code);
CREATE INDEX idx_catalog_search ON catalog.entries USING GIN(to_tsvector('thai', description));
```

### 3.7 Connection Pooling

```
PgBouncer in transaction mode:
   Pool size: 100 per replica
   Max client connections: 1000
   Server connections: 100
   Reserve pool: 10

Connection timeout: 30s
Statement timeout: 30s (default), 5min for migrations
```

### 3.8 Logical Replication

```
Publication on primary:
CREATE PUBLICATION scaffold_main FOR ALL TABLES;

Subscription on replicas:
CREATE SUBSCRIPTION scaffold_sub
   CONNECTION 'host=primary ...'
   PUBLICATION scaffold_main;

Replication lag target: < 100 ms
Alert if lag > 5 s
```

### 3.9 Vacuum & Maintenance

```sql
-- Aggressive autovacuum on hot tables
ALTER TABLE audit.events SET (
    autovacuum_vacuum_scale_factor = 0.01,
    autovacuum_analyze_scale_factor = 0.005
);

-- Manual vacuum schedule (weekend nights)
VACUUM (ANALYZE, VERBOSE) audit.events;
```

### 3.10 Schema Migrations

```
Tool: Alembic (Python) or sqitch (lang-agnostic)
Process:
1. PR with migration SQL
2. Tested in staging
3. Deployed during low-traffic window
4. Migrations are idempotent + reversible
5. NEVER modify audit schema without legal review
```

---

## 4. Cache Layer (Redis)

### 4.1 Choice: Redis 7+

```
Considered:
- Redis:    versatile (cache + queue + pub/sub + lock)  ← CHOSEN
- Memcached: cache-only, simpler but less features
- DragonflyDB: Redis-compatible, faster (consider Phase 2)
```

### 4.2 Topology

```
┌─────────────────────────────────────┐
│        Redis Cluster (3 nodes)      │
│  ┌──────┐  ┌──────┐  ┌──────┐      │
│  │Node 1│  │Node 2│  │Node 3│      │
│  │master│  │master│  │master│      │
│  └──┬───┘  └──┬───┘  └──┬───┘      │
│     ↓         ↓         ↓           │
│  ┌──────┐  ┌──────┐  ┌──────┐      │
│  │ rep1 │  │ rep2 │  │ rep3 │      │
│  └──────┘  └──────┘  └──────┘      │
└─────────────────────────────────────┘

Hash slots distributed across masters
Replicas: failover only (not read-from)
```

### 4.3 Use Cases & Key Patterns

```
Session tokens:
  Key: session:{token_hash}
  Value: user data (JSON)
  TTL: 1 hour
  
Calc memo cache:
  Key: calc:{formula_id}:{version}:{input_hash}
  Value: result (JSON)
  TTL: 24 hours (configurable per formula)
  
Conversation state:
  Key: conv:{conversation_id}
  Value: conversation JSON
  TTL: 24 hours after last activity
  
Distributed locks:
  Key: lock:{resource_id}
  TTL: 30 seconds (auto-release)
  
WebSocket pub/sub:
  Channel: project:{project_id}:events
  Channel: user:{user_id}:notifications
  
Rate limiting:
  Key: rate:{user_id}:{window}
  Counter; TTL = window duration
```

### 4.4 Sizing

```
Phase 1:
   Memory: 4 GB per node
   Total cluster: 12 GB usable
   
Phase 2 (10× usage):
   Memory: 16 GB per node
   Or add more nodes
```

### 4.5 Eviction Policy

```
maxmemory-policy: allkeys-lru
   When full: evict least-recently-used

Per-key TTL respected; LRU only kicks in if no TTL.
```

### 4.6 Persistence

```
RDB snapshots: every 5 minutes
AOF: enabled, fsync every second

Why both:
- RDB for fast restart (small file)
- AOF for minimal data loss (~1s window)
```

### 4.7 Failure Handling

```
Master failure:
   Sentinel detects → promotes replica
   Detection time: ~15s
   Promotion time: ~10s
   Total failover: ~25s

Client behavior:
   Redis client uses Sentinel for discovery
   Retries on new master
   Connection pool refreshes
```

---

## 5. Object Storage (S3-Compatible)

### 5.1 Choice: S3 API

```
Considered:
- AWS S3:        most mature
- GCS:           equivalent
- Azure Blob:    equivalent
- MinIO:         self-hosted alternative
- Cloudflare R2: no egress fees, good for CDN

DECISION_PENDING: Provider chosen by tech-stack team.
Doc assumes S3-compatible API.
```

### 5.2 Bucket Structure

```
scaffold-documents/                        # Generated documents
  projects/
    {project_id}/
      runs/
        {run_id}/
          arch/
            floor_plans_v3_r009.pdf
            door_schedule_v3_r009.xlsx
          elec/
            sld_v3_r009.pdf
            ...
          packages/
            owner_v3_r009.zip
            engineer_v3_r009.zip
            contractor_v3_r009.zip

scaffold-uploads/                          # User uploads
  projects/
    {project_id}/
      site_photos/
      reference_documents/
      ifc_imports/

scaffold-assets/                           # Static assets
  fonts/
  block_libraries/
  templates/

scaffold-backups/                          # DB + audit backups
  postgres/
    daily/
      2026-05-12_full.dump.zst
    wal/
      000000010000004700000ABC

scaffold-audit-cold/                       # Cold audit archive
  year=2024/
  year=2025/
  year=2026/
    month=05/
      events_part_001.parquet
```

### 5.3 Object Lifecycle

```yaml
# Lifecycle rules
rules:
  - id: docs_to_glacier
    prefix: projects/*/runs/*/
    transitions:
      - days: 90
        storage_class: STANDARD_IA
      - days: 365
        storage_class: GLACIER
    expiration:
      days: 2555  # 7 years (audit retention)
  
  - id: uploads_to_glacier
    prefix: scaffold-uploads/
    transitions:
      - days: 30
        storage_class: STANDARD_IA
      - days: 180
        storage_class: GLACIER
    expiration:
      days: 2555
  
  - id: backups_lifecycle
    prefix: scaffold-backups/postgres/daily/
    transitions:
      - days: 7
        storage_class: STANDARD_IA
      - days: 30
        storage_class: GLACIER
    expiration:
      days: 365
  
  - id: backups_wal
    prefix: scaffold-backups/postgres/wal/
    expiration:
      days: 14  # PITR window
```

### 5.4 Object Versioning

```
scaffold-documents:    versioning enabled (recover from accidental delete)
scaffold-uploads:      versioning enabled
scaffold-assets:       versioning enabled (template rollback)
scaffold-backups:      versioning disabled (timestamped names)
scaffold-audit-cold:   versioning disabled (append-only)
```

### 5.5 Object Encryption

```
Server-side encryption: SSE-KMS
KMS keys:
- Customer-managed per environment
- Rotation: yearly
- Key per bucket (separates blast radius)
```

### 5.6 Presigned URLs

```
Document downloads → presigned URLs (1 hour expiry)
Direct upload from frontend → presigned PUT URL (15 min)
Public assets → CDN (not presigned)

URL signing handled by API gateway, not direct from frontend.
```

### 5.7 Cross-Region Replication

```
Primary region: ap-southeast-1 (Singapore — proxy for Bangkok)
DR region: ap-southeast-2 (Sydney) or other

Buckets replicated:
✓ scaffold-documents
✓ scaffold-uploads
✓ scaffold-backups
✓ scaffold-audit-cold
✗ scaffold-assets (immutable, re-deployable)
```

---

## 6. CDN Strategy

### 6.1 Choice: Cloudflare

```
Why Cloudflare:
- Global edge presence (Bangkok PoP available)
- DDoS protection
- TLS termination
- R2 integration option
- Worker scripts at edge
```

### 6.2 What's Behind CDN

```
Always cached:
- Frontend assets (JS/CSS/images)         ← cache 1 year, hash-keyed
- Public marketing site
- Public type catalog browser
- Static documentation

Authenticated, short cache:
- Document downloads                       ← signed URL, no CDN
- API responses                            ← bypass CDN

NEVER cached:
- BIM model data
- User session data
- WebSocket connections
```

### 6.3 Cache-Control Headers

```
# Frontend assets (hash-keyed)
Cache-Control: public, max-age=31536000, immutable

# index.html (must revalidate)
Cache-Control: public, max-age=0, must-revalidate

# Public catalog
Cache-Control: public, max-age=3600

# API responses
Cache-Control: no-store

# Documents (signed URLs)
Cache-Control: private, max-age=3600
```

### 6.4 CDN Edge Workers

For some operations, use edge logic:

```javascript
// Cloudflare Worker
addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  
  // Redirect old URLs
  if (url.pathname.startsWith("/v0/")) {
    return Response.redirect(url.pathname.replace("/v0/", "/v1/"), 301);
  }
  
  // Geo-routing
  const country = event.request.cf.country;
  if (country === "TH") {
    return fetch(`https://thailand-origin.scaffold.app${url.pathname}`);
  }
  
  return fetch(event.request);
});
```

### 6.5 CDN Purging

```
Trigger purge on:
- Frontend deploy (purge all)
- Catalog update (purge /catalog/*)
- Template update (purge nothing — templates server-side only)

Purge API:
POST https://api.cloudflare.com/.../purge_cache
```

---

## 7. Search & Vector Storage

### 7.1 Search Choices

```
Full-text search:
- PostgreSQL FTS (built-in, sufficient for v1)  ← CHOSEN
- Elasticsearch (overkill, expensive)
- Meilisearch (consider Phase 2)
```

### 7.2 Vector Storage

```
Vector DB choices:
- pgvector (PostgreSQL extension)   ← CHOSEN (consolidates ops)
- Pinecone (managed, fast)
- Qdrant (open source, self-hosted)
- Weaviate (rich features)

pgvector advantage:
- No separate service
- Joins with relational data
- Transactional consistency

pgvector limitation:
- Performance at huge scale (> 10M vectors)
- For Phase 1 (~100K vectors), excellent
```

### 7.3 Vector Storage Schema

```sql
CREATE EXTENSION pgvector;

CREATE TABLE rag.embeddings (
    id UUID PRIMARY KEY,
    source_type TEXT NOT NULL,  -- 'formula', 'standard', 'catalog'
    source_id TEXT NOT NULL,
    chunk_index INT NOT NULL,
    content TEXT NOT NULL,
    embedding vector(1024) NOT NULL,  -- dimension per model
    metadata JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX ON rag.embeddings 
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX ON rag.embeddings (source_type, source_id);
```

### 7.4 Vector Maintenance

```
Re-index when:
- Embedding model changes
- Source documents updated significantly

Operation:
1. Build new index in parallel column
2. Validate query quality
3. Atomic swap
4. Drop old column

Snapshot to S3 before/after for rollback.
```

---

## 8. Time-Series Storage

### 8.1 What's Time-Series

```
Metrics:
- ai.requests.total
- ai.tokens.cost_usd
- calc.executions.per_second
- doc.generations.duration_ms
- ...

Application traces (OpenTelemetry):
- request spans
- DB query traces
- LLM call traces
```

### 8.2 Storage Choice

```
Metrics:
- Prometheus (self-hosted) + Thanos (long-term)
- Or: Datadog / Grafana Cloud / etc.
- DECISION_PENDING (tech-stack team)

Traces:
- Jaeger / Tempo / managed equivalent
```

### 8.3 Retention

```
Metrics:
- Hot (full resolution): 14 days
- Warm (5-min aggregates): 90 days
- Cold (1-hour aggregates): 1 year

Traces:
- Hot: 7 days
- Cold: 30 days (sampled)
```

---

## 9. Data Residency & Compliance

### 9.1 Default Residency

```
All persistent data: Bangkok / Singapore (proximate to Thailand)
Backup secondary:    Different region for DR
Cross-region replication: Async, encrypted

Egress for compute:
- API requests: Thailand only (default)
- LLM calls: per provider agreement
- Telemetry: aggregated only
```

### 9.2 PII Boundaries

```
Personal data (under PDPA):
- Email addresses
- Phone numbers
- Names
- License numbers
- Project addresses (linked to person)
- Conversation history (Owner/Engineer identity)

Stored:
- In: Thailand region only
- Encrypted: at rest + in transit
- Access logged: every read/write
- Retention: per legal requirement (audit purposes 7y)

Never stored:
- Passwords (only bcrypt hashes)
- Payment data (delegated to payment provider)
- Government IDs (citizen ID, passport — never collected)
```

### 9.3 Cross-Border Transfer

```
Allowed:
- Anonymized metrics → SaaS monitoring (no PII)
- LLM API calls → AI provider (with PII redaction)
- CDN delivery of public assets (any region)

Not allowed:
- Raw BIM model data → outside Thailand
- Audit logs → outside Thailand
- User profiles → outside Thailand
- Conversation history → outside Thailand (unless redacted)
```

### 9.4 Data Subject Rights

```
Right to access:
- User can download all their data via /v1/me/export
- Returns ZIP with: profile, projects, conversations, audit relevant to user
- Delivery: 7-day SLA

Right to deletion:
- Soft delete: 90 days (recoverable)
- Hard delete: after 90 days
- Audit log retained (legal requirement; user PII redacted from public fields)

Right to rectification:
- User edits profile directly
- Engineer license correction via support ticket
```

---

## 10. Encryption Strategy

### 10.1 At Rest

```
PostgreSQL:
- LUKS volume encryption on EBS/persistent disk
- Transparent Data Encryption (TDE) via pgcrypto on sensitive columns

Redis:
- TLS-encrypted disk (cluster nodes)
- AOF/RDB encrypted

S3:
- SSE-KMS (Server-Side Encryption with KMS keys)
- Per-bucket KMS keys (separate blast radius)

Backups:
- Same encryption as primary
- Backup-specific KMS keys (separate access control)
```

### 10.2 In Transit

```
External:
- TLS 1.3 only (TLS 1.2 minimum for older clients)
- Strong cipher suites only
- HSTS enforced
- Certificate via Let's Encrypt / Cloudflare

Internal:
- mTLS between services (Istio / Consul Connect)
- VPC-internal traffic encrypted
- Database connections: SSL required
```

### 10.3 Key Management

```
KMS provider:
- AWS KMS / GCP KMS / equivalent
- Per-environment keys (dev/staging/prod)
- Per-service keys (audit/documents/etc.)

Rotation:
- Master keys: yearly
- Service keys: yearly
- Backup keys: every 5 years (preserves restore capability)

Access:
- IAM-based, principle of least privilege
- Audit log for every key operation
- Break-glass: 2-person approval
```

### 10.4 Encrypted Columns

Specific PII fields encrypted at column level:

```sql
-- Email encrypted with pgcrypto
CREATE TABLE users (
    id UUID PRIMARY KEY,
    email_encrypted BYTEA NOT NULL,  -- pgcrypto pgp_sym_encrypt
    email_hash TEXT NOT NULL,         -- for lookups (HMAC-SHA256)
    name TEXT NOT NULL,
    ...
);

CREATE INDEX idx_users_email_hash ON users(email_hash);
```

Allows lookup without decryption.

---

## 11. Backup & Restore

### 11.1 PostgreSQL Backups

```
Strategy: Continuous Archiving + Daily Full

Daily full backup:
- pg_basebackup via barman or pg_back
- Time: 02:00 Bangkok local (low traffic)
- Storage: scaffold-backups bucket
- Compression: zstd
- Encryption: KMS
- Retention: 30 days online, 1 year cold

Continuous WAL:
- archive_command ships every WAL file to S3
- PITR (Point-in-Time Recovery) window: 14 days
- WAL retained: 14 days
```

### 11.2 Backup Verification

```
Daily:
- Restore latest full to test instance
- Run integrity check (pg_dump --section=pre-data)
- Spot-check critical tables (audit count matches)
- Alert if mismatch

Weekly:
- Full restore drill (timed)
- Measure RTO

Monthly:
- Cross-region restore drill
- Document recovery procedure
```

### 11.3 Redis Backup

```
Snapshots:
- RDB snapshot every 5 minutes
- AOF every 1 second
- Shipped to S3 daily

Recovery:
- New cluster: restore latest RDB
- Replay AOF for delta
- Connection pool refreshes
```

### 11.4 S3 Backup

```
S3 versioning enabled = built-in backup
Cross-region replication = geographic redundancy
Lifecycle policies = retention enforced

If accidentally deleted:
- Restore via version history (within retention)
- Or restore from cross-region replica
```

### 11.5 Restore Procedures

(See `SCAFFOLD_DISASTER_RECOVERY_SPEC.md` when written; this is summary)

```
Tier 1: Single object lost
- Restore from S3 version history
- Time: minutes

Tier 2: Single user data corruption
- PITR to before corruption
- Selective restore
- Time: ~1 hour

Tier 3: Full DB loss
- Promote DR replica
- DNS switch
- Time: ~30 minutes
- Data loss: < 100 ms (replica lag)

Tier 4: Region failure
- Provision in DR region
- Restore from cross-region S3
- DNS switch
- Time: ~4 hours
- Data loss: < 5 minutes (S3 replication lag)
```

---

## 12. Data Lifecycle & Tiering

### 12.1 Tiering Strategy

```
HOT TIER:
- Primary PostgreSQL
- Redis cache
- S3 Standard
- CDN edges
- < 30 days old (typical)

WARM TIER:
- S3 Standard-IA
- 30-365 days
- Slower retrieval, cheaper storage

COLD TIER:
- S3 Glacier / equivalent
- > 1 year
- Hours to retrieve
- Cheapest storage

FROZEN TIER:
- Glacier Deep Archive
- > 5 years (audit retention)
- 12+ hours to retrieve
- Cheapest of all
```

### 12.2 Per-Data-Class Lifecycle

| Data Class | Hot | Warm | Cold | Frozen | Delete |
|---|---|---|---|---|---|
| Active project | DB + S3 | — | — | — | Never |
| Archived project | DB | S3-IA | Glacier | — | After 7y inactive |
| Audit log (recent) | DB | — | — | — | — |
| Audit log (old) | — | DB partition | S3 archive | Glacier Deep | After 7y |
| Generated docs (recent) | S3 + CDN | — | — | — | — |
| Generated docs (old) | — | S3-IA | Glacier | — | After 7y |
| Conversations (active) | DB + Redis | — | — | — | — |
| Conversations (closed) | DB | — | — | S3 archive | After project archive |
| Telemetry | TSDB hot | TSDB warm | — | — | After 90 days |
| Logs | Aggregator | Aggregator | S3 | — | After 90 days |

### 12.3 Archive Process

```
Project archived (manual or auto after 1y inactive):
1. Snapshot final model state to S3
2. Move conversations to cold storage
3. Move documents to S3-IA
4. Compress generated files
5. Update DB record: status='archived'
6. Free DB space (drop large JSONB fields)

To unarchive (rare):
1. Restore from S3
2. Re-hydrate DB
3. Mark active
4. Notify user (may take hours)
```

---

## 13. Migration Strategy

### 13.1 Schema Migrations

```
Tool: Alembic / sqitch / equivalent

Workflow:
1. Developer writes migration script
2. Tested locally
3. Reviewed (mandatory for audit-related changes)
4. Deployed to staging
5. Smoke test
6. Deployed to prod during low-traffic window
7. Verified in prod
```

### 13.2 Data Migrations

```
For large data migrations (millions of rows):

Option A: Online (zero downtime)
- New column with default
- Backfill in batches
- Switch reads to new column
- Drop old column

Option B: Offline (with downtime)
- Maintenance window announced
- Stop writes
- Run migration
- Verify
- Resume writes

Default: Option A. Option B only when A infeasible.
```

### 13.3 Provider Migrations

```
If migrating storage provider:
1. Set up parallel infrastructure
2. Replicate data (continuous)
3. Verify byte-by-byte
4. Cut over traffic
5. Monitor
6. Decommission old after 90 days

Buckets pre-named to be provider-agnostic.
```

### 13.4 Format Migrations

```
If output format changes (e.g., PDF/A-2b → PDF/A-3):

1. Generate in both formats during transition
2. Default to new format for new projects
3. Allow old projects to opt-in
4. After 1 year: deprecate old format
5. After 2 years: remove old format support
```

---

## 14. Capacity Planning

### 14.1 Growth Projections

```
Phase 1 (Year 1):
- Users: 1,000 active
- Projects: 5,000 total
- Storage:
  - Models: 25 GB
  - Documents: 250 GB (50 docs × 1 MB avg × 5K projects)
  - Audit: 50 GB
  - Conversations: 5 GB
- Total: ~330 GB

Phase 2 (Year 2):
- Users: 10,000 active
- Projects: 50,000 total
- Storage: ~3.3 TB

Phase 3 (Year 3):
- Users: 100,000 active
- Projects: 500,000 total
- Storage: ~33 TB
```

### 14.2 Bottleneck Analysis

```
PostgreSQL: Likely bottleneck at Phase 3
   Options:
   - Vertical (32→64 vCPU): adequate for Phase 2
   - Read replicas: scale reads horizontally
   - Sharding (by project_id): Phase 3+
   
Redis: Scales linearly with cluster
S3: Effectively unlimited
CDN: Effectively unlimited
```

### 14.3 Alerting Thresholds

```
DB CPU > 70% (sustained 5 min)        → alert
DB connections > 80% pool             → alert
DB disk > 80% used                    → alert
DB replication lag > 5s               → alert
Redis memory > 85% used               → alert
S3 bucket > 70% of class quota        → alert
KMS key requests > limit              → alert
```

---

## 15. Cost Model

### 15.1 Cost Drivers

```
PostgreSQL:
- Primary instance: ~$300/month
- Replicas: ~$200 each
- Storage: $0.10/GB/month
- I/O: minimal at our scale
- DR: ~$200

Redis:
- Cluster: ~$300/month total

S3:
- Standard: $0.025/GB
- Standard-IA: $0.0125/GB
- Glacier: $0.004/GB
- Glacier Deep: $0.00099/GB
- Egress: $0.09/GB

CDN:
- Cloudflare: ~$200/month (Business plan)
- Egress included

Total Phase 1:    ~$1,500/month
Total Phase 2:    ~$5,000/month
Total Phase 3:    ~$25,000/month
```

### 15.2 Cost Optimization

```
1. Aggressive lifecycle (move old data cold)
2. Compress backups (zstd)
3. Reserved instances (1-3 year commit) for DB
4. Cloudflare R2 (no egress fees)
5. Cache aggressively (reduce DB load)
6. Right-size replicas (don't over-provision)
```

---

## 16. Versioning

```
v1.0 (2026-05) Initial release
   - PostgreSQL primary + replicas
   - Redis cluster
   - S3 with lifecycle
   - Cloudflare CDN
   - pgvector for RAG
   - Encryption strategy
   - Backup + DR plan

Pending v1.1:
   - Multi-region active-active (Phase 2)
   - Sharding strategy (Phase 3+)
   - Cold archive automation
   - Provider-portable abstraction layer
```

---

End of `SCAFFOLD_STORAGE_STRATEGY_SPEC.md`. Read in conjunction with:
- `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` — schema details
- All service specs (each uses this storage)
- `SCAFFOLD_OBSERVABILITY_SPEC.md` — monitoring storage operations
- `SCAFFOLD_DISASTER_RECOVERY_SPEC.md` (when written) — restore procedures
