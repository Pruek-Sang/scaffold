# RF00 · #126 · ฐานอ้างอิงก่อนรวม MVC และคลังบ้าน

**PASS — เก็บฐานตรวจซ้ำ RF00.01–11 ครบตามขอบเขตข้อ 2.3 ของแผน** · **FAIL — ผลความถูกต้องรวมของแบบและการทดสอบระบบ** · งานก่อสร้างยัง 13/40 ไม่มีการอนุมัติปล่อยแบบ

บันทึก 2026-12-14T17:09:04+07:00 ที่ main `1a9f53b61ab9ca3dd55b01232d8a621c286a5ca4` ร่วมกับไฟล์ค้างชุด C001 ในเครื่อง ใช้เทียบงาน RF01.01–04 เท่านั้น ค่าที่ยังตกและรายการที่ต้องมีหลักฐานเพิ่มคงสถานะเดิมทุกข้อ

[ข้อมูลรายไฟล์และรายเคส](./SCAFFOLD_RF00_BASELINE_RECEIPT_20261214.json) · [แผนและคำสั่งทดสอบหมวด 7](./SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md) · [ตัวตรวจซ้ำ](../../backend/tests/helpers/verify_rf00_baseline.py)

## สถาปัตยกรรมและขอบเขต

Brief → ProjectSpec → DesignRun และ snapshot → calculate_house → civil_v2 และ MEP enrichment → CalcResult, BOQ และ frozen price → โหลดข้อมูลรอบเดิมจากฐาน → House ledger, GeneratorInput, CAD/Excel/PDF/IFC และฉาก Web การเทียบรุ่นใช้ Project, Spec, Run ร่วมกัน ตรวจหน่วยฉากเป็นเมตรและกรอบ DXF เป็นมิลลิเมตร แยกแกน local ออกจาก WCS และไม่แปลงเลขรุ่นที่ขาดให้เป็นหลักฐาน

| ชุด | Project | Spec | Run |
|---|---|---|---|
| T2 | 5f168f8a-c995-49a2-a58e-d1e088739e66 | 6d196acb-538c-48ea-9b4f-b02bb717d82c | 07aa1072-9d4b-44e0-9ff9-f91a49ed607e |
| H13 | 69c93915-ef88-4187-872e-01cf1423b5a1 | 52d9dcff-d40c-45e3-a9c3-f2bdd07e657a | 5fa587a6-8454-4c0c-ba60-e9751ab42889 |

ตรวจสัญญาข้อมูลและการถอดปริมาณของโครงการ ขอบเขตนี้ไม่มีผลรับรองมาตรฐานก่อสร้าง วสท. มยผ. หรือการออกใบอนุญาต ไม่มีการเขียน Production, Neon หรือแก้ไฟล์ W4 ย้อนหลัง

## หลักฐานตามใบงาน

