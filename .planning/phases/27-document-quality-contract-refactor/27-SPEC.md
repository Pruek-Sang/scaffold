# Phase 27 SPEC - Document Quality Contract Refactor

Status: DRAFT / opened from user manual QA on 2026-06-07
Scope: Planning only. No runtime implementation in this artifact.

## Why Phase 27 Exists

Phase 24/25 gates proved that SCAFFOLD can generate and open many artifacts, but the latest manual QA report proves a deeper problem: the files are not yet acceptable as real residential BIM deliverables.

The target is not "file exists". The target is:

```text
openable -> readable -> inspectable -> domain-correct -> cross-document-consistent -> live post-deploy proven
```

Phase 27 upgrades the document system from parser-pass artifacts to source-linked, readable, cross-consistent house deliverables.

## Primary Evidence

Read these before any Phase 27 implementation:

1. Obsidian original report:
   - `C:\Users\Welcome\Documents\Obsidian Vault\Report  ความถูกต้อง.md`
2. Snapshot for repo-side continuity:
   - `scratch/obsidian_report_snapshot/OBS_REPORT_CONTEXT.md`
   - `scratch/obsidian_report_snapshot/contact_sheet.png`
3. User attachments from 2026-06-07:
   - `C:\Users\Welcome\.codex\attachments\93c1c4ef-4c9b-4c81-a8f1-cdc4ce316190\pasted-text.txt`
   - `C:\Users\Welcome\.codex\attachments\7e6db5df-ca89-477f-8dd1-74e6809b\pasted-text.txt`
