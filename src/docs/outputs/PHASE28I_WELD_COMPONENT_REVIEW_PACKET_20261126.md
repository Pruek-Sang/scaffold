# Phase 28I — Declared Fillet-Weld Component Review Packet

## Task Identity

Worker Artesia, self-review under the current canonical AGENTS.md.
Phase 28I item 2, AR3/AR5 prerequisite, 26 November 2026.
Worktree D:/Linux_Work/SCAFFOLD_canvas_detail, branch
codex/phase28-engineer-ready-cad, existing dirty source including untracked
engineering modules. Receipts describe the working tree, not HEAD alone.
Overall acceptance is NEEDS_EVIDENCE. Release 1 and Goal remain OPEN.

## Authority References

- AGENTS.md and src/docs/50_LLM_WIKI/CAD_DOCUMENT_SKILL_ROUTING.md.
- .planning/STATE.md and
  .planning/phases/28-engineer-ready-cad-cross-artifact/28I-PLAN.md.
- Original attachment
  C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt.
- src/docs/outputs/PHASE28I_DOCUMENT_INTEGRITY_PROMOTION_RCA_20261114.md,
  BB02 Authorized Automatic Preliminary Roof Design, AR1–AR7.
- src/docs/governance/REVIEW_PACKET_CONTRACT.md and
  src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md.
- SCI P362, printed pages 80–81, simplified fillet-weld resistance and
  effective lengths. Downloaded PDF pages were rendered and inspected.
  https://steelconstruction.info/upload/Wiki-Files/6/6a/SCI_P362.pdf.
- Steel for Life Blue Book UK v18 section rows and calibration assumptions,
  recorded with retrieved HTML hashes in
  scratch/phase28i-weld-sources/source-receipt.json.

## Acceptance Contract

1. R1 MUST validate declared flat-face RHS weld geometry against the actual
   frozen member end/catalog and derive an effective line group.
2. R2 MUST use actual member-end force/moment cases, preserve units and
   identify shortfalls. Do not infer parent-wall/plate or joint capacity.
3. R3 MUST preserve identical numerical warnings and source identity in
   actual downloaded CAD and A7, with readable in-page text.
4. R4 MUST verify new-run source immutability, tampered saved-model rejection,
   original missing-source negatives and A6 regression.
5. R5 MUST retain both original Batch B final assertions and require both
   plus A6 to pass before required CI, deployment and original-URL acceptance.
6. R6 MUST preserve production Redis and the existing release order.
7. R7 SHOULD verify this changed architecture view in native AutoCAD and
   compare its plotted physical scale and notes with delivered sources.
8. N1 NON_GOAL whole-roof approval, completed joint/restraint design, a
   production default section or material certificate, cosmetic redesign,
   item 3 or Lapin runtime integration in this checkpoint.

## Changed Files

Paths below are relative to D:/Linux_Work/SCAFFOLD_canvas_detail.

| File | Change | Reason |
|---|---|---|
| src/backend/app/services/calculators/roof_connection_welds.py | New | Declared effective weld geometry, elastic force/moment distribution, resistance and shared visible notes. |
| src/backend/app/services/calculators/roof_frame_analysis.py | Modified | Bind weld groups to actual directed member ends and preserve incomplete coverage. |
| src/backend/app/services/generators/roof_plan_generator.py | Modified | Recompute and print the same scoped numerical result in A7. |
| src/backend/app/services/generators/dxf_architectural_views.py | Modified | Emit source-hashed weld MTEXT from recomputed frame data. |
| src/backend/app/services/generators/dxf_generator.py | Modified | Pass actual floors/columns with normalized floor ownership and fit notes in the real viewport. |
| src/backend/app/services/generators/discipline_dxf_package.py | Modified | Preserve and fit optional frozen weld notes. |
| src/backend/app/services/generators/drawing_sheet_scorecard.py | Modified | Independently check note values, hashes, visibility, nominal text size and bounds. |
| src/backend/tests/unit/test_phase28i_roof_frame_analysis.py | Modified | Analytic force/torsion/combined/reversal/shortfall, invalid geometry and saved-file mutations. |
| src/backend/tests/integration/test_phase28i_roof_framing_delivery.py | Modified | Two real new runs, actual CAD/A7 downloads, original snapshot/parent unchanged. |

