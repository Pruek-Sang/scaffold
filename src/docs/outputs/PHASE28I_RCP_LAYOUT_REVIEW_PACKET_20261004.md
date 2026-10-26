# Phase 28I RCP Layout Review Packet

## Task Identity

2026-10-04, Artesia implementation/self-review, existing 28I-22/25/26/36/37.
Workspace: D:/Linux_Work/SCAFFOLD_canvas_detail. Base HEAD:
299a94b6693ba2fc1a2620d8b5be5b0708818763. The working tree has inherited changes;
file hashes below identify this local checkpoint, not a deployed commit.
Delivery: NEEDS_EVIDENCE. Latest bounded local repair is recorded below;
the earlier red checkpoint is preserved. No deployment or Phase acceptance.

## Authority References

AGENTS.md, .planning/STATE.md and ROADMAP.md, Phase 28 SPEC/CONTEXT/28I-PLAN,
SECOND_BRAIN_AGENT_OS.md, LIVE_ACCEPTANCE_TEST_PROTOCOL.md,
REVIEW_PACKET_CONTRACT.md, SCAFFOLD_CAD_QUALITY_GATE.md, and
PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md sections 6.7.11-6.7.12.
The Goal attachment has the same amended sections; it does not replace these
runtime receipts. User-authorized review is Artesia self-review, no other agent.

## Acceptance Contract

- R1 MUST: readable RCP labels do not collide with room/dimension text or visible boundaries.
- R2 MUST: every label identifies the correct source device; remote labels require unambiguous leaders.
- R3 MUST: fuller live-B source rooms export without regression; device anchors/calculations remain authoritative.
- R4 MUST: actual deployed UI downloads, parser/native detail checks and same-run document parity are proven before acceptance.
- R5 MUST: a missing check or a native transport PASS cannot hide a rendering/export failure.
- R6 SHOULD: reuse retained artifacts and focused mutations without extra cloud generation/upload.
- NON_GOAL: change loads, light counts, physical device positions, pricing, auth or business calculations.

## Changed Files

Historical boundary-only checkpoint: these hashes and the following matrix
predate the latest repair below. They remain red/baseline evidence, not the
current file identities. These files include earlier inherited edits; the delta
is RCP annotation fitting, independent boundary detection and its controls.

| File / owner | Bounded change | Current SHA-256 |
|---|---|---|
| discipline_dxf_package.py / generator | RCP measured text/symbol/segment obstacles and finite candidate search; explicit overflow instead of least-conflicting output | 88fe40b5df9f6d264da033f1b9a0d573ed262af9300c46f8cedbe279992f793f |
| cad_rendered_drafting_gate.py / independent gate | RCP planar line/closed-polyline boundary collision metric and hard readability failure | 42ba7788ede6f4238b5643f42bc9e01c7dd0a1a8b8c363129daaae455a039dcd |
| test_phase28_mep_dxf_mapper.py / existing services tests | Correct coplanar XY overlap assertions; rotated B/C actual package controls | d7f611b3cefe782bcef2a35b16589a67a58cd3c9876152862adcc64f86f1effd |
| test_phase28i_cad_truth_contracts.py / existing truth tests | Clear/colliding LINE and implicit closing-edge controls | 0401669d5f09ea00e00400fb922a01e3fe7412d509735f17e38b4fcedf5fa483 |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Retained sparse B/C red/green exports and stricter boundary report | Focused 2 failed -> 4 passed; native generic 111/111 | NEEDS_EVIDENCE | All visible source boundaries/actual native glyph clearance not proven |
| R2 | MUST | Current B/C native E-101 pages | External labels observed without explicit leaders | FAIL | Source association and routed leader acceptance required |
| R3 | MUST | rcp-final-regression.xml | 167 tests: 166 passed, 1 failed, no skips/errors | FAIL | Full-room live-B CAD_TEXT_LAYOUT_OVERFLOW |
| R4 | MUST | Native local 4 synthetic scenarios/12 discipline files/111 pages | Actual AutoCAD transport PASS only; golden 136 passed | NEEDS_EVIDENCE | Real UI-downloaded production bytes, complete native parts/ink and PDF/XLSX/Canvas parity |
| R5 | MUST | Current packet preserves generic native PASS and full-suite FAIL separately | Source/XML/report reread | PASS | This is reporting discipline, not product acceptance |
| R6 | SHOULD | Local retained directories measured | 38,619,744 and 37,762,932 bytes | PASS | These are not whole CD/monthly cloud-cost measurements |

## Verification Log

Retained execution receipts were reread with structured PowerShell XML/JSON
parsers and Get-FileHash. No tests were silently rerun, skipped or downgraded
by this packet. No cloud test, deploy or evidence upload occurred.

