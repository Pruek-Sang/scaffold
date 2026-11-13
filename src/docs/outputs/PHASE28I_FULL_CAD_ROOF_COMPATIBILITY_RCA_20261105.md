# Phase28I Current Full Lane Failure RCA - 2026-11-05

## Evidence And Freeze

Actual full current CAD runner session81731,8partitions/max2workers.
Partition2terminal:3FAIL425PASS400.11s,no errors/skips;partition1terminal
289PASS478.31s. Remaining partitions still executing. No included source,
test,AGENTS,CI,fixture,dependency or HEAD edits until all8terminal.
Raw traceback/JUnit/receipt: scratch/phase28i-full-cad-roof-source-20261105/cad-2.*.
Source before/aftera01af7a5703f3fbfa74c9b79b310df9a6a16a9632f491f34ffd3a9ceb3a8b288;
dependencyd47690c0f3fc14ddb67c7f4576aeee538b71b38e16249c3bbc52c0c31e815e82.

Partition3terminal429PASS686.76s;partition4terminal1FAIL430PASS556.48s.
All4completed receipts retain identical source hashes/no collection errors.
Actual total inventory3303,not guessed from prior collection counts. Remaining
partitions5-8 still running at this checkpoint;no aggregate PASS claim.

## R1/R2 Legacy Roof Positive Classification

test_phase28_architectural_dxf_views.py::_architectural_input creates a
hip_roof plane with boundary,pitch,nominal elevation and drainage inputs but
NO properties.solved_geometry. Existing elevation assertions already demand
no fabricated roof profile and explicit ELEVATION_ROOF_GAP. New source-bound
roof-plan gate consistently rejects the same missing solved source.

- test_section_and_elevation_sheets_are_editable_and_source_linked line2783
  still expects an exact error list omitting CAD_ROOF_SOURCE and ROOF-PLAN.
- test_rcp_roof_and_site_features_are_source_linked line3113 assumes every
  non-elevation semantic scorecard passes unless sheet.source_status alone is
  needs_data. Missing frozen roof geometry disproves that assumption.

Classify these as incomplete UNIT fixture expectations,not permission to
invent hips or exempt legacy source. After freeze update only these declared
negative expectations to exact source/edge failure evidence while retaining
all RCP/site/other view inventories,source identities,geometry and thresholds.
Do not retrofit a solved roof into the legacy negative or drop roof assertions.
Actual full source producer/a073948dpositive remains separate evidence.

Partition4 adds the same incomplete legacy assumption in
test_phase28_mep_dxf_mapper.py::
test_persisted_floor_pdf_and_dxf_share_overall_wall_bounds line909. Its own
comment explicitly says no solved roof;actual cross_artifact.verdict remains
PASS,aggregateFAIL as intended. Preserve exact floor PDF/DXF wall parity and
the existing failed-check inventory;extend only the named roof-source/ROOF-PLAN
negative expectation after freeze. Do not make floor parity imply roof proof.

## R3 Producer-Independent Reader Regression

test_phase28i_cad_truth_contracts.py::
test_rendered_drafting_gate_rejects_dimension_through_room_label constructs
an editable unrendered native DIMENSION with valid defpoints but no cached
geometry/text_midpoint. The pre-existing test independently requires its
vertical dimension line crossing BATHROOM to fail readability,overlap_count1.

cad_rendered_drafting_gate.py::_model_metrics line2014 now unconditionally
iterates entity.virtual_entities() for every plotted DIMENSION while checking
numeric clipping. ezdxf1.4.5 dimension.__virtual_entities__ reads missing
text_midpoint.z and raises AttributeError before the later defpoint-based
dimension_segments/room collision reader can run. _entity_bounds already
returns None for that unavailable cache;that is not evidence of no dimension.
Source defpoints/measurement are not missing and must not be changed.

Repair owner:shared dimension graphics readback / _model_metrics and related
north/bank/leader consumers in the same module. Distinguish analytical dimension
line geometry from actual cached numeral ink. Missing or malformed cached
numeral graphics must produce a named blocking readback failure,never a crash,
silently empty glyph success,regenerated producer geometry or crop exemption.
Keep independently readable defpoint-based line collision evaluation active.

## Red-First Acceptance Before Repair

