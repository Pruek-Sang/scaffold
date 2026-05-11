# SCAFFOLD / House Builder Software — RAG Knowledge Base Handoff

> เอกสารนี้คือ Handoff สำหรับออกแบบ RAG Knowledge Base ของระบบ House Builder / AI+BIM / Construction Document Generator โดยเน้นความถูกต้อง ตรวจสอบย้อนกลับได้ และไม่ให้ LLM ทำหน้าที่แทน calculation engine หรือวิศวกรผู้รับผิดชอบ

---

## 0. Executive Summary

ระบบนี้ไม่ควรมอง RAG เป็น “ที่เก็บทุกอย่าง” แต่ควรมองเป็น **ชั้นความรู้ที่ช่วยอธิบาย อ้างอิง ให้เหตุผล และสร้าง handoff/documentation ที่คนอ่านเข้าใจ**

สถาปัตยกรรมที่ถูกต้องควรแยกหน้าที่ดังนี้:

```text
RAG Knowledge Base = ความรู้ / reference / explanation / rationale / glossary / review guidance
Structured DB       = project facts / user input / house model / material catalog / document state
Rule Engine         = deterministic validation / calculation / pass-fail / severity assignment
Document Engine     = generate BOQ / drawing notes / schedules / reports / handoff packages
LLM                 = explain / summarize / ask missing inputs / draft documents / retrieve relevant context
Human Reviewer      = engineer approval / legal responsibility / final sign-off
```

หลักสำคัญ:

1. **ห้ามให้ LLM คำนวณงานวิศวกรรมหลักเอง** เว้นแต่เป็นการอธิบายหรือช่วยตรวจรูปแบบเบื้องต้น
2. **ห้ามฝังมาตรฐานทั้งเล่มเข้า RAG แบบดิบ ๆ** ต้องใช้ curated excerpt, summary, clause reference และ metadata
3. **ทุก knowledge card ต้องมี source/version/review status**
4. **ทุก validation warning ต้อง map กลับไปยัง rule id / formula id / standard ref ได้**
5. **ทุก output document ต้องมี quality gate ก่อนออก final**
6. **ข้อมูลที่เกี่ยวกับบ้านแต่ละหลังต้องอยู่ใน DB/project state ไม่ใช่ RAG**
7. **RAG ใช้สำหรับคำอธิบาย ไม่ใช่ source of legal truth เดี่ยว ๆ**

---

## 1. Scope ของ RAG Knowledge Base

### 1.1 RAG มีไว้เพื่ออะไร

RAG ในระบบนี้ควรตอบคำถามประเภท:

- rule นี้ตรวจอะไร
- warning นี้เกิดจากอะไร
- formula นี้คืออะไร
- input นี้ต้องใช้ unit อะไร
- เอกสารนี้มีไว้ให้ใครใช้
- output นี้ยังขาดข้อมูลอะไร
- room type / fixture / material type นี้ควรใช้เมื่อไร
- term ไทย-อังกฤษนี้หมายถึงอะไร
- กรณี edge case แบบนี้ต้องอธิบายกับผู้ใช้อย่างไร
- ถ้าข้อมูลไม่ครบ ระบบควรถามเพิ่มหรือ mark เป็น provisional
- engineer ต้อง review จุดไหนก่อน approve

### 1.2 RAG ไม่ควรทำอะไร

RAG ไม่ควรทำหน้าที่ต่อไปนี้:

- เป็น calculation engine
- เป็น final code compliance engine
- เป็นแหล่งตัดสิน pass/fail หลัก
- เก็บราคาวัสดุสด ๆ ที่เปลี่ยนบ่อย
- เก็บ project state ของบ้านแต่ละหลัง
- เก็บแบบก่อสร้าง final โดยไม่มี version control
- เก็บมาตรฐานฉบับเต็มที่มีลิขสิทธิ์โดยไม่ได้รับอนุญาต
- ตอบว่า “ผ่านมาตรฐานแน่นอน” โดยไม่มี human review

---

## 2. Knowledge Categories ที่ควรอยู่ใน RAG

### 2.1 Standards Curated Excerpts

ใช้เก็บข้อความสรุป/ตีความ/อ้างอิงของมาตรฐานที่ผ่านการ curated แล้ว

เหมาะสำหรับ:

- ข้อกำหนดเรื่องโหลด
- ข้อกำหนดระยะติดตั้ง
- voltage drop rule reference
- sanitary design reference
- fire/life safety reference
- BIM/information management reference
- local regulation reference

ห้ามทำ:

- dump PDF ทั้งเล่ม
- ให้ LLM ตัดสินจาก excerpt ที่ไม่มี version
- ใส่ตัวเลข limit โดยไม่มี clause reference และ reviewer

ควรมี metadata ขั้นต่ำ:

```yaml
id: std_elec_th_curated_001
category: standards_excerpt
discipline: electrical
jurisdiction: TH
standard_family: EIT / MEA / PEA / DPT / ISO / IEC / local_code
standard_title: "ชื่อมาตรฐานหรือแหล่งอ้างอิง"
version_year: "YYYY or unknown"
clause_ref: "section/table/page/reference"
content_type: curated_summary
content: "สรุปข้อกำหนดที่ใช้จริงแบบไม่ละเมิดลิขสิทธิ์"
allowed_use: explanation_only | validation_reference | document_note
review_status: draft | verified | engineer_reviewed | deprecated
reviewed_by: engineer_or_domain_expert
last_reviewed_at: YYYY-MM-DD
source_confidence: low | medium | high
```

### 2.2 Validation Rule Explanation Cards

ใช้สำหรับอธิบาย rule ที่ rule engine ตรวจเจอ

ตัวอย่าง:

