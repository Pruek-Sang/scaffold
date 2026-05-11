# 17 Known Edge Cases

> ไฟล์นี้ช่วยให้ AI ตอบคำถามที่ผู้ใช้มักงง โดยยังคุมไม่ให้ overclaim

## EDGE-ELEC-001 — ทำไมระบบแนะนำเพิ่มขนาดสายไฟ

```yaml
id: EDGE_ELEC_CABLE_UPSIZE_001
category: known_edge_case
discipline: electrical
related_rules:
  - ELEC_VD_001
possible_causes:
  - "ระยะสายยาว"
  - "โหลดสูง"
  - "ขนาดสายเดิมไม่เหมาะกับ profile ที่เลือก"
  - "ข้อมูลวิธีเดินสาย/ชนิดสายยังไม่ครบ"
explanation: |
  ระบบอาจแนะนำให้ตรวจหรือเพิ่มขนาดสายเมื่อ validation engine พบความเสี่ยงจากแรงดันตกหรือความสามารถในการรับโหลด
  ข้อความนี้ไม่ใช่ final design ต้องให้วิศวกรไฟฟ้าตรวจ input และผลคำนวณ
recommended_response: |
  ระบบไม่ได้เดาเอง แต่ใช้ rule result เป็นฐาน ควรตรวจระยะสาย โหลดจริง ชนิดสาย วิธีเดินสาย และให้วิศวกร review ก่อนออกเอกสาร final
```

## EDGE-DOC-001 — ทำไมเอกสารกลายเป็น stale

```yaml
id: EDGE_DOC_STALE_001
category: known_edge_case
discipline: document_system
related_rules:
  - DOC_STALE_001
possible_causes:
  - "แก้ room layout หลัง generate เอกสาร"
  - "แก้ fixture หรือ load"
  - "เปลี่ยน material catalog"
  - "เปลี่ยน output intent"
explanation: |
  เอกสารอ้างอิง project model version ถ้า model เปลี่ยน เอกสารเก่าอาจไม่ตรงกับข้อมูลล่าสุด จึงต้อง mark stale
recommended_response: |
  ให้ regenerate หรือ review diff ก่อนใช้เอกสารต่อ
```

## EDGE-PLUMB-001 — ทำไมระบบต้องถามจำนวนสุขภัณฑ์

```yaml
id: EDGE_PLUMB_MISSING_FIXTURE_001
category: known_edge_case
discipline: plumbing_sanitary
related_rules:
  - PLUMB_FIXTURE_COUNT_001
possible_causes:
  - "user บอกว่ามีห้องน้ำแต่ไม่บอก fixture"
  - "template ใส่ bathroom แต่ยังไม่มีรายละเอียด"
explanation: |
  จำนวน fixture มีผลต่อ fixture schedule, material takeoff, plumbing/sanitary review และ BOQ draft
recommended_response: |
  ถ้ายังไม่รู้จำนวน fixture ให้เอกสารอยู่สถานะ draft/provisional และสร้าง missing input report
```

## EDGE-BRIEF-001 — AI map style ได้แต่ confidence ต่ำ

```yaml
id: EDGE_BRIEF_LOW_CONFIDENCE_STYLE_001
category: known_edge_case
discipline: brief_mapping
possible_causes:
  - "user ใช้คำกว้าง เช่น สวย เรียบ หรู โดยไม่มีบริบท"
  - "คำที่ใช้ match ได้หลาย style"
explanation: |
  ถ้า confidence ต่ำ ระบบควรถามกลับหรือเสนอ 2-3 candidate ให้ user confirm
recommended_response: |
  ห้ามเลือก style แบบ final เอง ให้แสดง candidate + เหตุผล + คำถามยืนยัน
```

## EDGE-SOLAR-001 — ทำไม solar sizing ยัง final ไม่ได้

```yaml
id: EDGE_SOLAR_PRELIM_NOT_FINAL_001
category: known_edge_case
discipline: solar
affects_documents:
  - solar_preliminary_sizing_report
possible_causes:
  - "ไม่มี load profile หรือค่าไฟย้อนหลัง"
  - "ยังไม่รู้พื้นที่หลังคา/ทิศ/เงาบัง"
  - "ยังไม่ตรวจ utility requirement"
explanation: |
  Solar sizing ที่ไม่มีข้อมูลโหลดจริงและสภาพหลังคาเป็น preliminary เท่านั้น
recommended_response: |
  ให้ขอข้อมูลค่าไฟ/โหลดรายวัน พื้นที่หลังคา ทิศหลังคา เงาบัง และเป้าหมาย backup ก่อนเข้าสู่ review
```

## EDGE-BOQ-001 — ทำไม BOQ เปลี่ยนหลังแก้วัสดุหรือ model

```yaml
id: EDGE_BOQ_CHANGED_001
category: known_edge_case
discipline: quantity_document
possible_causes:
  - "เปลี่ยน material profile"
  - "เปลี่ยน room area"
  - "เปลี่ยน object count"
  - "เปลี่ยน measurement policy"
explanation: |
  BOQ draft ผูกกับ model objects, material catalog และ measurement policy จึงเปลี่ยนตาม source data
recommended_response: |
  ให้แสดง revision diff และ assumption/exclusion ที่เปลี่ยน ไม่ควรซ่อนการเปลี่ยนแปลงจากผู้ใช้
```

## EDGE-ACCESS-001 — ทำไมบ้านมีผู้สูงอายุแล้วระบบถาม mobility เพิ่ม

```yaml
id: EDGE_ACCESS_ELDER_MOBILITY_001
category: known_edge_case
discipline: accessibility
related_rules:
  - ACCESS_ELDER_PROFILE_001
possible_causes:
  - "user ระบุผู้สูงอายุแต่ไม่ระบุเดินได้ดี/ใช้ walker/รถเข็น"
explanation: |
  ระดับ mobility มีผลต่อห้องนอนชั้นล่าง ห้องน้ำ ทางเดิน พื้นต่างระดับ และการจัด circulation
recommended_response: |
  ต้องถาม mobility level แทนการ assume ว่าผู้สูงอายุทุกคนต้องการข้อกำหนดเดียวกัน
```
