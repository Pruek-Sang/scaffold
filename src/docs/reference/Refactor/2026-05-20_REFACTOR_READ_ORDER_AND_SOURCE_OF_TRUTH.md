# 2026-05-20 Refactor Read Order And Source Of Truth

**Purpose:** This file is the compact-session anchor for Cipher during the
pre-Phase-24 Refactor run.

It exists because the Refactor context is now spread across plans, overlays,
compatibility reports, live-acceptance rules, and wave-specific documents. This
file tells Cipher which documents to read, how to interpret them, and which
document wins when two documents appear to conflict.

This file is not product runtime code. It is an orchestration and evidence
contract for the current Refactor phase.

---

## 1. Session Lock Rule

Until the Refactor pre-Phase-24 gates are complete, Cipher must treat this
section as a session lock.

After every compaction, context reset, model switch, or long idle resume, Cipher
must re-read the required files listed in Section 3 before making any gate
decision, before editing code, before sending work to reviewers, and before
claiming PASS.

Cipher must perform this re-read itself. Do not delegate the required re-read to
Gemini, a reader agent, or a summary-only helper. Other agents may help inspect
specific files after Cipher has reloaded the core context, but Cipher owns the
gate decision and must not rely on memory alone.

If Cipher cannot re-read the files, the correct status is `NEEDS_EVIDENCE`, not
PASS.

---

## 2. Phase Vocabulary

Use these names consistently:

| Name | Meaning | What it proves |
|---|---|---|
| Phase 22 | Secrets, service accounts, runtime auth | Gateway/RAG/frontend deploy has safer secret and service-account wiring. |
| Phase 23 | Canary, rollback, deploy safety | A bad deploy has canary/rollback safety instead of immediate full promotion. |
| Refactor Wave 1 | Auth and child-resource access guards | Account/project/design-run/export isolation is enforced in backend routes. |
| Refactor Wave 2 | Data contract and materialization | Brief values become ProjectSpec, Floor, Room, DesignRun, and runtime snapshots. |
| Refactor Wave 3 | Brief/Canvas/Documents frontend correctness | UI shows real mapped data and does not silently use the wrong project. |
| Refactor Wave 4 | Semantic artifact tests | Generated PDF/XLSX/DXF/ZIP files open and match the source-of-truth brief/spec. |
| Phase 24 | Exporter worker evaluation | Decide whether export generation belongs in Gateway or a worker service. |

Phase 22 and Phase 23 are deploy/runtime readiness. Refactor Waves 1-4 are
product correctness. Phase 24 must not start until the product-correctness gates
are PASS, BLOCKED, or NEEDS_EVIDENCE with exact evidence.

---

## 3. Required Read Order After Every Compaction

Cipher must read these files in this order:

1. `AGENTS.md`
2. `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
3. `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
4. `src/docs/reference/Refactor/2026-05-20_REFACTOR_READ_ORDER_AND_SOURCE_OF_TRUTH.md`
5. `src/docs/reference/Refactor/2026-05-20_WAVE2_CROSSCHECK_AND_CIPHER_PROMPT.md`
6. `src/docs/reference/Refactor/2026-05-20_WAVE1_PHASE22_23_PROBLEM_REPORT.md`
7. `src/docs/reference/Refactor/2026-05-19_PHASE22_23_REFACTOR_COMPATIBILITY_GATE.md`
8. `src/docs/reference/Refactor/2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md`
9. `src/docs/reference/Refactor/00_REFACTOR_MASTER_PLAN.md`
10. `src/docs/reference/Refactor/01_WAVE1_AUTH_GUARD.md`
11. `src/docs/reference/Refactor/02_WAVE2_DATA_CONTRACT.md`
12. `src/docs/reference/Refactor/03_WAVE3_FRONTEND_REFACTOR.md`
13. `src/docs/reference/Refactor/File 55 Wave 4 — Semantic Tests.txt`

Do not compress this into "read the Refactor folder". The order matters because
the newer prompt/problem reports explain what the older plan documents do not
prove yet.

---

## 4. What Each File Means

| File | Role | How Cipher should use it |
|---|---|---|
| `AGENTS.md` | Repo constitution | File placement, live acceptance trigger, review packet requirement, no secrets. |
| `LIVE_ACCEPTANCE_TEST_PROTOCOL.md` | Live test acceptance | Defines no-mock, no-bypass, data-lineage, UI, file-open, and isolation evidence. |
| `REVIEW_PACKET_CONTRACT.md` | Evidence packet contract | Defines what must be present before reviewer PASS. |
| `2026-05-20_REFACTOR_READ_ORDER_AND_SOURCE_OF_TRUTH.md` | Current read anchor | Re-read after compaction; source hierarchy and phase interpretation. |
| `2026-05-20_WAVE2_CROSSCHECK_AND_CIPHER_PROMPT.md` | Active operational prompt | The current next command: gate order, blockers, exact execution rules. |
| `2026-05-20_WAVE1_PHASE22_23_PROBLEM_REPORT.md` | Current status report | Evidence gaps for Wave 1, Phase 22, Phase 23, and compatibility state. |
| `2026-05-19_PHASE22_23_REFACTOR_COMPATIBILITY_GATE.md` | Guardrail | Prevents Refactor from breaking Phase 22/23. It is not permission to skip Refactor. |
| `2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md` | Current-code overlay | Corrects stale snippets in older Refactor docs. This wins over stale examples. |
| `00_REFACTOR_MASTER_PLAN.md` | Refactor plan | Defines scope, boundaries, wave order, and done criteria. |
| `01_WAVE1_AUTH_GUARD.md` | Wave 1 implementation guide | Auth and child-resource access guard details. |
| `02_WAVE2_DATA_CONTRACT.md` | Wave 2 implementation guide | Brief-to-spec-to-room/design-run lineage and runtime adapter. |
| `03_WAVE3_FRONTEND_REFACTOR.md` | Wave 3 implementation guide | Brief/Canvas/Documents refactor, project scoping, layout and UI behavior. |
| `File 55 Wave 4 — Semantic Tests.txt` | Wave 4 implementation guide | Semantic artifact parsing and live acceptance proof. |