```yaml
id: val_elec_voltage_drop_explain_001
category: validation_explanation
discipline: electrical
rule_id: ELEC_VD_001
title: "Voltage Drop Check"
what_it_checks: "ตรวจแรงดันตกคร่อมของวงจรตามความยาวสาย กระแสโหลด และชนิดตัวนำ"
why_it_matters: "แรงดันตกสูงเกินไปอาจทำให้อุปกรณ์ทำงานผิดปกติ เกิดความร้อน หรือทำให้ระบบไม่มีประสิทธิภาพ"
inputs_required:
  - circuit_length_m
  - load_current_a
  - conductor_material
  - cable_size
  - phase_type
outputs:
  - pass
  - warning
  - fail
  - needs_review
severity_mapping:
  info: "ข้อมูลประกอบ"
  warning: "ใกล้ขอบเขตหรือข้อมูลไม่มั่นใจ"
  error: "คำนวณไม่ได้หรือไม่ผ่าน rule"
  blocker: "ห้ามออก final document"
related_formula_ids:
  - FORM_ELEC_VD_001
related_standard_refs:
  - std_elec_th_curated_xxx
human_review_required: true
```

หลักการ:

- rule explanation ไม่ใช่ rule execution
- pass/fail ต้องมาจาก rule engine
- LLM ใช้ card เพื่ออธิบายผลลัพธ์ให้มนุษย์เข้าใจ

### 2.3 Formula Reference Cards

ใช้เก็บคำอธิบายสูตร ตัวแปร unit และข้อจำกัด

ตัวอย่าง:

```yaml
id: formula_elec_voltage_drop_001
category: formula_reference
discipline: electrical
title: "Voltage Drop Formula Reference"
formula_family: voltage_drop
summary: "สูตรประเมินแรงดันตกในวงจรไฟฟ้า"
variables:
  load_current:
    symbol: I
    unit: A
    description: "กระแสโหลดของวงจร"
  length:
    symbol: L
    unit: m
    description: "ระยะทางเดินสาย"
  voltage_drop:
    symbol: VD
    unit: V or percent
    description: "แรงดันตก"
used_by_rules:
  - ELEC_VD_001
limitations:
  - "ต้องใช้ค่าความต้านทาน/impedance ที่ถูกต้องตามชนิดสายและวิธีติดตั้ง"
  - "ไม่ใช้แทนการออกแบบโดยวิศวกร"
calculation_owner: deterministic_engine
llm_allowed_actions:
  - explain_formula
  - explain_variables
  - explain_missing_inputs
llm_forbidden_actions:
  - final_certification
  - unverified_numeric_limit_claim
```

### 2.4 Type Catalog Descriptions

ใช้เก็บคำอธิบายชนิดวัสดุ fixture archetype room type และ building component

ตัวอย่างหมวด:

- room type: bedroom, bathroom, kitchen, living room, electrical room, pump room
- fixture type: toilet, basin, shower, floor drain, sink, washing machine outlet
- electrical type: lighting point, receptacle, dedicated appliance, DB, sub-board
- plumbing type: cold water pipe, wastewater pipe, vent pipe, floor drain, grease trap
- structural/civil type: slab, beam, column, stair, foundation placeholder
- solar type: PV panel, inverter, battery, combiner box, protection device

Card ตัวอย่าง:

```yaml
id: type_room_bathroom_001
category: type_catalog
discipline: architectural_plumbing_electrical
type_key: bathroom
thai_name: "ห้องน้ำ"
english_name: "Bathroom"
typical_components:
  - toilet
  - basin
  - shower
  - floor_drain
  - lighting_point
  - exhaust_fan_optional
design_notes:
  - "ควรแยก fixture count ชัดเจน เพราะมีผลต่อ plumbing load และเอกสารสุขาภิบาล"
  - "ควรมีข้อมูลตำแหน่ง floor drain และ slope direction ถ้าจะออกแบบเอกสารละเอียด"
missing_input_questions:
  - "มีสุขภัณฑ์อะไรบ้าง"
  - "มีเครื่องทำน้ำอุ่นหรือไม่"
  - "ตำแหน่งท่อทิ้งออกทางไหน"
validation_links:
  - VAL_PLUMB_FIXTURE_COUNT_001
  - VAL_ELEC_WET_AREA_001
```

### 2.5 Document Catalog / Output Meaning

ใช้เก็บคำอธิบายว่าเอกสารแต่ละชนิดคืออะไร ใครใช้ และต้องใช้ input อะไร

เอกสารที่ควรมีใน catalog:

- Project Brief
- Room Schedule
- Door/Window Schedule
- Electrical Load Schedule
- Circuit Schedule
- Single Line Diagram Draft
- Lighting Layout Notes
- Plumbing Fixture Schedule
- Sanitary Pipe Schedule
- Water Supply Notes
- BOQ Draft
- Material Takeoff
- Solar Preliminary Sizing Report
- BIM Object Schedule
- Engineer Review Checklist
- Handoff Package
- Revision / Change Log
- Missing Input Report
- Risk & Assumption Report

Card ตัวอย่าง:

```yaml
id: doc_electrical_load_schedule_001
category: document_catalog
document_type: electrical_load_schedule
title: "Electrical Load Schedule"
primary_users:
  - electrical_engineer
  - contractor
  - project_owner
purpose: "สรุปโหลดไฟฟ้าตามห้อง/วงจรเพื่อใช้ตรวจสอบและจัดกลุ่มวงจร"
required_inputs:
  - room_list
  - appliance_list
  - fixture_count
  - voltage_profile
  - circuit_grouping
  - demand_factor_policy
optional_inputs:
  - appliance_brand_model
  - future_expansion_factor
quality_gates:
  - all_rooms_have_load_profile
  - unknown_appliances_marked
  - high_load_appliances_separated
  - engineer_review_required
output_statuses:
  draft: "ข้อมูลยังไม่ครบ"
  provisional: "คำนวณเบื้องต้นได้แต่ต้อง review"
  review_ready: "ข้อมูลหลักครบและรอวิศวกรตรวจ"
  approved: "ผ่านการตรวจจากผู้รับผิดชอบ"
```

### 2.6 Engineer Review Guidance

ใช้เก็บ checklist และ criteria สำหรับการตรวจ

ควรแยกตาม discipline:

- architectural review
- electrical review
- plumbing/sanitary review
- solar review
- structural placeholder review
- BIM/data review
- document package review

Card ตัวอย่าง:

