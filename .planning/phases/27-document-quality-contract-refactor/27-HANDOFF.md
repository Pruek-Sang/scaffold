# Phase 27 HANDOFF - Resume Here

Status: DRAFT / ready for next session planning or implementation.

## One-Line Goal

Upgrade SCAFFOLD documents from "files open" to "real, readable, inspectable, domain-correct, cross-consistent one-house deliverables".

## Current User Decision

The user wants planning/RCA first. Do not start a large runtime refactor until the plan is reviewed or the user says to implement.

## What Triggered This Phase

Manual QA in Obsidian report `Report  ความถูกต้อง` found that generated documents are shallow or wrong even though tests were previously green.

The strongest user concerns:

- Owner Summary must look like a proper executive/project report.
- Floor Plan PDF labels/title block are unreadable.
- SLD is not a real single-line diagram.
- Load Schedule is not a usable electrical panel schedule.
- Pipe Layout is unreadable and lacks meaningful plumbing detail.
- Rebar Schedule lacks bar bending schedule detail.
- BOQs are broadly incomplete, have zero prices, wrong discipline leakage, and missing floor/room/circuit/fixture trace.
- There is no clear one-house deliverable.
- Avoid confusing export expiry behavior unless approved.

## Files Created In This Phase Opening

- `.planning/phases/27-document-quality-contract-refactor/27-SPEC.md`
- `.planning/phases/27-document-quality-contract-refactor/27-CONTEXT.md`
- `.planning/phases/27-document-quality-contract-refactor/27-REFERENCE-MATRIX.md`
- `.planning/phases/27-document-quality-contract-refactor/27-DOCUMENT-OUTPUT-CONTRACT.md`
- `.planning/phases/27-document-quality-contract-refactor/27-PLAN.md`
- `.planning/phases/27-document-quality-contract-refactor/27-HANDOFF.md`

## Important Existing Snapshot

- `scratch/obsidian_report_snapshot/OBS_REPORT_CONTEXT.md`
- `scratch/obsidian_report_snapshot/contact_sheet.png`

This snapshot is a copy for continuity only. The original Obsidian report must not be moved or deleted.

## Recommended Next Step

Before coding, run a focused audit:

1. Read `27-SPEC.md`, `27-CONTEXT.md`, `27-REFERENCE-MATRIX.md`,
   `27-DOCUMENT-OUTPUT-CONTRACT.md`, `27-PLAN.md`, and this handoff.
2. Inspect current generator output code for all 16 docs.
3. Inspect latest live artifact evidence.
4. Build a `DocumentQualityContract` table from Phase 27 SPEC and output
   contract.
5. Build the first service-layer `HouseSourceLedger` from existing data before
   proposing any DB migration.
6. Mark each current doc:
   - `PASS_WITH_PROOF`
   - `FAIL_PRODUCT`
   - `FAIL_TEST_GAP`
   - `NEEDS_IMPLEMENTATION`
   - `NO_PRICE_SOURCE`
7. Then implement Wave 0 and Wave 1 first.

## Current Focus Slice - 27F Source-Driven Pipe / SLD / Load Schedule

The current execution focus is still Phase 27. Do not create Phase 28 for this
work unless the user explicitly splits the broader remaining document-quality
scope after this slice is live-proven.

Canonical plan:

```text
Brief
  -> Calc / HouseSourceLedger
  -> DiagramModel or ScheduleModel
  -> Renderer
  -> Preview / Download
  -> Parser + Vector/Image Oracle + Cross-Doc Oracle
  -> Live post-deploy proof
```

The "Phase 27 Sanitary Generation Plan" is a subplan of the `PIPE-LAYOUT` lane.
It must be folded into the focus slice instead of treated as a second plan.

Current priority order:

1. `27F Preflight`: read phase docs, Obsidian snapshot, local chunks, and
   CodeGraph context before runtime edits.
2. `27F-0`: contract patch and baseline audit for `PIPE-LAYOUT`, `SLD`, and
   `LOAD-SCHEDULE`.
