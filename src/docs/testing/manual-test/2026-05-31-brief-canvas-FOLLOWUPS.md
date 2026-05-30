# Phase 25 Brief/Canvas — Follow-up Plan (#4, #5, #7)

> **Author:** Claude (Opus) — 2026-05-31. Shared doc (team reads this).
> Companion to `2026-05-30-brief-mode-bugs.md` + `…-FINDINGS-REPORT.md`.
> The CRITICAL bugs (#0/#1/#2/#3/A6) and UX #6/#7-wire are **fixed + committed** on
> branch `fix/brief-mode-phase25-multiturn`. This doc covers the three items that
> are NOT simple bugs and were deliberately not stubbed (AGENTS.md forbids stubs).

---

## #4 — Parameter inline edit (LOD 200/300) — FULL PLAN

### Is it "just make the existing button work"? — No.

The button exists (`PropertyPanel.tsx:148` `onClick={() => onPropertyClick?.(property)}`)
but the **edit capability does not**: there is no endpoint to write a new spec
version on edit, no engineer-only RBAC on edit, no re-validation/re-materialisation.
The UI is a dead stub. So #4 = build a new vertical capability, not wire an
existing one.

### Architectural constraints (must obey)

| Rule | Source | Implication for edit |
|------|--------|----------------------|
| `project_specs` is versioned; no in-place edit | ADR-002 | each committed edit ⇒ **new** ProjectSpec row, clear old `is_latest` |
| LOD promotion = state transition (100→200→300…) | LOD State Machine (HANDOFF v2 §D.5) | edit at LOD ≥ 200; promotion creates a new row, not mutation |
| Engineer-only fields need sign-off | ADR / engineer_signoff | owner cannot edit `engineer_only`; engineer can |
| design_runs immutable | ADR-005 | editing a spec → may require a NEW design run, not mutating one |

### Design decisions to lock before build

1. **Edit granularity** — *Recommended:* batch edits into a client-side **draft**, then
   "Commit changes" creates **one** new spec version (avoids a row per keystroke).
2. **RBAC** — owner edits non-engineer fields; engineer edits `engineer_only`
   (reuse `constants/engineer_fields.py` + `require_role`).
3. **LOD gating** — inline edit enabled only at `lod_level >= 200`; an explicit
   "Promote to LOD n" action creates the new versioned row.
4. **Re-calc policy** — geometry/spec edits mark dependent calc/exports STALE
   (existing stale mechanism) and offer "re-run"; do not silently recompute.

### Proposed slice (when greenlit) — vertical, versioned-spec

- **Backend:** `PATCH`-style endpoint `POST /api/v1/projects/{id}/specs/{spec_id}/revise`
  → validates field editability (RBAC + engineer_only) → creates new `ProjectSpec`
  (version+1, `is_latest=True`, prior `is_latest=False`) → re-materialise rooms →
  mark dependent exports STALE → return new spec.
- **Frontend:** PropertyPanel edit affordance (input on click for editable fields),
  a draft buffer, a "Commit changes" action, optimistic status badges; engineer-only
  rows locked for owners.
- **Tests:** unit (version increments, old immutable, RBAC denies owner on
  engineer_only) + **live E2E** (edit → commit → new version → value persists →
  export marked stale).

### Recommendation

Run as its own **mini-phase** via `gsd-mvp-phase` (user story + SPIDR split) — it is
a LOD 200+ capability with real backend surface, not part of the bug-fix PR. Effort:
~1.5–2 days. Not blocking current testing (manual test agrees).

---

## #5 — Friendly project URL — Option A (chosen), minimal

**Decision:** use the existing `project.code` (no new DB field / migration). Product
usability first; pretty display URL is secondary.

**Why low-risk:** `ProjectFilterParams.code` already exists (`schemas/filters.py:51`),
so `GET /api/v1/projects?code=X` resolves a code → project **with zero backend
change**. Internal routing stays UUID-based (no breakage).

**Implemented now (additive):** a shareable entry route `/p/:projectCode` that
resolves the code and redirects to the canonical `/projects/:uuid/canvas`. Lets
users type/share `/p/PRJ-001` instead of pasting a UUID.

**Deferred (full prettify):** keeping `code` IN the displayed URL across all
project pages would require resolving code→uuid throughout `WorkspaceShell` (which
calls every API by UUID). That is the moderate-scope follow-up; not needed for
"usable".

---

## #7 — Per-discipline canvas overlays (full) — FOLLOW-UP

**Corrected understanding (verified in code):** the discipline data **exists** —
`api/canvas.py:141-145` loads `CalcResult WHERE discipline == "architecture"`, and
`CalcResult.discipline` carries electrical/sanitary/civil too (produced by the 9
calculators). The DXF generators already emit per-discipline geometry on layers
`E-LIGHT/E-POWER/S-PIPE/C-COL` (see live spec `STANDARD_LAYERS`). So this is
"surface existing data to the canvas", not research-from-zero.

**Done now (honest, no stub):** `disciplineFilter` is wired CanvasPage→CanvasViewport
and renders a visible active-discipline indicator (the tabs are no longer inert).

**Follow-up feature:**
- **Backend:** extend `canvas-data` to load electrical/sanitary/civil calc results
  and return their geometry (device points, conduit/pipe runs, columns/beams) per
  the generator layer model.
- **Frontend:** render discipline-specific Konva layers toggled by `disciplineFilter`
  (the prop already supports it).
- **Live proof:** `post-deploy-live-visual` — switching tabs shows the discipline's
  overlay on the 3 viewports.

Effort: medium (DTO extension + frontend layers), unblocked by existing calc/DXF data.

---

## Status

| Item | This PR | Follow-up |
|------|---------|-----------|
| #0/#1/#2/#3/A6 | ✅ fixed + tested | — |
| #6 canvas viewport | ✅ fixed | — |
| #7 wire + indicator | ✅ honest | overlays (above) |
| #5 friendly URL | ✅ `/p/:code` redirect | full display-URL prettify |
| #4 inline edit | 📋 planned (this doc) | mini-phase (gsd-mvp-phase) |
