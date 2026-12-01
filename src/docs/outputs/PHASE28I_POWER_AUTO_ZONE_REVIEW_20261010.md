# Phase 28I Source-Driven Power Zones Review

Date: 2026-10-10. Worktree: D:/Linux_Work/SCAFFOLD_canvas_detail.
Worker/self-reviewer: Artesia. Original goal ACTIVE / NEEDS_EVIDENCE.
Acceptance context: AGENTS, 28-SPEC/28-CONTEXT/28I-PLAN, STATE/ROADMAP,
mandatory pasted attachment, CAD quality/composition, live and review protocols.
This supersedes the prior statement that auto-zone contracts are disabled,
not the outstanding whole-house/native/live/Ref80 gates.

## Implementation And Acceptance Scope

- `_electrical_contract` now receives existing source building orientation.
  If source room bounds do not fit the physical A3 power bay at1:50 and the
  floor has power-plan devices, keep its complete overview and add deterministic
  E-201-Z01 style enlarged zones. Existing geometry window planner is reused;
  there is no new API, source geometry, calculation or random placement.
  Zone contracts reserve45mm side rails and20/32mm top/bottom bands, allow
  only scale50/twist0 and fail closed if the viewport cannot fit.
- Independent coverage requirement derives source WCS dimensions directly,
  using reviewer-owned400x210mm bay,310x158 usable area and1.15 fit padding.
  Deleting every zone declaration can no longer silence coverage on an
  oversized source floor. No producer zone-placement algorithm is invoked.
- Coverage reads actual full serialized device bounds, visibility and scale.
  Source lights/light_fixture/lighting_fixture belong to lighting plans.
  Devices explicitly scoped `properties.render_scope=electrical_sld` belong
  to SLD; their diagram coordinates are not invented floor positions.
  Only these source scopes are excluded from POWER inventory, not missing
  real power devices. Existing SLD/circuit truth gates remain unchanged.
- Room crop/overview authority from the prior review remains applicable.
  Model/source values and whole-floor overview contents remain unchanged.
  Crowding within an otherwise physically fitting floor is not yet an
  independent auto-zone trigger; dense overview routing is still unresolved.

## Evidence

New feature test before implementation:2 failures on missing orientation
signature, not claimed domain mutation failures. Actual rotated package
regression after activation exposed2 coverage failures: source `light_fixture`
was wrongly treated as POWER. After explicit lighting classification, one
Solar scenario still failed because5 source SLD-only devices were requested
in a floor view. Inspecting frozen source render_scope proved the mismatch.
These failures are retained and not called PASS.

Final receipts under scratch/:

| Receipt | Result | SHA-256 |
|---|---|---|
| power-auto-zone-truth-final-20261010.xml | 262 PASS19.22s;0 errors/skips | f6791713b9ce432eabbb80830fe3df5f8b31624eb32f4b42cbc8f94db0ab8918 |
| power-auto-zone-rcp-final-20261010.xml | 10 PASS42.10s;0 errors/skips | 8a9b438bae5eeb5d103615183f2fe7ead18291191e902acf2936a6c9037e9d97 |

The tests overlap; do not sum as distinct coverage. Two feature cases verify
cardinal0/90 orientation, exact physical zone scale50, source immutability,
unique sheet IDs, missing-all-zones rejection, and no unnecessary zones for
a compact source. Serialized mutation matrix and rotated1P/3P+Solar package
regressions remain in these existing suites. Scoped Ruff/diff whitespace PASS.

Frozen actual API source SHA-256:
f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61.
Contract-only readback on this unchanged source produces4 zones:
E-201-Z01/E-201-Z02/E-202-Z01/E-202-Z02; pure viewport solver selects50 for
each. This is NOT proof of generated full-house zone DXF or plotted scale.

Two diagnostic generated ZIPs retained with original embedded FAIL reports:

| Scenario / diagnostic package | SHA-256 |
|---|---|
| east1P/right wet-core | 1d8851f1728a7c59c5bc8d81bf8a21580ddb9ac1259a8052d1aadbaff3bcdfec |
| south3P/Solar/left wet-core | 44c76c54a50dfb8ff9af9b2bc4c06fc52271cca6a14af49aac514bcfc2cda2e0 |

Paths: scratch/power-auto-zone-rotated-diagnostic-20261010/diagnostic-package.zip
and scratch/power-auto-zone-south-diagnostic-20261010/diagnostic-package.zip.
Current independent `build_discipline_cad_truth_report` readback on unchanged
member bytes passes both, with required14/covered14 floor1 POWER IDs and no
truth errors. The embedded historical FAIL proof is not rewritten or presented
as a deliverable. Fresh final regressions generate with the corrected oracle.
No native plots or human Ref comparison were run on these zone packages.

Final working file hashes:
cad_package_contract.py 99e23c353a89a0507ec4e13cc64d5699a61f3a0270f51979aafaa0dc1827c240
cad_truth_gate.py 393fc77a0ac2f4b08977b523916edb00036744305883d2d5a81989e04ca481bc
test_phase28i_cad_truth_contracts.py f24a4780dafe41fced4525f32d3ffda2e0e57d49fd526e730db5a8b2fc4cfa96

## Remaining Work

Actual frozen whole-house E-201 joint routing FAIL24 is not repaired by adding
zone contracts alone; overview must still retain all source names/anchors or
have source-grounded readable detail linkage. Resolve that before another
expensive whole-house replay, then inspect native exact physical scale and
ink on all new zones. Do not hide labels or shrink text to make tests green.
P-211/212, section source gaps, RCP preferred scale, full same-run documents,
Ref80/native/live/isolation/cleanup and human edit gates remain open.
No LOD350 implementation. No push/deploy/dispatch or Actions/GCS uploads.
Local diagnostics only; no claim about monthly global billing. External
providers NOT_RUN per user restriction; delivery PROGRESS_ONLY.
