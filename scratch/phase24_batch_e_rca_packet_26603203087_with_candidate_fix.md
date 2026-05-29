# Phase 24 Batch E RCA Packet — CD 26603203087 NEEDS_EVIDENCE + Candidate Fix Context

This packet extends `scratch/phase24_batch_e_rca_packet_26603203087.md` because the
working tree already contains a candidate minimal fix. Evaluate the historical
failure from CD run `26603203087` and the candidate fix diff; do not treat the
fixed working tree as disproof of the original root cause.

## Historical Failure Evidence

- CD run: `26603203087`, conclusion `success` but Phase 24 post-deploy verdict
  `NEEDS_EVIDENCE`.
- Artifact directory: `scratch/phase24_run_26603203087/`.
- `verdict.json` reported:
  - `needs_evidence_count=4`
  - `needs_evidence_doc_codes=["A6", "A7", "engineer.zip", "contractor.zip"]`
- Direct evidence:
  - `PT-DOC-003_A6_proof_20260528T215241Z.json` had
    `source_data.wall_layers=null`, `wall_thickness=null`, `floor_thickness=null`.
  - `PT-DOC-003_A7_proof_20260528T215242Z.json` had
    `source_data.roof_type=null`, `roof_slope=null`, `roof_material=null`.
  - `coverage-matrix.json` reported engineer/contractor package proof blocked by
    seed account login failures.

## Historical Suspect Paths

### A6/A7 source mapping path

- `src/backend/app/api/brief.py` returns `mapping=state.merged_mapping`.
- `src/ai/rag/brief_contract.py` emits `mapping["roof"]` and
  `mapping["structure"]`.
- At base commit `defb045c903a90a59f01b95ce64b34750ac0d6dc`,
  `src/ai/nlp/conversation_state.py` had
  `_MERGE_SECTIONS = ["program", "site", "catalog", "engineering"]` and
  `_empty_mapping()` had no `roof` or `structure` top-level sections, so those
  derived fields were dropped from the live Brief response/persistence path.

### engineer.zip / contractor.zip account path

- CD invokes `python3 src/database/seeds/seed_e2e_test_accounts.py`.
- At base commit, that script seeded only `e2e-live` and `e2e-isolation` as
  `Project Owner`.
- `src/database/seeds/seed_engineer_user.py` existed but was not invoked by CD;
  therefore the live post-deploy package test could not log in as the expected
  engineer/contractor accounts.

## Candidate Minimal Fix Already In Working Tree

Changed files currently under verification:

- `src/ai/nlp/conversation_state.py`
  - adds `roof` and `structure` to `_MERGE_SECTIONS`
  - adds empty top-level `roof` and `structure` dicts to `_empty_mapping()`
- `src/database/seeds/seed_e2e_test_accounts.py`
  - extends `E2E_ACCOUNTS` to four accounts
  - gives owner/isolation `Project Owner`, engineer `Design Engineer`, and
    contractor `Contractor`
  - looks up role per account and creates per-role user_role rows
- `src/backend/tests/unit/test_conversation_state.py`
  - adds merge and round-trip tests proving `roof` and `structure` survive
- `src/backend/tests/db/test_seed_e2e_test_accounts.py`
  - adds static structural tests proving engineer/contractor accounts and roles
    are present in the exact CD-invoked seed script

## Proposed Minimal Fix Boundary

- Do not edit `.github/workflows/*`.
- Do not edit live evidence files.
- Do not weaken `scratch/test_live_file_open_artifacts.py`.
- Do not fake `source_status="verified"`.
- Do not touch unrelated dirty files.

## Regression Tests To Run

- `py -3 -m pytest src/backend/tests/unit/test_rag_brief_contract.py src/backend/tests/unit/test_conversation_state.py src/backend/tests/unit/test_spec_compiler.py src/backend/tests/db/test_seed_e2e_test_accounts.py -q`
- After push/deploy, only live post-deploy evidence can close A6/A7 and
  engineer.zip/contractor.zip; local tests cannot claim final PASS.

## Questions for Codex RCA

1. Are the historical root causes confirmed by the evidence and code paths?
2. Is the candidate working-tree fix minimal and pointed at the product/setup
   root cause rather than the tests/evidence?
3. Is any additional evidence required before proceeding to local regression and
   review gate?
