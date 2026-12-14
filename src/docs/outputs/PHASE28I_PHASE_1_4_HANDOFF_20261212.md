# SCAFFOLD Phase 1–4 Handoff สำหรับ AI

**ปิดครบแล้ว 40/40 สำหรับงานซอฟต์แวร์และแบบตัวอย่าง · DONE** · 2026-12-14 12:17 ICT

ตรวจเลขข้อ 1–40 ครบและไม่ซ้ำตามทะเบียนเดิม 13 ข้อและบอร์ดซอฟต์แวร์ 27 ข้อ งานภาพ 7/7 นับแยก ชุดตัวอย่าง `4ea5c28` ผ่าน pytest 41 และ Vitest 108 ตามผลที่บันทึกไว้

ไม่มีงานค้างในชุดนี้ ห้ามเปิด 27 ข้อเดิมซ้ำจากยอด 13/40 ซึ่งใช้ติดตามหลักฐานก่อสร้างจริงเท่านั้น แบบตัวอย่างใช้ดูและแก้ต่อได้ ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง บันทึกด้านล่างเป็นประวัติ

> **อัปเดตหลังตรวจซ้ำ 12 ธ.ค. 2569 — FAIL** อ่าน [checkpoint ล่าสุดและ Diff](../../../scratch/p14-audit-1212/resume1212/CHECKPOINT.md) ก่อนทำต่อ แก้ลำดับพิมพ์ BOQ ใน working tree แล้ว ข้อมูลด้านล่างเป็นหลักฐานฐานเดิมที่ 069fdff ห้ามใช้รับรองงานแก้ล่าสุด

**อัปเดต 2026-12-12 · LOCAL VERIFIED · ฐานงานปรับความสวยงาม**

| ค่า | ใช้รับงานต่อ |
|---|---|
| Checkout | `D:/Linux_Work/SCAFFOLD_canvas_detail` |
| Branch | `codex/phase28-engineer-ready-cad` |
| Revision ที่ผ่านและยืนยันบน remote | `069fdff6ba14145368bdab12fc8c5606b6ae2668` |
| หลักฐานชุดสุดท้าย | [ใบรับรองผล Local](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-phase-release-gate.json) · [หลักฐาน Push](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-release.json) · [ทะเบียน Run และไฟล์ส่งออก](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/acceptance_summary.json) |
| งานถัดไป | ปรับความอ่านง่ายของแผ่นและภาพ 3D โดยเทียบกับชุดที่ผ่านจาก Run เดียวกัน |

## เริ่มงานในลำดับนี้

1. ตรวจ checkout, `HEAD`, branch, working diff และ staged diff ก่อนใช้โค้ดหรือหลักฐานเก่า งาน MCP และไฟล์กราฟวิกิใน working tree เป็นงานแยก ให้ตรวจขอบเขตก่อนแก้หรือเลือกไฟล์
2. อ่าน [AGENTS.md](../../../AGENTS.md), [STATE.md](../../../.planning/STATE.md), [ROADMAP.md](../../../.planning/ROADMAP.md) และ [แผน Phase 28I](../../../.planning/phases/28-engineer-ready-cad-cross-artifact/28I-PLAN.md) ควบคู่กับ [Review Packet ฉบับ Local](PHASE28I_PHASE_1_4_LOCAL_REVIEW_PACKET_20261211.md) ใช้ checkpoint และหลักฐานชุดข้างต้นเมื่อลำดับเหตุการณ์ในแผนเก่ากว่า
3. อ่าน [แหล่งข้อมูลหลัก BIM Native](../SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md), [คู่มือเลือกวิธีตรวจ CAD และเอกสาร](../50_LLM_WIKI/CAD_DOCUMENT_SKILL_ROUTING.md), [Live Acceptance](../testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md) และ [Review Packet Contract](../governance/REVIEW_PACKET_CONTRACT.md) เมื่อแตะเส้นทาง Brief, Canvas, Documents, export หรือ package
4. เริ่มจาก [Walkthrough และเกณฑ์ตัดสินผ่านหรือตก](PHASE28I_PHASE_1_4_WALKTHROUGH_20261212.md) ใช้ทางลัดตรวจไฟล์ก่อนเปิดเครื่องมือหรือรันชุด DB เต็ม

## ขอบเขตที่ปิดและสิ่งที่ต้องรักษา

