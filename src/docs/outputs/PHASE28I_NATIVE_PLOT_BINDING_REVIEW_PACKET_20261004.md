# Phase 28I Native Plot Binding Review Packet

Date: 2026-10-04. Scope: existing tasks 36-37, sections 6.7.11-6.7.12.
Status: LOCAL TRANSPORT FIX VERIFIED / DRAFTING FAIL / NEEDS_EVIDENCE.
Goal remains active; this is not deployed, full-Brief, human or Phase acceptance.

## Authority And Scope

Canonical worktree: D:/Linux_Work/SCAFFOLD_canvas_detail.
Base HEAD: 299a94b6693ba2fc1a2620d8b5be5b0708818763, with inherited dirty edits.
The native verdict commit field identifies that BASE, not a committed/deployed
version containing this repair. Use the exact working-file hashes below.
No changes to source geometry, calculators, DB/auth, export bytes or business
ledger rules in this scoped repair. Inherited edits were preserved.

The Goal attachment and canonical plan sections 6.7.11-6.7.12 require plotting
the audited reopened DWG, actual file/hash consumption and no metadata-only PASS.
LIVE_ACCEPTANCE_TEST_PROTOCOL.md and REVIEW_PACKET_CONTRACT.md still apply.

## Acceptance Contract And Actual Result

| Requirement | Result / evidence |
|---|---|
| Plot reopened/audited DWG, never original DXF | LOCAL VERIFIED: 12 discipline DWGs across canonical/A/B/C; all render-input names/hashes match output DWGs |
| DWG unchanged during plot | LOCAL VERIFIED with before/after SHA/size guards; an actual wrong QUIT answer was caught before a verdict could be written |
| Read actual DWG/PDF/PNG bytes in consumer | LOCAL VERIFIED: builder and independent final binding validator both consumed the 4 actual native packages |
| Reject missing/stale binding, changed bytes, unsafe paths, wrong size/signature, absent/duplicate layouts | 38 negative controls plus 2 clean transport controls in existing golden suite; these fixtures are not AutoCAD acceptance |
| Complete inherited native scenarios/layouts | LOCAL VERIFIED: canonical/A/B/C, 12 discipline plots, 111/111 rendered pages; 81 native assertions true |
| Correct final-job evidence directory | CODE + contract-test verified: --native-evidence-dir native-autocad-evidence; actual deployed job execution remains OPEN |
| No unrelated regression in targeted suites | 136 golden tests and 161 mapper/truth tests pass; no failures/errors/skips in those receipts |
| Every drafting category >=80 | FAIL: B/C E-101 readability 73.57; overall sheet 94.71 does not compensate |
| Native detail/text ink as seen by humans | PARTIAL: two native images inspected; E-602-D01 has clipped/overlapping footer information despite its current generic oracle PASS |
| Same real Chat/Brief -> source -> files -> UI -> native lineage | OPEN: these are freshly generated local synthetic fixture packages, not production UI output |
| Post-roundtrip per-part geometry and full native ink oracle | OPEN: render-input binding is not proof that every curve/part survived or remained visible |
| Full reference/engineer/human closure | OPEN: no final manual editability/engineering sign-off or completed per-instance reference acceptance |

## Reproductions And Repair

1. Initial consumer red test: 11 negative cases unexpectedly accepted, 2 controls
   passed. Receipt consumer-red.xml records the real failure, not invented logs.
2. The existing discipline loop audited/saved/reopened a DWG but plotted sourceDxf.
   It now passes the actual output DWG and its expected post-reopen SHA to plot.
3. Plot records input name/hash/size and rejects drift. The first actual native
   attempt with QUIT _N changed the DWG; guard stopped it. Log shows Core Console
   asks "Really want to discard all changes to drawing?". Correct _Y discards
   in-memory plot/layout changes, leaving audited bytes unchanged. No weakened
   hash check or replacement evidence was used to get the next run through.
4. Builder validates DWG/PDF/PNG bytes, sizes/signatures, safe bounded paths,
   layout inventory, source DXF hashes and exact delivered discipline inventory.
   It includes full native plot binding rows in rendered package lineage.
5. Final consumer independently re-reads artifacts and requires native/rendered
   binding parity and exact native-verdict file hash. It reads the separately
   downloaded native directory; no duplicate evidence copying/upload is needed.
6. Added containment/reparse guards before owned native recursive cleanup.
   Existing unrelated directories and the failed attempt were not deleted.
7. Existing historical native proof with PASS was rejected by the new builder
   for missing reopened-DWG plot binding (A-ARCH.dxf). Historical evidence cannot
   silently satisfy the strengthened current contract.

## Commands And Evidence

Evidence root: scratch/acceptance-runs/phase28i-native-plot-binding-20261004/.
All invoked processes finished; no active native/pytest/builder session remains.

- Generate: py -3 scratch/generate_phase28i_basis_native_evidence.py --output-dir
  scratch/acceptance-runs/phase28i-native-plot-binding-20261004/input
  (4 synthetic source fixtures, real production DXF generator; no AI/DB/cloud).
- Native: scratch/run_native_autocad_gate.ps1, input above, output
  native-discard-corrected, run ID local-20261004-native-plot-binding,
  gateway label local-fixture-not-deployed. AutoCAD 2026 Core Console W.122.0.0
  and installed Poppler were actually used, not a Python drawing substitute.
- Drafting: build_cad_rendered_drafting_evidence.py --package-dir input
  --native-dir native-discard-corrected --output its cad-rendered-drafting-verdict.json.
  Exit 1: all 111 sheets evaluated, B/C E-101 category FAIL retained unchanged.
