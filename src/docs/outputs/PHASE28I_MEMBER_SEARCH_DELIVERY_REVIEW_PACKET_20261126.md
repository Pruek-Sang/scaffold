# Phase 28I — Delivered Member Search Source

## Task Identity

Artesia, self-review, 26 November 2026. Phase 28I item 2 / AR3 and AR5.
Canonical dirty worktree D:/Linux_Work/SCAFFOLD_canvas_detail. Existing
untracked engineering source is part of this working state. Goal and
Release 1 remain OPEN. No reviewer or subagent is invoked.

## Authority References

AGENTS.md, current .planning/STATE.md, active 28I-PLAN.md and Phase 28
SPEC/CONTEXT, the original attached full plan, AR1–AR7 and current execution
in PHASE28I_DOCUMENT_INTEGRITY_PROMOTION_RCA_20261114.md,
PHASE28I_MEMBER_SEARCH_REVIEW_PACKET_20261126.md, CAD_DOCUMENT_SKILL_ROUTING.md,
REVIEW_PACKET_CONTRACT.md and LIVE_ACCEPTANCE_TEST_PROTOCOL.md.

## Acceptance Contract

- R1 MUST deliver the full frozen architecture/search source and export
  lineage in a separately hashed CAD ZIP proof, required by the roof source
  binding. A deleted proof or rewritten winner must fail independent reload.
- R2 MUST rerun all actual candidates and compare selected frame source and
  result, roof inventory/geometry, floor levels and column geometry with
  the delivered model. Source hashes alone do not establish correctness.
- R3 MUST distinguish physical selection content from Run/export identity.
  New search results must survive sorted JSON serialization. Preserve the
  legacy analysis/search replay method and never edit an old frozen Run.
- R4 MUST prove real API CAD/A7 delivery, A6, original incomplete-source
  negatives and unchanged earlier Run/editable roof on the tested source.
- R5 MUST preserve both original Batch B assertions, Redis and the release
  order. Required CI/deploy/live follow both original gates plus A6.
- N1 NON_GOAL full joint/restraint/assembly approval, project-default design,
  cosmetic work, Lapin runtime use or item 3 in this change.

## Changed Files

Paths relative to the canonical worktree.

| File | Change | Reason |
|---|---|---|
| src/backend/app/services/generators/roof_member_search_proof.py | New | Self-contained proof, complete search replay and actual delivered-source binding. |
| src/backend/app/services/exports.py | Modified | Bind derived roof copies to the selection-content digest, leaving the frozen source untouched. |
| src/backend/app/services/generators/dxf_generator.py | Modified | Deliver/register/hash the complete proof in the ZIP with its exact export lineage. |
| src/backend/app/services/generators/drawing_sheet_scorecard.py | Modified | Require the proof when claimed and use its independently recomputed selected result. |
| src/backend/app/services/calculators/roof_frame_analysis.py | Modified | Explicit v2 input uses sorted load factors; v1 retains its original arithmetic order. |
| src/backend/app/services/calculators/roof_framing_draft.py | Modified | Validate canonical-order declaration and replay legacy search v1 through its original method. |
| src/backend/app/services/calculators/roof_framing_search.py | Modified | New search report v2 canonicalizes candidate mappings and emits explicit frame v2 sources. |
| src/backend/tests/unit/test_phase28i_roof_framing_search.py | Modified | File proof mutations, sorted JSON, physical/Run identity and legacy delivery controls. |
| src/backend/tests/integration/test_phase28i_roof_framing_delivery.py | Modified | Read/recompute actual downloaded proof and reject an altered winner with a rewritten byte hash. |

Existing registered CAD/API modules contain these controls; no new CI lane
or alternative release path is introduced.

## Evidence Matrix