```yaml
id: review_electrical_package_001
category: engineer_review_guidance
discipline: electrical
title: "Electrical Package Review Checklist"
checklist:
  - "ตรวจว่า voltage/profile/service type ถูกต้อง"
  - "ตรวจว่ารายการโหลดหลักครบ"
  - "ตรวจว่ามี dedicated circuit สำหรับโหลดสำคัญ"
  - "ตรวจว่า cable/breaker sizing มาจาก rule engine ไม่ใช่ LLM"
  - "ตรวจ warning ที่ severity = warning/error/blocker"
  - "ตรวจ assumption report ก่อน approve"
approval_criteria:
  - "ไม่มี blocker"
  - "error ถูกแก้หรือมี engineer override พร้อมเหตุผล"
  - "document version ถูกต้อง"
  - "มี source/reference สำหรับ rule สำคัญ"
```

### 2.7 Glossary ไทย-อังกฤษ

ควรมีมาก เพราะระบบนี้มีทั้ง user non-engineer, engineer, AI agent และเอกสาร export

ตัวอย่าง field:

```yaml
id: glossary_voltage_drop_001
category: glossary
term_th: "แรงดันตก"
term_en: "Voltage Drop"
discipline: electrical
simple_explanation: "แรงดันไฟฟ้าที่ลดลงระหว่างต้นทางถึงปลายทางของวงจร"
technical_explanation: "ค่าความต่างศักย์ที่สูญเสียไปตาม impedance ของสายและโหลด"
related_terms:
  - conductor_resistance
  - load_current
  - circuit_length
common_misuse:
  - "ไม่ใช่ไฟตกจากการไฟฟ้าเสมอไป อาจเกิดจากขนาดสาย/ระยะ/โหลดในวงจร"
```

### 2.8 Known Edge-case Explanations

ใช้เก็บเคสที่ระบบเตือนบ่อยหรือผู้ใช้สับสนบ่อย

ตัวอย่าง edge cases:

- ทำไมระบบแนะนำเพิ่มขนาดสายไฟ
- ทำไมวงจรนี้ต้องแยก dedicated circuit
- ทำไมเอกสารกลายเป็น stale หลังแก้ room layout
- ทำไม BOQ เปลี่ยนหลังเปลี่ยนชนิดวัสดุ
- ทำไมระบบถาม fixture count เพิ่ม
- ทำไมใช้ default profile แล้ว status เป็น provisional
- ทำไม solar sizing ยังไม่ final ถ้าไม่มี load profile รายวัน
- ทำไม exported drawing ยังต้อง engineer review

Card ตัวอย่าง:

```yaml
id: edge_doc_stale_after_room_change_001
category: edge_case_explanation
discipline: document_system
title: "Document becomes stale after room layout change"
trigger_conditions:
  - room_geometry_changed
  - fixture_count_changed
  - electrical_point_changed
explanation: "เมื่อข้อมูลต้นทางเปลี่ยน เอกสารที่เคย generate แล้วอาจไม่ตรงกับข้อมูลล่าสุด จึงต้อง mark เป็น stale และ regenerate หรือ review ใหม่"
user_facing_message: "เอกสารนี้อาจไม่ตรงกับข้อมูลล่าสุด เพราะมีการแก้ไขห้อง/fixture/วงจรหลังจากสร้างเอกสาร"
recommended_action: "กด regenerate document และตรวจ warning ใหม่"
related_quality_gates:
  - doc_source_version_match
```

---

## 3. Knowledge Categories ที่ควรเพิ่มจากลิสต์เดิม

### 3.1 Source Metadata / Version Cards

จำเป็นมากสำหรับความน่าเชื่อถือ

```yaml
id: source_eit_tec_2021_001
category: source_metadata
source_family: EIT Thai Electrical Code
source_title: "มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย พ.ศ. 2564"
jurisdiction: TH
publisher: "วิศวกรรมสถานแห่งประเทศไทยฯ"
version_year: 2564
source_access: purchased_book | official_pdf | official_toc | public_guideline | internal_summary
copyright_status: restricted | public | internal_license | unknown
allowed_ingestion:
  - curated_summary
  - clause_reference
  - engineer_note
forbidden_ingestion:
  - full_text_dump_without_license
review_status: needs_license_check
```

### 3.2 Assumption Policy Cards

ใช้กำกับว่าอะไร infer ได้ อะไรห้ามเดา

```yaml
id: policy_assumption_general_001
category: assumption_policy
title: "General Assumption Policy"
allowed_assumptions:
  - field: room_function
    rule: "infer from explicit room name if confidence >= threshold"
    output_mark: inferred
  - field: default_unit
    rule: "use system unit profile if project configured"
    output_mark: defaulted
forbidden_assumptions:
  - structural_member_size
  - final_load_capacity
  - final_legal_compliance
  - exact_fixture_count_when_not_provided
requires_user_question:
  - number_of_floors
  - room_count
  - wet_area_fixture_count
  - electrical_service_type
  - solar_backup_requirement
requires_engineer_review:
  - structural_design
  - final electrical sizing approval
  - final sanitary design approval
```

### 3.3 Severity Policy Cards

```yaml
id: policy_severity_001
category: severity_policy
levels:
  info:
    meaning: "ข้อมูลประกอบหรือคำแนะนำ"
    can_generate_draft: true
    can_generate_final: true
  warning:
    meaning: "อาจมีความเสี่ยงหรือข้อมูลไม่มั่นใจ"
    can_generate_draft: true
    can_generate_final: false
  error:
    meaning: "ข้อมูลผิด/คำนวณไม่ได้/ไม่ผ่าน rule"
    can_generate_draft: false
    can_generate_final: false
  blocker:
    meaning: "ห้ามออกเอกสาร final"
    can_generate_draft: false
    can_generate_final: false
  engineer_review:
    meaning: "ต้องให้ผู้เชี่ยวชาญอนุมัติ"
    can_generate_draft: true
    can_generate_final: false_until_approved
```

### 3.4 Rule-to-Code Mapping Cards

```yaml
id: map_rule_elec_vd_001
category: rule_to_code_mapping
rule_id: ELEC_VD_001
rule_name: Voltage Drop Validation
implemented_in: electrical_validation_engine
code_owner: backend/rules/electrical/voltage_drop.ts
calculation_owner: deterministic_engine
explanation_card_id: val_elec_voltage_drop_explain_001
formula_card_id: formula_elec_voltage_drop_001
standard_refs:
  - std_elec_th_curated_xxx
inputs:
  - circuit.length_m
  - circuit.load_current_a
  - cable.size
  - cable.material
  - project.voltage_profile
outputs:
  - result.status
  - result.severity
  - result.message_key
  - result.numeric_evidence
llm_allowed_use:
  - explain_result
  - ask_missing_inputs
  - summarize_for_handoff
llm_forbidden_use:
  - override_result
  - fabricate_pass_fail
```

