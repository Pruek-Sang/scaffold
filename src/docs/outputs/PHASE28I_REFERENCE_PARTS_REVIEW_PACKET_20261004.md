# Phase 28I Reference Regions And Native Fixture Part Checks

Historical checkpoint: the hashes and 143-case result below precede later
analytical curve/plane checks. Read PHASE28I_CURVE_ORACLE_REVIEW_PACKET_20261004.md
for the current working-file hashes, 161-case regression, architecture/lint
results and remaining deployed/native gaps. Do not overwrite these old receipts.

Date: 2026-10-04. Worker/reviewer: Artesia.
Status: IN EXECUTION / NEEDS_EVIDENCE.
Canonical workspace: D:/Linux_Work/SCAFFOLD_canvas_detail.
Scope: existing tasks 21.4, 27.3, 36.5. Large inherited dirty worktree retained.

HEAD: 299a94b6693ba2fc1a2620d8b5be5b0708818763 plus uncommitted changes.
Final working-file/evidence SHA-256 (not a deployed commit):

| File | SHA-256 |
|---|---|
| cad_truth_gate.py | fb926a6de24a7bc14e776aa767131431b9ad731d1deaf4d842d16fc98b3257e0 |
| test_phase28_mep_dxf_mapper.py | b892a6c496ff24220fc4a8ba7656c5b8ba41899092496c345dd0d77de30326d3 |
| mapper-and-truth-regression.xml | b815339ece97440d0415f1bec2d71c7313269362a19e94b6f545c8e31fb6b137 |
| native-part-diagnostics-final.xml | 416c8b4cad3a4ca75e9596e552943386f35b5b45ebe1e4a0fc7cde4d1242f5d1 |

## Authority References

- AGENTS.md and .planning/phases/28-engineer-ready-cad-cross-artifact/28-CONTEXT.md.
- .planning/ROADMAP.md and STATE.md: historical checkpoints are not current proof.
- Goal attachment and PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md 6.7.9-10.
- SCAFFOLD_CAD_QUALITY_GATE.md, LIVE_ACCEPTANCE_TEST_PROTOCOL.md,
  REVIEW_PACKET_CONTRACT.md and THIRD_PARTY_2D_REFERENCE_POLICY.md.
- The existing 25-row baseline matrix remains in
  PHASE28I_CLOSURE_EXECUTION_20260909.md. This checkpoint establishes no new
  current-SHA deployed PASS for any row.

## Acceptance Contract

R1 MUST: each IngeTrazo locator is tied to a pinned PDF hash and an actual crop.
R2 MUST: crop inspection identifies applicable grammar and excluded context.
R3 MUST: a native sanitary part can neither disappear nor move nor be replaced
with a duplicate while identity/role metadata remains unchanged.
R4 MUST: the oracle reports sheet, fixture and missing/displaced/duplicate part.
R5 MUST: existing mapper/truth behavior is checked for regression.
R6 MUST: the strengthened oracle is reachable from live delivered-byte checks.
R7 MUST: actual deployed/native/human completion evidence is required to close
the full goal; source inspection establishes reachability only.

## Changed Files

- src/docs/outputs/phase28i-reference/INGETRAZO_2D_REGION_REGISTER_20261004.json:
  reviewer-owned 12 regions across four pinned PDFs, feature/recipe/sheet
  mappings, limits and explicit product NEEDS_EVIDENCE.
- scratch/inspect_ingetrazo_reference_regions.py: validate source against both
  the register and upstream manifest; render original PDF clips and hash them.
- src/backend/app/services/generators/cad_truth_gate.py:
  _verify_sanitary_contours independently matches normalized native LINE
  endpoints within 1 mm, one-to-one, in either endpoint order. It checks
  flush mark, tap stem/handle, sink rim mark, shower arm/spray and drain grate.
  Missing/displaced parts and duplicate/unexpected strokes fail.
- src/backend/tests/services/test_phase28_mep_dxf_mapper.py:
  15 delete/move/duplicate controls for five fixture kinds with rotation.
  Reuse the existing contributor and oracle; no new acceptance scenario.
- Canonical plan: link instantiated register and this execution checkpoint.

## Evidence Matrix

