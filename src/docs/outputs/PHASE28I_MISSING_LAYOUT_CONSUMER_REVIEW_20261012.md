# Phase 28I Missing Layout Consumer Review

## Task Identity

2026-10-12; Artesia self-review. Canonical worktree
`D:/Linux_Work/SCAFFOLD_canvas_detail`, branch `codex/phase28-engineer-ready-cad`,
HEAD `299a94b6693ba2fc1a2620d8b5be5b0708818763`; inherited dirty changes preserved.
Previous goal turn made progress: measured rail costs and exposed six mapper
failures. This turn repairs the reproduced missing-layout consumer crash, not
the remaining routing or reference-detail failures. Original goal ACTIVE.

## Authority References

AGENTS.md, mandatory pasted-text-1.txt, .planning/STATE.md/ROADMAP.md,
phase28 SPEC/CONTEXT/28I-PLAN, SECOND_BRAIN_AGENT_OS.md,
REVIEW_PACKET_CONTRACT.md, LIVE_ACCEPTANCE_TEST_PROTOCOL.md,
SCAFFOLD_CAD_QUALITY_GATE.md and its canonical skill;
PHASE28I_POWER_RAIL_TRAVEL_REVIEW_20261012.md (including its25-row quality matrix).
Read actual `cad_truth_gate.py` consumers and existing mapper/truth tests.
Live owner: `scratch/test_live_file_open_artifacts.py`: PT-DOC-002 and
Phase28H A-G call `verify_cad_package_truth` on artifact body and require PASS;
PT-DOC-002 also requires exact package hash, run and export identity.

## Acceptance Contract

| ID | Level | Requirement | Verdict |
|---|---|---|---|
| R1 | MUST | Missing architecture/RCP/power/sanitary plan layouts return named failed checks, not KeyError | LOCAL scoped PASS |
| R2 | MUST | Missing wet detail layout returns failed coordinate-parity check at0/90 twists,0/90/37 bearing and subdivisions | LOCAL scoped PASS |
| R3 | MUST | Healthy layouts and existing geometry/text/scale mutations retain their predicates |425-case truth regression PASS |
| R4 | MUST | Public delivered-byte tampering test completes and rejects deleted P-202 | Final current-code1-case mutation test PASS |
| R5 | MUST | Same download-reader rejects missing layouts in actual cached source ZIP even with retained stored proofs | Four controls PASS; baseline remains FAIL |
| R6 | MUST | Live wiring does not accept a stored declaration instead of downloaded bytes | Code inspection and existing CI wiring only; execution UNPROVEN |
| R7 | MUST | Complete current all35/Ref80/physical scale/routing/cross-document/native/live/isolation/human gates | NEEDS_EVIDENCE; not closed by this change |

## Changed Files

- `src/backend/app/services/generators/cad_truth_gate.py`: three local guards
  before accessing required layout: sanitary room context, shared A/RCP/power
  room annotations, and sanitary wet-detail coordinate parity. Record existing
  named check as false with file and sheet, then continue inspecting other
  sheets. No broad exception swallowing, fallback PASS or source mutation.
- Existing `test_phase28i_cad_truth_contracts.py`: five first-stage and twelve
  wet-detail missing-layout controls. Existing healthy/geometry/name/scale
  predicates remain, with DXF write/readback rather than metadata only.
- Owned `scratch/probe_missing_layout_consumer.py`: read one cached source ZIP
  once; four in-memory mutations share that registry. No new export generation,
  no copied-reference images or delivered mutated package.
- New review packet and current plan/state header only; older receipts retained.

## Evidence Matrix

Receipts are under `scratch/`.

| Receipt | Outcome | Scope |
|---|---|---|
| missing-layout-reader-red-20261012.xml |5 FAIL | Reproduced plan reader KeyError before fix |
| missing-layout-wet-detail-red-20261012.xml |12 FAIL | Reproduced detail reader KeyError before third guard |
| missing-layout-truth-regression-final-20261012.xml |425 PASS,0 failures/errors/skips | Full existing truth module with17 new cases |
| missing-layout-delivered-byte-mutations-final-20261012.xml |1 PASS,0 failures/errors/skips | Existing public mutation test, final code |
| missing-layout-cached-consumer-20261012.json | Four controls PASS; baseline FAIL | Actual cached source bytes through public download reader |

Earlier413-case regression and one-case mutation run pass before adding the
wet-detail guard, but are not added as distinct coverage or claimed final code.
The previous full mapper185PASS/6FAIL receipt remains historical; do not infer
a new full-suite185/5 count from one targeted repair.

Actual cached package SHA256:
`fc6e1494143cb14cd4276d69d7f2e0fff9879eb6746c95632aa371f4a25e5e8c`.
Read-only source remains unchanged. Removed A-201, E-201, P-202 and P-701 from
in-memory copies separately, updating the DXF member hash and ZIP bytes while
preserving stored proof bytes. Same reader must reject each with a new named
missing-layout error; model counts1029/1463/1798 remain unchanged by removal.
This is not a passing cached house: its baseline still reports older plot
contracts, missing enlarged power zones, sanitary crop/context and cross-view
geometry discrepancies. Those failures are retained, not waived or hidden.

Final code SHA256:
`4671b31bd856cc3831bd4f45266b2ccd4f6b1199267d4288a50b578b960f93a1`.
Final truth test module SHA256:
`1574d0fb57aae194c03b62cedce36d9eb85a8bf97f99f6084675f7a8c0fe9928`.

## Verification Log

Explicit canonical cwd; Python3.11.9, PYTHONPATH src/backend;src, DB seed off.
Final truth module terminal exit0 in37.90s. Actual cached consumer terminal
exit0; source not regenerated. First public mutation run exit0 in77.65s before
the wet-detail guard; final current-code rerun terminal exit0 in87.15s. Scoped
Ruff and git diff --check PASS. Times are not controlled performance benchmarks.
assert_ci_cad_critical_scope.py PASS: existing required job collects the truth
module once, no deselection/permissive fallback, unchanged15-minute timeout,
no additional workflow job or upload. WORKFLOW_WIRING_ONLY_NOT_CLOUD_EXECUTION.

## Visual And Runtime Evidence

No renderer, calculator, model, dimension, text height or plot setting changed.
No new all35 native images or deployed UI result. Existing Obsidian35 actual
9Oct sheets remain available, not relabeled as current-code proof.
This change lets missing-sheet failures return structured diagnostics to the
same reader used by live file-open; it does not itself execute that live path.

## Known Risks

- The static power-rail target restriction and actual E-20137-request routing
  FAIL remain open. Do not claim missing-layout fix resolves package generation.
- Cached baseline geometry/crop discrepancies need source-versus-reader RCA;
  existing old bytes may not satisfy newer contracts. No acceptance downgrade.
- No arbitrary malformed-DXF exception hardening or every reader was audited.
  Guards cover the three demonstrated access sites only.
- Quality matrix row20 gains local negative-byte controls; all25 requirements
  in the preceding packet retain their partial/NEEDS_EVIDENCE status. No native,
  physical-scale, reference-detail or live acceptance row becomes PASS here.

## Unverified Items

Current complete ZIP, all35 native/Ref80/human review, physical metrology,
same-run PDF/XLSX/BOQ/Canvas, deployed UI/auth/isolation/cleanup and engineer
approval remain OPEN. LOD350 not claimed. No cloud dispatch, Actions/GCS upload,
deploy, commit, merge or billing change. External reviewers NOT_RUN under user
restriction; self-review only. Original goal ACTIVE/NEEDS_EVIDENCE.
