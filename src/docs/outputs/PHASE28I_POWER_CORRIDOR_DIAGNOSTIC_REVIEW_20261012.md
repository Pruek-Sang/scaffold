# Phase 28I Power Corridor Diagnostic Review

## Task Identity

2026-10-12; Artesia self-review. Canonical worktree
`D:/Linux_Work/SCAFFOLD_canvas_detail`, branch `codex/phase28-engineer-ready-cad`,
HEAD `299a94b6693ba2fc1a2620d8b5be5b0708818763`. Inherited changes preserved.
Original goal ACTIVE. This is LOCAL_PARTIAL, not full Phase 28I or LOD350.

## Authority References

- AGENTS.md, ROADMAP.md, STATE.md, active 28-SPEC.md, 28-CONTEXT.md and 28I-PLAN.md.
- Required attachment: C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt.
- SECOND_BRAIN_AGENT_OS.md, REVIEW_PACKET_CONTRACT.md,
  LIVE_ACCEPTANCE_TEST_PROTOCOL.md and scaffold-cad-quality-gate skill.
- PHASE28I_DEFAULT_PLOT_CONTRACT_REVIEW_20261011.md.
- Direct generator/router/room-placement code and retained failed-source DXF;
  CodeGraph or old image resemblance is not runtime acceptance.

## Acceptance Contract

| Requirement | Level | Scope | Status |
|---|---|---|---|
| R1 | MUST | Protect a committed source leg as well as its label landing, with unchanged geometric clearance | LOCAL scoped PASS; not an E201 repair |
| R2 | MUST | Complete actual-house E201, all36 labels, original anchors, no intersections | FAIL |
| R3 | MUST | Preserve source, units and engineering geometry/numbers | Scoped partial-model parity PASS; full documents NEEDS_EVIDENCE |
| R4 | MUST | Do not hide the red36 case or accept partial/uncertain routes | PASS; case retained |
| R5 | MUST | Keep bounded retries and existing regression surface | Final62PASS/retained36FAIL1; experimental expansion removed |
| R6 | MUST | Cheap local proof before cloud/native repetition | 17 owned evidence files2639589bytes; uploads/dispatch/deploy0 |
| R7 | MUST | Actual-house35 native, live UI/isolation/cleanup, Ref80 per category, same-run all documents, human/engineer review | NEEDS_EVIDENCE |

## Changed Files

- `src/backend/app/services/generators/orthogonal_annotation_route.py`: retained
  optional `departure_entry` constraint validates a single actual source leg;
  searches may touch its active endpoint but not return along/cross its ink.
  Legacy callers supply no departure, so no automatic new source/layout placement.
- `src/backend/tests/services/test_sanitary_annotation_layout.py`: ten cheap
  cases for 0/90-degree source-leg geometry, bad/ambiguous inputs, rectangular
  and circular obstacles, plus an actual guard-omission negative control.
- Scratch diagnostic probes/readers/recorder and this review packet.
- No engineering model, calculator, PDF/XLSX business logic, API/auth, physical
  source geometry, native harness or workflow change in this attempt.

An experimental corridor-candidate expansion in the joint power planner was
tested but did not complete the house. Its helper and caller branch were removed;
the previously bounded joint scheduling and 24-attempt cap remain. Do not treat
that failed candidate's receipt as current production-source acceptance.

## Evidence Matrix

All relative evidence paths below are under `scratch/`.

| Proof | Evidence | Result and boundary |
|---|---|---|
| Guard red -> green | corridor-departure-red / green-v2 XML | 9FAIL ->9PASS initially; final adds one circle case |
| Invalid first implementation | corridor-departure-green XML | Collection syntax error; fixed, NOT valid mutation/acceptance evidence |
| Independent fault injection | corridor-departure-mutants-20261012.json | Guard removal rejected at 0/90; healthy predicates pass |
| Experimental annotation regression | corridor-departure-annotation-regression-20261012.xml | 61PASS/1 real36 FAIL, no skips |
| Experimental related modules | corridor-departure-related-regression-20261012.xml | 584PASS; frozen experimental router, not a fresh current-source full-phase claim |
| Final retained code annotation regression | corridor-departure-final-annotation-20261012.xml | 62PASS/1 retained36 FAIL, no skips; current guard-only code |
| Actual source generator trial | corridor-departure-actual-source-20261012/routing-failure.json | E201 FAIL24, receptacle R-C-04-3; no complete ZIP |
| Partial source/model parity | corridor-departure-source-parity-20261012.json | Both failed exports,719 model entities/all blocks unchanged, units4,36 requests; two geometry/number mutations rejected |
| Real obstacle attribution | corridor-ink-owners-20261012.json | Kitchen/9.0m2 and room-2-width DIMENSION3000 bound the tight source corridor |
| Retained-domain probes | joint-local-conflicts / joint-departure-domains / joint-reverse-directed / joint-corridor-departures receipts | NO_COMPLETE_PLAN; no impossibility proof or accepted export |

