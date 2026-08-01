VERDICT: NEEDS_EVIDENCE

REQUIREMENT TRACE
R1: PASS - `brief_materialization.py`, `cair_to_generator.py`, and materialization tests show Brief-driven floor/program/roof/layout fields reaching generator input.
R2: PASS - staged DXF/export mapping preserves rooms, walls, openings, dimensions, source status, and absolute geometry; live Canvas proof remains under R7.
R3: NEEDS_EVIDENCE - packet reports local Canvas readability/stability pass, but deployed visual/screenshot evidence is still pending.
R4: PASS - single-floor Mode 1 now emits ZIP/package proofs; fixtures/routes carry editable entities, canonical pipe vocabulary, XDATA, manifest/source maps, auxiliary RCP/roof/site sheets, title blocks, viewport checks, and anti-tamper tests.
R5: NEEDS_EVIDENCE - local paired PDF/DXF scale and dimension tests exist; deployed paired proof is still pending.
R6: NEEDS_EVIDENCE - local electrical/sanitary ledger and generator tests exist; DB/live proof remains pending.
R7: NEEDS_EVIDENCE - packet explicitly requires deployed Brief -> Canvas -> Documents -> Preview/Download -> parser evidence and negative translation rejection.
R8: NEEDS_EVIDENCE - no real AutoCAD open/edit/save/reopen/plot evidence supplied.
R9: NEEDS_EVIDENCE - packet marks historical worktree preservation/removal as pending after merge.

BLOCKERS
- No remaining code-level blocker found in the staged patch after the single-floor package and fixture-only sanitary lineage corrections.

FALSE PASS RISKS
- Treating local parser/oracle PASS as deployed live acceptance.
- Treating generated scratch DXF/ZIP/PNG artifacts as AutoCAD compatibility.
- Treating DB startup failures as product PASS or product FAIL.
- Treating GLM/Claude provider failures as reviewer PASS evidence.
- Treating reference-image-inspired drafting details as verified product data.

REQUIRED NEXT EVIDENCE
- CI DB run proving DB-backed export/materialization/semantic suites.
- Deployed live E2E evidence with project/spec/design_run/export IDs, screenshots, network logs, downloaded bytes, parser JSON, and 100 mm translation rejection.
- Deployed Canvas visual/readability/responsive proof.
- Real AutoCAD open/edit/save/reopen/plot proof for the downloaded DXF.
- Post-merge historical worktree archive/removal evidence.

SUMMARY
- The staged code appears self-contained and materially addresses the previous code blockers. Acceptance cannot be PASS yet because live, DB-backed, visual, AutoCAD, and post-merge preservation evidence remain open.