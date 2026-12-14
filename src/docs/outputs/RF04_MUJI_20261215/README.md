# RF04 • SC-1F-MUJI • 2026-12-15 ICT

**#130 remains open.** This is an opt-in preliminary design in the existing Brief → ProjectSpec → design run → Canvas Detail workflow. Selecting a gallery image alone does not generate geometry. The default is reference only. Consent applies to one turn. No release for construction.

## ผลร่างปัจจุบัน · เดินหน้าต่อที่ SC-2F-HIP

[ผลอ่านกลับจากไฟล์ที่ส่งออกสองด้าน](din-evidence.json) · [การคำนวณและตำแหน่ง LP-1](LP1_MUJI.md) · [หลักเกณฑ์ที่เจ้าของอนุมัติ](../../../../SCAFFOLD_RF04_MUJI_PRELIMINARY.md)

**PRELIMINARY / NOT FOR CONSTRUCTION — ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง**

- ซ้าย `47275cc5-47e1-4c20-8cf1-0994945c3d28` ขวา `29c86c73-ea88-41b9-a836-7f8024712a1b` ผ่านการอ่านกลับจาก Brief → Design Run → Canvas → ZIP ผล E-SLD 100 ทั้งคู่ เมน 80 A มาจากโหลด 14,856.70 VA / 230 V ผัง DIN ตรงกับ 12 วงจรจริง ขนาดตู้และอุปกรณ์เป็นค่าร่าง
- ใบตรวจเข้มผ่าน 3/10 แผ่นต่อด้าน ได้แก่ SITE-PLAN, RCP-F1 และ E-SLD อีก 7 แผ่นได้ 92.86 และยังไม่ผ่าน เหลือ 11 รหัสต่อด้านในหมวดโครงและน้ำฝนของหลังคา เก็บผลเดิมเพื่อเทียบก่อนและหลัง การตรวจข้อมูลไฟฟ้าครบหกช่องไม่ยืนยันความพร้อมติดตั้ง
- คงผลวัดระดับโรงรถและรอยต่อหลังคาไว้ตรวจหน้างาน ระยะช่องจอดไม่พอยังต้องตอบ 409 ห้ามกลบข้อขัดแย้ง คงทะเบียนก่อสร้าง 13/40
- ขั้นถัดไปให้แยกพื้นที่ HIP รายชั้นและวัดจากรูปหลายเหลี่ยมจริง เป้าภายใน 192 ตร.ม. เกินเพดานเบื้องต้น 170.50 ตร.ม. อยู่ 21.50 ตร.ม. ห้ามนำเป้าไปคิดปริมาณงาน

## ประวัติก่อนใช้ตู้ DIN · ข้อกำหนดล็อก HIP ในบันทึกเก่าถูกแทนที่แล้ว

## รับช่วง #130 หลังตรวจ PDF A7 และขอบเขตผัง

[หลักฐานตรวจ](roof-review.json) เก็บรหัส Run และค่าแฮชสำหรับตรวจกลับ ชุดทดสอบโครงสังเคราะห์และแบบ MUJI ใช้ข้อมูลคนละชุด ห้ามนำผลมารับรองแทนกัน

