# Phase 28I CAD Readability Hard-Fail Review Packet

## Task Identity

Worker: Artesia. Date: 2026-10-07. Phase: existing 28I-21--38.
Worktree: `D:/Linux_Work/SCAFFOLD_canvas_detail`; inherited dirty files retained.
Status: LOCAL_ONLY / NEEDS_EVIDENCE, not Phase closure or LOD acceptance.

## Authority References

- `AGENTS.md`; `.planning/STATE.md` and Phase 28 `28I-PLAN.md`.
- Authoritative goal attachment: `C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`.
- `src/docs/outputs/PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`.
- `src/docs/SECOND_BRAIN_AGENT_OS.md` and `src/docs/SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md`.
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`.
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.

## Acceptance Contract

R1 MUST: independent callout paths cannot overlap as an ambiguous shared trunk,
including the initial segment. Merely touching at a common endpoint remains valid.
R2 MUST: a detected text overlap or plotted text below 2.5 mm cannot be diluted
by increasing the number of otherwise readable labels. Per-sheet/category 80
remains a detail threshold, not permission to accept these critical defects.
R3 MUST: failures identify the file/sheet, defect class and available instance
examples. Original geometry, engineering calculations and scale remain unchanged.
R4 MUST: local code uses the existing native/live report consumer; deployment
must later prove the changed reader executed on the selected downloaded bytes.
NON_GOAL: this change does not create new house geometry, fix all renderer
collisions, certify native printed text, close source gaps or raise LOD.

## Changed Files

- `cad_rendered_drafting_gate.py`: remove initial-segment overlap exemption;
  hard-fail detected small/colliding text and crossed/overlapping leaders;
  add sheet-qualified IG-CRIT diagnostics.
- `test_phase28i_cad_truth_contracts.py`: extend existing cases with clean
  dense-label baselines, actual DXF mutations and endpoint-touch positive control.
  Synthetic PNGs here test gate mechanics only, not native visual acceptance.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Shared first segment incorrectly passed before fix | Retained red and corrected shared-trunk/endpoint tests | LOCAL verified | Real current package/native proof open |
| R2 | MUST | 24 non-overlapping labels let one corrupt label pass before fix | Clean baseline first, then overlap/size mutation must FAIL | LOCAL verified | Every changed native layout still required |
| R3 | MUST | IG-CRIT-TEXT-OVERLAP, TEXT-SIZE, ANCHOR-CROSSING, ANCHOR-TRUNK | Test assertions inspect actual error strings | LOCAL verified | Full per-component plotted error mapping open |
| R4 | MUST | Existing workflow invokes build_cad_rendered_drafting_evidence.py, importing this reader | Code-path inspection only | UNPROVEN live | No current deployment/job receipt |

## Verification Log

Python: isolated `scratch/tooling/phase28i-checks/Scripts/python.exe`.
Cwd: `src/backend`; `SCAFFOLD_SKIP_DB_SEED=1` disables role seed only;
these tests are not API/DB/isolation evidence.
Receipts under
`scratch/acceptance-runs/phase28i-panel-workbook-print-20261005/support-word-wrap-20261007/`:

- `cad-scale-drafting-baseline.xml`: 98 PASS, 10.52 s.
- `cad-shared-trunk-red.xml`: 1 FAIL / 1 PASS; initial trunk escaped detection.
- `cad-shared-trunk-regression.xml`: 99 PASS, 11.23 s after overlap fix.
- `cad-text-clean-baseline-red.xml`: 2 FAIL / 2 PASS; both clean dense
  baselines pass, but subsequent collision/undersized mutations incorrectly pass.
- Earlier `cad-text-dilution-24-red.xml` is NOT valid dilution proof: diagnostic
  readback found the added OK labels themselves collided. Retained for history;
  replaced with clean numeric-label baselines and explicit baseline PASS checks.
- Pinned Ruff 0.15.22 and scoped git diff --check: PASS.
- Final combined regression receipt: `cad-readability-hard-fail-regression.xml`.
  250 PASS, zero failures/errors/skips, 211.75 s. Covers truth contracts,
  sanitary annotation layout, CAD foundation and architectural DXF views.
  Final diagnostic-string assertions were added after this run collected;
  `cad-readability-final-focus.xml` reran those exact six cases: 6 PASS,
  3.25 s, zero skips. Do not mislabel collection timing as full-suite coverage
  of assertions added afterward.

## Visual And Runtime Evidence

Tests mutate real serialized DXF entities; no placement algorithm is called
to decide expected outcomes. Render images in these unit cases are synthetic.
No new AutoCAD/Excel print, user screenshot or deployed UI proof this turn.
No Actions/GCS uploads, cloud runs or external downloads this turn.

## Known Risks

Historical sheets previously tolerated by ratio scoring may now FAIL. This is
an intentional contract correction, not a reason to lower the gate. Inspect
the exact failing layout and fix the actual placement/source issue. The same
native report builder is already called by the post-deploy workflow, but
local code-path availability is not proof of cloud execution.

## Unverified Items

Full A/P/E per-part details, actual native scale/text/leader association,
selected-run Brief-to-output truth, current-SHA deployment, live Files/Download,
isolation/cleanup, evidence storage migration and final human review remain open.
No PASS claim for complete CAD, PDF/XLSX or the wider Phase 28I goal.

## Source Hashes

SHA-256 at this checkpoint:

- Gate: `552b1d5feddcca26129bf339723f7fb2eb1d93d6f4dd2be979720abe36e7be71`.
- Test: `a85d0afcddfbd313053b112adc45c5ba47914847046873b9773a0e4328955362`.