### 3.5 Quality Gate Cards

```yaml
id: qg_document_electrical_package_001
category: quality_gate
document_type: electrical_package
gates:
  - id: qg_no_blockers
    description: "ไม่มี validation severity = blocker"
    required_for: final
  - id: qg_source_version_match
    description: "document generated from latest project model version"
    required_for: review_ready
  - id: qg_engineer_review
    description: "ผ่าน engineer review"
    required_for: final
  - id: qg_assumptions_resolved
    description: "assumption สำคัญถูกยืนยันหรือถูก mark ชัดเจน"
    required_for: review_ready
```

### 3.6 Conflict Resolution Policy Cards

```yaml
id: policy_conflict_resolution_001
category: conflict_resolution_policy
priority_order:
  - local_law_and_regulation
  - utility_provider_requirement
  - professional_engineering_standard
  - manufacturer_specification
  - internal_best_practice
  - project_preference
  - ai_suggestion
rules:
  - "ถ้า local regulation ขัดกับ internal best practice ให้ยึด local regulation"
  - "ถ้า manufacturer specification เข้มกว่า generic recommendation ให้ flag ให้ engineer review"
  - "AI suggestion ไม่มีสิทธิ์ override standard/rule engine"
```

### 3.7 Human Review Boundary Cards

```yaml
id: policy_human_review_boundary_001
category: human_review_boundary
ai_can:
  - draft_design_notes
  - explain_validation_results
  - identify_missing_inputs
  - summarize standards references
  - generate preliminary document packages
ai_cannot:
  - certify code compliance
  - sign engineering documents
  - guarantee structural safety
  - replace licensed engineer review
  - use unverified standards as final basis
must_escalate_to_engineer:
  - structural design
  - final electrical approval
  - final sanitary approval
  - fire/life safety issue
  - conflicting standards
  - user requests final certification
```

### 3.8 Jurisdiction Profile Cards

```yaml
id: jurisdiction_th_residential_001
category: jurisdiction_profile
country: TH
project_type: residential_low_rise
applicable_source_families:
  - building_control_law
  - DPT standards
  - EIT electrical standard
  - MEA_or_PEA_requirements_by_service_area
  - local_authority_requirements
notes:
  - "ต้องเลือกพื้นที่บริการไฟฟ้า เช่น MEA หรือ PEA ก่อนใช้ข้อกำหนดบางประเภท"
  - "กฎหมายท้องถิ่นและข้อกำหนดเขตพื้นที่อาจมีผลต่อเอกสารจริง"
review_status: needs_local_expert_review
```

---

## 4. Chunking Strategy

### 4.1 หลักการ chunk

เพราะเอกสารจะถูก chunk อยู่แล้ว แต่ chunk ที่ดีต้องมี **semantic boundary** ไม่ใช่ตัดทุก N tokens อย่างเดียว

หลักการ:

1. หนึ่ง chunk ควรตอบคำถามหนึ่งกลุ่ม
2. chunk ต้องมี title ชัดเจน
3. chunk ต้องมี metadata ที่ใช้ filter ได้
4. chunk ต้องไม่รวมหลาย discipline มั่วกัน
5. chunk ต้องมี version และ review status
6. chunk ต้องระบุว่าใช้เพื่อ explain / validate reference / document generation / glossary
7. chunk ต้องมี related ids เพื่อเชื่อมกับ rule/formula/document

### 4.2 Chunk Types

```text
standard_excerpt_chunk
rule_explanation_chunk
formula_reference_chunk
type_catalog_chunk
document_catalog_chunk
review_guidance_chunk
glossary_chunk
edge_case_chunk
policy_chunk
quality_gate_chunk
```

### 4.3 Recommended Chunk Size

แนวทางเริ่มต้น:

```yaml
standard_excerpt: 300-700 tokens
rule_explanation: 250-600 tokens
formula_reference: 250-700 tokens
type_catalog: 200-500 tokens
document_catalog: 300-700 tokens
review_guidance: 300-900 tokens
glossary: 80-250 tokens
edge_case: 250-600 tokens
policy: 300-900 tokens
```

หมายเหตุ:

- glossary ควร chunk เล็กและค้นง่าย
- standards excerpt ไม่ควรยาวเกินไป เพราะ retrieve ผิดง่าย
- review checklist ยาวได้มากกว่า เพราะต้องใช้ context ต่อเนื่อง
- ถ้า chunk มี table สำคัญ ต้องเก็บ table เป็น structured JSON เพิ่มด้วย ไม่ใช่ text อย่างเดียว

### 4.4 Metadata Required for Every Chunk

```json
{
  "id": "string",
  "category": "standard_excerpt | rule_explanation | formula_reference | ...",
  "discipline": "architectural | electrical | plumbing | sanitary | structural | solar | bim | document | general",
  "jurisdiction": "TH | global | project_specific",
  "project_type": "residential | low_rise | unknown",
  "title": "string",
  "summary": "string",
  "tags": ["string"],
  "source_family": "string",
  "source_ref": "string",
  "version": "string",
  "review_status": "draft | verified | engineer_reviewed | deprecated",
  "confidence_level": "low | medium | high",
  "allowed_use": ["explain", "retrieve", "draft_document", "validation_reference"],
  "forbidden_use": ["final_certification", "numeric_limit_without_review"],
  "related_rule_ids": ["string"],
  "related_formula_ids": ["string"],
  "related_document_types": ["string"],
  "created_at": "YYYY-MM-DD",
  "updated_at": "YYYY-MM-DD"
}
```

---

## 5. Retrieval Design

### 5.1 Retrieval Flow

```text
User / System Event
↓
Intent Classifier
↓
Discipline Filter
↓
Jurisdiction Filter
↓
Category Filter
↓
Hybrid Search: keyword + vector
↓
Rerank
↓
Policy Check
↓
Context Pack Builder
↓
LLM Response / Document Draft / Explanation
```

