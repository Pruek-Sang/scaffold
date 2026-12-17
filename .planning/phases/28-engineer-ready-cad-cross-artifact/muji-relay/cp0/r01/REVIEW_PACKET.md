# Review Packet · CP0 / #131 / C044 · r01

**SUBMITTED · READY FOR REVIEW** (รอ Lead Review ตรวจย้อนหลังตามคำสั่งเจ้าของ 18 ธ.ค. 2569 — ยังไม่ลงผล PASS ด้วยตนเอง และยังไม่ปิด #131) · เก็บผลตรวจตั้งต้นแยกไว้ใน [BASELINE_REVIEW.md](../BASELINE_REVIEW.md) · รหัสรอบใช้ร่วมกับ [บอร์ดกลาง](../../../../../../src/docs/outputs/ACTIVE_RELAY_BOARD.md#muji-relay)

## Task Identity

- **งาน:** กู้ผล Backend (`MyPy [no-any-return]`), ผูกหลักฐานคู่ท่อชั้นบน HIP ซ้าย/ขวารายท่อตรงต้นทาง และเชื่อม `test_pilot_pipe_study.py` เข้าสู่ชุดรันจริงบน CircleCI · Phase 28I / RF05 / `#131` / `C044`
- **ผู้พัฒนา / เวลา ICT:** Senior Software Engineer Agent · 2026-12-18 05:29 ICT
- **Checkout & Branch:** `S:/Linux_Work/SCAFFOLD_canvas_detail` (`main`)
- **Failing CI Reference SHA:** `cc06d81ee620c2a64766fb797f2b44298abdcf6b` (job `c57809c1-6320-48f3-8540-457fb56b4afb`)
- **Base Docs HEAD ก่อน CP0:** `b95c8e4e1210d4ed27395dee3f338d497b584e37`
- **Candidate SHA (Verified 6/6 on CircleCI):** `2bb8b429a9ce6b4d3e53b3ce036f02b66e2af08b` (ประกอบด้วย 3 commits ตามลำดับ: `f0e44a00` → `467d7f5a` → `2bb8b429`)
- **CircleCI Workflow (Candidate `2bb8b429`):** [f9aa2d06-3580-416a-9c96-63c214c006ec](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec)

## Authority References

- [AGENTS.md](../../../../../../AGENTS.md)
- [IMPLEMENT_PLAN.md#cp0](../../../../../../src/docs/outputs/muji-relay/IMPLEMENT_PLAN.md#cp0)
- [ACCEPTANCE_CONTRACT.md](../ACCEPTANCE_CONTRACT.md) (R1–R5 MUST)
- [BASELINE_REVIEW.md](../BASELINE_REVIEW.md)
- [REVIEW_GUIDE.md#intake](../../../../../../src/docs/outputs/muji-relay/REVIEW_GUIDE.md#intake)
- [SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md](../../../../../../SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md)

## Acceptance Contract

ใช้ [R1–R5 ฉบับเต็ม](../ACCEPTANCE_CONTRACT.md) ทั้ง 5 ข้อเป็น MUST โดยคง `NEEDS_EVIDENCE` และ `quantity_eligible=False` สำหรับ `trial_xyz`, ไม่นำเข้า BOQ, ไม่ใช้ `type: ignore`/`cast`, และไม่อนุญาต Cloud Build, Deploy หรือ Live Test

## Changed Files (Cumulative `b95c8e4e..2bb8b429`, 6 files, +476 / -24 lines)

| Path | Change type | Scope owner | Reason | Input → Output / Verification |
|---|---|---|---|---|
| `src/backend/app/services/bim_lapin/pilot_pipe_study.py` | Modified (Production) | Coordination (`bim_lapin`) | นำเข้า `XYZ` จาก `axis_distances.py`, เพิ่ม `_xyz()` ตรวจพิกัด 3 มิติครบโดยไม่แทน `Z=None` ด้วย `0.0`, แก้ `_station(a: XYZ, b: XYZ, x: XYZ, length: float) -> float` พร้อม guard `length <= 0` และ `isfinite`, เพิ่ม `_is_endpoint()` | รับ `scene, routes, panel` จาก `scene_compiler.py` → คืน `pipe_axis_study` คง `NEEDS_EVIDENCE` & `quantity_eligible=False`; MyPy 387 files 0 errors |
| `src/backend/tests/helpers/rf05_readback.py` | Modified (Test Helper) | Test / QA (`tests/helpers`) | เพิ่ม `coplanar_band_conflicts()` และ `assert_coplanar_band_targets()` ผูก `(pipe_id, expected_system)` รายท่อตรงต้นทาง `pipes[pid]["system"]`, `floor_id`, `not cross_storey`, XY match, `legs`, `witnesses_m`, และ `shared_endpoint_pairs` ทั้ง HIP ซ้าย/ขวา (order-invariant) | ใช้ใน `read_pilot_coordination` (ผ่านใน `fast-regression` `hip-left`/`hip-right`) และ unit tests |
| `src/backend/tests/unit/bim_lapin/test_pilot_pipe_study.py` | Modified (Unit Tests) | Test / QA (`tests/unit/bim_lapin`) | คง 4 test เดิมครบ เพิ่ม 4 test ใหม่ครอบคลุม R2/R3/R4 รวมสลับ `system` คง ID/พิกัด (ต้องตก), ลบคู่เป้าหมายเหลือคู่รบกวน (ต้องตก), สลับลำดับคู่ (ต้องผ่าน), Z=0 vs Z=None, ขายาวศูนย์, ซ้อนบางช่วงสวนทิศ, ปลายร่วม+จุดตัดอื่น | รันจริงบน CircleCI `backend-lint-and-fast-tests` ผ่านครบ 8/8 |
| `scratch/ci/regression_timings.json` | Modified (CI Inventory) | CI (`scratch/ci`) | ลงทะเบียน 4 pytest node ID ใหม่ต่อท้าย `tiers.full.additions` โดยคง `count`/`inventory` เดิมทุกชุด | ผ่าน `test_checked_in_test_inventory` และ `test_full_matrix.py` บน CircleCI |
| `scratch/ci/regression_suites.json` | Modified (CI Inventory) | CI (`scratch/ci`) | เพิ่ม `src/backend/tests/unit/bim_lapin/test_pilot_pipe_study.py` ใน `"full"` (แก้ช่องโหว่เดิมตั้งแต่ `c3671547` ที่ลง `additions` ไว้แต่ไม่ใส่โมดูลใน suite) | ผ่าน `test_checked_in_test_inventory` บน CircleCI |
| `.circleci/config.yml` | Modified (CI Config) | CI (`.circleci`) | เพิ่ม `tests/unit/bim_lapin/test_pilot_pipe_study.py` ใน `extra=(...)` ของ `backend-lint-and-fast-tests` (เคลียร์เป็น `extra=()` เมื่อรัน Full) เพื่อให้ทุก push รันครบ 8 เคสจริง | ผ่าน `test_every_push_keeps_isolated_gates_and_no_production_default`, `test_full_mode_commands_use_the_same_strict_main_selector`, `master-red-ledger` |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | CircleCI log จริงของ `cc06d81e` job [c57809c1](https://app.circleci.com/workflow/6ebf3eef-1ff6-427d-8eed-313fa507f33a/job/c57809c1-6320-48f3-8540-457fb56b4afb) step 107: `app/services/bim_lapin/pilot_pipe_study.py:126: error: Returning Any from function declared to return "float" [no-any-return]` (`Found 1 error in 1 file (checked 387 source files)`) | ดึง log จริงผ่าน CircleCI CLI + เทียบ diff `b95c8e4e..2bb8b429` | READY FOR REVIEW | รอ Lead Review ยืนยัน |
| R2 | MUST | `pilot_pipe_study.py`: `_xyz`, `_station(a: XYZ, b: XYZ, x: XYZ, length: float) -> float`, `_is_endpoint`; `test_station_projection_types_zero_length_and_real_zero_z` | CircleCI `2bb8b429` job `8e46fa8b`: MyPy `Success: no issues found in 387 source files` + test PASSED | READY FOR REVIEW | รอ Lead Review ยืนยัน |
| R3 | MUST | `test_proximity_separates_partial_reversed_overlap_parallel_and_endpoint_plus_crossing` + 4 test เดิมใน `test_pilot_pipe_study.py` | CircleCI `2bb8b429` job `8e46fa8b`: 8/8 PASSED ใน `01-backend-fast.xml` | READY FOR REVIEW | รอ Lead Review ยืนยัน |
| R4 | MUST | `rf05_readback.py` (`coplanar_band_conflicts`, `assert_coplanar_band_targets`, `read_pilot_coordination`) ผูก `(pid, pipes[pid]["system"])` รายท่อ + `test_hip_upper_band_readback_matches_both_hands_and_pair_order` + `test_hip_upper_band_readback_rejects_distractors_when_target_removed` (รวมเคสสลับ `system` คง ID/พิกัด ทั้ง HIP ซ้าย/ขวา และคู่ปลายร่วม) | CircleCI `2bb8b429`: `fast-regression` 325/325 (รวม `test_fixed_frame_readback[hip-left/right]`) + `backend-lint-and-fast-tests` 8/8 PASSED | READY FOR REVIEW | รอ Lead Review ยืนยัน |
| R5 | MUST | Workflow [f9aa2d06](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec) บน `2bb8b429` ผ่าน 6/6 (`verify-source`, `fast-regression` 4 กลุ่ม = 325/325, `frontend-verify-and-build`, `backend-lint-and-fast-tests`, `gateway-docker-and-ephemeral-audit`, `master-red-ledger`); `trial_xyz` คง `NEEDS_EVIDENCE` & `quantity_eligible=False` | ตรวจ status API และ job log ตรง SHA `2bb8b429`, `deploy_production=false`, `run_onprod_livetest=false` | READY FOR REVIEW | ไม่ใช่รอบ Full ปิด `#131`; รอ Lead Review |

## Verification Log (CircleCI Hosted on `2bb8b429a9ce6b4d3e53b3ce036f02b66e2af08b`)

| Job | CircleCI URL | Result | Summary |
|---|---|---|---|
| `verify-source` | [90c0f3a7](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec/job/90c0f3a7-f435-48f1-b2c7-ce72c7c79f07) | success | Exact SHA `2bb8b429a9ce6b4d3e53b3ce036f02b66e2af08b` verified |
| `fast-regression` (4 nodes) | [1767cfbc](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec/job/1767cfbc-bb5b-4239-b57d-36ed3ce80f5e) | success | 4 groups passed: node0 `2/2`, node1 `104/104`, node2 `171/171`, node3 `48/48` = `325/325` |
| `frontend-verify-and-build` | [117058e8](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec/job/117058e8-d9f0-4281-aa84-84978a1ad9f7) | success | Vitest + Playwright smoke + build passed |
| `backend-lint-and-fast-tests` | [8e46fa8b](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec/job/8e46fa8b-d61a-4dda-a0fd-ac41da2a28a0) | success | Ruff 0 errors, MyPy 0/387 errors, XFail 0/40, `ticket_gate` passed, `hip` 4/4, `test_pilot_pipe_study.py` 8/8 PASSED, standalone catalog/SLD 73/73 |
| `gateway-docker-and-ephemeral-audit` | [80a69d00](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec/job/80a69d00-9d7a-465b-b5cd-41a938b70c90) | success | Isolated Docker gateway ephemeral audit passed |
| `master-red-ledger` | [0cea3d54](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec/job/0cea3d54-c8de-4b0a-9ea6-13c95a412536) | success | Fast 4-group inventory + JUnit non-overlap audit passed |

## Visual And Runtime Evidence

- **Real HIP Fixed-Frame Floor-2 Coplanar Targets (`X_left + X_right = 14.500 m`):**
  - `("SUPPLY-07", "supply") × ("VENT-10", "vent")`: legs `(1, 2)`, witness `(5.125, 13.325, band_z)` (left) / `(9.375, 13.325, band_z)` (right)
  - `("SUPPLY-10", "supply") × ("VENT-12", "vent")`: legs `(1, 1)`, reversed collinear overlap midpoint `(6.661, 13.261, band_z)` (left) / `(7.839, 13.261, band_z)` (right)
  - `("SUPPLY-07", "supply") × ("VENT-ROOF-OFFSET", "vent")`: legs `(2, 1)`, witness `(3.700, 13.309, band_z)` (left) / `(10.800, 13.309, band_z)` (right)
  - Excluded shared-endpoint pairs verified `shared_endpoint=True` with per-pipe system binding: `SUPPLY-06/VENT-06`, `SUPPLY-07/VENT-07`, `SUPPLY-08/VENT-08`

## Live Acceptance Evidence

Not applicable สำหรับ CP0 (`deploy_production=false`, `run_onprod_livetest=false`, ไม่ใช้ Google Cloud Build)

## Known Risks & Unverified Items

- CP0 เป็นเพียงจุดกู้ Backend และหลักฐานคู่ท่อชั้นบนของ HIP **ยังไม่ปิด `#131` หรือ `C044` ทั้งหมด** (ต้องทำ CP1–CP5 และ Full + ROUND receipt ก่อนพิจารณาปิด `#131`)
- รอ Lead Reviewer ตรวจย้อนหลังและออกคำตัดสิน PASS อย่างเป็นทางการ
- Rollback: `git revert 2bb8b429 467d7f5a f0e44a00` (ไม่ใช้ force push)