| งาน | ผลอ่านกลับ | ข้อจำกัดและเจ้าของ |
|---|---|---|
| C001 | ก่อนเริ่ม 7 modified + 31 untracked ภายในขอบเขต ไฟล์ตั้งต้นมี SHA-256 และรายการ import ตรวจภาพครบ 12 ภาพ | จำนวนตามแผนเก่า 49 ไม่ใช่สถานะที่ตรวจพบ แยก 2 เอกสารที่มีการแก้ค้างและเก็บ diff เดิม |
| C002 | W4 32 × 2 ไฟล์ และหลักฐานประกอบ 17/17 ตรง SHA-256 ทั้งหมด CalcResult 9 × 2 ตรงกับ DB | H13 rev4 เป็น inline_edit ขาดคู่ข้อความก่อน Spec ให้ RF03 เก็บคู่ใหม่ |
| C003 | T2 DB/Canvas และ manifest 1/1 ส่วน H13 **3/1** ทั้งที่สาม ID ตรงกัน | RF01.07 #127 ตรวจ `exports.py` บรรทัด 1811 ค่าเริ่มต้น 1 เมื่อ JSON ไม่มี version ต้องอิง ProjectSpec ที่ผูกกับ run และไม่เขียนทับของเก่า |
| C004 | เก็บ API 99 operations, fingerprint, สิทธิ์และ UI paths พร้อม session isolation และ owner ZIP 19 ไฟล์, engineer 403, contractor 409 | RF01 คง URL และตรวจสิทธิ์ซ้ำหลังแยก controller |
| C005 | ทดสอบ offline พร้อม spy ภายใต้ข้อจำกัด Tier 3 และ RAG รวม 30 กรณี ตรวจจำนวนการเรียก, error และ timeout | extractor gemini-2.0-flash-lite แต่ config gemini-2.5-flash-lite มี google-generativeai 0.8.6 ไม่มี google-genai ในสภาพแวดล้อมนี้ RF03 ตรวจต่อโดยไม่สลับโมเดล |
| C006 | Brief 10 กลุ่ม 25 ปุ่ม 42 คู่ เทียบ A/B/C, T2 และ H13 เท่าที่มีหลักฐาน | RF03 #129 ดูรายละเอียด IN01–IN08 ใน JSON ทั้งมิติที่ดิน ทิศ ความเย็น EV กำลังแผง รูปแบบและคำถามค้าง |
| C007 | AST 20/20 และผลเต็ม 14/14 เท่ากันหลังละเฉพาะ duration_ms ไม่แก้ input ตรวจจับค่าที่เปลี่ยนได้ | อนุญาตรวมเฉพาะชุด SHA-256 ที่ตรวจแล้ว |
| C008 | snapshot จากฐานอ่านอย่างเดียวตรง 2/2 ผลคูณและการปัดเศษรายบรรทัดไม่พบผลต่าง T2 ราคาที่มี 57 รายการ 406,305.64 บาท ค้าง 21 ส่วน H13 มี 100 รายการ 914,644.60 บาท ค้าง 40 | RF05 #131 ไม่ตีมูลค่ารายการขาดเป็นศูนย์ ไม่ใช่งบพร้อมก่อสร้าง |
| C009 | อ่านกลับ 22 แผ่น รายละเอียดด้านล่าง เทียบ 32 ไฟล์ต่อชุด ตรวจ CRC และสูตรที่มีค่าแคช 660 / 1,243 | ไฟล์ W4 ที่ตรง byte กับ DB เก่า T2 17/32 และ H13 24/32 จึงยังเทียบคนละการส่งออกแทนกันไม่ได้ RF07 #133 ต้องตรวจซ้ำ native CAD และคำนวณ Excel ใหม่ |
| C010 | วัด Web บนเครื่องจริง แยก GPU และ software renderer แสดงตารางด้านล่าง | RF06 #132 ต้องทำ heap profile และวัด Lapin แยก cold/warm เพิ่ม |
| C011 | เปรียบเทียบปกติ 2/2 ตรวจจับเคสผิด 22/22 | ครอบคลุมสัญญาเปรียบเทียบ ไม่ได้แปลว่า runtime ปฏิเสธข้อมูลผิดครบทุกกรณี |

## ผลตรวจและวิธีแก้ตามความรุนแรง

