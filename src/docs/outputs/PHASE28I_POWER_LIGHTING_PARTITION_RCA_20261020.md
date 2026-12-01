# Phase28I Power / Lighting Source Partition RCA

Goal ACTIVE; no release/deploy or lowered gate. The measurement helper repair
unblocks actual two-floor full CAD and9actual API checks. Remaining broad
architecture3FAIL reproduce with both helper logics under held inputs/source;
controlled comparison is NOT a byte-exact historical producer claim.

## Root Cause / Schema Ownership

DXFDeviceInput accepts ceiling_light, and RCP renderer recognizes it as lighting.
The power domain omits luminaire symbols, keeping switches in both source views.
cad_truth_gate._verify_power_zone_coverage excludes light/light_fixture/
lighting_fixture but misses ceiling_light, then _verify_linked_power_overviews
demands that RCP fixture appear as a power symbol/name/detail. Parallel filters
in cad_package_contract and cad_rendered_drafting_gate share the same omission.
This is a source-alias/domain partition defect, not proof the source light is
missing or permission to suppress all source-device verification.

## Red / Repair Acceptance

- P1 valid four published luminaire aliases stay outside Power inventory but
  remain mandatory physical source devices in RCP/electrical coordinate truth.
- P2 deleting actual fixture glyphs across all model views must fail on the
  exact missing source ID; legend/text alone cannot replace the fixture.
- P3 deleting a power switch must still fail the Power overview proof even
  while its RCP symbol remains. Do not filter switches or unknown appliances.
- P4 retain every existing strict assertion; rerun unchanged3architecture
  failures, full source/annotation/actual API regression and no hidden/skip/mock.
- P5 direct-generator unit inputs are not live engineering acceptance. Actual
  DB/API/Cloud/native/full Goal gates remain separate and mandatory.

Add prospective tests with actual DXF generation/parsing and copied-artifact
negative controls before altering the three source filters. No new ratings,
positions, loads, source IDs, paper scale or route budget changes.

## Executed RED / Additional Producer Root

Prospective four-alias matrix12FAIL33.34s, no errors/skips. All alias variants
fail clean-package prerequisite; isolated light_fixture case still misses switch
IDs despite correctly excluding luminaires. Exact full error/ID mapping retained
in report-power-lighting-canonical-red-20261020.log (1FAIL12.10s).
DeviceContributor in dxf_generator assigns E-LIGHT whenever raw type contains
light, so light_switch goes to lighting layer even though its semantic_type is
already correctly switch. Power sheet filtering then drops the switch symbol.
Assign layer from that resolved semantic_type, not substring/raw spelling; keep
all source data and the already-resolved switch symbol unchanged. Add ceiling_light
to the three narrow existing lighting exclusions, not broad unknown-type filtering.
Both errors must be fixed; the new negative controls remain blocked until actual
clean truth passes, then prove erasing fixture/power glyph still fails exact IDs.

## Additional Exact-Field RED Before Null Serialization Repair

First partition repair still12FAIL35.93s, no errors/skips, retained in
scratch/report-power-lighting-partition-repair-20261020.log/xml. Missing-switch
and ceiling alias errors no longer appear; the newly visible Power switch copies
expose description/load_type None serialized as literal "None". Source schema
allows absent strings. DeviceContributor wraps optional values in str before
XDATA emission; cad_truth_gate._typed_equal correctly accepts only absent/empty
for source None. Repair the producer's optional-string encoding, not the gate,
source values or test fixture. Keep unknown values unknown; no invented load or
description. Negative controls remain unproven until clean-package truth passes.

## Executed Local Repair Evidence

Optional-string producer repair12PASS55.14s, no errors/skips. All four aliases
now pass clean truth, reject actual removed light glyphs by source ID, and reject
removed Power switch copies even when RCP glyph remains. No exact-field gate
change. New source-frozen cohort has202unitPASS52.23s, architecture/RCP193PASS
320.97s, annotation294PASS43.12s, actualAPI9PASS145.00s so far. Remaining original
scenario/compatibility cohorts and independent receipts are not yet complete.
See PHASE28I_MEASUREMENT_DOMAIN_REVIEW_PACKET_20261020.md for the final checkpoint.

Independent legacy helper tests/helpers/report_power_export.py still has the
three-alias source exclusion; ceiling_light should get an explicit oracle test
and corrected support classification in a separate RED-first step. Actual API
sources currently use light, and new four-alias mutation tests cover the repaired
production truth, not that legacy helper. Do not silently treat the helper as
proof of all aliases or weaken its inventory assertion to accommodate the bug.
