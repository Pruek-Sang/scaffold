# Phase 28I Baseline And Old-Defect Matrix

Baseline source SHA: `869c45e86f1a6c0d347876074a9df30bc2ee8b34`
Audit date: 2026-08-25
Final baseline verdict: `NEEDS_EVIDENCE`

## Delivered Shape At Baseline

- The canonical DXF export is a ZIP with `dxf/floor-1.dxf` and
  `dxf/floor-2.dxf`, not discipline files.
- Two floor files expose two primary floor layouts plus twelve auxiliary paper
  layouts. A layout count is not an accuracy score.
- AutoCAD 2026 Core Console evidence proves DXF open/AUDIT/save DWG/reopen/AUDIT
  for the prior deployed package. It does not prove GUI readability or editing.
- The old `92.86-100` score measures XDATA/source markers, engineering marker
  presence, a title block, viewport, annotation marker and canonical layers.
  It is now named `semantic_presence_score`.
- No `.dws`, `.ctb`, `.stb` or `.pc3` asset exists in the tracked repository.
  A text placeholder must not be presented as an AutoCAD standards file.

## Old-Defect Matrix

| Defect from Report/Obsidian | Baseline status | Evidence and remaining gap |
|---|---|---|
| SLD rendered as prose/table instead of a connected diagram | PARTIAL | 28H produced topology and native/vector evidence, but Phase 28I discipline package, exact paired artifact and GUI symbol/readability sign-off remain unproven. |
| BOQ Solar leakage, wrong discipline and zero/missing totals | PARTIAL | 28H BOQ oracle passed its scenario set; Phase 28I must repeat independent recompute and mutation coverage across none/ready/installed Solar and exact discipline files. |
| Load Schedule contains few actual rows and many false SPARE rows | PARTIAL | 28H exact-field checks exist for its scenarios; new discipline package and expanded variation matrix are not yet proven. |
| Pipe Layout unreadable or decorative | PARTIAL | Source fixture/route/diameter/slope evidence exists in PDF and riser, but editable sanitary plans per floor and human coordination review are missing. |
| Sparse/repeated room layout | PARTIAL | DrawingSet and Canvas variants exist; objective parity and drafting scores for each Phase 28I scenario are not yet attached. |
| Canvas cumulative resize/zoom drift | PARTIAL | Prior live visual flow passed; exact Phase 28I SHA and expanded viewport matrix remain unproven. |
| Preview and Download do not reference the same export bytes | PARTIAL | Prior live anti-forgery evidence exists; new package must reprove export ID and SHA equality. |
| CAD opened by parser only | FIXED | Prior canonical/variation DXFs passed AutoCAD Core Console round-trip. GUI editability remains a separate unproven gate. |
| CAD sheet score presented as visual/engineer-ready percentage | FIXED | Schema `/2` exposes `semantic_presence_score`; final gate requires independent truth/drafting/native/human evidence. |
| Discipline-based A/E/P/S CAD handoff | UNPROVEN | Package contract exists, but discipline DXFs have not been rendered or deployed yet. |
| Native AutoCAD GUI layer/edit/plot workflow | UNPROVEN | Requires human evidence; Core Console cannot substitute for GUI sign-off. |
| Paired PDF/DXF dimensions from one artifact registry | UNPROVEN | Baseline cross-artifact verdict explicitly reports absent floor-plan PDF evidence in the CAD ZIP. |

No row is classified `REGRESSED` at the contract-only checkpoint. That is not a
final claim: regression status is recalculated after local, CI, native and live
tests run against the implementation SHA.

## Local Implementation Checkpoint - 2026-08-31

Checkpoint verdict: `LOCAL_PASS / FINAL_NEEDS_EVIDENCE`

This checkpoint is bound to uncommitted local source based on
`869c45e86f1a6c0d347876074a9df30bc2ee8b34`. It is not production evidence.

