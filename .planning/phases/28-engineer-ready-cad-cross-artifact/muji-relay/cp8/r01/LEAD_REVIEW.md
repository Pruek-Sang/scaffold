# FAIL · CP8 · r01 · #133

**หน้าจอที่ใช้งานจริงไม่ได้ส่งรุ่นที่เลือกให้ DocumentsPage**

ผู้ตรวจ Codex · Lead Review · 18 ธ.ค. 2569 ICT · main · f757d773 + b664f3b1 · [ใบส่ง](REVIEW_PACKET.md) · [Walkthrough](HANDOFF.md) · [ผลรวม](../../LEAD_REVIEW_20261218.md)

- **เก็บไว้ใช้ต่อ** useDocumentsQuery.ts รับ explicitRunId และจำ targetRunId ที่เริ่มสร้างเอกสารเพื่ออัปเดตแคชถูก Run ชุด [Frontend](https://app.circleci.com/workflow/db3b5b94-69dd-4669-81d7-36cde8f86dba/job/59117129-7dc6-41dc-9a12-c279f6a6974e) ผ่าน 203 กรณี
- **Critical D1** DocumentsPage.test.tsx 561 ส่ง designRunId ตรงให้ component แต่ WorkspaceShell.tsx 586 ส่งแค่ projectId ทำให้ useDocumentsQuery.ts 163–164 เลือกจาก schedule ได้เมื่อเข้าจาก Shell ผู้ใช้ที่เปิดแบบเก่ายังไม่ได้รับการพิสูจน์ว่าจะเห็นรุ่นเดิม
- **Major D2** DocumentsPage.tsx 25 เก็บ preview ใน state และ useDocumentsQuery.ts มีสถานะโหลด batch ร่วมกับหน้าปัจจุบัน ต้องทวนการสลับรุ่นระหว่างรอสองงานและข้อมูลแคช
- **ทวน r02** ทดสอบจาก Shell ด้วย project/spec/run/batch เปิดสองแท็บต่างรุ่น ให้ schedule ชี้รุ่นใหม่แต่แท็บแรกเลือกรุ่นเก่า ตรวจคำขอรายการ Preview ประมาณราคา ไฟล์เดี่ยวและ ZIP ทั้งก่อนและหลังสลับรุ่นขณะโหลด แยก cache และสถานะที่ค้าง ปฏิเสธ ID ข้ามโครงการ รักษา URL เดิมเมื่อไม่มีการระบุรุ่น เก็บหลักฐานส่งต่อ CP9–10