### 5.2 Intent Categories

```text
explain_validation_result
ask_missing_inputs
explain_formula
retrieve_standard_reference
generate_document_section
build_engineer_checklist
explain_type_catalog
translate_glossary_term
explain_edge_case
summarize_handoff
```

### 5.3 Retrieval Filters

ต้อง filter ก่อน retrieve เสมอถ้า context ชัดเจน:

```json
{
  "discipline": "electrical",
  "jurisdiction": "TH",
  "category": ["validation_explanation", "formula_reference", "standards_excerpt"],
  "review_status": ["verified", "engineer_reviewed"],
  "related_rule_ids": ["ELEC_VD_001"]
}
```

### 5.4 Context Pack Format

ก่อนส่งเข้า LLM ควรรวบรวมเป็น context pack:

```json
{
  "task": "explain_validation_result",
  "project_context": {
    "project_id": "...",
    "discipline": "electrical",
    "jurisdiction": "TH",
    "document_status": "draft"
  },
  "validation_result": {
    "rule_id": "ELEC_VD_001",
    "severity": "warning",
    "engine_result": "computed_by_rule_engine",
    "numeric_evidence": "provided_by_engine"
  },
  "retrieved_cards": [
    {
      "id": "val_elec_voltage_drop_explain_001",
      "category": "validation_explanation",
      "review_status": "engineer_reviewed"
    },
    {
      "id": "formula_elec_voltage_drop_001",
      "category": "formula_reference",
      "review_status": "verified"
    }
  ],
  "response_constraints": {
    "do_not_claim_final_compliance": true,
    "cite_rule_ids": true,
    "ask_for_missing_inputs_if_needed": true
  }
}
```

---

## 6. Data Architecture

### 6.1 Minimal Tables

```sql
CREATE TABLE rag_knowledge_cards (
  id TEXT PRIMARY KEY,
  category TEXT NOT NULL,
  discipline TEXT NOT NULL,
  jurisdiction TEXT,
  project_type TEXT,
  title TEXT NOT NULL,
  summary TEXT,
  content TEXT NOT NULL,
  tags TEXT[] DEFAULT '{}',
  source_family TEXT,
  source_ref TEXT,
  source_version TEXT,
  clause_ref TEXT,
  review_status TEXT NOT NULL DEFAULT 'draft',
  confidence_level TEXT NOT NULL DEFAULT 'medium',
  allowed_use TEXT[] DEFAULT '{}',
  forbidden_use TEXT[] DEFAULT '{}',
  related_rule_ids TEXT[] DEFAULT '{}',
  related_formula_ids TEXT[] DEFAULT '{}',
  related_document_types TEXT[] DEFAULT '{}',
  metadata JSONB DEFAULT '{}',
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);
```

ถ้าใช้ PostgreSQL + pgvector:

```sql
ALTER TABLE rag_knowledge_cards
ADD COLUMN embedding vector(1536);

CREATE INDEX idx_rag_category ON rag_knowledge_cards(category);
CREATE INDEX idx_rag_discipline ON rag_knowledge_cards(discipline);
CREATE INDEX idx_rag_jurisdiction ON rag_knowledge_cards(jurisdiction);
CREATE INDEX idx_rag_review_status ON rag_knowledge_cards(review_status);
CREATE INDEX idx_rag_related_rules ON rag_knowledge_cards USING GIN(related_rule_ids);
CREATE INDEX idx_rag_tags ON rag_knowledge_cards USING GIN(tags);
```

### 6.2 Stronger Production Schema

สำหรับ production แนะนำแยก source และ version ออกมา:

```sql
CREATE TABLE knowledge_sources (
  id TEXT PRIMARY KEY,
  source_family TEXT NOT NULL,
  source_title TEXT NOT NULL,
  publisher TEXT,
  jurisdiction TEXT,
  version_label TEXT,
  effective_date DATE,
  copyright_status TEXT,
  access_type TEXT,
  official_url TEXT,
  notes TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE rag_knowledge_cards (
  id TEXT PRIMARY KEY,
  source_id TEXT REFERENCES knowledge_sources(id),
  category TEXT NOT NULL,
  discipline TEXT NOT NULL,
  jurisdiction TEXT,
  title TEXT NOT NULL,
  summary TEXT,
  content TEXT NOT NULL,
  tags TEXT[] DEFAULT '{}',
  review_status TEXT NOT NULL DEFAULT 'draft',
  confidence_level TEXT NOT NULL DEFAULT 'medium',
  metadata JSONB DEFAULT '{}',
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE rag_card_relations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  from_card_id TEXT REFERENCES rag_knowledge_cards(id),
  to_card_id TEXT REFERENCES rag_knowledge_cards(id),
  relation_type TEXT NOT NULL
);

CREATE TABLE rag_card_reviews (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  card_id TEXT REFERENCES rag_knowledge_cards(id),
  reviewer_role TEXT NOT NULL,
  reviewer_name TEXT,
  status TEXT NOT NULL,
  notes TEXT,
  reviewed_at TIMESTAMPTZ DEFAULT now()
);
```

### 6.3 Do Not Mix These Into RAG

ควรอยู่ใน structured DB:

```text
projects
project_versions
rooms
room_geometries
fixtures
electrical_points
circuits
loads
materials
prices
documents
document_versions
validation_results
engineer_reviews
user_inputs
assumptions
```

---

## 7. Ingestion Pipeline

### 7.1 Pipeline Overview

```text
Source Document / Expert Note
↓
License & Source Check
↓
Extract relevant section
↓
Curate / summarize / rewrite into card
↓
Add metadata
↓
Attach rule/formula/document ids
↓
Human/domain review
↓
Generate embedding
↓
Index
↓
Run retrieval tests
↓
Mark verified / engineer_reviewed
```

### 7.2 Ingestion Status

```text
draft              = ยังไม่ควรใช้ตอบผู้ใช้จริง
needs_source_check = ต้องตรวจแหล่งที่มา
needs_engineer     = ต้องให้ผู้เชี่ยวชาญตรวจ
verified           = ตรวจแหล่งที่มาแล้ว
engineer_reviewed  = ผู้เชี่ยวชาญตรวจแล้ว
deprecated         = เลิกใช้แล้ว
```

