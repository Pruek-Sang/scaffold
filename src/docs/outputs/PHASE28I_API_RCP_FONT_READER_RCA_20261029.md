# Actual API RCP Font Reader Contract RCA

Status: LOCAL_READER_AND_API_VERIFIED / RELEASE_OPEN; Goal ACTIVE/no deploy.

Fresh four-partition actual PG/API recheck completed60/60PASS, no failures,
errors/skips/xfail; exact-inventory/source/dependency/event auditor exits0.
Evidence: scratch/phase28i-full-api-font-consumer-fixed-20261029 and
scratch/phase28i-api-font-consumer-fixed-audit-20261029.json.
Partition durations303.87/140.81/140.14/140.48seconds. Frozen source fingerprint
0151a9b7de7fabc72019413c413919fd5d3703c05f1c5d6fbb015107bae993aa;
dependency fingerprint1607fae40f6c120a72f4e1c339ea406ad23e7f2d7c15d961aae35ff0ec40765d.
Independent read-only local PG confirms all six recorded baseline and six new
owned project IDs absent, in phase28i-api-baseline-owned-cleanup-20261029.json
and phase28i-api-font-fixed-owned-cleanup-20261030.json under scratch/.
This is not Cloud account cleanup or native/hosted proof. Current CAD3126was
actually collected with zero execution events after these helper changes;
full current execution remains OPEN. Final checkpoint metadata edited later
is not relabeled as the tested frozen source.

Direct canonical/asset/style/legacy controls13RED before repair ->15PASS35.51s
including the two preserved legacy paper-only controls. Final related cohort
133PASS71.16s includes two additional anti-downgrade controls, full C5 reader,
font-byte checks and CI guard; counts overlap, not148unique. Raw scratch paths:
phase28i-api-font-consumer-fixed-20261029.log/xml and
phase28i-api-font-consumer-related-20261029.log/xml.

The exact four retained API ZIP/source pairs now pass POWER and RCP readback
with no critical failures and unchanged source/bytes. Standalone new-process
script and evidence: scratch/verify_phase28i_api_font_consumer_replay.py and
scratch/phase28i-api-font-same-bytes-replay-20261029.log. This is consumer replay,
not new API/native/Cloud execution. Import-placement-only Ruff correction
followed that first script run; final unchanged-byte replay also exits0 at
scratch/phase28i-api-font-same-bytes-final-replay-20261030.log after that correction.

Current API entry points now preflight actual canonical bytes/styles/runtime
binding before metrics. RCP receipts use verified profile/hash and actual
canonical face. The explicit legacy-reference-only helper rejects canonical
claims, even after stripping metadata/assets; old21Oct SHA/Arial/paper-only
counts and ink controls remain unchanged and carry a NON_CURRENT scope.
No production renderer, engineering input, value, scale, geometry, font size,
clearance or budget changed. Helper/test/script Ruff now exits0; original
script E402 RED was corrected by moving imports into main, not suppression.
New complete API4partition run passed on stable source at
scratch/phase28i-full-api-font-consumer-fixed-20261029, audited60/60execution.

Full baseline now terminal:4FAIL56PASS,60collected/assigned once, no errors/skips.
All four failures are the same obsolete font assertion. Source/dependency
fingerprints match the3111CAD run exactly; strict API auditor correctly exits1,
traceback retained at scratch/phase28i-api-baseline-coverage-audit-20261029.log.
Direct saved-byte consumer controls13FAIL37.50s before helper repair, raw
scratch/phase28i-api-font-consumer-red-20261029.log/xml. This includes actual
fresh-process POWER falsely reporting many1mm clearance violations with missing
ARIALUNI fallback warnings, because the consumer never binds the delivered
canonical resource before glyph metrics. Do not change geometry/tolerances or
declare native warning investigation fixed from this standalone reader root.

## Actual Assertion RED And Saved Bytes

The full frozen local CAD lane passed3111/3111 with exact receipts/source and
dependency audit. The separately frozen real PostgreSQL/API baseline exposes
a different consumer gap; do not turn the CAD result into full acceptance.

