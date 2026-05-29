# Phase 24 Batch E RCA Packet — CD 26603203087 NEEDS_EVIDENCE

## Current Context
- Repo: `D:\Linux_Work\SCAFFOLD`
- Branch/HEAD evidence: `git log -1 --oneline` -> `defb045 fix(phase-24): emit honest dxf source metadata`
- CD run: `26603203087`
- CD conclusion: `success`
- Post-deploy artifact downloaded: `scratch/phase24_run_26603203087/`
- Post-deploy verdict: `scratch/phase24_run_26603203087/verdict.json`
- Production URLs from CD log:
  - Frontend: `https://scaffold-web-portal-rc5mtgajza-as.a.run.app`
  - Gateway: `https://scaffold-gateway-rc5mtgajza-as.a.run.app`
  - RAG: `https://scaffold-rag-rc5mtgajza-as.a.run.app`

## Dirty Tree Summary
Working tree had pre-existing unrelated modifications/untracked files when this RCA began. Do not touch unrelated dirty files. Relevant investigation scope is limited to:
- `src/ai/nlp/conversation_state.py`
- `src/database/seeds/seed_e2e_test_accounts.py`
- targeted tests under `src/backend/tests/unit/` and `src/backend/tests/db/`
- evidence docs under `src/docs/PHASE_24_DEFECT_LOG.md` only if documenting findings

## Failing / Incomplete Evidence
`scratch/phase24_run_26603203087/verdict.json`:
```json
{
  "verdict": "NEEDS_EVIDENCE",
  "pass_count": 21,
  "fail_count": 0,
  "needs_evidence_count": 4,
  "needs_evidence_doc_codes": ["A6", "A7", "engineer.zip", "contractor.zip"]
}
```

`coverage-matrix.json` rows:
- `A6`: NEEDS_EVIDENCE — mapping keys `floor_thickness`, `wall_layers`, `wall_thickness` all empty.
- `A7`: NEEDS_EVIDENCE — mapping keys `roof_material`, `roof_slope`, `roof_type` all empty.
- `engineer.zip`: NEEDS_EVIDENCE — Engineer seed account login failed.
- `contractor.zip`: NEEDS_EVIDENCE — Contractor seed account login failed.

Direct evidence files:
- `PT-DOC-003_A6_proof_20260528T215241Z.json`: `source_data.wall_layers=null`, `wall_thickness=null`, `floor_thickness=null`.
- `PT-DOC-003_A7_proof_20260528T215242Z.json`: `source_data.roof_type=null`, `roof_slope=null`, `roof_material=null`.
- `run-context.json`: gateway `https://scaffold-gateway-rc5mtgajza-as.a.run.app`.
- `PT-CAD-QC-001_cad_quality_verdict_20260528T215246Z.json`: `verdict=PASS`; CAD quality is not the blocker.

## Contracts Read
- `AGENTS.md`
- `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-SPEC.md`
- `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-01-PLAN.md`
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/PHASE_24_DEFECT_LOG.md`

## Suspect Code Evidence

### A6/A7 source mapping path
- Live test extracts A6/A7 source data from `shared_pipeline["brief_resp"]["mapping"]` in `scratch/test_live_file_open_artifacts.py`.
- Brief API returns `mapping=state.merged_mapping` in `src/backend/app/api/brief.py`.
- NLP Tier 1 produces `mapping["roof"]` and `mapping["structure"]` in `src/ai/rag/brief_contract.py`:
  - `_parse_roof()` returns `roof_type`, `roof_slope`, `roof_material` when roof/solar is mentioned.
  - `_derive_structure()` returns `wall_layers`, `wall_thickness`, `floor_thickness`.
- Conversation state drops these sections: `src/ai/nlp/conversation_state.py` `_MERGE_SECTIONS = ["program", "site", "catalog", "engineering"]` and `_empty_mapping()` has no `roof`, `structure`, or `defaults` sections.

Hypothesis A: A6/A7 NEEDS_EVIDENCE is caused by conversation-state merge dropping product/source sections before API response and mapping_run persistence.

### Engineer/contractor package role path
- CD workflow step runs `python3 src/database/seeds/seed_e2e_test_accounts.py`.
- That script currently seeds only:
  - `e2e-live@scaffold-ci.example.com` / Project Owner
  - `e2e-isolation@scaffold-ci.example.com` / Project Owner
- Separate script `src/database/seeds/seed_engineer_user.py` seeds:
  - `e2e-engineer@scaffold-ci.example.com` / Design Engineer
  - `e2e-contractor@scaffold-ci.example.com` / Contractor
- But the CD step does not invoke `seed_engineer_user.py`; live test therefore cannot log in these accounts.

Hypothesis B: engineer.zip and contractor.zip NEEDS_EVIDENCE are caused by the CD-seeded account script not including the engineer/contractor package test accounts, even though the role/account seed helper exists separately.

## Proposed Minimal Fix
1. Product/source fix (A6/A7): preserve `roof`, `structure`, and `defaults` in `ConversationState` merge/serialization so live brief response includes source data already produced by NLP mapping.
2. Role seed fix (engineer/contractor): extend `seed_e2e_test_accounts.py` to seed engineer/contractor package accounts with their correct roles because this is the exact script invoked by CD. Do not edit workflow yml.
3. Add or update targeted unit/static tests to prove:
   - conversation state preserves roof/structure sections through `merge_turn` and `state_to_mapping_json`/`state_from_mapping_run`.
   - seed_e2e_test_accounts contains engineer/contractor accounts and role names.

## Regression Tests To Run
- `py -3 -m pytest src/backend/tests/unit/test_rag_brief_contract.py src/backend/tests/unit/test_conversation_state.py src/backend/tests/unit/test_spec_compiler.py src/backend/tests/db/test_seed_e2e_test_accounts.py -q`
- If exports affected: targeted live post-deploy on CD after push; do not claim final PASS locally.

## DO_NOT_TOUCH
- Do not edit evidence files to create PASS.
- Do not weaken `scratch/test_live_file_open_artifacts.py` expectations.
- Do not edit CI/CD workflow yml as first fix.
- Do not fake `source_status=verified`.
- Do not change unrelated dirty files.

## Questions for Codex RCA
1. Are Hypothesis A and B supported by the evidence and code paths above?
2. Is the proposed minimal fix sufficient and safe?
3. What additional evidence is required before implementing, if any?