| Phase | หลักฐานฐานงาน | สิ่งที่ต้องเห็นหลังแก้ภาพหรือแผ่น |
|---|---|---|
| 1 ผัง โครงสร้าง และงานระบบ | IFC จริงหกหลัง ช่องเปิด 145 จุดผ่านการตรวจการซ้อนทับที่กำหนด และมีหลักฐานทางเดินกับทางรถจากโมเดล | ห้อง ผนัง ระดับ ช่องเปิด เฟอร์นิเจอร์ บันได และอุปกรณ์ใช้พิกัดและเจ้าของเดิมเมื่อโจทย์คือภาพ |
| 2 ความถูกต้องของข้อมูลและงานระบบ | North/East งบ 2.5 ล้านผ่าน 92 checks รวมทางออก E‑202 ในเคส East และชุดไฟฟ้ากับ Original Batch B ผ่าน 122 tests | สืบกลับจากเลขแผ่นและรหัสอุปกรณ์ถึง Run ได้ แอร์ เต้ารับ สวิตช์ เมน ลูกย่อย และปั๊มอยู่ถูกตำแหน่ง |
| 3 โมเดล 3D และ Brief | IFC หกชุดเปิด บันทึก และเปิดซ้ำใน Lapin 0.1.2944 ผลชนเป็นศูนย์ใน 42 คู่ที่ตรวจ BriefChat ผ่าน 8 tests | เห็นทรงจั่ว ปั้นหยา และเพิงซ่อนหลังคาตาม Brief บ้านสองชั้นใช้บันไดหนึ่งช่อง สองช่วงเชื่อมชานพัก |
| 4 แบบพิมพ์และ ZIP | 192 ไฟล์, 114 PDF/A‑2b แบบเดี่ยว, 36 PDF/A‑2b ในชุดผู้รับ, 18 ZIP และไฟล์ตรงทุกไบต์ 315 รายการจากเก้ารอบ | อ่านได้ที่ขนาดพิมพ์จริง สเกลและตัวเลขตรง CAD สารบัญตรงไฟล์ที่ผู้รับเปิดได้จริง ราคากับจำนวน BOQ ตรงโมเดล |

ฐานนี้ยืนยันซอฟต์แวร์และไฟล์ใน Local ตามชุดทดสอบที่ระบุ สถานะรับรองวิศวกรรมและ Cloud Live ใช้หลักฐานของตัวเอง

## สิ่งที่ต้องรักษาเมื่อต่อยอดภาพ

- ใช้ `Brief → persisted Run/input_snapshot → source model → CAD/PDF/IFC/BOQ → ZIP` เป็นสายข้อมูลหลัก ยืนยัน `design_run_id` ก่อนเปรียบเทียบ หากความผิดอยู่ใน Run ให้แก้ที่ต้นทางและสร้าง New Run สำหรับทดสอบ
- ให้ `preview_renderer.py` และตัวสร้างแผ่นรับผิดชอบมุมกล้อง การจัดกรอบ สี ลายเส้น และตัวหนังสือ ใช้ `scene_compiler.py`, `ifc4_writer.py` และข้อมูลแบบร่วมเพื่อสอบเรขาคณิต ตำแหน่ง ขนาด และปริมาณ
- เส้น E3 แสดงความสัมพันธ์สวิตช์–ดวงโคม เส้นทางติดตั้งสายจริงต้องใช้ข้อมูลของตนเอง ระดับติดตั้งที่มีใช้ XYZ ระดับที่ยังขาดคงหลักฐาน XY และสถานะรอข้อมูล
- 1 เฟสใช้ LP‑1 ชั้น 1 หนึ่งตู้ในหกเคส และแอร์แต่ละเครื่องมีลูกย่อยของตัวเอง เคส 3 เฟสแยกทดสอบ 18 วงจรด้วย LP‑1 หนึ่งตู้ในแบบเบื้องต้น การตัดสินว่าลงตู้จริงได้หรือควรเพิ่มตู้ใช้พิกัดบัสและจำนวนช่องที่ยืนยันแล้ว
- ระดับท้องท่อ ระดับภาคสนาม ขนาดอุปกรณ์จริงที่ยังขาด และเงื่อนไขรับรองการก่อสร้างเป็นข้อมูลค้างตามรายการในไฟล์ ใช้สถานะนั้นกับทั้ง CAD, PDF, IFC และรายงานที่เกี่ยวข้อง
- รักษาการควบคุม Contractor ZIP ตามสิทธิ์และการลงนาม Local ที่ผูกกับ Spec ห้ามออกแบบให้การเปลี่ยนหน้าปกเปลี่ยนขอบเขตไฟล์ของบทบาท
- เอกสารพิมพ์ต้องให้ความสำคัญกับชื่อห้อง รหัสอุปกรณ์ ตัวเลขมิติ และระดับที่อ่านได้บน A3 จริง ใช้การจัดพื้นที่หรือแบ่งหน้าเมื่อข้อมูลแน่น อ้างขนาดตัวอักษรต่อแผ่นจาก Walkthrough
- ใช้ A3 แนวตั้งหรือแนวนอนตามพื้นที่วาดและสเกลที่วัดได้ของแต่ละแผ่น ตรวจ Sarabun ภาษาไทยและภาษาอังกฤษจาก PDF ที่ฝังฟอนต์แล้ว จัดน้ำหนักเส้นให้แนวตัดและขอบอาคารชัดก่อนเส้นประกอบ มิติ และ underlay [Drawing conventions](../../backend/app/services/generators/drawing_conventions.py) · [PDF fonts](../../backend/app/services/generators/pdf_fonts.py)

## ลำดับงานภาพที่แนะนำ

