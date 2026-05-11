# 03 Standards Curated Excerpts

> ไฟล์นี้เก็บเฉพาะ **curated summary / source pointer / clause placeholder** เท่านั้น ไม่เก็บมาตรฐานฉบับเต็ม และไม่เก็บตัวเลข limit ที่ยังไม่ตรวจสอบ

## Card Format

```yaml
id: std_[discipline]_[topic]_[nnn]
category: standards_curated_excerpt
discipline: electrical | plumbing | sanitary | civil | architectural | solar | bim
jurisdiction: TH | global | project_specific
source_id: string
source_ref: section/table/clause/page-or-placeholder
review_status: draft | needs_source_check | verified | engineer_reviewed | deprecated
allowed_use:
  - explanation
  - validation_reference
  - document_note
forbidden_use:
  - final_certification
  - numeric_limit_without_verified_clause
summary: string
limitations:
  - string
```

---

## STD-ELEC-001 — Thai Electrical Installation Source Family

```yaml
id: std_elec_th_installation_source_family_001
category: standards_curated_excerpt
discipline: electrical
jurisdiction: TH
source_id: eit_electrical_installation_th_2564
source_ref: "source family only; exact clause required per rule"
review_status: needs_source_check
allowed_use:
  - explanation
  - validation_reference_placeholder
forbidden_use:
  - final_certification
  - numeric_limit_without_verified_clause
summary: |
  ใช้เป็นกลุ่มแหล่งอ้างอิงสำหรับงานติดตั้งทางไฟฟ้าในประเทศไทย เช่น terminology, installation context,
  และการเชื่อม rule explanation กับมาตรฐานที่ต้องตรวจฉบับจริงก่อนใช้งาน production
limitations:
  - "ยังไม่ควรใส่ตัวเลข rule จริงจนกว่าจะมี clause/table และ reviewer"
  - "ต้องตรวจลิขสิทธิ์ก่อนนำ excerpt เข้า RAG"
```

## STD-BIM-001 — IFC Reference

```yaml
id: std_bim_ifc_reference_001
category: standards_curated_excerpt
discipline: bim
jurisdiction: global
source_id: building_smart_ifc_4_3_2
source_ref: "IFC 4.3.2.0 / ISO 16739-1:2024"
review_status: verified
allowed_use:
  - explanation
  - schema_mapping_reference
  - document_note
forbidden_use:
  - claim_exporter_compliance_without_tests
summary: |
  IFC เป็นมาตรฐานเปิดสำหรับแลกเปลี่ยนข้อมูล BIM ระหว่างซอฟต์แวร์และผู้มีส่วนร่วมในโครงการ
  ใช้ในระบบนี้เพื่ออธิบาย BIM object, property mapping, export intent, และ handoff terminology
limitations:
  - "การบอกว่า exporter รองรับ IFC ต้องมี implementation test แยกต่างหาก"
```

## STD-BIM-002 — ISO 19650 Information Management Reference

```yaml
id: std_bim_iso19650_information_management_001
category: standards_curated_excerpt
discipline: bim_information_management
jurisdiction: global
source_id: iso_19650_1_2018
source_ref: "ISO 19650-1:2018 concepts and principles"
review_status: verified_for_general_reference
allowed_use:
  - document_versioning_guidance
  - handoff_process_guidance
  - information_management_explanation
forbidden_use:
  - full_text_reproduction
summary: |
  ใช้เป็นหลักคิดด้านการจัดการข้อมูลโครงการ BIM เช่น การแลกเปลี่ยน บันทึก versioning และจัดระเบียบข้อมูล
  เหมาะกับ design ของ document version, handoff package, information status และ audit trail
limitations:
  - "ไม่ใช่ rule engine สำหรับกฎหมายอาคารไทย"
```

## STD-LEGAL-001 — Thai Building Control Source Family Placeholder

```yaml
id: std_legal_th_building_control_family_001
category: standards_curated_excerpt
discipline: legal_architectural_civil
jurisdiction: TH
source_id: thai_building_control_law_family
source_ref: "exact law/regulation/local authority clause required"
review_status: needs_legal_or_local_authority_review
allowed_use:
  - source_pointer
  - permit_precheck_placeholder
  - missing_context_warning
forbidden_use:
  - final_legal_advice
  - permit_ready_claim
summary: |
  ใช้เป็น placeholder สำหรับ workflow ที่ต้องตรวจเงื่อนไขทางกฎหมายและข้อกำหนดพื้นที่
  เช่น ประเภทอาคาร จำนวนชั้น ขนาดที่ดิน ระยะร่น หรือข้อกำหนดท้องถิ่น
limitations:
  - "ต้องตรวจฉบับกฎหมาย/ข้อบัญญัติท้องถิ่นล่าสุด"
  - "ต้องมีผู้เชี่ยวชาญหรือหน่วยงานท้องถิ่นยืนยันก่อนใช้กับเอกสารจริง"
```
