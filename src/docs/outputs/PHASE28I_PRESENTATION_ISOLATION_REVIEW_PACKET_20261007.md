# Phase 28I Presentation Isolation And Native Before/After

Date: 2026-10-07. Status: PARTIAL_LOCAL / FINAL_NEEDS_EVIDENCE.
Worker/reviewer: Artesia, self-review; no external reviewer PASS claimed.
Workspace: `D:/Linux_Work/SCAFFOLD_canvas_detail`.
Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`; inherited dirty tree,
current changes uncommitted. No new worktree, phase, staging or deployment.

## Authority References

User attachment `2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`,
canonical `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`, `AGENTS.md`,
ROADMAP/STATE, active `28-SPEC.md`, `28-CONTEXT.md`, `28I-PLAN.md`,
`SECOND_BRAIN_AGENT_OS.md`, `50_LLM_WIKI/ecc-to-scaffold-workflows.md`,
`SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md`, `SCAFFOLD_CAD_QUALITY_GATE.md`,
`LIVE_ACCEPTANCE_TEST_PROTOCOL.md` and `REVIEW_PACKET_CONTRACT.md`.

## Acceptance Contract

- R1 MUST: actual P-401 viewport contains no foreign fixture/route table.
- R2 MUST: non-WCS presentation relocation preserves relative geometry,
  physical WCS plans, source values, identifiers, scale and editable entities.
- R3 MUST: the drafting gate detects visible foreign/untagged presentation ink
  with sheet, entity type, handle, layer and owner diagnostics. Reused WCS plan
  context remains valid; do not filter foreign geometry out of inspection.
- R4 MUST: the existing native producer/final live consumer carry a complete
  hash-bound isolation receipt. Omitted/forged receipts and actual leaked ink
  fail on re-reading the same downloaded ZIP, without an additional cloud job.
- R5 MUST: exact native before/after, source truth diff and evidence size are
  recorded without representing TEST fixtures as deployed Brief output.
- R6 MUST, still OPEN: full reference detail, connected riser topology,
  schedule content, variation matrix, real UI, deployment and human sign-off.

## Reproduced Defect And Repair

The retained genuine AutoCAD P-401 image visibly contained the clipped right
side of P-601. Actual viewport geometry/layer readback found 17 own entities
plus 25 P-601 entities. The old general drafting score did not catch this.
Applying the new gate to the original bound native bytes now produces a hard
composition FAIL with `IG-CRIT-VIEW-CONTAMINATION`, even though the sheet's
average score is 80. It is not permissible to average away this failure.

The existing generator added a 100,000 mm presentation-bay translation to
legacy source diagram cursor offsets. The sanitary riser consequently landed
near the next fixture table, whose canonical P-ANNO layer is shared. Source
selection itself was correct. Do not solve this by adding per-sheet layers or
by hiding foreign objects from the oracle.

The existing presentation allocator now subtracts the diagram's measured
center before translating to its bay. Only non-WCS diagrams/schedules/views
are rebased; source-relative distances are unchanged. Floor/site/roof/MEP
WCS plans and wet-room details receive no presentation translation.

## Changed Files

| File | Owner/change |
|---|---|
| `discipline_dxf_package.py` | Existing presentation-bay translation, not a generator rewrite |
| `cad_rendered_drafting_gate.py` | Actual visibility/ownership hard fail and cheap serialized isolation report |
| `test_phase28_mep_dxf_mapper.py` | Extend existing real ZIP integration across all contracted sheet metrics |
| `test_phase28i_cad_truth_contracts.py` | Five actual serialized visibility controls and four offset/WCS controls |
| `build_cad_rendered_drafting_evidence.py` | Existing native producer stores isolation reports and propagates failures |
| `assert_live_acceptance_evidence.py` | Final consumer re-reads bound ZIP/DXF and compares complete receipts |
| `test_live_acceptance_test_contracts.py` | Existing wiring guard plus eleven runtime consumer cases |
| `probe_presentation_isolation.py` | Local diagnostic binding real native artifacts and unchanged source proofs |

No orchestration, calculator, business PDF/XLSX, endpoint, authorization,
source fixture/route geometry or DB behavior was edited in this slice.
Other inherited dirty changes remain intact.

## Evidence Matrix

| Requirement | Evidence | Status / Remaining |
|---|---|---|
| R1 | Original native FAIL: 25 foreign entities; regenerated native image clean | LOCAL_NATIVE_PASS for this fixture, not P-401 full closure |
| R2 | Six byte-identical source proofs; package truth 100; WCS/offset controls and existing regression | LOCAL_PASS within measured cases |
| R3 | Foreign and untagged controls initially falsely PASS; frozen/outside/reused-context controls retained | LOCAL_PASS |
| R4 | Same live consumer rejects original and forged-clean original receipts, accepts current bound ZIP | LOCAL_PASS; wiring updated, cloud job not executed |
| R5 | Fresh actual AutoCAD A/E/P: 28 pages, zero open/reopen AUDIT errors; 46 artifact hashes | LOCAL_NATIVE_PASS, no human GUI sign-off |
| R6 | Not demonstrated by general drafting scores or this canonical TEST fixture | NEEDS_EVIDENCE |

## Verification Log

All commands ran in the canonical workspace. Pure tests use
`SCAFFOLD_SKIP_DB_SEED=1`; this is not DB or live proof.

- `pytest test_phase28i_cad_truth_contracts.py -k isolated_presentation`:
  initial two false-green defects plus three missing-field positive controls;
  red XML `presentation-isolation-oracle-red-20261007.xml`. New controls 5 PASS.
- Existing generated ZIP integration, before placement fix: FAIL P-401,
  25 foreign entities; `presentation-isolation-package-red-20261007.xml`.
- Placement/visibility/package focused selection: 10 PASS, 209 deselected.
- Full existing MEP + CAD truth contracts: 219 PASS, zero skips, 319.45s;
  `presentation-isolation-regression-20261007.xml`. This predates the final
  report-helper extraction; final contracts below cover the resulting helper.
- Final CAD truth + live consumer contracts: 286 PASS, zero skips, 13.56s;
  `presentation-isolation-final-consumers-20261007.xml`. These are local
  consumer/anti-forgery tests, not execution of deployed acceptance jobs.
- Eleven consumer cases cover valid receipt, missing receipt, forged checks,
  real foreign/untagged ink with forged zero counts, wrong ZIP hash, duplicate
  inventory, missing viewport, perspective, nonrectangular clipping and wrong
  direction. Initial wiring run failed because the new checker was absent;
  do not classify those missing-function failures as eleven product defects.
- `probe_current_cad_native.ps1`: actual AUDIT -> DWG -> reopen AUDIT -> plot,
  all three manifest members; A 9, E 9, P 10 pages. No required member skipped.
- `inspect_current_cad_native.py`: old bound native package FAIL P-401;
  new bound native package drafting/scale PASS 28/28. All mandatory categories
  pass this generic reader; this does NOT certify reference detail >=80.
- `probe_presentation_isolation.py`: current source truth 100, old and forged
  receipts rejected, current receipt accepted; final diagnostic PASS.
- Ruff on eight source/test/utility files: PASS. Scoped `git diff --check`: PASS.

## Visual And Runtime Evidence

Before ZIP SHA-256:
`8b59e652c1ff67ed4fd89fc87d5170c519825f688de9600bd0477b7bdf17eeee`.
After ZIP SHA-256:
`8ec02ff0d7747d6b6d1293847bc8881540285389eb17d6c672c18fa175073f41`.
Both source model hashes:
`261e1ef9be6335d76aa895c0ae5358cd9da3048b299db55f50ce6ea0230a2b4c`.
Project/spec/run/export TEST IDs match exactly. Source model, truth manifest,
calculation audit, electrical topology, panel model and cross-artifact trace
are byte-identical, not just equal summary numbers.

Before P-401 image:
`scratch/acceptance-runs/phase28i-current-cad-readability-20261007/native-note-rail/p-sanitary-rendered-layouts/layout-06.png`.
After P-401 image:
`scratch/acceptance-runs/phase28i-presentation-isolation-20261007/native/p-sanitary-rendered-layouts/layout-06.png`.
Agent visually inspected both full-sheet images at the same native output size.
The after image contains the same riser, without the foreign fixture table.
It remains too basic for complete riser topology/reference-detail acceptance.

Current source/native root:
`scratch/acceptance-runs/phase28i-presentation-isolation-20261007/`.
Before/after reports:
`scratch/presentation-isolation-before-native-20261007.json`,
`scratch/presentation-isolation-after-native-20261007.json`.
Final exact binding/truth diff/consumer receipt:
`scratch/presentation-isolation-native-truth-diff-final-20261007.json`.
It binds source members, DWGs, open/reopen logs, PDFs, plot logs and all 28 PNGs.
Earlier generic canonical native scores are superseded for this defect; their
original artifacts have not been edited.

## Cost Ledger

Fresh owned package/native directory: 97 files, 8,681,647 bytes.
Forty-six bound native artifacts: 6,181,167 bytes (included in that directory,
not additional storage). Reports/JUnit and local utility are small local files.
The original before package/native evidence was reused. One new diagnostic
canonical export/native set, no new cloud acceptance job or upload.
Actions upload bytes 0; GCS upload bytes 0; no cloud download or budget claim.
Normal 200 MiB/run and pending real monthly cost/WIF requirements stay intact.

## Exact Working-Tree Hashes

| File / receipt | SHA-256 |
|---|---|
| `cad_rendered_drafting_gate.py` | `f67065b429a809c167b8793c394ac1c78fa9ce8e69b64d69be1cb9bdaea62b14` |
| `discipline_dxf_package.py` | `e2e2465e6a78ecb11699ad1bca166bc050e4675f5003d289a7719b71247b79bd` |
| `build_cad_rendered_drafting_evidence.py` | `1310489c0b0a2513e2f14f2e1be4818a8fce11e93a6dd6015b56f8510d26b2c6` |
| `assert_live_acceptance_evidence.py` | `d6ce3b895876d5d703a1088718135347841eb1c1fc3cfaad7b59a96f054d3af5` |
| `test_phase28i_cad_truth_contracts.py` | `37c67d2f7390b51a488d4ad990d180b9c91423ec1306db9c32831cc460ecc8c6` |
| `test_phase28_mep_dxf_mapper.py` | `13d2854396d17a8be2260f2df1b5067b2af1750cd4e63df15c87ac1241ee9b8a` |
| `test_live_acceptance_test_contracts.py` | `305482818aa1e8a1b0d120cf3289f39ab78094f98916b66fcf7a7f1f61ef227e` |
| `probe_presentation_isolation.py` | `b5fd62582f09142a55d7e6e02385272f2e7ce1c3cbccfa20e60da25a75f3b384` |
| Final native truth diff | `c47297173072b954126f053f9337d0a5bb42f36b3ac900a5f35f9c90a141fee9` |
| Final consumer XML | `112f77c828eb1fa9a5abb0a241d44e666d2e241da48cf591a7eb7c68cbcb7660` |

## Known Risks And Unverified Items

The 100,000 mm bays are not a universal packing proof for arbitrarily oversized
presentation geometry. Actual variations must remain hard-gated for foreign
ink/clipping; no declared bay spacing or score can replace native visibility.
This change rebases all existing isolated presentation kinds; current canonical
native checks cover them, but deployed and complete variation coverage remain
mandatory. The before package predates inherited section-poche work: do not
attribute every A-sheet image difference to this bounded placement patch.

P-401 still lacks complete branches/terminals and source-backed connectivity.
P-601/P-602 still require full human names/catalog/quantity and route endpoints,
length bases/BOQ reconciliation. Native full reference rubrics, every changed
layout human inspection/editability, complete real Brief journey, selected-run
Documents/Canvas, account isolation/cleanup, current-SHA CI/CD, GCS roundtrip/
real cost and merge are OPEN. No LOD350, construction, Phase closure or external
reviewer approval is claimed.
