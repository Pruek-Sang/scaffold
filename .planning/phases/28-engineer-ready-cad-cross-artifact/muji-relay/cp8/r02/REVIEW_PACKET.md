# CP8/r02 · #133 · เอกสารตรงกับรุ่นบ้าน

**DRAFT · Codex · 18 ธ.ค. 2569 ICT** · [ข้อที่ส่งแก้](../r01/LEAD_REVIEW.md) · [Walkthrough](HANDOFF.md) · [แผน](../../../../../../src/docs/outputs/muji-relay/IMPLEMENT_PLAN.md#cp8)

[Shell](../../../../../../src/frontend/src/WorkspaceShell.tsx) · [Documents](../../../../../../src/frontend/src/components/DocumentsPage.tsx) · [คำขอและแคช](../../../../../../src/frontend/src/components/useDocumentsQuery.ts) · [ทดสอบจากหน้าเว็บ](../../../../../../src/frontend/e2e/frontend-smoke.spec.ts)

- D1 คง `run_id` ระหว่าง Canvas กับ Documents เฉพาะในโครงการเดียว ตรวจสิทธิ์จาก API ของ Run และเทียบ project_id กับ id ก่อนแสดงข้อมูล ปฏิเสธค่าว่างและค่าซ้ำ URL ที่ไม่ส่งพารามิเตอร์ยังใช้ตารางปัจจุบันได้
- D2 เมื่อระบุรุ่นที่ต่างจาก schedule จะไม่นำรายการพร้อมสร้างของรุ่นล่าสุดมาปะปนกับรุ่นที่เลือก สลับโครงการหรือรุ่นที่ตรึงแล้วเริ่มสถานะหน้าตัวอย่างและความคืบหน้าชุดเอกสารใหม่ การดาวน์โหลดเดิมที่เริ่มไปแล้วอาจยังเสร็จได้

[SHA, ผล CircleCI และ Run ที่ตรวจร่วมกัน](../../cp1/r02/REVIEW_PACKET.md) · ยังไม่ลงชื่อรับงานหรือปิดใบ
