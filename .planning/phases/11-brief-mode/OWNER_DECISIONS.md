# Phase 11 — Owner Decisions Required

> **Status:** AWAITING OWNER REVIEW  
> **Generated:** 2026-05-11  
> **Validated by:** Claude Opus (external validation), GPT Copilot (partial — CLI search confirmed same findings)  
> **Blocker:** Phase 11 implementation CANNOT start until all 4 decisions are resolved

---

## Context

Phase 11 delivers **Brief Mode + Spec Compiler** — the core AI feature that turns a single Thai sentence into a BIM project spec with 47 defaults. Claude Opus was asked to validate our research findings against the actual source-of-truth documents (HANDOFF_v2, DB_HANDOFF, Appendix_v2, REQUIREMENTS, ROADMAP, migrations, models).

**Validation confirmed 3 real gaps and 2 incorrect assumptions in our research.**

---

## Decision 1: The Canonical 47 Defaults List

### Problem
- HANDOFF_v2, DB_HANDOFF, and the Golden Test all assert **exactly 47 defaults**
- Only **15-17** are explicitly documented anywhere in the codebase
- The remaining ~30 are unspecified — no document lists them with values
- DB_HANDOFF S.9 claims "47 defaults listed with values" but this is overstated

### What exists today (15 buckets)
| # | Category | Defaults |
|---|----------|----------|
| 1-5 | Architecture | wall_thickness, floor_height, ceiling_height, roof_pitch, roof_overhang |
| 6-9 | Electrical | voltage, breaker_size, wire_type, panel_type |
| 10-12 | Sanitary | pipe_material, fixture_standard, vent_type |
| 13-15 | Civil | foundation_depth, soil_bearing, concrete_grade |

### Options
- **(A) Derive from standards** — Cipher enumerates remaining 32 from Thai building codes (มาตรฐาน วสท., EIT, DEWA) + APPENDIX_v2 validation rules  
  - Pro: Defensible, traceable to real standards  
  - Con: Takes time, may need owner review for each default  
- **(B) Owner provides the list** — Owner has domain knowledge to enumerate the full 47  
  - Pro: Fastest path, highest confidence  
  - Con: Requires owner time  
- **(C) Relax the constraint** — Change Golden Test to `assert model['defaults_applied'] >= MIN_REQUIRED` instead of exact 47  
  - Pro: Unblocks implementation immediately  
  - Con: Weakens the contract, seed migration becomes non-deterministic  

### Cipher Recommendation
**Option (A)** — Cipher derives the 32 missing defaults from Thai standards + APPENDIX_v2 validation rules, then owner reviews. This gives us the canonical list as `src/docs/reference/BRIEF_MODE_DEFAULTS.md` BEFORE the seed migration is written.

### Decision Required
> **นายท่าน: Choose A, B, or C?**  
> If A: Cipher will produce the draft list for review.  
> If B: Please provide the list (or point to a source document).  
> If C: Cipher will update the Golden Test and ROADMAP accordingly.

---

## Decision 2: Minimum Viable Input — 4 or 5 Fields?

### Problem
Our research said **4 fields** (floors, bedrooms, land_area_sqw, occupants).  
Claude Opus validated this as **INCORRECT** — orientation is required.

### Evidence
- `BriefModeService.REQUIRED_QUESTIONS` = `[land_area_sqw, occupants, orientation]` (3 asked questions)
- NLP extraction handles: `floors, bedrooms` (from one Thai sentence)
- LOD 100→200 promotion requires: "land area, occupants, **orientation** + 47 defaults" (HANDOFF_v2 D.5)
- Without orientation, Brief Mode cannot generate the LOD 100 preview model (solar/window placement depends on it)

### Options
- **(A) 5 fields required** — floors, bedrooms (NLP) + land_area_sqw, occupants, **orientation** (asked)  
  - Matches HANDOFF_v2, LOD promotion rules, and existing BriefModeService contract  
- **(B) 4 fields + orientation optional** — orientation deferred to LOD 200 promotion  
  - Faster initial spec generation but LOD 100→200 may be blocked until orientation provided  
- **(C) 4 fields only** — remove orientation from REQUIRED_QUESTIONS  
  - Contradicts HANDOFF_v2 D.5, LOD promotion becomes ambiguous  

### Cipher Recommendation
**Option (A)** — 5 fields. Orientation is a 10-second question ("บ้านหันหน้าทิศไหน?") and it's required by LOD rules. The "3 questions max" in HANDOFF refers to follow-up questions AFTER NLP extraction, not the total required inputs.

### Decision Required
> **นายท่าน: A (5 fields), B (4 + optional), or C (4 only)?**

---

## Decision 3: UX Flow — Chat Only vs Hybrid (Chat + Form Confirm)

