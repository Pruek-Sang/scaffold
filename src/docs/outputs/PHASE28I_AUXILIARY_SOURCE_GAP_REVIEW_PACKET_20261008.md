# Phase 28I Auxiliary Source-Gap Review Packet

## Task Identity

- Worker: Artesia; date: 2026-10-08.
- Worktree: `D:/Linux_Work/SCAFFOLD_canvas_detail`; branch:
  `codex/phase28-engineer-ready-cad`.
- Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`.
- The working tree has 466 changed/untracked entries at this checkpoint,
  including inherited work. No wholesale staging, reversion or new worktree.
- Scope: original 28I-36 oracle/detail acceptance and 28I-38 evidence tracking.
  This repairs source-incomplete false PASS, not the missing engineering data.
- Delivery: LOCAL_PARTIAL / NEEDS_EVIDENCE; full goal remains ACTIVE.
- Previous goal work yielded concrete terminal regression evidence (591/5),
  which changed the next action; this continuation repairs the diagnosed gate
  and produces final current evidence, not a status-only wait.

## Authority References

Read the current worktree `AGENTS.md`, `.planning/ROADMAP.md`,
`.planning/STATE.md`, Phase 28 SPEC/CONTEXT/28I-PLAN,
`src/docs/SECOND_BRAIN_AGENT_OS.md`,
`src/docs/SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md`,
`src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` section 12,
`src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`, and
`src/docs/governance/REVIEW_PACKET_CONTRACT.md`.

Approved closure authority remains
`src/docs/outputs/PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md` and the
user attachment `C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`.
Section 8 makes truth a prerequisite, not a score discount. Reference-detail,
native, live, human and cross-artifact gates remain separate and mandatory.

## Acceptance Contract

| ID | Requirement | Level |
|---|---|---|
| R1 | Source gaps cannot pass by averaging unrelated semantic points | MUST |
| R2 | Read actual DXF statuses/gap markers; a verified manifest cannot override them | MUST |
| R3 | Hash-checked SLD source fields identify unresolved panel/service inputs independently of exported tags | MUST |
| R4 | Original CAD Quality and existing live loader return recomputed failed-sheet diagnostics, not forged embedded PASS | MUST |
| R5 | Genuine retained CAD/native bytes stay immutable; source/calculator/renderer contracts are not changed to manufacture completion | MUST |
| R6 | Full requested Brief/source inventory, native/reference detail, UI/Files/Download/isolation, human edits and exact-SHA deployment | MUST for Phase closure; OPEN |
| R7 | LOD350 implementation, invented roof/opening/panel values, new generation APIs or relaxed thresholds | NON_GOAL |

## Changed Files

| File | Ownership in this slice |
|---|---|
| `src/backend/app/services/generators/drawing_sheet_scorecard.py` | Hard-fail unresolved source; recognize existing derived entity statuses; reject missing unconditional footprint/access/roof criteria; list unresolved SLD source fields and failed-sheet details |
| `src/backend/app/services/generators/cad_quality.py` | Narrow change: local contract diagnostics/errors use recomputed output; preserve inherited unrelated changes |
| `src/backend/tests/services/test_phase28_architectural_dxf_views.py` | Extend existing source-gap/anti-forgery tests and correct proven outdated PASS expectations |
| `src/backend/tests/services/test_phase28_mep_dxf_mapper.py` | Preserve parity/symbol/connection assertions; reject source-incomplete SLD; report field-specific and malformed-status failures |
| `scratch/inspect_auxiliary_source_gaps.py` | Read-only retained ZIP/native audit/hash binding and current parser receipt |
| `scratch/inspect_sld_source_gaps.py` | Diagnostic reuse of the four existing SLD scenarios; no saved CAD or cloud work |
| This packet and plan checkpoint | Record actual failures, scope and open gates |

## Reproduced Defects And Repair

1. ELEV-SOUTH previously scored 85.71/PASS although roof profile and source
   assemblies were missing. A five-point source deduction was not a hard gate.
2. Real RCP/section/SLD source gaps similarly survived old weighted scoring.
   Missing `_GAP` markers and conflicting DXF source statuses now fail.
3. Removing actual site footprint/access entities, updating entity count and
   claiming verified source still passed the old semantic threshold. These
   unconditional criteria now fail independently of the claimed status.
4. Four existing SLD cases score 92.86 but lack bus rating, usable ways,
   module capacity and a physical way map. Three also lack main poles. The
   explicit CT/4-pole case still lacks panel source; CT presence is not PASS.
   Failures now name `electrical_source_unresolved:panel_basis.bus_rating_a`
   and each other actual field. A forged verified sheet summary cannot erase
   those failures. Existing actual-device, connection, solar, CT and workbook
   checks remain intact.
5. CAD Quality's anti-forgery gate already failed forged proof, but its
   local-contract diagnostic incorrectly trusted embedded PASS. Both now
   report recomputed failures, including actual entity handles/gap markers.
   The existing live file-open loader is exercised locally on the same bytes;
   that is not a production UI/live test.
6. Self-review exposed a new malformed-status TypeError; None/object/list and
   unknown status controls now receive field-specific FAIL rather than crash.

An over-broad intermediate attempt to hard-fail every legacy marker group
was rejected during regression review. Those groups include conditional
openings and hip lines. A genuinely blank facade or mono roof cannot acquire
fake geometry just to pass. Existing derived statuses such as `brief_derived`
and `calculated_from_site_boundary` remain recognized explicitly, not through
an unrestricted prefix. Actual source-inventory/detail truth is still a
separate gate; semantic PASS is not whole-sheet/reference acceptance.

## Evidence Matrix

| Requirement | Evidence | Status / gap |
|---|---|---|
| R1/R2 | Genuine export plus six summary-status controls, five DXF-status controls, three gap-marker controls, two deleted-site-feature controls, removed roof/gap-note control | LOCAL_ONLY; no averaged or declared-away source PASS |
| R3 | Four existing actual SLD exports; CT verified-summary control; eight malformed field/layout status controls using the same CT export | LOCAL_ONLY; source values themselves remain missing |
| R4 | Rehashed forged embedded scorecard; actual public verifier and existing live loader both report actual failed layouts | LOCAL_ONLY; not a deployed invocation |
| R5 | Two immutable native TEST ZIPs; 77 file bindings; seven source/adapter file hashes unchanged from previous XYZ checkpoint | LOCAL_ONLY; no new native generation or engineering-value change |
| R6 | No exact-SHA deployment, complete user Brief or human sign-off in this slice | NEEDS_EVIDENCE |

## Verification Log

Python: `scratch/tooling/phase28i-checks/Scripts/python.exe` with
`SCAFFOLD_SKIP_DB_SEED=1`; standalone readback uses `PYTHONPATH=src/backend;src`.
These are pure/source/export regressions, not real DB acceptance.

| Receipt under `scratch/` | Result / meaning |
|---|---|
| `auxiliary-source-gap-red-20261008.xml` | Reproduced original false-green elevation |
| `auxiliary-source-reader-red-20261008.xml` | Reproduced incorrect forged-PASS local diagnostic |
| `auxiliary-source-final-regression-20261008.xml` | 591 PASS / 5 FAIL; five proven outdated expectations, not ignored failures |
| `auxiliary-electrical-source-fields-red-20261008.xml` | Four FAIL: source fields not individually diagnosed |
| `auxiliary-mandatory-geometry-red-20261008.xml` | One FAIL: actual deleted footprint still PASS |
| `auxiliary-source-malformed-status-red-20261008.xml` | One FAIL: malformed field status raised TypeError |
| `auxiliary-source-final-focused-green-20261008.xml` | Seven PASS; precedes final malformed-status control/fix |
| `auxiliary-source-complete-regression-20261008.xml` | Final four-file regression: 596 PASS / 0 FAIL / 0 ERROR / 0 SKIP, 565.042 seconds |

Final command covers existing architectural DXF views, Phase28I truth
contracts, MEP DXF mapper and golden live-acceptance contracts. Counts overlap
earlier runs; do not add them as unique coverage. No skip/xfail, deleted
sentinel, lower score, fake native output or additional Cartesian matrix.
Ruff over six owned Python files and scoped `git diff --check` pass.

```powershell
$env:SCAFFOLD_SKIP_DB_SEED='1'
.\scratch\tooling\phase28i-checks\Scripts\python.exe -m pytest src/backend/tests/services/test_phase28_architectural_dxf_views.py src/backend/tests/services/test_phase28i_cad_truth_contracts.py src/backend/tests/services/test_phase28_mep_dxf_mapper.py src/backend/tests/golden/test_live_acceptance_test_contracts.py --junitxml=scratch/auxiliary-source-complete-regression-20261008.xml -q
```

Final result: exit 0, 596 tests, zero failures/errors/skips. Local Python is
3.11.9; the workflow's Python 3.12 execution is still mandatory and unproved
for this patch. Code-contract coverage does not certify interpreter parity.

## Visual And Runtime Evidence

Current final checkpoint:
`scratch/auxiliary-source-final-checkpoint-20261008.json`, 131,982 bytes,
SHA-256 `6ea4af0865b57b6d744c9ec2a166088b2defe1b1a1c3fbf2c279370c645e58c9`.
It binds 16 current working-file hashes, final JUnit and complete CAD Quality checks.
It does not rewrite historical proofs or replace their old algorithm output.
Final JUnit SHA-256 is
`386fee464c781ffcf4e48ca093773dc2ba2e1f7c8aee872970d0b0427ac49dd9`.
All 16 file hashes were independently rechecked after the terminal test run.

| Retained TEST ZIP SHA-256 | Current actual result |
|---|---|
| `a0188d7edaf8905776004cbf53e34f324920aa2a4c9bf4415fdc8a782ec7b0a6` | CAD Quality FAIL: E-SLD, RCP-F1, SECTION-A-A, all four elevations, RCP-F2. Five of these previously scored PASS. 44 native file bindings checked |
| `bba8a05011ddb847c9d8d702aa85d3e37de23213fa52e3297994e0cb654ed3ff` | CAD Quality FAIL: RCP-F1/F2 and ROOF-PLAN source drainage/structure gaps. RCP-F1/F2 previously scored PASS. 33 native file bindings checked |

Bindings include delivered DXF, DWG, open/reopen AUDIT logs, native PDF and
each layout PNG. Plot input must hash to the reopened DWG. These are 77
file bindings across two fixtures, not 77 sheets or new native executions.
Historical scorecard anti-forgery mismatch is expected because old embedded
proofs are preserved and the current algorithm differs; the actual missing
source is reported separately, not inferred from that mismatch.

Inspected both actual A-401 native `layout-6.png` images. The XYZ scenario
visibly has unresolved roof/opening/storey notes; the joinery-source scenario
has tile courses, fascia, frame/glazing and level detail. They have different
model inputs, FFL and scale: not same-source numeric before/after, not an
80-percent reference/detail verdict, not live full-Brief output. North/west
blank facades cannot be filled with invented windows.

## CAD Quality Matrix Coverage

All 25 original rows remain required; no current committed/deployed proof.
Owner A = Artesia/28I; engineer sign-off is separate. The delivery receipt
rechecks retained TEST bytes, not the complete scenario matrix.

| Requirement | Doc row | Code / limit | Current parser evidence | Live/post-deploy | Status | Owner |
|---|---|---|---|---|---|---|
| AC1024/mm | 1 | Version/unit predicates | Retained XYZ checks PASS | None | LOCAL_ONLY | A |
| Canonical layers | 2 | Canonical layer predicate | Retained XYZ PASS | None | LOCAL_ONLY | A |
| Audit XDATA per floor | 3 | Source/dim XDATA; not every audit field | Partial current checks | None | PARTIAL_SHALLOW | A |
| Manifest lineage | 4 | DrawingSet/member hash joins | Retained XYZ PASS | None | LOCAL_ONLY | A |
| Building != run | 5 | Identity comparison | Retained XYZ PASS | None | LOCAL_ONLY | A |
| Contiguous floors | 6 | Floor joins exist | No dedicated full-row receipt here | None | NEEDS_TEST_PROMOTION | A |
| Viewport == scale label | 7 | Existing scale predicate | Retained XYZ PASS; no changed renderer | None | LOCAL_ONLY | A |
| Scale bar | 8 | Existing paper-bar predicate | Retained XYZ PASS; previous native measurement unchanged | None | LOCAL_ONLY | A |
| Dimension count >=4 | 9 | Dimension emission | All required counts not independently renewed | None | NEEDS_TEST_PROMOTION | A |
| Dimension tolerance | 10 | Source-map/ID reader | Partial mapping proof | None | PARTIAL_SHALLOW | A |
| DIMSTYLE locked | 11 | Resolution != complete style lock | Resolution PASS only | None | PARTIAL_SHALLOW | A |
| Arrowheads | 12 | Conventions exist | Dedicated row proof not renewed | None | NEEDS_TEST_PROMOTION | A |
| Layer lineweights | 13 | Canonical lineweight predicate | Retained XYZ PASS | None | LOCAL_ONLY | A |
| Title block fields | 14 | Floor/auxiliary title predicates | Retained XYZ PASS | None | LOCAL_ONLY | A |
| Source-status enum | 15 | Enum separate from resolved-source truth | Allowed enum PASS; actual unresolved source hard FAIL | None | LOCAL_ONLY | A |
| Product PDF/DXF scale | 16 | Shared reader exists | Product floor PDF not paired here | None | PARTIAL_SHALLOW | A |
| Product PDF/DXF dimensions | 17 | Dim-ID join exists | Complete paired dimension proof absent | None | NEEDS_TEST_PROMOTION | A |
| PDF mojibake | 18 | Fonts/parser exist | Thai/native review not renewed | None | NEEDS_TEST_PROMOTION | A |
| Combined no stacking | 19 | Existing view isolation | Not complete combined-mode audit | None | PARTIAL_SHALLOW | A |
| Fail-closed verdict | 20 | Recomputed current/live-loader diagnostic | Forged source/PASS and actual gaps rejected | None | LOCAL_ONLY | A |
| A6 sections | 21 | Existing source renderer/truth | SECTION-A-A actual assembly gap FAIL | None | FAIL_CONTRACT | A |
| A7 roof | 22 | Existing source roof/solver | XYZ missing profiles; joinery drainage/structure unresolved | None | FAIL_CONTRACT | A |
| X3 setbacks | 23 | Existing site branch | No complete surveyed-site proof | None | PARTIAL_SHALLOW | A |
| DIMSCALE per layout | 24 | Style resolution not sufficient | Full row proof absent | None | NEEDS_TEST_PROMOTION | A |
| Visual live gate | 25 | Existing Playwright flow | No current deployed UI execution | None | SEPARATE_GATE_NOT_CAD_QUALITY | A |

## Cloud State And Cost Ledger

Read-only GitHub inspection on 2026-10-08 found:

- RAG Golden Eval `36942870725`, old deployed SHA `e3b21e88...`, created
  2026-10-01T23:49:57Z: actual runner/auth/gcloud/discovery steps succeeded;
  golden eval failed. This proves compute executed then, not current quota,
  CAD acceptance or availability for the uncommitted patch.
- Current-base CI `36435624073` remains terminal failure (September 28).
- Latest CD remains `35531992011` (September 20), not this working patch.
- No new dispatch/deploy/upload; no broadened WIF, billing change or public
  repository conversion. Current budget/artifact capacity not established.

Commands: `gh run list`, `gh run view 36942870725 --json jobs,headSha,conclusion`,
and read-only check-run annotations. No usage logs containing secrets or
customer prompts were copied. The scheduled run is not a CAD test or a pass.

Owned final checkpoint is 131,982 bytes. The 20 auxiliary JUnit/readback
receipts total 784,018 bytes including intermediate failures; all native
packages reused, not duplicated/uploaded. New native
executions=0; Actions/GCS upload bytes=0; new cloud jobs=0. No statement about
the actual production bill is made. Original 200MiB/run/$3-target policy and
all required proof remain intact.

## Known Risks

- Additional legacy false-greens may exist outside this bounded slice. Missing
  marker presence alone is not a full geometry/visibility/source oracle.
- Historical output is not silently regenerated. Old scorecards fail current
  anti-forgery equality and need a new explicit run before new acceptance.
- Source service/panel/roof/ceiling/opening inputs must be resolved upstream;
  changing PASS expectations does not supply those facts.
- File hashes identify local dirty state, not an immutable deployed commit.
- The intermediate blanket marker gate was not shipped; conditional geometry
  still requires inventory-based applicability and independent detail review.

## Unverified Items And Delivery

OPEN: complete requested house Brief/DB inventory, real fixture connectivity,
installed takeoff/BOQ, per-reference detail >=80 on each mandatory sheet/category,
product PDF/XLSX/Canvas/Files parity, full native variations, human edits,
exact-SHA cloud/UI/isolation/cleanup, GCS/WIF/cost roundtrip. No missing datum
is replaced by a guessed value. No whole Phase, LOD or construction approval.

GLM primary: NOT_RUN (user-directed self-review).
GPT secondary: self-review only; no external reviewer PASS.
Opus UX: NOT_RUN; no frontend edits.
Delivery: LOCAL_PARTIAL / NEEDS_EVIDENCE. Keep the original goal ACTIVE.
