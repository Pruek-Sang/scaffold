# Phase 28I Sanitary Schedule Readability And Native Ink

Date: 2026-10-07. Status: PARTIAL_LOCAL / FINAL_NEEDS_EVIDENCE.
Worker/reviewer: Artesia self-review. No external reviewer PASS claimed.
Workspace: `D:/Linux_Work/SCAFFOLD_canvas_detail`.
Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763`.
Inherited dirty worktree preserved; this checkpoint is uncommitted, not deployed.

## Authority And Scope

Approved attachment `2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt`,
canonical `PHASE28I_DETAIL_ACCURACY_CLOSURE_PLAN_20261001.md`, existing tasks
23-27/31/35-38, AGENTS, active 28 SPEC/CONTEXT/28I-PLAN, ROADMAP/STATE,
SECOND_BRAIN_AGENT_OS, BIM Native source-of-truth, CAD quality gate,
LIVE_ACCEPTANCE_TEST_PROTOCOL and REVIEW_PACKET_CONTRACT remain binding.
This bounded work does not close the original 25-row CAD matrix, entire
sanitary discipline, reference-detail score, full Brief journey or LOD350.

## Acceptance Contract

| Requirement | MUST evidence | Result / Remaining |
|---|---|---|
| R1: human fixture/pipe names and full source text | Actual DXF cells; no ellipsis, same aliases/type/room/catalog/DFU/WSFU/qty/system/DN/slope/material/status | LOCAL_PASS; grouped source quantity must already be expanded into singular fixtures |
| R2: readable paper table | Measured font wrapping, row growth, complete row-boundary pagination; >=2.5 mm body, 3.5 mm title; native borders and numeric centers | LOCAL_NATIVE_PASS for canonical TEST P-601/P-602/P-602-02 |
| R3: independent source oracle | Wrong name/value/room/catalog/quantity/unit, missing/duplicate/hidden/small/clipped cells and headers, changed/missing warning fail | LOCAL_PASS, including five actual delivered-ZIP controls |
| R4: actual native ink | Reopened DWG plot, actual PDF embedded glyph outlines and grid coordinates, title-frame printer registration; no table-to-itself scale fitting | LOCAL_NATIVE_PASS: 320 text checks across three schedules; actual cap-height minimum 2.5 mm |
| R5: live promotion | Existing file-open reader enforces R1/R3; native builder emits R4; final consumer re-reads actual ZIP/PDF and rejects omitted/forged/stale receipts | LOCAL_WIRING_PASS only; cloud/deployed execution still NEEDS_EVIDENCE |
| R6: unrelated truth and cost | Six source proofs byte-identical; exact native hashes and sizes; no additional export per oracle or cloud upload | LOCAL_PASS for measured baseline; monthly bill/WIF/CD roundtrip remains OPEN |
| R7: takeoff/endpoints/BOQ/full closure | Independent source route endpoints, levels, plan/vertical/installed 3D lengths, BOQ basis; live UI/isolation/cleanup and human edits | OPEN; readable table cannot substitute for missing engineering facts |

## Reproduced Failures And Implementation

Initial P-601 used abbreviated type codes and long source room text was cut
with `...`: two actual red requirements before repair. Measured pure
`sanitary_schedule_presentation.py` now reserves A3 paper bands, keeps full
names, wraps long descriptions/catalog strings, grows rows and emits complete
continuations. Numeric fields must remain one readable line; oversized digits
produce a clear field/source error instead of wrapping or font compression.

P-601 includes fixture reference/name, floor, room, selected catalog, singular
qty, connection sizes, DFU/WSFU and source status. P-602 uses full pipe system,
DN and explicitly percent-labelled slope, source direction/material/status.
Missing catalog names remain visibly pending, not fabricated product names.
Selected `catalog_ref` is preserved by the existing fixture model/mapper;
conflicting persisted/model selection fails. No catalog product or price is
selected by the renderer. Four obsolete unused abbreviation helpers were
removed only after confirming no code/test callers.

`discipline_dxf_package.py` draws editable MTEXT and native closed cell
borders. Internal NTS presentation-bay denominator 100 converts 250 model mm
text to 2.5 paper mm. This is not an engineering drawing scale, pipe length,
house geometry change or title-only scale adjustment. Plans/details keep
their source geometry/scales; schedule title correctly says NTS.

Independent `cad_truth_gate.py` derives expected values from frozen source,
not the placement plan. It reads actual serialized text, border envelopes,
visibility, paper height and centers. A later red pass exposed eight real
holes: hidden/missing/wrong/small headers, missing/hidden/false takeoff warning,
and split oversized numeric values. These now fail; every continuation must
repeat complete headers and the visible unapproved-takeoff note.

Final self-review reproduced a ninth numeric defect: generic `:g` formatting
silently changed source WSFU `1.234567` to `1.23457`, while the old oracle used
the same six-significant-digit normalization. A real red regression now locks
all source significant digits. Decimal textual formatting retains the source
value without renderer-owned rounding; the independent oracle compares that
value. If it cannot fit at readable height, generation fails clearly instead
of splitting digits, shrinking the font or silently rounding engineering data.

Native `sanitary_schedule_native_proof.py` reuses the existing embedded-font
glyph reader, measures actual PDF ink and grid, checks complete header/title/
note inventory, overflow, minimum cap height and numeric X/Y centers <=0.5 mm.
It registers printer origin from the separate paper title frame. The first
native reader incorrectly excluded first glyph origins with positive left
bearings; allocation-envelope repair retained actual ink bounds, not weaker
text matching. Initial diagnostic utility invocations also exposed local
sheet-dictionary/pdf-hash key adapter errors; repaired before final receipts.
Synthetic mechanics tests are labelled synthetic, not native acceptance.
An additional hidden PDF optional-content-layer control already failed
correctly under the glyph extractor and required no production relaxation.

## Existing Pipeline Wiring

- Existing export renderer: `dxf_generator.py` -> pure schedule presentation
  -> existing package contract/pages/gaps -> discipline renderer. No new API.
- Existing `verify_cad_package_truth` -> `build_discipline_cad_truth_report`
  -> independent `printed_source_cells` checks. Deployed file-open's
  `TestDXFExport.test_flr_plan_dxf_opens_and_has_content` already calls this
  on delivered bytes, including spec/run/export hash joins.
- Existing `build_cad_rendered_drafting_evidence.py` produces
  `native_sanitary_schedule_cells` in scenario and package receipts, propagating
  errors to FAIL. Uses the same source ZIP/native PDF, not new generation.
- Existing final `assert_live_acceptance_evidence.py` calls
  `validate_native_sanitary_cells`: complete discipline join, actual ZIP/member/
  PDF hashes, safe paths and recomputed complete cells. Shared bounded transport
  validation preserves the existing electrical panel reader/control contract.

No orchestration/calculator, PDF/XLSX business logic, authorization, generation/
download endpoint or DB migration was changed in this slice. Canvas/Files
workflow and actual cloud execution have not been proved by these local tests.

## Verification

Pure test commands used isolated Python 3.11.9 and `SCAFFOLD_SKIP_DB_SEED=1`.
This is not database or live user-path evidence.

- Initial readability red: 2 FAIL, `sanitary-schedule-readability-red-20261007.xml`.
- First full MEP/truth/source regression: 253 PASS in 363.50s,
  `sanitary-schedule-regression-first-20261007.xml`; predates final header/native
  strengthening. Includes the existing generated-package/variation checks.
- Header/warning/numeric red: 8 FAIL / 16 PASS,
  `sanitary-schedule-header-red-20261007.xml`. Repaired targeted set: 27 PASS.
- Native PDF mechanics: 10 PASS initially; hidden PDF layer control 1 PASS.
  These test actual embedded font/grid mechanics on synthetic PDFs.
- Existing electrical + new sanitary producer/consumer mutations: 32 PASS,
  `sanitary-schedule-live-consumers-first-20261007.xml`.
- Precision red: 1 FAIL, `sanitary-schedule-precision-red-20261007.xml`.
- Final source/truth/live-consumer regression: 356 PASS, no skips, 31.81s,
  `sanitary-schedule-final-reader-regression-fourth-20261007.xml`.
  Earlier intermediate reader regressions 354/355 PASS are not added to this count.
- Scoped Ruff on 17 changed source/test/helper files PASS; `git diff --check`
  PASS (existing CRLF conversion warnings only).
- Genuine current canonical TEST export: AutoCAD AUDIT -> DWG -> reopen/AUDIT
  -> plot A9/E9/P11 = 29 pages, zero native AUDIT errors. Existing scale/drafting
  reader PASS all29. This is NOT a deployed real full-Brief acceptance run.
- Current actual schedule ink: P-601 92, P-602 162, P-602-02 66 checks; zero
  errors, minimum actual cap height 2.5 mm. Agent viewed all three pages.
- Bound local diagnostic: delivered truth 100/PASS; five changed source-cell/
  header/warning ZIP controls FAIL, four final-consumer baseline/forgery controls
  meet expected results; all six source proofs byte-identical to before ZIP.

## Artifacts And Hashes

Native root: `scratch/acceptance-runs/phase28i-sanitary-schedules-20261007/native/`.
Current ZIP: sibling `packages/PT-CAD-QC-001_FLR-PLAN-DXF_local.zip`.

| Artifact | SHA-256 |
|---|---|
| Before ZIP (presentation-isolation baseline) | `8ec02ff0d7747d6b6d1293847bc8881540285389eb17d6c672c18fa175073f41` |
| Current ZIP, 291,909 bytes | `a52736085cae59c088548357591076121df6a5f2fa92d1be69d55ec76f3d742e` |
| Current P-SANITARY.dxf | `77bd95e5964264e7354944ce9aaa130f6aa8430793cf989e4f3b8cfa2669f98b` |
| Actual native P PDF | `277b2bbb7ad82be30de793beeb21f35a4e404a851c9651a6cb4f417f178122c0` |
| `scratch/sanitary-schedule-bound-receipt-second-20261007.json`, 285,389 bytes | `3991e19d34b0fe702eafd0040aa846e8ac8225daadd9af47767f0c4f35f93136` |
| `scratch/sanitary-schedule-native-ink-second-20261007.json`, 411,222 bytes | `dfe137e564bed3f515a725288df3cc11b4b16a9e5d0ede06a5538fc68995ca35` |

Receipt contains per-artifact native hashes, six before/after proof hashes,
all actual source/printed checks and mutation diagnostics. Before images:
`scratch/acceptance-runs/phase28i-presentation-isolation-20261007/native/p-sanitary-rendered-layouts/layout-07.png`
and `layout-08.png`. After images: current native `p-sanitary-rendered-layouts/`
`layout-07.png`, `layout-08.png`, `layout-09.png`; before/after use the same
A3 native plotted size. Current P PDF contains every actual tab in order.

Working file hash anchors (not a committed-SHA acceptance claim):
presentation `509b298c75c93f80ddd3c8acf9151e6857e42dc74cea5c12db4e3777d99ba868`;
native reader `6f802df727aa4872ad04d3eb61af97c2af0ebf67469a9b5d93eaceca20b752b0`;
truth gate `cfff9d2d05f600b12e5d3a98bc6e0a458107e712a58c292bb55e718aac669201`;
discipline renderer `e53067e0986077132fbe8f2c84ddb591b41a505017a822c3c731de4515dad8ee`;
native producer `489bcce6f7afdf5d8fb3709556b7af7cff52579e5423bd48296ae17792bb5177`;
final consumer `6207163c3da88eec33664f33f29cf379944afd878e0e5d2a8af3dee9e86ae823`.

## Cost And Closure Limits

Bound current native artifacts: 6,874,915 bytes. Source ZIP: 291,909 bytes.
Two final compact diagnostic receipts: 696,611 bytes. Earlier red/intermediate
receipts and previous native baseline are retained locally, not duplicated in
cloud evidence. Actions upload 0 bytes, GCS upload 0 bytes; no dispatch/deploy.
These are measured local sizes, not a monthly billing or hard-cap guarantee.
Existing 200 MiB/run and $3 target/$4 stop controls remain binding.

Confirmed source gap remains: current sanitary route adapter emits z=0 vertices
and the 2D segment model cannot prove installed vertical/3D length. P-602
therefore declares endpoints/takeoff/BOQ verification missing. Do not hide the
gap, manufacture elevations or infer takeoff from an NTS diagram. P-401 branch/
level/termination connectivity, full source completeness, all per-part reference
requirements, exact-SHA deployed UI/Files/download/isolation/cleanup, full
variation/native/human edits and final engineer review remain mandatory OPEN.

GLM primary review: NOT_RUN (user directed self-review).
GPT secondary verification: this documented self-review, not external PASS.
Opus UX review: NOT_RUN; no frontend change here.
Delivery: LOCAL_PARTIAL / NEEDS_EVIDENCE, full Phase 28I goal remains ACTIVE.
