# RCP Detail Coverage RCA

Status: LOCAL_COVERAGE_AND_NATIVE_REPAIRED; hosted/full Goal OPEN.

## Hosted b0dcad2 Terminal RED

### Exact Cloud Font Cause Captured

Diagnostic-only SHA150d33482bc0969b68cf4bf2906dd9b0142dee21,
run40499339474, actual source ZIP SHA
a2c601df13d6542387505d281bb0316f7200a1396c6a214b1ab59f8adde5c865.
Readback:`scratch/phase28i-cloud-font-landing-150d334-20261027/cad-font-landing-diagnostic.json`.
Fresh Ubuntu/Python3.12.15/ezdxf1.4.5 resolves requestedArial.ttf to
DejaVuSansCondensed.ttf (familyDejaVu Sans Condensed,width4), not actualArial.
Thus the failure is not an absent electrical device/value or A* routing failure.
For the actual centered reference SW-C-01-5 on E201-Z01, unchanged landing is
(306.57162346521136,95.40296725784447)mm; fallback glyph box begins at
x309.1071335399668mm. Nearest distance2.53551007475545mm exceeds existing2mm.
Same source/reference repeats on another detail; E202 also exposes font-derived
bank/landing differences in the fresh-process probe. Exact problem family is
reproduced without prior test cache, so cross-test state is not required.
Different failure counts between shard and fresh probe still need font/cache
provenance, not a blanket equivalence assumption.

Confirmed owners: generator fonts.make_font('Arial.ttf')/bbox sizing and reader
bbox.extents resolve host fonts dynamically without an exact shared font asset
contract. Native AutoCAD uses actualArialMT and passes on the source; Linux
substitutes a narrower face, changing centered glyph bounds and bank extents.
Production still NOT_FIXED. Do not drop full truth replay, accept fallback as
Arial, copy proprietary font bytes without license review, explode editable
TEXT or increase2mm/1mm/physical-scale thresholds.

Next source-font subtasks before another production change:

1. Inspect existing bundled fonts/policies and choose an explicit licensed
   canonical CAD face/profile shared by generator, independent reader and native
   AutoCAD. Freeze identity/version/SHA/provenance; no silent fallback.
2. Make missing/wrong/unresolved required font a precise preflight diagnostic,
   not fake layout PASS. Keep numeric/source/scale/device data intact.
3. Preserve historic package/native/RED bytes. Add profile/native corruptions
   and full-package RED for the generic repair, no project/device-ID branches
   or producer-bounds reused as independent proof.
4. Prove actual Cloud generation/download and same-profile native glyph/leader/
   bank geometry, values and old routing/crop controls. Rerun1597CAD/5API and
   required CI/live after the production fix.

Exact SHA b0dcad2773ff898789ffccb3455e66f1827ea728, run40496793456:
all1597CAD nodes assigned once across8shards; call outcomes1596PASS/1FAIL.
The normal full auditor correctly rejects cad group2 NONZERO_OR_INVALID_EXIT.
Independent strict API receipt audit proves5/5actual cases across4groups PASS,
including previously missing semantic stair-owned source. Do not call the whole
lane PASS. All receipts: `scratch/phase28i-hosted-b0dcad2-audit-20261027/`.

The one CAD failure is the full truth replay of the unchanged Windows-generated
package: RCP-specific checks pass but E201 power leader/glyph landing fails on
Linux. Full job log `scratch/phase28i-b0dcad2-cad-shard2-job-20261027.log`.
Confirmed Windows local PASS vs hosted Linux FAIL, not yet exact resolved-font
RCA. Candidate owners: platform font resolution/fallback, text bbox metrics or
cross-test font/cache state. Actual isolated installed-DejaVu configuration
replay also produces typography failures, but NOT the identical cloud failure
set; it must not be labeled an exact cloud reproduction or a core-logic mock.
No production calculation/geometry/gate/assertion was relaxed to hide this.

Add a bounded manual cad-font hosted diagnostic using actual fixed ZIP, actual
reader, resolved font faces, glyph bounds and leader distances. Its unchanged
truth FAIL must produce exit1 and a compact diagnostic JSON; keep stdout/stderr
separate. Only after exact cloud metrics identify the cause may production be
changed, with RED-first and original clearance/scale/native checks intact.

