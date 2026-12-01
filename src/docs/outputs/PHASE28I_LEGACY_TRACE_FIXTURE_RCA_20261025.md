# Phase28I Legacy Trace Fixture RCA - 2026-10-25

Goal ACTIVE,full scope. Self-review only;no test suppression/source guard waiver.

## Actual Current RED

Expanded related suite27modules773cases:737PASS36FAIL221.87s,exit1,0errors/skips.
scratch/stair-visual-frame-routing-regression-20261025.log/.xml. Exact1146file
runtime inventory6c6d4399d90b533dad72efe49476be5506e753640eaebea6e5e96b8c677597e1
verified unchanged before/after. All36 fail with ValueError:RCP_ROOM_ID_CONFLICT
during generation,before intended positive/negative traceability assertions.
Actual six ASGI/PostgreSQL API cases on same source6PASS784.79s are distinct
evidence,NOT a substitute for these enabled generator tests or whole regression.

## Root Owner / Input Evidence

dxf_architectural_views._rcp_devices_for_floor constructs polygons keyed by
actual room_id,then rejects duplicate/empty room keys. Correct safety guard
at line813;do not allow anonymous Rooms to impersonate real source ownership.
Old positive factories omit room id entirely:
- generators/test_batch_b_source_dims.py:_make_input,room records Living/Bedroom/Master;
- generators/test_batch_c_cross_artifact.py:_make_2floor_input,Living/Kitchen/Master BR;
- generators/test_wave_d_dim_traceability.py:_make_input,Room A/B/C.

The shared error is confirmed from ALL36 JUnit failure nodes,not inferred from
one short console traceback. The guard source and all three fixture files are
byte-identical to pre-outline hallway-handoff-final-freeze-20261025 inventory:
- dxf_architectural_views.py:1f96bd9abe2ea1f995604b0d8468161976b03825129e3c63de04650bda5b89da
- test_batch_b_source_dims.py:808944d99c048429633a98095ec22ef76a9e57c82acf95983b914fca296f0248
- test_batch_c_cross_artifact.py:095502411e3c71159fa077f32d3c7e69797f0e627720706bce039c2b71c6054a
- test_wave_d_dim_traceability.py:ea7706784019b70912afd3fe4b78d3da766dfdd5eb9eb91071d4171e324963b4

This verifies unchanged owner/input bytes and an invalid adapter contract;
it is NOT a historical full-suite execution claim. Further latent problems
may exist after fixing the first blocker. Batch B also contains source-less
WC room_id=bathroom-1 and device room IDs/hosts need complete audit. Do not
merely add IDs while knowingly leaving other positive source contradictions.

## S7 Acceptance Before Fixture Repair

F1 MUST retain exact current RED and inspect each factory's room/floor/device/
fixture/host/source-ref relationships. Identify declared unit-test inputs as
such;never present them as live engineering output.
F2 MUST repair source adapters using actual source-bound fixture data or a
fully consistent declared unit source. No fake placement hash/unsupported
fixture host/source-room identity introduced to bypass validation. Preserve
intended dimension/scale/trace/signoff assertions and true negative mutations.
F3 MUST independently assert valid positive-source IDs,ownership,geometry and
fixture/device membership before generation. Genuine invalid-source negative
tests must still reject;never weaken _rcp_devices_for_floor or safety gates.
F4 MUST avoid expensive duplicate real generation without substituting fake
artifacts:where valid,use process-local pytest fixtures for immutable output
from the REAL generator,with source/code binding and isolated mutations. No
saved output relabeled current,core mocks,skip/xfail or project-ID branches.
F5 MUST run all previously red tests AND expanded related suite;report failures
at their actual subsequent dependency. Whole calculator3FAIL6ERROR and prior
mapper12FAIL remain independent open audits until truly rerun/repaired.
F6 MUST exact-SHA CI/Cloud/live/native/Ref80/value/scale and new bathroom B1-B10
requirements stay active. No deployment or whole-regression PASS while RED.

Historical checkpoint:RCA_COMPLETE,fixture repair then NOT_STARTED.
Current execution and remaining dependency are recorded below;source guard intact.

## Declared Unit Source Repair Design Before Edits

