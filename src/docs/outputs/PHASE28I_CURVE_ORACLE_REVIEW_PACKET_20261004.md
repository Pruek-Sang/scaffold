# Phase 28I Analytical Sanitary Curve Oracle Review Packet

## Task Identity

Date: 2026-10-04, Asia/Bangkok. Worker/reviewer: Artesia.
Workspace: D:/Linux_Work/SCAFFOLD_canvas_detail only.
Base HEAD: 299a94b6693ba2fc1a2620d8b5be5b0708818763.
Working tree is inherited and dirty. Hashes below identify working-file bytes,
not a new committed/deployed revision. Earlier 143-case/LINE receipts remain
historical evidence; they do not certify these later bytes.

Scope: analytical sanitary native-entity predicates under existing tasks
27.3/36.4/36.5. This is not a new phase or complete engineer-takeover verdict.
Overall delivery: PARTIAL / LOCAL_ONLY / NEEDS_EVIDENCE.

## Authority References

- AGENTS.md; current 28I-PLAN.md, ROADMAP.md and STATE.md.
- Goal attachment pasted-text-1.txt, sections 6.7.9-6.7.11.
- PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md, same sections.
- SECOND_BRAIN_AGENT_OS.md and GPT reviewer operating contract.
- LIVE_ACCEPTANCE_TEST_PROTOCOL.md and REVIEW_PACKET_CONTRACT.md.
- SCAFFOLD_CAD_QUALITY_GATE.md; no inherited 25-row gate is waived.
- PHASE28I_REFERENCE_PARTS_REVIEW_PACKET_20261004.md for inspected region
  registration and prior LINE mutations, not final product approval.

## Acceptance Contract

R1 MUST: native quarter-arcs agree with approved physical contour bounds,
corner centres, radii, signed arc geometry and tangent straight sides.
R2 MUST: WC seat/cistern, basin rim/bowl, shower tray/head and drain frame
are checked individually; labels/role tags cannot substitute for geometry.
R3 MUST: shower head has correct source-local centre, radius, half-circle
sweep/orientation and plane; LINE parts cannot float off the fixture plane.
R4 MUST: diagnostics identify fixture, sheet and affected part; isolated
mutations must fail geometry predicates rather than only a stale ZIP hash.
R5 MUST: valid reordered/reversed closed contours with stripped role tags
and explicit non-default width/depth survive DXF serialization/readback.
R6 MUST: existing source truth, metrology, drafting and architecture behavior
is retained; verify the actual pinned CI lint version, not only local tooling.
R7 MUST for Phase closure: current-SHA deployed UI/file-open and native
post-roundtrip ink/scale/editability proof, complete required execution
inventory, source/BOQ parity and bounded evidence transport. Still OPEN.

## Changed Files

- cad_truth_gate.py: replace loose closed-loop counts/bounds with independent
  analytic native-segment recovery. No import of the production fixture
  drawing function into expected geometry. Compare parts one-to-one, including
  missing/open/duplicate/off-plane contours and unexpected native segments.
- test_phase28_mep_dxf_mapper.py: 13 targeted serialized-DXF mutations and
  five valid representation/explicit-footprint controls in the existing suite.
  Tests generate actual native entities through the current contributor;
  these mechanics fixtures are NOT a full live-house acceptance scenario.
- Retained bounded lint repair in cad_truth_gate.py: bind per-view/fixture
  helper defaults explicitly, use pairwise for adjacent traversal, preserve
  ValueError compatibility with CadProofError for invalid proof contracts,
  and restrict PDF parse exceptions. Unexpected programming failures propagate
  instead of being mistaken for a successful proof parse.
- Plan/goal checkpoint: link this packet and distinguish implemented local
  analytic checks from still-missing native/deployed evidence.

## Evidence Matrix

| Requirement | Evidence | Current status |
|---|---|---|
| R1/R2 | Analytical corner/side reconstruction and original 12-case red receipt | Implemented locally; native ink not yet proven |
| R3 | ARC centre/radius/sweep/plane plus extra off-plane tap-stem red control | Implemented locally |
| R4 | Error/evidence assertions require P-702/curve-fixture and part identity | Local per-part diagnostic proven; planned structured stage/error-code schema still open |
| R5 | Five controls reverse/shift vertex order, remove contour_role, use W=650/D=420 and read serialized DXF | Local geometry-equivalence proven |
| R6 | Full 161 tests, focused 45 tests, architecture 33 tests and pinned Ruff app checks | Local regression/lint proven for logged scope, not deployed acceptance |
| R7 | Existing live consumer reaches verify_cad_package_truth -> discipline report -> sanitary oracle | CODE-PRESENT only; not deployed execution proof |

The first 12 mutations exposed 10 false passes and two insufficient generic
diagnostics. The extra off-plane LINE mutation exposed another false pass.
Red receipts preserve the original failures. All clean controls passed before
mutation. Geometry/identity checks continue after DXF write/read; no mock API,
fake PNG or declared contour-role approval is used.

## Verification Log

Backend cwd: D:/Linux_Work/SCAFFOLD_canvas_detail/src/backend.
Evidence root: scratch/acceptance-runs/phase28i-reference-parts-20261004/.