4. Existing canonical/test docs:
   - `src/docs/testing/SCAFFOLD_TEST_CANONICAL_AND_COVERAGE.md`
   - `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
   - `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
   - `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
   - `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md`
   - `src/docs/SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md`
   - `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`

## Product Problem Statement

Current code has registered generators and live tests, but manual QA shows:

- PDF/XLSX/DXF/LSP can pass parser checks while still being unreadable or technically shallow.
- Some generated documents contain unexplained raw values, wrong discipline content, zero prices, missing floor/room breakdowns, and weak drawing semantics.
- Document Preview is not inspection-grade. It can display/download files, but it does not prove the content is correct, readable, source-linked, or consistent with related files.
- There is no single canonical "one-house deliverable" contract tying the model/spec/design_run to every document, schedule, BOQ, CAD, and helper script.

## Non-Negotiable Acceptance Principle

A document must not be called PASS unless it satisfies all required layers for that document:

| Layer | Meaning | Fail Examples |
|---|---|---|
| Format proof | File opens with real parser and has correct encoding/MIME/size | 200 OK only, empty file, mojibake |
| Readability proof | User can visually read labels/tables/title blocks in preview or extracted text | tiny fonts, overflow, dark background with invisible text |
| Semantic proof | Required headings, units, sheet codes, table headers, and domain terms exist | generic title, no units, no schedule columns |
| Domain oracle | Engineering logic is internally valid | SLD without topology, pipe layout without slope/riser, BOQ zero prices without source status |
| Cross-doc oracle | Related files share the same source IDs and values | SLD breaker absent in Load Schedule or BOQ-ELEC |
| Live proof | The above happened from deployed product after CD, not fixture-only | local-only artifact, test-created export not exposed through UI |

## Required Product Output Set

The current product generator set is 16 canonical exports. Phase 27 must not silently expand or shrink the required set without updating the registry and tests.

Current registered/current set from code/docs:

1. `OWNER-SUMMARY`
2. `FLR-PLAN-PDF`
3. `FLR-PLAN-DXF`
4. `BOQ-ARCH`
5. `BOQ-ELEC`
6. `BOQ-SAN`
7. `BOQ-CONC`
8. `BOQ-DW`
9. `LOAD-SCHEDULE`
10. `FIXTURE-SCHEDULE`
11. `REBAR-SCHEDULE`
12. `STR-CALC`
13. `PUMP-CALC`
14. `SLD`
15. `PIPE-LAYOUT`
16. `AUTOLISP`

If future docs such as A2/A6/A7/C3/C4/E3/E4/X2/X3 are included in a gate, they must be explicitly marked current with generator+contract+live proof, or future/non-blocking with no fake PASS.

## Per-Document Minimum Contract

### OWNER-SUMMARY

Must become a real owner-facing project report, not a raw dump.

Required:
- Layout similar to the first pasted executive-summary reference.
- Project name, project code, generated timestamp, spec version, and design_run id placed cleanly in a header area.
- Sections: project status overview, program summary, budget summary, open issues, risks, change orders, summary notes.
- Raw calc values may appear only in formatted tables with labels, units, and explanation.
- No unexplained `gfa_m2`, `main_current_a`, etc. floating in the file.

### FLR-PLAN-PDF

Required:
- Both floors readable at normal preview scale.
- Room names, areas, dimensions, north arrow, scale bar, title block, sheet code, project metadata.
- Lower-right title block text must be anchored within table cells. No overflow or floating text.
- Text must be large enough to read. No microscopic labels.
- Must match `FLR-PLAN-DXF` room/floor geometry where source supports it.

### SLD

Highest priority defect.

Required:
- Real single-line diagram, not prose/table.
- Topology: utility/meter -> main breaker -> panel -> branch circuits.
- Branch circuit labels, breaker ratings, wire/conduit sizes, grounding/ELCB where applicable.
- Symbol legend or recognizable symbols.
- Must cross-check with `LOAD-SCHEDULE` and `BOQ-ELEC`.

### LOAD-SCHEDULE

Required:
- Real panel schedule. The current dark table with one pump row is not acceptable.
- One-phase schedule must include circuit, description, poles, breaker, wire, conduit, connected load, totals.
- Three-phase schedule must include A/B/C phase columns and balancing totals.
- Formulas/totals must be internally consistent.
- Must cross-check with SLD and BOQ-ELEC.

### PIPE-LAYOUT

Required:
- Legible sanitary/plumbing drawing.
- Split whole-house routing from bathroom/kitchen focused detail if needed.
- Must show supply, drain, vent, diameter, slope, riser/main stack, cleanout/fixture links where source supports it.
- Must cross-check with `FIXTURE-SCHEDULE`, `PUMP-CALC`, and `BOQ-SAN`.

### FIXTURE-SCHEDULE

Required:
- Fixture count/type/room must match the pipe layout and brief.
- WSFU/DFU and room association must be present where applicable.
- It is acceptable only if it reconciles with the sanitary drawing.

### REBAR-SCHEDULE

Required:
- Similar depth to bar bending schedule reference.
- Columns: item no, description, bar mark, unit qty, total qty, dia, actual length, shape code, dimensions, unit weight, actual weight.
- Must cross-check with structural calc and BOQ-CONC.

### STR-CALC

Required:
- Compact is acceptable, but headings must be clean and complete.
- Must include enough member/load/foundation assumptions to support rebar/concrete BOQ.
- Must not claim engineering-grade if source data is preliminary.

### PUMP-CALC

Required:
- Compact is acceptable, even one page if complete.
- Must include demand, fixture count, tank volume, reserve, pump sizing, units.
- Must cross-check with pipe layout and fixture schedule.

### BOQ-ARCH / BOQ-ELEC / BOQ-SAN / BOQ-CONC / BOQ-DW

Required:
- No generic shallow rows.
- No unexplained zero unit prices. If price source is missing, fail or mark as `NO_PRICE_SOURCE` in a controlled way, not PASS.
- Every row must include quantity, unit, unit price, amount, source/category, and trace to model/calculation/catalog where supported.
- Floor/room breakdown is required for architecture/concrete and door/window items.
- Electrical BOQ must include circuits, wires, conduits, breakers, outlets/fixtures where generated.
- Sanitary BOQ must not contain Solar PV or unrelated electrical items.
- Door/window BOQ must reconcile with openings/floor plan, not only two door rows for a multi-floor house.

### AUTOLISP

Required:
- AutoLISP is a helper script, not a DWG replacement and not the one-house CAD file.
- MVP CAD deliverable remains `FLR-PLAN-DXF`.
- Script must have audit header, commands such as draw/label/dim, canonical layers, and room/dimension ids matching source where supported.
- Repeated hardcoded room lists should be replaced or generated from a shared source payload.

### One-House Deliverable

Required:
- There must be a clear package or manifest that answers: "What files form this one house?"
- Per-floor DXF/PDF can exist, but the package must map all floor files, schedules, BOQs, calculations, and helper scripts to the same `project_id`, `spec_id`, `design_run_id`, and source ledger.
- No document may silently use a different room/circuit/fixture/rebar source set.

## Expiry / Stale Export Policy

User does not want confusing expiring files by default.

Phase 27 rule:
- Do not add time-based expiry unless product owner explicitly approves.
- Prefer version-based stale status: if spec/design_run changed, mark old exports stale but keep them downloadable with a warning.
- Any expiry behavior must be visible in UI and documented in export metadata.

## Out Of Scope For This Phase

- DWG generation.
- Full legal construction-grade certification.
- Expanding beyond Thai residential buildings up to 3 floors.
- Replacing the whole backend architecture.
- Large visual redesign unrelated to document correctness.

