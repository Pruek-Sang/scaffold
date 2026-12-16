# SCAFFOLD — Active Multi-Agent Relay Board & Master Checklist (SSOT)

> **ปิดครบแล้ว 40/40 สำหรับงานซอฟต์แวร์และแบบตัวอย่าง · DONE · ค้าง 0 ข้อ**
>
> ไม่มีงานค้างในชุดนี้ ห้ามเปิด 27 ข้อเดิมซ้ำจากยอด 13/40 ซึ่งใช้ติดตามหลักฐานก่อสร้างจริงเท่านั้น แบบตัวอย่างใช้ดูและแก้ต่อได้ ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง
>
> อัปเดต 2026-12-16 12:23 ICT · [แผนลงมือ RF00–RF08 ฉบับเต็ม (61 ใบงานย่อย)](./SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md) · [รายงาน Refactor รวม](../../../SCAFFOLD_HOUSE_3D_V1_REPORT.md#refactor) · **ปิด RED #124 (`RF-RED-01`) & #125 (`RF-RED-02`) แล้ว** · **RF00 #126 DONE** · [receipt](./SCAFFOLD_RF00_BASELINE_RECEIPT_20261214.md) · **RF01 #127 DONE 8/8** · **RF02 #128 DONE 4/4** · [x] RF03 #129 DONE 8/8 · [x] RF04 #130 DONE 6/6 · กำลังตรวจ #131 RF05 C038–C046 · [ผลไฟล์ส่งออกและปั๊ม MUJI](RF05_REVIEW_20261216.md) · [ผลโครงสร้างเดิม](RF05_RECHECK_20261215.json) · [ตรวจประตูและ BOQ ล่าสุด](RF04_ENTRY_RECHECK_20261215.json) · รูปลักษณ์คงค้าง RF06
> **CircleCI** · ตรวจ Fast ทุก Push และ Full ก่อนปิด Ticket ใช้ [คำสั่งส่งงานและตรวจใบรับผล](../../../SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md) · ตรวจ Production เฉพาะคำสั่งแยกบน main
> **GitHub Issue Tracker — แผน Refactor RF00–RF08 (`label:refactor-rf`):** https://github.com/Pruek-Sang/scaffold/issues?q=is%3Aissue+label%3Arefactor-rf (`#124`–`#135`)
> **สถานะ Git** · [RF01.01–04 บน main แล้ว](./SCAFFOLD_RF01_01_04_20261214.md) · [RF01.05–08 ตรวจแล้ว](./SCAFFOLD_RF01_05_08_20261214.md) · [RF02.01–04 ตรวจแล้ว](./SCAFFOLD_RF02_01_04_20261214.md) · [RF03.01–08 ตรวจแล้ว](./SCAFFOLD_RF03_01_08_20261214.md) · [x] RF04 DONE 6/6 · [หลักฐาน HIP](./RF04_HIP_20261215/README.md)
> **แหล่งบันทึก Handoff หลัก:** ไฟล์ใน Repo (`CHECKPOINT.md`, `.planning/STATE.md`, `PHASE28I_T2_HANDOFF_20261213.md`, `ACTIVE_RELAY_BOARD.json`) *(การซิงก์เข้า Obsidian เป็นทางเลือกเมื่อกำหนดพาธ Vault เท่านั้น)*
>
> **วัตถุดิบผัง RF04 แยกจาก 40 ข้อ** · READY_FOR_2D_PILOT · [แผนและ Handoff](./SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md) · [ทะเบียนตรวจ 48 รายการ](./SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md)
>
> **Workspace เดียว:** `D:/Linux_Work/SCAFFOLD_canvas_detail`
> **Branch เดียว:** `main` *(ตรวจสถานะเทียบ `origin/main` และ `codex/phase28-engineer-ready-cad` ก่อนรับช่วง)*
> **Machine-Readable Board:** [`ACTIVE_RELAY_BOARD.json`](./ACTIVE_RELAY_BOARD.json)
> **GitHub Issue Tracker (Filter ทั้งหมดในคลิกเดียว):** https://github.com/Pruek-Sang/scaffold/issues?q=is%3Aissue+is%3Aopen+label%3Arelay-board (`#116`–`#123`)
> **แหล่งข้อมูลราคากลาง + ค่าดิน 6 ภาค + สเปกตู้ LP-1 (`W1-02A` DONE ระดับซอฟต์แวร์):**
> - รายงานฉบับเต็ม: [`SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md`](./SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md) *(หน่วยตรงกันครบ 44/44 รหัสแล้ว)*
> - ไฟล์ JSON ในโปรแกรม: [`src/backend/app/assets/boq/thai-preliminary-2026-q2.json`](../../backend/app/assets/boq/thai-preliminary-2026-q2.json)
> - ทะเบียนประวัติ 40 ข้อฉบับเต็ม + Triage 9 แผ่น CAD: [`PHASE28I_ISSUE_REGISTER_20261212.md`](./PHASE28I_ISSUE_REGISTER_20261212.md)

---

## 1. คำสั่งบังคับเรื่องนำข้อมูลราคากลางและค่ากลางเข้าโปรแกรม/DB (`W1-02A`)

> **CRITICAL DIRECTIVE จากเจ้าของโครงการ:**
> อย่าเก็บ `thai-preliminary-2026-q2.json` ไว้เป็นแค่ตารางเปรียบเทียบแยกนอกระบบ!
> ใน Ticket **`W1-02A`** ต้องนำเข้า/ผูกข้อมูลจาก `SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md` และ `src/backend/app/assets/boq/thai-preliminary-2026-q2.json` **เข้าไปใน DB Preliminary Price Book (`seed_catalog_price_v2.py` / `price_books`) และ Runtime Engine (`runtime_spec.py` / `design_runs.py` / `mep_design_basis.py` / `estimate_reference.py`)** เพื่อให้โปรแกรมเรียกใช้คำนวณจริงได้ทันทีทั้ง:
> 1. **ค่าดินเบื้องต้น 6 ภาค** (`regional_profiles`: กทม. เสาเข็ม + 5 ภาคฐานแผ่ร่าง, คง `soil_test_required=True`)
> 2. **สเปกตู้ไฟ LP-1** (`lp1_panel_profiles`: Profile A Plug-on, Profile B DIN-Rail 24M + เพิ่ม Profile C 3 เฟสสำหรับโหลดสูงอย่าง `QA-HARD13`)
> 3. **ราคากลางตลาดไทย Q2/2569 ครบ 44 รายการ + ตัวคูณวัสดุ/ค่าแรง 6 ภาค** (`midrange_unit_prices_bkk_2026q2_ex_vat` รวม RCBO, เหล็ก DB12/DB16/DB20/RB9, ปูนฉาบ+TOA 4Seasons, แอร์ Daikin/Mitsubishi 9k–18k, หลังคา SCG/BlueScope, เชิงชาย/ฝ้าชายคา, ประตู WPC D03, ปั๊มน้ำ 200/250/400W, สุขภัณฑ์ COTTO, ดาวน์ไลท์ Philips)
> - **กฎเหล็กความซื่อสัตย์:** คงป้าย **`PRELIMINARY / ราคากลางอ้างอิง Q2/2569`** แยกจาก `Approved Quote` และไม่ปลดล็อก `Construction Sign-Off` แทนผลเจาะดิน/ใบอนุญาตวิศวกร · ให้ลูกค้าเปิดไปแก้รุ่น/ราคาใน Excel (`BOQ-*.xlsx`) เองได้หากต้องการ

---

## 2. กติการับช่วง & 5 ขั้นตอนปิดจบ (บังคับทุก Agent / Codex ทุกบัญชี)

1. **อ่านไฟล์นี้และ `ACTIVE_RELAY_BOARD.json` ก่อนเริ่ม (10 วินาที):** รัน `git pull --ff-only origin main` + ตรวจ `git status -sb` และ `git log -1 --oneline` บนสาขา **`main`**
2. **Smart Test-Reuse (ไม่เสียเวลารันเทสต์ซ้ำ):** Ticket ที่ `DONE` (**`W0-01`**, **`W1-01`**, **`W1-06`**, **`W1-02B`**, **`W1-04`**, **`W1-02A`**, **`W1-03`**, **`W1-05`**, **`W1-07`**, **`W2-01`**, **`W3-01`**, **`W3-02`**, **`W3-03`**) รวมทั้ง **`W2-02`** และ **`W4-01`** **ห้ามรันเทสต์ซ้ำ** เว้นแต่ diff แตะ dependency ของมัน
3. **ห้ามสร้างสาขา/worktree/โครงการทดสอบซ้ำ** ใช้เฉพาะ T2Thai โครงการ `5f168f8a-c995-49a2-a58e-d1e088739e66` Run `07aa1072-9d4b-44e0-9ff9-f91a49ed607e` และ QA-HARD13 โครงการ `69c93915-ef88-4187-872e-01cf1423b5a1` Run รุ่น 4 `5fa587a6-8454-4c0c-ba60-e9751ab42889`
4. **กติกาปิดจบ 1 Ticket (ทำครบทั้ง 5 ขั้นก่อนตอบกลับเสมอ):**
   1. ติ๊ก `[x]` และเปลี่ยนเป็น `✅ DONE` ใน `src/docs/outputs/ACTIVE_RELAY_BOARD.md` (หมวด 3, 4, 5)
   2. อัปเดต `status` / `sw_ready` / `done` / `verified_receipt` ใน `src/docs/outputs/ACTIVE_RELAY_BOARD.json`
   3. อัปเดตรายชื่อ Ticket ที่ `DONE` และ Ticket ถัดไปที่หัวไฟล์ `AGENTS.md` (ย่อหน้า `ACTIVE MULTI-AGENT RELAY SSOT`)
   4. แปะสรุป Commit + ผลเทสต์ไว้บนสุดของ `scratch/p14-audit-1212/resume1212/CHECKPOINT.md`, `.planning/STATE.md` และ `src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md`
   5. Commit ลง `main` **โดยใส่ `Closes #<เลขIssue>` ท้าย Commit Message** (เพื่อให้ GitHub ปิด Ticket อัตโนมัติโดยไม่ต้องใช้ `gh` CLI) → ซิงก์ `git branch -f codex/phase28-engineer-ready-cad main` → `git push origin main` และ `git push origin codex/phase28-engineer-ready-cad`

---

## 3. งานที่ปิดแล้ว (Wave 0–4)

- [x] DONE_LOCAL · แยก MVC ส่วนคำนวณ 9 สาขาและตัวเลือกหน้า Brief แล้ว
- [x] DONE_LOCAL · รับภาพและตรวจข้อมูล V1 เท่านั้น · รับภาพ 12/12 · ดัชนี 1.0.1 ตรงกัน · เกินเต็มกรอบ 2 แบบ เกินเมื่อหักจอดเพิ่ม 5 แบบ อีก 5 แบบต้องวัดจากผัง
- [x] PLAN_READY · [แผนลงมือ RF00–RF08 ฉบับเต็ม (61 ข้อย่อย)](./SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md) · [รายงาน Refactor รวม](../../../SCAFFOLD_HOUSE_3D_V1_REPORT.md#delivery)
- [x] **RF-RED-01 (`#124`)** · ปิดบั๊ก `A-00` ไม่ออกบน Cloud Build (`exports.py` `release_read_transaction=True` + `db.rollback()` expired ORM)
- [x] **RF-RED-02 (`#125`)** · เชื่อมแผน 225 KB + คิว GitHub Tickets (`#124`–`#135`) เข้า SSOT ครบ 4 ไฟล์
- [ ] คิว GitHub Tickets แผน Refactor เรียง Priority & Sequence (`#126`–`#130` DONE · `#131`–`#135` OPEN · 61 ใบงานย่อย · 48 รหัส MVC · ครบ 6 ช่องว่าง):

| Ticket | GitHub Issue | Priority | Seq | สถานะ | ขอบเขตหลัก (อ้างอิง `SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md`) |
|---|---|---|---:|---|---|
| **RF-RED-01** | `#124` | 🔴 **P0-RED** | RED-01 | ✅ **DONE** | แก้บั๊ก Cloud Build `f2df1963` (`A-00` ไม่ออกเพราะ expired ORM หลัง `db.rollback()`) + regression test |
| **RF-RED-02** | `#125` | 🔴 **P0-RED** | RED-02 | ✅ **DONE** | เชื่อมแผน 225 KB + GitHub Tickets `#124`–`#135` เข้า SSOT + มาตรฐาน Handoff ใน Repo |
| **RF00** | `#126` | 🟠 **P0** | 01 | [x] **DONE** | RF00.01–11 เก็บฐานและทดสอบตัวตรวจจับ 22/22 · 7 modified + 31 untracked · [receipt](./SCAFFOLD_RF00_BASELINE_RECEIPT_20261214.md) · ไม่อนุมัติแบบ |
| **RF01** | `#127` | 🟠 **P0** | 02 | [x] **DONE 8/8** | [x] RF01.01–08 · MVC, Catalog, shell, API, QA02, retry · [ผลตรวจและข้อผิดเดิม](./SCAFFOLD_RF01_05_08_20261214.md) |
| **RF02** | `#128` | 🟡 **P1** | 03 | [x] **DONE 4/4** | [x] RF02.01–04 · [Gallery 12 แบบ ธีม ภาพแนวคิดในร่าง และผลตรวจ 3 ขนาดจอ](./SCAFFOLD_RF02_01_04_20261214.md) |
| **RF03** | `#129` | 🟠 **P0** | 04 | [x] **DONE 8/8** | [x] RF03.01–08 · [SC → Spec, IN01–09, การ์ดห้าหมวด ที่ดิน และทวนก่อนส่ง](./SCAFFOLD_RF03_01_08_20261214.md) |
| **RF04** | `#130` | 🟠 **P0** | 05 | [x] **DONE 6/6** | C032–C037 · [HIP สองชั้น](./RF04_HIP_20261215/README.md) · `b6953a83` และ `0a1c79e0` · [Full #130](../../../scratch/ci/receipts/130.json) · Vitest 249, Chromium 16, Fast 286, Full 2231 passed. ROUND 55/66 passed, 11 known failures, 0 new regressions. · ส่งต่อ C038 ตรวจการกระจายแรงที่ขอบพื้นคร่อมคาน · [LP-1 พ้นวงเปิดในผังทั้งสองด้าน](./RF04_MUJI_20261215/lp1-placement.json) · [MUJI จอดซ้ายและขวา E-SLD 100 ผ่าน 3/10 แผ่น เหลือ 11 รหัสหลังคาต่อด้าน](./RF04_MUJI_20261215/din-evidence.json) · [ตรวจขนาดต่ำสุดและหลักฐานหลังคา](./RF04_MUJI_20261215/README.md) · นำร่อง 2D-First (`SC-1F-MUJI` → `SC-2F-HIP`), เคาะพื้นที่สุทธิ (Gap #5), Mirror/Stretch/Roof/Section (`AR01`–`AR09`, `RF04.01`–`RF04.06`) |
| **RF05** | `#131` | 🟠 **P0** | 06 | 🟠 **IN_PROGRESS** | C038–C046 · รอ Full · Structural, 3D MEP Z-Axis (ไม่เติม Z=0 หลอก), Clash, Single-ID BOQ & Frozen Pricing (`ST/PL/AC/EL/PV/QS`, `RF05.01`–`RF05.09`) |
| **RF06** | `#132` | 🟡 **P1** | 07 | ⬜ **OPEN** | Unified Three.js PBR + Lapin IFC4 (เปิด 3D อัตโนมัติ, หมุน 360°, ตัดทึบ, ตกแต่งซ่อนได้, 6 X-Ray, ≥30 FPS) (`BIM01`–`06`, `RF06.01`–`05`) |
| **RF07** | `#133` | 🟠 **P0** | 08 | ⬜ **OPEN** | Run-Pinned Studio Workspace, 32-Doc RBAC (`QA01`), ปิด 17/22 CAD Scorecard Gaps & Single-Edit Ripple (`RF07.01`–`RF07.05`) |
| **RF08-A** | `#134` | 🟡 **P1** | 09 | ⬜ **OPEN** | Pilot Full E2E Gate (`QA03`) + ขยาย 6 แบบหลังคาร่วม (`1F-HIP`, `TROPICAL`, `NORDIC`, `MODERN`, `2F-SHED`, `MODGABLE`) (`RF08.01`–`02`) |
| **RF08-B** | `#135` | 🟢 **P2** | 10 | ⬜ **OPEN** | ขยาย 4 แบบซับซ้อน (`COURTYARD`, `LOFT`, `SPLIT`, `DBLVOL` / `AR10`), Docker/Rollback & Staged Release (`QA04`, `RF08.03`–`05`) |

- [x] DONE · 15/15 Tickets · ชุดตัวอย่าง `4ea5c28` ผ่าน pytest 41 และ Vitest 108

| Ticket | GitHub Issue | Wave | สถานะ | ขอบเขตงานหลัก & หลักฐานยืนยัน | เกี่ยวข้องกับข้อ |
|---|---|---|---|---|---|
| **W0-01** | — | Wave 0 | ✅ **DONE** | สร้างบอร์ดกลาง SSOT + Master Checklist 27+7 + ซิงก์ `main` ขึ้น GitHub (`d52ed6a`) | ระบบรับช่วง |
| **W1-01** | — | Wave 1 | ✅ **DONE** | ปิดบั๊กราคาโซลาร์ผิดพิกัด 140,700 บาท (`fec8d84`, 239 passed, Ruff 0, MyPy 0, Live QA-HARD13 UNPRICED 100%) | #29, #30, #31, #32 |
| **W1-06** | — | Wave 1 | ✅ **DONE** | 🟠 ปิดบั๊กภาพ 2D PDF ครบทั้ง 4 ข้อ (`f288143`, 275 passed + veraPDF 25/25 + A2 CAD truth gate `68/68` + ตรวจภาพ PNG ก่อน–หลัง 5 แผ่น) | #17, #18, #27, #34, #35, `NEW-43/45/46/47` |
| **W1-02B** | — | Wave 1 | ✅ **DONE** | ยืนยัน AC EER=10 conservative load sizing แยกจากเกณฑ์เลือก ≥11 + ปรับหน่วย `ELEC-LED-12W` (`ดวง/ea`) ตรงครบ 44/44 รหัส (`83a7c5b`, 149 passed, Ruff 0, MyPy 0) | #11, #19, #20, #31, #32 |
| **W1-04** | — | Wave 1 | ✅ **DONE** | Triage CAD 9 แผ่นตกบนทั้ง `QA-HARD13` และ `T2Thai` (`0` DXF errors/fixes, ทั้ง 9 แผ่นเป็น honest `NEEDS_EVIDENCE` gates) + ตาราง Dual-Level (58 passed) | #23, #27, #34, #35 |
| **W1-03** | *(ส่วนย้ายเสารวมใน #117)* | Wave 1 | [x] **DONE** | เพิ่ม 50 mm stair-column clearance audit/offset + แจ้งผนังเดี่ยว 150 vs 200/100 มม. & ฝ้าโรงรถขาด 0.40 ม. ใน JSON/`OWNER-SUMMARY` (`622f4b8`, 104 passed, Ruff 0, MyPy 0) และย้ายแนวเสา T3/T4/T6 แล้วใน #117 | #13, #14, #24, #25 |
| **W2-02** | รวมใน #123 | Wave 2 | [x] **DONE** | IFC nodes 141/253 · compile+IFC 0.060/0.113s ตามหลักฐานเดิม · Lapin Desktop 0.1.3015 · T2Thai 236 เฟรม / 5.006161 วินาที = 47.142 FPS · QA-HARD13 rev4 233 / 5.004344 = 46.560 FPS · ลากต่อเนื่องและจับคู่เวลา GPU กับ Renderer จริง | #36 |
| **W1-02A** | [**#116**](https://github.com/Pruek-Sang/scaffold/issues/116) (`Closes #116`) | Wave 1 | [x] **DONE** | PRELIMINARY 44 + 1 รายการ ดิน 6 ภาค LP-1 A/B/3P ยอดร่างแยกจาก ปร.4/ปร.5 แก้ราคาใน Excel ได้ · W1-02A scoped pytest 318 passed (78.16s), Ruff 0, MyPy 0 (360 files) | #01–04, #07, #17–20, #22, #24, #28, #29, #32 |
| **W1-05** | [**#117**](https://github.com/Pruek-Sang/scaffold/issues/117) (`Closes #117`) | Wave 1 | [x] **DONE** | ตรวจภาพ QA-HARD13 ทั้ง 5 แบบ ฐาน 16 จุด D03 ไปห้องทานข้าว ท่อหลบตู้ 3P ระยะบันได 50.2 มม. · 51 passed, Ruff 0, MyPy 0 | #01, #06, #15, #21, #25, #26, NEW-41, NEW-42 |
| **W1-07** | [**#118**](https://github.com/Pruek-Sang/scaffold/issues/118) (`Closes #118`) | Wave 1 | [x] **DONE** | QA-HARD13 revision4 ครบ 32 ไฟล์ · 200 tests · PDF/A 19/19 · DXF 6 สะอาด · สูตร 1,243/1,243 · ราคาโซลาร์ผิดพิกัด 0 บาท | #29, #30, #32, #34, #35 |
| **W2-01** | [**#119**](https://github.com/Pruek-Sang/scaffold/issues/119) (`Closes #119`) | Wave 2 | [x] **DONE** | เพิ่ม Interactive Choice Chips ใน Brief Mode (6 ภาคไทยดิน/ราคา, หลังคา จั่ว/ปั้นหยา/โมเดิร์น, ตู้ไฟ 1P/3P, โซลาร์/EV/แอร์) | #01, #03, #09, #10, #13 |
| **W3-01** | [**#120**](https://github.com/Pruek-Sang/scaffold/issues/120) (`Closes #120`) | Wave 3A | [x] **DONE** | **3D X-Ray MEP & Subgrade 5 มุมมองสไตล์ Revit `CPY`** ใน `scene_compiler.py` + `preview_renderer.py` + `A-12/3..A-12/5` (คง `z_honesty` ห้ามสร้าง `z=0` ปลอม) | #05, #08, #36, #40 |
| **W3-02** | [**#121**](https://github.com/Pruek-Sang/scaffold/issues/121) (`Closes #121`) | Wave 3B | [x] **DONE** | **Interactive Web 3D Viewer** (`GET /bim/scene.json` + R3F ใช้ไส้ใน MIT จาก `pascalorg/editor`: `frameloop="demand"`, `metricBox/Cylinder`, `THREE.Plane` Section Cut, `WallMode` โปร่งแสง, `.glb`, 2D Blueprint Underlay) | #36, #40 |
| **W3-03** | [**#122**](https://github.com/Pruek-Sang/scaffold/issues/122) (`Closes #122`) | Wave 3C | [x] **DONE** | **แบบขยายคานตามยาว 3 หน้าตัด + พื้น ค.ส.ล. มาตรฐานกรมโยธาฯ (`S-08`/`S-16`)** จาก Calculator-Owned `civil_v2` ใน `C4` & `S-STRUCTURAL-PRELIM.dxf` | #15, #27, #40, `NEW-44` |
| **W4-01** | [**#123**](https://github.com/Pruek-Sang/scaffold/issues/123) (`Closes #123`) | Wave 4 | [x] **DONE** | [ผลตรวจในเครื่อง](PHASE28I_W4_01_WALKTHROUGH_20261214.md) · 32×2 · PDF/A-2b 40/40 รวม PDF ใน CAD · DXF 11 ไฟล์ 0 errors/fixes · Excel 1,903/1,903 สูตรมีค่า · Lapin 47.142/46.560 FPS · Playwright 13 ภาพ · GLB 85/141 meshes · RBAC 200/403/409 · Ruff/MyPy 7 ไฟล์ | All |

---

## 4. ปิดครบแล้ว 40/40 สำหรับงานซอฟต์แวร์และแบบตัวอย่าง

- [x] RF04 #130 DONE · 7/12 Tickets · 37/61 ใบงานย่อย ยืนยันเฉพาะความพร้อมของร่าง แยกหลักฐานก่อสร้าง 13/40

- [x] DONE_LOCAL · [หลักฐาน MVC](./SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md) · AST ตรง 20/20 เทียบผล 14/14 กรณี ผลทดสอบรวมหลังตรวจซ้ำ Backend 590 และ Frontend 48 ผ่าน ไม่รวมงานเรนเดอร์ CAD เต็มชุด ฐานข้อมูล และ Cloud
- [x] ตรวจข้อมูล V1 แยกจาก 40 ข้อ · pytest เฉพาะคลังบ้าน 7/7 · Ruff และ MyPy ผ่าน 2 ไฟล์ · [ดูผลรายแบบ](./SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md#area)

- [x] DONE · ตรวจเลขข้อ 1–40 ครบและไม่ซ้ำตามทะเบียนเดิม 13 ข้อและบอร์ดซอฟต์แวร์ 27 ข้อ งานภาพ 7/7 นับแยก
- [x] ปิดเดิมตามทะเบียนข้อ 11, 12, 13, 14, 15, 16, 26, 30, 31, 33, 38, 39, 40

### หมวด A — งานซอฟต์แวร์ที่ปิดเพิ่ม 27/27

- [x] **#01 (CRITICAL · STR · `W1-02A` DONE)** ดินและฐานราก — *ผูกค่าดิน 6 ภาคจาก `thai-preliminary-2026-q2.json` เข้า runtime/civil_v2 (คง `soil_test_required=True`)*
- [x] **#02 (CRITICAL · ELE · `W1-02A` DONE)** RCBO กับ MCB (96+11 วงจร) — *นำเข้าราคาร่าง RCBO เข้า DB Preliminary Price Book*
- [x] **#03 (CRITICAL · ELE · `W1-02A` DONE)** ตู้ไฟ LP-1 ขาด 6 ค่า + ผังช่องติดตั้งจริง (1P & 3P) — *ผูก `lp1_panel_profiles` (A/B + เพิ่ม 3P)*
- [x] **#04 (CRITICAL · ELE/PLU · `W1-02A` DONE)** ความสูงติดตั้งตู้ไฟ บานเปิด และพื้นที่ซ่อมหน้าตู้ — *ผูกค่า วสท. 2001-64 (1.50ม., 1.00×0.75ม.) เป็นค่าร่าง*
- [x] **#05 (CRITICAL · PLU · `W3-01`)** เส้นทางท่อ 3D ขาดระดับ Z (636+59+160 จุด) — *คง `z_honesty` ห้ามเติม `z=0` ปลอม แสดงป้ายชัดใน 3D/PDF*
- [x] **#06 (CRITICAL · STR/MEP · W1-05 DONE)** เคสเดิม 6 → 0 ช่วงทับหน้าตู้ รอบ 3P มี 38 ช่วงนอกพื้นที่และ 3 สัญลักษณ์ท่อดิ่ง คง 3D `NOT_VERIFIED`
- [x] **#07 (CRITICAL · PLU/BOQ · `W1-02A` DONE)** ปั๊มน้ำ (T2 208.7W / QA-HARD13 398.9W) — *นำเข้าราคาร่างปั๊ม 200W/250W (+ เพิ่ม 400W เฮด 24ม.) เข้า DB Preliminary Price Book*
- [x] **#08 (MAJOR · BIM/IFC · `W3-01` DONE + `W3-02` DONE)** IFC ท่อและสุขภัณฑ์ — *เรนเดอร์จริงจาก `scene_compiler.py` ใน 3D X-Ray & Web 3D Viewer*
- [x] **#09 (MAJOR · ELE · `W2-01`)** ค่ากลางวิศวกรรมไฟฟ้า (1P/3P, แรงดัน, PF, ตัวนำ) — *เปิดให้เลือกและตรวจที่มาใน Brief & Engineer Review*
- [x] **#10 (MAJOR · BIM · `W2-01`)** ที่มาค่าและการยืนยันโดยวิศวกร — *ผูกคิววิศวกรให้ครอบคลุมค่าจาก 6 ภาคและคงการล็อกชุดผู้รับเหมา*
- [x] **#17 (MAJOR · PLU · `W1-06` DONE + `W1-02A` DONE)** จุดต่อสุขภัณฑ์ ดักกลิ่น ช่องล้างท่อ — *`W1-06` แก้ป้าย `PIPE-LAYOUT` หลบแนวท่อแล้ว (`f288143`); `W1-02A` ผูกรุ่นร่าง COTTO เข้า DB*
- [x] **#18 (MAJOR · ELE/CAD · `W1-06` DONE + `W1-02A` DONE)** E-SLD และข้อมูลประกอบ CAD ไฟฟ้า — *`W1-06` แก้ป้าย `SLD` ไม่ชนเส้นแล้ว (`f288143`); `W1-02A` เชื่อมผังตู้ร่าง 1P/3P*
- [x] **#19 (MAJOR · ELE · `W1-02B` DONE + `W1-02A` DONE)** แสงสว่าง โคมไฟ และ `RCP-F1` — *`W1-02B` ปรับหน่วย `ELEC-LED-12W` (`ดวง/ea`) ตรงครบ 44/44 รหัสแล้ว (`83a7c5b`); `W1-02A` นำเข้าราคาเข้า DB*
- [x] **#20 (MAJOR · ELE/HVAC · `W1-02B` DONE + `W1-02A` DONE)** เครื่องปรับอากาศ — *`W1-02B` แยก EER=10 conservative sizing vs เกณฑ์เลือก ≥11 ชัดเจนแล้ว (`83a7c5b`); `W1-02A` นำเข้าราคา Daikin/Mitsubishi เข้า DB*
- [x] **#21 (MAJOR · STR/CAD · W1-05 DONE)** หลังคา R1 คลุมทุกห้อง A7 ผูกวัสดุร่างตามชนิดกับ BlueScope/SCG ยังต้องให้วิศวกรตรวจโครง รางน้ำ และโหลดจริง
- [x] **#22 (MAJOR · STR/BOQ · `W1-02A` DONE)** เชิงชายและฝ้าชายคา — *นำเข้า SCG Smartwood 8" & Smartboard เข้า DB Preliminary Price Book*
- [x] **#23 (MAJOR · CAD · `W1-04` DONE)** ผังบริเวณ `SITE-PLAN` — *ยืนยันการแยกถนน/หน้ากว้าง/ทิศเหนือถูกต้องและคงป้ายรอโฉนดจริง*
- [x] **#24 (MAJOR · CAD · `W1-03` DONE + `W1-02A` DONE)** ช่องเปิด ประตูห้องน้ำ D03 + ฝ้าโรงรถ + ผนัง 2 ความหนา — *`W1-03` เพิ่ม notice ผนังเดี่ยว 150 มม. & ฝ้าโรงรถขาด 0.40 ม. ใน JSON/`OWNER-SUMMARY` แล้ว (`622f4b8`); `W1-02A` นำเข้าราคา WPC D03 เข้า DB*
- [x] **#25 (MAJOR · STR/CAD · W1-03 และ W1-05 DONE)** T3 C-C3 และ T4/T6 C-A2 ระยะ 5 → 50.2 มม. ตรวจช่องเปิดและแนวคานแล้ว ระยะศีรษะจริงยังรอวิศวกร
- [x] **#27 (MAJOR · CAD · `W1-04` DONE)** CAD ข้อมูลรายแผ่น (9 แผ่นตก) — *Triage ครบทั้ง `QA-HARD13` และ `T2Thai`: 0 DXF errors/fixes, ทั้ง 9 แผ่นเป็น honest `NEEDS_EVIDENCE` gates (58 passed)*
- [x] **#28 (MAJOR · BOQ · `W1-02A` DONE)** BOQ ปริมาณงานขาด / ขอบเขตเปิด (86 แถว) — *ผูกงานผิว ฉาบ-ทาสี เชิงชาย ฝ้า เหล็ก และขอบเขตให้ครบใน ปร.4/ปร.5*
- [x] **#29 (CRITICAL · BOQ · `W1-01` DONE + `W1-02A` DONE)** BOQ ราคาไม่ครบ & โซลาร์ผิดพิกัด 140,700 บาท — *`W1-01` ปิดโซลาร์แล้ว (`fec8d84`); `W1-02A` นำเข้า 44 ราคากลาง + ตัวคูณ 6 ภาคเข้า DB/Runtime*
- [x] **#32 (MAJOR · BOQ/DB · `W1-02A` DONE)** บัญชีราคากลาง DB/Neon (หมวด 76 รหัส + เหล็ก DB12/DB16/DB20/RB9) — *Seed 44 รายการ Q2/2569 เข้า DB Preliminary Price Book*
- [x] **#34 (MAJOR · DOCS · `W1-06` DONE)** ภาษาและรหัสในไฟล์ผู้รับ — *เพิ่มกริดเสา `A–E`/`G1–G4` & `RIDGE` บน `A2` (`68/68` CAD truth gate PASS) และยืนยัน phrase อังกฤษบน `A6`/`A7` เป็น CAD↔PDF parity contract (`f288143`)*
- [x] **#35 (MINOR · DOCS · `W1-06` DONE)** Excel และงานพิมพ์ — *แก้ป้ายทับใน `FLR-PLAN`, `PIPE-LAYOUT`, `SLD` ครบ + ตรวจภาพจริง 5 แผ่น + veraPDF 25/25 PASS (`f288143`)*
- [x] **#36 (MAJOR · 3D · W2-02 + W3-02 + W4-01 DONE)** Lapin Desktop 0.1.3015 · T2Thai 236 เฟรม / 5.006161 วินาที = 47.142 FPS · QA-HARD13 rev4 233 / 5.004344 = 46.560 FPS · ลากต่อเนื่องและจับคู่เวลา GPU กับ Renderer จริง
- [x] **#37 (CRITICAL · RELEASE · W4-01 DONE)** เจ้าของขอ ZIP ผ่าน ASGI ทั้งสอง Run ด้วยตัวตนทดสอบ · owner 200 ตรวจ CRC และ Run ตรง · engineer 403 package_forbidden · contractor 409 contractor_pack_locked จนลงนามครบ

### หมวด B — ปัญหาใหม่ 7 ข้อจากการตรวจภาพ 2D / เอกสาร / 3D (`QA-HARD13` rev3 · ปิดแล้ว 7/7!)

- [x] **NEW-41 (W1-05 DONE)** พื้นที่ห้องนอก R1 รวม 0 ตร.ม. ครัว ซักล้าง ห้องน้ำและพื้นที่นั่งเล่นมีหลังคา ประตู D03 เชื่อมห้องทานข้าว จุดท่อดิ่งอยู่ในพื้นที่เปียก
- [x] **NEW-42 (W1-05 DONE)** C4 มี 16 ฐาน ครบแถว A1–E1 และ A4–C4 แยกป้ายและมิติ F3/F4 แล้ว
- [x] **NEW-43 (MAJOR · `W1-06` DONE · `f288143`)** `FLR-PLAN-PDF` หน้า 1–2: ล็อกลูกศร `Section A` ชั้น 2 ให้อยู่ในกรอบแปลน + จัดป้าย `Hallway Floor 2`, `Utility Room`, `Bathroom 1/2/3` ไม่ทับวงสวิง/มิติ (ยืนยันด้วยภาพ PNG จริง + unit test)
- [x] **NEW-44 (MAJOR · `W3-03`)** `C4`: ขาดแบบขยายคานตามยาว (ระยะตัดเหล็กพิเศษ+โซนปลอก) + 3 หน้าตัด + หน้าตัดพื้น ค.ส.ล. สไตล์กรมโยธาฯ (`S-08`/`S-16`)
- [x] **NEW-45 (MAJOR · `W1-06` DONE · `f288143`)** `PIPE-LAYOUT` หน้า 1: ป้ายสุขภัณฑ์/ท่อใน Bathroom 1 และ `Main Stack F1` เรียงออกพื้นที่ว่างไม่ทับท่อ/ไม่ซ้อนกัน *(พิกัดต้นทางโหนด stack นอกผนังแก้พร้อม `W1-05`)*
- [x] **NEW-46 (MAJOR · `W1-06` DONE · `f288143`)** `SLD` หน้า 1: ป้าย `C-01..C-06` เรียง 2 บรรทัดขนาดเต็ม `10.2pt` (`C-01 6A` / `RCBO 30mA`) ไม่ชนเส้นวงจรถัดไป/กรอบขวา *(โปรไฟล์เมน 3 เฟสอยู่ใน `W1-02A`)*
- [x] **NEW-47 (MINOR · `W1-06` DONE · `f288143`)** `A2` เพิ่มฟองกริดเสา `A–E`/`G1–G4` และ `RIDGE +X.XXX m` (`68/68` CAD truth gate PASS) · คง phrase อังกฤษ `A6/A7` ตาม CAD↔PDF parity contract

### หมวด C — แผน Upgrade 3D & 2D Structural Detailing (Wave 3)

- [x] **W3-01 (3D Phase A):** 3D X-Ray MEP & Arch+Subgrade 5 มุมมองสไตล์ Revit `CPY` ใน `scene_compiler.py` + `preview_renderer.py` + `A-12/3..A-12/5`
- [x] **W3-02 (3D Phase B):** Interactive Web 3D Viewer (`GET /bim/scene.json` + React Three Fiber ใช้ไส้ใน MIT จาก `pascalorg/editor`: `frameloop="demand"`, `metricBox/Cylinder`, `THREE.Plane` Section Cut, `WallMode` โปร่งแสง, Export `.glb`, 2D Blueprint Underlay)
- [x] **W3-03 (2D Phase C):** DPT `S-08`/`S-16` Calculator-Owned Longitudinal Beam Elevation + 3-Section Cards + RC Slab Rebar Cut Sections ใน `C4` & `S-STRUCTURAL-PRELIM.dxf`

---

## 5. ข้อความ Copy-Paste ส่งให้ Codex บัญชีถัดไปรับช่วงทันที

```text

[x] ตรวจดัชนีและภาพ 12/12 แล้ว · pytest เฉพาะคลังบ้าน 7/7 · Ruff และ MyPy ผ่าน 2 ไฟล์
[x] RF00 #126 เก็บฐานแล้ว · [receipt](./SCAFFOLD_RF00_BASELINE_RECEIPT_20261214.md) · RF01 #127 DONE · RF02 #128 DONE · [x] RF03 #129 DONE 8/8 · [x] RF04 #130 DONE 6/6 · กำลังตรวจ #131 RF05 C038–C046
[x] C031 16f3a3cf ผ่าน CircleCI 10/10 + 5/5 · 0168b72f ผ่าน 5/5 ทั้งสองสาขา แยก Live จาก Push ปกติ ห้ามเปิด Google Cloud Build
[x] RF04 · C032–C037 DONE · SC-1F-MUJI → SC-2F-HIP · อ่าน SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md · [ค่ากลางร่าง MUJI](../../../SCAFFOLD_RF04_MUJI_PRELIMINARY.md) · แยกการตรวจ PRELIMINARY ออกจากการลงนามจริง ใช้เมนตามโหลดและเฟส คงรหัสที่รอวิศวกรโดยไม่หยุด HIP เพราะหลักฐานเฉพาะแปลง
ทำต่อบน D:/Linux_Work/SCAFFOLD_canvas_detail สาขา main เท่านั้น ห้ามสร้างสาขา/worktree/โครงการใหม่ซ้ำ

1. ตรวจ git status -sb -uno และไฟล์ใหม่ที่เกี่ยวข้องก่อน ห้าม pull ทับงานในเครื่อง อ่านไฟล์กลางต่อไปนี้
   - src/docs/outputs/ACTIVE_RELAY_BOARD.json
   - src/docs/outputs/ACTIVE_RELAY_BOARD.md
   (ปิด W4-01 #123 ในเครื่องแล้ว 27/27 + ภาพ 7/7 อ่าน PHASE28I_W4_01_WALKTHROUGH_20261214.md)
2. กฎ Smart Test-Reuse (ห้ามรันเทสต์ซ้ำของงานที่ DONE แล้ว เว้นแต่ diff แตะ dependency):
   - DONE แล้ว: W0-01 (SSOT), W1-01 (โซลาร์ 140,700 บาท), W1-06 (ภาพ 2D PDF NEW-43/45/46/47), W1-02B (AC EER=10 conservative policy + ELEC-LED-12W 44/44 units), W1-04 (CAD 9-sheet triage), W1-02A (#116)
   - [x] W1-03 DONE รวมการย้ายเสาใน #117 · W2-02 DONE รวมผล GPU FPS ใน #123
3. ผลตรวจในเครื่องแยกตาม Ticket (ทำทีละ 1 Ticket = 1 Atomic Commit):
   - [x] W1-02A (#116) DONE · W1-02A scoped pytest 318 passed (78.16s), Ruff 0, MyPy 0 (360 files) · ไม่รันซ้ำถ้า dependency ไม่เปลี่ยน
   - [x] W1-05 (#117) DONE · 51 passed, Ruff 0, MyPy 0 (359 files) · อ่าน PHASE28I_T2_HANDOFF_20261213.md ก่อนทำ #118
   - [x] W1-07 (#118) DONE · 2026-12-14 00:32 ICT · หลักฐานใน `scratch/p28-draft-rates-1213/issueHard13/revision4/qa118-receipt.json` · ตรวจสถานะ GitHub แยกจากผลในเครื่อง
   - [x] W2-01 (#119) DONE · 2026-12-14 02:25 ICT · pytest 177, Vitest 216, Ruff, MyPy, TypeScript, ESLint, Chromium · `scratch/p28-draft-rates-1213/issue119/final/receipt.json`
   - [x] W3-01 (#120) DONE · 2026-12-14 02:43 ICT · pytest a2 60 ผ่าน 0 ข้าม · Ruff/MyPy 5 ไฟล์ · T2Thai + QA-HARD13 rev4 ตรวจภาพ 4+5 หน้า PNG ตรงซ้ำครบ · veraPDF 2b 2/2 · 1,341 รายการคงเดิม
   - [x] W3-02 (#121) DONE · 2026-12-14 04:00 ICT · ASGI อ่าน DB เดิม 2 Run จำลองตัวตนเฉพาะการทดสอบ 200/404/422/404 · pytest 3, Ruff/MyPy 2 ไฟล์ · TypeScript/ESLint/Vitest 220 ผ่าน · Playwright v3 ใช้ผล API ในเครื่อง ตรวจ 13 ภาพรวมมือถือและ GLB 85/141 meshes · Google Fonts โหลดไม่ได้ ใช้ฟอนต์สำรอง
   - [x] W3-03 (#122) DONE · 2026-12-14 04:18 ICT · pytest 47 ผ่าน (รวมกรณีระยะตัด L/4 และ L/3 ระยะงอ X/Y และข้อมูลผิด) · Ruff/MyPy 9 ไฟล์ · ตรวจ C4 จริง 8+20 หน้า PDF/A-2b 2/2 และ 24 ผัง DXF รวม 71 ชิ้น ezdxf 0 errors/fixes · ตรวจ hash ภาพเวกเตอร์สอง Run เดิมซ้ำตรงกัน
   - [x] W4-01 (#123) DONE · 2026-12-14 11:20 ICT · 32×2 · PDF/A-2b 40/40 รวม PDF ใน CAD · DXF 11 ไฟล์ 0 errors/fixes · Excel 1,903/1,903 สูตรมีค่า · Lapin 47.142/46.560 FPS · Playwright 13 ภาพ · GLB 85/141 meshes · RBAC 200/403/409 · Ruff/MyPy 7 ไฟล์
   - [x] DONE · ปิดครบแล้ว 40/40 สำหรับงานซอฟต์แวร์และแบบตัวอย่าง · ค้าง 0 ข้อ · ชุดตัวอย่าง 4ea5c28
   - ไม่มีงานค้างในชุดนี้ ห้ามเปิด 27 ข้อเดิมซ้ำจากยอด 13/40 ซึ่งใช้ติดตามหลักฐานก่อสร้างจริงเท่านั้น แบบตัวอย่างใช้ดูและแก้ต่อได้ ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง ตรวจสถานะ Cloud Build แยกตาม SHA
4. กติกาปิดจบ 1 Ticket (ห้ามจบงานเฉย ๆ ต้องทำครบทั้ง 5 ขั้นก่อนตอบกลับเสมอ):
   (1) รันเฉพาะ scoped_test_cmd ของ Ticket นั้น + Ruff + MyPy ให้ผ่าน 100%
   (2) ติ๊ก [x] และเปลี่ยนสถานะเป็น DONE ใน src/docs/outputs/ACTIVE_RELAY_BOARD.md (หมวด 3, 4, 5)
   (3) อัปเดต status/sw_ready/done/verified_receipt ใน src/docs/outputs/ACTIVE_RELAY_BOARD.json
   (4) อัปเดตรายชื่อ Ticket ที่ DONE และ Ticket ถัดไปที่หัวไฟล์ AGENTS.md + แปะสรุป Commit/ผลเทสต์ไว้บนสุดของ scratch/p14-audit-1212/resume1212/CHECKPOINT.md, .planning/STATE.md และ src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md
   (5) Commit ลง main โดยใส่ "Closes #<เลขIssue>" ท้าย Commit Message (เพื่อให้ GitHub ปิด Ticket อัตโนมัติ) → รัน git branch -f codex/phase28-engineer-ready-cad main → git push origin main และ git push origin codex/phase28-engineer-ready-cad
```
