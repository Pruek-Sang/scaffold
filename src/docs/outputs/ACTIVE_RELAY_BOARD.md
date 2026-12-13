# SCAFFOLD — Active Multi-Agent Relay Board & Master Checklist (SSOT)

> **Updated:** 2026-12-13 21:55 ICT
> **Workspace เดียว:** `D:/Linux_Work/SCAFFOLD_canvas_detail`
> **Branch เดียว:** `main` *(ซิงก์ตรงกับ `origin/main` และ `codex/phase28-engineer-ready-cad`)*
> **Machine-Readable Board:** [`ACTIVE_RELAY_BOARD.json`](./ACTIVE_RELAY_BOARD.json)
> **GitHub Issue Tracker (Filter ทั้งหมดในคลิกเดียว):** https://github.com/Pruek-Sang/scaffold/issues?q=is%3Aissue+is%3Aopen+label%3Arelay-board (`#116`–`#123`)
> **แหล่งข้อมูลราคากลาง + ค่าดิน 6 ภาค + สเปกตู้ LP-1 (ต้องนำเข้าโปรแกรม/DB จริงใน `W1-02A`):**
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
2. **Smart Test-Reuse (ไม่เสียเวลารันเทสต์ซ้ำ):** Ticket ที่ `DONE` (**`W0-01`**, **`W1-01`**, **`W1-06`**, **`W1-02B`**, **`W1-04`**) และส่วนที่ปิดแล้วใน **`W1-03`**/**`W2-02`** **ห้ามรันเทสต์ซ้ำ** เว้นแต่ diff แตะ dependency ของมัน
3. **ห้ามสร้างสาขา/worktree/โครงการทดสอบซ้ำ:** ใช้เฉพาะ `T2Thai` (`07aa1072-9d4b-44e0-9ff9-f91a49ed607e`) และ `QA-HARD13` (`69c93915-ef88-4187-872e-01cf1423b5a1`)
4. **กติกาปิดจบ 1 Ticket (ทำครบทั้ง 5 ขั้นก่อนตอบกลับเสมอ):**
   1. ติ๊ก `[x]` และเปลี่ยนเป็น `✅ DONE` ใน `src/docs/outputs/ACTIVE_RELAY_BOARD.md` (หมวด 3, 4, 5)
   2. อัปเดต `status` / `sw_ready` / `done` / `verified_receipt` ใน `src/docs/outputs/ACTIVE_RELAY_BOARD.json`
   3. อัปเดตรายชื่อ Ticket ที่ `DONE` และ Ticket ถัดไปที่หัวไฟล์ `AGENTS.md` (ย่อหน้า `ACTIVE MULTI-AGENT RELAY SSOT`)
   4. แปะสรุป Commit + ผลเทสต์ไว้บนสุดของ `scratch/p14-audit-1212/resume1212/CHECKPOINT.md`, `.planning/STATE.md` และ `src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md`
   5. Commit ลง `main` **โดยใส่ `Closes #<เลขIssue>` ท้าย Commit Message** (เพื่อให้ GitHub ปิด Ticket อัตโนมัติโดยไม่ต้องใช้ `gh` CLI) → ซิงก์ `git branch -f codex/phase28-engineer-ready-cad main` → `git push origin main` และ `git push origin codex/phase28-engineer-ready-cad`

---

## 3. ตารางคิวงาน Execution Tickets (Wave 0 – Wave 4)

| Ticket | GitHub Issue | Wave | สถานะ | ขอบเขตงานหลัก & หลักฐานยืนยัน | เกี่ยวข้องกับข้อ |
|---|---|---|---|---|---|
| **W0-01** | — | Wave 0 | ✅ **DONE** | สร้างบอร์ดกลาง SSOT + Master Checklist 27+7 + ซิงก์ `main` ขึ้น GitHub (`d52ed6a`) | ระบบรับช่วง |
| **W1-01** | — | Wave 1 | ✅ **DONE** | ปิดบั๊กราคาโซลาร์ผิดพิกัด 140,700 บาท (`fec8d84`, 239 passed, Ruff 0, MyPy 0, Live QA-HARD13 UNPRICED 100%) | #29, #30, #31, #32 |
| **W1-06** | — | Wave 1 | ✅ **DONE** | 🟠 ปิดบั๊กภาพ 2D PDF ครบทั้ง 4 ข้อ (`f288143`, 275 passed + veraPDF 25/25 + A2 CAD truth gate `68/68` + ตรวจภาพ PNG ก่อน–หลัง 5 แผ่น) | #17, #18, #27, #34, #35, `NEW-43/45/46/47` |
| **W1-02B** | — | Wave 1 | ✅ **DONE** | ยืนยัน AC EER=10 conservative load sizing แยกจากเกณฑ์เลือก ≥11 + ปรับหน่วย `ELEC-LED-12W` (`ดวง/ea`) ตรงครบ 44/44 รหัส (`83a7c5b`, 149 passed, Ruff 0, MyPy 0) | #11, #19, #20, #31, #32 |
| **W1-04** | — | Wave 1 | ✅ **DONE** | Triage CAD 9 แผ่นตกบนทั้ง `QA-HARD13` และ `T2Thai` (`0` DXF errors/fixes, ทั้ง 9 แผ่นเป็น honest `NEEDS_EVIDENCE` gates) + ตาราง Dual-Level (58 passed) | #23, #27, #34, #35 |
| **W1-03** | *(ส่วนย้ายเสารวมใน #117)* | Wave 1 | 🟡 **PARTIAL_SW_DONE** | เพิ่ม 50 mm stair-column clearance audit/offset + แจ้งผนังเดี่ยว 150 vs 200/100 มม. & ฝ้าโรงรถขาด 0.40 ม. ใน JSON/`OWNER-SUMMARY` (`622f4b8`, 104 passed, Ruff 0, MyPy 0); การย้ายเสา T3/T4/T6 แยกเข้า `W1-05` (`#117`) | #13, #14, #24, #25 |
| **W2-02** | *(GUI FPS รวมใน #123)* | Wave 2 | 🟡 **PARTIAL_LOCAL_BENCHMARK** | ยืนยัน Lapin Desktop `0.1.3015` (แก้เลขรุ่น `0.1.2557`) + IFC nodes `T2Thai=141`, `QA-HARD13=253` (`≤500` PASS) + compile+IFC `0.060s/0.113s` (`<<5s` PASS); เหลือวัด GPU FPS ใน GUI (`#123`) | #36 |
| **W1-02A** | [**#116**](https://github.com/Pruek-Sang/scaffold/issues/116) (`Closes #116`) | Wave 1 | 🔴 **TODO (CRITICAL — หยิบทำถัดไป!)** | **นำเข้าและผูก `thai-preliminary-2026-q2.json` (44 ราคากลาง + ดิน 6 ภาค + ตู้ LP-1 A/B/3P) เข้า DB Preliminary Price Book + Runtime Calculators** เพื่อให้โปรแกรมเรียกใช้คำนวณร่างได้จริง | #01, #02, #03, #04, #07, #22, #28, #29, #32 |
| **W1-05** | [**#117**](https://github.com/Pruek-Sang/scaffold/issues/117) (`Closes #117`) | Wave 1 | 🔴 **TODO (CRITICAL)** | **แก้บั๊ก CRITICAL (`NEW-41`, `NEW-42`):** ผังชั้น 1 ช่องว่างกลางบ้าน + หลังคา `R1` ไม่คลุม Kitchen/Utility/Bathroom 1 + `D03` เปิดสู่โรงรถ + `C4` ขาดฐานรากแถวกริด 1 & 4 + แนวท่อซ้อนหน้าตู้ + ย้ายเสาบันได 5 มม. | #01, #06, #15, #21, #25, #26, `NEW-41`, `NEW-42` |
| **W1-07** | [**#118**](https://github.com/Pruek-Sang/scaffold/issues/118) (`Closes #118`) | Wave 1 | ⬜ **TODO** | รัน `QA-HARD13` revision4 เต็มระบบ 32 ไฟล์หลังปิด `W1-02A` & `W1-05` ยืนยันยอดโซลาร์ 0 บาทผิด + ราคากลางจาก DB + หลังคา/ฐานรากครบ + PDF/A + Excel | #29, #30, #32, #34, #35 |
| **W2-01** | [**#119**](https://github.com/Pruek-Sang/scaffold/issues/119) (`Closes #119`) | Wave 2 | ⬜ **TODO** | เพิ่ม Interactive Choice Chips ใน Brief Mode (6 ภาคไทยดิน/ราคา, หลังคา จั่ว/ปั้นหยา/โมเดิร์น, ตู้ไฟ 1P/3P, โซลาร์/EV/แอร์) | #01, #03, #09, #10, #13 |
| **W3-01** | [**#120**](https://github.com/Pruek-Sang/scaffold/issues/120) (`Closes #120`) | Wave 3A | ⬜ **TODO** | **3D X-Ray MEP & Subgrade 5 มุมมองสไตล์ Revit `CPY`** ใน `scene_compiler.py` + `preview_renderer.py` + `A-12/3..A-12/5` (คง `z_honesty` ห้ามสร้าง `z=0` ปลอม) | #05, #08, #36, #40 |
| **W3-02** | [**#121**](https://github.com/Pruek-Sang/scaffold/issues/121) (`Closes #121`) | Wave 3B | ⬜ **TODO** | **Interactive Web 3D Viewer** (`GET /bim/scene.json` + R3F ใช้ไส้ใน MIT จาก `pascalorg/editor`: `frameloop="demand"`, `metricBox/Cylinder`, `THREE.Plane` Section Cut, `WallMode` โปร่งแสง, `.glb`, 2D Blueprint Underlay) | #36, #40 |
| **W3-03** | [**#122**](https://github.com/Pruek-Sang/scaffold/issues/122) (`Closes #122`) | Wave 3C | ⬜ **TODO** | **แบบขยายคานตามยาว 3 หน้าตัด + พื้น ค.ส.ล. มาตรฐานกรมโยธาฯ (`S-08`/`S-16`)** จาก Calculator-Owned `civil_v2` ใน `C4` & `S-STRUCTURAL-PRELIM.dxf` | #15, #27, #40, `NEW-44` |
| **W4-01** | [**#123**](https://github.com/Pruek-Sang/scaffold/issues/123) (`Closes #123`) | Wave 4 | ⬜ **TODO** | Final Wave Gate ครั้งเดียวจบ (T2Thai + QA-HARD13 32 ไฟล์, veraPDF, ezdxf, Excel, Lapin `0.1.3015` GUI FPS ≥ 30, Playwright 3D walkthrough, RBAC 200/403/409) | All |

---

## 4. Master Checklist ฉบับเดียวครบทุกข้อ (27 ข้อค้างเดิม + 7 ข้อใหม่ = 34 ข้อ)

*(อัปเดตสถานะ `SW-Ready` แยกจาก `Construction Sign-Off` [13/40 คงเดิม] อย่างซื่อสัตย์: `[x]` = ปิดระดับซอฟต์แวร์ครบ, `🟡` = ปิดส่วนง่ายแล้ว เหลือส่วน Critical/DB/GUI)*

### หมวด A — ทะเบียนค้างเดิมครบทั้ง 27 ข้อ (SW-Ready ปิดครบ 4 ข้อ + ปิดบางส่วน 8 ข้อ + คง Critical ไว้ 15 ข้อ)

- [ ] **#01 (CRITICAL · STR · `W1-02A`)** ดินและฐานราก — *ผูกค่าดิน 6 ภาคจาก `thai-preliminary-2026-q2.json` เข้า runtime/civil_v2 (คง `soil_test_required=True`)*
- [ ] **#02 (CRITICAL · ELE · `W1-02A`)** RCBO กับ MCB (96+11 วงจร) — *นำเข้าราคาร่าง RCBO เข้า DB Preliminary Price Book*
- [ ] **#03 (CRITICAL · ELE · `W1-02A`)** ตู้ไฟ LP-1 ขาด 6 ค่า + ผังช่องติดตั้งจริง (1P & 3P) — *ผูก `lp1_panel_profiles` (A/B + เพิ่ม 3P)*
- [ ] **#04 (CRITICAL · ELE/PLU · `W1-02A`)** ความสูงติดตั้งตู้ไฟ บานเปิด และพื้นที่ซ่อมหน้าตู้ — *ผูกค่า วสท. 2001-64 (1.50ม., 1.00×0.75ม.) เป็นค่าร่าง*
- [ ] **#05 (CRITICAL · PLU · `W3-01`)** เส้นทางท่อ 3D ขาดระดับ Z (636+59+160 จุด) — *คง `z_honesty` ห้ามเติม `z=0` ปลอม แสดงป้ายชัดใน 3D/PDF*
- [ ] **#06 (CRITICAL · STR/MEP · `W1-05`)** จุดชน 3D ท่อน้ำกับโครงสร้าง/พื้นที่หน้าตู้ (6 ช่วงซ้อนในแปลน) — *จัดแนวแปลนไม่ทับหน้าตู้และคงสถานะ NOT_VERIFIED*
- [ ] **#07 (CRITICAL · PLU/BOQ · `W1-02A`)** ปั๊มน้ำ (T2 208.7W / QA-HARD13 398.9W) — *นำเข้าราคาร่างปั๊ม 200W/250W (+ เพิ่ม 400W เฮด 24ม.) เข้า DB Preliminary Price Book*
- [ ] **#08 (MAJOR · BIM/IFC · `W3-01`)** IFC ท่อและสุขภัณฑ์ — *เรนเดอร์จริงจาก `scene_compiler.py` ใน 3D X-Ray & Web 3D Viewer*
- [ ] **#09 (MAJOR · ELE · `W2-01`)** ค่ากลางวิศวกรรมไฟฟ้า (1P/3P, แรงดัน, PF, ตัวนำ) — *เปิดให้เลือกและตรวจที่มาใน Brief & Engineer Review*
- [ ] **#10 (MAJOR · BIM · `W2-01`)** ที่มาค่าและการยืนยันโดยวิศวกร — *ผูกคิววิศวกรให้ครอบคลุมค่าจาก 6 ภาคและคงการล็อกชุดผู้รับเหมา*
- [ ] 🟡 **#17 (MAJOR · PLU · `W1-06` DONE + `W1-02A` TODO)** จุดต่อสุขภัณฑ์ ดักกลิ่น ช่องล้างท่อ — *`W1-06` แก้ป้าย `PIPE-LAYOUT` หลบแนวท่อแล้ว (`f288143`); เหลือ `W1-02A` ผูกรุ่นร่าง COTTO เข้า DB*
- [ ] 🟡 **#18 (MAJOR · ELE/CAD · `W1-06` DONE + `W1-02A` TODO)** E-SLD และข้อมูลประกอบ CAD ไฟฟ้า — *`W1-06` แก้ป้าย `SLD` ไม่ชนเส้นแล้ว (`f288143`); เหลือ `W1-02A` เชื่อมผังตู้ร่าง 1P/3P*
- [ ] 🟡 **#19 (MAJOR · ELE · `W1-02B` DONE + `W1-02A` TODO)** แสงสว่าง โคมไฟ และ `RCP-F1` — *`W1-02B` ปรับหน่วย `ELEC-LED-12W` (`ดวง/ea`) ตรงครบ 44/44 รหัสแล้ว (`83a7c5b`); เหลือ `W1-02A` นำเข้าราคาเข้า DB*
- [ ] 🟡 **#20 (MAJOR · ELE/HVAC · `W1-02B` DONE + `W1-02A` TODO)** เครื่องปรับอากาศ — *`W1-02B` แยก EER=10 conservative sizing vs เกณฑ์เลือก ≥11 ชัดเจนแล้ว (`83a7c5b`); เหลือ `W1-02A` นำเข้าราคา Daikin/Mitsubishi เข้า DB*
- [ ] **#21 (MAJOR · STR/CAD · `W1-05`)** หลังคา (โครงสร้าง รางน้ำ การระบายน้ำ โซลาร์) — *แก้หลังคาเปิดฝา `NEW-41` + ผูกสเปกร่าง SCG/BlueScope*
- [ ] **#22 (MAJOR · STR/BOQ · `W1-02A`)** เชิงชายและฝ้าชายคา — *นำเข้า SCG Smartwood 8" & Smartboard เข้า DB Preliminary Price Book*
- [x] **#23 (MAJOR · CAD · `W1-04` DONE)** ผังบริเวณ `SITE-PLAN` — *ยืนยันการแยกถนน/หน้ากว้าง/ทิศเหนือถูกต้องและคงป้ายรอโฉนดจริง*
- [ ] 🟡 **#24 (MAJOR · CAD · `W1-03` PARTIAL + `W1-02A` TODO)** ช่องเปิด ประตูห้องน้ำ D03 + ฝ้าโรงรถ + ผนัง 2 ความหนา — *`W1-03` เพิ่ม notice ผนังเดี่ยว 150 มม. & ฝ้าโรงรถขาด 0.40 ม. ใน JSON/`OWNER-SUMMARY` แล้ว (`622f4b8`); เหลือ `W1-02A` นำเข้าราคา WPC D03 เข้า DB*
- [ ] 🟡 **#25 (MAJOR · STR/CAD · `W1-03` PARTIAL + `W1-05` TODO)** บันไดและโถง 2 ชั้น — *`W1-03` เพิ่ม 50 mm column-clearance audit & offset helper แล้ว (`622f4b8`); การย้ายเสาจริงใน T3/T4/T6 แยกเข้า `W1-05`*
- [x] **#27 (MAJOR · CAD · `W1-04` DONE)** CAD ข้อมูลรายแผ่น (9 แผ่นตก) — *Triage ครบทั้ง `QA-HARD13` และ `T2Thai`: 0 DXF errors/fixes, ทั้ง 9 แผ่นเป็น honest `NEEDS_EVIDENCE` gates (58 passed)*
- [ ] **#28 (MAJOR · BOQ · `W1-02A`)** BOQ ปริมาณงานขาด / ขอบเขตเปิด (86 แถว) — *ผูกงานผิว ฉาบ-ทาสี เชิงชาย ฝ้า เหล็ก และขอบเขตให้ครบใน ปร.4/ปร.5*
- [ ] 🟡 **#29 (CRITICAL · BOQ · `W1-01` DONE + `W1-02A` TODO)** BOQ ราคาไม่ครบ & โซลาร์ผิดพิกัด 140,700 บาท — *`W1-01` ปิดโซลาร์แล้ว (`fec8d84`); เหลือ `W1-02A` นำเข้า 44 ราคากลาง + ตัวคูณ 6 ภาคเข้า DB/Runtime*
- [ ] **#32 (MAJOR · BOQ/DB · `W1-02A`)** บัญชีราคากลาง DB/Neon (หมวด 76 รหัส + เหล็ก DB12/DB16/DB20/RB9) — *Seed 44 รายการ Q2/2569 เข้า DB Preliminary Price Book*
- [x] **#34 (MAJOR · DOCS · `W1-06` DONE)** ภาษาและรหัสในไฟล์ผู้รับ — *เพิ่มกริดเสา `A–E`/`G1–G4` & `RIDGE` บน `A2` (`68/68` CAD truth gate PASS) และยืนยัน phrase อังกฤษบน `A6`/`A7` เป็น CAD↔PDF parity contract (`f288143`)*
- [x] **#35 (MINOR · DOCS · `W1-06` DONE)** Excel และงานพิมพ์ — *แก้ป้ายทับใน `FLR-PLAN`, `PIPE-LAYOUT`, `SLD` ครบ + ตรวจภาพจริง 5 แผ่น + veraPDF 25/25 PASS (`f288143`)*
- [ ] 🟡 **#36 (MAJOR · 3D · `W2-02` PARTIAL + `W3-02` TODO)** โมเดล 3D & Lapin Viewer — *ยืนยัน Lapin `0.1.3015` + IFC `141/253` nodes (`≤500`) + `0.060/0.113s` (`<<5s`) แล้ว; เหลือวัด GPU FPS ใน GUI + Web 3D Viewer `W3-02`*
- [ ] **#37 (CRITICAL · RELEASE · `W4-01`)** สิทธิ์ส่งมอบและการล็อกชุดผู้รับเหมา — *คงล็อก 409 จนลงนามครบและยืนยันใน Final Wave Gate*

### หมวด B — ปัญหาใหม่ 7 ข้อจากการตรวจภาพ 2D / เอกสาร / 3D (`QA-HARD13` rev3 · ปิดแล้ว 4/7!)

- [ ] **NEW-41 (CRITICAL · `W1-05`)** `A-00`, `FLR-PLAN`, `A6`, `A7`: ผังชั้น 1 เกิดช่องว่างกลางบ้าน + หลังคา `R1` ไม่คลุม Kitchen/Utility/โถงหน้าบ้าน/Bathroom 1 + `D03` เปิดตรงสู่โรงจอดรถ
- [ ] **NEW-42 (CRITICAL · `W1-05`)** `C4` หน้า 1: ขาดเสา/ฐานรากตลอดแถวกริด 1 (ใต้ครัว/ซักล้าง) และแถวกริด 4 (ใต้บันได/ห้องนอน 3) + ป้าย `F3/F4` ทับกัน
- [x] **NEW-43 (MAJOR · `W1-06` DONE · `f288143`)** `FLR-PLAN-PDF` หน้า 1–2: ล็อกลูกศร `Section A` ชั้น 2 ให้อยู่ในกรอบแปลน + จัดป้าย `Hallway Floor 2`, `Utility Room`, `Bathroom 1/2/3` ไม่ทับวงสวิง/มิติ (ยืนยันด้วยภาพ PNG จริง + unit test)
- [ ] **NEW-44 (MAJOR · `W3-03`)** `C4`: ขาดแบบขยายคานตามยาว (ระยะตัดเหล็กพิเศษ+โซนปลอก) + 3 หน้าตัด + หน้าตัดพื้น ค.ส.ล. สไตล์กรมโยธาฯ (`S-08`/`S-16`)
- [x] **NEW-45 (MAJOR · `W1-06` DONE · `f288143`)** `PIPE-LAYOUT` หน้า 1: ป้ายสุขภัณฑ์/ท่อใน Bathroom 1 และ `Main Stack F1` เรียงออกพื้นที่ว่างไม่ทับท่อ/ไม่ซ้อนกัน *(พิกัดต้นทางโหนด stack นอกผนังแก้พร้อม `W1-05`)*
- [x] **NEW-46 (MAJOR · `W1-06` DONE · `f288143`)** `SLD` หน้า 1: ป้าย `C-01..C-06` เรียง 2 บรรทัดขนาดเต็ม `10.2pt` (`C-01 6A` / `RCBO 30mA`) ไม่ชนเส้นวงจรถัดไป/กรอบขวา *(โปรไฟล์เมน 3 เฟสอยู่ใน `W1-02A`)*
- [x] **NEW-47 (MINOR · `W1-06` DONE · `f288143`)** `A2` เพิ่มฟองกริดเสา `A–E`/`G1–G4` และ `RIDGE +X.XXX m` (`68/68` CAD truth gate PASS) · คง phrase อังกฤษ `A6/A7` ตาม CAD↔PDF parity contract

### หมวด C — แผน Upgrade 3D & 2D Structural Detailing (Wave 3)

- [ ] **W3-01 (3D Phase A):** 3D X-Ray MEP & Arch+Subgrade 5 มุมมองสไตล์ Revit `CPY` ใน `scene_compiler.py` + `preview_renderer.py` + `A-12/3..A-12/5`
- [ ] **W3-02 (3D Phase B):** Interactive Web 3D Viewer (`GET /bim/scene.json` + React Three Fiber ใช้ไส้ใน MIT จาก `pascalorg/editor`: `frameloop="demand"`, `metricBox/Cylinder`, `THREE.Plane` Section Cut, `WallMode` โปร่งแสง, Export `.glb`, 2D Blueprint Underlay)
- [ ] **W3-03 (2D Phase C):** DPT `S-08`/`S-16` Calculator-Owned Longitudinal Beam Elevation + 3-Section Cards + RC Slab Rebar Cut Sections ใน `C4` & `S-STRUCTURAL-PRELIM.dxf`

---

## 5. ข้อความ Copy-Paste ส่งให้ Codex บัญชีถัดไปรับช่วงทันที

```text
ทำต่อบน D:/Linux_Work/SCAFFOLD_canvas_detail สาขา main เท่านั้น ห้ามสร้างสาขา/worktree/โครงการใหม่ซ้ำ

1. รัน git pull --ff-only origin main แล้วอ่านไฟล์กลาง 2 ไฟล์นี้ก่อนเริ่ม:
   - src/docs/outputs/ACTIVE_RELAY_BOARD.json
   - src/docs/outputs/ACTIVE_RELAY_BOARD.md
   (ผูก GitHub Issues #116-#123 ครบทุก Ticket ที่เหลือแล้ว)
2. กฎ Smart Test-Reuse (ห้ามรันเทสต์ซ้ำของงานที่ DONE แล้ว เว้นแต่ diff แตะ dependency):
   - DONE แล้ว: W0-01 (SSOT), W1-01 (โซลาร์ 140,700 บาท), W1-06 (ภาพ 2D PDF NEW-43/45/46/47), W1-02B (AC EER=10 conservative policy + ELEC-LED-12W 44/44 units), W1-04 (CAD 9-sheet triage)
   - ปิดส่วนง่ายแล้ว: W1-03 (50mm stair-column guard + dual-wall/carport shortfall notices), W2-02 (Lapin 0.1.3015 + IFC 141/253 nodes <=500 + 0.060/0.113s)
3. ลำดับ Ticket ที่เปิดอยู่บน GitHub (ทำทีละ 1 Ticket = 1 Atomic Commit):
   - ลำดับ 1 — W1-02A [GitHub #116] (CRITICAL): นำเข้าและผูก src/docs/outputs/SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md และ src/backend/app/assets/boq/thai-preliminary-2026-q2.json (44 ราคากลาง Q2/2569 + ค่าดิน 6 ภาค + สเปกตู้ LP-1 A/B/3P) เข้าสู่ DB Preliminary Price Book (seed_catalog_price_v2.py / price_books) และ Runtime Calculators เพื่อให้โปรแกรมคำนวณแบบร่างและประมาณราคาได้จริง (คงป้าย PRELIMINARY / แยกจากยอดอนุมัติก่อสร้าง และแก้ราคาใน Excel เองได้) → ปิดด้วย "Closes #116"
   - ลำดับ 2 — W1-05 [GitHub #117] (CRITICAL · NEW-41 & NEW-42): แก้ผังบ้าน 2 ชั้นไม่ให้เกิดช่องว่างกลางบ้าน/หลังคาเปิดฝาคลุม Kitchen+Utility+Bathroom 1, แก้ D03 ไม่ให้เปิดเข้าโรงรถตรง ๆ, แก้ฐานราก C4 ให้ครบแถวกริด 1 & 4 + ป้าย F3/F4 ไม่ทับกัน, แยกท่อหน้าตู้ในแปลน, และย้ายเสา/ปล่องบันได 5 มม. ใน T3/T4/T6 → ปิดด้วย "Closes #117"
   - ลำดับถัดไป: W1-07 (#118) → W2-01 (#119) → W3-01 (#120) → W3-02 (#121) → W3-03 (#122) → W4-01 (#123)
4. กติกาปิดจบ 1 Ticket (ห้ามจบงานเฉย ๆ ต้องทำครบทั้ง 5 ขั้นก่อนตอบกลับเสมอ):
   (1) รันเฉพาะ scoped_test_cmd ของ Ticket นั้น + Ruff + MyPy ให้ผ่าน 100%
   (2) ติ๊ก [x] และเปลี่ยนสถานะเป็น DONE ใน src/docs/outputs/ACTIVE_RELAY_BOARD.md (หมวด 3, 4, 5)
   (3) อัปเดต status/sw_ready/done/verified_receipt ใน src/docs/outputs/ACTIVE_RELAY_BOARD.json
   (4) อัปเดตรายชื่อ Ticket ที่ DONE และ Ticket ถัดไปที่หัวไฟล์ AGENTS.md + แปะสรุป Commit/ผลเทสต์ไว้บนสุดของ scratch/p14-audit-1212/resume1212/CHECKPOINT.md, .planning/STATE.md และ src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md
   (5) Commit ลง main โดยใส่ "Closes #<เลขIssue>" ท้าย Commit Message (เพื่อให้ GitHub ปิด Ticket อัตโนมัติ) → รัน git branch -f codex/phase28-engineer-ready-cad main → git push origin main และ git push origin codex/phase28-engineer-ready-cad
```