| Artifact relative to scratch/acceptance-runs/ | Result / SHA-256 |
|---|---|
| phase28i-rcp-collision-20261004/rcp-boundary-red.xml | 2 failures; 2487492885c40714129991566db5f61bb37590da558f01e7efefa528c7be7a90 |
| phase28i-rcp-collision-20261004/rcp-boundary-green.xml | 4 passed; ab15fa83fcf3951d7dff844d9058a3cdcd11503677289e5bbaa1c3dc369313bb |
| phase28i-rcp-collision-20261004/rcp-final-regression.xml | 166 passed/1 failed, 374.784 s; 5f92541e70f1ed64a46c0b220182a21efd7f09105d596487027584d1edcc6047 |
| phase28i-rcp-collision-20261004/native/cad-rendered-boundary-red.json | Upgraded reader rejects 7 retained RCP sheets; 37e42b61e24418f47bd3a75510d540508c66c641ad7f33173cec4a17798d3fc2 |
| phase28i-rcp-boundary-20261004/golden-regression.xml | 136 passed, no skips/errors; 78b8149d79628673e2caf8905211784cd99a2919f3ef31b5f0ab9880aaf734e7 |
| phase28i-rcp-boundary-20261004/native/native-autocad-verdict.json | Local transport PASS; 9da07f524def1ba9711ec9d0eea4c9faed3ea733b9cb7d83587651c95926b75b |
| phase28i-rcp-boundary-20261004/native/cad-rendered-drafting-verdict.json | Generic local 111-page PASS, not full detail acceptance; 232a74ad77c848abf993df4b29f49c74dfb87e0ae27b9fc38f2216c53d195a48 |

## Visual And Runtime Evidence

Current native pages: phase28i-rcp-boundary-20261004/native/
b-e-electrical-rendered-layouts/layout-02.png and
c-e-electrical-rendered-layouts/layout-02.png. These are actual local AutoCAD
plots, not reference-image substitutions. Their synthetic B/C source does
not represent the fuller live-B room-program test. Two inspected pages do
not establish human review of every native page.

The failing existing regression is
test_live_scenario_b_room_program_fits_readable_sanitary_scales; generator
_reflow_rcp_device_annotations rejects device
c46edbe4-111c-55e2-b02f-dae0369a9ed6 with CAD_TEXT_LAYOUT_OVERFLOW.
Finite candidate search is the failing path; exact obstacle/source diagnosis
and deterministic overflow repair are still required, not assumed complete.

## Known Risks

The amended boundary predicate now covers untagged visible LINE/polyline
edges and closing edges; eight cheap clear/collision controls protect it.
Per-device names/references and explicit leader endpoints are checked from
actual DXF geometry. Entire source-instance omissions still need the separate
frozen-source inventory oracle; PNG aggregate ink is not a per-part proof.
Native E-602 footer clipping remains an earlier observed gate blind spot.
Empty PDF text extraction for SHX vectors must not bypass native ink checks.
Historical green/red receipts do not replace the final 176-case result below.
Raw DXF timestamp differences are not
engineering parity evidence; no new complete calculation/workbook diff exists.

## Unverified Items

Deployed fuller-source export/label/leader proof; post-roundtrip per-part
geometry and native visible ink; exact-SHA
deployed UI/file-open/native execution; account isolation and owned cleanup;
same-run PDF/XLSX/Canvas truth; all-sheet human/native editability approval.
These mandatory gaps prevent delivery PASS, merge or Phase 28I closure.

## Latest Bounded Repair Checkpoint

2026-10-04, same dirty worktree/base HEAD; not a committed/deployed SHA.

RCA: the retained fuller-B reproduction identifies a Parking light's label
overflow in the second normalized reflow. MTEXT default width wrapped a
two-line label into a taller envelope; RIGHT candidates still used attachment
LEFT. Repair uses measured font width and explicit attachment, source-room
candidate bounds, then joint room/device paper rails with individual leaders.
Physical symbols, source room/circuit assignments and calculations are not
moved or recomputed. A no-fit/no-route case still fails explicitly.

The stricter intermediate suite failed 2/172: a mechanics fixture omitted the
required source room ID, and an old assertion counted labels only in model
space. The fixture now supplies its existing r1 identity; the latter check
reads both spaces and preserves exact source label/count/uniqueness assertions.
Codes such as L-C-01-1 remain unchanged, distinct from circuit C-01. The
rendered reader obtains expected labels from hash-verified DrawingSet bytes,
not the emitted label. No assertion of physical light count or PDF code was
removed. Seven external-label mutations and the old room-label mutations reuse
the same export; wrong alias/name, deleted leader/text, wrong dot/anchor and
detached landing are rejected. Untagged visible boundary controls also fail
without relying on a marker declaration.

### Current File Identity

