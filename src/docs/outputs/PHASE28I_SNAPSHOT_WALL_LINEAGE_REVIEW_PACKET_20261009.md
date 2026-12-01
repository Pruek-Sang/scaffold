# Phase 28I Snapshot Wall Lineage Review Packet

Date: 2026-10-09. Worker and self-reviewer: Artesia.
Worktree: `D:/Linux_Work/SCAFFOLD_canvas_detail`.
Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763` plus inherited dirty files.
Existing Phase 28I source/truth work, not LOD350 implementation.
Full delivery status: NEEDS_EVIDENCE; goal ACTIVE; CAD Quality still FAIL.

## Authority And Acceptance

Read with `28-SPEC.md`, `28-CONTEXT.md`, `28I-PLAN.md`, the canonical
`PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`, mandatory attachment,
`LIVE_ACCEPTANCE_TEST_PROTOCOL.md`, `REVIEW_PACKET_CONTRACT.md`, and the
25-row matrix in `PHASE28I_ROOM_ANNOTATION_REVIEW_PACKET_20261008.md`.
This repair does not waive any source, Ref80, scale, full-variation, live,
same-run PDF/XLSX/BOQ/Canvas, or human editing requirement.

| Requirement | Independent evidence | Status |
|---|---|---|
| Boundaries/walls/openings must belong to their room's project/spec/floor | 24 explicit row/field mutations at freeze and restore, actual production snapshot functions | LOCAL_ONLY |
| Orphan geometry must not silently disappear in exports | Unknown-room and unknown-floor mutations fail with collection, row ID and field; no source repair or fallback | LOCAL_ONLY |
| Valid multi-floor source and millimetre conversion must survive | Two-room/two-floor snapshot-to-production-export adapter test, all eight source wall IDs and six coordinate/size fields | LOCAL_ONLY, not full Brief |
| Renderer, dimensions and physical scale must not change for this guard | Same retained package/source/native bindings rehashed; current native readers rerun over actual 26 pages | LOCAL_ONLY; P scale FAIL remains |
| Both live consumers use the guard | Canvas and ExportService invoke the actual snapshot reader; CI backend command includes the existing test module | CODE/WIRING_ONLY, live NOT_RUN |

## Reproduced Cause And Fix

The snapshot reader checked closed room-wall topology but did not validate
each geometry row's project/spec/floor ownership, or reject orphan rows.
`exports.py::_map_dxf_composition` only maps a wall if its floor is present.
Consequently a wrong floor reference could be accepted upstream and silently
omitted at export. A geometrically unchanged row could also carry foreign
project/spec metadata without rejection.

Red-before: `scratch/snapshot-wall-lineage-red-20261009.xml` has 24 FAIL and
one valid multi-floor adapter PASS. These are missing-rejection failures,
not import errors or unexecuted cases. The payload is mutated directly;
the geometry validation algorithm is not used to generate expected answers.

`architecture_snapshot.py::_validate_room_geometry_lineage` now checks room
and parent-floor ownership, then every boundary/wall/opening against its
known room, exact project/spec and exact room floor. Both freeze and restore
use it. It neither invents geometry nor mutates the payload.
Existing topology/opening validation remains in force.
Malformed historical runs now fail closed; create a valid new source/run
rather than modifying retained evidence or falling back to current geometry.

Existing Canvas route converts invalid snapshots to HTTP409; synchronous
export generation surfaces ValueError as HTTP400. Auth and endpoint contracts
were not changed. These are code-backed paths, not newly live-tested responses.

## Current Verification

- Snapshot suite: 33 PASS in2.15s, no failures/errors/skips.
- Snapshot/atomic selection/CAD truth/live consumer contracts/drawing convention:
  462 PASS in44.66s, no failures/errors/skips.
- Scoped Ruff and `git diff --check`: PASS; CRLF normalization warnings only.
- Receipt: `scratch/snapshot-wall-lineage-checkpoint-20261009.json`,
  SHA256 `f840771bbe1090eecc027550ced31ea027ea0071420a7d9d70d891103e5c313f`.
- Same actual package ZIP SHA256
  `101b6250b0438f3a4a7ecdf3d95dc4cbd63bc2c75cda89286527150a0d86e217`;
  source SHA256 `966f653126c794b05f294a6074c952fedeab61e77239b10b6f3dcd00608760e9`.
- Recomputed delivered CAD truth PASS; retained native26 pages re-read with
  exact source/DWG/PDF/log/PNG bindings. A/E native scale PASS; P scale and
  full CAD Quality FAIL. No new AutoCAD execution or human editing occurred.
- This repair changes only the production snapshot module, its existing tests,
  one scratch receipt binder, and closure documentation. Calculators,
  generator/source geometry, quantities, font sizes and scale are unchanged.

## Separate Sparse-Fixture Gap

The retained local MEP source contains one floor, seven rooms, four exterior
wall segments, zero interior walls. Its original `_input_from_spec` helper
constructs only the floor footprint walls and a south window. This is not
the full canonical two-floor Chat/Brief house or real DB materialization.
The new guard is not claimed as the cause/fix of these absent interior walls.
P-211 has insufficient independent wall directions; P-702/P-703 have absent
wall context. Their native hard failures remain. Do not replace room outlines
with invented walls to force a pass.

Next: prove the canonical source from real isolated materialization through
snapshot, export and Canvas; then render/measure genuine complete wall context.
Real DB integration and authenticated live were NOT_RUN this turn. No configured
local PostgreSQL service/binary or listening5432 was found in the checks made;
production credentials and DB were not used as a substitute.

## Cost And Review

New exports0, new native plots0, cloud dispatches0, Actions/GCS uploads0.
One377590-byte local receipt plus small JUnit reports; native files reused,
not copied into another package. No new external reviewer/provider/subagent.
Artesia self-review: repaired invariant reproduced and scoped regressions pass;
external review NOT_RUN; full delivery NEEDS_EVIDENCE. No commit, push, deploy
or merge; no change to production billing. LOD350 remains deferred.
