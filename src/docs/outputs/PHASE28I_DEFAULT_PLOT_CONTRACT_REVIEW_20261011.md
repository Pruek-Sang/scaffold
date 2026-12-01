# Phase 28I Default Plot Contract Review

## Task Identity

2026-10-11; Artesia self-review. Canonical worktree
`D:/Linux_Work/SCAFFOLD_canvas_detail`, branch `codex/phase28-engineer-ready-cad`,
HEAD `299a94b6693ba2fc1a2620d8b5be5b0708818763`; inherited changes preserved.
Original goal ACTIVE. LOCAL_PARTIAL only, not full Phase 28I or LOD350 acceptance.

## Authority References

- AGENTS.md, .planning/ROADMAP.md, .planning/STATE.md, active 28-SPEC.md,
  28-CONTEXT.md and 28I-PLAN.md.
- Required attachment: C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt.
- SECOND_BRAIN_AGENT_OS.md, REVIEW_PACKET_CONTRACT.md,
  LIVE_ACCEPTANCE_TEST_PROTOCOL.md and the canonical CAD quality gate.
- PHASE28I_NATIVE_PUBLISH_PRECISION_REVIEW_20261011.md.

## Acceptance Contract

| Requirement | Scope | Result |
|---|---|---|
| R1 | Generated layouts save High Quality Print and installed landscape A3 media | LOCAL PASS |
| R2 | Geometry, calculations and source proofs unchanged by device/media changes | LOCAL scoped PASS |
| R3 | Native reopened DWG settings checked for every contracted layout before publish | LOCAL PASS |
| R4 | Final consumer rejects wrong source plot settings even with matching clean-view receipt | LOCAL PASS |
| R5 | No scale-tolerance relaxation; retain actual-house routing failure | LOCAL PASS; full export FAIL |
| R6 | Measure owned evidence; no extra cloud jobs/uploads/deploy | LOCAL PASS; monthly billing unproven |
| R7 | Actual-house35, Ref80 per category, same-run all documents, live/isolation/cleanup, human editing and engineer approval | NEEDS_EVIDENCE; not complete |

## Changed Files

- dxf_generator.py: default `AutoCAD PDF (High Quality Print).pc3` and
  `ISO_full_bleed_A3_(420.00_x_297.00_MM)`; paper geometry/scale unchanged.
- cad_truth_gate.py and cad_rendered_drafting_gate.py: independently require
  exact saved device/media. Wrong media is not accepted as a declaration.
- run_native_autocad_gate.ps1: read saved settings through ACAD_LAYOUT dictionary
  after reopen; verify exact contracted sheet inventory before publishing.
  No extra native stage, SECURELOAD relaxation, user PC3 edit or downloaded SDK.
- NativeCadPublisher.cs: bounded installed-media query with transient plot
  settings. Unsafe all-layout DB transaction candidate removed.
- assert_live_acceptance_evidence.py: inspect bound source DXF for every sheet;
  reject `CAD_NATIVE_SAVED_PLOT` failures before presentation acceptance.
- Existing drawing-convention, truth-contract and live-contract tests extended;
  no new CI job or duplicated house-generation suite.
- Bounded scratch probes/readers, checkpoint and documentation headers.

Engineering model/calculators, product PDF/XLSX business logic, API/auth and
source geometry were not changed by this plot-contract repair.

## Evidence Matrix

Checkpoint: `scratch/canonical-media-plot-contract-checkpoint-20261011.json`.
SHA-256: `4cabfd8595ac1510ed30c08d831afdc74583623223e38ab6731c386be8aa764a`.
Current scenario-1 ZIP SHA-256:
`8687f62de442338bd78104413d9489851d39506bacdd1c29d3057af8d0ddf799`.

| Proof | Evidence | Result / boundary |
|---|---|---|
| Producer/checker red -> green | canonical-plot-media-red / green XML | 8FAIL/3PASS -> 11PASS |
| Critical regression | canonical-plot-media-critical-20261011.xml | 636PASS/1 retained actual36 routing FAIL; no skips |
| Final consumer controls | canonical-media-final-consumer-final-20261011.xml | 194PASS; local tests, not cloud execution |
| Independent wrong-source controls | canonical-media-final-consumer-red-v2-20261011.xml | 3 expected FAIL / 11PASS; matching clean-view receipts do not hide wrong media/device |
| Source parity | canonical-plot-media-parity-20261011.json | Four existing scenarios, 18 DXFs, 72 mutation controls; six source proof members byte-identical |
| Native roundtrip/readback | canonical-plot-media-native-readback-20261011.json | A8/E9/P7 = 24 sheets; drafting/scale/sanitary cells PASS |
| Saved default device, no override | canonical-media-saved-device-readback-20261011.json | P701 only; 170mm -> 169.978901mm; original 0.05mm tolerance |
| Native wrong saved media | acceptance-runs/canonical-media-native-reject-old-v3-20261011 | Rejects P-000 generic ezdxf media with precise saved-plot error |
| Native healthy saved layouts | acceptance-runs/canonical-media-native-saved-green-20261011 | All seven P layouts checked using native dictionary reader |

