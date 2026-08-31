# Phase 28I - Engineer-Takeover CAD Truth Audit And Accuracy Closure

Status: IN EXECUTION
Canonical implementation worktree: `D:\Linux_Work\SCAFFOLD_canvas_detail`
Baseline source SHA: `869c45e86f1a6c0d347876074a9df30bc2ee8b34`

## Objective

Deliver an engineer-takeover baseline, not a construction or permit set, through
one source-owned pipeline:

```text
Prompt -> Brief -> Spec -> Design Run -> Calculators -> Ledgers
       -> Drawing Models -> Canvas/PDF/XLSX/DXF -> Oracles -> Native -> Human
```

The target ZIP is discipline based: `A-ARCH.dxf`, `E-ELECTRICAL.dxf`,
`P-SANITARY.dxf`, and conditional `S-STRUCTURAL-PRELIM.dxf`. The existing
`floor-*.dxf` package remains for one compatibility cycle and cannot be called
the Phase 28I package.

## Hard Contract

- Truth and cross-artifact shared values: exactly 100% after canonical unit and
  display-rounding normalization. Coordinate export tolerance is at most 1 mm;
  money tolerance is 0.01 THB.
- Drafting: every mandatory sheet and every drafting category is at least
  80/100. Scores are never averaged across a failing sheet or category.
- Native: production bytes open, AUDIT, save DWG, reopen and AUDIT in AutoCAD.
- Human: AutoCAD GUI layer isolation, entity edits, plotting and save/reopen are
  externally signed off.
- Structural output remains `NEEDS_ENGINEER_INPUT`; no source geometry is
  invented to fill a sheet quota.
- `semantic_presence_score` is informational. It cannot produce final PASS.
- Every sheet states lineage, standards/profile versions, source status,
  assumptions/gaps and `NOT FOR CONSTRUCTION`.
- No runtime LLM or reference image may create engineering values, geometry,
  routes, prices or quantities.

## Execution Checklist

| Wave | Exit condition | Status |
|---|---|---|
| 28I-0 | Freeze source SHA, deployed artifacts and existing native evidence | COMPLETE |
| 28I-1 | Old-defect matrix classifies FIXED/PARTIAL/UNPROVEN/REGRESSED | COMPLETE |
| 28I-2 | Versioned authority registry; nonofficial sources are reference only | COMPLETE |
| 28I-3 | Semantic score split from truth/drafting/native/human final gate | COMPLETE |
| 28I-4 | Prompt/Brief/Spec provenance proves no field first appears in renderer | PARTIAL_LOCAL |
| 28I-5 | Formula authority and independent recompute report | TRUTH_PASS_AUTHORITY_NEEDS_REVIEW |
| 28I-6 | Unit/rounding/conversion audit | LOCAL_COMPLETE |
| 28I-7 | Package/file/sheet/truth/gap contracts embedded in delivered ZIP | LOCAL_COMPLETE |
| 28I-8 | WCS, origin, orientation, scale, styles, layers and title blocks | LOCAL_COMPLETE_AEP |
| 28I-9 | A-ARCH discipline package from source architecture model | PARTIAL_LOCAL |
| 28I-10 | E-ELECTRICAL package with plan/SLD/schedule parity | LOCAL_COMPLETE_NEEDS_LIVE_HUMAN |
| 28I-11 | P-SANITARY floor plans/riser/schedules with route parity | LOCAL_COMPLETE_NEEDS_LIVE_HUMAN |
| 28I-12 | Conditional structural preliminary package with visible gaps | LOCAL_CONTRACT_COMPLETE_NOT_GENERATED_NO_SOURCE |
| 28I-13 | Canvas/PDF/XLSX/DXF exact parity | NEEDS_LIVE_ARTIFACT_REGISTRY |
| 28I-14 | Discipline split delivered; legacy retained one deployment | LOCAL_COMPLETE |
| 28I-15 | DWS/style/parser/reference/editability/native automation | LOCAL_COMPLETE_NEEDS_DEPLOYED_BYTES |
| 28I-16 | Rendered layout clipping/readability/lineweight rubric | LOCAL_COMPLETE_NEEDS_HUMAN_GUI |
| 28I-17 | Human AutoCAD GUI sign-off | PENDING |
| 28I-18 | Variation and tamper matrix | PARTIAL_LOCAL_ABC_AND_MUTATIONS |
| 28I-19 | Exact-SHA deploy and live UI/Preview/Download/native evidence | PENDING |
| 28I-20 | Post-parity refactor, review packet, handoff and main merge | PENDING |

## Boundaries

- Do not rewrite `dxf_generator.py` wholesale or refactor it together with
  `dxf_architectural_views.py`.
- Do not modify a calculator formula solely because an old standard name is
  present. First bind an authority clause and add an independent regression
  fixture.
- Do not add a database migration without a tracked `DB_GAP_CONFIRMED` record.
- Do not alter Pipe Layout PDF unless exact ledger parity proves a regression.
- HVAC, fire protection and geotechnical CAD are unsupported in this phase and
  must be reported rather than synthesized.
