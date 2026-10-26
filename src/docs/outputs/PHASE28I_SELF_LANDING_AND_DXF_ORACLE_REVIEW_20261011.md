# Phase 28I Self-Landing And Serialized DXF Oracle Review

Date: 2026-10-11. Worktree: D:/Linux_Work/SCAFFOLD_canvas_detail.
Acceptance: LOCAL_PARTIAL / NEEDS_EVIDENCE. Original goal remains ACTIVE.
Artesia implementation and self-review; no external provider reviews.

## Acceptance Contract And Scope

Keep source IDs, coordinates, names, scales, fonts and engineering values.
An individual landing cannot double back or cross its own leader. Independent
DXF readback must reject that ink, not merely trust a routing declaration.
All36 actual E-201 leaders, complete native/Ref80 and same-run/live gates remain
mandatory. A one-source diagnostic cannot satisfy the whole-sheet requirement.

## Findings And Implementation

1. Actual captured E-201 preferred geometry for Receptacle outlet R-C-04-3,
   device c04ef5ad-8cb6-58b7-bec2-7f4fa36a3564, doubles back over its own4mm
   bottom landing. Source WCS anchor remains6750,312.5mm. Previously both
   legacy and power routing accepted such a preferred path; red tests prove it.
2. orthogonal_annotation_route.py rejects self-overlapping preferred paths.
   A* treats the final landing as reserved ink: approach may touch its start
   only, not cross its interior or return along it. Existing static/circular
   clearance and exploration ceiling remain unchanged. No model access added.
3. The power-only joint candidate prepass from the preceding work is now
   locally verified: bounded MRV/forward checking chooses compatible proven
   alternatives before greedy routing. Crossing-path mutation is rejected by
   independent segment clearance. Real full36-request feasibility/performance
   remains UNPROVEN; do not promote the synthetic fence test to house acceptance.
4. cad_rendered_drafting_gate.py previously compared different leaders only.
   It now independently reads each serialized polyline's own segments and
   reports self crossing/overlap through existing critical anchor metrics.
   Test negative controls first produced false PASS for corrupted DXF; fixed
   readback rejects both while a normal bent leader remains PASS. No placement
   helper is imported by the oracle.
5. The existing Cloud native job calls scratch/build_cad_rendered_drafting_
   evidence.py, which imports this gate (.github/workflows/ci-cd.yml:1572).
   This is an existing consumer, not a new parallel API or test pipeline.
   Cloud execution of the changed check is NOT_RUN, not assumed PASS.
6. Frozen replay/independent reader now require an explicit source path and
   enforce captured E-201 bounds. Optional single-source diagnosis explicitly
   reports1 of36 and never receives a full inventory acceptance label.

## Bound Evidence

All paths below are under scratch/.

| Receipt | Result | SHA-256 |
|---|---|---|
| joint-self-dxf-oracle-final-regression-20261011.xml | 304 PASS,0 errors/skips,55.18s | 8161e6c33e504d0dc48f0400103bef9c3a6f7c8212b4900c50c35eee2e8c597e |
| joint-self-dxf-final-rotation-scope-20261011.xml | 19 PASS,166 deselected,9.38s | 2179c18e792241b7e1b67831ad4d59df6b9a91de1f527a63dee13ed3214fc3a7 |
| joint-landing-backtrack-red-20261011.xml | 2 reproduced FAIL before producer fix | 071b7db253c1738494c31826672031bf504ff2d116487b8a76f29fc9bd3f7216 |
| dxf-self-leader-oracle-red-20261011.xml | 2 reproduced FAIL,1 valid PASS before oracle fix | 8622de87a59ff2b6f9316f8baf248a88720084bdc5398c948eeda8b63485c954 |
| joint-self-landing-mutation-20261011.xml | 2 expected mutation FAIL | bdd7cd171b9b405abf6284da94ca0bd9d395ef5d2d2abd6996ffd3eebe738c7d |
| dxf-self-leader-oracle-mutation-20261011.xml | 2 expected mutation FAIL,1 valid PASS | 28e2910e417b7c84051f1b3c898b352f146f6736e8d56edba8b1b1acc7f40604 |
| joint-self-dxf-final-crossing-mutation-20261011.xml | 1 expected geometric crossing FAIL | 9cbcf54da2a62652299dbdbbcbc08bd7d87a8163b95d7ca83e3593acedb21739 |
| actual-e201-self-landing-replay-20261011.json | 1 actual source routed; NOT all leaders | 4a96d03060d2f564e22365b59bc069dcc8946491e32f45ba23f03c44afd6f9bc |
| actual-e201-self-landing-independent-20261011.json | PASS1/36,static/circle/anchor/tail/self geometry | 59fe35ce526b6df6ad01260f57fa5d5a7aeb95c06e37770ae06be350f9480c1d |
| rcp-self-leader-independent-20261011.json | PASS both isolated actual RCP floors,not native/package | 9dd0f41fbcece782d11d4f5d1a9dae7903f95b4c2bccde40b252d2ceccd180c3 |
| joint-candidate-replay-cancelled-20261011.json | CANCELLED,not PASS/FAIL feasibility | 8797c558b37966956a94ce6068aab60cd2da86213aea6151a8ce7546e72e0251 |

