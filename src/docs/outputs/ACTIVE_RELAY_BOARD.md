# SCAFFOLD — Active Multi-Agent Relay Board & Master Checklist (SSOT)

> **Updated:** 2026-12-13 21:08 ICT
> **Workspace เดียว:** `D:/Linux_Work/SCAFFOLD_canvas_detail`
> **Branch เดียว:** `main` *(ซิงก์ตรงกับ `origin/main` และ `codex/phase28-engineer-ready-cad`)*
> **Machine-Readable Board:** [`ACTIVE_RELAY_BOARD.json`](./ACTIVE_RELAY_BOARD.json)
> **แหล่งข้อมูลราคากลาง + ค่าดิน 6 ภาค + สเปกตู้ LP-1 (ต้องนำเข้าโปรแกรม/DB จริง!):**
> - รายงานฉบับเต็ม: [`SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md`](./SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md)
> - ไฟล์ JSON ในโปรแกรม: [`src/backend/app/assets/boq/thai-preliminary-2026-q2.json`](../../backend/app/assets/boq/thai-preliminary-2026-q2.json)
> - ทะเบียนประวัติ 40 ข้อฉบับเต็ม: [`PHASE28I_ISSUE_REGISTER_20261212.md`](./PHASE28I_ISSUE_REGISTER_20261212.md)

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

## 2. กติการับช่วงสำหรับ Agent ทุกตัว (Codex ทุกบัญชี / Antigravity)

1. **อ่านไฟล์นี้และ `ACTIVE_RELAY_BOARD.json` ก่อนเริ่ม (10 วินาที):** ตรวจ `git status -sb` และ `git log -1 --oneline` บนสาขา **`main`**
2. **Smart Test-Reuse (ไม่เสียเวลารันเทสต์ซ้ำ):** Ticket ที่ `DONE` (`W0-01`, `W1-01`) **ห้ามรันเทสต์ซ้ำ** เว้นแต่ diff แตะ dependency ของมัน
3. **1 Ticket = 1 Atomic Commit:** หยิบ Ticket ถัดไปที่ `TODO` → แก้ลงซอร์ส/DB จริง → รันเฉพาะ `scoped_test_cmd` + Ruff + MyPy → ติ๊ก `[x]` ใน Master Checklist ด้านล่าง + อัปเดต `ACTIVE_RELAY_BOARD.json` + `CHECKPOINT.md` + `STATE.md` → Commit ลง `main`
4. **ห้ามสร้างสาขา/worktree/โครงการทดสอบซ้ำ:** ใช้เฉพาะ `T2Thai` (`07aa1072-9d4b-44e0-9ff9-f91a49ed607e`) และ `QA-HARD13` (`69c93915-ef88-4187-872e-01cf1423b5a1`)

---

## 3. ตารางคิวงาน Execution Tickets (Wave 0 – Wave 4)