1. ใช้ T4 East เป็นภาพก่อนแก้กลาง เปิด A‑00, A‑12, A6 และ E4 เพิ่ม T1 ปั้นหยา, T6 ซ่อนหลังคา และ T2 สำหรับกรณีแผ่นแน่น เปิดภาพหรือ PDF จริงก่อนสรุปจุดแก้
2. ทำภาพเทียบก่อน–หลังจาก Run เดิม ใช้มุมกล้อง ขนาดแผ่น และช่วงที่ครอปเทียบกันได้ เปลี่ยนปัจจัยที่ต้องการวัดเป็นรอบเล็ก ๆ เช่น เส้นขอบ มุมกล้อง ระยะหายใจของข้อความ หรือการแยกตาราง เลือกด้วยภาพก่อนขยายไปแผ่นอื่น
3. ให้ PDF ดูชัดทั้งแผ่น และใช้ภาพรายละเอียดขนาดพิมพ์จริงพิสูจน์ว่าตัวหนังสือพอดีและสัญลักษณ์ยังอ่านออก ภาพ 3D ตรวจภายนอกทั้งสองด้าน ภาพตัดแต่ละชั้น และจุดต่อบันได แสดงพาราเพตและผืนหลังคาจากโมเดลชุดเดียวกัน
4. รันชุดเร็วที่ตรงกับไฟล์แก้แล้วเทียบหลักฐาน หากแตะ source, CAD, IFC หรือ ZIP ให้ขยายเกณฑ์ตามผลกระทบใน Walkthrough บันทึก revision, Run ID, SHA‑256, แผ่นหรือวิว, ผลผ่านหรือตก, ตำแหน่งที่ผิด และเรื่องที่ยังขาดหลักฐานทุกครั้ง

ใช้ตัวอย่างเดิมเป็นเกณฑ์ความอ่านง่ายและลำดับชั้นของเส้น ใช้ภาพรีวิวผังเพื่อดูทางเดินและพื้นที่ใช้งานหลังวางเฟอร์นิเจอร์ ใช้คู่มือ Small BIM PRO สำหรับความสัมพันธ์ระหว่างชิ้นส่วนกับมิติและตาราง และใช้ ProBimX เป็นตัวอย่างการตามจากผลตรวจกลับถึงข้อมูลที่คำนวณ ค่าจากตัวอย่างไม่มีผลต่อค่าที่บันทึกใน Run ของ SCAFFOLD [บันทึกเทียบแบบชุดที่ 1](</C:/Users/Welcome/.gemini/antigravity/brain/d1b45fc8-d7af-4c49-ad6f-514ab62022de/bim_example_set1_benchmark_and_sweetspot.md>) · [แผนเดิมของ Antigravity](</C:/Users/Welcome/.gemini/antigravity/brain/d1b45fc8-d7af-4c49-ad6f-514ab62022de/phase2_phase3_execution_plan.md>)

## จุดเข้าซอร์ส

| จุดแก้ | เริ่มอ่าน |
|---|---|
| ภาพ 3D ปก, cutaway, รายละเอียดบันได | [preview_renderer.py](../../backend/app/services/bim_lapin/preview_renderer.py) · [arch_3d_sheets_generator.py](../../backend/app/services/generators/arch_3d_sheets_generator.py) · [scene_compiler.py](../../backend/app/services/bim_lapin/scene_compiler.py) |
| A‑00/A‑01, รูปด้านและรูปตัด | [cover_index_generator.py](../../backend/app/services/generators/cover_index_generator.py) · [pdf_design_system.py](../../backend/app/services/generators/pdf_design_system.py) · [elevation_generator.py](../../backend/app/services/generators/elevation_generator.py) · [section_generator.py](../../backend/app/services/generators/section_generator.py) |
| รายละเอียด สวิตช์ เต้ารับ และท่อ | [opening_detail_sheet_generator.py](../../backend/app/services/generators/opening_detail_sheet_generator.py) · [lighting_rcp_generator.py](../../backend/app/services/generators/lighting_rcp_generator.py) · [receptacle_plan_generator.py](../../backend/app/services/generators/receptacle_plan_generator.py) · [pipe_layout_generator.py](../../backend/app/services/generators/pipe_layout_generator.py) |
| CAD, หลักฐานข้ามไฟล์ และการประกอบ ZIP | [cad_truth_gate.py](../../backend/app/services/generators/cad_truth_gate.py) · [exports.py](../../backend/app/services/exports.py) · [package_bundles.py](../../backend/app/services/package_bundles.py) |

หลักฐานใน `scratch/` อยู่กับเครื่องที่รัน Local หากเครื่องอื่นไม่มีไฟล์ ให้ขอชุดหลักฐานตาม SHA หรือออกชุดใหม่ผ่าน UI/API จริงแล้วบันทึกผลใหม่ ตรวจเบื้องต้นจากซอร์สและชุดทดสอบได้ทันที ส่วนสถานะไฟล์หรือวิวที่เปิดไม่ได้ให้เป็น `NEEDS_EVIDENCE` รายละเอียดการสั่งรันและเกณฑ์ตัดสินอยู่ใน [Walkthrough](PHASE28I_PHASE_1_4_WALKTHROUGH_20261212.md)
