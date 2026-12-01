# Drawing Model And CAD Package Contract Type RCA

Status: SCOPED_REPAIR_VERIFIED; full Goal ACTIVE/no deploy.

## Verification

Scoped22 static errors ->0, Ruff exit0. Full backend81errors/28files/245checked
still exits1: scratch/phase28i-full-type-after-model-contract-20261029.log.
Actual model/route/partition/wet-crop regression153PASS112.26s, exit0:
scratch/phase28i-model-contract-regression-20261029.xml. Real source controls
51PASS8.06s exercise two captured floors/92devices/13fixtures, malformed/partial
coordinates and numeric transport; all fixture rotations checked independently
with Shapely. These are compatibility/negative controls, not new feature RED.
Source controls plus CI102PASS29.96s (overlaps51), exit0:
scratch/phase28i-model-contract-controls-ci-fixed-20261029.xml.

CI direct-import guard initially1FAIL50PASS found the entire actual
test_phase28i_public_layout_power_crop.py missing. Added module; guard plus
actual crop and source-elevation checks55PASS27.97s. A second retained
1FAIL50PASS correctly detected the newly added source-controls module before
it was included. No test exclusion, mocks, value/scale/clearance/budget waiver.
Current source/native/exact-SHA hosted CI/Cloud/live/Ref80/B1-B10 remain OPEN.

## Local / Cloud Acceptance Reinforcement

For identical source snapshot, code SHA, profile, canonical font bytes and
template, Cloud Generate/Preview/Download must preserve the same source
numbers, device inventory, geometry, physical scale, annotations and detail as
the reviewed local output. Compare actual downloaded files and rendered sheets;
manifest success or200 alone is insufficient. Metadata timestamps may differ;
never use whole-file hash equality as a substitute for content/lineage proof.
Obsidian latest images must identify the verified export/SHA and cannot label
uncommitted local or historical native images as current Cloud proof.

Scoped actual22errors across drawing_set_model/cad_package_contract, exit1:
scratch/phase28i-model-contract-type-red-20261029.log. Backend last103errors/
30files. Root: already-validated stair dimensions/floor numbers remain optional
to the type checker; route expected integer/count and coordinate list reuse a
name; optional elevation repeated indexing loses source presence; actual route
value reuses an integer name. Contract reuses floor number for floor object,
required viewport policy for optional readback, indirect density flags for
optional source bounds, unconstrained tuple conversions for four-bound children,
and nullable raw coordinates without explicit parsed-source validation.

Repair exact validated locals/containers and source presence invariants. Reuse
the existing finite _optional_number parser for contract bounds, with explicit
None rejection inside unchanged source-owned error wrappers; bool checks stay.
Metadata with both coordinates missing remains metadata-only; partial/invalid
coordinates fail, never become0. Preserve all scale/paper/crop/overlap/density/
source/value/hash/gap rules and ordering, no source-sized defaults, casts/Any
escape, suppression or budget increase. CodeGraph stale scratch copies are not
current owners. Validate actual model/contract/serialized source mutations and
CI coverage, scoped/full types. Original full CAD/API/native/exact-SHA CI/Cloud/
live/Ref80/B1-B10 remain OPEN until verified.