1. Preserve the full-lane RED and exact traceback;complete all8partitions.
2. Add actual captured DIMENSION cache mutations (missing midpoint,missing or
   invalid geometry block/graphics) and require named sheet/handle/dim_id
   diagnostics without mutating source bytes,measurement endpoints or value.
3. Retain existing unrendered UNIT line collision expectation and require
   explicit unreadable-numeral status as well;constructed control is not
   actual source/native/Cloud evidence.
4. Valid actual cached numerals,all D7clipping negatives and D8north/scale/
   name/leader checks remain exact. Test helpers directly as needed so their
   call order cannot hide malformed graphics. No broad exception suppression.
5. Complete affected modules/full current lane and frozen audit before release.
   Recompute actual generated proofs;old byte-bound evidence remains untouched.

No production repair in this document's checkpoint. Real source gaps11sheets,
Ref80 and current native/API/exact-SHA CI/Cloud/live/parity remain OPEN.

## Full Baseline Terminal

Runner81731terminal exit1. All8partitions executed all3303unique assigned
tests exactly once,9909setup/call/teardown events.3297PASS6FAIL0ERROR0SKIP;
all inventories agree,source/dependency hashes unchanged. No incomplete or
rerun partition substituted. Raw completion.json and eight log/XML/JSON files
retained. Freeze ended only after this terminal outcome.

Partition6:1FAIL429PASS596.59s,the same legacy roof-negative error list in
test_phase28_mep_dxf_mapper.py::test_dxf_xdata_reconciles_with_calculation_models.
Its prior exact circuit/fixture/segment/conductor/model-hash assertions pass.
Partition7:432PASS626.60s. Partition8:1FAIL431PASS797.89s,the same missing
solved roof expectation in test_phase28_architectural_dxf_views.py::
test_section_projects_nearest_source_opening_and_footing_when_cut_misses.
Keep projected-vs-cut opening/footing and missing-elevation-roof assertions.
Total five legacy expectation failures and one dimension reader regression.

New actual-byte cache mutation module adds four malformed graphics cases,
one intact cache control,two unplotted controls,and real shared API readback.
This is local immutable API-source mutation evidence,not a new Cloud export.
Require explicit blocking dimension_graphics_error metrics/owner diagnostic
and promote them through both existing power/RCP API consumer fields. No
defaulting missing diagnostics to success. Existing defpoint collision test
and all physical numeral-clipping predicates remain unchanged.

## Executed Cache RED / Narrow Repair

New8case module baseline8FAIL37.46s,exit1,no error/skip. Actual missing-midpoint
mutation reproduces AttributeError;missing/empty/no-numeric cache variants
show missing blocking metrics;intact/unplotted controls also require the new
diagnostic schema and are not counted as distinct engineering defects.
Shared API actual-byte mutation previously has no corresponding critical
failure. Raw phase28i-dimension-graphics-red-20261105.log/.xml retained.

Production _dimension_graphics returns cached virtual parts plus explicit
reason for invalid midpoint/block/empty/missing numeric cache or library
readback error. All dimension text consumers share this reader. Full plotted
sheet traversal separately records dimension_graphics_error_count/examples
with sheet/handle/dim_id;readability0 and IG-CRIT-DIMENSION-GRAPHICS block PASS.
Defpoint-based dimension line collision still runs even without cached glyphs.
Both existing power/RCP API consumers promote this metric as critical;no
catch-and-pass or synthetic render. Existing source values/scale unchanged.

Narrow whole8case module plus pre-existing unrendered dimension collision:
9PASS37.44s,no error/skip. Full backend mypy245files/Ruff PASS. Five legacy
incomplete-roof expectations now explicitly require missing solved source and
ROOF-PLAN failure;all prior exact inventory/geometry/parity assertions remain.
Complete affected modules/CI ownership and actual44native cold reread are
running separately;not yet whole-current-lane or Cloud acceptance.

Terminal affected run:1298PASS1878.90s,exit0,no error/skip. Complete three
affected service modules,whole cache/clipping/north/roof modules and CI ownership
guards;not selected failed cases only. Whole-current3311collection has0events,
not3311PASS. Actual unchanged44native source/plots cold rereadPASS with0cache
errors/0font fallback;source values/scale/table cells unchanged. Read dimension
cache review packet for scope and D9facade RCA for the newly inspected Ref gap.
