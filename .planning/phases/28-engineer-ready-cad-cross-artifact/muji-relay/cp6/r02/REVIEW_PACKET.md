# CP6/r02 · #132 · การเลือกชิ้นส่วนใน Three.js

**DRAFT · Codex · 18 ธ.ค. 2569 ICT** · [ข้อที่ส่งแก้](../r01/LEAD_REVIEW.md) · [Walkthrough](HANDOFF.md) · [แผน](../../../../../../src/docs/outputs/muji-relay/IMPLEMENT_PLAN.md#cp6)

[Viewer](../../../../../../src/frontend/src/components/Viewer3D/Viewer.tsx) · [โมเดล](../../../../../../src/frontend/src/components/Viewer3D/model.ts) · [ฉาก](../../../../../../src/frontend/src/components/Viewer3D/scene.ts) · [หลักฐาน Playwright](../../../../../../src/frontend/e2e/viewer-evidence.spec.ts)

- V1 ปฏิเสธช่วงสามเหลี่ยมสลับลำดับ ซ้อนทับ ล้ำจำนวน หรือไม่มี ID ที่ใช้งานได้ ฉากเก่าไม่มีข้อมูลช่วงจะไม่เดาจากชื่อวัสดุ สัญลักษณ์ไฟฟ้าใช้ ID แทนชื่อที่อาจซ้ำ
- V2 เลือกจากสามเหลี่ยมหลังกรองแนวตัดและชั้นซ่อน แสดงหมวด ชั้นเมื่อมีข้อมูล และ ID ไม่มีการเพิ่ม Viewer ใหม่หรือเปลี่ยนทางส่งออก GLB
- CP7 วัสดุตัวอย่างบนผิวเดิมและเงาที่พื้นมีไว้ช่วยตรวจหน้าตา ระยะลายไม้และลอนหลังคาเป็นสมมติฐานเพื่อแสดงผล ไม่มีการเพิ่มปริมาณหรือรหัสสินค้า

[SHA, ผล CircleCI และ Run ที่ตรวจร่วมกัน](../../cp1/r02/REVIEW_PACKET.md) · ยังไม่ลงชื่อรับงานหรือปิดใบ