| Ticket | Wave | สถานะ | ขอบเขตงานหลัก | เกี่ยวข้องกับข้อ |
|---|---|---|---|---|
| **W0-01** | Wave 0 | ✅ **DONE** | สร้างบอร์ดกลาง SSOT + Master Checklist 27+7 + ซิงก์ `main` ขึ้น GitHub | ระบบรับช่วง |
| **W1-01** | Wave 1 | ✅ **DONE** | ปิดบั๊กราคาโซลาร์ผิดพิกัด 140,700 บาท (`fec8d84`, 239 passed, Ruff 0, MyPy 0, Live QA-HARD13 UNPRICED 100%) | #29, #30, #31, #32 |
| **W1-02A** | Wave 1 | ⬜ **TODO** *(หยิบทำถัดไปทันที!)* | **นำเข้าและผูก `thai-preliminary-2026-q2.json` (44 ราคากลาง + ดิน 6 ภาค + ตู้ LP-1 A/B/3P) เข้า DB Preliminary Price Book + Runtime Calculators** เพื่อให้โปรแกรมเรียกใช้คำนวณร่างได้จริง | #01, #02, #03, #04, #07, #22, #28, #29, #32 |
| **W1-02B** | Wave 1 | ⬜ **TODO** | แก้ค่าเริ่มต้นแอร์ขัดกันเอง (EER 10 vs เกณฑ์ 11) + ปรับหน่วย `ELEC-LED-12W` (`ชุด`/`ea`) ให้ตรงกัน | #11, #19, #20, #31, #32 |
| **W1-03** | Wave 1 | ⬜ **TODO** | แก้ระยะทางเข้าบันไดชิดเสา 5 มม. (T3/T4/T6 → ≥ 50 มม.) + ตรวจสัญญา Brief ผนัง `200/100 มม.`, `3.20 ม.`, ฝ้าโรงรถ `3.00 ม.` | #13, #14, #24, #25 |
| **W1-04** | Wave 1 | ⬜ **TODO** | แยกสาเหตุ CAD 9 แผ่นที่ตก (Software defects vs 19–21 Site gaps) + ปรับตาราง 40 ข้อเป็น Dual-Level (`SW-Ready` vs `Construction`) | #23, #27, #34, #35 |
| **W1-05** | Wave 1 | ⬜ **TODO** | 🚨 **แก้บั๊ก CRITICAL (`NEW-41`, `NEW-42`):** ผังชั้น 1 ช่องว่างกลางบ้าน + หลังคา `R1` ไม่คลุมห้องครัว/ซักล้าง/ห้องน้ำ + `D03` เปิดสู่โรงรถ + `C4` ขาดฐานรากแถวกริด 1 & 4 + แนวท่อซ้อนหน้าตู้ | #01, #06, #15, #21, #26, `NEW-41`, `NEW-42` |
| **W1-06** | Wave 1 | ⬜ **TODO** | 🟠 **แก้บั๊กภาพ 2D PDF (`NEW-43/45/46/47`):** Section A ล้นกรอบ `D02`, ข้อความ `Hallway/Utility/Bathroom` ทับกัน, ป้าย `SLD` ชนเส้น, `PIPE-LAYOUT` ซ้อนกัน, เพิ่มกริด `A–E` บน `A2` และทำความสะอาดข้อความอังกฤษดิบบน `A6/A7` | #17, #18, #27, #34, #35, `NEW-43/45/46/47` |
| **W1-07** | Wave 1 | ⬜ **TODO** | รัน `QA-HARD13` revision4 เต็มระบบ 32 ไฟล์หลังปิด `W1-01..W1-06` ยืนยันยอดโซลาร์ 0 บาทผิด + ราคากลางจาก DB + หลังคา/ฐานรากครบ + PDF/A + Excel | #29, #30, #32, #34, #35 |
| **W2-01** | Wave 2 | ⬜ **TODO** | เพิ่ม Interactive Choice Chips ใน Brief Mode (6 ภาคไทยดิน/ราคา, หลังคา จั่ว/ปั้นหยา/โมเดิร์น, ตู้ไฟ 1P/3P, โซลาร์/EV/แอร์) | #01, #03, #09, #10, #13 |
| **W2-02** | Wave 2 | ⬜ **TODO** | วัด Benchmark Lapin Desktop จริงบนเครื่อง (`0.1.3015` · ≤500 nodes, ≤5s, ≥30 FPS) | #36 |
| **W3-01** | Wave 3A | ⬜ **TODO** | **3D X-Ray MEP & Subgrade 5 มุมมองสไตล์ Revit `CPY`** ใน `scene_compiler.py` + `preview_renderer.py` + `A-12/3..A-12/5` (คง `z_honesty` ห้ามสร้าง `z=0` ปลอม) | #05, #08, #36, #40 |
| **W3-02** | Wave 3B | ⬜ **TODO** | **Interactive Web 3D Viewer** (`GET /bim/scene.json` + R3F ใช้ไส้ใน MIT จาก `pascalorg/editor`: `frameloop="demand"`, `metricBox/Cylinder`, `THREE.Plane` Section Cut, `WallMode` โปร่งแสง, `.glb`, 2D Blueprint Underlay) | #36, #40 |
| **W3-03** | Wave 3C | ⬜ **TODO** | **แบบขยายคานตามยาว 3 หน้าตัด + พื้น ค.ส.ล. มาตรฐานกรมโยธาฯ (`S-08`/`S-16`)** จาก Calculator-Owned `civil_v2` ใน `C4` & `S-STRUCTURAL-PRELIM.dxf` | #15, #27, #40, `NEW-44` |
| **W4-01** | Wave 4 | ⬜ **TODO** | Final Wave Gate ครั้งเดียวจบ (T2Thai + QA-HARD13 32 ไฟล์, veraPDF, ezdxf, Excel, Lapin, Playwright 3D walkthrough) | All |