Backend canary204PASS/2browser-wiringFAIL. Required CI40496791720 FAIL:426mypy
errors/46files, backend/integration/semantic cancelled, CD skipped. Cancelled
jobs are not evidence that previous56semantic failures were fixed. No deploy.

## Terminal Local Publish Checkpoint

After the shared source-ink crop repair, affected native/source/corruption/
hash-seed/shard-protocol regression192PASS273.78s, exit0;1196source/dependency
inputs verified unchanged through execution. Agent/state/Goal/docs updated
afterwards. Earlier combined881PASS392.91s is a distinct pre-crop checkpoint;
counts overlap and must not be summed or described as a full repository suite.
SAME real API downloaded ZIP/native PDF now41genericPASS and32RCPcontrolPASS.
Scoped Ruff/actionlint and native-reader mypy3files pass. Native paper reader
accepts strict source scopes on A2/A1/A0 and rejects36mutations, not arbitrary
large-paper schedules. Full local repository/full CI/Cloud/live remain OPEN.
New/old actual native tests and the missing semantic API scenario are added to
the real eight-shard lane; dispatch only after explicit scoped commit/push.

## Analytic Native Follow-Up

Portable actual AutoCAD PDF/source fixture SHA256
`a23f8896ce76cf188052cbadbeda4fce67081410f03f06681de5ee8e109b0e1b`.
The complete actual RCP report was RED before the reader repair. Source-circle
radius, sweep, center and viewport transform now determine analytic circular
distance, angular projection and arclength; no observed-ink length or phase fit.
The SAME unchanged native PDF/source now gives32/32control legs PASS, all three
RCP font/name/reference inventories PASS, with the original.05mm tolerance.
Retained prior FAIL report is not overwritten. Actual PDF vector removal,
wrong source curve/pattern and extra/displaced/missing stroke controls remain
mandatory. This is local reader proof; current-SHA hosted/native/live OPEN.

Related native suite56PASS/1FAIL147.91s: the existing hash-seed subprocess
fixture emitted OR-Tools DLL import diagnostics before its JSON stdout payload.
JSON decoding failed before its strict26record/9known-error checks. Preserve the
failure; isolate diagnostics to stderr in that child while keeping stdout a
single complete JSON document, original exit/status/count checks unchanged.
Do not search for a JSON substring, ignore decode errors or hide diagnostics.

## Actual API Native Overhead Crop RED

Final saved real API ZIP also underwent AutoCAD A9/E17/P13/S2,41sheets.
RCP-specific32control legs/fonts/names PASS, generic drafting/schedule/panel
errors0, but generic native scale FAIL on P212 stair overhead LINE4C3.
Source viewport-visible span is5.507047619047626mm. Its unchanged source-resolved
dash pattern ends visible ink at5.4375mm; the geometric crop boundary lies in the
following source gap. Actual native dash ends at5.447960840618805mm, about.01046mm
from expected ink, but the reader incorrectly compares it to the crop boundary
and reports.059163mm endpoint error/.06720mm envelope-length mismatch.
`cad_native_line_pattern.match_native_dash_projection` computes correct clipped
source dash intervals, then unconditionally requires ink to reach both geometric
crop endpoints. This is not a scale waiver: ink is not expected inside a source
gap. Fix endpoint/envelope references to the FIRST/LAST source-visible INK,
retain geometry/crop endpoints separately and check every source interval/gap,
source phase, multiplicity, original.05mm tolerance and missing-stroke controls.

Capture actual API source/PDF RED before this shared-reader change. Assert native
vector removal, wrong source extents/pattern and existing overhead/arc/grid
negative controls still FAIL. Do not merely delete endpoint validation, raise
tolerance or fit the crop bounds/scale to native ink. Until closed, API native
is FAIL even though frozen regression native42 and API RCP32 independently PASS.

### Cropped Source Ink Closure

Portable ACTUAL_LOCAL_API_DB_DOWNLOAD_NATIVE_NOT_CLOUD fixture SHA256
`7137cf97097a79e3ddfbb86ed7d2967bb18e9088abc090e1bf0d7c1996b25693`.
Full actual P-native report1RED before repair. Endpoint and envelope checks now
use first/last source-visible dash intervals, not uninked crop boundary. They
still independently assert all source fragment endpoints/lengths/gaps/phase and
duplicates at unchanged.05mm. Reports retain geometric source/crop endpoints
and label the source-visible-ink envelope explicitly. Wrong source extent,
wrong pattern and actual native vector-removal controls must still fail.
SAME actual API ZIP and SAME AutoCAD PDF now give generic41PASS with zero
drafting/scale/schedule/panel errors, alongside32RCPcontrol/font/namePASS.
Neither the PDF nor engine/calculation/device geometry was changed to pass.