Previous API partition1:1FAIL14PASS299.95s, partition2:1FAIL14PASS143.07s;
no setup errors/skips. The full four-partition baseline is terminal4FAIL56PASS. Raw
tracebacks/JUnit stay under scratch/phase28i-full-api-type-closure-20261029.
Both observed failures reach actual Generate200, Download200 and save package.zip;
they stop at verify_downloaded_rcp_sheets in
src/backend/tests/helpers/report_power_export.py:44. Do not call them generation
or wiring failures. Remaining RCP predicates after that assertion have not run.

The protected-expanded-hallway downloaded archive SHA256 is
83ba76ac4b8b5a8b1f4199ad641030ea4ff8f3fc7c5d83814e50a56e5db4f849.
Exact bytes/source/readback are retained in api-1-temp/
test_phase28i_report_actual_co0, not regenerated to replace the failure.
Independent font verification on those SAME bytes exits0. All six emitted DXFs
pass actual resource/style/readback; saved E styles explicitly use
Sarabun-Regular.ttf and extended face(Sarabun,False,False). Font asset SHA is
226d4f368fbc0457990ddef2692679badfd2c1a4e89e5ac4d43c10ba7743b2f1,
license SHA b26cae1321380296ba8311b632a397d5eac11b47197f9d0aa0b9310f1531ad60.
Raw actual diagnostic: scratch/phase28i-api-actual-rcp-font-readback-20261029.log.

## Root And Dependency Mapping

report_power_export.verify_downloaded_rcp_sheets still requires the literal
extended face(Arial,False,False) and records the literal Arial in its receipt.
This contradicts the existing approved CAD_FONT_PROFILE_POLICY and the current
actual delivered canonical bytes. It was not migrated with the canonical font.
The integration actual full-power export calls this helper after saving the
real download; its source/physical/ink checks must remain. The helper also uses
_model_metrics, so standalone saved-byte consumers need font preflight before
reading glyph bounds, not only a name equality check. verify_downloaded_power_sheets
uses that same metric boundary and needs the same byte/style identity guard.

Dependency crosscheck also finds two existing paper-only scope controls in
test_phase28i_rcp_c5.py that deliberately inspect a real21Oct legacy archive.
They must retain those exact bytes/SHA, six paper-only annotations, Arial face
and original ink predicates. Do not bulk replace their expected face or relabel
the archive canonical. Separate an explicitly named legacy-reference-only
entry point from the current canonical-only API helper. The legacy entry point
must reject canonical contract/profile claims; current API entry points must
never opt into that diagnostic path. Add actual old-byte rejection under the
current reader and a clear legacy-only receipt scope. This is format/provenance
separation, not a permissive two-font acceptance allowlist.

This root is an obsolete TEST consumer expectation. It does not authorize
changing production fonts/geometry/scale/source/cap heights or tolerances,
accepting any installed font, removing the font assertion, or relabeling an
old Arial archive as canonical. Existing fresh native warning investigation
and Cloud proof remain distinct/open.

## RED-First Repair Contract

1. Finish all four baseline partitions on unchanged source; keep every failure
   and once-only inventory. No helper/test/CI/source edits mid-run.
2. Before helper repair, add direct tests on the existing immutable actual
   canonical source/ZIP: valid canonical readback must pass, while missing asset,
   changed bytes/face and inline override must produce exact canonical font
   errors before metrics. Existing retained legacy bytes must still fail.
   Run and retain the real assertion RED; no core mocks.
3. Bind expected face to the independently owned canonical profile, not an
   arbitrary producer JSON or two-font allowlist. Invoke the existing saved-byte
   font verifier before metric reads in both independent helper entry points.
4. Preserve every source/inventory/scale/leader/ink predicate and receipt field;
   report the actual verified face/profile/hash, not a hardcoded old face.
5. Replay the exact retained failed API bytes/source with the repaired consumer;
   then run complete current API partitions again and relevant CAD/font controls.
   Any later geometry/ink failure is a separate real result, not waived by this RCA.
6. Hosted current-SHA, fresh native and actual Cloud/UI downloads still required.
   A saved-byte consumer replay is not a new live API generation or Cloud proof.

Full original Ref80/B1-B10/scale/value/lineage gates remain unchanged. Historical
human editing and independent business correctness deferrals are not PASS.
