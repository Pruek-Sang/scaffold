# PASS · CP0 · r01 · #131 C044

**รับ R1–R5 เฉพาะการกู้ Backend และการตรวจหลักฐานคู่ท่อ HIP ระดับทดลอง C044 และ #131 ยังเปิด**

ผู้ตรวจ Codex · Lead Review · 18 ธ.ค. 2569 ICT · main · b95c8e4e → 2bb8b429 · [ใบส่ง](REVIEW_PACKET.md) · [Walkthrough](HANDOFF.md) · [ผลรวม](../../LEAD_REVIEW_20261218.md)

[เกณฑ์เดิม](../ACCEPTANCE_CONTRACT.md) · [diff](https://github.com/Pruek-Sang/scaffold/compare/b95c8e4e...2bb8b429) · [CircleCI ของรุ่นที่รับ](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec)

| ข้อ | ผล | เหตุผลและหลักฐาน |
|---|---|---|
| R1 | PASS | [Backend เดิม](https://app.circleci.com/workflow/6ebf3eef-1ff6-427d-8eed-313fa507f33a/job/c57809c1-6320-48f3-8540-457fb56b4afb) ขั้น 107 ที่ cc06d81e ตก MyPy no-any-return ใน pilot_pipe_study.py บรรทัด 126 ตรงกับฐานก่อนแก้ ผลใหม่ไม่พบข้อผิดพลาดใน 387 ไฟล์ |
| R2 | PASS | pilot_pipe_study.py 125–170 ตรวจจุด XYZ ครบและค่าจำกัดก่อนใช้ ระดับขาดยังข้ามและนับแยก คงการหารด้วยความยาวยกกำลังสอง เมื่อกลับทิศจาก 4 ไป 0 จุด 1 ให้ 0.75 ช่วงยาวศูนย์ไม่หาร Z=0 ยังวัดได้ ดู test_pilot_pipe_study.py 91–127 |
| R3 | PASS | บรรทัด 175–200 เลือกการสัมผัสภายในก่อนจุดร่วม ตัวอย่างทับย้อน 3→1 บน 0→4 ได้กึ่งกลาง 2 ทั้งสองลำดับ ทดสอบจุดร่วมอย่างเดียว ช่องว่างตาม Z และจุดตัดที่สองแยกกัน |
| R4 | PASS | rf05_readback.py 197–225 และ 292 เป็นต้นไป เทียบชั้น ระบบตาม ID จากท่อต้นทาง ขา พิกัดและคู่ร่วมปลาย ทวนกรณีสลับระบบโดยคง ID เอาคู่เป้าหมายออกแต่เหลือคู่รบกวน และสลับลำดับ ดูพิกัดจริงด้านล่าง |
| R5 | PASS | [Backend ขั้น 107](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec/job/8e46fa8b-d61a-4dda-a0fd-ac41da2a28a0) เรียก test_pilot_pipe_study 8/8 แยกจาก [Fast](https://app.circleci.com/workflow/f9aa2d06-3580-416a-9c96-63c214c006ec/job/1767cfbc-bb5b-4239-b57d-36ed3ce80f5e) ตรวจ XML 2 + 104 + 171 + 48 = 325 ครบสี่ fixed_frame_readback ไม่มี fail/error/skip งานบังคับ 6/6 รวม master-red-ledger ลงทะเบียนไฟล์เพิ่มใน Full แต่ยังไม่ได้รัน Full รอบปิดใบ |

### HIP ชั้นบนใน fixed-frame ของ 2bb8b429

ซ้าย `db9e71b7-6e16-4265-a2e0-8960f1cd98cc` · ขวา `5450eccb-0831-468d-96c3-d38cb213e234` · อ่านจาก fast/2 ในงาน Fast ข้างต้น

| คู่ | ขา | X ซ้าย / ขวา (ม.) | Y (ม.) | Z ทดลอง (ม.) |
|---|---|---:|---:|---:|
| SUPPLY-07 × VENT-10 | 1, 2 | 5.125 / 9.375 | 13.325 | 5.03435 |
| SUPPLY-10 × VENT-12 | 1, 1 | 6.661 / 7.839 | 13.261 | 5.03435 |
| SUPPLY-07 × VENT-ROOF-OFFSET | 2, 1 | 3.700 / 10.800 | 13.309 | 5.03435 |

ทั้งสามคู่มีผลรวม X สองมือ 14.500 ม. และ shared_endpoint เป็น false ใช้เป็นพยานของการตรวจแกนทดลองเท่านั้น คง NEEDS_EVIDENCE และ quantity_eligible=false ไม่มีการรับรองระดับติดตั้ง ปริมาณ หรือการปลอดการชน

**ข้อสังเกตด้านหลักฐาน** ลิงก์ CP0 ใน Morning Handoff ลงท้ายผิด ให้ยึด workflow จาก packet ที่ตรวจตรงกับ verify-source แล้ว การรันท้องถิ่นที่ผู้พัฒนารายงานก่อนคำสั่งหยุดไม่นำมานับ ส่งต่อ CP1 โดยคงกรอบเดิม
