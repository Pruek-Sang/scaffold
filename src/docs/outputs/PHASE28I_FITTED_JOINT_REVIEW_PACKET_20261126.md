# Phase 28I fitted roof joints and Batch B

## Task Identity

Artesia, 26 November 2026. Phase 28I roof framing, CAD and PDF. The local worktree is `D:/Linux_Work/SCAFFOLD_canvas_detail`, branch `codex/phase28-engineer-ready-cad`. Its existing uncommitted and untracked inputs are part of this test state. The two original Batch B acceptance assertions still fail.

## Authority References

- `AGENTS.md`, `src/docs/governance/constitution.md`, `src/docs/governance/skill.md`, `src/docs/governance/REVIEW_PACKET_CONTRACT.md` and `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`.
- `.planning/STATE.md`, `.planning/ROADMAP.md`, `.planning/phases/28-engineer-ready-cad-cross-artifact/28I-PLAN.md` and the automatic preliminary design requirements in `src/docs/outputs/PHASE28I_DOCUMENT_INTEGRITY_PROMOTION_RCA_20261114.md`.
- `src/docs/SECOND_BRAIN_AGENT_OS.md`, `src/docs/50_LLM_WIKI/CAD_DOCUMENT_SKILL_ROUTING.md`, `src/docs/SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md` and `src/docs/policies/THIRD_PARTY_2D_REFERENCE_POLICY.md`.

## Acceptance Contract

1. R1 MUST locate each physical member face from the frozen cut schedule and report signed forces and moments at that face and at the gross bearing centroid for every load combination.
2. R2 MUST bind any rating to the actual roof, full frame basis, interfaces, restraint assumptions and supporting source bytes. Missing data, exceeded limits and discrepancies in saved results must remain visible.
3. R3 MUST preserve earlier run semantics and the separate drainage, PDF pairing and A6 checks.
4. R4 MUST pass the original paired and unpaired Batch B gates before release.

## Changed Files

Paths below are under `src/backend/`. Changes cover a subset of the existing worktree.

| Owner | Files | Change |
| --- | --- | --- |
| Calculations | `app/services/calculators/roof_section_fit.py`, `roof_frame_analysis.py`, new `roof_fitted_joints.py`, `roof_connection_welds.py` | Introduce opt-in fitted faces, contact centroid reactions, whole-joint assessments and printable disclosures. |
| New Run | `app/services/calculators/roof_framing_draft.py`, `roof_framing_search.py` | Select an immutable schedule by roof or matching catalog revision and propagate incomplete checks. |
| Delivered drawings | `app/services/generators/roof_drainage_model.py`, `cad_package_contract.py`, `drawing_sheet_scorecard.py`, `dxf_architectural_views.py`, `dxf_section_elevation_views.py`, `dxf_generator.py`, `section_pdf_projection.py`, `elevation_generator.py`, `roof_plan_generator.py` | Evaluate the structural source at each roof and replay the saved drawing model. |
| Tests | `tests/unit/test_phase28i_roof_frame_analysis.py`, `tests/unit/test_phase28i_roof_framing_draft.py`, `tests/integration/test_phase28i_roof_framing_delivery.py`, `tests/generators/test_batch_b_source_dims.py` | Signed analytical beam, published source integrity, catalog selection, old/new run downloads and original Batch B fixture with its existing cut lengths. |

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
| --- | --- | --- | --- | --- | --- |
| R1 | MUST | Frame and fitted-joint report | Analytical two-end beam and independent arithmetic on the ZIP for 154 ends and all four heads, G and UP | PASS | Equivalent actions assume the declared frame releases and restraints. |
| R2 | MUST | `assess_fitted_joints` and the saved reader | Off-centre contact, incomplete and overloaded assemblies, wrong roof, frame mutation, and altered schedule/document bytes | PASS for tested controls | Production Batch B has zero issued assemblies and zero complete bearing envelopes. |
| R3 | MUST | Existing fit versions, separate hydraulic evidence and PDF pairing | See verification log and runtime receipts | Local scope only | Hosting and native CAD remain unverified on this state. |
| R4 | MUST | Original two named assertions | Both fail on four elevations and ROOF-PLAN | FAIL | Assembly and support resistance evidence still missing. |

## Rated source and remaining inputs

The new report retains load-case vectors in global order Fx, Fy, Fz (kN), Mx, My, Mz (kN·m). They act on the assembly at each fitted face and at the bearing centroid. The independent readback uses the physical offset and checks the moment change with a cross product against the delivered axis-node results. The stiffness, distributed loads and restraints still belong to the declared frame idealisation.

The supported fixture uses S355 RHS 200 × 100 × 6.3 mm, 77 members and 42 nodes. Ninety-two of 154 ends have nonzero setback, up to 373.22 mm. Gross member envelopes show zero overlaps. Grouping interfaces by member roles and presence of a column head gives seven families. Each of the four heads has 20,000 mm² gross contact. Two carry about 50.29 kN compression in G and 8.97 kN uplift in UP. The other two carry about 12.95 kN and 0.94 kN respectively. The per-case file retains transverse forces and all moments.

