# Phase 28I — Bounded Member Candidate Search

## Task Identity

Artesia, self-review, 26 November 2026, Phase 28I item 2 / AR3.
Canonical dirty worktree D:/Linux_Work/SCAFFOLD_canvas_detail.
Release 1 and Goal remain OPEN. This is conditional member selection.

## Authority References

AGENTS.md, .planning/STATE.md, active 28I-PLAN.md, 28-SPEC.md and
28-CONTEXT.md, original attached plan, the AR1–AR7 section and current
planned-search RCA in PHASE28I_DOCUMENT_INTEGRITY_PROMOTION_RCA_20261114.md,
REVIEW_PACKET_CONTRACT.md and LIVE_ACCEPTANCE_TEST_PROTOCOL.md.

The existing source-bound member methods retain their declared SCI P362,
AD552 and Steel for Life UK v18 applicability. SCI's member-design guidance
requires section resistance, stability and combined-action checks. This
search calls the existing methods and introduces no construction approval.
https://steelconstruction.info/topics/design/member-design/.

## Acceptance Contract

- R1 MUST validate one to eight complete catalog-RHS candidates with identical
  external loads, combinations and support restraints. Explicitly classify
  every combination and declare sourced displacement limits.
- R2 MUST generate and analyze each actual candidate, including its own
  net-area self-weight. Choose the minimum weight meeting all declared
  member bounds; break equal-weight ties by profile ID. Exhaustion fails.
- R3 MUST preserve the selected single-profile consumer contract, freeze
  search inputs and all outcomes, and independently repeat selection on
  reload. Retain connection/bearing completeness and engineering warnings.
- R4 MUST verify real new-run/export/download, unchanged previous run and
  editable roof, original incomplete-source negatives and A6.
- R5 MUST keep both original Batch B gates and A6 as prerequisites for
  required CI, deployment and original-URL acceptance. Preserve Redis.
- N1 NON_GOAL default Thai standard/profile selection, automatic addition
  of supports, joint design, actual restraint approval or item 3.

## Changed Files

All paths are relative to the canonical worktree.

| File | Change | Reason |
|---|---|---|
| src/backend/app/services/calculators/roof_framing_search.py | New | Bounded validation, actual member screening, weight minimization and all outcomes. |
| src/backend/app/services/calculators/roof_framing_draft.py | Modified | Route optional search from selected StandardProfile/direct declaration, preserve single-profile use and replay search on reload. |
| src/backend/tests/helpers/roof_member_search.py | New | One published RHS seed and explicit analytical light/heavy controls. |
| src/backend/tests/unit/test_phase28i_roof_framing_search.py | New | Independent reactions/weights, resistance/displacement rejection, tie, exhaustion, source immutability and rehashed mutations. |
| src/backend/tests/integration/test_phase28i_roof_framing_delivery.py | Modified | Real API candidate rejection and explicit-support retry through actual CAD/A7 downloads. |
| scratch/ci/cad_shards.py | Modified | Register the complete new unit module in the CAD lane. |
| scratch/ci/test_cad_shards.py | Modified | Verify the complete module remains registered. |

## Evidence Matrix

Final local verification is recorded below. Overall release acceptance is
incomplete because R5 still fails.

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | validate_search_declaration | Invalid budget, duplicate, changed loads, missing method, unclassified combination and invalid displacement controls | PASS | Conditional declared input only. |
| R2 | MUST | search_roof_framing and actual frame solver | Independent per-candidate force/weight, light rejection, heavy/selected comparison, exact tie and exhaustion | PASS | Complete joint/restraint design remains open. |
| R3 | MUST | Frozen candidate_search plus rebuilt selected profile | Four rehashed mutations and selected-standard source replay | PASS | Not authenticated material/product certification. |
| R4 | MUST | Real new-run/API and original A6 tests | API 1 PASS; A6 both variants PASS; unchanged original snapshot/roof and five delivered DXFs | PASS | Scoped local proof only. |
| R5 | MUST | Original Batch B assertions retained, disabled test Redis | The two original Batch B positives still FAIL | FAIL | Complete applicable structural source, then required CI/deploy/live. |

## Verification Log

- scratch/phase28i-member-search-final-unit.xml — 117 PASS, 54.06 seconds,
  including all 14 search, 37 framing and 66 frame-analysis controls.
- scratch/phase28i-member-search-ci-selector.xml — 117 local selector PASS,
  30.88 seconds. This verifies inventory, not hosted test execution.
