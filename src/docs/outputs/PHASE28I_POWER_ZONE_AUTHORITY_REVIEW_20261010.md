# Phase 28I Power Zone Authority Review

Date: 2026-10-10. Worker/self-reviewer: Artesia.
Worktree: D:/Linux_Work/SCAFFOLD_canvas_detail; inherited dirty files retained.
Acceptance: LOCAL_PARTIAL / NEEDS_EVIDENCE. Original goal ACTIVE.

## Contract And Changes

Read with AGENTS, 28-SPEC/28-CONTEXT/28I-PLAN, STATE/ROADMAP, the mandatory
attachment, CAD quality/composition, live protocol and review packet contract.
This work prepares source-backed readable1:50 zones; it does not close E-201
or enable automatic zone generation. Calculators, Brief, DB, APIs and auth unchanged.

- Existing electrical package truth path now invokes device-zone coverage.
  Serialized native INSERT inventory, full block bounds, source positions,
  actual viewport1:50 and plotted visibility are inspected independently.
  Exactly one complete overview must retain all source non-light devices.
  Missing/duplicate/hidden/nonplot/clipped/partial/moved/resized symbols and
  actual1:75 instead of1:50 fail, even if insertion/source metadata looks right.
- Whole-floor coordinate authority now excludes power crops when selecting
  the overview. The last zone can no longer overwrite its floor overview.
- Power room annotation oracle derives complete rooms from source polygon
  vertices and explicit unrotated source crop bounds, not producer room IDs.
  Existing name, area, outline, anchor and readability checks still apply.
  Wrong/missing names and partial rooms presented as complete fail. Invalid
  bounds fail with a named authority error instead of trusting declarations.
  A valid device zone containing no complete room has an empty room inventory;
  this does not waive complete overview rooms or all source device coverage.
- Source selector retains complete A-ROOM outlines and their names together.
  Partial semantic room outlines/labels are omitted from enlarged zones only;
  physical A-WALL context survives and original source entities are unchanged.
  The uncropped overview retains full room inventory. No partial-room area is
  recalculated or falsely described as a complete room.

## Verification

| Evidence | Terminal result |
|---|---|
| power-zone-coverage-red-20261010.xml | 6 domain FAIL /2 PASS before coverage gate |
| power-zone-coverage-cardinal-green-20261010.xml | 22 PASS at0/90 degrees; no skips/errors |
| power-zone-coverage-full-truth-20261010.xml | 254 PASS before room follow-up |
| power-zone-room-authority-red-20261010.xml | 3 domain FAIL /3 PASS before authority fix |
| power-zone-room-authority-green-20261010.xml | 6 PASS; no skips/errors |
| power-zone-room-full-truth-20261010.xml | 260 PASS18.87s; no skips/errors |
| power-zone-room-rcp-regression-20261010.xml | 10 PASS33.26s; no skips/errors |

All receipts are under scratch/. Counts overlap; do not sum distinct coverage.
The earlier cardinal red1/22 was a test bearing invocation error, not a claimed
product failure. The first source-room regression attempt failed because the
test helper expected XDATA on an untagged wall; its fixed assertion explicitly
supports untagged physical context. Neither failed attempt is counted PASS.
Scoped Ruff on four files and git diff whitespace checks PASS.

Final working SHA-256:

| File | SHA-256 |
|---|---|
| cad_truth_gate.py | 4dbe86f5540bcc84647dea340d59b64da67b81b14a3287866a19327114b96274 |
| discipline_dxf_package.py | 306323f6e9a5582601572178036c4541d9cc257c832e2a975151da599b2c1e1d |
| test_phase28i_cad_truth_contracts.py | 5ecc06392dcb1261d4b8d4881a4635a61bbf636bcd6f1f84576fb86bd3e08b37 |
| test_phase28_mep_dxf_mapper.py | 7d35d36c22a2a5624347748143377ac22570dae32b2f12af6a22391687bdf329 |
| power-zone-room-full-truth-20261010.xml | 7446c82eb0ef53c734484c12fe65a393bf70afce9801a700e71e2c3ec66ea296 |
| power-zone-room-rcp-regression-20261010.xml | c6c193a12b7dd1f12bc3bfe2f96ea1fd332f7dfcc5d2b546a20bd50fc12f4f50 |

## Remaining Gates And Next Action

No automatic zone contracts, complete current-house ZIP, native/Ref80/live/
human acceptance or deploy were produced. Current retained whole-house E-201
joint routing FAIL24 remains historical evidence of the unresolved blocker.
Coverage activates only for declared zones: deleting ALL zone contracts is
not yet rejected. Source-driven required-zone planning must make that check
mandatory before activation. Device shape parity currently compares overview
bounds; internal symbol recipe checks remain separate. Cardinal rotations
are tested, not arbitrary rotated crop polygons or every source variation.

Next: source-driven zone contracts with required overview/device/room authority,
source-grounded readable detail linkage and independent missing-all-zones
control; reproduce on frozen full-house source before native and cloud gates.
Do not solve overview routing by hiding source names/devices, changing model
coordinates, shrinking fonts or relabelling1:100 as1:50. P composition, section
source gaps, full same-run PDF/XLSX/BOQ/Canvas, Ref80, live/isolation/cleanup and
human gates remain in the original goal. LOD350 remains deferred.

Actions/GCS uploads0; dispatches0; deploys0. Local JUnit evidence only; no claim
about global billing. No secrets or customer resources touched. External
provider reviews NOT_RUN per user restriction; self-review PROGRESS_ONLY.