Frozen API/DB source SHA-256:
`f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61`.
Failed actual-source trial router hash:
`4024994c4df9e83de6b6d4649263862673abb691c21ab5db63de0585ba694616`.
Retained guard-only router hash:
`6cf53fd2a8474851af4001649e4ae911722101e4a8135a1f04aef7d699ce9c03`.
These are deliberately separate code states, not interchangeable evidence.

## Verification Log

- Explicit canonical workdir; Python runtime
  `scratch/tooling/phase28i-checks/Scripts/python.exe`,
  PYTHONPATH `src/backend;src`, DB seed disabled for pytest.
- Existing annotation module: experimental62 tests,61PASS/1FAIL,490.67s;
  retained-code final63 tests,62PASS/1FAIL,303.49s. Different concurrent loads;
  these wall times are not a controlled performance benchmark.
- Existing drawing-convention, architectural-view and truth-contract modules:
  584PASS,746.53s. No tests skipped and no assertion/tolerance reduction.
- Actual-source replay: exit1, immutable input, no ZIP. Partial DXF is labelled
  `diagnostic-only-incomplete.dxf`, never a current full user deliverable.
- Partial parity reader: exit0. Its first attempt incorrectly required all
  non-router producer hashes unchanged versus a pre-plot-contract replay. Exact
  dxf/truth/drafting historical differences are now explicit, not discarded.
  Five other producers match; source/model/block hashes are compared strictly.
- Scoped Ruff PASS. Existing CI scope checker PASS for annotation/truth modules;
  its verdict is WORKFLOW_WIRING_ONLY_NOT_CLOUD_EXECUTION, not a live test run.
- No new CI stage, paid provider call, image generation, upload or deploy.

## Visual And Runtime Evidence

No new complete package exists, so no new native publish/human review was run.
The earlier native24 fixture proof is not proof for the current actual-house35.
Existing Obsidian complete-house screenshots were not overwritten with a partial
DXF, a smaller fixture or a reference image.

Real E201 target `ba158be1-7148-5ad5-a599-d161a312d4ac` has paper anchor
(172.861474,164.493881)mm. Independently attributed nearby ink is:

- Source room `843d83e4-03a8-4583-9125-aa6995ac2ecc`: Kitchen and 9.0m2.
- `room-2-width` native DIMENSION text:3000, on A-DIMS-F1-PWR.
- After the unchanged1mm clearance, usable vertical interval is
  [164.123301,165.588311]mm, width1.465010mm.

This is an identified local bottleneck, NOT proof that all possible routes are
impossible. Static forward departure can find routes that reversed search marked
inconclusive, but simultaneous36-route compatibility still fails. No source point,
number, font minimum, scale tolerance or obstacle was removed to force green.

## Known Risks

- The retained optional source-leg primitive does not fix E201. Default product
  calls do not yet commit corridor departures; candidate expansion was rejected.
- Room labels already avoid symbols but do not jointly reserve all future
  external leader corridors. Nearest-side placement, dimension ink and routes
  need a coupled plan; more blind retries are not justified by these receipts.
- Next code owners: `_reflow_room_annotations`, `_place_room_label_group` and
  `_draw_rcp_room_paper_callouts` in discipline_dxf_package.py, with pure placement
  helpers. Reposition annotation ink only within valid source room/rail regions,
  keep heights/IDs/text/anchors/physical geometry and every required source.
- Do not change the frozen36 expected inventory or obstacle fixture to hide its
  failure. Any new placement requires independent full-source and native proof.
- No roof/elevation/SLD/panel/sanitary-reference review item is closed here.

## Unverified Items

Current complete house ZIP, all35 native sheets, actual Generate -> Files ->
Preview -> Download, account isolation/owned cleanup, physical plots, Ref80 per
category, same-run CAD/product-PDF/XLSX/BOQ, human editability and engineer approval
remain open. Monthly billing not queried; no hard-cap claim.
External reviewers NOT_RUN per user restriction; Artesia self-review only.
Original goal ACTIVE; no merge, no deployment and no full-phase PASS.

Checkpoint: `scratch/power-corridor-checkpoint-20261012.json`. All required
process handles are terminal. Selected continuation evidence17files2639589logical
bytes, including retained diagnostic failures. Excludes the checkpoint itself,
code/docs, unrelated prior runs and OS-managed temporary files. Actions/GCS
uploaded bytes0, dispatches0, deploys0; monthly billing NOT_QUERIED.
The checkpoint distinguishes final guard-only code from the rejected expansion;
the 584 related-module passes belong to the experimental frozen code state.
Do not collapse these scopes into a current full-suite/live/native PASS.