To verify this design, select a detail for each family and bind its geometry to every occurrence. Include the actual RHS wall and grades, connector and plate geometry, welds or fasteners and their arrangement, contact and anchors at each column, installation geometry and restraint behaviour. Provide the applicable simultaneous strength domain and service criteria for the governing combinations, including how the cut offsets transfer force. Different joints in the same family can have different orientations, cuts and load cases. Sources can be a matching published assembly or documented design calculations with traceable assumptions.

For the supported software method, an issued schedule uses schema `scaffold.roof_simultaneous_joint_envelopes/1`. It explicitly defines a signed linear interaction envelope across all actual interfaces at a node. It is suitable only when that domain is substantiated by the source. Other interaction models need their own verified implementation. Register the schedule as `app/assets/roof_joint_ratings/<schedule-sha256>.json` and preserve each cited engineering document at `app/assets/roof_joint_ratings/documents/<document-sha256>`. Select through `gravity_analysis.joint_rating_catalog` or `joint_assessments_by_roof`. Full physical bearing geometry and signed contact limits are also required. The positive analytical fixture uses temporary calibration records confined to the test.

## Reference applicability

- IngeTrazo's pinned Yanque drawing D02 is a dimensioned 1:20 bench and pergola. Its 2 × 4 in rectangular tube has a 2.5 mm wall. The sheet has no applicable Batch B resistance schedule. [Upstream drawing](https://github.com/ingelibre/ingetrazo/blob/6be29fe437a7cd992d4e079f71720821b25216b9/examples/banca-pergola-yanque.pdf)
- Lapin models eaves, apex and secondary steel connections, with plates, bolts, welds, anchors and adjustable end cuts. Its defaults select dimensions by profile. Its analytical exchange can carry an end offset for axes that do not meet. Neither guide supplies a verified simultaneous envelope for these seven applications and four actual column heads. [Steel connections](https://lapinbim.com/docs/steel.html) · [Analytical export](https://lapinbim.com/docs/import-export.html)

## Verification Log

Evidence directory relative to the worktree is `scratch/acceptance-runs/phase28i-fitted-joints-20261126`. `source-freeze.json` records source and dependency inputs. Commands below run in `src/backend` with the worktree dependencies. API tests used the isolated loopback PostgreSQL instance.

- `py -3 -m pytest` on the frame analysis, framing draft, framing search, member calculations and drainage delivery unit modules. Exit 0, 258 passed. See `regression.xml`.
- `py -3 ../../scratch/acceptance-runs/phase28i-fitted-joints-20261126/inspect_batch_b.py --read-saved`. Exit 0. Independent check from the saved CAD and paired PDF, including all member ends and bearing centroids. See `batch-b-joint-readback.json`.
- `py -3 -m ruff check` on the affected product and test files, and `py -3 -m mypy --follow-imports=silent` on the 15 affected product modules. Both exited 0.

## Visual And Runtime Evidence

The complete-source two-support calibration now passes through the CAD sheet
fitter and the A7 PDF generator. Before the correction, the fitter required
the unresolved-structure annotation even for a fully assessed roof
(`analytic-delivery.xml`). `app/services/generators/discipline_dxf_package.py`
now takes the assessed frame binding on the roof boundary into account.
The saved drawing checker independently verifies that digest. The calibration
reads the resulting DXF on all five layouts, the delivered model, and the
actual PDF. Removing the binding from the DXF is detected. See
`analytic-binding-corruption.xml` and `analytic-delivery-a7.xml`.
`conditional-plot-final.xml` records 74 local passes including both A6
replays and the two outstanding original failures on this change.

`batch-b-cad.zip`, `batch-b-floor-plan.pdf` and `batch-b-joint-readback.json` form one generated original-fixture package. Both original overall verdicts are FAIL. Their separate pairing checks return PASS and NEEDS_EVIDENCE respectively. The local API returned separate roof-plan PDFs and CAD ZIPs for the analytic weld calibrations. See `pytest-downloads/`.

## Known Risks

Changing the cut or the supporting face changes the moment even for an unchanged force. Check signed reversal, mirrored ends, face orientation and support position. Changes to the model, source schedule, support, or restraint invalidate a rating. Older reports must replay at their original datum. PDF, elevations and plan must each use the assessment for their own roof. A wrong classification of applicable loads or a wrong engineering input remains a design risk even if the bytes match.

## Unverified Items

No matched Batch B whole-assembly ratings, physical connector fit or applicable full bearing resistances have been verified. A cleared preliminary source marker is not construction approval. No current hosted CI, deployment, live acceptance or native AutoCAD inspection is claimed.
