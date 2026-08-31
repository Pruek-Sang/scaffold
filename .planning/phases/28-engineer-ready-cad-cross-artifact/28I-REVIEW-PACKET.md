# Phase 28I Review Packet

Status: `LOCAL_PASS / FINAL_NEEDS_EVIDENCE`
Baseline SHA: `869c45e86f1a6c0d347876074a9df30bc2ee8b34`
Checkpoint date: 2026-08-31

## Scope

This packet covers the local Phase 28I discipline package, exact CAD truth,
WCS registration, native AutoCAD Core Console round-trip, rendered drafting
gate and anti-forgery mutations. It does not claim production, construction,
permit, engineer approval or AutoCAD GUI editability.

## Changed Ownership Boundaries

- Calculation evidence remains owned by calculators and ledgers.
- `CadPackageContract`, `CadTruthManifest` and discipline sheet contracts own
  package requirements and gaps.
- Discipline renderers project source DrawingSet entities and XDATA; they do
  not read Brief/DB or recompute engineering values.
- `CadTruthGate`, rendered drafting gate and native runner consume delivered
  bytes independently.
- Legacy `dxf/floor-*.dxf` remains for one compatibility deployment.

## Local Package

| Scenario | Discipline sheets | Truth |
|---|---:|---|
| canonical | A=3, E=7, P=7 | PASS, 192 checks |
| A | A=2, E=5, P=6 | PASS, 158 checks |
| B | A=3, E=7, P=7 | PASS, 192 checks |
| C | A=3, E=7, P=7 | PASS, 192 checks |

Structural is `NOT_GENERATED` for these scenarios because no proven structural
model is present. The generator does not invent column, footing, framing or
soil facts to satisfy a sheet quota.

## Verification

| Gate | Result | Evidence |
|---|---|---|
| CAD truth | PASS local | exact IDs/counts/fields, model hashes, source refs, WCS coordinate parity <=1 mm |
| Formula truth | PASS local | no independent recompute errors |
| Formula authority | NEEDS_REVIEW | exact official clause activation is incomplete |
| Native AutoCAD | PASS local | 69/69; DXF AUDIT/save DWG/reopen/AUDIT, zero errors |
| Rendered drafting | PASS local | 17/17 sheets; every category 100; no grid/callout text collision |
| Floor PDF/DXF scale parity | PASS local | canonical/A/B/C match on every floor; visible bounds fail closed instead of silently changing scale |
| Manual image review | PASS for inspected local PNGs | A-201, A-202, P-201, P-202, P-701 re-inspected after oracle hardening |
| Regression | PASS local | 233 non-DB tests |
| DB/API round-trip | NEEDS_EVIDENCE | local PostgreSQL unavailable |
| Same-registry PDF/XLSX/Canvas/DXF | NEEDS_EVIDENCE | paired floor PDF/live export registry absent |
| AutoCAD GUI editability | NEEDS_EVIDENCE | no human GUI checklist/sign-off |
| Exact-SHA CI/CD/live | NEEDS_EVIDENCE | checkpoint is uncommitted local code |

## Anti-Forgery Coverage

Tests reject tampered model/proof hashes, exact counts, dimensions, source IDs,
WCS rotation/coordinates, circuit and sanitary fields, crossing/overlapping
callouts, room labels crossing grids or callout leaders, missing style assets,
viewport clipping outside PC3 printable margins, missing active custom
viewports, and artifact identity mismatches. Legacy Floor Plan tests also prove
that E/S source entities remain in Model Space while the paired floor viewport
freezes exactly the canonical E/S layers. A passing metadata declaration alone
cannot produce final PASS.

## Local Evidence Identity

- canonical ZIP:
  `78f25c463f04b15282d763944b5c185631262fff6a553787d4e2571bb2df3136`
- native verdict:
  `3e15bf72a020d2fe4c2f2de42f997197cdf7c495f986058b2277ff46b9e469bf`
- rendered drafting verdict:
  `8bb080adad1fedab10c96f129a7006b05a4919b4e8203ea9064ec63e26371ed6`
- evidence directory:
  `scratch/acceptance-runs/phase28i-native-run-25690831-floor-viewport-fix-v6`

## Rejected False-Green Repairs

- A taller paper viewport was rejected because it crossed native PC3 printable
  margins even though scale parity tests passed.
- Compressed sanitary callouts were rejected because native renders failed the
  readability gate despite fitting within plan extents.
- The accepted implementation isolates discipline layers per viewport without
  deleting or relocating source entities, so downstream discipline DXFs still
  consume one exact DrawingSet model.

## Reviewer Verdict

`NEEDS_EVIDENCE`

Do not promote this packet to `PASS_WITH_EVIDENCE` until a committed exact SHA
passes CI/CD, fresh UI Brief/Generate/Preview/Download, same-byte cross-artifact
oracles, native AutoCAD on downloaded production bytes, cleanup, and the human
AutoCAD GUI checklist.
