# SCAFFOLD — Active Multi-Agent Relay Board (SSOT)

> **Updated:** 2026-12-13 20:55 ICT
> **Workspace เดียว:** `D:/Linux_Work/SCAFFOLD_canvas_detail`
> **Branch เดียว:** `main` *(ซิงก์ตรงกับ `origin/main` และ `codex/phase28-engineer-ready-cad`)*
> **Machine-Readable Source of Truth:** [`ACTIVE_RELAY_BOARD.json`](./ACTIVE_RELAY_BOARD.json)

---

## 1. กติการับช่วงสำหรับ Agent ทุกตัว (Codex ทุกบัญชี / Antigravity)

1. **อ่าน `ACTIVE_RELAY_BOARD.json` เป็นไฟล์แรก (10 วินาที):** ตรวจ `git status -sb` และ `git log -1 --oneline` ให้ตรงกับฐานล่าสุดบน `main`
2. **ห้ามทำซ้ำและห้ามรันเทสต์ซ้ำโดยไม่จำเป็น (Smart Test-Reuse):** Ticket ใดมีสถานะ `DONE` แล้ว **ห้ามรันชุดทดสอบของ Ticket นั้นซ้ำ** เว้นแต่โค้ดที่แก้รอบนี้ไปแตะ dependency ของมัน
3. **1 Ticket = 1 Atomic Commit:** หยิบ Ticket ถัดไปที่ `status == "TODO"` → แก้ไฟล์ใน `owner_files` → รันเฉพาะ `scoped_test_cmd` + Ruff + MyPy → อัปเดต `ACTIVE_RELAY_BOARD.json`, `ACTIVE_RELAY_BOARD.md`, `CHECKPOINT.md`, และ `STATE.md` → Commit ลง `main` ทันที
4. **ห้ามสร้างโครงการ/สาขา/worktree ซ้ำ:** ใช้โครงการทดสอบเดิม 2 ชุดเท่านั้น (`T2Thai`: `07aa1072-9d4b-44e0-9ff9-f91a49ed607e` และ `QA-HARD13`: `69c93915-ef88-4187-872e-01cf1423b5a1`)
5. **Dual-Level Honesty:** แยกสถานะ **Software-Ready** (โค้ด + เทสต์ + Guard ผ่าน) ออกจาก **Construction Sign-Off** (`13/40` คงเดิม — ห้ามปลอมผ่านเมื่อขาดผลเจาะดิน/โฉนด/รุ่นแค็ตตาล็อกจริง/ลายเซ็นวิศวกร) ห้ามสร้าง `z=0` ปลอมให้ท่อที่ขาดระดับ และห้ามทำ Renderer Infill

---

## 2. สรุปสถานะงานทั้งหมด (Wave 0 – Wave 4)

