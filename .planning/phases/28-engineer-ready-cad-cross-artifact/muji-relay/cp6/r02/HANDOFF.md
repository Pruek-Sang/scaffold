# CP6/r02 · Walkthrough · #132 · การเลือกชิ้นส่วนใน Three.js

**DRAFT · 18 ธ.ค. 2569 ICT** · [ใบตรวจ](REVIEW_PACKET.md) · [บอร์ด](../../../../../../src/docs/outputs/ACTIVE_RELAY_BOARD.md#muji-relay)

เปิดมุมด้านฝั่งที่จอดใน Viewer ตาม [Walkthrough](../../cp1/r02/HANDOFF.md) จากไฟล์ของ Run เดียวกัน เทียบ `picks` กับ `canvas.floors[].openings` และ `scene.element_ranges.glass` แล้วลองตัดชั้น ซ่อนผนัง และเปิดฐานราก

ยังต้องตรวจชิ้นส่วนหลังตัดจริงทุกทางเข้า เส้นทางจากชิ้นที่เลือกไป 2D และเอกสาร ความตรงกันกับ IFC GUID และพิกัด WCS รวมถึงเปิดร่างที่ยังไม่คำนวณใน Viewer เดิม
