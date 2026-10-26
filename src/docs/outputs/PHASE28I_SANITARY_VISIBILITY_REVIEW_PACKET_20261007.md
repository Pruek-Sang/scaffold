# Phase 28I Sanitary Native-Part Visibility Review

Date: 2026-10-07. Status: PARTIAL_LOCAL / FINAL_NEEDS_EVIDENCE.
Workspace: `D:/Linux_Work/SCAFFOLD_canvas_detail`.
Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`; edits uncommitted.
Authoritative plan: the user attachment `2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`
and `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`.

## Acceptance Contract And Scope

Existing 28I sanitary per-instance detail and independent mutation requirements
remain mandatory. Actual recognizable WC/basin/shower/drain parts must survive
DXF readback and be visible in their sheet's active orthographic rectangular
viewport. Names, role tags, source dimensions and generator verdicts alone
cannot certify missing printed geometry. Scale/source invariants and all
native/live/human gates remain mandatory; this packet closes none of the full
reference-detail or Phase gates.

## Reproduced Defect And Fix

The existing native-contour checker correctly identified curve/stroke geometry
but did not check visibility. Fourteen actual serialized DXF mutations initially
falsely passed: hidden part/anchor, off/frozen/nonplot layer, viewport-frozen
layer, inactive viewport, out-of-view geometry, white entity/layer, transparent
entity/layer, missing layout and unregistered layer. Two later red controls
exposed unsupported perspective/nonrectangular viewport acceptance.

`cad_truth_gate.py` now checks each independently identified contour/stroke and
connection-reference circle against actual entity/layer/viewport state and
geometric bounds. Failures identify sheet, fixture and reviewer-owned part
name plus the visibility cause. ACI 7 remains valid for native white-paper
plotting; white true-color and complete effective transparency are rejected.
Geometry identification still does not rely on declared `contour_role`.

Existing direct tests now have real registered fixture layers, named sheet
layouts and active viewports, instead of loosening the oracle for missing
plot setup. Equivalent vertex order and absent role-tag positive controls are
retained. No renderer geometry, source footprint, route, load, quantity, price,
calculator, API or auth behavior changed in this slice.

## Requirement Matrix

| Requirement | Implementation | Evidence | Status / Remaining |
|---|---|---|---|
| R1 Hidden native detail cannot pass | `_sanitary_part_plot_failure` called on matched parts | 14 red visibility + 2 red viewport controls; final selected regression | LOCAL_PASS; not complete native ink proof |
| R2 Explain missing instance/part | Native shape/stroke landmarks and explicit failure reason | All mutation assertions require exact sheet/fixture/part | LOCAL_PASS |
| R3 Preserve editable shape/source/rotation | Existing contour oracle and no-role/order controls retained | 208 full MEP/truth tests before package-test expansion; final 265 selected guards | LOCAL_PASS within tested cases |
| R4 Same real ZIP reader as live | Existing `verify_cad_package_truth` | Scenario-B actual generator ZIP, 27 fixture views; four corrupt member controls | LOCAL_PASS; no deployed UI claim |
| R5 Bind native output to exact bytes | Retained native readback utility | 24 fixture views; 16 source/DWG/log/PDF/image hashes | PARTIAL_LOCAL; reused native TEST output, no fresh native execution |
| R6 Reference >=80 every mandatory category | Per-sheet/per-instance native/human review | P-701/P-702 retained native images visually inspected; no complete rubric | NEEDS_EVIDENCE |
| R7 Exact-SHA cloud/UI/isolation/human | Existing mandatory execution path | Not executed here | NEEDS_EVIDENCE |
| R8 Economical evidence | Existing export registry reused; local-only receipts | 13 run artifacts/receipts, 1,714,780 bytes; no uploads | LOCAL_MEASURED; not cloud bill proof |

## Verification Receipts

- `scratch/sanitary-visibility-red-20261007.xml`: 14 FAIL, exposing false-green acceptance.
- `scratch/sanitary-visibility-unsupported-view-red-20261007.xml`: 2 FAIL before viewport hardening.
- `scratch/sanitary-visibility-green-20261007.xml`: first sanitary suite 73 PASS.
- `scratch/sanitary-visibility-regression-20261007.xml`: 208 PASS, zero skips, 286.04s.
  This ran before the four real-package mutation assertions and final two viewport cases were added.
- `scratch/sanitary-visibility-package-final-20261007.xml`: expanded existing Scenario-B
  integration 1 PASS, 101 deselected, 34.80s. One export, four in-memory mutations;
  calculator output unchanged. Initial run had a missing basetemp parent setup
  ERROR; creating the owned directory fixed setup, not a product bug.
- `scratch/sanitary-visibility-live-consumer-20261007.xml`: existing live acceptance
  contract suite 160 PASS. These are local anti-forgery/consumer tests, not live execution.
- `scratch/sanitary-visibility-final-guards-20261007.xml`: final state 265 PASS,
  105 deselected, zero selected skips, 54.36s. Selector: `sanitary or cad or native`
  over existing MEP, CAD truth contracts and live acceptance contract files.
- Ruff on both changed code/test files and the readback utility: PASS.
- Scoped `git diff --check`: PASS; no inherited edits reverted or staged.

## Actual Native Readback And Limits

`scratch/probe_sanitary_visibility_truth.py` checks retained source ZIP/member,
reopened DWG, audit logs, actual native PDF and the complete ten-page sanitary
render inventory against their saved hashes. It calls the same current
downloaded-byte truth reader used by live file-open. It writes a scoped
diagnostic receipt, not a final acceptance artifact or new CI job.

Exact source ZIP:
`scratch/acceptance-runs/phase28i-current-cad-readability-20261007/packages-note-rail/PT-CAD-QC-001_FLR-PLAN-DXF_local.zip`
SHA-256 `8b59e652c1ff67ed4fd89fc87d5170c519825f688de9600bd0477b7bdf17eeee`.
P DXF SHA-256 `1000aba0892f810b5788b1ff32f811b612e08ce17cb15da95b1e400df362d84a`.
Native output root is the sibling `native-note-rail/`.

Final receipt: `scratch/sanitary-visibility-retained-native-final-20261007.json`.
Sanitary contours/visibility: PASS, 24 fixture views. FULL CURRENT TRUTH: FAIL,
because this older canonical package lacks wall/slab cut fills introduced after
its native execution. This is not silently waived or classified as current
regenerated output. No source/ZIP/PDF/PNG bytes were edited to obtain this result.

P-701/P-702 images show the actual curved rim/seat, cistern, taps, shower arm/head
and grating; the second detail is rotated. Visual inspection by this agent is
not user approval, engineer sign-off, full reference rubric or proof of every
native printed primitive. Occluding geometry, full ink/CTB/contrast behavior,
all remaining A/E/P detail and related PDF/XLSX/BOQ/source truth remain open.

## Exact Final Working Hashes

| File | SHA-256 |
|---|---|
| `src/backend/app/services/generators/cad_truth_gate.py` | `961eaf0b963a16d55576f6b9ec06a27bead6680031e5c406d3b2aca0e74e1cb6` |
| `src/backend/tests/services/test_phase28_mep_dxf_mapper.py` | `f6dfcdd2f6dfdafeb48364183902229555ca7982f6e99c1752e29964e19f5e6a` |
| `scratch/probe_sanitary_visibility_truth.py` | `d884002989d95925269ea5ae2cdff1b60ef4d5d0326d0a5d89bdc925c5a5caa1` |
| Final guards XML | `dbc0134abc87702b2477d645527071142074d02a99a222b2384f46567c021a04` |
| Final retained native readback JSON | `72eb1546246d78185987612876195d7d8be9d8c6a29f441f64045e099a2223e0` |

Self-review completed within this slice. External reviewer PASS, deployment,
fresh native GUI edits, cloud execution and final human acceptance are not
claimed. Goal remains active with its original full scope.
