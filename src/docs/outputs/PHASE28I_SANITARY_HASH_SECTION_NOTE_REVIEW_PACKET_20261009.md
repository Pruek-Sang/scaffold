# Phase 28I Sanitary Persistence And Section Notes Review

Date: 2026-10-09. Worker/self-reviewer: Artesia.
Worktree: `D:/Linux_Work/SCAFFOLD_canvas_detail`.
HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`, inherited dirty worktree.
Full goal ACTIVE; acceptance NEEDS_EVIDENCE. No commit/push/deploy/upload.

## Authority And Acceptance

Read with AGENTS, Phase28 SPEC/CONTEXT/28I-PLAN, STATE/ROADMAP, the mandatory
pasted attachment, canonical detail plan, Native DXF composition, CAD quality,
LIVE_ACCEPTANCE_TEST_PROTOCOL and REVIEW_PACKET_CONTRACT. The existing25-row
CAD matrix and every Ref80/same-run/cloud/human gate remain applicable.
The preceding sequencing discussion made no product progress; this turn
reproduces actual retained failures and changes their authoritative evidence.

| Requirement | Evidence | Status |
|---|---|---|
| Preserve calculator values and reject altered evidence | Same-prompt sanitary aggregate outputs are equal before/after. Existing arithmetic/metadata mutation controls retained; old invalid source still FAIL | LOCAL_ONLY |
| Hash survives persistence | Red-before1 FAIL; current calculator81 PASS. Actual calc-results API, generator source and delivered ZIP independent audits match every field after JSON serialization | LOCAL_ONLY |
| Visible, separate section warnings | Red-before2 FAIL; current40 focused PASS includes source slab/joinery/stair and normal/missing-font cases. Real A-501/502 native plots each drafting100, zero text collisions/small text/clipping | LOCAL_ONLY |
| Independent detector rejects regression | Reintroducing text overlap in the actual A-501 changes collision pairs0 ->1 without changing source tags | LOCAL_ONLY |
| Physical scale, editable native bytes | Exact API ZIP native35 clean open/AUDIT/save DWG/reopen/AUDIT/plot; independent A/E/P/S native scale PASS. A-501/502 remain1:75 | LOCAL_ONLY |
| Every mandatory sheet/category >=80 | E-201/E-202/P-211/P-212 drafting FAIL; auxiliary quality11 categories FAIL | FAIL |
| Ref80/source completeness/full documents/live/human | Missing slab and section opening-assembly source stays visible. No full PDF/XLSX/BOQ/Canvas/Files browser isolation or human edit acceptance | OPEN |

Drafting100 is not Ref80 or engineering approval. Both section PNGs were
visually inspected: readable separate notes, but sparse roof/host assemblies
and missing source slabs remain. Do not invent thicknesses or hide warnings.
NTS structural rows retaining their scale policy are not structural certification.

## Root Causes And Changes

1. `sanitary_document.py`: resolved WSFU demand curve uses float keys. Python
   hashes numerically sorted keys; JSON/JSONB converts them to strings, whose
   lexical ordering differs. Reproduction rebuilt the actual source manifest:
   before JSON hash `faad616860aaee430bcaac43a164c60f73149f07162c4f2d2d4981c4a6253107`,
   after JSON `9e63cf7031fb8dd6ce36e2613e597d6b39a802e075ff8323cf904d44e3acae6e`.
   The producer now freezes only the evidence curve's keys as strings BEFORE
   hashing. Numeric calculator profiles, formulas, values and the verifier are
   unchanged. No fallback hashes, silent rehashing or repair of historical runs.
2. `dxf_section_elevation_views.py`: slab gap and foundation projection notes
   used unrelated fixed positions. Share measured source-note rail mechanics
   with elevation warnings; include slab/opening/stair/projection captions,
   reserve4mm below geometry and1.5mm between real font bounds, min2.5mm plotted
   text. Slab warnings identify floor numbers. Recompute contributor bounds.
3. `discipline_dxf_package.py`: refit each section's rail at its FINAL viewport
   scale during existing normalization. Geometry and engineering source are
   not moved or promoted. Elevation behavior remains covered by full regression.
4. Existing calculation tests now verify JSON roundtrip. Existing real DB/API
   roundtrip now checks independent persisted calculation truth, exported truth
   and generator-input truth, not download alone. Native JSON arrays are
   compared after JSON serialization; every field/hash/value remains asserted.
5. Existing architectural test module gains compound section notes including
   missing-font fallback, actual bbox gaps and source immutability. The1e-8mm
   comparison epsilon only handles -199.99999999999997 versus -200; it does not
   reduce the200mm model /4mm paper clearance.
6. `scratch/review_sanitary_section_checkpoint.py` binds all current evidence,
   exercises actual-sheet negative control, verifies exact project cleanup and
   shuts down only the owned isolated PostgreSQL cluster.

## Verification

| Terminal result | Receipt |
|---|---|
| Sanitary/calculation81 PASS | `scratch/sanitary-json-hash-fixed-20261009.xml` |
| Focused sections/elevations40 PASS | `scratch/section-note-rail-fixed-final-20261009.xml` |
| Independent CAD/calculation/sanitary/annotation327 PASS | `scratch/sanitary-section-truth-regression-20261009.xml` |
| Full architectural169 PASS303.72s | `scratch/section-note-architecture-regression-20261009.xml` |
| Actual Brief/DB/API/download1 PASS159.10s | `scratch/canonical-api-sanitary-section-final-db-20261009.xml` |

These suites overlap; do not add their totals as distinct coverage. None of the
current suites has failures/errors/skips. Red receipts remain separate. The
first actual API run failed test equality on tuple/list representation; forensic
JSON-normalized comparison showed exact report equality, then a fresh actual
run verified the corrected assertion. That first failed run is NOT a PASS.
Ruff on7 changed files and scoped git diff whitespace checks PASS.

Exact authoritative receipt:
`scratch/sanitary-section-checkpoint-20261009.json`,722,978bytes, SHA256
`54e3f71f1d60f880365392f050aac22dcddb604062bb6dc0f678662a64542d02`.
All7 bound working-file hashes were revalidated after receipt creation.

Exact actual API ZIP:
`scratch/canonical-api-sanitary-section-final-db-20261009/test_phase28i_two_floor_brief_0/package.zip`,
SHA256 `fc6e1494143cb14cd4276d69d7f2e0fff9879eb6746c95632aa371f4a25e5e8c`.
Project `e94ee75b-1ef0-40f5-977d-86121cfe0010`;
spec `2f13569d-026f-444b-8a35-3de60a1fd988`;
run `f2e80d67-b887-489b-a42d-6624c5a33be9`;
export `50b8c4c9-e562-4158-90c1-c00d02a62cab`.

Native root: `scratch/acceptance-runs/canonical-api-sanitary-section-native-20261009`.
Source DXF, clean AUDIT logs, DWG, reopen logs, PDF and all35 PNG hashes verified.
Changed section PNGs: `a-arch-rendered-layouts/layout-7.png` (A-501) and
`a-arch-rendered-layouts/layout-8.png` (A-502). Not image-generated substitutes.
Independent calculation truth PASS: electrical22, sanitary1, structural1,
BOQ99 formulas. Authority/formula review remains NEEDS_REVIEW, not signed approval.
These are separate actual runs of the same prompt, not byte-identical source
packages or a complete source-geometry before/after truth diff.

## Cost, Cleanup And Next Action

Logical local bytes measured after completion, including the failed API retry:
native115 files16,821,378bytes; first API5 files4,300,018bytes;
final API5 files4,300,651bytes. This is not global usage or monthly billing.
Actions/GCS uploads0, cloud dispatches0, deploys0. No required proof discarded.
Both exact owned project IDs remaining0; owned PostgreSQL stopped and loopback
55439 closed. No other projects/database/service touched.

Next: actual dense E power labels still choose the least conflicting of eight
offsets even when that winner has nonzero conflicts (`_reflow_power_annotations`).
Reproduce and replace that unresolved placement without moving source devices,
shrinking fonts, omitting labels or lowering oracle thresholds. Also inspect
P-211/212 native composition/readability and the RCP architectural underlay gap.
Then full variation/Ref/same-run PDF-XLSX/live/isolation/human gates before deploy
acceptance and closure. LOD350 implementation remains separate after28I closure.

External GLM/GPT/Opus provider review NOT_RUN per user restriction; Artesia
self-review completed. Delivery status PROGRESS_ONLY/NEEDS_EVIDENCE.