- ตรวจแบบซ้ายและขวาผ่าน Brief → Design Run → Canvas ที่ขนาดต่ำสุด 10.40 × 10.45 ม. ได้พื้นที่รวม 91.73 ตร.ม. ภายในสุทธิ 61.9775 ตร.ม. ขาดจากเป้า 105 อยู่ 43.0225 ตร.ม. ขนาดสูงสุด 10.50 × 10.50 ม. ภายในสุทธิ 63.21 ตร.ม. ขาด 41.79 ตร.ม. ผังทั้งสองด้านตรงกันเมื่อเทียบภาพสะท้อน 9 หมวด ไม่ขยายกรอบเอง
- เมื่อยืนยันห้องแล้ว การขอสลับด้านทั้งสองทิศถูกปฏิเสธด้วย HTTP 409 และ `NEEDS_ENGINEER_RECONFIRMATION` ตรวจซ้ำแล้วพิกัดจุดขอบห้องและรายการ Spec เดิมยังอยู่ครบ
- A7 ที่ดาวน์โหลดใหม่ทั้งสองด้านมี 1 หน้าต่อแบบ พบจุดลงน้ำ Ø100 มม. 3 จุด และคำเตือนเรื่องโครงกับน้ำฝนครบทั้งสองผืน การจัดตารางกว้างใช้เฉพาะเมื่อมีผลโครงและบรรทัดยาวเกินช่อง พิมพ์คำเตือนที่หน้าแรก คงสเกลและขนาดตัวอักษร
- กรณีทดสอบโครงเดิมที่หัวเสา 3,200 มม. มีระยะเหลือ 34.973 มม. จากที่ต้องการ 150 มม. ยังคงถูกปฏิเสธด้วย HTTP 409 และรายงานส่วนขาด 115.027 มม. กรณีบวกกำหนดหัวเสาทดสอบ 3,000 มม. แยกชัดเจน ไม่แก้ความสูงจริงในโครงการหรือเงื่อนไขระยะ

| หลักฐานที่ยังขาด | ขั้นต่อไป |
|---|---|
| E-SLD | ตรวจโปรไฟล์ LP-1 ที่มีหลักฐานเข้ากับผลคำนวณ 64.59 A และเมนที่ซอฟต์แวร์เลือก 80 A ระบุชนิดและจำนวนขั้วเมน พิกัดบัส จำนวนช่องและโมดูล และผัง C-01 ถึง C-12 ค่า 50 A คงเป็นตัวอย่าง |
| ROOF-PLAN, รูปตัด 2 และรูปด้าน 4 | ผูกข้อมูลโครง จุดรองรับ และผลคำนวณเข้ากับ geometry_sha256 ของแต่ละผืน R1 กับ R2-CARPORT พร้อมหลักฐานฝน ความจุ เส้นทาง ระดับ จุดรับน้ำ และทางล้นรายผืน ตรวจแยกซ้ายและขวา |
| ใบรับผล #130 | ตรวจ CAD ซ้ำจากร่างใหม่เมื่อมีต้นทางครบ เปิด HIP เมื่อ MUJI ผ่านจริง แล้วตรวจ Full พร้อมใบรับผลก่อนปิดงาน |

ผลทดสอบในเครื่องของรอบนี้ โครง 53/53 ระบายน้ำและวิเคราะห์ 171/171 สเกลและเวกเตอร์ 10/10 A7 จาก API 2/2 Fast Backend 285/285 ผ่าน Ruff และ MyPy 380 ไฟล์ รอบก่อน `82a1307d` ผ่าน CircleCI ทั้งสองสาขา 5/5 + 5/5

## ผลรูปตัดและทางน้ำจากรอบ section ทั้งสองด้าน

[หลักฐานเทียบสองด้าน](section-pair.json) จับคู่ Run, Spec, Canvas และ SHA-256 ของ ZIP ที่ดาวน์โหลดจริง การกลับซ้ายขวาตรงกัน 9 หมวด ตรวจเสา 10 ต้น ช่องเปิด 20 จุด และที่จอดสุทธิ 3.00 × 5.50 ม. ในผัง ไม่รับรองระยะสูงใต้คาน

- ประตู 10 และหน้าต่างเลื่อน 6 ชุดใช้ค่าร่างที่อนุมัติ ช่องวงกลม 1 และช่องโล่ง 3 แยกออก รหัส ARCH_SECTION_OPENING_ASSEMBLY_SOURCE_GAP หายไปทั้งสองด้าน เหลือ 17 รหัสต่อด้านจากเดิม 18
- ราง จุดลง และแนวไหลอย่างละ 3 ต่อด้าน ได้ 5/5 ด้านการแสดงผล ยังไม่มีผลคำนวณน้ำฝนและโครงที่ใช้กับผืนนี้ได้
- ผ่าน SITE-PLAN กับ RCP-F1 รวม 2/10 ต่อด้าน อีก 8 แผ่นติดการยืนยันต้นทาง E-SLD ติดเมน รูปตัดและรูปด้านติดหลังคา ROOF-PLAN ติดโครงและน้ำฝน คงคำเตือนจริงและล็อก HIP
- planArc 544/544 รวม Brief API 56 ข้อ Fast 285/285, Vitest 246/246, Chromium 16/16, ส่งออกใหม่ 2/2 ผ่าน Ruff และ MyPy 380 ไฟล์ ผ่านเฉพาะชุดที่ระบุ ยังไม่ได้ใบรับผล Full ของ #130