| ระดับ | หมวด | ตำแหน่ง | ข้อผิดพลาด | เกณฑ์ | การแก้และผู้รับผิดชอบ |
|---|---|---|---|---|---|
| Critical | 3D/BOQ | H13 FLR-PLAN-DXF.zip/manifest.json | version 1 ขัดกับฐาน 3 | รุ่นและ ID ต้องตรงกัน | #127 RF01.07 ใช้ version ของแถวที่อ้างและทดสอบกรณีหาย/ขัดกัน |
| Critical | STR/ELE/PLU | ตารางรายแผ่นด้านล่าง | 17 แผ่นตกและ cross-artifact ยังต้องการหลักฐาน | ความครบถ้วนของแหล่งที่มาและ CAD truth | #131 เติมแหล่งข้อมูลที่วิศวกรรับรอง #133 สร้างและตรวจ 32 ไฟล์ของ run เดียวกัน |
| Major | BOQ | C008–C009 | ยังขาดราคาและหลักฐานไฟล์จาก DB เทียบ W4 | ห้ามรวมต่างรุ่นหรือทำให้รายการขาดหาย | #131 และ #133 ตรึง export batch และยืนยันราคาทีละรหัส |
| Major | 3D | C010 | หลังปิด 20 ครั้ง จำนวน listeners ของหน้าเพิ่มจาก 164 เป็น 595 และ heap สูงขึ้น | ยังยืนยัน zero leak ไม่ได้ | #132 แยก listeners ที่คงค้างด้วย heap snapshot และทวน 20 รอบ |
| Major | QA | ROUND และชุดตรวจข้างล่าง | รายการที่ยังไม่ผ่านยังไม่เป็นฐาน parity | แผนข้อ 2.3 | #127 ตรวจ DB roundtrip, #131 ตรวจ geometry/MEP และ #133 ตรวจ readback CAD/เอกสารตาม node ID |
| Major | QA | Cloud Build 98544c22 | L3 visual-tablet หมดเวลา | ตรวจผลทุกขั้นแยกตาม SHA | #134 รัน live gate ใหม่และติดตาม latency |
| Minor | QA | Test typing | MyPy 270 diagnostics ทั้งก่อนและหลังในไฟล์ตรวจ 7 ไฟล์ เพิ่มใหม่ 0 | เปรียบเทียบด้วย shadow-file | #133 แยกแก้ type debt ตามไฟล์ใน JSON |

## ทดสอบบนเครื่องและรายการที่ยังไม่ผ่าน

PostgreSQL 16.15 เฉพาะ 127.0.0.1:55826/scaffold_ci ตรง Alembic 032_exports_run_batch_index ใช้เฉพาะเคส offline ที่ไม่ติด live หรือ post_test นับผลสุดท้ายตาม pytest node ID และเก็บผลรอบก่อนใน JSON

รอบแรกของ ROUND ผ่าน 49/65 หลังปรับตัวอ่านผ่านเพิ่ม 4 เคส แต่ two-floor-solar เปลี่ยนจากผ่านเป็นตก ผลล่าสุด 52/65

**pytest 1491/1504 ผ่าน · 13 ไม่ผ่าน** · Vitest 119/119 · Playwright smoke 6/6 · ตรวจ Ruff ไฟล์ Python ของชุดงานผ่าน · ผลรวมชุดด้านล่างมีส่วนซ้ำกัน

| ชุด | ผ่าน | ไม่ผ่าน |
|---|---:|---:|
| AUTH | 41 | 0 |
| CAD | 541 | 0 |
| CONTRACT | 210 | 0 |
| CORE | 86 | 0 |
| COST | 144 | 0 |
| EXPORT | 14 | 0 |
| IA | 26 | 0 |
| LOCK | 19 | 0 |
| MODEL | 63 | 0 |
| NLP | 131 | 0 |
| ROUND | 52 | 13 |
| SHEET | 31 | 0 |
| STRUCT | 101 | 0 |
| TURN | 92 | 0 |

รอบเริ่มต้นพบ admin.roles ขาดก่อน migration และ session เดิมค้าง จึงเปิด process ใหม่ทวนชุดที่ได้รับผลกระทบ ปรับ mock ของ design_runs ให้ตรงกับการอ่านชุดราคาร่างและ ORM จริง ทวน Vitest ด้วย URL สัมพัทธ์ตามค่าเริ่มต้นของโครงการ

