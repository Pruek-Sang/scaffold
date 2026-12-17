# BLOCKED · CP0 ยังไม่ผ่านการตรวจรับ

**FAIL เฉพาะงาน Backend ที่ [cc06d81e](https://github.com/Pruek-Sang/scaffold/commit/cc06d81ee620c2a64766fb797f2b44298abdcf6b)** · 18 ธ.ค. 2569 ICT · ผู้ตรวจหลัก Codex · #131 / C044 · [เกณฑ์ R1–R5](ACCEPTANCE_CONTRACT.md)

สถานะ GitHub ที่อ่าน ณ รอบเอกสารตรงกับ source ในเครื่อง ยังไม่มีงานแก้จากผู้พัฒนารอบ r01 ไม่มีผลทดสอบใหม่ในรายงานนี้

| รายการที่ GitHub รายงาน | สถานะ |
|---|---|
| [verify-source](https://app.circleci.com/workflow/6ebf3eef-1ff6-427d-8eed-313fa507f33a/job/c5fa5d2a-031f-40ea-ab2c-b8b0f6bd464c) | success |
| [fast-regression](https://app.circleci.com/workflow/6ebf3eef-1ff6-427d-8eed-313fa507f33a/job/c3f14475-0493-45b1-a353-1c4a2fe9cc2f) | success |
| [frontend-verify-and-build](https://app.circleci.com/workflow/6ebf3eef-1ff6-427d-8eed-313fa507f33a/job/b8c9e965-50bb-4ba7-a67d-e338e6cd7b06) | success |
| [backend-lint-and-fast-tests](https://app.circleci.com/workflow/6ebf3eef-1ff6-427d-8eed-313fa507f33a/job/c57809c1-6320-48f3-8540-457fb56b4afb) | failure |
| [gateway-docker-and-ephemeral-audit](https://app.circleci.com/workflow/6ebf3eef-1ff6-427d-8eed-313fa507f33a/job/0b746cc1-185b-41d9-a74b-af83ade08691) | success |

**ขอบเขตที่ตรวจ** อ่านโค้ดที่เรียกจริงกับ unit test และ helper ที่อ่านผลของ Run ยืนยันสถานะ job จาก GitHub รอบนี้ไม่ได้อ่าน raw log ใหม่ รายงานจากแผนก่อนหน้าชี้ MyPy `[no-any-return]` ที่ `_station` ต้องเก็บบรรทัดจาก job และตรวจขั้นอื่นที่ตกจริงก่อนสรุปว่ามีสาเหตุเดียว ดู [.circleci/config.yml](../../../../../.circleci/config.yml) เพราะ job นี้รวมหลายขั้น

| ระดับ / ID | จุดตรวจ | พบอะไรและผลกระทบ | แนะนำให้แก้และทวน |
|---|---|---|---|
| Major · CP0-01 | [pilot_pipe_study.py L125–126](../../../../../src/backend/app/services/bim_lapin/pilot_pipe_study.py#L125-L126) | ตัวรับเป็น tuple ที่ไม่ระบุชนิดสมาชิก นิพจน์หารด้วย `length**2` ต้องทวนชนิดทั้งเศษและส่วน แม้ประกาศผลเป็น float | เริ่มจาก `XYZ` เดิมใน [axis_distances.py](../../../../../src/backend/app/services/bim_lapin/axis_distances.py) หลังตรวจครบ ถ้ายังอนุมานชนิดตัวส่วนไม่ชัดให้พิจารณา `length * length` และเทียบผลตัวเลขตาม R2 ห้ามแก้โดยปิดตัวตรวจ |
| Major · CP0-02 | [rf05_readback.py L198–203](../../../../../src/backend/tests/helpers/rf05_readback.py#L198-L203) | ตรวจ band ของชั้นบน แต่ `any` ยอมรับคู่ที่ไม่ร่วมปลายจากทั้งฉาก คู่คนละระบบหรือชั้นอาจทำให้ผ่าน | จับคู่ `pipe_ids` กับ `axes` และ `floor_id` ของทั้งสองเส้น ตรวจ `legs` และ `witnesses_m` กำกับลำดับเมื่อกลับคู่ ตาม R4 |
| Major · CP0-03 | [test_pilot_pipe_study.py L61–78](../../../../../src/backend/tests/unit/bim_lapin/test_pilot_pipe_study.py#L61-L78) | มีเคสซ้อนเต็มช่วงกับแตะปลายแล้ว แต่เคสสังเคราะห์นี้ยังไม่พิสูจน์คู่ที่เกิดใน HIP จริง | คงเคสเดิม หาเคสซ้อนบางช่วงสวนทาง จุดร่วมร่วมกับจุดตัดอีกช่วง และเคสลบรบกวนก่อนเพิ่มเฉพาะส่วนที่ขาด |

**สิ่งที่ทำไว้ถูกทาง** [จุดเรียก L137–172](../../../../../src/backend/app/services/bim_lapin/pilot_pipe_study.py#L137-L172) มีการนับช่วงขาด Z และตรวจ `length > 0` อยู่แล้ว มีการแยกจุดต่อออกจากการทับแนว จึงควรรักษาเส้นทางเดิมและทวนด้วยข้อมูลขอบเขต ยังไม่พบเหตุให้รื้อเครื่องคำนวณระยะทั้งหมด

**วิธีแยกสาเหตุ** เริ่มจากผล CI ของ SHA จริงแล้วไล่ชนิดจากผู้เรียก ทวน R2–R3 โดยคำนวณพิกัดตัวอย่างเอง ต่อด้วย R4 จาก Run และตัวอย่างลบ ถ้า CI ผ่านแต่ไม่พบ test ที่ตั้งใจรัน ให้ระบุ R5 ว่า NEEDS_EVIDENCE

**การเปลี่ยนแปลงในรุ่นตรวจนี้** จัดเอกสารและเกณฑ์ตรวจ ยังไม่มี diff แก้โปรแกรม ชุดทดสอบ หรือโมเดล ผู้ตรวจไม่ได้ประเมิน Visual, Live หรือวิศวกรรมใน CP0 นี้

**ตรวจซ้ำ** ใช้ [ชุดส่งรอบแรก](r01/REVIEW_PACKET.md) บันทึก SHA ใหม่ ผลแต่ละ job และชื่อกรณีจริง เทียบ findings เดิมทีละ ID ผลที่ยังอธิบายไม่ได้คง BLOCKED ส่งต่อ [ผู้ตรวจหลักและผู้ตรวจร่วม](../../../../../src/docs/outputs/muji-relay/REVIEW_GUIDE.md)