## สถานะหลังใช้ค่าร่าง • 15 ธันวาคม 2569

อ่าน [ข้อกำหนดที่รากโครงการ](../../../../SCAFFOLD_RF04_MUJI_PRELIMINARY.md) และ [ใบตรวจหลังใช้ค่ากลาง](preliminary-checks.json) ก่อนใช้ผลเดิมด้านล่าง

| หัวข้อตรวจ | จอดซ้ายและจอดขวา |
|---|---|
| Canvas 2D | พื้นที่สุทธิภายใน 63.21 ตร.ม. ขาดจาก 105 ตร.ม. อยู่ 41.79 ตร.ม. ตรวจ run, spec, floor, room และ polygon ก่อนแสดงผล |
| E-201 | ส่งออก FLR-PLAN-DXF และเปิด ZIP ได้ทั้งคู่หลังแก้ลำดับค้นหาเส้นกำกับและดัชนีตรวจเส้นขนาน คงข้อจำกัด 64 วินาทีและการตรวจการชนเดิม |
| ถนนและฝ้า | SITE-PLAN และ RCP-F1 ผ่านใบตรวจในเครื่อง พื้น +0.50 ม. ใต้ฝ้า +3.30 ม. ตั้งเป้าระยะ 2.80 ม. บนพื้นอ้างอิงเดียวกันทั้ง 10 พื้นที่ ระดับจอด +0.15 ม. ยังเป็นค่าเป้าหมายแยก ไม่ได้สร้างพื้นต่างระดับ |
| ช่องเปิด | ผูกรหัส D01 × 1, D02 × 7, D03 × 2, ALU × 7 กับ ID จริง แยกช่องผ่านรถ 3 ช่องออกจากรายการซื้อ |
| LP-1 | คง 12 วงจร RCBO 30 mA โปรไฟล์ 50 A ใช้เทียบเท่านั้น ผลคำนวณ 64.59 A เลือก 80 A จึงยังไม่ผูกผังช่องติดตั้งกับวงจร |
| BOQ | 87 แถวต่อรอบ มีราคา 50 รอราคา 37 ค่ากลางแยกจากยอดจ่ายจริง |
| ประตูตรวจที่ยังไม่ผ่าน | E-SLD, ROOF-PLAN, รูปตัด A-A และ B-B, รูปด้านทั้ง 4 ทิศ รวม 8 จาก 10 แผ่นต่อด้าน ยังมี 18 รหัสช่องว่างต่อด้าน |

ผล truth ผ่านเฉพาะความตรงกับข้อมูลต้นทาง การตรวจรูปแบบจริง AutoCAD และผู้ตรวจแบบยังขาดหลักฐาน คง #130 เปิดและล็อก HIP ห้ามเปิดใช้ Cloud Build, Live หรือเปลี่ยนสถานะก่อสร้าง

- [แปลนจอดซ้าย](canvas-left.png) และ [จอดขวา](canvas-right.png) จาก Canvas หลังแก้ตำแหน่งป้าย ก่อนเพิ่มระดับและวัสดุร่าง
- [ผลก่อนค่ากลาง](muji-checks.json) · [รายการหลักฐานเฉพาะงานที่ยังต้องยืนยัน](MUJI_INPUTS.md)

## ราคาตรวจทานเชิงชายรายหลังคา