- curve mutation selection: 12 failed before fix; native-curve-red.xml.
- tap-stem off-plane selection: 1 failed before fix; native-line-plane-red.xml.
- final focused sanitary selection: 45 passed, 41 deselected; native-curves-final.xml.
- architecture selection (section slab/host/joinery and elevation slab/PDF/truth):
  33 passed, 116 deselected; architecture-oracle-regression.xml.
- initial mapper + truth full regression: 160 passed, zero skipped; superseded
  by the final rerun after the extra plane check and explicit tuple typing.
- final mapper + truth full regression: 161 passed, zero failures/errors/skips,
  239.967 seconds in JUnit; curve-and-truth-final.xml. Process exited 0.
- Ruff 0.16.1: both changed Python files pass.
- Ruff 0.15.22 (requirements.txt CI pin), isolated under scratch/tooling:
  changed files pass, complete backend app passes from backend cwd, and the
  CD-path check src/backend/app/ from repo cwd also passes.
- git diff --check: exit 0.

The unpinned local Ruff 0.16.1 app-wide run reported 1154 diagnostics. Do not
misrepresent those as the current pinned CI result: actual 0.15.22 app checks
exit 0. No rule ignores/configuration weakening were added to achieve this.
The isolated tooling installation does not replace the user's global Ruff.

## Visual And Runtime Evidence

No new native AutoCAD, deployed UI, cloud job or human review ran here.
The DXF readback fixtures exercise native entity syntax, not AutoCAD itself.
No new before/after house sheet is asserted by a parser-only result.

Verified native gap to fix next: run_native_autocad_gate.ps1's discipline
loop audits/reopens output DWG but Invoke-NativeDrawingPlot still receives
the original sourceDxf. Therefore its current plotted page does not establish
post-roundtrip DWG visibility. Fix this bounded consumer and bind the rendered
DWG hash; add post-roundtrip geometry/visible-ink checks before claiming that
stage complete. Keep original delivered DXF hashes as source lineage, not as
a fabricated hash of the resulting DWG.

## Working-File And Evidence Hashes

| Path suffix | SHA-256 |
|---|---|
| src/backend/app/services/generators/cad_truth_gate.py | f0112588a3766055f6a0f955ed23f1dce3c95cbb58bfce05922e96e8918c1ad2 |
| src/backend/tests/services/test_phase28_mep_dxf_mapper.py | bd8b0ab2a94aefd3ca9605e230ea0cb718a2b2035debd9002904bc47337d0f96 |
| native-curve-red.xml | e6a09e2c327f3bb2420e344bebeaf4951055d3dd7dd7ba617f62d22b4b48a184 |
| native-line-plane-red.xml | 41855b2408dceb1080c9d4d1816d62703b8a2efef30f55aec2eb3f171177c083 |
| native-curves-final.xml | f9c99f52c8cbd9036f260c71ab74103dc388fda40d6db5bf826c6e731a360a73 |
| architecture-oracle-regression.xml | 135c11ca40d9336220d15d4887b671028dc8b2c4497c19fe20005ab9e195f0c0 |
| curve-and-truth-final.xml | 698a584d77738606dd3aab7373fac3f9074d32ce2bfb1e93aee1907123f7a789 |

## Known Risks

- This analytical recipe is a preliminary single-bowl presentation profile,
  not manufacturer dimensions or IEC/construction certification.
- Endpoint/radius tolerance is <=1 mm; local numerical sweep/tangent tolerance
  is 1e-6 rad. Serialized baselines pass; native representation still requires
  proof. Do not relax geometry expectations to accommodate an uninspected
  roundtrip; first prove whether the representation is actually equivalent.
- Complete per-sheet source-driven expected instance inventory is still open;
  missing every component in one detail view cannot be closed by checking only
  groups that happen to exist. Separate existing source-coordinate predicates
  remain required; full atomic/stage coverage must still be implemented.
- True sanitary ports, traps/topology, native plotted size/ink and four-sided
  text readability are separate checks. A connection-reference circle is not
  a verified physical outlet.
- No renderer geometry/calculator/quantity/pricing change was made in this
  checkpoint. The inherited dirty branch is larger than this patch and needs
  full source, UI and final cross-document acceptance before merge/deploy.

## Unverified Items

The full Goal stays active: complete house inventory and A/E/P recipes,
every applicable mandatory feature and category >=80, exact physical scale,
legible nonoverlapping text, PDF/XLSX/BOQ truth, actual deployed pipeline/logs,
account isolation/cleanup, native ink/roundtrip/GUI edits and final human review.
GCS-primary producer/consumer migration and actual cost preflight remain open.
None is marked PASS by these local tests. No external reviewer result is invented.

## Cost Ledger

Cloud runs: 0. Actions evidence uploads: 0. GCS writes/downloads: 0.
All new XML evidence is local and small; isolated lint wheel was already cached.
No paid generation per mutation. Existing normal/closure caps remain unchanged.

## Self Review And Delivery

Local change review performed by Artesia; acceptance limited to checks logged
above. External GLM/GPT/Opus calls were not requested or run.
Phase/engineering approval and live/native delivery remain NEEDS_EVIDENCE.
