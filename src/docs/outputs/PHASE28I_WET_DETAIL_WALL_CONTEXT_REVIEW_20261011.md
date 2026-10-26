# Phase 28I Wet Detail Wall Context And Numeric Review

## Task Identity

2026-10-11; Artesia; canonical worktree
`D:/Linux_Work/SCAFFOLD_canvas_detail`, inherited dirty branch
`codex/phase28-engineer-ready-cad`. Scoped verdict: FAIL / NEEDS_EVIDENCE.
This report supersedes the previous checkpoint only for the candidate wall
selection/oracle change. It does not overwrite previous frozen receipts.
Original goal ACTIVE; no commit, push, deploy or evidence upload in this review.

## Authority References

- `AGENTS.md`; `.planning/STATE.md` and phase `28I-PLAN.md`.
- Mandatory attachment `C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`.
- `src/docs/SECOND_BRAIN_AGENT_OS.md`.
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md` and CAD quality gate.
- Previous `PHASE28I_NATIVE_CROP_SOURCE_CONTEXT_REVIEW_20261011.md`.
- Actual Obsidian A-401, E-602 and P-211 notes and latest available images.
- BIMForum 2025 Part I, page 17:
  https://bimforum.org/wp-content/uploads/2026/01/LOD-Spec-2025-Part-I-Official.pdf

## Acceptance Contract

1. R1 MUST retain intersecting physical source walls regardless of room ownership,
   without importing partial neighboring furniture or changing source geometry.
2. R2 MUST independently reject deleted, shifted or nonplotted required wall ink.
3. R3 MUST pass the existing four-scenario matrix, including subdivided/rotated
   detail crops; do not weaken a failure to get a green receipt.
4. R4 MUST verify actual native wall scale in two axes before closure.
5. R5 MUST distinguish retained formula/source parity from latest all-document,
   engineering authority, Ref completeness and live acceptance.
6. R6 NON_GOAL certify LOD350, construction safety or full Phase28I completion.

## Changed Files

- `src/backend/app/services/generators/discipline_dxf_package.py`: candidate
  `_wet_room_detail_source` wall selection uses intersection, independent of
  owner room; continuous source wall ink is clipped by the viewport.
- `src/backend/app/services/generators/cad_truth_gate.py`: candidate detail parity
  compares parent wall context against actually plotted target geometry.
- `src/backend/tests/services/test_phase28_mep_dxf_mapper.py`: source immutability,
  neighbor-owned wall selection and independent hidden/deleted wall controls.
- This report and four status headers: preserve the new FAIL and old evidence
  boundaries. No Obsidian comments, references or image bytes changed.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Existing selection test extended | One targeted control PASS, source DXF tags unchanged | PASS | Narrow local case only |
| R2 | MUST | Actual serialized DXF mutation controls | 12 controls plus selection = 13 PASS | PASS | Not yet promoted to normal critical CI selection |
| R3 | MUST | Existing variation capture, unchanged producers | Scenario 2 P-701 reports source wall edges 5 / plotted 4 | FAIL | Subdivided crop boundary relevance requires repair/revalidation |
| R4 | MUST | Previous frozen native readback | P-701/P-702 two-axis wall proof FAIL | FAIL | No new native run for candidate package |
| R5 | MUST | Retained calculation checkpoint + Obsidian source DXF | Formula truth PASS; authority NEEDS_REVIEW; latest all-doc OPEN | NEEDS_EVIDENCE | Full current same-run/live proof absent |
| R6 | NON_GOAL | No LOD350 or construction-ready claim | Scope retained | NOT_APPLICABLE | None |

## Verification Log

All test commands use the canonical worktree and its existing Python tooling.

- Selection red: `scratch/wet-detail-wall-ownership-red-20261011.xml`, 1 FAIL.
- First green attempt failed because DXF writer changes document GUID per save;
  source immutability now compares actual entity DXF tags instead.
- Selection controls: `scratch/wet-detail-wall-ownership-controls-20261011.xml`,
  1 PASS. No source geometry/tag edits.
- Oracle red: `scratch/wet-detail-wall-oracle-red-20261011.xml`, 4 PASS / 8 FAIL;
  deletion and plot visibility mutations exposed false acceptance.
- Final focused controls: `scratch/wet-detail-wall-final-controls-20261011.xml`,
  13 PASS, 2.53 s; exit 0.
- Oversized subdivision: `scratch/wet-detail-wall-subdivision-20261011.xml`,
  1 PASS, 16.15 s; exit 0.
- Required critical modules: `scratch/wet-detail-wall-source-critical-20261011.xml`,
  352 PASS / 1 FAIL, 183.86 s; exit 1. Retained actual 36-label power routing
  exhausted 24 attempts; not waived or skipped.
- Existing four-scenario capture:
  `scratch/wet-detail-wall-source-variation-20261011/`, exit 1, 109.23 s.
  Only scenarios 1 and 2 reached capture. Do not report four variations PASS.
  Receipt proves producer hashes stayed unchanged during the run.
- Scoped Ruff passed for the three candidate code/test files before capture.
- No new native session launched. All three owned pytest/capture sessions
  terminated; no required process left running at reporting time.

Captured producer SHA256:

- discipline: `a0e26efe788ea120bf7da031df423183cfcdc420590af9574d026aa3df43b162`
- truth gate: `bb299c069ba6b70214829a7171b701f7e0b0d629354414432a01a1c391e0aa7b`
- drafting gate: `2bf31e30193b3d41baa5b569ec9e237a7c42c5c2601e0c19c659d5a9433ee544`
- DXF generator: `45be031a68a521c42cc7e3b89e916b1107043ef30b1abbd9197ad5fe3e5c7e8c`

## Visual And Runtime Evidence

Re-read actual Obsidian latest available notes and visually inspected A-401 and
E-602 native PNGs. These are generated 2026-10-09 and published 2026-10-10,
not candidate code output. Their source E-ELECTRICAL.dxf was parsed directly:

- E-602 connected A/B/C = 8811.76 / 8812.69 / 8805.88 VA; sum 26430.33 VA.
- Demand A/B/C = 8271.76 / 8524.69 / 8193.88 VA; sum 24990.33 VA.
- E-601 shows the same totals at one decimal: 26430.3 / 24990.3 VA.
- Main type/poles, bus rating and physical ways still need authoritative input.
  Matching totals do not establish complete protection or panel installation.

Retained `scratch/sanitary-section-checkpoint-20261009.json` hash revalidated:
`54e3f71f1d60f880365392f050aac22dcddb604062bb6dc0f678662a64542d02`.
Its final `calculation_truth` (not historical `previous_audit`) has independent
recompute electrical22 / sanitary1 / structural1 / BOQ99 PASS with no errors.
Engineering final status remains NEEDS_REVIEW; same-run all documents OPEN.

The previously frozen native 24-sheet drafting PASS is not current wall-change
proof and is not a Ref-detail similarity score. P-701/P-702 native-axis proof
was FAIL even in that previous capture.

## Known Risks

- New parent-wall oracle fails a legitimate generated subdivision candidate.
  Diagnostic scenario 2: P-701 source crop excludes an end cap which the wider
  actual viewport can include. Expected wall relevance currently uses parent
  room context plus viewport, not the declared source subdivision. Treat this
  as an unresolved crop/oracle boundary finding, not a proven numeric scale
  mismatch or a confirmed physical-wall omission in the final plot.
- Source-wall bboxes are not full HATCH-fill/topology metrology. Do not infer
  all material fills or arbitrary-angle wall coverage from these controls.
- The new controls live in the mapper module, absent from the normal required
  critical pair. Existing live truth-reader wiring is not evidence of deployed
  execution of this candidate version.
- No global regression-free claim: actual power routing still FAIL and the
  variation matrix no longer passes this candidate gate.

## Unverified Items

- Repair source-subdivision relevance independently, retain mutation rejection,
  then rerun the existing variations before any candidate acceptance.
- Promote cheap controls into existing required CI scope without duplicate
  generation, new jobs or extra artifact uploads.
- New native two-axis metrology, actual full-house ZIP, all Ref categories >=80,
  same-run PDF/XLSX/BOQ/Canvas, deployed UI/isolation/cleanup and human editing.
- Known Ref/detail gaps: A-401/A-501/A-502 complete assemblies/material/opening
  projections; E-601 branch spacing and device authority; E-602 physical layout
  and panel authority; actual E-201/E-202 routing; P-211/P-212 composition and
  leaders; wet-detail wall/crop proof. Other sheets are not certified by omission.
- LOD350 requires measurable accurate 3D components AND interfaces for
  construction-level coordination. Shared openings, slabs, roof assemblies,
  penetrations, supports, clearances, equipment authority and clash/coordination
  verification are still required. More 2D shading alone does not close these.
- Actions/GCS bytes uploaded this continuation: 0. No expensive cloud run or
  deployment was started; required proof was not deleted to hide failures.