| หลังคา | ความยาวที่ตัวแก้รูปทรงวัด (ม.) | อัตรา ARCH-FASCIA-8 (บาท/ม.) | จำนวนเงินร่าง (บาท) |
|---|---:|---:|---:|
| R1 | 41.151105 | 165 | 6,789.93 |
| R2-CARPORT | 19.876930 | 165 | 3,279.69 |

ทั้งสองด้านให้ความยาวตรงกันที่ทศนิยม 6 ตำแหน่ง คำนวณจากความยาวเต็มก่อนปัดเศษ ราคานี้ใช้ตรวจทานรายผืน ยังไม่ได้ตัดขอบติดผนังและตรวจแนวซ้อนระหว่างหลังคา ห้ามรวมเป็นยอดจัดซื้อหรือบวกซ้ำกับรายการเดิม รหัส FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW จึงยังเปิดอยู่

## ตรวจพื้นที่หน้าตู้ LP-1 และ BOQ หลังปรับตำแหน่ง

ระบบเดิมตรวจเฉพาะจุดยึดตู้บนผนัง แต่พื้นที่ทำงานซ้อนวงเปิดประตูในโถง ในร่าง MUJI ใหม่จึงตรวจรูปตู้และพื้นที่ทำงานทุกตำแหน่งก่อนเลือก ตรวจเสาและขอบห้องด้วยกติกาเดิม หากไม่พบตำแหน่งที่ผ่าน ยังคงคำเตือนและส่งให้ทบทวน

| จอดรถ | พื้นที่ซ้อนเดิม (ตร.ม.) | ตำแหน่งใหม่ X, Y (ม.) | พื้นที่ซ้อนใหม่ (ตร.ม.) | ยอดทดสอบก่อน (บาท) | ยอดทดสอบหลัง (บาท) |
|---|---:|---|---:|---:|---:|
| ซ้าย | 0.096202 | 5.54, 4.24 | 0 | 168,691.47 | 171,234.17 |
| ขวา | 0.388479 | 8.96, 4.24 | 0 | 168,343.66 | 171,396.62 |

ตรวจวงเปิด 10 บานต่อแบบ ระยะห่างที่สั้นที่สุดในผังจากวงเปิดถึงขอบตู้หรือพื้นที่ทำงาน 356.87 มม. ตำแหน่งห้องรับแขกทั้งสองผ่านการตรวจผังของตู้ตัวอย่างเท่านั้น คง installation_verified = false ต้องตรวจขนาดและระยะทำงานใหม่เมื่อได้รุ่นที่รองรับโหลดจริง

ตรวจ [รายการสายและท่อพร้อมผลพื้นที่หน้าตู้](lp1-placement.json) และ [ผลอ่านกลับรอบใหม่](preliminary-checks.json) ยอดจากฐานทดสอบเฉพาะ 50 รายการต่อด้าน ตรวจปริมาณคูณราคาครบทุกรายการ ส่วนต่างซ้ายลบขวาเดิม 347.81 บาท หลังปรับ -162.45 บาท จากสายไฟ -128.25 บาท และท่อร้อยสาย -34.20 บาท คู่ที่ต่างกันคือ C-12 วงจรปั๊มน้ำ เส้นทางคำนวณจากข้อมูลอุปกรณ์บนที่ดินด้วย design_run_site_equipment_manhattan จอดซ้าย 9.97 ม. จอดขวา 12.56 ม. ปริมาณสาย 32.90 และ 41.45 ม. ปริมาณท่อ 10.97 และ 13.82 ม. ตามลำดับ ยังขาดราคาอีก 37 รายการ ห้ามใช้ยอดทดสอบเป็นงบก่อสร้าง

## Regression evidence for 758f4bc6

- The MUJI selection and coordination suites passed 94 cases, including the original obstructed hallway as a negative control. Both new API exports and ZIP integrity checks passed. Ruff and MyPy passed.
- Local Fast passed 284 backend tests, 246 Vitest tests and 16 Chromium checks. CircleCI on the earlier 6cec6a36 was green in both workflows. Check the new tip by SHA before the next push.
- Before the placement change, the interrupted producer checks passed on stable input. The CAD pair suite passed 3/3 and the drainage suite passed 2/2. The seven other framing failures below remain open. Full closeout has not been run.

