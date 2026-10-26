# Phase 28I Boundary Admission And Lighting Regression Closure

Date: 2026-10-11. Worktree: D:/Linux_Work/SCAFFOLD_canvas_detail.
Original goal ACTIVE/NEEDS_EVIDENCE. Self-review only; no external providers.

## Acceptance And Implementation

Maintain all source names/IDs/anchors, readable plotted text and no crossings;
engineering values and physical scale cannot change for presentation.

- `layout_sanitary_paper_callouts` adds opt-in nearest-legal-boundary admission.
  Power plan targets near a boundary choose their rail before farther targets
  consume it merely because of lower X. Horizontal reflow separately sorts by
  source anchor X/-Y, so input/admission order cannot scramble rail ordering.
  Default sanitary/lighting behavior remains unchanged. Measured text widths,
  rail capacity, text size and gaps remain mandatory.
- Full source generation exposed a real E-101 regression: globally enabling
  FIFO/future-hint retries failed a lighting sheet previously generated. This
  was not detected by earlier green helper suites. Retry changes now require
  explicit `repair_future_conflicts=True`; the renderer opts in only for power
  plans. Lighting retains the prior retry order with the existing lifecycle
  fix. No waiver or increased routing budget was introduced.
- The existing geometric/UUID renderer test records the actual retry argument
  while still using the real router; lighting must select False. A process-only
  mutation enabling it on lighting fails this assertion.
- A compact actual-source E-101 paper fixture stores25 requests and108 unique
  obstacle boxes in31,081 bytes. It is deduplicated mechanically from captured
  geometry, not invented coordinates. Its test routes all25 source IDs and
  independently checks anchors, individual landings, bounds, orthogonality,
  static/circle clearance and pairwise1mm leader clearance. This is frozen
  paper regression, not full export, scale/native or Ref80 acceptance.

## Evidence

Paths below are under scratch/ unless explicitly stated.

| Receipt | Verdict | SHA-256 |
|---|---|---|
| power-boundary-final-regression-20261011.xml | 298 PASS,0 errors/skips,46.23s | 6f5c13d5ad9f2b58a8efd9cef8056531f80d6fd145c2ac24749e3697225a3167 |
| power-retry-lighting-sentinel-20261011.xml | 3 PASS,182 deselected | fc17385f8624bf3e16b47250c6c72e4efb72c08f332e061c1425ac621460d821 |
| power-boundary-rotation-regression-20261011.xml | 18 PASS,167 deselected | 72f82864dda4bb2b212af9948a4575376a49300779a9650bfde10b47529c38a4 |
| power-retry-lighting-scope-mutation-20261011.xml | 1 expected mutation FAIL,0 errors | 850e0fe801d119f63397c7b5a7ae020247f9b34fb99a3b2131c73e84a62e76b0 |
| power-boundary-priority-mutation-20261011.xml | 1 expected slot-order mutation FAIL,0 errors | 19fb3cf506293434c8ee82a6eaf63cd109a8865ed396fe11a496b1b5f5d2da88 |
| rcp-retry-isolation-canonical-20261011/receipt.json | source-immutable isolated E-101/E-102 generated | 64c8c62d37dc4f0a5211614d73d72c05a35fac283f3dc6d80770ed195136a445 |
| boundary-scoped-canonical-source-20261011/routing-failure.json | current whole-house export FAIL E-201/24 attempts | a45c2bc58894fded05a432e65e323be49d54439ab9c323d134a30bc089e5dc22 |

Counts overlap; do not sum them as unique full acceptance.298 includes36
annotation tests plus262 truth tests. The feature red receipt initially failed
on the missing parameter; the later mutation proves wrong rail placement is
actually detected. Earlier unscoped whole-source failure is retained at
boundary-priority-canonical-source-20261010/routing-failure.json SHA-256
3878e6858743e63ee400ad372eef90f2b1798a9d44a1cd551ffcd5806e990e45.
Its E-101 failure is a regression, not an acceptable source gap.

Actual isolated E-101/E-102 readback shows zero collisions, small text,
device annotation errors, clipping, leader overlaps/intersections and room
clearance errors. Both display/viewport scales are1:100; preferred1:50 detail
and physical native plot remain unproven. This diagnostic intentionally stops
before completing the package, and cannot substitute for the failed whole run.

API source SHA-256 remains
f6cd0294ae3f843b64538f7a051ce96c8ba909e8132ba1b7f16de78ee5878a61.
Full replay11904 is terminal exit1, source_unchanged=True; all producer hashes
were checked before recording. E-201 retains36 requested callouts:8 bottom,
13 left,7 right,8 top. Terminal outlet1fa3cdbe-d570-51ae-a43d-f47811c62434
has no static anchor/landing blockers, but joint planning exhausts24 attempts
with81 plans pending. New rail admission is not a proven house-level solution.
No complete current ZIP was produced; no native run or deploy was attempted.

## Code And Fixture Binding

- sanitary_annotation_layout.py:
  05608ee8cc805e3cdd29b9dd5ae034e782275bd1a9c27eed10145ee4e2116cdf
- orthogonal_annotation_route.py:
  0ede7c0992a771b0a551e9a32bcca53a3be365bc3d35919c8db3ee56e50a3def
- discipline_dxf_package.py:
  accdac770a02c240e23cf4b2adfac7b8360c14b67bf3f4724cc62c5f98694476
- src/backend/tests/fixtures/phase28i_rcp_joint_requests.json:
  2c2da3bb36deeab9b381064d060964258216b747c402db80220637323c70b484
- test_sanitary_annotation_layout.py:
  a424560e97f91dae0da79ba1d972d3fdbfc6ccdd8f940a3821a50046cf802ce9
- test_phase28_mep_dxf_mapper.py:
  e3b8460c33592fa1bd8490e74c6cb155abb40e445547d0eaf26d418c29d98b54

Scoped Ruff and changed-file whitespace checks pass. No unrelated dirty files
were reverted/staged/committed. The fixture is in the existing backend tests
fixture directory, and new diagnostic scripts remain under scratch/.

## Remaining Gates

Next resolve actual E-201 joint rail/route feasibility using the new captured
placement and source geometry; do not rerun obsolete frozen power coordinates
to claim this placement change works. Keep source inventory, glyph size,
clearance and scale unchanged. P-211/212, preferred-scale RCP details, section
assemblies/source gaps, complete native/Ref80, same-run documents/BOQ/Canvas,
live UI/account isolation/cleanup and human editing remain OPEN.

Backend CI scope includes the new test/fixture, but Cloud/Live execution is
NOT_RUN. No Actions/GCS uploads; these checks are local, not a claim about
global monthly billing. Original Phase28I is not closed and no LOD350 claimed.