All evidence paths above are under scratch/. Native24 is an existing local
fixture package, NOT the current actual-house35 complete output or live UI proof.

## Verification Log

- Four critical existing modules: 637 tests; 636 pass, one failure. Actual
  source 3b968cfb-d9b8-5c8f-9a63-8b66152c62de remains blocked by
  5166f3a9-0a43-5d18-bd89-235bbdce6f68; 24 attempts, pending26, replans3,
  extra2, search_exhausted=False. This is not converted to PASS/skipped.
- Existing four variation exports pass and generator files remain unchanged
  during probes. Parity normalizes only proven writer timestamps, not writer
  version, engineering numbers, geometry or model units. Header comparisons
  exclude only explicit volatile creation/update times and GUIDs.
- Mutation controls change model LINE, numeric TEXT, writer version and
  INSUNITS. All 72 controls must reject.
- Final consumer wrong-device/media/missing-media controls serialize a new DXF
  and recompute its matching clean-view receipt before checking rejection.
- Scoped Ruff and CI critical-scope wiring checks pass; static wiring is not
  proof that cloud tests executed.
- Initial native C# candidate crashed; second candidate used unsupported
  layoutlist. Neither is valid negative acceptance proof. Both were removed;
  failed logs retained. Third dictionary-reader rejection is the valid control.
- Initial stale-hash consumer controls were invalid negative proof and were
  replaced with bound matching-receipt controls. stdout/stderr test-capture
  mistake was repaired without weakening the consumer predicate.

## Visual And Runtime Evidence

Native AutoCAD open/AUDIT/save/reopen/AUDIT and managed publish were completed
for A8/E9/P7. Reopened saved device/media settings are now validated before
publish; native publication and direct default-device plotting are distinct
proofs. Direct default-device no-override proof covers P701 only, not all24.

P701: native vector endpoints errors 0.017730mm / 0.018149mm; transverse wall
separation expected6mm -> 6.000753mm; 200mm bar -> 199.993241mm.
MediaBox 420.158333 x 297.038889mm at unchanged 0.25mm paper tolerance.
P702 native managed plot expected168mm -> 167.968074mm.

Obsidian latest complete actual-house images remain the 2026-10-09 generation
posted on 2026-10-10. Do not replace them with a smaller fixture or claim they
are the current complete code output. Reviewed image A401 still visibly has
incomplete storey/slab/roof source; E602 still declares unknown physical way
map, main device type/poles and bus rating. Existing comments are not resolved
by this plot-contract repair.

## Known Risks

- Actual-house E201 full36 joint placement/routing still FAIL; no fresh complete
  current house package. Next work is joint-layout feasibility, not more blind retries.
- Ref80 per-sheet/category is unproven. A301/A401/A501/A502 material, opening
  and assembly detail; E201/E202 routing/labels; E601 protection clarity;
  E602 physical slots/protection source; P211/P212 layout remain open reviews.
- No blanket numeric safety approval. Same-run CAD/product PDF/XLSX/BOQ
  full parity and engineer verification remain open.
- Original CAD quality 25-row mapping is not refreshed by this repair. Native
  PDF/DXF fixture parity is not sibling product-PDF parity. Roof/section source
  gaps remain NEEDS_DATA; visual resemblance is a separate acceptance gate.
- Native image ordering above nine layouts still needs explicit inventory
  proof; this 24-sheet package has each discipline at nine or fewer layouts.
- Evidence includes failed probes; local storage is not monthly GCS bill/cap proof.

## Unverified Items

Current SHA deploy/live Generate -> Files -> Preview -> Download, account
isolation and owned cleanup; actual-house35 native/human editing; Ref80 every
mandatory category; full same-run document truth; engineer approval: OPEN.
External reviewers NOT_RUN under user restriction; Artesia self-review only.

Measured owned local evidence: 265 files / 23,543,116 logical bytes, including
selected default-device/media trials and failures. Excludes this receipt,
unrelated prior runs and OS-managed temporary files. Actions uploads0, GCS
uploads0, cloud dispatches0, deploys0. Monthly billing NOT_QUERIED; no hard-cap
claim. This remains LOCAL_PARTIAL / full-phase NEEDS_EVIDENCE.