- Ruff passed on the five changed product/helper/test modules. Mypy with
  follow-imports=silent passed on the two calculator modules.
- scratch/phase28i-member-search-source-freeze.json records seven changed
  product/helper/test/CI hashes during the final API run and before final
  unit/A6/Batch B regression. All seven hashes verified unchanged afterward.
  This is a changed-input freeze, not an entire-repo pre-run attestation.
- scratch/phase28i-member-search-api-supported.xml — 1 PASS, 180.425 seconds
  in JUnit. Real API, explicit support retry and saved CAD/A7.
- scratch/phase28i-member-search-batch-b-a6.xml — A6 2 PASS / original
  Batch B 2 FAIL, no errors/skips, 32.177 seconds. Four elevation markers
  and ROOF_STRUCTURE_NEEDS_DATA remain the failure; assertions unchanged.
- Across those three separate final product-test receipts, 120 tests pass
  and the original two fail. This is not a whole-suite run. Final receipt
  counts and hashes are in scratch/phase28i-member-search-final-readback.json.
- Additional original incomplete-source control
  scratch/phase28i-member-search-original-incomplete-control.xml — 1 PASS,
  15.09 seconds. The unchanged original plan-only input still shows its
  required source markers and fails the full quality oracle as expected.

## Visual And Runtime Evidence

The first actual API attempt rejected the 200 mm vertical section for
insufficient real head-to-roof clearance. The second attempt rotated both
the actual section and all corresponding principal-axis properties and
ratings. The four-support model still exhausted all candidates on member
resistance, method applicability and displacement. These are genuine
negative controls, preserved in phase28i-member-search-api-first.xml and
phase28i-member-search-api-rotated.xml.

The positive retry adds four explicitly stored ground-column records to
the isolated calibration project. It preserves the original four-support
run and records the new eight-bearing source. This is declared real source
geometry for testing; no invisible or automatic support is added by the
product search. The final positive source has 171 members and eight actual
bearing columns. Selected RHS weight is 73.0324723021 kN; strength-screen
utilization 0.5485125203 and displacement utilization 0.3372260279. The
heavier analytical candidate also meets those declared member bounds. The
lighter control and original deep orientation are rejected. The selected
source still has 342 missing connection end details. These results do not
establish a safe whole-roof design.

Final downloads are in
scratch/phase28i-member-search-api-supported/test_actual_new_run_selects_me0/.
cad.zip SHA256 is
248a21d76cbda32d4353b1635866143c39f92b5d1bf04e3d72d6983001a2d9bb;
roof-plan.pdf SHA256 is
19f2552d4dacf40336ab37c58429c04db40a66d8a977b2a409bd6fdb898f2fa7.
All five DXFs reopened with zero audit errors/fixes. Both A7 pages rendered
and were visually inspected. They preserve the 6.70 x 14.90 m roof and
visible engineering/source disclosures. CAD model proof retains the exact
selected section and recomputed frame report. Full search inputs/outcomes
are frozen in the Run/calculation and saved in search-readback.json. The
current CAD proof does not embed the full search record; independent
delivered-search evidence remains an AR5 task. No new native or hosted proof.

scratch/phase28i-member-search-owned-readback.json verifies all three owned
calibration projects were absent after fixture teardown, with a read-only
query restricted to their IDs. No production Redis was used.

## Known Risks

Selection covers the existing declared member methods, not all roof design.
Independent member extrema bound simultaneous normal/bending actions; the
screen also reserves the full shear/torsion utilization. Displacement uses
the norm bound from independent continuous-field component extrema and
both declared span-ratio and absolute limits. Conservative rejection can
exhaust the family even where another design method might find a solution.
Missing connection end details and vertical ratings are counted explicitly.
Existing source warnings and capacity_approval=false remain unchanged.

Every reload recomputes up to eight real models for deterministic evidence.
No cache bypass was introduced. The extra computation is bounded by the
existing member and candidate budgets. The current API calibration must not
be advertised as a production default section, restraint or support design.

## Unverified Items

Original Batch B closure, complete applicable joint/restraint/bearing and
AR1–AR5 evidence including independently delivered search rationale,
automatic project-default support/profile adoption,
required hosted CI, full native/Ref80/PDF-A and exact-revision original-URL
UI/isolation acceptance remain open. Lapin remains a reference for item 3.
No production Redis operation, reviewer or subagent is part of this work.
