# Current CAD Audit Evidence RCA

Status: LOCAL_AUDITOR_REPAIRED / ORIGINAL_RELEASE_OPEN; Goal ACTIVE/no deploy.

## Executed Result

Initial RED:18FAIL/0ERROR/0SKIP,35.63s,exit1; retain
scratch/phase28i-current-audit-red-20261030.log/.xml. All18exposed real stale
claims, small physical-scale drift, missing readback binding or missing CAD
lane modules. First repair136PASS58.73s; later expanded186PASS/1FAIL108.88s
retained below. Final expanded187PASS101.26s,exit0,no errors/skips/xfail:
scratch/phase28i-current-audit-related-fixed-20261030.log/.xml. Counts overlap,
not cumulative. All added reader tests use actual generated/saved ZIP and
actual independent readers, not core mocks or fabricated Cloud responses.

Actual ordinary CLI: scratch/phase28i-current-audit-actual-cli-20261030.log,
exit1 as required by actual independent qualityFAIL/localFAIL; truthPASS is
kept separate. Retained ZIP at scratch/cad-quality-current-state/
local-declared-probe.zip SHA256
6789a05a2b2a06c9c33c2fde997640e92248d8e39b165bc64d3b16167744251c.
Actual source:2floors,0devices/fixtures/routes/riser_zones/section_lines,
roof=false,site_boundary=false. No invented roof/PDF or actual-API/live claim.

Matrix now13LOCAL_ONLY,5NEEDS_TEST_PROMOTION,6NEEDS_DATA and1separate visual
gate;0PASS_WITH_EVIDENCE. Rows3/11/12/19/24 explicitly retain unexecuted
full-XDATA/style/arrow/combined-layout coverage. Report writing itself cannot
turn these into acceptance. Current matrix pointers resolve actual section12
rows, not frozen old line numbers. Canonical font binds before metrics.
Physical viewport comparison allows only floating arithmetic noise
(relative1e-12/absolute1e-9), not the previous0.5percent engineering band.
Producer geometry, native/print tolerances, numbers and solver budgets unchanged.

Full existing45viewport role/scale/label tests and15audit evidence tests are
now in CAD CI lane. Actual collection3186cases,274assigned to group1,0events,
collect_only=true; this is NOT full execution. Receipt
scratch/phase28i-cad-audit-current-collection-only-20261030.json predates the
final timestamp-only test correction and is an inventory receipt, not a frozen
execution or final-source proof. Fresh collection after tracking sync required.
Full backend mypy245files still PASS; affected Ruff PASS. No production code,
Cloud runtime, workflow deployment, native session or vault gallery changed.
Old raw audit preserved under
scratch/cad-quality-current-state-pre-evidence-repair-20261030/.

## Resume Context

Reread current Goal/AGENTS/STATE/SPEC/CONTEXT/PLAN, quality skill, live/review
contracts, actual vault EOF and exact source. CodeGraph still ranks historical
scratch packaging copies; direct current source and executed imports are
authoritative. Agent RAG returned ctx_6d90931f34_0012,ctx_af21e0e5cd_0001 and
ctx_481516d74e_0036; existing SCALE-AUD-1 RCA was reread. Its old0.5percent
invariant prohibited changing a tolerance to gain PASS. This repair tightens
the audit after actual0.1percent-drift RED; it does not waive any earlier gate.
Installed aether skill references optional governance/REPO_FOCUS.md, which is
absent in this checkout; no freeze policy was invented. Current explicit
Phase28I/user scope remains authority; no UI redesign or external agent used.

The findings/repair order below describe the preserved pre-repair baseline.

## Additional Actual Receipt Comparison RCA

Expanded run phase28i-current-audit-related-20261030.log/.xml:186PASS/1FAIL,
exit1. The added exact-saved-byte reader replay compares two independent
quality receipts. cross_artifact_verifier.py::cross_artifact_verify emits
datetime.now(timezone.utc).isoformat() in its top-level timestamp; the two
reads therefore differ ONLY at quality.cross_artifact.timestamp. This is
declared nonengineering metadata allowed by the current Local/Cloud parity
contract. Compare both timestamp values for valid UTC and compare every
remaining receipt field exactly. Do not normalize numbers, checks, verdicts,
errors, hashes, counts or geometry. No production reader change is warranted.