| Item | Current status | Evidence and remaining gap |
|---|---|---|
| Discipline package | `PARTIAL_LOCAL` | Canonical ZIP contains editable `A-ARCH.dxf` (3 sheets), `E-ELECTRICAL.dxf` (7), and `P-SANITARY.dxf` (7). Structural is correctly not generated because the canonical scenario has no proven structural source. Architecture still lacks the full site/roof/section/elevation family for this scenario. |
| Exact CAD truth | `LOCAL_PASS` | `proofs/cad_discipline_truth.json` passes 192 checks for canonical and 158/192/192 for A/B/C, including exact IDs, fields, hashes, source-model consistency and WCS coordinate parity within 1 mm. |
| Formula and units | `TRUTH_PASS_AUTHORITY_NEEDS_REVIEW` | `proofs/calculation_truth_audit.json` has no truth errors, but final status is `NEEDS_REVIEW` because electrical, Solar, sanitary and structural numeric profiles do not all have exact authority-clause activation. |
| WCS/orientation | `LOCAL_PASS` | A/E/P plan geometry uses one millimetre WCS, `X=East`, `Y=North`; orientation transforms and north arrows are checked for north/east/south scenarios. |
| Native AutoCAD | `LOCAL_PASS` | AutoCAD 2026 Core Console v6 opened/AUDITed/saved/reopened/AUDITed canonical+A/B/C floor and discipline files; 69/69 assertions passed with zero audit errors. |
| Rendered drafting | `LOCAL_PASS` | AutoCAD-plotted PNG/PDF evidence covers all 17 canonical sheets. Machine rubric passes 17/17, every category is 100, and room-grid/callout collisions are zero. P-201/P-202/P-701 were also inspected visually. This is not GUI engineer sign-off. |
| SLD | `PARTIAL_LOCAL` | E-601 is a connected editable SLD with source-backed devices, ports and labels and passes local topology/native/render gates. Exact production bytes and GUI symbol/readability review are still missing. |
| Sanitary plans | `PARTIAL_LOCAL` | P-201/P-202, riser, fixture/route schedules and wet-room detail exist with exact fixture/route fields. AutoCAD visual review caught and fixed room-label clashes; production and engineer review remain missing. |
| BOQ | `PARTIAL` | No new DB/API workbook round-trip was completed in this checkpoint. Existing pure truth tests pass, but local PostgreSQL was unavailable, so BOQ live correctness cannot be upgraded. |
| Canvas/PDF/XLSX/DXF parity | `NEEDS_EVIDENCE` | CAD internal trace is consistent, but `proofs/cross_artifact_verdict.json` correctly remains `NEEDS_EVIDENCE` because paired floor-plan PDF and one live artifact registry are absent. |
| Human AutoCAD GUI | `UNPROVEN` | Core Console and rendered images cannot prove layer isolation, grip edits, DIMENSION/MText/block editing, plotting and save/reopen in the GUI. |

### False-Green Defects Found During This Checkpoint

1. The first machine drafting score reported 100 while a room label crossed a
   structural grid. A scale-aware room/grid clearance oracle now hard-fails the
   sheet and a mutation test proves the failure.
2. After the grid fix, the machine score again reported 100 while sanitary
   callout leaders crossed bathroom labels. A room/callout clearance oracle and
   deterministic lower-left wet-room annotation lane now hard-fail this class.
3. A paired Floor Plan probe exposed PDF scale `1:50` versus DXF scale `1:75`.
   PDF and legacy floor DXF now use one source-selected scale contract, and the
   generator fails closed if visible rendered bounds cannot fit that scale.
4. Increasing the paper viewport height made the scale test green but placed
   the viewport outside AutoCAD PC3 printable margins. The rendered gate
   rejected all 17 sheets, and the viewport expansion was removed.
5. Compressing sanitary callouts made the floor extents fit but reduced actual
   readability. The rendered gate rejected P-201/P-202/P-701 for text and
   leader conflicts, and that compression was removed.
6. The final v6 design keeps exact electrical/sanitary entities in legacy floor
   Model Space for discipline projection, freezes the 11 `E-*`/`S-*` layers in
   the paired Floor Plan viewport, and computes clipping against only layers
   visible through that viewport. Anti-regression tests prove source IDs remain
   exact and the viewport isolation is persisted in delivered DXF bytes.
7. Canonical/A/B/C PDF and DXF drawing scales match for every generated floor:
   canonical `1:50/1:50`, A `1:100`, B `1:75/1:50`, and C `1:75/1:50`.

Local evidence:

- package ZIP SHA-256:
  `78f25c463f04b15282d763944b5c185631262fff6a553787d4e2571bb2df3136`
- native verdict SHA-256:
  `3e15bf72a020d2fe4c2f2de42f997197cdf7c495f986058b2277ff46b9e469bf`
- drafting verdict SHA-256:
  `8bb080adad1fedab10c96f129a7006b05a4919b4e8203ea9064ec63e26371ed6`
- evidence directory:
  `scratch/acceptance-runs/phase28i-native-run-25690831-floor-viewport-fix-v6`
- regression: `233 passed`; PostgreSQL-dependent integration remains unproven.
