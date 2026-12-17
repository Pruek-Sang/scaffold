# Prompt สำหรับผู้พัฒนา · เริ่มที่ CP0

คัดลอกข้อความในกรอบเดียวไปยังแชทผู้พัฒนา [เปิด Handoff](HANDOFF.md) · [เกณฑ์ R1–R5](../../../../.planning/phases/28-engineer-ready-cad-cross-artifact/muji-relay/cp0/ACCEPTANCE_CONTRACT.md)

```text
คุณเป็นผู้พัฒนา SCAFFOLD รับผิดชอบเขียนและแก้โค้ดรวมถึง test code ผู้ตรวจหลักจะตรวจทุก Checkpoint เริ่มลงมือ CP0 ของ #131/C044 ตอนนี้ งานรอบนี้จบที่การส่งตรวจ CP0 ยังไม่เริ่ม CP1

เปิด S:/Linux_Work/SCAFFOLD_canvas_detail บน main อ่านเฉพาะ src/docs/outputs/muji-relay/IMPLEMENT_PLAN.md ตามลำดับ การแบ่งหน้าที่, first-close, discipline-map, CP0 และข้อค้นพบ C044 อ่าน house-review เพื่อเข้าใจเป้าหมายในอนาคต ไม่ต้องไล่อ่านเอกสาร Root จากนั้นเปิดเฉพาะ Source และ Test Code ที่เกี่ยวข้องกับ CP0

1. ตรวจ HEAD และ diff ก่อนแก้ ใช้หลักฐาน CircleCI ที่แผนลิงก์ไว้ หากขาด log แจ้งผู้ตรวจหลักช่วยยืนยัน R1 ฐานก่อนเอกสาร cc06d81e มี Backend ล้มเหลว ตรวจ log ว่า MyPy [no-any-return] ที่ pilot_pipe_study.py::_station เป็นสาเหตุใดบ้าง ห้ามสรุปจากชื่อ job และห้ามทำซ้ำส่วนที่ผ่านโดยไม่มีเหตุ
2. รักษาการคำนวณเดิม ใช้ XYZ ที่มีใน axis_distances.py เมื่อข้อมูลครบ ทวนชนิดเศษและส่วน การฉาย ระยะศูนย์ Z ขาดและ Z ศูนย์จริง ห้ามกลบ type error เดาระดับ หรือยกระดับ trial_xyz เป็นปริมาณจริง
3. ทวน test_pilot_pipe_study.py และ tests/helpers/rf05_readback.py ช่วง 198–203 อย่าให้ any จากทั้งฉากยืนยันผิดคู่ ตรวจ ID ท่อ ระบบ ชั้น ขา และจุดสัมผัสของ HIP ซ้ายขวาจากข้อมูลจริง เพิ่มเฉพาะเคสที่ขาด รวมเคสลบที่มีคู่รบกวนแต่ไม่มีคู่เป้าหมาย คงการตรวจทับบางส่วน สวนทิศ และจุดร่วม
4. แก้ให้น้อยที่สุดภายใน CP0 แยก diff โค้ดกับ test ห้ามรื้อ Viewer แก้ผัง เปลี่ยนสูตรราคา แตะ Neon หรือทำ CP5 ในรอบนี้ อย่าแตะ Doc Graph และงานค้างของคนอื่น ห้าม stage ทั้ง repo
   ตำแหน่ง CP0 อ้างจาก src/backend/ ใช้ app/services/bim_lapin/pilot_pipe_study.py กับ axis_distances.py ตามสาเหตุจริง ตรวจ tests/unit/bim_lapin/test_pilot_pipe_study.py และ tests/helpers/rf05_readback.py แยกการคำนวณออกจากตัวอ่านผล ห้ามย้ายสูตรไปไว้ใน test, ตัวเรียกกลาง หรือหน้าจอ ไม่ต้องแก้ทุกไฟล์ที่เปิดอ่าน
5. เขียน test code ให้จับความผิดได้จริง งด Local Automated Test, lint และ type check ตรวจในเครื่องด้วยการอ่านโค้ดและดูภาพเมื่อเกี่ยวข้องเท่านั้น ผู้ประสานงานดูแล GitHub, Push, เรียก CircleCI และเก็บผล R5 ห้ามสั่งเอง งด Full ใน CP0 คง DXF Export นอกการทดสอบ ห้ามใช้ Google Cloud Build หรือสั่ง Live/Deploy
6. ส่ง Technical Walkthrough สั้น ๆ พร้อม base, candidate SHA หรือ diff รายไฟล์ สาขา เหตุผล จุดส่งข้อมูล ผลกระทบ ชื่อ test ผลที่คาดกับสิ่งที่ตรวจได้ ข้อที่รอ CI และวิธีถอยกลับ ผู้ประสานงานรวบรวมหลักฐานเข้า packet ก่อนตัดสิน
7. ส่ง “ขอตรวจ CP0/r01” แล้วหยุดรอผล R1–R5 แก้ตาม finding เดิมหากถูกตีกลับ ห้ามรับงานตนเอง เดิน CP ถัดไป หรือปิดใบเอง

คิวถัดไปมี #138 กรอบบ้าน, #139 จัดผัง CP2, #140 ราคา CP5 และ #141 ทดลองกับบริษัท CP11 แล้ว ห้ามเปิดซ้ำ การ push ปกติใช้ CircleCI ตรวจ Fast 4 กลุ่มและงานบังคับ คง deploy_production=false และ run_onprod_livetest=false การปล่อยแยกเมื่อได้รับอนุมัติบน main ผ่าน master-red-ledger → Docker build ใน CircleCI → Artifact Registry → Cloud Run canary ตาม digest → ตรวจและปรับ traffic → L1/L2/L3 และ rollback ตามนโยบาย

แนวทางเมื่อได้รับให้ทำ CP1 ภายหลังเท่านั้น อ่าน IMPLEMENT_PLAN.md ส่วน house-review ก่อนขึ้นบ้าน เริ่ม MUJI จอดซ้าย เปรียบเทียบภาพปกกับโมเดลสีพื้นจากกล้องเดียวกัน ปิดของตกแต่ง หมุนหลังบ้าน มองเสยและเปิดหลังคา ตามทางเดินจากโรงรถผ่านเฉลียงถึงประตู ตรวจจั่ว ชายคา เสา ระยะเว้า ช่องกระจกและหน้าต่างกลมให้เจาะจริง ย้อนถึงผังและ ID ได้ ห้ามส่งกล่องสี่เหลี่ยมต่อกัน แผ่นภาพแปะ หรือฉากที่สวยแค่มุมเดียวเป็นผลงานบ้าน ขอคำแนะนำ DRAFT ได้ก่อนงานวัสดุ แต่ต้องส่งผลครบตามใบจริงก่อนผ่าน CP ห้ามเริ่มงานภาพใน CP0
```
