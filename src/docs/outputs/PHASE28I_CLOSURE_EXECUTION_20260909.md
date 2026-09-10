# Phase 28I closure execution — 2026-09-09

Status: IN EXECUTION. Current deployed CAD export is FAIL; phase acceptance is
not established. This is an execution/evidence index for the approved
`PHASE28I_HUMAN_READABILITY_CLOSURE.md`, not a new phase or GSD plan.

## 2026-09-10 local repair evidence, not closure

The currently uncommitted repair first reproduced v2 rendered drafting failure
on 6/98 sheets.  Its cause was source-backed but shared floor layers being
visible in incompatible role viewports, notably RCP content in power plans and
a roof annotation in the site plan.  Controlled semantic view-role qualifiers
were then applied to canonical discipline layers.  The v3 rerun passes 98/98
rendered sheets with no gate errors (minimum sheet 97.75/100; minimum category
88.74/100), and the same local package passes AutoCAD 2026 Core Console
open/AUDIT/save-DWG/reopen/AUDIT for canonical/A/B/C with zero audit errors.

This evidence is explicitly local and has commit identity
`UNCOMMITTED-8b31be9`.  It does not replace the deployed failure recorded
below, satisfy R3/R4/R5, or justify a final CAD/engineer-ready claim.  The
next exact-SHA CD must prove the new discipline ZIP manifest, export lineage,
live Documents Preview/Download same-byte registry, native deployed bytes and
run-owned cleanup before this section can be promoted.

## Task identity and boundaries

Artesia; existing `D:\Linux_Work\SCAFFOLD_canvas_detail`, branch
`codex/phase28-engineer-ready-cad`. Baseline HEAD:
`dbbcf8b568f4b11d17e0f213024b79c7e0dfcb5e`. Initial tracked diff was empty;
existing untracked evidence and files are retained. User requires minimal
refactoring and Brief → calculation → PDF/XLSX → CAD numerical consistency.

Authority: AGENTS.md; governance constitution/skill/review-packet contract;
SECOND_BRAIN_AGENT_OS.md; Phase 28 SPEC/CONTEXT and 28I-PLAN; CAD quality gate;
DXF test/verdict and composition contracts; live acceptance protocol; supplied
`84bf9a1d-48ed-4098-944b-1377997519ff/pasted-text-1.txt`.

## Acceptance contract

- R1 MUST: preserve existing worktree and source-owned engineering data; no
  formula, quantity, pricing, migration or unrelated frontend refactor.
- R2 MUST: reproduce the basis-note overflow and retain a red regression.
  Bound/wrap/paginate notes without truncating gaps, reducing text below 2.5 mm,
  increasing scale limits or changing source building coordinates.
- R3 MUST: compare full source fields and extracted PDF/XLSX/CAD values from
  one design run. Exact canonical values before display rounding; source
  coordinates within 1 mm and money within 0.01 THB. Area, openings, equipment,
  routes and BOQ must be explicitly covered where emitted.
- R4 MUST: live Documents inventory/Preview/Download, same-artifact hashes,
  native downloaded-byte roundtrip, isolation and run-owned cleanup proof.
- R5 MUST: independent rendered checks and real human GUI sign-off for closure.
- NON_GOAL: construction approval, new CAD subsystem or renderer rewrite.

## 21.a–b reconciled baseline

GitHub readback on 2026-09-09 verified PR #102 merged at `1a9ed1e`, PR #103 at
`ee479698`, and CD `33975818580` completed FAILURE on baseline HEAD. Build and
deploy succeeded; file-open, E2E, visual and final live gate failed; native was
SKIPPED. Older handoff prose describing an open PR is historical.

| Input/evidence | Identity | Meaning |
|---|---|---|
| v26 canonical local | fixture project/spec/run/export prefixes 1000/2000/3000/4000, suffix 028; native marker `worktree-f7d0c19-phase28i-v26` | Local evidence only, not current deployed bytes |
| v26 canonical ZIP | `ca3b6170e20af73187f7e3e4d58fd93937e2230d9f636900f10fdac310d79e5d` | Historical package identity |
| v26 P-SANITARY.dxf | recomputed `22ecf1d88a568077b4ff760ba5945ff126de580734d850d03cf824e715ee40d4` | Matches local manifest |
| CD shared document run | project `b70c5c66-a3d1-47ed-ab2b-92c2bfd08538`, spec `d6d01c2d-63a9-452b-b780-6d978f4d3be8`, run `803ff554-2be0-4ef2-afe4-701b1306e6d1` | PDF evidence cannot be joined to another project's CAD |
| CD CAD variation | project `e90721a3-0b7b-42b7-9c7d-95a79d0d9ce0`; artifacts empty; cleanup 204 then GET 404 | Export FAIL; exact complete source payload absent from saved oracle |

The old task `ชี้แจงลำดับ Phase 24` was recovered via local SQLite thread index
and its matched JSONL transcript. Its September 8 final response created the
closure plan and expressly did not implement it. Transcript claims route the
investigation; source and current run evidence decide correctness.

## 22.a–b reproduced failure and limits

Command: `py -3 scratch/probe_phase28i_fontless.py --fontless --structural`.
Baseline exit 1; raw output:
`scratch/acceptance-runs/phase28i-closure-20260909/basis-fontless-baseline-red.log`.

Actual failing sheet is S-000, TEXT on S-ANNO-S000, height 1250 mm. The full
`column_intersection_needs_source_geometry` warning spans 206250 mm; repeated
scale normalization enlarges the note and fails supported A3 bounds. Its text
comes from `drawing_set_model.py` source validation, not sanitary coordinates.
Local extent is 206250 × 10766 mm. Live reports 206250 × 12866 mm. This proves
the mechanism, not exact production-input replay. Do not change sanitary
geometry based on the shared error string. Full live input still needs a
source-shape replay or a new controlled end-to-end run after the scoped fix.