| File | SHA-256 |
|---|---|
| discipline_dxf_package.py | aef21598b97e3b91ca67886597913d489edc39130865a67b867282090a65373a |
| cad_rendered_drafting_gate.py | abaf115f3a3001a0c3c5d64310002f154dd2c0a7446cafdf7db3c0dcb23e7bfa |
| sanitary_annotation_layout.py | 34db5cede89b1fa86c25f0dadc59effbd4e4c0a4437c2e6fbb11bbb4f21045a4 |
| test_phase28_mep_dxf_mapper.py | 9b4d766af1312e79b24932b7d59272fe6425298069604da7c9e9022cf9ae294e |
| test_phase28i_cad_truth_contracts.py | 7073c47823bcf78a5dea04efab9d03b30599fb931a3a68e6ed95cfcd2582483d |
| test_sanitary_annotation_layout.py | 275d419f06c16fcb791c519a9c4fa89ed7ff2dac113e43c15119ab8ee2d2026c |
| scratch/diagnose_rcp_annotation_overflow.py | 95df6dbd8cea6e1c2b1a7a948b46af54318d6fced1c12ac2f91597649d3e4449 |

### Current Evidence Matrix

| Requirement | Verification | Status | Remaining gap |
|---|---|---|---|
| R1 | Full regression, untagged-edge controls, seven synthetic RCP sheet metrics | LOCAL_ONLY | Complete native per-part ink and all required real-source cases |
| R2 | Actual name/reference/leader/dot geometry, hash-bound expected aliases, seven mutations | LOCAL_ONLY | Deployed bytes, native per-instance preservation and human association review |
| R3 | Fuller-B regression exports, calculation input unchanged; final 176 passed | LOCAL_ONLY | Real deployed full-Brief execution, not the sparse synthetic B package |
| R4 | AutoCAD 4/12/111 transport and strengthened drafting, golden 136 | NEEDS_EVIDENCE | UI/isolation/cleanup, complete PDF/XLSX/Canvas parity, footer/per-part and human gates |
| R5 | Historical red results retained and separated from current local results | PASS | Reporting discipline only |
| R6 | Local evidence only, final native directory 39,254,760 bytes | PASS | No whole-CD/monthly cost guarantee; private GCS/budget deployment unproven here |

### Final Verification Log

All listed commands exited 0; required sessions completed. No cloud generation,
deploy or upload. Service tests use the existing SCAFFOLD_SKIP_DB_SEED=1 option
only for pure mechanics; the initial helper-only invocation's refused local DB
setup is retained in focused-strict.xml as ERROR, not PASS or skipped evidence.

- Backend cwd src/backend: py -3 -m pytest tests/services/test_phase28_mep_dxf_mapper.py
  tests/services/test_phase28i_cad_truth_contracts.py tests/services/test_sanitary_annotation_layout.py
  -q --tb=short --junitxml=../../scratch/acceptance-runs/phase28i-rcp-overflow-20261004/full-final-regression.xml
  -> 176 passed, 336.48 s, no errors/failures/skips.
- Same cwd: existing golden/test_live_acceptance_test_contracts.py
  -> 136 passed, 5.18 s, no errors/failures/skips.
- Pinned scratch/tooling/ruff-0.15.22/bin/ruff.exe check on all seven current
  code/test/diagnostic files -> All checks passed.
- Root cwd: generate_phase28i_basis_native_evidence.py to fresh
  phase28i-rcp-source-reference-20261004/input, then existing native harness
  using local-fixture-not-deployed and actual AutoCAD 2026, then existing
  rendered builder -> 4 scenarios, 12 files, 111 pages; drafting minimum
  sheet 96.3 and category 81.5. These remain a bounded generic drafting/RCP
  association check, NOT reference-detail or whole-phase approval.

| Receipt relative to scratch/acceptance-runs/ | SHA-256 |
|---|---|
| phase28i-rcp-overflow-20261004/full-regression.xml (historical 170 pass/2 fail) | f5c8ee440f3d221716bab7d17edacc8d813a361a18451ead8ef02054c6ef1280 |
| phase28i-rcp-overflow-20261004/host-boundary-controls.xml (10 focused pass) | 33181d1a655525fe8e09b947ea98e9774c5aace2e0147fa99c64f614d67ec11e |
| phase28i-rcp-overflow-20261004/full-final-regression.xml | 72e0207a3993e9c1a03e32b695c19a994eba114730f0891f870160c935927a41 |
| phase28i-rcp-overflow-20261004/golden-final-regression.xml | 96334695e099ec5102f26f865f31bffeb52218236b1624c47b4155db2a83c0a0 |
| phase28i-rcp-source-reference-20261004/native/native-autocad-verdict.json | f080e63884809b6e5248474eeaf74cd264d2d3806fc72d1187b5d47b9e537170 |
| phase28i-rcp-source-reference-20261004/native/cad-rendered-drafting-verdict.json | 257a7d48f6935b599f2e9b804a0471c728f805bdb68b3d8f86a5238915ed37e4 |

The intermediate routing run and earlier source-reference test failures remain
separate receipts. Final reports identify all seven E-101/102 RCP sheets with
zero device annotation errors, leader intersections and overlaps. Representative
native B E-101 was visually inspected; this is not a human verdict for all 111
pages, a native per-part DXF-to-DWG comparison, or live full-program evidence.
Next: complete frozen-source per-instance/ink/footer predicates, promote actual
deployed reader execution under cost preflight, then final human/engineering
review. Keep Phase 28I and the active Goal open.
