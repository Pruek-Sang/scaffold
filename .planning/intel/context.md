# Context (Extracted)

> Concise domain and project context from all source docs.

## Project Origin

SCAFFOLD is a ground-up BIM platform (NOT Mozart 2.0) designed for the Thai residential market. The core insight: existing BIM tools (Revit, ArchiCAD) are overkill and overpriced for Thai houses ≤3 floors. Mozart (existing MEP platform) provides hidden NLP and catalog assets but its architecture should not be cloned.

## Domain Knowledge

- Thai residential ≤3 floors uses different engineering standards than commercial buildings
  - วสท. 2001-56 (electrical), มอก. series (materials), มยผ. (civil)
  - Floor-to-floor minimum: 2.6m clear height per พ.ร.บ.ควบคุมอาคาร
  - Setback requirements: front ≥3m, sides ≥2m, rear ≥2m (Bangkok)
  - Typical soil bearing: 8 t/m² default for Bangkok soft clay (engineer_only)
- 47 default values cover most common design parameters
  - Brief Mode asks ≤5 questions, fills the rest from defaults and Type Catalog
- Property lifecycle: UNKNOWN → DEFAULT → CONFIRMED → SIGNED (engineer)
  - CALCULATED is an alternate state for derived values
  - ENGINEER_ONLY bypasses DEFAULT/CONFIRMED — needs licensed engineer

## Team & Role Context

| Role | Persona | Access Level |
|------|---------|-------------|
| Owner (นายท่าน) | End client, non-technical | Brief, Canvas, Documents, Owner Pack |
| Engineer (วิศวกร) | Licensed engineer, ก.ว. certified | Full access, sign-off authority |
| Contractor (ผู้รับเหมา) | Builder, invited by owner/engineer | Read-only, Contractors Pack |

## Technology Context

- Existing codebase: Python FastAPI (backend), React/TS (frontend), PostgreSQL (via Neon)
- Mozart legacy: Electrical catalog (~140 electrical items), Thai NLP extraction capability
- No existing alembic migrations — clean slate for Wave 0
- No existing DB seed scripts — all seeds to be written in Phase 3

## External Dependencies

- Neon PostgreSQL (serverless, asia-southeast1)
- Cloudflare R2 (file storage, S3-compatible)
- Upstash Redis (serverless, cache + event bus)
- Gemini API (NLP extraction + embeddings)
- Claude API / Gemini Pro (Engineering Co-Pilot)
- Cloudflare (CDN + DNS + WAF)
- Google Cloud Run (deployment, same as Mozart)

## Dependency Graph

```
Phase 0 (GSD bootstrap) ← you are here
  ↓
Phase 1 (Neon Wave 0) ← needs: Neon access, Alembic init
  ↓
Phase 2 (Price research model) ← needs: owner discussion
  ↓
Phase 3 (Catalog/price seed pipeline) ← needs: Phase 1 + Phase 2
  ↓
Phase 4 (BIM core: project/spec/room) ← needs: Phase 1 + Phase 3
  ↓
Phase 5 (Discipline runtime) ← needs: Phase 4 + geometry resolution
  ↓
Phase 6 (Design runs/BOQ) ← needs: Phase 3 + Phase 4 + Phase 5
  ↓
Phase 7 (UI/AI integration) ← needs: Phase 4-6
  ↓
Phase 8 (Validation/audit/UAT) ← needs: Phase 6 + Phase 7
```
