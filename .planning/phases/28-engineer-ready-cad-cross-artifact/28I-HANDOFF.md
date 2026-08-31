# Phase 28I Handoff

Current verdict: `LOCAL_PASS / FINAL_NEEDS_EVIDENCE`

## Completed Locally

- Semantic score is informational only; final acceptance is split into truth,
  drafting, native, human and live gates.
- Discipline ZIP contains editable A/E/P DXFs plus manifest, trace, standards,
  assumptions/gaps, DWS and CTB assets; legacy floor DXFs remain compatible.
- Exact truth includes formula/source hashes, IDs, fields and WCS coordinates.
- WCS uses millimetres, East/North axes, one origin/rotation contract and true
  north; north/east/south mutations are covered.
- E package has lighting/power plans, connected SLD and schedule layouts.
- P package has floor plans, riser, fixture/route schedules and wet-room detail.
- Native AutoCAD v6 passes 69/69 assertions and rendered drafting passes 17/17
  sheets on exact local canonical ZIP SHA
  `78f25c463f04b15282d763944b5c185631262fff6a553787d4e2571bb2df3136`;
  233 non-DB regression tests pass.
- Floor Plan PDF/DXF scale parity is exact for canonical+A/B/C. Legacy floor
  viewports freeze E/S layers while retaining those entities in Model Space for
  discipline projection.
- Multiple false-green/false-fail defects were converted into hard gates:
  room/grid collision, room/callout collision, PC3 printable viewport bounds,
  paired scale drift and visible-layer-aware clipping. A callout-compression
  repair was rejected after native visual evidence showed worse readability.

## Must Remain Open

1. Commit scoped source/tests/docs only; do not add old evidence/cache.
2. Push and run exact-SHA CI/CD.
3. Through deployed UI, create fresh scenarios and prove Brief -> Design Run ->
   Preview/Download with one artifact registry and matching export ID/SHA.
4. Download production CAD bytes and rerun native AutoCAD and rendered gates.
5. Complete human AutoCAD GUI layer/edit/plot/save/reopen checklist.
6. Run DB-backed BOQ/PDF/XLSX parity; local PostgreSQL was unavailable.
7. Keep formula authority `NEEDS_REVIEW` until exact official clauses exist.
8. Only after production proof, inventory rollback images, delete old CI/CD
   images safely, update final evidence, and merge to main.

Do not call Phase 28I complete while any item above is open. Do not use the
local 100 drafting rubric as engineer approval or construction readiness.
