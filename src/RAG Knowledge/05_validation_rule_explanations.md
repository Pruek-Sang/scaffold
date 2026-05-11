# 05 Validation Rule Explanations

> ไฟล์นี้ทำให้ AI อธิบายผล validation ได้ถูก แต่ไม่ใช่ตัวตัดสิน pass/fail

## VAL-ELEC-VD-001 — Voltage Drop Warning Explanation

```yaml
id: VAL_ELEC_VD_001
category: validation_rule_explanation
discipline: electrical
rule_id: ELEC_VD_001
title: "Voltage Drop Check"
what_it_checks: "ตรวจความสัมพันธ์ของโหลด ระยะสาย ขนาด/ชนิดสาย และ profile แรงดัน"
why_it_matters: "แรงดันตกมากเกินไปอาจทำให้อุปกรณ์ทำงานผิดปกติ ประสิทธิภาพลดลง หรือเกิดความร้อนในระบบ"
inputs_required:
  - circuit_length_m
  - load_current_a
  - cable_size
  - conductor_material
  - phase_type
  - voltage_profile
severity_behavior:
  info: "ข้อมูลประกอบ"
  warning: "ใกล้เงื่อนไขเสี่ยงหรือ input ยังไม่มั่นใจ"
  error: "คำนวณไม่ได้หรือไม่ผ่าน rule"
  blocker: "ห้ามออก final package จนกว่าจะแก้/override โดยผู้รับผิดชอบ"
user_next_actions:
  - "ตรวจระยะสายจริง"
  - "ยืนยันโหลดอุปกรณ์"
  - "ยืนยันชนิดและขนาดสาย"
  - "ให้วิศวกรไฟฟ้า review ก่อน final"
forbidden_claims:
  - "ผ่านมาตรฐานแน่นอน"
  - "เพิ่มขนาดสายนี้ได้เลยโดยไม่ต้องตรวจ"
related_formula_ids:
  - FORM_ELEC_VD_001
```

## VAL-ELEC-LOAD-001 — Missing Electrical Load Explanation

```yaml
id: VAL_ELEC_LOAD_MISSING_001
category: validation_rule_explanation
discipline: electrical
rule_id: ELEC_LOAD_MISSING_001
title: "Missing Electrical Load Data"
what_it_checks: "ตรวจว่าห้อง/อุปกรณ์ที่มีผลต่อ load schedule มีข้อมูลกำลังไฟหรือกระแสครบหรือไม่"
why_it_matters: "ถ้าโหลดไม่ครบ load schedule, circuit schedule และ BOQ จะเป็น draft เท่านั้น"
inputs_required:
  - appliance_name
  - rated_power_or_current
  - quantity
  - voltage_profile
user_next_actions:
  - "เพิ่มรายการอุปกรณ์ไฟฟ้าหลัก"
  - "ระบุกำลังไฟ/กระแสจาก nameplate หรือ datasheet"
  - "แยกโหลดสูงเป็น dedicated circuit ถ้า rule engine ระบุ"
```

## VAL-PLUMB-FIXTURE-001 — Missing Fixture Count Explanation

```yaml
id: VAL_PLUMB_FIXTURE_COUNT_001
category: validation_rule_explanation
discipline: plumbing_sanitary
rule_id: PLUMB_FIXTURE_COUNT_001
title: "Missing Fixture Count"
what_it_checks: "ตรวจว่าห้องน้ำ/ครัว/ซักล้างมีจำนวน fixture ที่จำเป็นต่อ schedule และ BOQ ครบหรือไม่"
why_it_matters: "จำนวน fixture มีผลต่อ plumbing fixture schedule, material takeoff และงาน review"
inputs_required:
  - room_type
  - fixture_type
  - fixture_count
user_next_actions:
  - "ยืนยันจำนวนโถสุขภัณฑ์ อ่างล้างหน้า shower floor drain sink"
  - "ถ้าไม่แน่ใจให้ mark draft และสร้าง missing input report"
forbidden_claims:
  - "ระบบเดาจำนวน fixture แทนได้สำหรับเอกสาร final"
```

## VAL-DOC-STALE-001 — Stale Document Explanation

```yaml
id: VAL_DOC_STALE_001
category: validation_rule_explanation
discipline: document_system
rule_id: DOC_STALE_001
title: "Generated Document Is Stale"
what_it_checks: "ตรวจว่า document version สร้างจาก project model version ล่าสุดหรือไม่"
why_it_matters: "ถ้า model เปลี่ยนหลัง generate เอกสาร เอกสารอาจไม่ตรงกับข้อมูลจริงล่าสุด"
inputs_required:
  - document.source_project_version
  - project.current_version
user_next_actions:
  - "regenerate document"
  - "ดู diff summary"
  - "review warning ใหม่"
```

## VAL-ACCESS-ELDER-001 — Elder-Friendly Requirement Explanation

```yaml
id: VAL_ACCESS_ELDER_001
category: validation_rule_explanation
discipline: accessibility
rule_id: ACCESS_ELDER_PROFILE_001
title: "Elder-Friendly Design Check"
what_it_checks: "ตรวจว่าถ้า lifestyle/accessibility profile มีผู้สูงอายุ ระบบต้องถาม/ตรวจองค์ประกอบพื้นฐานด้านความปลอดภัย"
why_it_matters: "บ้านที่มีผู้สูงอายุควรลดความเสี่ยงลื่นล้ม การเดินขึ้นลงบันได และการเข้าห้องน้ำลำบาก"
inputs_required:
  - elderly_present
  - elderly_mobility_level
  - ground_floor_rest_area
  - bathroom_accessibility_features
user_next_actions:
  - "ยืนยันว่าต้องมีห้องนอน/พื้นที่พักชั้นล่างหรือไม่"
  - "ยืนยันระดับ mobility ของผู้สูงอายุ"
  - "review bathroom safety requirements"
forbidden_claims:
  - "บ้านนี้ปลอดภัยสำหรับผู้สูงอายุแน่นอนโดยไม่ต้อง review"
```

## VAL-BIM-OBJECT-001 — Unknown BIM Object Type Explanation

```yaml
id: VAL_BIM_OBJECT_UNKNOWN_001
category: validation_rule_explanation
discipline: bim
rule_id: BIM_OBJECT_UNKNOWN_001
title: "Unknown BIM Object Type"
what_it_checks: "ตรวจว่า object ที่จะ generate/export มี type อยู่ใน controlled type catalog หรือไม่"
why_it_matters: "ถ้า object type ไม่อยู่ใน catalog ระบบ map property, schedule, IFC/export หรือ BOQ ไม่ได้อย่างน่าเชื่อถือ"
inputs_required:
  - object_type
  - catalog_key
user_next_actions:
  - "เลือก object type จาก catalog"
  - "เพิ่ม catalog entry ผ่าน review workflow ถ้าจำเป็น"
forbidden_claims:
  - "ให้ AI สร้าง object schema ใหม่เองทันที"
```
