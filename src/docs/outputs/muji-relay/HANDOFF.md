# DRAFT · ส่งต่อ CP1/r02 · 18 ธ.ค. 2569 ICT

[บอร์ดกลาง](../ACTIVE_RELAY_BOARD.md#muji-relay) · [ใบตรวจและผลสี่ Run](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp1/r02/REVIEW_PACKET.md) · [เปิดดูบ้าน](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp1/r02/HANDOFF.md) · [CircleCI 962e510c](https://app.circleci.com/workflow/df724747-9333-4489-b973-ea230cb11bb8)

เริ่มที่ #138 ร่วม #131 C038 คงกรอบเดิม จัดกล้องใน Three.js ตัวเดิม ใช้ภาพปกเป็นเป้าหมายด้านรูปทรงและเก็บสีพื้นไว้ตรวจช่องเปิดในฉากเดียว ภาพเอกสาร A-12 แยกตามหน้าที่ ห้ามนำมาอ้างแทนภาพที่เปิดจากเว็บ

1. ใช้ข้อมูลกล้องใน Artifacts ของ Viewer เป็นฐานเทียบครั้งต่อไป ตรวจความลึกเฉลียง ประตู หน้าต่าง ชายคา และทรงหลังคาทุกด้านกับปก ทวนเขตผัง บันไดและแรงหัวผนัง HIP ก่อนตรึงผัง
2. อ่าน [CP2](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp2/r02/HANDOFF.md) ก่อนเปลี่ยนจำนวนห้อง ใช้ ID จริง พิสูจน์ตำแหน่งบานเปิด เฟอร์นิเจอร์และทางเดินหลังจัดใหม่ ทวน [CP6](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp6/r02/HANDOFF.md) และ [CP8](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp8/r02/HANDOFF.md) เมื่อเลือกชิ้นส่วนและเปิดเอกสารรุ่นเดียวกัน
3. เทียบค่าจาก Fast รุ่นเดียวกัน สี่กรณีมี 486 คู่ทาบ XY ยังขาด Z บนแนวจริง 473 จุดเมื่อเว้นเส้นแผนภาพแนวดิ่ง ยังสรุปการชน XYZ ไม่ได้ ทวนราคา 148 แถวจาก 406 แถวที่ขาด และราคาช่องเปิด MUJI ที่ยังเป็นราคาเบื้องต้น

เทียบเกณฑ์ GitHub 9 ใบในแผนแล้ว ยังไม่มีคำรับรองงานรอบนี้ ไม่มี Full + ROUND ตรงรุ่น ไม่มีการปิดใบหรือ Deploy

| ใบ | เงื่อนไขที่ยังต้องพิสูจน์ |
|---|---|
| [#131](https://github.com/Pruek-Sang/scaffold/issues/131) | ลงผล CP0 สองช่องแล้ว คง C038–C046 รวม 36 ช่องหลักฐานและ F0–F9 กับ FX แยกสี่ Run ตรวจระดับจริง ระยะใช้งาน ปริมาณและสูตร |
| [#138](https://github.com/Pruek-Sang/scaffold/issues/138) | เพิ่มผลเทียบ HIP แยกรายชั้นและราคาแบบเดิมไว้ในใบ ต้องวัดสัดส่วนจริงจากภาพ ตรวจครบทุกมุมทั้งสี่กรณีและกฎร่วม 12 แบบ |
| [#139](https://github.com/Pruek-Sang/scaffold/issues/139) | ยืนยันผังหลังจัดห้องจริงทั้งช่องเปิด ทางเดิน เฟอร์นิเจอร์ การแก้จาก 2D ตัวเลขและข้อความ สิทธิ์และการสร้างรุ่นใหม่ |
| [#140](https://github.com/Pruek-Sang/scaffold/issues/140) | P1–P7 จากรหัสราคาและหน่วยถึง BOQ และ Excel รวมการเปลี่ยนวัสดุและการเปิดรุ่นเก่า |
| [#132](https://github.com/Pruek-Sang/scaffold/issues/132) | รอ RF05 ทวน IFC และพิกัด การตัดจริง ทางกลับ 2D แสงวัสดุ และความเร็ว Web/Lapin |
| [#133](https://github.com/Pruek-Sang/scaffold/issues/133) | เอกสาร 31 ชนิดต่อหลัง ไฟล์จริง การสลับรุ่นระหว่างงาน และผลแก้ผังต่อแบบและปริมาณ |
| [#141](https://github.com/Pruek-Sang/scaffold/issues/141) | ทดลอง MUJI ครบวงจรกับบริษัทรับสร้างบ้าน |
| [#134](https://github.com/Pruek-Sang/scaffold/issues/134) และ [#135](https://github.com/Pruek-Sang/scaffold/issues/135) | หลังงานนำร่อง ขยาย 6 แล้วอีก 4 แบบ ตรวจตามลำดับก่อนเตรียมปล่อยระบบ |

## ประวัติ · BLOCKED หลังตรวจ CP0–CP13 รอบแรก

18 ธ.ค. 2569 ICT · [ผลตรวจรวม](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/LEAD_REVIEW_20261218.md) · [บอร์ดกลาง](../ACTIVE_RELAY_BOARD.md#muji-relay) · [JSON](../ACTIVE_RELAY_BOARD.json) · [สรุปผู้พัฒนา](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/MORNING_HANDOFF_20261218.md)

**เริ่มที่ CP1/r02** เปิด `S:/Linux_Work/SCAFFOLD_canvas_detail` บน main ตรวจ HEAD และ diff ก่อนเขียน ทวน [ข้อ A1–A3](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp1/r01/LEAD_REVIEW.md) กับ [แผน](IMPLEMENT_PLAN.md#cp1) แล้วทวน [ข้อ L1–L4](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp2/r01/LEAD_REVIEW.md) แยกชุดส่งแก้ต่อ CP คงกรอบเดิมและรอบ r01 ไว้ ห้ามนำภาพจัดห้องที่เว้นช่องเปิดว่างไปยืนยันการใช้งาน

**CP0 รับแล้วในขอบเขต Backend** [ผล R1–R5](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp0/r01/LEAD_REVIEW.md) · [สี่ Run ที่ตรวจใหม่](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp3_cp5/r01/LEAD_REVIEW.md) · ข้อมูลและคำสั่ง CP0 ด้านล่างเก็บเป็นประวัติของรอบแรก

**ฝากไว้ที่ CP5** [สรุปหลักฐานและลำดับตรวจราคา](cp5/CP5_PRICE_REVIEW.md) รวม JSON และ CSV ที่ใช้ต่อได้จาก checkout นี้ ให้ยึด [P1–P7](BOQ_PRICE_TRACE.md) ตรวจสี่ Run และลงผลแยกรอบเมื่อถึง C045–C046 ห้ามรวมงานแก้ราคาเข้ากับ CP0

**รุ่นตั้งต้นก่อนชุดเอกสาร** เครื่องและ GitHub main อยู่ที่ [cc06d81e](https://github.com/Pruek-Sang/scaffold/commit/cc06d81ee620c2a64766fb797f2b44298abdcf6b) งาน [Backend](https://app.circleci.com/workflow/6ebf3eef-1ff6-427d-8eed-313fa507f33a/job/c57809c1-6320-48f3-8540-457fb56b4afb) ล้มเหลว งานตรวจอีก 4 สถานะที่ GitHub แสดงผ่านแล้ว ผล Full ของ `81aaef7d` ใช้เฉพาะรุ่นเดิม บันทึก Obsidian และ Handoff วันที่ 17 ธ.ค. ที่ `ec280df2` มาก่อนการแก้ชุดศึกษา XYZ สอง commit

## ประวัติการส่ง CP0/r01

1. **เปิด job ที่ตก** ระบุ log และ SHA จริง ตรวจ [จุดเรียกและชนิดตัวเลข](../../../backend/app/services/bim_lapin/pilot_pipe_study.py#L125-L172) ทวนชนิด XYZ ที่มีอยู่ก่อนแก้ อย่าสร้างตัวหาระยะใหม่
2. **ตรวจว่า test จับผิดได้** อ่าน [unit test](../../../backend/tests/unit/bim_lapin/test_pilot_pipe_study.py#L61-L78) คู่กับ [readback](../../../backend/tests/helpers/rf05_readback.py#L198-L203) ถ้าเอาคู่เป้าหมายออกแล้วยังผ่านจากคู่อื่น แสดงว่ายังตรวจไม่ตรงจุด ดูโจทย์บวกและลบใน R1–R5
3. **ก่อนส่ง** ตรวจ diff ปัจจุบันแยกตามสาขา งาน Doc Graph รอบก่อนบันทึกใน `76525718` แล้ว ห้ามรวมการเปลี่ยนของคนอื่น ห้าม stage ทั้ง checkout ผู้รับผิดชอบ CI ใช้ผลของ source เดียวกัน [กติกาส่งงาน](REVIEW_GUIDE.md#submit) ระบุชื่อ test, Run, หลักฐาน, ข้อที่ยังไม่ตรวจ และตำแหน่งเริ่มครั้งต่อไป
4. **หยุดตรวจที่ CP0** เมื่อผ่านจึงทำ CP1 โดยเริ่มจากปก MUJI จอดซ้าย วัดรูปทรงก่อนวัสดุและแสง เริ่มเก็บรุ่นสมุดราคาที่ CP1–2 ผูกอุปกรณ์ใน CP3 แล้วทำ [การใช้ราคาจริง P1–P7](BOQ_PRICE_TRACE.md) ที่ CP5 ห้ามรวมงานราคาเข้า diff แก้ท่อ

## ระวังการรื้อซ้ำ

เริ่มจาก [ผู้รับผิดชอบแต่ละสาขา](IMPLEMENT_PLAN.md#discipline-map) และ [จุดตรวจก่อนส่ง](REVIEW_GUIDE.md#intake) เมื่อถึง CP1 ส่ง [ร่างบ้านสีพื้น](IMPLEMENT_PLAN.md#house-review) เพื่อขอคำแนะนำได้หลังตรวจทางเข้า ช่องเปิดและหลังคาจากหลายมุม ห้ามใช้บล็อกต่อกันหรือภาพแปะเป็นตัวบ้าน ตรวจ [วิธีปิด #131 และ #138](IMPLEMENT_PLAN.md#first-close) อีกครั้งก่อนเปลี่ยนสถานะใบ

| อาการที่เห็น | ตรวจอะไรตั้งแต่ครั้งแรก | หลีกเลี่ยง |
|---|---|---|
| ภาพเว็บกับปกต่างกัน | แฮชภาพ กล้อง ตำแหน่งเสา แนวจั่ว และชิ้นส่วนจริงในผัง | ขยับเฉพาะภาพปก สร้างบ้านอีกฉาก หรือเอา PNG จาก Backend แทนหลักฐานเว็บ |
| เพิ่มจำนวนห้องแล้วผังเดิม | ตรวจทั้งตัวจัดผัง กฎล็อก ทางเข้า ประตู และการบันทึก spec จากทั้ง 3 ช่องทาง | แก้แค่ตัวเลข ปลดล็อกทั้งหลัง หรือบังคับตำแหน่งรายหลัง |
| เลือกผิดชิ้นหรือดาวน์โหลดผิดรุ่น | ทวน ID หลังรวมผิวตามวัสดุและบริบท project/spec/run/batch ที่ทุกทางเข้า | ใช้ชื่อวัสดุแทน ID หรือเลือก Run ล่าสุดเงียบ ๆ |
| BOQ ไม่คิดราคา | ไล่จากเล่มที่ Run เลือก รหัส หน่วย ชนิด สถานะ ราคา และ VAT ถึง Excel | ยัดราคาปลีก เปลี่ยนสถานะทั้งเล่มหรือทำตัวคิดราคาในหน้าจอ |
| ผลดีเฉพาะเคสตัวอย่าง | เก็บเคสตรงข้ามและค่าที่ต้องคงเดิม ทวนย้อนกลับและกรณีผิดสิทธิ์ | ทำซ้ำการทดสอบโดยไม่มีเหตุหรือลดเกณฑ์เพื่อให้ผ่าน |

<a id="tickets"></a>

## ตำแหน่งในคิวเดิม

ตรวจ GitHub วันที่ 18 ธ.ค. 2569 พบ [#131](https://github.com/Pruek-Sang/scaffold/issues/131), [#138](https://github.com/Pruek-Sang/scaffold/issues/138), [#132](https://github.com/Pruek-Sang/scaffold/issues/132), [#133](https://github.com/Pruek-Sang/scaffold/issues/133), [#134](https://github.com/Pruek-Sang/scaffold/issues/134) และ [#135](https://github.com/Pruek-Sang/scaffold/issues/135) ยังเปิด เพิ่ม [#139](https://github.com/Pruek-Sang/scaffold/issues/139) จัดห้อง CP2, [#140](https://github.com/Pruek-Sang/scaffold/issues/140) เส้นทางราคา CP5 และ [#141](https://github.com/Pruek-Sang/scaffold/issues/141) ทดลองบริษัท CP11 รวมปิด 9/18 ใบ งานเดิม 37/61 รูปทรง 0/12 แบบ

**การส่งต่อปัจจุบัน** ใช้ผล Lead Review ด้านบนและสถานะในบอร์ดกลาง งานอัตโนมัติใช้ CircleCI เท่านั้น งด Live, Deploy และ Google Cloud Build

## กันสับสนเรื่อง Run

| แบบ | Run เดิมที่ต้องเปิดย้อนกลับได้ | Run ร่างฐานทดสอบกรอบเดิมที่ 81aaef7d |
|---|---|---|
| MUJI ซ้าย | `0f265e1f-76af-4ca5-adb1-93f10a95b145` | `6a5b1a7c-392b-4b94-88a5-c8983d98daeb` |
| MUJI ขวา | `30b129f9-216e-4b45-af0c-3204920e242a` | `38cbb1c0-0f9c-4f86-8ff2-a7e6aecf2d93` |
| HIP ซ้าย | `0f13563b-527f-4122-8846-340e65cfdf0d` | `afe1e279-674e-46ad-91d3-020ef0aa4cd2` |
| HIP ขวา | `cdf98b75-d07c-4a76-9b70-57fb9e13e422` | `4e71affb-cce2-49a0-b3a4-73a474bbda70` |

อ่านจาก `owner_handoff.pilot_baseline.cases` และ `owner_handoff.hosted_checkpoint.fixed_frame_cases` ใน JSON คงทะเบียน XY, Z และผลต้นทางเดิม แยกชุดศึกษา [c3671547](https://app.circleci.com/workflow/6259bf43-4d64-4e79-9975-6bd645a0b6f1) ของ MUJI ซ้ายที่อ้างในแผนออกจากทั้งสองชุด ยังต้องบันทึก Run โครงการหลังตรึงผังจริงสี่กรณีพร้อม SHA และเกณฑ์ C038–C046

**ขอบเขตเอกสารนี้** ไม่มีการเขียนโปรแกรมหรือ test code รันชุดทดสอบ เปิด Live แก้ฐานข้อมูล หรือปิด Ticket โดยผู้จัดแผน ใช้ผล PASS, FAIL, BLOCKED เฉพาะขอบเขตที่มีหลักฐาน ผู้ตรวจหลักตรวจงานทุกครั้งที่ได้รับชุดส่งตรวจ และให้ผู้เขียนแก้ตามข้อค้นพบ