---

## 5. Source-Of-Truth Hierarchy

When documents conflict, use this order:

1. `AGENTS.md` wins for repo-wide policy, file placement, no secrets, and live
   acceptance trigger.
2. `LIVE_ACCEPTANCE_TEST_PROTOCOL.md` and `REVIEW_PACKET_CONTRACT.md` win for
   acceptance and evidence rules.
3. `2026-05-20_WAVE2_CROSSCHECK_AND_CIPHER_PROMPT.md` wins for the current
   operational sequence and known blockers.
4. `2026-05-20_WAVE1_PHASE22_23_PROBLEM_REPORT.md` wins for the latest recorded
   Wave 1 / Phase 22 / Phase 23 status until Cipher refreshes live evidence.
5. `2026-05-19_PHASE22_23_REFACTOR_COMPATIBILITY_GATE.md` wins for deploy,
   secret, service-account, canary, and rollback guardrails.
6. `2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md` wins over stale code
   snippets in the master/wave docs.
7. `00_REFACTOR_MASTER_PLAN.md` and wave docs define the intended Refactor work,
   but their snippets must be adjusted through the current-code overlay.

Examples:

- If an older snippet uses `db.query`, do not copy it. Use `AsyncSession` and
  SQLAlchemy `select(...)` style from the overlay/current code.
- If an older snippet imports a model path that does not exist, use the real
  path from the overlay/current code.
- If a frontend snippet passes `/api/v1/...` to `apiRequest`, correct it because
  `scaffoldApi.ts` already prefixes `/api/v1`.
- If a flat route tries to use `projects.items[0]` silently, do not accept it.
  Use explicit project selection or project-scoped routing.
- If an artifact is required, missing artifact means FAIL, not `pytest.skip`.

---

## 6. Execution Gates Before Phase 24

### Gate 0 - Baseline

Refresh current state:

- `git status`, current branch, `origin/main`, latest commit.
- GitHub CI/CD for latest `main`.
- Cloud Run frontend/gateway/RAG latest ready revisions and traffic revisions.
- Live frontend `/`, `/brief`, `/canvas`, `/documents`.
- Gateway `/health`.
- Direct private RAG `/health` expected behavior.

Do not claim latest `main` is live unless Cloud Run traffic confirms it.

### Gate 1 - Wave 1 Closure

Close auth/project/child-resource isolation evidence first:

- `require_project_access(...)`.
- `require_design_run_access(...)`.
- `require_export_access(...)`.
- Owner/member access allowed.
- Cross-user project/design-run/export/message access denied.
- CD/backend-test evidence clean or explicitly BLOCKED/NEEDS_EVIDENCE.

Wave 1 code presence is not Wave 1 PASS.

### Gate 2 - Wave 2 Data Contract

Prove the source-of-truth chain:

```text
User brief text
  -> structured mapping
  -> ProjectSpec
  -> Floor/Room materialization
  -> DesignRun input_snapshot
  -> Documents/exports
```

Golden values must survive through the chain:

- `floor_count = 2`
- `bedroom_count = 3`
- `bathroom_count = 2`
- `land_area_sqw = 50`
- `front_orientation = north`
- `budget_million_thb = 2.5`
- `occupant_count = 4`
- `parking_count = 1`

Also test at least one variant scenario. Do not only test the golden case.

### Gate 3 - Wave 3 Frontend

Brief, Canvas, and Documents must display the same project/spec lineage:

- `/brief` must be a real chat intake UI, not a thin form.
- Brief must render mapping, unresolved fields, confidence, follow-up
  questions, citations, and spec id from the real backend response.
- `/canvas` must not call `/api/v1/api/v1`.
- `/canvas` must use the same project/spec as Brief or show a guided empty
  state.
- `/documents` must use real export/package data, not static cards as truth.
- No silent `projects.items[0]` fallback.
- No mojibake or meaningless copy in visible UI.
- Desktop, 1024px, and mobile must not have horizontal scroll or broken layout.

### Gate 4 - Wave 4 Semantic Files

Generated files must be opened and parsed:

- PDF: valid parser output and extractable text contains project/spec/brief
  values.
