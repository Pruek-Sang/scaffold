# Phase 11 Validation Request — SCAFFOLD Brief Mode + Spec Compiler

You are reviewing a deep research document for Phase 11 of the SCAFFOLD Thai Residential BIM Platform. Your job is to validate the research findings against the ACTUAL project documents and identify gaps, errors, or wrong assumptions.

## KEY FINDINGS TO VALIDATE

### Finding 1: "47 defaults" are NOT fully defined
The research claims only 17 defaults are explicitly documented out of 47. The number "47" is referenced in:
- HANDOFF_v2 D.5: "47 defaults applied" (LOD 100→200 promotion requirement)
- HANDOFF_v1 D.12: "Auto-default 47 fields in Brief"
- DB_HANDOFF S.9: "47 defaults listed with values — Seed-ready"
- APPENDIX_v2 Golden Test: `assert model['defaults_applied'] == 47`

BUT no single document lists all 47 with their actual values. The DB_HANDOFF says they ARE listed. The research says they are NOT.

**Question:** Is the research correct that only 17-26 are documented, or are there more defaults hidden in other docs (BIM native Series, HANDOFF v1, design docs)?

### Finding 2: Minimum viable input = 4 fields (floors + bedrooms + land_area_sqw + occupants)
The research says these 4 are sufficient for LOD 100 spec that passes Phase 9 validation.

From HANDOFF_v2 D.5: LOD 200 promotion requires "land area, occupants, orientation + 47 defaults applied"
From HANDOFF_v1: Brief Mode asks "3 questions max"

**Question:** Is orientation required for LOD 100 or only for LOD 200/solar? The docs are ambiguous.

### Finding 3: LOD 100→200 promotion criteria
Research says: "user has provided land area, occupants, orientation + 47 defaults applied"
From HANDOFF_v2 D.5: Same — "user has provided land area, occupants, orientation + 47 defaults applied"

**Question:** Does LOD 200 require ALL 47 defaults, or can it be reached with partial defaults + gaps filled by engineer later?

### Finding 4: Golden Test Case exists in Appendix E
From APPENDIX_v2:
- Input: "บ้าน 2 ชั้น 3 ห้องนอน 50 ตร.ว. งบ 2.5 ล้าน"
- Expected output: LOD 200, 47 defaults, ~142 m², specific room sizes
- Test: `assert model['defaults_applied'] == 47`

**Question:** This test asserts exactly 47 defaults. Where is the list of these 47? Is it embedded in code examples somewhere?

### Finding 5: Hybrid approach (Chat + Form confirmation)
Research recommends: Chat input → AI extract → Show as form → User confirms → Apply defaults
From HANDOFF_v1 Page 2: "User พิมพ์ภาษาไทย → NLP extract → identify required missing fields (max 3) → Auto-fill 47 defaults → แสดง preview ทันที"

**Question:** Does the existing UX design support form confirmation? Or is it chat-only with auto-preview?

### Finding 6: LOD level column missing from project_specs
Research notes `lod_level` column is NOT on the current `project_specs` model, but:
- REQUIREMENTS R-023: "LOD progression 100–500 with column on project_specs + per-room override"
- DB_HANDOFF: "project_specs.lod_level column"
- SpecVersion TypeScript interface has `lod_level: 100 | 200 | 300 | 350 | 400 | 500`

**Question:** Was `lod_level` dropped from the actual migration, or is it planned but not yet implemented?

## ADDITIONAL CONTEXT FROM DOCS

### From HANDOFF_v2 Part D — AI Tiers:
- Tier 1: NLP Extractor (Gemini Flash-Lite) — Brief Mode
- Tier 2: Co-Pilot (Claude/GPT) — Canvas assist
- Tier 3: RAG (pgvector) — Knowledge retrieval
- Tier 4: Governance — Rule-based, no LLM

### From REQUIREMENTS R-GROUP-9:
- R-051: 4-tier AI
- R-052: Governance is rule-based (no LLM)
- R-054: AI NEVER decides pass/fail on code compliance
- R-055: AI NEVER outputs final structural/engineering numbers

### From APPENDIX_v2 E.3 — Validation Expected Results:
Golden test house (2 floors, 3 beds, 50 sqw):
- Must PASS: SetbackCheck, BuildingCoverage, FloorToFloor, MinRoomArea, BathroomRCBO, StairWidth
- Must WARN: SoilBearingDefault, VoltageDropNearLimit, SepticDefaultSize, BudgetVsEstimate
- Must FAIL (if input changes): MinRoomArea (<9m²), SetbackViolation (<30 sqw), OverBudget

### From DB_HANDOFF — Assumptions Table Design:
- S.9: "47 defaults listed with values — Seed-ready for assumptions table with status=DEFAULT"
- This implies the 47 defaults SHOULD be in seed data

## WHAT TO VALIDATE

1. **Is the "47 defaults" gap real?** Check if DB_HANDOFF or HANDOFF_v1 has a complete list that the research missed.
2. **Is the 4-field minimum correct?** Or does LOD 100 require more fields?
3. **Is the LOD 100→200 promotion trigger correct?** What EXACTLY is required?
4. **Is the Golden Test Case still valid?** Or has the spec changed since it was written?
5. **Is the Hybrid UX approach consistent** with the existing HANDOFF Page 2 design?
6. **Is the `lod_level` column actually missing** from the current schema?

## OUTPUT FORMAT
For each finding, provide:
- VERDICT: CONFIRMED | PARTIALLY CORRECT | INCORRECT | CANNOT VERIFY
- EVIDENCE: Quote from the actual docs
- GAP: What's still missing
- RECOMMENDATION: What to do about it
