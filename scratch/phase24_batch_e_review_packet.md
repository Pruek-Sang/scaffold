# Phase 24 Batch E — Review Packet

## Task Identity

- **Task:** Batch E Wave 9-10 local fix for remaining CD `NEEDS_EVIDENCE` rows: A6, A7, engineer.zip, contractor.zip
- **Phase:** 24 Final Product Readiness Gate
- **Worker:** DeepSeek candidate implementation, Cipher verification
- **Timestamp:** 2026-05-29
- **Subsystems:** AI/NLP conversation state, database seed accounts, unit/static regression tests
- **Worktree note:** SCAFFOLD worktree contains many pre-existing unrelated dirty/untracked files. Reviewer scope is limited to the changed files listed below plus this packet and the RCA packet.

## Authority References

- `AGENTS.md`
- `.planning/ROADMAP.md`
- `.planning/STATE.md`
- `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-SPEC.md`
- `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-01-PLAN.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/PHASE_24_DEFECT_LOG.md`
- `scratch/phase24_batch_e_rca_packet_26603203087_with_candidate_fix.md`

## Acceptance Contract

- `R1` **MUST:** Preserve `roof` mapping fields produced by `src/ai/rag/brief_contract.py` through `ConversationState.merge_turn()` and mapping JSON round-trip so A7 can read `roof_type`, `roof_slope`, and `roof_material` from the Brief API path.
- `R2` **MUST:** Preserve `structure` mapping fields produced by `src/ai/rag/brief_contract.py` through `ConversationState.merge_turn()` and mapping JSON round-trip so A6 can read `wall_layers`, `wall_thickness`, and `floor_thickness` from the Brief API path.
- `R3` **MUST:** Extend the exact CD-invoked seed script, `src/database/seeds/seed_e2e_test_accounts.py`, so live/isolation remain owner accounts and engineer/contractor package accounts are seeded with the correct roles.
- `R4` **MUST:** Add targeted regression tests for the conversation-state source-data preservation and E2E account role structure.
- `R5` **MUST:** Do not edit workflow YAML, live evidence files, or weaken live/post-deploy assertions. Do not fake `source_status="verified"`.
- `R6` **NON_GOAL:** Claiming Phase 24 Batch E final PASS from local tests. Final closure still requires new CD + post-deploy live evidence.

## Changed Files

| Path | Change type | Scope | Reason |
|---|---|---|---|
| `src/ai/nlp/conversation_state.py` | product code | AI/NLP | Preserve `roof` and `structure` mapping sections through merge/state initialization. |
| `src/database/seeds/seed_e2e_test_accounts.py` | database seed code | Database/Auth setup | Seed role-specific engineer/contractor package accounts via CD-invoked path. |
| `src/backend/tests/unit/test_conversation_state.py` | tests | Backend/unit | Prove `roof`/`structure` survive merge and JSON round-trip. |
| `src/backend/tests/db/test_seed_e2e_test_accounts.py` | tests | Database/static | Prove exact seed script contains four accounts and per-account role names. |
| `src/docs/PHASE_24_DEFECT_LOG.md` | documentation | Phase evidence | Record DEF-011/DEF-012 root cause, fix, proof, and live-evidence gap. |
| `scratch/phase24_batch_e_rca_packet_26603203087_with_candidate_fix.md` | scratch evidence | RCA | RCA packet including historical failure and candidate fix context. |
| `scratch/phase24_batch_e_review_packet.md` | scratch evidence | Review | This review packet. |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| `R1` | MUST | `conversation_state.py` adds `roof` to `_MERGE_SECTIONS` and `_empty_mapping()`; `test_conversation_state.py::TestMergeRoofAndStructure` | `py -3 -m pytest ... -q` | PASS | Live A7 proof still pending post-deploy. |
| `R2` | MUST | `conversation_state.py` adds `structure` to `_MERGE_SECTIONS` and `_empty_mapping()`; `test_conversation_state.py::TestMergeRoofAndStructure` and round-trip test | `py -3 -m pytest ... -q` | PASS | Live A6 proof still pending post-deploy. |
| `R3` | MUST | `seed_e2e_test_accounts.py` four-account `E2E_ACCOUNTS` with per-account role lookup and idempotent role assignment | `test_seed_e2e_test_accounts.py::TestE2EAccounts` | PASS | Live CD seed + login/package proof pending post-deploy. |
| `R4` | MUST | New targeted tests in unit/db suites | `64 passed` targeted suite | PASS | None for local regression scope. |
| `R5` | MUST | No `.github/workflows/*` or live evidence files in scoped diff; live assertions untouched | `git diff -- <scoped paths>` | PASS | Full clean worktree impossible due pre-existing unrelated dirty files. |
| `R6` | NON_GOAL | Packet states no final PASS claim from local tests | Report discipline | PASS | New CI/CD/live run still required for acceptance. |

## Verification Log

