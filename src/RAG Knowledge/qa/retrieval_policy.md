# QA Retrieval Policy

> ไฟล์นี้ไม่ใช่ RAG content หลัก แต่ใช้กำกับ retrieval ให้ตอบถูกและไม่ดึง context ผิด

## General Retrieval Order

1. Identify intent
2. Identify discipline
3. Apply jurisdiction/profile filter
4. Retrieve catalog/source of truth first if mapping keys are needed
5. Retrieve explanation cards next
6. Retrieve policy cards for safety/status
7. Retrieve standard excerpts only if verified or clearly marked as placeholder
8. Build context pack with source labels

## Intent Routing

### intent = brief_mapping

Retrieve:
1. `10_design_profile_catalog.json`
2. `11_room_program_templates.json`
3. `12_site_constraint_catalog.json`
4. `14_output_intent_catalog.json`
5. `08_assumption_policy.md`

Must output:
- mapped catalog keys
- confidence
- unresolved fields
- confirmation question if needed

Forbidden:
- invent new profile key
- directly generate final BIM model without confirmation

### intent = explain_validation_result

Retrieve:
1. `05_validation_rule_explanations.md`
2. `06_rule_to_code_mapping.yaml`
3. `04_formula_reference_cards.md` if formula related
4. `07_severity_policy.md`
5. `17_known_edge_cases.md`
6. `03_standards_curated_excerpts.md` only if source needed

Must output:
- rule id
- severity
- what engine computed or what input is missing
- next action
- final status restriction

Forbidden:
- say passed final standard without reviewer/source
- compute engineering result inside LLM

### intent = generate_document_section

Retrieve:
1. `15_document_catalog.md`
2. `09_quality_gates.md`
3. `08_assumption_policy.md`
4. `14_output_intent_catalog.json`
5. Relevant validation explanations

Must output:
- document type
- status
- required inputs
- assumptions
- missing inputs
- review requirement

### intent = glossary_translation

Retrieve:
1. `16_glossary_th_en.md`
2. `13_type_catalog_descriptions.md` if term is type/component

Must output:
- Thai term
- English term
- discipline
- short explanation

### intent = engineer_review

Retrieve:
1. `18_engineer_review_and_conflict_policy.md`
2. `09_quality_gates.md`
3. `05_validation_rule_explanations.md`
4. `15_document_catalog.md`

Must output:
- review checklist
- blockers
- unresolved warnings
- source/rule ids
- approval criteria

### intent = standards_reference

Retrieve:
1. `01_source_registry.yaml`
2. `02_jurisdiction_profiles.yaml`
3. `03_standards_curated_excerpts.md`
4. `18_engineer_review_and_conflict_policy.md`

Must output:
- source id
- review status
- whether exact clause is verified
- if not verified, state that clearly

Forbidden:
- invent clause numbers
- use source marked needs_review as final basis

## Context Pack Required Fields

```json
{
  "intent": "string",
  "discipline": "string",
  "jurisdiction_id": "string|null",
  "retrieved_cards": [],
  "project_facts_from_db": {},
  "engine_results": {},
  "assumptions": [],
  "forbidden_claims": [],
  "response_requirements": []
}
```

## Reranking Rules

Boost:
- exact rule_id match
- exact catalog key match
- same discipline
- same jurisdiction
- review_status verified/engineer_reviewed

Demote:
- deprecated
- wrong jurisdiction
- unrelated discipline
- needs_review when verified alternative exists
- long generic text without source id