3. `27F-1`: source / ledger normalization for electrical and sanitary facts.
4. `27F-2` and `27F-3`: `SanitaryRouteModel` then `PipeLayoutRenderer`.
5. `27F-4` and `27F-5`: `ElectricalTopologyModel` then `SLDRenderer`.
6. `27F-6`: `PanelScheduleModel` and `LoadScheduleRenderer`.
7. `27F-7`: source, vector/image, formula, and cross-document oracles.
8. `27F-8`: deployed UI journey proof.

No-go points:

- Do not start by drawing PDF lines directly.
- Do not let SLD pass as text/prose/table-only.
- Do not let pipe layout pass as colored boxes without route semantics.
- Do not let load schedule pass as a generic schedule workbook.
- Do not use Google Drive chunks or reference images as product data.
- Do not mark local-only parser proof as PASS.
- Do not create a DB migration unless `DB_GAP_CONFIRMED` is documented.

Required evidence before delivery claim:

- source/ledger oracle JSON
- diagram/schedule model summary and model hash
- PDF vector oracle for `SLD` and `PIPE-LAYOUT`
- rendered image oracle for preview readability
- XLSX formula/layout oracle for `LOAD-SCHEDULE`
- cross-doc oracle JSON
- live UI preview screenshot
- same `export_id` for preview and downloaded artifact
- parser evidence from the downloaded artifact

## Parallel Start Policy

The project may use parallel workers, but only after Wave 0 is locked.

Required order:

```text
Wave 0 shared contract / ledger / registry / manifest
  -> parallel discipline lanes
  -> integration merge
  -> preview/download proof
  -> live post-deploy proof
```

Parallel lanes must not edit shared source-contract files independently. The
integration owner controls:

- `DocumentQualityContract`
- `HouseSourceLedger`
- `GeneratorInput` compatibility extensions
- export registry and `HouseManifest`
- live/golden guard expectations

Allowed parallel lanes after Wave 0:

| Lane | Scope | Required skill/context |
|---|---|---|
| PDF readability | Owner Summary, Floor Plan PDF, shared PDF style | `aether-scaffold`, output contract, Obsidian report |
| Electrical | SLD, Load Schedule, BOQ-ELEC | electrical chunks, live acceptance, no-fake-green contract |
| Sanitary | Pipe Layout, Fixture Schedule, Pump Calc, BOQ-SAN | sanitary references, source ledger contract |
| Structural | Rebar, STR-CALC, BOQ-CONC | structural references, BOQ trace contract |
| Architecture/CAD | BOQ-ARCH, BOQ-DW, DXF, AutoLISP, manifest | CAD quality gate when touching DXF/LSP/one-house |
| Preview/live proof | Documents UI preview, download, parser, cross-doc, E2E | live acceptance protocol and review packet contract |

If a worker wants to start before Wave 0 is merged, the worker may only do
read-only audit and produce findings. No runtime implementation should proceed
from a private ledger shape.

## Mandatory Skill Stack For Execution

Do not paste copied skill text into task prompts. Load the canonical skill files
from disk before implementation so the execution rules do not drift.

Baseline skills for any Phase 27 implementation:

- `C:\Users\Welcome\.config\opencode\skills\cipher-assistant\SKILL.md`
- `C:\Users\Welcome\.config\opencode\skills\ecc-coding-core\SKILL.md`
- `C:\Users\Welcome\.config\opencode\skills\scaffold-rca-gate\SKILL.md`
- `C:\Users\Welcome\.config\opencode\skills\scaffold-live-acceptance-test\SKILL.md`

Use this when external coding help or DeepSeek-TUI is involved:

- `C:\Users\Welcome\.config\opencode\skills\deepseek-tui-integration\SKILL.md`

Use this when touching DXF, CAD, AutoLISP, one-house package, title block,
scale, layers, dimensions, or CAD-quality evidence:

- `C:\Users\Welcome\.config\opencode\skills\scaffold-cad-quality-gate\SKILL.md`

Codex-side helper skills that should be treated as equivalent guidance when
Codex executes or reviews the same work:

- `C:\Users\Welcome\.codex\skills\aether-scaffold\SKILL.md`
- `C:\Users\Welcome\.agents\skills\scaffold-deepseek-coding-core\SKILL.md`
- `C:\Users\Welcome\.agents\skills\scaffold-deepseek-guardrails\SKILL.md`
- `C:\Users\Welcome\.agents\skills\scaffold-deepseek-v4-best-practices\SKILL.md`

