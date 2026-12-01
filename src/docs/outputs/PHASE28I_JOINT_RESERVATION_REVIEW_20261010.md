# Phase 28I Joint Reservation And Conflict Diagnostics

Date: 2026-10-10. Workspace: D:/Linux_Work/SCAFFOLD_canvas_detail.
Acceptance: complete readable source-linked leaders, unchanged clearance and
scale, no omitted source requests. Original closure remains ACTIVE/NEEDS_EVIDENCE.

## Changes

`orthogonal_annotation_route.py` excludes already-planned reservations from
future obstacles. Actual emitted candidate paths, not stale provisional paths,
constrain later routes. Invalid provisional routes are replanned against actual
prior/future geometry. Limits remain 24 joint attempts and the existing bounded
single-route exploration. No coordinates, names, scale or engineering values
are changed; no shared trunk or hidden label is accepted.

The terminal error now reports pending plan count and the last four source /
blocker dependencies. Exhausting a bounded search is inconclusive, not proof
that no geometric solution exists. Static-path failure remains separate.

## Verification

- Current diagnostic change: 32 PASS, 0 errors/skips, 1.96 seconds.
  Receipt scratch/joint-conflict-diagnostics-20261010.xml SHA-256
  ffa560cc17b3360c6274046c16759377a129764fcf8591e42965f0474abcf75c.
- Reservation lifecycle regression exercises actual routing with a controlled
  retry-budget interruption, then independently checks unresolved reservations,
  all source IDs, anchors, landings, orthogonality and pairwise 1mm clearance.
  This controlled branch case is not evidence of the complete house output.
- In-process mutation restoring stale future reservations: 1 expected FAIL,
  0 errors, proving the lifecycle regression rejects that defect. Receipt
  scratch/joint-stale-reservation-mutation-20261010.xml SHA-256
  9d6a675b75112d547a38f36c0abd973766af508f7013a3ab5d63a41d1b2f276d.
- Earlier lifecycle-only CAD truth suite: 262 PASS, 0 errors/skips.
  Receipt scratch/joint-reservation-truth-regression-20261010.xml SHA-256
  a933c80432e7a4d0750fcf6a95991ba8e5d22a7a8421b1ff9ced74a48c5100c8.
  Fresh current diagnostic producer truth regression also passes 262 tests,
  0 errors/skips, 17.33 seconds: scratch/joint-conflict-truth-20261010.xml
  SHA-256 0793fa96953440dca8859c0e3bb2b6bf7debe949defdf0dc5795f6794369cca7.
- Scoped Ruff passes. Earlier test-design failures and the mistaken DB seed
  setup invocation remain separate receipts; none counts as product PASS.

## Actual Frozen Geometry Outcome

Session 94202 completed with exit 1, approximately 407.89 seconds. All 36
frozen actual paper requests were supplied; source
b48878ff-4faf-533e-adba-bde4c0f49a8b still exhausts 24 joint attempts.
Request file scratch/rcp-host-gate-canonical-source-20261010/routing-failure.json
SHA-256 7ddcf63f1e279db88ff44c89c474b1f07382d321da0957db60b701754b934182.
Bounds: (49.5,78,370.5,286) paper mm. Replayed producer SHA-256
569a63962ebdda9a6116186f79b1f99e4051792888079f0258b1ece8399b4e00.
The later diagnostic error change did not run in that replay.

This is frozen paper geometry, not a regenerated current package or native
plot. It contradicts any claim that E-201 dense overview is fixed. No repeat
expensive whole-house replay is justified solely by richer error wording.
Next implementation must address actual conflict-dependent placement/routing
and preserve the full overview plus source-backed readable detail coverage.

## Delivery Limits

No deploy, cloud dispatch, Actions/GCS upload, native export or human approval.
P-211/212, source-backed section assemblies, RCP preferred-scale detail,
same-run documents/BOQ/Canvas, per-sheet Ref80, live isolation/cleanup remain
open. External reviewers are NOT_RUN per user restriction; self-review only.
Current producer SHA-256
1cd86857c5a3bb8004f880e9fab880ac97b3885c262b0dfce0f2b65d2a494ee4.
Current test SHA-256
2b7b7e0f9f9c02c95cd4512031aa4d313db275efc8b562a5fee21a75f56ee3ac.