- Golden: py -3 -m pytest tests/golden/test_live_acceptance_test_contracts.py -q
  --tb=short --junitxml=../../scratch/acceptance-runs/phase28i-native-plot-binding-20261004/golden-regression.xml
  (backend cwd): 136 passed in 5.45 s.
- Truth: py -3 -m pytest tests/services/test_phase28_mep_dxf_mapper.py
  tests/services/test_phase28i_cad_truth_contracts.py -q --tb=short
  --junitxml=../../scratch/acceptance-runs/phase28i-native-plot-binding-20261004/truth-regression.xml
  (backend cwd): 161 passed in 319.54 s.
- Pinned CI Ruff 0.15.22: three changed Python files pass.
- PowerShell AST parser and workflow YAML parser pass; scoped git diff --check passes.
- Final validate_native_plot_bindings called on all 4 actual native/rendered
  package pairs: binding-only PASS, NOT overall final gate PASS.

| Evidence | SHA-256 |
|---|---|
| consumer-red.xml | 0bb51c43d78725cee43d6c7e7dbb7fccdee799f0f6c6cae263579a961eec1dc8 |
| golden-regression.xml | bab31c8617e4096409d036ef7ba394ff602684c3f50a03f91780fbd9d27beb9b |
| truth-regression.xml | 8b0e50078100b3b8d0056997ce3b518488a88ae162adb8e31cec50ba2a152678 |
| native-discard-corrected/native-autocad-verdict.json | c7d5d18918778b5e5537135567c7d2e3742ba5870d1284e1a347e90d2ecc6db9 |
| native-discard-corrected/cad-rendered-drafting-verdict.json | 2e29ca9f9aa971339b7a36e098790efd91213f796082a845a47516ce47e01a6a |

Fresh source package hashes:

| Scenario | ZIP SHA-256 | Actual pages |
|---|---|---|
| canonical | dd8034a40ae333d565134423717bfbabec4f77eaa3b188e565eaa5aef90cbfea | 28 |
| A | 8a5b19fa879238ddca7a3f8014f6f373fd975b858385250c1217b0169df59f50 | 22 |
| B | 3038de32db51978297a6f118a313a4315397dbef6bcb9639d334b9ebf079bf28 | 29 |
| C | 033ae5bb84aa8b4a0b29cbf8baea42e31aa4382ba8d2d5b9cb3d3c983bc5a1b2 | 32 |

## Exact Repair Files

| File | Reason | Working SHA-256 |
|---|---|---|
| scratch/run_native_autocad_gate.ps1 | Reopened-DWG plot input, drift guard, input receipt and owned cleanup bounds | 7658cb36531a937ef5b4fc90dcbf1718a169e89d4093ea937930447e2491d27f |
| scratch/build_cad_rendered_drafting_evidence.py | Actual native artifact validation, source/plot lineage and compact stdout; full report retained | 77bc3a21a58008bdc24761c4d3398d1f33f88222708a6511ce1cf95584126a0b |
| scratch/governance/assert_live_acceptance_evidence.py | Independent binding consumer, verdict hash, separate native directory | ba209d79d1eac641a478a621e15ae1b44cc0b24b835421b9017dfae4a2b034d7 |
| src/backend/tests/golden/test_live_acceptance_test_contracts.py | Red/green runtime mutations and final-job wiring guard | 2a7765b68a296f9b405c3b65b154d411c14f374963a515ef790e56b086984c7e |
| .github/workflows/ci-cd.yml | One CLI argument wiring existing separate native download; no extra artifact | 74e849b30370740376eee9dde5b8b6e6192ea555e01722cf79e0f47d47b64f0e |

The dirty final-gate/test files also contain inherited prior changes; this
packet does not attribute their entire diff to the native repair.

## Cost And Remaining Work

Measured corrected native directory: 37,745,349 bytes, 427 files (~36 MiB),
including all 111 required PNG pages and reports. This is LOCAL disk usage,
not a measurement of total CD storage or a GCS monthly bill. No Actions
upload, GCS write/download, paid cloud test or deployment occurred.
Failed native attempt remains separately retained for diagnosis. Existing
200 MiB/run, $3 target/$4 reservation-stop and other evidence limits remain.
Builder stdout now prints a compact verdict/error/hash summary rather than
the entire per-sheet JSON. The saved full report and every mandatory page
remain retained; this log reduction does not remove required proof.

Next required work:

1. Reproduce B/C E-101 exact small-text/clearance defects from recorded metrics
   and source; add red controls, repair bounded owner, rerun affected native pages.
2. Promote actual native E-602 footer/body clipping and numerical centring to
   independent per-part native PDF/ink predicates. Current generic PASS is too
   weak for that visible defect; do not waive it through a high semantic score.
3. Finish post-roundtrip geometry readback and expected per-view/per-instance
   inventories, including whole-instance omissions and hidden/no-plot details.
4. Complete reference/recipe locks, source gaps and cross-artifact/full-Brief
   proof; only then exact-SHA deployed UI/file-open/native and final user review.
5. Actual GCS-primary/budget ledger proof and full anti-forgery job execution
   remain open. A clean local transport contract cannot close those gates.

Review: Artesia self-reviewed actual code diff, receipts and two native output
images. No Claude/GLM/subagent review invoked, as requested. Overall Delivery:
PARTIAL / DRAFTING FAIL / NEEDS_EVIDENCE; active Goal is not complete.