Execution invariants:

- No mock, fixture-only, or fake live evidence.
- No bypass, skip, xfail, parser-only pass, or weakened assertion.
- No CI/CD green claim without live evidence for the affected surface.
- Before delivering implementation work, inspect GitHub Actions for the exact
  branch/commit. Required CI/CD and live/post-deploy jobs must be green; if any
  required job is red, cancelled, unexpectedly skipped, or pending, run RCA and
  do not claim PASS.
- No DB migration unless `DB_GAP_CONFIRMED` is documented with source evidence.
- No runtime implementation before the active wave contract and acceptance
  criteria are explicit.
- If a live or CI/CD failure occurs, run the RCA gate before changing code.

## Phase 27 Context Receipt Template

Every worker prompt, review packet, or implementation handoff for this phase
must start with a short context receipt:

```text
CONTEXT_RECEIPT
Phase: 27-document-quality-contract-refactor
Target wave: <Wave 0..7>
Governance read:
- AGENTS.md
- .planning/ROADMAP.md
- .planning/STATE.md
- .planning/phases/27-document-quality-contract-refactor/27-SPEC.md
- .planning/phases/27-document-quality-contract-refactor/27-CONTEXT.md
- .planning/phases/27-document-quality-contract-refactor/27-REFERENCE-MATRIX.md
- .planning/phases/27-document-quality-contract-refactor/27-DOCUMENT-OUTPUT-CONTRACT.md
- .planning/phases/27-document-quality-contract-refactor/27-PLAN.md
- .planning/phases/27-document-quality-contract-refactor/27-HANDOFF.md
Skills loaded:
- cipher-assistant
- ecc-coding-core
- scaffold-rca-gate
- scaffold-live-acceptance-test
- deepseek-tui-integration if external coding help is used
- scaffold-cad-quality-gate if CAD/DXF/AutoLISP/one-house is touched
Allowed folders: <exact folders>
Forbidden folders: <exact folders>
Acceptance gates:
- openable
- readable
- inspectable
- domain-correct
- cross-document-consistent
- live post-deploy proven when the surface is live-facing
No-go:
- no mock
- no bypass
- no parser-only pass
- no weakened tests
- no hidden placeholder output
- no delivery claim without checking GitHub CI/CD for the delivered commit
```

## Context Loaded In This Plan Update

Last verified context load:

- Local RAG helper: `scratch/agent_context_rag/README.md`
- Graphify query:
  `Phase 27 document quality source ledger one-house manifest SLD load schedule BOQ pipe rebar`
- BM25 query:
  `Phase 27 document quality source ledger one-house manifest SLD load schedule BOQ pipe rebar no fake green`
- CodeGraph context:
  `GeneratorInput`, `_build_generator_input`, `generate_all`, document
  generators, Documents UI, live file-open tests
- External references:
  `google_drive_mcp_standalone/new_downloaded_files`,
  `chunked_context_output.json`, `electrical_chunked_output.json`
- Obsidian snapshot:
  `scratch/obsidian_report_snapshot/OBS_REPORT_CONTEXT.md`

This context receipt proves routing context only. It is not runtime proof and
must not be used as a PASS claim for generated documents.

## First Implementation Slice Recommendation

Do not start with all generators at once.

Start with:

1. `DocumentQualityContract` registry and golden guard.
2. Owner Summary report layout.
3. Floor Plan PDF readability/title-block fix.
4. Preview UI proof summary scaffold.

Then move to electrical group because SLD/Load Schedule/BOQ-ELEC is the highest-risk document family.

## Required Review Discipline

Any code implementation must include:

- GLM primary review if using DeepSeek/Cipher pipeline.
- GPT secondary verification.
- Frontend UX review if touching Documents/Preview UI.
- Review packet per `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.
- Post-deploy evidence if touching Brief, Canvas, Documents, export/package, or acceptance tests.

## Do Not Claim

Do not claim:

- "all documents are correct" because parsers pass
- "construction-grade" without source-data proof
- "one-house deliverable" without manifest/source ledger
- "BOQ valid" while unit prices are zero or source missing
- "preview works" while UI shows only a blank iframe/snippet/download link
