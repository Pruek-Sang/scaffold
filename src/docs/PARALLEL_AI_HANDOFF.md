# Parallel AI Handoff — Phase 10 + Phase 15

> **วันที่:** 2026-05-11
> **สร้างโดย:** Cipher (GLM-5.1)
> **สถานะ SCAFFOLD:** Phase 12B Wave 1 committed (`29fec91`), CI triggered

---

## 🎯 งานที่ต้องทำ (สำหรับ AI อีกตัว)

### งาน 1: Phase 10 — Frontend Foundation
- **Brief:** `.planning/phases/10-frontend/DELEGATION_BRIEF.md`
- **เป้าหมาย:** เปลี่ยน static mock frontend → real app connected to backend
- **ไฟล์ที่ต้องอ่านก่อน:**
  1. `.planning/phases/10-frontend/DELEGATION_BRIEF.md` — 162 บรรทัด
  2. `src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md` — 86KB, full UX spec
  3. `src/docs/BIM native Series/SCAFFOLD_DESIGN.md` — 48KB, Night Engineer design system
  4. `src/docs/BIM native Series/SCAFFOLD_COMPONENT_LIBRARY.md` — 78KB, Phase 12 components
- **เทคโนโลยี:** React 19 + Vite 6 + TypeScript + Tailwind CSS
- **Backend API:** `https://scaffold-gateway-203658178245.asia-southeast1.run.app`
- **ห้าม deploy** — CI green only

### งาน 2: Phase 15 — AI Governance Layer
- **Brief:** `.planning/phases/15-ai-governance/DELEGATION_BRIEF.md`
- **เป้าหมาย:** Tier 4 governance layer ควบคุมทุก AI request
- **ไฟล์ที่ต้องอ่านก่อน:**
  1. `.planning/phases/15-ai-governance/DELEGATION_BRIEF.md` — 249 บรรทัด
  2. `src/backend/app/auth/` — existing auth pattern
  3. `src/backend/app/services/ai_governance/` — ถ้ามีอยู่แล้ว (ตรวจก่อน)
- **เทคโนโลยี:** Python FastAPI + PostgreSQL (Neon)
- **Migration:** ต้องสร้าง migration 012 (ai_request_log, ai_token_usage, edit_quota_state)
- **ห้าม deploy** — CI green only

---

## 📋 สถานะโปรเจกต์ปัจจุบัน

### Git Log (ล่าสุด)
```
29fec91 feat(phase-12b-wave1): multi-discipline calculator engine + parallel orchestrator
c4958cd docs(delegation): add detailed briefs for Phase 10, 12B, 15 parallel execution
fb40206 feat(phase-11-foundation): lod_level migration, 291 Thai defaults, CI fixes
1a5b27e feat(phase-8b+9): model runtime, assumption lifecycle, spec versioning, validation engine
```

### Database Migrations
- 001–009: Core schema (auth, projects, specs, rooms, catalog, etc.)
- 010: Model runtime
- 011: lod_level + default_values (291 rows)
- **012: ยังไม่มี** — Phase 15 ต้องสร้าง

### CI/CD
- GitHub Actions: `.github/workflows/ci-cd.yml`
- **CD on hold** — รอ Phase test pass
- Calculator tests (248) ไม่ต้องการ DB — pure Python

### ไฟล์ที่ AI อีกตัวต้องรู้
- `AGENTS.md` — **อ่านก่อนเสมอ** มี file placement rules
- `src/docs/reference/BRIEF_MODE_DEFAULTS.md` — 291 Thai defaults
- `src/docs/BIM native Series/` — 6 key docs (formula registry, standards, frontend handoff, design system)

### งานที่ Cipher ทำอยู่ (อย่าชนกัน)
- Phase 12B Wave 2: HVAC, RCD/RCBO, earthing, continuous load factor, Manning equation, cross-discipline data flow
- ไฟล์ที่ Cipher จะแตะ: `src/backend/app/services/calculators/` + `src/backend/tests/calculators/`
- **ห้าม AI อีกตัวแตะ calculator files**

---

## ⚠️ ข้อควรระวัง

1. **ESLint v9 flat config** อยู่แล้วที่ `src/frontend/eslint.config.js` — `no-unused-vars: off`
2. **Frontend placeholder test** อยู่ที่ `src/frontend/tests/placeholder.test.ts` — อย่าลบ
3. **Global conftest** มี `seed_roles` autouse fixture — ต้องมี DB ถ้าจะรัน integration tests
4. **Calculator tests** มี local conftest ของตัวเองที่ override global — อย่าแตะ
5. **EventBus** ใช้ in-process asyncio — ไม่มี Redis
6. **Migration 011** ใช้ PostgreSQL dollar-quoting `$$...$$` สำหรับ seed data

---

*Handoff version: 1.0 — Created by Cipher on 2026-05-11*