304 includes39 annotation and265 truth tests; counts overlap focused suites.
The first regression command used a nonexistent test filename and ran no tests;
it is not included as passing evidence. Earlier299/301 results precede the
new serialized oracle checks, and are not the final count.

Actual E-201 captured source SHA256:
a45c2bc58894fded05a432e65e323be49d54439ab9c323d134a30bc089e5dc22.
Immutable API input SHA256:
f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61.
Current single-source route preserves paper anchor225.36147364909942,
124.94388133755837 and landing225.30354706684852,94.90296725784447.
Independent readback is algorithm-free; no all-leader/noncrossing proof claimed.

The whole36 replay was explicitly stopped after the verified source landing
defect was found, BEFORE editing its producer, not because an observation
timeout expired. Session51247 terminal exit1, no complete result. User CPU
594.125s; pre-fix producer SHA be6da93e2f31d94fa5e36303bba227fcdd7d4205122c594a5fda3fa966b44b77.
This exposes a resource risk in the unproven joint prepass; profile actual
candidate generation and bounded search before normal CD/complete-house claims.
Do not increase budgets, reduce clearance or call this cancellation a pass.

Isolated actual E-101/E-102 were regenerated with the landing fix, source
immutable; exact DXF bytes were then reused with the strengthened oracle.
Collision/small-text/clipping/device-annotation/room-clearance/leader-intersection/
leader-overlap counts are zero. Overview scales remain1:100, not falsely1:50.
The isolated producer receipt is rcp-self-landing-canonical-20261011/receipt.json
SHA db5d4cfa80f731b2505fea920d2dc5afb9c9c4cdb181a7073e6339b86cb0be60.

## Working Code Binding

- orthogonal_annotation_route.py: 8067273e094c09f9643e609ac7c7059e48db2ed2bd4e77029659ec207fd6497c
- cad_rendered_drafting_gate.py: 7175a534acd6f58f8808038a76c4830ae793b8524534fb231b53d4859ce5ad7f
- test_sanitary_annotation_layout.py: 1523c0e286a834da451a6378536d8834d5c9d7f61803471981375b09fd19efd5
- test_phase28i_cad_truth_contracts.py: 2048ad1002431462467faa1c57c5b58aee9e4888306e9583e2d130a75d8cbe62

Ruff scoped checks PASS. No unrelated dirty changes reverted/staged/committed.
Source/calculators/scale/font policies/endpoints/auth unchanged.

## Cost And Remaining Gates

Measured selected local retry evidence22 files971,015bytes at the recorded
measurement point, excluding code/docs and historical native sets. Not global
storage or monthly billing. Actions/GCS uploads0; dispatch/deploy/download0.
No new native images published as current; existing Obsidian images stay historical.

Next complete current36-source routing with bounded measured candidate work
and independent full-inventory clearance, then frozen API full generator and
exact-byte native plotting. Latest completed full-source failure is the PRIOR
boundary-scoped checkpoint, not a proven failure/success of this new producer.
Current whole-house result is UNPROVEN. P-211/212, RCP preferred-scale details,
section source assemblies, every mandatory Ref80/native variation, same-run
PDF/XLSX/BOQ/Canvas/Files, live/isolation/cleanup and human editing remain OPEN.
Original28I closure is not reduced to this fix; no LOD350 or delivery PASS.