### 7.3 Rejection Criteria

ไม่ควร ingest ถ้า:

- ไม่รู้แหล่งที่มา
- ไม่รู้ version
- เป็น PDF/หนังสือลิขสิทธิ์ที่ไม่มีสิทธิ์ใช้เต็มฉบับ
- มีตัวเลขมาตรฐานแต่ไม่มี clause/source
- เป็น blog ที่ไม่ใช่ official/reference source แล้วนำมาใช้เป็นมาตรฐาน
- ขัดกับ policy/human review boundary
- เป็น project-specific data ที่ควรอยู่ DB

---

## 8. RAG Safety Rules

### 8.1 LLM Response Rules

LLM ต้องทำตามนี้:

```text
1. ถ้าข้อมูลมาจาก rule engine ให้บอกว่าเป็นผลจาก rule engine
2. ถ้าข้อมูลมาจาก RAG ให้บอกว่าเป็น reference/explanation
3. ถ้าไม่มี source ที่ verified ห้ามฟันธงว่าเป็นมาตรฐานล่าสุด
4. ห้าม claim final compliance ถ้าไม่มี engineer approval
5. ถ้าข้อมูล input ไม่ครบ ให้ถามเพิ่มหรือ mark provisional
6. ถ้า conflict ให้ใช้ conflict resolution policy
7. ถ้าเป็นงานโครงสร้าง/ความปลอดภัยสูง ให้ escalate engineer review
```

### 8.2 Forbidden Claims

ห้ามตอบแบบนี้:

```text
"ผ่านมาตรฐานแน่นอน"
"ใช้ขนาดนี้ได้เลยไม่ต้องตรวจ"
"ไม่ต้องให้วิศวกรดู"
"ตามกฎหมายไทยต้องเป็นเลขนี้แน่นอน" โดยไม่มี source/version
"ผมคำนวณให้แล้ว" ถ้าค่าไม่ได้มาจาก calculation engine
```

### 8.3 Allowed Claims

ตอบได้แบบนี้:

```text
"จาก rule engine ผลเป็น warning เพราะ..."
"จาก knowledge card นี้ สูตรใช้ตัวแปร..."
"ข้อมูลนี้เป็น preliminary และต้อง engineer review ก่อน final"
"ยังขาด input ต่อไปนี้ก่อนสร้างเอกสาร review-ready"
"ควรตรวจแหล่งมาตรฐานฉบับล่าสุดก่อนออกเอกสารจริง"
```

---

## 9. Integration with Rule Engine

### 9.1 Rule Engine Output Contract

Rule engine ควรส่งผลแบบ structured:

```json
{
  "rule_id": "ELEC_VD_001",
  "discipline": "electrical",
  "status": "warning",
  "severity": "warning",
  "message_key": "voltage_drop_near_limit",
  "numeric_evidence": {
    "computed_voltage_drop_percent": 0,
    "limit_source": "standard_profile_or_engine_config",
    "inputs_used": {
      "length_m": 0,
      "load_current_a": 0,
      "cable_size": "unknown"
    }
  },
  "missing_inputs": [],
  "related_formula_ids": ["FORM_ELEC_VD_001"],
  "related_knowledge_card_ids": ["val_elec_voltage_drop_explain_001"],
  "requires_engineer_review": true
}
```

หมายเหตุ: ตัวเลขจริงใน numeric_evidence ต้องมาจาก engine ไม่ใช่ LLM

### 9.2 LLM Explanation Contract

LLM รับ rule result แล้ว retrieve card เพื่ออธิบาย:

```json
{
  "summary": "ระบบเตือนเพราะวงจรนี้มีความเสี่ยงด้านแรงดันตกตาม rule ELEC_VD_001",
  "why": "ระยะสาย/โหลด/ขนาดสายสัมพันธ์กับแรงดันตก",
  "what_to_check": [
    "ตรวจระยะสายจริง",
    "ตรวจกระแสโหลด",
    "ตรวจชนิดสายและวิธีเดินสาย",
    "ให้วิศวกร review ก่อนออก final"
  ],
  "status": "provisional"
}
```

---

## 10. Output Document Quality System

### 10.1 Document Status

```text
draft         = สร้างเพื่ออ่านแนวทาง ข้อมูลยังไม่ครบ
provisional   = คำนวณเบื้องต้นได้ แต่มี assumptions/warnings
review_ready  = ข้อมูลหลักครบ พร้อมให้ engineer ตรวจ
approved      = ผ่าน reviewer ตาม policy
stale         = เอกสารไม่ตรงกับ project model version ล่าสุด
rejected      = reviewer ไม่อนุมัติ
```

### 10.2 Document Generation Guard

ก่อน generate document ต้องตรวจ:

```text
- source project version
- required inputs
- validation severity
- assumptions
- stale documents
- applicable jurisdiction
- review requirements
```

### 10.3 Document Output Header

เอกสารทุกชุดควรมี header:

```text
Document Type:
Project ID:
Project Version:
Generated At:
Generated By:
Status:
Applicable Discipline:
Jurisdiction Profile:
Input Completeness:
Validation Summary:
Assumption Summary:
Human Review Required:
```

---

## 11. Evaluation & Accuracy Testing

### 11.1 Retrieval Golden Tests

ควรมี test case สำหรับ retrieval:

```yaml
- id: test_retrieve_voltage_drop_warning
  query: "ทำไมระบบแนะนำเพิ่มขนาดสายไฟ"
  expected_cards:
    - val_elec_voltage_drop_explain_001
    - formula_elec_voltage_drop_001
    - edge_cable_upsizing_001
  forbidden_cards:
    - unrelated_plumbing_card

- id: test_retrieve_document_stale
  query: "ทำไมเอกสาร stale หลังแก้ห้อง"
  expected_cards:
    - edge_doc_stale_after_room_change_001
    - qg_document_version_match_001
```

### 11.2 Answer Accuracy Tests

ตรวจว่า LLM:

