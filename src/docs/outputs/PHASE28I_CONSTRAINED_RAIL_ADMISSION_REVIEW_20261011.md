# Phase 28I Constrained Rail Admission Review

## Task Identity

2026-10-11, Artesia implementation/self-review, existing28I-26.1/26.2.
Canonical worktree D:/Linux_Work/SCAFFOLD_canvas_detail, branch
codex/phase28-engineer-ready-cad, HEAD299a94b6693ba2fc1a2620d8b5be5b0708818763.
Inherited dirty work is preserved. Previous turn made progress by obtaining
terminal full-suite evidence and updating the authoritative checkpoint.
This turn repairs a reproduced admission defect; delivery PROGRESS_ONLY.
Original goal ACTIVE, not narrowed to this helper and not LOD350 closure.

## Authority References

- AGENTS.md and active28I-PLAN/STATE/ROADMAP/28-SPEC/28-CONTEXT.
- Attachment pasted-text-1.txt: section6.5/6.6 drawing grammar and26.1/26.2;
  min plotted text, four-sided ordered bands, no silent omissions, detail overflow.
- src/docs/governance/REVIEW_PACKET_CONTRACT.md and
  src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md.
- CAD quality skill and src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md section12.
- src/docs/outputs/PHASE28I_NEAREST_BOUNDARY_PRIORITY_REVIEW_20261011.md,
  including the conservative25-row matrix. No current live row is approved.
- Existing mapper SLD cases and actual captured paper arguments; exact local
  files supersede stale codegraph/historical test claims. No external reviewer.

## Acceptance Contract

- R1 MUST: do not report rail capacity exhausted merely because flexible labels
  took the only bands that can hold longer names; preserve all source labels.
- R2 MUST: unchanged source positions/names, measured widths, gutter, readable
  heights and deterministic X/Y ordering. Already-feasible allocations unchanged.
- R3 MUST: true capacity exhaustion still fails; omit the repair and the exact
  captured defect must return. Keep mandatory actual36 routing test red if broken.
- R4 MUST: target-case full generation must pass routing/serialized/native/live
  and all original closure gates before complete delivery or deployment.
- R5 MUST: preserve default sanitary/RCP behavior and economical normal CI;
  no larger routing retry count, Cloud timeout or new artifact-upload jobs.
- NON_GOAL: calculator/source/auth changes, smaller fonts or clearance, missing
  labels/fixtures, new generation API, guessed engineering values or LOD350.

## Changed Files

- src/backend/app/services/generators/sanitary_annotation_layout.py: factor
  existing per-label admission into a local function. Only when power opts into
  measured reflow/nearest-boundary and greedy admission fails, retry allocation
  once ordered by statically legal side count, then original admission order.
  The nearest-band rebalance, dimensions and capacities are unchanged. This is
  constrained-first allocation, not a proof that joint leader paths exist.
- src/backend/tests/fixtures/phase28i_power_rail_admission.json: exact capture of
  all26 labels/actual Arial widths/paper bounds from the failing existing mapper
  scenario. It is local scenario evidence, NOT a live API/DB/user-prompt export.
- src/backend/tests/services/test_sanitary_annotation_layout.py: exact captured
  defect, full inventory/anchor/determinism/bounds/spacing checks; one genuine
  capacity-overflow sentinel. Existing tests and failing actual36 remain intact.
- scratch/probe_paper_rail_admission.py: read-only producer hook during the
  existing mapper case; preserves the product exception and hashes the producer.
- scratch/mutate_power_rail_repacking.py: process-only omission plus unchanged
  existing36-placement comparison. No product source is rewritten by mutation.
- This packet and four existing plan/state checkpoint headers: current evidence
  only; previous requirements/history/user comments are preserved.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | exact26 capture and product admission | same source7d432822 rail failure before; complete26 placement after | PASS | placement only |
| R2 | MUST | captured values and independent bounds/order assertions | anchors/names26 retained; reverse input identical;8mm gap; existing36 placement byte-equivalent as canonical JSON | PASS | no current native plot |
| R3 | MUST | omission mutation and genuine overflow test | omission returns the original exact source exception; over-capacity remains rejected | PASS | full critical terminal result below |
| R4 | MUST | unchanged whole-generator mapper case | now passes admission, but E-201 joint routing still FAIL24 at761c5200 | FAIL | complete export/native/live/Ref80 and sibling artifacts |
| R5 | MUST | power-only opt-ins and normal critical modules | full critical315PASS/1 retained FAIL; selected mapper15PASS; no changed CI/retries/uploads | PASS | scoped safeguards only; global acceptance still R4 FAIL |

