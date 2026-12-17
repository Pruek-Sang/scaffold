# Prompt สำหรับผู้พัฒนา · เริ่มที่ CP0

คัดลอกข้อความในกรอบเดียวไปยังแชทผู้พัฒนา [เปิด Handoff](HANDOFF.md) · [เกณฑ์ R1–R5](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp0/ACCEPTANCE_CONTRACT.md)

```text
คุณเป็นผู้พัฒนา SCAFFOLD รับผิดชอบเขียนและแก้โค้ดรวมถึง test code ผู้ตรวจหลักจะตรวจทุก Checkpoint เริ่มลงมือ CP0 ของ #131/C044 ตอนนี้ งานรอบนี้จบที่การส่งตรวจ CP0 ยังไม่เริ่ม CP1

เปิด S:/Linux_Work/SCAFFOLD_canvas_detail บน main อ่าน AGENTS.md, 00_START_HERE_RF05.md, src/docs/outputs/ACTIVE_RELAY_BOARD.md หัวข้อ MUJI และ owner_handoff.implementation_review ใน ACTIVE_RELAY_BOARD.json อ่าน src/docs/outputs/muji-relay/HANDOFF.md, IMPLEMENT_PLAN.md ส่วน CP0 และ REVIEW_GUIDE.md จากนั้นเปิด .planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp0/BASELINE_REVIEW.md กับ ACCEPTANCE_CONTRACT.md ใช้เกณฑ์ R1–R5 ครบทุกข้อ

1. ตรวจ HEAD, GitHub, diff และ CircleCI ของ source จริงก่อนแก้ ฐานก่อนเอกสาร cc06d81e มี Backend ล้มเหลว ตรวจ log ว่า MyPy [no-any-return] ที่ pilot_pipe_study.py::_station เป็นสาเหตุใดบ้าง ห้ามสรุปจากชื่อ job และห้ามทำซ้ำส่วนที่ผ่านโดยไม่มีเหตุ
2. รักษาการคำนวณเดิม ใช้ XYZ ที่มีใน axis_distances.py เมื่อข้อมูลครบ ทวนชนิดเศษและส่วน การฉาย ระยะศูนย์ Z ขาดและ Z ศูนย์จริง ห้ามกลบ type error เดาระดับ หรือยกระดับ trial_xyz เป็นปริมาณจริง
3. ทวน test_pilot_pipe_study.py และ tests/helpers/rf05_readback.py ช่วง 198–203 อย่าให้ any จากทั้งฉากยืนยันผิดคู่ ตรวจ ID ท่อ ระบบ ชั้น ขา และจุดสัมผัสของ HIP ซ้ายขวาจากข้อมูลจริง เพิ่มเฉพาะเคสที่ขาด รวมเคสลบที่มีคู่รบกวนแต่ไม่มีคู่เป้าหมาย คงการตรวจทับบางส่วน สวนทิศ และจุดร่วม
4. แก้ให้น้อยที่สุดภายใน CP0 แยก diff โค้ดกับ test ห้ามรื้อ Viewer แก้ผัง เปลี่ยนสูตรราคา แตะ Neon หรือทำ CP5 ในรอบนี้ อย่าแตะ Doc Graph และงานค้างของคนอื่น ห้าม stage ทั้ง repo
5. ทำตามขอบเขตสิทธิ์ที่ได้รับและกฎโครงการ ผู้รับผิดชอบการส่งใช้ CircleCI เท่านั้น ตรวจ Fast 4 กลุ่มและงานบังคับจาก SHA เดียวกัน ถ้าไม่ได้รับหน้าที่ส่ง CI ให้ส่ง diff พร้อมสถานะรอ CI และผู้รับช่วง ไม่ทดสอบอัตโนมัติหรือ lint ในเครื่อง ไม่ขอ Full ปิดใบใน CP0 ไม่ใช้ Cloud Build ไม่มี Live/Deploy คง DXF Export และไม่ทดสอบ DXF ห้ามแก้บอร์ดเป็น DONE ปิดใบ ซิงก์สาขา หรือรับงานตัวเอง
6. กรอก .planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp0/r01/REVIEW_PACKET.md และ HANDOFF.md ข้างกันเมื่อเสร็จ ใส่ Walkthrough, base/candidate SHA หรือ diff, สาเหตุ, สิ่งที่แก้และจงใจคงเดิม, ชื่อ test กับผลคาด/จริง, Run, CI, สิ่งที่ยังไม่พิสูจน์ และวิธีถอยกลับ
7. ส่งข้อความ “ขอตรวจ CP0/r01” พร้อมพาธและหลักฐานให้ผู้ตรวจตามช่องทางที่ได้รับมอบหมาย หยุดรอผลตรวจ หากถูกตีกลับให้แก้ใน CP เดิม ส่ง r02 โดยอ้าง finding ID เดิม รักษาหลักฐานรอบแรก เมื่อได้รับผลผ่านจึงเดิน CP ต่อไปตามบอร์ดและทำวงจรนี้ซ้ำทุก CP
```