### Problem
Our research proposed a **"Hybrid UX"** — Chat input → Form confirmation → Apply defaults → Preview.  
Claude Opus validated this as **INCORRECT** — contradicts the documented UX contract.

### Evidence (from HANDOFF_v2 + APPENDIX_v2)
```
1. User types Thai sentence (e.g. "บ้าน 2 ชั้น 3 ห้องนอน 60 ตร.ว.")
2. BriefModeService.process_brief() → NLP extract
3. Identify missing required fields from REQUIRED_QUESTIONS
4. If missing → return status='need_input' + questions + preview_model=preliminary()
5. If complete → return status='ready' + full model + audit (confirmed_count, default_count, open_questions)
6. User reviews/edits in Canvas (Phase 12) — Property Status badges show confirmed vs default
```

- **No form confirmation step** exists between extraction and defaults application
- R-046 explicitly states "Object-Oriented UX, not form-based"
- Defaults are applied immediately; user correction happens in Canvas via Property Status pattern
- The "confirmation surface" should be the **audit summary panel** ("X confirmed, Y defaults, Z open") — not a form

### Options
- **(A) Chat-only (match HANDOFF)** — Chat → NLP → Ask missing → Preview with defaults → Canvas edit  
  - Matches documented contract, R-046, and existing BriefModeService  
- **(B) Hybrid with form** — Chat → NLP → Form confirm → Defaults → Preview  
  - Smoother for first-time users but contradicts R-046 and adds UI complexity in Phase 10/11  

### Cipher Recommendation
**Option (A)** — Match the HANDOFF. No form step. The audit summary panel (X confirmed / Y defaults / Z open) serves as the "confirmation" without violating R-046.

### Decision Required
> **นายท่าน: A (Chat only, match HANDOFF) or B (Hybrid with form)?**

---

## Decision 4: lod_level Column — Migration Required

### Problem
`lod_level` is referenced by:
- REQUIREMENTS R-023 (Priority MEDIUM)
- HANDOFF_v2 D.5 (LOD promotion rules)
- DB_HANDOFF (specifies "Single column + optional per-room override")
- Golden Test (`assert model['lod_level'] == 200`)

But it **does NOT exist** in the database:
- `bim_core.py` ProjectSpec model — no `lod_level` column
- Migration 003 (`project_specs` creation) — no `lod_level`
- Migration 010 (`model_runtime`) — no `lod_level`
- TypeScript `SpecVersion` interface has the field — but DB doesn't

### Proposed Migration (011)
```sql
-- bim.project_specs
ALTER TABLE bim.project_specs
  ADD COLUMN lod_level SMALLINT NOT NULL DEFAULT 100
  CHECK (lod_level IN (100, 200, 300, 350, 400, 500));

CREATE INDEX ix_bim_project_specs_lod_level ON bim.project_specs(lod_level);

-- Optional per-room override (per R-023)
ALTER TABLE bim.rooms
  ADD COLUMN lod_level_override SMALLINT NULL
  CHECK (lod_level_override IS NULL OR lod_level_override IN (100, 200, 300, 350, 400, 500));
```

### Additional requirements
- Backfill existing rows to `lod_level = 100`
- Update SQLAlchemy model (`bim_core.py`)
- Add state-transition guard (LOD only moves forward: 100→200→300→350→400→500, no backward)
- Update TypeScript types

### Cipher Recommendation
**Approve migration 011 as written above.** This is a confirmed gap — no ambiguity. Cipher will implement immediately after owner approval.

### Decision Required
> **นายท่าน: Approve migration 011? (Yes / No / Modify)**

---

## Summary of Decisions Needed

| # | Decision | Options | Cipher Recommendation | Impact if Delayed |
|---|----------|---------|----------------------|-------------------|
| 1 | 47 Defaults source | A (derive) / B (owner list) / C (relax) | **A** | Seed migration blocked |
| 2 | Min viable input | A (5 fields) / B (4+opt) / C (4 only) | **A** | Brief Mode contract undefined |
| 3 | UX flow | A (chat only) / B (hybrid) | **A** | Frontend architecture unclear |
| 4 | lod_level migration | Yes / No / Modify | **Yes** | Golden Test unsatisfiable |

---

## What Cipher Will Do Immediately After Decisions

1. **Decision 1 resolved** → Create `BRIEF_MODE_DEFAULTS.md` → write seed migration `005_seed_defaults`
2. **Decision 4 approved** → Run migration 011 (`lod_level`) + update SQLAlchemy model + backfill
3. **Decisions 2+3 resolved** → Implement BriefModeService + NLP extraction + API routes
4. All code goes through **GLM → GPT review gate** before delivery

---

*Document version: 1.0 — Generated by Cipher with Claude Opus external validation*
