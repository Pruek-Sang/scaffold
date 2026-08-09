# Phase 28 SPEC - Engineer-Ready CAD And Cross-Artifact Baseline

Status: IN EXECUTION

## Objective

Produce an engineer-takeover drawing baseline from one immutable design run:

```text
Brief -> Spec Version -> Design Run -> Calculators/Ledgers
      -> Architecture Snapshot -> Drawing Models
      -> Canvas/PDF/XLSX/DXF -> Oracles -> Native AutoCAD -> Live
```

The phase does not claim signed construction documents. Any synthesized
geometry remains `derived_preliminary` and is traceable to its derivation
basis.

## Non-Negotiable Acceptance

- Every sheet and scenario scores at least 80/100 without averaging away a
  failing sheet or category.
- Shared values agree 100% across Canvas, PDF, XLSX, and DXF after canonical
  unit and rounding normalization.
- Load Schedule actual-source completeness is 100%. `SPARE` appears only after
  all actual circuits are represented.
- Renderers draw models; they do not recalculate engineering values.
- Native AutoCAD open/audit/save/reopen proof and deployed live proof are hard
  gates. Parser-only success is not PASS.
- Reference images and RAG documents guide features and composition only. They
  never provide runtime values or geometry.
- Live tests use isolated throwaway users/projects, tag all test rows, and
  delete only resources created by that run.

## Ownership

| Domain | Authoritative source | Consumers |
|---|---|---|
| Architecture | `ArchitectureGeometrySnapshot v2` | Canvas, floor/RCP/roof/site/section/elevation PDF and DXF |
| Electrical | Calculator output + `ElectricalLedger` | SLD, Load Schedule, BOQ-ELEC, DXF E-* layers |
| Sanitary | Calculator output + `SanitaryLedger` | Pipe PDF, schedules, BOQ-SAN, DXF S-* layers |
| Structural | Calculator output + `StructuralLedger` | STR-CALC, schedules, BOQ-CONC, DXF C-* layers |
| Package lineage | `HouseSourceLedger` + export metadata | Manifest and all artifact oracles |

## DB Rule

No migration is authorized by default. A migration requires a tracked
`DB_GAP_CONFIRMED` record showing that the existing immutable snapshot,
calculation outputs, ledger JSON, and export metadata cannot represent the
required fact safely.

## Live Data Isolation

- Never mutate user-owned projects to create acceptance evidence.
- Every live run creates a unique throwaway identity and project through the
  deployed UI/API path used by the UI.
- Cleanup is scoped by exact owner/project IDs created by the run.
- Cleanup failure is a live acceptance failure, not a warning.
- Existing project `7eff304a-affb-4c7e-b2db-300335f36575` is a manual
  regression target only; automated tests must not edit or delete it.