---

## 4. Master Checklist ฉบับเดียวครบทุกข้อ (27 ข้อค้างเดิม + 7 ข้อใหม่ = 34 ข้อ)

*(ให้ Agent ติ๊ก `[x]` ที่คอลัมน์ `SW-Ready` เมื่อปิดระดับซอฟต์แวร์+ทดสอบผ่านแล้ว โดยคง `Construction` แยกไว้ต่างหาก)*

### หมวด A — ทะเบียนค้างเดิมครบทั้ง 27 ข้อ (จากฐาน 40 ข้อ ที่ปิดเดิม 13 ข้อ)

- [ ] **#01 (CRITICAL · STR · `W1-02A`)** ดินและฐานราก — *ใช้ `thai-preliminary-2026-q2.json` ผูกค่าดิน 6 ภาคเข้า runtime/civil_v2 (คง `soil_test_required=True`)*
- [ ] **#02 (CRITICAL · ELE · `W1-02A`)** RCBO กับ MCB (96+11 วงจร) — *นำเข้าราคาร่าง RCBO เข้า DB Preliminary Price Book*
- [ ] **#03 (CRITICAL · ELE · `W1-02A`)** ตู้ไฟ LP-1 ขาด 6 ค่า + ผังช่องติดตั้งจริง (1P & 3P) — *ผูก `lp1_panel_profiles` (A/B + เพิ่ม 3P)*
- [ ] **#04 (CRITICAL · ELE/PLU · `W1-02A`)** ความสูงติดตั้งตู้ไฟ บานเปิด และพื้นที่ซ่อมหน้าตู้ — *ผูกค่า วสท. 2001-64 (1.50ม., 1.00×0.75ม.) เป็นค่าร่าง*
- [ ] **#05 (CRITICAL · PLU · `W3-01`)** เส้นทางท่อ 3D ขาดระดับ Z (636+59+160 จุด) — *คง `z_honesty` ห้ามเติม `z=0` ปลอม แสดงป้ายชัดใน 3D/PDF*
- [ ] **#06 (CRITICAL · STR/MEP · `W1-05`)** จุดชน 3D ท่อน้ำกับโครงสร้าง/พื้นที่หน้าตู้ (6 ช่วงซ้อนในแปลน) — *จัดแนวแปลนไม่ทับหน้าตู้และคงสถานะ NOT_VERIFIED*
- [ ] **#07 (CRITICAL · PLU/BOQ · `W1-02A`)** ปั๊มน้ำ (T2 208.7W / QA-HARD13 398.9W) — *นำเข้าราคาร่างปั๊ม 200W/250W (+ เพิ่ม 400W เฮด 24ม.) เข้า DB Preliminary Price Book*
- [ ] **#08 (MAJOR · BIM/IFC · `W3-01`)** IFC ท่อและสุขภัณฑ์ — *เรนเดอร์จริงจาก `scene_compiler.py` ใน 3D X-Ray & Web 3D Viewer*
- [ ] **#09 (MAJOR · ELE · `W2-01`)** ค่ากลางวิศวกรรมไฟฟ้า (1P/3P, แรงดัน, PF, ตัวนำ) — *เปิดให้เลือกและตรวจที่มาใน Brief & Engineer Review*
- [ ] **#10 (MAJOR · BIM · `W2-01`)** ที่มาค่าและการยืนยันโดยวิศวกร — *ผูกคิววิศวกรให้ครอบคลุมค่าจาก 6 ภาคและคงการล็อกชุดผู้รับเหมา*
- [ ] **#17 (MAJOR · PLU · `W1-06`)** จุดต่อสุขภัณฑ์ ดักกลิ่น ช่องล้างท่อ — *จัดวางไม่ซ้อนใน `PIPE-LAYOUT` + ผูกรุ่นร่าง COTTO*
- [ ] **#18 (MAJOR · ELE/CAD · `W1-06`)** E-SLD และข้อมูลประกอบ CAD ไฟฟ้า — *เชื่อมผังตู้ร่างจาก `W1-02A` + แก้ป้ายชนเส้น (`NEW-46`)*
- [ ] **#19 (MAJOR · ELE · `W1-02B`)** แสงสว่าง โคมไฟ และ `RCP-F1` — *นำเข้า Philips LED 12W (แก้หน่วย `ชุด`/`ea` ตรงกัน) เข้า DB Preliminary*
- [ ] **#20 (MAJOR · ELE/HVAC · `W1-02B`)** เครื่องปรับอากาศ (EER 10 vs เกณฑ์ 11 + ราคา) — *แก้ EER ขัดกันเอง + นำเข้า Daikin/Mitsubishi 9k–18k เข้า DB Preliminary*
- [ ] **#21 (MAJOR · STR/CAD · `W1-05`)** หลังคา (โครงสร้าง รางน้ำ การระบายน้ำ โซลาร์) — *แก้หลังคาเปิดฝา `NEW-41` + ผูกสเปกร่าง SCG/BlueScope*
- [ ] **#22 (MAJOR · STR/BOQ · `W1-02A`)** เชิงชายและฝ้าชายคา — *นำเข้า SCG Smartwood 8" & Smartboard เข้า DB Preliminary Price Book*
- [ ] **#23 (MAJOR · CAD · `W1-04`)** ผังบริเวณ `SITE-PLAN` — *คงการแยกถนน/หน้ากว้าง/ทิศเหนือและป้ายรอโฉนดจริง*
- [ ] **#24 (MAJOR · CAD · `W1-03`)** ช่องเปิด รูปด้าน รูปตัด ประตูห้องน้ำ D03 + ฝ้าโรงรถ — *นำเข้า WPC D03 เข้า DB Preliminary + แจ้ง/รองรับฝ้าโรงรถและผนัง 2 ความหนา*
- [ ] **#25 (MAJOR · STR/CAD · `W1-03`)** บันไดและโถง 2 ชั้น (ขอบทางเข้าชิดเสา 5 มม. ใน T3/T4/T6) — *เพิ่ม clear guard ≥ 50 มม.*
- [ ] **#27 (MAJOR · CAD · `W1-04`)** CAD ข้อมูลรายแผ่น (9 แผ่นตก) — *แยก Software defects (แก้ให้ผ่าน) vs Site gaps 19–21 ข้อ*
- [ ] **#28 (MAJOR · BOQ · `W1-02A`)** BOQ ปริมาณงานขาด / ขอบเขตเปิด (86 แถว) — *ผูกงานผิว ฉาบ-ทาสี เชิงชาย ฝ้า เหล็ก และขอบเขตให้ครบใน ปร.4/ปร.5*
- [ ] **#29 (CRITICAL · BOQ · `W1-01` DONE + `W1-02A` TODO)** BOQ ราคาไม่ครบ (174+21+37 แถว) & โซลาร์ผิดพิกัด 140,700 บาท — *`W1-01` ปิดโซลาร์แล้ว; เหลือ `W1-02A` นำเข้า 44 ราคากลาง + ตัวคูณ 6 ภาคเข้า DB/Runtime*
- [ ] **#32 (MAJOR · BOQ/DB · `W1-02A`)** บัญชีราคากลาง DB/Neon (หมวด 76 รหัส + เหล็ก DB12/DB16/DB20/RB9) — *Seed 44 รายการ Q2/2569 เข้า DB Preliminary Price Book ให้โปรแกรมเรียกใช้จริง*
- [ ] **#34 (MAJOR · DOCS · `W1-06`)** ภาษาและรหัสในไฟล์ผู้รับ — *ลบ key อังกฤษตัวพิมพ์ใหญ่ที่ซ้ำใน `A6`/`A7` (`NEW-47`)*
- [ ] **#35 (MINOR · DOCS · `W1-06`)** Excel และงานพิมพ์ — *แก้ข้อความทับซ้อน (`NEW-43/45/46`) และตรวจสูตร Excel 100%*
- [ ] **#36 (MAJOR · 3D · `W2-02` + `W3-02`)** โมเดล 3D & Lapin Viewer — *วัด Lapin `0.1.3015` จริง (≤500 nodes, ≤5s, ≥30 FPS) + สร้าง Web 3D Viewer*
- [ ] **#37 (CRITICAL · RELEASE · `W4-01`)** สิทธิ์ส่งมอบและการล็อกชุดผู้รับเหมา — *คงล็อก 409 จนลงนามครบและยืนยันใน Final Wave Gate*