## Remaining measured gaps

- v26 P-202 area fill is 0.375937; policy minimum is 0.55. Current solver
  computes area fill without enforcing/reporting the minimum. Require a
  declared geometric reason/review result; retain threshold and source geometry.
- v26 P-202 declares ARCH_DOOR_SOURCE_GAP and has A-WIND but no A-DOOR.
  Investigate source materialization before changing symbols or layers.
- Saved X2/structural oracle PASS checks terms/tags/presence. It does not prove
  all shared numerical values across CAD/PDF/XLSX/BOQ. R3 remains NEEDS_EVIDENCE.
- Existing `exports.py` builds HouseSourceLedger and manifest from the same
  design run; `house_source_ledger.py` already groups discipline and BOQ ledgers.
  Reuse these owners and the existing live shared artifact registry.
- Codegraph query lacked current CAD functions. May document graph establishes
  source → calculation → document → BOQ → QuantityTrace expectations; current
  source reads confirm ownership. Graph links are not runtime evidence.

## Verification and review status

R1 baseline verified; R2 red reproduced, fix in progress; R3–R5 NEEDS_EVIDENCE.
No final reviewer PASS or human sign-off. No deployment was triggered.

Legacy audit refreshed through its imported `main()` with OUT_DIR overridden to
`scratch/acceptance-runs/phase28i-closure-20260909/legacy-audit-refresh` (exit 0).
Historical output was not overwritten. The script has stale hardcoded claims
about absent parsers/gates; its fresh generated entities are usable diagnostics,
but its static matrix text is superseded by the current-source matrix below.

## Current 25-row CAD matrix

Q = generators/cad_quality.py; D = generators/dxf_generator.py;
T = tests/test_generators.py; F = tests/semantic/test_dxf_full.py, all under
src/backend (generators under app/services). Line references are baseline HEAD.
No row has current-SHA live CAD proof: export failed before mandatory verdict.
Presence of a test is not a new passing execution.

| Requirement | Doc §12 row | Code | Parser/test evidence | Live proof | Status | Owner |
|---|---:|---|---|---|---|---|
| AC1024/mm | 1 | exists | Q444–450; F134,158 | absent | LOCAL_ONLY | Export |
| Canonical layers | 2 | exists | Q516; F214,237 | absent | LOCAL_ONLY | CAD |
| Floor audit XDATA | 3 | exists | Q1327; F523,558 | absent | LOCAL_ONLY | Lineage |
| Manifest lineage/hash | 4 | exists | Q1254,1320,1688 | absent | LOCAL_ONLY | Export |
| Building differs from run | 5 | exists | Q1263 | absent | LOCAL_ONLY | Lineage |
| Contiguous floors | 6 | exists | dedicated current enforcement unverified | absent | NEEDS_TEST_PROMOTION | Parser |
| Viewport scale truth | 7 | exists | Q753,955 | absent | LOCAL_ONLY | CAD |
| Scale bar | 8 | exists | Q1074 | absent | LOCAL_ONLY | Parser |
| At least four dimensions | 9 | exists | F350; Q1384 only requires two map entries | absent | PARTIAL_SHALLOW | Parser |
| Dimension tolerance | 10 | exists | Q1391–1428 | absent | LOCAL_ONLY | Source/parser |
| DIMSTYLE lock | 11 | exists | Q692 resolves style; full attribute enforcement unverified | absent | PARTIAL_SHALLOW | Parser |
| Arrow style | 12 | exists | historical probe; mutation coverage unverified | absent | LOCAL_ONLY | Parser |
| Layer lineweight | 13 | exists | Q473 | absent | LOCAL_ONLY | CAD |
| Title block fields | 14 | exists | Q883,1003 | absent | LOCAL_ONLY | CAD |
| Source status enum | 15 | exists | Q1295,1408,1434; full discipline coverage unverified | absent | PARTIAL_SHALLOW | Source/parser |
| PDF/DXF scale | 16 | exists | T1576; Q1442–1449 | absent | LOCAL_ONLY | Cross-artifact |
| PDF/DXF dimensions | 17 | exists | paired verifier as above | absent | LOCAL_ONLY | Cross-artifact |
| PDF glyph correctness | 18 | font path exists | file-open checks; paired proof unverified | absent | NEEDS_TEST_PROMOTION | PDF |
| Mode 2 no stacking | 19 | D2456–2475 | dedicated disjoint-bounds test unverified | absent | NEEDS_TEST_PROMOTION | Parser |
| Verdict fail-closed | 20 | exists | Q1451–1464; live caller 4124,4239 | final gate fails; CAD verdict absent | NEEDS_TEST_PROMOTION | Live gate |
| Section markers | 21 | source-driven | T2297,2340; exact marker check unverified | absent | PARTIAL_SHALLOW | Architecture |
| Roof geometry | 22 | D71,3056 | T2377; Q830,955 | absent | LOCAL_ONLY | Architecture |
| Setbacks | 23 | site path exists | T2297,2340; numeric compliance unverified | absent | PARTIAL_SHALLOW | Site/parser |
| DIMSCALE/layout | 24 | exists | historical probe; mutation unverified | absent | LOCAL_ONLY | Style/parser |
| Visual gate | 25 | separate UI gate | Playwright | FAIL | SEPARATE_GATE_NOT_CAD_QUALITY | Live/UI |

Conditional section/roof/site rows require source and emitted inventory before
applicability decisions. Do not infer missing engineering inputs.