These three modules are pure generator UNIT contracts,not API/DB/live journeys.
Keep their small declared geometry and original trace/scale assertions,not a
saved artifact or fabricated production calculation. C/D need genuine unique
declared Room IDs. B additionally needs Room/device/fixture/host membership,
explicit bathroom ownership for its existing WC,actual entry-wall geometry,
switch source on that declared wall and matching controlled-light Room/floor.
Its unrelated SHA of a descriptive string must be replaced by a hash of the
complete declared source payload. Mark devices preliminary,not calculated.
No engineering calculation is mocked or evidence of real DB existence invented.

Use deterministic UUID5 unit identities,not project-specific production paths.
New independent tests inspect IDs,Room polygons,wall hosts,controls and actual
declared payload hash BEFORE generator assertions. Keep invalid-source cases
negative. Existing physical dimensions stay;B's first unit Room is explicitly
the bathroom required by its WC,and its wall switch is corrected to that real
declared wall,not moved in a product project to improve drawing appearance.

Process-local cache may contain ONLY immutable bytes from the REAL generator,
keyed by complete serialized source plus all backend-app Python hashes;fresh
GeneratorInput roundtrip and immutability checks required. No disk output as
substitute. Parse a new ZIP/manifest per mutation. Timestamp test must explicitly
request a fresh real generation,not change clock/window or write timestamps.
Repeated identical unit-source generation is not a separate API scenario.

Independent source-integrity RED7FAIL3.57s before fixture edits:
scratch/legacy-trace-input-red-20261025.log/.xml. Further Wave D input audit
finds declared calc summary1floor/GFA100/RoomB25 against actual2floors/three
20m2Rooms,total60. New consistency assertion1FAIL3.42s before correction:
scratch/legacy-trace-architecture-red-20261025.log/.xml. Correct unit-source
metadata to2floors/GFA60/A20+B20+C20;no production calculation or expected
CAD/PDF detector assertion changed. Other BOQ rows are declared unit examples,
not verified market quantities/prices and not live business acceptance.

## Actual Repair / Expanded Regression

F1-F4 unit adapter repair implemented. Three original generators retain their
physical Room dimensions,dimension/trace/scale/verifier assertions and negative
artifact mutations. IDs are deterministic declared UNIT identities,not DB/live
claims. B now has real declared Bathroom/fixture membership,Room wall hosts,
wall-mounted switch anchors and a complete declared-placement payload hash.
C/D include unique Room IDs;D's summary matches its actual2floor/60m2geometry.
No production engine/schema/guard was changed in this adapter repair.

Independent input controls8PASS3.03s,exit0:
scratch/legacy-trace-input-first-green-20261025.log/.xml.
Real-generator representatives from B/C/D3PASS10.30s,exit0:
scratch/legacy-trace-real-representatives-20261025.log/.xml.
Ruff check of all5changed test/helper files PASS,exit0.

Full28module related run781cases:779PASS2FAIL146.01s,exit1,0errors/skips.
scratch/legacy-trace-related-regression-20261025.log/.xml.
All36original tests now traverse the Room-ID guard;34pass,2B-positive quality
tests expose a further RCP source gap. Their original PASS assertions remain.
Runtime1148named inputs/dependencies frozen before and verified unchanged after:
scratch/legacy-trace-runtime-freeze-20261025.json,
SHA256 d55f5b90b3423983ac97ff781c61592ecdd72dc318a4e5a410f679dc20d69130.
Comparison with prior1146input inventory finds only AGENTS status and these
5test/helper files changed;production engine bytes are unchanged. This is NOT
a new native/real API/Cloud run;prior API6/native44 receipts keep their scope.

## F7 Next RCA / Legacy RCP Finish Source

Exact surviving tests:
- TestBatchBPositive.test_cad_quality_oracle_passes;
- TestBatchBPositive.test_cad_quality_oracle_requires_paired_pdf.

Actual generated-file oracle reports RCP-F1/RCP-F2 unresolved_source_status:
needs_data and RCP_NOTE unresolved entity,not a dimension/Room-ID assertion.
Full diagnostic:scratch/legacy-trace-batch-b-oracle-expanded-20261025.log.
Two earlier diagnostic imports failed because root tests package shadows
backend tests outside pytest;those execution failures are not product RED.
The successful diagnostic runs from src/backend with the actual test source.

