# Phase 28I Wet Detail Source Crop Review

## Task Identity

2026-10-11; Artesia self-review; original goal ACTIVE. Canonical worktree
`D:/Linux_Work/SCAFFOLD_canvas_detail`, branch `codex/phase28-engineer-ready-cad`,
HEAD `299a94b6693ba2fc1a2620d8b5be5b0708818763`, inherited dirty changes preserved.
Previous turn classified PROGRESS: it captured a new variation FAIL and
identified source-crop versus viewport relevance. This turn repairs that
boundary, promotes controls and verifies actual ZIP/native output.
Scoped source-crop repair LOCAL_PARTIAL; full acceptance FAIL / NEEDS_EVIDENCE.

## Authority References

- `AGENTS.md`; `.planning/ROADMAP.md`, `.planning/STATE.md`.
- `.planning/phases/28-engineer-ready-cad-cross-artifact/28-CONTEXT.md` and `28I-PLAN.md`.
- Mandatory attachment `C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`.
- `src/docs/SECOND_BRAIN_AGENT_OS.md`.
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`.
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`, `SCAFFOLD_CAD_QUALITY_GATE.md`.
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`.
- Previous `PHASE28I_WET_DETAIL_WALL_CONTEXT_REVIEW_20261011.md` and frozen native packet.
- Canonical CAD quality skill and graphify skill; graph output is not runtime proof.

## Acceptance Contract

1. R1 MUST compare source wall context within the actual source subdivision,
   independent of room ownership and the larger viewport presentation area.
2. R2 MUST preserve source coordinates, engineering data and editable entities.
3. R3 MUST reject deleted, shifted, hidden, frozen or nonplot required wall ink;
   invalid source crops must fail closed, including rotated buildings/views.
4. R4 MUST collect cheap controls in normal required CI, without a new job,
   a duplicated export matrix, higher timeout or new storage upload.
5. R5 MUST bind native DXF/AUDIT/DWG/reopen/PDF/PNG to exact captured ZIP bytes,
   retain two-axis metrology and the 0.05 mm tolerance, and review visible ink.
6. R6 MUST retain full-house routing, same-run documents, Ref80, live/isolation,
   cleanup and human-editing gates; no construction or LOD350 claim.

## Changed Files

- `src/backend/app/services/generators/cad_truth_gate.py`: source geometry reader
  can filter a declared source crop by inverse-rotating a copy of actual geometry.
  It returns unchanged WCS bounds. The detail oracle intersects a valid source
  subdivision with the independently read parent room context. Rotation comes
  from the package coordinate contract, not from the detail being tested.
- `src/backend/tests/services/test_phase28i_cad_truth_contracts.py`: moved the
  existing neighbor-owned wall oracle controls here and expanded to whole/sub-
  divided views, 0/90 viewport twists, 0/90/37 degree building bearings and invalid
  crop controls. These are cheap serialized-DXF checks, not new house exports.
- `src/backend/tests/services/test_phase28_mep_dxf_mapper.py`: removed duplicate
  oracle controls; previously expanded source-selection/immutability control kept.
- `.github/workflows/ci-required.yml`: adds only the exact existing source-wall
  selection node to the current document-semantic job. Required truth module
  already includes the moved controls; timeout remains 15 minutes.
- `scratch/assert_ci_cad_critical_scope.py`: rejects missing/duplicated selection
  node or broad mapper-module addition to normal CI.
- `scratch/probe_wet_detail_wall_truth.py`: reuses captured ZIPs, tests deleted/
  hidden real wall bytes, refreshes only mutation-copy DXF hash, never regenerates
  an export or alters original receipts. Checks six immutable source proof members.
- Four status headers and this packet; no Obsidian comment/ref/image edits.

No new change to calculators, Brief, design-run orchestration, BOQ, PDF/XLSX
business logic, annotation routing, native scale gate or the inherited wall selector.

## Evidence Matrix

| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 | MUST | Independent source crop/WCS reader | Red 2 FAIL/22 PASS -> green24 PASS; scenario2 actual wall counts4/4 | PASS | Local source-context scope only |
| R2 | MUST | Full source geometry retained; six proof members | Four variations, all 24 member comparisons byte-identical | PASS | Latest actual-house all-document path still open |
| R3 | MUST | Required control module + captured ZIP mutations | 84 cheap controls; selection1; deleted/hidden real walls10 rejected | PASS | No deployed execution in this turn |
| R4 | MUST | Existing required job and exact node | Static fail-closed wiring PASS; no new upload/job/timeout | PASS | Wiring is not a Cloud test result |
| R5 | MUST | Exact first ZIP, A8/E9/P7 native roundtrip/plots | AUDIT/reopen and drafting PASS24; native wall metrology FAIL | FAIL | P-701/P-702 insufficient wall axes; P-701 clipped length error |
| R6 | MUST | Critical actual-house sentinel and retained full gates | Critical437 PASS / actual36 routing1 FAIL | FAIL | Full current actual-house ZIP/live/Ref80/etc. incomplete |

### Current 25-Row CAD Quality Boundary

Read the complete conservative mapping in
`PHASE28I_NEAREST_BOUNDARY_PRIORITY_REVIEW_20261011.md`; update it here without
promoting absent live evidence. Q = existing quality checker; T = truth reader.

| Requirement | Doc row | Code exists | Parser test exists | Live/post-deploy proof exists | Status | Fix owner |
|---|---|---|---|---|---|---|
| AC1024 / mm | 12.1 | T header checker | Exact row mapping open | No | PARTIAL_SHALLOW | CAD |
| Canonical layers | 12.2 | Q layer checker | Exact row mapping open | No | PARTIAL_SHALLOW | CAD |
| Audit XDATA per floor | 12.3 | Exact mapping not refreshed | Unmapped | No | PARTIAL_SHALLOW | CAD |
| Manifest lineage | 12.4 | T bindings + source crop reader | Actual ZIP mutations/hash bindings | No | LOCAL_ONLY | CAD |
| Building differs from run | 12.5 | Exact mapping not refreshed | Unmapped | No | PARTIAL_SHALLOW | CAD |
| Contiguous floors | 12.6 | T floor count | Exact mapping open | No | PARTIAL_SHALLOW | CAD |
| Viewport equals scale label | 12.7 | Q viewport checker | Rotation controls; native wall proof FAIL | No | LOCAL_ONLY | CAD |
| Scale bar matches | 12.8 | T/native bar metrology | Bar PASS24; independent model wall FAIL | No | LOCAL_ONLY | CAD |
| At least four dimensions | 12.9 | Exact threshold mapping open | Unmapped | No | PARTIAL_SHALLOW | CAD |
| Dimension source/value | 12.10 | Q source-map checker | Exact row mapping open | No | PARTIAL_SHALLOW | CAD/source |
| DIMSTYLE locked | 12.11 | Q style checker | Exact row mapping open | No | PARTIAL_SHALLOW | CAD |
| Dimension arrow type | 12.12 | Exact mapping open | Unmapped | No | PARTIAL_SHALLOW | CAD |
| Layer lineweight | 12.13 | Q checker | Exact row mapping open | No | PARTIAL_SHALLOW | CAD |
| Ten title-block fields | 12.14 | T attribute reader | Ten-field mapping open | No | PARTIAL_SHALLOW | CAD |
| Source-status enum | 12.15 | Q/T status reader | Provenance controls | No | LOCAL_ONLY | CAD/source |
| PDF/DXF scale parity | 12.16 | Native reader | Same-run sibling PDF unproven | No | PARTIAL_SHALLOW | CAD/Documents |
| PDF/DXF dimensions | 12.17 | Exact mapping open | Unmapped | No | PARTIAL_SHALLOW | CAD/Documents |
| PDF mojibake | 12.18 | Exact mapping open | Unmapped | No | PARTIAL_SHALLOW | Documents |
| Mode2 no stacking | 12.19 | Exact mapping open | Unmapped | No | PARTIAL_SHALLOW | CAD |
| Verdict fail-closed | 12.20 | Actual readback rejects faults | 10 mutations; retained actual36 FAIL | No | LOCAL_ONLY | CAD/CI |
| A6 section markers | 12.21 | Section path exists | Complete source unproven | No | NEEDS_DATA | Architecture/source |
| A7 roof geometry | 12.22 | Roof path exists | Complete material source unproven | No | NEEDS_DATA | Architecture/source |
| X3 setbacks | 12.23 | Exact mapping open | Unmapped | No | PARTIAL_SHALLOW | Site/source |
| Per-layout DIMSCALE | 12.24 | Q comparison | Exact mapping open | No | PARTIAL_SHALLOW | CAD |
| Visual UI gate | 12.25 | Separate live workflow | Not run | No | SEPARATE_GATE_NOT_CAD_QUALITY | UI/live |

## Verification Log

Canonical cwd throughout; existing Python tool runtime and skip-DB-seed flag for
pure local tests. No mocked deployed API/UI claim.

- `wet-detail-subcrop-oracle-red-20261011.xml`: 22 PASS / 2 FAIL, 3.20 s.
  Both legitimate subdivision cases failed because wider viewport included a
  wall outside source crop. This is a genuine oracle red, not a changed assertion.
- `wet-detail-subcrop-oracle-green-20261011.xml`: 24 PASS, 2.92 s.
- `wet-detail-subcrop-source-controls-20261011.xml`: 85 PASS, 4.81 s, exit0.
- `wet-detail-subcrop-frozen-critical-20261011.xml`: 438 collected, 437 PASS /
  1 FAIL, 234.37 s, exit1; no errors/skips. Existing actual 36-label joint power
  route planning exhausted24 attempts. Original failure preserved.
- `probe_power_visible_ink.py --output scratch/wet-detail-subcrop-frozen-variation-20261011`:
  existing four-case test PASS, 261.10 s; all4 captured; producer_unchanged=true.
- `probe_current_cad_native.ps1`: first captured ZIP ->
  `scratch/acceptance-runs/wet-detail-subcrop-frozen-20261011/`; exit0,
  AUDIT/reopen/plot A8/E9/P7, all24 pages. This shallow success is not full PASS.
- `inspect_current_cad_native.py`: current exact ZIP/native readback, exit1;
  drafting24 PASS, schedule cells PASS, native wall scale proof FAIL.
- `probe_wet_detail_wall_truth.py`: normal ZIP 4 mutations and rotated ZIP6
  mutations rejected; both diagnostic receipts PASS, each six immutable proofs.
- Required-CI static wiring PASS; scoped Ruff and `git diff --check` PASS.
- All owned processes terminal: capture68447, critical70847, native92943,
  mutations27291/76956 and native readback47835. No needed process left running.

Frozen producer SHA256: truth gate
`93bc1fb83e6f68930548f1f049fc3c5ff39df2b7672fe9f0d30333450053ffaa`;
discipline `a0e26efe788ea120bf7da031df423183cfcdc420590af9574d026aa3df43b162`.
Other producer hashes are bound in the untouched variation receipt.

## Visual And Runtime Evidence

First package SHA256
`5cf2a88603645abca8205a8e75b117e68cccbb9900c9ffecff480526c52acfa4`.
Rotated second package SHA256
`b0374c3d52eb2afe85da79333db95188b6166e1cc99fd18d1b0e3e805217347c`.

Actual ZIP bytes:
`scratch/wet-detail-subcrop-frozen-variation-20261011/scenario-1.zip` through4.
Actual native first-case DWGs, PDFs and PNGs are in the acceptance root above.
Visually inspected whole native P-701/P-702 PNGs (`layout-6.png`, `layout-7.png`).
Fixture glyphs and full-name callouts are visible; only one physical wall
direction is present in each view. The thin room outline is NOT a physical wall
and cannot be substituted as wall metrology proof. No guessed partition drawn.

- Five-metre detail scale bars: expected200 mm at1:25, native199.982668 mm,
  within existing0.05 mm tolerance. This alone does not prove all model axes.
- P-701 clipped wall: expected170 mm, native169.947163 mm, length error
  0.052837 mm, FAIL. Endpoints each within tolerance do not waive length failure.
- P-701 and P-702: insufficient independent physical wall-axis constraints,
  FAIL. No alternate decorative/room edge used to manufacture acceptance.
- Drafting score PASS is the reader's supported composition/readability checks,
  NOT an independently certified >=80% match to every Ref-detail requirement.

Receipts: `scratch/wet-detail-subcrop-native-readback-20261011.json`,
`scratch/wet-detail-subcrop-byte-mutations-20261011.json`,
`scratch/wet-detail-subcrop-rotated-byte-mutations-20261011.json`.
Normal-case deleted/hidden wall owner is Living, not the selected Kitchen/Bath;
new wall-context oracle rejects both. Mutation DXF hashes are refreshed, so
semantic failure cannot be attributed only to a stale manifest hash.

### Evidence Cost

Measured local retained bytes for this continuation:

| Data | Bytes |
|---|---:|
| Four-case capture root | 2725435 |
| Native root, including source/DWG/PDF/PNG/logs | 8339163 |
| Three focused XML receipts | 24706 |
| Critical XML receipt | 77566 |
| Two byte-mutation receipts | 390704 |
| Native readback JSON | 290182 |
| Total | 11847756 |

Actions/GCS uploaded bytes0; no cloud run, deploy or external evidence download.
This is local measured footprint, NOT a measured monthly bill or GCS hard cap.
Normal CI gains cheap controls in its existing job; full generation/native
matrix is reused locally, not added to every normal CD oracle.

## Known Risks

- Source-crop completeness only proves parity with source, not correctness or
  construction completeness of that source. Missing architectural partitions/
  assemblies cannot be fixed by treating conceptual room edges as walls.
- Bbox signatures are not arbitrary HATCH topology/material fill metrology;
  this change does not certify all hatch paths or untagged source objects.
- Native clipped-wall error still needs actual PDF clipping/export registration
  investigation under unchanged tolerance; do not fit scale or rewrite receipts.
- Required CI wiring and local execution do not prove deployed reader execution.
- Frozen variations differ from the full user-prompt actual house. Do not replace
  actual-house Obsidian images with these fixtures or claim latest full-house PASS.

## Unverified Items

Original full goal ACTIVE. Remaining mandatory work includes actual full-house
E-201/E-202 coupled routing, complete current actual-house ZIP, native physical
scale proof, source-backed architectural detail/material/opening/slab assemblies,
panel/device authority, all mandatory Ref categories >=80, same-run PDF/XLSX/
BOQ/Canvas/Files, exact-SHA deploy/live/isolation/cleanup, native/human editing,
engineer sign-off and GCS registry/retention/budget enforcement.

Next action: preserve these new crop/mutation controls and address the retained
actual-house routing blocker; separately investigate real native clipping and
source wall completeness without invented geometry. No complete/paused/blocked
goal status, no merge, broad stage, commit, push or deploy in this continuation.
