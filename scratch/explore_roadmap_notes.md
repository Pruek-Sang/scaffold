# 🧭 SCAFFOLD Roadmap Exploration Notes

> Generated: 2026-05-01
> Tool: gsd:explore
> Author: DeepSeek Coder

---

## Current State

### ✅ What Exists
- 48 calculation modules (electrical + civil + sanitary + edge cases)
- Project scaffold (Docker, CI/CD, FastAPI, frontend skeleton)
- Reference docs (formulas, OCR)
- 35 BIM doc blueprint (not created)
- AGENTS.md, DEEPSEEK_ROLE_CONTRACT.md, REPO_INTEGRATION_PLAN.md
- bridge/ for agent handoff

### ❌ What's Missing
- **Wizard/Config UI** — No user-facing product
- **BIM docs** — 35 planned docs not created
- **Spec generation for civil/sanitary** — Mozart only covers electrical
- **Export engine** — DXF, BOQ, SLD planned but not built
- **Project DB** — No persistent storage for BIM projects
- **Go gateway** — Deferred to Phase 2
- **GSD bootstrap** — `.planning/` not created

---

## Recommended Roadmap Structure

### Milestone 1: "MVP — Wizard Config UI" (Current)
Focus: สร้าง product ที่ user เห็นค่าได้ทันที

| Phase | Name | Description | Effort |
|-------|------|-------------|--------|
| **Phase 1** | **GSD Bootstrap + Project Setup** | สร้าง `.planning/`, ROADMAP.md, PROJECT.md, REQUIREMENTS.md | Small |
| **Phase 2** | **Wizard Backend API** | FastAPI endpoints: create project, update config, run calc, export | Medium |
| **Phase 3** | **Wizard Frontend — Multi-step Form** | 6-step Next.js Wizard with React Hook Form | Large |
| **Phase 4** | **Civil/Sanitary Defaults + Mock Spec** | Fallback spec generator when Mozart offline, civil/sanitary default templates | Medium |
| **Phase 5** | **Export Engine — DXF + BOQ** | ezdxf for floor plans, openpyxl for BOQ | Medium |
| **Phase 6** | **Integration Tests + Verification** | E2E tests: Spec → Config → Calc → Export | Small |

### Milestone 2: "Knowledge Foundation" (Parallel)
Focus: สร้าง domain knowledge สำหรับ RAG

| Phase | Name | Description | Effort |
|-------|------|-------------|--------|
| **Phase 7** | **BIM Charter + BEP** | 00_PROJECT_CHARTER.md, 01_BIM_EXECUTION_PLAN.md | Small |
| **Phase 8** | **Domain Knowledge (Electrical)** | 3 docs: standards, catalog, rules | Medium |
| **Phase 9** | **Domain Knowledge (Structural)** | 4 docs: standards, catalog, rules, load_tables | Medium |
| **Phase 10** | **Domain Knowledge (Architectural)** | 3 docs: standards, room_templates, catalog | Medium |
| **Phase 11** | **Domain Knowledge (Sanitary)** | 3 docs: standards, catalog, rules | Medium |
| **Phase 12** | **BIM Data Models** | 6 docs: building, element, opening, load, material, IFC | Medium |

### Milestone 3: "Production Readiness" (Future)

| Phase | Name | Description | Effort |
|-------|------|-------------|--------|
| **Phase 13** | **Pipeline Docs** | 4 docs: electrical, structural, architectural, sanitary pipelines | Small |
| **Phase 14** | **Output Templates** | 7 docs: load schedule, BOQs (4), structural report, IFC spec | Medium |
| **Phase 15** | **Examples + RAG Knowledge** | 3 examples, RAG knowledge base sync | Medium |
| **Phase 16** | **Go Gateway Migration** | Replace FastAPI with Go + Chi | Large |
| **Phase 17** | **Project DB + Auth** | PostgreSQL + Supabase Auth + migrations | Medium |
| **Phase 18** | **Production Deployment** | Cloud Run + K8s + monitoring | Medium |

---

## Key Decisions

### D1: GSD Bootstrap NOW
- SCAFFOLD มี product code (48 modules) + clear phases
- Lightweight bootstrap — create `.planning/` with only Milestone 1 phases
- Add ROADMAP.md, PROJECT.md, REQUIREMENTS.md

### D2: Wizard First, Docs Parallel
- Phase 1-6 = Wizard/Config/Export (user-facing value)
- Phase 7-12 = BIM docs (knowledge foundation, can overlap)
- Phase 7 สามารถ run parallel กับ Phase 2-6

### D3: NO Module Refactor
- 48 modules stay as-is
- Registry pattern deferred until module count > 100

### D4: Mock Spec Generator
- Required for development without Mozart dependency
- Template-based, not LLM-based
- Covers basic residential: rooms, loads, constraints

### D5: Mozart Interface
- Wizard calls Mozart port 8080 for spec generation (primary)
- Falls back to Mock Spec Generator when Mozart unavailable
- Civil/sanitary defaults computed internally (not from Mozart)

---

## Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Wizard complexity (6 steps × 3 disciplines) | High | Start with 3-step MVP: Input → Config → Calc |
| Mozart dependency | High | Mock Spec Generator fallback |
| BIM doc writing fatigue | Medium | Phase parallelization — docs as background task |
| 48 module maintenance | Low | No refactor now — monitor threshold |
| Scope creep in config panels | Medium | Residential-only scope, add later |
