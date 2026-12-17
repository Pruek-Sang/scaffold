# Review Packet · CP0 / #131 / C044 · r01

**DRAFT · ยังไม่ส่งตรวจ** ผู้พัฒนาเติมข้อมูลในไฟล์นี้เมื่อรับงาน เก็บผลตรวจตั้งต้นแยกไว้ใน [BASELINE_REVIEW.md](../BASELINE_REVIEW.md) รหัสรอบใช้ร่วมกับ [บอร์ดกลาง](../../../../../../src/docs/outputs/ACTIVE_RELAY_BOARD.md#muji-relay)

## Task Identity

- งานกู้ผล Backend และยืนยันหลักฐานการจับคู่ท่อ · Phase 28I / RF05 · backend และ test code ที่เกี่ยวข้อง
- ผู้พัฒนา / เวลา ICT / เส้นทาง checkout และสถานะก่อนทำ / baseline SHA จริง / candidate SHA / diff ที่ยังไม่ commit / รายชื่อผู้ตรวจที่ได้รับมอบหมาย — รอระบุ
- ฐานที่ผู้ตรวจเปิดดูคือ `cc06d81ee620c2a64766fb797f2b44298abdcf6b` บน main ในเวลาตรวจตั้งต้น งาน Doc Graph เดิมอยู่ใน `76525718` แล้ว ให้ระบุ HEAD ปัจจุบันและแยก diff ของผู้พัฒนาออกจากเอกสาร
- ต่อไฟล์ที่แก้ให้ระบุ path / สาขา / หน้าที่และเหตุผล / ข้อมูลรับเข้าและส่งต่อ / หลักฐานทวน แยกการคำนวณพิกัดจาก test และตัวอ่านผล ดู [เกณฑ์ก่อนส่ง](../../../../../../src/docs/outputs/muji-relay/REVIEW_GUIDE.md#intake) — รอผู้พัฒนาระบุ

## Authority References

[AGENTS.md](../../../../../../AGENTS.md) · [หลักการทำงาน](../../../../../../src/docs/governance/constitution.md) · [ขั้นตอนรายสาขา](../../../../../../src/docs/governance/skill.md) · [Phase 28I](../../../28I-PLAN.md) · [ข้อกำหนดการตรวจ](../../../../../../src/docs/governance/REVIEW_PACKET_CONTRACT.md) · [แผน](../../../../../../src/docs/outputs/muji-relay/IMPLEMENT_PLAN.md#cp0) · [กติกา CI](../../../../../../SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md)

เติมรายชื่อเอกสารและข้อกำหนดที่อ่านจริงตาม [Context Receipt](../../../../../../src/docs/50_LLM_WIKI/AGENT_CONTEXT_RECEIPT_CONTRACT.md) ระบุข้อจำกัดที่มีผลกับ diff

## Acceptance Contract

ใช้ [R1–R5 ฉบับเต็ม](../ACCEPTANCE_CONTRACT.md) ทั้งห้าข้อเป็น MUST รายการนอกขอบเขตยังคงเดิม

## Changed Files

| Path | Change type | Scope owner | Reason |
|---|---|---|---|
| รอ diff จากผู้พัฒนา | — | — | ระบุทั้งโค้ดและ test code แยกต่อไฟล์ |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | [job ตั้งต้น](https://app.circleci.com/workflow/6ebf3eef-1ff6-427d-8eed-313fa507f33a/job/c57809c1-6320-48f3-8540-457fb56b4afb) | รอ log และรุ่นแก้ | NEEDS_EVIDENCE | ยืนยันสาเหตุจาก job จริง |
| R2 | MUST | `_station` และจุดเรียก | รอ diff และค่าทวน | NEEDS_EVIDENCE | ชนิดตัวเลข การฉาย Z ขาดและช่วงศูนย์ |
| R3 | MUST | `_pipes_in_proximity` | รอชื่อ test และผลแต่ละกรณี | NEEDS_EVIDENCE | ทับบางส่วนและจุดร่วม |
| R4 | MUST | `rf05_readback` | รอ HIP ซ้ายขวาและตัวอย่างลบ | NEEDS_EVIDENCE | ชั้น ระบบ คู่ ขา และจุดใกล้สุด |
| R5 | MUST | ผล CI รุ่นเดียวกับ diff | รอ workflow, JUnit และผลก่อนหลัง | NEEDS_EVIDENCE | งานบังคับ กลุ่มทดสอบครบและข้อมูลเดิมยังอยู่ |

## Verification Log

| Command | Cwd | Exit code | Summary |
|---|---|---|---|
| ยังไม่มีการรันสำหรับรุ่นแก้ | — | — | บันทึกคำสั่งจาก CircleCI, job, กลุ่ม, สถานะ, เวลาและลิงก์จริง ระบุกรณีไม่พบ exit code |

## Visual And Runtime Evidence

ใส่รหัสกรณี Run และไฟล์ผลที่อ่าน ค่าเทียบอิสระกับผลจริง หน่วย พิกัด รายการขาด และลิงก์ artifact ที่เข้าถึงได้ ระบุแฮชและเหตุผลกรณีใช้ซ้ำ เก็บข้อมูลละเอียดครั้งเดียว ใช้ลิงก์จาก Walkthrough

## Live Acceptance Evidence

Not applicable สำหรับ CP0 ที่กำหนด ไม่เปิด Live หรืออ้างว่าตรวจหน้าเว็บแล้ว หากเกิดผลกับหน้าจอ ให้บันทึกผลกระทบและทวนขอบเขตกับผู้ตรวจ

## Known Risks

- เปลี่ยนการคำนวณโดยไม่ได้ตั้งใจ การข้ามขาที่ขาดระดับ และการยอมรับคู่ท่อผิดชั้น
- ตรวจงานด้วย source ผิดรุ่น หรือรับผล Fast โดยที่ Backend หรือกรณีทดสอบเป้าหมายไม่ผ่าน

## Unverified Items

ยังขาดผลรุ่นแก้ทุกข้อ ระบุสิ่งที่ยังไม่ได้ตรวจ ผู้รับช่วง สถานะการตรวจ packet และวิธีถอยกลับเมื่อส่งงานจริง ห้ามลบข้อผิดพลาดเดิมออกโดยไม่มีผลเทียบใหม่

## ส่งเข้าตรวจ

เมื่อข้อมูลครบ ให้สร้าง `HANDOFF.md` ข้างไฟล์นี้จาก [แม่แบบ](../../../../../../.planning/templates/AGENT_HANDOFF_TEMPLATE.md) ใส่ลิงก์ Walkthrough และผลกระทบ ส่งข้อความตาม [ขั้นตอนส่งงาน](../../../../../../src/docs/outputs/muji-relay/REVIEW_GUIDE.md#submit) เปลี่ยนจาก DRAFT เป็น SUBMITTED โดยยังไม่ให้ผลตัดสินตนเอง