| Ticket | Wave | สถานะ | ขอบเขตงานหลัก | เกี่ยวข้องกับข้อ |
|---|---|---|---|---|
| **W0-01** | Wave 0 | ✅ **DONE** | สร้างบอร์ดกลาง SSOT (`ACTIVE_RELAY_BOARD`) + ซิงก์ `main` / `codex/phase28-engineer-ready-cad` ขึ้น GitHub | ระบบรับช่วง |
| **W1-01** | Wave 1 | ✅ **DONE** | **ปิดบั๊กราคาโซลาร์ผิดพิกัด 140,700 บาท** (`orchestrator.py` ส่ง `required_rating`, `design_runs.py` `_rating_mismatch` float-safe, `thai_boq_forms.py` แสดงวัตต์/kW จริง) · **239 passed, Ruff 0, MyPy 0, Live QA-HARD13 replay UNPRICED 100%** | #29, #30, #31, #32 |
| **W1-02** | Wave 1 | ⬜ **TODO** *(ถัดไป)* | แก้ค่าเริ่มต้นแอร์ขัดแย้งกันเอง (**EER 10 vs เกณฑ์ 11**) + ปรับหน่วย `ELEC-LED-12W` (`ชุด`/`ea`) ให้ตรงกัน | #11, #20, #31, #32 |
| **W1-03** | Wave 1 | ⬜ **TODO** | แก้ระยะทางเข้าบันไดชิดเสา 5 มม. (T3/T4/T6 → ≥ 50 มม.) + ตรวจสัญญา Brief ผนัง `200/100 มม.`, `3.20 ม.`, ฝ้าโรงรถ `3.00 ม.` | #13, #14, #24, #25 |
| **W1-04** | Wave 1 | ⬜ **TODO** | แยกสาเหตุ CAD 9 แผ่นที่ตก (Software defects vs 19–21 Site gaps) + ปรับตาราง 40 ข้อเป็น Dual-Level (`SW-Ready` vs `Construction`) | #27, #34, #35 |
| **W1-05** | Wave 1 | ⬜ **TODO** | 🚨 **แก้บั๊กใหม่ CRITICAL (`NEW-41`, `NEW-42`):** ผังบ้าน 2 ชั้น `QA-HARD13` เกิดช่องว่างกลางบ้าน + หลังคา `R1` ไม่คลุมห้องครัว/ซักล้าง/ห้องน้ำชั้น 1 + ประตู `D03` เปิดเข้าโรงรถ + `C4` ขาดฐานรากแถวกริด 1 และ 4 | #01, #15, #21, #26, `NEW-41`, `NEW-42` |
| **W1-06** | Wave 1 | ⬜ **TODO** | 🟠 **แก้บั๊กภาพ 2D PDF (`NEW-43`, `NEW-45`, `NEW-46`, `NEW-47`):** ลูกศร `Section A` ชั้น 2 ล้นทับกรอบ `D02`, ข้อความ `Hallway/Utility/Bathroom` ทับกัน, ป้าย `SLD` ชนเส้นวงจร, ป้าย `PIPE-LAYOUT` ซ้อนกัน, เพิ่มกริด `A–E` บน `A2` และทำความสะอาดข้อความอังกฤษดิบบน `A6/A7` | #18, #27, #34, #35, `NEW-43/45/46/47` |
| **W1-07** | Wave 1 | ⬜ **TODO** | รัน `QA-HARD13` revision4 เต็มระบบ 32 ไฟล์หลังปิด `W1-01..W1-06` ยืนยันยอดโซลาร์ 0 บาทผิด + หลังคา/ฐานรากครบ + PDF/A + Excel | #29, #30, #32, #34, #35 |
| **W2-01** | Wave 2 | ⬜ **TODO** | เพิ่ม Interactive Choice Chips ใน Brief Mode (6 ภาคไทยดิน/ราคา, หลังคา จั่ว/ปั้นหยา/โมเดิร์น, ตู้ไฟ 1P A/B & 3P, โซลาร์/EV/แอร์) | #01, #03, #09, #10, #13 |
| **W2-02** | Wave 2 | ⬜ **TODO** | วัด Benchmark Lapin Desktop จริงบนเครื่อง (`0.1.3015` · ≤500 nodes, ≤5s, ≥30 FPS) | #36 |
| **W3-01** | Wave 3A | ⬜ **TODO** | **3D X-Ray MEP & Subgrade 5 มุมมองสไตล์ Revit `CPY`** ใน `scene_compiler.py` + `preview_renderer.py` + `A-12/3..A-12/5` (คง `z_honesty` ห้ามสร้าง `z=0` ปลอม) | #08, #36, #40 |
| **W3-02** | Wave 3B | ⬜ **TODO** | **Interactive Web 3D Viewer** (`GET /bim/scene.json` + R3F ใช้ไส้ใน MIT จาก `pascalorg/editor`: `frameloop="demand"`, `metricBox/Cylinder`, `THREE.Plane` Section Cut, `WallMode` โปร่งแสง, `.glb`, 2D Blueprint Guide Underlay) | #36, #40 |
| **W3-03** | Wave 3C | ⬜ **TODO** | **แบบขยายคานตามยาว 3 หน้าตัด + พื้น ค.ส.ล. มาตรฐานกรมโยธาฯ (`S-08`/`S-16`)** จาก Calculator-Owned `civil_v2` `detailing_zones` ใน `C4` & `S-STRUCTURAL-PRELIM.dxf` | #15, #27, #40, `NEW-44` |
| **W4-01** | Wave 4 | ⬜ **TODO** | Final Wave Gate ครั้งเดียวจบ (T2Thai + QA-HARD13 ครบ 32 ไฟล์, veraPDF, ezdxf, Excel, Lapin, Playwright 3D visual walkthrough) | All |

---

## 3. ปัญหาใหม่ 7 ข้อที่ตรวจพบด้วยตาจริงจาก 2D / เอกสาร / 3D (`QA-HARD13` rev3)