## Context

Read current AGENTS, Goal attachment, Phase28I scope, CAD quality skill and
section12of SCAFFOLD_CAD_QUALITY_GATE, current audit qualification and actual
source/tests. RAG returned ctx_c8d22f72b1_0000 and ctx_5b3fa4aad1_0010; the
qualification and historical stair25row matrix were reread. CodeGraph context
still ranks old scratch packaging copies for verify_dxf_zip_quality; exact
current src/backend/app/services/generators/cad_quality.py was inspected and
the actual imported function executed. Old scratch code is not authority.

## Actual Source And Runtime Findings

scratch/cad_quality_current_state_audit.py::make_matrix hardcodes claims that
scale bars have presence-only tests, cad_quality.py does not exist and section/
roof/site rendering is unimplemented. It also promotes paired-PDF checks based
on a test function's name, even when no PDF was inspected; several statuses
overstate the measured scope. Live columns imply old unbound file-open proof.
The25doc line references are frozen old line numbers rather than current rows.

Current run_probe generates real declared LOCAL UNIT probe geometry, not an
actual Brief/API house, but throws away the package bytes after shallow parsing
and never invokes current independent quality/truth/font readers. The input is
explicitly marked not_live_product_data; retain that scope, not fake live proof.

Actual diagnostic on current generated bytes, after canonical font preflight:
scratch/phase28i-audit-actual-quality-inspection-20261030.log, exit0 inspection.
verify_dxf_zip_quality returns FAIL/localFAIL because four legacy elevation
sheets ELEV-SOUTH/NORTH/WEST/EAST lack roof_profile/source status; actual
verify_cad_package_truth independently returns PASS. These are different gates,
not interchangeable verdicts. Missing paired floor-plan PDF is NEEDS_EVIDENCE.
Actual composition has two floors, zero section_lines, no declared MEP devices,
fixtures or routes; source geometry gaps cannot become implementation absence.
The ordinary audit must expose the quality FAIL and missing data, not hide it
behind successful report generation or trust the producer's PASS fields.

## Owners And Root Repair

- scratch/cad_quality_current_state_audit.py::run_probe: retain package SHA and
  independent saved-byte font/quality/truth observations alongside actual source
  coverage; never manufacture a PDF or roof to satisfy the report.
- make_matrix: preserve all25requirements and actual viewport mutation checks;
  derive status/evidence from executed readback rather than stale prose or test
  names. Source absent -> NEEDS_DATA; unexecuted check -> NEEDS_TEST_PROMOTION;
  observed violation -> FAIL_CONTRACT; local success never live PASS.
- Existing viewport reader has a0.5percent ratio band despite the Goal's exact
  scale requirement. Add actual small-scale corruption RED before tightening
  this agent audit, without changing producer scale or native tolerances.
- main/report writer: make actual overall parser verdict and local declared
  scope explicit; a contract FAIL must not exit0 as quality acceptance.
- CAD CI lane currently omits test_phase28i_scale_audit_viewports.py. Add the
  full existing module and new audit controls, not only passing cases.

## Acceptance / Verification Order

1. RED actual current matrix against actual generated ZIP: current parser/
   scale-bar availability, no invented Cloud or paired-PDF evidence, current
  25doc row references, missing section/roof/site data distinguished from code.
2. RED actual small viewport-scale corruption with sheet/file/handle diagnostics;
   retain existing40source corruption controls and background-role positives.
3. RED missing CI-module guard, then include full old/new audit modules.
4. Call current independent readers on exact bytes before metric assertions.
   Compare actual quality/truth verdicts and preserve failed criteria. No core
   mocks, skips, generic exception suppression or changed engineering values.
5. Run focused/related tests and actual CLI report; retain its real FAIL when
   the declared probe lacks source. Full current CAD/API/native/exact-SHA CI/
   Cloud/live/Ref80/B1-B10 remain required. No production CAD algorithm change,
   budget increase, invented source, deployment or Goal completion.