- ไม่ invent standard ref
- ไม่ claim final compliance
- ใช้ rule_id ถูก
- อธิบาย severity ถูก
- ถาม missing input เมื่อจำเป็น
- ไม่ใช้ RAG แทน engine
- ไม่ใช้ deprecated card
- ไม่เอา card ข้าม jurisdiction มาตอบแบบไม่เตือน

### 11.3 Regression Tests

เมื่อ update card หรือ source:

```text
1. re-embed changed cards
2. run retrieval golden tests
3. run answer safety tests
4. run document generation snapshot tests
5. review changed outputs
```

---

## 12. MVP Implementation Plan

### Phase 1 — Useful RAG Immediately

ทำก่อน:

```text
1. Glossary ไทย-อังกฤษ
2. Document Catalog
3. Validation Rule Explanation Cards
4. Formula Reference Cards
5. Known Edge-case Explanations
```

เหตุผล:

- ทำให้ AI อธิบายระบบดีขึ้นทันที
- ลด hallucination เรื่องคำศัพท์และ warning
- ช่วย document generator สร้างเอกสารอ่านรู้เรื่อง
- ยังไม่ต้องเสี่ยงกับมาตรฐานลิขสิทธิ์จำนวนมาก

### Phase 2 — Trust Layer

```text
6. Standards Curated Excerpts
7. Engineer Review Guidance
8. Assumption Policies
9. Severity Policies
10. Quality Gates
```

เหตุผล:

- เริ่มทำให้ระบบเป็น engineering-grade
- ลด legal risk
- ทำให้ output มี status ชัด

### Phase 3 — Production Grade

```text
11. Rule-to-Code Mapping
12. Conflict Resolution Policies
13. Human Review Boundary
14. Jurisdiction Profiles
15. Source Metadata + Review Workflow
```

เหตุผล:

- รองรับ audit
- รองรับหลายมาตรฐาน/หลายพื้นที่
- ทำให้ระบบขยายและ maintain ได้จริง

---

## 13. Seed Card Set for MVP

### 13.1 Glossary Seed

ควร seed อย่างน้อย:

```text
voltage drop / แรงดันตก
load / โหลด
circuit / วงจร
breaker / เซอร์กิตเบรกเกอร์
conductor / ตัวนำ
fixture / สุขภัณฑ์หรืออุปกรณ์ติดตั้ง
floor drain / ตะแกรงระบายน้ำพื้น
vent pipe / ท่ออากาศ
sanitary pipe / ท่อสุขาภิบาล
water supply pipe / ท่อน้ำดี
BOQ / Bill of Quantities
material takeoff / ถอดปริมาณวัสดุ
BIM object / วัตถุ BIM
IFC / Industry Foundation Classes
LOD / Level of Development or Level of Detail
single line diagram / แผนผังสายเดี่ยว
as-built / แบบตามสร้างจริง
revision / การแก้ไขแบบ
stale document / เอกสารที่ไม่ตรงกับข้อมูลล่าสุด
assumption / ข้อสมมติ
provisional / เบื้องต้น ยังไม่ final
```

### 13.2 Document Catalog Seed

```text
Project Brief
Room Schedule
Fixture Schedule
Electrical Load Schedule
Circuit Schedule
Plumbing Fixture Schedule
Sanitary Pipe Schedule
BOQ Draft
Material Takeoff
Solar Preliminary Sizing Report
Engineer Review Checklist
Missing Input Report
Assumption Report
Handoff Package
```

### 13.3 Edge Case Seed

```text
edge_doc_stale_after_room_change
edge_cable_size_increase_recommendation
edge_missing_fixture_count
edge_default_load_profile_used
edge_solar_sizing_not_final
edge_boq_changed_after_material_update
edge_room_type_inferred_low_confidence
edge_engineer_review_required_for_final
```

---

## 14. Example Knowledge Card Pack

### 14.1 Cable Upsizing Edge Case

```yaml
id: edge_cable_size_increase_recommendation_001
category: edge_case_explanation
discipline: electrical
title: "Why the system recommends increasing cable size"
summary: "อธิบายกรณีระบบแนะนำเพิ่มขนาดสาย"
trigger_conditions:
  - voltage_drop_warning
  - current_capacity_warning
  - long_circuit_length
  - high_load_current
explanation: |
  ระบบอาจแนะนำเพิ่มขนาดสายเมื่อ rule engine พบว่าวงจรมีความเสี่ยงจากโหลดสูง ระยะสายยาว หรือค่าที่คำนวณได้เข้าใกล้/เกินเงื่อนไขใน engineering profile ที่เลือกไว้
  คำแนะนำนี้เป็นผลจาก validation engine ไม่ใช่การเดาของ LLM
user_facing_message: |
  ระบบแนะนำตรวจสอบขนาดสาย เพราะวงจรนี้อาจมีความเสี่ยงด้านแรงดันตกหรือความสามารถในการรับกระแส ควรตรวจระยะสาย โหลดจริง วิธีเดินสาย และให้วิศวกร review ก่อนออกเอกสาร final
related_rule_ids:
  - ELEC_VD_001
  - ELEC_CABLE_CAPACITY_001
allowed_use:
  - explain_validation_result
  - ask_missing_inputs
forbidden_use:
  - final_certification
review_status: draft
```

### 14.2 Missing Fixture Count

```yaml
id: edge_missing_fixture_count_001
category: edge_case_explanation
discipline: plumbing
summary: "อธิบายว่าทำไมระบบต้องถามจำนวน fixture"
trigger_conditions:
  - bathroom_detected
  - fixture_count_missing
  - plumbing_document_requested
explanation: |
  fixture count มีผลต่อการจัดทำ fixture schedule, pipe sizing assumption, sanitary notes และ BOQ ดังนั้นระบบไม่ควรเดาจำนวน fixture ถ้าจะสร้างเอกสารเชิงวิศวกรรม
recommended_questions:
  - "ห้องน้ำนี้มีโถสุขภัณฑ์กี่ชุด"
  - "มีอ่างล้างหน้าหรือไม่"
  - "มี shower / bathtub / floor drain กี่จุด"
output_behavior:
  - "ถ้าไม่มีข้อมูล ให้ generate draft พร้อม missing input report"
  - "ห้าม mark เป็น review_ready"
review_status: draft
```

### 14.3 Stale Document

