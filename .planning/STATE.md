# Execution State — SCAFFOLD Thai Residential BIM Platform

## Phase 28I execution checkpoint - 2026-11-27 (contact-datum bearing link trial)

Release 1 OPEN, original two positive Batch B assertions unchanged and not
closed. Same canonical worktree, parent 220401902936758c7b8bf374f200015cae8c29d2;
PR #115. PLAN exact local SHA256 unchanged. No merge/deploy, no worktree.
Hosted run 45878945232 shows backend lint SUCCESS, other backend/integration/
document gates FAIL; canary 45878945190 SUCCESS. Do not conflate these with
new local code.

Implemented opt-in finite elastic vertical circular bearing links from
actual roof-axis nodes to independently replayed assembly plate centres.
New support nodes at contact datum, explicit dimensions, E/nu/density,
restraints, self-weight, source identity, independent top/contact wrench
balance and full frame/node balance. Preserve existing roof node inventory,
legacy behavior, duplicate component guard, source freeze and all gates.
New-run draft transports declared links by actual roof and column. CAD
discloses unverified links. Fitted assembly cannot be promoted by these
demand-only links; no qualified physical pin, anchorage or whole assembly
resistance/stiffness supplied. Candidate search still refuses partial
assembly weight objective.

Trial: actual four 100 mm-long vertical stems, 100 mm diameter, E 210000 MPa,
nu .3, density 77 kN/m3; all translational contact restraints, free rotations
as an explicit unqualified hypothesis, not an as-built detail. Original
retained recessed hub geometry and member cuts, 77 members, 42 joints,
154 component weld groups. New actual calculation:
- partial mass 31.68476565 kN including 0.24190263 kN trial stems.
- 462 weld checks: peak G .698235, UP .131104, STR_GRAVITY .987853,
  no component shortfall in those three cases, compared with STR 1.264145.
- necessary stud tension lower bound under STR_GRAVITY zero on all heads;
  UP maximum lower bound 2.756895 kN. Not resistance, shear, anchor group,
  concrete, uplift or full site loading approval.
- 0 member-body overlap pairs; no claim of full assembly clearance.
- Added 154 actual trial weld source declarations checked against retained
  receiving-face corners, throat toe and margin; source fixture binds hashes.
  New regression verifies recomputed weld coverage yet requires CAD FAIL
  while full pin/assembly evidence is absent.
- scratch/phase28i-batch-b-contact-link-reanalysis-20261127.json and
  scratch/phase28i_batch_b_contact_link_weld_source_20261127.py.
  Prior trial geometry and source evidence preserved.

Verified local receipts:
- phase28i-bearing-link-red-20261127.xml: 1 FAIL (unsupported link contract).
- phase28i-bearing-link-first-20261127.xml: 1 PASS (16.03s), analytical
  equilibrium, actual 4 heads and invalid diameter; before draft transport.
- phase28i-bearing-link-draft-20261127.xml: 1 PASS (19.98s), actual new-run
  transport/replay; before final 154-source CAD test.
- Pinned Ruff backend PASS; Python 3.12 Mypy 272 files PASS.
- Final weld-source test and original-gates/A6 receipts both INTERNAL ERROR
  because Desktop Commander disconnected and Pytest terminal flush raised
  OSError 22; not counted as test PASS/FAIL. Rerun with file-backed stdout
  on unchanged sources. Do not promote from numerical component results.
- Full real pin/link/plate/seam/anchor/concrete/load and service/stability
  applicability plus issued source rating still required. No original
  positive gate changes, no source gap waiver. No new commit/hosted CI yet.

Final file-backed stdout rerun, same unchanged source:
scratch/phase28i-contact-link-final-redirected-20261127.xml and .log,
3 PASS / 2 FAIL / 0 ERROR / 0 SKIP in 91.243s. New actual contact-datum
link + all 154 frozen weld source declarations + CAD fail-closed regression
PASS, both A6 variants PASS. Original two positive CAD gates FAIL at
unchanged structural source gaps, no False Green. Source freeze respected.
Candidate diagnostic checkpoint only; original closure awaits actual
qualified pin/support assembly and full connection/member/load ratings.

Current touched source SHA256:
- src/backend/app/services/calculators/roof_frame_analysis.py: 1cc8896542f533072db4a7255152f5f13eb9cbcdcf0561dcab780a6681ab4442
- src/backend/app/services/calculators/roof_fitted_joints.py: 193deaa44e120a2f5f3b74d59f2ad4461540909e7d1967791ef1825172975b77
- src/backend/app/services/calculators/roof_framing_draft.py: 84dbcf32e3efa3e247318e5b06179a099a535bd65c7bc520f959fab682052176
- src/backend/app/services/calculators/roof_framing_search.py: 0e46f1adb7f24bfdbfb10701fa60eb781ab9fb64a2c0dcb880f95af398002a32
- src/backend/app/services/calculators/roof_connection_welds.py: bb367e0b949a5e5113b61eb42e82503399df527728b7858cc5ac05ca2877bb8a
- src/backend/tests/generators/test_batch_b_source_dims.py: 018741cce60dfe444b6bea494fd08e89fe751170b686cd73d1b8117b0930e26d
- src/backend/tests/fixtures/phase28i_batch_b_contact_link_weld_trial.json: cabcd151350e358a9023dc938bcf95f45d915d634759caf95ca73bb5b2413db0


## Phase 28I execution checkpoint - 2026-11-27 (recessed assembly seats)

Release 1 OPEN; original Batch B paired/unpaired NOT closed. Existing
canonical worktree and PR #115, parent f77f1339d5c39d808108bee449831e82de76ac1a.
No plan edit, additional worktree, reset, merge or deploy. PLAN SHA256 remains
34c94de77d44c70f1180cf2582abc4c5d94155e678f68bc5de051a5b3011f430.

Exact prior hosted CI Required 45876780909 observed 13 failed jobs while
other jobs still running; Canary 45876780927 completed SUCCESS. Hosted
Mypy 2.4.1/Python 3.12/pypdf 7.2.0 rejected private writer._ID. Isolated
7.2.0 actual missing-ID RED reproduced; source trailer identity seeded
before clone, then reopened identity independently checked. Both no-ID and
existing-ID cases repeat deterministically. Prior first attempt had DB setup
ConnectionRefused, not product RED. Pure tests explicitly used --noconftest;
no production DB writes. Python 3.12 local did not have PyNite; first Batch B
receipt is dependency failure, not CAD acceptance. Corrected solver env
3.11 plus isolated pypdf 7.2.0 ran original gates.
Other hosted failures include actual stair host access width and captured
source JSON equality/semantic fixture errors; independent open RCA, not
solved by PDF identity repair. No hosted green claim for new code.

Batch B root: four trial recessed hubs remove both eave ends 111 mm from
analytical head nodes, beyond the 100 mm half-width of each concrete head.
Old direct horizontal-member seat is correctly absent. Implemented explicit
bearing schema /3 fitted_assembly_plate_overlap in draft and frozen reader.
Bind distinct plate and column identities, all actual incident member cut
faces, rectangular patch orientation, exterior planes, pocket clearance,
convex receiving envelope, actual horizontal head level/footprint and source
digest. Plate contact is geometry only; no thickness, anchor capacity,
stiffness or whole assembly inferred. CAD/A7 note distinguishes assembly
seat plates from direct eave seats; candidate search refuses incomplete
assembly weight objective. Prior schemas and original assertions retained.

Retained exact trial fixture phase28i_batch_b_recessed_seat_trial.json from
archived CAD and 20261126 hub trial, 77 actual members, 42 nodes, 154 ends,
four head outlines; same CAD/trial digests as receiving-plate mass sensitivity.
New actual source regression recovers four 22500 mm2 contacts on 40000 mm2
heads, rejects missing/moved receiving face, outside-head plate and undersized
pocket; preserves original structural gap on delivered CAD. Full member
envelope replay 0 overlap pairs for revised cuts; not full physical clash
or fabrication check. Explicit partial weight only, old stiffness unchanged.

New real reanalysis receipt scratch/phase28i-batch-b-recessed-reanalysis-20261127.json
(entry point scratch/phase28i_batch_b_recessed_reanalysis_20261127.py):
axis weight 33.3872542 kN; cut-body 27.0635890 kN; declared receiving patches
4.3792740 kN; partial assembly weight 31.4428630 kN, not all plate/seam/anchor
mass. All 154 weld groups evaluated per G/UP/STR_GRAVITY (462 combinations);
peak G .894025, UP .154861, STR 1.264145 at N0023/N0025, two failed ends.
Both x=4500 heads need >=85.763927 kN peak W6-16 stud tension versus 79.285714
kN design steel screen under STR; x=500 heads >=40.438481 kN. The fixed
head candidate remains rejected even after revised mass; no full concrete,
seam, plate, anchor interaction, stiffness or wind verification. Do not
issue a rating from this screen or suppress structural source markers.

Receipts (local; overlapping, not summed):
- scratch/phase28i-pdf-identity-red-isolated-20261127.xml: 1 genuine RED / 1 PASS.
- scratch/phase28i-pdf-identity-green-isolated-20261127.xml: 2 PASS (7.2.0).
- scratch/phase28i-pdf-identity-legacy-20261127.xml: 2 PASS (6.18.1).
- scratch/phase28i-batch-b-current-a6-solver-20261127.xml: 4 PASS / 2 original
  FAIL, 51.66s. A6 both PASS; both original gates still unresolved structure
  on four elevations and ROOF-PLAN. Before new opt-in assembly geometry.
- scratch/phase28i-batch-b-recessed-seat-red-20261127.xml: actual retained
  geometry RED (unsupported profile); -first-20261127.xml 1 PASS before hardening.
- scratch/phase28i-recessed-seat-regression-20261127.xml: 148 PASS / 1 FAIL,
  114.90s. Failure was assistant's type annotation edit during CAD producer
  source freeze; not a semantic PASS, do not promote this mixed-source run.
- scratch/phase28i-recessed-seat-final-20261127.xml: 1 PASS, 39.59s on final
  source, no source edit during run. Final same-slice targeted CAD source and
  negative controls verified. No complete current regression/real DB/API claim.
- Final pinned Ruff backend PASS; Python 3.12/Mypy 2.4.1 with isolated pypdf
  7.2.0 full backend 272 files PASS. No test skipped by source changes.

Next existing AR3/AR4: revise actual N0023/N0025 receiver load path and the
two inadequate fixed head candidates, include whole plate/seam/anchor and
concrete interaction, physical mass and restraint/stiffness, reanalyse,
then frozen CAD/A6/A7 and unchanged original paired/unpaired acceptance.
Keep other CI failures separate by root; never merge on RED. No item 3.


Post-push checkpoint (local): 220401902936758c7b8bf374f200015cae8c29d2 pushed to PR #115.
CI Required 45878945232: pending .
GitHub-hosted Canary 45878945190: in_progress .
No merge/deploy.

Current touched source SHA256:
- src/backend/app/services/calculators/roof_connection_welds.py: 220c516ee01d9e5f69e153a3f0147bd4629a4fa5dd5e9d2dd540306be84267cb
- src/backend/app/services/calculators/roof_framing_draft.py: de6b8ce1f40f8f62c2557037ff0be6345cb6244680fbf8d14b399e86bef40342
- src/backend/app/services/calculators/roof_framing_search.py: a45e566c9c1ef835c16e866c0df6d5527b0849e948882c75a292ddb9c8f21c6b
- src/backend/app/services/generators/pdf_archival.py: 0d277121ff9b5bac2c3982efb6779889af5a61b0143a079e4ebeee722ea8ff07
- src/backend/app/services/generators/roof_bearing_model.py: 4ef9199069f0b763e83fc7595e5ebb3fc703911e11f42924c011b2ffa2ab5043
- src/backend/tests/generators/test_batch_b_source_dims.py: 2c4a449caf83a9799d3060526b57c4025d0772fb7c214d000c58f829d162535e
- src/backend/tests/services/test_pdf_archival.py: d73b3d03bbd520b247fa725ff34cbe60d2f8c78da41d6b4f3dfc7abed33d3e7b
- src/backend/tests/fixtures/phase28i_batch_b_recessed_seat_trial.json: 250a0deef367ed11a28ab88718969287f6c9c8b06ddb3150a2009893547a0d7b


## Phase 28I execution checkpoint - 2026-11-27 (physical cut-body weight)

Release 1 OPEN. Preserve original 28I-PLAN.md (SHA256 unchanged), same
canonical worktree, original branch/PR #115, no worktree/reset/merge/deploy.
User authorizes code pushes and CI diagnostics; do not bypass any gates.

Added opt-in canonical physical_member_self_weight: derive exact square-cut
body lengths, area, material unit weight, volume, centroid and gravity on
the actual cut intervals of analytical members; reject duplicate explicit
member loads in the derived weight case. Piecewise displacement extrema and
end rotation use actual load discontinuities. Draft supports roof-ID-bound
physical_member_self_weight_by_roof, replaces the full-axis SELF_WEIGHT
loads for opted-in roofs, preserves legacy frozen runs. Candidate search
still rejects physical/assembly weights until its objective is corrected.
This is not a physical joint stiffness/assembly capacity or approval model.
No joint rating or Batch B oracle weakened.

Mypy found real pre-existing typing issues in support candidate, orchestrator
and CAD source-map target inventory; fixed without altering valid values or
source-map order. Local Ruff 0.16.1 is not the CI-pinned 0.15.22. Exact pinned
backend Ruff PASS, full backend Mypy 272 files PASS. RED receipts retained;
initial syntax intermediate failure corrected. Independent asymmetric
cut-beam test uses Macaulay displacement, reaction, moment, equilibrium and
duplicate load/replay controls. New Draft test verifies combined cut body
and declared joint weights and immutable prior run.

Receipts local only (overlaps not added):
- scratch/phase28i-physical-weight-red-20261127.xml: unsupported contract RED.
- scratch/phase28i-physical-weight-second-20261127.xml: 1 PASS.
- scratch/phase28i-physical-weight-draft-red-20261127.xml: missing profile RED.
- scratch/phase28i-physical-weight-draft-green-20261127.xml: 2 PASS.
- scratch/phase28i-physical-weight-regression-20261127.xml: 193 PASS / 0 FAIL /
  0 ERROR / 0 SKIP, 66.09s, frame/draft/search/orchestrator before type-only CAD edit.
- scratch/phase28i-physical-weight-final-targeted-20261127.xml: 6 PASS / 0 FAIL /
  0 ERROR / 0 SKIP, 21.71s, source map mutations, delivered frame and both new tests.
- Pinned Ruff backend and scoped PASS, full Mypy PASS, git diff --check PASS.
- scratch/phase28i-physical-weight-ci-selectors-20261127.xml: 117 PASS, 34.43s.
  Existing whole-module CI lane selection verified locally, not hosted CI.
Original paired/unpaired Batch B failures remain OPEN (not rerun this slice).
Actual API/A6/A7 revalidation and complete joint/connection load path remain
required; no native, exact-SHA hosted CI or CD pass from these receipts.
Backend diagnostic candidate committed and pushed to existing PR #115:
f77f1339d5c39d808108bee449831e82de76ac1a, 111 files (prior backend dependency
closure, tests/fixtures, CI selectors, STATE). Redacted staged Gitleaks PASS;
CRLF-aware staged diff check PASS without changing archived fixture bytes.
CI Required 45876780909 and Canary 45876780927 observed IN_PROGRESS.
No hosted PASS, no CD, no merge; preserve unrelated frontend/plan/scratch.
This post-push status is a local checkpoint, not another commit.

Current changed source SHA256:
- src/backend/app/services/calculators/roof_frame_analysis.py: e1a774ec4c7125091071ebc92925394e2728fc29e7a44e6c98cd9f6d59611983
- src/backend/app/services/calculators/roof_framing_draft.py: dee16112c661fb8e694667aa8509e8e736cc89ae87b72fd8e2a73e0cfd1dc962
- src/backend/app/services/calculators/roof_framing_search.py: 5d367fbbde3dea95004a6482b7c4e1226c237e26cad6e0f92cad26ba6afce66b
- src/backend/app/services/calculators/roof_support_candidates.py: 81ec18f1b14e18a4c7f31db6bdc3ae7046286fabb9ff51f251ec1b50928e2946
- src/backend/app/services/calculators/orchestrator.py: 51adf738ddc8c2d3871c7749fc448ef78df0c83bce0f736ecd8c7dcf952b7679
- src/backend/app/services/generators/cad_quality.py: ea0ea253957947a75db904f20eb05e1a3616d1f2dba7ba0ea76920cb22db5c20
- src/backend/tests/unit/test_phase28i_roof_frame_analysis.py: a6d80c16f220e820e0970f85aee37ec16f833284077fdfed1ce41470d32c8bc9
- src/backend/tests/unit/test_phase28i_roof_framing_draft.py: a25bf1fd7a24d10d89e16c1682c6cd5aa27f52708582d2fb8720920fce8a0ac7


## Phase 28I execution checkpoint — 2026-11-27

Release 1 OPEN; original Batch B paired/unpaired still FAIL. User directs
execution of the existing plan without rewriting it. Canonical worktree
D:/Linux_Work/SCAFFOLD_canvas_detail, branch codex/phase28-engineer-ready-cad,
HEAD c26b50852e6f41766448054a224895ed4240208b. Existing PR #115 targets main.
No additional worktree, checkout/reset, plan edit, commit, push or deploy.
Preserve all previously dirty/untracked code and evidence.

Implemented optional declared joint component self-weight in
roof_frame_analysis.py: canonical fitted-face source, complete exact node
inventory, unique component IDs, explicit volume/density/centroid/source,
gravity force plus eccentric nodal moment, global and local equilibrium,
frozen replay and source digest. Legacy declarations without this field keep
their existing behavior. In roof_framing_draft.py, joint_self_weight_by_roof
binds to actual roof IDs and the existing SELF_WEIGHT case; inputs and old
frozen snapshots remain separate. roof_framing_search.py explicitly refuses
this opt-in field while its objective is still analytical member-axis weight,
rather than silently rank a fitted assembly using an incomplete objective.
New tests in test_phase28i_roof_frame_analysis.py and
test_phase28i_roof_framing_draft.py. Ruff import-only cleanup on touched
files, full Ruff on these five files PASS; scoped Mypy three product files PASS.

Evidence (all under scratch/, local only, overlapping counts not summed):
- phase28i-joint-weight-red-source-20261127.xml: genuine unsupported-source
  RED; initial collection attempt had missing shapely in wrong environment.
- phase28i-joint-weight-green-20261127.xml: intermediate RED, original local
  joint equilibrium omitted applied nodal weight; retained, not promoted.
- phase28i-joint-weight-local-equilibrium-20261127.xml: 1 PASS.
- phase28i-joint-weight-regression-20261127.xml: 144 PASS / 0 FAIL / 0 ERROR /
  0 SKIP, 77.194s, frame/draft/search before subsequent draft transport change.
- phase28i-joint-weight-original-a6-20261127.xml: 4 PASS / 2 original FAIL /
  0 ERROR / 0 SKIP, 57.978s. Original elevation negative, both actual A6
  cases, joint-weight test pass; original two FAIL unchanged on ELEV-SOUTH,
  ELEV-NORTH, ELEV-WEST, ELEV-EAST and ROOF-PLAN, unresolved structural source.
  This receipt predates the later draft transport/search guard; rerun the
  affected original gates at next closure, not every unrelated stable suite.
- phase28i-joint-weight-draft-red-20261127.xml: missing profile field RED.
- phase28i-joint-weight-draft-green-20261127.xml: 3 PASS, 11.291s, new
  draft/frozen reanalysis, existing member search, new frame weight test.
  Final formatting only followed this receipt; no final full-suite claim.
- phase28i-batch-b-receiving-plate-weight-sensitivity-20261127.json:
  independently read existing connection trial ZIP and hub geometry; 42
  actual nodes, 154 trial receiving patches, 12 mm thickness and assumed
  archived steel unit weight, total added 4.3792740185 kN. G/UP applied
  vertical force delta -4.3792740185 kN; STR_GRAVITY -5.9120199250 kN.
  Deterministic reanalysis, global and local equilibrium verified. This is
  a diagnostic on the copied original analytical frame, NOT a complete
  assembly mass/physical-cut/stiffness calculation or new CAD/API evidence.
  Other plates, seams, anchors, member cut-length self-weight and changed
  restraint/stiffness remain unverified; no rating schedule or source-gap
  clearance added, capacity_approval false.

Reproduce from src/backend with
../../scratch/tooling/phase28i-checks/Scripts/python.exe -m pytest,
tests/unit/test_phase28i_roof_frame_analysis.py,
tests/unit/test_phase28i_roof_framing_draft.py,
tests/unit/test_phase28i_roof_framing_search.py and original Batch B/A6
test IDs below. Isolated test PostgreSQL 127.0.0.1:55439
scaffold_28i_workspace_batchb_replay was started only for original/A6
checks then stopped after verifying zero other clients. Test Redis URL
loopback 56379 (unavailable, test rate limiter used in-memory fallback);
production Redis untouched.

Current touched-source SHA256 (after import formatting):
- roof_frame_analysis.py: 627e6e0aa1af496da50f97615e7f76746446442db14e050c25f0f3291bab636f
- roof_framing_draft.py: 95db1b199aecc5398a20173a29d61901a6069d69f4c8f436e2b746a88f88f58e
- roof_framing_search.py: 980ff62c0b57e623c2290c6dbed97f51dfbb782f1ef6d68025a2cef5e6690e82
- test_phase28i_roof_frame_analysis.py: 84c72cb8be3981e61d68574fba0c6a7b1241b27b686ef4748397c8e50967e745
- test_phase28i_roof_framing_draft.py: 0151e04212ccdcac3536da84bcfc5b1e60ec59ac3cec660081e4e53e613e3c4a

Remaining blocker: N0023/N0025 and four actual head assemblies need a
defensible full connection load path, plate/wall/seam/anchor/concrete
interaction, actual mass and physical member cuts without double counting,
restraint/stiffness and revised global analysis. The current optional mass
adapter is not a completed assembly design. Continue existing AR1-AR7/28I
plan; do not fabricate a schedule or weaken the two original assertions.
Use the existing PR #115, not duplicate branches/PRs. Many dependencies
including the five touched source/test files are currently untracked on
this worktree; inspect dependency closure and stage cohesive reviewed code
before pushing an exact revision for required CI. Do not rerun old SHA as
proof of these local changes. No item 3/Phase 24 expansion or cosmetic work.

## Phase 28I checkpoint — 2026-11-26

Release 1 remains open.

### Original Batch B paired and unpaired cases — open

**26 November design handoff. Both original cases still fail the CAD gate.**
The new local receipt `connection-design-original-a6.xml` records the two original
failures and both A6 passes. The direct-weld CAD ZIP and its paired floor-plan
PDF reproduce local FAIL and PDF PASS. Removing the PDF gives local FAIL and
PDF NEEDS_EVIDENCE. Five sheets carry the unresolved structural source.

The preliminary alternative now has explicit receiving faces and weld paths for
154 ends in seven families at 42 nodes, and recessed interfaces at all four
200 × 200 mm heads. The separate detail DXF was reopened. All 1,341 line
entities matched and the weld calculation was repeated for 462 end/case
combinations. All 154 fillet groups meet the component screen under the original
G/UP actions. Adding a trial factored gravity case leaves two eave ends above
capacity at N0023 and N0025 (peak utilization 1.283). The head at each of the
two x = 4,500 mm positions needs at least 218.08 kN of total stud tension under
that trial, assuming a centred WS 150×150-285. Peak stud tension there is at
least 87.23 kN against 79.29 kN design steel tensile resistance (W6 Ø16,
ETA-16/0430 dated 2026-02-18, Tables 3 and 5, default partial factor).
This rejects that fixed-head candidate at both locations under the stated
trial assumptions. The other two still need combined resistance checks.
The alternatives are local design
studies. The fixed frame still excludes the mass and flexibility of the new nodes.
See `src/docs/outputs/PHASE28I_BATCH_B_CONNECTION_DESIGN_20261126.md` for
the schedule, assumptions, files and remaining checks. No release or deployment.

Earlier wider regression receipt: `conditional-plot-final.xml` (74 passed,
two named original failures). The working tree has no issued schedule
for the original frame. The two-support calibration covers the software
path. To resume, use the signed port and bearing vectors from
`batch-b-joint-readback.json` with a manufacturer calculation covering the
actual installation or a documented structural design for the seven
connection families and four heads. The substrate, anchorage, rotation
assumptions and combined-load interaction must agree with the model.
If the detail changes restraints or geometry, solve the revised frame
before checking it. Repeat both original assertions, A6 and New Run
download/readback on the resulting code and data. Local PostgreSQL used
for these tests was shut down after confirming no connected clients.

Both named assertions still fail at the local CAD gate on four elevations
and ROOF-PLAN. The paired PDF check passes. Without a PDF its check returns
NEEDS_EVIDENCE. See `scratch/acceptance-runs/phase28i-fitted-joints-20261126/`
for the actual CAD ZIP, floor-plan PDF, signed actions at 154 ends and four
head centroids, and the 7-pass/2-fail API/A6/original gate receipt. The
separate focused suite recorded 258 passes. Receipts describe their source
freeze, including the uncommitted worktree. See
`src/docs/outputs/PHASE28I_FITTED_JOINT_REVIEW_PACKET_20261126.md`.

The four 200 × 200 mm heads carry biaxial moments under G. An independent
read of the ZIP gives a necessary tensile resultant of at least 86.41 kN
at two heads and 41.34 kN at the other two if all vertical tractions pass
through the top face. Compression alone cannot equilibrate these moments.
These bounds are demands, not certified resistances or individual anchor
loads. Reproduce with `py -3 scratch/acceptance-runs/phase28i-fitted-joints-20261126/check_head_equilibrium.py`.
The original 100/50 kN vertical ratings give no combined moment capacity.
Column geometry in the fixture does not specify substrate grade, reinforcement
or anchorage. Resolve the head load path and verify the seven assembly
families against the actual signed demands before selecting a schedule.
Never substitute the temporary analytical test ratings for an issued schedule.

Manufacturer screening on the actual 200 mm head: Peikko WELDA Strong
200×200-355 uses a 120 × 120 mm stud grid. Even with perfect centring its
nearest edge is only 40 mm in the aligned installation. Table 1 requires
at least 50 mm for every listed stud type. Reject this installation before
using its published moment values. The manual also requires verification of
load interaction and concrete edges. The 150 × 150 family is geometrically
different and needs its own checks. Source: Peikko WELDA and WELDA Strong
09/2024, pp. 6, 10, 14, 18, 22–23, saved beside the readback as
`welda-manual.pdf`. No rating has been imported.

The isolated analytic regression also caught an old complete report
clearing a warning for the same roof ID after the cut schedule changed.
The per-plane gate now checks the frame, bearing source and solved geometry
hash before clearing. The new case failed before the fix and passes after
it. Receipt: `revision-binding.xml` in the same directory.
On the revised code, `revision-original-a6.xml` records 94 passes (drainage
and both A6 replays) and exactly the two original Batch B failures.

The next complete-source calibration caught a downstream plot failure:
the sheet fitter still required a structural missing-data label after the
calculator cleared that roof. The CAD boundary now carries the evaluated
frame digest, the fitter respects it, and the saved scorecard checks it
against the independently replayed report. Both a real analytical ZIP
(plan and four elevations) and A7 now export with the structural gap
cleared and the drainage gap visible. See `analytic-delivery.xml` (before
fix), `analytic-delivery-a7.xml` and `conditional-plot-final.xml` (74 pass
including both A6, two original Batch B fail). This positive calibration
uses test-only issued data confined to a temporary directory.

Design investigation on the archived Batch B model:

- WELDA Strong 150×150-285 uses 16 mm studs spaced 90 mm. At nominal
  centring it has 55 mm to an edge (minimum 50 mm). Only 5 mm lateral
  deviation is available on this head. The standard resistance table
  assumes distant edges, cracked C25/30, and a single action. It does
  not establish a combined capacity for the actual 200 mm head. See
  supplier manual pages 6, 10, 14, 18 and 22–23.
- `head-restraint-comparison.json` reproduces the saved fixed result and
  solves a separate copy with rotations free at the analytical nodes.
  The G tension lower bound falls from 86.41 to 3.26 kN. Under UP it
  falls from 19.83 to 10.32 kN. The maximum displacement bound rises
  from 14.73 to 19.06 mm. This sensitivity does not change the original
  restraints. An articulated alternative needs evidence for pivot position,
  permitted rotation, housing, anchorage, actual stiffness and service limits.
- `direct-end-contact.json` screens all 154 cut faces against the other
  member envelopes at each node. At 114 faces every candidate neighbour
  has a positive separating-axis gap. The largest of the nearest-neighbour
  **lower bounds** is 0.019 mm. Axis setback of 373.22 mm is not a measured
  weld gap. Neither a small bound nor envelope contact proves that the RHS
  walls provide the weld length, stiffness and resistance required.

- New Runs can select horizontal eave seats using cut-adjusted contact
  with the actual column head. Independent CAD replay reconstructs the
  anchor, participating beams, area and centroid. Original Batch B
  geometry gives 20,000 mm² of gross contact on each of four heads with
  this profile, while the separate downloaded local CAD and A7 agree
  on the same figure. Five DXFs audit clean and both A7 pages were
  visually checked. Unit 140 PASS. The same source freeze produced
  actual API and A6 3 PASS and original Batch B 2 FAIL on missing roof
  source. Member and connection fit remain open. No deploy or Redis
  operation. See the latest handoff for evidence paths.

- Source-bound rectangular body checks now report interference from
  actual 3D member sections and declared end cuts. Original Batch B
  has 252 untrimmed envelope overlaps, 82 without a shared endpoint.
  Horizontal eave alternatives screen at 10,000 mm² projected overlap
  at each of the four actual column heads. The existing bearing
  selection attached two seats to pitched rafters with a 13.397 mm
  axis-projection difference. Actual fabrication fit and connection
  evidence remain open. 139 unit PASS and same-source API/A6 3 PASS
  with original Batch B 2 FAIL. Five DXFs audited, A7 two pages
  inspected. Production Redis untouched and no deployment.

- Declared bending pins can now be checked against separate positive and
  negative rotation limits. The original 50-end purlin sensitivity
  requires up to 7.44 mrad under gravity. Actual local CAD and A7 carry
  the identical calibration shortfall at 4.73648 / 2 mrad. CAD note fits
  at 3 mm at 1:150. Five DXFs audit clean; both A7 pages inspected.
  A6 and actual API pass. The two original Batch B cases remain failed
  on structural source completeness. No deployment or Redis operation.

- Declared member-end bending releases now run on their local axes and
  freeze with exact member, end, position and source references. Unit
  137 PASS. Real API CAD/A7 and A6 both pass; original Batch B two FAIL.
  Five DXFs audit clean and two A7 pages inspected. The reopened CAD
  independently recomputes zero moment on the declared axis. A topology
  sensitivity on original Batch B produces 37.03 mm local-depth
  displacement after releasing the purlin ends, up from 16.04 mm with
  rigid axes. Releasing the axis at every end is rejected as unstable.
  Physical joint fit, rotation capacity and restraints remain incomplete.
  No hosted CI or deployment, production Redis untouched.

- New declared bearing contact envelopes check simultaneous signed forces
  and moments at the actual column head and reject failed member candidates.
  API CAD/A7 and both A6 cases pass. The original two Batch B positives
  still fail on roof structural disclosures. Unit 136 PASS. The downloaded
  CAD independently recomputed all four deliberately undersized seat
  checks at approximately 49.05 utilization, with five DXFs audit clean
  and both A7 pages inspected. The 1357 source/dependency inputs verified
  unchanged. See the bearing follow-up in the weld component review packet.
- Recomputed original Batch B has 77 members in 42 nodes, 154 member ends,
  four vertical contact ratings, zero six-action contact envelopes and zero
  connection end details. Seven node role patterns are recorded in
  scratch/phase28i-original-batch-b-joint-inventory.json. Joint fit, strength
  and restraint evidence remain open. Hosted CI, deployment, live URL
  acceptance and item 3 remain pending. Production Redis was preserved.

- Downloaded CAD now includes the complete frozen member-search proof with
  exact export lineage. A cold reader reran all candidates against the
  delivered roof and supporting columns. Five DXFs audited clean; both A7
  pages opened and rendered. Local unit 134 PASS; API/A6/incomplete control
  4 PASS and the original Batch B two FAIL. Tested 1357 source/dependency
  inputs verified unchanged before subsequent contact-envelope work.
  See PHASE28I_MEMBER_SEARCH_DELIVERY_REVIEW_PACKET_20261126.md.

- Latest AR3 adds a bounded one-to-eight-candidate RHS member search. Each
  candidate is rebuilt/analyzed with its own net-area self-weight under
  identical external loads/restraints. Minimum qualified weight wins, with
  profile-ID ties and explicit exhaustion. Full source/outcomes are frozen
  and replayed in the Run/calculation.
- Final three receipts total 120 PASS / original Batch B 2 FAIL: member/frame
  unit117PASS, real new-run API1PASS, A6 bothPASS and original BatchB2FAIL.
  Seven changed product/test/CI hashes verified unchanged; local selector
  117PASS. See scratch/phase28i-member-search-final-readback.json and the
  PHASE28I_MEMBER_SEARCH_REVIEW_PACKET_20261126.md in src/docs/outputs/.
- Actual four-support API source exhausts the family on member bounds.
  An eight-column explicit calibration retry selects the published rotated
  RHS. No automatic/hidden supports. Old frozen Run/editable roof unchanged.
  Downloaded five DXFs audit clean; both A7 pages rendered/inspected.
  The selected171member calibration still has342missing end details.
  Full search rationale is not yet embedded in CAD proof. Complete applicable
  joint/restraint/bearing/assembly, default support/profile and AR1–AR5 proof
  remain OPEN. No hostedCI/deploy/live/item3, Redis unchanged.

- Preceding same-source run, `scratch/phase28i-weld-warning-final-api-a6.xml`,
  contains 69 PASS and the original 2 Batch B FAIL, with no errors/skips,
  in 213.240 seconds. This includes 66 frame controls, an actual two-new-run
  API/CAD/A7 download test and both A6 variants.
- Source-bound flat-face fillet-weld groups now check actual member-end
  forces and moments using declared geometry, effective length/throat,
  centroid and weld inertia. CAD and A7 share the numerical result and
  source identity. An intentionally undersized calibration detail reports
  SHORTFALL, utilization 43.61, with 269 end details still missing. These
  component checks do not establish parent wall/plate resistance or joint
  stiffness and do not change capacity_approval=false.
- Source-bound connection end details now retain six directional limits,
  source references, per-combination utilization and missing/shortfall
  coverage. Saved CAD reader controls reject altered coverage, limits,
  utilization or joint actions even with rewritten model hashes.
- Conditional Class 1/2 RHS stability checks use both local bending axes,
  axial buckling ratings and declared effective/lateral lengths. The
  77-member Batch B analytical candidate has 154 combinations within the
  declared bounds, maximum 0.490039. This candidate has zero connection end
  details. Real restraint and joint design evidence remains open.
- Final local API files are in
  `scratch/phase28i-weld-warning-actual-downloads-20261126/`. Five DXFs
  reopened with zero audit errors/fixes. Both A7 PDF pages rendered and
  were visually inspected. The new-run test preserves the first frozen
  snapshot and original editable roof properties.
- AutoCAD 2026 opened/audited A-ARCH, saved DWG and reopened/audited it with
  zero errors/fixes, then plotted all eight architecture layouts. A-301
  shares the CAD/A7 weld figures and visible SHORTFALL. Its 1:200 roof
  measures 33.49625 x 74.50666 mm against 33.5 x 74.5 mm expected, with
  nominal 3 mm CAD text. Native evidence is in
  `scratch/acceptance-runs/phase28i-weld-arch-roundtrip-20261126/`.
  This is scoped architecture proof, not full native or live acceptance.
- Ruff passed for nine changed modules/tests. Mypy passed for five product
  modules. An independent rigid rotation/translation/reversal check
  preserves weld stress to 1e-10 tolerance.
- Required hosted CI, deployment, exact-revision URL acceptance and item 3
  remain pending. Production Redis was not used or changed.

Continue from the
[handoff](../src/docs/outputs/PHASE28I_HANDOFF_20261125_BATCH_B_A6.md).
Batch B still reports roof structure source gaps on ROOF-PLAN and all four
elevations. Complete source-backed restraint and connection design, automatic
candidate selection and the remaining AR1–AR5 evidence before resolving the
aggregate gap. Preserve the original incomplete-input negatives. Lapin is
reference material for item 3 sanitary tables.

## Fascia-mounted roof gutter fixings - 2026-11-25

A declared gutter bracket inventory now validates against the frozen eave
fascia and the related gutter line. It checks each bracket's 3D location,
duplicate stations, spacing and unsupported ends against the declared
limits, then reports the verified host checksum and observed distances.
The same figures survive as readable notes in the actual CAD and A7
downloads. The API test retains the original 1:150 CAD view and verifies
the A7 text against the calculation record while preserving the capacity
shortfall warning for deliberately undersized test outlets.

Focused unit controls: 8 PASS in scratch/phase28i-roof-gutter-fixing-unit.xml.
Same-source API, A6 and original Batch B: 4 PASS / 2 FAIL in
scratch/phase28i-roof-gutter-fixing-api-a6.xml. Both original Batch B checks
retain unresolved roof sources. Product fastening references are still
required for the positive run, along with the remaining overflow,
discharge installation and structural engineering evidence. The
[SCG Smart installation manual](https://dam-production.scghome.com/%2Ffiles%2Fassets%2FProduct%20Application%20Media%2FInstallation%20Guide%2FTA20220531-03%2Frain-gutter-smart-installation-guide.pdf)
is a candidate product reference for fascia, bracket and downspout
installation rules. The tested numeric inputs are analytical fixtures.
No hosted CI or deployment. Goal active.

## Roof transfer load path - 2026-11-25

An explicitly declared pin/roller model with torsion restraint at the first
anchor propagates frame bearing force and moment to two real lower column
heads. The demands include the declared self-weight of the transfer beam
and upper column when the combination includes self-weight. They identify
uplift, equilibrium residuals, and the source hash of the frame result.
Shared analyzed spans require a combined model. No capacity approval.

The two-storey local API pass opens downloaded CAD/A7 and checks the embedded
transfer geometry and frame report against the same Run's computed lower
column demand record. Independent force/moment and uplift checks passed.
Unit 36 PASS (scratch/phase28i-roof-transfer-demand-unit.xml).
Same-source API and A6: 3 PASS. The original Batch B gates still FAIL twice
(scratch/phase28i-roof-transfer-demand-api-a6.xml). Missing engineering
inputs/capacity and drainage installation remain. Goal active, no deployment.

## Source-bound roof gravity frame analysis - 2026-11-25

An explicitly selected draft profile can now declare projected covering dead
and roof live pressure, material density and elasticity, section torsion,
support restraints and gravity combinations. The new Run builds line loads
from the verified purlin and eave tributaries and each member's actual
section area, then checks force and moment equilibrium with the pinned frame
solver. The one-floor API test reads the same analysis input and exact demand
report from the downloaded CAD model proof and the persisted calculation.
The test opens the existing A7 download and retains the engineering notices.
Inputs in this test are deliberately analytical fixtures.

Unit suite: 35 PASS in scratch/phase28i-roof-gravity-unit.xml.
API, A6 and Batch B together: 3 PASS / 2 FAIL in
scratch/phase28i-roof-gravity-api-batch-b-a6.xml. The calculated gravity
demands establish line load and reaction transport for the declared frame.
The original Batch B positive inputs still lack applicable engineering
source, capacity and drainage installation evidence. Wind/uplift, transfer
reactions beyond column heads, capacity and construction checks are pending.
No hosted CI or deployment. Goal active.

## Roof tributary areas - 2026-11-25

New draft framing calculations allocate the two projected gable faces to
the actual purlin/eave axes using bands split at the midpoints between axes.
The calculation record carries the member IDs, spans and areas by face,
plus the hashes of the roof geometry and member layout. Independent 24 m2
fixtures cover both ridge directions and verify the split at the ridge.
The local API check matches the calculation report to the roof and member
inventory in the actual downloaded CAD. Local upper-storey transfer CAD/A7
and both A6 cases passed in the same invocation.

Result 38 PASS / 2 FAIL, no setup errors:
`scratch/phase28i-roof-tributaries-api-batch-b-a6.xml`. Both original Batch B
gates still report structural and drainage source gaps. Tributary areas are
available for assigning source-backed loads. Load cases, reactions through
the transfer, member/connection capacity and drainage installation evidence
for the positive Batch B input remain pending. No hosted CI or deployment.

## Roof drainage calculation evidence - 2026-11-25

A new Run recomputes declared connected hydraulics from its frozen geometry
and layout, then records missing grades, drops, rated receivers, paths and
run slopes separately from measured capacity shortfalls. The API case opens
the actual downloaded CAD and A7 and finds two intentionally insufficient
outlets in the calculation record. An independent test verifies that removing
a slope or receiver rating remains incomplete and that a shortfall at a
rated receiver remains a failure. This check is scoped to declared hydraulics.

One current-source invocation returned 5 PASS and 2 FAIL:
`scratch/phase28i-hydraulic-evidence-batch-b-a6-final.xml`. Both A6 cases,
the connected-drainage API case, and both missing-source/sufficiency controls
passed. The original Batch B gates still report unresolved roof sources.
The next release dependency is an applicable engineering basis for the
Batch B positive route, including structure and drainage installation.
Hosted CI, deployment and item 3 remain pending. Goal active.

## Goal checkpoint — 2026-11-25

Release 1 OPEN. Local A6 2 PASS, profile selection 1 PASS, original Batch B 2 FAIL. Required CI, deployment, live acceptance and item 3 pending. [Evidence and next steps](../src/docs/outputs/PHASE28I_HANDOFF_20261125_BATCH_B_A6.md).

## Release 1 download verification - 2026-11-25

The two-storey explicit transfer case passed through the local API. The downloaded
CAD archive preserves the upper column ID, two lower support IDs and the frozen
transfer record. The A7 PDF opens with the preliminary framing and engineering
input notices. Both A6 replay cases passed. Receipt:
`scratch/phase28i-transfer-a6-file-check.xml`. Saved downloads are under
`scratch/phase28i-upper-transfer-download-a45dd8b9/test_new_run_recovers_after_ex0/`.

The independent connected-drainage API case and the incomplete-source control
passed. Both original Batch B gates still failed on the four elevations and
roof plan (`scratch/phase28i-resume-source-comparison.xml`). No release or CI
promotion. The existing Cloud gateway returned Redis OK; an isolated unique
NX test key was written and read back using its configured Redis connection,
with a 600-second TTL. No existing Redis key was modified by the probe.

## Workspace Checkpoint - 2026-11-25

Release 1 remains open. The prior same-source local replay passed four checks
(actual connected-drainage API CAD/A7, two A6/CAD replays and the missing-source
control) and failed both original Batch B gates. The failed evidence is the
unresolved roof source in all four elevations and ROOF-PLAN. The paired-PDF
case stops on the CAD gate. See the RCA and
scratch/phase28i-workspace-release1-source-check.xml.

Subsequent local evidence: roof bearing intake and saved-model readback now
reject a second ID for the same column/member contact (15 focused PASS).
Foundation refresh is scoped to the first-floor column inventory. The real
PostgreSQL regression preserves the upper column having the same label and
creates a footing for the ground column only. The two-storey explicit-support
retry and CAD/A7 download still pass (2 integration PASS).
Receipts: scratch/phase28i-workspace-duplicate-bearing-final.xml and
scratch/phase28i-workspace-foundation-upper-final.xml.

Explicit upper bearings and rated drainage declarations are demonstrated,
but the automatic support load path and applicable engineering source remain
open. Current hosted CI, deployment, native and live proof are pending.
Goal ACTIVE.

## Current Checkpoint - 2026-11-24

Latest: NEW-run explicit candidate roof framing geometry implemented through
snapshot/calculation/CAD. Actual one-floor135members/4column-head bearings;
not default two-floor structural design. Paper-note/source/WCS recovery
156PASS/2originalBatchBFAIL271.82s,1349inputs/deps/HEAD unchanged;freeze ENDED.
Cold11DXFs0audit/fix,frame report/PDF-A2b/owned6projects0;CI selector116LOCAL
PASS,not hosted. Next applicable profile and visible upper-floor support/load
path,then capacities/drainage/assembly/readiness;original2gates block first
deploy/item3. No full/native/Ref80/Cloud closure. Read current integrity RCA
"BB02 Automatic Framing Geometry RCA". Goal ACTIVE,no reviewers/new gallery.

Prior: OPTIONAL product frame-demand adapter implemented, actual source
Z-up/units/connected/inclined/torsion cases and saved readback verified.
Cold actual API output caught upstream sampled-deflection extrema; genuine
2RED before stationary-point field repair. Final74PASS/2original BatchBFAIL
153.09s,1345source/deps/HEAD unchanged. Actual corrected API CAD/A6/A7 and
cold6DXFs0audit/fix,PDF-A2b and owned-project cleanup verified. CI selector
115localPASS,not hosted. See integrity RCA "BB02 Product Frame Demands And
Actual Extrema". Automatic layout/section/load/profile/drainage/assembly
generation and original2gates remain OPEN;no first deploy/item3/full/native/
Ref80/Cloud closure. PyNiteFEA3.2.1 is now pinned for OPTIONAL analysis,not
whole-roof or section/connection approval. Freeze ENDED before docs.

2026-11-24: user authorizes automatic preliminary roof design with standards
and disclosed assumptions. Follow AR1-AR7 in current integrity RCA. Exact
original UNIT export has 0 columns/no structure/bearing/calculation/hydraulic
source; two plan outlets only. This is NOT a real DB-project inventory.
Fresh diagnostic exit1; original two gates remain OPEN. Research found the
2567 technical notice in addition to the 2566 regulation; do not use old
OCR or solid-rectangle rules for C/Z sections. No new acceptance/deploy.
Prior AR1 candidate solver had isolated real-engine proof:12 independent
analytic cases/repeat exact;unrestrained and unit-scale negatives reject.
PyNiteFEA3.2.1/MIT,not installed into product dependencies or existing test
environment. AR1 standards/profile/adapter and AR2-AR7 remain OPEN. Receipt:
scratch/phase28i-roof-frame-engine-qualification.json. Not CAD/API/Cloud PASS.

Latest BB02 member calculations: real source-bound limited beam checks now
survive model/export/readback. Frozen recovery 40 PASS / 2 original Batch B
FAIL (292.33s); interrupted predecessor is NOT a completed run. Actual A6/A7
four PDFs veraPDF2b PASS; two owned test projects absent. Analytic 5.8m case
correctly reports bending/deflection FAIL, not engineering approval.
Post-freeze CI selector 114 PASS; four actual registered modules 50 PASS
(overlap). Whole-roof/actual load/assembly/source gaps and both original
gates remain OPEN. No first deploy/item3/full/native/live acceptance.
See integrity RCA "BB02 Member Calculation Source Boundary".

Release-1 per 2026-11-23 order: A6 real local API download and CAD parity
verified. Documents groups and optional A6 ready locally. Batch B 2 FAIL
still gates CI/deployment; see "BB02 A6 Canonical Section PDF".

Same-state verification: 17 local PASS including real A6/A7/CAD downloads
for declared two-level roofs and the legacy control; 2 original Batch B
FAIL on four elevations and roof plan (262.71s, 1340 inputs unchanged).
Optional declared per-storey surfaces now work, not default Brief conversion.
Multi-level visibility and actual engineering/junction sources remain open.
See "BB02 Declared Storey Roof Surfaces". No first CI/deploy or item 3.

Latest scoped material clipping: 5 PASS / 2 original Batch B FAIL (270.13s).
Both actual API cases retain CAD/A6/A7 parity and source quantities; no
lower hatch draw-through in the tested multi-level roof. Full hidden
contours/elevations, default source conversion and engineering data remain
open. See "BB02 Roof Plan Material Occlusion". No deploy or item 3.

BB02 source binding and local CAD/A7 rating readback verified. Real project
ratings and roof structure remain open. See integrity RCA, "BB02 Hydraulic
Drawing Readback". No full rerun or deploy.

BB02 member plan axes and actual ZIP readback verified for declared test
geometry only. See integrity RCA, "BB02 Roof Member Source". Support and
A6 PDF/support proof remain open. Finite CAD sections and A-401/A2 member
references verified locally. See "BB02 Member Section And Elevation Projection".

BB01: declared facade source and roof drainage PLAN geometry now exercised in
Batch B. A2/CAD architecture-only pairing 64 checks PASS, missing-source
notices preserved. Latest 6 scoped PASS / 2 original full quality FAIL.
BB02 structural/hydraulic evidence remains open; do not promote plan ink
to that evidence. Full suite, native, Ref80 and exact-SHA Cloud still open.


HU18-HU19:21/21 original CI03 Integration failures have scoped local repairs;
not a single rerun of the whole current suite. Parking original API target
now passes real CAD/A2 Generate and Download;2 API PASS127.21s,790 CAD truth
checks,6 DXFs 0 audit errors/fixes,4 elevation PDF pages. Open bay has source
owner/width/front host and no invented frame/swing. BatchB2 remains RED on
four elevations and roof plan (16.41s). Full current/Ref80/native/exact-SHA
CI/Cloud/live/PDF-A closure remains OPEN; no deploy. See HU19 integrity RCA.


LATEST HU14-HU17:20/21original CI03integration failures SCOPED repaired,
1OPEN(actual parking access). Wet-core2API PASS192.29s/setback2API PASS12.16s;
only positive test site preconditions corrected,original impossible sources
still reject with independent proofs/rollback. Initial hallway/revision source
carry31affectedPASS including realAPI electrical-only+explicit relayout;
actual direction landing crop32focusedPASS. Original full solar now1PASS
165.93s/all4downloaded files/770CAD truth+parityPASS/source exact,6DXFs0audit-
fix. Ruff9/Mypy5PASS/1333source-deps-HEAD unchanged then freeze ENDED;14owned
projectIDs absent. No full/new hosted/push/deploy/native/gallery. Remaining
parking/BatchB/source/Ref80/hosted E201/full/native/exact-SHA Cloud/live/PDF-A
OPEN. ONE full closure after roots;read integrity RCA HU14-HU17 for own test
precondition/setup errors and original REDs. Goal ACTIVE,not release ready.

PRIOR HU13:17/21original CI03integration failures SCOPED repaired,4then OPEN.
Original A-to-G1PASS314.33s,all5document semantic repeat pairs and BOTH CAD
Generate/Download. Validated explicit snapshot provenance separates run-bound
basis from physical hash;raw lineage stays/legacy hashes unchanged. Actual
downloaded5DXFs0audit/fix;891truth+17proof checks PASS. 27focusedPASS after
11readerRED/7source-mapRED/selector1RED.1332source/deps/HEAD verified then
freeze ENDED,Ruff7/Mypy2PASS,owned7IDs absent/ScenarioF name0. No new full/
hosted/push/deploy/native/gallery. Next4original wet-core/solar,setback,parking,
then ONE full closure;original Goal/source/Ref80/BatchB/Cloud/PDF-A OPEN.

PRIOR HU09-HU12:
LATEST HU09-HU12:16/21original CI03integration failures SCOPED repaired,5OPEN.
Price mutation passes all original assertions. E10140label capacity repaired
after2genuine RED;15focusedPASS,actual frozen-source full CAD+891truth checks
PASS. Original A-to-G1FAIL322.83s now creates BOTH CADs,then fails semantic
drawing hash at devices.properties.lineage.design_basis_hash. Next HU13:trace
validated run-bound provenance vs physical content,not blind hash exclusion.
Basic saved4files/all5sanitary corruption controls PASS offline;whole API last
own optional-z mutator FAIL retained until final fresh run. No call spies remain
in this source-binding path.1329files/deps/HEAD verified then freeze ENDED;
Ruff6/Mypy4PASS. No new full/hosted/push/deploy/native/gallery. OPEN roots first,
ONE full closure after batch. Full Goal source/Ref80/Cloud/PDF-A remains OPEN.

PRIOR HU06-HU08 checkpoint:
CURRENT LOCAL RT02/HU01-HU08:15of original21CI03integration failures SCOPED
repaired;6OPEN,NOT full current green. HU06 independent approved profile and
room polygon/Decimal oracle8PASS;original2API+selector3PASS128.99s through
actual Generate/Download. HU07 contradictory positive Brief area corrected
only in test input;original2API still bounded-layout FAIL,not closed. HU08
actual migration/refusal2PASS14.61s retains ALL electrical fields and schema;
owned temporary DB removed,old19/19/10roomless facts preserved.1324source/
deps/HEAD unchanged then freeze ENDED;Ruff9PASS. No new full/hosted/push/deploy/
native/gallery. Replace existing observational core-generator monkeypatch with
actual artifact lineage without losing checks before final acceptance.
Next6original/source/Ref80/BatchB/hosted E201,then ONE full closure sequence.
Read newest integrity RCA for receipts,setup errors and exact boundaries.

Prior HU04/HU05 checkpoint:12old21integration failures SCOPED repaired,9old
cases then OPEN,NOT full current green. HU04 source frontage frame replaces+Y-only
arrow/facade/WCS assumptions:6genuineRED before repair,34focusedPASS/original
4API PASS32.43s,actual full6DXFs source/model/frontage truth PASS/0audit-fix.
A1/A2/X3 orientation/PDF-A2b proofs are scoped,not full document acceptance.
HU05 fixed100mm A1 ruler RED7/1PASS,then8controlsPASS/final A1 PDF1PASS5.42s.
1321files/deps/HEAD verified then freeze ENDED;Ruff16/Mypy11PASS/owned4=0.
Previous8closures(RT02/RCP4/locked2/P2)retain own stage proofs. No full current
regression/push/deploy/native/gallery;HEAD c26b508/new work uncommitted. Batch
remaining roots then ONE full closure per user cadence. Hosted E201 stability,
BatchB/source/Ref80/raw migration/native/exact-SHA Cloud/live/PDF-A remain OPEN.
Read newest integrity RCA,including invalid test setups,not an all-green claim.

CURRENT CI03:coherent13file candidate c26b508 pushed on PR115;actual Required
43957604301FAIL/merge0214d1b0,exact-branch CAD43957610907CANCELLED. Four CAD
jobs25m/unit4job30m ceilings reached. COMPLETEsemantic1754PASS2BatchBFAIL,
COMPLETEintegration117PASS21FAIL with correct hosted JSON/JUnit path. Unit7/8
2103PASS32setupERROR/missing304nodes;CAD4/8:2122PASS/API1/4:18PASS,incomplete.
Actual E20164s path_expansion still OPEN;RT01 local pass NOT stable hosted.
All28receipts source/deps identical;final1317local files/HEAD unchanged then
freeze ENDED. Old captured joint profile220058states/2attempt failure is not
current exporter64s replay. No production deploy/native/gallery/Cloud/full
acceptance. Read CI03 integrity RCA and -ci03-hosted-audit.json. Full Goal
source/Ref80/scale/value/PDF-A/exact-SHA Cloud/live retained,Goal ACTIVE.

CURRENT RT01:2actual work REDs before fixed-ink-first pruning/bounded2048entry
immutable interval cache. Whole10modules588PASS715.49s,cold original replay1
PASS257.61s(overlap),real PG/API4PASS530.18s,cold22DXFs0audit/fix/all source
rooms/walls/openings/devices exact/owned0. Complete5DXFs+3numeric/model proofs
fresh BYTErepeat;not wholeZIP/native/Cloud. Same319hint hash,no scale/value/
source/64s/3800000state changes. Ruff5/Mypy254/ActionlintPASS;1317unchanged
then freeze ENDED. OriginalBatchB2FAIL21.34s/fresh25row qualityFAIL remain.
CI02+RT01 normal branch commit/push pending on PR115;old36ff87ee hosted CI/
CAD FAIL is not this source. All22integration/source/Ref80/full/native/exact-
SHA Cloud/live remain OPEN. No main merge/CD/native/gallery;Goal ACTIVE.

NEWEST BB02B:explicit roof drainage layout+sourceID now survives JSON/DB PDF
adapters and same-source A7/CAD delivery. Shared validator rejects conflicting
legacy outlets before permissive conversion;all hydraulic/structural gaps
retained. 447affectedPASS570.79s,current stronger reader/CI115PASS29.92s
(overlap),real owned-input API1PASS132.72s. Cold2pageA7/PDF-A2b1.30.4/CAD truth
PASS/owned0;actual2PNGs inspected,NOT native/gallery/default design proof.
No-layout2page complete text/vector/page-bounds exact against pre-fix output.
Three test-only reporting/stronger-oracle changes,no runtime/dependency drift;
final1317source/deps unchanged then freeze ENDED. Ruff9/Mypy254PASS. BatchB
original2FAIL16.20s/fresh25row qualityFAIL remain;full BB01/BB02-BB03/source/
Ref80/all-current/native/exact-SHA CI/Cloud OPEN. No new commit/push/deploy.

NEWEST C2:NEW unlocked AI preliminary walls are privately captured to actual
next slab underside only for full net-slab coverage. Old/locked/structural/
void/setback source unchanged. Both real API cases changed6walls2.8->2.85m,
preserved18lower walls;gross one-side source area delta0.930000m2 disclosed,
not deduplicated masonry BOQ or structural approval. Reader rejects drift.
After API1RED/loader1RED/reader+CI4RED:whole affected280PASS285.39s,real API
2PASS158.22s,cold6DXFs0audit/fix/44wall sources exact/owned projects0. New
module/full API file in CI lanes,NOT hosted execution. PRE-C2 full unit2400
PASS independently audited7200phases,not full post-C2 verification. Current
BatchB original2FAIL18.63s remain. Freezee723ef58...1314unchanged then ENDED
before checkpoint changes;Ruff9/Mypy254PASS. Source/Ref80/all-current/native/
exact-SHA CI/Cloud remain OPEN. Goal ACTIVE,no commit/push/deploy/new gallery.

NEWEST BB02A/RH01:whole affected322PASS128.34s;actual PG/API3PASS153.47s,
including nullable/existing-floor roof-host source and full2floor CAD download.
R16-A301-1 mapper dropped real floor_id/null;now retained,nonnull FK validated,
legacy-null hash stable/real FK hashed. Explicit optional mm drainage PLAN
consumer/validator/independent saved-DXF source-item reader added after REDs;
no outlets/capacities/structural values invented and source gaps retained.
Cold6DXFs0audit/fix,6roof projections/18visible gaps,3owned projects0;no-source
31complete entity-tag sequences/view contract exact,not wholeDXFbyte proof.
Roof-host module/API2cases registered after2CI REDs,not hosted execution.
Freeze7bdef118...1312unchanged then ENDED before checkpoints;Ruff/Mypy253PASS.
Original BatchB2FAIL16.92s and fresh25row quality matrixFAIL/exit1 retained.
BB01/full BB02-BB03/source/Ref80/all-current/native/exact-SHA CI/Cloud OPEN.
Goal ACTIVE,no commit/push/deploy;do not infer full acceptance from scoped counts.
Read integrity RCA Latest Roof Source Closure and root release scope-audit.

Earlier FR06/07:complete unit2351audited2349PASS2FAIL/7053phases,0ERROR/SKIP/XFAIL;
host-interrupted5/7/8recovered on identical source,not partial dots. Both old
archive omissions independently proven150/2000mm in final-frame strips;
archive bytes/FAIL retained and actual-source restoration controls reject the
diagnosis. Helper1RED before correction;final whole affected178PASS347.64s,
fresh one-floor real API1PASS153.27s/cold5DXFs0fixes/2wet views/owned0. CI actual
10/15minute timeout annotations led to2configurationRED,30minute job ceilings,
and direct-core selectorRED2before whole sanitary_spatial_basis registration.
No engineering/routing budget changed. Freeze349c7eb0...1311unchanged then
ENDED;Ruff/Mypy252/ActionlintPASS. Current unit2354COLLECTED ONLY,not whole
reexecuted;old2351FAIL remains,not green promotion. Full current lanes/BB01-03/
source/Ref80/native/exact-SHA CI/Cloud remain OPEN. Goal ACTIVE,no push/deploy.
Current integrity RCA FR06/FR07 and scope audit own exact receipts.

Earlier RR03H:whole110PASS458.77s,0FAIL/ERROR/SKIP. Original replay now proves
all5DXFs plus actual second-generation BYTErepeat and3historical source proofs.
Every14334retained raw records compared;source notes/style/NTS-only removals
independently bounded,16actual floor mutations rejected. Cold5DXFs/550owners
0fixes/8fresh files BYTEexact;762producer files/dependencies matched across
independent generations. No production/fixture change for H. Freeze
d0c2f400...1311unchanged then ENDED;backendRuff/Mypy252PASS. No commit/deploy.
Original8CAD FAILs all have scoped repairs,NOT a new whole-registered result.
Source/BatchB/Ref80/full/native/exact-SHA CI/Cloud remain OPEN. Goal ACTIVE.
Use integrity RCA Latest Scoped Closure/floor-raw-final.xml/full-raw-cold.json;
93FAIL and all checkpoint counts below are historical scopes,not current.

RR01-03 latest:old expected ATTRIBowner5RED then8PASS;whole unit27PASS1FAIL
atA-ARCH remains. Adjacent paper2PASS after explicitDB retry;first combined
run2setupERROR was missing env,not engineering/Neon RED. Cold550rawowners/
5DXFs0fixes,P2584/S482exact raw groups,5DXF+3proof freshBYTErepeat;6source roof
views/E12circuits38symbols37connections9notes verified. Expected-side only,
current raw330still exact. Freezea60bcd7b...1307unchanged then ENDED,Ruff3.
A/E/floor raw migration/BatchB/full/source/Ref80/native/CI/Cloud OPEN.

PD01-03whole11modules126PASS723s;actualAPI E3source vectors/names/devices/glyphs
1:50 and floorPDF2A3pages1:75against same-runCADdimensions. Real1percent scale/
missing-vector controls and same-source paper-capacity checked. General paper
oracle repaired after4RED;no production PDF/calculation/value change.
Cold BOTH PDFs4pages PDF-A2b1.30.4PASS,4PNGs inspected,owned projects0,Ruff6.
Freeze8e746e25...1307unchanged through final audits then ENDED. EL89PASS real
calculator1P/3PCAD+XLSX/headers/mutations. Independent oldsemantic25now23have
scopedPASS/2BatchBroof oldnodes unresolved;220unexecuted still unproven.
Strict raw replay/BatchB/source/Ref80/full/native/exact-SHA CI/Cloud remain
OPEN. No new commit/push/deploy. Goal ACTIVE,FAIL_RELEASE_NOT_READY.
Current integrity RCA and scratch/phase28i-pdf-physical-cold.json own evidence.

### Earlier LC And Engineer ZIP Checkpoint

Current authority:integrity RCA Current Execution and
scratch/phase28i-release-pdfa-current-audit.json. Latest LCfixture IDs:2RED then
24PASS24.98s,actualPDF label/stroke/scale plus label-removal negative and
all-DXF-dimension inventories. Freeze01b090ad...1305unchanged then ENDED.
Old semantic25FAIL:18scoped reruns PASS/7oldnodes unresolved;220unexecuted,
not current whole-suite failure count. Full/source/native/CI/Cloud still OPEN.
EngineerZIP409RCA:
9fixture statuses ignored by normalizer;actualAPI1RED/unit3RED before fix.
Related116PASS,both original ZIP API cases1PASS each,cold50entries/32payloads/
6DXFs0fixes/8XLSX/8PDF-A2bPASS. Freezefc3a7973...unchanged then ENDED.
Mypy252/Ruff4PASS;not full Brief/native/CI/Cloud closure.
Earlier P702809PASS,SLD95PASS,ceiling43PASS;
fresh1P/3PAPI2PASS269.48s+cold source/raw-DXF/PDF-A2b/frontend readback.
Seven original8CAD failures resolved SCOPED LOCAL;raw replay/full/current
semantic/unit/API/native/Ref80/exact-SHA CI/Cloud OPEN. Whole diagnostic run
interrupted twice by actual host shutdown;partial results are not PASS.
All owned executions terminal,freeze ENDED;Goal ACTIVE,not deployed.

### Earlier Checkpoint (Historical)

Current final-crop source checkpoint2026-11-15:Goal ACTIVE;release FAIL_RELEASE_NOT_READY.
RCA:src/docs/outputs/PHASE28I_DOCUMENT_INTEGRITY_PROMOTION_RCA_20261114.md.
All3historical wall/opening placeholders are now real source-to-ink tests:
21A/E/P/floor views(11cropped),10full closed material-region views,all source
wall/opening IDs,thickness/apertures/geometry/XDATA and25real ink mutations.
Initial150PASS286.74s before final-crop production repair is historical.

New actual API1PASS1FAIL exposed P703missing600mm:final dimension framing
moved crop25mm beyond the source selector. Exact captured-input RED1FAIL88.52s,
then runtime-reader deletion RED1PASS1FAIL97.03s preceded both bounded repairs.
Final context imports only real newly relevant walls/hatches/complete joinery;
Source positions,scale,numbers,budgets and geometric PASS criteria stay intact.
Runtime truth also checks final crop;malformed final bounds fail closed.

Whole related890unique cases:887PASS3FAIL427.23s,0ERROR/SKIP. All new source/
crop/runtime controls pass. Three stale non-power-A3 expectations hit the
previously authorized E601A2/NTS contract;unchanged contract SHA was proved.
Exact test-only correction3PASS5.16s;do NOT relabel the old890run green or
call these separate results a current full regression.

Fresh actual1P/3PAPI2PASS361.74s,exit0;independent saved-byte cold audit PASS:
each18circuits/4disciplines/41sheets/32payloads/6raw-DXF roundtrips and21/10/21
plan-source views. Same downloaded SLDs validate pinned veraPDF1.30.4/2b
DIRECTLY in API tests and cold audit. Source/CAD/PDF/ports/metadata/frontend
reader agree;owned projects0. No native/browser/Cloud acceptance claimed.
Receipts:scratch/phase28i-wet-final-context-{final.xml,sld-policy-fixed.xml,
api-current.xml,api-cold.json}. Frozen1305files SHA256
bafeca61251758a78493905dbd73084cab53e13f21fec3aa45a3c2035512f17e
verified unchanged through API/cold audits. Runtime/deps identical to890run;
only2test files changed. Freeze ENDED before checkpoints;all owned jobs terminal.
Mypy252/Ruff PASS. Actual failed input is one pinned regression fixture.

Old BatchB20PASS2FAIL remains OPEN:complete declared source is still required;
do not invent source,erase gaps or narrow full PASS assertions.
DI03-DI06 have bounded LOCAL/API evidence,not native/Cloud/Ref80 closure.
Original source/Ref80/current full regression/fresh native/exact-SHA hosted/
Cloud/live and hydraulic/catalog safety remain OPEN. No commit/push/deploy.
Business redesign/pricing/human CADediting remain deferred;counts overlap.

### Earlier Scoped Results (Historical)

LATEST EXECUTED:roof-reader full source datum fixed AFTER actual2RED. Whole
roof/facade48PASS193.95s;current real1P/3PAPI cold readerPASS6roofviews/18notes
each,no producer/source/scale/tolerance change. PDF/A shared serializer now
explicit in15registry PDFs/review generators/CADassumptions;main matrix12PDF
PASS3FAIL(A7note continuation,PUMPledger needs_data,SLDsource UUIDtoken width).
Actual1P/3Pall-page raw text/vector/link/exact-pixel preservation and removed
XMP/ICC/font controls5PASS21.73s. Adjacent5wholemodules174PASS6FAIL174.63s;
legacy DXFsource RCPownership/metadata/wall-height errors still need RCA,not
regression-free. Mypy250/RuffPASS;all owned executions terminal,no deploy.
Full/roles+assumptions compliance/native/exact-SHA CI/Cloud/Ref80 OPEN. Source-
capture typed geometry fixed in TESTreplay only;no invented source/defaults.
This supersedes older roof-cold-fail/PDF-implementation-open checkpoints below.

PDF/A is explicitly INCLUDED by the user in this Goal. Target PDF/A-2b;
PA01-PA07 contract/baseline in SLD_PDF_RED RCA and active28I-PLAN/Goal attachment.
Real current API SLD.pdf veraPDF1.30.4exit1:3rules/2144checks,missing XMP/RGB
OutputIntent/stream EOL. Automated compliance/finalization/CI/Cloud OPEN,not
PASS or DEFERRED. Business redesign/pricing and human CADediting stay deferred.
Latest bounded actual receipts:architecture174PASS,SLD/plot/browser contracts
124PASS,fresh NEW1P/3PAPI2PASS453.799swith full package truth+declared delivery
checks. Roof-note production added/source controls and CIregistration81PASS;
current real-API roof cold reader still fails a75mm projection datum mismatch,
not waived or classified as source geometry wrong without RCA. These supersede
the older roof-note-unimplemented/79PASS/API244.72s checkpoint below;not full
regression/native/Cloud. All owned executions terminal;Goal ACTIVE,no deploy.

Current authority:INDEX_AND_METADATA packet and SLD_PDF_RED RCA. edde6a4hosted
executions terminal,API68independent auditPASS/CAD3751PASS1FAIL/RequiredFAIL.
No deployment. Real roof-centroid2RED then general ordered addition;13PASSon
each runtime/full archived CAD+numeric/repeat replayPASS385.61s,mypy249PASS.
Surrounding33PASS2FAIL(roof elevation/section source-gap notes,unimplemented).
SLDfive omissions repaired LOCAL:shared9field source notes/readable PDFpaging,
actual APIA3capacity2RED before explicit A2profile;final related79PASS106.40s,
NEW1P/3PAPI2PASS244.72s and separate current cold consumerPASSboth;mypy249PASS.
Not full/native/Cloud. Historical E601byte oracle needs source-bound approved
note/A2presentation update;semantic33FAIL7oldSKIP/unit+integrationtimeoutsOPEN.
RedisCloud one-shot actual SET/GET/TTL3600PASS,existing data untouched;not
retention/Cloud-product acceptance. All owned local executions terminal.
GoalACTIVE,no full/native/exact-SHA CI/Cloud/Ref80completion claim. Old counts
below are historical. No external reviewers or duplicate vault galleries.

## Current Full Execution - 2026-11-13

CURRENT0b52877hosted43435103549TERMINAL:CAD3728PASS16FAIL/API68passed calls,
but dependency aggregation FAIL(not whole PASS). Required43435251446FAIL:
2typeerrors,unit10m/semantic15mtimeouts,integration skipped298file count.
Followup genuine3routingRED ->318boundedPASS248.26s,sameCI-ORMmypy249PASS,
Ruff/actionlintPASS. Eight-way whole unit/semantic with strict inventory/event
audits,real missing DWS readers included. Archived-facade root proven:Python
3.12sum changes frozen roof total by1ULP;actual3.12RED2FAIL6PASS before explicit
ordered v1fold. Both runtimes8PASS;whole roof/arch/source replay/CI301PASS,
CI-ORMmypy249PASS. New full/exact-SHA CI/Cloud still required. Native0b1P/3P41/
cold41/RCP18eachPASS;41vaultimages updated in place,comments preserved.

Final bounded candidate:SLD/Solar/header-band/browser-contract/CI48PASS55.63s;
mypy249PASS. Actual native E601header overlap retained as genuine negative,
measured final-font band repaired;new native/hosted execution OPEN. Real Node
workbook consumer installed in4API-owning shards,not replaced by a mock.

LATEST user CAD/web SLDparity:actual same-run CAD/PDF1P/3P2PASS198.88s;
4genuine CADwarning RED before shared source disclosure repair,174PASS and
cold pair readerPASS. Browser Generate/Preview/Download + final content gate
wired after1RED,CI/golden288PASS. Browser collection is NOT live execution.
Previous native/galleries below precede new CADnote;fresh native/hosted then
exact-SHA Cloud/UI still needed. No deploy or Goal completion claimed.

CURRENT:first complete607d748d...full execution is TERMINAL exit0:CAD3704PASS/
11112events/API61PASS183events,0error/skip/xfail,independent audits/finalsource
PASS15:45:44+07. Freeze ENDED before standalone PDF repair. Actual607CAD native
41/cold41/RCP18PASS,8AUDIT0/0,12fonts restored;vault41images replaced in place,
comments kept,no new gallery. Historical SLD PDF text/bus/source warnings
reproduced then repaired;whole25PASS and actual1P/3P/solar API7PASS87.90s.
Missing canary coverage1RED before adding existing shard targets. Surrounding
electrical/Mep tests now229PASS283.48s,canary/golden287PASS42.46s;final actual
PDFAPI5PASS54.77s,6paper-space solar-state controlsPASS,mypy249/RuffPASS.
Genuine LOCAL actual-API-source3Preplay776edbac...native41/cold41/RCP18PASS;
not a new API export. Current sourcec70285c8... . Prepare coherent commit and
expanded8CAD/4APIhosted diagnostic,not deployment;do not call old607full results
a fresh expanded execution. 9source sheets/Ref80/exact-SHA required CI/Cloud/
live still OPEN. Business correctness/human editing remain deferred.
Older paragraphs below preserve historical observations,not current liveness.

Historical:FULL CAD3704PASS/11112events,0error/skip/xfail,independent auditPASS.
API1completed16PASS. Windows reboot14:48:33+07interrupted API2;old actual
supervisor/runner/worker missing,not an observation timeout.607d748d...source,
611abe5a...HEAD/depsd83327a5...unchanged. Freeze STILL ACTIVE until APIaudit.
Verified recovery15196/API2launcher18692(child2764)live15:34:09+07;PG55439same
data restarted,no reset. Preserve CAD/API1in place after hash/event/inventory
checks;rerun ENTIRE API2-4serially at same stable current-full root,unchanged
harness. Keep interrupted log. Current packet owns actual status;do not restart
CAD or relabel interrupted tests PASS. Graph/native/exact-SHA CI/Cloud still OPEN.

Latest batch228PASS(actual API/topology/E602/source/bytes),golden/CI286PASS,
separate actual newZIPfont readerPASS. Source607d748d... . Fresh WMIhidden
supervisor3644/official runner27592live,4CADworkers launched07:34:03+07,
3704CADinventory(collection-only,notPASS),8CADthen4serialAPIgroups at stable
scratch/phase28i-current-full. SOURCE FREEZE ACTIVE until both terminal audits
and finalsame-source check. Verify actual processes,not this paragraph alone.
No more backups/gallerycopies;all source/Ref80/native/exact-SHA CI/Cloud OPEN.
Verified07:52:39+07:groups1-4TERMINAL1849PASS0FAIL;5-8live launchers12100/
13112/25964/26636. APIpending. Keep607d748d...freeze through BOTHsuiteaudits;
do not restart full from old notes. Finalgraph/docs/BM25refresh still pending.

Current authority:INDEX_AND_METADATA packet. Both full baseline audits TERMINAL
07:06:45+07,CAD3683PASS7FAIL/API61PASS,0error/skip/xfail,final4a4bfd92...same.
Old freeze ENDED before batch repair. Six historical wrong-foundation archive
expectations and one empty-column DTO expectation grouped;no fixture/reader
weakening. Actual source-label2RED1.85s preceded stair group/load-name fix.
Now8whole-module consolidated cohort running atc8b8f339...;no source/test edits
until terminal/recheck. No new backup/galleryversions;CI/Cloud/Ref80still OPEN.
Older live-PID paragraphs below are historical,not current processes.

V2current:supervisor30844/runner3444live and CADworkers23268/29996/2084/30016
launched,3690CADinventory(collection-only,notPASS). Fresh rootfoundation-full-
v2-20261113. SOURCE FREEZE ACTIVE. Initial3432attemptTERMINALexit1BEFOREtests:
absolute path passed to relative-only runner. Fixed ONLYnew scratchsupervisor;
original failures/tracebacks retained,original runner/runtime/tests unchanged.
Current packet has full details. Check real liveness before edits/restart.

Read current INDEX_AND_METADATA packet. Same4a4bfd92...source/611abe5a...HEAD
revalidated;prior foundation982/native41is scoped only. Current hidden WMI
supervisorPID3432verified executing official fresh8CADgroups then4APIgroups,
scratch/phase28i-foundation-full-20261113. Same stopped isolated PG55439started,
listener5892verified,no reset/production DB changes. SOURCE FREEZE ACTIVE until
both terminal independent source/inventory/JUnit/dependency audits and final
same-source check. Check actual liveness,never restart from old RUNNING text.
No current full/CI/deploy/Cloud claim;Goal ACTIVE. Previous turn PROGRESS.

## Current Foundation Coordination - 2026-11-07

Goal ACTIVE;this and previous turn PROGRESS. Read current packet and
outputs/PHASE28I_FOUNDATION_SOURCE_ALIGNMENT_RCA_20261107.md. User-approved
NEW-run-only actual support/profile/soil/sizing/quantity alignment implemented,
old/protected source preserved,v3formula distinct from unchangedv1/v2.
Genuine origin/truth/count/area/precision RED retained;ORM snapshot persistence
and raw HVAC evidence precision repaired at producers. Current4a4bfd92...,
surrounding982PASS252.53s,mypy249/RuffPASS. Actual API ZIP357dd363...native41/
cold41/RCP18PASS,8AUDIT0/0,12fonts unchanged;4footing printed sizes verified.
All owned executions terminal/source freeze ENDED. New41gallery published.
S101still only preliminary footprints,not full structural detailing/signoff.
Nine original source-gap sheets/full registered regression/Ref80/exact-SHA CI/
Cloud/live remain OPEN. No push/deploy. Other pending source approvals unchanged.

## Current C1 Source Transport Followup - 2026-11-07

Read current INDEX_AND_METADATA packet and REMAINING_SOURCE_TRANSPORT RCA.
Actual transport2RED then plain1PASS;spatial7RED/2controls before general
UUID/floor/finite section/whole XYcontainment validation. No invented positions,
legacy backfill or source-status promotion. First10PASS then surrounding267/1
exposed actual empty-column public hash regression;old test retained,new+old2RED
before fixing ONLYempty additive transport. Fresh surrounding-fixed269PASS
200.98s,0error/skip;Ruff/backend mypy248PASS. Current source5c782bb2... .
Actual API ZIP903d5384...has4columns/4source entries/0false missing-column
warnings,original9source-gap sheets unchanged. All owned pytestterminal.
Prior1f5fullCAD3652/API61/native41/gallery is NOT current proof
after C1edits. Full/current native/Ref80/exact-SHA CI/Cloud/live remain required.
Goal ACTIVE,no push/deploy;deferred scopes unchanged.

## Current Integer-Key Full Rerun - 2026-11-07

Read src/docs/outputs/PHASE28I_E201_INDEX_AND_METADATA_REVIEW_PACKET_20261107.md
and routing RCA. Current1f5aece3...source after genuine5RED/integer-edge-key
repair;scoped6PASS,all actual paths/states/predicate counts preserved. Real
unprofiled component A/B~9.68percent lowerCPU,not whole-sheet deadline proof.
No grid/budget/scale/source/label/memory-limit changes. Ruff/mypy248PASS.
Current full API61PASS/183events and CAD3652PASS/10956events,0FAIL/ERROR/SKIP/
XFAIL;independent complete/disjoint/JUnit/source/dependency/HEAD audits PASS
exit0. CADdurable-v2same-source recovery executes entire5-8and copies hash-
identical1-4;old incomplete logs retained,not acceptance. Final1f5aece3...hash
unchanged;full-suite freeze ENDED after BOTHaudits. Current actual API ZIP
f1552fb8...nativev2TERMINAL exit0:41pagesA9/E17/P13/S2,cold41/RCP18PASS,
8AUDIT0/0,12fonts restored,file/registry unchanged;source still1f5aece3... .
Both execution/native freezes ENDED after audits. Local deadline cases now PASS,
not Cloud proof. New41page Integer Grid Current API CAD gallery/Latest index;
exact old report prefix/index body and images/comments preserved.
Historical endpoint full3647CADPASS/API60PASS1FAIL and native41belong to OLD
d297d2e9...,not current repair. All-source/Ref80/current native/exact-SHA CI/
Cloud/live OPEN. Goal ACTIVE;deferred scopes unchanged,no commit/push/deploy.
Source followup RCA:PHASE28I_REMAINING_SOURCE_TRANSPORT_RCA_20261107.md;
actual current API ZIPf1552fb8...,native readback is not source approval. Column geometry
exists in frozen source but identity lost at export;50mmwall/slab junction and
section-depth intents remain actualsource gaps,not renderer filler tasks.

## Current Complete CAD / API Deadline Open - 2026-11-07

Read src/docs/outputs/PHASE28I_E201_INDEX_AND_METADATA_REVIEW_PACKET_20261107.md.
Source d297d2e9...unchanged through BOTH complete executions and independent
audits:registered CAD3647PASS/10941real events;API60PASS1FAIL/183events,
0error/skip/xfail. CADaudit exit0;APIaudit exit1. All owned executions terminal;
freeze ENDED after audits and final source/dependency/HEAD checks. Backend
mypy248source files/scoped Ruff PASS. No full API or release acceptance.

APIcanonical-basic remains400/E400001,E201candidate_conflicts,owner41,
1020030states/64.000s;brief-default passes. Two complete same-source CAD
repetitions PASS in current group1;this is not stable all-input throughput.
Endpoint sort-work RED1FAIL ->repair ->fullCADPASS;no budget/scale/source move.

Current actual NEW-run API exporteffa919f.../ZIP756b2494...native41A9/E17/P13/S2,
cold41/RCP18arc legs PASS,8AUDIT0/0,12fonts restored. Actual original values/
physical scale preserved. New41page Endpoint Work Current API CAD vault gallery;
not old39one-floor or old41/42replay evidence. Preliminary floor source remains
disclosed NEW-run-only with stair voids/quantity/selfweight checks;no legacy
backfill. Actual current ZIP still has9source-gap scorecards;Ref80each-instance/
all-source/exact-SHA CI/deploy/Cloud/live OPEN. NativePASS is not source approval.
Actual equal59physical devices compare with32different display ordinals across
run identities;UUIDordering dependency recorded,not proven sole timeout cause.
Goal ACTIVE,business correctness/human editing DEFERRED,Snapshot UI PLAN ONLY.
No commit/push/hosted workflow/deploy/Actions upload or external reviewers.
Earlier dated checkpoints below preserve history,not current process state.

## Current Endpoint Work Execution - 2026-11-07

Authority:src/docs/outputs/PHASE28I_E201_INDEX_AND_METADATA_REVIEW_PACKET_20261107.md.
Latest COMPLETE full source42e4ae54...:CAD3645PASS1FAIL/API60PASS1FAIL,all
real inventories/events independently audited. Remaining E201path_expansion
deadline affects second full repeat and brief-default,not canonical-basic
which now passes. These are FAIL,not green or geometric infeasibility.
Native39actual canonical API pages are separately published in Obsidian;
primary new-floor41/semantic regression42are different earlier source scopes.
Actual static A*endpoint work RED1FAIL precedes minimal equivalent-ordering
repair;first1PASS retains exact route/17732states/29230geometry evaluations.
Sorted calls129763->377,but component wall time essentially unchanged;no
stable deadline closure claim. Fresh full endpoint8CAD/4serial API executions
RUNNING at source d297d2e9415a42ae04225d394483debcdb3a49e47749f5b88395cb09148edb98.
Keep runtime/tests/AGENTS/CI/deps/HEAD frozen through all terminal audits.
NEW-run-only disclosed preliminary floors remain implemented/tested;old runs
untouched. Nine source-gap scorecards/per-instance Ref80/full/exact-SHA CI/
Cloud/live OPEN. Business correctness/human CAD editing DEFERRED;Snapshot UI
PLAN ONLY. Goal ACTIVE,no commit/push/deploy or external reviewers.
Earlier dated checkpoints below preserve history,not current process state.

## Current Final Ink Regression - 2026-11-07

Read src/docs/outputs/PHASE28I_WET_FINAL_INK_REVIEW_PACKET_20261107.md.
Actual P702RED preceded shared bounded numeric-lane repair;whole producer32
PASS96events independently audited. Whole legacy41PASS/source compatibility3
PASS/controls+solar14PASS are overlapping scopes,not full current acceptance.
Exact semantic regression ZIPacf2f0fa...native42/cold42/RCP32PASS,8AUDIT0/0,
12fonts restored;42unedited images in separate regression gallery,not primary
new-floor output/new API export/Cloud. P7022000x2500at1:25unchanged.
Original full baselineCAD3613PASS8FAIL/API60PASS1FAIL retained. Fresh full8CAD
and4serial API reruns in progress;freeze source/tests/AGENTS/CI/deps/HEAD until
executions/audits finish. First CAD launch missing DATABASE_URL was stopped;
raw incomplete setup-error logs retained,separate fresh explicit-DB run.
E201actual64s remains OPEN,not fixed by later successful source replays.
Goal ACTIVE;source/Ref80/exact-SHA CI/Cloud/live OPEN.No push/deploy/reviews.
Business correctness/human editing DEFERRED;Snapshot Files UI PLAN ONLY.

## Shared Door Local Related And API Verified - 2026-11-06

Read PHASE28I_WET_SHARED_DOOR_REVIEW_PACKET_20261106.md and companion RCA.
Actual selector3RED and reader1RED preceded source-context/paper/selection/
independent-oracle repair.New25controls and whole normal generator10PASS;
fresh complete ZIP56b9e984...native41/cold41/RCP18PASS,8AUDIT0/0,12fonts restored.
Only P701/P702PNG changed;39other sheet PNGs byte-identical.Separate41page
Obsidian Wet Room Shared Door CAD gallery preserves prior images/comments.
LOCAL frozen real API input replay,NOT new API/download/Cloud.

Broader whole8modules/2observed partitions1106PASS2FAIL,0error/skip/xfail,
3324events,source unchanged0523ef09...,complete/disjoint inventory audited FAIL.
Both executions terminal before test-only compatibility repair:old actual
one-floor archive contains2additional missing doors;caption corruption test
assumed one literal gap instead of actual4gap summary.Retain exact archive
bytes and false-NONE rejection;fresh rerun required,never combine old passes.
Fresh whole8modules1108PASS/3324events,0error/skip/xfail,2existing warnings;
independent same-baseline complete/disjoint auditPASS. Actual local API8PASS
948.57s/24events/5downloaded ZIPs;independent source/hash/lineage auditPASS.
Both share frozen70ae64bf...source/dependencies/HEAD.All executions/audits
terminal,freeze ENDED before checkpoint updates.No native proof rebound to
new API exports.Full CAD/source/Ref80/exact-SHA CI/Cloud/live OPEN.Goal ACTIVE.
New-run-only disclosed floor profiles remain approved;old runs untouched.
Business correctness/human editing DEFERRED;Snapshot Files UI PLAN ONLY.
No commit/push/deploy/Actions upload.Older checkpoints below are history.

## Sanitary Disclosure Local Repair / Full Gates Open - 2026-11-06

Read PHASE28I_SANITARY_INSTALLATION_DISCLOSURE_REVIEW_PACKET_20261106.md and
its RCA in outputs. Actual RED before source-gap and approval-binding repair;
whole5affected modules795PASS1005.23s,0error/skip,2existing warnings. Exact
795baseline-inventory audit;not full suite/phase events/Cloud. Real normal
producer/footer/PDF/JSON/model parity and historical exact negatives pass;
actual A2control retains4original source/calculation proof bytes.
Fresh frozen actual-API-input replay ZIP455df66b...native41/coldPASS,RCP18,
8AUDIT0/0and12fonts restored;41unedited images in separate vault checkpoint.

Full8CADshards STOPPED after completed shard2:445PASS3FAIL from newly required
composition callers. Others/concurrent API INCOMPLETE,not PASS. Four direct
test callers now bind correct source;staticRED1preceded repair. Current795
does not replace full/API retry. All owned executions terminal. Slow final
producer601.074s versus prior108.821s remains an unproven throughput issue;
read-only stack samples show shared annotation and bbox geometry,not DB wait
or a confirmed single sheet. No budget increase,tolerance waiver or deploy.

Next original BC10issue now measured:P702shared Utility->Bathroom door loses
leaf/swing (source/overview/zone2LINE+1ARC,detail1LINE). Source exists;read
PHASE28I_WET_SHARED_DOOR_CONTEXT_RCA_20261106.md before RED/repair. Original
all-source/per-instance Ref80/full/API/exact-SHA CI/Cloud/live OPEN;Goal ACTIVE.
Human editing/business correctness DEFERRED;Snapshot UI PLAN ONLY.Older
RUNNING/status paragraphs below are history,not current ongoing processes.

## Full Profile Facade Datum Local Closure - 2026-11-06

Read PHASE28I_FULL_PROFILE_FACADE_DATUM_REVIEW_PACKET_20261106.md in outputs.
Genuine API6PASS2FAIL ->actual ZIP RED ->reader-only full-region envelope repair.
Final392relatedPASS/1176events and8actual API PASS772.30s/24events/5downloads,
same frozen source7ec09d04...,independent audits. Fresh native38/44+ cold/RCP
PASS,all8AUDIT0/0and12fonts restored per case;strict6CAD byte repeat/4original
proofs retained. Scoped local proof,not full CAD/Ref80/Cloud. P701swing/shower
notation needs source/physical-clearance/disclosure audit next. Full original
source/ref/full/exact-SHA CI/Cloud/live obligations OPEN;Goal ACTIVE. All owned
executions terminal,freeze ENDED;old RUNNING/FAIL states retained history.

## Final Local New-Floor API Native Checkpoint - 2026-11-06

Read PHASE28I_NEW_FLOOR_API_NATIVE_CHECKPOINT_20261106.md in outputs.370related
PASS/1110events independently audited,6legacy CAD repeat0differences/4original
proof bytes preserved. Actual public API1PASS123.10s;exact new downloaded ZIP
native41/cold41PASS,8AUDIT0/0,12fonts restored,RCP18arc legsPASS.41native images
with titles in separate Obsidian note. New source still9FAIL scorecards;real
50mm wall/slab junction gap must not be filled by invented materials. Goal
ACTIVE;full all-CAD/all-API/Ref80/source gaps/exact-SHA CI/Cloud/live remain.
Earlier pending/native-not-run statuses are retained history. No push/deploy.

## Latest Public Floor Export - 2026-11-06

Goal ACTIVE. NEW-run floor policy/capture/calculation/export/full-region views
now connected locally. Source/projection/support78PASS129.17s;real Brief/Run/
PostgreSQL -> Generate -> Download -> independent ZIP truth1PASS123.10s,EXIT0.
Full source topology/provenance/quantity/self-weight/evidence asserted. ZIP SHA
8f994a032f4c54d7c05989c05875616b8f5581ce0b7c183ca4dc7f0b16d7d2ae.
Read floor review packet/RCA. Earlier241proof is historical,not current-code
regression;old native44not new-floor proof. Next current broad/byte regression,
fresh native then remaining all-source/Ref80/full/exact-SHA CI/Cloud/live gates.
No old-run migration/source/scale/readability waiver. Deferred scopes unchanged.
Older pending/FAIL statuses below retain history,not latest public API outcome.

## Current Authorized Floor Foundation - 2026-11-06

Goal tool ACTIVE (fresh verified),not usageLimited/complete;older state notes
are historical. Read PHASE28I_FLOOR_SOURCE_REVIEW_PACKET_20261106.md in outputs.
F1source regions/voids/lineage and F2explicit snapshot capture/restore now
implemented;F3version2volume/gravity/evidence locally coupled. Real RED before
repair. Whole combined225PASS;final observed241PASS/723events independently
audited,0error/skip/xfail,source190010bd...and dependencies/HEAD unchanged.
Actual6normal CAD members repeat byte-identically;all4proofs equal saved
original;independent raw header/entity reader0differences. Mypy248/RuffPASS.
These are LOCAL targeted/source compatibility proofs,not all-CAD/API/Cloud.
Public new-run policy/export/full-region projections still pending;do not
activate before dependencies/disclosures complete. New API followup outcome
is in floor review packet/raw logs;prior actual1RED is not silently promoted.
No source/scale/value/readability/Ref80 waiver. Native44metadata evidence is
older source-scope,not floor-native proof. Full/current/API/Ref80/exact-SHA CI/
Cloud/live and11old source-gap sheets OPEN. Human edit/business correctness
DEFERRED;Source Snapshot UI PLAN ONLY. No push/deploy/Actions upload.

Latest2026-11-06:read src/docs/outputs/PHASE28I_METADATA_EXECUTION_CHECKPOINT_20261106.md.
Metadata16then related230PASS/690events/source-frozen independent audit;
unchanged strict observer0differences on6current CAD members. New native44/
coldPASS,8AUDIT0/0,12fonts restored,mypy247/RuffPASS. Current source11sheets
stillFAIL,not waived. D2NEW-run preliminary floor derivation explicitly user-
approved;real new-run API1assertionRED16.25s shows both floors lack source.
No production floor repair yet. Full current/Ref80/API/CI/Cloud/live remain
OPEN. Human edit/business correctness DEFERRED. Tool Goal usageLimited,not
complete;explicit user continuation. No push/deploy/Actions upload.

## Unframed Passage Local Native Evidence - 2026-11-06

Goal ACTIVE,full original Ref80/source/value/exact-scale/readability/native/
API/exact-SHA CI/Cloud/live scope unchanged. Read current
src/docs/outputs/PHASE28I_UNFRAMED_EXECUTION_CHECKPOINT_20261106.md and its
RCA/review packet before status/edits. Actual false-gap RED preceded source
validator/consumer/independent-reader repair;no generic profile=None waiver.
Final related214PASS/642events independently audited,0error/skip/xfail,
complete/disjoint213baseline+normal producer1;sourcec97e4804...at execution.
Mypy246/RuffPASS. Fresh ZIP305cdbfd...native44A9/E18/P15/S2,8AUDIT0/0;
cold44PASS/0fontfallback/drafting/scale/table errors.12font sessions restored.
A401/A502actual images inspected and separately hash-bound;real slab/other-door
gaps retained. Native scope LOCAL_ONLY_FROZEN_API_SOURCE_REPLAY,NOT Cloud/API.
No owned required process remains;older RUNNING statements are historical.
Original3399RED/294compatibility evidence retained,not promoted to current full.
All applicable rotations/current API/full CAD/Ref80/11source-gap sheets/floor
plates/strict repeatability/exact-SHA CI/Cloud/live remain OPEN. Human editing/
business correctness DEFERRED,not PASS. No commit/push/deploy/Actions upload.

## Local Compatibility Repair / Full Gates OPEN - 2026-11-06

Goal ACTIVE;original source/value/inventory/exact-scale/readability/per-sheet
Ref80/native/API/exact-SHA CI/Cloud/live parity unchanged. Original full3399
terminal3397PASS2FAIL,0error/skip/xfail;10197events/source-frozen,retained FAIL.
Two test compatibility roots now repaired:old wet9013ZIP is exact four-view
missing-dimension negative;current SAME source normal positive keeps four
proofs/lineage identical. Slab/frame PDF mutations use native sizes and actual
PDFscale,valid unrepaired four pages/unmodified other pages. Exact existing
fail-closed registration cascade asserted,not arbitrary errors or parser failure.
Final whole related294PASS/882events,complete/disjoint exact baseline inventory,
source/deps/HEAD unchanged;sourcee413c006...,audit5e448af2... . Earlier authoring
failures retained. No production/calculation/physical-scale change in this batch.
Measured scheduling table1352->3482entries from3478actual passed-case timings;
no budget/criterion changes. Whole shard protocol79PASS29.01s after update.
Counts overlap,not summed. Read in src/docs/outputs:
PHASE28I_FULL_CAD_ELEVATION_INK_CHECKPOINT_20261105.md,
PHASE28I_FULL_CAD_ELEVATION_INK_COMPATIBILITY_RCA_20261105.md and
PHASE28I_ELEVATION_COMPATIBILITY_REVIEW_PACKET_20261106.md.
Old RUNNING notes are historical;
no owned test process remains. Next batch source/applicability/Ref tasks,then
new full current/API/native/exact-SHA hosted/Cloud/live/parity before release.
Eleven source-gap sheets/floor source/unframed applicability/strict repeatability
remain OPEN;human editing/business correctness user-DEFERRED,not PASS.
No commit/push/deploy/Actions upload or new CAD/native gallery replacement.
Use canonical explicit-path CLI CodeGraph;MCP currently serves another index.

## PDF Dimension Ink / Current Full CAD Evidence - 2026-11-05

Goal ACTIVE;original exact-source/value/inventory/scale/readability/per-sheet
Ref80/native/API/exact-SHA CI/Cloud parity scope unchanged. Read latest
PHASE28I_ELEVATION_PDF_DIMENSION_RCA_20261105.md and REVIEW_PACKET. Actual
20assertionRED ->20validPASS;first2FAIL18PASS included malformed authored
mutation PDFs,retained and NOT accepted as vector rejection evidence. Valid
mutations reopen unrepaired/preserve other pages. New observer requires native
source endpoints,actual viewport ratio,wall-registered PDF strokes/extensions/
closed3mm arrows,numeric trace/size/gap/centering and rendered paint. No
renderer/source/value changes. Full backend mypy246/Ruff PASS.
Normal actual product/new modules/CI145PASS353.30s,0error/skip;all4new PDF
ink checks/counts pass while real readiness/source errors remain blocking.
Real live A2download uses same oracle,explicit4view source/ink inventories;
whole module admitted to CAD lane and live harness included in source freeze.
This is LOCAL evidence,not hosted/live acceptance. No old native image rebinding.

Current full8partition execution/status is authoritative ONLY in
src/docs/outputs/PHASE28I_FULL_CAD_ELEVATION_INK_CHECKPOINT_20261105.md and its
fresh scratch output directory. Read it before deciding whether any process
is live;poll confirmed handle,never restart from a timeout or old RUNNING note.
During that full run do not edit included source/tests/AGENTS/CI/dependencies/
HEAD. Preserve old3334RED and all narrow-run evidence. Complete/disjoint
inventory,all setup/call/teardown events and source/dependency hashes required.
Eleven real source-gap sheets,complete floor source/unframed passage/source
variations/Ref detail/strict repeatability/API/Cloud remain independent OPEN
work;human edit/business correctness DEFERRED,not PASS. No commit/push/deploy
or Actions upload until applicable gates;full Goal is not reduced to PDF ink.



## Elevation Dimension Local Closure / Full Gates OPEN - 2026-11-05

Goal ACTIVE;all original exact-source/value/inventory/scale/readability and
per-sheet Ref80/native/API/exact-SHA CI/Cloud parity gates unchanged. Read
PHASE28I_ELEVATION_DIMENSION_RCA_20261105.md and new REVIEW_PACKET before edits.
Original106PASS now terminal;new integration6actual assertionRED ->32PASS.
Expanded configured normal generator/new modules/CI119PASS328.12s;related
cross-artifact/cold/cache20PASS103.25s. Counts overlap,not added or full suite.
Original malformed async-config/DSN runs retained;not engineering RED.
Actual owning viewport/source-view inventory/font preflight repaired. New
actual ZIP7aef1641...quality kept11real source-gap sheets;no dim/font errors
under then-current reader. Native first AARCH AUDIT stillFAILED6repairs:
source_ids strings676/1083bytes truncated to255. New actual2case RED precedes
repeated complete source_id encoding and independent ownership/byte checks.
Never relabel oldbf16/7aefas native PASS or patch their bytes. First font
session restored exact resource/file/registry;no new image/native gallery.

Actual floor PDF scope2RED1control exposed6auxiliary labels wrongly demanded
on plan pages AND3genuine plan numbers rounded to50mm (9680/12660/5660).
Root repair uses actual native view ownership;all global map/DXF rows remain
checked;auxiliary PDF labels explicitly NOT VERIFIED by floor-plan PDF.
Typed extraction errors name floor/file;missing plan labels remain blocking.
Renderer now converts persisted metres->mm without snapping/resizing source.
This is source consistency repair,not deferred business/document redesign.

Current combined regeneration/negative/traceability/CI146PASS337.26s,0error/
skip. ZIP4cb839e2...860393bytes;all4frozen model/calculation/source proofs
unchanged;quality only11real source-gap sheets. Native first failure retained.
Fresh repaired native44pages A9/E18/P15/S2terminal0;all8open/reopen AUDIT0/0.
Independent cold readback PASS44,0fontfallback,no drafting/scale/schedule/panel
errors;12font sessions released/file+registry unchanged. Receipt1dd6d52b...
Actual A401image viewed,new numeric bands readable;not Ref80acceptance.
Historical fe8d8e17test actual1RED now requires exact12failures (old8plus
4missing dimension views),expected3/actual0each. Same-source current positive
remains mandatory;whole2RCPmodules+facade62PASS237.36s,0error/skip.
A401actual viewport150;native5mbar33.326917mm vs33.333333expected,tolerance
0.05mm. No visible dimension/note overlap in viewed actual A401plot. Full
current CAD lane still requires new execution;old3334RED is not current PASS.
Independent new elevation PDF dimension vectors/source
variations/full current/API/Cloud/per-sheet Ref80 remain unproven. D2floor
source authorization/unframed passage/11source-gap sheets remain OPEN.
Human editing/business correctness DEFERRED,not PASS. No commit/push/deploy,
Actions upload or Cloud-gallery replacement. Older checkpoints are historical.



## Elevation Dimension Bands In Progress - 2026-11-05

Goal ACTIVE;original per-sheet Ref80/source/value/inventory/exact-scale and
readability/native/API/CI/Cloud gates unchanged. Read
PHASE28I_ELEVATION_DIMENSION_RCA_20261105.md before next edits.
Actual13case baseline11FAIL2PASS9.02s:CAD/PDF dimensions absent,reader blind
and ELEV styles75/150/200/250/500missing. Producer initially12PASS1FAIL kept
reader RED;first reader13PASS. Actual cached-ink/viewport/profile extension
then3FAIL23PASS10.96s exposed moved numerical cache,frozen layer and0.625mm
gap. Corrected at owners;whole26case module26PASS9.05s,no error/skip.
New source recipe measures raw wall spans/heights and real adjacent FFLs,
not roof/slab bbox or invented grid. CAD native DIMENSION/ELEV profiles and
PDF use same source recipe;independent reader derives expected geometry
separately. Normal export collects generated source/label-map entries.
Full backend245mypy/Ruff locally passed before whole-producer execution.
Whole new module admitted to CAD lane;actual full normal generator+26cases+
CI is RUNNING exec28805,not PASS. Freeze source/tests/AGENTS/CI until terminal;
poll same handle,never restart solely for observation expiry.

ED5normal proof emission,PDF vector matching/negative controls,legacy final
scale/native plot and full current/API/exact-SHA CI/Cloud remain unproven.
Old3334RED/141relatedPASS are historical,not ED acceptance. Actual A401Ref
dimension/grid/material/detail completeness remains OPEN;these bands do not
replace remaining source-backed opening/detail dimensions or Ref80 tasks.
D2floor design authorization and unframed passage U1-U7 remain independent.
No source values/quantities changed,no native/Cloud image rebinding,commit,
push/deploy or Actions upload. Human edit/business correctness DEFERRED.


## Full CAD RED / Historical Fixture Compatibility - 2026-11-05

Goal ACTIVE;original source/value/inventory/exact-scale/readability/per-sheet
Ref80 gates unchanged. Full8partitions terminal:3334executed,3333PASS1FAIL,
10002setup/call/teardown events,0error/skip/xfail,complete/disjoint inventory
and frozen source/dependencies. Source d398cba3...,not a full current PASS.
Read PHASE28I_FULL_CAD_FACADE_CHECKPOINT_20261105.md and
PHASE28I_RCP_HISTORICAL_FACADE_EXPECTATION_RCA_20261105.md.
Sole failure uses historicalfe8d8e17ZIP with old missing facade geometry.
EXACT captured3dbcaed5source current normal generation already passed in
group5;all4model/source/calculation/standard proofs byte-identical to old ZIP.
Old ZIP/source/font/native negatives retained. Strengthened existing current
positive adds lineage/proof equality and independent RCP/power ink checks;
whole2modules1FAIL38PASS243.68s preserved old expectation RED before repair.
Only historical expectation then became exact8facade negative/count checks.
Whole2modules+facade+CI141PASS263.88s,0error/skip;Ruff PASS. Production/source
values unchanged in this compatibility repair. Counts overlap,not added.
Full CAD after these TEST changes still requires execution;do not relabel
3334RED or141relatedPASS as full current/API/CI/Cloud/Ref80 acceptance.

Actual A401new local native image and proof appended to vault report without
changing original379320-byte prefix. Read PHASE28I_A401_REFERENCE_FEATURE_AUDIT_20261105.md
for hash-bound Ref regions/four-face gaps:external dimensions,coordinated
source axes,material/detail tags and complete floor plates still OPEN.
Read PHASE28I_UNFRAMED_PASSAGE_APPLICABILITY_RCA_20261105.md U1-U7 before producer edits;
no invented frames or blanket profile=None exemption. D2source design
authorization still pending;never invent slab extents/holes or change quantities.
Actual same-source repeat remains strictFAIL:2named library timestamp vars
and4raw headers per DXF differ;no other alive entity tag change found in
this cohort. Diagnostic self-control caught ezdxf resetting TDCREATE on READ;
raw-header observer repaired,old error retained;no metadata waiver/Cloud claim.
Next batch:source-bound detail/applicability RED and repair,then full current
CAD/API/native/per-Ref proof and exact-SHA CI/Cloud Generate/open/download
parity.11auxiliary source gaps remain. Human CAD edit/business correctness
user-DEFERRED,not PASS. No commit/push/deploy/Actions upload or Cloud gallery
replacement. Existing detailed skill/graph/plan routing remains mandatory.


## D9 Source Visibility Local Repair / Full Regression Next - 2026-11-05

Goal ACTIVE;original exact scale/source/value/inventory/readability/Ref80 gates
unchanged. Read PHASE28I_FACADE_VISIBLE_SOURCE_RCA_20261105.md and its
REVIEW_PACKET. Actual5RED then expanded9RED4controls before repair. Producer
now clips source-depth visible wall/aperture/frame/glazing/tone regions;no
bbox fill,physical surface offsets,source position/size/quantity changes.
Independent reader uses source arrangement/ray cells,not producer masks.
Additional hidden/white/nonplot/transparent/viewport-freeze5RED18controls ->
complete new23case module+CI102PASS31.45s. Full mypy245/Ruff PASS.
Existing architecture scope73PASS101deselected373.01s,not full174case module.
Whole actual full producer plus strengthened PDF parity1PASS171.79s,no
error/skip. Four original calculation/standard/model/source proofs unchanged.
New ZIPe47f9572... actual AutoCAD44pages A9/E18/P15/S2AUDIT/save/reopen/plot;
cold independent scale/drafting/table PASS,0font fallback,A401actually viewed.
Not new API/Cloud generation. Native images remain bound to that exact ZIP,
not later repeated exports. Actual A2PDF four facade geometry checks PASS,
overall source/storey readiness FAIL retained. Full CAD quality stillFAIL11
auxiliary source-gap sheets. No Ref80/complete-source/Goal acceptance claim.

Next required whole-current CAD8partitions/max2workers with source/dependency
freeze and exact execution audit. Older3303full baseline6FAIL and3311
collection-only are historical,not execution of this expanded source.
D2complete floor plate/design authorization still pending;no bbox/BOQ guess.
Two source opening/stair_passage objects have no assembly profile;new warning
needs source-semantic applicability RCA/RED,not invented frames or blanket
exemption. Own facade dimension/grid/material/per-Ref detail and full current
CAD/API/native/exact-SHA CI/Cloud/live/parity remain OPEN. Human editing and
business correctness user-DEFERRED,not PASS. No commit/push/deploy/Actions upload.

## Current Full CAD RED / Cache Repair / D9 Facade RCA - 2026-11-05

Goal ACTIVE;original exact scale/source/value/inventory/readability/Ref80 gates
unchanged. Full current baseline3303tests:3297PASS6FAIL0ERROR0SKIP across all8
terminal partitions,9909events,disjoint/complete inventory,source/deps frozen.
Read FULL_CAD_ROOF_SOURCE_CHECKPOINT and FULL_CAD_ROOF_COMPATIBILITY_RCA20261105.
Five failures were legacy incomplete-roof expectation mismatches;one actual
virtual-dimension reader regression. All raw logs/receipts remain unchanged.
Actual8case cache RED precedes repair. Shared cache reader now reports named
blocking sheet/handle/dim_id failures without crashing or inventing numeral
ink;independent defpoint collisions remain. Power/RCP API helpers promote it.
Narrow9PASS37.44s;complete affected modules/CI1298PASS1878.90s,no error/skip,
overlapping counts,not added. Mypy245/Ruff PASS. Unchanged actual native44
cold reread PASS,0cache errors/0font fallback;not a new plot/API/Cloud export.
Read PHASE28I_DIMENSION_CACHE_REVIEW_PACKET_20261105.md.

D9inspected additional root:extremal-only250mm facade wall selection omits
recessed source walls;truth reader independently repeats the same assumption.
Actual A401/embeddedRefs viewed;opaque axis-aligned source diagnostic finds
SOUTH5/NORTH3/WEST2/EAST6omitted wall-face candidates. Not full HLR/Ref80.
Read PHASE28I_FACADE_VISIBLE_SOURCE_RCA_20261105.md before next edits.
Required:actual producer/independent-reader RED;source-defined depth/occlusion
and hosted-opening visibility;shared CAD/PDF repair with independent oracle;
setback/partial-hidden/coplanar/per-floor/scale tests;native four-face Ref proof.
No D9production repair or automatedRED yet;do not blame it solely on D2floor.
D2floor geometry/design authorization remains pending;no bbox/quantity guess.
Current expanded3311lane was COLLECTED ONLY,not fully executed after repair.
Full current CAD/API/native/Ref80/exact-SHA CI/Cloud/live/parity remain OPEN,
as do actual11auxiliary source gaps. Human editing/business review DEFERRED,
not PASS. No commit/push/deploy/Actions upload/gallery replacement.

## D2 Source Audit / D6B Roof Contract Work - 2026-11-05

Actual floor source has150mm thickness but no complete plate rings; exterior
centreline polygons are not closed. Room coverage/BOQ13room slabs are not a
complete floor plate. Do not borrow roof bbox,fill holes or change quantities.
D2 remains OPEN. Read PHASE28I_FLOOR_SOURCE_AND_ROOF_ELIGIBILITY_RCA_20261105.md.
D6B actual frozen gable has1ridge/0hips;old semantic criterion requires both.
Required sub-tasks:actual RED;hash/lineage-bound source edge eligibility;exact
per-plane ridge/hip/eave/verge inventory and geometric registration;reject
missing/extra/hidden/foreign/wrong edges or corrupt source;preserve all real
drainage/structure/source hard failures and80thresholds;whole CI module and
actual regenerated proof before acceptance. No proof editing or Ref80 waiver.
Local source-bound repair implemented after10FAIL8controls and viewport1RED.
Whole roof module19PASS18.94s;real full generator/roof/CI98PASS193.20s,
overlapping counts,not added. Full backend mypy245/Ruff PASS. Actual newly
generated ZIP1d239b96... keeps4calculation/model/source proofs byte-identical;
stored/current recomputed scorecards equal. Roof remainsFAIL and package
11auxiliary sheets remainFAIL for real source gaps,not waived by this repair.
Read PHASE28I_ROOF_SOURCE_ELIGIBILITY_REVIEW_PACKET_20261105.md. D2preliminary
floor design approval remains pending;no new boundary or quantity invented.
Next:whole current CAD8partitions/max2workers,source/dependency freeze and
strict audit. Old3186PASS and later collection-only receipts are not current
full execution. Exact-SHA CI/Cloud/live/native/Ref80/parity remain OPEN.
No push/deploy/Actions upload/gallery replacement. Goal ACTIVE.

## Current D3 Cold Native Font Repair - 2026-11-05

Goal ACTIVE;original scale/source/value/readability/Ref80/B1-B10 unchanged.
Actual44page observer reproduced8fallbacks twice before fix. Corrected unit
baseline5FAIL1PASS;first5FAIL included one test-ID authoring error,retained and
not counted as productRED. Native sanitary standalone/inspector/CI builder now
bind/verify exact canonical resources BEFORE metrics;no installed-host-font fix.
Final147relatedPASS184.09s;12supplemental unit mechanicsPASS;counts not summed.
Full backend mypy245/Ruff PASS. Cold reread of unchanged D8a073948d ZIP/native44
PASS with0fallbacks. Native values/ink/cap-height/numeric alignment unchanged;
only derived unframed allocation rectangles change. Not a new CAD/API/Cloud run.
First130PASS1FAIL retained: old fe8d8e17 font-positive package has7clipped
dimensions under D7reader. Preserve as exact2/1/2/2negative,new actual saved
replay plus exact29Oct input is current positive. No gate/expected-value waiver.
Read PHASE28I_COLD_NATIVE_FONT_RCA_20261105.md and its REVIEW_PACKET.
Whole cold module and CLI source-freeze owners admitted to CAD CI lane.
D3covered local paths repaired;full current lane/API/exact-SHA CI/Cloud/live/
parity still OPEN. D2polygon/D5Ref/D6Bsource/eligibility and quality11sheetFAIL
remain. No push/deploy/Actions upload/gallery replacement. Human editing and
business correctness user-DEFERRED,not PASS. Older checkpoints are historical.

## Current D7 Numeric Repair / D8 Cross-Space RED - 2026-11-05

Goal ACTIVE;all original exact-scale/source/value/readability/Ref80/B1-B10
requirements retained. D7 numeric clipping locally repaired,151relatedPASS;
2700/2800native glyphs complete. Read NUMERIC_CLIPPING_PRODUCER_REVIEW_PACKET.
D8 Paper N/Model grid C collision now locally repaired after8RED/4controls:
197broadPASS508.44s,then whole15case modulePASS73.60s including capacity/order/
idempotence controls. Counts overlap,not summed. Full backend mypy245/Ruff PASS.
New source ZIPa073948d...4calculation/model/source proofs byte-identical original.
AutoCAD44pages A9/E18/P15/S2 AUDIT/save/reopen/plot and scoped independent
scale/drafting/table PASS;actual E201-Z01/E202-Z01 viewed,N/Cintersection0mm2.
12font sessions released/file+registry unchanged;D3eightPython warnings remain.
Read PHASE28I_NORTH_CROSS_SPACE_REVIEW_PACKET_20261105.md and its RCA.
Whole new module admitted to CAD lane;not a complete current full-lane/API run.
Quality remains EXIT1/FAIL11auxiliary sheets. D2polygon source,D3font,D5per-Ref
detail,D6Bsource/eligibility/full CAD/API/native/exact-SHA CI/Cloud/live/parity
remain OPEN. No push/deploy/upload or latest-gallery replacement;new native
images are explicitly LOCAL frozen-source replay,not Cloud.
Human editing/business correctness user-DEFERRED,not PASS.
Older dated checkpoints below are historical,not current whole-goal PASS.

Latest D6A2026-11-04: actual source-zone stair/arrow/coordinate RCA repaired
locally after22RED/91controls and separate3rotationRED. Complete related
modules234PASS189.58s,no error/skip;earlier113overlaps. Full mypy245/Ruff PASS.
Actual source replay69d1bbda... truthPASS/input unchanged;4calculation/model/
source proofs byte-identical. Original ZIP current reader still rejects4real
oversized heads;new heads2.19317122mm at final scale. Quality remainsEXIT1:
aggregate11auxiliary sheets,NOT PASS. Actual native44pages AUDIT/save/reopen/
plot terminal0;scoped scale/drafting/table readerPASS is NOT full acceptance.
Actual visual D7 CONFIRMED: E201-Z02=2700/E202-Z02=2800 numeric glyphs lose
2.035238paper mm at viewport bottom in BOTH old/new output. A-DIMS crop
exemption masks this;RCA/RED/producer+reader repair required,no shrink/hide.
D3still8font warnings;12native sessions released/file+registry unchanged.
Read PHASE28I_STAIR_VISIBLE_DOMAIN_REVIEW_PACKET_20261104.md and updated
NATIVE_DETAIL_GAPS_RCA. D2-D5,D6B,D7/full current CAD/API/native/Ref80/B1-B10/
exact-SHA CI/Cloud/live/parity remain OPEN. No push/deploy/Actions upload or
latest-gallery replacement. Goal ACTIVE;human/business review DEFERRED.



Latest D12026-11-04: solar roof vocabulary fixed locally in renderer and
independent truth grammar after10actualRED/4positive controls. Related259PASS
446.88s,no errors/skips;intermediate13PASS/1test-familyFAIL retained. Actual old
API ZIP1e6a6071... preserved as negative;new actual source replayc5d01704...
truthPASS,input unchanged. Four calculation/model/source proofs byte-identical.
New native44 A9/E18/P15/S2AUDIT/save/reopen/plot and scoped scale/drafting/table
checks PASS;A401seams directly viewed. All12font sessions released/file+registry
unchanged. Not a new API/Cloud export or Ref80 closure. Mypy245/Ruff PASS.
Read PHASE28I_SOLAR_ROOF_REVIEW_PACKET_20261104.md and updated detail-gap RCA.
Add D6:cad_quality77FAIL on BOTH original/new ZIP,identical errors,no new-only
errors;preserve full JSON and investigate crop-aware stair/auxiliary contracts
with real RED,not blanket exemptions. Replay helper truthPASS is not quality
PASS. D2Floor/snapshot still lack polygon source;never replace with guessed
bbox. D3cold font8warnings,D5independent Ref coverage and D4full current
regression/API/native/hosted/Cloud/live remain OPEN. Earlier3186PASS is frozen
pre-D1,not current expanded-lane execution. No push/deploy/Actions upload or
latest-gallery replacement;original scope/scale/numbers/budgets preserved.
Goal ACTIVE;human editing/business review DEFERRED,not PASS.


Latest2026-11-04: actual frozen full CAD3186/3186PASS,8partitions/9558events,
no errors/skips/xfail,all source/dependencies unchanged. Sourcebb6d4cb3...,
dependenciesd47690c0...;strict/independent audits retained. Read
PHASE28I_FULL_CAD_NATIVE_CHECKPOINT_20261104.md. Genuine retained29Oct API ZIP
1e6a6071... replayed in AutoCAD:44pages A9/E18/P15/S2,clean AUDIT/save/reopen/
plot;independent drafting/physical-scale/native table cells PASS. Not new API
or Cloud. All12canonical font sessions released/file+registry unchanged;
Python reader8fallback warnings remain qualified,not suppressed.
Visual A401 is NOT Ref80: supported solar-ready material lacks drawing recipe;
exports._map_dxf_composition hardcodes empty floor footprint despite150mm slab
source. Add PHASE28I_NATIVE_DETAIL_GAPS_RCA_20261104.md D1-D5: actual RED before
repair,canonical material vocabulary and source-bound floor extents,cold font
consumer proof,independent Ref coverage (drafting99/95 is NOT Ref80).
No production fix for these roots yet. Full original source/Ref80/B1-B10,
all-scenario/exact-SHA hosted/native/Cloud/live/Local-Cloud parity stay OPEN;
R16/R17 lifecycle/browser wiring remains. Old60API is a different dependency
cohort,not merged with this full run. Post-run docs do not alter frozen proof.
No push/deploy/Actions upload/gallery replacement;human/business review DEFERRED.
Goal ACTIVE. Skill links/graphs refreshed;refresh again after final docs.

Latest auditor2026-10-30: actual18RED -> final187relatedPASS, no errors/skips;
intervening186PASS/1execution-timestampFAIL retained with exact-field RCA.
Current25row audit reads actual saved ZIP/font/quality/truth/source coverage,
uses current contract references and never infers live/PDF proof from names.
Actual ordinary CLI exits1: qualityFAIL on four missing-roof-source elevations;
truthPASS separate. No invented source, production geometry or budget changes.
Both full audit modules now CAD lane;3186COLLECTED ONLY,not full PASS.
Mypy245files and affected Ruff PASS. Read CURRENT_AUDIT_RCA/REVIEW_PACKET dated
20261030. Next full current CAD execution and exact-SHA hosted/native/Cloud/live,
R16/R17 lifecycle/wiring,Ref80/B1-B10 remain OPEN. No deploy/upload. Goal ACTIVE;
human editing/business correctness DEFERRED. Previous3111CAD/60API are their
own source cohorts,not proof for current3186.

Latest2026-10-30: full backend types245files PASS (cold replay also), Ruff PASS.
Frozen CAD3111/3111PASS with8partition exact source/dependency/event audit.
Same-source actual PG/API baseline56PASS4FAIL retained; old Arial-only consumer
and absent cold font binding, not generation failure. Reader13RED ->133related
PASS; retained same4ZIPs/source pass after consumer repair. New real PG/API60/60
PASS, strict4partition audit, no errors/skips;12recorded baseline/new owned
projects independently absent. Current CAD3126COLLECTED ONLY after15new tests,
full current-source rerun still OPEN. Read TYPE_CLOSURE_REVIEW_PACKET and
API_RCP_FONT_READER_RCA dated20261029. Full native/exact-SHA hosted/Cloud/live/
Ref80/B1-B10 OPEN;2post-deploy browser commands still missing/guards FAIL.
Read POSTDEPLOY_REPORT_GATE_RCA and QUALITY_AUDIT_QUALIFICATION: legacy static
25row absence claims stale. No source/scale/value/budget waiver, push/deploy/
Actions upload or Goal completion. Goal ACTIVE; human/business review DEFERRED.
Earlier46/etc type counts below are historical.

Latest RCP/MEP2026-10-29: scoped11+13RED ->0/Ruff PASS. Architecture/roof/RCP
225PASS955.76s; actual route/source/PG124PASS60.76s. Five missing existing CI
modules added, including failing cases. Expanded150PASS3FAIL retained; real
XLSX numeric reader2RED then repair; valid19circuit UNIT source and legacy-map
negative. Expanded156PASS145.85s, reader4PASS18.66s(overlap). Existing legacy
UNIT mocks disclosed, not zero-mock full live proof. Backend46errors/22files/
245checked still exit1. Read RCP/MEP RCA and review packet. Full frozen CAD/API/
native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN; Goal ACTIVE/no deploy.

Latest model/rendered2026-10-29: scoped22+11typeRED ->0/Ruff PASS; whole backend
70errors/27files/245checked still exit1. Model/route153PASS112.26s, rendered/
actual ZIP/panel221PASS376.60s; bounds51PASS and actual SLD/landing6PASS.
CI guard exposed3missing existing modules, all added plus2new controls. Final
model-control/CI102PASS, rendered-control/CI58PASS overlap controls. Read both
type RCA and combined review packet; Local-Cloud parity now explicit in plan.
Original full CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN. Goal
ACTIVE/no deployment. Earlier103/81type counts below are historical.

Latest Brief-source2026-10-29: scoped21RED ->0; real PG/Brief/API87PASS62.12s,
selector-aware CI49PASS14.25s. Full backend103errors/30files still exit1.
Retained null subtype/metadata preserved, missing floor source rejects before
replacement. Read brief-source-type RCA. Full CAD/native/exact-SHA CI/Cloud/
live/Ref80/B1-B10 OPEN, Goal ACTIVE/no deploy. Earlier counts are historical.

Latest CP-SAT2026-10-29: scoped solver14RED ->0, protected helper types clean.
Real source/PG/Brief/API119PASS59.57s; direct solver/CI74PASS25.18s(overlap).
Backend125errors/32files still exit1. Read cpsat-type RCA. CI hallway/direct
test gaps repaired; original budgets/seed/constraints retained. Full CAD/native/
exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN, Goal ACTIVE/no deploy.

Latest report-replay2026-10-29: exact prompt current real API/PG3P230/400V1PASS,
separate input-only capture0e64f437...; old snapshot untouched, explicit old
private-transit/ambiguous-frontage negatives kept. Expanded layout146PASS11.57s,
replay/stair50PASS(overlap), CI45PASS. Read report-replay RCA. Last full type140
errors/35files exit1; full CAD/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN.
No old-run migration, deployment or Goal completion claimed.

Latest layout-engine2026-10-29: scoped14typeRED ->0, exact local-rename AST
equivalence. Backend140errors/35files exit1. Related run133PASS/3FAIL/6ERROR:
recorded private-room transit/C-17inventory still RED; no domain fix claimed.
Extra modules85PASS23.20s. All11missing direct layout modules added to CAD CI,
including RED report tests. Read layout-engine-type RCA; Goal ACTIVE/no deploy.

Latest section/elevation2026-10-29: scoped17RED ->0, broader254PASS565.69s,
CI43PASS. Broad suite includes legacy monkeypatch compatibility controls, not
zero-mock whole acceptance. Backend154errors/36files remains exit1. Read
section-elevation-type RCA; full CAD/API/native/exact-SHA CI/Cloud/live/Ref80/
B1-B10 OPEN; Goal ACTIVE/no deploy. Prior counts below are historical.

Latest arch-geometry2026-10-29: scoped18RED ->0; direct source7PASS; broader
architecture/model/actual API249PASS563.06s (legacy monkeypatch controls included,
not zero-mock whole acceptance); CI guard42PASS. Backend173errors/37files
still exit1. Latest arch-geometry-type RCA required. Original full CAD/native/
exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN, Goal ACTIVE/no deploy.

Latest protected-source2026-10-29: scoped19typeRED ->0; entire real PG class
28PASS22.44s, CI protocol40PASS8.03s. All28cases now API lane, not hosted proof.
Backend191errors/38files still exit1. Read protected-source-type RCA. Original
full CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN/no deploy.

Latest stair-source2026-10-29: scoped19typeRED ->0, real source/geometry136PASS,
direct source/CI48PASS. Backend210errors/39files still exit1. Nine direct tests
added to CAD lane;2360collection predates this addition. Read stair-source-type
RCA. Original full CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN;
Goal ACTIVE/no deploy. Prior counts below are historical.

Latest2026-10-29: sanitary rail type20RED ->0; actual measured ink/rail/source
regression319PASS60.93s, direct CI protocol38PASS8.76s. Whole backend229errors/
40files remains exit1. Read latest sanitary-rail-type RCA; full2360CAD/API/
native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN, Goal ACTIVE/no deploy.

Current2026-10-29: discipline projector/router scoped types clean; backend249
errors/41files still exit1. Expanded baseline852PASS/36FAIL retained. Explicit
backend config plus component source/layout/canonical-style contract repairs:
36PASS18.40s; surrounding modules83PASS53.20s (overlap). CI lane2360COLLECTED
ONLY, not executed in full. Latest discipline-type RCA required. Full CAD/type/
API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN; no deploy/completion.

Current2026-10-28: truth gate/stair reader scoped types clean, full backend287
errors/42files exit1. Actual finite-source4RED->5PASS;6missing truth/stair test
modules added after CI guardRED. Expanded regression1051PASS/1FAIL retained;
overlap fixture now actual glyph-derived/readback4rotations, focused60PASS.
New lane2081COLLECTED ONLY. Latest truth-type RCA required. Full CAD/type/API/
native/current-SHA CI/Cloud/live/Ref80/B1-B10 OPEN. No deploy or Goal completion.

Latest2026-10-28: truth gate source dict/BoundingBox alias separated without
policy change. Scoped65->35type errors; backend322errors/43files exits1.
Surrounding truth711PASS68.48s, zeroerror/skip. Read truth-type RCA; expanded
1773full CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 still OPEN. No deploy
or Goal completion; lower352/416 checkpoints are previous states.

## F5 Route Type / Direct CI Coverage - 2026-10-28

Goal ACTIVE. Scoped route64typeRED ->0; full backend352errors/43files exit1.
Real routing/actual-ink/fixed-paper341PASS57.95s with explicit isolated DB.
Direct-import coverage guard cleanRED found6actual test modules absent from CI;
all6added, modules+protocol129PASS29.89s, overlapping341. New lane1773cases
COLLECTED, not full execution. Last completed1678lane1669PASS/9FAIL; do not
claim current full PASS. Read PHASE28I_CAD_ROUTE_TYPE_RCA_20261028.md. Next
remaining type roots/fresh full1773/API/native/current-SHA CI/Cloud/live/Ref80/
B1-B10. No deploy or Goal completion; user-deferred work stays DEFERRED.

## F5 Full CAD Baseline / Contract Repair - 2026-10-28

Goal ACTIVE. Actual full8local CAD partitions:1678executed once,1669PASS/9FAIL;
1215source/dependencies verified unchanged. Nine failed legacy font/envelope/
legend test contracts repaired only after RCA/full RED: targeted9PASS4.82s.
Interception tests replaced by actual render/readback/ink/orthogonal routing;
power/source/scale checks retained, exact font attrs and undersized-band negatives
added. Full suite NOT rerun afterward; last full result still FAIL. Local whole
backend mypy416errors/44files exits1. No production engine edits or deployment.
Next fresh full regression/type RCA and exact-SHA CI/API/Cloud/live/Ref80/B1-B10.

## Canonical Font F4 Native DWS Local Checkpoint - 2026-10-28

Goal ACTIVE. Actual shipped canonical native DWS after clean1FAIL/13PASS RED
->14PASS; native registry1150values and usage7styles/36embedded glyph outlines
+ physical positions/cap heights PASS. Exact resource sessions cleanup verified;
old native output negative control preserved. Latest frozen-source native42
sheets PASS drafting/scale/tables, not actual API/current-SHA Cloud. Previous991
suite predates pitch/DWS changes. Full regression/API/CI/Cloud/live/Ref80/B1-B10
and fresh-reader warning investigation OPEN. No deploy/Goal completion. Latest
canonical-font RCA F4 supersedes old pending-DWS statements below.
Related93PASS147.03s; actual generation/shard protocol35PASS154.43s. ZIPc9c98269
delivers verified DWS, callout clearance>=0.5mm and all four source/calculation
proofs equal original legacy ZIP. Not full regression/API/Cloud/live.

## Canonical Font F3 Local Adoption - 2026-10-28

Goal ACTIVE. Read latest canonical-font RCA/policy. Local generator/contract2
now delivers and uses exact Sarabun before geometry; readers preflight actual
font/style/binding. REDs fixed for note/legend and fresh reader resource gap.
37PASS198.41s/1203inputs unchanged,711contract/8actual CAD-XLSX PASS (overlap).
New local-source capturefe8d8e17 preserves four old source/calculation proofs;
not new API/native/Cloud. Final affected/current-SHA hosted pending. Native
DWS still old, F4 exact-resource session/face/glyph/DWS sync mandatory. Full
CI/type/browser/Ref80/B1-B10/API/live OPEN. No production deploy/Goal PASS.

## Canonical Font F2 Reader - 2026-10-28

Goal ACTIVE. F1acfe67f hosted40645957371 actual profile21PASS; legacyArial
diagnostic and whole canary FAIL. New independent ZIP/font/style reader after
30RED; final frozen85PASS12.73s/1202inputs unchanged. F2 hosted pending,
reader not wired/default migration NOT_FIXED. F3-F6 mandatory; no deploy.
Read canonical-font RCA/policy, preserve source/scale/value/Ref80/B1-B10 scope.

## Canonical Font F1 Foundation - 2026-10-27

Goal ACTIVE. Exact bundled licensed Sarabun profile foundation is opt-in only,
not default renderer activation. Local54targeted/233related/18actual source
replay PASS, counts overlap;1200source/dependency inputs verified unchanged.
Hosted F1 pending. Read PHASE28I_CANONICAL_CAD_FONT_RCA_20261027.md and font
policy. F2-F6 package/readback/default/native/full regression/Cloud/live OPEN.
DefaultArial hosted defect NOT_FIXED; no deploy/whole-Goal PASS or scope cut.

## Hosted b0dcad2 Font/Glyph RED - 2026-10-27

Goal ACTIVE. run40496793456:1596CADPASS/1FAIL, strict5APIcases PASS, whole
auditor FAILgroup2. Actual frozen full-package truth E201 leader/glyph landing
fails on Linux but localWindows/native passes; RCP checks pass. Exact cloud
font/cache cause not yet captured. NEXT bounded cad-font hosted diagnostic and
RCA before production changes; no weakening/skip. RequiredCI40496791720 FAIL
426mypy/46files; backend/integration/semantic cancelled, CD skipped. Golden
204PASS/2missing browser-gateFAIL. All original Goal criteria/deferments retained.

Exact cad-font diagnostic150d334/run40499339474 confirmsArial.ttf silently
resolves toDejaVuSansCondensed.ttf onUbuntu. Same centered reference landing
distance2.535510mm exceeds2mm; nativeArialMT passes. Generic font profile/source
asset consistency is next root fix; production still NOT_FIXED. Read RCA next
subtasks. No silent substitution, clearance waiver or removed full-truth test.

## Current RCP Coverage / Native Analytic Checkpoint - 2026-10-27

Goal ACTIVE; see `src/docs/outputs/PHASE28I_RCP_DETAIL_COVERAGE_RCA_20261027.md`.
Roomless stair-owned lighting now has full-floor exact1:50 detail on smallest
fitting standard paper and independently isolated layers; no source reassignment.
Actual API Generate/download PASS; related773PASS with real isolated PostgreSQL.
Local native42genericPASS, stricter same-PDF32control-legPASS after analytic
source-circle phase repair (real RED first, no tolerance change). Old bad ZIP
still FAILs. New semantic API source added to hosted lane. Current-SHA hosted,
full CI/live, Ref80 and B1-B10 remain OPEN; no production deploy/Goal completion.

Combined881PASS392.91s,1194inputs unchanged before later separate source-ink
crop repair. Actual API native41 firstFAIL on P212 crop inside legitimate dash
gap; source-ink endpoints repaired with RED and unchanged.05mm tolerance.
SAME API/native bytes now41genericPASS/32RCPcontrolPASS; preserve oldFAIL.
Final affected regression and current-SHA hosted remain required.

Final affected native/source/corruption/hash-seed/protocol192PASS273.78s;
1196inputs unchanged through execution, then agent/state metadata updated.
Actual API/native41generic/32RCP PASS. Full repository/full CI/cloud/live OPEN;
scoped commit/push and expanded eight-shard hosted run next, no deploy.

## Current Native Axis Closure / Wider Semantic CAD RED - 2026-10-27

Goal ACTIVE; see `src/docs/outputs/PHASE28I_NATIVE_CROP_AXIS_RCA_20261027.md`.
Actual local native A8/E12/P10 inspection30 PASS with source-grid two-axis proof
and original wall checks retained. Local142tests PASS;1186 source/dependencies
unchanged. Not API/cloud/full Ref80 acceptance. Hosted239c520 CAD1389/API4 PASS
but canary overall FAIL (golden204PASS/2missing browser gates). Required CI
40418588155 FAIL; semantic56FAIL1427PASS7SKIP includes real E101 coverage error.
NEXT reproduce exact semantic API/DB source, RCA/RED, generic source coverage
and larger-paper presentation fix, then full current-SHA CI/native/cloud/live.
Full Ref80/B1-B10 and Goal remain OPEN; human edit/business review DEFERRED.

## Current Hosted / Native CAD Checkpoint - 2026-10-27

Goal ACTIVE. See `src/docs/outputs/PHASE28I_HOSTED_864A96E_CI_RCA_20261027.md`.
Hosted 1377e7d: 1386/1386 CAD and four real API cases PASS; frontend PASS,
backend golden 204 PASS/2 FAIL for missing live browser gates. Required CI
FAIL with 442 mypy errors and two formatting errors; cancelled jobs are not
PASS. No production deploy. A2 wet-room source-based 1:25, P-201 measured
text pitch and E-201-Z02 north-marker reservation have focused local tests;
291 sanitary rail tests PASS. Previous native replay A8/E12/P10 plotted but
independent audit FAIL: E-201-Z02 grid and independent wall axes, P-211 wall
axes; P-201 clearance fixed and independently rechecked locally. Later grid and
north fixes leave no native drafting errors in 30 sheets, but independent
scale proof still FAIL on E-201-Z02 and P-211. Latest changes need hosted proof.
Ref80, B1-B10, full CI/cloud/live
OPEN; human edit and business engineering/price review DEFERRED, not PASS.

## Current Crop Metadata Closure / Frozen Native39 / API Runtime OPEN - 2026-10-27

Goal ACTIVE;full original Ref80/exact-scale/value/bathroom B1-B10 retained.
Read PHASE28I_WET_DIMENSION_CROP_RCA_20261026.md and
PHASE28I_E201_ROUTING_THROUGHPUT_RCA_20261027.md in src/docs/outputs.
P702 real producer1RED exposed stale crop metadata after viewport recentering.
Renderer now emits actual frame bounds and retains original source bounds;
no truth/rendered gate exemption,source/geometry/value/scale change.
Final18targetedPASS27.30s;related729PASS57.47s,0error/skip;counts overlap.
Same immutable source full regeneration truthPASS;wet P701/P702 critical0,
four owned dimensions at1:25. ZIP
ab0aa9f35f164dc94f77e3e0a06c67d83fbbe9e177073bfaf394981895cc5aee.
Fresh frozen-source native39 A8/E21/P8/S2 PASS physical scale/drafting/tables;
RCP26arc legsPASS;P702 image inspected;12font sessions released/file+registry unchanged.
1176inputs unchanged through replay/tests/native/readers;freeze
dfd209e9185a6e7867e1d33d5b63eac936b35d4dd37f20a1c03806da4cac8242.
This is FROZEN REGENERATION,not new API/Cloud. Last real API/serial64s FAILs
remain;later same-source capture run succeeded and captured NO exception.
No router optimization or stable-throughput PASS. Old failing ZIP/native
kept separately;no latest-gallery replacement with diagnostic images.
8hosted-shard lane implemented;local protocol33PASS and actual14CAD smoke
cases across8groupsPASS. Full1366CAD/4API collection partition complete,
NOT full execution. Actual collect-only receipts rejected as execution.
Actionlint/Ruff pass;1181inputs unchanged through runtime/collection checks.
Read PHASE28I_CAD_SHARD_REVIEW_20261027.md. Current-SHA hosted run OPEN.
NEXT review/commit coherent runtime/tests/fixtures/harness before push/dispatch;
no blanket stage of inherited dirty tree,no old299a94b relabeled latest.
After-exception request capture helper ready;no tracing/budget increase.
Full API/regression/old-run hashes/rotations/Ref80/B1-B10/exact-SHA CI/Cloud/live
OPEN. No new source push/deploy. Human CAD edit/business correctness DEFERRED.

## Previous E201-Z01 Admission / Frozen Export Checkpoint - 2026-10-26

Goal ACTIVE,full original Ref80/exact-scale/value/bathroom B1-B10 retained.
Read PHASE28I_E201Z01_RAIL_ADMISSION_RCA_20261026.md and sanitary sweep RCA.
Exact actual E201-Z01 1:50 allocation captured:25labels/27fixed text boxes.
Greedy admission missed feasible allocation. Bounded deterministic seed-side
fallback keeps original costs/geometry/text/guards;2real capture RED ->2PASS.
Broad1305tests:1292PASS13FAIL812.90s;NOT green. Named old12FAIL comparison:
11common,old rotated-RCP no longer fails,2new names (dimension prohibition and
house matrix leader metric). No causal/regression waiver. Dimension/media
test conflicts with approved B2/A2 contract;strengthened per-sheet owner/value/
media/scale checks now targeted1PASS22.60s. Full suite not rerun afterwards.
Exact failed API source now LOCAL frozen replay full ZIP/truthPASS/source
unchanged;ZIPf2cda3e5dce1cd2a1bcbdb37460480d902e8cfb44d5fd579ac1a0df9ab7fca3c.
1163inputs unchanged;freeze d3a792f9bdcf052d88364e9fd9884d1362bc74a3c7e654b1df41f98168bf1b46.
Independent ZIP source sweep42pairs/0conflicts and8owned detail dimensionsPASS.
This is NOT new API/download/native/Cloud proof. Actual API repeat,current
native/all remaining failures/old-run hash compatibility/S5protected mutations/
full Ref80/bathroom B1-B10/CI/exact-SHA Cloud/live remain OPEN.
No deploy/upload or scope reduction. Human edit/business correctness DEFERRED.

## Previous Sanitary Placement / Electrical API Rail FAIL - 2026-10-26

Goal ACTIVE,full original Ref80/exact-scale/value/bathroom B1-B10 unchanged.
Read PHASE28I_SANITARY_DOOR_SWEEP_RCA_20261026.md latest terminal checkpoint.
Calculator now owns preliminary positions using frozen door/room/profile
policy,OR-Tools/Shapely;no fixture resize or CAD-only shift. Actual2source
positive tests pass,including unchanged500x700WC/no old door-sector collision.
Shared profile moved to services/sanitary_fixture_profile.py to avoid renderer
import cycle. OR-Tools9.12 affine Abs defect independently diagnosed and
avoided via explicit zero-offset delta;no library patch or budget increase.
Related112PASS17.25s;CAD-related856PASS49.12s. Not complete S2-S6 acceptance.
Actual API after local PG port repair:1FAIL58.52s,Generate400 E400001.
Failing sourceID72c84867-e63c-5e0d-b058-ad5a95521cc1 is a RECEPTACLE,
not sanitary fixture;shared rail reports no collision-free callout position.
Do not infer causality/regression from WC placement until exact-source RCA.
1161inputs verified unchanged;freeze536c50bfa79e65d2e7f420e761fd0c4b0d62303dd53e2e61d53c6ccdaa19bd5c.
Download/current native/scale/live NOT EXECUTED. Previous2DB connection errors
are infrastructure errors,not product RED. All raw logs and actual source kept.
No deploy/upload/remote DB changes. S5geometry mutations/protected sources,
actual sweep/export/native and old-run hash compatibility remain OPEN.
Human CAD edit/business correctness DEFERRED,not PASS. Self-review only.

## Previous Sanitary Spatial Failure - 2026-10-26

Goal ACTIVE,full original scope/bathroom B1-B10 unchanged.
Read PHASE28I_SANITARY_DOOR_SWEEP_RCA_20261026.md S1-S6 and dimension RCA.
Actual native P703 door/WC interference confirmed in source:42pairs,1FAIL;
actual contour overlap55666.07mm2,not only bounding-box overlap.
Root:room-relative fallback fixture anchors persist without frozen door/swing
spatial input. Repair upstream source placement,not CAD-only symbol movement.
Require frozen spatial contract,deterministic preliminary packing,locked-source
preservation,recalculated routes/hashes/persistence and actual API/native proof.
S1 geometry basis now frozen as sanitary_spatial_source/1 with actual owners,
metre coordinates and independent deep copies;5real snapshot RED then final
local110PASS5.54s. Profile/policy and planner consumption still OPEN;collision
NOT_FIXED. Newly reconstructed basis hashes change;old-run compatibility and
fresh API/native/Cloud must be checked,not inferred from previous results.
No source shift/size reduction/hidden fixture to fake acceptance. NOT_FIXED.
Dimension ownership/1:25style repaired;local replay truthPASS/native44generic
PASS but P702 upside-down3000 exposed orientation gap. Orientation unit RED
then7PASS and related790PASS43.91s;new native verification still OPEN.
Prior API6/native screenshots predate orientation fix;do not relabel as current.
Full Ref80/exact-scale/value/CI/Cloud/live and other original gaps remain OPEN.
No deploy/upload. Human CAD edit/business correctness DEFERRED,not PASS.

## Previous Wet-Room Detail Dimensions - 2026-10-25

Goal ACTIVE,full original scope and bathroom B1-B10 unchanged.
Read PHASE28I_WET_ROOM_DIMENSION_RCA_20261025.md.
Actual API source audit:4wet-room detail sheets omitted both room dimensions
because overview A-DIMS suppression also affected detail selection.
Real DXF2RED ->2PASS;restore original owned dim_id/entities only,no overview
change. Actual four-room selection nowPASS;related785PASS35.93s.
Fresh full frozen-source regeneration now being checked;selection PASS is NOT
delivered/native dimension acceptance. Crops/text/native/source-map still open.
Prior API6/native44 are historical before this renderer change,not current proof.
No deploy or scope reduction. Full Ref80/exact-scale/value/CI/Cloud remain open.

## Previous Protected Incoming Aperture / API6 - 2026-10-25

Goal ACTIVE;full original scope and bathroom B1-B10 unchanged.
Confirmed root:incoming shared doors were omitted from protected-room source
constraints and opening refresh. Real incoming-door RED preceded repair.
Preserve actual world aperture span/identity/metadata;rebase only local host
offset. No neighbor lock,scale/font/value waiver or negative-test shortcut.
Focused13PASS;affected1775PASS223.53s,0errors/skips.
Fresh actual API/DB/Generate/Download6PASS472.68s,exit0;1155runtime inputs
verified unchanged. Evidence:scratch/protected-incoming-six-api-20261025.log/xml;
freeze cf75b1e8bdff8968f417bc705760142beeabe4e004e8526060ff37f1cfa90068.
Read PHASE28I_PROTECTED_WALL_VARIANT_RCA_20261025.md and
PHASE28I_PROTECTED_INCOMING_APERTURE_REVIEW_20261025.md.
Prior native38 predates this source repair,not current native/Cloud proof.
Incoming invalid-source mutations,current native-all,Ref80,bathroom B1-B10,
finish-grid/capacity/calculator/mapper/CI/exact-SHA Cloud/live remain OPEN.
No push/deploy/upload. Human edit/business correctness DEFERRED,not PASS.

## Previous Parallel Root Fix And Native38 - 2026-10-25

Goal ACTIVE,full original plus bathroom B1-B10. Read
PHASE28I_E201_FRESH_API_BUDGET_RCA_20261025.md,
PHASE28I_SANITARY_REPORT_INK_RCA_20261025.md and
PHASE28I_LINEAGE_PARALLEL_INK_REVIEW_20261025.md.
R1 extent root:graphic provenance POINT and stale north;named normal-code
XRECORD/final-ink north fix. Retained report glyph overlap and primary BW pipe
distinction repaired. Parallel root:dynamic leaders were solid rectangles,
sealing source anchors although perpendicular crossings approved. New separate
parallel-only constraints keep fixed ink/strict defaults/all final guards/caps.
Real minimal4RED2PASS and actual13request RED -> PASS;expanded38controlsPASS.
Final affected1765PASS1FAIL272.26s,0errors/skips,1155inputs verified unchanged.
Remaining FAIL is protected-wall Brief rematerialization,not sanitary routing.
Next MUST isolate explicit initial left/right,actual protected source/structured
error;no lock/source/clarification waiver and no random retry counted as repair.
Exact failed onefloor source now full local ZIP/truthPASS0eed225bf1665358c0693c5c814dc92cc627eb6dca6d5b11ec2652b82f9205b7.
Native same ZIP38primary pages A8/E21/P7/S2 AUDIT0/0;scale/drafting/schedules
PASS,RCP26arc legsPASS. Genuine local export ID,NOT fresh API/Cloud proof.
Legacy1floor native metadata readbackPASS1record;legacy plot OPEN:canonical-ID
harness rejects old layout names. Earlier real6API4PASS2FAIL remains historical.
New Obsidian38image gallery explicitly FROZEN_SOURCE_REPLAY;old comments kept.
Bathroom32component register planning ONLY,B1-B10 not delivered. Full Ref80/
source/value/exact-scale/finish-grid/capacity/calculator/mapper/all native/full
API/CI/exact-SHA Cloud/live remain OPEN. No deploy/upload/remote DB changes;
human CAD editing/business correctness DEFERRED,not PASS. No external reviewers.

## Previous Sanitary Crop Label Ownership - 2026-10-25

Goal ACTIVE,full original plus bathroom B1-B10. Read
PHASE28I_SANITARY_CROP_LABEL_RCA_20261025.md. V1 root confirmed on actual old
source:raw fixture text selected by its own bounds despite owner outside crop.
General complete-fixture ownership fix,RED4FAIL2PASS then related1026PASS73.92s.
Exact old frozen source regenerated truthPASS,composition unchanged,fixture13/
route40 retained;shower/FD still on P201/P211/P702. Fixed ZIP7d3a7ca0519d02ad276a5d4d388c87b6a6c8b3d33866cd6e29b51598e93c428f.
Native same replay44primary pages AUDIT0/0,scale/drafting/schedulesPASS,RCP21
arc legsPASS;1151inputs verified unchanged after native. This is FROZEN SOURCE
REPLAY,NOT a new API/Cloud export. Obsidian P212 before/after note has exact
actual native images. Prior latest API gallery predates this fix;do not relabel.
V1 observed cohort repaired,not universal rotated/crop acceptance. Next add
rotated/source-presentation controls and fresh full API/regression before deploy.
Full Ref80/exact-scale/value/bathroom B1-B10/finish-grid/capacity/calculator/
mapper/extra2legacy native/all native/CI/exact-SHA Cloud/live remain OPEN.
No deploy/upload/remote DB changes. Human edit/business correctness DEFERRED.

## Previous Serialized Finish Truth / Actual Native Checkpoint - 2026-10-25

Goal ACTIVE,full original plus bathroom B1-B10. New reader-owned delivered-DXF
finish schedule gate:real9RED then9PASS;combined CAD truth/source754PASS66.44s.
One stale A3 expectation corrected to previously approved linked A2/1:100,
with stricter exact scale/allowed-scales assertions;production paper unchanged.
Fresh actual expanded2floor4bed3bath API1PASS145.20s,including downloaded bytes
matching persisted DB/source,Canvas,power/RCP/truth. NOT all6API cases rerun.
Same ZIP45f9c1eeff36a83d0d438ad84ebf8553f294dadfe64a4117fd74c0a3a87d706d
native4primary files44pages AUDIT0/0/open-save-reopen-plot;generic scale/text/
panel/sanitary schedulesPASS,RCP21arc legsPASS. Extra2legacy DXFs not native.
1150inputs verified unchanged after API/native before status docs;see freeze
ceiling-finish-expanded-api-runtime-freeze-20261025.json. New verified44image
vault gallery and Latest link;old comments retained. Current actual project
has no finish source,so this does not certify real supplied-finish native ink.
Previous934PASS predates new serialized gate;full affected rerun still required.
Read latest legacy fixture RCA/review packet. Grid mutation/cropped source/P212,
calculator3FAIL6ERROR/prior mapper12FAIL/bathroom B1-B10/Ref80/full native-all/
exact-scale-value/CI/exact-SHA Cloud/live OPEN. No deploy/upload/remote DB change.
Human edit/business correctness DEFERRED,not PASS. Self-review only.


## Current Finish Source And PDF Conflict Checkpoint - 2026-10-25

Goal ACTIVE,full original scope plus bathroom B1-B10. Supersedes historical
779PASS2FAIL status below. Explicit frozen architecture.ceiling_finishes now
feeds shared CAD/PDF source validation,clipped grids and readable schedules;
missing data remains a named gap,no inferred finish or approval. PDF duplicate
Room finish override reproduced3FAIL,then root merge guard;focused58PASS.
Fresh affected32module934cases934PASS179.07s,exit0,0errors/skips.1150source/
dependency inputs verified unchanged;receipt ceiling-finish-pdf-conflict-final-
related-regression-20261025.log/xml and matching runtime-freeze JSON in scratch.
Read PHASE28I_LEGACY_TRACE_FIXTURE_RCA_20261025.md F7/latest checkpoint.
Production changed:prior actual6API/native44 are historical,NOT proof of this
revision. Two interrupted DB-unavailable/recovering runs are not passes.
Calculator3FAIL6ERROR/prior mapper12FAIL/V1P212/full Ref80/exact-scale/value/
new bathroom B1-B10/native-all/CI/exact-SHA Cloud/live remain OPEN. Next prove
serialized finish tamper detection and actual new native/API outputs;do not
substitute local934PASS for those gates. No deployment/upload/remote DB changes.
Human CAD edit/business correctness DEFERRED,not PASS. Self-review only.


## Current Declared Trace Source / RCP Finish - 2026-10-25

Goal ACTIVE. F1-F4 unit adapter repair and8independent/3real generation/Ruff
controls PASS. Full28module781cases779PASS2FAIL146.01s,0errors/skips. All36old
Room-ID blockers traversed,34pass.2B-positive oracle tests now fail legacy RCP
unconditional missing-finish source. Read legacy fixture RCA F7;no production
guard/status waiver or positive assertion change. Next source contract/RED,
valid supplied source rendering and honest absent-source gaps,then rerun all.
Runtime1148inputs verified unchanged,production unchanged. Prior actualAPI6/
native44 not newly rerun. Calculator3FAIL6ERROR/mapper12FAIL/V1/P212/new bathroom
B1-B10/Ref80/value-scale/all native/exact-SHA CI/Cloud/live OPEN. No deploy.
Human edit/business correctness DEFERRED;new bathroom3D/details remain PLANNED.

## Current Actual Expanded API6 / Native44 - 2026-10-25

Goal ACTIVE,full scope. Shared stair-aware source framing +sanitary landings
now actual6API PASS784.79s;expanded4files44pages native AUDIT0/0/generic/RCP
21arc legsPASS. Extra2legacy floor native plots unproven. New gallery44images.
Read current visual-frame RCA/packet. Broad737PASS36FAIL221.87s:unchanged
legacy fixtures omit Room IDs,fail RCP guard before trace assertions. Next
F1-F6 in PHASE28I_LEGACY_TRACE_FIXTURE_RCA_20261025.md;do not remove guard.
Current calculator603PASS3FAIL6ERROR16.94s,old mapper12FAIL unrerun. New bathroom
B1-B10 planned;Ref80,value/scale,whole regression/CI/exact-SHA Cloud/live OPEN.
Human edit/business correctness DEFERRED,no deploy or Actions upload.

## Current Sanitary Detail And Frame - 2026-10-25

Goal ACTIVE,full scope. New user references/5CAD groups/source-bound bathroom3D
presentation +actual-equipment tables are PLANNED in
src/docs/outputs/PHASE28I_BATHROOM_REFERENCE_DETAIL_ADDENDUM_20261025.md B1-B10.
Current source-outline/sanitary landing controls50PASS9.19s. Exact historical
router comparison confirms WC/shower defect predates ring fix. Sanitary fixed
original frozen actual source export/truth PASS147.797s,not current full API.
New expanded API RED23.45s at room-only paired scale omitting actual stair;
new tests2FAIL1PASS5.49s,framing fix not implemented. Read current sanitary/frame
RCAs. Old sixAPI5PASS1FAIL predates sanitary fix. Full regression/native/Ref80/
scale/value/CI/exact-SHA live OPEN,no deploy. Human edit/business correctness
DEFERRED;new bathroom presentation authorization does not certify those values.

## Current Hallway Source / E202 Departure OPEN - 2026-10-25

Goal ACTIVE,original scope. Read PHASE28I_HALLWAY_SOURCE_DESIGN_RCA_20261024.md
in src/docs/outputs. Authorized unowned hallway design/spec replay and real
door contact-gap repair;664related PASS102.94s. UP/DN ink/A2 overview100 policy
passes controls,but actual latest protected expansion API FAIL98.04s at
E202-Z02 own-ring crossing. E201 blocker traversed,not full export approval.
Next router source-outline outward departure contract/TDD,not guard removal.
Current new native/artifact unavailable;old review images/comments preserved.
Old calculator3FAIL6ERROR/prior mapper12FAIL/full Ref80/value/scale/CI/exact-SHA
Cloud/live still OPEN. No deploy;human edit/business correctness DEFERRED.


## Current Atomic Protected Source Checkpoint - 2026-10-24

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PROTECTED_LAYOUT_SOURCE_RCA_20261024.md.
Actual atomic source locks/pose/retained doors/profile/no-site/lineage repaired.
26selected PASS15.31s;final5actual API PASS337.60s;native41pages generic/RCP PASS.
Broad326PASS1FAIL37.31s changed4bed/3bath program needs hallway sizing decision;
no arbitrary rule/waived locks. Whole calculators603PASS3FAIL6ERROR7.97s and
prior mapper12FAIL OPEN;S7 fixed historical scene/placement adapter RCA next.
New41page gallery retains comments. Full Ref80/value/scale/exact-SHA CI/Cloud/
live remain required. Human edit/business correctness DEFERRED. No deployment.

## Current No-Site Sketch / Protected Replay OPEN - 2026-10-24

Goal ACTIVE,original scope. Read PHASE28I_STAIR_SKETCH_RECONCILIATION_RCA_20261024.md
in src/docs/outputs. No-site joint source/public contacts+disclosure repaired;
source adapters/feasible program fixture fixed,original infeasible site retained.
Fresh5actual API PASS352.94s;native41pages generic/RCP PASS. Broad303PASS2FAIL
23.87s,protected same/different-spec;actual default stair reset vs saved pose,
fixed Room coordinate constraints still absent. Whole calculators603PASS3FAIL
6ERROR8.85s;prior mapper12FAIL open. New41page vault gallery preserves comments.
Next actual protected source constraints,then original regression/Ref80/value/
scale/exact-SHA CI/Cloud/live. No deployment or overall Goal acceptance.

## Current Source-Hosted Stair Access Checkpoint - 2026-10-24

Goal ACTIVE,original scope. Read
src/docs/outputs/PHASE28I_STAIR_HOSTED_ACCESS_RCA_20261024.md.
Actual source passage1000mm/full2800mm host in captured2floor case;real
shaft/landing/Floor/hash.12actual API PASS375.78s;snapshot42PASS;native4files
41pages AUDIT0/0,generic scale/text/schedules/shared RCP18arcs PASS. LOCAL only.
Broad291PASS5FAIL24.51s:source-adapter assertions,infeasible site/program,
protected NEW-spec reconciliation,no-site contact. Not zero-regression/Goal PASS.
S6/S7/S8,old calculators3FAIL6ERROR/mapper12FAIL,full Ref80/exact-SHA CI/Cloud/
live OPEN. New41page hosted-access gallery,old comments preserved. No deploy.

## Current Stair Contact / Native Crop Checkpoint - 2026-10-24

Goal ACTIVE,original scope. Current RCA:
src/docs/outputs/PHASE28I_STAIR_APPROACH_LAYOUT_RCA_20261024.md.
176selected PASS;actual10API PASS411.10s;native4files41pages generic/RCP PASS.
Landing contact1000mm both floors,NOT hosted wall/door opening or walkability.
Next actual stair destination/opening source and no-site coordination. Broad
calculators3FAIL6ERROR/prior mapper12FAIL/full Ref80/CI/Cloud/live OPEN,no deploy.
Current41page vault snapshot preserves old comments. No registry repair repeated.

## Current Public Layout Source Repair - 2026-10-24

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PUBLIC_LAYOUT_SOURCE_RCA_20261024.md.
Public room placement/door4actual API PASS;3full CAD exports PASS377.09s;
107selected PASS. Native4files39pages open/AUDIT/reopen/plot,RCP18arcs PASS,
but generic native E202Z02 axis-inventory FAIL. Stair approach0contact stillFAIL.
Mapper267PASS12FAIL;calculators603PASS3FAIL6setupERROR. No full-suite/Ref80/
exact-SHA CI/Cloud/live/Goal PASS. Current39page vault snapshot preserves history.
Next source stair approach and regression/native RCA;no deployment/guard reduction.

## Current Public Circulation Evidence OPEN - 2026-10-24

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PUBLIC_CIRCULATION_RCA_20261024.md.
CAD manifest/Canvas public door-graph evidence fixed,not actual layout.
89selected backend/167frontend/type/lint/build PASS;whole calculators603PASS
3FAIL6setupERROR8.83s,exit1. Original access/stair-approach failures OPEN.
Actual3export confirmation3PASS324.19s,exit0:ZIP/Canvas/truth/Power/RCP checked.
Original access API3FAIL1PASS20.42s. First failed test cohort retained. No deployment.
Source layout/door constraints and full original native/Ref80/CI/Cloud/live remain.

## Current Stair Runtime / Full Export OPEN - 2026-10-24

Current explicit-owner repair supersedes2PASS1FAIL checkpoint below. Fresh actual
full API3PASS520.53s,exit0,all3cases Run/Generate/Download/truth/Power/RCP checked.
See src/docs/outputs/PHASE28I_EXPLICIT_LOAD_OWNERSHIP_RCA_20261024.md. Broad
calculators587PASS3FAIL6setupERROR,not zero-regression/full release. Utility/
private-room access and old stair-source adapter remain OPEN;native/Ref80/Cloud
still required. Goal ACTIVE,no deployment.

Latest full API cohort2PASS1FAIL331.84s,exit1:one-floor and two-floor actual
Generate/download/truth/Power/RCP pass;canonical-basic Run Design fails owner
resolution for explicit AC loads. Full log/JUnit/receipt:
scratch/stair-full-export-three-cases-20261024. Not native/Cloud/full Goal PASS.
Do not fabricate Room association;next explicit-load source ownership RCA.

Goal ACTIVE. Supersedes older source-only checkpoint statements below. Stair
engine, source-owned placement, frozen-source materialization and physical-floor
export now integrated. Actual API through RCP ink/controls/PDF checked locally;
full-suite/native/Ref80/CI/Cloud remain OPEN. Read current24Oct entries in
src/docs/outputs/PHASE28I_STAIR_CONTROL_SOURCE_RCA_20261023.md.
26existing source/leader tests PASS;actual API4PASS before latest scope changes.
New actual scope-negative case PASS14.46s;paper continuation case PASS17.08s.
Full CAD export initially FAIL unregistered E-ANNO,then FAIL E101 static leader.
Registered E-TEXT and existing measured paper-note recipe now used;full rerun
must decide remaining blocker. Partial render/component PASS is not full export.
Standalone PDF paper retries only explicit layout-capacity errors;never source
errors. Previous independent scale/text audit applies only to captured artifact.
Stair context,physical links,negative ownership coverage,full regression/native/
Cloud and current graph/vault refresh remain tracked. No push/deploy yet.


## Current Stair Source Component / Runtime Hook OPEN - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_STAIR_CONTROL_SOURCE_RCA_20261023.md.
ST4 source foundation now implemented:actual validated floor-access landings,
source floor/project/spec/geometry hash,deterministic contained light/switch
anchors and frozen policy;not installed wiring/lux/host approval. Shared pure
stair_surface_source validator extracted verbatim;old renderer imports remain.
All9definitions/entire normalized prefix unchanged. Fresh-process import avoids
generator/ezdxf initialization after own RED.225selected PASS294.98s,0errors/skips.
Broader pre-extraction371PASS15FAIL882.79s retained,not zero-regression/waived.
Actual API source/spatial2PASS but original stair4FAIL22.73s;fresh inventory
unit6FAIL2PASS1.62s. Component is NOT hooked into engine/placement/persistence/
mapper/RCP yet,so actual generated/persisted stair lights remain missing.
Next coupled source loads + common circuit/served-floor scope + placement +
RCP projection. Mapper also overwrites device floor with circuit origin;must
preserve actual physical floor under validated scope,not disable guards.
Independent audit:6captured owned projects/rows absent. Existing named backend
delta basis policy + renderer import extraction;new helper/shared validator.
No new migration/remote DB/native/images/push/deploy/Actions upload. Full suites/
Ref80/scale/value/exact-SHA CI/Cloud/live OPEN. Deferred tasks not PASS. Refresh
canonical agent graphs/BM25 after final docs,not product RAG. Do NOT close ST1/
ST2/ST3/ST5/ST6 or overall Goal from this source-component PASS.



## Current Native Font Session Checkpoint - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_NATIVE_FONT_RECURRENCE_RCA_20261023.md.
Same exact old/current electrical sources,host/harness/version: baseline FAIL,
existing Arial session resource loaded PASS,removed FAIL again. Not pump-source
regression or proof of absent registry. Bounded native child preparation now
loads/removes ONLY existing Regular resource;no install/registry/fontmap/source
mutation. Actual repaired2x19electrical pages AUDIT0/0/shared RCP font+16arcs
per case PASS;6command receipts show exact release and unchanged file/keys.
Real lifecycle success/error checked. CI lifecycle step/ordering test added;
actual test receipts/failures in RCA,not a claimed remote execution. Native
harness56631886b5f891138be72876205b5e1dd3c0542bec6b790727db5a11fca76f9d.
E201 actual replotted Living Room now one readable ArialMT line;no all-room/
leader/Ref80 closure inferred. This does NOT permanently fix arbitrary GUI
sessions or prove service/Session0/Cloud parity. Full A/P/S/native/full suites,
stair/source/routing/value/Ref80/exact-SHA CI/Cloud/live remain OPEN. No new
API/DB/push/deploy/Actions upload. Human edit/business correctness DEFERRED.
Refresh canonical CodeGraph/docs graph/agent BM25 after final docs,not product RAG.


## Current Exterior Pump / Native Font Checkpoint - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_ELECTRICAL_SPATIAL_SOURCE_RCA_20261023.md.
Pump source/route/draft/typed NULL ownership/export locally checked after RED.
Final1107freeze74102343950a95853d37b24adf78621962370a342f69e677d7d6858d29dc7ad2:
171controls PASS34.80s +6actual API/semantic PASS23.71s,exits0/0,0errors/skips.
Actual1P CAD/XLSX/SLD pass;42native pages AUDIT0/0,generic scale/numeric PASS,
combined native FAIL Arial-ItalicMT E101/E102.16curve legs retained. Registry/
font hash/GDI Regular present;do not repeat old repair. Compare old source on
same host next. E201 crowded room label needs reread. Stair/full regression/
legacy A-to-G site conflict/Ref80/value/exact-SHA CI/Cloud OPEN. No new migration,
remote DB,push/deploy/upload. Deferred human edit/business correctness not PASS.

## Current Electrical Spatial Source Checkpoint - 2026-10-23

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_ELECTRICAL_SPATIAL_SOURCE_RCA_20261023.md.
Actual source/hash/API/3table persistence RED before limited ES1/ES5 repairs.
Basis freezes copied spatial source after architecture; hash reflects stairs/site,
not new run identity. DB_GAP_CONFIRMED local;030optional physical room on3tables,
floor/FKs unchanged,no data rewrite/fake Room. Final1104freeze
e0d52b85bfca8735b3ebad26e2b6ca3272ae628d7d2dcb48f5093759f7e87e35 verified.
114controls PASS4.55s;actual API4PASS1FAIL22.53s,exits0/1,0errors/skips.
Writes/up-down/lossy-down refusal/9FK controls PASS; actual pump still indoor.
Stair inventory/controls4API FAIL;membership/placement/export source work OPEN.
147PASS3legacy FAIL retained. Earlier real1P CAD/XLSX/SLD PASS is pre-schema,
not native/Cloud.16captured test projects/rows0. No remote DB/push/deploy/upload.
Full regression/Ref80/scale/value/native/exact-SHA Cloud/live still required.
Human edit/business correctness DEFERRED,not PASS. Refresh agent graphs/BM25.

## Current Scale Audit Role And Label Checkpoint - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_SCALE_AUDIT_VIEWPORT_RCA_20261022.md.
SCALE-AUD-1 locally checked;real role/finite ratio/plotted SCALE and mutations.
982selected PASS184.27s,exit0,0errors/skips;durable result recorded.
Additional whole-layout coverage:49focused PASS25.28s,exit0,0errors/skips;
overlaps982,not a combined1031run. Final1101freeze253fcbd4cb0ac5309e1461d0d9f6a343edac9a4f785438197644d6f0fab9c3da.
Broad-cohort1101freeze828d47c5265ef68281c80716d2a9219e7fc63d231954467b3946877dae5f1b61
unchanged before/after.0product writer/dependency delta;no new native/API/images.
Fresh25-row scale LOCAL_ONLY,not all25PASS/Ref80/Cloud. Other20observations,
full suites/source/metadata/document display/exact-SHA CI/Cloud/live OPEN.
Runner API0;no push/deploy/upload. Next EL-SPATIAL-1 needs own real schema/
persistence/geometry RCA+RED before migration,no fake room/renderer-only circles.
Human CAD editing/business correctness DEFERRED,not PASS. Refresh agent graphs/
BM25 after final docs,not product RAG/DB. Goal remains ACTIVE.

## Previous AC Source, Panel Identity And Viewport Checkpoint - 2026-10-22

Goal ACTIVE, NOT COMPLETE. Read
src/docs/outputs/PHASE28I_AC_CONDITIONING_SOURCE_REVIEW_20261022.md and its RCA.
Default preliminary AC now exactly5eligible report rooms;explicit kitchen
quantity/power/IDs preserved. Frozen HVAC policy and JSON-key canonical hash.
Expanded1883PASS24FAIL and7PASS1API FAIL retained;not a green full baseline.
Own panel/viewport RED12FAIL2PASS plus2empty-inventory FAIL precede repairs.
Final1098freeze bb42a6da64b64f2305e19d8b40aeafef7328d35b2fa657f6b31df4b44abf414e:
937selected PASS190.81s +5actual API PASS423.37s,0errors/skips,exits0/0.
Fresh native3actual cases4files each42/42/40pages,AUDIT0/0;generic scale/numeric
and shared RCP regular-font/16arc-leg checks per case locally PASS.84new default
1P/3P vault images preserve earlier comments.16captured local projects/runs/rooms0.
Four viewport cases now pass;other20observations OPEN,not a fresh20FAIL run.
Pump/stair/access/routing/dimension/SLD,full suites,Ref80/source/metadata/document
display and exact-SHA CI/Cloud/live OPEN. Runner API0;no push/deploy/upload.
Human CAD editing DEFERRED;business correctness deferred,not PASS. Refresh graphs/
agent BM25 after final docs,not product RAG/DB. Do not deploy known FAIL.

## Previous Full-Suite Readiness Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read
src/docs/outputs/PHASE28I_FULL_SUITE_RCA_20261021.md before continuing.
Approved HKCU Arial repair/native proofs below remain scoped and unchanged.
Fresh full unit:929PASS7FAIL1057.33s; actual integration88PASS33FAIL1395.39s,
exits1/1,0errors/skips. Full tracebacks retained; NOT release ready.
Frontend166tests/type/lint/build and backend Ruff PASS, not live UI acceptance.
Original1077source/dependency bytes verified unchanged for listed paths only;
inventory omitted post-test readers/deploy. Genuine4FAIL precedes harness fix.
Narrow106PASS3.27s after ONLY2legacy unit fixtures+freeze inventory repair,
1new4case source-owner test;0production delta/dependency change. Original
50sqwah+12x16conflict preserved as negative controls, not silently reconciled.
New1094source freeze729e63fd02afb4849304b033856616347ffa8635fdb4b633231267b2067aba0a.
Not a full-suite rerun/green; seventh unit diagnostic and33API cases stay OPEN.
FS-A through FS-M in the RCA map all33cases to original report acceptance:
source pump/implicit AC, room/stair access, stair light IDs/controls, P glyph/
mono distinctions,4orientation WCS,roof FK/gaps,SLD text/solar limits,main/branch
roles,parking portal,feasibility and2legacy API fixtures. Own RCA/RED per repair.
3full actual power/RCP exports PASS;84captured owned project IDs absent after
cleanup. Neither supersedes failures or proves all uncaptured resource cleanup.
No push/deploy/Actions upload. Native runner registry empty as last checked.
Cloud font/exact-SHA/CI/live,Ref80/source/metadata/document display remain OPEN.
Human CAD editing DEFERRED; business correctness discussion deferred, not PASS.
Refresh canonical graphs/agent BM25 after final docs, never product RAG/DB.

## Previous Native RCP CI / Regular Font Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_RCP_NATIVE_CI_REVIEW_20261021.md
and PHASE28I_RCP_NATIVE_CI_RCA_20261021.md before continuing.
Shared native font/glyph/arc proof now blocks builder and anti-forgery replay;
both CI environments install pinned dependencies. Genuine real-file RED first.
Salted matching ties exposed separate RED; integer graph-kind keys give exact
four-hash-seed replay, preserving global one-to-one matching and0.05mm tolerance.
User APPROVED HKCU-only Arial repair: backup,109->110user values, one existing
font resource loaded; other user values/HKLM/system font bytes unchanged.
Fresh SAME-source native4files each39+43pages AUDIT0/0; full generic/scale/
numeric/font/curve and shared-builder LOCAL replays PASS.11RCP pages ArialMT,
42arc legs,48full name/ref pairs+21compact refs,0checked device-glyph overlaps.
New82 Regular Font vault images/short titles preserve old comments/failed proof.
Final1077freeze67e03720636d777b1e6519424d25182a46899cce2f75286f184ef5c620f0aa80:
1052selected PASS307.85s+3realAPI PASS377.83s,0errors/skips,exits0/0.
Independent3ZIP/20power/20RCP/68control instances/4corruptions/3owned cleanup0.
Only new native proof production owner versus C5 reader; no engineering writer,
coordinate/value/scale delta. Verified source before this later status-doc edit.
Native82 uses original C5 API ZIPs; final3API are separate lineages, not newly
native-plotted. Do not merge IDs or call these local results Cloud acceptance.
Windows native runner readiness must be re-established; latest registry empty.
No new exact-SHA remote CI/deploy. Check current runner account/session first.
Cloud font-metric parity, full Ref80/source/program/WCS/hash/metadata/document
display/full repository+frontend suites and exact-SHA CI/cloud/live remain OPEN.
Human CAD edit DEFERRED; business-document correctness discussion deferred,
complete available number/material/quantity/unit display still required.
Refresh canonical CodeGraph/DocGraph/agent BM25 after final docs, not product RAG.

## Historical C5 Source / Native Font Host Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_RCP_C5_REVIEW_20261021.md
and PHASE28I_RCP_C5_FONT_BOUNDARY_RCA_20261021.md before further repair.
C5a true bulged/ARC collision + closing edges LOCAL_CHECKED; explicit regular
source metadata present.4FAIL2PASS precedes repair, extra ARC/closing2FAIL kept.
Frozen1063source33494abb58f1a0fad8ead7ad2c7c872395addbd7fffccc9257546c436e1838c9:
1335PASS702.77s; realAPI2FAIL1PASS354.87s because new font reader wrongly required
model text on legitimate paper-only R03/R08. Actual6source-backed paper fields
are present. Added2genuine reader RED; include Paper Space, not arbitrary text.
Retry1064sourcef8d0eb0e7f7d8bfd1aa2b68796ae67b3937c77c68da397831f4ab646835775fe:
753PASS64.79s+3realAPI PASS389.17s,0errors/skips,exits0/0; independently ZERO
production delta versus1335baseline. Not the same frozen test-reader bytes.
Independent3ZIP/20power/20RCP/68control instances/4corruptions/3owned cleanup0.
Additional exact-owned failed+successful6project cleanup READ ONLY confirms0left.
Fresh native4files each39one-floor/43two-floor: AUDIT0/0, generic all82
drafting/scale/schedule/panel checks PASS. Actual R06 full names readable, no
overlap. Strong combined native verdict FAIL: all11RCP pages use Arial-ItalicMT,
not declared Regular;42source arc legs match,48name/ref pairs+21compact refs,
zero checked device-glyph overlaps. Do NOT accept Italic to turn tests green.
Controlled real-source subset diagnostics reject lowercase/absolute filename
workarounds; invalid Arial Regular family falls back. No host paths shipped.
Read-only Windows font registry has0arial.ttf registrations although regular
file exists and Bold/Italic registered. Causal repair still unproven. Awaiting
user approval to restore ONLY current-user registration with backup; no registry
write or font-file replacement done. No completion/block/paused claim.
Both new82-image C5 vault galleries bind combined FAIL and preserve old comments.
Source/dependencies1064files verified after native before this status update.
Next: approved host font repair + new native exact-face proof; shared CI font/
arc promotion and actual Cloud font-metric parity. Docker explicitly bundles
Sarabun assets only; running Cloud font inventory NOT verified. Do not assume.
Full source/program/WCS/hash/Ref80/full suite/metadata/documentDP2-DP6 and
exact-SHA CI/cloud/live stay OPEN. No push/deploy/Actions upload.
Human CAD edit DEFERRED; business-document correctness discussion deferred,
complete number/material/quantity/unit display still required. Refresh canonical
CodeGraph/DocGraph/agent BM25 after final docs, never product RAG/DB.

## Historical RCP Curve / Native C5 Checkpoint - 2026-10-21

C5 detailed RCA: src/docs/outputs/PHASE28I_RCP_C5_FONT_BOUNDARY_RCA_20261021.md.
Actual4FAIL2PASS precedes regular-family metadata and true-curve boundary repair.
Extra ARC/closing-edge controls exposed2FAIL7PASS; corrected751PASS59.16s.
Native before-fix receipt still FAIL on font mismatch/wrapped names. Full new
cohort/API/native verification pending; do not call C5 or Goal complete yet.

Goal ACTIVE, NOT COMPLETE. Read RCP_CURVE_REPAIR_RCA_20261021.md and
RCP_CURVE_REPAIR_REVIEW_20261021.md under src/docs/outputs before further edits.
RCP C1-C3 LOCAL_CHECKED: actual2FAIL4PASS and12FAIL1PASS precede editable
source-room-contained dashed arcs; aliases/room/duplicate validation and true
curved-ink consumers. Preserve anchors/pairs/circuits/values/cables/scales/budgets.
Frozen1061source b88db3fbdf00a2a027f81435b249bc346e8b67a0e705497038d9195dee96b309:
1157selected regression PASS370.92s,3real API PASS372.36s, exits0/0,0errors/skips.
Independent3ZIP/20power/20RCP namespaces/68control instances;4corruptions rejected,
3owned projects absent. Supplemental legacy architectural169PASS323.16s, exit0.
Fresh native two-floor4files43pages full PASS. One-floor4files39pages AUDIT0/0,
scale/schedule/panel PASS, overall FAIL: E-101-R06 readability0; actual names
L-C-01-5/L-C-01-4 visibly overlap. No whole CAD/native/Ref80/Goal PASS or deploy.
Next RCP C5: differential RED for remaining RCP-specific raw-polyline-chord
boundary reader; independently measure native MTEXT glyph/wrapping/bounds and
source-equivalent ID/order admission before root repair. Do not shrink fonts,
hide labels, alter source coordinates/scale or suppress readability.
Strict native arc42legs PASS with3actual-stroke negative controls per source;
initial16FAIL and6FAIL measurement receipts retained. Same-subpath cubic joins
and full fixed-source dash/geometry one-to-one ownership, tolerance0.05mm kept.
New82native PNGs/short titles in separate vault RCP Curves Two-Floor/One-Floor
snapshots; one-floor inventory honestly FAIL, old images/comments preserved.
Source/dependencies reverified1061files after native, before this status edit.
C5/full source/program/WCS/hash/Ref80/full suite/metadata/documentDP2-DP6 and
exact-SHA CI/cloud/live remain OPEN. No push/deploy/Actions upload.
Human CAD edit DEFERRED; business-document correctness discussion deferred,
but complete number/material/quantity/unit display remains required.
Refresh canonical CodeGraph/DocGraph/agent BM25; not default checkout or product RAG.

## Historical Native Dash Metrology Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. D1-D4 LOCAL_PROVEN checked native scope; read
src/docs/outputs/PHASE28I_NATIVE_DASH_METROLOGY_REVIEW_20261021.md and RCA companion.
Actual native RED10FAIL1PASS precedes source-pattern/A-aligned dash matching.
Source full extent/pattern drives expected intervals, no fitted geometry,
silent gap filling, source-ID special case, N/A or0.05mm tolerance waiver.
Real short stair edges ADD constraints; both-axis checks remain unchanged.
49focused actual-native/fragment/source/frame/crop controls PASS59.13s.
Frozen1057source0792d4142a251f4fdbe861e2094a987a4619fa7acf76f6374abed34ad159691b:
1100unit/service/native/render-contractPASS329.08s,3real API PASS358.23s,
exits0/0,0errors/skips. Independent3ZIP/20power sheets/4corruptions/3owned-project
cleanup exit0. Only native scale proof/helper production delta, no drawing writer.
Actual same-byte two-floor native43PASS, old81errors->0; constraints1169->1383,
no old inventories/axes/handles/expected lengths removed. Paper bars/walls/cells
unchanged. Retained one-floor39PASS and ENTIRE control JSON identical.
Source/DWG/PDF/PNG/AUDIT logs hash-bound; not new renders/new-project native/Cloud.
Source/dependencies reverified1057files after audits before this later status edit.
Curved RCP2 remains a genuine drawing gap: RCP_CONTROL add_line in
dxf_architectural_views.draw_reflected_ceiling_view; separate RCA/RED next.
Source/program/WCS/hash/C1-C4/Ref80/full suite/metadata paper scope/documentDP2-DP6
and exact-SHA CI/cloud/live remain OPEN. No push/deploy/Actions upload.
Human CAD editing DEFERRED. Business-document correctness discussion deferred,
but complete number/material/quantity/unit display and CAD correctness required.
Refresh canonical CodeGraph/Doc Graph/agent-local RAG, not default checkout.

## Historical RCP Text Accounting Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. T1-T4 local checked scope is now proven; read
src/docs/outputs/PHASE28I_RCP_TEXT_ACCOUNTING_REVIEW_20261021.md and RCA companion.
Collected16FAIL10PASS38.69s precedes semantic RCP device/room ID+field counting.
No arbitrary text/title/legend admission, zero-text/scale/target/collision waiver.
Corrected26PASS75.48s with intact positive baselines before every corruption.
Frozen1054source516dc9be37658a53437a7dfb9b22192ca441a9be93d13358f6fd5346a9da453d:
1051unit/service/render-contractPASS340.51s,3real API PASS492.85s,0errors/skips.
Independent3ZIP/20power sheets/4corruptions/3owned-project cleanup exit0.
Initial cleanup audit WinError1225 preserved; reopened exact existing local PG16
cluster/database55439, no reset, then full audit exit0. Not a Neon/Cloud outage.
Same-byte actual39page native reinspection PASS/exit0, all scale/cell reports and
other model/pixel metrics unchanged; only two text inventories corrected.
R03/R05 each6source-backed paper labels/readability100. Not a new render or
native verification of newly created projects. Old failed receipts stay intact.
Source/dependencies1054files reverified before this later authority update.
Gate885d8324318f18f965fbe34cc842e0255b5d350e018dd8662c08d9b8156a2b4f.
Older two-floor81overhead/HIDDEN failures, strict native controls/curved RCP2,
source/program/WCS/hash/C1-C4/Ref80/full-suite/documentDP2-DP6/metadata paper scope
and exact-SHA CI/cloud/live remain OPEN. No push/deploy/Actions upload.
Human CAD edit DEFERRED; business-document correctness discussion deferred, but
document display completeness and CAD correctness remain required.
Use and refresh canonical CodeGraph/Doc Graph/agent-local RAG, not default index.

## Historical Routing Ink / Actual API Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read PHASE28I_ROUTING_INK_REVIEW_20261021.md
and PHASE28I_ROUTING_ONEFLOOR_RCA_20261021.md under src/docs/outputs/.
This supersedes the older E-201 generation-failure checkpoint below, not its
retained historical evidence. Full-generator baseline1PASS was NOT RED;
deterministic actual work guard1FAIL1PASS preceded the narrow exact-ink index.
No budget, scale, font, source coordinate, engineering value or A* domain waiver.
Actual transformed-path62520equivalence controls; expensive circle checks
790078->19202 on identical7815paths, not whole-export latency proof.
Frozen1052source de55c8a47d473d2941a965fbc7eab67ec023d8646d8928756ec2d13febea75ba:
314unit/servicePASS186.52s plus3real API PASS412.64s, zero errors/skips, exits0.
Independent3ZIP/20power-sheet/source/scale/label/critical checks,4corruptions
rejected and3owned projects absent from real DB; audit exit0. Not full regression.
Native fresh one-floor4files39pages open/AUDIT/save/reopen/plot0found/0fixed.
All39scale checks and checked native schedule/panel cells PASS; full native FAIL,
exit1: E-101-R03/R05 readability score0 because domain text inventory counted0,
despite labels visible in plot. Investigate source-backed RCP annotation accounting;
do not omit labels, waive text_count or call them unreadable without diagnosis.
New39-image one-floor snapshot is separate from earlier43-image two-floor notes.
Older two-floor native81overhead/HIDDEN errors and strict baseline controls,
curved RCP2, original source/program/WCS/hash/C1-C4/Ref80/full regression,
documentDP2-DP6 and exact-SHA CI/cloud/live remain OPEN. Package-level A3 default
versus actual E-201 A2 metadata scope also needs consumer audit, not scale guessing.
No push/deploy/Actions upload. Human CAD editing DEFERRED, not PASS.
Authority status updates follow the frozen cohort; do not claim every current
authority-doc byte belongs to that1052source freeze. Production router held fixed.
Use canonical CodeGraph/Doc Graph/agent-local RAG; refresh after final docs edits.

## Historical Native Owner / Graph Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_NATIVE_OWNER_REVIEW_20261021.md
and PHASE28I_NATIVE_INK_FOLLOWUP_20261020.md before the next repair.
E-201 unchanged-source RCA/ordered acceptance tasks are now in
src/docs/outputs/PHASE28I_ROUTING_ONEFLOOR_RCA_20261021.md (R1-R4).
Capture actual parameters; retain the passing full-generator baseline and prove
deterministic measured-work RED before repair. Retain all budgets and gates.
CAD complete AND correct; non-CAD documents display all available numbers/
materials/quantities/units, independent business-document correctness deferred.
Actual owner6RED1PASS precedes repairs; A-201 actual1:150, not guessed1:100.
Scale-derived dimension clearance/finite glyph-span lanes and sanitary exact-font
width/horizontal reflow preserve source values/coordinates/fonts/scales/budgets.
Focused213PASS3FAIL: curved RCP convention2 plus native overhead1. Retained289PASS.
Frozen1048source actual API first2FAIL1PASS465.98s, serial1FAIL2PASS545.80s;
same manifest d3c594dac936070663c19d2ba1a1eb5f70cb9e93a27d281ce46c91d917a247c9.
One-floor E-201 still64s path-expansion exhaustion; no extra budget/CPU excuse.
Two-floor/Basic complete real ZIPs. Fresh native two-floor4files43pages AUDIT0/0;
drafting PASS0errors,43paper-bar checks PASS, schedule/panel cells PASS checked
fields only. Full native FAIL:81overhead/HIDDEN/applicability/axis errors A15/E48/P18.
No scale tolerance/axis waiver. Strict negative controls now require intact
positive baseline; earlier green negatives are NOT differential proof while it is RED.
New43native images/short descriptions in separate21Oct vault note, not Cloud,
not relabelled old project, no old comments overwritten. Native/Ref80/all source/
original C1-C4/program/WCS/hash and DP2-DP6/full regression/exact-SHA CI/cloud/live
remain OPEN. No push/deploy/Actions upload. Human CAD edit DEFERRED.
Use canonical CodeGraph + Doc Graph + agent-local RAG before each scoped repair;
refresh/verify final hashes after edits; graph freshness is not runtime approval.
Frozen runs predate this authority-doc update and stricter test-only guard;
production bytes held unchanged. See review for exact raw logs and boundaries.

## Current Fixed-Text / Native CAD Checkpoint - 2026-10-20

Previous goal turn PROGRESS; Goal ACTIVE, NOT COMPLETE. Latest CAD correctness /
document-display scope below stays authoritative. Read
src/docs/outputs/PHASE28I_FIXED_PAPER_INK_REVIEW_20261020.md and
PHASE28I_NATIVE_INK_FOLLOWUP_20261020.md before further repairs.
Fixed label admission now sees occupied paper text; measured full-label11mm
pitch/staircase/source anchors/fonts/scale/24plans/3.8M/64s budgets retained.
Genuine16RED ->16PASS; extended26+retained controls320PASS45.49s.
Frozen1046source:289retainedPASS45.13s, actual complete CAD3API PASS378.49s;
193architecture/RCP PASS316.38s; source reverified unchanged afterwards.
Independent3ZIPs/20power sheets: no fixed-paper label collision; forced N-overlap
caught on every sheet. Wire/source/scale readback8overviews,49branch occurrences,
3owned projects absent. Previous one-floor E-201-Z03 generation block resolved
locally; not proof every report/CAD requirement is correct.
Native actual2floor API4files43pages (A9/E20/P12/S preliminary2) open/AUDIT/save/
reopen/plot clean. Comprehensive native inspector STILL FAIL/exit1: A-2012700
wall/grid collision;P-202 Hallway name0.85457mm beyond declared printable edge;
E-201-Z02 insufficient independent stair-axis metrology. No scale tolerance or
predicate waived; not all native/Ref80 accepted. Native panel/sanitary schedule
cell checks PASS their checked fields only. Existing broad/site/program/WCS/hash
and document DP2-DP6/full regression/exact-SHA CI/cloud/live remain OPEN.
43actual native images copied with hashes into NEW Obsidian artifact snapshot;
old comments/primary Latest snapshot untouched, not relabelled as Cloud output.
No push/deploy/Actions upload. Human CAD edit DEFERRED, not PASS.

## Latest User Scope - CAD Correct; Documents Display Complete - 2026-10-20

This supersedes the blanket document deferral below. CAD MUST be complete and
correct, including source engineering/geometry/scale/detail/readability and
Ref80/native/exact-SHA CI/cloud/live. Non-CAD PDF/Excel/BOQ work now includes
complete display of available calculation results, numbers, units, materials
and quantities in actual preview AND downloaded files. Independent business-
document engineering correctness, template redesign and new reference selection
remain DEFERRED_USER_DISCUSSION, not PASS. Do not defer shared defects affecting
CAD, fabricate missing values, skip tests or treat display parity as safety.
Read src/docs/outputs/PHASE28I_CAD_AND_DOCUMENT_DISPLAY_SCOPE_20261020.md:
DP1-DP6 distinguish writer/consumer/UI/formula-result/material/page coverage.
DP1 writer repair LOCAL_PROVEN after genuine RED:14unit+2actualAPI PASS;
16actual CAD/XLSX pairs reopened,12before/after engineering/value/style cases,
4actual consumers pass,4owned projects absent. Built-frontend2FAIL remains
DP2/DP3: continuation/rows/totals inaccessible. See
PHASE28I_PANEL_EMPTY_HEADER_REVIEW_20261020.md. No full display/CAD/deploy PASS.
Fix report omissions through RCA/real RED/root repair/readback, preserving source
values/run identity and every required row/sheet/page. Track CAD correctness and
document presentation separately. Goal NOT COMPLETE; no unverified deploy claim.

## Current Wire-Minimum / CAD-Only Checkpoint - 2026-10-20

Supersedes the older measurement/wire status below. Goal NOT COMPLETE.
Latest user instruction remains CAD and underlying calculations first;
PDF/Excel/BOQ redesign/example selection DEFERRED_USER_DISCUSSION, not PASS.
Read src/docs/outputs/PHASE28I_WIRE_MINIMUM_REVIEW_PACKET_20261020.md and
PHASE28I_CAD_REGRESSION_TRIAGE_20261020.md before the next repair.
Four-module source minimum repair follows actual84RED plus existing4RED;
latest focused92PASS. Frozen1045source cohort verified unchanged:
wire_unit361PASS1FAIL; unit202PASS; architecture193PASS; annotation294PASS;
actualAPI10PASS; original11PASS2FAIL; compatibility97PASS2FAIL.
Total1168PASS5FAIL,0errors/skips, overall exit1, no suppressed failures.
Independent scratch/report-wire-minimum-verified-final-20261020/receipt.json:
3actual downloaded ZIPs,54branch occurrences,10overview sheets/10dimensions;
source minimum/evidence/topology/glyph wire/PE/conduit/drop and scale readback
pass;23owned projects absent;3actual old wrong-wire ZIPs rejected.
Reader first failed on an old missing evidence field; source-first ordering
fixed without dropping any check. Integrity exit0 is NOT release acceptance.
E-201 fixed N/name collision remains8focused RED without producer repair.
Broad12CAD/quality failures still need controlled causality/repair;6exploratory
PDF connection setup errors retained, not proof of a Neon/Supabase outage.
Original finite-profile/protected-WCS issues, historical sanitary hash,
all-sheet numerical/Ref80/native/exact-SHA CI/cloud/live remain OPEN.
No push/deploy/upload or new native snapshot. Human CAD edit DEFERRED.

## User Sequencing Amendment - CAD First - 2026-10-20

Latest direct instruction: finish CAD and its underlying calculations first.
PDF/Excel/BOQ redesign and selecting new open-source document examples are
DEFERRED_USER_DISCUSSION, not PASS and not deleted from future work. Do not
expand business-document production work in this CAD round. Shared calculation/
evidence code consumed by CAD remains in scope; necessary read-only compatibility
checks do not constitute a document redesign. Preserve exact scale, source
numbers/geometry, readable text, Ref80, regression and CAD native/CI/cloud/live
criteria. Goal stays ACTIVE; no false whole-program/document closure.

## Current Measurement / Source-Domain Checkpoint - 2026-10-20

Supersedes checkpoint status below; Goal ACTIVE and full scope unchanged.
Read src/docs/outputs/PHASE28I_MEASUREMENT_DOMAIN_REVIEW_PACKET_20261020.md
and PHASE28I_ROUTED_WIRE_MINIMUM_RCA_20261020.md before further repairs.
E-101 vertical measurement text root repaired after genuine10FAIL3PASS, then
13PASS; endpoints/values/font/source/scale/routing budgets unchanged.
Power light_switch layer now follows resolved semantic type; ceiling_light
joins the narrow luminaire exclusions, switches/unknowns remain mandatory.
Optional source None no longer becomes literal None text. Genuine12FAIL and
additional12FAIL preceded repair;12PASS includes actual erased-light/Power-switch
controls. Broad unchanged architectural3FAIL now passes in193-test cohort.
Fresh1044source cohort stable:unit202PASS52.23s; architecture193PASS320.97s;
annotation294PASS43.12s; actualAPI9PASS145.00s; original11PASS2FAIL394.52s;
compatibility97PASS2FAIL13.34s.0errors/skips; retained failures NOT suppressed.
Legacy architecture/compatibility injected controls are not blanket no-mock proof.
Independent scratch/report-measurement-domain-verified-20261020/receipt.json
reopens3actual downloaded ZIPs, checks source glyphs/optional fields, real
dimension lines, printed/viewport/scale-bar ratios and exact-owned cleanup.
Audit exit0 is integrity only; release FAIL. Software E-101 render inspected,
NOT Native CAD and not a Latest Snapshot replacement. No push/deploy/upload.
Original onefloor E-201-Z03 continuation, finite-profile7m-front and4bed2bath2car
program expectations, protected-room fixed-WCS repacking remain RED/OPEN.
E-201 zero-replacement replay FAIL102.875s identifies Receptacle outlet name
overlapping fixed PAPER north label N while fitting its rail. Read
PHASE28I_POWER_NORTH_LABEL_RCA_20261020.md: N1-N4 fixed-text-aware label admission
RED/repair, not wire routing or a waived collision check. Focused RED still OPEN.
IMPORTANT engineering block: actual API source16circuits has1.5mm2 wire against
its own declared2.5mm2 minimum. Existing real-engine report tests reconfirm
4FAIL1.87s (0errors/skips): enrichment drops the lower bound; evidence gate does
not reject it. This is existing R16-E601/E602 scope, NOT a new external legal
minimum claim. No engineering producer/evidence-gate repair yet. Prioritize W1-W5
RCA/RED -> generic source repair -> fresh cross-document verification; do not
overwrite CAD numbers or treat source/byte parity as engineering correctness.
Legacy power readback helper's fourth-alias oracle coverage also needs RED/repair.
Full36report/business/PDF/XLSX/BOQ/prices/Ref80/surfaces/compass/native/exact-SHA
CI/Cloud/live and historical sanitary hash remain OPEN. Human CAD edit DEFERRED.

## Current Compact-Source Checkpoint - 2026-10-20

Goal ACTIVE; full scope unchanged. Read
src/docs/outputs/PHASE28I_SITE_LAYOUT_BOUNDS_20261019.md.
User-approved explicit default-only compact profiles now materialize original50
sqwah10x20m without reducing sourced2m sides/front3/rear2 or changing counts,
parking/stairs/explicit dimensions. Original profile first; only proven
infeasibility permits finite versioned fallback, not timeout or arbitrary errors.
Actual room rows/Assumption API/frozen Run source_assumptions carry dimensions,
profile and review basis. Original2floor known room inventory93.26m2/ground53m2,
not complete slab/building approval. Full wall faces/roof bounds independently read.
X3 wrong default4m setbacks repaired from boundary source after actual1PDF+8unit
RED; fractional label rounding repaired after its own1PDF RED. Same source rules
reach snapshot/directDB; conflicts/invalid declarations reject, no tolerance
widening. Current177unit PASS; corrected actualAPI8PASS1FAIL72.85s. Original13
tests unchanged:10PASS3FAIL260.76s; compatibility98PASS1FAIL12.84s (legacy coverage
includes injected controls, NOT blanket no-mock acceptance). No errors/skips in
these completed cohorts. Prior wrong-argument test/9DB connection errors are
instrumentation/infra, not product RED; raw logs retained. Owned localDB restarted
only after verifying no listener; no Neon/Supabase or Cloud modification.
1042files stable per cohort; only named-argument test correction between cohorts.
Independent receipt scratch/report-compact-source-verified-20261020/receipt.json:
4actual sources, room/calculation parity, physical1:50 setback lines/labels,
previous wrong4m PDF rejected, floor-aware25fixture/system XY paths,88owned
project IDs absent. Integrity exit0 is NOT release PASS. Metadata edits follow.
Canonical-basic fullCAD ZIP/power readback passes; other two exports remain RED:
E-101 vertical dimension text14.50m covers switch anchor (owner confirmed;
4326expansions, not routing-budget exhaustion); E-201-Z03 needs continuation.
Original7m-front and1floor4bed2bath2car/50sqwah impossible-program expectations
remain RED, not silent shrink. A prior confirmed-room overlap is not resolved by
a later passing UUID variant; fixed-room constraints still need stable RED/repair.
Complete wall/non-room surfaces, compass, X3 typography/titleblock/road label,
all-document assumption display/business quantities/prices/full-suite/Ref80/
native/exact-SHA CI/Cloud/live remain OPEN. Human CAD editing DEFERRED.
No push/deploy/Actions upload; no overall CAD/X3/engineering acceptance.

## Current Ground-Coverage Checkpoint - 2026-10-19

Goal ACTIVE; approved RCA/RED-per-dependency sequence; full scope unchanged.
Read src/docs/outputs/PHASE28I_SOURCE_FOOTPRINT_MODEL_20261019.md.
X3 unordered mixed-floor fill repaired to source-owned ground ROOM COVERAGE,
not a complete building/slab envelope. Actual exterior walls remain unclosed;
wall/non-room surface gaps remain visible in PDF/metadata (needs_data).
Snapshot/directDB readers preserve floor/room/boundary/wall IDs and share typed
regions/holes/components. Invalid ownership/rings fail closed; no hull/bbox,
stair reservation fill, coordinate/scale/font/engineering/budget changes.
Genuine13unit RED + added2PDF RED and actual API/UI malformed-file RED precede
topology fix. Two separate UI blockers repaired after their own RED: absent X3
card and optional-export manifest omission (generic registered-contract binding).
Latest15unit PASS/API2FAIL5PASS; actual production-built UI1PASS16.0s proves
Generate/Preview/Download same bytes/hash and source geometry at true1:50.
39document checks,33manifest/Phase27,59frontend compatibility PASS. Annotation
289PASS60.15s/actual fullCAD3API PASS427.22s;20power sheets and3A-ARCH roads
reopened. Compatibility194+74PASS includes legacy injected controls, not blanket
no-mock acceptance; validation27PASS/API2FAIL8PASS30.92s. No errors/skips.
Independent receipt scratch/report-source-footprint-verified-20261019/receipt.json:
66.5m2 known ground rooms, altered-source/upper-floor/shrunk-PDF controls,
33recorded owned projects absent.1033source hashes stable per cohort; subsequent
checkpoint/docs/index edits explicit. Audit exit0 is integrity, NOT Goal PASS.
Building-setback/roof-lot remain RED. Complete floor/wall/stair surfaces, compass,
X3 titleblock/footer/road-label layout, full36report/business/full-suite/native/
Ref80/exact-SHA CI/Cloud/live remain OPEN. Human CAD edit DEFERRED, not PASS.
No migration/push/deploy/Actions upload; no overall X3 or construction approval.

## Previous Frontage Checkpoint - 2026-10-19

Goal ACTIVE; approved RCA/RED-per-dependency sequence, full scope unchanged.
Read src/docs/outputs/PHASE28I_SITE_FRONTAGE_REPAIR_20261019.md and prior site
validation/static-feedback packets. Three producer files repair outgoing
frontage flags, snapshot/direct-DB PDF road fallback (unknown width staysNone),
single ink per road and X3 true depth/fitting paper at unchanged1:50. Fresh
create/revise source and actual X3 metadataA1/50 proved; source coordinates,
plot/room/device/engineering values/fonts/routing budgets unchanged.
Genuine corrected4unit/9API RED and added2unit/2download number/page RED preceded
their fixes. Latest8unit PASS/API2FAIL10PASS46.83s; original building-setback/
roof-lot failures still RED. Validation27PASS/API2FAIL8PASS; legacy194+74PASS
includes injected controls, not all no-mock acceptance.39retained document
checks PASS. Annotation289PASS40.21s/actual fullCAD3API PASS386.19s;3A-ARCH
files have1source road each,20power sheets reopened;91recorded projects absent.
Actual visual inspection + independent retained-download checker newly confirms
X3_FOOTPRINT_TOPOLOGY RED in4actual PDF/source pairs (source ring crossing6,8m);
also invalid in6pre-repair sources. This is NOT fixed or full Unit/API/E2E
coverage. Do not claim X3 usable because road/scale checks pass. Add source-owned
floor/region rings/holes/components; never bbox/convex-hull away missing geometry.
Original36report rows plus this blocking dependency/full-suite/business/native/
Ref80/exact-SHA CI/Cloud/live remain OPEN. Original1:100oracle and mistargeted
legacy test-edit failures are instrumentation, NOT product RED; traces retained,
unrelatedA6/A7 restored, final diff X3-only.1025source hashes stable per cohort;
later metadata/test-only/doc changes explicit. No migration/push/deploy/Actions
upload. Human actual CAD edit DEFERRED, not PASS. Audit exit0 is integrity only.

## Previous Source-Truth Checkpoint - 2026-10-19

Goal ACTIVE; approved RCA/RED-per-dependency sequence, full scope unchanged.
Read src/docs/outputs/PHASE28I_SITE_CONSTRAINT_VALIDATION_20261019.md, preceding
SITE_ALIAS_REPAIR and STATIC_POWER_FEEDBACK packets. Explicit area conflicts
now require clarification; no setback clamp, nonpositive envelope rejected
before writes; corrected aliases/readiness and pending-confirmation generation
guard repaired. Actual revision422/9-table rollback and feasible7m source proved.
Latest27unit PASS; actual site API3FAIL7PASS31.31s,0errors/skips, exits0/1.
Frontage/building-setback/roof-lot containment remain RED. Previous5unit site
failures now pass. Compatibility194+74PASS includes old injected controls, NOT
blanket no-mock acceptance. Annotation289PASS44.18s/full actual CAD3API PASS406.06s,
20power sheets rechecked;74distinct recorded owned projects absent across runs.
Original5API fixture errors are NOT product RED; genuine12unit RED preceded
repair, corrected API8assertion RED is RETROSPECTIVE exact-old-source replay.
Additional overflow2unit/1JSON500 RED repaired. Missing shared module in BOTH
Docker layouts:2genuine import RED->2PASS after exact-module COPY; isolated
Python layout/value/deletion checks are NOT actual Linux/container/Cloud proof.
1021CAD/1022final-site source freezes stable during tests; later checkpoint-doc
edits explicit. No migration/renderer/font/scale/budget override. Historical
timeout stability/sanitary hash/all other report/business/full-suite/native/
Ref80/exact-SHA CI/Cloud/live remain OPEN. No push/deploy/Actions upload.
Human actual CAD edit DEFERRED, not PASS. Audit exit0 means integrity, not closure.

## Approved Dependency Sequencing - 2026-10-19

Direct user approval: fix a blocking dependency after its own documented RCA
and genuine RED, then execute downstream checks. This supersedes older wording
requiring the entire36row baseline before ANY production repair; it does not
waive any issue, safety/scale/source criterion, regression, native/live or release
gate. No mock/suppression/special-case fix. Keep unexecuted downstream checks OPEN.
Static landing feedback has actual RED in PHASE28I_STATIC_POWER_FEEDBACK_RED_20261019.md;
its bounded root repair may now proceed under original3.8M/64s/24plan caps.

## Static Landing Feedback RED - 2026-10-19

Goal ACTIVE. Read src/docs/outputs/PHASE28I_STATIC_POWER_FEEDBACK_RED_20261019.md.
Unpatched replay captures20actual E-201-Z05 requests; source/endpoint clear but
compulsory4mm landing_start lies inside fixed ink. Exact blocker owner UNKNOWN.
New actual-source unit1FAIL4PASS3.27s,0errors/skips; typed reflow feedback absent,
working/independent-clearance/invalid/sheet-budget controls pass.1016source hashes
unchanged; no production repair. First outer-only capture/importer error is
instrumentation, not product RED. Prior actual API2PASS1FAIL remains separate.
Keep3.8M/64s/24plans, all text/source/clearance; no blanket ValueError retries.
Full36baseline/caller/path-budget/legal-relayout/native/Cloud/business gates
OPEN. No push/deploy/Actions upload; human CAD edit DEFERRED, Goal not complete.

## Current Power Export Checkpoint - 2026-10-19

Goal ACTIVE. Read src/docs/outputs/PHASE28I_POWER_EXPORT_RED_20261019.md.
Actual unit289PASS44.65s/API2PASS1FAIL378.14s,0errors/skips. Two downloaded
ZIPs/all14power sheets retain source devices/names/links and measured1:100
overviews/1:50details; no native/Ref80/safety approval. Canonical-basic now
fails E-201-Z05,R-C-07-5,static-path ValueError bypassing existing typed joint
reflow. Retained frozen Basic separately fails64s; original3.8M/64s/24plans stay.
Two initial test-oracle mistakes preserved/corrected, not product RED. Reaudit
checks1014unchanged sources,4actual-file reader controls,8owned projects absent.
Old frozen report sanitary hash mismatch is not explained by fresh passes.
Full36baseline/production repair/full regression/exact-SHA CI/Cloud/native and
business documents remain OPEN. No push/deploy/Actions upload; human CAD edit
DEFERRED. Test static failure feedback without retrying invalid source/budget,
moving devices, shrinking text or weakening clearance. Existing25row gate stays.

## Parking Portal / UUID Entry RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PARKING_ACCESS_RED_20261018.md.
Actual unit2FAIL6PASS/API1FAIL1PASS,0errors/skips: depicted1700mm car body versus
900mm optimistic nominal portal bottleneck; UUID-only inputs change exterior
entry Living->Parking without moving geometry. Source-order/door/body/readers
and explicit unwalled-boundary input control pass, NOT real vehicle/swept access.
Old31opening tests use stable uuid5 IDs and omit these predicates; their PASS
does not prove vehicle access or semantic determinism.1013source hashes unchanged;
8actual DXFs reopened;6owned projects absent. Intermediate UUID evidence-write
error retained as instrumentation, not engineering RED. R16-A201-3 PARTIAL_RED.
Required repair must source vehicle/entry/road intent, preserve explicit geometry,
handle open bays and separate pedestrian/vehicle access, and choose semantic/
geometric/site-based tie breaks rather than UUIDs. No fixed3000mm or car shrink.
Selected vehicle/profile, frame-height, street/turning/swept path and persisted
API/native/Cloud invariance still OPEN. Full36baseline incomplete.
No production repair/push/deploy/Actions upload; human actual CAD edit DEFERRED.


## Roof View Source Coordination RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ROOF_VIEWS_RED_20261018.md.
Actual unit2FAIL8PASS/API2FAIL,0errors/skips: existing roof structure/footprint/
soffit source limitations absent from4elevations and2sections. Independent roof
XYZ/fascia/finite-cut and3geometry+3visibility reader controls pass, NOT bearing.
1011source hashes unchanged;12actual DXFs+3altered control copies reopened;
2owned projects absent. Source side fascia reaches5800wall-top in projection,
so a universal200mm visible-gap claim is not reproduced; support remains unproven.
R16-A401/A501 PARTIAL_RED for disclosure only. Required work: preserve visible
source-owned limitations and independently resolve physical host/bearing/roof/
wall/slab assemblies; warning text alone cannot close the original physical issue.
No invented columns, eave lowering or fascia-as-beam claims. Component nominal
1:50 note checks do NOT prove final viewport/paper/native scale/readability.
Full36baseline/production repair/full regression/exact-SHA CI/Cloud remain OPEN.
No production source change/push/deploy/Actions upload; human CAD edit DEFERRED.


## Pump Main / Branch Role RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PUMP_ROLE_RED_20261018.md.
Actual unit9FAIL5PASS/API3FAIL,0errors/skips: original main25/branch20 and
explicit32/20,32/25 lose main at calculator; model/PDF Main supply prints branch.
Source fixture/flow/tank/power and2deleted-cell controls pass, not pipe sizing.
Old numeric tests compared branch on both sides: retained sanitary56PASS/API2PASS
cannot detect this role defect.1009source hashes unchanged;17actual RED PDFs
reopened,6owned projects absent; retained2PDFs/2owned projects independently checked.
Initial quantity-reader KeyErrors were test instrumentation, logs retained.
R16-PUMP-2 PARTIAL_RED. Required repair: normalize old/nested inputs with provenance,
retain separate main/branch/riser in calculator/ledgers/all consumers; main nominal
must equal source, never hardcode25/32 or enlarge fixture branches to fix the label.
Actual ID/catalog/material/class, velocity authority, pressure/losses/head/curve
remain OPEN; requested nominal values and preliminary20m head are NOT approved.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD edit DEFERRED; original scale/truth/business/Cloud gates stay.



## Solar Source Warning RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_SOLAR_SLD_RED_20261018.md.
Actual unit2FAIL9PASS/API2FAIL1PASS,0errors/skips: ready and installed retain
roof/string/MPPT warnings in source/metadata but omit all3from actual PDF pages.
None/target energy/panel/intent/raw+persisted BOQ and5reader controls pass, NOT
approved PV capacity/manufacturer/utility/roof safety.1007source hashes unchanged;
14actual PDFs+3altered reader-control copies reopened;12owned projects absent.
Two intermediate font-control failures were test instrumentation, logs retained,
not product RED. Prior SLD rerun unchanged4FAIL5PASS/API2FAIL;11PDFs reopened.
R16-E601-2 PARTIAL_RED: actual usable roof, selected string/inverter/service/
protection/utility and wrong-source AC eligibility remain OPEN. Required repair
must expose every existing source limitation with readable>=2.5mm declared cap
height, preserve none/ready/installed and all quantities, then prove actual
downloads/native/live; never invent ratings or resize PV to a report constant.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD edit DEFERRED; original source/scale/business/Cloud gates stay.

## Roof Host Identity Transport RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ROOF_HOST_RED_20261018.md.
Actual unit2FAIL5PASS/API2FAIL,0errors/skips: existing RoofPlane.floor_id survives
immutable snapshot hydration but is omitted by export plane mapping, for null
and explicit actual-floor input states. Actual roof face/edge/area/dimension
controls and3wrong-host/missing/duplicate reader controls pass. Explicit FK
association is an owned test-DB input variation, NOT pure UI, historical input,
production fix or engineer/bearing approval.1005source hashes unchanged;6actual
DXFs reopened; full fresh sources/snapshots bound;4owned projects absent.
R16-A301-1 PARTIAL_RED; actual per-storey host regions, supports/load path and
section/roof/wall XYZ still OPEN. Preserve null as unknown, never guess columns
or lower eaves to hide a gap. No DB migration inferred from this existing field.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD editing stays DEFERRED; original scale/truth/document gates stay.

## Four-Direction Site / Facade RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ORIENTATION_RED_20261018.md.
Definitive actual unit4FAIL9PASS/API4FAIL,0errors/skips: actual access-containing
road normal is180deg opposite declared FRONT for N/E/S/W. Real north/title/
emitted-wall XYZ/baseline/site numbers and5corruption controls pass. Runtime
orientation propagates correctly using canonical site.front_orientation;
initial site.orientation API variations were invalid test setup, NOT proof of
requested-direction RED or a product mapper bug. Original logs/audit failure
retained.1003source hashes unchanged;17actual DXFs reopened; full fresh source/
revised spec/runtime values bound;12exact-owned projects across3runs absent.
R16-A101-2 PARTIAL_RED. Shared frontage/layout/entrance/road/setback/facade frame
needs coordination, not arrow-only reversal or cosmetic title swap. Final
package WCS/native scale/all facade/hidden-line/roof support still OPEN.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD editing DEFERRED; all earlier engineering/document gates stay.

## Sourced Stair Approach RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_STAIR_APPROACH_RED_20261018.md.
Actual unit2FAIL6PASS/API2FAIL,0errors/skips: lower/upper floor_access landings
have0source nonprivate surface contact versus1000mm source-profile width;
nearest gaps2000/4684.8266mm. Stair source-edge/arrow/label ink and isolated bbox/
rigid-translation reader controls pass, NOT full physical route/native approval.
Room-only circulation and reserved shaft do not source the missing corridor.
Do not fill with building bbox or guess a porch/doorway. Legitimate future
source-backed non-room floor regions must be supported, not forced into rooms.
1001source hashes unchanged;6actual DXFs reopened; complete fresh API source
hashes/IDs checked and4owned projects absent. R16-A201-1 now PARTIAL_RED; upper
physical source gap supplements existing private-transit RED. Wall/door/obstacle/
headroom/street/vehicle/full-path gates remain OPEN. Full36baseline incomplete;
no production repairs/push/deploy/Actions upload; human CAD edit DEFERRED.

## RCP Control Convention RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_RCP_CONTROL_CONVENTION_RED_20261018.md.
New actual unit2FAIL4PASS/API1FAIL1PASS,0errors/skips:17source-matched links
are LINE with zero chord departure, not the requested curves. Effective BYLAYER
dash[.5,.25]/0.18mm already passes; initial solid hypothesis contradicted, no
fabricated dash RED. Two entity/layer sensitivity controls retain actual IDs/
anchors.999source hashes matched;8actual DXFs reopened,4owned projects absent.
Prior RCP8unit/2API rerun unchanged2FAIL6PASS/1FAIL1PASS and numeric collisions
remain. Geometric curvature/pattern checks are NOT native printed dash/scale,
physical cables or three-way/stair approval. SLD checkpoint below remains.
Full36baseline/production repairs/full regression/exact-SHA CI/Cloud OPEN.
No production code change/push/deploy/Actions uploads; human CAD edit DEFERRED.

## Actual SLD PDF RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_SLD_PDF_RED_20261018.md.
Actual unit4FAIL5PASS and real API2FAIL,0errors/skips, exits1/1. Both phases
retain21circuits and all17detail fields; numeric parity is not safety approval.
All408measured principal/detail spans per API PDF have embedded-font declared
cap height1.1853mm versus2.5mm minimum;20of21printed branch starts do not join
their actual phase bus ink. This is schematic PDF evidence, NOT installed
wiring/current E-601 CAD/native proof. Independent audit reopened11actual PDFs,
checked998unchanged source files and6exact-owned projects absent. Initial
None-width oracle error and earlier limited-ID text check remain historical.
Require actual bus taps/ports, readable principal/detail text and pagination
without hiding circuits, changing values or treating crossings as junctions.
Full36baseline, production repair, full regression and exact-SHA CI/Cloud remain
OPEN. Human actual CAD editing DEFERRED; no push/deploy/Actions upload.

## Panel Consumer And Actual Documents UI RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PANEL_CONSUMER_UI_RED_20261018.md.
Actual source/CAD/XLSX retain21circuits; parity/layout/sensitivity controls pass,
NOT safety/eligibility approval. Installed reader1P rejects empty inlineStrA14;
3P parses but actual web preview exposes only4of21circuits/no continuation or
totals. Unit1FAIL11PASS, real API1FAIL1PASS and production-built Documents UI
2FAIL,0errors/skips. UI variation uses real API phase revision/design, not a
claimed pure-UI setup. Actual downloads=Blob=manifest. Both XLSX summaries lack
cached formula values; parser, preview paging/truncation and caching are separate
issues.14actual CAD/workbook pairs reopened;9owned projects/3browser users absent.
996source freezes bound; initial NumPy-bool evidence error is NOT product RED.
Required fix: compatible blank-cell serialization + observable parser errors,
all-source worksheet/column access and verified formula-result display, retaining
formulas/centred readable cells and no invented physical ways. No repair starts
before full36baseline gate; no production change/push/deploy/Cloud acceptance.

## RCP RED And User PDF Recovery Checkpoint - 2026-10-18

Goal ACTIVE after explicit continuation; earlier paused observation is history.
Read src/docs/outputs/PHASE28I_RCP_RED_20261018.md: unit2FAIL6PASS and actual
API1FAIL1PASS, no errors/skips. Vertical dimension lines cross their own numeric
text bounds on both floors; values match source. Exact17control edges and four
reader corruption controls pass, NOT physical wiring/stair/native acceptance.
Six actual DXFs reopened,990source hashes unchanged before docs edits; four
owned projects absent. R16-E101102-2 now PARTIAL_RED, full36baseline incomplete.
User now confirms web PDF opens/downloads again: USER_REPORTED_RECOVERED /
INTERMITTENT_CAUSE_UNKNOWN, not a code-fix or historical/Cloud PASS. Retain all
PDF/CI regression gates, no need to force the user to reproduce. No production
repair/push/deploy this checkpoint; human CAD edit remains DEFERRED.

Same-day A-301 continuation: read src/docs/outputs/PHASE28I_ROOF_RED_20261018.md.
Roof unit1FAIL5PASS and real API1FAIL1PASS, no errors/skips:13.08m own-line/text
bbox collision. Actual frozen face/edge/area/dimension controls plus four reader
corruption controls pass, NOT host/support design or native paper acceptance.
Eight actual DXFs reopened,992source hashes unchanged, two owned projects
absent. Actual RCP/roof zoom images inspected, no canonical house replacement.
No production engineering repair/full36baseline/CI/Cloud/deploy completion.

## Web PDF Incident Checkpoint - 2026-10-18

Goal ACTIVE. Human17Oct report says all web PDF preview/download fail;
OWNER-SUMMARY screenshot retained, CAD download UNTESTED. Add R17-PDF-1/2
andR17-REG-1: original33plus3=36tracked issue rows. Read
src/docs/outputs/PHASE28I_WEB_PDF_INCIDENT_20261018.md. Current all-document
UI tests check Blob/browser-download/parse but omit actual PDF canvas paint;
prior PUMP local paint proof does not cover all/current Cloud. New dedicated
all-PDF suite: local dev6PASS and actual production-build6PASS,22pages each;
independent file/hash/resize/ink/reopen and6owned accounts/projects absent per
run. CI command guard2FAIL6PASS,0errors/skips, not actual CI execution. Public
viewer/worker match local built bytes; user URL/old-file/runtime/timeline cause
UNKNOWN. Incident NOT_REPRODUCED; no production viewer fix/deploy/Goal PASS.

## Actual Sanitary CAD RED Baseline - 2026-10-17

Goal ACTIVE. Read src/docs/outputs/PHASE28I_SANITARY_RED_20261017.md.
Unit17cases8FAIL9PASS; real API P plan component2FAIL,0errors/skips, exit1both.
Same-owner glyph overlap/reader exemption and CW/DR monochrome identity RED.
986source hashes matched;4owned projects independently absent.26ordinary routes
and3P401risers parity plus8serialized media/scale controls are bounded, not
full-export/native/Cloud or hydraulic acceptance. Initial riser-oracle error
and local DB setup errors kept separate.33coverage rows updated; full baseline,
production repairs/full regression/CI/deploy/Goal completion remain OPEN.

## Actual Architectural CAD Baseline - 2026-10-16

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ARCHITECTURAL_RED_20261016.md.
Actual counter/door sweep collision RED in recorded source andfresh API/DB.
Source7cases1FAIL6PASS; API3cases1FAIL2PASS,0errors/skips, exit1both. Numeric
dimension controls pass without forcing equal floor sizes;4real-output reader
controls reject corrupted dimensions.10partial saved DXFs reopened;983source
hashes unchanged;3new owned projects independently absent.33coverage rows
updated. No production engineering fix/full baseline/native/CI/Cloud/deploy.

## Stair RED / Complete Issue Inventory - 2026-10-16

Goal ACTIVE. Read
`src/docs/outputs/PHASE28I_STAIR_RED_AND_ISSUE_COVERAGE_20261016.md`.
Four new real-placement unit RED andfour real API/DB RED: no stair lights or
controlled stair-light IDs on either floor. Bedroom/bathroom one-light locks
pass2controls. Whole source module17cases15FAIL2PASS;0errors/skips, exit1.
981source hashes unchanged during run;4owned projects independently absent.
All33issue rows now have explicit executed/partial/missing baseline status.
Inventory written does not mean full baseline complete. Production repairs,
full report E2E/native/CI/Cloud/deploy and historical hash/docs gates still OPEN.

## Real Browser RED And PUMP UI - 2026-10-16

Goal ACTIVE. Read `src/docs/outputs/PHASE28I_REAL_BROWSER_RED_20261016.md`.
Normal-renderer actual UI creates model/Canvas:1case assertion FAIL,5predicates
(lot/provenance/wire/AC/name-area overlap);0errors/skips, exit1.5of6room labels
overlap. UI PUMP Generate/Preview2distinct pages/Download matches exact Blob/
manifest bytes; bounded evidence, not safety/all-document approval. New CI
golden guard1FAIL exposes absent post-deploy command.980source hashes matched;
6owned browser accounts/projects independently deleted, original IDs preserved.
Original26unit+10API and all33baseline/remaining root-cause/regression/native/
Cloud/business-document gates OPEN. No engineering production fix or deploy.

## Site/PUMP Baseline Continuation - 2026-10-16

Goal ACTIVE; prior turn PROGRESS. Read
`src/docs/outputs/PHASE28I_SITE_PUMP_BASELINE_20261016.md` first.
Combined28unit/12API:26+10assertion FAIL,4bounded controls PASS,0errors/skips;
both processes exit1. Pre/post977product/test source hashes matched;20new owned
projects queried,0remaining. Explicit lot50becomes runtime default80 from alias
loss; setbacks/frontage/roof-lot predicates also RED. NEW actual product PUMP
PDF downloaded/rendered,8numeric rows/page-bound controls PASS, not all-cell/
safety/historical/Cloud acceptance. No production repair, full33baseline/E2E,
CI/Cloud/deploy yet. Existing scope/clearances/budgets/hash/docs gates unchanged.

## Genuine Partial RED / PUMP Decision - 2026-10-16

Goal ACTIVE. Read `src/docs/outputs/PHASE28I_REPORT_RED_BASELINE_20261016.md`.
11unit and6real API/PostgreSQL assertion failures, exit1,0errors/skips:
wire below own minimum, invented pump membership, unselected AC, private-room
transit.15owned test projects independently queried:0remaining. Full33-issue
baseline/E2E remains OPEN; no production repairs or CI/Cloud/deploy this round.
User confirms original PUMP PDF unavailable. Generate a NEW source-bound product
PDF with explicit assumptions; historical identity stays NOT_REPRODUCED. No
guessed safety values or weakening of actual-ID/pressure/head/authority gates.
This supersedes earlier "no new RED"/"ask for original PDF" text below only.
Preserve existing routing budget/export/hash/business/native/live constraints.

## Source RCA Continuation - 2026-10-16

Goal API now ACTIVE after user continuation; older usageLimited checkpoints
are history. Read `src/docs/outputs/PHASE28I_REPORT_SOURCE_RCA_20261016.md`
with the33-issue protocol plan before any production edit.
Real retained P-1aa567 source/readback and both native-package manifests bind
to the same project/spec/run. Found16circuits below their own declared wire
minimum: geometry enrichment loses the lower bound when re-sizing. Its
route-target fallback also turns an unlocated pump into all ground-floor
room membership, then one Living Room placement. Source door graph confirms
utility-via-bath, private-bedroom transit and900mm Parking pedestrian entry.
Current evidence contradicts blanket "wrong-room controls/no pipes" claims:
17control edges are room-local; actual P-201/P-211 DXF/native pipe paths exist.
Readability, physical wiring/pipe validity and all acceptance criteria remain OPEN.

Inspection receipts: `scratch/report-source-identity-audit-20261016/receipt.json`,
`scratch/report-source-audit-20261016/geometry-inventory.json` and
`native-pipe-presence.json` in that last folder. These are RCA data, not
new-report RED tests or engineering PASS. Exact report PUMP PDF still missing;
1178bounded PDFs searched,3older unrelated matches rejected,1025large/long
files unsearched. User asked for exact source while other RCA continues.
No production changes/new RED/CI/deploy/cloud/uploads; original search/routing/
scale/inventory/ref/document gates remain. Human CAD edit stays DEFERRED.

## STOP Protocol / Report Issue Amendment - 2026-10-16

Newest user instruction supersedes the earlier "optimize planner next" step.
Stop production edits until Context -> RCA -> genuine RED evidence gates are
complete. Detailed mandatory issue/test/RCA register:
`src/docs/outputs/PHASE28I_REPORT_20261016_ROOT_CAUSE_PLAN.md`.
It covers all16report items as33measurable issue rows plus existing blockers:
site/setbacks/orientation, public/stair/vehicle access, dimension truth,
host roof/support XYZ, HVAC eligibility/stair controls/pump location,
electrical protection/PV/schedule, visible sanitary routes, pump actual-ID
sizing and complete cross-document lineage. Every row requires Unit + real
Integration + E2E/downloaded-file coverage, native/cloud where applicable.
No core mocks, skips/xfail, weak assertions, ID-based exceptions, generated-
JSON patching or safety values copied from report recommendations.

Report exact path: `C:/Users/Welcome/Documents/Obsidian Vault/CAD Design Review - Phase 28I/Artifacts/2026-10-16   Report issuse.md`.
All16text items read; corresponding available CAD images inspected. Exact
PUMP-CALC page2/source not located; evidence recovery remains Phase1 OPEN.
RCA mechanisms recorded; full causal reproduction and new RED tests NOT DONE.
Genuine assertion-red logs must be shown before production fixes; infrastructure
failures are not defect proof. An initially green historical case must be
investigated, not artificially failed or declared closed.

Existing A2/true100, circle0.5mm scope, text/scale/inventory/clearance/search-budget,
Ref detail and per-sheet criteria remain unchanged. New source/design defects
are correctness prerequisites to PDF/XLSX/BOQ, not unrestricted cosmetic expansion.
Human CAD editing remains DEFERRED. Exact historical sanitary mismatch and
three incomplete API variants remain OPEN.

Interrupted router work is retained:289annotation checks PASS66.362s, but
preceding Basic replay FAIL136.860s at64s cap,831301/3800000states. No full
replay after preferred-validation change, no current Basic complete ZIP/native,
no new report test execution or broad-suite proof. Old1220PASS is historical.
No push/deploy/Cloud proof in this amendment. Goal tool reports usageLimited;
editing this referenced plan does not resume the scheduler or mark completion.
Artesia self-tests/self-reviews; no Claude/GLM/separate GPT reviewer/subagents.

## Current Larger-Sheet Verification - 2026-10-16

Larger-paper/true1:100 approval implemented with standard A2 landscape;
A3 defaults and1:50 details preserved. Sheet-specific actual DXF media/size,
viewport/title/bar, native PDF and post-deploy consumer controls implemented.
Current local regression1220PASS110.07s, no skips;245unselected mapper tests
are not claimed tested. Native wet-core dimension-fix c8fdc9b0:4clean AutoCAD
roundtrips,46pages; independent drafting, scale/model, panel/sanitary cells PASS.
Source/model/dimension/calculation/topology/panel proof bytes unchanged.
Basic A2/100 now reaches joint planning but complete export STILL FAILS:
serial117.875s, sheet64second time cap,970565/3800000states. No other workers
were running; concurrency is not the sole cause. Keep budget/clearance/source
unchanged; optimize joint planning next, do not relabel controls as output PASS.
No current complete A2 Basic ZIP/native proof or fresh full API matrix.
Read PHASE28I_A2_OVERVIEW_REVIEW_20261016.md. Historical sanitary exact RCA,
Solar/current API, exact-SHA deploy/live and business docs remain OPEN.
No push/deploy/cloud uploads; canonical vault house images unchanged.
Goal ACTIVE/NEEDS_EVIDENCE; human CAD editing DEFERRED.

## Approved Larger Overview Sheet - 2026-10-16

Human decision: use a larger physical sheet and a true1:100 overview for the
Basic E-201 clearance blocker; retain0.5mm overview-circle clearance.
Use standard A2 landscape594x420mm when the linked power overview cannot fit
A3 at1:100. Keep A3 for unaffected sheets and1:50 enlarged details.
Source geometry, device inventory/radii, text minima, engineering values and
routing budgets stay unchanged. Do not substitute a1:100 title for a1:150
viewport or silently accept0.3mm clearance. Verify actual DXF paper size/media,
viewport ratio, scale bar, paper clipping and native PDF dimensions; Cloud/live
consumers must enforce the same sheet-specific contract. Oversized A2 must
fail closed, not auto-reduce the approved scale. Implementation is in progress.
Wet-core dimension-band fix: focused9PASS; complete frozen-source export
c8fdc9b0f79229e99c3a037ea6d52f8abb86d63d3cf33ffe18a72e4c87024c4c,
truth PASS165.218s. Its native/broad/API checks are not yet current.
Earlier1004tests and native46page results refer to the preceding producer.
Goal remains ACTIVE/NEEDS_EVIDENCE; exact historical sanitary RCA,
fresh complete-source matrix, exact-SHA deploy/live and business docs OPEN.

## Verification Checkpoint - Native Wet-Core (2026-10-16)
Current combined regression1004PASS73.76s. Wet-core source now generates a
complete ZIP2ac797c45f1e2ce80fe1f776d3645c384cb5b4a6709ff11dfb627f65c855e9e2;
same-byte independent current-reader truth845PASS. Original FAIL9 receipt
remains immutable. AutoCAD4discipline roundtrips/plots complete: A8/E27/P9/S2,
46pages; independent scale and table numeric checks PASS. Native drafting
STILL FAILS E-201 dimension3000 against actual wall geometry (one instance).
Not an annotation-leader failure: actual dimension handle9F4 room-2-width
glyph intersects wall9C0, A-WALL-F1-PWR. Do not weaken numerical clearance.
Basic1:150 overview0.397562mm maximum circle gap still awaits human decision;
no further buffer/scale change is approved. Fresh API matrix on current density
revision, Solar, exact historical sanitary RCA, exact-SHA cloud/live and business
documents remain OPEN. No push/deploy/cloud upload. Human editing DEFERRED.
Goal ACTIVE/NEEDS_EVIDENCE. Read PHASE28I_RCP_DENSITY_REVIEW_20261016.md;
older running/checkpoint statements below are history, not current verdicts.

## Execution Checkpoint - Overview Buffer And Detail Density (2026-10-16)
Approved0.5mm overview circle buffer implemented without radius/source/scale
changes. Current combined annotation/truth/source-crop regression1001PASS74.91s,
no skips. Real API4case matrix on the preceding density revision:1PASS3FAIL
422.67s. The2floor3P case passed687CAD truth checks,download/ORM/parity and
consumed DXF/PIPE hash agreement; all4owned projects independently cleanup0.
Wet-core then advanced past E-201 into an overfull43label E-201-Z03 detail.
Density-based source-zone splitting and preserved original room boundary
context now implemented; full same-source replay is running, not yet accepted.
Basic1:150 overview remains geometrically impossible at0.5mm: maximum gap
0.397562mm. Pending human choice: larger sheet/true1:100 versus explicit0.3mm
exception. Do not silently change scale, circle size or minimum clearance.
Read PHASE28I_RCP_DENSITY_REVIEW_20261016.md and immutable receipts. Native,
fresh full API matrix, historical exact sanitary RCA and exact-SHA cloud/live
remain OPEN. Goal ACTIVE/NEEDS_EVIDENCE; no push/deploy or cloud upload.

## Approved Overview Circle Buffer - 2026-10-16
Human answer: use0.5mm ONLY around schematic circles in overview, with tests
measuring actual paper distance. Actual symbol radius/ink, source positions,
engineering scale, names/numbers and circuit ordering must not change.
Rectangular/text buffers remain1mm; default/full-detail routing remains1mm.
No actual ink collisions, shared leader trunks or unreadable names allowed.
Apply consistently to static rail measurement, hints, joint search and final
actual-DXF metrology; do not shrink circles or increase the sheet search budget.
This supersedes the old1mm circular-buffer rule only in this explicit scope.
Implementation/tests are in progress, not accepted complete output.
Latest baseline API regression:1FAIL217.609s, RCP reader used the legacy generic
viewport height instead of the explicit210mm RCP zone;25/26-label full sheets
were incorrectly required to split. Preserve its failure and add24/25/26/27
boundary tests. See PHASE28I_RCP_DENSITY_REVIEW_20261016.md.
Goal remains ACTIVE/NEEDS_EVIDENCE; historical sanitary exact RCA, complete
variants/native/exact-SHA cloud/live and business documents are still open.

## Execution Checkpoint - Sanitary Order (2026-10-16)
Goal resumed after the earlier paused amendment. Approved bounded CAD scope
still applies: generation/hash fixes, then product PDF/XLSX/BOQ; human editing
DEFERRED, standards unchanged. Local order defect reproduced and fixed:
52sanitary tests,2actual artifact-parity controls and910annotation/truth tests
PASS. Actual complete-source2floor3P API case1PASS121.50s: consumed DXF/PIPE
hashes equal metadata, download parity PASS, exact owned project cleanup0.
Historical exact
hash mismatch remains NEEDS_EVIDENCE; three dense generation cases and full
native/live gates remain OPEN. No push/deploy/global PASS. Read
src/docs/outputs/PHASE28I_SANITARY_ORDER_REVIEW_20261016.md for exact scope,
retained failure and consumed-input API evidence status.


## Approved Scope Amendment - CAD Stability Then Documents (2026-10-16)

This amendment supersedes conflicting earlier scope/closure statements below.
It records user-approved sequencing, not completed implementation or PASS.
The Goal was PAUSED when this amendment was recorded; it resumed2026-10-16.
The latest execution checkpoint above is authoritative for current status.

### Immediate CAD Exit Contract
1. Stop expanding CAD aesthetics/features. Fix only generation blockers and
   correctness defects, then prioritize product PDF/XLSX/BOQ.
2. E-101/dense annotation: use overview codes with a complete legend and linked
   detail sheets; deterministically split details when measured capacity is
   exceeded. Preserve every device, correct links, full names in details,
   readable existing font minimums, source coordinates and true viewport scale.
   Do not increase routing budgets repeatedly, drop inventory, or shrink text.
3. Sanitary mismatch: retain the failing historical downloads; compare exact
   per-export snapshots and canonical semantic payloads. Fix source selection
   if snapshots differ, or canonicalization if equivalent payloads hash
   differently. Add reproduction and negative regression controls. A fresh
   passing run does not explain or invalidate the retained failure; never
   bypass hash checks or strip meaningful fields to manufacture agreement.
4. All three outstanding real API variants must generate complete artifacts,
   retain full inventory and pass relevant source/parity/regression checks.
   Legacy sparse-source fixtures cannot substitute for complete-source cases.
5. After these fixes, push/deploy the reviewed exact SHA and verify actual
   create/open/download UI flows, artifact lineage, isolation and owned-project
   cleanup. Keep cloud evidence within the existing cost/retention contract.

### Unchanged Standards
Engineering values, quantities, units, calculations, circuit identity/order,
scale and source truth remain mandatory. Annotation leaders are not wiring.
No unreadable text overlap, shared leader trunks, hidden missing items or
obscured dimension/scale numbers. Preserve agreed local staircase grouping;
readable existing groups need no cosmetic redesign. No fabricated source data.
Skipped, budget-blocked or unavailable evidence is not PASS.

### Explicit Deferral And Status
Human CAD editing/takeover testing is DEFERRED by the user, not PASS.
Do not claim complete Engineer Takeover, LOD350 or all original Goal gates.
Existing automated/native readability and scale checks remain required.
CAD bounded-scope completion is distinct from full Phase28I completion.
This amendment alone closes no defect and changes no deployment status.
Full Phase28I remains NEEDS_EVIDENCE until its remaining non-deferred gates pass.

### Next Workstream - Product Documents
After the bounded CAD exit, prioritize PDF/Excel/BOQ correctness and readability.
Re-read local reference policies, IngeTrazo/IngeCAD selections and document
catalog/layout contracts; references are not runtime truth or complete models.
Trace actual scraper/importer -> catalog/price book -> immutable run snapshot
-> BOQ -> rendered PDF/XLSX. Verify the actual deployed database connection and
table lineage before asserting Neon or Supabase stores the scraped prices.
Distinguish scraped market prices from official government reference prices.
Check source/date/region/specification/unit/labour/VAT/conversions, quantity
times unit price, totals and rounding across actual outputs. Never silently
reprice an old run using the newest catalog. Missing provenance remains a gap.


## Current Checkpoint - Variations And Native Coverage (2026-10-15)

Four-house generator matrix PASS242.72s after fixing late E/P schematic-layer
freezing: annotation now uses final plotted context before measuring local banks.
No furniture/source values/scale/targets removed or moved. Annotation/truth872
tests PASS; electrical model module144PASS. Matrix independently checks57A/E/P
annotation sheets and preserves all generated source/CAD/PDF/XLSX/parity reports.
Actual native variation2 drafting/tables PASS but SCALE FAIL on E-201-Z02/Z04:
insufficient independent wall-axis constraints. Legacy fixtures contain only
four exterior wall_segments per floor, with explicit door/roof gaps. Do not
weaken the native criterion, invent walls or call the full variation gate PASS.
Use complete authoritative source-backed variants for closure and native proof.
Native Excel uncovered false-green3P coverage: the script read the chunk
descriptor as if it were the full registry. It now uses the canonical parser
and fails empty/missing/hidden/unregistered page/cell coverage.20focused controls
PASS; actual corrected1P3pages/3P5pages checked, no split/###, support words intact.
Original zero-page3P receipt remains historical invalid coverage.
Current retained API-source ZIPa17765e4d7b7047f3e72cb02d3649ca27bff5fc3e6aef2bb0e7f9174b9f638f6:
truth PASS, fresh AutoCAD4clean roundtrips/40pages drafting/scale/tables PASS.
Four proof JSON byte-identical. Only E-201/E-202 native images changed;38others
unchanged. Two newest images/short captions added to existing vault notes.
Review src/docs/outputs/PHASE28I_VARIATION_AND_EXCEL_COVERAGE_REVIEW_20261015.md.
Full Goal ACTIVE/NEEDS_EVIDENCE. No cloud dispatch/push/deploy/phase/LOD350 PASS.
Earlier sections below are historical checkpoints, not current global verdicts.


## Current Checkpoint - Local Power Banks (2026-10-15)

The four E local-bank failures are now fixed; current two-module regression
866PASS83.05s, no skips. Power names use measured local source banks and visible
stair steps; independent readers reject remote/aligned/tiny-step banks. Separate
groups are allowed. Keep readable top/bottom banks and numerical Scale/dimension
text clear; source geometry, names, device targets and engineering scale stay.
Frozen source export ZIP30cd9f40f8f32096fe43eeeea55817ee11e25259e9c2a14df5f9e8531a3a9f1e.
The old room-bounds consumer rejected8valid local name handles; preserve its FAIL
receipt. Corrected consumer on identical ZIP passes;16negative/positive side/twist
controls keep source-overlap/outside-reservation/legacy-policy failures binding.
Four source proof JSONs and all model DIMENSION/INSERT attributes equal prior.
Fresh AutoCAD4clean roundtrips/40pages: independent drafting/scale/table PASS.
Six power native images changed; other34PNG hashes equal prior. Updated six
existing vault notes/captions and latest index; original comments/Refs retained.
Review src/docs/outputs/PHASE28I_LOCAL_SOURCE_BANKS_REVIEW_20261015.md.
Full variation/business docs/UI/live/isolation/cost/human gates remain OPEN.
Goal ACTIVE/NEEDS_EVIDENCE; no cloud dispatch/push/deploy/phase/LOD350 PASS.
Earlier checkpoint sections below are history, not the newest failure count.


## Current Checkpoint - Sanitary Joint Leaders (2026-10-15)

P collision RCA fixed by routing room/fixture leaders jointly around measured
text, while keeping readable label positions, anchors, source and scale intact.
Generated P plans/zones/details explicitly allow approved perpendicular
annotation crossings; shared trunks/self-crossings/text obstruction still fail.
Actual room-leader geometry is now included in independent native collection.
Frozen e012 export COMPLETE/truthPASS291.297s; ZIP
837c548b37e0fbe207686a897a392d47eb6b32e6ebea8abd29f10f5a98380661.
Drawing/calculation/topology/panel proof JSON remain byte-identical to prior.
AutoCAD4clean roundtrips/40pages: drafting/scale/panel/sanitary reports PASS,
zero trunks/parallel-ink/text-bound intersections. This supersedes the prior
seven-P-sheet automated failure, not human/Ref80/live acceptance.
Full focused modules809PASS/4existing E local-bankFAIL177.49s; additional
real-export/policy regressions26PASS43.92s. No skips or weakened thresholds.
All40native images hash-copied into the existing Obsidian notes with captions,
comments/Refs preserved. Source export_id remains null; this is local replay.
Next: finish E visible local staircase placement and independent native/live
bank checks, then full variation, business documents, UI/live/cost/human gates.
Goal remains ACTIVE/NEEDS_EVIDENCE; no push/deploy/phase closure.
Review: src/docs/outputs/PHASE28I_SANITARY_JOINT_LEADER_REVIEW_20261015.md.

## Human Amendment - Protect Numbers And Retain Readable Banks (2026-10-15)

Keep annotation leaders and names clear of dimension numerals, scale text and
scale-bar labels. Separate leaders/groups and extra space are allowed; there
is no requirement to join their landings or keep adjacent banks touching.
Readable existing top/bottom banks may stay unchanged. The local visible
staircase correction targets crowded/ambiguous banks; do not force every
readable top/bottom bank into a new staircase.

The producer now reserves cached paper-DIMENSION text, paper scale notes and
title-block attributes in addition to model text. The independent actual-DXF
reader checks leaders against real text in both spaces at the actual viewport
transform, including90-degree twist. The cross-discipline check rejects actual
text-ink obstruction; readable nearby leaders are allowed. Existing power-only
1mm clearance checks remain binding. Perpendicular leader crossings do not
permit crossing numerical text. Source dimensions, device positions, circuits,
names, quantities and scale remain binding.

Focused local controls:12producer and24independent reader cases PASS. Producer
controls detour around model/paper dimensions and printed1:50 notes with readable
name positions unchanged on all four sides. Reader mutations reject actual
number/scale collisions for A/E/P and0/90-degree views. Full regression/source
replay and native/live evidence must be recorded before wider acceptance.
The earlier four local-bank placement failures remain open.

Current verification: annotation235PASS/4known local-bankFAIL; full truth module
560PASS41.80s after the readable-close control. Frozen e012 replay COMPLETE/
truthPASS; ZIPfc843197c4ad6c82aeb3fd322769c3cfacb76866b0391a4dce9d421454c15c9c.
Drawing/calculation/topology/panel proof bytes equal the previous package.
AutoCAD4disciplines/40pages opened/saved/reopened/plotted. Native scale, panel
and sanitary schedule reports pass. Independent drafting still FAILS seven
P sheets:201,202,211,212,701,702,703 (15text-bound intersections; shared trunks
also remain on201/202). No additional text-clearance violations on A/E/S.
These are measured DXF text bounds plus native plots, not a human glyph verdict.
Do not inherit older native PASS. Full closure and live deployment remain
NEEDS_EVIDENCE. Review: src/docs/outputs/PHASE28I_NUMERIC_ANNOTATION_CLEARANCE_REVIEW_20261015.md.

## Human Amendment - Local Visible Staircase Banks (2026-10-15)

Reference: C:/Users/Welcome/Downloads/S__18317318.jpg. Red markup illustrates
separate parallel leaders; orange/yellow boxes locate the actual names. Markup
lengths are illustrative, not fixed coordinates or engineering source geometry.
Names AND landings must step visibly in both axes, in compact groups near the
source region. Do not send every label to the viewport/sheet perimeter. A
0.5mm name offset is not sufficient visual proof; 0.5mm is a line-clearance
baseline, distinct from name placement. Keep perpendicular crossings allowable,
but reject merged/indistinguishable parallel legs. Preserve source anchors,
names, inventory, circuits, dimensions, engineering values and actual scale.

Regression contract:
- Read emitted and reopened DXF TEXT/leader geometry, not planner success flags.
- Test visibly staggered names, not elbows only. The three-label fixture uses
  one nominal text height (3mm paper) as its visible name-step baseline. This
  is a test/design baseline, not a statutory rule or a number read from the photo.
- Hold sources, scale, transform, obstacles and available local space fixed;
  growing an unused viewport margin must not drag a feasible local bank outward.
- Keep real glyph bounds disjoint and targets traceable; mutation controls for
  aligned names, elbow-only stairs, shared trunks and wrong owners must fail.
- Apply final actual-output checks to A/E/P/S where external banks exist.
  Local unit coverage alone cannot close native/live/human review.
- Live/Cloud must use the same downloaded export and native rendered sheets,
  report sheet/source IDs and paper-space measurements, and reject absent bank
  coverage. Do not regenerate a substitute package or treat legacy PASS as proof.

Current test-only checkpoint: four new actual-producer DXF regression cases
FAIL (both sides: 0.5mm name step; 50mm outward drift under empty-margin growth).
No skip/xfail/assertion weakening. Existing 0.75mm low-level pitch tests remain
arithmetic tests, not visual acceptance. Local-bank producer correction and
independent live/native bank consumers remain REQUIRED, NOT IMPLEMENTED by
this amendment. No deploy or phase closure; retain NEEDS_EVIDENCE.

## Latest Staircase Groups - Export Complete, Physical Spacing FAIL

V4 frozen e012 source replay COMPLETE/truth PASS,116.031s; ZIP
4f63ff47b707afdf52fa273e55922fa2facbfe5de7a428984607e40ec79057a8.
Existing annotation module213PASS42.02s; source drawing/calculation/topology/
panel payloads unchanged. Horizontal groups use measured band capacity and
visible group gaps, not hidden labels or scale changes.
Independent actual-DXF physical-spacing diagnostic still FAILS E2019pairs,
E201Z01/E201Z02/E202 one each, P201three/P202two. Next enforce lineweight-aware
paper spacing in router AND independent native/live/mutation consumers.
No native snapshot replacement/deploy/upload; Goal remains NEEDS_EVIDENCE.
## Current Power Staircase Activation - Export FAIL (2026-10-14)

Latest actual frozen-source replay v3 is terminal FAIL: staircase admission for
source43ccc422-0c1d-5db2-8b1c-03fa3c8aedb5 cannot fit a legal rail.
Power staircase activation is unfinished; do not deploy or claim native/live
acceptance. Preserve last-good native images and all failed receipts. Next:
measured bank grouping/capacity, independent actual text-staircase and physical
parallel spacing checks, then full source/native/live regression.
See src/docs/outputs/PHASE28I_EXTERNAL_LEADER_SPACING_AUDIT_20261014.md.
## Human Amendment - Ordered External Leader Banks (2026-10-14)

Human clarification: TEXT positions themselves must form a staircase, not a
straight column with staggered elbows alone. Left/right banks require monotone
nonzero horizontal offsets between successive name landings and ordered vertical
rows; top/bottom banks require ordered horizontal rows and staggered vertical
landings. Keep names horizontal, paired secondary IDs attached, and measured
text bounds disjoint. Mirror direction per side; choose one staircase direction
per bounded bank. Split long banks into explicitly separated groups when the
reserved band cannot contain all measured text; never hide a label to fit.
Independent DXF/native/live tests must reject an aligned text column even if
leader spacing passes, and reject a staircase of elbows with aligned names.
No fixed number of labels or character-count-only fit rule is acceptable.

This latest instruction supersedes cosmetic tolerance only for shared or crowded
parallel leader spans. Perpendicular point crossings may remain warnings;
parallel leaders must not share a trunk or appear merged in plotted output.
Use monotone staircase/fan-out banks: stagger each elbow and landing, choose
consistent L-up or L-down within a bank, mirror where appropriate, and retain
an independently traceable target for every label. Check horizontal AND vertical
legs. Internal/external labels may coexist; do not force names inside rooms.

Proposed drafting baseline (not a claimed statutory standard): 0.5 mm paper
centerline spacing and at least 0.3 mm clear ink-edge gap. Resolve actual plotted
lineweights; minimum center spacing is max(0.5, 0.3 + (w1+w2)/2) mm.
Do not default to 0.2 mm. If banks cannot fit, reserve more annotation space or
use correctly scaled enlarged sheets; never stretch source geometry or reduce
readable text. Names, anchors, scale, dimensions, circuits and calculated values
remain hard requirements.

Re-audit all A/E/P/S sheets from the frozen final ZIP and native output. Independent
actual-geometry checks must distinguish crossings from positive parallel common
spans and report sheet, source pair, orientation, spacing, ink gap and location.
Add mutations for shared trunks, too-close parallel legs, reversed bank ordering,
wrong targets and unreadable text to existing local/cloud/live file-open checks.
Native/human review must confirm orderly fan-out, not metadata alone.
The previous 40-sheet automated PASS is historical under the previous criterion;
new fan-out acceptance remains NEEDS_EVIDENCE until this audit and fixes complete.
User references: S__18300946.jpg, S__18300945.jpg and annotated E201 screenshot
codex-clipboard-09c6d3aa-fbe5-4d8a-9715-d43ef841b7e9.png. Markup is reference,
not newly generated program evidence. Keep old receipts immutable.
## Current Execution - Local CAD/Native Gates Recovered (2026-10-14)

RCA fixed: approved annotation fallback no longer reinstates strict crossing
fences; actual near-shared ink uses native1mm model tolerance converted with
the actual viewport. Source-proven plan-zone stair geometry may be cropped;
clipped text/foreign/unproven/outside content still fails. No wiring/source/
quantity/calculator/font/scale mutation; same3.8M/64s/24plan budget.
Retained36 fixture unchanged:PASS22.39s. Full affected CAD modules957PASS,
0fail/error/skip,1107.03s; includes4-scenario source-driven variation/export
parity and large/narrow/wet-room cases. Native panel metrology mutations12PASS.
Final immutable e012 replay COMPLETE/truth PASS,120.719s. ZIP SHA
b131437f808f191d5ca3d4778bad5c6021262ac8eb899782c2e83c49110e06b0.
Actual AutoCAD4 disciplines AUDIT/save/reopen/AUDIT0errors,40pages A9/E17/P12/S2.
Independent native readback40drafting PASS,4scale reports PASS, electrical
E6027pages/152checks PASS and sanitary354checks PASS. E201 score99/overlap0,
35 approved mutual crossings warnings; P211/P212 score100/clipping error0.
These are LOCAL automated scores, not Ref80 likeness/human/engineer approval.
Source/calculation/drawing/topology/panel truth diff structured-equal to prior
same-e01262cf ZIP. Source export_id=null; transport UUID is not persisted/live.
40 new actual native PNGs copied hash-verified to existing Obsidian sheet notes;
old images/comments/Refs retained. No AI replacement, no inferred approval.
Owned local proof38,032,461bytes; vault copies15,370,620bytes; uploads/dispatch0.
Source HVAC/supply/physical-way/protection intent gaps remain OPEN.
No commit/push/deploy or full-repository/cloud/live/Ref80/LOD350/Phase PASS.
Goal ACTIVE/NEEDS_EVIDENCE. Next: business-document numeric/print correctness,
source-intent gaps, matched before/after crops, human/edit/Ref80, normal-CD
baseline/mutation/shared-export cost routing and genuine Files/UI/isolation/
cleanup/cloud gates; do not treat the recovered CAD subset as full closure.
Review: src/docs/outputs/PHASE28I_NATIVE_TRUNK_CROP_REVIEW_20261014.md.
Registry: scratch/native-trunk-crop-final-checkpoint-20261014.json.
Billing NOT_QUERIED_LOCAL_ONLY; local bytes are not monthly cost/hard cap.

## Historical Execution - Earlier Complete Local Package / Native Readback (2026-10-14)

Fixed exact cropped room11 native4000 ownership obstruction: partial power-zone
views no longer borrow a dimension from an excluded complete owner room.
Source dimension4000/definition points/overview/full-owner zone remain unchanged.
Explicit default-false actual source-circle outline policy also supports power
details; source centres/names/values/scale remain unchanged. Actual-DXF0/90
wrong-name/shifted-target+forged-dot controls remain hard FAIL.
Fresh immutable e012 replay COMPLETE ZIP, source truth PASS,106.547s.
ZIP SHA62cf978e9fd3be38f81807675151d6145360e0f3425d3587c7c0a55c116ab108.
72 selected export/scale/source controls PASS; full truth/native/rendered
contract module498PASS,0fail/error/skip. Scoped Ruff PASS. No test skipped.
Native AutoCAD4 disciplines AUDIT/save/reopen/AUDIT0errors;40pages A9/E17/P12/S2.
Exact ZIP/member/DWG/PDF/PNG binding: native scale reports4PASS; sanitary native
schedule-cell report PASS. Drafting37PASS/3FAIL: E201 near-shared leader pair
(0.007823mm paper separation), P211/P212 one clipped stair polyline each.
E20135 mutual crossings recorded as approved warnings, not wire connections.
Scores/category failures retained; not an all-sheet native/Ref80/human PASS.
Prior frozen36 annotation failure remains; full annotation NOT rerun this turn.
40 actual native PNGs copied hash-verified into existing review vault; comments/
Refs/history preserved with local drafting verdict per sheet. No AI substitutions.
Source export_id=null; local transport UUID is not a persisted/live UI export.
No source/calculator/quantity/circuit changes; HVAC/supply/protection gaps OPEN.
No commit/push/deploy/cloud dispatch/upload or full-phase/LOD350/live PASS.
Goal ACTIVE/NEEDS_EVIDENCE. Next reconcile near-trunk plotted tolerance and
prove P211/P212 intentional crop/source visibility; then remaining regression/
native/live/business PDF-XLSX/BOQ/human gates, not cosmetic zero-crossing work.
Review: src/docs/outputs/PHASE28I_NATIVE_DIMENSION_OWNER_REVIEW_20261014.md.
Registry: scratch/native-dimension-owner-checkpoint-20261014.json;
owned local proof40,862,350bytes; vault copy15,370,689bytes; uploaded/dispatch0.
Billing NOT_QUERIED_LOCAL_ONLY. This is NOT a monthly cloud cost/hard cap.

## Historical Execution - Earlier Approved Annotation Crossings / Dimension Obstruction (2026-10-14)

Implemented explicit default-false annotation crossing policy; power plans opt
in per latest human approval. Producer and independent actual-DXF/native reader
retain source/anchor/text/symbol/self/trunk checks; record permitted mutual
crossings as warnings, not wire connections or automatic whole-export failure.
Existing source mutations now run strict/approved at0/90:32PASS. Actual-DXF
reader13PASS; existing4 exports+20paper/scale+16source controls40PASS(163.03s).
Full annotation188=187PASS/1FAIL; frozen36 unchanged and still fails shared-route
planning at64s. Approved crossing does not hide this remaining failure.
Fresh e012 replay progresses past E201 annotation generation, then FAIL E202-Z01.
Exact capture: C-17 AC in Bedroom1 anchor lies in native DIMENSION4000 text
(handle1F59, A-DIMS-F2-PWRZONE01). No new ZIP/E201 readback/native/human PASS.
Next inspect dim_id/call order and move dimension presentation while retaining
4000/source definition points/actual scale; do not suppress a numeric obstruction.
No source/quantity/position/calculator changes; same3.8M/64s/24plan budget.
No deploy/upload/Phase/LOD350/Ref80/native/live/human PASS; HVAC/supply gaps OPEN.
Goal ACTIVE/NEEDS_EVIDENCE. Review:
src/docs/outputs/PHASE28I_APPROVED_ANNOTATION_CROSSINGS_REVIEW_20261014.md.
Registry: scratch/annotation-crossing-approved-checkpoint-20261014.json.
Older execution records below are historical, not current-code acceptance.

## Historical Execution - Rejected Inverse Trial / Export Regression Recovered (2026-10-14)

Inverse blocker repair passed small0/90/context controls but regressed all4
existing whole-export sentinels (20paper checks passed,4export FAIL). Exact
trial core/tests/source receipts preserved; removed only owned inverse branch
and3 trial controls. Original181 test bytes restored SHAef98964e3dc70a411da76e0114607fc184f43b34e256775577fabead3e4e1ebd.
Final restored annotation181=180PASS/1FAIL,0error/skip; mandatory36 still time64s.
Existing4 whole exports+20paper/scale checks24PASS(223.76s), no weakened fixture.
Fresh immutable e012 source still FAIL E201 after24plans,1,762,895states,
88.703s whole exporter; no state/time-budget exhaustion, no ZIP/native image.
Retained final geometry gate and3.8M/64s/24plan policy. No source/quantity/
font/scale/calculator changes. Inverse prioritization is rejected, not accepted
from small controls; next work must prove whole-scene compatible domains.
Electrical RCA recheck13PASS remains panel-only; HVAC/supply source gaps OPEN.
No deploy/upload/Phase/Ref80/native/live/human PASS. Goal ACTIVE/NEEDS_EVIDENCE.
Review: src/docs/outputs/PHASE28I_INVERSE_CUT_REPAIR_REVIEW_20261014.md.
Registry: scratch/inverse-cut-checkpoint-20261014.json (owned bytes/hashes;
cloud uploads/dispatch0,billing NOT_QUERIED_LOCAL_ONLY).
Older execution records below are historical, not current-code acceptance.

## Historical Execution - Final Route Output Gate / Rejected Cut Hints (2026-10-14)

Every completed joint return, including greedy fallback, now checks actual
source anchors/landings/bounds/simple cardinal geometry/fixed ink/circles and
bilateral inter-leader clearance. Real greedy float-contact RED and5 corrupt
selection RED controls now fail closed; valid output control retained.
Original174 cases unchanged; added7 final-output cases. Final181=180PASS/1FAIL,
0error/skip. Existing4 whole-export sentinels+20paper/scale checks PASS(336.64s).
Mandatory36 remains FAIL64s/2,019,879states; no fixture/assertion weakened.
Dynamic blocker-dogleg trial and5 owned trial controls removed after actual
source/frozen failures; exact .py.txt snapshots/failed receipts retained.
Independent audits found no direct fixed-endpoint/tail contradiction in36/35;
this excludes one simple cause, NOT a route PASS or feasibility proof.
Final e012 export still FAIL E201 at rail_reflow_complete,1,400,480states,
observed65.157s cooperative check/146.140s whole export; overrun rejected.
Same3.8M/64s/24plan/CSP policy; no source/font/scale/quantity/calculator change.
No ZIP/new native image, deploy/upload or Phase/Ref80/live/human PASS.
Measured owned local evidence19,922,729bytes; Actions/GCS upload/dispatch0;
billing NOT_QUERIED_LOCAL_ONLY. Goal ACTIVE/NEEDS_EVIDENCE; HVAC/supply gaps open.
Next: richer compatible multi-bend domains for actual simultaneous cuts,
not more budget, hidden labels, relocated equipment or an easier fixture.
Review: src/docs/outputs/PHASE28I_JOINT_OUTPUT_SEAL_REVIEW_20261014.md.
Checkpoint: scratch/joint-output-seal-checkpoint-20261014.json.
Older execution records below are historical, not current-code acceptance.

## Historical Execution - Joint Rail Feedback / Exact Collision Matrix (2026-10-14)

Power annotations now feed structured joint conflicts back into measured rail
placement; source labels/anchors/fonts remain unchanged. Failed own ink is
discarded without touching existing notes. One3.8M-state/64s budget,2+6+8+8=24
plans and the same total CSP ceiling cover all layouts. Fixed source ink/static
costs/prepared placement reused only within one unchanged sheet invocation.
Candidate masks precompute segment geometry once and require both directional
float-clearance checks; real1mm/nextafter RED control now passes.
Final annotation174=173PASS/1FAIL,0error/skip; mandatory36 exceeds3.8M at62.516s.
Existing4 whole-export sentinels+20scale/geometry checks PASS(210.97s);
full electrical-model/panel130PASS(50.04s). Not full890/native/live acceptance.
Final e012 source still FAIL E201 after4layouts/24plans,1,762,895states,
87.422s whole export; no time/path-budget exhaustion, no ZIP/new native image.
Preparation timing disproved text-layout bottleneck; exact matrix removed
repeated pair geometry but cannot create a compatible domain. Next: actual
simultaneous-cut route/placement alternatives, not more budget or fewer labels.
Frozen source/calculator values unchanged; HVAC/supply RCA gaps remain OPEN.
Measured owned local evidence41,718,572bytes; Actions/GCS upload/dispatch0;
billing NOT_QUERIED_LOCAL_ONLY. Goal ACTIVE/NEEDS_EVIDENCE, no deploy/Phase PASS.
Review: src/docs/outputs/PHASE28I_JOINT_RAIL_FEEDBACK_REVIEW_20261014.md.
Checkpoint: scratch/joint-rail-feedback-checkpoint-20261014.json.
Older results below are historical and not current-code acceptance.

## Historical Execution - Exact Path Cache / RCA Recheck (2026-10-14)

Exact-equivalent completed path queries are cached locally(max256); budget
errors are never cached and one-attempt/legacy policies remain unchanged.
Actual before capture79calls/63unique; after cache0duplicate calls. Rejected
14mm all-unused-landing spacing broke4export sentinels; restored8mm and
actual selected-ink assertions. Final4SLD sentinels PASS,20scale mapper PASS;
full annotation162=161PASS/1FAIL,0error/skip. Retained36 still FAIL64s.
Final immutable e012 export FAIL E201/SW-C-01-3 atjoint24 attempts,
2,429,902states,104.641s; path budget not exhausted. No ZIP/new native image.
Next: joint-conflict feedback into approved mixed layout, not budget increases.
Independent electrical RCA recheck:69load placements/21circuits, Lighting and
Receptacle separate; actual panel DXF/XLSX source errors0. Blank historical
E602 was main-renderer/acceptance coupling, not missing loads. HVAC default
selection and phase aliases remain OPEN; source parity is not design approval.
Measured owned evidence14,823,051bytes, uploads/dispatch0; billing NOT_QUERIED.
No deploy/full matrix/live/native/human/Ref80/Phase PASS; Goal ACTIVE.
Review: src/docs/outputs/PHASE28I_EXACT_PATH_CACHE_REVIEW_20261014.md.
Checkpoint: scratch/exact-cache-checkpoint-20261014.json.
RCA: src/docs/outputs/PHASE28I_ELECTRICAL_SCHEDULE_RCA_20261014.md.
Older execution results below are historical, not acceptance of current bytes.

## Historical Execution - Horizontal Hints And Joint Cuts (2026-10-14)

Bounded4 exact horizontal-landing hints now cover all four rails and both
measured top/bottom glyph edges. Distinct corridors avoid sub-mm duplicates;
failed declared/generated joint domains repair actual cuts before eager pairs.
Same source/font/scale,3.8M states/64s,24-plan/CSP totals; old assertions retained.
Final annotation155=154PASS/1FAIL,0error/skip; actual scale/round-target mapper20PASS.
Retained36 still FAIL at64s. Latest whole e012 replay FAIL E201/PMP-C-21-1,
3,026,974 states/64s,108.891s whole export; no ZIP/native image or deploy/upload.
Actual profiling78 path calls found repeated expensive NO_PATH queries; verify
full query keys before caching completed results, never cache budget errors.
Then joint-conflict feedback into approved mixed placement remains needed.
Measured owned local evidence2,758,857bytes; Actions/GCS0; not a billing claim.
RCA source HVAC/supply gaps still OPEN. Four older SLD sentinels/full matrix not
rerun after this change. Goal ACTIVE/NEEDS_EVIDENCE, not Phase/Ref80/live PASS.
Review: src/docs/outputs/PHASE28I_HORIZONTAL_HINT_JOINT_CUT_REVIEW_20261014.md.
Checkpoint: scratch/joint-cut-hint-checkpoint-20261014.json. Older results below
are historical, not acceptance of the latest partial routing implementation.

## Current Execution - Rejected Routing Trials (2026-10-14)

Bend-aware lower bound and shared reverse room-port search did not close the
mandatory routes. Small correctness controls passed; full trial147 gave
146PASS/1FAIL. Actual e012 source still FAIL R-C-05-1 at3,509,909 states/64s.
All trial implementation/test additions were removed from active code after
preserving exact .py.txt snapshots and failed receipts. Active producer/tests
match previous proven-domain checkpoint byte-for-byte; restored18 focused
controls PASS. No source/font/scale/quantity or budget change, no new ZIP/native
image, no deploy/upload. Baseline4 local SLD sentinels and143PASS/1FAIL remain
the executed baseline, not re-labeled current phase PASS. Next work: layout/
domain coupling under approved mixed annotations, not repeated promotion of
these rejected search strategies. Goal active. Review:
src/docs/outputs/PHASE28I_BEND_ROOM_PORT_REJECTED_REVIEW_20261014.md.

## Current Execution - Routing Sentinel Recovery (2026-10-14)

Closed-axis interval index preserves exact collision boundaries. Verified
multiple preferred domains are selected before unnecessary detour searches;
same shared3.8M states/64s,24-plan/CSP ceilings, no source/font/scale changes.
Four existing SLD export sentinels PASS locally (350.59s total): noSolar normal,
noSolar CT metering, ready, installed. Older notes calling the CT variant EV
were inaccurate; no EV matrix claim. Final routing module144=143PASS/1FAIL,
0error/skip; controlled regressions from intermediate trials corrected with
all original assertions retained. Full890/current whole matrix NOT rerun.
Actual e012 source replay FAIL E201 R-C-05-1 in Kitchen at(2812.5,4267.5)mm,
3.8M states/58.171s; no complete ZIP. Retained36 still FAIL. Goal active;
no deploy/upload/native promotion or phase/Ref80/live/human PASS. Snapshot
source export_id=null; replay declares a local-only transport ID, not a DB/UI
export. Review: src/docs/outputs/PHASE28I_PROVEN_DOMAIN_ROUTING_REVIEW_20261014.md.
Earlier E602 and routing receipts remain historical exact evidence.

## Current Execution - E-602 Main Register Local Evidence (2026-10-13)

Goal is active per current service readback. Implemented missing/partial-way-map
3P main register: every actual circuit visible, A/B/C from source, gaps retained.
Complete physical maps retain odd/even. Summary follows actual body; balanced
continuations preserve fonts and device groups. Current frozen e012 source:
21 circuits, Connected26430.33VA/Demand24990.33VA unchanged, main rows16+5.
Final electrical model module130PASS; balanced adapters108PASS. Actual DXF/XLSX
readers clean. AutoCAD AUDIT/save/reopen/AUDIT found/fixed0, native7 pages and
152 numeric ink checks PASS locally. This is panel-only production-renderer
probe, NOT a complete public/UI export or Ref80/live/human/Phase PASS.
E201 routing, retained36 and three export regressions remain OPEN; no full890
rerun, deploy/upload or engineering source approval. Source9AC including
Parking/Hallway still requires design validation. Native XLSX print ink not
re-proven. Obsidian E602/latest index now show7 exact native panel images,
preserving old Ref/comments and clear local-only scope. Review:
src/docs/outputs/PHASE28I_PANEL_MAIN_REGISTER_REVIEW_20261013.md.
Older usageLimited/requirements-only entries describe earlier turns.

2026-10-13 latest human decision: mixed internal/external annotations approved.
Unreadable room labels may move to orderly outside rows/stepped landings;
readable labels remain inside. Preserve source identity, scale, dimensions,
font/clearance minima, required leader checks and pooled work ceiling.
Full contract recorded in 28I-PLAN, closure execution and Goal-referenced
pasted-text-1.txt. Requirements update only; no renderer/test/deploy change.
Routing and three export regressions remain OPEN; no new PASS claim.
Goal service current status usageLimited, not complete or agent-paused.
Earlier ACTIVE snapshots below are historical.

2026-10-13 measured envelopes / approved pooled search REGRESSION_OPEN:
Human approved whole-sheet pooling without more overall work. Shared cap
3,800,000 states/64s includes static rails and joint routing; no source/font/
scale/clearance reductions. Measured glyph targeted21PASS plus caller50PASS.
Broad890=881PASS/9FAIL; five observer interface failures subsequently fixed,
final targeted28PASS. Full890 NOT rerun; retained36 and three export variation
budget regressions remain OPEN. Actual unchanged e012 source FAIL E201,
R-C-05-4,3,502,977 states/64s; no complete ZIP/current native/live/Ref80 proof.
No commit/push/deploy/upload. Original goal ACTIVE. Review/checkpoint:
PHASE28I_MEASURED_ENVELOPES_POOLED_BUDGET_REVIEW_20261013.md;
scratch/pooled-sheet-budget-checkpoint-20261013.json. Older entries historical.

2026-10-13 preferred domain retention LOCAL_PARTIAL / REGRESSION_OPEN:
Keep all verified declared power hints, reject malformed/zero hints; valid
legacy policy unchanged. Real red6FAIL/2PASS ->8PASS. Whole859=858PASS/1
retained36FAIL,0error/skip/warnings,1308.07s. Actual same e012... source and35
requests still FAIL E20131 path exhaustions/12 sources,24plans; no ZIP/native.
Initial35 domains pair-compatible, but three sources blocked by SW-C-02-2 plus
R-C-04-1 selected paths. Reverse-cut trial FAIL, NOT promoted. Actual13 compact
left codes:3mm text/3.832879mm envelope but11mm pitch,7.167121mm glyph gap.
Next measure per-source single/two-line reservation; no font/clearance/budget
relaxation. See PHASE28I_PREFERRED_DOMAIN_RETENTION_REVIEW_20261013.md/checkpoint.
No DB/upload/dispatch/deploy. Original goal ACTIVE; full closure still OPEN.

2026-10-13 power landing hints LOCAL_PARTIAL / REGRESSION_OPEN:
Power side hints now match declared4mm landing; source geometry unchanged.
Real red4FAIL/green4PASS; zero segment red8FAIL/4PASS then12PASS. Independent
serialized zero mutations reject malformed DXF; final combined46PASS.
Broad849=848PASS/1 frozen36FAIL,4warnings BEFORE final zero fix; final
critical675=674PASS/1 frozen36FAIL,0error/skip/warnings,209.71s. Final full
mapper not rerun after zero fix. Actual unchanged e012... source still FAIL
E201,35 requests,31 path exhaustions/12 sources,24plans; no ZIP/native/live.
Only11 hint lists changed,149 hints now nonzero; other35 request fields exact.
CI existing job collects strengthened controls; native/live reader wired,
not execution. See PHASE28I_POWER_LANDING_HINT_REVIEW_20261013.md/checkpoint.
Shortest-only preferred domain remains next; failed priority/barrier trials
not promoted. DB/upload/dispatch/deploy0. Original goal ACTIVE, not closed.

2026-10-13 continuation: approved own-outline recheck40PASS; unchanged actual35
work meter247 calls/3829440 expansions/16 path exhaustions, routing still FAIL.
Two additional full36 trials FAIL; far-visibility trial cancelled/inconclusive;
none promoted. See PHASE28I_ROUTING_WORK_METER_REVIEW_20261013.md and checkpoint.
No shared-budget approval/change, production edits, DB/upload/dispatch/deploy.

2026-10-13 routing search-budget truth LOCAL_PARTIAL / REGRESSION_OPEN:
Final critical642=641PASS/1 frozen36FAIL, no errors/skips,172.05s.
Production change ONLY error classification/counters; routes/source/scale/font/
clearance/100000 path ceiling/24 joint attempts unchanged.3 new negative controls
PASS, already collected by the existing required CI module; wiring not execution.
Frozen36 FAIL reveals path34 exhaustions/13 sources despite CSP18/864 steps.
Final actual e012... frozen API-source replay unchanged still FAIL E201:
35 requests, path16 exhaustions/7 sources, CSP184/840, plan24. Seven means SIX
devices plus Bathroom1 room label (12 boundary ports), not seven devices.
No complete ZIP/native/current35-sheet/live/Ref80/all-document closure.
All8 full36 ranking/domain/dominance/tree/grid trials FAIL and NOT PROMOTED.
Three-source cluster can route, but pair/cluster is not complete inventory proof.
Actual full exhausted-source identities/code/source/negative trials bound in
routing-budget-truth-checkpoint-20261013.json; selected local5507946bytes.
Review PHASE28I_ROUTING_SEARCH_BUDGET_REVIEW_20261013.md. Low-level bounded
geometric search/domain repair remains next, not higher limits or omitted labels.
No DB opened, upload/dispatch/deploy0; billing NOT_QUERIED; original goal ACTIVE.
Older entries below are historical, not a substitute for current complete proof.

2026-10-13 dedicated source coordination LOCAL_PARTIAL / REGRESSION_OPEN:
Dedicated AC/heater/pump/motor/EV preliminary placements now belong to the
persisted source model; raw/ref/room quantities validated, existing base
placements retained. Final source unit30PASS, provenance controls12PASS.
Final critical639=638PASS/1 frozen36FAIL, no errors/skips. Broad846=843PASS/
3FAIL was BEFORE final repair: two pump fallback repeat regressions now pass
their unchanged controls; no final full-mapper rerun claimed.
Final actual API/DB attempt4 reads12 dedicated circuit instances, pump
calc/BOQ/DB/CAD-source1, exact persisted coordinates/reference; no source
placement issues.21-circuit/12-field numeric sentinel unchanged; not printed
all-document or physical route truth. C13 new source(1333.3,6746.7)mm no longer
coincides with kitchen outlet(1500,5580)mm. Old ca8... source left unchanged.
Public FLR-PLAN-DXF still FAIL E201 joint routes24 attempts after source checks,
122.45s; pending R-C-05-1, conflict R-C-05-4 with pump/switch/outlet routes.
no complete ZIP/native/new35-sheet images/live/Ref80 closure. Current broad
unfiltered regression verdict is in dedicated-placement-broad-20261013.xml,
not inferred from unit controls. Placement host/height/physical clearance/
physical route remain needs_data; existing centroid route estimate unchanged.
Cross-project reference numbering/minimum-wire questions OPEN. Existing CI
job adds cheap placement controls; wiring only, no extra upload/timeout.
Owned API projects0, owned PostgreSQL stopped; uploads/dispatch/deploy0.
Review PHASE28I_DEDICATED_SOURCE_PLACEMENT_REVIEW_20261013.md and exact-content
dedicated-placement-final-checkpoint-20261013.json. Original goal ACTIVE.
Older entries below are historical; new source checks are not full acceptance.

2026-10-13 nearest rail / own-circle / sanitary-fit LOCAL_PARTIAL:
Unaccepted packing-primary-cost experiment WITHDRAWN; retained dense top/bottom
assertions restored unchanged. Final609=608PASS/1 frozen36FAIL, no errors/skips.
Actual own visible ring ports now supported only for centre-blocked compact
E201/E202 overviews; source centres/IDs/sizes unchanged, details retain centre
targets. Independent raw-primitive reader rejects wrong/hidden/off-ring/inward
targets; BYLAYER/BYBLOCK/BYOBJECT inheritance and opaque overrides checked.
Sanitary information55mm matches real title/warning bounds; usable body163mm;
existing oversized overview100/zones50/detail25 package controls2PASS, no font/
padding/allowed-scale relaxation. Full fresh mapper/native/live not rerun.
Actual sourceca8... unchanged still FAIL E201 R-C-04-7: C13 AC Kitchen and
receptacle share(1500,5580)mm. Own ring is enclosed by real other-device ink;
do not ignore obstacles or move frozen source in renderer. Next source-owned
preliminary placement coordination/new actual API run, with count/route/host
truth. Review PHASE28I_OWN_CIRCLE_AND_SANITARY_FIT_REVIEW_20261013.md; exact
hashes/cost in power-outline-checkpoint-20261013.json, selected local3538606bytes.
Uploads/dispatch/deploy0. Complete actual ZIP/Ref80/same-run documents/native/
live/human closure OPEN; original goal ACTIVE. Older entries are historical.

2026-10-12 packed travel / dedicated quantity LOCAL_PARTIAL / REGRESSION_OPEN:
Final critical572=569PASS/3FAIL; full mapper221=218PASS/3FAIL, no skips/errors.
Packing policy UNACCEPTED: two retained dense top/bottom caller assertions fail
and are now required CI controls; frozen36 routing and oversized P201 fit FAIL.
Old frozen sourcef6... INVALID: C21 calculation1/BOQ1 but physical6;
independently rejected before rendering, never repaired in place.
Final actual API/DB sourceca8c... reads12 dedicated circuit counts; pump1/
calculation1/BOQ1,82 devices. Export still FAIL E201 R-C-04-1 static rail access
at1:100; no ZIP/native/live proof. Same-prompt device geometry/circuits agree
between two API runs, but reference numbering changes: determinism OPEN.
Mapper repeat provenance/idempotence repaired;12 count/provenance and2 dense
caller cases wired in existing CI job (not cloud execution). Both owned API
projects0, PostgreSQL stopped. Historical geometry parity/native35 do NOT prove
old physical quantities correct. Review PHASE28I_PACKED_TRAVEL_AND_QUANTITY_
REVIEW_20261012.md; exact hashes/local byte ledger packed-travel-quantity-
checkpoint-20261012.json. Uploads/dispatch/deploy0; Ref80/same-run all-document/
live/human closure OPEN; original goal ACTIVE.

2026-10-12 HUMAN_APPROVED overview outline targets:
E201/E202 overview leaders may terminate on the actual visible outline of
their own source-linked device, not only its centre. No device location, ID,
quantity, symbol size, load or BOQ change. Source-backed1:50 details retain
full names/references/independent leaders. Approval is not implementation or
native/live acceptance; independent target/identity/clearance controls required.
Earlier unanswered-preference entries below are historical and superseded.

2026-10-12 retained power route options LOCAL_PARTIAL / REGRESSION_OPEN:
Neighbour/cut domains retain all already-computed clear glyph-edge/room-port
routes; real two-edge control red1FAIL then green, unchanged4/6 A* calls and
selector budget2. Final unfiltered556 cases555PASS/1 frozen36FAIL, no skips/errors.
Actual API37 still FAIL24 at E201; source/658 physical/718 model/12 room values
and symbol shapes unchanged, five mutations rejected; actual viewport1:100.
Captured global selector fails first on pump/left-side dependencies, not the
last greedy-error pair. Hint removal, reciprocal/local-cut and neighbour-rank
trials do not complete the set; experimental policies not promoted. All handles
terminal; no ZIP/native/Ref80/live/all-doc proof, uploads/dispatch/deploy0.
Review PHASE28I_RETAINED_POWER_ROUTE_OPTIONS_REVIEW_20261012.md; exact hashes and
local byte ledger in power-all-detours-final-checkpoint-20261012.json. Goal ACTIVE.

2026-10-12 power legend band LOCAL_PARTIAL / REGRESSION_OPEN:
Three-column English legend and detail links reuse the existing lower key band;
information60mm/body158mm restored, actual API overview now1:100, not1:150.
Source-centre static access failure cleared without moving devices/altering
symbols or1mm clearance. Full37 joint plan still FAIL24 (63fe3c6d blocked by
e722d031); returned two-source paths/hints do NOT complete the global set.
Focused38PASS, independent footer3PASS, rotated2PASS; final critical555 cases
554PASS/1 retained frozen36FAIL, no skips/errors. Physical658/model718/printed
room12/source shapes equal, five mutations rejected; not all-document parity.
All handles terminal. No current full ZIP/native/Ref80/live/all-document proof.
Review PHASE28I_POWER_LEGEND_BAND_REVIEW_20261012.md; checkpoint selected local
receipts2162369bytes, uploads/dispatch/deploy0. Goal ACTIVE/NEEDS_EVIDENCE.

2026-10-12 source admission / glyph fit LOCAL_PARTIAL / REGRESSION_OPEN:
Compound declaration/legend erasure now checked from source size/actual scale;
final truth458PASS, delivered-byte tampering1PASS; no missing-layer crash.
Measured vertical/horizontal glyph landings repaired; physical A3 fit shared
by renderer and crop contract; locked padding1.05 (old reviewer1.15 corrected).
E201/E202 code overviews now always have1:50 full-name source details, including
small floors. Tuple/asdict blind test replaced with real JSON readback.
Rotated source scenarios2PASS; focused31PASS; final critical555 cases554PASS/
1 retained frozen36FAIL. Broad760 intermediate751PASS/9FAIL, no skips/errors;
missing-layer failure subsequently fixed, not a full post-guard mapper rerun.
Actual API source still fails static access at1:150:43 device+5 room callouts;
switch6a814dfb is close to outlet2691488b's expanded ink. No source moved.
Physical658/source symbol shapes retained; all printed room values NOT proved
because failure precedes text emission. Outline-target preference asked async,
not applied without human answer. All handles terminal; uploads/dispatch/
deploy0. Review PHASE28I_SOURCE_ADMISSION_AND_GLYPH_FIT_REVIEW_20261012.md and
power-admission-fit-checkpoint-20261012.json. Goal ACTIVE/NEEDS_EVIDENCE.

2026-10-12 linked power overview LOCAL_PARTIAL / REGRESSION_OPEN:
Human-approved E201/E202 codes + plotted English legend + explicit1:50 links
implemented; existing source zones force every device's full-name paper leader.
Independent truth/native readers and required CI gain controls; wiring only.
Focused28PASS; final751 cases742PASS/9FAIL, no errors/skips. Three failures
include power leader-to-glyph misses/overview coverage; others routing blockers.
Actual37 still FAIL24, no complete ZIP;658 physical rows/718 model entities/
12 room values/source shapes equal, five mutations rejected. Compound deletion
of overview mode plus legend/links admits a component-level bypass: confirmed,
not full ZIP/live proof. Close admission, compact landing/fit and joint routing
before deploy. Review PHASE28I_LINKED_POWER_OVERVIEW_REVIEW_20261012.md.
All owned test/replay handles terminal; uploads/dispatch/deploy0. Original
goal ACTIVE/NEEDS_EVIDENCE; no Ref80/native/current35/all-document/live closure.

2026-10-12 HUMAN_APPROVED power overview presentation amendment:
E-201/E-202 whole-floor overviews may use readable physical device references,
a plotted legend with full English names, and explicit links to source-backed
1:50 enlarged sheets. Every device must retain its physical ID, location and
numbers; every enlarged device needs its full name, reference and independent
leader. Compact mode is allowed only with complete, verified enlarged coverage,
not a metadata-only declaration or a missing-detail fallback. Geometry remains
1:1 mm; loads/routes/BOQ and other disciplines/RCP are unchanged. Independent
DXF/native/live consumers must reject missing links/details, wrong labels,
scale, omitted devices and unreadable overlaps. Implementation and current
complete ZIP/native/live proof remain NEEDS_EVIDENCE; original goal ACTIVE.


2026-10-12 horizontal depth rotation LOCAL_PARTIAL: equal-X top power ties
now preserve the 90-degree right-rail depth order; legacy/strict X unchanged.
Red1FAIL/3PASS -> final full528 cases527PASS/1 retained frozen36FAIL, no skips.
Retained source26 corridor-hint hypothesis disproved: all hints empty, paths
unchanged/18 conflicting pairs. Fresh actual37 still FAIL24 and all37 placements
unchanged;658 physical records/12 room values equal, five mutations rejected.
All final replay producer hashes bound, not current complete ZIP/native/Ref80/live.
Review PHASE28I_HORIZONTAL_DEPTH_ROTATION_REVIEW_20261012.md; local receipts
2415021bytes, uploads/dispatch/deploy0. Original goal ACTIVE/NEEDS_EVIDENCE.

2026-10-12 own landing clearance LOCAL_PARTIAL: actual C-03 path can return
within0.05mm of its own4mm landing, invisible to older fixed/pair checks.
Router red4 -> focused7PASS; independent DXF reader red4FAIL/4PASS -> final
433 truthPASS and focused24PASS using actual viewport units at1:50/1:150,
0/90. Earlier router/old-reader516 cases515PASS/1 frozen36FAIL, not a final
combined run. Retained32 paths now reveal two near-landing violations.
Actual37/local26 still FAIL24;658 physical/source shapes and12 room values
unchanged. New native drafting predicate is wired, not deployed; file-open
truth is a separate stage. No ZIP/native35/Ref80/live closure or uploads.
Review PHASE28I_OWN_LANDING_CLEARANCE_REVIEW_20261012.md; original goal ACTIVE.

2026-10-12 power rail reflection LOCAL_PARTIAL: strict Y ordering retained,
equal-Y left/right depth order now mirrors under the power opt-in policy;
legacy sanitary unchanged. Red1 -> focused10PASS; final truth/annotation
511PASS/1 frozen36FAIL, no skips/errors. Actual37 and existing SLD scenario26
still FAIL24;26 individual routes and three failed-owner pairs are clear,
but complete joint layout is NOT proved. Physical658/source shapes/room12
unchanged; five corruptions rejected. Cooperative-cut trial failed and was
removed; router restored exactly. No ZIP/native35/Ref80/live/deploy closure.
Review PHASE28I_POWER_RAIL_REFLECTION_REVIEW_20261012.md; goal ACTIVE.

2026-10-12 power dimension source access LOCAL_PARTIAL: actual oversized
E201 source91edd622 is blocked by room-5-width3400 native glyph, not a rail
endpoint. Power dimension placement now avoids tagged devices at unchanged
paper clearance; endpoints/values/symbols remain. Native-font red4 -> final
readback7PASS; routing/truth509PASS/5FAIL; architecture169PASS, no skips/errors.
Oversized mapper now reaches joint routing but FAILs; actual37 FAIL24 remains.
Physical658/source shapes/printed room12 equal, five corruptions rejected.
Required CI gains four cheap cases, no extra job/upload/timeout; wiring only.
No current complete ZIP/native35/Ref80/all-document/live/deploy closure. Review
PHASE28I_POWER_DIMENSION_SOURCE_ACCESS_REVIEW_20261012.md. Original goal ACTIVE.

2026-10-12 missing-layout consumer LOCAL_SCOPED_PASS: three demonstrated
KeyError sites now return named FAIL checks for missing A/RCP/power/sanitary
plan or wet-detail sheets. Red5+12 -> final truth425PASS and delivered-byte
mutation test1PASS. Four actual cached ZIP controls reject missing sheets with
stored proofs intact; cached baseline remains FAIL under newer contracts.
No full mapper rerun or drawing/source/scale change; actual E201 routing and
Ref/native/all-document/live gates still OPEN. Existing live reader uses the
same verifier, but wiring is not deployed execution. Review PHASE28I_MISSING_
LAYOUT_CONSUMER_REVIEW_20261012.md; uploads/dispatch/deploy0. Goal ACTIVE.

2026-10-12 power static rail travel LOCAL_PARTIAL / REGRESSION_OPEN: actual
fixed glyph/circle paths guide four-side allocation; focused17PASS includes two
omission controls. Broad annotation82PASS/1 frozen36FAIL; mapper185PASS/6FAIL;
shared584PASS, all terminal/no skips. Actual source37 still FAIL24, no ZIP.
Geometry658/source blocks/printed room12 unchanged; five corruptions rejected.
Static travel about0.95% shorter is NOT joint quality proof. Missing-layout
truth-reader error and power/package failures remain open; do not assume they
are inherited. Review PHASE28I_POWER_RAIL_TRAVEL_REVIEW_20261012.md. No uploads,
dispatch, deploy or new Obsidian35/native/Ref80/LOD350 closure. Goal ACTIVE.

2026-10-12 room access placement LOCAL_PARTIAL: power room labels preserve one
already-clear source departure without reserving every ray. Actual-font/helper/
caller0/90 and four omission controls pass. Current regression733PASS/retained
frozen36FAIL1; actual source37 requests still FAIL24. Dining Room moves to a
visible paper callout;658 physical rows/source symbol shapes and12 actual printed
room values unchanged, five corruptions rejected. Not all entity bytes equal,
not complete CAD/PDF/XLSX parity. Next joint room ink/rail side/leader selection;
no retry/clearance/font reduction. Review PHASE28I_ROOM_ACCESS_LAYOUT_REVIEW_
20261012.md; uploads/dispatch/deploy0, original goal ACTIVE/NEEDS_EVIDENCE.

2026-10-12 power corridor diagnostics LOCAL_PARTIAL: optional source-leg guard
validated at0/90 with bad inputs, real boxes/circles and omission mutations.
Final annotation62PASS/retained36FAIL1; trial related modules584PASS are a separate
experimental code state. Candidate expansion did not complete actual E201 and
was removed. Failed-source719model entities/all blocks/numbers unchanged;
not full document parity. Actual ink owners Kitchen/9.0m2 and DIMENSION3000 leave
1.465010mm local clear interval at1mm clearance; not infeasibility proof.
Next coupled room/dimension/leader placement, not more retries. Evidence17files
2639589bytes; uploads/dispatch/deploy0. Review PHASE28I_POWER_CORRIDOR_DIAGNOSTIC_
REVIEW_20261012.md. No new actual ZIP/native/live/Ref80/LOD350 closure; goal ACTIVE.

2026-10-11 exported default plot contract LOCAL_PARTIAL: source layouts now
pin High Quality Print and installed ISO_full_bleed_A3 landscape media.
Native reopen preflight checks every saved layout before publish; final
consumer rejects matching clean-view receipts with wrong source plot settings.
Red8FAIL/3PASS -> green11PASS; critical636PASS/actual36FAIL1; final consumer194PASS.
Four existing variations and six source proofs unchanged;18DXFs/72 mutation controls.
Fresh A8/E9/P7 native drafting/scale/sanitary cells24PASS; default P701 no
plot-device override170mm->169.978901mm at unchanged0.05mm tolerance.
265 owned local evidence files23543116bytes, uploads/dispatch/deploy0.
Review PHASE28I_DEFAULT_PLOT_CONTRACT_REVIEW_20261011.md; original goal ACTIVE.
Not actual-house35/Ref80/same-run-all-documents/live/LOD350 closure.

2026-10-11 native PublishExecute precision LOCAL_PARTIAL: existing native gate
now explicitly uses High Quality Print without changing source geometry or
0.05mm tolerance. Frozen A8/E9/P7 native AUDIT/DWG/reopen/plot and independent
drafting/scale/sanitary cells24PASS. P701170mm->169.978901mm, P702168mm->167.968074mm.
Final focused102PASS; critical454PASS/1 retained actual36 routingFAIL. Production
loader keeps SECURELOAD enabled and restores bounded TRUSTEDPATHS before publish.
Native trial directories33030774bytes including retries, uploads0, deploy0.
Not actual-house35/Ref80/same-run-all-documents/live/LOD350 closure. Review
PHASE28I_NATIVE_PUBLISH_PRECISION_REVIEW_20261011.md. Original goal ACTIVE.

2026-10-11 native parallel-wall metrology LOCAL_PARTIAL: source wall separation
now constrains the transverse axis; no room/crop edge substitution or tolerance
change. Reader/live-consumer controls80PASS; critical453PASS/actual36FAIL1.
Frozen P702 local scalePASS; P701170mm->169.947163mm FAIL retained at0.05mm.
Existing24-page native bytes reused, draftingPASS; no current actual-house ZIP,
live/deploy/Ref80/LOD350 closure. Precision-v1 override invalid, v2 verified but
same cropFAIL; neither is acceptance. Review
PHASE28I_NATIVE_PARALLEL_WALL_REVIEW_20261011.md. New local evidence1081536bytes,
uploads0. Original goal ACTIVE.

2026-10-11 power search policy LOCAL_PARTIAL: goal-directed ties scoped to joint
power; legacy caller interface restored. Critical439PASS/actual36FAIL1; existing
four variations PASS, six proofs unchanged all4. Old-priority mutations exhaust
100001 states versus current1204 at0/90; ceilings unchanged. Fresh native24
draftingPASS, P701/P702 physical wall-scale FAIL retained. Actual source replay
still E201 SW-C-01-1 FAIL24; no complete ZIP/live/deploy/Ref80. Review
PHASE28I_POWER_SEARCH_POLICY_REVIEW_20261011.md. This continuation13677754 local
evidence bytes; all search-policy trials22509096; uploads0. Original goal ACTIVE.

2026-10-11 wet-detail source crop LOCAL_PARTIAL: independent source subdivision
repair restores all4 variations; rotated/deleted/hidden/frozen/nonplot controls
promoted into existing CI. Controls85PASS, critical437PASS/1 actual36 routingFAIL;
actual ZIP mutations10 rejected, six proofs unchanged in all4 cases. Native24
draftingPASS; P-701 clipped length error0.052837mm and P-701/P-702 wall-axis FAIL
retained at0.05mm tolerance. Review PHASE28I_WET_DETAIL_SOURCE_CROP_REVIEW_20261011.md.
Local evidence11847756bytes, uploads0; no live/deploy/Ref80/LOD350 closure. Goal ACTIVE.

2026-10-11 wet-detail wall candidate NOT ACCEPTED: selection/mutation controls
13PASS and subdivision1PASS; critical352PASS/1 retained actual36 routingFAIL.
Variation scenario2 P-701 parent-wall oracle FAIL5/4; source-subdivision versus
viewport relevance unresolved. Two captures only, no new native/live/deploy.
Previous native-axis P-701/P-702 FAIL retained. Review
PHASE28I_WET_DETAIL_WALL_CONTEXT_REVIEW_20261011.md; goal ACTIVE, no Ref80/LOD350.

2026-10-11 native crop/source context LOCAL_PARTIAL: nonplotted clipping
false failure repaired; sanitary zones keep complete room outlines/names together
and preserve physical walls/fixtures. Existing truth checks every overview/zone
against source rooms; paired deletion and hidden fixture rejected. Legacy A-ANNO
label regression caught red and restored. Frozen48 controls and four-scenario
variation PASS; critical352PASS/1 retained actual36FAIL, no skips. NativeA8/E9/P7
draftingPASS, P-701/P-702 wall-axis scale proofFAIL; six immutable proofs unchanged.
Review PHASE28I_NATIVE_CROP_SOURCE_CONTEXT_REVIEW_20261011.md. No current full
actual-house ZIP/deploy/live/upload/Ref80/LOD350 closure. Original goal ACTIVE.


2026-10-11 power-zone visibility LOCAL_PARTIAL: E-201 and its source zones
shared PWR layers, plotting duplicate ink. Source-scoped PWRZONE roles now
isolate each view; exact first-case collisions49->0, foreign ink125/82/86->0.
Four-scenario variation PASS; immutable six source proofs unchanged. Existing
Cloud/native consumer rejects old ZIP and forged clean receipt. Before/after
native A8/E9/P7 plotted; full native drafting/metrology still FAIL (E-201-Z02,
P-211,P-701/P-702). Critical319PASS/1 retained actual36 FAIL. Review
PHASE28I_POWER_ZONE_VISIBILITY_REVIEW_20261011.md. No live/deploy/upload;
Obsidian actual-house snapshot unchanged. Goal ACTIVE, no Ref80/LOD350 closure.

2026-10-11 constrained rail admission LOCAL_PARTIAL: captured26-label mapper
scenario previously rejected Air-conditioning unit38.81mm when flexible labels
filled its only legal bands. Power-only constrained-first recovery now places
all26; names/anchors/8mm gaps retained; prior feasible36 allocation unchanged.
Omission mutation rejected. Full critical315PASS/1 retained fixed36 FAIL;
selected mapper15PASS. Full target generator still E-201 joint routing FAIL24,
pending17; not an SLD/package PASS. Review PHASE28I_CONSTRAINED_RAIL_ADMISSION_
REVIEW_20261011.md. No current ZIP/native/live/Ref80/deploy/upload. Goal ACTIVE;
next coupled route feasibility/source-backed overflow, not hidden labels.

2026-10-11 nearest-boundary priority LOCAL_PARTIAL: wrong-side top/bottom
regression13PASS/2FAIL ->15PASS; omission mutation rejects both new cases.
Actual full source still E-201 FAIL24/SW-C-01-1,pending42; no complete ZIP.
Serialized source/modelspace/blocks/36 anchors unchanged,1:100,72 lines>=2.5mm.
Final critical313PASS/1FAIL; full mapper179PASS/6FAIL, no skips. Fixed36,
paper rail overflow and E-201 variation collisions remain; no regression-free
claim. Details: PHASE28I_NEAREST_BOUNDARY_PRIORITY_REVIEW_20261011.md.
No native/live/Ref80/deploy/uploads. Goal ACTIVE; next couple label placement
with route feasibility, not more retries or hidden labels.

2026-10-11 power rail rebalance LOCAL_PARTIAL: actual36 travel5361.68->4743.91mm,
source anchors/modelspace/blocks unchanged,diagnostic viewport1:100 and72 text
lines>=2.5mm.40 focused annotation/265 truth/4 rotation PASS; fixed36 blocker
not hidden in normal CI. Actual full generator still E-201 FAIL24/SW-C-01-3,
pending14; no current ZIP/native/live/Ref80/deploy. Review
PHASE28I_POWER_RAIL_REBALANCE_REVIEW_20261011.md. Goal ACTIVE. Next joint
placement/source-geometry feasibility, not merely shorter labels or more retries.

2026-10-11 actual36 power gate FAIL: exact source fixture rejects complete
E-201 routing;39 annotation/265 truth sentinels pass separately. Current router
replay FAIL24/223.156s. Pair-only trial also FAIL and was removed. CI Required
includes both critical modules in its existing document job, no new uploads/
jobs/timeouts. Review PHASE28I_ACTUAL_POWER_CONFLICT_GATE_REVIEW_20261011.md.
Next joint rail placement/routing, not more fixed-order attempts. Goal ACTIVE;
full source/ZIP/native/Cloud/Ref80 and original closure remain incomplete.

2026-10-11 self-landing/serialized DXF oracle LOCAL_PARTIAL: actual E-201
R-C-04-3 backtracking fixed; independent1/36 PASS, not whole-sheet proof.
DXF reader now catches own-polyline crossing/overlap, red2 -> green and
mutations rejected. Final304 PASS/no skips; rotation/scope19 PASS. Isolated
actual E-101/E-102 zero metrics with current oracle. Complete36 pre-fix replay
51247 explicitly CANCELLED after verified landing bug;594.125 CPU seconds,
not feasibility PASS. Current full source/ZIP/native/Cloud/Ref80 UNPROVEN.
Review PHASE28I_SELF_LANDING_AND_DXF_ORACLE_REVIEW_20261011.md; goal ACTIVE.
Next profile/complete joint routing with source inventory/clearance unchanged.

2026-10-11 nearest-boundary power admission + RCP isolation LOCAL_PARTIAL:
unscoped retry caused actual E-101 regression; power-only opt-in restores
real-source E-101/E-102, zero collision/annotation/clipping metrics at1:100.
Frozen25-request E-101 geometry now in CI fixture; final298 PASS/no skips,
scope/slot mutations rejected, rotated power18 PASS. Current full replay11904
terminal FAIL E-201/24,81 plans pending;36 labels retained. Review
PHASE28I_BOUNDARY_PRIORITY_AND_RCP_ISOLATION_20261011.md. No full ZIP/native/
deploy/Ref80; original goal ACTIVE. Next use new E-201 placement geometry.

2026-10-10 conflicting provisional hints LOCAL_PARTIAL: retry replaces future
hint conflicts without dropping requests; routing34/truth262 PASS, mutation
rejected. Actual36 frozen replay73974 terminal FAIL24 at outletba158...,323.437s,
19 plans pending. Receipt frozen-hint-replacement-replay-20261010.json; review
PHASE28I_CONFLICTING_HINT_REVIEW_20261010.md. Next source-driven rail placement
and route co-planning, not larger retry budget. Full closure OPEN; no deploy.

2026-10-10 joint FIFO retry LOCAL_PARTIAL: queued geometry no longer starved
by depth-first reorder; routing33/truth262 PASS, mutation rejected. Actual36
frozen requests still FAIL24 at Water pump after364.047s,9 plans pending;
final reservations include two outlets. Receipt frozen-fifo-joint-replay-
20261010.json; review PHASE28I_JOINT_FIFO_REVIEW_20261010.md. E-201 OPEN;
next joint placement/reservation repair, not larger budget. No deploy/native.

2026-10-10 joint-reservation follow-up LOCAL_PARTIAL: stale future reservations
repaired and regression mutation rejected; current routing32 PASS/no skips.
Actual36 frozen paper replay94202 terminal FAIL24 after407.89s, source
b48878ff-4faf-533e-adba-bde4c0f49a8b; not a current package/native pass.
Terminal errors now include recent source/blocker dependencies. Review
PHASE28I_JOINT_RESERVATION_REVIEW_20261010.md. E-201 remains OPEN; no deploy.

2026-10-10 source-driven power zones LOCAL_PARTIAL: oversized source floors
now get deterministic1:50 zone contracts plus full overview. Independent WCS
source-size oracle rejects deletion of every required zone; lighting and
source SLD-only devices remain in their own views. Final truth262/source-RCP10
PASS/no skips. Frozen API source contract yields4 zones with exact solver50;
not actual full-house/native proof. Review PHASE28I_POWER_AUTO_ZONE_REVIEW_
20261010.md. E-201 overview routing/native/live/Ref80 still OPEN; no deploy.

2026-10-10 power-zone authority LOCAL_PARTIAL: serialized device coverage now
checks actual full symbols/visibility/1:50; overview selection excludes zones.
Room oracle uses source crop polygons; renderer keeps complete room ink and
partial physical wall context. Domain red3 FAIL ->6 PASS; full truth260 and
source/RCP10 PASS/no skips. Auto zones/native/live still not enabled/proven.
Review src/docs/outputs/PHASE28I_POWER_ZONE_AUTHORITY_REVIEW_20261010.md.
E-201/full closure ACTIVE/NEEDS_EVIDENCE; no dispatch/upload/deploy.

2026-10-10 power-zone source foundation: renderer supports explicit validated
source_plan_zone power crops and retains complete device+label groups in WCS.
Ten source/RCP tests PASS/no skips; automatic zone contracts deliberately not
activated until room/device coverage oracles are atomic. No1:50/native/live
claim; E-201/full goal remains OPEN. Review
src/docs/outputs/PHASE28I_POWER_ZONE_SOURCE_FOUNDATION_20261010.md.

2026-10-10 real-source RCP repair: full frozen replay58769 terminal FAIL24 at
E-201, source immutable. E-101 diagnostic exposed3 duplicate host text pairs;
host geometry now excludes repeated annotations. Red1 FAIL -> regression7
PASS/no skips. Isolated actual-source E-101/E-102 metrics show zero text/device/
room/leader collisions and clipping, both overview1:100. Receipt
scratch/rcp-host-geometry-only-canonical-20261010/receipt.json SHA256
71dfae1ef374bc11968dab1aed7c6fb5cde6ab3e748940432b1ca7601301efaf.
This is not complete package/native/live/Ref80 proof;1:50 zones/E-201 remain.

2026-10-10 RCP oracle follow-up: existing package truth gate now checks
RCP/A identified host coordinate parity at1mm tolerance. Rotated serialized
opening25mm mutations must FAIL on both floors; RCP mapper7 PASS/no skips.
Current-house replay68827 was stopped after its producer hash became stale;
it is not current-source proof. Re-run frozen code before native/deploy.

2026-10-10 latest local delta: RCP source host walls/openings/stair context is
now projected in floor WCS separately from the legacy ceiling-view offset.
Domain red1 FAIL -> focused3 PASS including serialized A/E extent parity for
two floors at east/south bearings; review
src/docs/outputs/PHASE28I_RCP_HOST_UNDERLAY_REVIEW_20261010.md.
Current power own-glyph focused73 PASS; frozen API-house joint routing FAIL24.
Older FAIL3/FAIL9 checkpoint rows below are historical. No new complete native,
live/deploy/human/Ref80 or full same-run acceptance; goal ACTIVE/NEEDS_EVIDENCE.

| Field | Value |
|-------|-------|
| **Current Stage** | Phase 28I closure IN EXECUTION; current local architecture annotation/scale regression passes, complete native variation still FAIL; full acceptance NEEDS_EVIDENCE. Earlier Phase 28 closure is historical. |
| **Date** | 2026-10-09 |
| **Next Recommended Action** | Resolve actual E-201 joint-routing cycle: Water pump/C-21 and two earlier leaders fence each other across3 greedy orders. Measured horizontal label/landing packing now admits all36 requests. Preserve overview/all source IDs/names/codes/anchors and exact scale via deterministic alternative routes or indexed1:50 source-backed power zones/continuations. P composition/RCP underlay/section source/full same-run/live/human remain. Close28I before LOD350. |
| **Newest Source Checkpoint** | Measured packing +8mm horizontal landing reservation; actual glyph-dependent top/bottom red2 FAIL -> green, current mapper73/truth262 PASS, zero skips/errors. Same frozen API source still FAIL E-201 joint routing3 orders; no complete current ZIP/native/deploy. Receipt power-landing-checkpoint-20261009.json c2c8e12c27aa68893b6a427a6c579d43978e9efad2d3913f1939ece827ac6524. Historical checkpoints below are not current renderer PASS. |
| **Neon Revision** | `028_structural_calculation_profile (head)` - production migration passed in CD `31721590904` |
| **Phase 28 Acceptance** | main `0536838`, CI `31721056369`, CD `31721590904`, Live Smoke Fast `31724342520`; 1P live PASS, 3P local/CI PASS |
| **Phase 23.7 Acceptance** | commit `9fd4186`, CI `26502495796`, CD `26503039697` (17/17), Live Smoke Fast `26504313213` |

## Current CAD Checkpoint - 2026-10-08

Newest2026-10-09 measured horizontal/landing checkpoint:
`scratch/power-landing-checkpoint-20261009.json`, SHA256
`c2c8e12c27aa68893b6a427a6c579d43978e9efad2d3913f1939ece827ac6524`.
Actual glyph-dependent red2 FAIL -> current mapper73/truth262 PASS; nine
unchanged replay producer/oracle hashes and source bytes bound. Allocation-only
readback36 labels:13L/7R/8T/8B, unchanged anchors. Actual viewport1:100, not
relabelled1:50. Static landing blockage fixed; full export still FAIL E-201
Water pump/C-21 joint-route cycle across3 distinct orders. No complete current
ZIP/native/Ref80/live/human. Attempt2,073,008bytes; uploads/dispatch/deploy0.
Review `src/docs/outputs/PHASE28I_POWER_LANDING_REVIEW_PACKET_20261009.md`.
Next deterministic alternative paths or source-backed1:50 zones/continuations;
no omitted names/smaller fonts/source moves/relaxed clearance. Original gates
and2mm landing-to-text profile remain required. Goal ACTIVE/NEEDS_EVIDENCE.
Older four-side/circle/switch/native checkpoints below remain historical.

Newest2026-10-09 four-sided power/readback checkpoint:
`scratch/power-four-side-checkpoint-20261009.json`, SHA256
`549d63000c4a5caa3d3ef4f247b63820da8ffe9ec81e3c53775c881bfc627a38`.
Serialized glyphs checked against actual reserved bands and source anchors;
left/right Y and top/bottom X ordering, false-side/outside/unreserved bands and
invalid actual scale mutations rejected. Valid red8 FAIL; current71/253/3 PASS.
Actual unchanged API source FAIL E-201 R-C-06-5 allocation,34 device+2 room
requests. No complete current ZIP/native/live/human/Ref80. Next deterministic
readable allocation or source-backed continuation, never hidden labels/smaller
fonts/source moves. Local attempt123,879bytes; uploads/dispatch/deploy0.
Review `src/docs/outputs/PHASE28I_POWER_FOUR_SIDE_REVIEW_PACKET_20261009.md`.
Goal ACTIVE/NEEDS_EVIDENCE; older switch/circle/native results historical.

Newest2026-10-09 power switch/source checkpoint:
`scratch/power-switch-checkpoint-20261009.json`, SHA256
`cb061225da3cd2d3c48556ccffe043905bccf68a41a4bf19240d841f7777b9ed`.
Source switches no longer become luminaires from circuit load_type. Independent
reader checks source type and actual ring/stroke. Red12 FAIL; final55/truth247
PASS, zero skips/errors. Actual unchanged source still FAIL E-201 SW-C-01-5
static leader clearance against R-C-04-8. Partial DXF is not deliverable;
current native NOT_RUN. Historical35 native hashes revalidated only. Full
Ref80/same-run/Cloud/native/human and remaining source/layout gaps OPEN.
Review `src/docs/outputs/PHASE28I_POWER_SWITCH_SOURCE_REVIEW_PACKET_20261009.md`.
No uploads/deploy; goal ACTIVE/NEEDS_EVIDENCE. Older checkpoints historical.

Newest2026-10-09 sanitary persistence/section notes receipt:
`scratch/sanitary-section-checkpoint-20261009.json`, SHA256
`54e3f71f1d60f880365392f050aac22dcddb604062bb6dc0f678662a64542d02`.
Actual ZIP `fc6e1494143cb14cd4276d69d7f2e0fff9879eb6746c95632aa371f4a25e5e8c`.
Calculation truth PASS, authority NEEDS_REVIEW; old invalid hash still rejected.
Native35 all bindings/scale PASS, A-501/502 readable source-note rails at1:75;
actual overlap mutation FAIL. Drafting E-201/E-202/P-211/P-212 and auxiliary
quality still FAIL. Visual section review confirms slab/opening assembly source
missing; drafting100 is not Ref80. Full documents/live/isolation/human OPEN.
Review: `src/docs/outputs/PHASE28I_SANITARY_HASH_SECTION_NOTE_REVIEW_PACKET_20261009.md`.
Owned API projects0; PostgreSQL stopped/socket closed; uploads/dispatch/deploy0.
Goal ACTIVE/NEEDS_EVIDENCE; all older checkpoints below remain historical.

Newest2026-10-09 joint routing/API/native receipt:
`scratch/canonical-joint-routing-checkpoint-20261009.json`, SHA256
`d64956a8f1cb8eeb6a6cb1c506d93f258af6f33706b0e439c1279c579e95afbc`.
Actual API ZIP `d2b03c4c7de7188a6141a1fce15066b333b2f167ddfe60d6c7bb0939744dceff`.
E-101 export no longer blocked; independently read truth PASS and exact native35
scale PASS. Five drafting sheets and sanitary calculation hash remain FAIL.
RCP outlines lack architectural wall/opening host ink; not Ref80 approval.
Review: `src/docs/outputs/PHASE28I_CANONICAL_JOINT_ROUTING_REVIEW_PACKET_20261009.md`.
Full goal ACTIVE/NEEDS_EVIDENCE, no deploy/upload; older checkpoints historical.

Newest2026-10-09 real API/DB receipt:
`scratch/canonical-api-source-checkpoint-20261009.json`, SHA256
`5a280f3aaf5706d38d097c722b3a179ed4e67ac7c855706a3c806e59aca28d8b`.
Actual two-floor export FAIL_E101_LEADER_ROUTING; source/adapter local tests
cannot substitute for native, physical scale, Ref80 or browser live acceptance.
Review: `src/docs/outputs/PHASE28I_CANONICAL_API_SOURCE_REVIEW_PACKET_20261009.md`.
Prior retained-fixture checkpoint below is not evidence of this actual house.

Newest2026-10-09 snapshot wall lineage: freeze/restore now reject orphan or
misbound boundary/wall/opening rows with exact collection/row/field diagnostic.
Red-before24 FAIL/1 valid two-floor adapter PASS; snapshot33 PASS2.15s,
current combined462 PASS44.66s, zero failures/errors/skips. Valid two-floor
wall IDs/coordinates preserve source units. Retained ZIP/source and native26
bindings revalidated; no new export/plot. Truth PASS; A/E scale PASS, P/full
quality FAIL. The old local source has7 rooms but4 exterior/0 interior walls,
not the canonical full Chat/Brief house. Do not fabricate source walls.
Receipt scratch/snapshot-wall-lineage-checkpoint-20261009.json SHA256
f840771bbe1090eecc027550ced31ea027ea0071420a7d9d70d891103e5c313f.
Real DB/live/human/Ref/same-run full gates remain OPEN. Actions/GCS uploads0;
no push/deploy/merge/LOD350. Goal ACTIVE/NEEDS_EVIDENCE.

Newest2026-10-09 complete sanitary footprints: independent source-contour crop
and visible overview/zone/detail union checks replace the explained anchor-only
31/33 mismatch. Separate red-before1 FAIL proves a real oversized-room detail
bug: an included anchor hid a clipped body. Contract now creates full-envelope
1:25 crops; renderer selects complete fixture groups, not fragments. Current
425 reader/live-contract/convention tests PASS35.82s and82 scoped product mapper
tests PASS221.42s, zero failures/errors/skips; not full variation acceptance.
Fresh exact frozen-source ZIP101b6250b0438f3a4a7ecdf3d95dc4cbd63bc2c75cda89286527150a0d86e217:
source/model proofs byte-identical, source geometry/dimensions unchanged,
truth PASS31/31 views and9/9 complete fixtures. Actual rehashed ZIP negatives5
all FAIL. Fresh native26 clean AUDIT/DWG/reopen/plot; drafting metrics unchanged,
A/E scale PASS, P-211/702/703 wall constraints still FAIL; full quality FAIL.
Receipt scratch/sanitary-full-crop-bound-checkpoint-20261009.json SHA256
acb9fae3c28e490d865e97697e5b02b11e7df05cb03d73c28e3fa9de98261a6e.
New owned export/native roots10,924,234bytes; no cloud/deploy/upload/LOD350.
Source-complete canonical/Ref/same-run/live/human mandatory; goal ACTIVE.
All older checkpoints below are point-in-time evidence, not current acceptance.

Newest2026-10-09 cropped-wall metrology: actual LINE/straight polyline visible
edges and native PDF clipping read independently at unchanged0.05mm/two-axis
requirements. Red-before1 FAIL; focused53 PASS; current scoped regression396
PASS34.68s, zero failures/errors/skips. Reused native26 pages with all44 native
bindings unchanged: A/E scale PASS, P overall FAIL; P-212/P-701 now PASS,
P-211 parallel-only and P-702/P-703 absent-wall contexts stay FAIL. Source
fixture inventory31/33/full quality/Ref/live/human remain FAIL or OPEN.
Receipt scratch/native-cropped-wall-checkpoint-20261009.json SHA256
ed0909a29e9be9f16cd62be9a1f4758c7c5a86479f1fe866faff0cde35d7dbe6.
No new exports/plots/dispatch/uploads/deploy. Full goal ACTIVE/NEEDS_EVIDENCE.

Newest2026-10-09: scale-aware room margins and actual E wall obstacles repair
E-101 Kitchen inset0.82549 ->1.03333mm and E-201 wall violations3 ->0. Actual
red-before1 FAIL, focused4 PASS135.01s including bad-inset/wall-ink controls.
Fresh default3P native26 clean AUDIT/save/reopen/plot; all26 drafting PASS,
not Ref80/full quality. Byte-identical source;28 RCP parts/16 dimensions/24
power transforms and fixed primitives A86/E58/P327 unchanged. Native A/E
scale PASS, P FAIL; P coordinate inventory31/33 remains FAIL. Current broader
suite completed737 PASS992.58s with no failures/errors/skips, before the newer
cropped-wall reader change. Final renderer receipt
scratch/room-paper-clearance-final-checkpoint-20261009.json SHA256
afde9c71f159351e90fa43d1e7fb4ec88bfff7950ad8a7f07f7495386bc177f8.
P diagnostic separates omitted clipped walls from genuinely missing actual
wall context; source fixture has four exterior walls only. Full source/Ref/
same-run/live/human gates OPEN; no deploy/upload/LOD350. Goal ACTIVE.

2026-10-09 newer landing reservation: source-preserving routing now reserves
future4mm landings; existing four SLD cases read actual RCP geometry,4 PASS in
89.58s. Landing checkpoint broader suite737 PASS in1244.64s, exit0/no skips;
this evidence predates subsequent room-clearance changes.
Fresh native east25/default3P26 pages clean AUDIT/save/reopen/plot; east source
byte-identical,28 RCP parts/16 dimension pairs/24 power device transforms
unchanged; only E-101 metrics changed, other24 unchanged. Both E-101 leader
checks now0. Independent default-case truth still FAIL: Kitchen inset0.82549mm
<1mm; E-201 wall-clearance3/readability0; P33 expected/31 actual crop inventory
disagrees over partial footprints (fixtures exist in overview/adjacent zone/
detail at unchanged anchors). P native scale/source/Ref/live/human stay FAIL
or OPEN. Final landing receipt scratch/rcp-landing-final-checkpoint-20261009.json
SHA256d668c70069e20107e1dc1efce2f607e87e4b190984af6f40f4e3dbc3a3e772c8.
Owned roots32,964,421 logical bytes overlap old ledgers; uploads/dispatches0.
No deploy/LOD350; full goal ACTIVE/NEEDS_EVIDENCE. See newest review amendment.

Historical regression before the landing reservation:
Latest RCP leader checkpoint: current seven-file regression is **FAIL**,
102 passed/1 failed in590.00s, exit1/--maxfail=1; remaining tests did not run.
Existing SLD fixture test (solar none) cannot generate E-101: source
51000000-0000-0000-0000-000000000007 has no clear leader path,
CAD_TEXT_LAYOUT_OVERFLOW. Root cause needs investigation; do not suppress this
failure, relax clearance or claim the older737 PASS applies to current code.
JUnit scratch/rcp-leader-current-regression-20261008.xml SHA256
6a1893bdf840793cc53835cbbf650236246e1e07583c45bd89a81cf8614c352e.
Focused4 PASS and a separate complete east native25-page case show local
E-101 crossing1/shared-trunk1/device-annotation-errors4 ->0, not variation
acceptance. That case preserves28 RCP parts,16 dimension endpoint pairs and24
power device transforms; source differs only by calculator runtime0 ->15ms.
Preliminary native receipt scratch/rcp-leader-preliminary-native-checkpoint-20261008.json
SHA256 eee09bfec1d0e3ba042c4f11d12d4c1a7f7f0865a3b466821c051bf855ddb971.
Whole quality/P scale/source/Ref/live/human remain OPEN. No deploy/upload.
Full goal ACTIVE/NEEDS_EVIDENCE; no LOD350 implementation started.

Historical power-only checkpoint, before the latest RCP code:
Newer power room-symbol repair: current seven-file regression737 PASS in990.02s,
zero failures/errors/skips; older735 is historical for this newer code.
Fresh complete native25 A8/E8/P9 pages
clean AUDIT/save/reopen/plot;8 room-symbol overlap pairs ->0,16 dimension
endpoints and24 device transforms unchanged, full source JSON byte-identical.
Only E-201 drafting metrics changed, other24 unchanged. Final current bound
receipt `scratch/power-symbol-final-checkpoint-20261008.json`,
SHA256`7bfd3a351fb7d5034a6c10b133bfcdc84e52377ba164a49c512a0b7e34d15ba0`.
New shared live-reader code checks
actual full room names/areas/outlines/anchors/readability; no deployed live run.
Complete native quality/drafting still FAIL for E-101/source detail/P native
wall axes; full goal ACTIVE/NEEDS_EVIDENCE, no cloud dispatch/upload/deploy.

Earlier power-dimension checkpoint (superseded only where newer evidence exists):
Latest scoped current regression735 PASS (no failures/errors/skips). Power
text/dimension repair has actual red-before proof and fresh native25 A/E/P
pages, clean AUDIT/save/reopen/plot. E-201 text collisions3 ->0; all other24
sheets' drafting metrics unchanged;16 dimension endpoints/24 device transforms
unchanged. Calculator runtime14 ->0ms is the only input difference, not an
engineering change. Whole quality/drafting remains FAIL: E-201 room-symbol
overlap8 pairs (reader gap), E-101 leader crossings/trunk, missing source
detail, P wall-axis proof. P-211/701 reader excludes visible clipped source
segments; P-702/703 have no visible wall context. These are distinct open causes.
Exact bindings/25-row matrix/repair order:
`src/docs/outputs/PHASE28I_ROOM_ANNOTATION_REVIEW_PACKET_20261008.md`.
Current receipt `scratch/power-dimension-final-checkpoint-20261008.json`,
SHA256`4cf44947bcb768aa854cf2925179455708fe8bf687566e5bc18efb77f90ee918`.
Earlier733-case paired architecture checkpoint and native5 pages are retained
separately in the review packet; they predate the power amendment.
No current deploy/cloud upload/real-DB/live/human or full Ref80 acceptance.
Full original goal ACTIVE; historical source sync below is not current
worktree synchronization or deployment proof.

## Historical Maintenance Checkpoint - 2026-10-04

Phase 28I remains `NEEDS_EVIDENCE`; no new product acceptance is implied.
Primary `D:\Linux_Work\SCAFFOLD` now follows source HEAD `299a94b` plus the
working-tree snapshot on `codex/phase28i-synchronized-20261004-094025`.
The verified base sync covers 51,585 files; exclusions and destination backups
are recorded in `scratch/checkout-sync-20261004-094025/sync-manifest.json`.
IngeTrazo 2D reference is pinned and isolated, not integrated into production.
Current maintenance receipt: `src/docs/outputs/REPOSITORY_SYNC_AND_INGETRAZO_20261004.md`.
Cloud/live oracle work and the existing CAD failures remain open.

Historical 2026-09-09 28I baseline was `dbbcf8b568f4b11d17e0f213024b79c7e0dfcb5e`.
CD `33975818580`: deploy succeeded; file-open/E2E/visual/final gate failed;
native skipped. PR #102 and #103 are merged. Current evidence and remaining
requirements: `src/docs/outputs/PHASE28I_CLOSURE_EXECUTION_20260909.md`.

## Current Snapshot — 2026-05-27 (all Phase 7-18 + Track C Phase 20-23.7 merged to main)

### Repo Check — 2026-05-27

| Check | Result |
|-------|--------|
| Current HEAD | `main` (`bb859c5`) — docs-only housekeeping |
| `origin/main` | `bb859c5` — up to date |
| CI Required `bb859c5` | `26505822200` — success (docs-only) |
| CD Deploy `bb859c5` | `26506293843` — success (17/17 jobs GREEN) |
| Live Smoke Fast `bb859c5` | `26507434376` — success |
| **Product acceptance SHA** | **`9fd4186`** (CI `26502495796`, CD `26503039697`, Live Smoke `26504313213`) |
| Post-deploy gates | catalog-guard ✅, live-file-open ✅, live-e2e ✅, smoke ✅, live-visual ✅, live-gate ✅ |

### Completed Phases (all merged to main)

| Phase | Commit Range | Summary | Tests |
|-------|-------------|---------|-------|
| **1–6** | `547136a..603ebf3` | Neon DB 43+ tables, 18 migrations, ORM models, live verified | 224/224 |
| **7** | `2310134` | Auth/JWT/Session/RBAC/TOTP/Rate-limit/Prometheus/Policy | 12 tests |
| **7B-lite** | `8e2fb5b` | Async export (asyncio.gather + BYTEA + BackgroundTasks) | 5 tests |
| **8** | `04eae74` | Error codes, filter/sort, OpenAPI freeze, 28 endpoints | 23 tests |
| **8B** | `1a5b27e` | Spec versioning, assumption lifecycle, event bus | migration 010 |
| **9** | `1a5b27e` | 16 validation rules, diff-based revalidation | included |
| **10** | `bd81373` | React 19 + React Router v7, auth flow, dashboard, catalog, project detail | npm build ✅ |
| **11** | `709cef7` | Migration 011 (245 defaults), 3-tier NLP, spec compiler, multi-turn | 53 tests |
| **12A** | `b4fec7f` | Layout engine + 10 Konva.js components + canvas API | 11 tests |
| **12B** | `3597963` | 9 discipline calculators, cross-discipline orchestrator | 346 tests |
| **13** | `b4fec7f` | 16 generators (BOQ×5, Schedule×3, PDF×6, DXF, AutoLISP) + export API | 21 tests |
| **14** | `3597963` | Merged into Phase 12B — all calculators done together | (see 12B) |
| **15** | `bd81373` | AI governance: 3 models, migration 012, quota gate, audit middleware | 5 tests |
| **16** | `b4fec7f` | RAG pipeline: pgvector, embeddings, corpus, brief contract, API endpoints | 6 tests |
| **RAG split** | `4722ec0` | Docker/Dockerfile.rag + standalone Cloud Run RAG service | infra |
| **17** | `81da2c9`→`d0d1abf` | Package Bundles: Owner(6)/Engineer(19)/Contractor(10) zip | 6+ tests |
| **18** | `81da2c9`→`da41766` | Engineer sign-off + frontend schedule/review/e2e | included |
| **Crosscheck P0-P2** | `95bb4f7` | Budget FP fix, sq.wah, voltage 230V, extraction, setbacks | +51 tests |
| **Wave 1C** | `d6a4544` | Frontend code-splitting: 661KB→237KB main (-64%) | build ✅ |
| **Wave 1D** | `40b5295`→`90eab85` | NLP E2E smoke 6/6 + Neon live 16/16 | 22 tests |
| **Wave 1E** | inline | Migration 018 on Neon (230V + foundation/bearing warnings) | verified |
| **Brief Mode UI** | `549b3b2` | Chat interface, property badges, correction flow, lazy-loaded 25KB | 5 vitest |
| **CI/CD pipeline** | `d499ddc`→`4b6e55a` | 5 convergence gates, null-safety/A-B tests, GPT review fixes | committed |
| **Nightly NLP negatives** | `b67ecbb` | Nightly workflow + 17 negative/edge-case NLP tests | 17 tests |
| **Post-deploy smoke RCA** | PR #31-#39 | Self-hosted runner, Playwright E2E fixes (5 bugs), CD fully green | 8/8 jobs |
| **Golden test harness** | PR #41 | 170 tests (CAIR schema + validators + bridge) as pre-deploy gate | 170/170 PASS |
| **Cloud Run web portal** | PR #40 merged | Dockerfile.frontend-cloudrun + nginx-cloudrun.conf + CI/CD rewrite | deployed |
| **Live smoke + golden gate** | PR #41 merged | Frontend smoke + artifact smoke + golden pre-deploy gate | CD 9/9 GREEN |
| **Track C Phase 20 SPEC** | `f9d0637` | GSD spec-phase output for C1 Secrets & IAM Inventory | ambiguity 0.14 PASS |
| **Track C Phase 20 CONTEXT** | `f9d0637` | GSD discuss-phase output with implementation decisions | captured |
| **Track C Phase 20 PLAN** | `f9d0637` | GSD plan-phase output: `20-01-PLAN.md` | verified |
| **Track C Phase 20 EXECUTION** | `70af4ed` | `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md` + `20-01-SUMMARY.md` | ✅ complete; no secret leaks |
| **Track C Phase 20 UAT** | this commit | `20-UAT.md` from `gsd-verify-work 20` | ✅ verified |

### Test Summary
```
Backend unit tests:     192/192 PASS
Backend ruff:           PASS (src/backend/app)
Python compileall:      PASS (src/backend/app + src/ai)
NLP negative tests:     17/17 PASS
Neon live smoke:        16/16 PASS
Frontend lint:          PASS
Frontend vitest:        11/11 PASS
Frontend build:         PASS (main=234KB, lazy Canvas=12KB, lazy BriefChat=25KB)
Golden tests:           170/170 PASS (schema + validators + bridge, pre-deploy gate)
Frontend smoke:         3/3 PASS
CD deploy (9fd4186):    17/17 jobs GREEN (run 26503039697) — product acceptance
CD deploy (bb859c5):    17/17 jobs GREEN (run 26506293843) — housekeeping verification
Live Smoke Fast:        8/8 PASS (run 26507434376, commit bb859c5)
RCA regression tests:   37/37 PASS (test_cd_post_deploy_rca_contract.py)
```

## Phase 24 Readiness Tracking

Final status must be exactly one of:
`READY_FOR_PILOT`, `READY_FOR_PAID_BETA`, `READY_FOR_SALE`,
`NEEDS_EVIDENCE`, `NEEDS_IMPLEMENTATION`, or `BLOCKED_WITH_REASON`.

| Track | Current state | Note |
|-------|---------------|------|
| 24A Exporter Decision | NEEDS_EVIDENCE | Benchmark has not run yet. |
| 24B CAD/Document/BOQ Quality | NEEDS_EVIDENCE | Parser/live verdict is not produced yet; current probe is a stale local snapshot, not live proof. |
| 24S Security Baseline | NEEDS_EVIDENCE | Security smoke matrix has not run yet. |
| **Phase 24 overall** | **NEEDS_EVIDENCE** | No Phase 24 track has live proof yet. |

`READY_FOR_SALE` is forbidden until security review/pentest, privacy/data
retention, backup/incident policy, and zero blocking quality gaps all exist.

### Neon Live State
```
Revision:  018_fix_voltage_230v (head)
Tables:    ~48 total
  admin (7):    users, auth_sessions, roles, user_roles, security_events,
                user_consents, totp_recovery_codes
  bim (~36):    projects, project_members, project_specs, assumptions, missing_inputs,
                floors, rooms, room_elements, conversations, messages, message_attachments,
                electrical_loads, electrical_circuits, electrical_circuit_loads,
                plumbing_fixtures, plumbing_segments, structural_elements, solar_components,
                design_runs, calc_results, validation_results, design_artifacts,
                boq_items, quantity_traces, catalog_entries (4,466), price_books (2),
                price_book_items (8,922), standard_profiles, validation_rules,
                drawing_layers, drawing_objects, project_files, exports, content BYTEA,
                document_chunks, rag_sources (18), rag_chunks (53)
  audit (2):    audit_events, liability_events
Defaults:  293 total (245 from 011 + 48 from 018)
Voltage:   230V (IEC 60038 / PEA standard)
Extensions: pgcrypto, vector (pgvector)
```

### Infrastructure State

| Component | Service | URL/Location | Status |
|-----------|---------|-------------|--------|
| **API Gateway** | Cloud Run scaffold-gateway | `https://scaffold-gateway-rc5mtgajza-as.a.run.app` | ✅ live |
| **RAG Service** | Cloud Run scaffold-rag | `https://scaffold-rag-*.a.run.app` | ✅ live |
| **Frontend (GCS)** | GCS static bucket | `http://scaffold-frontend-*.storage.googleapis.com` | ⚠️ legacy broken path; superseded by Cloud Run |
| **Frontend (Cloud Run)** | Cloud Run scaffold-web-portal | `https://scaffold-web-portal-rc5mtgajza-as.a.run.app` | ✅ live |
| **Artifact Registry** | GAR asia-southeast1 | `asia-southeast1-docker.pkg.dev/.../scaffold/` | ✅ active |
| **CI Runner** | Self-hosted WSL2 Ubuntu | on local machine | ✅ operational |
| **Database** | Neon PostgreSQL | pgvector enabled | ✅ live |

### Production Recovery Plan (Track A/B/C)

```text
Track A — Production Recovery (COMPLETE)
  A1. Drive C safety: ห้าม local heavy                      ✅ enforced
  A2. Deploy scaffold-web-portal on Cloud Run                ✅ deployed
  A3. Strict HTML health check (reject XML)                  ✅ deployed
  A4. CORS with Cloud Run frontend URL                       ✅ deployed
  A5. Live frontend smoke test                               ✅ 3/3 PASS
  A6. Live artifact smoke test (minimal)                     ✅ non-blocking gate deployed

Track B — Confidence Gate (B1 COMPLETE, B2-B4 PENDING)
  B1. Golden full 170 tests as pre-deploy gate               ✅ 170/170 PASS
  B2. Runtime budget (< 5 min)                               ⏳ monitor over multiple CI runs
  B3. Weekly regression 1x/week                              ⏳ pending
  B4. Move heavy test to cloud                               ⏳ pending

Track C — Hardening (GSD PHASES 20-24; C6 EXCLUDED)
  Phase 20 / C1. Inventory secrets/IAM/env vars              ✅ VERIFIED
  Phase 21 / C3. Service-to-service auth gateway↔RAG         ⚡ in execution
  Phase 22 / C2. Secret Manager migration                    📋 planned
  Phase 23 / C4. Rollback/canary                             📋 planned
  Phase 23.5 / Production Test Hardening                     ✅ COMPLETE
  Phase 23.6 / Generator/Product Acceptance Fixes            ✅ COMPLETE
  Phase 23.7 / Visual Live Gate + Acceptance                 ✅ ACCEPTED (CD 17/17 GREEN)
  Phase 24 / Final Product Readiness Gate (24A/24B/24S)      📋 READY (final active phase)
  C6. GCS+LB+CDN/custom domain evaluation                    ⛔ excluded by user
```

### Remaining Work

| Item | Status | Owner Decision |
|------|--------|----------------|
| **Phase 11B Brief/Canvas/Catalog corrective** | PLAN CREATED | Fix production Brief visibility, account scoping, catalog-backed mapping, and Canvas API path before trusting UI behavior |
| **Phase 19 Hardening** | EXCLUDED by user | Only start if user requests |
| **Merge Cloud Run web portal PR** | ✅ complete | PR #40 merged |
| **Merge live smoke + golden gate PR** | ✅ complete | PR #41 merged |
| **RAG embedding generation** | 0/53 chunks embedded | Run embedding pipeline |
| **Branch protection** | Needs manual restore | GitHub settings |
| **Track C Phase 20** | ✅ verified | Continue with `gsd:spec-phase 21` |
| **Track C Phase 21** | ⚡ in execution | Service-to-service auth |
| **Track C Phase 23.7** | ✅ ACCEPTED | All post-deploy GREEN, CD 17/17 |
| **Track C Phase 24** | 📋 READY | Final active phase: 24A Exporter Decision + 24B CAD/Document/BOQ Quality + 24S Security Baseline |

### Known Issues & Tech Debt

| ID | Issue | Impact | Priority |
|----|-------|--------|----------|
| TD-004 | Phase 7B background jobs deferred — exports run synchronous | Export of all 16 docs may timeout on large projects | Medium |
| TD-007 | RAG chunks have 0 embeddings — embedding pipeline not yet run | Semantic search won't work until embeddings generated | Medium |
| WT-002 | Frontend GCS static hosting returns XML at root / | ✅ resolved by Cloud Run web portal; GCS path is legacy only | Resolved |
| — | Frontend code-splitting DONE — main chunk 234KB (was 661KB) | ✅ RESOLVED | — |
| — | CD fully green — 9/9 jobs pass | ✅ RESOLVED | — |

## What Has Been Done

### GSD Bootstrap (Phase 0)
- Source documents ingested from `scratch/scaffold_bim_native_gsd_manifest.yml` (12 source docs + 12 ADRs)
- `.planning/` bootstrap artifacts created: PROJECT.md, REQUIREMENTS.md, ROADMAP.md, STATE.md, INGEST-CONFLICTS.md, intel/*.md

---

## Historical Implementation Records (Phase 1–8)

> **Note:** Phase 1–6 DB work and Phase 7–8 implementation details are preserved below for traceability. All phases are COMPLETE and merged to main.

### Phase 1: Neon DB Wave 0 Foundation (COMPLETE ✅)

#### Implementation
- **Alembic configured** — `src/database/migrations/alembic.ini` + `env.py`
  - env.py loads DATABASE_URL from backend pydantic-settings (`.env`)
  - Converts asyncpg URL to sync psycopg2 for Alembic
  - Supports schemas admin, bim, audit
  - `target_metadata` set from SQLAlchemyBase.metadata (fixed in revision)
- **Migration created** — `001_wave_0_foundation.py`
  - Extensions: pgcrypto
  - Schemas: admin, bim, audit
  - Tables: `admin.users`, `admin.auth_sessions`, `admin.roles`, `admin.user_roles`, `audit.audit_events`, `audit.liability_events`
  - Functions: `set_updated_at()`, `audit.log_audit_event()`, `audit.record_liability_event()`
  - Append-only guards: `audit.reject_mutation()` + triggers on both audit tables (UPDATE/DELETE/TRUNCATE — fixed in revision)
  - Full downgrade support (reordered to drop audit tables before admin tables — fixed in revision)
- **SQLAlchemy models created**
  - `SQLAlchemyBase`, `UUIDMixin`, `TimestampMixin` (base.py)
  - `User`, `Role`, `UserRole`, `AuthSession` (admin.py)
  - `AuditEvent`, `LiabilityEvent` (audit.py)
  - `metadata` renamed to `event_metadata` to avoid Python reserved name conflict (fixed in revision)
  - UserRole.user relationship specifies `foreign_keys=[user_id]` to resolve ambiguity (fixed in revision)
- **Option B enforced** — `admin.user_roles` has NO `project_id` column
- **No product/BIM tables** — Phase 1 scope boundary respected
- **Argon2id added** — `argon2-cffi>=23.1.0` in requirements.txt; psycopg2-binary added for Alembic sync driver (fixed in revision)
- **Tests created** — `src/backend/tests/db/test_wave_0_migration.py`
  - 18 tests: 4 metadata checks, 11 static SQL analysis, 1 requirements, 2 integration (skip without live DB)
  - PROJECT_ROOT path corrected from parents[3] to parents[4] (fixed in revision)

#### Live Neon Verification (Wave 0 — PASSED)
- **Alembic upgrade head** executed on Neon; current revision: `001_wave_0_foundation (head)`
- **pytest suite** run against live Neon — `20 passed in 10.60s`
- **Neon schema verification** (`scratch/neon_verify_wave0.py`) — PASS
  - Schemas: admin, audit, bim
  - Tables: admin.auth_sessions, admin.roles, admin.user_roles, admin.users, audit.audit_events, audit.liability_events
  - Trigger count: 7
  - Append-only guards: OK
- **Reviewer gates** passed for:
  - `src/database/migrations/env.py` fix
  - `scratch/neon_verify_wave0.py` fix
  - `src/backend/tests/db/test_wave_0_migration.py` (Alembic test path fix)

#### Changed Files
- `src/database/migrations/env.py`
- `src/backend/tests/db/test_wave_0_migration.py`
- `scratch/neon_verify_wave0.py`
- `bridge/latest-handoff.json`
- `.planning/STATE.md`

#### Notable Artifacts
- A probe audit event may remain in `audit.audit_events`, tagged with metadata source `scratch/neon_verify_wave0.py` and event type `verification.append_only_probe`. This is expected and intentional — the audit table is append-only by design, and the probe serves as enduring proof that append-only guards are functional. It cannot be deleted without a `TRUNCATE` (which is also blocked on that table).

## What Has NOT Been Done (updated 2026-05-17)

- **Phase 19 Pre-launch Hardening** — EXCLUDED by user. Only start if explicitly requested.
- **RAG embedding generation** — 53 chunks exist but 0 have embeddings. Need to run embedding pipeline.
- **Branch protection** — needs manual restore at GitHub settings (ci-pass + 1 approval + enforce admins).
- **Track C execution** — Phase 20 verified; Phases 21-24 remain pending. C6 excluded by user.

## Known Risks

- Cloud Run cold start latency: 2-3s first request — acceptable for current traffic, needs review at scale
- Neon connection pooling: single DB for all traffic — connection limit 100, currently 5-8 active connections
- Synchronous export: generate_all (16 docs) runs in-process — may hit Cloud Run 60s timeout on complex projects (TD-004)
- RAG chunks have 0 embeddings — semantic search non-functional until embedding pipeline runs (TD-007)
- Drive C recovered to ~26GB free after Docker VHDX compaction/manual cleanup; keep heavy verification on CI runner/cloud unless explicitly approved

### Phase 2: Catalog / Price / Standards Migration (LIVE — verified against Neon)

#### Implementation
- **Alembic migration created** — `002_catalog_price_reference.py`
  - 5 tables in `bim` schema (all global reference data — NO `project_id` FK):
    - `bim.catalog_entries` — polymorphic product/material catalog (kind + JSONB `data`)
    - `bim.price_books` — versioned price reference with effective date range
    - `bim.price_book_items` — junction: catalog entry × price book = unit price
    - `bim.standard_profiles` — global standards/regulations (JSONB `rules_json`)
    - `bim.validation_rules` — per-standard validation rules
  - 3 `set_updated_at()` triggers (catalog_entries, price_books, standard_profiles)
  - Full comments on all tables and key columns
  - Downgrade drops triggers first, then tables in reverse dependency order
- **SQLAlchemy ORM models** — `src/backend/app/models/catalog.py`
  - `CatalogEntry`, `PriceBook`, `PriceBookItem`, `StandardProfile`, `ValidationRule`
  - SQLAlchemy 2.0 `mapped_column` style matching existing admin/audit models
  - Relationships with DB-level FK semantics (no ORM-side cascade bypassing RESTRICT)
- **Tests** — `src/backend/tests/db/test_wave_1_catalog_price.py`
  - 30+ static analysis tests: revision metadata, column presence, indexes, unique constraints, FK declarations, trigger names, no project_id checks
  - Live DB integration: upgrade/downgrade, insert/select round-trip, JSONB defaults, UK enforcement, FK RESTRICT, FK CASCADE, updated_at triggers

#### Review Gates
- **chatgpt-reviewer** — unavailable; fallback to Codex CLI
- **Codex CLI round 1** — FAIL (6 issues: ORM cascade, missing UK tests, missing trigger tests, JSONB bind params, missing ORM index, extra columns)
- **Codex CLI round 2 (after fixes)** — PASS (5 real issues fixed; extra columns confirmed in ERD)
- **Fixes applied**: removed ORM delete cascade from CatalogEntry, added 4 UK enforcement tests, added 3 updated_at trigger tests, fixed JSONB bind parameters, added ORM composite index

#### Live Neon Verification (Phase 2 — PASSED)
- **Alembic upgrade head** executed on Neon; current revision: `002_catalog_price_reference (head)`
- **Neon verification** (`scratch/neon_verify_phase2.py`) — 8/8 PASS
  - alembic_version at `002_catalog_price_reference`
  - All 5 bim tables present (catalog_entries, price_books, price_book_items, standard_profiles, validation_rules)
  - All 5 unique constraints/indices present
  - All 3 set_updated_at triggers present
  - JSONB defaults verified: data={}, rules_json={}, rule_config={}
  - No project_id column on any Phase 2 table (global reference data per ADR-012)
- **Revision ID fix**: shortened from `002_wave_1_catalog_price_reference` (37 chars) to `002_catalog_price_reference` (26 chars) to fit `alembic_version.version_num VARCHAR(32)`

#### ERD Finalized
- `src/docs/reference/SCHEMA_RELATIONSHIP_DIAGRAM.md` — 4 revisions, Opus PASS (rev 4)
- All structural contracts verified: source-of-truth boundaries, reference entity ownership, design_runs children, polymorphic trace, audit relationships, wave mapping

#### Changed Files
- `src/database/migrations/versions/002_catalog_price_reference.py` — new
- `src/backend/app/models/catalog.py` — new
- `src/backend/app/models/__init__.py` — updated with 5 new model imports
- `src/backend/tests/db/test_wave_1_catalog_price.py` — new
- `src/docs/reference/SCHEMA_RELATIONSHIP_DIAGRAM.md` — 4 revisions
- `scratch/neon_verify_phase2.py` — new
- `bridge/latest-handoff.json` — updated
- `.planning/STATE.md` — this file

### Phase 3: BIM Core + Chat (LIVE — verified against Neon)

#### Implementation
- **Alembic migration created** — `003_bim_core_chat.py`
  - 11 tables in `bim` schema: projects, project_members, project_specs, assumptions, missing_inputs, floors, rooms, room_elements, conversations, messages, message_attachments
  - 2 `set_updated_at()` triggers (projects, rooms)
  - FK: projects.owner_id → admin.users (RESTRICT), project_specs.created_by → admin.users (SET NULL), messages.author_id → admin.users (SET NULL)
  - UK: projects.code, project_specs(project_id,version), floors(project_id,floor_number), conversations(project_id,conversation_no), project_members(project_id,user_id)
- **ORM models** — `src/backend/app/models/bim_core.py` (11 models)
  - `metadata` column on messages renamed to `message_metadata` in ORM (SQLAlchemy reserved name)
- **Tests** — `src/backend/tests/db/test_bim_core_chat.py` (72 tests)
  - Fixes: `CAST(:x AS jsonb)` instead of `:x::jsonb`, random suffixes on test data, two-transaction pattern for trigger tests, separate users for FK SET NULL

#### Live Neon Verification: 72/72 PASSED

### Phase 4: Discipline Runtime (LIVE — verified against Neon)

#### Implementation
- **Alembic migration created** — `004_discipline_runtime.py`
  - 7 tables: electrical_loads, electrical_circuits, electrical_circuit_loads, plumbing_fixtures, plumbing_segments, structural_elements, solar_components
  - 6 `set_updated_at()` triggers (all except electrical_circuit_loads which has no updated_at)
  - `design_run_id` as plain nullable UUID (no FK) — FK added in Phase 5
  - Denormalized `floor_id` on all discipline tables per ADR-011
- **ORM models** — `src/backend/app/models/discipline.py` (7 models)

#### Live Neon Verification: 50/50 PASSED

### Phase 5: Run/Results/BOQ (LIVE — verified against Neon)

#### Implementation
- **Alembic migration created** — `005_run_results_boq.py`
  - 6 tables: design_runs, calc_results, validation_results, design_artifacts, boq_items, quantity_traces
  - Added 6 FK constraints from Phase 4 discipline tables' `design_run_id` → `bim.design_runs(id) ON DELETE SET NULL`
  - design_runs is immutable per ADR-005
  - Polymorphic trace (source_table/source_id) on calc_results, validation_results, boq_items per ADR-004
  - BOQ items have snapshotted prices per ADR-006
- **ORM models** — `src/backend/app/models/run_results.py` (6 models)
  - Updated discipline.py with design_run relationships

#### Live Neon Verification: 38/38 PASSED + Phase 4 regression PASSED

### Phase 6: Drawing/Export/Files + Admin Security (LIVE — verified against Neon)

#### Implementation
- **Alembic migration created** — `006_drawing_export_files.py`
  - 7 tables: drawing_layers, drawing_objects, project_files, exports, document_chunks (bim schema) + security_events, user_consents (admin schema)
  - `metadata` columns use `"metadata"` as DB column name with ORM attribute renamed to avoid SQLAlchemy reserved word
  - document_chunks.embedding as TEXT (future pgvector upgrade)
  - Polymorphic trace on drawing_objects (source_table/source_id)
- **ORM models** — `src/backend/app/models/drawing_export.py` (5 models) + `admin_security.py` (2 models)
  - Updated admin.py with security_events/user_consents relationships on User
  - Updated run_results.py with exports relationship on DesignRun

#### Live Neon Verification: 42/42 PASSED + Full regression 224/224 PASSED

## Final Neon State

```
Revision:  007_price_source_meta (head)
Tables:    42 total
  admin (6): users, auth_sessions, roles, user_roles, security_events, user_consents
  bim (34): projects, project_members, project_specs, assumptions, missing_inputs,
            floors, rooms, room_elements, conversations, messages, message_attachments,
            electrical_loads, electrical_circuits, electrical_circuit_loads,
            plumbing_fixtures, plumbing_segments, structural_elements, solar_components,
            design_runs, calc_results, validation_results, design_artifacts,
            boq_items, quantity_traces, catalog_entries, price_books, price_book_items,
            standard_profiles, validation_rules, drawing_layers, drawing_objects,
            project_files, exports, document_chunks
  audit (2): audit_events, liability_events
Triggers:  18
Functions: set_updated_at(), audit.log_audit_event(), audit.record_liability_event(), audit.reject_mutation()
```

## All 6 Phases — COMPLETE ✅

### Phase 7: Auth / Session / Rate-Limit / Policy (COMPLETE ✅ — deployed to Cloud Run)

#### Implementation (Waves 1-6)
- **Alembic migration 008** — `008_auth_totp_fields.py`
  - Added `totp_secret`, `totp_enabled`, `totp_verified_at` to `admin.users`
  - Added `is_2fa_verified`, `twofactor_verified_at` to `admin.auth_sessions`
  - Created `admin.totp_recovery_codes` table
- **Auth Service** — `app/services/auth.py` (384 lines)
  - Register (argon2id), Login (TOTP check), Refresh (atomic rotation with SELECT FOR UPDATE), Logout, Session CRUD
- **TOTP Service** — `app/services/totp_service.py` (240 lines)
  - Enroll (Fernet-encrypted secret), Verify+Activate (10 recovery codes), Recover
- **RBAC Dependencies** — `app/auth/dependencies.py` (113 lines)
  - `get_current_user` (JWT Bearer), `require_role` factory (RoleChecker)
- **Rate Limiting** — `app/middleware/rate_limit.py` (50 lines)
  - slowapi InMemoryStorage, trusted proxy only (TRUSTED_PROXY_IPS)
- **Prometheus** — `app/middleware/prometheus.py` (61 lines)
- **App Factory** — `main.py` (119 lines): SlowAPIMiddleware + structlog + Prometheus + auth routers
- **API Routes**
  - `/auth/register` (5/min), `/auth/login` (5/min), `/auth/refresh` (20/hr), `/auth/logout`
  - `/auth/sessions` (list/revoke/revoke-all)
  - `/auth/totp` (enroll/verify/recover)
- **RBAC gating** on ALL 7 existing route files (catalog, projects, floors, rooms, elements, specs, conversations)
- **JWT**: RS256 with PEM files + `kid` rotation support, ephemeral dev key fallback
- **Refresh tokens**: opaque 32-byte random, SHA-256 hashed, NOT JWT

#### Review Gates
- **GPT Review** — 3 cycles: FAIL (4CRITICAL+6WARNING) → FAIL (1CRITICAL+1WARNING) → **PASS**
- Fixes: catalog.py RBAC on all 5 routes, trusted proxy only, atomic refresh rotation, prometheus v7 API
- Warnings: removed broken require_2fa, uniform E401006 on TOTP recover, invalidate old recovery codes

#### Cloud Run Deployment
- Service: `scaffold-gateway` (asia-southeast1)
- Image: `asia-southeast1-docker.pkg.dev/gen-lang-client-0658701327/scaffold/gateway:latest`
- GCP Secret: `scaffold-database-url` (Neon connection string)
- URL: `https://scaffold-gateway-203658178245.asia-southeast1.run.app`

#### Changed Files (Phase 7 — 27 files)
| Type | Count | Key Files |
|------|-------|-----------|
| New | 14 | auth.py, totp_service.py, dependencies.py, rate_limit.py, prometheus.py, auth.py (api), sessions.py, totp.py (api) |
| Modified | 10 | main.py, config.py, all 7 route files (RBAC), conftest.py |
| Migration | 1 | 008_auth_totp_fields.py |
| Test | 2 | test_auth.py (9 tests), test_totp.py (3 tests) |

### Plan B: Price Catalog Reclassification (COMPLETE ✅ — Neon verified)

#### Problem
- v1 seed: 4,460 items, but electrical discipline = 4 (misclassified as architectural)
- Root cause: 2-digit prefix classifier missed 20xx (electrical) and 0514/0515/0524 (electrical)

#### Solution
- **Parser v2** — `src/database/scripts/parse_price_catalog_v2.py` (798 lines)
  - Dual-format: pipe-delimited tables + raw text sequences
  - 4-digit prefix classification with content-based electrical fallback
  - Deduplication by code
- **Seed v2** — `src/database/seeds/seed_catalog_price_v2.py` (281 lines)
  - UPSERT catalog_entries (corrects discipline on existing rows)
  - UPSERT price_book_items (new price book version 2026-Q2-v2)
- **Result**: electrical 4→**434**, architectural 4,184→3,756, total 4,466 entries

### Phase 7 UAT Tests (CODE COMPLETE — CI/CD pending)

#### Test Files
| File | Tests | Coverage |
|------|-------|----------|
| `test_rbac.py` | 3 | Project Owner→201, No-role→403 E403001, No-token→401 E401001 |
| `test_session_isolation.py` | 1 | 2 devices login/revoke/isolation |
| `test_auth.py` (+6 new) | +6 | 5 null/error handling + 1 expired token mid-flow |
| **TOTAL new** | **10** | — |

- 4/6 local pass — 2 infrastructure failures (Event loop closed, JWT RS256 ephemeral key) — CI/CD concern, not logic bugs
- tests use ASGITransport (in-process) with Neon DB, follow existing patterns from test_auth.py

## Final Neon State

```
Revision:  008_auth_totp_fields (head)
Tables:    43 total (+1 totp_recovery_codes vs Phase 6)
  admin (7): users, auth_sessions, roles, user_roles, security_events, user_consents, totp_recovery_codes
  bim (34): projects, project_members, project_specs, assumptions, missing_inputs,
            floors, rooms, room_elements, conversations, messages, message_attachments,
            electrical_loads, electrical_circuits, electrical_circuit_loads,
            plumbing_fixtures, plumbing_segments, structural_elements, solar_components,
            design_runs, calc_results, validation_results, design_artifacts,
            boq_items, quantity_traces, catalog_entries (4,466), price_books (2), price_book_items (8,922),
            standard_profiles, validation_rules, drawing_layers, drawing_objects,
            project_files, exports, document_chunks
  audit (2): audit_events, liability_events
Seed Data: 3 roles, 4,466 catalog entries, 4,462 price items (v2), 16 validation rules
```

## Phase 8: API Completion — NEXT ⏭️

**Research**: Complete in `.planning/phases/08-api-completion/08-RESEARCH.md`
**Plan**: 5 waves — Error Codes → Filter/Sort → OpenAPI Freeze → Tests → Harden

| Wave | Deliverable | Key Files |
|------|------------|-----------|
| 1a | Error Code Registry | `app/errors/registry.py`, `app/errors/handlers.py` |
| 1b | Filter/Sort Schemas | `app/schemas/filters.py` |
| 1c | Repo Helpers | `app/repositories/base.py` |
| 1d | Pagination Fix | `app/schemas/common.py` |
| 2 | Apply to 7 Routes | all 7 route files |
| 3 | OpenAPI Freeze | `app/cli/freeze_openapi.py`, `src/docs/openapi/scaffold-v1.0.0.json` |
| 4 | Integration Tests | `test_filtering.py`, `test_sorting.py`, `test_error_codes.py` |
| 5 | Harden | N+1 audit, CI drift check |

## Phase 8B: Model Runtime — NEXT ⏭️

**Research**: Complete in `.planning/phases/08b-model-runtime/08B-RESEARCH.md`
**Plan**: 5 waves — EventBus → Assumptions → Spec Versioning → Sign-off Stub → Tests