## Regression evidence for 428b52da

- Loopback PostgreSQL 16 database scaffold_ci. Isolated Fast 284/284, Vitest 246/246, Chromium 16/16. Brief API 55/55, routing 377/377, downloaded API ZIPs 2/2. Counts overlap. Ruff and MyPy (380 source files) passed. Canvas multi-module tests and lint preceded the draft defaults.
- The earlier arc9 run spanned changes to the export producer. 1,100 passed, nine failed and two errored. Four results had producer fingerprint changes. Check cadRepeat.xml before interpreting them. Seven existing non-MUJI framing integration cases failed actual column clearance. At one support the surface was 3234.973 mm above datum and the support 3200 mm. A 100 mm analytic member plus 50 mm clearance cannot fit. A temporary isolated 3000 mm support calibration reached the PDF line check, which failed. No altered support geometry or relaxed assertions are included.
- Local receipts are under scratch/rf04-1215. Keep this as progress only. The Full closeout, HIP and construction verification are outstanding.

## Historical records before the drawing fixes

### Reproduction

Use the catalog v1.0.1 MUJI reference, 16 × 22 m lot, 88 sq.wah, south frontage, one floor, two bedrooms, two bathrooms, four occupants, one car and preliminary mode. Accept measured preliminary area and select left or right parking. The test fixture specifies a THB 3 million budget. The supported pilot footprint is deliberately narrow. Bounds come from the trial layout and room spans, not a code minimum.

The source run for the following takeoff is `afae8679-d968-4ad7-a29b-672ef7828d74` from isolated local `scaffold_ci`. The initial net area screening ceiling of 93.75 m² is not a measured area. The catalog target of 105.0 m² exceeds the measured interior of 63.21 m² by 41.79 m². Gross measured footprint is 93.075 m². Categories in m² follow the persisted wall, room and opening polygons.

| Category | m² |
| --- | ---: |
| void | 0.0 |
| walls | 8.9475 |
| stairs | 0.0 |
| carport | 17.7975 |
| terrace | 0.0 |
| interior | 63.21 |
| courtyard | 0.0 |
| thresholds | 3.12 |

## Visual evidence

[Original hand](muji-left.png) and [mirrored cutaway](muji-right-cut.png) show the existing Viewer3D rendered offline from the corresponding test geometry. These component fixtures have distinct run IDs from the API takeoff. No live services were exercised. The circular glazing uses a square rough opening with infill. The images do not establish the detailed opening, roof drainage or structural design.

## Price coverage

The calculated run has 77 measured rows and 50 priced rows with a subtotal of THB 168,691.47. The subtotal excludes all rows below. Do not treat it as the whole-house price. These 27 pending rates belong only to this local price book. They have no relationship to the 40 construction checks.