STATE, PLAN and the durable handoff record the same current result.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | roof_connection_welds.py and bound frame end details | Analytic section/geometry controls, published catalog row replay | PASS | Scope limited to declared flat RHS faces. |
| R2 | MUST | Per-case weld endpoint stress and resistance | Exact force/torsion checks, deliberate API shortfall, independent rigid transform/reversal | PASS | No parent wall/plate or stiffness check. |
| R3 | MUST | Shared CAD/A7 notes and independent scorecard | Downloaded five DXFs, A7 two pages, visible note/value/font mutations | PASS | Local scope only. |
| R4 | MUST | Two-new-run API and saved reader | Final receipt 69 PASS including 66 frame controls, one API case and A6 twice | PASS | Not full registered regression. |
| R5 | MUST | Original Batch B tests unchanged | Same invocation still has original two failures | FAIL | Structural gaps on four elevations and ROOF-PLAN. Required hosted CI/deploy/live not started. |
| R6 | MUST | Isolated test PostgreSQL and disabled test Redis URL | No production Redis operation in this work; release and Goal kept OPEN | PASS | No claim of a fresh production Redis health check. |
| R7 | SHOULD | Downloaded A-ARCH native roundtrip and eight layout plots | Zero open/reopen audit errors/fixes, exact note and physical scale comparison | PASS | Architecture subset only. |

## Verification Log

Final local pytest invocation from src/backend uses the existing isolated
PostgreSQL at port 55439 and an empty/disabled Redis URL. Database credentials
were consumed from the local helper without logging their value.

```powershell
py -3 -m pytest tests/unit/test_phase28i_roof_frame_analysis.py tests/integration/test_phase28i_roof_framing_delivery.py::test_actual_new_run_freezes_weld_geometry_and_downloads_recomputed_checks tests/generators/test_batch_b_source_dims.py::TestBatchBPositive::test_cad_quality_oracle_passes tests/generators/test_batch_b_source_dims.py::TestBatchBPositive::test_cad_quality_oracle_requires_paired_pdf tests/services/test_phase28i_report_roof_views.py::test_a6_pdf_replay_matches_fresh_cad_from_downloaded_source --junitxml=../../scratch/phase28i-weld-warning-final-api-a6.xml
```

The canonical receipt contains 71 tests, 69 PASS, 2 FAIL, zero errors/skips,
213.240 seconds. Exit status is nonzero because the original two positive
Batch B tests still fail.

Ruff passed on the nine product/test paths in Changed Files. Mypy with
follow-imports=silent passed on roof_connection_welds.py,
roof_frame_analysis.py, roof_plan_generator.py, dxf_architectural_views.py
and drawing_sheet_scorecard.py. These are scoped checks, not whole-repo CI.

scratch/phase28i-weld-rotation-readback.json records an independent 3D rigid
rotation/translation and force reversal comparison to 1e-10 tolerance.

## Visual And Runtime Evidence

Actual API delivery directory
scratch/phase28i-weld-warning-actual-downloads-20261126/.

| File | SHA256 |
|---|---|
| cad.zip | e01cdb7ced16a8319600b63fc95ab4f3b4fd7719503b72ea60eab76218e39f3f |
| roof-plan.pdf | 1818570507d73fea10825a1bc4fa850d0261bccbc6100cbc286aa4e5d13ad5bc |

readback.json records five DXFs, zero audit errors/fixes and two A7 pages.
Both A7 rendered pages were inspected. The deliberately undersized single
detail produces 10518.9 MPa stress against 241.204 MPa resistance, utilization
43.61 and 269 missing end details. SHORTFALL appears on the first page.
The CAD and A7 repeat the same member/weld/case values exactly.