### หมวด B — ปัญหาใหม่ 7 ข้อจากการตรวจภาพ 2D / เอกสาร / 3D (`QA-HARD13` rev3)

- [ ] **NEW-41 (CRITICAL · `W1-05`)** `A-00`, `FLR-PLAN`, `A6`, `A7`: ผังชั้น 1 เกิดช่องว่างกลางบ้าน + หลังคา `R1` ไม่คลุม Kitchen/Utility/โถงหน้าบ้าน/Bathroom 1 + `D03` เปิดตรงสู่โรงจอดรถ
- [ ] **NEW-42 (CRITICAL · `W1-05`)** `C4` หน้า 1: ขาดเสา/ฐานรากตลอดแถวกริด 1 (ใต้ครัว/ซักล้าง) และแถวกริด 4 (ใต้บันได/ห้องนอน 3) + ป้าย `F3/F4` ทับกัน
- [ ] **NEW-43 (MAJOR · `W1-06`)** `FLR-PLAN-PDF` หน้า 1–2: ชั้น 2 ลูกศร `Section A` ล้นทับกรอบ `D02` · `Hallway Floor 2`, `Utility Room`, `Bathroom 1` ข้อความซ้อนทับ
- [ ] **NEW-44 (MAJOR · `W3-03`)** `C4`: ขาดแบบขยายคานตามยาว (ระยะตัดเหล็กพิเศษ+โซนปลอก) + 3 หน้าตัด + หน้าตัดพื้น ค.ส.ล. สไตล์กรมโยธาฯ (`S-08`/`S-16`)
- [ ] **NEW-45 (MAJOR · `W1-06`)** `PIPE-LAYOUT` หน้า 1: ป้ายสุขภัณฑ์/ท่อใน Bathroom 1 ซ้อนกันหนาแน่น และ `Main Stack F1` วางลอยนอกผนัง
- [ ] **NEW-46 (MAJOR · `W1-06`)** `SLD` หน้า 1: ข้อความ `C-01..C-06 RCBO 30mA` ชนเส้นวงจรถัดไป/ล้นกรอบขวา + ขาดโปรไฟล์อ้างอิงเมน 3 เฟส
- [ ] **NEW-47 (MINOR · `W1-06`)** `A2`, `A6`, `A7`: `A6/A7` พิมพ์รหัส internal gap อังกฤษพิมพ์ใหญ่ซ้ำกับหมายเหตุไทย · `A2` ขาดฟองกริดเสา `A–E`

