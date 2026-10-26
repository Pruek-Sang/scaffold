# Phase 28I Combined Route Conflict Feedback Review

## Task Identity

2026-10-11. Artesia implementation and self-review in the canonical workspace
D:/Linux_Work/SCAFFOLD_canvas_detail, branch codex/phase28-engineer-ready-cad,
HEAD 299a94b6693ba2fc1a2620d8b5be5b0708818763. Dirty inventory observed1104
entries, including inherited work; no broad staging/reset/commit or new worktree.
Previous report-only turn was no implementation progress. This turn changes
the paper router, strengthens its regression, and obtains new complete-source
failure evidence. Delivery PROGRESS_ONLY; original goal ACTIVE, acceptance FAIL.

## Authority References

AGENTS.md; .planning/STATE.md and ROADMAP.md; active28-SPEC/28-CONTEXT/28I-PLAN;
mandatory attachment pasted-text-1.txt, including drawing grammar,26.1-26.2,
test and storage contracts; SECOND_BRAIN_AGENT_OS; DEEPSEEK_ROLE_CONTRACT;
OBSIDIAN_OPENCODE_SECOND_BRAIN; REPO_INTEGRATION_PLAN; GPT reviewer contract;
LIVE_ACCEPTANCE_TEST_PROTOCOL; REVIEW_PACKET_CONTRACT; CAD Quality Gate;
BIM geometry/drawing convention and DXF Composition Spec; CAD quality skill.
No external subagent/GLM/Claude was invoked, as requested. CodeGraph lookup
did not find this router; current-file search confirms its discipline renderer
consumer. Graph status is not runtime or acceptance proof.

## Acceptance Contract

- R1 MUST: preserve the complete inventory, true source anchors, model geometry,
  scale, text sizes and clearance; never return a partial or intersecting set.
- R2 MUST: expose simultaneous selected-route conflicts and distinguish a
  bounded search from proven absence of compatible candidate paths.
- R3 MUST: use the existing24 planning attempts and shared24*n candidate steps;
  do not grow timeout/CI/upload budgets or remove the real36 red regression.
- R4 MUST: complete actual frozen-source generation and independent routing
  checks before publishing current CAD or invoking native/live acceptance.
- R5 MUST: retain original per-sheet Ref80, same-run PDF/XLSX/BOQ/Canvas/Files,
  native, human editing, deployed isolation/cleanup and cost closure obligations.

## Changed Files

- src/backend/app/services/generators/orthogonal_annotation_route.py: private
  selection result now records blocked source domains, simultaneous selected
  paths, step count and search exhaustion. Power's existing opt-in replans a
  blocked source against those real paths, adding only a statically clear,
  simple route. Candidate retries share the24 attempt budget with FIFO retries;
  candidate selection calls share24*n steps. Default sanitary/RCP path is not
  opted into this expansion. Error includes replans/extra paths/search status.
- src/backend/tests/services/test_sanitary_annotation_layout.py: one focused
  three-domain regression proves that pair compatibility is insufficient,
  combined blockers cover the domain, and exhausted search is not impossibility.
  The unchanged complete36 routing test remains mandatory and RED.
- scratch/probe_power_route_candidates.py: inspect exact captured paper requests
  and candidate compatibility without running a second FIFO fallback. It is
  diagnostic, not an independent source-to-CAD acceptance oracle.
- scratch/probe_canonical_source_routing.py: retain new conflict counters and
  support errors before any FIFO plan, without hiding the original exception.
- scratch/mutate_route_conflict_feedback.py: process-only omission of conflict
  feedback must fail the existing new unit assertion. Not a product/live PASS.
- This packet and the four existing authority checkpoint headers: current
  results and unresolved scope, preserving previous history and user comments.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | exact before/after incomplete DXFs and source | complete serialized entity/block tags unchanged;36 anchors;72 horizontal text lines >=2.5mm; actual viewport1:100; full ink visible | NEEDS_EVIDENCE | scoped parity PASS, but no complete current package/native proof |
| R2 | MUST | selector regression and process-only mutation | unit passes; omission fails exact blocker assertion; final source error reports4 replans/3 new routes/search not exhausted | PASS | does not prove whole sheet feasible or solved |
| R3 | MUST | final two critical modules and CI wiring |306 PASS/1 FAIL, no skips/deselections; fixed36 not removed; existing required job15min and modules unchanged | PASS | Cloud NOT_RUN; passing budgets does not close R4 |
| R4 | MUST | frozen actual API/DB source through DXFGenerator | E-201 FAIL24 at Receptacle outlet R-C-05-8; no static anchor/landing blocker; no ZIP | FAIL | joint label/landing assignment and routing |
| R5 | MUST | original scope and retained closure inventory | no new completed/native/live/human or Ref80 evidence | NEEDS_EVIDENCE | original remaining closure gates |

## Verification Log

