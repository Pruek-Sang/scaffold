# 09 Quality Gates

> Quality gate คือเงื่อนไขก่อนระบบอนุญาตให้เอกสารเลื่อนสถานะ ไม่ใช่คำแนะนำลอย ๆ

## Document Status

```yaml
document_statuses:
  draft: "สร้างเพื่ออ่านแนวทาง ข้อมูลยังไม่ครบ"
  provisional: "มีข้อมูลพอประมวลผลเบื้องต้น แต่ยังมี assumption/warning"
  review_ready: "ข้อมูลหลักครบ พร้อมให้ผู้เชี่ยวชาญตรวจ"
  approved: "ผ่าน reviewer ตาม policy"
  final: "ออกเอกสาร final ได้ตาม workflow ที่กำหนด"
  stale: "เอกสารไม่ตรงกับ project model version ล่าสุด"
  rejected: "reviewer ไม่อนุมัติ"
```

## Global Gates

```yaml
global_quality_gates:
  source_version_match:
    description: "document.source_project_version ต้องตรงกับ project.current_version"
    required_for: ["review_ready", "approved", "final"]
  no_blocker:
    description: "ไม่มี validation severity = blocker"
    required_for: ["review_ready", "approved", "final"]
  assumptions_documented:
    description: "assumption ทั้งหมดต้องถูกบันทึกและแสดงใน report"
    required_for: ["provisional", "review_ready"]
  critical_assumptions_resolved:
    description: "assumption ที่กระทบ safety/compliance ต้อง user_confirmed หรือ engineer_confirmed"
    required_for: ["approved", "final"]
  review_required_if_engineering_document:
    description: "เอกสารไฟฟ้า/สุขาภิบาล/โครงสร้าง final ต้องมี reviewer ตาม policy"
    required_for: ["final"]
```

## Owner Concept Pack Gates

```yaml
owner_concept_pack:
  draft:
    required:
      - style_profile_or_user_description
      - room_program_or_missing_input_report
      - assumption_report
  review_ready:
    required:
      - confirmed_style_profile
      - confirmed_room_program
      - site_constraints_recorded
```

## Engineer Review Pack Gates

```yaml
engineer_review_pack:
  review_ready:
    required:
      - project_brief
      - room_schedule
      - validation_summary
      - assumption_report
      - source_registry_snapshot
      - rule_results
      - unresolved_items_list
    forbidden:
      - stale_documents
      - unknown_bim_object_types
      - unreviewed_blockers
```

## Contractor Handoff Pack Gates

```yaml
contractor_handoff_pack:
  review_ready:
    required:
      - room_schedule
      - material_takeoff
      - construction_notes
      - assumptions_and_exclusions
      - revision_log
  final:
    required:
      - engineer_approved_if_engineering_scope
      - no_stale_documents
      - no_unresolved_blockers
    warning:
      - "BOQ draft ยังไม่ใช่ราคากลางหรือสัญญาจ้าง ถ้าไม่มี price review"
```

## Electrical Package Gates

```yaml
electrical_package:
  review_ready:
    required:
      - electrical_load_schedule
      - circuit_schedule
      - validation_results
      - missing_loads_resolved_or_marked
      - service_area_recorded
    forbidden:
      - ELEC_LOAD_MISSING_001 as blocker
      - ELEC_VD_001 error_unresolved
  final:
    required:
      - electrical_engineer_review_approved
      - source_refs_verified
```

## Plumbing/Sanitary Package Gates

```yaml
plumbing_sanitary_package:
  review_ready:
    required:
      - fixture_schedule
      - wet_area_list
      - fixture_count_confirmed
      - validation_results
    forbidden:
      - PLUMB_FIXTURE_COUNT_001 unresolved_for_review_ready
  final:
    required:
      - engineer_or_domain_review_approved
```
