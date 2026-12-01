# Phase28I Larger Power Overview Paper

## Task Identity
Artesia self-review,2026-10-16; existing Phase28I in canonical dirty worktree
D:/Linux_Work/SCAFFOLD_canvas_detail. No new worktree or external reviewers.
User selected larger paper and true1:100 for Basic E-201, retaining0.5mm.
Goal ACTIVE/NEEDS_EVIDENCE; no deploy, cloud upload or LOD350 closure.

## Authority References
AGENTS.md, active28-SPEC/28-CONTEXT/28I-PLAN,ROADMAP/STATE, Goal attachment,
SECOND_BRAIN_AGENT_OS,CAD_DOCUMENT_SKILL_ROUTING, graph/CAD/PDF skills,
BIM_NATIVE_SOURCE_OF_TRUTH, geometry/drawing convention,
LIVE_ACCEPTANCE_TEST_PROTOCOL and REVIEW_PACKET_CONTRACT.
Preceding evidence: PHASE28I_DIMENSION_BAND_REVIEW_20261016.md and
PHASE28I_RCP_DENSITY_REVIEW_20261016.md.

## Acceptance Contract
- R1 MUST: actual A2 landscape594x420mm and1:100 for affected linked power
  overviews. Keep other A3 layouts and1:50 source-zone details unchanged.
- R2 MUST: source geometry/inventory/circuits/calculations/radii unchanged;
  overview circle clearance0.5mm, text/rectangles/detail default1mm unchanged.
- R3 MUST: contract, fitter, actual DXF media/dimensions, title/scale bar,
  independent drafting/native PDF and post-deploy consumer agree per sheet.
  No scale-to-fit, mislabeled viewport, unsupported paper or blanket A2 waiver.
- R4 MUST: unchanged3.8Mstate/64second sheet budget; real generation must finish.
  Test controls or partial E files are not complete output/native/live evidence.
- R5 NON_GOAL: CAD cosmetics expansion, human editing (DEFERRED), pricing
  changes, full business-document closure or LOD350 certification.

## Changed Files
- cad_package_contract.py: declared paper_format, standard A3/A2 dimensions,
  usable paper bands and deterministic linked-overview selection from source
  coordination evidence bounds including dimension/north reserve. A2 only
  permits100; oversized sources fail closed. Source-zone details unchanged.
- dxf_generator.py: real page_setup media/size and title/viewport positioning.
- discipline_dxf_package.py: accurate format in oversize errors.
- cad_truth_gate.py: reader-owned approved paper/format scope, actual dimensions
  and media; paper legends use the actual owning layout bounds.
- cad_rendered_drafting_gate.py,cad_native_scale_proof.py: per-sheet physical
  media/size validation; native page ratio/bar/model metrology still mandatory.
- run_native_autocad_gate.ps1,probe_current_cad_native.ps1: expected exact media
  map per layout; reject A2 without linked-overview100 contract and enforce
  exact native readback inventory on audit/reopen/publish.
- assert_live_acceptance_evidence.py: independently reopen ZIP/DXF and verify
  per-sheet paper/media; retain hashes, vector readback and forgery controls.
- service/golden tests and scratch/test_native_paper_contract.ps1: actual DXF
  write/reopen and synthetic PDF/readback negative controls, explicitly not live.

## RCA And Retained Failures
Original Basic1:150 own-ring ports have at most0.397562mm clearance, below the
approved0.5mm. User chose larger paper/true100, not a smaller buffer/symbol.
Initial implementation selected paper using room bounds only; actual source
dimensions/north ink then forced150. Retained failed replay:
scratch/a2-basic-source-replay-20261016,131.719s. It is NOT an A2 output PASS.
Corrected selection includes existing coordination evidence reserves. Retained
next replay scratch/a2-context-basic-source-replay-20261016 proves actual A2
routing bounds583x409, but terminal export FAIL117.125s on64second sheet
candidate-conflict budget (935466/3800000states), with other checks running.
Do not infer an impossible route from a budget timeout or increase its budget.
Serial replay with no other test/native/graph workers also FAIL117.875s:
scratch/a2-serial-basic-source-replay-20261016, source16 candidate_conflicts,
970565/3800000states at64seconds. Thus concurrent tests are not the sole cause.
The4captured static rail failures are centre-only queries; approved own-ring
fallbacks progressed into joint planning. They are not4terminal missing paths.
The initial2-plan joint attempt exhausted its allocation; the existing broader
retry reached the wall-clock cap. No complete ZIP exists for this A2 Basic.
Original source SHA32e974bf288fcdee1fca7b5438c7acbaadb486a6a6488d5d971bb84e0cb96c77
remains unchanged. Partial A/E files are diagnostic-only and not vault updates.

## Evidence Matrix
|Requirement|Evidence|Status|Gap|
|---|---|---|---|
|R1/R3|a2-paper-focused-fixed-20261016.xml31PASS14.30s|LOCAL controls|Source-context selection changed afterward|
|R1/R3|a2-live-consumer-context-fixed-20261016.xml21PASS5.51s|LOCAL controls|Not actual post-deploy run|
|R3|test_native_paper_contract.ps1:6synthetic readback controls|LOCAL controls|Not actual A2 AutoCAD output|
|R1-R4|a2-context-basic-source-replay-20261016|FAIL retained|Whole export and native A2 still unproven|
|R1-R4|a2-serial-basic-source-replay-20261016|FAIL retained,117.875s|Joint planner needs bounded fix; no larger budget|
|R1/R2/R3|a2-context-dimension-live-regression-20261016.xml1220PASS110.07s|Current local regression|Not actual whole Basic output/live|
|R2|wet-core c8fdc9b0 native46pages PASS|PASS bounded retained source|Not Basic/current full API matrix|

## Verification Log
Ruff passes all changed production/service/golden/live-consumer files.
Initial native A2 synthetic positive control lacked actual wall geometry;
reader correctly failed its independent two-axis proof. Added real synthetic
wall vectors to both DXF/PDF; did not weaken reader. Initial live consumer
missed math import; failing controls retained and corrected before rerun.
Earlier1021regression PASS174.94s belongs before coordination selection fix;
current broader regression passed1220tests110.07s,245deselected mapper tests
outside the targeted selection, no skips. It includes full annotation/truth
and golden live-contract modules plus targeted mapper controls. These green
tests do not override the retained Basic runtime failure.

## Visual And Runtime Evidence
Wet-core dimension fix ZIPc8fdc9b0f79229e99c3a037ea6d52f8abb86d63d3cf33ffe18a72e4c87024c4c
now has fresh4discipline AutoCAD clean AUDIT/save/reopen/publish, A8/E27/P9/S2.
scratch/acceptance-runs/native-dimension-measured-wetcore-20261016/independent-verdict.json:
46sheets PASS; drafting, scale/model projection, panel and sanitary cells PASS.
Source drawing model, source map, dimension source/label maps, calculation
audit, electrical topology, panel model and gaps proofs are byte-identical to
the old failing2ac797c4 package. Only rendered layout/verdicts changed.
No canonical Obsidian house images replaced with these source variations.

## Known Risks
Larger paper increases search space and can expose a different blocked label;
keep all hard ink checks and wall-clock limits. Contract fit reserves and final
actual ink must both be tested. Test PASS is not generation/native/live PASS.

## Unverified Items
Basic complete generation/native A2, current complete-source API matrix/Solar,
exact historical sanitary hash RCA, exact-SHA cloud/live/UI/isolation/cleanup,
business PDF/XLSX/BOQ and catalog-price lineage remain OPEN.
