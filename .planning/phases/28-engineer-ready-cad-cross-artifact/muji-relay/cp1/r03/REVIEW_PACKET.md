# CP1/r03 · แก้สัดส่วน MUJI/HIP จากข้อมูลร่วม, หลักฐาน Three.js 7/7 และผลวัด v2

**SUBMITTED · Engineer (Universal Maid) · 18 ธ.ค. 2569 ICT** · [Walkthrough](HANDOFF.md) · [แผน CP1](../../../../../../src/docs/outputs/muji-relay/IMPLEMENT_PLAN.md#cp1) · [คำสั่งปิดใบ](../../../../../../src/docs/outputs/muji-relay/TICKET_CLOSEOUT.md) · [ผล r01](../r01/LEAD_REVIEW.md) · [ร่าง r02](../r02/REVIEW_PACKET.md) · [#138](https://github.com/Pruek-Sang/scaffold/issues/138) กับ [#131 C038](https://github.com/Pruek-Sang/scaffold/issues/131)

- **ฐานก่อนแก้ (base):** `962e510c55a6bd9ee2fa565cd5eaf135c801f730` ([CircleCI r02 7/7](https://app.circleci.com/workflow/df724747-9333-4489-b973-ea230cb11bb8)) · รักษา 2 commit เอกสารเดิมในเครื่อง (`b893746d`, `bb88a769`) ครบถ้วน
- **รุ่นโค้ด + ภาพเว็บที่ส่งตรวจ (candidate):** `e1ae6ab2ecf43d915d3050bd068e01e8a006ed73` · สาขา `main` · [Compare `962e510c...e1ae6ab2`](https://github.com/Pruek-Sang/scaffold/compare/962e510c...e1ae6ab2)
- **ขอบเขตและข้อจำกัดที่ยึดถือ:** คงกรอบ `MUJI 10.50 × 10.50 ม.` และ `HIP 10.50 × 11.00 ม.` (`fixed-frame-1217-v1`) · คง `Viewer3D` ตัวเดียวบนเว็บ (ไม่ใช้ภาพจาก `preview_renderer` ยืนยันหน้าตาเว็บ) · คง CP0 (`#131 C044` Backend R1–R5) และ DXF Export นอกชุดทดสอบ · ทดสอบอัตโนมัติ/lint บน CircleCI เท่านั้น · ไม่มีการ deploy, Cloud Build, Live หรือแตะฐานจริง · **ยังไม่รับรอง CP1 ด้วยตนเองและยังไม่รัน Full + ROUND ปิดใบจนกว่าผู้ตรวจอิสระ (Codex) จะตรวจรับ**

---

## 1. หลักฐาน CircleCI 7/7 ตรงรุ่น `e1ae6ab2`

[Workflow `e4641ff5` (7/7 GREEN)](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff) · [verify-source](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/79cfc8da-6a0a-4634-89de-e3bf7c76b26c) · [backend-lint-and-fast-tests](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/61e97d76-2f8c-40a7-a0c4-ced402253c99) · [frontend-verify-and-build](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/9dbd4592-6311-437a-8722-c5ca542365b1) · [fast-regression](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/b200cd93-da1c-4360-a722-3d69725b4f88) · [gateway-docker-and-ephemeral-audit](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/83f52163-dafa-4f79-8f98-56e30b11d679) · [viewer-evidence](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/40786626-16d3-4073-aa41-b6e3ce8acf79) · [master-red-ledger](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/18da98cf-4116-4f0b-a82d-c0772bfc0c69)

- **ด่านรวม `master-red-ledger`:** **`1,301/1,301` ผ่าน** · `0` ตก · `0` error · `0` ข้าม (`01-backend-fast 566` + `01b-frontend-vitest 208` + `01c-backend-catalog-sld 73` + `01d-frontend-smoke 17` + `regression-fast 345` + `02-live-27-audit 92`)
- **งาน `viewer-evidence`:** **`4/4` Chromium ผ่าน** เก็บครบ `60 PNG + 4 JSON` จาก API ของ `fast/2` ใน workflow เดียวกัน (`restored === shots.cover` ตรงบิตต่อบิตทั้ง 4 กรณี, `neutral !== cover` ทั้ง 4 กรณี, คลิกหน้าต่างข้างโรงรถ MUJI `3/3` ทั้งซ้ายและขวา)
- **ประวัติแก้ตามผลตรวจระหว่างทางของ Codex และตาเปล่า:**
  1. `4b937f87` (Codex ทัก 2 ข้อ):
     - **MUJI `ARCH-SOFFIT-V3` (`19.14 ตร.ม.`, `UNPRICED`) หายจาก BOQ (`36/87 → 35/86`):** เกิดจากค่าคงที่ `cp_eave_mm = 3180 มม.` ต่ำกว่าเกณฑ์ `preliminary_ceiling_catalog.py` (`3204.0 มม.`) → แก้ใน `brief_materialization.py` ให้ชายคา `R2-CARPORT` เสมอกับชายคาจั่วหลัก `R1` ที่คำนวณได้ (`3443.9 มม.`, `min_z` เหนือ `PARK-01` = `3447.4 มม.` เกินเกณฑ์เป้าหมาย `2.80 ม. + 4 มม. + 100 มม. = 3404.0 มม.` อยู่ `+43.4 มม.`) คืน `ARCH-SOFFIT-V3` `19.14 ตร.ม.` (`36/87`, `184,767.05 บาท`, 0 แถวต่างจาก `962e510c`) พร้อมแยกชั้นฝ้าเพดาน `ceilings` (แหล่ง BOQ เดียว) ออกจากแผ่นปิดใต้กันสาด `roof_soffit` (`soffit-carport-2`) และเพิ่มเคสกันหาย/กันนับซ้ำทั้งซ้าย–ขวา + เคสลบระดับต่ำ
     - **HIP `rf05_readback.py:160` (`stacked_fit` พลิกเป็น `True`):** เกิดจากการลด `overhang` จาก `1.0 ม.` เป็น `0.8 ม.` จน `upper_m` ขยับจาก `5.0687 ม.` เป็น `5.1619 ม.` → คืนค่าแค็ตตาล็อก `cfg["eaves_m"] = 1.0 ม.` (`eave = 5368.7 มม.`, `upper_m = 5.0687 ม.`, `door_head_m = 5.0000 ม.`, `DN = 0.05/0.02 ม.`, `free_band_m = -0.0013 ม.`, `stacked_fit = False`, คงคู่เป้าหมาย CP0 coplanar และ negative controls เดิม 100%) พร้อมผูกการคัด `roof_tie_beams` ใน `scene_compiler.py` เข้ากับ `storey_column_ids` / `terrace_curb_stub` จาก Civil V2 โดยคงคานพื้นทั้ง `24` ตัว (`GB + B2`) ใน Civil V2 และ BOQ
  2. `4d87c51b → e1ae6ab2` (ตรวจภาพ WebGL จริงด้วยตา):
     - พบ Z-fighting ขอบบน `carport-portal` ของ MUJI (ทับระนาบ `0.0 มม.` กับขอบ `R2-CARPORT` จนทำให้ `muji-left` `restored !== shots.cover`) และขอบมุมแผ่นไม้ `FOYER-02` ของ HIP (ชนหน้าเสา `0.100 ม.`) → แก้ใน `scene_compiler.py` หุ้มกรอบกันสาดพ้นขอบหลังคา `18 มม.` แบบเข้ามุมชนสนิทและถอยแผ่นไม้ลึกหลังหน้าเสา `9 มม.` เว้นเสามุม `110 มม.` ตรวจซ้ำบน `e1ae6ab2` ภาพสะอาด 0% Z-fighting และ `restored === shots.cover` ผ่านครบ 4/4

---

## 2. ตารางติดตามเกณฑ์ปิดงาน (TICKET_CLOSEOUT.md:90)

| ข้อ GitHub | รหัส CP/C | call site และ test ที่จับผิด | SHA/Run/ID | คาด/จริงและหน่วย | ลิงก์หลักฐาน | ผู้ตรวจและผล | ข้อค้าง |
|---|---|---|---|---|---|---|---|
| `#138` CP1 MUJI สัดส่วนโรงรถ ช่องกระจก ประตูเว้า ชายคา & โหมดสีพื้น | CP1 / A1 | `brief_materialization.py:_ensure_roof_plane`, `pilot_layout.py:pilot_openings`, `scene_compiler.py:compile_bim_3d_scene`, `preview_renderer.py`, `Viewer3D/model.ts` · จับผิด: `test_fixed_frame_readback[muji-left/right]`, `test_cp1_r03_muji_slim_portal_and_hip_open_glass_balcony_scene`, `model.test.ts`, `viewer-evidence.spec.ts` | `e1ae6ab2` · MUJI-L `79711902-f189-41ee-803e-eb8254f03b74` · MUJI-R `e837fcc1-59bd-4c28-bcdc-3c13374d8e48` | คาด: `R2-CARPORT` 2.0°, `ov=100 มม.`, `eave=R1 (3.444 ม.)`, กรอบ `0.32–0.45 ม.`, กระจกหน้า `sill=0.05/h=2.05 ม.`, ช่องโรงรถคลิก `3/3`, `restored===cover` · จริง: `2.0°`, `100 มม.`, `3.444 ม.`, กรอบ `0.369 ม.`, `0.05/2.05 ม.`, คลิก `3/3` ทั้งซ้าย–ขวา, `restored===cover=True`, 0 Z-fighting | [Workflow `e4641ff5`](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff) · [Viewer `40786626`](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/40786626-16d3-4073-aa41-b6e3ce8acf79) | รอ Codex (`SUBMITTED`) | เก็บจุดต่าง 11 มุม (ประตูหลังครัว/จำนวนหน้าต่างข้าง) เป็นรายการออกแบบของกรอบ `10.50×10.50 ม.` |
| `#138` CP1 MUJI ผลวัด v2 + 11 มุม + 4 ด้าน + เคสลบ | CP1 / A2 (MUJI) | `reference_proportions.py:review_pilot_projection_v2`, `pilot_landmarks_v2.json` · จับผิด: `test_v2_projection_negative_guards_missing_hand_swap_and_self_ref` (เคสสลับมือ, จุดหาย, เสา/ช่องกลมผิดด้าน, อ้างตัวเอง) | `e1ae6ab2` · Cover L `9fe5db6fba34` · Cover R `136da247ef1f` · Ref v2 `78ec2a61a02d` / `ff73f1b092d0` | คาด (เกณฑ์ pp): `garage≤12`, `porch_post≤12`, `round_win≤10`, `eave_rise≤8`, `wrong_side=[]` · จริง (ซ้าย=ขวา): `+11.44`, `+9.73`, `+0.55`, `+2.88` pp, `wrong_side=[]` → **`PROPORTIONS_WITHIN_V2_LIMITS`** · 6/6 เคสลบจับตกจริง | [Viewer `40786626`](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/40786626-16d3-4073-aa41-b6e3ce8acf79) · ตารางหัวข้อ 4–5 ด้านล่าง | รอ Codex (`SUBMITTED`) | รอ Codex ทวนจุดพิกเซลอิสระเทียบ PNG จริง |
| `#138` CP1 MUJI ผลกระทบ 2D, ตู้ LP-1, วงจร C-02 & BOQ (`ARCH-SOFFIT-V3`) | CP1 / A3 (MUJI) | `preliminary_ceiling_catalog.py:resolve_preliminary_ceiling_finishes`, `preliminary_boq.py:measure_preliminary_architecture` · จับผิด: `test_fixed_frame_readback[muji-left/right]` (กันหาย/นับซ้ำ `ARCH-SOFFIT-V3` + ตรวจ LP-1/C-02/BOQ) และเคสลบระดับ `3180 มม.` ใน `test_viewer_scene.py` | `e1ae6ab2` · L SHA `180EB4FAF81E` · R SHA `8CFD5C72675E` · Book `8ba21528-bc12-552f-b2cb-27df30cd45f3` | คาด=จริง: ภายใน `63.21 ตร.ม.`, โรงรถ `17.7975 ตร.ม.`, LP-1 `(5.54/8.96, 4.19) ม.`, C-02 `14.14 ม. / 46.66 ม. / 15.55 ม.`, `ARCH-SOFFIT-V3` `1` แถว `19.14 ตร.ม. UNPRICED`, BOQ `184,767.05 บาท`, ขาดราคา `36/87` (0 แถวเปลี่ยนจาก `962e510c`), คาน `13` ตัว, `dead_err=0` | [Fast `b200cd93`](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/b200cd93-da1c-4360-a722-3d69725b4f88) · `fast/2/rf05-SC-1F-MUJI-*-fixed.json` | รอ Codex (`SUBMITTED`) | หน้าต่าง 3 บาน (+13,500 บาท) และ 36 แถวขาดราคาคง `PROVISIONAL/UNPRICED` ไปปิดที่ `#140` |
| `#138` CP1 HIP หลังคาตัว L 6 ผืน, ระเบียงกระจกเปิดฟ้า, พอร์ติโก้ & ผนังชั้นบน | CP1 / A1–A2 (HIP) | `roof_geometry.py:solve_declared_hip_roof`, `brief_materialization.py`, `pilot_layout.py:hip_openings`, `framing_load_path.py`, `scene_compiler.py`, `preview_renderer.py` · จับผิด: `test_cp1_r03_declared_l_hip_roof_solver_and_negative_guards`, `test_fixed_frame_readback[hip-left/right]`, `viewer-evidence.spec.ts` | `e1ae6ab2` · HIP-L `0edab589-da17-4376-9e5b-77d1f7f80bf2` (Cover `24e0a587635d`) · HIP-R `7c0c630d-9480-4838-98c9-64f306ab0a05` (Cover `752403dc2105`) · Ref v1 `3f2b7f04587b` | หลังคาตัว L 6 ผืน (`SCAFFOLD-DECLARED-HIP-ROOF/1`, `ov=1.0 ม.`, `eave=5.3687 ม.`), ระบายน้ำ 6 ราง/6 ท่อ, ราวกระจกขอบ `0.20 ม.` ไม่มีทับหลังลอย/เสาสูงกลางฟ้า/คานรัดลอย · ผลวัด v2 `far_wing=-5.74 pp (≤10 ✅)` แต่ **`eave_inset=-12.71% (-23.35 pp)`**, **`upper_corner_inset=-5.02% (-22.10 pp)`**, **`near_wing=+40.07% (+13.22 pp)` → `FAIL` ซ้าย=ขวา** | [Viewer `40786626`](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/40786626-16d3-4073-aa41-b6e3ce8acf79) · ตารางหัวข้อ 4 ด้านล่าง | รอ Codex (`SUBMITTED` · HIP A2 **`FAIL` ตามจริง**) | **ข้อขัดแย้งเรขาคณิตในกรอบ `10.50×11.00 ม.`:** ปก v1 ถอยผนังซ้ายชั้น 2 เข้า ~2 ม. ทำระเบียงโอบข้าง ซึ่งทำไม่ได้ใน `10.50×11.00 ม.` โดยไม่ขยายกรอบหรือย้ายแกนห้องน้ำ `BATH-01/02` ที่ล็อกไว้ใน CP0 — รอตัดสินใจเจ้าของ/ผู้ตรวจ |
| `#131` C038 โครงสร้าง, ฐานราก, หัวผนัง HIP (`0.48465 kN`) & CP0 C044 continuity | CP1 / A3 + C038 + C044 guard | `framing_load_path.py`, `scene_compiler.py` (`roof_tie_beams`), `rf05_readback.py:_check_structure`, `rf05_readback.py:assert_coplanar_band_targets` · จับผิด: `test_fixed_frame_readback[hip-left/right]`, `test_cp1_r03_muji_slim_portal_and_hip_open_glass_balcony_scene` (เคส `terrace_curb_stub` ใต้ชายคา) | `e1ae6ab2` · HIP-L SHA `02E633075806` · HIP-R SHA `87AB1889DA8B` | คาน Civil V2 คงครบ `24/24` (`294.132 kN`), ฐานรากผ่าน `9/9`, สมดุล `dead_err=4.5e-13`, `live_err=5.7e-14`, `applied_dead=2816.70 kN (-29.46 kN จากหลังคา L + ตอม่อขอบระเบียง 0.20 ม.)`, **`shared_wall_review=0.48465 kN` คงเดิม**, HIP F2 band `upper_m=5.0687 ม.`, `free_band=-0.0013 ม.`, `stacked_fit=False` คงคู่ CP0 ครบ, `missing_z=473+18` คงเดิม | [Fast `b200cd93`](https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff/job/b200cd93-da1c-4360-a722-3d69725b4f88) · `fast/2/rf05-SC-2F-HIP-*-fixed.json` | รอ Codex (`SUBMITTED`) | `0.48465 kN` รอยต่อหัวผนัง `0–50 มม.` และ `missing_z 473+18` คง `NEEDS_EVIDENCE` ส่งต่อ CP3–CP4 |
| `#138` ส่งกรอบและเขตล็อกไป CP2 (`#139`) | CP1 → CP2 handoff | `bounded_relayout.py:default_company_layout_policy`, `test_fixed_frame_readback` (ตรวจ `FEASIBLE` + `SourceLayoutMismatch`) | `e1ae6ab2` · 4 Run ฐาน `fixed-frame-1217-v1` | คงกรอบ `10.50×10.50` / `10.50×11.00 ม.`, ล็อกผนังหน้าบ้าน/ที่จอด/LP-1/แกนท่อ `pilot_wc_axis`, ทางเลือกขยาย `12.00×11.00 ม.` เก็บเป็นประวัติใน `#138` | [HANDOFF.md](HANDOFF.md) · `test_brief_configuration.py:858-871` | รอ Codex (`SUBMITTED`) | ยังไม่เริ่มแก้ CP2 `#139` จนกว่าผู้ตรวจรับ CP1 |

---

## 3. แผนที่การแก้โค้ดตามสาขา (`discipline-map` · REVIEW_GUIDE.md:37)

### 3.1 โค้ดระบบจริง (7 ไฟล์)

| ไฟล์ | สาขา | หน้าที่ / เหตุผล | รับจากใคร | ส่งอะไรให้ใคร | หลักฐานทวน |
|---|---|---|---|---|---|
| `src/backend/app/services/pilot_layout.py` | สถาปัตย์และผัง | ปรับกระจกหน้า MUJI เต็มบาน (`sill=0.05, h=2.05 ม.`), เปลี่ยน `terrace_open_side` HIP เป็นขอบ `0.20 ม.` เปิดเต็มถึงท้องคาน (`h=2.60 ม.`) และเพิ่มหน้าต่าง `FOYER-02` ด้านหน้า (`1.0×1.5 ม.`, `sill=0.85 ม.`) เฉพาะ `fixed_frame=True` | `brief_materialization.py` (`RoomLayout`, `reserved`, `mirror_x`, `fixed_frame`) | `DerivedOpening` (ID/ตำแหน่ง/มิติหน่วยเมตร) → `brief_materialization.py` → 2D/3D/BOQ | `test_fixed_frame_readback` 4 กรณี (`fast/2`) + `test_hip_pilot.py` คงรุ่นเดิม |
| `src/backend/app/services/calculators/roof_geometry.py` | โครงสร้าง / เรขาคณิตหลังคา | เพิ่ม solver ปั้นหยาตัว L `SCAFFOLD-DECLARED-HIP-ROOF/1` (`solve_declared_hip_roof`) 6 ผืนเท่าความชัน 2 สัน 6 ตะเฆ่สัน 1 ตะเฆ่ราง พร้อม checksum และทะเบียน `DECLARED_ROOF_SOLVERS` | `brief_materialization.py` (`footprint_mm`, `slope_deg`, `eave_elevation_mm`, `overhang_mm`) | `solved_geometry` (มม., SHA-256, faces/ridges/hips) → `build_roof_edge_trim`, `geometry_loader`, `roof_drainage_draft`, `scene_compiler` | `test_cp1_r03_declared_l_hip_roof_solver_and_negative_guards` (สมมาตรซ้าย–ขวา, 6 รางน้ำ, 3 เคสลบ) |
| `src/backend/app/services/brief_materialization.py` | ประสานการสร้างแบบร่าง | MUJI `fixed-frame`: ปรับ `R2-CARPORT` เป็น `2.0°`, ยื่นอิสระ `100 มม.`, ชายคาเสมอ `R1` (`3443.9 มม.`) รักษาฝ้า `2.80 ม.` (`ARCH-SOFFIT-V3`) · HIP `fixed-frame`: สร้างขอบเขตตัว L ชั้น 2 เฉพาะห้องปิดทึบ+โถงบันได, เรียก `solve_declared_hip_roof` ด้วย `overhang=cfg["eaves_m"]=1.0 ม.`, คำนวณระดับชนผนังเฉพาะผนังปิดทึบ (`eave=5368.7 มม.`) | `ProjectSpec`, `Room`, `StairShaft`, `WallSegment`, `catalog_v1.json` | `RoofPlane`, `Opening` ในฐานแยก → `design_runs.py` → `preliminary_ceiling_catalog`, Civil V2, BOQ, `scene_compiler` | `test_fixed_frame_readback` 4 กรณี + `test_muji_pair` / `test_hip_pilot` ไม่กระทบ |
| `src/backend/app/services/calculators/civil_v2/framing_load_path.py` | โครงสร้าง (Civil V2) | เสามุมระเบียงเปิดฟ้า HIP ชั้น 2 (`C-A1-F2` ซ้าย / `C-C1-F2` ขวา) ลดความสูงเป็นตอม่อขอบระเบียง `0.20 ม.` ติดป้าย `terrace_curb_stub=True` และคัดออกจาก `roof_stacks` ให้น้ำหนักหลังคาลงเสารับหลังคา 8 ต้นครบสมดุล โดยคง `storey_column_ids` และคานพื้นทั้ง 24 ตัว | `architecture_geometry` (ห้อง/ชั้น/บันได), โหลดหลังคาและอุปกรณ์ | `columns_v2` (พร้อม `terrace_curb_stub`), `beams_v2` (24 ตัว), `column_reactions`, `equilibrium`, `shared_wall_review` → Civil/BOQ/`scene_compiler` | `test_fixed_frame_readback[hip-left/right]`, `rf05_readback._check_structure` (`dead_err=4.5e-13`, `0.48465 kN` คงเดิม) |
| `src/backend/app/services/bim_lapin/scene_compiler.py` | โมเดล 3D ร่วม | คัด `roof_tie_beams` ด้วย `terrace_curb_stub` (`storey_column_ids`) + `main_roof_planes` · สร้างกรอบโรงรถ MUJI บาง `0.369 ม.` หุ้มพ้นขอบหลังคา `18 มม.` เข้ามุมชนสนิท (ไร้ Z-fighting) · แยก `roof_soffit` (`soffit-carport-2`) จาก `ceilings` (`ARCH-SOFFIT-V3`) · เชิงชายจั่วบางเปิดฝ้าไม้, ตัดแผ่นไม้ซุ้มประตูใต้ฝ้า, จัดเสาเฉลียงเสมอผนัง · พอร์ติโก้ HIP มีเสารองรับ + แผ่นไม้ `FOYER-02` ตัดหลบหน้าต่างและถอยหลังหน้าเสา `9 มม.` | `input_snapshot` (`architecture_geometry`, `civil_v2`, `roof_planes`, `ceiling_finishes`) | `scene` กลาง (เมตร, Z-up, ID เดิม) → `preview_renderer`, `ifc4_writer`, `pipe_axis_review`, `pilot_pipe_study` | `test_cp1_r03_muji_slim_portal_and_hip_open_glass_balcony_scene` + `viewer-evidence` 4/4 |
| `src/backend/app/services/bim_lapin/preview_renderer.py` | แปลงผิว 3D ร่วม | วงกบประตูนูน + มือจับประตู, กรอบหน้าต่างคม, ฝ้าชายคาตัว L เจาะรูกลางจริง (`holes_m`), และระเบียงกระจกเปิดฟ้า (`terrace_open_side`: ขอบ `0.20 ม.` + แผ่นกระจก + ราวมือจับ + เสาราวผูก ID ช่องเปิดจริง) | `scene` จาก `scene_compiler.py` | มัดสามเหลี่ยม `surfaces` + `element_ranges` (ผูก ID) → API `bim/scene.json` → `Viewer3D` | `test_cp1_r03_muji_slim_portal_and_hip_open_glass_balcony_scene` + `viewer-evidence` 60 PNG |
| `src/frontend/src/components/Viewer3D/model.ts` | เว็บ Viewer 3D | เพิ่มระดับโทนสีพื้นแบบโมเดลสถาปัตย์ (`clayColors`) ในโหมด `neutral` ให้แยกขอบประตู หน้าต่าง กระจก หลังคาได้ชัดในฉากเดิม และคืนค่าวัสดุเดิมทุกฟิลด์เมื่อปิด | `Scene` JSON จาก API + `Options.neutral` ใน `Viewer.tsx` | `THREE.MeshStandardMaterial` ใน canvas เดียวของ `Viewer3D` | `model.test.ts` (Vitest 208/208) + `viewer-evidence` (`restored===cover` 4/4) |

### 3.2 ชุดทดสอบและทะเบียน CI (5 ไฟล์)

| ไฟล์ | ประเภท | สิ่งที่ทดสอบ (บวกและลบ) | ผล CircleCI `e1ae6ab2` |
|---|---|---|---|
| `src/backend/tests/unit/bim_lapin/test_viewer_scene.py` | Unit (2 เคสใหม่) | `test_cp1_r03_declared_l_hip_roof_solver_and_negative_guards` (สมมาตรซ้าย–ขวา, 6 รางน้ำ, 3 เคสลบ) · `test_cp1_r03_muji_slim_portal_and_hip_open_glass_balcony_scene` (กรอบโรงรถ, ฝ้า `2.80 ม.` ที่ `3444 มม.` vs ตกที่ `3180 มม.`, คาน `B2` คงครบแต่ `terrace_curb_stub` ใต้ชายคาไม่สร้าง `RB-*`, กระจกระเบียงผูก ID) | ผ่านใน `backend-lint-and-fast-tests` & `fast-regression` |
| `src/backend/tests/unit/test_archetype_catalog.py` | Unit (1 เคสใหม่) | `test_v2_projection_negative_guards_missing_hand_swap_and_self_ref` (สลับมือ, จุดหาย, เสา/ช่องกลมผิดด้าน, ชายคา HIP ผิดด้าน, อ้างภาพต้นแบบแทนผู้สมัคร) | ผ่านใน `backend-lint-and-fast-tests` & `fast-regression` |
| `src/backend/tests/api/test_brief_configuration.py` | API Integration (4 กรณี) | ขยาย `test_fixed_frame_readback[muji/hip × left/right]`: ตรวจกระจกหน้า, `R2-CARPORT`, `ARCH-SOFFIT-V3` มี 1 แถว `19.14 ตร.ม. UNPRICED` (`36/87`, `184,767.05`), HIP L-roof `ov=1.0 ม. / eave=5.369 ม.`, ระเบียง `0.20/5.80 ม.`, หน้าต่าง `FOYER-02`, ตอม่อ `0.20 ม.`, คาน Civil V2 `24` ตัวสมดุล, CP0 `stacked_fit=False` | ผ่าน 4/4 ใน `fast-regression` (`345/345`) |
| `src/frontend/src/components/Viewer3D/model.test.ts` | Frontend Unit | ตรวจลำดับโทนสีพื้นในโหมด `neutral` และการคืนค่าสี/ความหยาบ/ความโปร่งแสงเดิมเป๊ะเมื่อปิด | ผ่านใน `frontend-verify-and-build` (`208/208`) |
| `scratch/ci/regression_timings.json` | ทะเบียน Fast CI | เพิ่ม 3 node ID ใหม่ใน `tiers.fast.additions` (คงฐาน `count=306` และ `inventory` SHA-256 เดิม 100%) | ผ่าน `verify-source` & `master-red-ledger` |

---

## 4. หลักฐานภาพ Three.js และผลวัด `review_pilot_projection_v2` (4 กรณีจริงจาก `e1ae6ab2`)

อ้างอิงภาพต้นแบบ: MUJI Cover v2 `src/frontend/public/archetypes/v2/SC-1F-MUJI_cover.png` (SHA-256 `78ec2a61a02d...`, `1344×756`), MUJI 11-view `SC-1F-MUJI_overview_11_ai.png` (`ff73f1b092d0...`, `1980×900`), HIP v1 `SC-2F-HIP.jpg` (`3f2b7f04587b...`, `1344×756`).
**กล้อง Perspective ตรึงก่อนปรับ** (`Viewer3D/camera.ts`, `fov=30°`, viewport `1227.55 × 746.39`, ขนาด PNG `1229×748`) · **จุดตรึงกล้องกับจุดวัดแยกขาดจากกัน** ตาม `pilot_landmarks_v2.json` (MUJI: anchors `{garage_outer, opposite, eave_near, eave_far}` ∩ verify `{garage_front_col, garage_inner, glazing_center, entry_door, porch_post, round_window}` = ∅; HIP: anchors `{garage_outer, opposite, eave_near, eave_far}` ∩ verify `{upper_corner, break_near, break_far}` = ∅).

### 4.1 ตารางข้อมูล Viewer & การคลิกชิ้นส่วน (`viewer/{case}.json`, `e1ae6ab2`)

| กรณี | Run ID | Spec ID | SHA-256 ปก (12 ตัว) | `restored===cover` | `neutral!==cover` | ตำแหน่งกล้อง `position → target` (ม.) | คลิกกระจกโรงรถ |
|---|---|---|---|---|---|---|---:|
| MUJI ซ้าย | `79711902-f189-41ee-803e-eb8254f03b74` | `cb36ef80-f2ff-4307-80fe-e6994d9a38b7` | `9fe5db6fba34` | ✅ `True` | ✅ `True` | `[-9.370, -6.570, 2.084] → [7.402, 8.143, 3.732]` | **3/3** (`c062827e`, `d8c1e565`, `6f250da8`) |
| MUJI ขวา | `e837fcc1-59bd-4c28-bcdc-3c13374d8e48` | `46e6961e-aac9-4743-a61b-3e5584432fb1` | `136da247ef1f` | ✅ `True` | ✅ `True` | `[23.870, -6.570, 2.084] → [7.098, 8.143, 3.732]` | **3/3** (`81bafd08`, `ed86bbb2`, `bfdf51f9`) |
| HIP ซ้าย | `0edab589-da17-4376-9e5b-77d1f7f80bf2` | `15e5f066-3397-4a7e-908b-34a8219f4fdb` | `24e0a587635d` | ✅ `True` | ✅ `True` | `[-0.147, -15.738, 2.451] → [8.690, 7.517, 3.963]` | N/A |
| HIP ขวา | `7c0c630d-9480-4838-98c9-64f306ab0a05` | `e5917d42-0919-49ee-89c0-580222047405` | `752403dc2105` | ✅ `True` | ✅ `True` | `[14.647, -15.738, 2.451] → [5.810, 7.517, 3.963]` | N/A |

### 4.2 พิกัดจุดวัดจริง (พิกเซลบน `1229×748` ตรวจลงกากบาทซ้อน PNG จริงแล้ว) และผล `review_pilot_projection_v2`

- **MUJI ซ้าย (`9fe5db6fba34`):** `x_px = {garage_outer: 305.9, garage_front_col: 642.3, garage_inner: 812.8, glazing_center: 834.1, entry_door: 894.1, porch_post: 956.1, round_window: 1011.5, opposite: 1054.4, eave_near: 849.7, eave_far: 1101.0}`, `y_px = {eave_near: 365.5, eave_far: 393.8, round_window: 482.6}`
- **MUJI ขวา (`136da247ef1f`):** `x_px = {garage_outer: 923.1, garage_front_col: 586.7, garage_inner: 416.2, glazing_center: 394.9, entry_door: 334.9, porch_post: 272.9, round_window: 217.5, opposite: 174.6, eave_near: 379.3, eave_far: 128.0}`, `y_px = {eave_near: 365.5, eave_far: 393.8, round_window: 482.6}`
- **HIP ซ้าย (`24e0a587635d`):** `x_px = {garage_outer: 255.4, opposite: 940.5, upper_corner: 221.0, eave_near: 168.3, break_near: 511.5, break_far: 631.6, eave_far: 1024.8}`
- **HIP ขวา (`752403dc2105`):** `x_px = {garage_outer: 973.6, opposite: 288.5, upper_corner: 1008.0, eave_near: 1060.7, break_near: 717.5, break_far: 597.4, eave_far: 204.2}`

| แบบบ้าน / ตัวชี้วัด | ค่าเป้าหมาย (Ref) | ค่าจริงซ้าย | ค่าจริงขวา | ผลต่าง (pp) | เกณฑ์ (±pp) | ผล `review_pilot_projection_v2` |
|---|---:|---:|---:|---:|---:|---|
| **MUJI** `garage_fraction` | `+0.5628` | `+0.6772` | `+0.6772` | **`+11.44`** | `12.0` | ✅ ผ่านเกณฑ์ |
| **MUJI** `glazing_before_door` (side) | `+0.0980` | `+0.0802` | `+0.0802` | `-1.78` | `> 0` | ✅ ถูกด้าน |
| **MUJI** `porch_post_beyond_door` (side) | `+0.0402` | `+0.0828` | `+0.0828` | `+4.26` | `> 0` | ✅ ถูกด้าน |
| **MUJI** `round_window_beyond_porch_post` (side) | `+0.1658` | `+0.0740` | `+0.0740` | `-9.18` | `> 0` | ✅ ถูกด้าน |
| **MUJI** `round_window_inside_facade` (side) | `+0.0628` | `+0.0573` | `+0.0573` | `-0.55` | `> 0` | ✅ ถูกด้าน |
| **MUJI** `porch_post_fraction` | `+0.7714` | `+0.8687` | `+0.8687` | **`+9.73`** | `12.0` | ✅ ผ่านเกณฑ์ |
| **MUJI** `round_window_fraction` | `+0.9372` | `+0.9427` | `+0.9427` | **`+0.55`** | `10.0` | ✅ ผ่านเกณฑ์ |
| **MUJI** `apparent_eave_rise` | `+0.0838` | `+0.1126` | `+0.1126` | **`+2.88`** | `8.0` | ✅ ผ่านเกณฑ์ (r01 เดิม −22.1 pp) |
| **สรุป MUJI ซ้าย & ขวา** | — | — | — | — | — | **`PROPORTIONS_WITHIN_V2_LIMITS`** (สมมาตรซ้าย=ขวา 100%) |
| **HIP** `eave_inset` (side + tol) | `+0.1063` | `-0.1271` | `-0.1271` | **`-23.35`** | `8.0` & `> 0` | ❌ **`FAIL` (wrong_side)** — ดูคำอธิบายด้านล่าง |
| **HIP** `upper_corner_inset` (side + tol) | `+0.1708` | `-0.0502` | `-0.0502` | **`-22.10`** | `8.0` & `> 0` | ❌ **`FAIL` (wrong_side)** — ดูคำอธิบายด้านล่าง |
| **HIP** `near_wing` | `+0.2685` | `+0.4007` | `+0.4007` | **`+13.22`** | `10.0` | ❌ **`FAIL` (out_of_tolerance)** |
| **HIP** `far_wing` | `+0.5165` | `+0.4591` | `+0.4591` | **`-5.74`** | `10.0` | ✅ ผ่านเกณฑ์ |
| **สรุป HIP ซ้าย & ขวา** | — | — | — | — | — | **`FAIL` ตามจริง** (สมมาตรซ้าย=ขวา 100%, ไม่บิดกล้อง) |

**คำอธิบายเชิงเรขาคณิตของ HIP A2 (`eave_inset` / `upper_corner_inset`):** ภาพอ้างอิง `SC-2F-HIP.jpg` v1 ถอยแนวผนังชั้น 2 ด้านข้างโรงรถเข้า ~1.8–2.2 ม. เพื่อทำระเบียงโอบรูปตัว L แต่ในกรอบเดิมที่เจ้าของสั่งคงไว้ (`10.50 × 11.00 ม.`) ห้องน้ำชั้น 1–2 (`BATH-01`/`BATH-02`) ซ้อนแกนท่อที่มุมหลังซ้าย `x = 2.075 ม.` (`pilot_wc_axis = 2.235 / 12.265 ม.` ล็อกไว้ใน CP0) ทำให้ผนังชั้น 2 ด้านซ้ายเสมอกับเสานอกโรงรถและชายคา `1.0 ม.` ยื่นพ้นเสานอกโรงรถออกไป จึงเป็นไปไม่ได้เชิงเรขาคณิตที่จะทำให้ `eave_inset > 0` และ `upper_corner_inset > 0` พร้อมกันโดยไม่ (ก) ขยายหน้ากว้างกรอบ (ทางเลือก `12.00 × 11.00 ม.` ใน `#138`) หรือ (ข) ย้ายแกนห้องน้ำ/ลดขนาด `BED-03` และ `BATH-02` ข้าน้อยจึงคงผังและแกน CP0 เดิมไว้ แก้รูปทรงจริงที่ทำได้ในกรอบ (หลังคาตัว L 6 ผืน, ระเบียงกระจกเปิดฟ้า, พอร์ติโก้, หน้าต่าง+ไม้ `FOYER-02`) และรายงานผล `FAIL` ของ HIP A2 ตามความจริง

### 4.3 ผลทดสอบเคสลบ (Negative Controls)

1. **สลับมือ (`muji-left` แต่ป้าย `hand="right"`):** `span = -748.5 px <= 0` → `ValueError("Invalid baseline or hand")` ✅
2. **จุดหาย (ตัด `porch_post`):** `ValueError("Missing observed landmark or field")` ✅
3. **เสาเฉลียงผิดข้าง (`porch_post` อยู่ซ้ายประตู):** `status = FAIL`, `wrong_side = ["porch_post_beyond_door"]` ✅
4. **ช่องกลมผิดข้าง (`round_window` อยู่ซ้ายเสาเฉลียง):** `status = FAIL`, `wrong_side = ["round_window_beyond_porch_post"]` ✅
5. **ชายคา/มุมบน HIP ผิดด้าน (ภาพจริง `e1ae6ab2`):** `status = FAIL`, `wrong_side = ["eave_inset", "upper_corner_inset"]` ✅
6. **ใช้ภาพ Ref เป็นผู้สมัครเอง (`78ec2a61...`):** `ValueError("A reference image cannot serve as its own candidate")` ✅
(เคสทั้งหมดผูกเป็น automated test ใน `test_archetype_catalog.py` และผ่านบน CircleCI แล้ว)

---

## 5. ตารางเทียบ MUJI ครบ 11 ช่อง (`SC-1F-MUJI_overview_11_ai.png`) + 2 มุมอนุมาน + ตรวจรอบบ้าน

| ช่องอ้างอิง | มุม WebGL (`viewer-evidence`) | ผลตรวจด้วยตาบน `e1ae6ab2` | จุดต่างที่ออกแบบตามผังจริง / หมายเหตุ |
|---|---|---|---|
| `00_catalog_cover` | `cover` + `neutral` | ✅ จั่ว, ลอนหลังคา, ฝ้าไม้, กรอบโรงรถบาง `0.369 ม.` ไร้ Z-fighting, กระจกเต็มบาน, ประตูเว้า+มือจับ, เสาเฉลียง, ช่องกลม, บันได 2 ขั้น | สีพื้น (`neutral`) แยกขอบประตู/หน้าต่าง/ช่องกลมชัด |
| `01_front` | `front` | ✅ สัดส่วนหน้าจั่วและระดับกรอบโรงรถเสมอแนวชายคาจั่วตรง 1:1 | — |
| `02_back` | `rear` | ✅ ผนังหลังปิดสนิท มีหน้าต่างห้องน้ำ/ครัว/ทานข้าวครบ 3 ช่อง | ภาพ Ref มีประตูหลังครัว แต่ผัง `fixed-frame-1217-v1` มีเฉพาะหน้าต่าง 3 บาน (ไม่มีประตูหลัง) |
| `03_left` | `left` | ✅ กรอบโรงรถบางเสมอเสา, ช่องกระจกแนวตั้ง 3 บาน + ประตูเชื่อมเข้าบ้าน | ผัง `fixed-frame-1217-v1` ไม่มีหน้าต่างบานที่ 4 หลังโรงรถฝั่งซ้าย (`DIN-01` เปิดออกด้านหลังแทน) |
| `04_right` | `right` | ✅ หน้าจั่วด้านข้าง, หน้าต่างห้องนอน + หน้าต่างห้องน้ำ | ภาพ Ref แสดงหน้าต่างห้องนอน 2 บาน; ผัง `fixed-frame-1217-v1` มี 1 บานใหญ่ + 1 บานห้องน้ำ |
| `05_front_left_45` | `frontLeft` | ✅ เห็นความลึกช่องประตูเว้า, แนวเสาเฉลียง, กรอบโรงรถไร้รอยต่อ | — |
| `06_front_right_45` | `frontRight` | ✅ เห็นช่องกลมเจาะทะลุ, ซุ้มไม้ไม่โผล่พ้นชายคา, ผนังด้านขวาต่อเนื่อง | — |
| `07_back_left_45` | `rearLeft` | ✅ หลังคาจั่วกับหลังคาโรงรถชนแนบสนิท, ช่องกระจก 3 บานต่อเนื่อง | — |
| `10_worm_front_eave` | `low` | ✅ เห็นฝ้าไม้ใต้ชายคาจั่วกับฝ้าซุ้มประตูต่อเนื่อง ไม่มีชิ้นลอย | — |
| `11_worm_carport_soffit` | `low` + `left` | ✅ เห็นฝ้าไม้ใต้กันสาดโรงรถเต็มผืน (แยกจากฝ้าเพดาน `ARCH-SOFFIT-V3` ใน BOQ) | — |
| `12_worm_entry_balcony` | `low` + `front` | ✅ เห็นชานพัก 2 ขั้น, แผ่นไม้กรุซุ้มประตูตัดพอดีใต้ฝ้า, มือจับประตู | — |
| `08_back_right_45` *(อนุมานจากผัง)* | `rearRight` | ✅ ไม่มีผนังเปิดโหว่หรือชิ้นส่วนลอย | แยกเป็นมุมอนุมานจากผังตาม `pilot_landmarks_v2.json` |
| `09_top_roof` *(อนุมานจากผัง)* | `top` + `overview` + `roof-off` + `cutaway` | ✅ สันจั่วตรงแนว X, กันสาดแนบผนังไม่ทับซ้อน, เปิดหลังคาแล้วครบทุกห้องและช่องเจาะตรง 2D | แยกเป็นมุมอนุมานจากผัง; HIP `top`/`roof-off` แสดงหลังคาตัว L 6 ผืนและระเบียงเปิดฟ้าชัดเจน |

*(ข้อสังเกตย่อยเดิมใน HIP: จุดดำเล็กเหนือหน้าต่างโถงบันไดชั้น 1 ใน `hip-left/right-cover` เป็นปลายราวจับบันไดภายในที่ติดอยู่ตั้งแต่ `962e510c` ไม่ได้เพิ่มจาก CP1/r03 เก็บไว้แก้ในงานบันไดแยกเพื่อไม่แตะขอบเขต stair)*

---

## 6. ผลกระทบต่อ 2D, ระบบไฟฟ้า, BOQ, โครงสร้าง (C038) และ CP0 (C044) เทียบ `962e510c → e1ae6ab2`

| กรณี | JSON SHA12 (`e1ae6ab2`) | ภายใน (ตร.ม.) | ตู้ LP-1 (ม.) / C-02 | BOQ มีราคา (บาท) | ขาดราคา/ทั้งหมด | แรงคงที่ Civil V2 (kN) | คาน Civil V2 | หัวผนัง C038 (kN) | C044 ขาด Z / สัญลักษณ์ / F2 `stacked_fit` |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| **MUJI ซ้าย** | `180EB4FAF81E` | `63.21` *(คงเดิม)* | `(5.54, 4.19)` · `14.14 ม.` | `184,767.05` *(+0.00)* | `36/87` *(คงเดิม, มี `ARCH-SOFFIT-V3 19.14 ตร.ม.`)* | `1315.1100` *(+0.0000)* | `13` (`123.192 kN`) | `0.00000` | `95 / 0` · F1 `stacked_fit=True` *(คงเดิม)* |
| **MUJI ขวา** | `8CFD5C72675E` | `63.21` *(คงเดิม)* | `(8.96, 4.19)` · `14.14 ม.` | `184,767.05` *(+0.00)* | `36/87` *(คงเดิม, มี `ARCH-SOFFIT-V3 19.14 ตร.ม.`)* | `1315.1100` *(+0.0000)* | `13` (`123.192 kN`) | `0.00000` | `95 / 0` · F1 `stacked_fit=True` *(คงเดิม)* |
| **HIP ซ้าย** | `02E633075806` | `121.8289` *(คงเดิม: 61.6757 + 60.1532)* | `(10.56, 3.595)` *(คงเดิม)* | `303,556.06` *(+4,500.00)* | `38/117` *(+1 แถวหน้าต่าง `FOYER-02`)* | `2816.6995` *(-29.4648)* | `24` (`294.132 kN`) | **`0.48465`** *(คงเดิม)* | `142 / 9` · F2 **`stacked_fit=False`** (`upper_m=5.0687`, `free_band=-0.0013`) |
| **HIP ขวา** | `87AB1889DA8B` | `121.8289` *(คงเดิม: 61.6757 + 60.1532)* | `(3.94, 3.595)` *(คงเดิม)* | `303,556.06` *(+4,500.00)* | `38/117` *(+1 แถวหน้าต่าง `FOYER-02`)* | `2816.6995` *(-29.4648)* | `24` (`294.132 kN`) | **`0.48465`** *(คงเดิม)* | `141 / 9` · F2 **`stacked_fit=False`** (`upper_m=5.0687`, `free_band=-0.0013`) |

**คำอธิบายส่วนต่าง BOQ & โครงสร้าง HIP (ซ้าย = ขวา ตรงกันทุกทศนิยม):**
1. **`+4,500.00 บาท` (`116 → 117` แถว, ขาดราคา `38` คงเดิม):** มาจากหน้าต่างบานเลื่อนหน้าบ้าน `FOYER-02` (`1.0 × 1.5 ม.`, `SC-2F-HIP/foyer-front-window-v2`, รหัส `ARCH-WINDOW-GENERIC`, สถานะ `PROVISIONAL`, `VAT_EXCLUDED`) — ไม่ใช่ยอดเสนอขายและยังไม่ปิด `#140`
2. **คอนกรีตเสา `-0.104 ลบ.ม.` (`2.088 → 1.984 ลบ.ม.`):** ตรงเป๊ะกับเสามุมระเบียง `C-A1-F2`/`C-C1-F2` ที่ลดจาก `2.80 ม.` เป็นตอม่อขอบระเบียง `0.20 ม.` (`0.20 × 0.20 × 2.60 = 0.104 ลบ.ม.`, น้ำหนักลด `2.4960 kN`)
3. **แรงคงที่รวม `-29.4648 kN` (`2846.1643 → 2816.6995 kN`):** มาจากพื้นที่หลังคาตัว L ลดลงเหนือระเบียงเปิดฟ้า (`-26.9688 kN`) + น้ำหนักเสามุมระเบียง (`-2.4960 kN`) = `-29.4648 kN` สมดุลแรงแนวดิ่ง `dead_error = 4.5e-13 kN`, `live_error = 5.7e-14 kN`, คานโครงสร้างครบ `24/24` และฐานรากผ่านครบ `9/9` (สมมาตรซ้าย–ขวาเช่น ซ้าย `F1=176.798 kN` == ขวา `F7=176.798 kN`)
4. **งานระบบและ C044:** รวม 4 Run คงฐานขาดระดับ Z ที่ `473` จุดแนว + `18` จุดสัญลักษณ์, ทาบ XY `1,007` แถว / `486` คู่, ตัดระดับทดลอง `17` แถว และคงคู่เป้าหมาย coplanar ชั้นบนของ HIP ทั้งซ้าย–ขวาครบถ้วน ห้ามใช้ `trial_xyz` เข้ารายการปริมาณ

---

## 7. ข้อความส่งตรวจให้ Codex (REVIEW_GUIDE.md:56)

> ขอให้ตรวจ CP1 / r03 · Ticket `#138` และ `#131 C038` · base `962e510c55a6bd9ee2fa565cd5eaf135c801f730` → candidate `e1ae6ab2ecf43d915d3050bd068e01e8a006ed73` · packet `.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp1/r03/REVIEW_PACKET.md` · Walkthrough `.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp1/r03/HANDOFF.md` · CircleCI `https://app.circleci.com/workflow/e4641ff5-74e5-49bf-b529-7f673b03daff` (7/7 GREEN, `master-red-ledger` 1,301/1,301, `viewer-evidence` 4/4 Chromium 60 PNG + 4 JSON) · Run `79711902` (MUJI-L), `e837fcc1` (MUJI-R), `0edab589` (HIP-L), `7c0c630d` (HIP-R) · ไฟล์และสาขาที่รับผิดชอบ: `pilot_layout.py` (สถาปัตย์), `roof_geometry.py` & `framing_load_path.py` (โครงสร้าง/หลังคา), `brief_materialization.py` (ประสานร่าง), `scene_compiler.py` & `preview_renderer.py` (โมเดล 3D ร่วม), `Viewer3D/model.ts` (เว็บ Viewer), + test 4 ไฟล์และ `regression_timings.json` · เปลี่ยน: แก้กรอบโรงรถ/กระจกหน้า/ชายคา/Z-fighting/สีพื้น MUJI และแก้หลังคาตัว L 6 ผืน/ระเบียงกระจก/ตอม่อขอบระเบียง/พอร์ติโก้/หน้าต่างและไม้ `FOYER-02` HIP พร้อมปิด 2 ประเด็นที่ Codex ทักเรื่อง `ARCH-SOFFIT-V3` และ HIP `stacked_fit`/คาน 24 ตัว · ต้องคง: กรอบ `10.50×10.50` และ `10.50×11.00 ม.`, LP-1/C-02/หน้าต่างโรงรถ 3/3, `ARCH-SOFFIT-V3 19.14 ตร.ม. UNPRICED`, คาน HIP 24 ตัว, `0.48465 kN` C038, CP0 `stacked_fit=False` และคู่ coplanar ทั้งหมด, DXF นอกเทสต์ · ยังขาด: การตัดสินใจข้อขัดแย้งเรขาคณิต HIP A2 (`eave_inset`/`upper_corner_inset` เป็นลบในกรอบ `10.50×11.00 ม.` เพราะแกน `BATH-01/02` ล็อกที่ `x=2.075 ม.`) และ Full + ROUND ปิดใบหลังผ่านตรวจอิสระ · ขอผลราย A1–A3 / C038 และข้อแก้ก่อนเริ่ม CP2 `#139`