Native output directory
scratch/acceptance-runs/phase28i-weld-arch-roundtrip-20261126/.
native-roundtrip.json records AutoCAD 2026 open/audit/saveDWG/reopen/audit;
native-plot.json records the subsequent eight-layout architecture plot.
weld-native-readback.json links exact downloaded ZIP and native PDF hashes,
the identical shared notes and nominal 3 mm CAD text. Native A-301 was
visually inspected. At 1:200 its roof envelope measures
33.4962489 x 74.5066602 mm against 33.5 x 74.5 mm expected. PDF font EM
size is a separate metric from nominal CAD character height.

## Known Risks

The implementation accepts declared dimensions and material strength with
source references. It does not authenticate those declarations as a project
material certificate. Calibration assumptions must remain visible. Supported
geometry excludes corners, short/long weld exceptions and arbitrary plates.
Full connected parent-wall/plate capacity, stiffness, actual restraints and
the complete bearing/load path remain outside this component calculation.
No result in this packet sets capacity_approval=true or clears the aggregate
structural gap. The original 77-member Batch B candidate has no end details.

## Unverified Items

Complete AR1–AR5 inputs, automatic candidate search/convergence and actual
joint/restraint/assembly/hydraulic applicability remain open. R5 fails.
Required hosted CI, exact deployed revision, original-URL UI generation,
opening/downloading, isolation, full native/Ref80/PDF-A closure and item 3
are pending. Lapin stays a reference for the later sanitary-table audit.
Redis production data was preserved. No reviewer or subagent was invoked.

## Follow-up — declared bearing contact interaction

The roof gravity profile can now provide a complete signed contact envelope
for each actual bearing column. Each declaration carries column, detail and
rating references and all six positive and negative global action limits.
The solver evaluates the combined actions at the column head, including the
moment from the offset to the member axis. It reports unsupported directions
and sums utilization under the declared linear interaction rule. A candidate
with a failed declared contact envelope cannot win the member search.
Conflicting vertical limits and ratings for a different column are rejected.

This implements a declared resistance check. Stiffness, connected plates,
anchors, member walls and load transfer below the support still need
applicable physical evidence. SCI guidance treats strength and stiffness as
separate bases for classifying joints. [SCI moment-resisting connections](https://steelconstruction.info/topics/design/moment-resisting-connections/)

The first API run confirmed the declared checks and file production while
cold replay of the ZIP found a first difference of approximately 1e-12 kN
in the saved lateral bearing reaction. Canonical load-factor ordering is
now selected for new envelope inputs, with their case inventory also
ordered deterministically. Existing old inputs retain their arithmetic.
The updated integration asserts equality through the independent saved
CAD reader. An analytical control checks 1.30 combined utilization from
0.50 lateral, 0.40 compression and 0.40 moment, and rejects positive uplift
when its declared limit is zero. A separate control rejects the lighter
member candidate after its bearing contact fails.

The touched implementation is in roof_frame_analysis.py,
roof_framing_draft.py and roof_framing_search.py. Registered frame/search
unit modules and the existing two-run API case cover the changes. Final
unit run 136 PASS, scratch/phase28i-contact-envelope-v2-unit.xml. Ruff
passed on six changed files and Mypy passed on the three calculators.

The final API/A6/Batch B invocation has 3 PASS and the two original
Batch B failures in 157.43 seconds. All 1357 source/dependency inputs
verified unchanged. The API preserves both the prior frozen Run and the
editable roof. A cold reader recomputed the CAD evidence and recovered
four deliberate shortfalls at about 49.05 utilization. All five downloaded
DXFs audit clean. Both downloaded A7 pages opened, rendered and were
visually inspected with their existing preliminary disclosures.

Receipts: scratch/phase28i-contact-envelope-v2-api-batch-b-a6.xml,
scratch/phase28i-contact-envelope-v2-source-freeze.json and
scratch/phase28i-contact-envelope-v2-downloads/test_actual_new_run_freezes_we0/cold-readback.json.
The numerical bearing checks are in the CAD model proof and the Run
calculation. A7 retains the general structural disclosure and visible
weld result. No bearing certificate is issued. Release 1 remains open.
