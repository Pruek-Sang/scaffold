# Phase 28I Standards Authority Policy

## Active Registry

| ID | Use | Activation |
|---|---|---|
| `EIT-022001-22-2564` | Thai electrical installation design basis | Authority is official; engineering numeric rules remain inactive until each formula maps to an exact clause and versioned fixture. |
| `EIT-SOLAR-PV-CURRENT` | Solar PV design-basis reference | Exact edition and clauses are required before numeric rule activation. |
| `AUTODESK-DXF-2023` | DXF structure and entity format | Active format contract. |
| `ISO-13567-1-2017` | Layer organization principles | Active naming-organization contract; SCAFFOLD layer names remain project-controlled. |
| `DPT-RESIDENTIAL-SAMPLE-SET` | Sheet-family and feature reference | `REFERENCE_ONLY`; numbers and geometry cannot enter runtime data. |

Runtime serialization is owned by
`src/backend/app/services/generators/cad_standards_registry.py`.

## Rule Activation

An authority title or URL alone does not validate a formula. An engineering
formula becomes active only when its evidence manifest includes:

1. formula/profile ID and version/checksum;
2. input/output units and rounding profile;
3. exact authority edition and clause;
4. source IDs from the immutable design run; and
5. independent recompute and mutation regression evidence.

Until all five exist, the formula report must use `NEEDS_REVIEW`; renderers may
display persisted values with their source status but may not recalculate or
upgrade the evidence.

## 2026-08-31 Checkpoint

- CAD format and layer-organization contracts are active and locally verified.
- Calculation truth independently recomputes without errors for the local
  canonical package.
- Electrical installation and Solar references remain
  `CLAUSE_MAPPING_REQUIRED`; their titles and URLs do not activate numeric
  compliance.
- Sanitary and structural profiles likewise remain `NEEDS_REVIEW` until exact
  official clauses and versioned regression fixtures are attached.
- Consequently, local CAD truth can pass while the package remains
  `NEEDS_ENGINEER_REVIEW`; this is intentional and must not be downgraded to a
  warning-free engineering approval.
