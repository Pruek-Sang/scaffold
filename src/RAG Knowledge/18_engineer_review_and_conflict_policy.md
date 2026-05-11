# 18 Engineer Review and Conflict Policy

## Human Review Boundary

### AI/System ทำได้

- map user brief เข้า catalog ที่มีอยู่
- สรุป project brief
- ถาม missing inputs
- อธิบาย validation result จาก rule engine
- generate draft/provisional documents
- สร้าง review checklist
- สรุป assumptions และ unresolved items

### AI/System ห้ามทำ

- certify ว่าผ่านกฎหมาย/มาตรฐานทั้งหมด
- เซ็นรับรองแบบวิศวกรรม
- ออกแบบโครงสร้าง final
- เลือกขนาดสาย/breaker/pipe final โดยไม่มี engine + reviewer
- ให้ legal advice เรื่อง permit แบบฟันธง
- override ผล rule engine ด้วยความเห็นของ AI

## Must Escalate to Human Reviewer

```yaml
must_escalate:
  - structural_design_or_safety
  - final_electrical_package
  - final_plumbing_sanitary_package
  - fire_life_safety
  - permit_or_legal_compliance
  - utility_interconnection_or_service_approval
  - conflicting_standards_or_sources
  - user_requests_final_certification
  - high_severity_warning_or_blocker
```

## Reviewer Roles

```yaml
reviewer_roles:
  owner:
    can_confirm:
      - design_preference
      - lifestyle_profile
      - room_program_preference
      - budget_intent
    cannot_confirm:
      - engineering_final_design
      - code_compliance
  architect_or_designer:
    can_review:
      - spatial_program
      - design_intent
      - document_coherence
    may_need_engineer_for:
      - structural
      - electrical
      - sanitary
  engineer:
    can_review:
      - discipline_specific_design
      - calculation_outputs
      - validation_overrides
      - final_engineering_package
  local_authority_or_legal_reviewer:
    can_review:
      - permit_related_requirements
      - local_rule_interpretation
```

## Conflict Resolution Priority

ถ้า source/rule/คำแนะนำขัดกัน ให้เรียง priority แบบนี้:

```yaml
priority_order:
  1_local_law_and_regulation: "กฎหมายและข้อกำหนดท้องถิ่น"
  2_authority_or_utility_requirement: "ข้อกำหนดหน่วยงานบริการ/ผู้อนุมัติ เช่น utility provider"
  3_professional_engineering_standard: "มาตรฐานวิชาชีพที่เกี่ยวข้อง"
  4_manufacturer_specification: "คู่มือ/ข้อกำหนดผู้ผลิตเฉพาะรุ่น"
  5_engineer_judgment_with_record: "ดุลยพินิจวิศวกรพร้อมเหตุผลและ audit trail"
  6_internal_best_practice: "best practice ภายในระบบ"
  7_project_preference: "ความต้องการผู้ใช้"
  8_ai_suggestion: "คำแนะนำจาก AI"
```

## Conflict Handling Flow

```text
Detect conflict
↓
Identify source ids and rule ids
↓
Rank by priority_order
↓
If unresolved or high impact → engineer/local review
↓
Record decision + reviewer + timestamp
↓
Update assumption/revision log
```

## Override Policy

การ override rule ต้องมี:

```yaml
override_required_fields:
  - rule_id
  - original_result
  - override_value_or_decision
  - reviewer_role
  - reviewer_name_or_id
  - reason
  - evidence_or_source_ref
  - timestamp
  - affected_documents
```

## Forbidden Overrides

- AI override เอง
- user override engineering blocker โดยไม่มี reviewer
- ลบ warning ออกจาก report เพื่อให้เอกสารดูผ่าน
- เปลี่ยน source priority เพื่อให้ตรงกับ preference