Before this separate shared-reader repair, final combined881PASS392.91s and
1194source/dependency inputs verified unchanged. Its earlier freeze is closed,
not relabeled as proof of subsequent changes. Final targeted/hosted checks after
the crop fix remain required. Full Goal/Ref80/B1-B10/full CI/cloud/live OPEN.

## Current Local Verification

The actual source now generates a complete package with A1 full-floor RCP
detail at exact1:50. A separate controlled RCPFULLDETAIL layer role prevents
real overview/detail ink from overprinting in the shared WCS. That defect was
captured RED before its producer repair; the unchanged earlier generated ZIP
still FAILs the independent reader. An additional actual-source mutation proved
that filtering foreign ownership before counting symbols hid duplicates. The
reader now counts all plotted RCP symbols and requires exact once-only coverage.

Final related773PASS94.95s with real isolated PostgreSQL; earlier767PASS/6ERROR
used the stale default DB endpoint and is retained, not called product RED.
Actual semantic API Generate/download PASS144.84s and final saved-byte replay
PASS134.89s. No core mocks or fabricated room ownership. Local source/dependency
freeze1192files verified unchanged through final related/API runs.

Actual generated regression package SHA256
`a2c601df13d6542387505d281bb0316f7200a1396c6a214b1ab59f8adde5c865`.
Fresh AutoCAD AUDIT/save/reopen/plot A9/E18/P13/S2,42sheets; independent generic
drafting/physical-scale/sanitary schedule/panel numeric inspection PASS. This is
LOCAL frozen regression source, not Cloud/native/live/full Ref80 acceptance.
The stricter RCP-specific native reader FAILs two control arc legs (same source
pair on E101 and its full-floor detail). Preserve this as OPEN, not generic PASS.

### Native Arc Pattern Root Cause Before Repair

`cad_native_rcp_proof.build_native_rcp_report` derives source curve length from
`make_path(arc).flattening(.01)`, which is a cubic approximation of a circular
arc, and `assign_native_arc_strokes` feeds that approximate length into the
discontinuous A-aligned linetype-cycle calculation. The actual retained source
leg has analytic radius3597.2289725912638mm and angle56.144973871705915degrees.
At1:100 analytic circular length35.24977378666523mm is BELOW47cycles of.75mm;
the approximate path length35.250042711239004mm is ABOVE that boundary. This
changes the expected terminal dash from about.625mm to about.25mm. AutoCAD
plots the source-circle pattern; the reader incorrectly expects another cycle.
At1:50 the same issue repeats at70.5mm. Source/native geometry differs well
below existing.05mm tolerance, but phase cannot use approximate path length.

Evidence: `scratch/phase28i-rcp-full-floor-native-controls-20261027.json` and
`scratch/phase28i-rcp-full-floor-native-arc-diagnostic-20261027.json`.
Repair must use analytic source-circle arclength and angular projections, never
fit observed PDF ink, change the.05mm tolerance or waive missing native strokes.
Capture portable actual native PDF/source RED plus real missing/displaced/extra
stroke and wrong-source controls before changing this reader. Generic geometry,
labels and calculation values must remain unchanged.

## Reproduced Source

`scratch/phase28i-semantic-rcp-source-red-v2-20261027/` stores actual API response,
real DB GeneratorInput, scope, full engine traceback and catalog exception locals.
New semantic test: 1 FAIL in 34.22s after real migration030 on isolated local DB.
The first attempt hit an old migration029 NOT NULL schema before export; that
setup error is not CAD RED. No production/cloud database was touched.

Actual failed device `04204f4b-bcc0-53c3-aec8-c16bae094b95` occurs exactly once.
It is Stair Lighting, circuit C-10, stair shaft
`0893d08a-a241-5be4-bacc-52425d7b8844`, with legitimate source/calculation hash,
wire, protection and load metadata. It has no room_id. Overview has 21 source
symbols and six room-detail targets. The failed device was not already bound.
Thus the confirmed cause is the catalog's room-only ownership assumption, not
duplicate circles, missing device calculations or an incorrect room UUID.
The renderer correctly preserves stair ownership; do not "repair" it by assigning
a fabricated room. Direct replay uses a separate recorded export ID, not the
unknown failed API export ID. Exact emitted symbol/circuit/source data is in
`catalog-exception.json`; do not hardcode any of these IDs in production.