- XLSX: `openpyxl` opens workbook and room/program rows match the brief.
- DXF: `ezdxf` opens file and expected layers/text/project metadata exist.
- ZIP: opens with manifest and audience rules match Owner/Engineer/Contractor.

Magic bytes alone are not enough.

### Gate 5 - Phase 24 Permission

Only after Gates 0-4 are PASS, BLOCKED, or NEEDS_EVIDENCE with exact evidence
may Cipher ask to start Phase 24.

Phase 24 evaluates exporter worker architecture. It does not repair missing
Brief/Canvas/Documents source-of-truth proof.

---

## 7. Hard Non-Negotiables

- No mock, no fake, no bypass for live acceptance.
- `200 OK`, deploy green, and CI green alone are not product correctness.
- Do not weaken assertions or delete failing security/semantic tests.
- Do not use `pytest.skip` for required artifacts.
- Do not edit Phase 22/23 deploy files unless logs/tests prove the deploy layer
  is the failing layer.
- Do not hardcode secrets or repeat secret values in docs/logs/prompts.
- Keep commits wave-scoped where possible.
- If architectural risk appears, ask GPT/Codex CLI reviewer.
- If UX/visual behavior is unclear, ask Claude Opus advisor.
- If still unresolved, record exact tech debt: file path, reason, risk, and next
  action.

---

## 8. Evidence And Packet Location

All pre-Phase-24 evidence should be saved under:

```text
scratch/acceptance-runs/refactor-pre-phase24/
```

The review packet path is:

```text
scratch/acceptance-runs/refactor-pre-phase24/REVIEW_PACKET.md
```

Validate with the current validator command:

```powershell
powershell -ExecutionPolicy Bypass -File scratch\governance\validate_review_packet.ps1 -PacketPath scratch\acceptance-runs\refactor-pre-phase24\REVIEW_PACKET.md -Frontend -Backend -Documents
```

The current validator does not require a `-LiveAcceptance` flag. Do not use that
flag unless Cipher first implements and tests it intentionally.

---

## 9. Copy-Paste Session Lock Prompt

Use this short block when Cipher needs to be reminded mid-run:

```text
SESSION LOCK UNTIL PRE-PHASE24 REFACTOR GATES COMPLETE.

Before any gate decision, code edit, reviewer prompt, PASS claim, or Phase 24
start, re-read these files yourself. Do not delegate this re-read to Gemini and
do not rely on memory:

1. AGENTS.md
2. src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md
3. src/docs/governance/REVIEW_PACKET_CONTRACT.md
4. src/docs/reference/Refactor/2026-05-20_REFACTOR_READ_ORDER_AND_SOURCE_OF_TRUTH.md
5. src/docs/reference/Refactor/2026-05-20_WAVE2_CROSSCHECK_AND_CIPHER_PROMPT.md
6. src/docs/reference/Refactor/2026-05-20_WAVE1_PHASE22_23_PROBLEM_REPORT.md
7. src/docs/reference/Refactor/2026-05-19_PHASE22_23_REFACTOR_COMPATIBILITY_GATE.md
8. src/docs/reference/Refactor/2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md
9. src/docs/reference/Refactor/00_REFACTOR_MASTER_PLAN.md
10. src/docs/reference/Refactor/01_WAVE1_AUTH_GUARD.md
11. src/docs/reference/Refactor/02_WAVE2_DATA_CONTRACT.md
12. src/docs/reference/Refactor/03_WAVE3_FRONTEND_REFACTOR.md
13. src/docs/reference/Refactor/File 55 Wave 4 — Semantic Tests.txt

Compatibility gate is a guardrail, not a reason to skip Refactor.
The wiring correction overlay wins over stale snippets.
Wave 1 code presence is not PASS without evidence.
Wave 2 code presence is not PASS without CI and lineage proof.
Wave 3 is not PASS without UI/network/screenshot proof.
Wave 4 is not PASS without opening/parsing generated files.
Phase 24 must not start until the gates are PASS, BLOCKED, or NEEDS_EVIDENCE
with exact evidence.
```

---

## 10. What Passing This Work Guarantees

If Phase 22, Phase 23, Refactor Waves 1-4, and Phase 24 evaluation all pass, the
system can be called:

```text
Production foundation / controlled beta ready for limited real testing.
```

It should prove:

- Deploy safety is stronger.
- Account/project data is isolated.
- AI output is mapped into controlled parameters rather than used as truth.
- Brief, Canvas, Documents, and generated files share the same lineage.
- Generated files open and contain expected source-of-truth values.
- Exporter architecture has evidence for Gateway vs worker placement.

It does not prove:

- Construction-ready or permit-ready BIM automation.
- Engineering formulas are complete for every discipline.
- BOQ prices match live market pricing.
- Civil/electrical/sanitary/HVAC rules are complete.
- Every parameter combination is covered.
- AutoCAD/DXF output is a full professional construction drawing set.
- Production scale is proven for many customers.

The correct mental model is:

```text
AI maps natural language -> controlled parameters.
DB ProjectSpec/Floor/Room/DesignRun is the source of truth.
Generators create files from that source of truth.
Tests prove files match the source of truth.
```