แก้เกณฑ์พิกัดใน test_phase28_mep_dxf_mapper.py ตามแนวทางเข้า −Y หันตะวันออกหมุนตามเข็ม 270° และหันเหนือ 180° ตรวจ viewport กับตำแหน่งใน WCS ส่วน test_phase28i_frontage_frame.py ใช้ปลาย riser สองชั้นของ fixture ที่ตรึง hash อยู่แล้วสร้างข้อมูลทดสอบในหน่วยความจำผ่าน MEP mapper ตรวจ ID และตำแหน่งเดิมพร้อมกรณีท่อขาด 20/20 การอ่านไฟล์ประวัติที่ไม่มี riser_zones โดยตรงยังไม่ใช่การรับรองระบบจริง

แก้ตัวอ่านหลังคาให้ส่ง civil_method_version ที่แนบมากับ snapshot เข้า loader จริง คงการตรวจกรณีข้อมูลขาด ตรวจแนวผนังด้วยเส้นรอบรูปและผนังล้อมปล่องบันไดแยกจากกัน การตรวจ PUMP ใช้ A4 portrait ตรวจ Run UUID เต็มใน subject และ REF ทุกหน้า ตรวจการปัดตามจำนวนตำแหน่งที่พิมพ์จริง 10 แถว ตรวจการจัดวาง และคงการเทียบค่าเต็มก่อนปัด

### สาเหตุและเจ้าของข้อผิดพลาดจาก ROUND

- #127 และ #133 · one-floor-wet-core รอบแรกและ two-floor-solar รอบทวนพบ ledger_hash ของการโหลดซ้ำไม่ตรงกัน รักษา timestamp สองช่องตามสัญญาเดิมแล้ว two-floor-solar ผ่านรอบแรกแล้วตกเมื่อตรวจซ้ำ ต้องแยกลำดับข้อมูลและ hash ต่อส่วนก่อนสรุปว่าเกิดการเขียนทับ
- #131 และ #133 · one-floor-wet-core รอบทวนพบ CAD_TEXT_LAYOUT_OVERFLOW ระหว่าง path_expansion บน E-201 และ two-floor-three-phase ส่งออก E-201 ได้ 400 เพราะยังไม่มีแนวรางที่ว่าง ส่วน C-16 พบ AC_NO_CLEAR_WALL_SPAN_NEEDS_REVIEW ห้ามสร้างตำแหน่งสมมติให้ผ่าน
- #130 และ #131 · utility_access กับ bedroom_access ขัดกับเงื่อนไขการผ่านพื้นที่ส่วนตัว และกรณีช่องจอดรถพบ OPENING_ASSEMBLY_MISSING ตรวจ graph การเข้าถึงกับรูปตัดและรายละเอียดช่องเปิด
- #131 · A–G และ solar installed ยังหา solar_inverter ไม่ครบในรายการที่คิดราคา ตรวจบัญชี pending และพิกัดอินเวอร์เตอร์ที่ต้องใช้ก่อนจับคู่ราคา ห้ามเพิ่มราคาหรือถือว่ารายการที่ยังตรวจไม่ได้มีราคาเป็นศูนย์
- #133 · การอ่าน elevation ของ actual site ทั้งสี่ทิศยังมี wall ID ทาง EAST ไม่ตรง ต้องเทียบ contour ใน DXF กับ inventory แยกจากการหมุน WCS ที่แก้ในชุดทดสอบแล้ว

การรันหลัง migration แบ่ง 88 เคสเป็น CADOTHER 38 เคส, FIXALL 48 เคส และสองเคส CAD ที่ใช้ FEM จาก TAIL ตรวจ collection และผลผ่าน 10 รายการแรกจาก pytest progress กับ stdout ที่ตรงกันก่อนหยุดส่วนที่ซ้ำของ TAIL จาก 10 รายการนี้นับเพียงสองเคสที่ไม่มีในชุดอื่น การวิเคราะห์เสริม SHAREB หยุดด้วย Windows access violation และ SHAREC ไม่ได้ผลครบ จึงไม่นำผลทั้งสองรอบมารับรอง ดูหลักฐานใน tests.incomplete_diagnostics และ tests.pytest.invocations

### รายการทดสอบที่ยังตก

- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28h_api_db_roundtrip_a_to_g`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_complete_source_brief_variation[one-floor-wet-core]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_complete_source_brief_variation[two-floor-solar]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_complete_source_brief_variation[two-floor-three-phase]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_parking_depicted_portal_bound[necessary_vehicle_width]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_site_facade_orientation[east]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_site_facade_orientation[north]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_site_facade_orientation[south]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_site_facade_orientation[west]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_solar_sld_limits[installed]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_real_api_source_design_constraints[bedroom_access]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_real_api_source_design_constraints[utility_access]`
- `tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_two_floor_brief_snapshot_canvas_export`

## CAD จากหลักฐาน W4

T2 ตก 9/10 แผ่น H13 ตก 8/12 แผ่น ผลเฉพาะแผ่นไม่ทดแทนการตรวจทั้งชุด

| แบบ | รหัส | Layout | คะแนน | ผล | เงื่อนไขที่ตก |
|---|---|---|---:|---|---|
| T2 | E1-01 | E-SLD | 92.86 | FAIL | electrical_source_unresolved:panel_layout, unresolved_source_status:needs_data |
| T2 | A2-04 | RCP-F1 | 100.0 | PASS | — |
| T2 | A2-06 | ROOF-PLAN | 85.71 | FAIL | unresolved_source_markers |
| T2 | A2-01 | SITE-PLAN | 92.86 | FAIL | unresolved_entity_source_status |
| T2 | A3-01 | SECTION-A-A | 92.86 | FAIL | unresolved_source_status:needs_data, unresolved_source_markers, unresolved_entity_source_status |
| T2 | A3-02 | SECTION-B-B | 92.86 | FAIL | unresolved_source_status:needs_data, unresolved_source_markers, unresolved_entity_source_status |
| T2 | A4-01 | ELEV-SOUTH | 92.86 | FAIL | unresolved_source_markers, unresolved_entity_source_status |
| T2 | A4-02 | ELEV-NORTH | 85.71 | FAIL | unresolved_source_markers, unresolved_entity_source_status |
| T2 | A4-03 | ELEV-WEST | 92.86 | FAIL | unresolved_source_markers, unresolved_entity_source_status |
| T2 | A4-04 | ELEV-EAST | 92.86 | FAIL | unresolved_source_markers, unresolved_entity_source_status |
| H13 | E1-01 | E-SLD | 92.86 | FAIL | electrical_source_unresolved:service_equipment.main_breaker_type, electrical_source_unresolved:service_equipment.main_breaker_poles, electrical_source_unresolved:panel_basis.module_capacity, electrical_source_unresolved:panel_layout, unresolved_source_status:needs_data, unresolved_entity_source_status |
| H13 | A2-04 | RCP-F1 | 100.0 | PASS | — |
| H13 | S1-01 | SAN-RISER | 100.0 | PASS | — |
| H13 | A2-01 | SITE-PLAN | 100.0 | PASS | — |
| H13 | A3-01 | SECTION-A-A | 92.86 | FAIL | unresolved_source_status:needs_data, unresolved_source_markers, unresolved_entity_source_status |
| H13 | A3-02 | SECTION-B-B | 92.86 | FAIL | unresolved_source_status:needs_data, unresolved_source_markers, unresolved_entity_source_status |
| H13 | A4-01 | ELEV-SOUTH | 92.86 | FAIL | unresolved_source_markers, unresolved_entity_source_status |
| H13 | A4-02 | ELEV-NORTH | 92.86 | FAIL | unresolved_source_markers, unresolved_entity_source_status |
| H13 | A4-03 | ELEV-WEST | 92.86 | FAIL | unresolved_source_status:needs_data, unresolved_source_markers, unresolved_entity_source_status |
| H13 | A4-04 | ELEV-EAST | 92.86 | FAIL | unresolved_source_markers, unresolved_entity_source_status |
| H13 | A2-05 | RCP-F2 | 100.0 | PASS | — |
| H13 | A2-06 | ROOF-PLAN | 85.71 | FAIL | unresolved_source_markers |