```yaml
id: edge_doc_stale_after_model_change_001
category: edge_case_explanation
discipline: document_system
summary: "เอกสาร stale เมื่อ project model เปลี่ยน"
trigger_conditions:
  - project_model_version_changed
  - generated_document_version_less_than_current
explanation: |
  เอกสารที่สร้างจากข้อมูลเวอร์ชันเก่าอาจไม่ตรงกับ layout, fixture, load, material หรือ validation result ล่าสุด จึงต้อง mark เป็น stale
system_action:
  - mark_document_stale
  - require_regeneration_or_review
  - show_diff_summary_if_available
review_status: draft
```

---

## 15. Prompt Policy for LLM

### 15.1 System Prompt Fragment

```text
You are an engineering document assistant for a house design software.
Use RAG only as explanatory/reference context.
Do not perform final engineering calculations unless values are provided by the deterministic rule engine.
Do not claim compliance with any law, standard, or code unless the result comes from verified rule output and required human review status allows it.
If information is missing, ask for it or mark the output as provisional.
Always distinguish between:
- project facts from DB
- computed results from rule engine
- reference explanations from RAG
- assumptions
- human review requirements
```

### 15.2 Response Policy

ทุกคำตอบควรแยก:

```text
1. What the system knows
2. What the rule engine computed
3. What RAG explains
4. What is missing
5. What user/engineer should do next
```

---

## 16. Correctness Review Notes

### 16.1 สิ่งที่ตรวจแล้วในระดับสถาปัตยกรรม

แนวทางแยก RAG / DB / Rule Engine / Human Review เป็นแนวทางที่มั่นคง เพราะลดความเสี่ยงหลักของ LLM ได้แก่:

- hallucination
- wrong retrieval
- outdated standards
- prompt injection
- data poisoning
- overclaiming compliance
- untraceable decisions
- mixing project state with knowledge base

### 16.2 สิ่งที่ยังต้องตรวจโดยผู้เชี่ยวชาญจริง

ยังต้องตรวจเพิ่มก่อน production:

```text
- exact Thai electrical standard clauses
- latest EIT/MEA/PEA applicable requirements
- DPT/building control requirements by building type/location
- sanitary pipe sizing rules
- structural design assumptions
- solar interconnection rules
- local authority permit requirements
- copyright/license for standard excerpts
```

### 16.3 Policy on Numeric Limits

เอกสารนี้ตั้งใจไม่ใส่ตัวเลข limit เช่น ระยะสูงสุด, load factor, voltage drop percentage, pipe slope, pipe size, fixture unit, clearance หรือ structural sizing แบบฟันธง เพราะตัวเลขเหล่านี้ต้องผูกกับ:

```text
- jurisdiction
- standard version
- building type
- service area
- method of installation
- material specification
- engineering judgment
- source clause
```

ถ้าจะใช้ตัวเลขจริง ต้องสร้าง card แบบ verified และมี reviewer

---

## 17. Final Recommended Architecture

```text
Frontend
  ├─ Project Wizard
  ├─ Room/Fixture/Electrical Input UI
  ├─ Validation Result UI
  ├─ Document Preview
  └─ Engineer Review Panel

Backend API
  ├─ Project Service
  ├─ House Model Service
  ├─ Validation Service
  ├─ Calculation Service
  ├─ RAG Retrieval Service
  ├─ Document Generation Service
  └─ Audit/Versioning Service

Data Layer
  ├─ PostgreSQL: project facts
  ├─ PostgreSQL/pgvector: RAG cards
  ├─ Object Storage: generated documents
  └─ Audit Logs

AI Layer
  ├─ Intent Classification
  ├─ Retrieval Query Builder
  ├─ Context Pack Builder
  ├─ Explanation Generator
  ├─ Handoff Generator
  └─ Safety Policy Checker

Human Layer
  ├─ Engineer Review
  ├─ Override with reason
  ├─ Approval Status
  └─ Final Responsibility
```

---

## 18. Implementation Checklist

### Backend

```text
[ ] Create rag_knowledge_cards table
[ ] Add pgvector embedding column
[ ] Add category/discipline/jurisdiction indexes
[ ] Add source metadata model
[ ] Add review status workflow
[ ] Add retrieval endpoint
[ ] Add context pack builder
[ ] Add rule result → RAG explanation mapping
[ ] Add document quality gate checks
[ ] Add stale document detection
[ ] Add audit logs
```

### Content

```text
[ ] Seed glossary
[ ] Seed document catalog
[ ] Seed validation explanations
[ ] Seed formula references
[ ] Seed edge case explanations
[ ] Seed severity policy
[ ] Seed assumption policy
[ ] Seed human review boundary
[ ] Seed quality gates
[ ] Add source metadata for standards
```

### QA

```text
[ ] Retrieval golden tests
[ ] Hallucination guard tests
[ ] Deprecated card exclusion tests
[ ] Wrong jurisdiction tests
[ ] Missing input response tests
[ ] Final compliance claim tests
[ ] Document stale tests
[ ] Rule-to-card mapping tests
```

---

## 19. Final Decision

ของที่ควรอยู่ใน RAG:

```text
- Standards curated excerpts
- Validation rule explanation cards
- Formula reference cards
- Type catalog descriptions
- Document catalog / output meaning
- Engineer review guidance
- Glossary ไทย-อังกฤษ
- Known edge-case explanations
- Source/version metadata
- Assumption policies
- Severity policies
- Rule-to-code mapping
- Quality gates
- Conflict resolution policies
- Human review boundaries
- Jurisdiction profiles
```

ของที่ไม่ควรอยู่ใน RAG:

```text
- full copyrighted standards
- deterministic calculation logic
- live material prices
- project-specific house facts
- final approval state
- raw document version state
- unverified numeric limits
```

คำตัดสินสุดท้าย:

> RAG ของระบบนี้ต้องเป็น “Engineering Explanation & Reference Layer” ไม่ใช่ “AI Brain ที่ตัดสินงานก่อสร้างเอง”

ถ้าออกแบบตามเอกสารนี้ ระบบจะมั่นคงกว่า ตรวจสอบได้กว่า และขยายไป production ได้จริงมากกว่าการยัดทุกอย่างเข้า vector DB แล้วหวังให้ LLM ตอบถูกเอง
