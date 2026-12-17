# Agent Handoff: CP0 / #131 / C044 (r01)

Status: SUBMITTED (READY FOR REVIEW — awaiting Lead Reviewer retroactive verdict; not self-approved PASS, #131 remains OPEN)
Worker: Senior Software Engineer Agent
Date: 2026-12-18

## Problem Interpretation

Fix the `MyPy [no-any-return]` failure in `pilot_pipe_study.py::_station` observed on `cc06d81e`, harden HIP upper-floor coplanar vent/supply pipe-pair readback evidence in `rf05_readback.py` with per-pipe source system binding and negative controls (swapped system keeping ID/coords, removed target with remaining distractors), preserve all engineering provenance flags (`NEEDS_EVIDENCE`, `quantity_eligible=False`, no `trial_xyz` in BOQ), and ensure the new unit tests actually execute on CircleCI.

## Scope Followed

Allowed folders used:

- `src/backend/app/services/bim_lapin/`
- `src/backend/tests/helpers/`
- `src/backend/tests/unit/bim_lapin/`
- `scratch/ci/`
- `.circleci/`
- `.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp0/r01/`

Forbidden folders/actions avoided:

- No Neon DB mutations, no Google Cloud Build, no Deploy, no Live Test, no force push, no closing `#131`.

## Implementation Summary

- Confirmed R1 directly from CircleCI job `c57809c1-6320-48f3-8540-457fb56b4afb` step 107 log: `app/services/bim_lapin/pilot_pipe_study.py:126: error: Returning Any from function declared to return "float" [no-any-return]` (1 error in 387 files).
- Typed `_station(a: XYZ, b: XYZ, x: XYZ, length: float) -> float` using `XYZ` from `axis_distances.py`, added `_xyz()` and `_is_endpoint()` helpers without `type: ignore` or `cast`, preserving missing `Z` (never replacing with `0.0`), real `Z=0.0`, and zero-length guard.
- Replaced scene-wide `any()` check in `rf05_readback.py` with `coplanar_band_conflicts()` and `assert_coplanar_band_targets()` binding per-pipe `(pipe_id, expected_system)` from source `pipes[pid]["system"]`, `floor_id`, `not cross_storey`, XY parity, `legs`, `witnesses_m`, and `shared_endpoint_pairs` for both HIP left and HIP right.
- Added 4 comprehensive unit tests in `test_pilot_pipe_study.py` (preserving all 4 existing tests) and registered them in `scratch/ci/regression_timings.json`.
- Caught and fixed a pre-existing CI gap from `c3671547`: registered `test_pilot_pipe_study.py` in `scratch/ci/regression_suites.json` (`full`) and `.circleci/config.yml` (`backend-lint-and-fast-tests` `extra`) so all 8 unit tests actually run on CircleCI every push and remain disjoint on Full.

## Files Changed (`b95c8e4e..2bb8b429`)

| Path | Reason |
|---|---|
| `src/backend/app/services/bim_lapin/pilot_pipe_study.py` | Fix MyPy `[no-any-return]` in `_station` via `XYZ`, add `_xyz`/`_is_endpoint`, guard zero-length and missing Z |
| `src/backend/tests/helpers/rf05_readback.py` | Bind per-pipe expected `system` from source, floor, legs, and witness XYZ on HIP left & right |
| `src/backend/tests/unit/bim_lapin/test_pilot_pipe_study.py` | Add 4 R2/R3/R4 unit tests including swapped-system negative test, distractor test, and pair-order invariance |
| `scratch/ci/regression_timings.json` | Register 4 new pytest node IDs in `tiers.full.additions` without altering baseline count/inventory |
| `scratch/ci/regression_suites.json` | Add `test_pilot_pipe_study.py` to `full` suite to match `tiers.full.additions` |
| `.circleci/config.yml` | Add `test_pilot_pipe_study.py` to ordinary-push `extra=(...)` so CircleCI executes all 8 tests per push |

## Verification

| Check | Command/evidence | Result |
|---|---|---|
| CircleCI Workflow `f9aa2d06` (`2bb8b429`) | `verify-source`, `fast-regression` (325/325 across 4 groups), `frontend-verify-and-build`, `backend-lint-and-fast-tests` (Ruff 0, MyPy 0/387, XFail 0/40, `hip` 4/4, `test_pilot_pipe_study.py` 8/8), `gateway-docker-and-ephemeral-audit`, `master-red-ledger` | 6/6 CI GREEN (`READY FOR REVIEW`, awaiting Lead Review) |
| Runtime/visual/artifact | HIP left/right mirror coordinates verified against `81aaef7d` fixed-frame artifacts and exercised live in `fast-regression` `test_fixed_frame_readback[hip-left/right]` | VERIFIED IN CI |

## Review Packet

- Packet path: `.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp0/r01/REVIEW_PACKET.md`
- Status: `SUBMITTED · READY FOR REVIEW` (awaiting Lead Reviewer retroactive sign-off)

## Risks And Edge Cases

- `Full + ROUND` is intentionally NOT triggered in CP0 per policy (reserved for closure gate).
- `#131` and `C044` remain OPEN pending CP1–CP5.

## Unverified Items

- Formal Lead Reviewer PASS verdict on `2bb8b429`.
- Full-suite verification of `regression_suites.json` + `regression_timings.json` (`tiers.full.additions`) deferred to the closure Full run.
