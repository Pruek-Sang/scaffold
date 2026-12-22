# SCAFFOLD · Handoff สำหรับผู้ทบทวนแผน Refactor

## MUJI + HIP · ปิดงานซอฟต์แวร์เบื้องต้นครบ 6 ใบ · 2026-12-22 ICT

**ปิดเพิ่ม #154, #153, #150, #152 และ #158** รวม #151 ที่ปิดก่อนหน้า ครบ 6/6 ในคิวนี้ [PR #164](https://github.com/Pruek-Sang/scaffold/pull/164) รวมเข้า main แล้ว [Full + ROUND 50887852382](https://github.com/Pruek-Sang/scaffold/actions/runs/50887852382) attempt 1 ที่ [b768876f](https://github.com/Pruek-Sang/scaffold/commit/b768876f687fa7fbfe7a5db0c7f6f308adae5337) ผ่าน Fast 589, Full 2,146, ROUND 45 ครบสี่กลุ่ม ไม่พบ regression ใหม่

**PRELIMINARY / NOT FOR CONSTRUCTION** ปิดเฉพาะซอฟต์แวร์สำหรับแบบเบื้องต้น ผลตรวจเข้มยัง HOLD ทั้งราคาโครงการ แหล่งอ้างอิงงานหลังคา พิกัดรับน้ำและการอนุมัติแบบ ดู [หลักฐานแยกใบ](https://github.com/Pruek-Sang/scaffold/blob/main/src/docs/outputs/ACTIVE_RELAY_BOARD.md#pr157) ยังไม่มีการรับรองโดยวิศวกรหรืออนุมัติก่อสร้าง เริ่มงานที่ main โค้ด 8bc099d8 ปล่อยแล้ว Live 64 ผ่าน เทียบระบบจริงยังไม่ผ่าน ตรวจฐานข้อมูลก่อนทำซ้ำ ดู[ผล Deploy และการตรวจจริง](https://github.com/Pruek-Sang/scaffold/blob/main/src/docs/outputs/ACTIVE_RELAY_BOARD.md#live164)

### ขอบเขตที่ตรวจและข้อจำกัด

| ใบงาน | ผลตรวจจากรุ่นเดียวกัน | ข้อจำกัดสำหรับนำไปใช้ |
|---|---|---|
| [#151](https://github.com/Pruek-Sang/scaffold/issues/151) | ฐานรวม 3 กรณี ตรวจไว้ใน [ใบผลก่อนหน้า](https://github.com/Pruek-Sang/scaffold/blob/main/scratch/ci/receipts/151.json) | ดินสมมติ 80 kPa ต้องสำรวจ |
| [#154](https://github.com/Pruek-Sang/scaffold/issues/154) · [ใบผล](https://github.com/Pruek-Sang/scaffold/blob/main/scratch/ci/receipts/154.json) | HIP 6 ชุด ฝ้าหลัก 2,700 มม. ครบ 30 ห้อง ระยะลอดรถต่ำสุด 2,600 มม. บันได 2,650 มม. คิดผิวข้างและหน้าตัดปลายท่อเอียงก่อนปัดเศษ | รถไม่มีระยะเผื่อ ต้องทวนระดับพื้นสำเร็จ ทางลาด และอุปกรณ์จริง แนวเผื่อด้านข้างท่อยังเป็นรูปสี่เหลี่ยม |
| [#153](https://github.com/Pruek-Sang/scaffold/issues/153) · [ใบผล](https://github.com/Pruek-Sang/scaffold/blob/main/scratch/ci/receipts/153.json) | ท่อ 438 แนว 2,172 จุด XYZ ตรวจ 8,208 คู่แนว และ 125,844 คู่ช่วง ไม่พบการชนในขอบเขต PUMP-CALC หน้า 2 แสดง Waste 1:50 และ Soil 1:100 ครบ 12 ชุด | ตรวจกราฟปั๊มกับสภาพจริงและระดับปลายทาง จุดสุขภัณฑ์ 132 จุดเป็นตำแหน่งเบื้องต้น ห้ามใช้เจาะ |
| [#150](https://github.com/Pruek-Sang/scaffold/issues/150) · [ใบผล](https://github.com/Pruek-Sang/scaffold/blob/main/scratch/ci/receipts/150.json) | เทียบพิกัด RCBO 198 วงจรกับ SLD, LOAD-SCHEDULE และ BOQ-ELEC ผูกอุปกรณ์ Scene/IFC 390 จุด ตรวจแสง 186 เขต ตู้ HIP 40 A ปฏิเสธผังเดิมเมื่อเปลี่ยนเป็น 50 หรือ 63 A | ตำแหน่งติดตั้งและค่าความสว่างจริงรอทวน ข้อมูลแสงบางส่วนใช้มุมกระจายแสง |
| [#152](https://github.com/Pruek-Sang/scaffold/issues/152) · [ใบผล](https://github.com/Pruek-Sang/scaffold/blob/main/scratch/ci/receipts/152.json) | BOQ 60 ไฟล์ มีงบประมาณสำหรับรายการรอราคา 600 แถว ยอดรวม VAT ตรงกัน 12/12 ชุด ส่วนต่าง 0.00 บาท | ราคาสมุด 780 แถวยังเป็น PROVISIONAL และ BOQ-CONC เป็น PRICE_PENDING 12 ชุด ห้ามใช้เป็นราคาผูกพัน |
| [#158](https://github.com/Pruek-Sang/scaffold/issues/158) · [ใบผล](https://github.com/Pruek-Sang/scaffold/blob/main/scratch/ci/receipts/158.json) | 4 ประวัติ × 3 รุ่น ภาพ 210 ภาพตรง Run ตรวจหน้าต่างกลมและช่องหลังโรงรถ MUJI ทั้งสองฝั่ง เทียบจุดรับน้ำ 54 จุดกับ A6 และ Scene | จุดรับน้ำ UNRATED 54 จุด แบบตรวจแหล่งที่มาไม่ผ่าน 84 จาก 132 แผ่นในชุดตรวจ เก็บข้อจำกัดไว้ครบ |

### ข้อมูลที่ต้องทวนก่อนนำไปใช้

- **#154 และ #153** สมมติดิน 80 kPa เมื่อไม่มีผลสำรวจ ใช้ระดับถนน ทางลาดและฐานปั๊มจำลอง ที่ H 20 ม. ปั๊ม HIP ใช้ Q 71.166 ลิตร/นาที และ H(Q) 40.742 ม. ส่วน MUJI ใช้ Q 62.459 ลิตร/นาที และ H(Q) 20.787 ม. เผื่อระยะติดตั้ง ข้องอ ที่แขวนและปลายท่อก่อนตัดสินหน้างาน
- **#150** ตรวจสวิตช์ชานพัก HIP 12 ตำแหน่ง ห่างแกนผนัง 85 มม. สมมติแป้น 120 × 120 × 20 มม. ปั๊ม MUJI C-12 ใช้ RCBO 6 A กับโหลด 4.8 A ส่วน HIP C-21 ใช้ 10 A แสง 312 โคมมี IES 72 โคม อีก 240 โคมใช้มุมกระจายแสงโดยประมาณ
- **#152** รวม 12 รุ่น มี 780 แถวสมุดราคาที่เลือกกับ 2,916 แถวงบเพิ่ม รวม 3,696 แถว โดย 600 แถวที่รอราคานับอยู่ในงบเพิ่มแล้ว ห้ามบวกซ้ำ
- **#158** สมมติฝน 150 มม./ชม. ไม่มีพิกัดรับน้ำยืนยัน 54 จุด ผลรายแผ่นไม่ผ่าน 84 แผ่น แบ่งเป็นรูปด้าน 48 ผังหลังคา 12 รูปตัด 24 ซึ่งรวม 6 แผ่นที่ขาดข้อมูลประสานบันไดด้วย ภาพตกแต่งใช้ดูรูปลักษณ์เท่านั้น ใช้ Scene และ IFC ตรวจพิกัด

### งบประมาณเบื้องต้นรวม VAT ต่อแบบ (บาท)

| แบบ | V1 | V2 สลับห้อง | V3 คืนผัง |
|---|---:|---:|---:|
| MUJI ซ้าย | 1,119,058.99 | 1,118,447.54 | 1,119,058.99 |
| MUJI ขวา | 1,117,871.39 | 1,117,361.96 | 1,117,871.39 |
| HIP ซ้าย | 2,147,130.85 | 2,147,130.85 | 2,147,130.85 |
| HIP ขวา | 2,145,740.72 | 2,145,740.72 | 2,145,740.72 |

เทียบ BOQ-ARCH แผ่นงบประมาณทั้งหลัง D1, BOQ-CONC แผ่นงบเพิ่มงานโครงสร้าง D4 และ OWNER-SUMMARY หน้า 3 ต่อ Run ห้ามรวมยอดข้ามรุ่นหรือบวกราคาเผื่อซ้ำ ผนังอิฐฉาบหนา 150 มม. ใช้ปริมาตรสุทธิหาร 0.15 ม. เทียบอัตราเบื้องต้นภาคกลาง 848 บาท/ตร.ม. หน้า 2 ของรายงานแยกกำลังปั๊มที่จุดออกแบบจาก P1 max ของรุ่นที่ใช้ประมาณการหน้า 5 หน้า 6 แสดงสิ่งที่ยังต้องยืนยัน

### หลักฐานสำหรับเปิดดู

- เปรียบเทียบ [12 คู่จาก push และ Full บน main](S:/SCAFFOLD-Tools/PR164_AGY_CLAUDE_20261222/CLOSEOUT/PUSH_VS_FULL.csv) แต่ละรอบสร้าง Run แยกกันจากซอร์สเดียวกัน ค่าที่เทียบตรงกันทั้งงบ VAT จำนวนผนัง ชั้น คู่ท่อ จุดรับน้ำ และสถานะผลลัพธ์รายรายการ

- [push 50877604854](https://github.com/Pruek-Sang/scaffold/actions/runs/50877604854) ที่ 871443c2a4e733f823ebac1ffd1a986ef7141c2a และ [PR 50877612232](https://github.com/Pruek-Sang/scaffold/actions/runs/50877612232) ที่ merge ref a22df58353bcf99a0b8a5d90abf11ac2a39e85d9 จากนั้น [main 50887830456](https://github.com/Pruek-Sang/scaffold/actions/runs/50887830456) และ Full ใช้ tree `7813fc9537ad200ea2ea1795306f320e7bb3ab9b` ชุดเดียวกับ merge ref
- [RED เอกสาร 50871212430](https://github.com/Pruek-Sang/scaffold/actions/runs/50871212430) และ [GREEN เอกสาร 50872038791](https://github.com/Pruek-Sang/scaffold/actions/runs/50872038791) เฉพาะ backend จับข้อความกำลังปั๊มเดิมได้ [RED ท่อ 50876792118](https://github.com/Pruek-Sang/scaffold/actions/runs/50876792118) จับผิด 35 จาก 40 กรณี อีก 5 ผ่านตามเดิม รอบรวมผ่าน 40/40 รวมการตรวจค่า 1:0 และท่อเฉียดแนวดิ่ง
- source_sha256 `b12b912e49c75a6925a85598c1bb23b805356cef6f45ac500cdb7559b0f68363` ผลในใบรับแยกทั้งห้าใบครอบคลุมซอฟต์แวร์ ดู [ดัชนีหลักฐานส่วนตัว](https://github.com/Pruek-Sang/scaffold-evidence/blob/main/ARCHIVE.md), [ตารางหลักฐาน](S:/SCAFFOLD-Tools/PR157_CODEX_20261221_a46e6a42/50887852382/REVIEW.md) และ [ผลดิบแยกตาม Run](S:/SCAFFOLD-Tools/PR157_CODEX_20261221_a46e6a42/50887852382/strict-findings.csv)
- การตรวจเข้มยังมี BOQ-CONC 12 ชุด, drainage 12 ชุด, DRAWINGS 8 ชุด และ promotion/GATE_INCOMPLETE 8 ชุด สาเหตุเกี่ยวกับการยืนยันราคา ข้อมูลรับน้ำ แหล่งอ้างอิงหลังคาและการเลื่อนสถานะแบบ ห้ามลบตัวเตือนหรือใช้ผลซอฟต์แวร์อนุมัติติดตั้ง

## ประวัติบน main · 2026-12-21 ICT · #159, #162, #163

[PR #159](https://github.com/Pruek-Sang/scaffold/pull/159) merged into main at [cfa55bcb](https://github.com/Pruek-Sang/scaffold/commit/cfa55bcbdd397676929a0530bcacb2519dcd02ee). [Push](https://github.com/Pruek-Sang/scaffold/actions/runs/50788030999) and [PR](https://github.com/Pruek-Sang/scaffold/actions/runs/50788040905) each passed 1,651/1,651 with no skips. PRELIMINARY / NOT FOR CONSTRUCTION. No deploy, Live or probe. [PR #162](https://github.com/Pruek-Sang/scaffold/pull/162) แก้การตรวจตารางรับน้ำ 2 เคสหลัง [Full รอบแรก](https://github.com/Pruek-Sang/scaffold/actions/runs/50796208172) พบข้อผิดพลาด [Full + ROUND บน main](https://github.com/Pruek-Sang/scaffold/actions/runs/50808625654) ที่ `cd4ddf96` ผ่าน Full 2,105/2,105, ROUND 45/45 และ Fast 589/589 ทั้ง 4 กลุ่ม ตรวจใบผลกับ GitHub และแฮชแหล่งโค้ดแล้ว ไม่มีการ deploy, Live หรือ probe

**#151 ปิดแล้ว · อีก 5 ใบยังเปิด** [PR #163](https://github.com/Pruek-Sang/scaffold/pull/163) รวมเข้า main ที่ [79a26549](https://github.com/Pruek-Sang/scaffold/commit/79a26549532aeceb41a23f63d8413cd65ae36dd6) ทั้ง [push](https://github.com/Pruek-Sang/scaffold/actions/runs/50826066039) และ [PR](https://github.com/Pruek-Sang/scaffold/actions/runs/50826076651) ผ่าน 1,651/1,651 ต่อรอบ รอบ [Full + ROUND](https://github.com/Pruek-Sang/scaffold/actions/runs/50838990259) attempt 1 ผ่าน Full 2,105/2,105, ROUND 45/45 และ Fast 589/589

**ผลตรวจเข้มเดิมของ #163 · HOLD ด้านเอกสารและข้อมูลโครงการ** ราคาโครงการ BOQ-CONC ยังขาดใน 12 ชุด แม้งบเบื้องต้นมีตัวเลขครบ บ่อปลายทาง 54 จุดรวมรุ่นซ้ำยังไม่มีพิกัดรับน้ำ แยกเป็น HIP 36 จุด และ MUJI 18 จุด รายงานการเลื่อนรุ่นพบ DRAWINGS ใน 8 ชุด V2/V3 เมื่อตรวจรายแผ่นรวม V1 พบแหล่งอ้างอิงไม่ครบ 7 แผ่นต่อชุด รวม 84 จาก 132 แผ่น ไม่มีการออกใบปิดงานใหม่ งด deploy, Live และ probe

### หลักฐานจาก main รุ่นล่าสุด

รหัสโค้ด `79a26549532aeceb41a23f63d8413cd65ae36dd6` · tree `e66cde4826ae8f82c0c977fa6919ed9ae3cf3a47` · source_sha256 `178a46bbb4ba203972c9a1df5696540bc74dbe8855f953c22dd34a3b73b290b6` ตรวจใบผลกับ GitHub แล้ว ผลตามกลุ่ม 0–3 จาก regression-full.xml เท่ากับ 436, 479, 522, 668 และ regression-round.xml เท่ากับ 6, 20, 9, 10 ไม่มีเคสข้าม

ตรวจรายแผ่นจาก proofs/drawing_sheet_scorecards.json ในชุดเอกสารของแต่ละ Run โดยอ่านเฉพาะรายงานที่ระบบส่งออก คงนโยบายงดทดสอบ DXF รูปด้าน 4 ทิศและรูปตัดทั้งสองมีช่องว่างเรื่องหลังคา แผนผังหลังคาขาดหลักฐานทั้งระบบระบายน้ำและโครงสร้าง รูปตัด B–B ของ HIP อีก 6 รุ่นมี SECTION_STAIR_COORDINATION_GAP อยู่บนแผ่นเดิม ระยะเหนือศีรษะ 2,650 มม. ใน headroom ครอบคลุมรูปทรงที่บันทึกไว้ ยังไม่รวมงานระบบ ชุดราวและจุดยึดหลังคา

### งบจาก #163 เท่านั้น · 50838990259

| แบบ | รุ่นตั้งต้น V1 (บาท) | สลับห้อง V2 (บาท) | คืนผัง V3 (บาท) | ผลต่าง V1 จาก cd4ddf96 (บาท) |
|---|---:|---:|---:|---:|
| MUJI ซ้าย | 1,063,432.97 | 1,062,821.52 | 1,063,432.97 | −1,926.52 |
| MUJI ขวา | 1,062,245.37 | 1,061,735.93 | 1,062,245.37 | −1,926.52 |
| HIP ซ้าย | 2,029,762.69 | 2,029,762.69 | 2,029,762.69 | −5,347.06 |
| HIP ขวา | 2,028,370.18 | 2,028,370.18 | 2,028,370.18 | −5,301.79 |

งบเบื้องต้นรวม VAT ต่อแบบ เทียบ BOQ-ARCH D1 และ OWNER-SUMMARY หน้า 3 ห้ามใช้เรียกเก็บหรือรวมสามรุ่นเป็นสามหลัง ค่าเผื่ออ้างอิง 600 แถวประกอบด้วยราคากลาง 582 แถว ปั๊มที่ต่างสเปกกับรายการเดิม 12 แถว และรอยต่อหัวผนังที่ขาดในแค็ตตาล็อก 6 แถว

รายการที่ตรวจใหม่ใน #163 มีท่อฝน PVC 108 แนวราคา คิดความยาวรวม 44.206 ม. ต่อ HIP และ 13.262 ม. ต่อ MUJI ตรวจท่อฝน HIP 144 ช่วงจากรัศมีวงกลม IFC เทียบ Scene และทางรถ ระยะพ้นขอบทางรถของสวิตช์และเต้ารับ 24 จุดเท่ากับ 5 มม. ตามสมมติฐาน ตรวจขนาดโคมตามสเปกและตัวเลขแสงใน E3 รุ่น DN065C ใช้ IES 72 ดวง รุ่น WT045C ใช้การประมาณสองแนว 72 ดวง และ Sofia ใช้การประมาณจากมุมลำแสง 168 ดวง ระยะน้ำเข้าในตารางสุขภัณฑ์ 30 จุดตรงรุ่นที่ระบุ

**ตำแหน่งหลักฐาน** ในแต่ละกลุ่ม ci-1-fast-0 ถึง ci-1-fast-3 เปิด matrix/fast/หมายเลขกลุ่ม แล้วใช้ไฟล์ consistency, budget, scope, branches, illuminance และเอกสาร document ของรุ่นเดียวกัน ตรวจชื่อเคส test_room_swap_recalculates_the_house_and_swaps_back ใน regression-fast.xml ใน #163 ใช้ vehicle, headroom และ rain เพิ่มเติมสำหรับ HIP ส่วน #164 ตรวจ rain ทั้ง HIP และ MUJI ใช้ผลรับรวมจาก viewer-1/ticket-acceptance.json ตรวจจุดที่ยังขาดเสมอ

### ตรวจค่าวัสดุ RCBO เพิ่มเติม

[บัญชีราคา ABB ประเทศไทย 2026 rev002 หน้า 4/21 หรือหน้า PDF 124](https://library.e.abb.com/public/c867c1c35e764015b32cfa10fd7c2f74/9AKK108472A0505_th_D_02122025%20All%20product%20pricelist%202026%20rev002.pdf#page=124) เทียบเฉพาะ 6, 10 และ 16 A ที่ 6 kA 30 mA พบราคาต่อชิ้น 3,345 บาทสำหรับ DSE201 Type AC 1P และ 5,150 บาทสำหรับ DS201 Type AC 1P+N เฉพาะค่าวัสดุ เทียบกับค่าเผื่อเดิม 1,900 บาทต่อชิ้น คงสถานะ REFERENCE_ONLY แม้จำนวนช่องจะพอ เพราะข้อมูลวงจรยังไม่ระบุการตัดนิวทรัลและประเภทกระแสรั่วที่ตรวจจับ การเลือกคนละรุ่นต้องตรวจเข้ากับตู้และสมุดราคาอีกครั้ง ห้ามบวกซ้ำใน BOQ หรือใช้แทนสเปกที่ออกแบบแล้ว

SHA256 บัญชีอ้างอิง `06fcd8d9ff35384c7c45164c1d8bae28d1517e84182a141bdc46ad006f42b4c7` เทียบแถวค่าวัสดุตาม SKU เท่านั้น ไม่อนุมาน VAT หรือส่วนลด

### สิ่งที่พบจากการเปิดไฟล์รอบ cd4ddf96 และแก้ใน [PR #163](https://github.com/Pruek-Sang/scaffold/pull/163)

- **#154 และ #150** ระยะใต้คานถึงพื้น 2,600 มม. ไม่ยืนยันระยะจากสวิตช์และเต้ารับ ที่พิกัดเดิมมี R-C-07-5, R-C-07-6, SW-C-01-4 และ SW-C-02-4 อยู่ในทางรถทุกชุด HIP จึงตรวจกรอบสวิตช์และเต้ารับขนาดเผื่อ 120 × 120 มม. ยื่นจากผนัง 20 มม. ก่อนเลือกตำแหน่งแล้ววัดซ้ำจาก Scene ตรวจชิ้นงานล้ำเพียง 1 มม. ทั้งสองด้านด้วย ขนาดนี้เป็นสมมติฐานของอุปกรณ์ฝังผนัง ยังไม่รวมปลั๊กขณะเสียบสาย
- **#150** สำหรับ [Philips DN065C G4 LED12/840](https://www.signify.com/en-gb/prof/indoor-luminaires/downlights/philips-ledinaire-slimdownlight/929003251632_EU/product) ใช้[ตาราง IES ของผู้ผลิต](https://www.docs.signify.com/assets/IES/DN065C-G4-LED12-840-12W-6-D175-IES.ies) ทุก 5 องศาจากแนวดิ่งถึงแนวราบ เก็บแหล่งและ SHA-256 ของไฟล์ แยกเครื่องหมาย IES กับการประมาณด้วยมุมลำแสงตามรายอุปกรณ์ใน distribution_by_circuit ตรวจค่าที่ 0°, 42.5° และ 45° พร้อมกรณีข้อมูลเสีย
- **#153** แบบโถหน้า 121 ระบุระดับน้ำเข้า 180 มม. แทนค่าเดิม 200 มม. จุดน้ำเข้าเยื้องด้านข้าง 180 มม. และระยะจากผิวผนังถึงแกนท่อโสโครก 305 มม. สองระยะหลังยังไม่มีผนังติดตั้งที่ยืนยันได้จึงเก็บเป็นข้อมูลอ้างอิงเท่านั้น ห้ามนำจุดศูนย์กลางสัญลักษณ์ไปออกระยะเจาะ TOTO L710CDX2 ระบุขนาดอ่าง ข้อมูลตำแหน่งรูยึดไม่ครบ
- **#152** [สพฐ. ปี 2570 หน้า 54](https://pattani2.go.th/web/download/1465/1794987528.pdf#page=58) C2016 สำหรับถังบำบัดไม่อัดอากาศ 2,000 ลิตร ค่าวัสดุ 10,890 และแรง 2,400 บาท รวม VAT แล้ว ไม่รวมฐานรองรับ แทน C2015 คูณ 1.25 เดิม 11,862.50 บาท ส่วน 1,500 ลิตรใช้ตัวเทียบใหญ่กว่า 1,600 ลิตรและระบุชัด แยกราคานี้จากถังเก็บน้ำประปา
- **#152 และ #158** ตรวจท่อฝนรายเส้นจาก outlet_links ผ่าน next_run_id จนถึง receiver_ref ตรวจความจุและขนาดตรงสูตรก่อนเลือกอัตราจากตารางท่อเดิม รอบ cd4ddf96 ใช้ B1113 สเตนเลส 3 นิ้วกับท่อ PVC 100 มม. ทั้ง 108 แถว ตรวจความยาวรวมต่อชุด HIP 44.206 ม. MUJI 13.262 ม. ข้อมูลขนาดไม่ตรง วงปิด หรือไม่มีท่อถัดไป ต้องปฏิเสธราคา ข้อต่อและตัวยึดท่อฝนยังไม่ใช่รายการสั่งซื้อ
- **CI** [รอบ PR ติดตั้งเบราว์เซอร์ไม่สำเร็จ](https://github.com/Pruek-Sang/scaffold/actions/runs/50816922474/job/156829596103) เครื่องทดสอบได้รับ 403 จากแหล่งแพ็กเกจภายนอก ใช้ Playwright ที่ล็อกในโครงการและเปิด Chromium ตรวจหน้าเว็บเมื่อใช้ไลบรารีที่มีบนเครื่องเดิม คงการตรวจลายเซ็นและเงื่อนไขผ่านเทสต์เดิม

- **#153 และ #154** [รอบ c9295a86](https://github.com/Pruek-Sang/scaffold/actions/runs/50821586579) ออก E3 ครบ HIP 6 รุ่น และ A6 แสดงอัตราน้ำที่ต้องรับ 6 จุดต่อหน้าครบ 72 ตำแหน่ง ขณะเดียวกัน Workbook ขาดมิติสุขภัณฑ์ทั้งหกรุ่นเพราะขั้นบันทึก placement เก็บ ID โดยไม่เก็บข้อมูลมิติ และ IFC ท่อฝน 144 ช่วงใช้เส้นผ่านศูนย์กลางตามชื่อ 100 มม. แทนภายนอก 114 มม. แก้ที่แหล่งบันทึกและตัวประกอบ Scene ตรวจย้อนไปถึง IFCCIRCLEPROFILEDEF และ replay ทางรถอีกครั้ง
- **#150** [Signify 911401735842](https://www.signify.com/en-ph/prof/indoor-luminaires/wall-mounted/philips-essential-smartbright-bulkhead/911401735842_EU/product) กระจายแสง 100° × 120° โดย 120° เป็นมุมแหล่งกำเนิด ใช้ค่าเฉลี่ยต่ำกว่าจากการวางแนวทั้งห้อง 0° และ 90° เป็นการจำลอง ยังไม่มีผลตรวจแสงหน้างาน
- **#152** แผ่นงบเพิ่มงานโครงสร้าง D1 เท่ากับ D2 รายการวัดที่ยังขาดราคาโครงการ บวก D3 แบบหล่อเพิ่มเติม D4 แสดงยอดทั้งหลังรวม VAT ที่คิดครั้งเดียว ตรวจรหัสปริมาณคอลัมน์ M และค่า H เทียบแผ่นงบประมาณทั้งหลังใน BOQ-ARCH แยกราคาโครงการที่เจ้าของเลือกจากค่าเผื่ออย่างชัดเจน

### รายละเอียดการตรวจและจุดที่ต้องแยกผล

- #154 ตรวจระดับจากผิวสำเร็จทั้ง 6 ชุด HIP ทางรถจำลองถึงท่อและตัวโคม ค่าต่ำสุดก่อนปัด 2,600 มม. เท่ากับเกณฑ์ที่คาน B2-03/B2-04 ตัดข้อมูลเส้นทางและลดท่อเหลือ 2,599 หรือ 2,599.999 มม. ต้องตรวจพบตาม test_vehicle_clearance_uses_full_width_ramp_and_unrounded_pipe_invert. ทวนระดับบันไดและฝ้าจาก A6 หน้า 1–2 และ E3 หน้า 3 แยกแผ่นหลัก 168 แนวลด 54 แผ่นตั้ง 90 จาก 162 finish_id รวม 12 ชุดใน IFC. ขอบเขตที่มีข้อมูลคือระดับพื้นสมมติ อุปกรณ์ติดผิวและเขตเผื่ออุปกรณ์ท่อ 300 มม. ต้องใช้ขนาดติดตั้งจริงก่อนรับทางรถหน้างาน
- #153 [โถ 2531SC-WT-0](https://www.homepro.co.th/p/1098571?lang=th) ใช้ความยาวตัวโถ 740 มม. และเผื่อหลัง 20 มม. ตาม [แบบผู้ผลิต หน้า 62](https://prod-rebuild-assets.americanstandard-apac.com/th/American-Standard_Total-Bathroom-Collections_Catalogue_Vol.8_2023.pdf#page=62). [อ่าง L710CDX2](https://www.homepro.co.th/p/1172128) ขนาด 500 × 450 มม. ตาม [ภาพมิติ](https://www.majestic-home.com/images/catalog_images/l710cdx2.pdf#page=1) อยู่ในกรอบ 600 × 450 มม. ตรวจ FIXTURE-SCHEDULE, PIPE-LAYOUT และ BOQ-SAN. จุดตั้ง 132 แห่งยังเป็นจุดอ้างอิงสำหรับประสานงาน ตรวจข้อต่อ 1,374 ชิ้นและตำแหน่งแขวน 1,821 จุด. PUMP-CALC หน้า 1–2 ระบุ ESYBOX 1,400 W และ MINI3 850 W
- #150 BOQ-ELEC แยกเส้นทางยาวสุด ท่อ และตัวนำ วงจร HIP C-13 ซ้าย 14.1075 ม. ขวา 17.3975 ม. ตรวจความสูงอุปกรณ์ 390 ตำแหน่งด้วย IFC เทียบ Scene ประกอบด้วยโคม 312 แอร์ 36 เครื่องทำน้ำอุ่น 30 ปั๊ม 12. ระดับตั้งต้นเหนือแอร์ 150 มม. เครื่องทำน้ำอุ่น 1.60 ม. ฐานปั๊มสมมติเสมอพื้น ใช้แกน +Y เป็นทิศเหนือในผัง. แสงใช้ไฟล์ IES 72 ดวงและประมาณจากมุมลำแสงอีก 240 ดวง ยังไม่มีผลวัดหน้างาน
- #152 แยกค่าอ้างอิงใน ปร.4 J–M ออกจากยอดราคาโครงการ E–I. ยอดงบประมาณเบื้องต้น D1 หน้า งบประมาณทั้งหลัง ตรงกับ OWNER-SUMMARY หน้า 3 และคำนวณ VAT ครั้งเดียว. 600 แถวที่ยังไม่มีราคาโครงการมีงบเผื่อครบ ได้แก่ RCBO 198 ฝ้าและฝ้าภายนอก 162 คอนกรีต 66 เหล็ก 48 ฉาบสี 36 แอร์ 30 มุง 18 แบบหล่อ 12 ประตู 12 ปั๊ม 12 รอยต่อ 6. มี 972 จาก 3,696 แถวรวมรุ่นซ้ำที่ใช้สมมติฐานราคาก่อน VAT
- #158 ใช้ ticket-acceptance.json ร่วมกับไฟล์จริงของทั้ง 12 ชุด ตรวจ V1 → V2 → V3 เสมอ. หน้าที่ยังค้างคือรูปด้าน 4 ทิศ ROOF-PLAN และ SECTION-A-A/B-B. HIP แต่ละรุ่นมีบ่อ RAIN-PIT-R1-F1 ถึง F6 ที่ยังไม่มีค่ารับน้ำปลายทางจริง ห้ามนำอัตราไหลที่ต้องการไปกรอกแทนพิกัด. งดนำผลทดสอบรวมไปอ้างเป็นการลงนามวิศวกรรม

### เส้นทางแก้ไขที่ตรวจย้อนหลังได้

[PR #159](https://github.com/Pruek-Sang/scaffold/pull/159) และ [PR #162](https://github.com/Pruek-Sang/scaffold/pull/162) ผ่านทั้ง push และ pull_request รอบละ 1,651/1,651. [Full ครั้งแรก](https://github.com/Pruek-Sang/scaffold/actions/runs/50796208172) ล้มใน test_hydraulic_evidence_separates_missing_sources_from_capacity_shortfalls และ test_actual_new_run_proposes_and_downloads_source_bound_framing[physical_drainage]. เพิ่มการตรวจ receiver_schedule ทั้งท่อร่วมและท่อแยก โดยคงเกณฑ์น้ำล้นและแหล่งที่ขาดเดิมไว้ทั้งหมด. ไม่เปลี่ยนโปรแกรมใน #162. ข้อมูล #151 และประวัติที่เก่ากว่าด้านล่างใช้สืบย้อนเท่านั้น

## #151 · DONE · GitHub Actions on main · 2026-12-21 ICT

[PR #157](https://github.com/Pruek-Sang/scaffold/pull/157), [Full corrections #160](https://github.com/Pruek-Sang/scaffold/pull/160) and [nine Full inventory entries #161](https://github.com/Pruek-Sang/scaffold/pull/161) merged. [Full + ROUND](https://github.com/Pruek-Sang/scaffold/actions/runs/50685672324) attempt 1 at `98103d385e8ac7fe73b788801024aebfc5832d08` covered four groups. Full 2,095/2,095, ROUND 45/45, Fast 587/587. See `scratch/ci/receipts/151.json` and `src/docs/outputs/ACTIVE_RELAY_BOARD.md`. Verified 3 combined footing outputs and 12 MUJI/HIP cases. Assumed gross soil bearing 80 kPa where unspecified. PRELIMINARY / NOT FOR CONSTRUCTION. No site, engineer, production or Live approval.

Next work continues in [draft #159](https://github.com/Pruek-Sang/scaffold/pull/159) for #154 and #153, then #150, #152 and #158. Owner authorised one combined merge after the outstanding work is complete. No deployment or Live. Older queue entries below are historical.

## BLOCKED · RF05 #131 C038 + #138 · 2026-12-17 22:41 ICT

[Active evidence and remaining gates](ACTIVE_RELAY_BOARD.md#rf05-handoff) · [Full 7/7](https://app.circleci.com/workflow/98041729-a460-46aa-a140-2d7fee196c20) on main `81aaef7d`. Imported #131 software receipt. Fast 325, Full 2059, ROUND 45, Vitest 201, Chromium 16 and isolated gateway 92 passed. Reviewed 16 matched backend views on four controls and four drafts. HIP draft soil, vent and supply endpoints align in plan. VENT-10 and other XYZ checks lack Z. Keep selected envelopes. Resolve HIP head details, load path, site soil, roof reactions and drainage. Verify actual pipe levels, wall penetrations, ODs and clearances including VENT-10. Review all calibrated views and four project Runs by ID. Finish C038-C046 and #138 gates. No deployment. Keep 9/15 tickets and 37/61 original tasks.

### History · RF05 before push · 2026-12-17 19:54 ICT

[Local walkthrough](RF05_C038_LOCAL_WALKTHROUGH_20261217.md) · [Active board](ACTIVE_RELAY_BOARD.md#rf05-handoff) · [owner_handoff.local_checkpoint](ACTIVE_RELAY_BOARD.json)

Source `f80f8f1e..a69411e7` on main, local commits only. Four archived Runs show 46/74 beam weights inconsistent with final section dimensions. Review the 8 three-bar sections separately. Check wall support and footing reactions, price the pilot frames before owner selection and keep four new Runs apart from the originals. Neither the revised code nor the 515 XY pairs have a new verification result. No push, sync, Live or deploy. CircleCI only after authorization. Counts stay at 9/15 and 37/61.

## RF04 #130 · C032 IN PROGRESS · 2026-12-14 23:16 ICT

RF03 #129 ปิดแล้วที่ 16f3a3cf · CircleCI main 10/10 + codex 5/5 · ยืนยันจาก GitHub ตาม workflow จริง ดู src/docs/outputs/SCAFFOLD_RF03_01_08_20261214.md · 6/12 Tickets · 31/61 ใบงานย่อย · ประเด็น ROUND เดิม 11 เคสคงอยู่และแฮช two-floor-solar ผิดครั้งแรก ผ่านเมื่อทวน 2 ครั้ง เก็บให้ #133 ตรวจซ้ำ

CI แยกต่างหาก 0168b72f · Push ปกติผ่านงานแยกจากระบบจริง 5/5 ทั้งสองสาขา ไม่พบ CD หรือ On-Production ที่ SHA นี้ · ใช้ run_onprod_livetest หรือ deploy_production เฉพาะคำสั่งต่อรอบบน main · ห้ามเปิด Google Cloud Build, Scheduler หรือเปลี่ยนบริการจริงเอง

main ในเครื่องมี C032a 8214fb1e · Gap #5 แสดงเป้าเฉพาะภายในกับเพดานก่อนหักผนังในหน้าทวนร่าง MUJI 105 เทียบ 93.75 ตร.ม. และ HIP 192 เทียบ 170.50 ตร.ม. เมื่อเปิดระเบียงเต็มเหนือโรงรถ ไม่แก้เป้า ไม่ขยายกรอบ ไม่คิดราคา · CAT 8/8, ARC + SITE + CONFIG 280/280, Vitest CV + BriefChat + API 74/74, ตรวจ API แบบออฟไลน์ 12 ภาพและไม่เลือกภาพ, Chromium 2/2, Ruff, MyPy 3, ESLint, Prettier, TypeScript และ build ผ่าน หยุด PostgreSQL 55826 แล้ว

ถัดไปอ่าน RF04.01 ใน SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md และ SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md ต่อที่ brief_materialization.py ตรวจ polygon จริงของห้อง ผนัง ที่จอด บันได ระเบียง คอร์ต ช่องโล่ง และ adjacency ก่อนเปิดใช้ตัวสร้างเฉพาะ SC · ห้ามตีความการเลือกภาพเป็นการยืนยันสร้างบ้าน · ยังไม่ปิด C032 หรือ #130 · เหลือ PILOT รวม mirror และ roundtrip ต้องทดสอบส่วนที่ถูกแก้อีกครั้งหลังสร้างผัง เก็บ diff เดิมสองไฟล์ไว้แยกต่างหาก

## RF02 · #128 · DONE 4/4 · 2026-12-14 20:45 ICT

ปิด C020–C023 บน main รวม 5/12 Tickets และ 23/61 ใบงานย่อย เหลือ 7 Tickets และ 38 ใบงานย่อย ถัดไป #129 RF03.01 (C024) ตกลงสัญญาข้อมูล SC ถึง Spec และตรวจรหัสกับรุ่นที่เซิร์ฟเวอร์ก่อนใช้ ห้ามส่งรหัสให้ LLM คง payload เดิมเมื่อข้าม

ตรวจที่ src/docs/outputs/SCAFFOLD_RF02_01_04_20261214.md และ /houses บน Canvas เดิม เลือกได้ 12 ภาพ จัดเก็บเฉพาะภาพแนวคิดในแท็บตามบัญชีกับโปรเจกต์ คง /catalog, Brief และ Night CAD เดิม ผลในเครื่อง CAT + LOCK 256/256, UI + BRIEF 108/108, Chromium 14/14, VISUAL 6/6 และ Gallery ต่อ API ในเครื่อง 6 มุมมอง ตรวจ CircleCI ตาม SHA ที่ส่งจริง ห้ามสั่งรันซ้ำหรือเปิด Google Cloud Build ฐานทดสอบ 55826 ปิดแล้ว

คงปัญหาเดิม 11 เคสที่ #130 / #131 / #133 งานซอฟต์แวร์และตัวอย่าง 40/40 เสร็จแล้ว ทะเบียนก่อสร้าง 13/40 ยังแยกต่างหาก ห้ามใช้แบบตัวอย่างยื่นอนุญาตหรือก่อสร้าง

## Handoff · Canvas Detail · 40/40 DONE · ถัดไป #128 RF02.01 · 2026-12-14 20:06 ICT

> **CI สำหรับผู้รับช่วง · ใช้ [CircleCI ของ Pruek-Sang/scaffold](https://app.circleci.com/pipelines/github/Pruek-Sang/scaffold) เป็นหลัก** ทดสอบส่วนที่แก้ในเครื่องก่อน push แล้วตรวจผลตาม SHA หากมี workflow ของ SHA เดิมกำลังทำงานอยู่ ให้ติดตามผลก่อนสั่งซ้ำ
>
> พัก Google Cloud Build เพื่อควบคุมค่าใช้จ่ายจนกว่าจะมีคำสั่งเปิดอีกครั้ง ห้ามเปิด trigger หรือตารางเวลาเดิม ห้ามส่ง Google Build เองหรือใช้เป็นระบบสำรองเมื่อ CircleCI ล้มเหลว ให้ตรวจ log และแก้ในเครื่องก่อน คงบริการ Cloud Run และฐานข้อมูลที่ใช้งานอยู่
>
> สถานะที่ตรวจ 14 ธ.ค. 2026 เวลา 20:04 ICT ปิด trigger 5/5 รายการ งานประเมิน RAG ตามเวลาอยู่ที่ PAUSED ไม่มี Build รันหรือรอคิว ตรวจ [workflow ของ b2bfb037](https://app.circleci.com/workflow/c38b436f-4a79-4497-9ba0-7b7ffe1046ef) ก่อนเริ่มงาน ผล Google Cloud Build 16/16 ด้านล่างเป็นประวัติของ 7e3824a8 เท่านั้น

- ซอฟต์แวร์และแบบตัวอย่างปิดครบ 40/40 ค้าง 0 ข้อ (13 เดิม + 27 ที่ปิดแล้ว) งาน Relay 15/15 และงานภาพ 7/7 ปิดแล้ว ห้ามเปิด 27 ข้อซ้ำ ยอด 13/40 ใช้ติดตามหลักฐานอนุมัติก่อสร้างเท่านั้น แบบตัวอย่างใช้ทบทวนและแก้ไข
- ใช้ D:/Linux_Work/SCAFFOLD_canvas_detail บน main เดิม ตรวจ git status และอ่าน AGENTS.md กับ src/docs/outputs/ACTIVE_RELAY_BOARD.md และ .json ก่อนทำงาน ห้ามสร้างโครงการ สาขา หรือ worktree ซ้ำ
- Refactor ปิด #124–127 รวม 4/12 tickets และ RF00–RF01 รวม 19/61 ใบงานย่อย เหลือ 8 tickets และ 42 ใบงานย่อย #127 จบ 8/8 ที่ 7e3824a8 ห้ามทำซ้ำ
- ที่ 7e3824a8 ผล Cloud Build ebba7ab7-95e4-4845-9117-65026bde60d1 ผ่าน 16/16 และ live 65/65 รวม L3 visual 6/6 เมื่อ 14 ธ.ค. 2026 เวลา 19:43 ICT ผลนี้แทนสถานะรอผลของรุ่นดังกล่าว
- ผลในเครื่องจาก RF01 ผ่าน pytest 983/994, CAD 586/586, Vitest 179/179, smoke 6/6 ข้อผิดเดิม 11 เคสอยู่ใน #130/#131/#133 ตาม SCAFFOLD_RF01_05_08_20261214.md เก็บ W4 เดิม PostgreSQL 55826 ปิดแล้ว
- หลัง RF01 มีการปรับ CI/CD ที่ 616f4670 และ 70edd105 ชุด CI/CD แบบออฟไลน์ผ่าน 30/30 ที่ 70edd105 ต่อมามี 80cda17b แก้ไวยากรณ์ CircleCI ตรวจ HEAD ก่อนเริ่มเสมอ แยกผล Cloud ตาม SHA
- เริ่ม #128 RF02.01 ตาม SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md เพิ่มทางเลือก /houses ใน AppRoutes.tsx และ ProjectPickerPage.tsx ใช้ WorkspaceShell.tsx กับ public/archetypes/v1/manifest.json ที่มี 12 ภาพ ข้ามไป Brief ได้ คง /catalog และ Night CAD การเปิดดูหรือย้อนกลับต้องไม่สร้าง Project ทดสอบ UI + SMOKE + GALLERY ในเครื่องก่อน push
- อัปเดต CHECKPOINT.md และ .planning/STATE.md ทุกประมาณ 15 นาทีระหว่างพัฒนา แยก diff ประวัติเดิมของ PHASE28I_ISSUE_REGISTER และ PHASE28I_T2_HANDOFF ออกจากงานใหม่

### ประวัติรอบก่อนหน้า · ใช้สถานะด้านบนเป็นหลัก

## RF01 #127 · 4/8 · next RF01.05 · 2026-12-14 17:11 ICT

[x] RF01.01–04 · MVC, ST03, EL02, Brief and House Catalog V1 (12 JPEGs) on main. See src/docs/outputs/SCAFFOLD_RF01_01_04_20261214.md. [ ] RF01.05–08 still open. Keep legacy URLs, rights, formulas and history. H13 QA02 remains 3 vs 1. Construction 13/40. No deployment.


## RF00 #126 · DONE · 2026-12-14 17:09 ICT

RF00 #126 [x] DONE · verified baseline on 1a9f53b · pytest 1491/1504, Vitest 119/119, smoke 6/6, 22/22 negative controls. CAD 17/22 FAIL, H13 3 vs 1, construction 13/40. Cloud 98544c22 FAIL (L3 visual-tablet). See src/docs/outputs/SCAFFOLD_RF00_BASELINE_RECEIPT_20261214.md. Next #127 RF01.01–04 in 5 commits (15 / ST03 / EL02 / 3 / 16). Local PostgreSQL 55826 stopped. No deployment.


## 14 ธ.ค. 2569 เวลา 13.53 น. ICT · PLAN_READY · ขอแผนก่อนเริ่ม RF00

**ขอบเขตรอบนี้** วิเคราะห์แผนทั้งระบบกับโค้ดจริง แล้วเสนอแผนลงมือให้เจ้าของงานพิจารณา หยุดเมื่อส่งแผน ยังไม่เริ่ม RF00 ไม่แก้ Runtime ไม่สร้าง Issue ไม่ Commit, Push หรือ Deploy

**พื้นที่งาน** ใช้ `D:/Linux_Work/SCAFFOLD_canvas_detail` บน `main` เท่านั้น ตรวจล่าสุด HEAD `a7b931d` มีไฟล์แก้ 12 ไฟล์ และไฟล์ใหม่ 36 ไฟล์ในขอบเขตที่ตรวจ ไม่มีไฟล์ staged งาน MVC และคลังบ้านอยู่ในเครื่อง การอ่านเฉพาะ GitHub จะตกหล่น ให้อ่าน diff และไฟล์ใหม่ด้วย ตรวจใหม่ด้วย `git status -sb -uno`, `git log -1 --oneline`, `git diff --stat` และ `git ls-files --others --exclude-standard -- SCAFFOLD_HOUSE_3D_V1_REPORT.md src/backend/app src/backend/tests/unit src/frontend/src src/frontend/public/archetypes src/docs/outputs` ห้ามดึงทับ รีเซ็ต stage เหมา สร้างสาขา worktree หรือโครงการซ้ำ

### อ่านตามลำดับ แล้วหยุดที่ขอบเขตนี้

เลขบรรทัดอ้างฉบับ 14 ธ.ค. 2569 หากมีการเลื่อนให้ยึดหัวข้อ

| ลำดับ | ไฟล์และช่วงบรรทัด | ใช้ตอบเรื่องใด |
|---|---|---|
| 1 | [AGENTS.md](../../../AGENTS.md) 1–12 จากนั้น [บอร์ด JSON](ACTIVE_RELAY_BOARD.json) 1–106 และ [บอร์ด Markdown](ACTIVE_RELAY_BOARD.md) 1–54 | กติกา สถานะงาน และงานเก่าที่ห้ามทำซ้ำ |
| 2 | [W4-01](PHASE28I_W4_01_WALKTHROUGH_20261214.md) 1–21 และ 75–91, Handoff นี้ถึงบรรทัด 37, [Checkpoint](../../../scratch/p14-audit-1212/resume1212/CHECKPOINT.md) และ [STATE](../../../.planning/STATE.md) เฉพาะ 1–31 | แยกผลเก่าจากแผนใหม่ ไม่ต้องไล่ประวัติทั้งไฟล์ |
| 3 | [รายงานหลักที่ Root](../../../SCAFFOLD_HOUSE_3D_V1_REPORT.md) 1–61, 62–113, 114–219 และ 220–275 จนจบ | ประสบการณ์ผู้ใช้ → RF00–08 และเกณฑ์ถอยกลับ → ผังและ 3D → รายละเอียด 48 ข้อ อ่านครบทั้งสี่ช่วง |
| 4 | [Master Spec](SCAFFOLD_ARCHETYPE_3D_MEP_UI_MASTER_SPEC.md) 1–57, 58–138, 139–196 และ 197–225 | เป้าหมาย A–D รวมโครงสร้าง MEP ฉาก การ์ดภาษาไทย และ UI |
| 5 | [MVC Audit](SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md) 1–52 และ 161–224 ดู 53–160 เมื่อต้องย้อนที่มาข้อพบ | สาขา สูตร วิธีเทียบ Regression และข้อจำกัดหลักฐาน |
| 6 | [คลังบ้าน](SCAFFOLD_ORIGINAL_HOUSE_CATALOG_V1.md) 1–87 และ [แผนรายหลัง](SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md) 1–99 | ดูรหัส SC จาก [registry](../../backend/app/assets/archetypes/catalog_v1.json) กับ [manifest](../../frontend/public/archetypes/v1/manifest.json) ใช้ ARC เก่าเป็นประวัติเท่านั้น |

### ปิดอะไรไปแล้ว

- [x] ทะเบียนซอฟต์แวร์และตัวอย่าง 40/40, Relay 15/15 และข้อพบจากภาพเดิม 7/7 ปิดตามหลักฐานเดิม ไม่บวกสามยอดเข้าด้วยกัน PRELIMINARY ดาวน์โหลดได้เพื่อดูและแก้ต่อ ห้ามยื่นขออนุญาตหรือก่อสร้าง หลักฐานลงนามก่อสร้าง 13/40 แยกจากการปิดซอฟต์แวร์
- [x] MVC เฉพาะส่วนคำนวณและ Brief ทำแล้วในเครื่อง ผลเดิม AST 20/20 เทียบผล 14/14 Backend 590 และ Frontend 48 ผ่าน ยังไม่ครอบคลุม CAD เต็มชุด DB จริงหรือ Cloud รอบนี้
- [x] รับภาพแนวคิด 12/12 ดัชนี 1.0.1 ตรงกัน ตัวตรวจผ่าน 7/7 และ Ruff/MyPy ผ่าน งานนี้ยังไม่มีโมเดลรายหลัง เป้าเกินเต็มกรอบ 2 แบบ เกินเพิ่มเมื่อหักจอด 5 แบบ อีก 5 แบบต้องวัดจากผัง
- [x] มีแผนใหญ่และทะเบียนตรวจ 48 รายการ แบ่ง P0 25, P1 22, P2 1 รวมทั้งความเสี่ยงและชุดทดสอบที่แก้แล้ว เช่น ST03 และ EL02 ห้ามตีความเป็นบั๊กเปิด 48 ข้อหรือปิดแล้วทั้งหมด
- [ ] RF00–RF08 ยังไม่เริ่มทั้ง 9 ชุด READY_FOR_2D_PILOT หมายถึงมีข้อมูลพอสำหรับ RF04 เท่านั้น คู่แรก SC-1F-MUJI แล้ว SC-2F-HIP

### งานที่ให้ผู้รับช่วงส่งกลับ

1. เทียบแผนกับโค้ดจริง เริ่มที่ App.tsx, BriefChat, useBriefConversation, briefMappingAdapter, CanvasPage, Viewer3D, DocumentsPage, scaffoldApi แล้วตามถึง archetype_catalog, brief_materialization, design_runs, calculators/disciplines, scene_compiler, ifc4_writer และ exports แยกสิ่งที่มีแล้ว สิ่งที่ยังไม่เชื่อม และสิ่งที่ขาด
2. เสนอแผนเลือกภาพก่อนกรอก → การ์ดกับข้อความไทยสองทาง → Studio รวม 2D รูปตัด 3D Lapin ระบบ ราคาและเอกสาร ต้องข้ามไปพิมพ์เองได้ คง /catalog เดิมและการเปิดโครงการเก่า
3. แตก RF00–RF08 เป็นงานย่อยที่ทำและย้อนกลับได้ทีละชุด ระบุ dependency, ไฟล์ที่แตะ, ขอบเขต MVC, ข้อจากทะเบียน 48 รายการที่เกี่ยวข้อง, สิ่งที่ต้องเหมือนเดิม, ผลต่างที่อนุญาต, คำสั่งทดสอบเฉพาะส่วน, เกณฑ์ผ่าน และวิธีปิดกลับ แยกการย้ายโค้ดออกจากการแก้สูตรหรือพฤติกรรม
4. ลงรายละเอียด RF00 ก่อนสุด ระบุหลักฐานตั้งต้นจาก T2Thai และ QA-HARD13 ที่ใช้ซ้ำได้ สิ่งที่ต้องเก็บเพิ่ม และวิธีเทียบ URL สิทธิ์ API สูตร หน่วย ราคา ไฟล์และเวอร์ชันเดิม ห้ามรันชุด DONE ซ้ำถ้า dependency ไม่เปลี่ยน รอบวางแผนยังไม่ต้องรันเทสต์

**จบคำสั่งส่งต่อ** ส่วนถัดไปเป็นหลักฐานย้อนหลังของรอบ MVC และงานเดิม

## 2026-12-14 13:20 ICT · หลักฐาน MVC ก่อนรับภาพ

งาน MVC อยู่ในเครื่องบน main ที่ฐาน a7b931d ยังไม่ Stage, Commit หรือ Push รวม 28 ไฟล์ (แก้ 12 ใหม่ 16) ต้องเก็บไฟล์ใหม่คู่กับไฟล์ที่แก้ ห้ามดึงงานทับ

แยก MVC ส่วนคำนวณ 9 สาขาและตัวเลือกหน้า Brief แล้ว · รับภาพแล้วตามบันทึกด้านบน [อ่านผลตรวจ 48 รายการและจุดแก้แยกตามสาขา](./SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md)

ฐานก่อนแก้ `a7b931d` · AST ตรง 20/20 เทียบผล 14/14 กรณี ผลทดสอบรวมหลังตรวจซ้ำ Backend 590 และ Frontend 48 ผ่าน ไม่รวมงานเรนเดอร์ CAD เต็มชุด ฐานข้อมูล และ Cloud งานเดิม 40/40 คงเดิม ห้ามใช้แบบตัวอย่างยื่นขออนุญาตหรือก่อสร้าง


**ปิดครบแล้ว 40/40 สำหรับงานซอฟต์แวร์และแบบตัวอย่าง · DONE** · 2026-12-14 12:17 ICT

ตรวจเลขข้อ 1–40 ครบและไม่ซ้ำตามทะเบียนเดิม 13 ข้อและบอร์ดซอฟต์แวร์ 27 ข้อ งานภาพ 7/7 นับแยก ชุดตัวอย่าง `4ea5c28` ผ่าน pytest 41 และ Vitest 108 ตามผลที่บันทึกไว้

ไม่มีงานค้างในชุดนี้ ห้ามเปิด 27 ข้อเดิมซ้ำจากยอด 13/40 ซึ่งใช้ติดตามหลักฐานก่อสร้างจริงเท่านั้น แบบตัวอย่างใช้ดูและแก้ต่อได้ ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง บันทึกด้านล่างเป็นประวัติ

## 2026-12-14 12:15 ICT · ชุดตัวอย่างสำหรับดูและแก้ต่อ · ต่อจาก `f827d59`

หน้าเอกสาร → ดาวน์โหลดแบบตัวอย่าง (ZIP) รวมเฉพาะไฟล์พร้อมใช้ในรอบล่าสุด ผ่าน `packages/preview.zip` ปกและ README ระบุ **ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง** คงก่อสร้าง 13/40 และล็อกชุดผู้รับเหมาตามเดิม

ตรวจในเครื่องผ่าน pytest 41 · Vitest 108 · Ruff · MyPy · ESLint · Prettier · tsc · ประกอบตัวอย่างจากผลเดิม QA-HARD13 รอบ `5fa587a6` เทียบ SHA-256 ตรงทั้ง 25 รายการ (PDF 13, Excel 10, IFC 1, ZIP CAD 1 มี DXF 6) ตรวจ Cloud Build และ Cloud Run แยกตาม SHA

เจ้าของและทีมออกแบบใช้ไฟล์ที่พร้อมได้ระหว่างสร้างเอกสาร ถ้ายังไม่มีไฟล์ให้สร้างแปลน PDF หรือกด Generate all ก่อน ส่งต่อไฟล์พร้อม README และตรวจดิน แนวเขต ระดับท่อ สเปกอุปกรณ์ และการลงนามก่อนใช้งานจริง ชุดตัวอย่างไม่เพิ่มยอดอนุมัติใน Relay และไม่เปิดงาน M0 #42–48 ซ้ำ

## 2026-12-14 11:20 ICT · W4-01 #123 และ W2-02 ผ่านในเครื่อง · ซอฟต์แวร์ 27/27 · ภาพ 7/7 · ก่อสร้าง 13/40

- 32×2 · PDF/A-2b 40/40 รวม PDF ใน CAD · DXF 11 ไฟล์ 0 errors/fixes · Excel 1,903/1,903 สูตรมีค่า · Lapin 47.142/46.560 FPS · Playwright 13 ภาพ · GLB 85/141 meshes · RBAC 200/403/409 · Ruff/MyPy 7 ไฟล์ · T2Thai และ QA-HARD13 รุ่น 4 จาก Run เดิม · #36 ผ่านจาก 236/233 เฟรมที่จับคู่ GPU และ Renderer ได้ระหว่างการลากต่อเนื่อง 5 วินาทีต่อบ้าน
- #37 เจ้าของขอ ZIP ผ่าน ASGI ทั้งสอง Run ด้วยตัวตนทดสอบ · owner 200 ตรวจ CRC และ Run ตรง · engineer 403 package_forbidden · contractor 409 contractor_pack_locked จนลงนามครบ · Playwright ใช้ข้อมูล ASGI ที่บันทึกไว้และฟอนต์สำรอง · คงคำเตือน Z ที่ขาด 59/136 จุด ไม่สร้างค่าแทน
- ฐานก่อน commit `b0b78a5` · สร้างเต็มด้วยโมดูล `dfa90bd` และสร้างใหม่เฉพาะ PUMP-CALC กับ FLR-PLAN-DXF ที่ `fae56e5` · 1,349 แฮชตรงกันถึงก่อนเขียนเอกสาร แต่ HEAD เปลี่ยน · รายงาน `src/docs/outputs/PHASE28I_W4_01_WALKTHROUGH_20261214.md` · หลักฐาน `scratch/p28-draft-rates-1213/issue123/receipt.json`
- ตรวจ GitHub #123 และ Cloud Build แยกตาม SHA หลัง push · `51b32d9` ล้มเหลวที่ L3 สองกรณีทั้งที่ L1 6/6 และ L2 52/52 ผ่าน · `b0b78a5` ยังทำงานตอนตรวจ · RAG golden ผ่านที่ `fae56e5` เท่านั้นในรอบที่ตรวจ · งานก่อสร้างยังรอข้อมูลและการลงนาม 27 ข้อ ห้ามเปิดชุดผู้รับเหมา

## 2026-12-14 04:18 ICT · W3-03 #122 · ผ่านในเครื่อง · Software-Ready 25/27 · ก่อสร้าง 13/40

- NEW-44 ผ่านเฉพาะซอฟต์แวร์ · ภาพ S-08 และ S-16 ใน C4 และ DXF มาจาก civil_v2 ชุดเดียวกับ BBS · Run ใหม่ใช้โซนไม่เกิน pitch ที่คำนวณ นับรอยต่อครั้งเดียว และนับเหล็กพื้นแขวนสองหน้า · civil.reinforcement_details ผูกเหล็กพิเศษและงอปลายกับรหัส/ช่วง/ขนาด/แหล่งอ้างอิง พร้อมตรวจความสอดคล้องกับ BBS · ขาดข้อมูลในสอง Run เดิมจึงแสดง L/4 และ L/3 เป็นตำแหน่งอ้างอิง คงปลอกจำนวนเดิม เตือนชั้นเหล็กและการงอที่ไม่ระบุ ห้ามนำไปตัดเหล็กหรือใช้ก่อสร้าง
- pytest 47 ผ่าน (รวมกรณีระยะตัด L/4 และ L/3 ระยะงอ X/Y และข้อมูลผิด) · Ruff/MyPy 9 ไฟล์ · ตรวจ C4 จริง 8+20 หน้า PDF/A-2b 2/2 และ 24 ผัง DXF รวม 71 ชิ้น ezdxf 0 errors/fixes · ตรวจ hash ภาพเวกเตอร์สอง Run เดิมซ้ำตรงกัน · หลักฐาน `scratch/p28-draft-rates-1213/issue122/`
- ฐาน `d5fa418` · Cloud d5fa418 ยังตรวจ live-27 แยกจาก RAG golden ที่ล้มเหลว · พบการแก้ไฟล์อื่นระหว่าง rc3 ถึง rc5 จึงตรวจซ้ำรอบ rc6 ผ่าน โดย hash ทั้ง 1,348 รายการคงเดิม ไม่รวมไฟล์ของผู้แก้คนอื่นใน commit · ตรวจผล push และ CI ของ commit นี้แยกกัน
- ถัดไป W4-01 (#123) · ใช้สอง Run เดิมเท่านั้น · อัปเดตทุก 40 นาที · ห้ามนับเป็นการลงนามก่อสร้าง

## 2026-12-14 04:00 ICT · W3-02 #121 · ผ่านในเครื่อง · Software-Ready 25/27 · ก่อสร้าง 13/40

- Canvas ใช้ API scene.json ตาม Project/Run เดิม แยกหลังคาและช่องเปิด ตัด X และกรองจุดเลือก ผนัง 4 โหมด แยกชั้นไฟฟ้า ท่อ XYZ และแปลน XY พร้อมจำนวน Z ที่ขาด มีพิมพ์เขียวซ้อนผังและ GLB เต็มแบบ · #08 ผ่าน #36 รอ Lapin FPS จริง
- ASGI อ่าน DB เดิม 2 Run จำลองตัวตนเฉพาะการทดสอบ 200/404/422/404 · pytest 3, Ruff/MyPy 2 ไฟล์ · TypeScript/ESLint/Vitest 220 ผ่าน · Playwright v3 ใช้ผล API ในเครื่อง ตรวจ 13 ภาพรวมมือถือและ GLB 85/141 meshes · Google Fonts โหลดไม่ได้ ใช้ฟอนต์สำรอง · หลักฐาน `scratch/p28-draft-rates-1213/issue121/`
- ฐาน `e8e121d` · Cloud Build e8e121d ผ่าน verify-main-fast และ L1/L3 รอผล L2 เมื่อ 03.58 น. · ตรวจผล push และ CI ของ commit นี้แยกกัน
- ถัดไป W3-03 (#122) → W4-01 (#123) · ใช้สอง Run เดิมเท่านั้น · อัปเดตทุก 40 นาที · ห้ามนับเป็นการลงนามก่อสร้าง

## 2026-12-14 03:47 ICT · Checkpoint

- GitHub #120 ปิด 02.44 น. ที่ 8401e90 ทั้งสองสาขา · โปรแกรม 24/27 · ก่อสร้าง 13/40
- #121 กำลังทำที่ Canvas เดิม ติดตั้ง React Three Fiber กับ Three.js แล้ว ยังไม่ทดสอบหรือปิด · ต่อ #122 → #123
- เซสชันขาดช่วงหลัง 02.45 น. บันทึกย้อนหลังตามจริง รอบ 40 นาทีขาดหนึ่งครั้ง ระหว่างนั้น main มี f5dd7dd แก้ python3 ของ Cloud Build, 54e5e00 แก้ metadata และ e8e121d แก้ E2E จากงานอื่น ตรวจ e8e121d ยัง WORKING รอบ 03.46 น. ห้ามทับหรือรันซ้ำ

## 2026-12-14 02:43 ICT · W3-01 #120 · ผ่านในเครื่อง · Software-Ready 24/27 · ก่อสร้าง 13/40

- A-12/3–5 เพิ่มฐานราก สุขาภิบาล และไฟฟ้า 3 มุม แสดงเฉพาะ XYZ ที่มีหลักฐาน แยกท่อ XY 15/38 แนว ขาด Z 59/136 จุด และอุปกรณ์ขาดความสูง 5/15 ชิ้น กู้จุดตั้งต้น STACK-OUT-01 ของ T2Thai จากแหล่งเดิมที่ตรง hash และชั้น ไม่มีการเขียน DB · #05 ผ่าน #08 รอ Web
- pytest a2 60 ผ่าน 0 ข้าม · Ruff/MyPy 5 ไฟล์ · T2Thai + QA-HARD13 rev4 ตรวจภาพ 4+5 หน้า PNG ตรงซ้ำครบ · veraPDF 2b 2/2 · 1,341 รายการคงเดิม · หลักฐาน `scratch/p28-draft-rates-1213/issue120/`
- ฐาน `4f09ed2` · Cloud Build 4f09ed2 ยังตรวจ live-27 ตอน 02.43 น. · ตรวจผล push และ CI ของ commit นี้แยกกัน
- ถัดไป W3-02 (#121) → W3-03 (#122) → W4-01 (#123) · ใช้สอง Run เดิมเท่านั้น · อัปเดตทุก 40 นาที · ห้ามนับเป็นการลงนามก่อสร้าง

## 2026-12-14 02:29:46 ICT · เปลี่ยนบัญชี · ส่งต่อ #120
- ทำงานใน `D:/Linux_Work/SCAFFOLD_canvas_detail` สาขา `main` ตาม AGENTS.md เท่านั้น สาขา `codex/phase28-engineer-ready-cad` ใช้ซิงก์ ห้าม checkout ทับ สร้างสาขา worktree หรือโครงการซ้ำ
- [#119](https://github.com/Pruek-Sang/scaffold/issues/119) ปิดจริง completed เวลา 02.26 น. [7dea8b4](https://github.com/Pruek-Sang/scaffold/commit/7dea8b4d6bbc9f7272335233cbc7ee3eece40a8c) ส่งทั้งสองสาขาแล้ว 28 ไฟล์ ห้าม push ซ้ำ · โปรแกรม 23/27 รอ #05 #08 #37 ส่วน #36 ทำได้บางส่วน · ก่อสร้าง 13/40
- อ่าน `AGENTS.md` → `scratch/p14-audit-1212/resume1212/CHECKPOINT.md` → `.planning/STATE.md` → `src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md` → `ACTIVE_RELAY_BOARD.json` และ `.md` → หัวข้อเปลี่ยนบัญชีใน `src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md`
- ตรวจสถานะ Git และ CI ก่อนแก้ ล่าสุด 4f09ed2 ทั้งสองสาขา รอผล CI ของ BOQ · ต่อ [#120](https://github.com/Pruek-Sang/scaffold/issues/120) A-12 ยังอ่านโค้ดเท่านั้น เริ่มที่ `arch_3d_sheets_generator.py` บรรทัด 81 เทียบ `bim_model_generator.py` บรรทัด 23 คง Run เดิมและระดับที่ขาด · ถัดไป #121 → #122 → #123
- หลักฐาน #119 อยู่ที่ `scratch/p28-draft-rates-1213/issue119/final/` และ `../catalog-verified.json` ผล b4 / f4 / ui3 เฉพาะ 7dea8b4 ข้อมูลราคายังเป็น PRELIMINARY · ไม่มีการแก้ Neon ไม่มี Run ใหม่


### 1. ตรวจงานที่อาจเปลี่ยนระหว่างสลับบัญชี

```powershell
Set-Location -LiteralPath 'D:/Linux_Work/SCAFFOLD_canvas_detail'
git status -sb
git log -3 --oneline
git diff --stat
git diff --cached --name-only
git ls-remote --heads origin main codex/phase28-engineer-ready-cad
gh issue list --repo Pruek-Sang/scaffold --label relay-board --state open
gcloud builds list --project gen-lang-client-0658701327 --region asia-southeast1 --limit 4
```

- ณ 02.29 น. [Cloud Build ล่าสุด 4f09ed2](https://console.cloud.google.com/cloud-build/builds;region=asia-southeast1/64c9796d-0688-4507-a313-16bce78427f6?project=203658178245) รอคิว ส่วน [Cloud Build ของ #119](https://console.cloud.google.com/cloud-build/builds;region=asia-southeast1/a67cfab5-91d3-46e6-b072-c65ba98d58e7?project=203658178245) กำลังทำงาน ยังไม่มีผลปล่อยระบบ ยึด SHA ที่ตรวจจริงก่อนนำผลมาใช้ อนุญาต push และ CI/CD อัตโนมัติแล้ว ไม่ต้องสั่ง build หรือ deploy ซ้ำ
- HEAD และ origin ทั้งสองสาขาตอนส่งต่ออยู่ที่ [4f09ed2](https://github.com/Pruek-Sang/scaffold/commit/4f09ed2e16a239ba250727deeacb7525829b7db9) รวมงาน #119 แล้ว อีกชุดแก้รวมหมวด BOQ-ELEC และตรวจยอดรอราคา E4 กับค่าดินใน `src/backend/app/services/generators/boq_generator.py`, `src/backend/tests/unit/test_phase28i_estimate_review.py`, `src/deploy/cloudbuild/run_live_27_audit.py` ห้ามรวมกับ #120 ตรวจซ้ำก่อนลงมือ ห้าม stage ทั้งโครงการ บันทึกส่งต่อฉบับนี้แก้ในเครื่องหลัง push
- รอบก่อนหน้า `92a48b2` build `ea3dafc8-29ac-4af2-b7e9-4dbfefb16758` หยุดก่อนปล่อยระบบ 7 กรณี สองแบบพบหัวตาราง BOQ ไฟฟ้าซ้ำ ยอดแถวรอราคาต่าง 5 แถวและผลตรวจฐานรากไม่ผ่าน อีกกรณีคือ E4 กับ CAD นับเต้ารับต่างกันใน east_60sqw ให้ดูผลใหม่ของผู้ทำ CI ก่อนแก้ ห้ามลดเกณฑ์

### 2. จุดลงมือ #120 · W3-01

1. ตรวจ GitHub #120 และ `.planning/phases/28-engineer-ready-cad-cross-artifact/28I-PLAN.md` ก่อน รายละเอียดใน Ticket ระบุ SCAFFOLD_MASTER_RELAY_AND_UPGRADE_PLAN.md และ scaffold_2d_3d_doc_upgrade_plan.mdซึ่งยังไม่พบในไฟล์ที่ค้น ใช้เกณฑ์ที่ระบุใน Ticket และบอร์ดเป็นหลัก
2. ใต้ `src/backend/app/services/` ดู `generators/arch_3d_sheets_generator.py` บรรทัด 61–88 ที่เรียก compile โดยยังไม่ส่งข้อมูลไฟฟ้าและประปา เทียบ `generators/bim_model_generator.py` บรรทัด 18–33 ใช้ `calc_results.electrical.coordination_devices`, `calc_results.sanitary` และ `house_ledger.sanitary.pipe_routes` จากโครงการ Spec และ Run เดียวกัน
3. ตามไป `bim_lapin/scene_compiler.py` บรรทัด 1139 และ 2063, `sanitary_coordination.py`, `preview_renderer.py` บรรทัด 241 และ 601 ใช้ scene เดิม หน่วยเมตร WCS มือขวาตรงแนว DXF ระวังแปลงหน่วย CAD มิลลิเมตรครั้งเดียว รักษา ID และ Z จริงรวมถึงศูนย์ ถ้าไม่ทราบระดับให้แสดงสถานะบนภาพและหมายเหตุ ห้ามเติมรูปทรงให้ผ่านการตรวจชน
4. รักษาผังตัดเดิมและหน้าบันไดเมื่อมี เพิ่มมุมมองสถาปัตย์พร้อมฐานรากใต้ดิน สุขาภิบาล ไฟฟ้ากำลังสีแดง แสงสว่างสีเหลือง และไฟฟ้ารวมใน A-12/3–5 ตรวจเลขแผ่น จำนวนหน้า metadata และกรณีบ้านชั้นเดียวไม่มีบันได
5. ใช้ QA-HARD13 โครงการ `69c93915-ef88-4187-872e-01cf1423b5a1` rev4 Run `5fa587a6-8454-4c0c-ba60-e9751ab42889` หลักฐาน `scratch/p28-draft-rates-1213/issueHard13/revision4/` เปิด `qa118-receipt.json`, `run-snapshot.json`, `qa118-PLU.json`, `A-12.pdf` และ `exports.json` ก่อน ห้ามทับชุดเดิม มี 41 แนว ขาดระดับ 136 จุด รวมแนวสัญลักษณ์ 3 แนว แยกจาก T2Thai โครงการ `07aa1072-9d4b-44e0-9ff9-f91a49ed607e` ซึ่งต้องตรวจ Run แยกอีกครั้ง

```powershell
$env:PYTHONPATH = ".;src/backend;src"
$py = './scratch/tooling/phase28i-ci312/Scripts/python.exe'
& $py -B -m pytest src/backend/tests/unit/bim_lapin/ src/backend/tests/test_generators.py -k "A-12 or bim or preview" -q
```

ตรวจจำนวน test ที่เลือกจริง เพิ่มกรณีข้อมูลครบ ขาด Z ศูนย์จริง และผิด Run ตรวจ Ruff และ MyPy ตามขอบเขต เปิด PNG เรนเดอร์ A-12 ทุกหน้าและตรวจ veraPDF PDF/A-2b ก่อนปิด #120 ยังไม่ได้รันชุดนี้ในรอบส่งต่อ ทำทีละ Ticket เก็บผลแยก ตรวจสิทธิ์และแหล่งที่มาก่อนปิด อัปเดตบอร์ดทั้งคู่ AGENTS, ทะเบียน, Handoff, CHECKPOINT และ STATE ตามกติกาเดิม

### 3. งานถัดไปและข้อจำกัด

| Ticket | จุดเริ่ม | หลักฐานก่อนปิด |
|---|---|---|
| [#121](https://github.com/Pruek-Sang/scaffold/issues/121) | `src/backend/app/api/bim_lapin.py` และ `src/frontend/src/components/Viewer3D/` ตาม Ticket | scene.json ใช้สิทธิ์โครงการจริง ตรวจ ID หน่วย แกน ชั้น การเลือก การตัด GLB และ Canvas ในเบราว์เซอร์ ค่อยทวน #08 และ #36 |
| [#122](https://github.com/Pruek-Sang/scaffold/issues/122) | `calculators/civil_v2/rc_slab_and_beam.py`, `rebar_takeoff.py`, `generators/structural_detail_sheets.py` | NEW-44 ตรวจคานตามยาว รูปตัดสามตำแหน่งและพื้น C4 เทียบ DXF ใช้ค่าเครื่องคำนวณเท่านั้น |
| [#123](https://github.com/Pruek-Sang/scaffold/issues/123) | ตรวจรับหลัง Wave 3 | 32 ไฟล์ต่อโครงการ แยกสอง Run ตรวจ PDF/A, DXF, สูตร Excel, Viewer, Lapin 0.1.3015 บน GPU จริงอย่างน้อย 30 FPS และสิทธิ์ 200/403/409 ก่อนปิด #37 |

บัญชีวัสดุ → ราคาอ้างอิง 6 ภาค ใช้ `GET /api/v1/catalog/preliminary-prices` แยก 44 รายการจากรายงานเดิมและปั๊มเสริมหนึ่งรายการ ตรวจ Neon แบบอ่านอย่างเดียว 4,462 รหัสและ 68 รหัส พบข้อมูลยี่ห้อหายคนละฝั่ง 61 รายการ ให้ตรวจแหล่งที่มาก่อนเติม ห้ามเลื่อนราคาอ้างอิงเป็นราคาอนุมัติ ยังค้างจับคู่ 26 แถวใน QA-HARD13

## 2026-12-14 02:25:56 ICT · W2-01 #119 · PASS เฉพาะซอฟต์แวร์ในเครื่อง
- ฐาน main 92a48b2 · แก้ 21 ไฟล์ diff 6c0aed130234 · scratch/p28-draft-rates-1213/issue119/final/receipt.json · คง QA-HARD13 rev4 5fa587a6-8454-4c0c-ba60-e9751ab42889 ตรวจ SHA 32 ไฟล์ ไม่มี Run ใหม่
- Brief เลือกภูมิภาค ทรงหลังคา ตู้ไฟ โซลาร์ จุดชาร์จ และแอร์ได้ แก้การยกเลิกโซลาร์ให้ตรงวัสดุหลังคา คิวตรวจ 12 ค่าเฉพาะโครงการ รุ่นแบบ และรอบเดียวกัน คงล็อกเอกสารก่อสร้าง
- บัญชีวัสดุ → ราคาอ้างอิง 6 ภาค แยก 44 รหัสและปั๊มเดิมอีก 1 รหัสจากยอดอนุมัติ · อ่าน Neon 4,462 รหัส + 68 รหัส พบช่องยี่ห้อต่าง 61 รายการ ไม่เขียนฐานจริง · catalog-verified.json ตรวจ Excel 168 ช่อง ยังจับคู่ราคาไม่ได้ 26 แถว
- b4 pytest 177, Ruff, MyPy 359 ไฟล์ · f4 Vitest 216 กรณี, TypeScript, ESLint · ui3 Chromium จำลองสิทธิ์และฐานข้อมูล ตรวจ 270 ค่าและโหลดคำตอบซ้ำ · ทดสอบท้องถิ่นจบแล้ว
- ปิด #09/#10 ระดับโปรแกรม 23/27 · #36 บางส่วน · #05/08/37 เปิด · ก่อสร้าง 13/40 · ต่อ W3-01 #120 · ตรวจสถานะ push และ CI ตาม commit ที่มี Closes #119 แยกจากงาน CI 92a48b2 ซึ่งพบ 7 จุดในแบบทดสอบก่อนปล่อยระบบ

## 2026-12-14 02:19:18 ICT · W2-01 #119 · ตรวจในเครื่องผ่าน รอปิด Ticket
- main 92a48b2 · Brief เลือก 6 ภาค × 3 ตู้ ระบบไฟ โซลาร์ จุดชาร์จ แอร์ คิววิศวกรตามรุ่นแบบ คงล็อกก่อสร้าง · แยกบัญชีราคาอ้างอิง 44 รายการและปั๊มเสริม 1 รายการ ค้นรหัสหลัก 16 หลักได้ตรงตัว
- scratch/p28-draft-rates-1213/issue119/progress2/receipt.json · 21 ไฟล์ diff 533f84da08cc · b3 pytest 165 Ruff MyPy 359 ไฟล์ · f4 Vitest 216 TypeScript ESLint · ui2 Chromium ทวนยอด 270 ค่าและเปิด Brief ซ้ำ ใช้ API จำลองในเครื่อง ไม่มีการเขียน Neon
- คง QA-HARD13 rev4 5fa587a6-8454-4c0c-ba60-e9751ab42889 · รอตรวจยอดแผ่นงานเดิม เขียนทะเบียน #09/#10 และปิด Ticket ที่ผ่านใน GitHub เท่านั้น · ทดสอบในเครื่องสิ้นสุดแล้ว งาน CI แยกโดยอีกผู้ทำ ก่อสร้าง 13/40

## 2026-12-14 02:04:47 ICT · W2-01 #119 · กำลังตรวจในเครื่อง
- main 06bbf57 · 16 ไฟล์ Brief → Spec → Design Run → Engineer Review พร้อมทดสอบ 6 ภาค × 3 ตัวเลือกตู้ไฟ แก้การส่งตู้ DIN ตายตัว เพิ่มตัวเลือกโซลาร์และจุดชาร์จ เก็บค่าอ้างอิงแยกจากการอนุมัติ คงล็อกชุดผู้รับเหมา
- หลักฐาน scratch/p28-draft-rates-1213/issue119/progress1/receipt.json · diff e7919b588d54 · ไม่สร้างรอบใหม่ คง QA-HARD13 rev4 5fa587a6-8454-4c0c-ba60-e9751ab42889 · ไม่แก้ CI ที่อีกงานกำลังทำ
- b1 ผ่าน pytest 63 และ Ruff · MyPy ที่ root หาโมเดลไม่ครบ รายงาน Any บรรทัด 133 · f1 MyPy ของ CI จาก src/backend ผ่าน 359 ไฟล์ TypeScript และ ESLint ผ่าน Vitest พบกรณีเลือกทางเข้าที่ดินเกิน 5 วินาที ต้องตรวจซ้ำโดยไม่เพิ่มเวลา ตรวจสถานะ process จาก .exit ใน f1
- คงซอฟต์แวร์ 21/27 รอสรุป #09/#10 · ก่อสร้าง 13/40 · ไม่ push หรือ deploy

## 2026-12-14 00:32 ICT · W1-07 #118 ผ่านระดับซอฟต์แวร์ในเครื่อง · ถัดไป W2-01 #119

- ทำต่อใน `D:/Linux_Work/SCAFFOLD_canvas_detail` บน `main` เท่านั้น ใช้โครงการเดิม ห้ามสร้าง branch, worktree หรือ QA-HARD13 ซ้ำ ตรวจสถานะ remote แยกจากผลในเครื่อง ค้น commit ด้วย `git log -1 --grep="Closes #118"`
- ฐาน `642d4d0` · โครงการ `69c93915-ef88-4187-872e-01cf1423b5a1` · รอบ `5fa587a6-8454-4c0c-ba60-e9751ab42889` · ดำเนินการต่อจากชุดเดิม แก้ E3, ตรวจ BOQ-ARCH/ELEC, ออก SLD และอัปเดต A-00 · DB กับไฟล์และทะเบียนตรงกัน 32/32 · หลักฐาน `scratch/p28-draft-rates-1213/issueHard13/revision4/qa118-receipt.json`
- ผ่าน pytest 200 ข้อไม่ซ้ำ (117 + 83), Ruff และ MyPy 359 ไฟล์ · PDF/A-2b 19/19 ไฟล์ รวม 59 หน้า · DXF 6 ไฟล์ errors 0 และ fixes 0 · Excel 10 เล่มมีแคชสูตร 1,243/1,243 ช่อง
- ฐานราคา PRELIMINARY 45 รายการ × 6 ภาค · ตรวจยอดรายบรรทัด 14 × 6 × 2 = 168 ค่า · ภาคเหนือ วัสดุ 1.02 และแรง 0.88 · LP-1 3P · โซลาร์ผิดพิกัด 0.00 บาท ยังไม่ใส่ราคาแผง 24 ชุดและอินเวอร์เตอร์ 1 เครื่อง
- **FAIL ระดับส่งก่อสร้าง คง 13/40** · ฐาน 16 จุดใช้ค่าดินสมมติ · 41 แนวท่อขาด Z รวม 136 ค่า · 3D NOT_VERIFIED · โซลาร์ 56.1 > 52.0 ตร.ม. · รอตรวจข้อมูลต้นทางและลงนาม ห้ามเติมศูนย์หรือใช้ราคาประมาณเป็นราคาที่อนุมัติ

### หลักฐานตรวจซ้ำสำหรับ QA-HARD13 revision4

- แหล่งข้อมูล `run-snapshot.json` → `calc-local.json` และ `cost.json` → ExportService → `exports.json` (SHA-256 `bcc771a5eeef83c42550f23d3c8d385021dc6e390fe723aee19432d3b8d67af2`) · ตรวจแฮชเดิมของ revision3 ครบ 117 รายการ
- `qa118-verified.json` และ `qa118-PLU.json` · พิกัดผังเป็นเมตร L1 0.000 และ L2 +3.000 · ขอบเขตหลังคารวมที่ระดับห้องหรือสูงกว่าคลุมครบ 15 ห้องในแนวฉาย · D03 ชั้น 1 เชื่อม Dining Room กับ Bathroom 1 · C4 มี 16 จุดตรงกับกริดเสา · NEW-44 รายละเอียดโครงสร้างยังเปิดอยู่
- `qa118-E3-readback.json` · เลื่อนเฉพาะจุดชี้ห้องเมื่อชนกรอบสัญลักษณ์ รักษาตำแหน่งอุปกรณ์ · E3 หน้า 1 และ 2 ตรงข้อมูล 28 + 22 อุปกรณ์ หน้า 3 มีรหัสวัสดุฝ้าครบคู่ชื่อไทย · ตัวทดสอบ HTTP เดี่ยวที่ใช้พอร์ต 5432 เกิด setup error จึงตรวจไฟล์จริงด้วย assert_rcp_pdf_source บนรอบเดิมโดยตรง ไม่รวมตัวทดสอบ HTTP ในยอดผ่าน
- `qa118-ink.json` · เส้นบัสทับข้อความ PV บน SLD หน้า 1–4 ลดจาก 7 เป็น 0 ตำแหน่ง ตัวอักษรยังครบ หน้า 5–6 ภาพไม่เปลี่ยน ตรวจภาพ FLR-PLAN-PDF 2, SLD 6, PIPE-LAYOUT 4 และ A2 4 หน้า · `qa118-pdfa.xml` เป็นรายงาน veraPDF ชุดสุดท้าย
- `qa118-price-source.json` · บัญชี `6e60be98-307a-5d44-8b04-6612f72d7dc8` แยกจากราคาที่อนุมัติ · BOQ-ELEC!A7 ตรงผล 3 เฟส · ข้อมูลเดิม electrical.supply.phases.value=1 เป็น system_default ต่างจาก electrical.phases=3 ต้องตรวจลำดับการเลือกค่าที่ W2-01 ก่อนนำไปใช้ต่อ
- รวมรายการที่มีราคาและ VAT ตาม cost.review 972,821.92 บาท ยังมี 40 รายการรอราคา · ยอดร่างภาคเหนือก่อน VAT 472,460.58 บาทแยกต่างหาก ครอบคลุม 14 รายการ ยังเทียบราคาไม่ได้ 26 รายการ ห้ามบวกซ้ำ
- `BIM-MODEL.ifc` และ `qa118-ifc-tags.json` · IFC ใช้เมตร 38 IfcPipeSegment เป็นเพียงแนวฉาย 10 IfcSanitaryTerminal เป็นจุดวาง · 3 risers เป็นสัญลักษณ์ · 14 รายการรอระดับเพื่อตรวจความลาด · ยังไม่รับรอง hard clash, clearance, Viewer หรือประสิทธิภาพ WebGL
- ผนัง 62 ขอบใน snapshot มี wall_type_code ครบ มี 60 รหัสจากบัญชีผนังร่างและ 2 ขอบ stairwell_exterior_enclosure · IFC 32 ชิ้นมี GUID ไม่ซ้ำ 32 ค่า แต่ Tag 31 ค่า · #237 และ #251 อ้างต้นทาง b195c5e7-199 เดียวกัน ความยาว 2.445 และ 5.425 ม. ให้แยก GlobalId ก่อนตรวจปริมาณ ห้ามใช้ Tag เดี่ยวหรือถือว่าผนัง 62 ขอบเท่ากับ 62 ชิ้นงาน

## รับช่วงล่าสุด · 2026-12-13 23:24 ICT · main · W1-05 #117 DONE · ถัดไป [W1-07 #118](https://github.com/Pruek-Sang/scaffold/issues/118)

- ทำต่อใน D:/Linux_Work/SCAFFOLD_canvas_detail สาขา main เท่านั้น ตรวจ [บอร์ด JSON](ACTIVE_RELAY_BOARD.json) กับ [รายการตรวจ](ACTIVE_RELAY_BOARD.md) ก่อนแก้ ห้ามสร้างสาขา worktree หรือโครงการซ้ำ
- W1-02A #116 ปิดแล้วที่ 7618146 ถัดมา 02e8e26 แก้ Prettier 7 ไฟล์ อย่าแก้ BriefChat.tsx เพราะ diff ว่าง
- Commit บน main ค้นด้วย git log -1 --grep='Closes #117' ต่อจาก 02e8e26 ตรวจ remote และ Cloud Build แยกจากผลทดสอบในเครื่อง
- W1-05 ผ่าน 51 tests ใน 26.61s ตามคำสั่ง GitHub #117, Ruff 0, MyPy ผ่านทั้ง app/ 359 ไฟล์ ไม่ต้องรันซ้ำหากไม่แตะ dependency
- ตรวจ PDF จริง A-00, FLR-PLAN-PDF, A6, A7, C4 จากโครงการเดิมใน transaction ที่ rollback เรียบร้อย 15 ห้อง พื้นที่ห้องนอก R1 รวม 0 ตร.ม. D03 เชื่อมห้องทานข้าว ช่องรถ 2 × 2.76 ม. C4 มี 16 ฐาน ครบแถว A1–E1 และ A4–C4 ป้ายไม่ซ้อน ตรวจระยะบันได T3/T4/T6 จาก 5 เป็น 50.2 มม.
- ท่อผ่านหน้าตู้เดิม 6 → 0 ช่วงทั้งแบบ Plug-on และ RCBO รอบ 3P มี 38 ช่วงนอกพื้นที่ 3 สัญลักษณ์ 3D NOT_VERIFIED เพราะยังไม่มี Z ครบ ยังคงข้อจำกัดก่อสร้าง 13/40 แม้ซอฟต์แวร์ปิด 21/27 และข้อพบใหม่ 6/7
- DB ทดสอบในเครื่อง scratch/phase28i-close37-1213/pg พอร์ต 56631 ชื่อ p28t2draft1730 ใช้เฉพาะ QA-HARD13 69c93915-ef88-4187-872e-01cf1423b5a1 รอบเดิม e8c10ed3-c0b1-494c-8285-f961c8e01c16 สเปก c97844a0-0639-4f88-844b-e2d438610caa มี program.hallway_design จึงต้องให้ SpecService สร้างฉบับร่างใหม่ในโครงการเดิมจาก brief เดิม ก่อน materialize ผังอัตโนมัติและคำนวณ north / three_phase_load_center อย่าแก้ทับ rev3
- #118 ใช้ scratch/p28-draft-rates-1213/issueHard13/revision4 เก็บชุดล่าสุดเท่านั้น ตรวจยอดโซลาร์ 0.00, PRELIMINARY 44+1, Excel cached formulas, PDF/A-2b และ DXF ตาม Issue ก่อนสรุป

## 2026-12-13 21:40:00 ICT · Canvas Detail · main · ปิดชุดง่ายครบ 5 Tickets (`W1-06`, `W1-02B`, `W1-03` safe, `W1-04`, `W2-02` partial) — ส่งต่อ Critical (`W1-02A` & `W1-05`)

**เริ่มอ่านที่นี่เป็นจุดเดียว:** [`ACTIVE_RELAY_BOARD.json`](./ACTIVE_RELAY_BOARD.json) · [`ACTIVE_RELAY_BOARD.md`](./ACTIVE_RELAY_BOARD.md) บนสาขา **`main`** ของ `D:/Linux_Work/SCAFFOLD_canvas_detail`

- ปิดงานง่ายและยืนยันผลแล้ว: **`W1-06`** (`f288143`, 275 passed + A2 `68/68` + 5 PNGs, ปิด `NEW-43/45/46/47`), **`W1-02B`** (`83a7c5b`, 149 passed, 44/44 unit parity + AC EER=10 conservative policy), **`W1-03` safe** (`622f4b8`, 104 passed, 50mm stair guard + dual-wall/carport shortfall notices), **`W1-04`** (58 passed, Triage 9 แผ่น CAD เป็น honest `NEEDS_EVIDENCE` gates), **`W2-02` local** (Lapin `0.1.3015`, IFC `141/253 <= 500`, `0.060/0.113s`)
- **GitHub Issues (`label:relay-board`):** `#116` (`W1-02A`), `#117` (`W1-05`), `#118` (`W1-07`), `#119` (`W2-01`), `#120` (`W3-01`), `#121` (`W3-02`), `#122` (`W3-03`), `#123` (`W4-01`) · ดูบอร์ด: `https://github.com/Pruek-Sang/scaffold/issues?q=is%3Aissue+is%3Aopen+label%3Arelay-board`
- งานรับช่วงถัดไปสำหรับ Codex บัญชีถัดไป: **ห้ามรันเทสต์ซ้ำของ `W0-01`, `W1-01`, `W1-06`, `W1-02B`, `W1-04`** — เริ่มที่ **`W1-02A` (`#116`)** (CRITICAL: นำเข้า 44 ราคากลาง + ดิน 6 ภาค + ตู้ LP-1 A/B/3P เข้า DB/Runtime) แล้วต่อด้วย **`W1-05` (`#117`)** (CRITICAL: `NEW-41/42`) → `W1-07` (`#118`) → `W2-01` (`#119`) → Wave 3 (`#120`–`#122`) → `W4-01` (`#123`) และเมื่อปิดแต่ละ Ticket ให้ทำตาม **5-Step Mandatory Closeout Protocol** พร้อมใส่ `Closes #<เลข>` ใน commit message ลง `main` เพื่อให้ GitHub ปิด Issue อัตโนมัติเมื่อ push

## 2026-12-13 20:55:00 ICT · Canvas Detail · main · ปิด W1-01 + Deep Audit 2D/Docs/3D + บอร์ดกลาง SSOT

**เริ่มอ่านที่นี่เป็นจุดเดียว:** [`ACTIVE_RELAY_BOARD.json`](./ACTIVE_RELAY_BOARD.json) · [`ACTIVE_RELAY_BOARD.md`](./ACTIVE_RELAY_BOARD.md) บนสาขา **`main`** ของ `D:/Linux_Work/SCAFFOLD_canvas_detail`

- ปิด `W1-01` (กันราคาโซลาร์ผิดพิกัด 140,700 บาท) เรียบร้อยแล้ว (`pytest` 239/239 PASS, Ruff 0, MyPy 0, Live QA-HARD13 rev3 replay ย้าย PV 575W & Inverter 8.315kW เป็น `UNPRICED` สำเร็จ)
- ตรวจภาพจริง 2D + เอกสาร + 3D (`QA-HARD13` rev3) พบปัญหาใหม่ 7 ข้อ (`NEW-41`..`NEW-47`) บันทึกลงบอร์ดกลางและทะเบียนปัญหาแล้ว
- งานรับช่วงถัดไปสำหรับ Codex บัญชีถัดไป: หยิบ **`W1-02`** (และต่อด้วย `W1-03` → `W1-05` `NEW-41/42` → `W1-06` → Wave 2–3) โดย **ห้ามรันเทสต์ของ `W1-01` ซ้ำ** และ commit ทีละ Ticket ลง `main`

## 2026-12-13 20:13:22 ICT · Canvas Detail · main · ตรวจรับ QA-HARD13 รุ่น 3 และบัญชี 40 ข้อ

**FAIL — ไม่ผ่านตรวจรับและจัดซื้อ** สถานะ 13/40 ค้าง 27 ข้อ ไม่เพิ่มจำนวนเพราะทดสอบกรณีจำลอง ข้อมูลล่าสุดแทนที่รอบเก่าในรายงานนี้

- ใช้เฉพาะ D:/Linux_Work/SCAFFOLD_canvas_detail บน main ในเครื่อง ซอร์ส 8c749bc รวมประวัติ Canvas ถึง 03a2f50, f2cdd71, 8454e3d, d40fbf0 และ d1e880f แล้ว ตรวจพบ 99/99 commit ใน HEAD reflog ก่อนบันทึกรายงานและ 29/29 พาธจากทะเบียนเดิมอยู่ใน main ไม่มีไฟล์ชนระหว่างรวม Canvas กับ origin/main ที่ 111d6cb ไม่ push
- ใช้ QA-HARD13 โครงการเดิม 69c93915-ef88-4187-872e-01cf1423b5a1 สเปก c97844a0-0639-4f88-844b-e2d438610caa รอบ e8c10ed3-c0b1-494c-8285-f961c8e01c16 เท่านั้น ตัวเลขรอบ e8c5707e เป็นประวัติ ตรวจหลักฐาน scratch/p28-draft-rates-1213/issueHard13/revision3/verified.json และไฟล์ brief-input.txt ในโฟลเดอร์เดียวกันก่อนทำต่อ ห้ามเปิดโครงการใหม่เพื่อแก้ซ้ำ
- แก้การส่งต่อ HALL-02 ขนาด 5.3 ม. ด้วยกลไกเก็บข้อมูลเดิมของ SpecService รวมกรณีทวน Brief และเปลี่ยนค่าโซลาร์ เฮดปั๊มหรือมุมเหนือ คงการตรวจผังหากแก้ขนาดจริง ชุดทดสอบล่าสุดฝั่งหลังบ้านและการทวน Phase 1–4 รวม 350 ผ่าน หน้าเว็บรอบนี้ 208 ผ่าน ตรวจส่งออก 32 ไฟล์และเอกสารเจ้าของ 17 รายการตาม manifest
- งานเร่งด่วนในข้อ 29 และ 32 ราคาตัวอย่างแผง 550 W และอินเวอร์เตอร์ 5 kW ถูกนำไปรวมกับงาน 575 W และ 8.315 kW ไม่ถูกต้อง 140,700 บาท ห้ามใช้งานยอด 897,106.53 บาท ต้องกันรายการไม่ตรงสเปกและออกเอกสารใหม่ ตรวจครบทุกข้อใน src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md


## 2026-12-13 20:02:09 ICT · Canvas Detail · ทวน Brief ภาษาไทย · ทะเบียน 13/40

หลักฐาน d1e880f ใน scratch/p28-draft-rates-1213/issueHard13/revision2/verified.json ของรอบ e8c5707e ตรวจ SHA-256 ส่งออก 32 ไฟล์, PDF/A 19 ไฟล์ 58 หน้า, DXF 6 ไฟล์ไม่มีข้อผิดพลาดของโครงสร้างไฟล์, IFC 37 แนวท่อ 10 สุขภัณฑ์. Excel 16 เปิดอ่าน 10/10 จริงและมีแคช 983 สูตร. วงจร 20 รหัสตรง SLD ตารางโหลด BOQ และ CAD. โปรไฟล์ตู้ 1 เฟสถูกกันไว้เป็นข้อมูลเปรียบเทียบเพราะโหลดจริง 3 เฟส. ยอดมีราคา 98 แถว 916,006.53 บาทรวม VAT ส่วนรอราคา 31 แถวต้นทางและ 6 แถวขยาย. ใน 37 แถวมีราคาเทียบ 34 แถวภาคเหนือ 407,669.49 บาทก่อน VAT แยกออกจากราคาใช้งานจริง. ชุด owner สำเร็จ ส่วน engineer HTTP 403 และ contractor HTTP 409. ยังมี 9 แผ่นไม่ผ่าน E-SLD, RCP-F1, รูปตัด 2, รูปด้าน 4 และ ROOF-PLAN ห้ามลดเกณฑ์

งานหลัง d1e880f เพิ่มตัวอ่านภาษาไทยและตัวเลือกในช่องเดิม แก้การใช้ค่าตั้งต้นทับค่าศูนย์ ชุด hard-thsuite 234 ผ่านในเครื่อง. การทวน API แบบย้อนกลับอัตโนมัติพบ 422 แม้ส่ง Brief เดิมเพราะคำสั่งทวนผ่านแชตไม่ได้ส่งต่อการขยาย HALL-02 จาก 4 เป็น 5.3 เมตร ตรวจพบใน replaylog.log. ตรวจการใช้เส้นทางเดิมของ SpecService ก่อน commit และยืนยันจำนวนรอบคง 3 รายการในโครงการเดียว. คงสถานะส่งก่อสร้าง FAIL ไม่ปิดหมายเลขเพิ่มจากกรณีจำลอง

## 2026-12-13 19:48:49 ICT · Canvas Detail · local main d40fbf0 · QA-HARD13 รอบแก้

คำสั่งล่าสุดให้รวมทุกงาน Canvas Detail ลง main ในเครื่อง เป็นข้อยกเว้นที่ยกเลิกข้อห้าม commit ก่อนหน้า ไม่รวมโฟลเดอร์ SCAFFOLD ธรรมดา, ไม่ push หรือ deploy. หลักฐานก่อนรวม verified.json 19:22 ใช้เป็นประวัติเท่านั้น ไม่รีเซ็ต HEAD ย้อนหลัง

- f2cdd71 รวม 108 ไฟล์งานเดิมและปัจจุบัน, 8454e3d รวม origin/main ณ 111d6cb, d40fbf0 แก้การส่งค่าหลังคาโซลาร์และฐานรากพร้อมชุดทดสอบ รวมไฟล์ QA Phase 1–4 อีก 5 ไฟล์. main และ codex/phase28-engineer-ready-cad ตรงกัน ณ d40fbf0 ไม่พบ conflict. ชุดหน้าเว็บ 208 ผ่าน หลังแก้ solar/column 101 ผ่านและ Phase 1–4 อีก 12 ผ่าน
- โครงการ QA-HARD13 รหัส 69c93915-ef88-4187-872e-01cf1423b5a1 ร่างจำลองเพียงกรณีเดียวในฐานทดสอบเดิม ไม่รวม T1–T6. รอบ dd637dbe ล้มเหลวเพราะพื้นที่หลังคาและ column_basis, 9a91069a รวมหลังคาโรงรถผิด เก็บเป็นประวัติ ห้ามใช้ส่งมอบ. ใช้เฉพาะ e8c5707e-4c0d-402c-a83a-26d011dbc6f1 ใต้ scratch/p28-draft-rates-1213/issueHard13/revision2 ต่อเท่านั้น ตรวจบันทึก hard-docs.log ใน backlog27 ก่อนเรียกส่งออกซ้ำ
- สเปกเดิม 2 ชั้น 4 ห้องนอน 3 ห้องน้ำ 6 คน 2 คัน แอร์ 5 โหลด 3 เฟส 20 วงจร โซลาร์ 19 แผง ปริมาณประเมินพื้นที่หลังคาหลัก 119.79 ตร.ม. ก่อนข้อจำกัดการติดตั้ง. ดิน 120 kPa เป็นสมมติฐานภาคเหนือ ยังขาดผลจริง. พบแนวท่อ 6 ช่วงซ้อนพื้นที่ทำงานในแปลนเท่านั้น ขาด z 160 จุดจาก 40 ช่วงรวมท่อสัญลักษณ์ 3 ช่วง จึงไม่ผ่านส่งก่อสร้าง. ยังต้องตรวจรับไฟล์ส่งออกรอบแก้และสถานะ release. ห้ามนับคะแนนแยกนี้ไปเพิ่มทะเบียนเดิม

## 2026-12-13 19:36:23 ICT · Canvas Detail · รวม main และทดสอบ Brief ยาก 1 กรณี

เจ้าของงานสั่งเพิ่มการทดสอบ Brief จำลองที่ซับซ้อนหนึ่งกรณีในระบบเดิม และรวมสิ่งที่แก้จากรอบปัจจุบันกับก่อนหน้าเข้า main ในเครื่อง คงกฎห้ามซ้ำ ใช้รหัส QA-HARD13 และ scratch/p28-draft-rates-1213/issueHard13 ตรวจการมีอยู่ก่อนสร้างทุกครั้ง ห้ามรวมผลกับ T1–T6 และ T2Thai

เริ่มที่ 03a2f50 ลายนิ้วมือซอร์ส 23 หลักฐาน 44 และเอกสารส่งต่อ 5 ตรงกับ verified.json เวลา 19:22:58 ก่อนอัปเดตครั้งนี้ local main f3eaa82 เป็นบรรพบุรุษของ Canvas Detail และตรวจ origin/main ได้ 111d6cb กำลังตรวจงานที่ยังไม่ commit ไฟล์ประกอบและประวัติเก่าก่อนรวม ทะเบียน 13/40 คงเดิม ไม่มีสิทธิ์ปล่อยก่อสร้างหรือ push ในงานนี้

## 2026-12-13 19:22:42 ICT · Canvas Detail · 13/40 · ตรวจ 27 ข้อแล้ว คงการระงับส่งก่อสร้าง

**FAIL — ไม่ผ่านเกณฑ์ส่งก่อสร้าง ปิดเต็ม 13/40 เท่าเดิม ตรวจส่วนที่ทำได้ครบ 27 หมายเลข** อ่านตารางผลล่าสุดใน src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md รายงาน 18:50 และก่อนหน้าเป็นประวัติ

- ใช้ D:/Linux_Work/SCAFFOLD_canvas_detail บน codex/phase28-engineer-ready-cad ฐาน 03a2f50 แก้ไฟล์จริง ไม่ commit ไม่ push ไม่เปลี่ยนข้อมูลบนระบบจริง ไม่มีรอบออกแบบใหม่ เก็บประวัติ Obsidian ก่อนเขียน ตรวจ git diff เทียบ scratch/p28-draft-rates-1213/backlog27/verified.json ก่อนแก้ ห้ามลงแพตช์ซ้ำ
- แก้ src/backend/app/services/ ที่ mep_design_basis.py, generators/schedule_generator.py, mep_materializer.py, bim_lapin/sanitary_coordination.py, calculators/estimate_reference.py และ generators/estimate_review.py ทดสอบใน src/backend/tests/ ที่ unit/test_phase28i_estimate_review.py, unit/test_phase28i_coordination_closeout.py, unit/bim_lapin/test_sanitary_ifc.py และ services/test_phase27_electrical_models.py
- ผลทดสอบหลังบ้าน 1,180 กรณีไม่ซ้ำ ใช้ผลล่าสุดตามชื่อเต็ม ครบชุดเดิม 495 ก่อนแก้พบ red-din 6, red-axis 8, red-bill 8, red-way 2 กรณีล้มเหลว หลังแก้รวม green-din, green-axis, pump-verapdf, site-cad, green-bill, remaining-1918 green-way และ way-regression พบความจุ 1 โมดูลเคยผ่านผิด 1 กรณี จึงแก้และทวนกรณีที่เกี่ยวข้องผ่าน 10/10 ส่วนชุดปั๊มครั้งแรกขาดการตั้งค่า veraPDF จึงทวนชุดปั๊มครบ 18 ผ่าน Ruff และ git diff --check ผ่าน 10 ไฟล์ mypy ผ่าน 6 ซอร์สตามค่าตรวจโครงการ ไม่รันชุดเว็บซ้ำ
- ยืนยัน JSON หมวด 6 ตรงข้อมูลในโปรแกรมและ SHA รายงานเจ้าของงานเท่ากับสำเนาในโครงการ ทวนตารางโหลด SLD และ IFC จากฐานท้องถิ่นอ่านอย่างเดียว 7 รอบเดิมในหน่วยความจำ ไม่ทับไฟล์ออกแบบ ชุดไทยใช้ issueT2ready/T2Thai รอบ 07aa1072-9d4b-44e0-9ff9-f91a49ed607e เท่านั้น
- หลักฐาน integration-verified.log, run-files-1912.json, regional-1914.json, spatial-1914.json, excel-native.log, excel-csv.log และ excel-old.log ใต้ backlog27/ ไฟล์ส่งออกเดิม 36+32 ตรงใบกำกับ ชุดไทย 57 แถวรวม 433,432.43 บาทรวมภาษี ส่วน 21 แถวอ้างอิง 304,566.63 บาทก่อนภาษี ห้ามรวมกัน
- ทำต่อจาก 03 ผูกผังจริงกับ _resolve_panel_basis และทวน 02/18 ห้ามสร้างตำแหน่งจากเลขวงจร หากยังไม่มีผังให้ทวนข้อถัดไปตามทะเบียน โดยเฉพาะ 05/06/08 ขาดระดับท่อ 636+59 จุด และ 27 เกณฑ์รายแผ่น CAD ค้าง 9 แผ่น ข้อ 36 รุ่นโปรแกรมบนเครื่องไม่ตรงเป้าหมาย ข้อ 10/37 คงสิทธิ์ส่งมอบแบบเดิม

## 2026-12-13 19:10:29 ICT · Canvas Detail · 13/40 · ตรวจ 02/03/18 และ 04–08/17

**สถานะระหว่างทำ 13/40 ยังไม่ปล่อยก่อสร้าง** ต้นทาง 03a2f50 เทียบ verified.json ก่อนแก้ ซอร์ส 20/20 หลักฐาน 15/15 และรายงานค่ากลางตรง SHA ต้นฉบับ เอกสารส่งต่อ 5 ฉบับเปลี่ยนหลังบัญชี 18:42 ตามรอบ 18:50 ห้ามย้อนแพตช์ ใช้ diff ปัจจุบัน

- 02/03/18 แก้ mep_design_basis.py, generators/schedule_generator.py และ test_phase28i_estimate_review.py ตรวจเฟส แรงดัน ขั้ว รหัสซ้ำ ความจุแยกแถว ไม่เดาช่องจริง red-din 6 fail ก่อนแก้ green-din 221 ผ่าน หลักฐานอยู่ใน scratch/p28-draft-rates-1213/backlog27/
- din-replay.log อ่าน T2Thai 07aa1072-9d4b-44e0-9ff9-f91a49ed607e ในเครื่องแบบอ่านอย่างเดียว คำนวณตารางโหลดในหน่วยความจำ ลายนิ้วมือโมเดลไฟฟ้าตรง ZIP เดิมทั้งคู่ ปฏิเสธจำนวนวงจรผิด แบบ B เมื่อใช้ 2M แถวบนรวมเมน 16/12 ล่าง 6/12 C-08 รอจัดแถว รวม 24/24 ค้างผังจริง 11 วงจร ไม่ทับไฟล์ส่งมอบ
- 04/05/17/08/06/07 ทวน mep_materializer.py, bim_lapin/sanitary_coordination.py, mep_design_basis.py เพิ่มตรวจช่วงท่อที่ทราบระดับแม้ช่วงอื่นยังขาด และผูกลำดับจุดกับสุขภัณฑ์ในข้อมูลใหม่ ตรวจ test_phase28i_coordination_closeout.py, bim_lapin/test_sanitary_ifc.py ผล green-axis 174 ผ่าน 1 ขาดการตั้งค่า veraPDF ต้องรันต่อ ไม่มีการเพิ่มระดับจริง
- ทำต่อจาก 07 ตั้งค่าเครื่องตรวจ PDF แล้วทวน site-cad, ราคาและสิทธิ์ คงทะเบียนทั้ง 27 ข้อและผลปิดเต็มเดิม

## 2026-12-13 18:50:21 ICT · คำสั่งถึงผู้รับช่วง · ทำในไฟล์จริงและปิดให้ครบทั้ง 27 ข้อ

> **รับงานต่อจากจุดล่าสุดในโครงการเดิม แก้ซอร์สจริงในเครื่อง ทดสอบ บันทึกผลรายข้อ และทำข้อที่ยังทำได้ต่อทันทีจนตรวจครบ 27/27** ตัวเลข 02, 03 และ 18 คือจุดเริ่มงาน ให้ทำต่อจนครบทุกกลุ่ม ห้ามหยุดเมื่อเขียนแผน เก็บหลักฐานอย่างเดียว หรือจบเพียงกลุ่มแรก
>
> ใช้ค่ากลางและราคากลางที่เจ้าของงานให้สำหรับปิด 27 ข้อนี้เท่านั้น ห้ามสร้างบ้าน ตัวอย่าง HTML โปรเจกต์ สาขา worktree ตัวคำนวณ หรือตัวส่งออกซ้ำ ห้ามสลับรอบงาน ห้ามทับงานเดิม ห้ามนำแพตช์เก่ามาลงซ้ำ

### ลำดับที่ต้องทำต่อเนื่อง

1. **02 → 03 → 18** อุปกรณ์ป้องกัน ตู้ LP-1 และเอกสารไฟฟ้า
2. **04 → 05 → 17 → 08 → 06 → 07** พื้นที่ตู้ แนวท่อ สุขภัณฑ์ IFC จุดชนและปั๊ม
3. **01 → 09 → 23 → 21 → 22 → 24 → 25 → 27** ฐานราก ค่าเริ่มต้น ผัง หลังคา ชายคา ช่องเปิด บันไดและแผ่น CAD
4. **19 → 20 → 28 → 29 → 32** โคมไฟ เครื่องปรับอากาศ ปริมาณ ราคาและบัญชีกลาง
5. **34 → 35 → 36 → 10 → 37** ภาษา งานพิมพ์ การเปิดโมเดล การอนุมัติ และสิทธิ์ส่งมอบ คงการตรวจสิทธิ์และข้อจำกัดการส่งมอบไว้ทุกขั้น

### วิธีปิดแต่ละข้อ

- อ่านกฎใน Obsidian และ AGENTS.md ก่อนเริ่ม ตรวจ git status, git diff, HEAD และลายนิ้วมือไฟล์ใน scratch/p28-draft-rates-1213/backlog27/verified.json เทียบกับ CHECKPOINT, STATE และทะเบียนล่าสุด รักษางานบนสาขา codex/phase28-engineer-ready-cad ที่ D:/Linux_Work/SCAFFOLD_canvas_detail ตรวจส่วนต่างก่อนทำต่อทุกครั้งที่หลักฐานเปลี่ยน
- เปิดไฟล์จริงตามตารางด้านล่าง ไล่สาเหตุจากต้นทางถึงเอกสาร แก้ในทางเดินข้อมูลเดิมเมื่อพบข้อผิดพลาด ห้ามจบด้วยโค้ดในแชตหรือไฟล์ทดลอง ตรวจทั้งกรณีถูก กรณีต้องปฏิเสธ และผลกระทบต่อข้อที่ผ่านแล้ว เมื่อโค้ดเดิมถูกต้องให้พิสูจน์ด้วยผลทดสอบโดยไม่แก้เพื่อให้เกิดส่วนต่าง
- ตรวจงานส่งออกจากไฟล์ที่เปิดอ่านจริง ดู CAD เทียบ PDF ด้วยตา ทวน IFC และสูตร Excel ตามขอบเขตข้อเดียวกัน แยกหลักฐานตามโครงการ สเปกและรอบงาน ใช้ชุดเดิมก่อน สร้างหลักฐานเพิ่มเติมเฉพาะที่จำเป็นต่อการทดสอบการแก้ ห้ามสร้างรอบออกแบบซ้ำหรือใช้ผลเก่ารับรองโค้ดใหม่
- **แยกผลสองระดับ** ปิดระดับโปรแกรมเมื่อผ่านเงื่อนไขแบบร่างของข้อนั้นครบ บันทึกแยกจากผลรับรองก่อสร้าง ค่าร่างต้องมีแหล่ง หน่วย รุ่น และไม่ทับข้อมูลลูกค้า คำนวณร่างได้ก่อน มีผลจริงแล้วจึงตรวจรับรอง ห้ามใช้ราคาอ้างอิงแทนราคายืนยัน ห้ามอนุมานข้อมูลหน้างานเป็นข้อเท็จจริง
- บันทึกในทะเบียนเดิมทุกครั้งที่เปลี่ยนสถานะ ระบุเลขข้อ สิ่งที่แก้ ไฟล์ ผลทดสอบจริงและกรณีปฏิเสธ เลขรอบ หลักฐาน ผลระดับโปรแกรม ผลรับรอง และส่วนที่ยังขาด นับเลขข้อไม่ซ้ำ แยกผลรวมสองระดับ ห้ามนับจำนวนชุดทดสอบหรือไฟล์เป็นจำนวนข้อที่ปิด
- เมื่อขาดข้อมูลจริง ให้ระบุค่าหรือเอกสารที่ขาดเป็นคำถามรายข้อ ทำส่วนที่เหลือได้ทันที แล้ววนกลับเมื่อมีข้อมูล ห้ามรอจนทั้งคิวหยุด และห้ามปิดแทนด้วยการลดเกณฑ์ หากต้องส่งต่อให้ระบุข้อปัจจุบัน ไฟล์ที่ต้องเปิดต่อ และการทดสอบถัดไป
- อัปเดต CHECKPOINT, STATE และ handoff ทุก 20 นาทีและก่อนส่งต่อ เก็บประวัติ Obsidian ก่อนเขียน คงกฎ 5 ข้อบนสุด ห้ามเขียน Neon, push, ใช้ Hosted CI หรือ deploy เอง

### จุดเริ่มจากไฟล์จริงของข้อ 02, 03 และ 18

ฐานหลักฐานอยู่ที่ scratch/p28-draft-rates-1213/ ใช้รายชื่อรอบใน backlog27/verified.json เท่านั้น

- ชุดไทยที่ถูกต้องคือ `issueT2ready/T2Thai` รอบ `07aa1072-9d4b-44e0-9ff9-f91a49ed607e` ใช้ตรวจ 11 วงจรแยกต่างหาก **ห้ามใช้** `issueFinal/T2Thai` รอบ `c212e3b1-eea5-4fee-9fc8-eb4e925c518a` แม้ชื่อท้ายตรงกัน
- ชุดหกแบบใน `issueFinal` ใช้เฉพาะ T1–T6 ตามรายชื่อที่ตรึงไว้ ตรวจ 96 วงจร ห้ามนำชุดไทยไปรวม ในโฟลเดอร์ชุดนี้พบ BOQ-ELEC แต่ไม่มีตารางโหลดและ SLD ครบเป็นคู่ ต้องตรวจจากหลักฐานของรอบเดียวกัน
- เริ่มที่ `calculators/electrical_document.py`, `generators/electrical_models.py`, `generators/electrical_panel_workbook.py` และ `generators/sld_generator.py` เทียบรายวงจรกับ BOQ-ELEC.xlsx, LOAD-SCHEDULE.xlsx, SLD.pdf, E3.pdf, E4.pdf และ FLR-PLAN-PDF.pdf แล้วเปิด E-ELECTRICAL.dxf ภายใน FLR-PLAN-DXF.zip เทียบตำแหน่งและผังตู้ ทดสอบกรณีผิดชนิด ผิดพิกัด ข้อมูลขาดและคนละรอบ

### ผลตรวจต้นทางก่อนส่งต่อ

ยืนยันลายนิ้วมือซอร์ส 20 ไฟล์และหลักฐานเดิม 15 ไฟล์ตรงกับบัญชีเวลา 18:42 ตรวจใบกำกับไฟล์ไฟฟ้า 7 ไฟล์ของชุดไทยและ BOQ-ELEC 6 ไฟล์ของหกแบบ รวมทั้งทดสอบปฏิเสธชุดไทยเก่าที่ชื่อซ้ำ ตรวจ ZIP เปิดได้และรหัสโครงการ สเปก รอบงานใน manifest ตรงกัน

**ข้อ 03 ยังเปิดอยู่** ใน ZIP ชุดไทย ข้อมูล 10 ฟิลด์ต่อวงจรของ `proofs/panel_schedule_model.json` และ `proofs/electrical_topology_model.json` ตรงกันทั้ง 11 วงจร แต่ `panel_layout.circuit_slots` ว่างและ `unplaced_circuit_ids` มีครบทั้ง 11 รหัส การที่สองไฟล์ตรงกันจึงยังไม่พิสูจน์ว่าจัดตู้ครบ

ผู้รับช่วงให้เริ่มจาก `apply_preliminary_panel` ใน `mep_design_basis.py` เทียบ `_resolve_panel_basis` ใน `generators/electrical_models.py` ตรวจข้อมูลช่องวงจรจริงกับจำนวนโมดูลแยกกัน ห้ามเติมหมายเลขช่องติดตั้งจากลำดับแถวหรือจากราคาสินค้า ทวนกรณีผังขาด ผังซ้ำ ช่องเกิน จำนวนโมดูลไม่พอ และผู้ใช้กำหนดผังเอง ตรวจการแสดงผลไฟล์จริงก่อนปิด

### ตารางเดียวสำหรับทำงานต่อทั้ง 27 ข้อ

ไฟล์เริ่มตรวจในคอลัมน์สุดท้ายเป็นจุดเข้าไปดูข้อมูล ไม่ใช่ข้อสรุปว่าต้องเปลี่ยนทุกไฟล์ ลิงก์อ้างจากเอกสารนี้ไปยังโค้ดจริง ผลทดสอบด้านล่างยังเป็นผลของรอบเดิม ไม่ได้นับเพิ่มจากการส่งต่อ

**ปิดเต็ม 13/40 เพิ่ม 0 ค้าง 27 ข้อ** ตำแหน่งของ T2 ในงานนี้คือข้อมูลทดสอบที่มีอยู่แล้ว หน้า HTML หรือเอกสารเก่าไม่ใช่หลักฐานปิดข้ออื่น ข้อความด้านล่างที่มีเวลาก่อนคำสั่งนี้เป็นประวัติ

ใช้ [รายงานค่ากลางที่ได้รับ](SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md) ประกอบ [ทะเบียนปัญหาและเกณฑ์ปิดเดิม](PHASE28I_ISSUE_REGISTER_20261212.md) เลขหมวดในตารางอ้างถึงรายงานของเจ้าของงาน คอลัมน์ที่สามแยกผลตรวจรอบนี้กับแนวทางใช้ข้อมูลเดิม ไม่มีข้อใดผ่านเพียงเพราะมีราคา

| ข้อ | งาน | หลักฐานหรือวิธีใช้ค่ากลาง | สิ่งที่ยังต้องตรวจเพื่อปิด | ไฟล์เริ่มตรวจ |
| --- | --- | --- | --- | --- |
| 02 | อุปกรณ์ป้องกัน | ตรวจข้อมูล 96 วงจร ห้ามแทนด้วย MCB หรือสลับตู้เพราะมีราคา | รอรุ่น ขั้ว พิกัดตัด และราคาตรงสเปกทุกวงจร | [electrical_document.py](../../backend/app/services/calculators/electrical_document.py) |
| 03 | ตู้ไฟ | ใช้หมวด 2 แยกตู้แบบ A และ B ในการเทียบ | ทวนผังช่อง โมดูลสำรอง เมน บัส และตารางโหลดกับแบบตู้และ BOQ | [mep_design_basis.py](../../backend/app/services/mep_design_basis.py) |
| 18 | แบบไฟฟ้า | ใช้ข้อมูลตู้จาก 03–04 | ทวน PDF, DXF และ ZIP รอบเดียวกัน รวมเส้นทางและผนัง | [electrical_panel_native_proof.py](../../backend/app/services/generators/electrical_panel_native_proof.py) |
| 04 | พื้นที่ตู้ | ตรวจขนาดสมมติบนผนังตามชั้น ขอบห้อง เสา และการกวาดบานประตู | รอขนาดติดตั้งและพื้นที่ทำงานจริง รวมระยะด้านสูง | [electrical_placement_model.py](../../backend/app/services/electrical_placement_model.py) |
| 05 | ความลาดท่อ | ตรวจทีละช่วงย่อย แยกระดับศูนย์ ข้อมูลขาด และแนวดิ่ง | รอระดับ 636 จุด ทวนท้องท่อและปลายทาง | [sanitary_route_model.py](../../backend/app/services/generators/sanitary_route_model.py) |
| 17 | สุขภัณฑ์ | ราคาหมวด 3.4 ใช้แยกรายการอุปกรณ์ | ตรวจจุดต่อ ดักกลิ่น ช่องล้างท่อ และระยะบริการ | [sanitary_fixture_profile.py](../../backend/app/services/sanitary_fixture_profile.py) |
| 08 | IFC | ปฏิเสธการอ้างแนวแกนสามมิติเมื่อไม่มีแนวที่บันทึกไว้ | ตรวจรูปทรงจริง จุดต่อ และรหัสเมื่อมีระดับครบ | [sanitary_coordination.py](../../backend/app/services/bim_lapin/sanitary_coordination.py) |
| 06 | จุดชน | คัดกรองแนวแกนทาบตู้และพื้นที่ทำงาน แยกกรณีไม่รู้ระดับ | รอผิวท่อ ระยะเผื่อ ปลอกและจุดผ่านคาน พื้น ฝ้า รางสาย | [mep_materializer.py](../../backend/app/services/mep_materializer.py) |
| 07 | ปั๊ม | เทียบโหลดสองระบบกับหมวด 3.4 ไม่ใช้รุ่น 250 วัตต์แทน 291.8 วัตต์ | รอรุ่นและกราฟอัตราไหลกับเฮด | [pump_calculation_model.py](../../backend/app/services/generators/pump_calculation_model.py) |
| 01 | ดินและฐานราก | ทดสอบค่าร่าง 6 ภาคตามหมวด 1 พร้อมสถานะสมมติฐาน | รอข้อมูลแปลง ผลดิน และตรวจฐานร่วมแยกตำแหน่ง | [profile_v2.py](../../backend/app/services/calculators/civil_v2/profile_v2.py) |
| 09 | ค่าเริ่มต้น | ตรวจแหล่งและรุ่นค่าดินร่าง | ตรวจแรงดันและตัวนำเฉพาะโครงการตามหมวด 2.2 และ 5.1 | [design_runs.py](../../backend/app/services/design_runs.py) |
| 23 | ผังที่ดิน | ภูมิภาคใช้ประกอบค่าร่างเท่านั้น | รอแนวเขต เขตทาง ระดับ และระยะร่นจริง | [site_plan_generator.py](../../backend/app/services/generators/site_plan_generator.py) |
| 21 | โครงและน้ำฝน | ไม่ใช้ราคามุงหลังคาแทนรายละเอียดโครงสร้าง | ตรวจที่รองรับ ราง ทางลงน้ำ และรูปตัดเทียบ IFC | [roof_framing_draft.py](../../backend/app/services/calculators/roof_framing_draft.py) |
| 22 | ชายคา | ตรวจขอบเขตราคาหมวด 3.2 ก่อนใช้ | ทวนรายละเอียดและปริมาณสุทธิแยกจากงานมุง | [architectural_finish_takeoff.py](../../backend/app/services/generators/architectural_finish_takeoff.py) |
| 24 | ประตูห้องน้ำ | คงการแยก D03 ออกจากประตูชนิดอื่น | ทวนวงกบ ธรณี ทับหลัง ฮาร์ดแวร์และทิศเปิดตามหมวด 3.2 | [door_window_schedule_generator.py](../../backend/app/services/generators/door_window_schedule_generator.py) |
| 25 | บันได | ใช้กรณีเดิมที่มีบันไดเท่านั้น | ตรวจท้องโครง ผิวสำเร็จ ราว ระยะผ่านกับแบบและ IFC | [stair_section_proof.py](../../backend/app/services/generators/stair_section_proof.py) |
| 27 | แผ่น CAD | ยังไม่ปิด 9 แผ่นจากเกณฑ์เดิม | ทวน 03, 18, 21–25 แล้วตรวจภาพและมิติรายแผ่น | [drawing_sheet_scorecard.py](../../backend/app/services/generators/drawing_sheet_scorecard.py) |
| 19 | โคมและสาย | ใช้หมวด 3.3 กับ 6 ตรวจคำว่าชุดและชิ้น | ยืนยันสเปกโคม ระดับ ตำแหน่ง และเส้นทางเดินสาย | [electrical_placement_model.py](../../backend/app/services/electrical_placement_model.py) |
| 20 | เครื่องปรับอากาศ | ตรวจห้อง กำลัง และขนาดก่อนจับคู่ราคา | ตรวจประสิทธิภาพรายรุ่น ตำแหน่งคอยล์ร้อนและระยะซ่อม | [hvac.py](../../backend/app/services/calculators/hvac.py) |
| 28 | ปริมาณ | แสดงคำเตือนแนวท่อใน Excel โดยไม่บวกราคา | ตรวจข้อต่อ อุปกรณ์แขวน ระยะทาบ เศษและแบบหล่อ | [quantity_evidence.py](../../backend/app/services/calculators/quantity_evidence.py) |
| 29 | ราคา | ทดสอบสมมติฐานราคา 84 กรณี ครบทุกแถวที่รอในชุดเดิม | รอราคาที่ตรงชนิด หน่วย งวดและขอบเขต ไม่ถัวส่วนต่าง | [estimate_reference.py](../../backend/app/services/calculators/estimate_reference.py) |
| 32 | บัญชีกลาง | เทียบข้อมูล 76 รหัสกับ Neon แบบอ่านอย่างเดียว แสดง 11 หมวด | สถานะต้นทางยังไม่ยืนยัน ต้องตรวจประสิทธิภาพและราคาตามรุ่น | [catalog.py](../../backend/app/schemas/catalog.py) |
| 34 | ภาษา | ปรับชื่อหมวดและคำเตือนให้เข้าใจง่าย | ตรวจข้อความและรหัสในชุดส่งมอบจริง | [estimate_review.py](../../backend/app/services/generators/estimate_review.py) |
| 35 | งานพิมพ์ | คงผลตรวจดิจิทัลเดิมแยกชุด | รอพิมพ์สีจริงและทวนฉบับขยาย | [cad_preliminary_review.py](../../backend/app/services/generators/cad_preliminary_review.py) |
| 36 | การเปิดโมเดล | เกณฑ์อยู่ในรายงานหมวด 5.3 | ทดสอบ Lapin บนเครื่องเป้าหมาย วัดจำนวนวัตถุ เวลาเปิดและเฟรมจริง | [lapin_intent_writer.py](../../backend/app/services/bim_lapin/lapin_intent_writer.py) |
| 10 | การพิจารณา | ผูกลายเซ็นกับรอบงาน ตรวจเงื่อนไขรายสาขา ลายเซ็นเก่าไม่ปลดล็อก | ทวนคิวจริงและหลักฐานสำรวจหรือดินของข้อมูลเก่าแยกต่างหาก | [engineer_signoff.py](../../backend/app/services/engineer_signoff.py) |
| 37 | สิทธิ์ส่งมอบ | ยืนยันว่าชุดผู้รับเหมายังถูกล็อกครบ 7 รอบเดิมในเครื่อง | รอทดสอบสิทธิ์บนระบบจริงเมื่อได้รับอนุญาต | [package_bundles.py](../../backend/app/services/package_bundles.py) |


### งานย่อยที่ตรวจผ่านในเครื่อง

- ข้อ 10 และ 37 แก้คิวพิจารณา หน้าลงนาม และการเปิดชุดผู้รับเหมาใน engineer_signoff.py, package_bundles.py, sign_offs.py และ App.tsx ผลอนุมัติไม่ข้ามรอบ ข้อมูลร่างภูมิภาคไม่ปลดล็อกชุดก่อสร้าง การคำนวณร่างไม่ต้องมีลายเซ็น
- ข้อ 29 และ 32 เทียบข้อมูลหกแบบ 174 แถว แยกจาก T2 ภาษาไทย 21 แถวใน estimate_reference.py และ estimate_review.py แบบ A เทียบได้ 110 และ 15 แถวตามลำดับ แบบ B เทียบได้ 163 และ 21 แถวตามลำดับ ส่วนต่าง 53 วงจรเกิดจากแบบ A ไม่มีรุ่น 6 แอมป์ที่ตรงในบัญชี รายการที่ยังไม่จับคู่ทั้งสองแบบเป็นปั๊ม 5 และงานมุง 6 แถว ยอดอนุมัติเพิ่ม 0 บาท ไม่เปลี่ยนฐานราคา แก้การแสดงหมวดใน catalog.py และหน้าเว็บ
- ข้อ 04–06, 08 และ 28 ตรวจพื้นที่บนผังและแนวแกนใน electrical_placement_model.py, design_runs.py และ mep_materializer.py แสดงข้อเตือนใน boq_generator.py ตรวจที่มาของแนวสามมิติใน sanitary_coordination.py ตรวจในหน่วยความจำทั้งสองโปรไฟล์ หกแบบมี 150 แนวฉายไม่ทับเขตตู้ตามแบบอ้างอิง 15 แนวเป็นสัญลักษณ์ ขาดระดับ 636 จุด T2 ไทยตรวจต่างหาก 15 แนว ขาด 59 จุด ผลนี้ไม่ยืนยันระยะปลอดภัยสามมิติหรือความเหมาะสมของตู้จริง

### หลักฐานตรวจซ้ำและงานต่อ

เก็บผลรวมไว้ใน scratch/p28-draft-rates-1213/backlog27/ ใช้ verified.json ตรวจสาขา รายชื่อไฟล์ ลายนิ้วมือไฟล์ และเลขรอบงานรายโครงการก่อนทำต่อ ฐาน 03a2f50 ไม่มีงานทดสอบรอบนี้ค้าง ไม่มีการสร้างบ้าน รอบงาน สาขา หรือสำเนาโครงการเพิ่ม ไม่มีการแก้ Neon ส่งโค้ด หรือเผยแพร่

- joined.xml ผ่าน 495 กรณีไม่ซ้ำ รวมกรณีปฏิเสธข้อมูลผิด ชุดย่อย 74 และ 99 อยู่ในการตรวจที่เกี่ยวข้อง ไม่บวกซ้ำ เว็บผ่าน 208 กรณี คอมไพล์ ตรวจรูปแบบและสร้างแพ็กเกจสำเร็จ Ruff ผ่าน MyPy ผ่าน 12 โมดูลตามการตั้งค่าโครงการ ตรวจส่วนต่าง Git ผ่าน
- check2.json ตรวจราคาและสมมติฐานดินในหน่วยความจำ 72 กรณีและ 12 กรณีแยกกัน ไม่ได้รันออกเอกสารใหม่ 84 ชุด ส่วน spacecheck.json ตรวจแนวท่อตามรอบจริง และ catalog-read.json เก็บข้อมูลเทียบ 76 รหัส ไม่อ้างผลชุดทดสอบเก่า 300 ข้อบนซอร์สปัจจุบัน
- สคริปต์ตรวจวันที่ 12 ธ.ค. ไม่ผ่านเพราะเทียบไฟล์กับรุ่นก่อนหน้า เมื่อจบรอบพบ 11 จาก 15 ไฟล์ต่างจากรุ่นนั้น ห้ามนำแพตช์เก่ามาทับหรือใช้งานเก่ารับรองซอร์สใหม่
- ทำต่อตามทะเบียน เริ่มทวนข้อ 02/03/18 ร่วมกันจากข้อมูลวงจร ตารางโหลด แผนผังตู้ และรายการราคาเดิมที่ผูกรอบเดียวกัน แยกข้อที่รอข้อมูลจริงและเดินหน้าข้อที่ตรวจได้โดยไม่ตั้งค่าเอง

## 2026-12-13 18:23:29 ICT · กลับมาปิดทะเบียน 27 ข้อตามคำสั่งเจ้าของงาน · ปิดเต็ม 13/40

ให้ใช้ค่ากลางเป็นหลักฐานประกอบแต่ละข้อ ห้ามข้ามขั้นไปออกบ้านใหม่หรือใช้ผลออกไฟล์แทนการปิดข้อ ตรวจพบข้อ 10/37 อ่านลายเซ็นจากรุ่นสเปก ไม่ผูกกับรอบคำนวณที่ส่งมอบ จะเพิ่มการตรวจในคิวและตอนดาวน์โหลด จากนั้นตรวจ 02/03/07/20/29 กับข้อมูล T1–T6 ที่ตรึงแล้ว แยกเกณฑ์โปรแกรมจากข้อมูลจริง

เริ่มที่ 03a2f50 บนสาขาเดิม ค่า SHA เริ่มต้นใน scratch/p28-draft-rates-1213/backlog27/inputs.json ตรงหลักฐานเวลา 18:04 ครบ 26 ไฟล์ สคริปต์ตรวจ 12 ธ.ค. หยุดที่ post_test_oracles ซึ่งมีการแก้ใน 6042159 ห้ามนำแพตช์เก่ามาทับ ไม่สร้างรอบใหม่ ไม่แตะฐานจริง

## 2026-12-13 18:04:36 ICT · PASS — T2 ไทย ออกแบบร่างครบหนึ่งหลังจากข้อความเดียว

เลือกภาคกลาง/กทม. วัสดุมาตรฐาน ตู้แบบ B เจ้าของคำนวณและดาวน์โหลดได้เลย ระบบเก็บงานรอตรวจไว้ภายหลัง ไม่ลงนามแทน ออกแบบร่างรอบเดียว `07aa1072-9d4b-44e0-9ff9-f91a49ed607e` บนสาขาเดิม 03a2f50 ดาวน์โหลดซ้ำครบ 32/32 ไฟล์ตรงกันทั้งหมด บัญชีอื่นถูกปฏิเสธ 5/5

ตรวจราคาใน Neon แบบอ่านอย่างเดียว ตรง 57/57 แถว รวม 433,432.43 บาทรวมภาษี แยกราคาเทียบ 21 แถว 304,566.63 บาทก่อนภาษี ห้ามรวมเป็นราคาทั้งหลัง ผลล่าสุด Backend 314/314, Frontend 208/208, Chromium จำลอง API 6/6, PDF/A 19/19, Excel 660/660 สูตร, DXF 5 ไฟล์ ไม่มีข้อผิดพลาดจากการตรวจโครงสร้างไฟล์

หลักฐาน `scratch/p28-draft-rates-1213/t2-1730` เปิด T2.pdf, T2.html หรือ T2-Draft.zip รายการแก้ 26 ไฟล์พร้อม SHA และ diff ใน gate3-inputs.json ทดสอบบนเครื่องจบแล้ว ยุติชุดเก่าที่ทดสอบซ้ำ ไม่นับผลรวม ไม่ได้ทดสอบชุด ZIP ครบทุกผู้รับบนซอร์สสุดท้าย ไม่ส่งขึ้นระบบจริง

เกณฑ์เดิมปิด 13/40 ค้าง 27 ข้อ ผ่านเฉพาะการออกร่าง T2 เพิ่มหลักฐาน 01–03, 09–10, 29, 32, 37 ไม่รับรองก่อสร้าง ถัดไปทวนพื้นที่ตู้ ระดับท่อ 59 จุด งานติดตั้ง และผังทางเข้าห้องน้ำ ห้ามสร้างรอบซ้ำเพื่ออ้างผลเดิม

### เปิดแบบและเทียบราคา

[สรุปสองหน้า](../../../scratch/p28-draft-rates-1213/t2-1730/T2.pdf) · [เปลี่ยนภาคเพื่อเทียบราคา](../../../scratch/p28-draft-rates-1213/t2-1730/T2.html) · [ดาวน์โหลดชุดเต็ม](../../../scratch/p28-draft-rates-1213/t2-1730/T2-Draft.zip)

- แบบ 74 ตร.ม. รวมที่จอดรถ 16.50 ตร.ม. งบเป้าหมาย 1.8 ล้านบาท ห้องน้ำเข้าทางครัว ควรทบทวนความเป็นส่วนตัว
- Brief ใช้เส้นทางร่าง เลือกภูมิภาคได้ เก็บแหล่งที่มาและค่าที่ป้อนเอง ตรวจทั้ง 6 ภาคกับ 2 แบบตู้ในระดับฟังก์ชัน ออกชุดเต็มเพียงกรณีเดียว รักษาเส้นทางเดิมสำหรับผู้ใช้ API เดิม
- 01/09 ใช้ฐานแผ่ 8 ฐานที่ 80 kPa เพื่อเทียบร่างเท่านั้น ไม่ได้ผลเจาะดิน ไม่มีต้นทุนเสาเข็ม ใช้ค่าดินที่กรอกเองเมื่อระบุ ตรวจหน่วยและการอ่านซ้ำ
- 02/03 เลือกแบบ B ตามการป้องกันเดิม ตรวจ RCBO 11 วงจรในตารางโหลดและแบบเส้นเดียว เมน MCB 2 ขั้ว 50 A ตรงกับ CAD บัสอ้างอิง 100 A หากลูกย่อย 2 โมดูลจะใช้เต็ม 24/24 แม้มีช่องวงจรตามชื่อเหลือ 1 ช่อง ห้ามนับสำรองจากชื่อ แบบ A ใช้เทียบเท่านั้น
- 05/06/08 ตรวจรหัสแนวท่อ IFC ครบ 15 ช่วง สุขภัณฑ์ 4 จุด ยังขาดระดับ 59 จุด ไม่สรุปการชนสามมิติและไม่ใช้แนวฉายถอดความยาวจริง
- 29/32 ข้อมูลบัญชี 4,462 รหัสตรงตามผลเทียบรหัส หน่วย ราคา ชนิดและสาขา ราคาใช้จริงในร่าง 19 รหัส 57 แถว สถานะชั่วคราว ตรวจหน่วย ราคา สถานะและฐานภาษี บัญชีอ้างอิง 44 รหัสไม่มีรหัสซ้ำตรงกับสองชุดของ Neon ใช้เทียบ 10 รหัสครอบคลุม 21 แถว RCBO 11 และปั๊ม 1 ต่างสเปก ห้ามอนุมัติอัตโนมัติ
- 10/37 ตรวจ ZIP เจ้าของ 17 เอกสารเทียบรายการและลายนิ้วมือ พร้อมปกและสารบัญไฟล์ แยกจากชุดรวมแบบร่าง 32 ไฟล์พร้อมสรุป 2 ไฟล์ บัญชีเจ้าของเปิดชุดวิศวกรไม่ได้ (403) ชุดผู้รับเหมายังล็อก (409) ปฏิเสธโปรไฟล์ผิด 2/2 ไม่สรุปว่าตรวจเอกสารดินและสำรวจครบในขั้นลงนามจริง

### ขอบเขตหลักฐาน

ไฟล์ออกครั้งเดียวก่อนปรับคำถามทิศเหนือ การแปลงหน่วยดิน และความเร็วการวางแนวสวิตช์ ทดสอบโค้ดล่าสุดแยก เทียบผลเส้นทางก่อนและหลัง 7/7 และอ่านข้อมูลเดิมซ้ำ ดู owner-run.log, reread-owner.log, audit.json, excel-read.json, routing-parity.log และ gate3.xml ไม่อ้างว่าออกไฟล์ใหม่บนซอร์สล่าสุด

เปิด PDF 19 เล่ม 43 หน้า ตรวจภาพหน้าที่เลือกและตัวอย่างผังใน DXF ทั้ง 5 ไฟล์ ต้องใช้ฟอนต์ Sarabun ที่มากับชุด CAD ยังไม่ยืนยันงานพิมพ์ทุกแผ่นหรือ Lapin เครื่องเป้าหมาย ชุดทดสอบเก่าพบ 2 กรณี Brief ที่ต้องทวน แก้และผ่านชุดล่าสุดแล้ว ไม่รวมชุด semantic ZIP ทั้ง 10 กรณี ตรวจ Ruff, MyPy 15 ไฟล์, TypeScript, ESLint, Vite และ git diff --check ตรวจเองตามข้อกำหนดสาขานี้ ไม่มีการอนุมัติภายนอก

## 2026-12-13 17:45:01 ICT · T2 ไทย · ออกแบบร่างแล้ว กำลังทดสอบ
เจ้าของโครงการส่งข้อความเดียว ได้แบบร่างโดยไม่มีการตอบรับแทนวิศวกร ใช้ค่ากลาง กทม. ฐานแผ่เปรียบเทียบ 80 kPa ตู้แบบ B เมน 50 A และ RCBO 11 วงจร เอกสาร 32 รหัสครบจาก Run `07aa1072-9d4b-44e0-9ff9-f91a49ed607e` ตรวจ SHA ครบ เปิด PDF 19 เล่ม 43 หน้า Excel 10 เล่ม DXF 5 ไฟล์ เจ้าของได้ ZIP 200 ชุดวิศวกร 403 ผู้รับเหมา 409 หมวดรับรองยังเปิดอยู่

ฐานงานเดิม 03a2f50 · ดูไฟล์ที่แก้ SHA และ diff ใน `scratch/p28-draft-rates-1213/t2-1730/checkpoint1.json` ผลทดสอบหน้าเว็บ 208 ผ่าน ฝั่งเซิร์ฟเวอร์พบ 2 กรณีต้องทวน กำลังตรวจ PDF/A, CAD และ regression แก้การถามทิศเหนือหลังออกแบบร่างใน Brief แล้ว ถัดไปตรวจค่าดินกรอกเองและอ่านผลทดสอบก่อนปิด ยังไม่นับเพิ่มจาก 13/40 ไม่สร้าง Run ซ้ำ

## 2026-12-13 17:21:04 ICT · สถานะปัจจุบันของ Canvas เดิม · 03a2f50

**BLOCKED — ระบบร่างยังไม่ผ่านครบทุกหมวด** · **FAIL — ห้ามใช้ส่งก่อสร้าง** · **PASS — ทดสอบตารางราคาอ้างอิง T2 และงานย่อยที่ระบุแล้ว**

ทะเบียน 40 ข้อปิดเต็ม 13 ข้อ เพิ่ม 0 ข้อ เหลือ 27 ข้อ (ติดข้อมูล 21 แก้บางส่วน 4 ทวนซ้ำ 2) จำนวนนี้เป็นเกณฑ์รวมเดิม แยกจากจำนวนรายการราคาและกรณีทดสอบ ข้อที่ปิดแล้วคือ 11, 12, 13, 14, 15, 16, 26, 30, 31, 33, 38, 39, 40

**ฐานตัดสินใจ** ใช้ [SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md](SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md) ตามมติ 5 ข้อที่หัว handoff ใช้ทั่วประเทศ ฐาน กทม./ปริมณฑล 2568–2569 และตัวคูณ 6 ภาค วัสดุมาตรฐาน อนุญาตรุ่นตลาดในร่าง เป้าหมาย Software-Ready / Preliminary Design System

- ปิดงานย่อยราคาในร่าง T2 ครบ 21/21 แถวตามหมวด 4 ของรายงาน เพิ่มแท็บ “ราคากลาง 6 ภาค” ใน BOQ-ARCH สำหรับรอบใหม่ที่มีข้อมูลอ้างอิงและปริมาณตรงต้นทางเท่านั้น เทียบ RCBO ตาม B แยกจาก A ค่าเริ่มต้น ไม่เปลี่ยนวงจร กำลังปั๊ม ชนิดฐานราก หรือยอดอนุมัติ
- โค้ดปัจจุบันใช้เฉพาะตัวคูณต้นทุนกับราคาที่จับคู่ได้จาก JSON ใน app/assets/boq ไม่เปิดใช้ค่าภูมิภาคแทนผลเจาะดิน ไม่ได้ผูกตัวเลือกภาคใน Brief หรือนำโปรไฟล์ LP-1 ไปเปลี่ยนแบบจริง ตรวจหน่วย ELEC-LED-12W ชุด/ea กับขอบเขตช่วงราคาต่อม้วนและค่าแรงก่อนขยายการจับคู่
- [ไฟล์ทดสอบ T2 ใน Excel](../../../scratch/p28-draft-rates-1213/resume-1545/continue-1627/region-book1.xlsx) · [ผล Excel 16.0](../../../scratch/p28-draft-rates-1213/resume-1545/continue-1627/region-book1-excel.json) · [บัญชีหลักฐาน](../../../scratch/p28-draft-rates-1213/resume-1545/continue-1627/round-report.json) · [ทะเบียน](PHASE28I_ISSUE_REGISTER_20261212.md) ใช้ต้นทาง c212e3b1 จำลองในหน่วยความจำ แก้ข้อมูลผูกห้อง D03 ในชุดทดสอบเท่านั้น ไม่ออก Design Run ใหม่ ไม่ทับไฟล์เดิม ไม่แก้ Neon ไม่ Push/Deploy
- หลังบ้านล่าสุด 258/258 รวมกับการตรวจ CAD และชุดก่อนหน้ามี 283 ชื่อทดสอบไม่ซ้ำ ผ่านทั้งหมดในรอบที่ระบุ ไม่ใช่การรันทั้งระบบครั้งเดียว เว็บ 208/208 และ Chromium 6/6 ผ่าน TypeScript, ESLint, Prettier, build และ Ruff เฉพาะส่วนที่ตรวจ ไฟล์ทดสอบราคาใช้ชื่อโครงการ QA ค่ารุ่นที่คำนวณกลับต่างจากฉบับเก็บเดิม รอยืนยันความเหมือนของข้อมูลส่งออกจากฐานจริงทั้งชุด
- แยกชุดร่างกับการอนุมัติก่อสร้าง ปกเจ้าของและวิศวกร T2 ไทย กับปกผู้รับเหมาชุดทดสอบมี PRELIMINARY และ “แบบเบื้องต้น ห้ามใช้ก่อสร้าง” ทั้ง 3 ชุด พบ 409 เมื่อยังไม่ลงนามครบ ตรวจใน package_bundles.py พบเงื่อนไขสิทธิ์และลงนามครบก่อนดาวน์โหลดชุดผู้รับเหมา ยังไม่พบการตรวจใบเจาะดินและผลสำรวจแปลงแยกในฟังก์ชันดาวน์โหลด ห้ามถือว่า ZIP ที่โหลดได้ผ่านเกณฑ์ก่อสร้าง

### งานย่อยที่ผ่านเพิ่มในรอบต่อเนื่อง

- ผูก D03 กับห้องน้ำเมื่อมีห้องน้ำด้านเดียว จำนวนและรหัสเดิม ทวน ปร.4 ผ่าน 12 บานใน T1–T6 และ T2 ไทย รวมทั้งชุดเก่าที่แยกตรวจ 3 รอบ แก้ตัวเทียบราคาให้ตามห้องที่ถูกต้อง
- ระบุสาเหตุส่วนต่าง BOQ เก่า 3.15 บาทครบ 22 แถว ยืนยันจาก 15 ไฟล์ใน issueb/issuec/issued สาย 2.55 ท่อ 0.60 บาท ปัจจุบันใช้เสาตามชั้นแล้วตำแหน่งตู้และระยะ 11 วงจรตรงกัน
- เว็บแสดงจำนวนเอกสารจากทะเบียน 32 รหัส ตรวจ ZIP รับผิดรอบและผิดผู้รับ กู้หน้า Canvas เมื่อข้อมูลไม่ครบ และทวนไบต์ดาวน์โหลด 3 ช่องทางด้วย Chromium และ HTTP จำลอง
- ตรวจรูปด้าน 4 ทิศและการปฏิเสธกรณีช่องเกินหรือหาย ตรวจไฟล์ CAD เก่าที่มีรหัสเตือนผิดรูป 4 แผ่น ยืนยันว่าต้องยังไม่ผ่านไฟล์ผิด

### ผลทดสอบ Excel และขอบเขตราคา

| ประมาณการ 21 แถว | กลาง/กทม. | เหนือ | อีสาน | ตะวันออก | ตะวันตก | ใต้ |
|---|---:|---:|---:|---:|---:|---:|
| บาทก่อน VAT | 304,566.63 | 296,217.34 | 294,154.40 | 304,517.88 | 296,266.10 | 315,522.80 |

ทวน Excel 16.0 คำนวณจริงตรงกับค่าที่ตรวจแยก 132/132 ช่อง แก้วัสดุ E7 บวก 10 บาททำให้ G28 เป็น 305,691.33 บาท ลบค่า ใส่ข้อความ ค่าติดลบ และศูนย์แล้วแจ้งตรวจราคา คืนค่าเดิมได้ครบทั้ง 6 กรณี ปร.5 รวมทั้งบ้าน E18 คง 433,432.43 บาท (57 แถวที่มีราคาและคิด VAT แล้ว) ทุกครั้ง คง UNPRICED ทั้ง 21 แถว ห้ามรวมสองยอด รหัสและมูลค่ารวมต่อหน่วยตรง 44/44 ชุดแหล่งราคายังไม่ผ่านการยืนยันภายนอก

### ค้างครบ 27 ข้อ ณ 2026-12-13 17:21:04 ICT

| รหัส | สถานะทะเบียน | ขอบเขต | งานที่ต้องทำหรือตรวจซ้ำ |
|---|---|---|---|
| 01 | ติดข้อมูล | โครงสร้าง • ดินและฐานราก | ใช้ข้อมูลภาคร่างได้ ต้องผูก Brief แยกโหมดฐานรากจากผลดินจริง รอผลดินที่ตั้งและตรวจฐาน T2 ทั้ง 8 จุด |
| 02 | ติดข้อมูล | ไฟฟ้า • RCBO กับ MCB | เทียบ RCBO กับ MCB ชนิด ขั้ว พิกัด และการจัดวงจรให้ตรงกันทั้งบัญชีกับแบบ ห้ามแปลง A และ B อัตโนมัติ |
| 03 | ติดข้อมูล | ไฟฟ้า • ข้อมูลตู้ LP-1 | มี 6 ค่าตัวอย่างแล้ว ต้องผูกโปรไฟล์แบบร่างกับตู้ LP-1 และเช็กโหลด โมดูลสำรอง SLD และรายการตู้ |
| 04 | ติดข้อมูล | ไฟฟ้า • ติดตั้งและบำรุงรักษา | ตรวจตำแหน่งจริง ความสูง บานเปิด ระยะซ่อมและพื้นที่ทำงานเทียบผนังและงานระบบ |
| 05 | ติดข้อมูล | สุขาภิบาล • เส้นทางสามมิติ | T2 ไทย 15 ช่วง ขาดระดับ 59 จุด หกแบบ 165 ช่วงขาด 636 จุด ต้องมีระดับต้นปลาย จุดเปลี่ยนแนวและท้องท่อ |
| 06 | ติดข้อมูล | โครงสร้างและระบบ • จุดชน | ตรวจเนื้อวัสดุและพื้นที่ใช้งานหลังมีพิกัดครบ ผลเดิม 37 จาก 42 กลุ่มมีวัตถุทั้งสองฝั่ง ขาดหลักฐานท่อน้ำกับตู้ |
| 07 | ติดข้อมูล | ประปาและราคา • ปั๊มน้ำ | ต้นทางปั๊ม 208.7 W เทียบราคา 250 W ต้องทวนจุดทำงาน H-Q แนวท่อและโหลดของรุ่นเลือกจริง |
| 08 | ติดข้อมูล | IFC • ท่อและสุขภัณฑ์ | หกแบบพบแนวฉาย 150 แนวและสุขภัณฑ์รวมจุดระบายน้ำ 50 จุด รอรูปทรงท่อ 3D และช่วงข้ามชั้น 15 ช่วง |
| 09 | ติดข้อมูล | ค่ากลางวิศวกรรม • แหล่งข้อมูล | ทวนแหล่งโปรไฟล์ แรงดันและจำนวนตัวนำทั้งชุดสำหรับรูปแบบที่เลือก |
| 10 | ติดข้อมูล | เปิดงาน • ที่มาค่าและการยืนยัน | ตรวจที่มาค่ากับเอกสารฉบับเต็ม การยืนยันรายสาขา และหลักฐานดิน/สำรวจในขั้นออกเอกสารจริง |
| 17 | ติดข้อมูล | สุขาภิบาล • จุดต่อสุขภัณฑ์ | ยืนยันจุดต่อสุขภัณฑ์ น้ำดี น้ำทิ้ง โสโครก อากาศ และระยะซ่อม |
| 18 | ติดข้อมูล | ไฟฟ้า • ข้อมูลประกอบ CAD | จับคู่ CAD ไฟฟ้ากับ PDF จากรอบเดียวกัน ตรวจการอ้างผนัง ตู้ ทิศ และเส้นทาง |
| 19 | ติดข้อมูล | ไฟฟ้า • แสงสว่างและติดตั้ง | ทวนสเปกโคม ระดับติดตั้ง รัศมีดัดและเส้นทางสาย พร้อมหน่วยชุดกับ ea |
| 20 | ติดข้อมูล | ปรับอากาศ • รุ่นและโหลด | ตรวจแอร์รายห้อง รุ่น ประสิทธิภาพ EER/SEER โหลด คอยล์ร้อน จุดรับน้ำหนักและระยะซ่อม |
| 21 | ติดข้อมูล | หลังคา • โครงและน้ำฝน | ตรวจโครงหลังคา จุดรองรับ สมาชิกถ่ายแรง รางและทางลงน้ำฝน |
| 22 | ติดข้อมูล | หลังคา • เชิงชายและฝ้าชายคา | เชิงชายและฝ้าชายคารอแบบขยาย ขอบเขตติดตั้งและปริมาณสุทธิที่ไม่ซ้ำ |
| 23 | ติดข้อมูล | ผังบริเวณ • เขต ถนน ระยะร่น | รอโฉนดหรือสำรวจ ขอบเขตจริง เขตทาง ระดับถนน จุดอ้างอิงและระยะร่น |
| 24 | ติดข้อมูล | ช่องเปิด • ผนังและวัสดุ | แก้ห้อง D03 แล้ว รอวัสดุจริง วงกบ ธรณี ทับหลัง รอยต่อและทิศเปิด |
| 25 | ทวนซ้ำ | บันไดและโถง • บ้านสองชั้น | ตรวจท้องโครงจริง ระยะผ่าน ผิวสำเร็จ ราวและแสงบันไดบ้านสองชั้นกับ A-12/IFC |
| 27 | แก้บางส่วน | CAD • ข้อมูลรายแผ่น | CAD ต้นทาง T2 ผ่านข้อมูลรายแผ่น 1/10 รออีก 9 แผ่น การทดสอบโปรแกรมอ่านรูปด้านครบสี่ทิศเป็นผลแยก |
| 28 | แก้บางส่วน | BOQ • ปริมาณงานขาด | รอรายละเอียดข้อต่อ อุปกรณ์แขวน ระยะซ้อน เศษ และขอบเขตแบบหล่อ รวมถึงปริมาณที่ยังวัดไม่ได้ |
| 29 | ติดข้อมูล | BOQ • ราคาไม่ครบ | เฉพาะตัวอย่าง T2 ไทยเทียบครบ 21 แถว รอราคายืนยันตามหน่วยและงวด หกแบบรอ 174 แถวเดิม ต้องทดสอบชุดภูมิภาคต่อ |
| 32 | ติดข้อมูล | Neon • หมวดสินค้าและแหล่งที่มา | ทวนหมวดและแหล่งราคาใน Neon กลุ่ม 76 รหัสกับบัญชีอ้างอิง ไม่ซิงก์ซ้ำ |
| 34 | แก้บางส่วน | ภาษาและรหัส • ไฟล์ผู้รับ | เก็บผลตรวจข้อความและรหัสเอกสารฉบับออกจริงตามผู้รับหลังต้นทางครบ |
| 35 | แก้บางส่วน | งานพิมพ์และชุดผู้รับ | พิมพ์ดิจิทัล 9 หน้า ขนาดครบ A7 ความเข้มลดบางส่วน รอพิมพ์สีจริง A7/E3/E4 และแบบขยาย |
| 36 | ติดข้อมูล | โมเดลและ Viewer | เคยทดสอบ Three.js และ GTX 1050 แล้ว รอ Lapin Desktop 0.1.2557 บนเครื่องเป้าหมาย ≤500 nodes เปิด ≤5 วินาที หมุน ≥30 FPS |
| 37 | ทวนซ้ำ | ระบบและการส่งมอบ | ส่วนต่าง 3.15 บาทปิดแล้ว ทวนรหัสรุ่นจากข้อมูลส่งออกจริงและสิทธิ์ดาวน์โหลดปลายทางอีกครั้งก่อนรับรอง |

### แผนหลังรับรายงานค่ากลาง · 2026-12-13 17:24:46 ICT

**เป้าหมายรอบถัดไป** ปิดเฉพาะส่วนโปรแกรมสำหรับร่างข้อ 01, 09, 03, 02 และ 29 เมื่อหลักฐานครบทั้งห้าชุด ทะเบียนรวมปิด 13/40 ค้าง 27 ตามเดิม บันทึกผลร่างแยกจากการอนุมัติก่อสร้าง ไม่เพิ่มจำนวนข้อปิดจากการรับเอกสาร

| ลำดับ | ข้อ | ตำแหน่งที่จะปรับ | เงื่อนไขผ่านที่ตรวจซ้ำได้ |
|---|---|---|---|
| 0 | 10, 37 | `engineer_signoff.py`, `package_bundles.py`, `design_runs.py` และข้อมูลขาออกของ `exports.py` | หาเส้นทางอนุมัติใช้งานจริงและสาเหตุรหัสรุ่น QA ต่างจากฉบับบันทึก เปรียบเทียบข้อมูลชุดเดียวกันก่อนแปลงและหลังส่งออก แยกกรณีขาดดิน ขาดสำรวจ ขาดลายเซ็น และใช้หลักฐานผิดรุ่น ทุกรูปแบบต้องไม่กลายเป็นอนุมัติก่อสร้าง คงการดูร่างตามสิทธิ์ |
| 1 | 01, 09 | `BriefModePage.tsx`, `brief_materialization.py`, `design_runs.py` และ `calculators/civil_v2/profile_v2.py` | ให้เลือกภูมิภาคใน Brief เก็บค่าพร้อมฉบับและแหล่งที่มา ระบุ central_bkk เป็นโหมดต้องพิจารณาเข็มในร่าง แยก 50 kPa กับ fallback ฐานแผ่ 80 kPa อีกห้าภาคอ้างตารางแยกกัน คงกรณีไม่ตอบและค่าที่วิศวกรระบุ ทวนค่าไฟฟ้าต้นทางให้ตรงการคำนวณ ไม่ตั้ง soil_report_verified จากภูมิภาค |
| 2 | 03, 02 | เส้นทางสร้าง LP-1 ใน `design_runs.py` และ `electrical_placement_model.py` ต่อถึงตารางโหลด SLD แบบตู้ และ BOQ | ตรวจชนิดเมน ขั้ว บัส ช่องใช้ได้ ความจุโมดูล และผังตู้ครบ 6 ค่าใน A/B ทวน 11 วงจร T2 ไทยแยกจาก 96 วงจรของหกแบบ ตรวจจำนวนโมดูลจริงและวงจรที่ต้องป้องกัน ห้ามสลับ RCBO/MCB หรือยอมรับ 1P เท่ากับ 1P+N จากราคาเพียงอย่างเดียว ถ้าตู้ไม่พอหรือรุ่นไม่ตรงต้องเตือนและหยุดการยืนยัน |
| 3 | 29 | `calculators/estimate_reference.py`, `generators/estimate_review.py` และ BOQ-ARCH | ตรวจ 174 แถว T1–T6 เทียบรหัส หน่วย สเปก แหล่งและงวด แยกแถวเทียบได้กับแถวไม่มีคู่และเหตุผล ตรวจหน่วย ELEC-LED-12W ก่อนจับคู่ คิดค่าวัสดุและแรงแยกตัวคูณ ทวนทั้งหกสมุดงานใน Excel ห้ามเปลี่ยนยอดเดิมหรือเติมศูนย์แทนราคาที่ขาด รายการไม่มีคู่ยังค้างราคายืนยัน |
| 4 | 04, 07, 19, 20, 22, 24, 32, 36 | งานตามหลังจากโปรไฟล์ใหม่ | ตรวจขอบเขตเปิดฝาตู้ ระยะซ่อม เฮดปั๊มกับโหลด หน่วยโคม แอร์รายห้อง เชิงชาย ฝ้าชายคา วงกบ D03 และหมวดสินค้า 76 รหัสโดยไม่ซิงก์ซ้ำ ทดสอบ Lapin 0.1.2557 บนเครื่องเป้าหมายจริงตามเกณฑ์หมวด 5.3 |
| 5 | 05, 06, 08, 17, 18, 21, 23, 25, 27, 28, 34, 35 | งานที่ยังต้องใช้ข้อมูลโครงการหรือผลตรวจฉบับเต็ม | ใช้รายละเอียดรายข้อในตาราง 27 ข้อด้านบน รักษาคำเตือนระดับท่อ 59 จุด T2 และ 636 จุดในหกแบบ ไม่เติมศูนย์หรือรายงานว่าปลอดการชนจากแนวฉาย ตรวจ CAD ที่ยังไม่ผ่าน 9 แผ่น และการพิมพ์เมื่อข้อมูลครบ |

**แผนทดสอบ** กันเวลาราว 40% สำหรับทดสอบและแก้ผลที่ไม่ผ่าน เริ่มจาก T2 ไทยในหน่วยความจำ 6 ภาค × 2 โปรไฟล์ รวม 12 กรณีหลัก แล้วทวน T1–T6 อีก 72 คู่แบบและตัวเลือกด้วยชุดทดสอบ แยกกรณีข้อมูลขาด รหัสผิด โมดูลไม่พอ และค่าจากวิศวกร หลีกเลี่ยงการสร้าง Design Run ซ้ำ ทวนชุดเดียวกันซ้ำให้ผลตรงกัน บันทึกรุ่นและ SHA-256 ของหลักฐาน

- เทียบฐานเดิม 21 แถวของ Profile B ใน T2 ไทย 304,566.63 บาทก่อน VAT เฉพาะกรณีเดิม ตัวเลือก A ต้องคิดตามรายการจริงของ A ไม่ยกยอด B มาใช้ ยอด 57 แถวเดิม 433,432.43 บาทคงเดิมในไฟล์อ้างอิง
- ทวน BOQ, CAD, IFC และหน้าเว็บข้ามไฟล์ด้วยรหัสรอบเดียวกัน บันทึกจำนวนผ่าน ตก ไม่เกี่ยวข้อง และติดข้อมูลต่อข้อ เก็บกรณีที่ยังไม่ผ่านโดยไม่ลดเกณฑ์
- ทุก 20 นาทีและก่อนส่งต่อ บันทึก Checkpoint, STATE และ handoff ใน Canvas เดิม `codex/phase28-engineer-ready-cad` ไม่มีการแตกสาขาเพิ่ม

## 2026-12-13 17:08:13 ICT · มติและข้อมูลอ้างอิงปัจจุบัน · 03a2f50

**PASS — รับเอกสารและทวนตัวเลขอ้างอิง** · **BLOCKED — ยังไม่รับรองระบบร่างครบทุกข้อ** · **FAIL — ไม่อนุญาตส่งก่อสร้าง**

ใช้ [SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md](SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md) เป็นแหล่งกิจกรรมต่อจากนี้ ต้นฉบับ 61,726 ไบต์ SHA-256 `978a469787e4ca6f6548564fa170c710eab96690a911d41cad407ff462165bc0` ตรงกันทั้งไฟล์ เก็บใน Canvas เดิม ไม่คัดลอกโครงการหรือสร้าง Run ใหม่

1. ระบบออกแบบมาตรฐานสำหรับบ้านทั่วประเทศ เลือกภูมิภาคใน Brief สำหรับแบบร่าง
2. ราคาฐาน กทม./ปริมณฑล 2568–2569 ชุดนี้ 2026-Q2 ก่อน VAT ใช้ตัวคูณวัสดุและค่าแรงแยกกัน 6 ภาค
3. ใช้วัสดุระดับมาตรฐาน Mid-Range Popular
4. ใช้รุ่นอ้างอิงตลาดในแบบร่างได้ แสดงข้อแตกต่างของรุ่นและขอบเขตราคา
5. เป้าหมาย Software-Ready / Preliminary Design System แยกเกณฑ์ส่งก่อสร้างไว้ต่างหาก

**ขอบเขตการใช้** แสดง PRELIMINARY / ราคากลางอ้างอิง แยกจาก Approved Quote เสมอ ห้ามยืนยันผลดินหรือสำรวจแทนหน้างาน ห้ามปลดล็อกเอกสารก่อสร้างเมื่อขาดผลเจาะดิน สำรวจแปลง หรือการลงนามวิศวกร ไม่แก้ฐานข้อมูลและไม่แทนที่ชุดราคาที่บันทึกไว้ ห้ามซิงก์ Neon ซ้ำ ห้าม Push หรือ Deploy

- ภาคกลางและ กทม. `central_bkk` ใช้ `pile_preliminary_required` ในร่าง 50 kPa เป็นข้อมูลบริบท 80 kPa เป็นเพียง `spread_footing_fallback_kpa` อีกห้าภาคใช้ค่าเริ่มต้นตามตาราง ห้ามตั้ง soil_report_verified จากค่ากลาง
- LP-1 มี 6 ฟิลด์ครบใน JSON ทั้ง A และ B ค่าเริ่มต้น A (S9HCL114) และทางเลือก B (DIN-Rail 24 โมดูล) ห้ามเปลี่ยนตำแหน่งหรือจำนวนอุปกรณ์ของฉบับเดิมอัตโนมัติ รุ่น Lapin Desktop 0.1.2557 เกณฑ์ไม่เกิน 500 nodes เปิดไม่เกิน 5 วินาที หมุนอย่างน้อย 30 FPS ตามหมวด 5.3 ต้องวัดบนเครื่องเป้าหมาย
- ทวนรหัส วัสดุ แรง และยอดรวม 44/44 พบ ELEC-LED-12W ตารางบรรทัด 122 ใช้ชุด แต่ JSON ใช้ ea ห้ามแปลงอัตโนมัติจนกำหนดหน่วย ช่วงตลาดบางรหัสเป็นเฉพาะวัสดุหรือราคาต่อม้วน แยกจากยอดติดตั้งต่อหน่วย ไม่ใช่การตรวจราคาภายนอกหรือรับรองมาตรฐานวิศวกรรม
- T2 ไทย c212e3b1 เทียบ 21/21 แถวแบบจำลองหมวด 4 ใช้ B สำหรับ RCBO 11 วงจร รวมเฉพาะส่วนอ้างอิง 304,566.63 บาทก่อน VAT 7% ปั๊มต้นทาง 208.7 W เทียบ 250 W อุปกรณ์ต้นทาง 1 ขั้ว เทียบ 1P+N ต้องทวนสเปก ห้ามรวมกับ 57 แถวเดิม 433,432.43 บาทที่คิดภาษีแล้ว สถานะ 21 แถวเดิม UNPRICED ไม่มีการอนุมัติ
- งานรอบล่าสุด แก้ D03 ยึดห้องน้ำเฉพาะเมื่อระบุได้ห้องเดียว ทวน ปร.4 ครบ 12 บานใน T1–T6 และ T2 ไทย ไม่เปลี่ยนรหัสหรือราคา ขยายการตรวจ fixture CAD เก่า 4 แผ่นโดยพิสูจน์ข้อความจริงและรหัสจากสัญญา ยังคงปฏิเสธไฟล์ผิดเดิม ทดสอบชุดหลังบ้าน 194/194 และ 85/85 แทน 84/85 เว็บ 208/208 และ Chromium 6/6 ทวน ZIP T2 ผ่าน 3 ช่องทางในเครื่องโดยจำลอง HTTP ใช้ไฟล์จริง
- หลักฐาน `scratch/p28-draft-rates-1213/resume-1545/continue-1627/` ดู verified.json, reference-check.json, legacy-pair.json, door-proof-v3.json และ zip-chromium-checked.json ปิดข้อสงสัยส่วนต่างเดิม 3.15 บาทแล้ว ยังไม่นับการรับรองรายสาขา ตารางงานส่งก่อสร้างเดิมคง 13/40 แยกจากเป้าหมายร่าง โปรดอ่านบันทึกล่าสุดก่อนประวัติด้านล่าง

## 2026-12-13 17:01:42 ICT · Canvas เดิม 03a2f50 · ตรวจข้อ 27, 28, 34, 35, 37

**FAIL — ยังไม่ส่งก่อสร้าง** ปิดครบ 13/40 รอหลักฐานและการรับรองอีก 27 ไม่ออก Run ใหม่ ไม่แก้ไฟล์ต้นทางที่บันทึกแล้ว หลักฐานใน scratch/p28-draft-rates-1213/resume-1545 และโฟลเดอร์ย่อย continue-1627

- แก้ Canvas ให้แจ้งข้อมูลขาดแล้วโหลดใหม่ได้ ทวนครบ web-checked-vitest.xml 208/208, canvas-checked.xml 6/6 บน Chromium กับ HTTP จำลอง, TypeScript, ESLint, Prettier และ build ผ่าน แทนผล 5/6
- ข้อ 37 พบ issueb 8b6be1c3, issuec 4b85fea0 และ issued 8360c28c แล้ว ไม่ต้องขอคู่นี้อีก ดู legacy-pair.json ทวน 15 ไฟล์ BOQ และ ปร.4 ต่อรอบมีราคา 56 รายการ รอ 21 รายการ ยอดเฉพาะที่มีราคา 234,063.51 / 234,066.66 / 234,063.51 บาท รุ่นเก่าเมื่อไม่ใช้เสาตามชั้น ช่องประตู X 5.325–6.225 เป็น 5.385–6.285 ม. เปลี่ยนตำแหน่ง LP-1 15 มม. และระยะ 11 วงจร เทียบผลต่าง 22 แถว สาย 2.55 + ท่อ 0.60 = 3.15 บาท ใช้เสาจริงตาม snapshot ทั้ง 8 ต้นแล้วคงจุด (6.610, 9.165) ม. และระยะทั้ง 11 วงจรเหมือนกันในทั้งสามชุด ไม่ใช่พิกัดยืนยันก่อสร้าง
- ข้อ 28 แก้ orchestrator.py กับ opening_register.py เลือกห้องน้ำเมื่อพบด้านเดียวของบานร่วม เดิม D03 บางรอบอ้างครัว ทดสอบก่อนแก้ผิด 2 หลังแก้ od-green.xml 194/194 และ door-proof.json ทวนผ่านการผูกหลักฐานปริมาณกับ ปร.4 เก่า 3 ชุดและ T2 ไทย รวม 4/4 คง 1 บาน รอราคา ไม่แก้รุ่น
- ข้อ 27 ทวนมิติรูปด้าน 4/4 ด้านเหนือไม่มีช่องตามต้นทาง ทดสอบใส่ช่องเกินและลบช่องจริงแล้วถูกปฏิเสธ ดู facade.json ชุดขยาย od-cad.xml 84/85 ตรวจหลักฐาน visible_source_gaps ที่เก็บเพิ่ม 4 แผ่นของชุดเก่าใน test_phase28i_wet_shared_opening_context.py:153 ห้ามข้ามข้อผิดพลาด
- ข้อ 35 พิมพ์ดิจิทัล 9 หน้า ขนาดครบ พบความเข้มลดลง A7 จำนวน 17,201 จุดภายใต้เกณฑ์ 160 ดู color-fonts/tone.json ห้ามสรุปผลเครื่องพิมพ์จริงหรือการรับรองสี

## 2026-12-13 16:43:35 ICT · Canvas เดิม 03a2f50 · งานเว็บข้อ 34 และ 37

**FAIL — ยังไม่ส่งก่อสร้าง** สถานะหลัก 13/40 ค้าง 27 ไม่เปลี่ยนสเปกหรือค่าที่รอคำตอบ ไม่มีสาขาเพิ่ม ไม่ออก Run ใหม่ ไม่แตะ Neon

- ใน src/frontend ตรวจพบข้อความ 27 รายการ 3 จุด เปลี่ยนเป็นใช้ทะเบียน 32 รหัสร่วมกับ Generate all แสดงเหตุผลรอเซ็น เอกสารขาด และไม่มีสิทธิ์ ตรวจ ZIP รายการและขนาด โครงการ ผู้รับ และรอบก่อนส่งให้เบราว์เซอร์ พร้อมตรวจข้อมูล Lapin
- หลักฐาน scratch/p28-draft-rates-1213/resume-1545/zip-ui-verify.xml ผ่าน 100/100 ก่อนแก้ Canvas และ continue-1627/zip-chromium3.json ทวนไบต์ T2 ไทย c212e3b1 ทั้ง 3 ช่องทางตรง SHA-256 ปฏิเสธชุดผู้รับผิดและชุดล็อก ใช้ Chromium กับ HTTP จำลอง ไม่มีการทดสอบ production
- แก้ fixture Canvas ที่ขาดฟิลด์ตาม CanvasDataDTO และเพิ่มการเตือนเมื่อไม่มีรายการห้อง ผนัง หรือช่องเปิด รอบแรกผ่าน 5/6 ยังต้องแก้การคุมเวลาข้อมูลทดสอบไม่ครบให้คงอยู่จนกดโหลดใหม่ กับ Prettier หนึ่งย่อหน้า ดู continue-1627/web-candidate.json เช็กสถานะหลังจบก่อนแก้ต่อ ห้ามถอยแก้เกณฑ์
- งานเดิมให้ดู verified-cycle3.json ต้องคงกรณีรออนุมัติและแยกการตรวจไบต์จากสิทธิ์ระบบจริง

## 2026-12-13 16:24:31 ICT · ปิดรอบตรวจใน Canvas เดิม 03a2f50 · อ่านส่วนนี้ก่อนประวัติด้านล่าง

**FAIL — ไม่ผ่านเกณฑ์ส่งก่อสร้าง** ปิดในเครื่อง 13/40 ค้าง 27 (21 ข้อรอข้อมูล อีก 6 ข้อทวนด้านล่าง) ไม่เปลี่ยน Run, ค่าดิน, การอนุมัติ, ราคา, รูปทรง หรือผลตรวจต้นฉบับ ไม่มีสาขาใหม่ ไม่ Commit, Push, Deploy หรือซิงก์ Neon

ใช้ D:/Linux_Work/SCAFFOLD_canvas_detail สาขา codex/phase28-engineer-ready-cad เท่านั้น หลักฐานอยู่ใน scratch/p28-draft-rates-1213/resume-1545/ ดู verified-cycle3.json ตรวจ SHA ของหลักฐาน 87 ไฟล์และซอร์ส 6 ไฟล์ก่อนทำต่อ T2 ไทย c212e3b1-eea5-4fee-9fc8-eb4e925c518a · TH-2026-12-13-v3

1. **34–35 คำเตือนและชุดเอกสาร** แก้ pdf_design_system, roof_plan_generator และ section_pdf_projection ในตำแหน่งเดิม เพิ่มภาษาไทยเฉพาะคำที่มีคำแปลตรง เก็บอังกฤษอ้างอิง CAD ครบ 18 คู่ใน A6 สองหน้าและ A7 หนึ่งหน้า อีก 30 รหัสคงเดิม ดู review-th/warning-parity.json เปิด ZIP สร้างจากชั้นบริการในเครื่อง สารบัญเจ้าของ 17/17 วิศวกร 36/36 สมาชิก ZIP ทั้งหมด 19 และ 63 ตรวจ CRC, SHA, ปฏิเสธ LOAD-SCHEDULE ที่เปลี่ยน และตรวจ PDF/A-2b ผ่าน 31 รายการ 23 SHA ไม่ซ้ำ ดู review-th/pdfa/results.json ภาพเรนเดอร์ A7/E3/E4 ยังไม่ใช่ผลพิมพ์สีกระดาษจริง สิทธิ์ผิด 403 ชุดผู้รับเหมา T2 ยังล็อก 409 การเปิดผ่าน API 31/31 ใช้ fixture ลงนามจำลองแยกก่อนแก้คำแปลเท่านั้น
2. **28 ปริมาณ** takeoff-contract.json เทียบข้อมูล issueFinal ทุกกรณี ตรวจ 629 รหัสของหกแบบ (485 มีราคา 144 รอ บวกผิว/หลังคา 30) ผนัง 302 ช่วง งานแบบหล่อ 380 ชิ้น เหล็ก 762 แถว แยก T2 ไทย 75 รหัส (57 มีราคา 18 รอ บวกผิว/หลังคา 3) ผนังเบื้องต้น 32/32 แบบหล่อ 118.3301 ตร.ม. ในนั้นคานคอดิน 30.7301 ตร.ม. รวมครั้งเดียว เชิงชาย 47.1988 ม. ฝ้าชายคาร่าง 21.70 ตร.ม. ยังไม่บวกราคา ท่อ 15 ช่วงขาดระดับ 59 จุด ข้อต่อ แขวนท่อ เศษและระยะซ้อนยังวัดไม่ได้ ยอดเฉพาะส่วนที่มีราคา 433,432.43 บาทรวม VAT ตามฐานในระบบ
   ตรวจจับข้อมูลเสีย 7 แบบ เก็บผลทดลองแรก takeoff-review.log แยกไว้ ใช้การปัดปริมาณตาม quantity_evidence.py และ preliminary_boq.py แทนการปัดเงิน 13 จุดที่ต่างกันถูกเก็บใน round_half_up_comparison_only รวม T2 ไทย 17.325 → 17.32 ตร.ม. รหัสผนังบันได 10 ช่วงเป็นข้อยกเว้นที่มีใน preliminary_boq.py:134–149 เฉพาะไม่รับแรง 150 มม. รอรับรองวัสดุ
3. **25 ชานพัก** stair-nosing.json และ landing-approach.json ตรวจ T3/T5 แล้ว T1/T4/T6 เทียบแฮชรูปทรงบันไดตรงกับประวัติ IFC ทั้งห้าหลังคนละ Run ตรวจลูกนอน 75 ผิว ชานพัก 15 จุด ใช้แนวจมูกบันไดเต็มหน้ากว้างกับพื้น คาน ฝ้าห้อง และผิวหลังคา ค่าขั้นต่ำ 1,900 มม. มาจากโมเดล ระยะเฉพาะส่วนที่มีท้องสิ่งกีดขวางต่ำสุด 2,550 มม. ยังไม่มีท้องโครงจริงครบทุกผิว คง needs_data ทางเข้าตามช่องเปิด 1,000 × 1,000 มม. ทั้ง 10 จุดไม่พบพื้นที่เสาทับแนวเข้า แต่ขอบชานพักล่างมีเสากินมุม 100 × 100 มม. T3 C-C3, T4/T6 C-A2 เหลือ 5 มม. ถึงขอบทางเข้า ต้องตรวจผิวสำเร็จและค่าคลาดเคลื่อนกับผู้รับผิดชอบ
4. **27 รูปด้าน** cad-ink.json ผ่าน 64/64 และ dim-map.json จับคู่แหล่งมิติ CAD กับตัวเลขและเส้น PDF A2 ครบ 8/8 ผิดต่างสูงสุด 0.001166 มม. เกณฑ์ในแฟ้ม 1 มม. ปฏิเสธ 4 กรณีผิด เกณฑ์รายแผ่น T2 ยังผ่านเฉพาะ RCP-F1 จาก 10 แผ่น รูปด้านเหนือไม่มีช่องเปิดในทิศนั้นและ T2 ไม่มีบันได ยังต้องทบทวนข้อกำหนดรายแผ่นและแหล่งหลังคา ห้ามบังคับผลผ่าน
5. **37 ทวนความคงที่** replay-scope.json ทวนหลักฐานเดิมเนื้อหาและสูตร 30 คู่ T2 สองฉบับ v3 ตู้ LP-1 จุด (6.610, 9.165) ม. และรายการราคา 57 แถวตรงกัน ยอดก่อนเพิ่ม VAT 406,305.64 บาท ยังไม่ใช่อินพุตเก่าคู่ที่ต่าง 15 มม. และ 3.15 บาท ไม่มีการทดสอบระบบจริงรอบนี้

**ผลสุดท้ายแทนบันทึกรอบ 16:06** 177/177 ชื่อทดสอบไม่ซ้ำ แยก roof-verify.xml 131, archive-gate.xml 25, ink-strict.xml 20 และ contractor.xml 1 (fixture ก่อนเปลี่ยนคำแปล) แก้การเรียก veraPDF 1.30.4 เฉพาะโปรเซส แก้ชุดตรวจ A7 ตามกรอบจริง 173 × 123 มม. ที่ 1:50 และเพิ่มกรณีทำแถบมาตราส่วนผิด T2 ยังเป็น 1:75 ตัวทดสอบ CAD ยืนยันการปฏิเสธรหัสขีดล่างบน 8 แผ่นใน fixture เก่าโดยอ่าน DXF จริง Ruff ผ่าน 6 ไฟล์ mypy ผ่าน 3 ไฟล์ production คงเกณฑ์รับงานทั้งหมด

**ถัดไป** อ่านทะเบียนรายข้อและ Phase28I-Next ก่อนเริ่ม ห้ามออก Run หรือสร้าง branch/worktree ซ้ำ ห้ามใช้ราคาอ้างอิงแทนราคายืนยัน อ่านผลตกเดิมเฉพาะเพื่อย้อนสาเหตุ

## 2026-12-13 16:06:18 ICT · ตรวจชุดผู้รับและคำเตือน A6/A7 บน Canvas เดิม 03a2f50

**FAIL — ยังไม่อนุญาตก่อสร้าง** ปิดในเครื่อง 13/40 ค้าง 27 รอข้อมูล 21 ไม่อนุมัติแทนผู้รับผิดชอบ ไม่สร้าง Run หรือสาขา ไม่ซิงก์ Neon

- #34–35 ใช้ T2 ไทย c212e3b1-eea5-4fee-9fc8-eb4e925c518a อ่านอย่างเดียว ตรวจผ่านชั้นบริการและแฟ้มจริงในเครื่อง owner 17/17 engineer 36/36 สารบัญ CRC และ hash ตรง ผู้รับเหมา T2 ยังถูกล็อก 409 ผิดสิทธิ์ 403 สำหรับชุดผู้รับเหมาใช้ API กับข้อมูลทดสอบแยกเท่านั้น 31/31 ก่อนแก้คำเตือน
- เพิ่มไทยคู่ต้นฉบับใน A6/A7 ด้วยคำแปลที่มีในระบบ ตรวจ 18 คู่ 3 หน้า คงอีก 30 เอกสารเดิม ตรวจพบเมื่อเปลี่ยน LOAD-SCHEDULE ในชุดทดลอง ตรวจ Ruff ผ่าน 4 ไฟล์ mypy ผ่าน 3 ไฟล์
- ผลทดสอบรวม 132 ผ่าน 23 ตกจาก 155 ตรวจสาเหตุต่อก่อนปิด หลังคาตรวจจาก PDF และภาพเรนเดอร์ ยังไม่มีผลพิมพ์กระดาษจริง ดู scratch/p28-draft-rates-1213/resume-1545/roof-green.xml กับ review-th/warning-parity.json

## 2026-12-13 15:47:33 ICT · ทวนราคาเทียบ v3 และสถานะหลัง 15:30 น.

**ผ่านเฉพาะการทวนผลซอฟต์แวร์** ปิดในเครื่อง 13/40 เหลือ 27 ข้อ คง 21 ข้อรอข้อมูล ห้ามใช้ก่อสร้าง ทำต่อที่ Canvas เดิมบนฐาน 03a2f50

- ตรวจหลักฐานหลัง Checkpoint เดิม จาก wave.xml ที่ตก 7 และ final.xml ที่มีปัญหาตั้งฐาน 6 ข้อ ไปยัง restored.xml ผ่าน 218/218 ไม่มีข้าม ครบชื่อเดิม 216 และเพิ่ม DB20/25 อีก 2 ข้อ ไม่ต้องทำ migration หรือทดสอบรอบเดิมซ้ำ แฮช 1,336 ไฟล์ตรงก่อนและหลัง พร้อม HEAD และรายการสภาพแวดล้อมที่บันทึกไว้ตรงกัน เว็บ 66 ข้อจากรอบก่อน
- ยืนยัน TH-2026-12-13-v3 แถวอ้างอิง DB20 ของ T1/T5 และ DB25 ของ T4/T6 รวม 4 แถว หกหลัง 68 → 72 แถว (66 จาก 174 ที่รอราคา บวก 6 นอกยอด) จำนวนรอราคายัง 174 แถว T2 ไทยแยก 11 แถวเทียบ 21 แถวรอราคา ยอดเฉพาะที่มีราคา 433,432.43 บาท ห้ามรวมราคาเทียบในยอดจริง
- ตรวจรหัส Run และ SHA-256 ครบ 42 ไฟล์ใน issueFinal กับ PDF พิมพ์ 7 ชุด 14 หน้า รายงานเดิมตรวจภาพ 3 ชุด ติดตามที่ scratch/p28-draft-rates-1213/resume-1545/receipt-v3.json เก็บบันทึกเดิมแล้ว
- ทำต่อข้อ 34–35 ด้วยต้นทางเดิม ทวน ZIP แยกผู้รับหลังแก้ปก ตรวจข้อห้ามก่อนลงนาม ห้ามนำร่างราคา v3 มาปนกับเอกสารรอบอื่น ห้ามซิงก์ Neon ซ้ำ ไม่ส่งขึ้นระบบ

## 2026-12-13 15:30 ICT · ราคาเทียบร่าง v2 และผลทวนเอกสาร

**ปิดในเครื่อง 13/40 เหลือ 27** ทำต่อบน diff เดิม `03a2f50` ไม่สร้างสาขาหรือคัดลอกโครงการ ใหม่เฉพาะร่างทดสอบในฐานแยก ข้อ 20, 22, 24, 28, 29 คืบหน้าแต่ยังเปิด เพิ่มราคาเทียบแยกจาก ปร.4/5 และ VAT ในหน้าเว็บและ Excel เฉพาะร่างใหม่ ไม่แก้ค่าคำนวณหรือราคาที่ยืนยันไว้

หกหลังจาก 40 เป็น 68 แถวเทียบ ใน 174 แถวรอราคาเทียบได้ 62 และมีอีก 6 แถวนอกยอด คงรอราคา 174 เท่าเดิม T2 ไทยแยกตรวจ 5 → 11 แถว (9 ใน 21 และอีก 2 นอกยอด) ยอด 57 แถวเดิม 433,432.43 บาท ไม่ใช่งบทั้งหลัง ตรวจ 7 แบบ × 6 ไฟล์ตรงรหัสรุ่นและยอดเดิม Excel พิมพ์ครบ 7 เล่ม อ่านภาพ T2 ไทย 2 หน้า

หลักฐาน `scratch/p28-draft-rates-1213/` ดู `rates-verified.json`, `issueDraft-independent.json`, `native/`, `wave.xml`, `front.xml` และ `wave-end.json` ตรงเดิม 1,337 รายการ รอบนี้ Backend ผ่าน 209 ตก 7 เพราะการทดสอบ migration เรียก psycopg แทน psycopg2 ที่โครงการใช้ Frontend 66 ผ่าน Ruff, MyPy, TypeScript และ ESLint ผ่าน ต่อด้วยแก้ไดรเวอร์ในชุดทดสอบและทวน SD40 DB20/25 ที่ยังขาด 4 แถว คงฐานทดสอบแยกจนตรวจเสร็จ ไม่มีการส่ง Neon, Commit, Push หรือ Deploy

- กทม. ปร.4 ศูนย์บริการสาธารณสุข 36 บุคคโล 18 มี.ค. 2568 [PDF หน้า 13–15 และ 18](https://webportal.bangkok.go.th/public/user_files_editor/62/PDF_Flile/25680319_0_1_____53.pdf#page=13) ใช้ฉาบและสีอะคริลิก 100% รองพื้น 1 ทับหน้า 2 เที่ยว 241.57 บาท/ตร.ม. เมื่อยังไม่ระบุผิว บาน uPVC 900×2000 และวงกบ 3,895 บาท/ชุดไม่รวมฮาร์ดแวร์ ตรวจทุกบานตามรหัส ห้ามเหมารวมบานต่างขนาด เชิงชาย 20×400×1.6 ซม. 152.25 บาท/ม.
- [SCG ปี 2569](https://www.scghome.com/living-ideas/articles/smartboard_scg_fiber_cement_price_update) ฝ้าชายคาระบายอากาศร่อง 3 นิ้ว 60×120×0.4 ซม. กึ่งกลาง 51–65 เท่ากับ 58 บาท/แผ่น พื้นที่ฉายลบพื้นที่ฐานอาคารสำหรับหลังคาเดี่ยวที่ตรวจย้อนรูปทรงแล้ว T2 21.70 ตร.ม. ปัดขึ้น 31 แผ่น 1,798 บาท เฉพาะแผ่น ไม่มีโครง แรง สี หรือเผื่อเศษ ไม่ใช่ผังตัด
- [สตง. แพร่ 26 พ.ย. 2569](https://www.audit.go.th/sites/default/files/files/purchase/Attach_BOQ_1_0.pdf#page=31) เมทัลชีทตั้งแต่ 0.35 มม. พร้อมฉนวน 309 บาท/ตร.ม. เฉพาะพื้นที่ลาดสุทธิแบบธรรมดา เว้นหลายผืนและแบบรองรับแผง
- [Haier HSU-09VQEC05](https://www.haier.com/th/air-conditioners/hsu-09vqec05.shtml) 9,000 BTU/h R32 ตรงห้องที่คำนวณ [ดูโฮม 10433847](https://www.dohome.co.th/product/haier-air-conditioner-9000btu-inverter-model-hsu-09vqec05-white-10433847) ตรวจ 13 ธ.ค. 2569 ราคาเต็ม 9,490 บาท ไม่ใช้ราคาโปร 8,490 และไม่รวมติดตั้ง 1,010 W ต่างจากร่าง 900 W ต้องทวนโหลดและ EER ห้ามนำ SEER 18.29 แทน EER
- เก็บ `red.xml` 3 กรณีที่ยังไม่มีฟังก์ชันและ `green1.xml` คนละรุ่น ไม่บวกกับ wave ตัวตรวจอิสระรอบแรกอ่านพิกัด XYZ เป็น XY จึงแก้เฉพาะตัวตรวจให้ฉายลง XY ดู `rates-xy.log` และ `issued.log` การทดสอบ API ใช้การจำกัดคำขอในหน่วยความจำเพราะ Redis ในเครื่องไม่พร้อม ไม่ยืนยันระบบจริง ใช้แผนและข้อขอข้อมูลเดิมด้านล่าง ทวนรายการที่มีราคาเทียบแล้วก่อนส่งขอราคา

## 2026-12-13 15:08 ICT · แผนแก้ 27 ข้อและรายการขอข้อมูล

**ปิดในเครื่อง 13/40 เหลือ 27** ยึดทะเบียน [PHASE28I_ISSUE_REGISTER_20261212.md](PHASE28I_ISSUE_REGISTER_20261212.md) กับฐาน `03a2f50` บนสาขาเดิม ข้อมูลที่ให้ไว้แล้วคงเดิม ใช้วัสดุระดับมาตรฐานและราคากรุงเทพฯ หรือบัญชีกลางที่ระบุแหล่งกับงวดได้เฉพาะร่างใหม่เมื่อเว้นว่างและสเปกตรง เลือกยี่ห้อตามสเปก คง 0 และการปฏิเสธ แยกราคาอ้างอิงออกจากยอดยืนยันเสมอ

### ลำดับลงมือก่อนข้อมูลมาครบ

| คิว | ทำต่อจากงานเดิม | เกณฑ์ทวนและสิ่งที่ห้ามสรุปเกิน |
|---|---|---|
| 34–35 | ออก ZIP ด้วยปกที่แก้แล้วครบเจ้าของ วิศวกร ผู้รับเหมา ใช้ชุดทดสอบเดิมที่เข้ากันได้ | เทียบสารบัญกับไฟล์จริง ชื่อไทย เลขแผ่น ขนาด และ SHA-256 เปิด PDF และ Excel พิมพ์สี A7/E3/E4 ตรวจฟอนต์ การทับซ้อน และการล็อกก่อนลงนาม ต้องปฏิเสธชุดผิดผู้รับหรือผิดรุ่น |
| 28 | ไล่จากแบบไป BOQ และย้อนกลับถึงรหัสชิ้นงาน | ข้อต่อ แขวนท่อ แบบหล่อ เชิงชาย ระยะซ้อนและของเสีย ไม่คิดซ้ำ แยกไม่มีแถว วัดไม่ได้ รอราคา และยกเว้น ห้ามใช้ศูนย์กลบข้อมูลขาด |
| 25 | เริ่ม T3/T5 จากนั้น T1/T4/T6 ตรวจระยะเหนือศีรษะตลอดแนวขึ้นลงกับชานพัก | เทียบ A-12, IFC, คาน ฝ้า หลังคา ราว และช่องเปิด ขาดผิวอ้างอิงให้ระบุว่ายังวัดไม่ได้ |
| 27 | เทียบ 8 ป้ายมิติเสริมกับ PDF และทวนเหตุผลเมื่อแผ่นไม่เกี่ยวข้อง | แยก T2 กับตัวอย่างสองชั้น ทดสอบข้อมูลหายและไม่ตรงกัน รอ 03, 18, 21–25 ก่อนปิดครบ |
| 37 | ทวนหน้าจอถึงดาวน์โหลด การล็อก สิทธิ์ตามบทบาท ประวัติรุ่น และความคงที่เมื่อสลับลำดับ | สืบส่วนต่างเดิม 15 มม. และ 3.15 บาทบนอินพุตเดียวกัน ทวนในเครื่องก่อน ผลระบบจริงยังแยกจากผลในเครื่อง |

### ข้อมูลที่ต้องขอหรือยืนยันเพื่อปิด 21 ข้อ

ส่งเท่าที่มี ระบุโครงการ ผู้ออกเอกสาร วันที่ และรุ่นกำกับ ตัดข้อมูลส่วนบุคคลที่ไม่เกี่ยวข้องออก ไม่ต้องให้เจ้าของกรอกค่าคำนวณแทนวิศวกร

| ข้อ | ผู้ให้ข้อมูล | ขอเป็นชุดเดียวกัน |
|---|---|---|
| 23, 01 | เจ้าของ ผู้สำรวจ และวิศวกรดิน | จังหวัด อำเภอ เขตท้องถิ่น รูปแปลงและหมุดเขต ทิศเหนือ ทางเข้า เขตทาง ความกว้างและระดับถนน ระดับดิน จุดอ้างอิง รายงานดินแปลงนี้พร้อมข้อเสนอฐานรากและการทรุด ห้ามใช้ 80 kPa ในร่างเป็นผลสำรวจ |
| 05, 17, 07 | งานระบบน้ำและผู้ขายปั๊ม | จุดรับน้ำ แรงดันที่มี จุดปล่อยน้ำและระดับท้องท่อ เส้นทางและระดับทุกจุดเปลี่ยน ความลาด ช่วงข้ามชั้น ผังสุขภัณฑ์ รุ่นและจุดต่อ ช่องซ่อม กราฟอัตราไหล–เฮดและกำลังไฟรุ่นปั๊มจริง แยกขอบเขตน้ำร้อนและดับเพลิง |
| 09, 03, 04, 02, 19 | วิศวกรไฟฟ้าและผู้ขาย | เอกสารระบบจ่ายจริง เฟส แรงดัน ตัวนำและการเดินสาย แบบตู้ LP-1 ที่ระบุชนิดเมน ขั้ว พิกัดบัส ช่องใช้งาน จำนวนโมดูลและผังจัดวาง พร้อมขนาด ระดับติดตั้ง บานเปิดและพื้นที่ทำงาน รายการอุปกรณ์ป้องกันตรงรุ่น สเปกโคม ตำแหน่ง ความสูงและข้อมูลแสงรายห้อง |
| 20, 21 | เจ้าของ วิศวกรเครื่องกลและโครงสร้าง | ห้องติดแอร์จริง รุ่นและข้อมูลกำลังเย็น กำลังไฟ ประสิทธิภาพ น้ำหนักคอยล์ร้อน ตำแหน่งรองรับและระยะซ่อม แบบโครงหลังคาพร้อมจุดรองรับ หน้าตัด รอยต่อ น้ำหนักบรรทุก วัสดุ ทางลงน้ำฝนและช่องผ่านท่อ |
| 22, 24 | สถาปนิกและเจ้าของ | ระบบเชิงชาย ฝ้าชายคา วิธีติดตั้ง รายละเอียดวงกบ ธรณี ทับหลัง รอยต่อผนัง ทิศเปิด เลือกบานกันชื้น D03 พร้อมอุปกรณ์และขอบเขตราคา |
| 29, 32 | ประมาณราคา ผู้ขาย และผู้ดูแลบัญชีกลาง | รุ่น รหัส หน่วย พื้นที่ งวด ราคาแยกวัสดุและค่าแรง ขนส่ง VAT และแหล่งอ้างอิง ทวนหมวดเฉพาะ 76 รหัสจาก 8 กระดาษทรายและ 68 กลุ่ม 15 คงผลหน่วย 4,462 รหัสตามข้อ 31 ไม่ซิงก์ Neon ซ้ำ |
| 10 | ผู้รับผิดชอบแต่ละสาขา | รายชื่อมาตรฐาน ฉบับปี เอกสารที่ใช้อ้างอิงได้ และผู้ตรวจรับจริง ตรวจแหล่งค่าก่อนรับรอง ไม่ให้เจ้าของรับรองค่าเทคนิคแทน |
| 36 | ผู้รับระบบ | รุ่นหรือไฟล์เปิด Lapin ที่ต้องใช้ตรวจรับ เครื่องและ GPU เป้าหมาย เกณฑ์เวลาเปิด เวลาต่อเฟรมหรือ FPS ที่ยอมรับ และขนาดโมเดลทดสอบ ใช้หลักฐาน GTX 1050 เดิมเป็นฐานเทียบเท่านั้น |
| 08, 18, 06 | ทีมแบบและวิศวกรประสานงาน | ใช้ข้อมูล 05, 17 สร้างท่อ IFC ที่มีระดับจริง ใช้ 03–04 เทียบตู้ใน PDF กับ CAD จากรอบเดียวกัน แล้วตรวจจุดชนและระยะซ่อมทั้งสองฝั่ง ขออนุมัติช่องเจาะหรือปลอกท่อจากโครงสร้างเมื่อเกี่ยวข้อง วัตถุหายไม่เท่ากับไม่ชน |

### รายการสำหรับขอราคา T2 ไทย

อ้างอิงร่างทดสอบ `0cdee28f-e7ca-455b-b2f3-f5ddcb478872` ใน `scratch/p28-closed13-1213/issue13/T2Thai/` ข้อมูลเดิมคือ 1 ชั้น 2 ห้องนอน 1 ห้องน้ำ 3 คน จอด 1 คัน 12 × 20 ม. 60 ตร.ว. หันใต้ จั่ว 25° งบ 1.8 ล้านบาท ใช้ตรวจโปรแกรมเท่านั้น เก็บข้อมูลแปลงจริงแยกต่างหาก

**21 แถวรอราคาเป็นส่วนหนึ่งของข้อ 29** แยกจาก 21 ข้อที่ต้องใช้ข้อมูล ไม่มีการบวกกับ 174 แถวของ T1–T6 จำนวนและสเปกด้านล่างมาจากร่างเพื่อให้ผู้ขายตรวจตรงรายการ ยังไม่ใช่คำสั่งซื้อ

| หมวด | แถว | สิ่งที่ให้เทียบราคา |
|---|---:|---|
| RCBO | 11 | ร่างระบุ 1 ขั้ว 30 mA พิกัดตัด 6 kA กลุ่ม 6 A จำนวน 6 วงจร, 10 A จำนวน 4 วงจร, 16 A จำนวน 1 วงจร ขอราคาแยก 3 กลุ่มเมื่อรุ่นและสเปกทุกช่องตรงกัน ให้ผู้ตรวจยืนยันชนิดก่อนนำไปใช้ |
| เหล็ก | 3 | DB12 SD40 695.67 กก., DB16 SD40 330.43 กก., RB9 SR24 290.42 กก. |
| ฉาบและทาสี | 2 | ภายนอก 112.47 ตร.ม. ภายใน 261.99 ตร.ม. หักช่องเปิดแล้ว ขอระบบผิวและค่าแรงแยก |
| แอร์ | 2 | C-09 และ C-10 ร่าง 9,000 บีทียูต่อเครื่อง ขอรุ่นและขอบเขตติดตั้งจริง |
| หลังคา | 1 | ผืนลาด R1 สุทธิ 134.391 ตร.ม. ระบุวัสดุ ระยะซ้อน ของเสีย และรายการที่รวมมาแล้ว |
| ประตู | 1 | D03 ขนาด 900 × 2,000 มม. เชื่อมครัวกับห้องน้ำ รอยืนยัน uPVC หรือ WPC พร้อมวงกบและอุปกรณ์ |
| ปั๊ม | 1 | C-11 ระบุ 208.7 W จากการคำนวณเบื้องต้น รอรุ่นและกราฟจริง ห้ามจับราคาตามวัตต์ใกล้เคียง |

ตรวจยอดจาก `cost.json` และ `calc-local.json` ของแต่ละรอบแล้ว T2 ไทยมี 15 ช่วงท่อที่ขาดระดับรวม 59 จุด ส่วน T1–T6 มี 165 ช่วงขาดระดับ 636 จุด รวมช่วงข้ามชั้นเชิงสัญลักษณ์ 15 ช่วง ตรวจ DN100 ที่ขาดความลาดอีก 5 ช่วงในชุดหกหลัง ไม่ส่งรายการให้เจ้าของกรอกทีละจุด ให้ผู้ออกแบบส่งผังระดับและจุดต่อ

**กันงานเดิมเสีย** ตรวจ Run และ diff ก่อนแก้ ยึด `SCAFFOLD Second Brain/Regression Phase 28I.md` ใน Obsidian รันกรณีผ่านและปฏิเสธในส่วนที่เปลี่ยน บันทึกรายชื่อและผลแยกตามรุ่น หากตกเปิดข้อเดิมกลับ ห้ามซ่อนคำเตือน ลดเกณฑ์ หรือรวมผลคนละรอบ เมื่อพร้อมจึงทวนชุดเต็มก่อนพิจารณาขึ้น Cloud รอบนี้วางแผนและทวนข้อมูลที่บันทึกไว้ ไม่มีการเปลี่ยนโปรแกรมหรือเพิ่มยอดปิด

## 2026-12-13 14:50 ICT · ทวน 13 ข้อเสร็จแล้ว แก้ข้อ 12 ทั้ง API และ CAD

**ขอบเขตที่ขอตรวจ** 11–16, 26, 30, 31, 33, 38–40 เท่านั้น ฐาน `03a2f50` บน `codex/phase28-engineer-ready-cad` พร้อมงานเดิมในเครื่อง ใช้ชุดทดสอบแยก ไม่เปิดสาขาหรือคัดลอกงานลูกค้า หลักฐานทุกชื่อด้านล่างเริ่มจาก `scratch/p28-closed13-1213/` เว้นแต่ระบุไว้ต่างหาก

| ข้อ | สิ่งที่ตรวจจริงและเกณฑ์ที่ใช้ปิด | หลักฐาน |
| --- | --- | --- |
| 11 | เทียบโปรไฟล์บ้านรุ่น 1 ระหว่างตัวสร้างสเปกกับระบบคำนวณ ทั้งสเปกขาดข้อมูลและสเปกที่กรอกแล้ว คงค่าเก่าสำหรับข้อมูลเดิมและรักษา 0 คันที่ลูกค้าระบุ | `final-backend.xml` ชุด runtime_spec และ spec_compiler |
| 12 | เจอปัญหาสองจุดและแก้ทั้งคู่ รายละเอียด API กับผังพิมพ์อยู่ใต้ตาราง ตรวจ 12 × 16 ม. ได้ 48 ตร.ว. และแยกกรณีหน้ากว้าง 10 ม. ถนน 12.50 ม. เขตจริงยังรอข้อมูลสำรวจ | `site-and-versions.json`, `site-download.xml`, `site-native-fixed/` |
| 13 | สลับคำตอบ 21 ปุ่มใน 9 กลุ่มครบ 32 ทิศทาง ผ่าน API ในเครื่องกับ PostgreSQL ดึงสเปกเก่าและใหม่ 64 รุ่น ยืนยันการเลือกและเวอร์ชันล่าสุด คง JSON รุ่นก่อนทุกคู่ | `issueTurns/*/passed.json` และ `turns.json` ต่อคู่ ชุดเดิม Chromium 41 รอบเป็นหลักฐานเก่า |
| 14 | คำนวณผนังอิสระจากพิกัดจริงรวม 334 ช่วง 12 ชั้นใน 7 กรณี หักช่องเปิดและตรวจพิสูจน์ปริมาณรวม กรณี T2 ไทยแยกจาก T2 ภาษาอังกฤษ | `issue13-wall-volumes.json`, `issue13/*/BOQ-ARCH.xlsx` |
| 15 | เทียบช่วงเสา 116 คาน 150 ฐาน 66 กับกริด ขนาด จุดรองรับและสมดุล ตรวจขนาดใน C4 และยอดคอนกรีต เหล็ก แบบหล่อใน C4 กับ STR-CALC ใช้ V2 เป็นหลัก V1 สำหรับเปรียบเทียบ | `civil-roof-site.json`, `verify.py` ขอบเขตความตรงกันของข้อมูลเท่านั้น |
| 16 | ตรวจขนาดและสถานะ 413 รายการ คานคอดินรวมแล้ว 89 พื้นดินไม่มีแบบท้อง 7 รอตรวจ 317 ไม่มีบวกราคาซ้ำ ทดสอบปฏิเสธค่าว่าง ติดลบ และไม่มีหลักฐาน | `civil-roof-site.json`, `final-backend.xml` ชุด estimate_review |
| 26 | เทียบจุดขอบหลังคาและแบบ A7 กับ IFC ของ T1, T5, T6 ปั้นหยา 30° และ 25° แยกเพิงโรงรถ 5° พื้นที่ฉายร่วม 2.5925 ตร.ม. ต่อหลัง T6 มีผนังซ่อนหลังคา 4 ด้าน | `civil-roof-site.json`, `T1-A7.png`, `T5-A7.png`, `T6-A7.png` |
| 30 | ใช้บัญชีราคาจำลองสองรุ่นบนสเปกเดิม เปลี่ยนราคาหนึ่งรหัส ตรวจส่วนต่างตรงกับปริมาณ ตรวจหน่วย จำนวน รหัสอื่น วงจร และผลโซลาร์คงเดิม | `final-integration.xml` กรณี price_book_mutation |
| 31 | ตรวจหน่วยและคำไทยจากต้นทางถึงชุดข้อมูลในเครื่อง 4,462 รหัส รวมม้วน ตัน ถุงละ 100 ก้อน และทดสอบไม่คัดลอกราคาผิดรหัส ตรวจ SHA-256 ตรงกับหลักฐาน Neon เดิมเวลา 13:36 น. ไม่มีการอ่านหรือเขียน Neon รอบนี้ ราคาอนุมัติ 0 รายการตามหลักฐานเดิม | `inventory.json`, `scope.py`, `test_phase28i_catalog_units.py` |
| 33 | ตรวจ 4,291 สูตรใน 35 เล่ม เทียบผลรวมกับเอกสารเจ้าของบ้าน 7 ชุด ทดลองเพิ่ม 100 บาทต่อหน่วยใน Excel จริงโดยไม่บันทึก ตรวจส่วนต่างฐานรวม VAT 7 เล่ม แยก VAT 28 เล่ม ตรวจแฮชเดิมหลังปิด | `issue13-independent.json`, `issue13/excel-edits.json` |
| 38 | ตรวจชนิดข้อมูลโค้ดที่เกี่ยวข้องทั้งฝั่งระบบ ภาษาและหน่วยวัด รวมฟังก์ชันที่แก้ ตรวจ Ruff และ TypeScript ฝั่งเว็บ คำสั่ง MyPy ชุดภาษาเริ่มต้นชนชื่อแพ็กเกจ แก้คำสั่งด้วย explicit package bases แล้วผ่าน | `typed.log`, `typed-root.log`, `types-site.log`, `site-cad-types.log`, `ui.exit` |
| 39 | ทดสอบด้วยการยกระดับ DeprecationWarning และ FutureWarning เป็นข้อผิดพลาด ตรวจรายชื่อผลจริง ไม่มีเตือน UTC ในรอบหลังแก้ รอบแรกเปิดตรวจ encoding เพิ่มจากตัวแปรที่ตั้งเป็นข้อความ 0 จึงมี EncodingWarning 48 และ 7 รายการ แยกจากปัญหา UTC | `regression.log`, `integration.log`, `final-backend.log`, `final-integration.log` |
| 40 | เทียบรายการเว็บกับตัวสร้างและไฟล์ T2 เดิมครบ 32 รหัส ตรวจรายการส่งมอบเดิมกับส่วนที่ยังรอข้อมูลวิศวกรรม แยกภาพตกแต่งออกจากเกณฑ์ส่งงาน | `inventory.json`, [ขอบเขตเอกสาร](PHASE28I_DELIVERY_SCOPE_REVIEW_20261213.md) |

### ลำดับหลักฐานและข้อจำกัด

1. ก่อนแก้ข้อ 12 ชุดแรกผ่าน 468/468 ชุดเชื่อมต่อผ่าน 11/12 เก็บผลตกที่ `integration.xml` สร้างผลทดสอบในเครื่อง 7 กรณีจาก T1–T6 และ T2 ไทย รวม 82 ไฟล์ ตรวจรหัสรอบและแฮชทุกไฟล์ อ่าน PDF 44 ไฟล์ 158 หน้า ตรวจ PDF/A-2b ผ่าน 44/44 ด้วย veraPDF ทวนภาพตัวอย่าง X3, C4, A7 สามแผ่นและ STR-CALC ทั้ง 7 เรื่องเริ่มจากคำตอบปกติ ไม่มีการแก้ที่ดิน ดู `first-audit.json` และ `pdfa.xml`
2. แก้ `create_brief_turn` ใน `src/backend/app/api/brief.py` เมื่อยืนยันแก้พื้นที่ กว้าง หรือลึกตรงค่าที่เสนอและแก้ข้อขัดแย้งแล้ว ให้สร้างร่างได้หากเหลือเฉพาะการทวนของวิศวกร คงสถานะรอตรวจ ทดสอบปฏิเสธ 48 หรือยืนยัน 49 บน 12 × 16 ม. ต้องไม่มีร่างและไม่มีวัตถุในฐานข้อมูล ทดลองแก้ความกว้างและลึกเป็นภาษาไทย อ่านพิกัด 4 มุมจากร่างกรณีแก้พื้นที่และคำนวณได้ 192 ตร.ม. ตรงกับ 48 ตร.ว. ของผู้ใช้
3. หลังแก้ API ก่อนแก้ CAD ผ่าน 602/602 และ 16/16 รายชื่อไม่ซ้ำ ครบ 480 กรณีจากรอบแรก ไม่มีข้ามหรือผิดพลาด ตรวจ 1,336 รายการคงเดิมระหว่างรัน ดู `results.json` หน้าเว็บ 110/110 จาก 7 ไฟล์ทดสอบระดับคอมโพเนนต์และ TypeScript แยกรอบ ไม่มีการอ้างเป็นผลเว็บจริงทั้งระบบ
4. พิมพ์ไฟล์จาก ZIP จริงด้วย AutoCAD Core 2026 พบแผ่น SITE-PLAN ใน floor-1.dxf ข้อความทับกัน 2 คู่และมีเพียงก้านทิศ แผ่น A-101 เดิมอ่านได้ แก้การเรียงข้อความใน `draw_site_plan_view` ให้ใช้ `_reflow_site_annotations` เช่นเดียวกับแผ่นหลัก แยกป้ายทางเข้า เพิ่มหัวลูกศรและเผื่อกรอบพิมพ์ รักษาเส้นทางเดิมของข้อมูลสถาปัตย์ที่บันทึกก่อนมีรุ่นวิธีคำนวณโยธา กรณี 4 ทิศตก 4/4 ก่อนแก้ แล้วผ่าน 4/4 ดู `floor-red.xml` และ `floor-green.xml`
5. หลังแก้ CAD สร้างและดาวน์โหลด X3 กับ ZIP จาก Brief ทดสอบเดียวกันในโครงการทดสอบใหม่ ผ่าน 1/1 ตรวจ ZIP และ DXF ครบ 6 ไฟล์ ข้อผิดพลาดและรายการซ่อม 0 เปิด A-ARCH บันทึก DWG เปิดใหม่ ตรวจ AUDIT 0/0 สองครั้ง พิมพ์ A-101 จาก DWG และ SITE-PLAN จาก DXF โดยใช้ Sarabun ตามชุดไฟล์ ตรวจแฮชและคืนฟอนต์ครบ ตรวจตัวเลข 10.00 ม. และถนน 12.50 ม. แยกกัน ตำแหน่งจุดและทิศของแปลงเดิมคงอยู่ ไม่มีคู่ข้อความซ้อนหลังแก้ วัดระยะบนกระดาษทั้งสองแผ่นที่ 1:150 คลาดไม่ถึง 0.01 มม. จาก 66.667 × 133.333 มม. ผัง X3 ที่ 1:100 วัดได้ 100 × 200 มม. ตรวจภาพ [ก่อนแก้](../../../scratch/p28-closed13-1213/floorpaper.png) · [หลังแก้](../../../scratch/p28-closed13-1213/fixed-floorpaper.png) · [แผ่นหลัก](../../../scratch/p28-closed13-1213/fixed-sitepaper.png) · [ผลวัด](../../../scratch/p28-closed13-1213/native-site-comparison.json) ครั้งแรกในสภาพแวดล้อมจำกัดเปิดไฟล์ตั้งค่า AutoCAD ไม่สำเร็จ เก็บ log `site-native/proof1` ไว้ ผลข้างต้นใช้การเปิดในเครื่องจริงที่ `site-native/proof2` และ `site-native-fixed/proof2`
6. ชุดผังและทิศ `site-full.xml` ผ่าน 62/63 ข้อ A1 อ่านแถบมาตราส่วนสูง 5 มม. จากรูปแบบเดิม วัดสองหน้าปัจจุบันได้ 4.5 มม. ทวนแล้วพบตัวตรวจวงทิศยึดขนาดเก่าอีกจุด จึงได้ 9/10 ใน `site-scale.xml` ปรับเฉพาะตัวตรวจ A1 ให้ยืนยันแถบ 5 ช่วงติดกัน ช่วงละ 1 เมตร รวม 5 เมตร คงเกณฑ์เดิม 0.002 มม. ในหน่วยแบบ วัดวงทิศ 15 มม. ก้าน 11 มม. ตรวจทิศ ปีกหัวลูกศรสองข้างและตำแหน่งชื่อทั้ง A1 และ X3 รอบ `site-verified.xml` ผ่าน 10/10 รวมกรณีที่ตก ครอบคลุมแถบ 7 มาตราส่วน ชุดนี้ทับซ้อนกับ 63 กรณีเดิม ห้ามบวกยอดหรืออ้างว่ารันใหม่ทั้งระบบ
7. [ผลตรวจสุดท้าย](../../../scratch/p28-closed13-1213/closure.json) ตรวจซอร์สระหว่างรัน 1,336 รายการเท่ากัน แก้โค้ด 4 ไฟล์และทดสอบ 3 ไฟล์จากจุดเริ่มรอบนี้ ไม่รวมงานเดิมและบันทึก ขั้นทดสอบใช้ฐานในเครื่องและตัวจำกัดคำขอในหน่วยความจำ ตรวจรหัสฐานชั่วคราวตรงกับงานทดสอบก่อนล้างครบทั้ง 3 ฐาน ดู `cleanup.json` กับ `cleanup-site.json` ไม่แตะข้อมูลโครงการจริง ไม่ได้ Commit, Push หรือ Deploy

**รับช่วง** คงปิด 13/40 เหลือ 27 ข้อที่พักไว้ รอข้อมูล 21 ข้อ แก้บางส่วน 27, 28, 34, 35 รอตรวจ 25, 37 ทำต่อเฉพาะเมื่อผู้ใช้ขยายขอบเขต ห้ามสร้าง branch หรือ Design Run ซ้ำ หากแก้ผังหรือการจัดหน้าครั้งต่อไป ตรวจทั้ง PDF และผลพิมพ์ CAD ทั้งสองแผ่น อย่ายกผลตรวจข้อมูลนี้เป็นใบรับรองโครงสร้าง ราคา หรือแบบก่อสร้าง

## 2026-12-13 14:09 ICT · ข้อ 34–35 ปกเอกสารและสารบัญตามผู้รับ

ปิด 13/40 เหลือ 27 ข้อ แก้บางส่วน 27, 28, 34, 35 ทวนซ้ำ 25, 37 รอข้อมูล 21 ข้อ รวมข้อ 10 แล้ว ข้อ 31 ปิดเฉพาะหน่วยและข้อความ ทวน 4,462 รหัสตรงกัน ราคายังไม่อนุมัติ ห้ามซิงก์ซ้ำ

- ตรวจผลที่ค้างจาก 13:51 น. แล้ว `zip-final-engineer.log` ผ่าน 1/1 หลังแก้ตัวตรวจคู่เอกสาร ก่อนเปลี่ยนปก แยกจาก ZIP 17 กรณีรอบแรกและชุดตรวจแบบ 511 เว็บ 188 บัญชี 83 ห้ามบวกยอดหรือเริ่มรอบเดิมซ้ำ
- เปิด ZIP เดิมของ T2 รอบ `1a1b273d` ตรวจ CRC ขนาด SHA-256 รหัสรอบ และสารบัญ A-01 ในไฟล์ A-00 ตรงกับรายการในบัญชีเจ้าของบ้าน 17/17 และวิศวกร 36/36 (32 รหัส) เอกสารร่วมตรงกัน 16/17 อีกหนึ่งฉบับคือ A-00 ซึ่งระบุสารบัญตามผู้รับ ไฟล์เดิมเก็บไว้ตามเดิม
- แก้เฉพาะการแสดงผลใน `src/backend/app/services/package_bundles.py` ฟังก์ชัน `_generate_cover_pdf` เพิ่มชื่อผู้รับภาษาไทยทั้งสามบทบาท รหัสโครงการ รอบออกแบบ เวลาอ้างอิงของแบบหรือเวลาสร้างเอกสารตามต้นทาง และคำเตือนห้ามใช้ก่อสร้าง รักษาชื่อภาษาอังกฤษและลายน้ำ PRELIMINARY
- เพิ่มการตรวจใน `src/backend/tests/services/test_pdf_archival.py` ก่อนแก้ตก 6/6 ที่ชื่อผู้รับภาษาไทย หลังแก้ข้อความผ่านทั้งโมดูล 25/25 เปิดภาพพบลายน้ำพาดแถบข้อมูล 6/6 จึงย้ายลงกลางพื้นที่ว่างและเพิ่มการตรวจขอบ ทวนเฉพาะปกรุ่นสุดท้ายผ่าน 6/6 ตรวจภาพพิมพ์ทุกหน้าและ veraPDF 1.30.4 ผ่าน PDF/A-2b ทั้ง 6 ไฟล์ Ruff ผ่านสองไฟล์ MyPy ผ่านตัวสร้างปก
- หลักฐาน `scratch/p28-class-print-1213/cover-34/` ดู `t2-original-index.json`, `before.xml`, `after.xml`, `after-watermark.json`, `final.xml`, `final-watermark.json` และภาพใน `final-tmp` ซอร์สปก fa25023d5223 ชุดทดสอบ c6aa0fad26fb ฐาน 03a2f50 สาขาเดิม ยังไม่ Commit, Push หรือ Deploy ไม่มีการสร้าง Design Run ใหม่

### ลำดับทดสอบต่อ

1. **34 และ 35** ออก ZIP ด้วยโค้ดปกใหม่จากข้อมูลเดิม ทวนชื่อผู้รับ ภาษาไทย รหัสที่ต้องใช้ สารบัญ และไฟล์จริงของแต่ละชุด ตรวจการระงับผู้รับเหมาก่อนลงนามและทวนกรณีลงนามครบในชุดทดสอบ เปิด PDF และ Excel ดูงานพิมพ์สีจริงที่ A7, E3, E4 และฉบับขยาย ตรวจฟอนต์ ขนาด เส้น สัญลักษณ์ และข้อความซ้อน ผลปก 6 หน้าไม่ครอบคลุม ZIP ใหม่ทั้งชุด
2. **28** เทียบปริมาณรายชิ้นกับแบบและ BOQ ของรอบเดียวกัน เริ่มข้อต่อ อุปกรณ์แขวน เชิงชาย ระยะซ้อนและของเสีย แยกรอข้อมูลและรอราคาออกจากยอด
3. **25 และ 27** ทวนระยะเหนือศีรษะตลอดทางเดินบันได T3/T5 ก่อน แล้วทวนอีกสามหลังด้วย IFC, A-12 และผลชน จับคู่มิติรูปด้าน T2 อีก 8 ป้ายกับ PDF มุมเดียวกัน แยกจากผลแปลนพื้น รอต้นทางที่จำเป็นก่อนปิดทั้งข้อ
4. **37** ทวนหน้าจอถึงดาวน์โหลดจริงตามบทบาท ประวัติรุ่นและผลออกซ้ำเมื่อข้อมูลเดิม ตรวจส่วนต่าง LP-1 15 มม. และยอด 3.15 บาท ยังไม่ขึ้น Cloud จนผ่านเกณฑ์ในเครื่อง ตรวจเจ้าของงานก่อนปิดฐานทดสอบพอร์ต 56631 เฉพาะ p28partial1315 และ p28catalog1317 ห้ามแตะ p37review

## 2026-12-13 13:00 ICT · ข้อ 10, 34, 35 ในเครื่อง

ปิดแล้ว 12/40 เหลือ 28 ข้อ · แก้การพิมพ์ชื่อหมวดใน Excel แก้หมายเหตุซ้อนในแผนภาพไฟฟ้า DXF และรักษาค่า 0 ของพลังงานชาร์จรถเมื่อคำนวณโซลาร์แล้ว ข้อ 10, 34 และ 35 ยังเปิด รุ่น 03a2f50 ผ่าน Cloud Build ก่อนแก้ชุดนี้ งานล่าสุดอยู่ในเครื่อง ยังไม่ได้ส่งขึ้นระบบ ข้อ 37 ยังรอทดสอบจริง

ทำต่อจากข้อ 34 ตรวจภาษาและรหัสในไฟล์ผู้รับกับ ZIP แยกตามสิทธิ์ ข้อ 10 ทวนคิววิศวกร ห้ามเริ่มข้อ 13 ซ้ำ · ผลละเอียดในแผน Obsidian PHASE28I_PHASE_1_4_REMEDIATION_PLAN_AND_CHECKPOINT_20261212.md หัวข้อ Handoff 13 ธันวาคม · หลักฐาน scratch/p28-class-print-1213/

## 2026-12-13 11:18 ICT · ทำต่อในโครงการเดิมหลัง Checkpoint 49

**ปิดเพิ่ม 5 จาก 33 ข้อ เหลือ 28 จาก 40 ข้อ** ปิดข้อ 12, 13, 15, 16 และ 30 รวมปิดแล้ว 12 ข้อ แก้บางส่วน 14 ติดข้อมูล 12 รอทวน 2 ข้อ ยังไม่ผ่านเกณฑ์ส่งก่อสร้างและยังไม่ได้ขึ้น Cloud

**ห้าม Duplicate งาน ทำต่อในฟังก์ชันเดิม และแก้ไปทดสอบไป** ใช้โฟลเดอร์ `D:\Linux_Work\SCAFFOLD_canvas_detail` สาขา `codex/phase28-engineer-ready-cad` ฐาน `f49d2c4f3a3f64ee8d03e9412ce589b2ff028e15` ใช้ Commit ที่บันทึกหน้านี้เป็นจุดตรวจใหม่ เทียบฐานเดิมด้วย git log ก่อนแก้ต่อ ห้ามสร้าง worktree หรือสำเนาโครงการใหม่ ห้ามแตกไฟล์สำรองหรือใช้แพตช์ทับงานในเครื่อง ห้าม reset หรือทิ้งไฟล์ใหม่เพื่อให้สถานะ Git สะอาด

### ผลก่อนหน้า 13 ธันวาคม 2569 เวลา 11:18 น.

**ปิดข้อ 12 เฉพาะการรับข้อมูลและออกผังเบื้องต้น** ระบบแยกถนน 6 ม. ออกจากแปลง 12 × 20 ม. ได้ทั้งรอบแรกและรอบเลือกแปลงใหม่ ระบุ 60 ตร.ว. เก็บเป็นข้อมูลผู้ใช้ เว้นว่างคำนวณได้ 60 ตร.ว. คำว่า “ใช่” ไม่ผ่านกรณี 61 ตร.ว. แปลงรูปตัวแอลหรือยังไม่เลือกแปลง อ่าน PDF X3 กลับได้หน้าบ้านทิศใต้ ขนาดแปลงและถนนตรงคำขอ ทดสอบมุมเหนือ 0° แยกจากทิศหน้าแปลงและทิศเฉียง ข้อ 23 ยังต้องใช้โฉนด แนวเขต ถนนและทิศสำรวจจริง

**ข้อ 10 และ 37 ยังเปิด** คิวตรวจเคยอ่านได้ 0 จาก 98 ค่า แก้ให้อ่านสเปกที่มีเครื่องหมายเฉพาะวิศวกรพร้อมหน่วยและที่มา คงค่าศูนย์และไม่แสดงซ้ำกับค่าเดิม วิศวกรสมาชิกเห็นครบ 98 ค่า บุคคลนอกโครงการเข้าไม่ได้ เจ้าของลงนามไม่ได้ วิศวกรลงนามก่อนมีรอบออกแบบไม่ได้ ตรวจหน้าจอ React แยก 3 บทบาทด้วยข้อมูลจำลองแล้ว ยังต้องทวนหน้าใช้งานจริงกับมาตรฐานฉบับเต็ม ข้อมูลต้นฉบับ T2 และโปรแกรมปลายทาง

ทดสอบชุดส่งมอบในเครื่อง 19 รหัสจากรอบเดียวกัน ใช้เอกสารที่สร้างจริงแทนข้อความจำลอง ตรวจสิทธิ์สมาชิก การล็อกชุดผู้รับเหมาก่อนลงนาม การลงนามจำลองครบ 4 สาขาและประวัติทั้งสองชนิด ตรวจ ZIP เจ้าของ 8 รหัส วิศวกร 19 รหัส ผู้รับเหมา 15 รหัส เทียบ SHA-256 กับบัญชีไฟล์และทวนข้อมูลข้ามเอกสารชุดวิศวกรผ่าน

**ข้อ 28 ยังเปิด** รายการรอยต่อหัวผนัง 3 แถวในทะเบียนเดิมไม่มีหมวด จึงทำให้ BOQ-CONC ส่งออกไม่ได้ จับคู่เฉพาะรหัสปริมาณจากรอบเดียวกัน เก็บสถานะรอราคา ไม่เพิ่มยอด ไม่ยอมรับปริมาณขัดกัน เปิดอ่าน BOQ-ARCH, BOQ-CONC และ OWNER-SUMMARY รอบเดียวกันแล้ว การตรวจรายการที่ยังไม่มีปริมาณและราคาเป็นงานต่อข้อ 28–29

Backend ชุดรวม 251 ผ่าน ชุด BOQ 75 ผ่านซึ่งมีกรณีซ้ำกับชุดรวม ตรวจ API และไฟล์เฉพาะรอบ 7 ผ่าน ตรวจชุดส่งมอบแยก 1 ผ่าน Frontend เดิม 29 ผ่านและทวนส่วนแสดงผลจำลอง 3 บทบาทผ่าน ตรวจ Ruff, ESLint, TypeScript และ git diff --check ผ่าน ไม่บวกผลข้ามชุด

ผลรอบ 11:18 น. มาจากการทดสอบก่อน Commit บนสาขาเดิม ตรวจผล CI และ Cloud Run ของแต่ละรุ่นแยกกัน ไม่ใช้ฐานจริง ไม่สร้าง ZIP เพิ่มเป็นสำเนาถาวร ทดสอบในเครื่องด้วย PostgreSQL จำลองและตัวจำกัดคำขอในหน่วยความจำ ผลนี้ไม่ครอบคลุม Redis ภายนอกหรือ Cloud ไฟล์ทดสอบเดิม 4 ไฟล์รวมลดลง 17 บรรทัด ขนาดรวมเพิ่ม 3,373 ไบต์ ไม่มีไฟล์ทดสอบใหม่คงค้าง

เทียบ Checkpoint 49 เดิมพบไฟล์เปลี่ยนตามงานสะสม 9 ไฟล์ การตั้งค่า 6 รายการ หลักฐาน 111 รายการและข้อมูลส่งออก 87 ไฟล์ยังตรง ตรวจแฮชรวม 65 เส้นทาง ใช้ `paths` จาก checkpoint-49.json ทับตามลำดับด้วย `paths`, `changedSinceStart[*].after` และ `latestReview.after` ใน q13-latest.json ก่อนเริ่มแก้ต่อ ห้ามกู้แพตช์เก่าทับงานใหม่

### ก่อนเริ่มแก้ครั้งถัดไป

1. ตรวจสถานะด้านล่างก่อนแก้แม้แต่ไฟล์เดียว เปรียบเทียบกับ [Checkpoint 49 ไฟล์](../../../scratch/phase28i-close37-1213/checkpoint-49.json) และ [ทะเบียน 40 ข้อ](PHASE28I_ISSUE_REGISTER_20261212.md) ถ้าเห็นผลใหม่กว่าบันทึก ให้ตรวจ diff และผลทดสอบจริงโดยรักษางานล่าสุด
2. ค้นฟังก์ชันกับชุดทดสอบที่มีอยู่ก่อน เพิ่มการทดสอบที่แสดงอาการเดิม แก้ที่ต้นเหตุในทางเดินเดิม แล้วรันทันทีทั้งกรณีที่พังและกรณีที่ต้องยังถูกปฏิเสธ อย่าสร้างระบบราคา ตาราง หรือเส้นทางสร้างเอกสารคู่ขนาน
3. เมื่อแก้ตัวสร้างเอกสาร ให้ออกและดาวน์โหลดไฟล์จริงจากรอบใหม่ เปิดอ่านกลับ เทียบแหล่งที่มา ปริมาณ หน่วย รุ่นราคาและ SHA กับรอบนั้น เก็บหลักฐานก่อนแก้และหลังแก้แยกกัน ไม่เอาผลคนละรอบมาบวก ยึดซอร์ส เทสต์ การตั้งค่า ล็อก dependency และ HEAD เดิมจนรอบตรวจและตรวจหลักฐานจบ
4. ใช้ค่ากลางที่มีแหล่งอ้างอิงเฉพาะร่างใหม่เมื่อเว้นว่างและสเปกตรงกัน รักษา 0 และคำปฏิเสธของผู้ใช้ อย่าเดาเขตแปลง ระดับ ทิศถนน ชั้นดิน ระดับท่อ หรืออุปกรณ์จริง ให้ผู้รับผิดชอบยืนยันก่อนใช้และบันทึกสิ่งที่ยังขาด

```powershell
Set-Location -LiteralPath 'D:\Linux_Work\SCAFFOLD_canvas_detail'
git status -sb
git log -1 --oneline
& 'scratch/tooling/phase28i-ci312/Scripts/python.exe' -B 'scratch/phase28i-close37-1213/verify_checkpoint.py'
```

ผล MATCH หมายถึงไฟล์ยังตรงจุดตรวจ ถ้าได้ REVIEW ให้ดูเส้นทางที่ต่างก่อนแก้ต่อ การเปลี่ยนหลังจุดตรวจเป็นไปได้ตามปกติ ห้ามแก้ด้วยการคืนไฟล์เก่า ตัวตรวจนี้อ่านอย่างเดียว รวม 42 เส้นทางที่ Git ติดตามกับ 7 ไฟล์ใหม่ ตรวจการตั้งค่า 6 ไฟล์ หลักฐาน 111 รายการ และไฟล์ส่งออก 63 + 24 ไฟล์ บัญชี 32 ไฟล์เก่าถูกรวมแล้ว มี 29 ไฟล์คงเดิมและ 3 ไฟล์แก้ต่อ บวกเส้นทางเพิ่มเติม 17 แห่ง ไม่รวมการแก้เดิมใน API สำหรับ MCP การตั้งค่า และกราฟที่สร้างอัตโนมัติ

### โค้ดที่ทำแล้วและจุดตรวจย้อนกลับ

| ส่วนที่แก้ในที่เดิม | ไฟล์หรือฟังก์ชันหลัก | ทดสอบระหว่างแก้ |
|---|---|---|
| ผนังก่อ ข้อ 14 | `services/design_runs.py` และ `calculators/wall_surface_takeoff.py` ในระบบหลังบ้าน | `test_wall_surface_takeoff.py` รวมกรณีช่องเปิดตัดแนวซ้อน ผนังข้อมูลไม่ครบและผนังผู้ใช้ ตรวจปริมาตรจริงจากพิกัดแยกอีกทาง |
| ราคา ข้อ 28–30 | `api/design_runs.py` พารามิเตอร์ `include_review` ผ่านสิทธิ์เดิม, `generators/estimate_review.py`, `calculators/estimate_reference.py`, `boq_generator.py`, `owner_summary_generator.py`, `thai_boq_forms.py` | `test_phase28i_estimate_review.py` ตรวจแถวซ้ำ ขาด หน่วยและจำนวนไม่ตรง ราคาเทียบแยกจากยอด ตรวจ Excel และ PDF ด้วยไฟล์จริง |
| ตารางไฟฟ้า ข้อ 02 | `calculators/orchestrator.py` ส่งต่อพิกัดตัดจากวงจร ไม่แปลงชนิดเพื่อใช้ราคาอื่น | `test_phase28i_report_source_regressions.py` และเทียบ LOAD-SCHEDULE ทุกหน้าโดยอิงชื่อคอลัมน์ |
| หน้าเอกสาร | `DocumentsPage.tsx`, `EstimateReviewPanel.tsx`, `scaffoldApi.ts` | Vitest สำหรับหน้าราคา หน้ารวมเอกสาร และสัญญา API รวมกรณีผิดรอบและราคาเทียบไม่เปลี่ยนยอด ทวน TypeScript และ ESLint |
| การแก้จากรอบก่อน | คงชุดเดิม CAD, SLD, RCP, ตารางโครงสร้างและผลทดสอบ ZIP ในบัญชี 32 ไฟล์ | เก็บผลเก่า 673 กรณีและ ZIP 10 กรณีแยกจากรอบปัจจุบัน 403 เดิมเกิดในฐานทดสอบที่ตั้งบทบาทไม่ครบ ไม่ใช้วินิจฉัยเว็บจริง |

### ผลที่ทวนเพิ่มในเครื่อง · 13 ธันวาคม 2569 เวลา 03:15 น.

- ข้อ 13 แก้ `_parse_roof` ใน `src/ai/rag/brief_contract.py` ให้การยกเลิกหลังคาโรงรถแบนใช้ได้พร้อมการเปลี่ยนหลังคาบ้าน และคงข้อที่ต้องถามเมื่อระบุว่า “ไม่ยกเลิก” ทดสอบ `test_spec_compiler.py` ก่อนแก้พัง 3 จาก 5 หลังแก้รวมกรณีข้างเคียงผ่าน 104 ตรวจ Ruff ผ่าน ฝั่ง `BriefChat.test.tsx` ผ่าน 9 รวมการเปลี่ยนปุ่ม 32 ทิศทางในหน้าเดียว ตรวจ TypeScript และ ESLint ผ่าน
- รายงานดิบมี 13 ปุ่มและ 16 ทิศทาง ตัวหน้าเว็บปัจจุบันมี 21 ปุ่มใน 9 กลุ่ม ใช้ `scratch/p14-audit-1212/resume_brief.py` โหมด `P14_ALL_PRESETS=1` ทดสอบทุกคู่ในกลุ่มทั้งสองทิศทาง ได้ 28 ทิศทางในรอบแรก อีก 4 กรณีไม่ติดแอร์พร้อมเตรียมโซลาร์หยุดรอคำตอบจริง คำว่า yes ไม่ผ่าน ทดสอบแยกโดยตอบ “ไม่ติดโซลาร์” เมื่อระบบถาม `solar_target_load` จึงผ่านอีก 4 ทิศทาง ห้ามตั้งเป็นคำตอบอัตโนมัติในผลิตภัณฑ์
- ตรวจข้อมูลผ่าน API ในเครื่องแยกจากชุดหน้าจอ รวม 32 ทิศทาง 64 รอบออกแบบและดาวน์โหลด เปิด A7 24, แปลนพื้น 16, แนวท่อ 4 และตารางโหลด 20 ไฟล์ ยืนยันสเปก ข้อมูลรอบเดิม และแฮชไฟล์เดิมคงเดิมทุกคู่ เส้นแปลนพื้นกับแนวท่อเปลี่ยนเมื่อสลับตัวเลือกและตรงกันเมื่อย้อนกลับ ข้อมูลกำกับแนวท่อระบุ Run ส่วน Export ใช้หลักฐานดาวน์โหลด ตรวจเจตนาโซลาร์ถึง snapshot เท่านั้น
- [ผลตรวจฉบับย่อ](../../../scratch/p14-audit-1212/resume1212/q13-latest.json) รวมหลักฐานรายข้อล่าสุดในไฟล์เดียว อ่านรหัสรอบและ SHA-256 จาก browser, structural, formwork และ priceVersions เก็บ ZIP เดิมสำหรับเทียบประวัติ
- ข้อ 15–16 ตรวจจาก `scratch/phase28i-close37-1213/issueall2/` ทั้ง T1–T6 กับ T2 ไทย ตรวจ Run และ SHA ครบ 7 เล่ม มีฐานตาม V2 รวม 66 ฐาน ปริมาตรรายฐานที่ปัด 4 ตำแหน่งรวมตรง BOQ-CONC กับ ปร.4 ทุกชุด ไม่รวมยอดฐานรุ่นเดิม พื้นที่ข้างฐานตามขนาดตรงหมายเหตุแยกจากแบบหล่อคานคอดิน ไม่มีรายการราคาแบบหล่อฐานซ้ำ พบผลต่างสูงสุด 0.00015 ลบ.ม. ระหว่างการรวมปริมาตรรายฐานกับคูณขนาดก่อนปัดที่ T2 ทั้งสองกรณี คงสูตรและราคาเดิม ยังต้องทวนวิธีวัดกับผู้รับผิดชอบ

- **13 ปิดแล้ว** ทวนเพิ่มด้วย Chromium จาก Brief ถึงเปิดตัวอย่างและดาวน์โหลดผ่านหน้าเอกสารในเครื่อง บัญชีจำลอง 3 บัญชี 9 โครงการ 32 ทิศทาง 41 รอบ ตรวจ 41 ไฟล์และข้อมูลเก่าจากฐานทดสอบ ตรวจผลโซลาร์ในตัวเอกสาร ใช้การกลับเข้าหน้าเดิมผ่านเมนูและคีย์บอร์ด พบ HTTP 429 เมื่อโหลดหน้าใหม่ถี่ ไม่แก้ระบบจำกัดคำขอ
- **30 ปิดแล้ว** เปลี่ยนราคาวัสดุคอนกรีตเพียงรหัสเดียวจาก 68 รหัสในบัญชีทดสอบ บวก 100 บาท/ลบ.ม. ในฐานจำลอง โครงการกับสเปกเดิม คำนวณผ่าน UI สองรอบ รุ่น 034EFEF05B7A958B และ 47E465D662512292 ยอด 433,432.43 และ 435,475.18 บาท ตรวจ Excel 5 เล่มและ PDF สรุปต่อรอบ ผลต่าง 2,042.75 บาทรวมภาษีเฉพาะเล่มคอนกรีต ทดสอบแก้ Excel จริง 10 เล่มในหน่วยความจำ ปิดโดยไม่บันทึก แฮชต้นฉบับคงเดิม ห้ามนำราคาจำลองไปใช้งานจริง
- **16 ปิดแล้วในส่วนวัดและแยกราคา** แสดงแบบหล่อรายชิ้นในหน้าเอกสารกับชีตขอบเขตงานของ BOQ-ARCH เฉพาะรอบ V2 ใหม่ที่มี `formwork_scope_version=1` รุ่นเก่าคงรูปแบบเดิม ทวนพื้นที่จากมิติ 413 ชิ้น 7 ชุด รวมในแถวราคาแล้ว 89 คานคอดิน ไม่มีแบบท้องพื้น 7 แผง พื้นที่อีก 317 ชิ้นแสดงแยกโดยไม่เพิ่มยอด ต้องตรวจวิธีหล่อและราคาตามสัญญาใน 28–29
- **15 ปิดแล้ว เฉพาะความตรงกันของผลคำนวณและเอกสาร** ก่อนแก้ข้อมูลกำกับ STR-CALC ของ T2 ระบุเสา 4 ต้นจาก V1 ข้อมูลหลัก V2 มี 8 ต้นและ 8 ฐาน แยกค่าเดิมไว้ใน `legacy_v1_comparison` กำกับหัวข้อ 3–4 และแก้ให้ข้อความพื้นบนดินใช้ค่าจากรอบเดียวกับตาราง ตรวจรายงานโครงสร้างและ C4 ที่สร้างในหน่วยความจำจากข้อมูล 7 ชุด เทียบกริด ระดับ จุดรองรับ แรงตามชุดที่ใช้จริง ระยะหุ้มจากโปรไฟล์ และตำแหน่งมุมฐานใน PDF ครบ 116 ช่วงเสา 150 คาน 66 ฐาน ปริมาตรตรง BOQ-CONC และ ปร.4 เมื่อปัดรายฐาน ผลต่างเมื่อปัดทีเดียวสูงสุด 0.00015 ลบ.ม. คงวิธีเดิม
- ทดสอบเปลี่ยนความหนาพื้นชั้นสองและย้ายจุดรองรับคอยล์ร้อนจำลอง ระบบ V2 รับ `civil.hvac_outdoor_placement` แยก `ground_bracket` และ `roof_frame` ค่าที่ไม่รู้จักต้องหยุดตรวจ ถ้าไม่ระบุยังใช้สมมติฐานเดิมและแสดงในรายงาน ใช้น้ำหนักรวม ไม่ยืนยันตำแหน่งและน้ำหนักจริงรายเครื่อง คงข้อ 01, 20–21 ออกใหม่ผ่าน Chromium บ้านชั้นเดียวและสองชั้นอย่างละ 9 ไฟล์ รวม 18 ไฟล์ ตรวจ STR-CALC, C3, C4, Excel 5 เล่มและสรุปเจ้าของ เทียบแฮชกับฐานทดสอบและตรวจแบบหล่อซ้ำ 84 ชิ้น
- **ข้อ 25 ยังเปิด** ตรวจ IFC บ้านสองชั้น T1, T3, T4, T5, T6 ครบ 10 ช่วงบันไดและข้อมูลชานพัก 15 แห่ง ช่องเปิดไม่ทับพื้นชั้นบน เทียบพื้นที่ลูกนอนและชานพักกับพื้นและคาน 85 ตำแหน่ง ทั้ง 5 หลังยังไม่มีผลวัดระยะเหนือศีรษะตลอดแนว ต้องเทียบฝ้า หลังคา ท้องบันได ราวและ A-12 เพิ่ม โดยเฉพาะ T3/T5
- **ข้อ 37 ยังเปิด** ตู้ LP-1 และชุดราคาเรียงตามหมวด หน่วย ปริมาณและราคา ตรงกันในแบบชั้นเดียว 3 รอบและสองชั้น 2 รอบที่ใช้บัญชีราคาเดียวกัน ยังต้องทวนกรณีเดิม 15 มม. และ 3.15 บาทบนชุดต้นฉบับ รวมสิทธิ์และโปรแกรมปลายทาง

**ผลทดสอบก่อนหน้าเวลา 03:15 น.** รอบรวมหลังแก้ Backend ผ่าน 401 กรณี ไม่มีข้ามหรือพัง Frontend ผ่าน 74 กรณีและทดสอบสัญญา API แยกผ่าน 14 กรณี ตรวจ Ruff, MyPy, ESLint, TypeScript และ git diff --check ผ่าน อินพุต 1,318 รายการคงเดิมระหว่างชุดทดสอบสุดท้าย ผลย่ออยู่ใน `scratch/p14-audit-1212/resume1212/q13-latest.json`

ตรวจ `verify_checkpoint.py` เดิมแล้วขึ้น REVIEW 7 ไฟล์จาก 49 ตามที่แก้จริง การตั้งค่า 6 รายการ หลักฐาน 111 รายการและเอกสาร 87 ไฟล์ยังตรง อีก 2 ไฟล์นอกชุดเดิมเป็น pipeline.py และ test_civil_v2_benchmarks.py ของ Civil V2 ตรวจ SHA-256 ใน `changedSinceStart` ของผลตรวจฉบับย่อครบ 9 ไฟล์และ `paths` ของข้อ 13 อีก 4 ไฟล์ก่อนแก้ต่อ แฮช ZIP เดิมใช้เทียบประวัติเท่านั้น

### คิวถัดไป

ทวนข้อ 10, 25, 28 และ 37 เฉพาะส่วนยังขาด ตรวจข้อมูลจริงตามทะเบียนก่อนปลดล็อกการส่งมอบ ห้ามลงแพตช์ทับ ทำต่อในโค้ดเดิมและทดสอบทุกครั้ง อัปเดต Handoff ใน Obsidian หน้าเดิมทุก 30 นาทีขณะทำงานและก่อนจบรอบ เก็บเฉพาะฉบับล่าสุดที่ใช้แก้ต่อ

ปิด PostgreSQL ที่พอร์ต 56631 แล้ว ลบเฉพาะฐานจำลอง p28local1213s และไฟล์ชั่วคราวของรอบนี้ ตรวจว่า p37review ยังอยู่ ไม่มีสำเนาผลทดสอบขนาดใหญ่เพิ่ม หากใช้ซ้ำตรวจ data directory ของฐานทดสอบในเครื่องและตั้ง DATABASE_URL ให้ชัดเจน เตรียมสคีมาและโปรไฟล์ทดสอบก่อนตรวจบทบาท ไม่ใช้ฐานจริงหรือเปลี่ยน Redis

### งานคงค้างครบ 28 ข้อ

| ข้อ | สถานะ | หัวข้อ | สิ่งที่ต้องทำและทดสอบก่อนปิด |
|---|---|---|---|
| 01 | ติดข้อมูล | โครงสร้าง • ดินและฐานราก | ผลดินของแปลงจริง → คำนวณฐานใหม่ ตรวจฐานร่วม T3 ทั้งสองและให้วิศวกรทวน |
| 02 | แก้บางส่วน | ไฟฟ้า • RCBO กับ MCB | เทียบ RCBO ทุกวงจรกับรุ่นตรงขั้ว กระแส กระแสรั่ว และพิกัดตัด ตรวจไม่ซื้อ RCD ซ้ำ |
| 03 | ติดข้อมูล | ไฟฟ้า • ข้อมูลตู้ LP-1 | ระบุเมน ขั้ว บัส ช่อง โมดูล และผังตู้ ตรวจ SLD ตารางโหลด BOQ และพื้นที่สำรองด้วยรุ่นเดียวกัน |
| 04 | ติดข้อมูล | ไฟฟ้า • ติดตั้งและบำรุงรักษา | ขอขนาดตู้ ระดับติดตั้ง ระยะเปิดและพื้นที่บริการ ตรวจผนัง ประตู และแนวท่อเหนือตู้ |
| 05 | ติดข้อมูล | สุขาภิบาล • เส้นทางสามมิติ | ใส่ระดับที่วัดจริง แยกศูนย์จากค่าว่าง ตรวจ 165 ช่วง 636 จุดและความลาด DN100 โดยแยก 15 แนวสัญลักษณ์ |
| 06 | ติดข้อมูล | โครงสร้างและระบบ • จุดชน | ตรวจ 42 กลุ่มเดิมอีกครั้งหลังมีรูปทรงจริง ต้องรายงานกรณีขาดวัตถุทั้งห้าที่โยงกับบันได |
| 07 | แก้บางส่วน | ประปาและราคา • ปั๊มน้ำ | เทียบกราฟปั๊มกับเฮดและอัตราไหล ส่งกำลังไฟรุ่นจริงถึง PUMP-CALC ตารางโหลดและ BOQ |
| 08 | แก้บางส่วน | IFC • ท่อและสุขภัณฑ์ | ตรวจ IFC หลังมีระดับท่อและจุดต่อ ทดสอบความยาว รูปร่าง และการเข้าถึงจุดซ่อม |
| 09 | แก้บางส่วน | ค่ากลางวิศวกรรม • แหล่งข้อมูล | ทวนแรงดันกับระบบจริง จำนวนตัวนำและแหล่งค่า PF ตรวจไม่เอาค่าแรงดันเก่ามาแทน L–N |
| 10 | แก้บางส่วน | เปิดงาน • ที่มาค่าและการยืนยัน | ตรวจหน้าจอวิศวกร การอ้างมาตรฐานฉบับเต็ม และสถานะเอกสารจริงหลังแก้คิวอ่านสเปกแล้ว |
| 17 | ติดข้อมูล | สุขาภิบาล • จุดต่อสุขภัณฑ์ | ผูกอุปกรณ์กับผนังหรือพื้นจริง ทางออก ช่องซ่อม ดักกลิ่น และปลายทางทุกระบบ |
| 18 | แก้บางส่วน | ไฟฟ้า • ข้อมูลประกอบ CAD | ออก CAD ZIP กับ PDF ใหม่รอบเดียวกัน ตรวจ LP-1 และทดสอบแก้ผนัง ตำแหน่ง ทิศ แฮช |
| 19 | ติดข้อมูล | ไฟฟ้า • แสงสว่างและติดตั้ง | ใช้รุ่นโคมจริง ตรวจระดับติดตั้ง แสงสว่าง เส้นทางเดินสายและสวิตช์กับวงเปิด |
| 20 | แก้บางส่วน | ปรับอากาศ • รุ่นและโหลด | ตรวจ AC รายห้อง พิกัด ประสิทธิภาพ กำลังไฟ ราคา จุดวางเครื่องภายนอกและทางซ่อม |
| 21 | ติดข้อมูล | หลังคา • โครงและน้ำฝน | ตรวจผืนหลังคา โครงรองรับ น้ำหนัก รางและทางลงน้ำกับแบบจริง เทียบ A6 A7 และ IFC |
| 22 | ติดข้อมูล | หลังคา • เชิงชายและฝ้าชายคา | ระบุเชิงชาย ฝ้าชายคาและวิธีติดตั้ง ทวนปริมาณสุทธิและป้องกันคิดซ้ำ |
| 23 | ติดข้อมูล | ผังบริเวณ • เขต ถนน ระยะร่น | ใส่โฉนด แนวเขต ถนน ทิศ ระดับ และทางเข้า ตรวจระยะร่นกับผัง X3 |
| 24 | ติดข้อมูล | ช่องเปิด • ผนังและวัสดุ | ยืนยันบาน D03 วงกบ รอยต่อและราคา ตรวจ A-11 A3 A4 A6 IFC และ BOQ-DW |
| 25 | ทวนซ้ำ | บันไดและโถง • บ้านสองชั้น | ทวนระยะเหนือศีรษะครบแนว ราว ฝ้า แสงสว่างและ A-12 โดยเฉพาะ T3/T5 หลังเทียบ IFC และพื้นที่ช่องเปิดแล้ว |
| 27 | แก้บางส่วน | CAD • ข้อมูลรายแผ่น | ทวนคะแนนรายแผ่น CAD และ PDF ชุดใหม่ ตรวจมิติ 8 ป้ายรวมกรณีไม่มีบันได |
| 28 | แก้บางส่วน | BOQ • ปริมาณงานขาด | ตรวจทะเบียนชิ้นงานที่ยังไม่มีแถว คัดงานขาด ข้อยกเว้น วิธีวัด และเศษวัสดุรายชิ้นเข้าระบบ |
| 29 | ติดข้อมูล | BOQ • ราคาไม่ครบ | ขอหน่วย จังหวัด เดือน สเปก ราคาแรงและวัสดุจริง ตรวจ 174 แถวที่รอราคาในหกหลัง |
| 31 | แก้บางส่วน | Neon • หน่วยและคำไทย | เทียบหน่วยไทยและงวดราคาตามรหัสจริงใน Neon ทดสอบถุงกับก้อน และม้วนกับเมตร |
| 32 | แก้บางส่วน | Neon • หมวดสินค้าและแหล่งที่มา | ทวนหมวดสินค้าและที่มารายรหัส ตรวจประสิทธิภาพแอร์กับสเปกจริง |
| 34 | แก้บางส่วน | ภาษาและรหัส • ไฟล์ผู้รับ | ตรวจคำไทยและรหัสที่หลุดถึงผู้รับทุกชนิดไฟล์ คงรหัสวงจรและรหัสบานที่ใช้งานได้ |
| 35 | แก้บางส่วน | งานพิมพ์และชุดผู้รับ | เทียบ CTB ที่แฮชต่าง ตรวจพิมพ์จริง สารบัญ สัดส่วนและชุดผู้รับหลังแก้ |
| 36 | แก้บางส่วน | โมเดลและ Viewer | เปิด IFC ใน Lapin และ GPU ใช้งานจริง ตรวจการเลือกรหัสข้ามมุมมองและประสิทธิภาพ |
| 37 | ทวนซ้ำ | ระบบและการส่งมอบ | ทวนการแยกสิทธิ์ ประวัติรุ่น โปรแกรมปลายทางและต้นฉบับ T2 ที่เคยต่าง 15 มม. และ 3.15 บาท |

### ประวัติที่ Checkpoint 49 ก่อนงานชุดนี้

รอบปิดงานในเครื่องจากรายการเปิด 37 ข้อ ปิดเพิ่ม 14, 26, 33, 40 รวมปิดแล้ว 7 จาก 40 เหลือ 33 ข้อ มี 12 ข้อรอข้อมูลจริง แก้บางส่วน 17 ข้อ ต้องทวนซ้ำอีก 4 ข้อ ห้ามใช้เป็นใบอนุมัติก่อสร้างหรือปล่อย Cloud

- ข้อ 14 ใช้ชนิดผนังตามโปรไฟล์อิฐฉาบปูนเมื่อข้อมูลตรงกับผนังไม่รับน้ำหนักในร่างใหม่ คงข้อมูลผู้ใช้และพิกัดเดิม พิสูจน์กรณีผนังต่างกันหนึ่งขั้นพิกัด 0.1 มม. ด้วยปริมาตรรวมจริงเมื่อแนวต่อเนื้อไม่มีช่องเปิด ต้นแบบก่อนแก้ไม่ออกปริมาณ ตรวจอิสระด้วยการแบ่งปริมาตรจากพิกัดครบ 302 ช่วงใน 11 ชั้นของหกหลัง บวก T2 ไทยแยก 32 ช่วง T2 ได้ 202.552 ตร.ม. ที่ 848 บาทต่อ ตร.ม. เพิ่ม 171,764.10 บาทก่อนภาษี
- ข้อ 26 สร้างชุดเฉพาะ T1, T5, T6 เจาะจงหลังแก้ชนิดข้อมูล ตรวจ 24 ไฟล์และแหล่งที่มาตามรหัสหลังคา ปั้นหยา 30 และ 25 องศา โรงรถเพิง 5 องศา เงาฉายร่วม 2.5925 ตร.ม. ทั้งสองหลังอยู่คนละระดับ จึงคงพื้นที่ก่อนหักซ้อนและรอราคา ห้ามนำไปหักตรง ๆ ตรวจภาพ A7 ทั้งสามหลัง A-00 กับ A2 ของ T6 เทียบ IFC พบผนังซ่อนหลังคาและเพิง 5 องศา คงข้อ 21–22 สำหรับรอยต่อ โครงและทางน้ำ
- ข้อ 33 ตรวจ ปร.4 ถึง ปร.5 จำนวน 3,794 สูตรใน 30 เล่มของหกหลัง บวก 497 สูตรใน 5 เล่ม T2 ไทย ตรงกับรายงานเจ้าของบ้านทั้ง 7 ฉบับ เปิดด้วย Excel 16 เปลี่ยนราคาในหน่วยความจำ 35 เล่ม ครอบคลุมราคาที่รวมภาษี 7 และแยกภาษี 28 ตรวจยอดและส่วนต่างโดยไม่บันทึกทับต้นฉบับ
- ข้อ 40 ทวนขอบเขตเอกสารเทียบตัวอย่างที่ src/docs/outputs/PHASE28I_DELIVERY_SCOPE_REVIEW_20261213.md ยืนยัน A-12 เป็นภาพตัดสามมิติ ส่วนตารางเหล็กไม่ทดแทนรายละเอียดเสารับแรง งานตรวจจริงคงอยู่ในข้อที่เกี่ยวข้อง

**หลักฐานและสิ่งที่ต้องทำต่อ** เปิด scratch/phase28i-close37-1213/ จากโครงการเดิมที่ HEAD f49d2c4f3a3f64ee8d03e9412ce589b2ff028e15 รักษางานเดิมทั้ง 32 ไฟล์และ 17 เส้นทางเพิ่มในชุด 49 ไฟล์ นับเฉพาะโค้ด การทดสอบและข้อมูลที่เกี่ยวข้อง ห้ามใช้แพตช์เก่าทับ

1. issueall2/T2Thai ใช้ Run c8f1156b-5551-4437-a383-207a4ec95f5c รุ่นราคา AD8A75E99308919B ต้นทุน 406,305.64 บาท ในนี้ 18,780.00 บาทรวมภาษีอยู่แล้ว VAT เพิ่ม 27,126.79 บาท รวมเฉพาะงานมีราคา 433,432.43 บาท มีราคาเบื้องต้น 57 รอราคา 21 งานเทียบย้อนหลัง 5 รายการ 119,670.61 บาทแยกนอกยอด มี 34 จุดต้องตรวจนอกยอด อย่าบวกเป็นงบทั้งหลัง
2. ดู issueall2-independent.json, issueall2-references.json, issueall2-wall-volumes.json, issueall2-cross.json, issueall2/excel-edits.json และ roofs-check.json ผล 63 ไฟล์จาก 7 รอบเก็บคนละชุดกับ 24 ไฟล์หลังคาและชุดเต็มก่อนหน้า 32 ไฟล์ ข้อ 28 จับคู่ 629 แถวในผลคำนวณหกหลังแล้ว มี 30 แถวงานผิวเพิ่ม รวม 659 แถว มีราคา 485 รอ 174 ยังต้องตรวจชิ้นงานที่ไม่มีแถวกับวัสดุหน้างาน ข้อ 30 ทดลองออกใหม่หลังเพิ่มราคาเทียบ ยอดไม่เปลี่ยน รอตรวจเส้นทางเปลี่ยนบัญชีราคาจริงผ่านหน้าเว็บและออกใหม่ทุกเล่มของโครงการเดียวกัน
3. ข้อ 02 ตรวจชนิด ขั้ว กระแส 96 วงจรเทียบตารางจริง เพิ่มพิกัดตัดจากต้นทาง โดยอ่านคอลัมน์ตามชื่อในแต่ละแผ่น ยังไม่กำหนดราคาหรือยี่ห้อแทน ข้อ 08 ตรวจ 150 แนวฉายท่อและ 50 จุดสุขภัณฑ์ใน IFC หกหลัง เก็บ 15 ช่วงสัญลักษณ์แยก ยังขาดระดับ 636 จุด เร่งขอเขตแปลงและถนนพร้อมทิศ ระดับดินและทางน้ำ ผลสำรวจชั้นดิน ระบบไฟหน้างาน รุ่นตู้และตำแหน่งอุปกรณ์จริง ตามข้อ 01, 03–06, 17, 19, 21–24
4. checks3.xml ผ่าน 212 เมื่อบังคับคำเตือนเลิกใช้เป็นข้อผิดพลาด ui3-ui.xml ผ่าน 79 ตรวจ TypeScript และ ESLint แล้ว MyPy เดิมพบ 1 จุดที่ ic_ka อาจว่าง เพิ่มเงื่อนไขตรวจ None ก่อนเทียบ ตัวแก้จุดนี้เป็นความต่างเดียวจากชุด 1,315 อินพุตของ issueall2 หลังแก้ checks4.xml ผ่าน 2 ข้อที่เกี่ยวข้อง Ruff ผ่าน MyPy ผ่าน 10 ไฟล์และออกชุดหลังคาจริง ข้อผิดพลาดตัวตรวจตารางโหลดเดิมอ่านคอลัมน์ตายตัว ส่วนตัวตรวจหลังคาเดิมสมมติรหัส Run บนแถวต้นทางและลำดับผืนคงที่ แก้ตัวตรวจให้เทียบโครงการ สเปก ชุดตรึงรอบ รายการผืนตามรหัส และ SHA ของไฟล์ ไม่เปลี่ยนพิกัดหรือเกณฑ์ของโปรแกรม
5. ดำเนินงานเดิมต่อที่ 13 ทวน 13 ตัวเลือกไปกลับ 26 ครั้ง, 15–16, 25, 27–30, 34–37 รวมการใช้งานหลายบัญชี และข้อมูลโครงการที่ขาด ยังคงปัญหาเดิมของชุดเต็ม Batch B การตรวจในโปรแกรมปลายทาง และการส่งขึ้น Cloud การทดสอบนี้ใช้ฐานในเครื่องแยก พอร์ต 56631 ให้ตรวจสถานะก่อนใช้อีกครั้ง ไม่มีการแก้ Redis หรือข้อมูล Neon จริง ไม่ได้ Stage, Commit, Push หรือ Deploy

## บันทึกก่อนหน้าเพื่อเทียบรุ่นเท่านั้น

จำนวนคงเหลือ หมายเลขรอบทดสอบ และขั้นตอนถัดไปด้านล่างเป็นข้อมูลเก่า ให้ยึดรายการที่หัวเอกสาร ตรวจซอร์สปัจจุบันก่อนสั่งงานหรือเริ่มกระบวนการใหม่

## 2026-12-13 01:34:44 ICT · ค่ากลางบ้านชั้นเดียวและราคาในหน้าเอกสาร

ทะเบียนเดิม 40 ข้อ ปิดก่อนเริ่ม 11, 38, 39 เหลือฐานงาน 37 ข้อ ผู้ใช้ให้เลือกค่ากลางเฉพาะข้อมูลที่เว้นว่างและแยกข้อมูลหน้างานหรือสเปกจริงที่ต้องขอ ตรวจโปรไฟล์และที่มาก่อนใช้ ห้ามทับ 0 การปฏิเสธ ข้อมูลที่ยืนยัน หรือแบบเก่า

หลักฐานรอบนี้อยู่ที่ scratch/phase28i-close37-1213/ บนสาขาเดิม HEAD f49d2c4f3a3f64ee8d03e9412ce589b2ff028e15 รักษาไฟล์เดิม 32 ชิ้นและการแก้อื่นในเครื่อง ไม่ใช้แพตช์เก่าทับ ตรวจภายในเท่านั้น ไม่ได้ส่งขึ้น Cloud

- ข้อ 28, 30, 34 เพิ่มหน้าตรวจราคาใน Documents จาก Run เดียวกับใบราคา พร้อมแยกราคาอ้างอิง รอราคา ขอบเขตนอกยอด และภาษี ตรวจความตรงของรหัส ปริมาณ หน่วย แหล่งราคา และระบุรุ่นใน Excel กับรายงานเจ้าของบ้าน แก้ UI สองจุดหลังพบรหัสซอฟต์แวร์และข้อมูลคนละรุ่น ui-red.xml ตก 2 ก่อนแก้ ui2-ui.xml ผ่าน 79 พร้อม TypeScript และ ESLint
- ต้นแบบ T2 ไทย issueprobe ก่อนขยายงานผนังมีรายการต้นทาง 74 แถว จับคู่ 56 มีราคา 18 รอราคา เพิ่ม 3 งานผิวและหลังคา ยอดมีราคารวมภาษี 249,644.85 บาท ตรวจระบบ 180 ข้อผ่านใน checks1.xml พบ 10 คำเตือน utcnow จาก test_phase28h_solar_boq_contract.py แก้ใช้ UTC แล้ว ต้องทวนผลอีกครั้งหลังแก้ ข้อมูลชุดนี้ใช้เป็นก่อนแก้ผนังเท่านั้น
- ข้อ 14 บ้านชั้นเดียว T2 ใหม่ issuewall ใช้ค่ากลางตรงชนิดอิฐผนังไม่รับน้ำหนักและความหนาจริง 150 มม. ได้ 32 จาก 32 ช่วง มีรหัสแหล่งและสถานะรอตรวจ ไม่ขยายกฎคานคอดินของสองชั้น หลังแก้ยังไม่มีแถวงานก่อใน BOQ ต้องไล่ takeoff และช่องเปิด ห้ามเพิ่มยอดจากพื้นที่ฉาบ เอกสารผ่านการคำนวณซ้ำ 487 สูตรใน issuewall-independent.json ยังไม่พิสูจน์ความครบถ้วนของงานก่อ
- ทำต่อที่การถอดปริมาณผนังและหกหลังใหม่พร้อม T2 ภาษาไทย ทวน VAT หลังแก้ใน Excel และ IFC จริง เก็บปัญหาสำรวจไซต์ ความปลอดภัย และแหล่งราคารอผู้รับผิดชอบ ฐานทดสอบรอบนี้แยกในเครื่อง พอร์ต 56631 ตรวจสถานะก่อนใช้ต่อ

## 2026-12-13 01:11:09 ICT · Checkpoint 32 ไฟล์ · ทวนโค้ดและหลักฐาน T2 แล้ว

**สถานะล่าสุด · ทดสอบในเครื่องเฉพาะส่วนผ่าน · คง 37 ข้อเปิด · ยังไม่ส่งก่อสร้างหรือขึ้น Cloud**

- ทำต่อใน D:/Linux_Work/SCAFFOLD_canvas_detail สาขา codex/phase28-engineer-ready-cad ฐาน f49d2c4f3a3f64ee8d03e9412ce589b2ff028e15 ใช้ T2 ไทย 1a1b273d-1224-4a82-98c9-37079769ca67 เท่านั้น ไฟล์ 28 รายการเดิมตรง SHA รวมไฟล์ทดสอบไฟฟ้าที่ตรวจผ่านอีก 1 และตัวตรวจ SLD กับกรณีทดสอบ 3 รายการ รวม 32 ไฟล์ที่ระบุชื่อและ SHA ไว้ใน scratch/phase28i_1212_2348/checkpoint-32.json มี checkpoint-32.patch สำหรับกู้เฉพาะส่วน ตรวจย้อนแล้ว ห้ามใส่แพตช์ทับงานเดิม
- แก้การตรวจประเภทโหลด SLD ให้ตรวจข้อความพิมพ์เทียบกับรหัสต้นทางและวงจรทั้งสองมุมมอง ตรวจครบ 594 ชื่อเดิมและทดสอบ SLD เพิ่ม 79 รวม 673 ผ่าน ไม่มีข้าม ดู sld-recheck/current.xml และ audit.json การสลับประเภทโหลดใน PDF ถูกปฏิเสธ
- แยกรอบ zip-seeded ผ่าน 10/10 หลังเปิดการสร้างบทบาทในฐานทดสอบ ตรงกับ 9 กรณีที่เคยได้ HTTP 403 และกรณีตรวจสิทธิ์เชิงลบ cad_pair ผ่าน 2/2 และ panel-0049 ผ่าน 5/5 ทุกฐานทดสอบที่ใช้งานจบแล้ว ไม่มีผลผ่านชุด 300 พร้อมกันในซอร์สล่าสุด คง XML เดิมไว้
- ถัดไปเริ่มข้อ 28 และ 30 เทียบปริมาณกับรายการรอราคาและรุ่นราคาตาม Run เดียวกัน จากนั้นตรวจข้อ 27 จากข้อมูลแผ่นที่ขาด 9/10 และข้อ 37 เรื่องสิทธิ์ข้ามบัญชี ชุด T2 ยังไม่อนุมัติและยังต้องทวนอีกห้าหลัง ไม่มี stage, commit, push, deploy หรือแก้ Neon ในรอบนี้

### เปิดจากตรงนี้

1. อ่าน [CHECKPOINT.md](../../../scratch/p14-audit-1212/resume1212/CHECKPOINT.md) และ [STATE.md](../../../.planning/STATE.md) จากหัวข้อล่าสุด ก่อนทวน [ทะเบียนปัญหา 40 ข้อ](PHASE28I_ISSUE_REGISTER_20261212.md) ต้นฉบับใน Obsidian มีคำตัดสินเรื่องวัสดุและงบประมาณ รวมถึงประวัติจากหลายรุ่น
2. ตรวจ git status -sb และ git log -1 --oneline ใน Canvas เดิม เทียบไฟล์กับ [บัญชี 32 ไฟล์](../../../scratch/phase28i_1212_2348/checkpoint-32.json) ก่อนแก้ บัญชีนี้ครอบคลุมเฉพาะงานที่เลือก มีงานอื่นในเครื่องที่อยู่นอกบัญชี ตรวจ patch ด้วย git apply --reverse --check เท่านั้นถ้ายังอยู่ใน working tree เดิม
3. ใช้ [ทะเบียนส่งออก T2](../../../scratch/phase28i_1212_2348/issued/T2Thai/all-exports.json) ตรวจ run, id, bytes และ SHA-256 ก่อนเปิดไฟล์ เลี่ยงการใช้เอกสารจาก T2 รอบ 850695eb หรือบ้านหกหลังรุ่นก่อนแทนผลรอบนี้ หากมีการแก้ซอร์สหรือออกเอกสารอีก ให้แยกที่เก็บและบันทึกหลักฐานใหม่

### สิ่งที่ตรวจจากไฟล์และโค้ดปัจจุบัน

| ประเด็น | สิ่งที่พิสูจน์ได้ | หลักฐาน |
|---|---|---|
| ตารางไฟฟ้า | ไม่เติมพิกัดบัสที่ขาด เฟสเดียวแสดงไม่เกี่ยวข้องที่ B9 และแยกกรณีสามเฟส เก็บข้อมูลดิบในชีตซ่อน ตรวจค่าใน 22 เซลล์สูตร การแก้ข้อความเป็นยืนยันแล้วโดยไม่มีข้อมูลถูกปฏิเสธ | [ผลทดสอบ 5 กรณี](../../../scratch/phase28i_1212_2348/panel-0049/panel.xml) |
| Brief และโค้ดเก่า | ไฟล์ 5 จาก 8 ตรงกับหลักฐาน 19:55 น. วันที่ 12 ธ.ค. ส่วน brief_contract.py, runtime_spec.py และ orchestrator.py มีการแก้ภายหลัง ผลทวน 591 ผ่าน 3 ไม่ผ่านที่คำเรียกประเภทโหลด | [เทียบรุ่นและชื่อข้อทดสอบ](../../../scratch/phase28i_1212_2348/brief-drift/audit.json) |
| ตัวตรวจ SLD | แก้ report_sld_pdf.py และ scratch/post_test_oracles/__init__.py ให้ผูกคำแสดงผลกับประเภทโหลดและวงจรจริง เช่น water_heater แสดง Water heater ยังตรวจค่าเลขและรายละเอียดอุปกรณ์ เพิ่มกรณีเปลี่ยนคำในเซลล์ PDF จริงใน test_phase28i_report_sld_pdf.py | [673 ผ่าน](../../../scratch/phase28i_1212_2348/sld-recheck/current.xml) และ [เทียบรายชื่อ](../../../scratch/phase28i_1212_2348/sld-recheck/audit.json) |
| ประวัติการทดสอบ | all300 ผ่าน 289 ผิด 9 สะดุดตอนเตรียมข้อมูล 2 เพราะซอร์สเปลี่ยน ส่วน final298 ผ่าน 289 ผิด 9 ตรงกันที่ 403 รอบ final2 จบกลางทางโดยไม่มี XML | [all300](../../../scratch/phase28i_1212_2348/all300.xml) · [final298](../../../scratch/phase28i_1212_2348/final298.xml) · [final2](../../../scratch/phase28i_1212_2348/final2.log) |
| ZIP และสิทธิ์ | 3 ฐานทดสอบแยก เริ่มด้วยบทบาทที่ต้องการ 0 จบครบ 3 บทบาท ผ่าน 4 + 3 + 3 ชื่อไม่ซ้ำ มีผลก่อนและหลังลงนามในข้อมูลทดสอบ ยังไม่ทราบการตั้งค่าของทุกโปรเซสที่จบก่อนตรวจ จึงไม่สรุปว่าเว็บจริงเสียสิทธิ์ | [การรันและบทบาท](../../../scratch/phase28i_1212_2348/zip-seeded/result.json) |
| Batch B | ตัวอย่างที่มี PDF ตรงคู่ผ่าน ขาดคู่แล้วต้องแสดง NEEDS_EVIDENCE ผลสองข้อนี้มาจากชุดแยกจาก T2 | [cad_pair.xml](../../../scratch/phase28i_1212_2348/cad_pair.xml) |
| ไฟล์ T2 | SHA-256 ตรง 32 ไฟล์ สารบัญ ZIP เจ้าของบ้าน 17 และวิศวกร 36 ตรงกับข้อมูลจริง ตรวจ A-00 ตามผู้รับและแฮชไฟล์ต้นทาง ตรวจ DXF 5 ไฟล์และกระดาษ 38 แผ่นจากไฟล์พิมพ์เดิม ขนาดตรงภายใน 0.5 มม. ช่องเปิด 15 ตำแหน่งประกอบด้วย 8 ประตู 6 หน้าต่างและทางผ่าน 1 ช่อง | [ชุดหลักฐาน T2](../../../scratch/phase28i_1212_2348/checkpoint-29.json) · [ตรวจไฟล์พิมพ์](../../../scratch/phase28i_1212_2348/proof-print-29.json) |
| ปริมาณและราคา | ปร.4 ห้าเล่มมี 77 แถว คิดราคาแล้ว 56 รอยืนยัน 21 ต้นทุน 234,541.54 บาท ส่วนที่รวมภาษีแล้ว 18,780.00 บาท ภาษีเพิ่มตามสูตรในเล่ม 15,103.31 บาท รวมเฉพาะรายการมีราคา 249,644.85 บาท ตรวจเพื่อเทียบยอดในไฟล์เท่านั้น งบทั้งหลังยังระบุไม่ได้ | [รายการรอราคาและที่มาของยอด](../../../scratch/phase28i_1212_2348/t2-priced-only-check.json) |

### ลำดับแก้ต่อและเกณฑ์ตรวจ

1. **ข้อ 28** เทียบ quantity_evidence_id ใน calc-local.json กับรายการใน ปร.4 และทะเบียนของที่ไม่มีแถว แยกงานรอราคา งานวัดไม่ได้ งานนอกขอบเขต และงานที่ยกเว้นพร้อมเหตุผล ตรวจชนิดผนัง 32 ช่วงและแบบหล่อฐานราก 8 ฐาน 12.180 ตร.ม. อย่าบวกทับคานคอดินหรือสรุปว่าราคาศูนย์คือของฟรี
2. **ข้อ 30 และ 33** ยึด Price Book และ Price Snapshot เดิม ตรวจแหล่ง รุ่น หน่วย และฐานภาษีทุกแถว แล้วเทียบไฟล์สรุปกับทั้งห้าเล่มอีกครั้ง ค่าเริ่มต้นที่เจ้าของตอบไว้คือวัสดุมาตรฐาน ราคากรุงเทพฯ หรือบัญชีกลาง และไม่ล็อกยี่ห้อ รายการไม่มีรุ่นตรงสเปกยังคงรอ
3. **ข้อ 27** อ่าน proofs/engineering_gaps.json และ proofs/drawing_sheet_scorecards.json ใน FLR-PLAN-DXF.zip จาก T2 ตรงรอบ มี 19 เงื่อนไขกั้นการส่งจริง RCP-F1 ผ่านเฉพาะเกณฑ์ในเครื่อง อีก 9 แผ่นคือ E-SLD, ROOF-PLAN, SITE-PLAN, รูปตัดสองแผ่น และรูปด้านสี่ทิศ ตรวจข้อมูลตู้ หลังคา ถนน ระดับท่อและการประกอบจริง รวมถึง CTB ที่แฮชต่างกัน การเปิดไฟล์ได้ไม่ปิดเงื่อนไขเหล่านี้
4. **ข้อ 37 และการส่งมอบ** ใช้ PostgreSQL ทดสอบแยกในเครื่อง ระบุ DATABASE_URL ชัดเจนและ SCAFFOLD_SKIP_DB_SEED=0 สำหรับการทดสอบสิทธิ์ ตรวจบทบาทจากฐานก่อนออก ZIP รักษาสถานะ 409 ที่รอลงนามของชุดผู้รับเหมา T2 ทวนการกดจริงหลายบัญชีบนระบบทดสอบ แล้วขยายจาก T2 ไป T1 และ T3–T6 ตรวจชุดเดิมที่เกี่ยวข้องบนซอร์สเดียวกันพร้อมหลักฐาน PDF/A, CAD, IFC, Ref80 และการตรวจโดยผู้มีอำนาจ ก่อนพิจารณา Cloud

**ขอบเขตการส่งต่อ** ปิดเดิม 11, 38, 39 เท่านั้น อีก 37 ข้อมี 2 ต้องแก้ 12 รอข้อมูล 16 แก้บางส่วน 7 ทวนซ้ำ กลุ่ม Critical 8 ข้อซ้อนอยู่ในทะเบียน ห้ามบวกเป็นยอดใหม่ ไม่มีการอนุมัติวิศวกรรม การทดสอบในเครื่องครั้งนี้ไม่ยืนยันสถานะเว็บจริงหรือผล CI บน Cloud

### บันทึกระหว่างทาง

รายการด้านล่างเรียงจากใหม่ไปเก่า บันทึกหัวข้อแรกและบัญชี 32 ไฟล์ใช้ตัดสินเมื่อมีสถานะขัดกัน

## 2026-12-13 01:05:44 ICT · ทวน ZIP ผ่าน 10 ข้อ และทวน Handoff เก่า

**ปิดผล 403 เฉพาะการทดสอบ ZIP ในเครื่อง** · บนฐาน f49d2c4 ใช้หลักฐานใน scratch/phase28i_1212_2348/ ฉบับนี้ใหม่กว่า local-test-status.json เวลา 00:50:36 และบัญชีเดิม 28 ไฟล์

- ตรวจรายชื่อ 10 ข้อตรงกับ final298.txt ครบทั้ง 9 ที่เคยได้ HTTP 403 ใน final298.xml และข้อห้ามเจ้าของบ้านเปิดชุดผู้รับเหมา ผ่าน 10 ไม่ข้าม ไม่มีข้อผิดพลาด ไฟล์ที่ตรวจ 1,118 รายการคงเดิม ดู zip-seeded/result.json และ zip0.xml, zip1.xml, zip2.xml ในโฟลเดอร์เดียวกัน
- ฐานทดสอบแยก 3 ฐาน schema 032 เริ่มต้นไม่มีบทบาท รันโดยกำหนด SCAFFOLD_SKIP_DB_SEED=0 ให้ seed_roles สร้าง Project Owner, Engineer, Contractor แล้วครบทุกฐาน คงสิทธิ์และการลงนามเดิม ปิดฐานชั่วคราวพอร์ต 56614 แล้ว ไม่ได้ตรวจเว็บจริง
- ตรวจไฟล์พิมพ์ T2 ตาม proof-print-29.json ขนาดและ SHA ตรง 38/38 ไฟล์ DXF ตรง 5/5 วงจร 11/11 ป้ายโหลดตรงทั้งผังและตาราง สูตรไฟฟ้ามีค่าบันทึก 22/22 ข้อ 34 ยังไม่ปิดทั้งระบบ
- รอบเดิม 594 ชื่อก่อนแก้ตัวตรวจ SLD ตรวจซ้ำแล้ว 591 ผ่าน 3 ไม่ผ่านเรื่องชื่อประเภทโหลด อ่าน brief-drift/current.xml และ audit.json ไฟล์ 3 จาก 8 เปลี่ยนจากรอบเก่า รอ cad_pair และตรวจซอร์สก่อนแก้ตัวอ่านสองตำแหน่ง ห้ามรวมผลเป็นชุดเดียวหรือขึ้น Cloud

## 2026-12-13 00:53:35 ICT · ตรวจซ้ำไฟล์ที่ 29 และผล HTTP 403

**ยังไม่ผ่านและยังไม่ขึ้น Cloud** · ฐาน f49d2c4 บน codex/phase28-engineer-ready-cad · Run T2 ไทย 1a1b273d-1224-4a82-98c9-37079769ca67 ฉบับนี้ต่อจากบันทึก Obsidian เวลา 00:35:46

- ใน scratch/phase28i_1212_2348/ ใช้ checkpoint-29.json และ checkpoint-29.patch ที่ตรวจย้อนกับไฟล์จริงแล้ว ครบ 28 SHA เดิมและเพิ่ม test_phase27_electrical_models.py ที่ทดสอบ 5 ผ่านใน panel-0049/panel.xml และ Ruff ผ่าน ฐานแยก 56612 ปิดแล้ว ทดสอบเฉพาะส่วน ห้ามใช้แพตช์ซ้ำ
- ตรวจไฟล์ T2 ที่ issued/T2Thai/ ตรง 32 รายการ ชุดเจ้าของบ้าน 17 และวิศวกร 36 ตรงตาม manifest รวมการสร้างดัชนี A-00 เฉพาะผู้รับ ผู้รับเหมายังต้องลงนาม ช่องเปิด 15 ช่องมี 8 ประตู 6 หน้าต่างและ 1 ทางผ่าน ตรง CAD ทั้ง 15 ID แบบยังไม่ผ่าน 9/10 แผ่นและมี 19 เงื่อนไขกั้นส่งจริง
- all300.xml ผ่าน 289 ไม่ผ่าน 9 ผิดพลาดตอนเตรียมข้อมูล 2 เพราะซอร์สเปลี่ยนระหว่างรัน ส่วน final298.xml ผ่าน 289 ไม่ผ่าน 9 ที่ HTTP 403 เหมือนกัน ห้ามรวมจำนวน รอบ final2 ล้มโดยไม่มี XML ขณะประมวลผลโครงหลังคา ตรวจ cad_pair.log และ XML เพิ่มก่อนสรุป
- ถัดไปทวนการสร้างบทบาทในฐานทดสอบ ZIP โดยแยกฐานและเปิด seed_roles ตรวจสถานะ PostgreSQL 56599 ก่อนใช้ ห้ามลดสิทธิ์หรือข้ามการลงนาม ทะเบียนเดิมค้าง 37/40 รวม Critical 8 รายการ รอข้อมูล 12 ข้อ