| Requirement | Evidence | Status / limit |
|---|---|---|
| R1 | region register and scratch/ingetrazo-2d-review-20261004/regions/region-receipt.json | Local reference integrity established; all four PDF hashes agree |
| R2 | 12 actual crop images visually read; seven adjusted regions re-read | Local reference review recorded; perspective/photos/people/context excluded |
| R3-R4 | native-part-diagnostics-final.xml, actual generated entities mutated with tags retained | Final 31 focused checks passed after binding and precise-error corrections |
| R5 | mapper-and-truth-regression.xml | 143 passed, no failures/skips, 244.43 seconds; local scope only |
| R6 | scratch/test_live_file_open_artifacts.py calls verify_cad_package_truth; it calls build_discipline_cad_truth_report, which calls _verify_sanitary_contours | Code reachability confirmed; deployed execution not yet performed |
| R7 | No new deployed/native/human proof this checkpoint | NEEDS_EVIDENCE; full goal remains active |

## Verification Log

Commands from src/backend:
- py -3 -m pytest tests/services/test_phase28_mep_dxf_mapper.py -k identifies_missing_or_displaced_native_part -q --tb=short:
  initial red execution showed undetected parts and weak diagnostics.
  One WC duplicate test setup had no second LINE; corrected to add a duplicate
  stroke before relying on that control. Do not count that setup error as
  evidence of a production defect.
- Focused sanitary shape/part tests: 31 passed, 37 deselected.
- Final focused recheck after lint binding correction: 31 passed in 1.97 seconds.
- Final diagnostic recheck: 31 passed; the raised error and structured failure
  evidence both identify the affected sheet/fixture/part. The broader 143-case
  run preceded this diagnostic-string-only refinement.
- Full mapper + Phase28I truth contract regression: 143 passed in 244.43 seconds.
- Ruff on both touched files: failed on inherited file-wide lint debt.
  Two newly introduced loop-variable binding warnings were fixed. No blanket
  suppression or broad unrelated autofix applied; CI lint is still unproven.
  Final measurement: 72 diagnostics across the two files; zero in the new
  oracle/test regions. This is not a whole-file lint PASS; resolve the inherited
  branch debt before CI/deployment rather than bypassing the required job.
- git diff --check on touched source/tests: exit 0.

Commands from repo:
- py -3 -X utf8 scratch/inspect_ingetrazo_reference_regions.py: exit 0;
  four source hashes validated, 12 crops rendered, total 1,822,880 bytes.
  The receipt records register hash and individual crop hashes.
- All 12 crops viewed. Bounds enlarged where relevant leader text was clipped;
  incidental adjacent insets/photos are expressly excluded from the feature.

## Visual And Runtime Evidence

Reference inputs are not product screenshots. Crop review does not score
generated A/E/P sheets. Mutation tests operate on generated native entities,
not a fake acceptance PNG. The native 1 mm stroke check is model-space
metrology, distinct from paper scale/readability/hatch/curve assessment.

Live chain already reads downloaded ZIP bytes via verify_cad_package_truth.
The next candidate live run will exercise this strengthened function; current
production does not gain this code until reviewed CI/deployment occurs.

## Known Risks

The part landmarks describe the existing preliminary sanitary contour recipe.
A future catalogue recipe must version its independent oracle expectation.
This change checks LINE details; it does not complete bowl curvature, port
topology, per-view source inventory, physical print visibility or human review.
Existing separate shape/coordinate/visibility checks remain mandatory.
Source anchor circle is not proof of a physical outlet.

## Unverified Items

Full house source and related formulas/BOQ; original Obsidian reference hashes
and every atomic required feature; all applicable drawing recipes; actual
native ink/readability at true scale; selected-run UI/account isolation;
GCS-primary transport/cost preflight; current deployed tests, user and engineer
review. No Phase PASS, construction approval or deployment is claimed.

## Cost Ledger

Reference crop bytes: 1,822,880 (~1.74 MiB), stored locally.
Actions uploads: zero. GCS writes: zero. New cloud runs: zero.
Local focused tests reuse native entities; no paid generation per mutation.
Normal/full proof caps and retained evidence obligations are unchanged.