### หมวด C — แผน Upgrade 3D & 2D Structural Detailing (Wave 3)

- [ ] **W3-01 (3D Phase A):** 3D X-Ray MEP & Arch+Subgrade 5 มุมมองสไตล์ Revit `CPY` ใน `scene_compiler.py` + `preview_renderer.py` + `A-12/3..A-12/5`
- [ ] **W3-02 (3D Phase B):** Interactive Web 3D Viewer (`GET /bim/scene.json` + React Three Fiber + Three.js ใช้ไส้ใน MIT จาก `pascalorg/editor`: `frameloop="demand"`, `metricBox/Cylinder`, `THREE.Plane` Section Cut, `WallMode` โปร่งแสง, Export `.glb`, 2D Blueprint Guide Underlay)
- [ ] **W3-03 (2D Phase C):** DPT `S-08`/`S-16` Calculator-Owned Longitudinal Beam Elevation + 3-Section Cards + RC Slab Rebar Cut Sections ใน `C4` & `S-STRUCTURAL-PRELIM.dxf`

---

## 5. ข้อความ Copy-Paste ส่งให้ Codex บัญชีถัดไปรับช่วงทันที

```text
ทำต่อบน D:/Linux_Work/SCAFFOLD_canvas_detail สาขา main (ซิงก์ตรงกับ origin/main) เท่านั้น ห้ามสร้างสาขา/worktree/โครงการใหม่ซ้ำ

1. อ่านไฟล์เดียวก่อนเริ่ม: src/docs/outputs/ACTIVE_RELAY_BOARD.json และ src/docs/outputs/ACTIVE_RELAY_BOARD.md (ในนี้รวม Master Checklist ครบทั้ง 27 ข้อค้างเดิม + 7 ข้อใหม่ NEW-41..47 + แผน Wave 3 ไว้แผ่นเดียวแล้ว)
2. ตรวจ git status -sb และ git log -1 --oneline ให้ตรงกับ origin/main
3. กฎ Smart Test-Reuse: W0-01 และ W1-01 (โซลาร์ 140,700 บาท — 239 passed, Ruff 0, MyPy 0) ปิด DONE แล้ว ห้ามรันเทสต์ซ้ำเว้นแต่แก้ไฟล์ที่เกี่ยวข้อง
4. งานแรกที่ต้องทำทันทีคือ W1-02A: นำเข้าและผูกข้อมูลจาก src/docs/outputs/SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md และ src/backend/app/assets/boq/thai-preliminary-2026-q2.json (44 ราคากลาง Q2/2569 + ค่าดิน 6 ภาค + สเปกตู้ LP-1 A/B/3P) เข้าสู่ DB Preliminary Price Book (เช่น seed_catalog_price_v2.py / price_books) และ Runtime Calculators เพื่อให้โปรแกรมเรียกใช้คำนวณแบบร่างและราคาประมาณการได้จริง (คงป้าย PRELIMINARY / แยกจากยอดอนุมัติก่อสร้าง และแก้ราคาใน Excel เองได้)
5. ทำทีละ 1 Ticket = 1 Atomic Commit ลง main (W1-02A → W1-02B → W1-03 → W1-04 → W1-05 [NEW-41/42 CRITICAL หลังคาเปิดฝา/ฐานรากขาด] → W1-06 [2D PDF] → W1-07 → W2 → W3 [3D X-Ray Revit CPY + Web 3D Viewer Pascal MIT + DPT S-08/S-16])
6. หลังจบแต่ละ Ticket รันเฉพาะ scoped_test_cmd ของ Ticket นั้น + Ruff + MyPy ติ๊ก [x] ใน Master Checklist ของ ACTIVE_RELAY_BOARD.md และ JSON อัปเดต CHECKPOINT.md + STATE.md แล้ว commit ลง main ทันที
```