Root owners:
- dxf_architectural_views.draw_reflected_ceiling_view:1117-1129 always emits
  CEILING FINISH / GRID NOT SPECIFIED with CEILING_FINISH_SOURCE_REQUIRED;
  return source_status at1161 is unconditionally needs_data.
- dxf_generator.DXFGenerator._draw_auxiliary_views caller at3858-3884 passes only
  ceiling_height_m,not a room-bound ceiling finish/grid source.
- DXFFloorInput currently has Room/wall/opening data but no inspected typed
  per-Room ceiling finish contract. Existing lighting_rcp_generator also
  explicitly discloses absent finish;electrical placements do not supply it.
- drawing_sheet_scorecard._score_sheet correctly rejects unresolved source
  markers;do NOT weaken its permitted statuses or drop the RCP note.

F7 MUST map existing authoritative finish/spec/profile ownership before code.
If a real source contract exists,reuse it;otherwise add an explicit optional,
versioned per-Room finish contract with source identity/status and declared
height/material/grid basis,not a renderer-created default or Ref values.
Add RED-first controls for supplied valid source -> actual serialized finish/
schedule/gap resolution,and absent/invalid/unowned source -> named unresolved
gap;unknown grid spacing must never become invented tile/grid geometry.
Supply the declared positive UNIT input explicitly;do not reclassify its two
positive tests to expected failure or synthesize production approval.
Primary/legacy RCP consumers must share source semantics,exact scale,Room IDs
and known/unknown distinctions. Rerun all781and affected RCP/source/native/API
checks after any production change. Existing calculator3FAIL6ERROR/mapper12FAIL,
V1/P212and new bathroom B1-B10/full CI/Cloud/live remain independent OPEN work.

F5 PARTIAL:expanded suite rerun but still2FAIL. F6/F7 OPEN,Goal ACTIVE.
No push/deploy/Actions upload/remote DB/product RAG mutation or external review.

## F7 Source Contract Design Before Implementation

Inspected bim_core.Room has no ceiling/finish properties;RoomElement only stores
type/catalog/quantity,not source height/grid geometry. Do not pretend either
already supplies this data or introduce a DB migration. Current immutable
DesignRun.input_snapshot is passed as GeneratorInput.spec_json and into
exports._map_dxf_composition. Its explicit architecture.ceiling_finishes list
will be the optional upstream design source. No row is auto-created.

Each row schema scaffold.ceiling_finish/1 carries finish_id,room_id,floor_id,
height_above_floor_mm,material_ref,pattern,source_status and source_ref. Source
ref identifies the selected spec and exact frozen snapshot path. Supported
patterns:plain(no grid),rectangular_grid(explicit module_x_mm/module_y_mm,
origin_mm and rotation_deg). Numeric bool/NaN/nonpositive dimensions,foreign/
duplicate Room/floor/finish identities or malformed source fail before bytes.
Unknown material/height/module never gets a renderer default. Optional explicit
void polygons are clipped/excluded from actual Room surface,not inferred stairs.

Transport the validated row with its owned composition Room as ceiling_finish;
reuse existing Room dictionary serialization/hash transport,not a parallel
geometry model. Validate at drawing-set boundary and shared finish reader.
Exports binds immutable spec source;direct declared UNIT inputs must provide
the same full source identity. All data remain preliminary explicit design,
not engineering approval/catalog verification or finish/BOQ certification.

One renderer-neutral reader/geometry recipe serves legacy RCP,primary CAD
contract and PDF. It resolves actual per-Room height/material/grid and clips
grid segments to Room-minus-explicit-void geometry. Missing Rooms remain named
gaps;never remove a package gap merely because another floor has valid finish.
Source-derived label height and material notes replace only corresponding
known fields. Existing lighting/device/control source checks stay independent.
Implement bounded grid capacity failure,not silent truncation or resampling.
RED-first real serialized CAD/PDF/mapper tests must prove supplied/absent/
invalid/mixed-floor cases,source replay and exact pattern geometry. Update
declared B positive source explicitly only after these REDs;keep its original
positive assertions and absent-source negative coverage intact.

