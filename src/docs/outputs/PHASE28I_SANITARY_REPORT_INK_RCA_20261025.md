# Phase28I Sanitary Report Ink RCA

Status:RETAINED_SOURCE_RED. Full Goal ACTIVE,not release acceptance.
Broad R1 suite1739PASS8FAIL231.09s,0errors/skips;lineage-north-fit-related-
regression-20261025.log/xml. Additional retained-report tests exercise callout
writer/reader/pipe style,not new add_anchor/north functions. Do not infer R1
causality merely because a broader suite now includes them.

## Confirmed Owners Before Implementation

1. discipline_dxf_package._draw_sanitary_paper_callouts uses fixed name/reference
baselines. Retained actual Standard SHX glyph extents exceed nominal height;
reference overlaps name0.429953mm. Measure actual extents and retain0.5mm ink
gap without shrinking text or dropping a name/reference.
2. cad_rendered_drafting_gate._paper_callout_text_collisions exempts same-owner
fixture/room name/reference with continue. Must check their actual clearance,
as existing same-owner RCP checks do,not blanket exemption.
3. Forced mutation uses actual get_placement point but forces LEFT alignment
against a RIGHT-aligned primary,so the two spans can merely touch. These2FAIL
are invalid mutation setup,not product RED. Reuse primary alignment AND point;
retain positive overlap assertion and require reader rejection.
4. drawing_conventions P-PIPE-CW/P-PIPE-SAN both CONTINUOUS0.35mm,only color
differs. Real RenderContext confirms identical monochrome ink. Declare CW0.25mm
versus drainage0.35mm centrally;vent remains dashed0.25mm. No topology/size/
slope/quantity/engineering calculation change or project-specific styling.

Correct invalid mutation then rerun17retained-source controls before production
edits. Keep immutable historical defects/positive overlap assertions. Then real
writer/reader/style checks,full regression/native;R1fit/R2routing stay separate.

## Local RED / Repair Result

Corrected mutation8FAIL9PASS11.54s;all8 now actual writer/reader/ink failures,
not invalid forced alignment. Kept full historical fixture and positive defect
assertions. Writer now measures actual reference/name ink and only moves the
reference downward as needed to preserve0.5mm gap;no font shrinking/source edit.
Reader checks same-owner real ink instead of unconditional exemption. Canonical
primary cold-water layer now0.25mm,drainage0.35mm,vent dashed0.25mm. This is
primary layer style scope,not proof all legacy sharedS-PIPE graphics distinguish
systems;legacy/native-all remains a separate open gate.
Retained-source17controls plus new lineage/north4controls21PASS10.94s,exit0.
Ruff6scoped filesPASS. Broad rerun required before any global green claim.

Second broad1739PASS8FAIL221.10s now fails fixed nominal reference-baseline
assertions in joint-leader tests,not the previous8report tests. Readability fix
intentionally lowers only the reference by measured glyph overflow(.429953mm
on these fonts). Human contract prioritizes readable ink over nominal label
packing. Update expected reference Y with an independent fresh-text glyph probe,
not deletion/tolerance widening:primary coordinates exact,reference X exact,
reference Y exact measured formula,paper height unchanged,gap>=0.5mm and all
original leader/source/no-shared-trunk checks remain. This is an explicit
contract adjustment for measured readability,not hidden regression suppression.

## Current Verification

Exact baseline metrology now uses abs1e-9,rel0. Current full affected run
1765PASS1FAIL272.26s,0errors/skips;all retained ink/routing controls pass.
The remaining protected-wall layout failure is recorded separately in
PHASE28I_E201_FRESH_API_BUDGET_RCA_20261025.md,not hidden as a passing rerun.
Same failed onefloor source full regeneration/truthPASS,primary native38pages
AUDIT0/0;actual physical-scale/drafting/panel/sanitary-schedule readersPASS,
RCP26arc legsPASS. This is frozen-source local replay,NOT new API/Cloud.
Legacy named-record native persistence1PASS;legacy plot guard still fails on
old layout IDs. Full original source/detail/regression/native/live gates OPEN.