Final API verification completed after the canonical ordering repair.

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Hashed ZIP proof plus model property and manifest registry | Missing proof/reference/byte hash, changed winner/rejected candidate and actual downloaded ZIP | PASS | Local delivery evidence. |
| R2 | MUST | Full search engine replay and delivered geometry comparison | Source/delivered column, floor, member and frame mutations after rehash | PASS | Whole-roof engineering remains incomplete. |
| R3 | MUST | Search report v2 / frame source v2, separate lineage and selection digest | Sorted JSON, same physical source in two Runs, legacy v1 basis and delivery | PASS | Historical v1 uses preserved source order. |
| R4 | MUST | Actual API plus A6 and original incomplete control | Actual download and unchanged previous Run, A6 twice, original incomplete control | PASS | Local API evidence. |
| R5 | MUST | Original Batch B final assertions and isolated test Redis | Original source failures remain | FAIL | Source/joint/assembly closure and later CI/deploy/live. |

## Verification Log

The first frozen attempt used 1357 source/dependency inputs, unchanged
through verification, recorded in phase28i-search-delivery-source-freeze.json.
Its real API run produced 3 PASS / 3 FAIL in 197.95 seconds. A6 twice and the
original incomplete-source control passed; the new delivery test and both
original Batch B tests failed. Keep this RED receipt
scratch/phase28i-search-delivery-api-batch-b-a6.xml.

The actual saved ZIP exposed a source replay mismatch at
candidate_search.outcomes[0].analysis_sha256. Reordering dictionary keys
during JSON serialization changed floating-point load summation order.
scratch/phase28i-search-delivery-json-difference-red.json records that exact
first difference. A separate Run-binding counterexample is in
scratch/phase28i-search-delivery-run-binding-red.json. No tolerance or
acceptance assertion was weakened to repair these failures.

New search report v2 uses canonical candidate mappings and explicit frame
input v2 with sorted factor summation. Legacy v1 remains unchanged and
replays through its original method. Full proof JSON preserves legacy
source order. The model stores a selection-content digest; the proof also
retains the separate full basis hash and exact project/spec/Run/export IDs.

scratch/phase28i-search-delivery-v2-final-unit.xml records 134 PASS,
51.48 seconds: 31 search/delivery, 66 frame and 37 framing controls. Ruff
passed on all nine changed modules/tests. Mypy passed on the proof,
scorecard and three calculator modules. The final 1357-input freeze is
scratch/phase28i-search-delivery-v2-source-freeze.json. Verify it before
editing source, dependencies or AGENTS.md for handoff.

## Visual And Runtime Evidence

The final API receipt scratch/phase28i-search-delivery-v2-api-batch-b-a6.xml
has 4 PASS and the two original Batch B failures, in 233.87 seconds.
The frozen 1357 source/dependency inputs verified unchanged before follow-up
engineering edits. The final downloaded files are in
scratch/phase28i-search-delivery-v2-downloads/test_actual_new_run_selects_me0/.
Independent cold readback verified the search proof and audited all five
delivered DXFs with zero errors/fixes. The two A7 pages opened and rendered.
cold-readback.json records exact file and proof hashes. The test uses the original
four-support exhaustion and explicit eight-column calibration retry from
the previous checkpoint, preserving its first frozen Run and editable roof.
It checks actual CAD ZIP/A7 downloads and calls the independent proof reader
on their real contents. A falsified winner with a rewritten proof hash must
still fail source recomputation.

## Known Risks

The file proof establishes selection provenance and conditional member
calculations. It does not establish complete joint, restraint, bearing,
parent-wall/plate, assembly or hydraulic applicability. Existing source
warnings, missing end-detail counts and capacity_approval=false remain.
The selected result is recomputed from the delivered source rather than
repeated with JSON-reordered legacy factors. Every delivered roof, support,
source and selected report is compared before that result is accepted.

The self-contained proof contains the frozen architecture geometry already
belonging to this Run. It increases archive size and reruns the bounded
search on independent verification. No cache or mocked solver replaces
this computation. Per-floor ZIP delivery is the verified path here.

## Unverified Items

Original Batch B closure, full joint/restraint/assembly and default project
design, required hosted CI, exact-revision original-URL generation/open/
download/isolation, full native/Ref80/PDF-A and item 3 remain open. Lapin
stays a later sanitary-table reference. Production Redis is not used or
modified by this work. Goal cannot close on this component proof.