F7 initial RED14FAIL1PASS13.61s retained in ceiling-finish-source-red-20261025.
The passing pre-existing semantic-hash control is NOT a repaired-bug claim.
After first implementation13PASS2FAIL7.79s exposes genuine annotation capacity:
putting long material references into compact Room leader text does not fit.
Keep source height in the Room tag and put full material/height/Room binding
in the existing wrapping RCP material schedule,not smaller/missing text or a
weaker assertion. First-green-named raw receipt is RED and remains unchanged.

## F7 PDF Duplicate Room Source RCA

Related suite completed 930 PASS in 211.64s;1150 source inputs verified unchanged
against ceiling-finish-runtime-freeze-20261025.json. This is local evidence only.
Next inspected defect:lighting_rcp_generator._rcp_floor_views merges source_room
over composition Room after initial finish validation. An explicit conflicting
top-level ceiling_finish can therefore replace validated material/height or erase
it. Add real generator RED controls for material,height and explicit null before
fixing the merge. Reject conflicting explicit values;omitted fields inherit the
composition source. Independent deep copies prevent tests mutating both inputs.
Existing source,scale and readability assertions remain. No Cloud/native claim.

Real generator RED:ceiling-finish-pdf-conflict-red-20261025.log/xml,
3FAIL31deselected5.93s,exit1;each DID NOT RAISE for the required conflict.
Minimal merge guard now raises RCP_ROOM_FINISH_CONFLICT with Room ID before
overwriting validated composition data. Omitted finish inherits as before.
Focused finish/source/PDF suite58PASS22.07s,exit0;RuffPASS. Original text
readability and actual PDF content checks retained for both explicit/inherited
valid inputs. No core mocks,skips or changed scale/geometry/calculation values.

First broad rerun ceiling-finish-pdf-conflict was INTERRUPTED after setup errors:
no listener on isolated PostgreSQL55439. Second db-ready-named attempt was
INTERRUPTED during actual recovery,not a passing run. pg_ctl completed exit0;
pg_isready subsequently confirmed accepting connections before final retry.
Recovery log:scratch/phase28i-postgres-isolated-20261009/resume-20261025.log.
No Neon/Cloud connection or database replacement. Prior930PASS predates this
merge guard;new broad outcome must be recorded separately,not inferred.

## F7 Latest Local Verification / Remaining Gates

Final related32modules934cases:934PASS179.07s,exit0,0errors/skips.
Raw receipt:scratch/ceiling-finish-pdf-conflict-final-related-regression-20261025.log/xml.
1150source/dependency inputs verified unchanged after terminal test execution.
Freeze:scratch/ceiling-finish-pdf-conflict-final-runtime-freeze-20261025.json;
SHA256 8ab19d326ff6c9eb7e7fc7fb41b11fdb5aab1d36e0825140ffa2d71b7cacd969.
Later status-document edits are not represented as unchanged by this receipt.
Original two positive legacy RCP oracles now pass with explicitly declared UNIT
finish source. Real absent-source oracle remains FAIL with named RCP gaps.
Source/grid ownership,exact spacing,rotation/void clipping,primary paper notes
and PDF glyph readability have local controls;not comprehensive native proof.

Implementation owners:ceiling_finish_model.py new explicit reader/validation/
clipping;exports._map_dxf_composition frozen row binding;drawing_set_model
source validation;dxf_architectural_views actual source grids/material schedule;
cad_package_contract per-floor gaps/measured paper band;lighting_rcp_generator
shared source/grid/PDF parity and duplicate-source conflict guard. B positive
UNIT factory supplies declared finish,not production defaults. New source tests
retain actual generated byte inspection and independent geometry assertions.

Open F7 proof:independent serialized finish tamper/mutation gate,large/cropped
finish-note ownership,actual new native/API renders and exact-SHA Cloud/live.
Prior6API/native44 do not cover changed production. Other calculator3FAIL6ERROR,
old mapper12FAIL,V1P212,bathroom B1-B10,full Ref80/value/exact-scale/native-all
remain OPEN. No deployment,Actions upload or remote DB mutation. Local test
DB restarted in place only;no replaced database. Goal ACTIVE,not complete.