## Verification Log

Canonical cwd; phase28i-checks Python; PYTHONPATH=src/backend;src,
SCAFFOLD_SKIP_DB_SEED=1, PYTHONIOENCODING=utf-8.

- Probe existing SLD no-solar/no-CT case: exit1,1 FAIL,9.66s. Source7d432822
  is Air-conditioning unit, measured width38.80832196452933mm; plus7mm gutter
  exceeds45mm side rail. Both horizontal bands had flexible names and spare
  vertical slots existed. The previous allocator rejected before rebalance.
- New exact-source regression before fix:1 FAIL/49 deselected,3.03s.
- Initial selection after fix:6 PASS/44 deselected,2.48s; captured26, dense
  horizontal reflow, nearest-boundary priority and retained36-placement checks.
- Omission mutation:1 precise product exception/50 deselected,1.08s; wrapper
  exit0 means mutant REJECTED, not product PASS. Existing36 placement unchanged.
- Same whole-generator SLD case after fix: exit1,1 FAIL,31.35s. The rail
  blocker is cleared, but E-201 routing fails at source761c5200-0706-5973-927f-
  0b3a0366d311 after24 attempts, pending17,6 candidate replans,1 extra route,
  search_exhausted=False. Its target SLD assertions are still not reached.
- Full critical modules: terminal exit1,315 PASS/1 FAIL,316 tests,162.83s.
  No tests skipped/xfail/deselected. The sole failure is the unchanged actual36
  joint routing fixture at9eaa4e89,24 attempts,pending24; it remains required.
- Selected existing mapper checks:15 PASS/170 deselected,6.29s, including
  dense horizontal landings, all four sides/rotation/scale, round-symbol actual
  clearance and RCP geometric rails. This is not full mapper acceptance.
- Scoped Ruff PASS. Full mapper185-test result179PASS/6FAIL from the preceding
  checkpoint is historical for this changed producer, not current broad PASS.

## Visual And Runtime Evidence

No current complete package/native/DWG/AUDIT/plot/Obsidian replacement or live
UI run. The local test scenario and its source-owned labels are not evidence
of deployed real-prompt acceptance. Older35 native images remain unchanged.
The new capture is not fake scenario data and not an engineering authority.

Producer SHA256:6d26087730a1e1cffcd756ec0f2888bbdbf8469fc49812b8ffcc59e8e854d853.
Capture SHA256:509b6d89d0be45a12115e771e535939ec6b48080691ae79f2159498b96e9659c.
Actual36 placement SHA256:747794d6fd0752321a6e73f90435edc5656e3f353ad8f6b7e198516614a4a559.
Prior full frozen API/DB replay binds the old producer hash, so it is not a new
full current-code proof even though this36 allocation is demonstrated unchanged.
Actions/GCS uploads0,dispatch0,deploy0. No monthly billing claim.
All owned verification sessions are terminal; no producer was changed during
the post-fix generator or final critical runs. No current complete CAD published.

## Known Risks

Constrained-first repacking is bounded allocation, not complete bin packing or
coupled path planning. It may still reject a different feasible arrangement;
it never certifies an impossible route. Wider names that cannot fit any legal
band still need source-backed detail/continuation, not shrinking or omission.
Newly admitted labels can expose a later route defect previously unreachable;
this is not complete regression closure. Main E-201 actual36 blocker retained.

## Unverified Items

Full E-201/E-202 joint feasibility and paper collision controls; every mandatory
sheet/category>=80 against actual Ref; complete source roof/facade/section/panel
profiles; useful preferred-scale zones; same-run PDF/XLSX/BOQ/Canvas/Files;
exact-SHA deployment/live UI/account isolation/cleanup; native editing/human/
engineer verdict; GCS consumer/producer/cost ledger closure. Goal stays ACTIVE.
Next couple placement with route feasibility or prove complete source-backed
overflow details, not more fixed attempts or fewer labels.