| Discipline | Evidence ID | Catalog code | Quantity | Unit |
| --- | --- | --- | ---: | --- |
| electrical | `boq.electrical.branch_breaker.013` | `REQUIREMENT-C-01-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.014` | `REQUIREMENT-C-02-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.015` | `REQUIREMENT-C-03-1P-10A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.016` | `REQUIREMENT-C-04-1P-10A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.017` | `REQUIREMENT-C-05-1P-10A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.018` | `REQUIREMENT-C-06-1P-10A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.019` | `REQUIREMENT-C-07-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.020` | `REQUIREMENT-C-08-1P-16A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.022` | `REQUIREMENT-C-09-1P-16A` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.024` | `REQUIREMENT-C-10-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.air_conditioner.025` | `ELEC-AC-UNIT` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.026` | `REQUIREMENT-C-11-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.air_conditioner.027` | `ELEC-AC-UNIT` | 1.0 | each |
| electrical | `boq.electrical.branch_breaker.028` | `REQUIREMENT-C-12-1P-6A` | 1.0 | each |
| electrical | `boq.electrical.pump.029` | `ELEC-WATER-PUMP` | 1.0 | each |
| door_window | `boq.door_window.door.037` | `REQUIREMENT-WET-DOOR-D03` | 2.0 | each |
| civil | `boq.civil_v2.concrete.footing` | `CIV-STRUCTURAL-CONCRETE-240-CYLINDER` | 5.851 | m3 |
| civil | `boq.civil_v2.concrete.column` | `CIV-STRUCTURAL-CONCRETE-240-CYLINDER` | 1.12 | m3 |
| civil | `boq.civil_v2.concrete.grade_beam` | `CIV-STRUCTURAL-CONCRETE-240-CYLINDER` | 5.0975 | m3 |
| civil | `boq.civil_v2.concrete.suspended_slab` | `CIV-STRUCTURAL-CONCRETE-240-CYLINDER` | 10.6076 | m3 |
| civil | `boq.civil_v2.concrete.slab_on_ground` | `CIV-STRUCTURAL-CONCRETE-240-CYLINDER` | 2.871 | m3 |
| civil | `boq.civil_v2.rebar.SD40.12` | `CIV-REBAR-SD40-DB12` | 1403.87 | kg |
| civil | `boq.civil_v2.rebar.SR24.9` | `CIV-REBAR-SR24-RB9` | 471.62 | kg |
| civil | `boq.civil_v2.rebar.SD40.16` | `CIV-REBAR-SD40-DB16` | 321.43 | kg |
| civil | `boq.civil_v2.rebar.SD40.20` | `CIV-REBAR-SD40-DB20` | 47.53 | kg |
| civil | `boq.civil_v2.rebar.SD40.25` | `CIV-REBAR-SD40-DB25` | 95.49 | kg |
| civil | `boq.civil_v2.formwork.grade_beam` | `CIV-GRADE-BEAM-FORM-FACE-AND-LABOR` | 50.975 | m2 |

## Verification and next checks

- The API tests cover both hands, verify geometry IDs and version on Canvas, compare quantity evidence with priced rows and pending rate counts, and recompute the price extensions and subtotal. The ORM tests exercise two successive flips and reject changes to confirmed geometry. Ten support and footing pairs retain identity.
- Local checks before this push included CAT/ARC/SITE/STRUCT/STEP and Brief (418 passed), Fast backend (272 passed), final paired API cases (2 passed), paired materialization cases with warnings as errors (2 passed), Vitest (243 passed), Chromium smoke (16 passed), Ruff, targeted MyPy, ESLint, Prettier, TypeScript and build. Suites overlap. Do not add their totals.
- The larger exploratory run `scratch/rf04-1215/arc9.xml` started on earlier sources and reported failures in its progress stream. Inspect its completed report separately. No full regression receipt or ticket closure is claimed.
- Keep HIP gated until the MUJI plan, drawing and section checks are complete. The HIP 192 m² target and 170.50 m² screening limit need a separate measured ledger. Review drainage, roof edges, four elevations, cross sections, final CAD exports and both CI workflows. Keep the original baseline failures visible.

## Follow-up • 00:55 ICT

- CircleCI on `ff8c09f6` failed the backend checks on both branches. Job 109 reported eight MyPy errors in the room updates and roof solver annotations. After the fix the repository CI commands passed locally (Ruff, MyPy on all 379 app sources), along with Fast 272/272 and the two mirror tests with warnings as errors.
- The test API returned complete circulation in both plans. The local DXF export check for `FLR-PLAN-DXF` failed on both hands. Sheet E-201 reported `CAD_TEXT_LAYOUT_OVERFLOW` after its 64 s search limit. The left case exhausted candidate conflict search and the right case path expansion. This is inconclusive placement. Do not bypass the drawing gate.
- A separate legacy roof geometry check failed on both current sources and the eight original backend modules read from `377c19e7`. At the test support the recorded roof surface was 3234.973 mm and column top 3200 mm. The analytical fixture requested 100 mm section depth and 50 mm clearance. Keep the clearance check intact. Fixture values are not site ratings.
- Keep HIP, all drawing acceptance and ticket closure gated. See the working-tree CHECKPOINT and STATE for the latest local test inventory.