## Web และ Lapin

Chrome 158, 1280 × 800, Intel Core i5-8300H, RAM 15.8 GiB ใช้ฉาก W4 และ Viewer จริงบน loopback วัดจาก mount ถึงเฟรมแรก ไม่รวม bundle เริ่มต้นและ API ตัวเลขเป็นมัธยฐาน 5 ครั้งต่อโหมด

| ชุด | อุปกรณ์ | cold / warm (ms) | cold / warm (FPS) | Draw calls |
|---|---|---:|---:|---:|
| T2 | UHD 630 | 290 / 174.2 | 60.131 / 60.085 | 32 |
| T2 | SwiftShader | 245.4 / 178.6 | 19.681 / 19.667 | 32 |
| H13 | UHD 630 | 296.2 / 193.6 | 58.373 / 60.104 | 48 |
| H13 | SwiftShader | 278.5 / 197.9 | 15.48 / 15.474 | 48 |

หลังรอ 1.5 วินาทีและ GC ทั้งสองชุดคืน geometry และ texture เหลือศูนย์ แต่ heap T2 เพิ่มจาก 5,046,656 เป็น 8,648,004 ไบต์ และ H13 จาก 5,498,148 เป็น 9,132,820 ไบต์ สถิติ Lapin 0.1.3015 มาจาก trace W4 เดิม T2 47.142 FPS และ H13 46.560 FPS ห้ามเทียบตรงกับการวัด Web ครั้งนี้

## Cloud Build และการตรวจซ้ำ

[98544c22](https://console.cloud.google.com/cloud-build/builds;region=asia-southeast1/98544c22-05a3-463d-8190-7c2944ae4b27?project=gen-lang-client-0658701327) บน 1a9f53b จบ **FAIL 15/16** ขั้นก่อนปล่อย master-red-ledger 1,061/1,061 หลังปล่อย L1 6/6, L2 52/52, L3 report-source 1/1 และ visual 5/6 ขั้นสรุปเป็นสีแดง Policy 2A คงรุ่น cb-98544c22 ที่ traffic 100% ทั้ง gateway, web-portal และ rag ณ เวลาตรวจ

บันทึก Cloud Run พบ POST design-runs ที่ 146.034 และ 159.192 วินาทีได้ HTTP 201 ในช่วงเดียวกัน เฉพาะรายการเกิน 120 วินาทีอยู่ที่ endpoint นี้ ยังไม่มี trace ยืนยัน request ID ที่ตรงกับ tablet โดยตรง แก้ตัวทดสอบให้รอหลังปุ่มพร้อม รอได้ 180 วินาที แจ้งเมื่อเกิน 120 วินาที คงเพดานรวม 360 วินาทีและห้ามส่งซ้ำ เริ่มฟัง GET canvas-data ก่อนนำทาง ตรวจ TypeScript และ discovery แล้ว ยังต้องยืนยันด้วย live gate ใหม่

- [x] ตรวจไฟล์ด้วย `python src/backend/tests/helpers/verify_rf00_baseline.py` จากรากโครงการพร้อมหลักฐาน W4 และ frozen runs ในเครื่อง
- [x] เก็บ hash ต้นฉบับของ 36 ไฟล์สำหรับ #127 แยกตามกลุ่ม 15 / 1 / 1 / 3 / 16 ห้ามนำเอกสารค้างสองฉบับปนใน commit
- [ ] ทวน node ID ที่ตกด้านบนจนผ่าน ตรวจเวอร์ชันและสิทธิ์ทุกไฟล์ของ run เดียวกัน
- [ ] ตรวจ native CAD, Excel recalc, Lapin และการคืนหน่วยความจำซ้ำก่อนยืนยัน parity ที่ยังขาด
- [ ] ตรวจ Cloud Build และ revision จริงแยกทุก SHA ห้ามอ้างการปล่อยรุ่นจากผลทดสอบในเครื่อง