## Actual Cloud-CI Failure

Required CI 40418588155, document-semantic job 121907296100, source239c520.
Several actual FLR-PLAN-DXF exports return E400001 with
`E-101/<device-id>: missing/ambiguous RCP detail coverage`.
Full log: `scratch/phase28i-hosted-document-semantic-239c520.log`.
These failures are outside the representative four API canary scenarios.
Do not claim full CAD export acceptance from that canary.

## Dependency Map

`tests/semantic/conftest.py::design_run` materializes a real spec, runs the real
engine and commits results to isolated PostgreSQL. The semantic API client
uses the actual application with that real database; no core generator mocks.
`ExportService._load_generation_data` -> `_build_generator_input` -> real DXF
generator -> `cad_package_contract._electrical_contract` -> source projection
-> `discipline_dxf_package._rcp_overview_catalog`.

The overview catalog currently maps each RCP device through `room_id` to an
enlarged room detail. `dxf_architectural_views` also emits source stair-shaft
lighting with `stair_shaft_id` ownership and no invented room owner. This is a
code-backed possible mismatch; it is not the exact failed-device RCA until the
real source/circle/contract data is captured. Other hypotheses: duplicate symbol
components sharing a device ID, or incorrect floor/room ownership in the contract.

## Reproduction And Acceptance

Portable actual-source fixture SHA256
`d2e91b8b670b7d93ed372098815941fb078a47a0cccc3f153c279fa1d2b1e563`.
Two source-contract/full-export tests RED before repair,30.75s. Initial scoped
contract repair now covers every actual owner once; this source selects A1
1:50 full-floor detail. Independent paper reader still RED (1FAIL/1PASS,
`scratch/phase28i-rcp-full-floor-paper-red-20261027.log`). Extend its standard
sizes only for declared full-floor RCP detail with real floor, explicit no-crop
metadata, preferred/sole allowed/actual1:50 scale and the dedicated policy.
Keep wrong-scope/crop/source/scale/format controls; native media remains pending.

Selected generic presentation repair: retain the linked overview. When a dense
floor contains valid source devices not owned by a Room, use one enlarged
full-floor RCP coordination detail at exact 1:50 instead of pretending that
room crops cover them. Keep the existing room-detail regime where its actual
ownership coverage is complete. Select the smallest declared standard paper
that fits full source context and full-name reservations; user authorized larger
paper. Extend paper readers only for this explicit full-floor RCP detail policy,
not arbitrary schedules. Preserve source-only gaps and do not map an invalid
room/floor owner into an apparently valid room crop. Every overview device must
resolve to exactly one declared full-detail scope. Missing or overlapping detail
authority remains FAIL. Full-floor detail must keep all devices, controls, room
and stair geometry, source labels and numeric metadata; no source duplication
waiver and no hidden device list. Add strict paper/media/physical-scale and
wrong-scope/missing-detail controls before changing render/truth/native readers.

1. Reproduce one named semantic test using only the existing isolated local DB.
2. Persist actual API response, real DB source and after-exception catalog
   locals before fixture cleanup. A direct engine replay gets a distinct export
   ID and must be labeled a replay, not the exact failed API export.
3. Identify every failed device's actual source owner and expected detail;
   prove whether omission, duplication or mismatched authority caused the error.
4. Add focused source/contract tests and a real API RED before production edits.
5. Fix generic coverage/paper presentation. User permits larger standard paper
   and simpler Ref-aligned patterns. Keep actual scale, device coordinates,
   calculation values, source ownership and all device/control instances.
6. Do not assign a fake room to a stair-owned device, drop the symbol, skip its
   detail link or weaken the exact once-only coverage guard. An enlarged full
   floor view is an option only if it proves full source coverage and paper fit.
7. Verify actual API generation/download/truth, relevant native rendering and
   full semantic CAD cases, then exact-SHA hosted/CI/live. Original Ref80 and
   bathroom B1-B10 remain OPEN; no deployment or completion claim yet.
