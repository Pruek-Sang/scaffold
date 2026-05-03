# Synthesis — SCAFFOLD BIM Native

> Concise synthesis extracted from all source docs.
> Covers: what the project is, architecture direction, and key design tensions.

## Project Essence

SCAFFOLD is a BIM-native platform for designing Thai residential buildings ≤3 floors. It covers 4 disciplines (Architecture, Electrical, Sanitary, Civil) with an object-oriented UX that prioritizes information management over drawing. The core insight: BIM = information management, not drawing tool.

## Architecture Stack

```
Frontend: React 18 + TypeScript + Zustand + Konva.js (2D) + Three.js (3D)
Backend:  FastAPI + SQLAlchemy 2.0 async + Redis Streams + Worker Pool
Database: Neon PostgreSQL (bim/admin/audit schemas) + pgvector
AI:       Gemini Flash-Lite (NLP) → Claude/Gemini Pro (CoPilot) → pgvector (RAG) → Rule Engine (Governance)
```

## Key Architectural Tensions

1. **Relational BIM core vs JSONB catalog:** BIM runtime data is fully relational (per-discipline typed tables). Only catalog/reference data uses JSONB polymorphism. This is the most important DB design rule.

2. **Immutability vs iteration:** Design runs are immutable (new row per calculation), but the UX must support rapid iteration. The spec compiler (project_specs) is versioned, not mutable in place.

3. **AI value vs cost control:** 4-tier AI architecture provides clear value beyond chat, but the Governance Layer must prevent cost runaway. Tier 4 is rule-based (no LLM) to keep its own cost negligible.

4. **Legal liability vs flexibility:** Engineer sign-off locks objects permanently. Audit/legal tables are append-only. This imposes constraints on data deletion and modification that must be designed from Wave 0.

## Price/Seed Tension

The central question about "ราคากลาง" (reference prices) has a clear architectural answer: prices are versioned in `price_books`, snapshotted in `boq_items.price_snapshot` at design run time, and NOT authoritative until verified with source metadata. The research model (Phase 2) defines the verification workflow before any seed data is written.