| รหัส | ระดับ | แผ่นที่พบ | รายละเอียดปัญหาจริงที่ตรวจเจอ | Ticket ที่รับผิดชอบ |
|---|---|---|---|---|
| **NEW-41** | 🔴 CRITICAL | `A-00`, `FLR-PLAN`, `A6`, `A7` | ผังชั้น 1 แยกปีกมีช่องว่างกลางบ้าน + หลังคา `R1` คลุมเฉพาะชั้น 2 ทำให้ **Kitchen, Utility Room, โถงหน้าบ้าน, Bathroom 1 เปิดฝาโล่งรับฝน** และประตู `D03` ห้องน้ำชั้น 1 เปิดตรงสู่โรงจอดรถ | `W1-05` |
| **NEW-42** | 🔴 CRITICAL | `C4` หน้า 1 | ผังฐานรากวางเฉพาะ 10 ฐาน (`F1–F10`) **ขาดเสา/ฐานรากทั้งแถวกริด 1 (ใต้ครัว/ซักล้าง) และแถวกริด 4 (ใต้บันได/ห้องนอน 3)** + ป้าย `F3` ทับ `1.75x1.75m` ของ `F4` | `W1-05` |
| **NEW-43** | 🟠 MAJOR | `FLR-PLAN-PDF` หน้า 1–2 | ชั้น 2: ลูกศรตัด `Section A` ล้นทะลุกรอบขวาไปทับกรอบประตู `D02 (2)` · ป้าย `Hallway Floor 2` ทับ `5300/2200 mm` · ชั้น 1: `Utility Room` ทับวงสวิง `D02` และ `2000 mm` | `W1-06` |
| **NEW-44** | 🟠 MAJOR | `C4` หน้า 1–2 | ขาดแบบขยายคานตามยาว (Longitudinal Elevation + ระยะตัดเหล็กพิเศษ + โซนปลอก), 3 หน้าตัด (`หัว/กลาง/ปลาย`), และหน้าตัดพื้น ค.ส.ล. สไตล์กรมโยธาฯ (`S-08`/`S-16`) | `W3-03` |
| **NEW-45** | 🟠 MAJOR | `PIPE-LAYOUT` หน้า 1 | ป้ายสุขภัณฑ์/ท่อใน Bathroom 1 ทับกันหนาแน่น และ `Main Stack F1` วางลอยอยู่นอกขอบผนังห้องน้ำ/ครัว | `W1-06` |
| **NEW-46** | 🟠 MAJOR | `SLD` หน้า 1 | ข้อความ `C-01..C-06 RCBO 30mA` ยาวชนเส้นวงจรถัดไป/ล้นกรอบขวา และยังขาดโปรไฟล์อ้างอิงเมนเบรกเกอร์ 3 เฟส | `W1-06` |
| **NEW-47** | 🟡 MINOR | `A2`, `A6`, `A7` | `A6/A7` พิมพ์รหัส internal gap ภาษาอังกฤษพิมพ์ใหญ่ซ้ำกับหมายเหตุไทย · `A2` ยังขาดฟองกริดเสา `A–E` | `W1-06` |

---

## 4. คำสั่ง Copy-Paste สำหรับส่งให้ Codex บัญชีถัดไปรับช่วงทันที

```text
อ่าน src/docs/outputs/ACTIVE_RELAY_BOARD.json และ src/docs/outputs/ACTIVE_RELAY_BOARD.md ใน D:/Linux_Work/SCAFFOLD_canvas_detail (สาขา main เท่านั้น)
1. ตรวจ git status -sb และ git log -1 --oneline ห้ามสร้างสาขา/worktree/โครงการซ้ำ
2. W0-01 และ W1-01 (โซลาร์ 140,700 บาท) DONE แล้ว ห้ามรันเทสต์ซ้ำ
3. หยิบ Ticket ถัดไปที่ status == "TODO" (เริ่มที่ W1-02 → W1-03 → W1-05 → W1-06 หรือตามลำดับในบอร์ด) แก้ลงไฟล์จริง รันเฉพาะ scoped_test_cmd + Ruff + MyPy อัปเดต ACTIVE_RELAY_BOARD.json/md + CHECKPOINT.md + STATE.md แล้ว commit ลง main ทีละ Ticket
```
