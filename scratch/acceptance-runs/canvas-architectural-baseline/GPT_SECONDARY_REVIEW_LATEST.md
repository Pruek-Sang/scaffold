VERDICT: FAIL

REQUIREMENT TRACE
R1: PASS - `layout_engine.select_layout_variant`, Brief parsing tests, and materialization wiring show `wet_core_left/right` and room-program control.
R2: NEEDS_EVIDENCE - Canvas code has persisted geometry/status data attributes, but no frontend diff or fresh screenshot/DOM/network proof in this diff.
R3: NEEDS_EVIDENCE - Canvas has white sheet/readability code, but deployed visual proof is explicitly pending.
R4: FAIL - multi-floor ZIP evidence exists, but single-floor `FLR-PLAN-DXF` still returns raw `dxf` without `manifest.json`/`dim_source_map`; sanitary fixture-only manifest roll-up ignores fixtures.
R5: NEEDS_EVIDENCE - local paired PDF/DXF tests exist, but packet and oracle still report deployed paired proof pending / `NEEDS_EVIDENCE`.
R6: NEEDS_EVIDENCE - electrical/sanitary source-model code and tests exist, but DB/live proof is pending and fixture-only sanitary roll-up is under-tested.
R7: NEEDS_EVIDENCE - review packet explicitly lists `NEEDS_LIVE_EVIDENCE`; no deployed UI journey evidence was supplied.
R8: NEEDS_EVIDENCE - no real AutoCAD open/edit/save/reopen/plot evidence.
R9: NEEDS_EVIDENCE - packet says pending after merge; no archive/removal evidence, and current diff is dirty working tree against `origin/main`.

BLOCKERS
- Single-floor `FLR-PLAN-DXF` bypasses the ZIP/manifest/proof contract required by the CAD quality gate.
- `source_status_by_discipline.sanitary` is computed from routes only, so persisted fixture-only sanitary evidence can be mislabeled `needs_data`.
- No live deployed Brief -> Canvas -> Documents -> Preview/Download -> parser proof.
- No AutoCAD compatibility proof.
- External GLM/GPT/Claude reviewer logs are failures, not PASS evidence.

FALSE PASS RISKS
- Treating local parser `local_verdict=PASS` or generated scratch artifacts as live product acceptance.
- Treating frontend build/unit pass as Canvas visual/live acceptance.
- Treating DB startup errors as either product failure or product success.
- Treating untracked reviewer/artifact files as committed review evidence.
- Mistaking derived RCP/light/detail symbols for verified persisted engineering data.

REQUIRED NEXT EVIDENCE
- Fix or explicitly scope the single-floor DXF packaging/manifest contract, then add one-floor parser tests.
- Add fixture-only sanitary manifest roll-up assertion.
- CI run with PostgreSQL proving DB-backed materialization/export tests.
- Deployed live E2E evidence with project/spec/design_run/export IDs, screenshots, network logs, downloaded bytes, parser JSON, and negative translation rejection.
- Real AutoCAD open/edit/save/reopen/plot proof for the downloaded DXF.
- Evidence archive/removal log for historical worktrees after merge.

SUMMARY
- Backend DXF/parser work is materially stronger for multi-floor local packages, but the baseline is not acceptance-ready. The correct strict verdict is FAIL because R4 has code-level contract gaps; remaining live, DB, visual, and AutoCAD items are NEEDS_EVIDENCE.