## F7 Serialized Schedule Mutation RCA Before Implementation

cad_truth_gate.build_discipline_cad_truth_report electrical branch verifies
device fields/coordinates and RCP room annotations,not supplied ceiling-finish
schedule text against composition. Baseline tests inspect correct output but
cannot prevent a changed/deleted/hidden printed finish row passing this gate.
Add an independent reader-owned check of each RCP paper schedule inventory,
actual printed room/material/height,source identity,paper size/band and legibility.
Read raw frozen composition,not renderer label or finish geometry helpers.
Prove actual serialized DXF mutations RED first. This closes schedule truth
only;grid geometry tamper/native/cropped-source scope remain separate gates.

First mutation run9FAIL was test-reader KeyError(name versus actual check field),
NOT product RED. Corrected real-red receipt9FAIL21.51s proves missing dedicated
serialized schedule check. New independent gate9PASS20.61s;RuffPASS.
Combined finish/truth suite753PASS1FAIL64.14s exposes an older conflicting test:
test_power_overview_grows_paper_instead_of_reducing_approved_scale expects A3
for depth6000. Current approved linked E201/E202 recipe is A2/1:100,documented
in PHASE28I_HALLWAY_SOURCE_DESIGN_RCA_20261024.md:157-160. Contract file SHA256
42ee59ac4d016540539dac9f8f348495ce8e5165597e7d91975dcaa11d23ef2c exactly matches
the prior934-run freeze;new truth gate is not called by this contract-only test.
Correct stale expected paper,retain other sheets A3/details1:50 and strengthen
all linked overview cases to exact1:100,allowed_scales(100,),linked_overview.
Do not change production paper/scale to match the obsolete test.

## Serialized Finish Gate / Actual API And Native Result

New gate _verify_ceiling_finish_schedules independently reads raw composition
and delivered paper MTEXT:inventory,room/finish/source identity,printed material/
height,text2.5mm minimum,actual band bounds and row overlap. Real9mutations/
baseline controls PASS20.61s. Combined source/truth754PASS66.44s,0errors/skips,
exit0 after stale approved-paper expectation repair. Ruff3scoped filesPASS.
Raw final:scratch/ceiling-finish-schedule-truth-final-20261025.log/xml.
This is schedule coverage,NOT grid mutation or all native supplied-finish proof.

Fresh protected-expanded-hallway actual API1PASS145.20s,exit0. Full Brief/Run/
protected spec/Generate/Download/DB exact bytes/Canvas/truth/power/RCP executed.
Raw:scratch/ceiling-finish-expanded-api-20261025.log/xml;source/package under
matching directory/test_phase28i_report_actual_co0. ZIP SHA256
45f9c1eeff36a83d0d438ad84ebf8553f294dadfe64a4117fd74c0a3a87d706d.
No invented ceiling finish inserted into this real project;absence remains gap.
1150sources/dependencies verified unchanged after API AND native before status
docs:ceiling-finish-expanded-api-runtime-freeze-20261025.json SHA256
9a72f680fbc136fb09c9e3021188b5d2ca7c2cdc823f6ef922f80c9157459dff.

Native same ZIP:acceptance-runs/ceiling-finish-expanded-native-20261025,
primary A9/E18/P15/S2=44pages,AUDIT found/fixed0/0,save/reopen/plot complete.
Generic scale/drafting/panel/sanitary schedule PASS44pages;RCP21arc legsPASS.
Receipts:ceiling-finish-expanded-native-generic-20261025.json and -rcp-.json.
12temporary font resources released;Registry/font file unchanged. Actual
E201/P212 full-sheet PNGs inspected;P212crop/label ownership remains OPEN,
not waived by generic PASS. Extra2legacy floorDXFs not separately native-plotted.
Verified44image Obsidian gallery published with short titles and exact hashes;
Latest index points to it,prior comments/images retained. NOT all6API rerun,
not Cloud/Ref80/full Goal PASS. No deployment/upload/remote DB modifications.

Next:serialized grid/surface mutations,finish-row crop ownership/large capacity,
real supplied-finish native proof,full affected regression and remaining
calculator/mapper/P212/bathroom B1-B10/full Ref80/CI/exact-SHA Cloud/live.