Canonical cwd, phase28i-checks Python; PYTHONPATH=src/backend;src,
SCAFFOLD_SKIP_DB_SEED=1, PYTHONIOENCODING=utf-8 for tests.

- Diagnostic on balanced actual36: preferred paths usable for1/36 requests;
  original candidate domains and all preferred paths both have no complete
  compatible selection, despite no pair having fully incompatible domains.
  This is evidence about finite candidate domains, not geometric impossibility.
  Receipt power-all-preferred-domains-20261011.json has no producer hash binding;
  do not use it as exact-current-producer acceptance proof.
- Initial focused module:41 PASS/1 deliberately deselected known fixed36,19.03s.
  Initial fixed36 replay then FAIL24,146.99s; not a full module PASS.
- Final normal command, without -k/-m/ignore/deselect:
  pytest src/backend/tests/services/test_sanitary_annotation_layout.py
  src/backend/tests/services/test_phase28i_cad_truth_contracts.py -q
  --junitxml=scratch/power-combined-cut-final-critical-20261011.xml
  Exit1:306 PASS/1 FAIL,172.05s, zero skips. Sole failure is the retained exact
  complete36 fixture:12 candidate replans/6 extra routes, still24 attempts.
  These are older fixed landing requests, not the newly balanced source layout.
- Full DXFGenerator replay on exact immutable actual source: terminal exit1,
  E-201 R-C-05-8,24 total attempts,4 candidate replans,3 extra routes,
  candidate_search_exhausted=False,pending12. Source serialization and all9
  producer hashes checked unchanged during replay. Failure moved, not repaired.
- Independent complete-tag parity reader: exit0 for its declared comparison;
  report overall FAIL. Same modelspace/blocks,36 anchors, viewport ratio100,
  width310mm,72 text lines >=2.5mm and full source ink visible. Not native proof.
- RCP policy/UUID-order sentinel:1 PASS/184 deselected,2.44s. Actual RCP25 source
  regression is also included in the final critical module. No whole mapper PASS.
- Witness omission mutation: wrapper exit0 because exactly1 assertion FAIL was
  expected;41 deselected. Do not count the mutant as passing product coverage.
- Required CI wiring: existing document-semantic-gate includes both modules
  exactly once, no suppression/continue-on-error, timeout15 minutes unchanged.
  No workflow modifications, jobs, actionlint or Cloud execution this turn.
- Ruff scoped checks PASS. Full repo tests/dirty diff not claimed clean.

## Visual And Runtime Evidence

New owned failure root: scratch/combined-cuts-canonical-source-20261011.
diagnostic-only-incomplete.dxf is NOT published as current CAD or inserted into
Obsidian. Existing35 native review images remain explicitly the older complete
2026-10-09 checkpoint. No new PNG, ZIP, native AUDIT/DWG/plot, live or deploy.

Exact source SHA256:
f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61.
Router SHA256:
541a290b04b76d454067ae7a69b81ad8fffbb5569d8613dbee6510553f16af74.
Test module SHA256:
5b4525c390d330932d5c14ae1e5904b2649a4da4b84ba383b954acf9c78b3f32.
Full-source failure receipt SHA256:
1352a61182fd414598c51e812b0f788fa5e6ebcda05f22a18bf9c6b6079e1a99.
Serialized parity receipt SHA256:
31926657a6b3a069929868a2864f7f24bf65b61ef9b7a87ed6cf6da8f55b250a.
The replay receipt retains all9 exact producer hashes, not just HEAD.

## Known Risks

The feedback adds actual options but is not a complete planar-routing solver.
Blocker groups may be over-constraining; bounded search cannot establish that
the current source/label assignment is impossible. Only complete solutions are
accepted; no shared trunk, reduced clearance/font, omitted request or changed
engineering coordinates is permitted. The failure is not missing static endpoint
space. Need to feed conflict groups into source-driven label/landing allocation,
or approved source-backed detail continuation, rather than keep changing retry
order or blindly increasing budgets. Do not equate pending12 vs prior14 with
12 missing devices or with an acceptance improvement.

## Unverified Items

Actual E-201/E-202 complete routing, P-211/P-212 composition, A elevations/
sections/material-source completeness, every mandatory Ref80 category, complete
current ZIP/native metrology, same-run PDF/XLSX/BOQ/Canvas/Files and deployed
UI/account isolation/cleanup/human editing remain open. LOD350 not implemented.
GLM/Opus reviews NOT_RUN per user prohibition; Artesia self-review completed,
but delivery is not accepted. Goal stays ACTIVE, not complete or blocked.

The new full-source failure directory retains2,294,827 local bytes. This is not
all run retries, global retention, monthly billing or a GCS cost forecast.
Actions/GCS upload0, Cloud dispatch0, deploy0; no paid workaround. Required
evidence was not discarded to manufacture a green result.