| Command | CWD | Exit code | Summary |
|---|---|---:|---|
| `py -3 -m json.tool bridge/latest-handoff.json` | `D:\Linux_Work\SCAFFOLD` | non-zero | JSON parse failed because the stale handoff file has UTF-8 BOM. |
| `py -3 -c "... read_text(encoding='utf-8-sig') ..."` | `D:\Linux_Work\SCAFFOLD` | 0 | Handoff JSON is valid when decoded with UTF-8-SIG, but it is stale Batch A content and lacks `timestamp_utc`. |
| `& C:\Users\Welcome\Desktop\witch's terrarium\scripts\Sync-Opencode-To-Hermes.ps1 -HandoffPaths bridge/latest-handoff.json` | `D:\Linux_Work\SCAFFOLD` | non-zero | Hermes sync failed: `timestamp_utc` missing in stale handoff object. |
| `py -3 -m pytest src/backend/tests/unit/test_rag_brief_contract.py src/backend/tests/unit/test_conversation_state.py src/backend/tests/unit/test_spec_compiler.py src/backend/tests/db/test_seed_e2e_test_accounts.py -q` | `D:\Linux_Work\SCAFFOLD` | 0 | `64 passed in 5.90s`. |
| `scratch/invoke_codex_rca.ps1 -PacketPath scratch/phase24_batch_e_rca_packet_26603203087_with_candidate_fix.md -OutPath scratch/phase24_batch_e_rca_codex_26603203087.txt` | `D:\Linux_Work\SCAFFOLD` | non-zero | Codex CLI usage limit; no RCA verdict produced. |
| `git diff --check -- <scoped files>` | `D:\Linux_Work\SCAFFOLD` | 0 | No whitespace errors; PowerShell output only showed CRLF conversion warnings. |
| `py -3 -m compileall src/ai/nlp/conversation_state.py src/database/seeds/seed_e2e_test_accounts.py` | `D:\Linux_Work\SCAFFOLD` | 0 | Changed production Python files compile successfully. |
| `glm-reviewer` task agent | `D:\Linux_Work\SCAFFOLD` | non-zero | `ProviderModelNotFoundError`; no GLM verdict. |
| `scratch/invoke_glm_reviewer.ps1 -PromptFile scratch/phase24_batch_e_glm_review_prompt.txt` | `D:\Linux_Work\SCAFFOLD` | non-zero | Default `glm-4` request failed HTTP 400. |
| `scratch/invoke_glm_reviewer.ps1 -PromptFile scratch/phase24_batch_e_glm_review_prompt.txt -Model glm-5.1` | `D:\Linux_Work\SCAFFOLD` | non-zero | GLM API rate-limited HTTP 429. |
| `chatgpt-reviewer` task agent | `D:\Linux_Work\SCAFFOLD` | 0 | `VERDICT: PASS`; INFO only for missing live evidence and blocked external RCA/review retry. |
| `Sync-Opencode-To-Hermes.ps1 -HandoffPaths scratch/phase24_batch_e_handoff.json` | `D:\Linux_Work\SCAFFOLD` | non-zero | Current handoff JSON was valid, but Hermes memory path `\\wsl.localhost\Ubuntu\...` was unavailable (`Ubuntu` distro not present/running; only `docker-desktop` listed). |

## Visual And Runtime Evidence

- Existing live run evidence from CD `26603203087` remains the failure baseline:
  - `scratch/phase24_run_26603203087/verdict.json`
  - `scratch/phase24_run_26603203087/PT-DOC-003_A6_proof_20260528T215241Z.json`
  - `scratch/phase24_run_26603203087/PT-DOC-003_A7_proof_20260528T215242Z.json`
  - `scratch/phase24_run_26603203087/PT-CAD-QC-001_cad_quality_verdict_20260528T215246Z.json` (`verdict=PASS`, CAD quality not the current blocker)
- No new post-deploy live evidence exists for the candidate fix yet.

## Known Risks

- Codex RCA wrapper could not produce mandatory external RCA verdict due usage limit. Treat root-cause confirmation as blocked, not PASS.
- GLM primary review could not complete due provider/model and API rate-limit failures. GPT verification passed, but GLM gate remains blocked until GLM availability is restored.
- Hermes memory sync could not complete. First attempt failed because `bridge/latest-handoff.json` is stale Batch A content and lacks `timestamp_utc`; second attempt used valid `scratch/phase24_batch_e_handoff.json` but failed because the configured WSL memory path was unavailable.
- Local tests prove the code path and seed structure only. A6/A7 and package role proof remain live acceptance concerns.

## Unverified Items

- New CD deploy on the Batch E commit.
- New post-deploy live-file-open verdict showing A6/A7 source fields non-null.
- New post-deploy live package-role proof showing engineer.zip and contractor.zip access paths pass with seeded role accounts.
- Final Phase 24 readiness verdict remains `NEEDS_EVIDENCE` until the above live evidence exists.
