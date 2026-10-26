# Phase28I Electrical Schedule RCA - 2026-10-14

## Verdict And Scope

The blank E-602 is a renderer/acceptance defect, NOT missing lighting or
receptacle circuits. Physical panel way positions are missing separately.
Do not conflate an incomplete factory way map with an empty logical load list.
Source/model agreement is not engineering approval: HVAC eligibility and
conflicting supply aliases remain open. No production calculation/rendering
code changed in this RCA; no new deployment/native/live acceptance claimed.

Authority: canonical D:/Linux_Work/SCAFFOLD_canvas_detail, existing Phase28I
Goal ACTIVE. Read AGENTS, Goal attachment,28-SPEC/CONTEXT,28I-PLAN,STATE/ROADMAP,
CAD skill/skill routing, graph instructions, previous panel review and actual
Obsidian E-602 comments. Existing25-row gate remains in
[panel review](PHASE28I_PANEL_MAIN_REGISTER_REVIEW_20261013.md); no global row
promoted from a read-only RCA. No external reviewers/subagents.

## Evidence Identity

Current immutable API/DB-source snapshot:
`scratch/dedicated-source-api-v4-20261013/test_phase28i_two_floor_brief_0/source-input.json`.
SHA256 `e0124f79bc703393feed9c786aa7c777e63196dfa464fcc43de96865626176c9`.
Project `10cf3185-571d-4974-940c-e46b4a4c56fa`, spec
`77c0ae39-acae-4bcf-a6ef-b166ff7ff6cc`, run
`143c6d80-76ce-4c79-abc1-6998bebbf4f2`; export_id=null.
Snapshot is not a completed public/UI export.

Retained local panel-only DXF: `scratch/panel-main-register-actual-v3-20261013/E-PANEL-LOCAL.dxf`,
SHA256 `e494e01a678b4f3556bfa83c8bb2d22841a98f21ade486c96e674f3ffec7201c`.
Workbook: same folder/LOAD-SCHEDULE.xlsx, SHA256
`1ec4b936c986ac078179c8a43085e58ddab0a49026bfdd19e76f672849f8be8a`.

Historical screenshot-linked complete DXF was reread from Obsidian
`CAD Design Review - Phase 28I/Artifacts/2026-10-10-latest-complete/E-ELECTRICAL.dxf`.
It has NO main circuit rows, but C-01 through C-21 in actual protective-detail
MTEXT. Historical and current snapshots have different source identities;
do not compare their load totals as if they were the same run.

## Current Inventory And Circuit Separation

|Type|Source placements|Circuits|Connected VA|Demand VA|
|---|---:|---|---:|---:|
|Lighting|17|C-01-C-03 (3)|240.01|240.01|
|Receptacle|40|C-04-C-09 (6)|7200.00|5760.00|
|Water heater|2|C-10-C-11 (2)|7000.00|7000.00|
|Air conditioner|9|C-12-C-20 (9)|11647.03|11647.03|
|Pump|1|C-21 (1)|343.29|343.29|
|Total|69 load-bearing placements|21|26430.33|24990.33|

Additional12 switches and1 future connection are not additional load circuits.
Every current source placement count/type matches its calculator circuit
quantity; no circuit in this snapshot mixes Lighting and Receptacle. This
verifies the retained current source, not the user's original chat log or a
complete freshly plotted current house.

Multiple light/outlet instances may share one branch circuit. Repeated device
annotations/detail views are not extra loads. Device payload load_va repeats
the owning circuit's load; summing it once per symbol would overcount. Panel
model totals are summed over circuits in electrical_models.py:268, not symbols.
Lighting240.01VA reflects sum of already-rounded branch values; not lux proof.

## Root Causes

1. Source gap: electrical_models.py:539-549 returns empty ways/circuit_slots
   when no explicit way_layout exists, while retaining21 unplaced circuit IDs.
   Circuit identity/phase/load is present; slot/busbar position is not.
2. Historical renderer coupling: 3P main rows depended on physical circuit_slots.
   Missing mapping produced only a gap note, while detail pages retained all
   loads. Fixed-position footer produced the unexplained central void.
   Evidence: old native DXF actual text inventory plus pre-fix red regression
   XML; previous renderer RCA records the branch. No original introduction
   commit or first-user-chat causal claim established in this read-only audit.
3. Acceptance gap: previous proof could accept detail inventory and totals
   without insisting on visible main rows. Thus a numeric/parser green could
   coexist with a blank professional schedule. This was not an intentional
   spare allowance and not evidence that the user omitted circuit separation.

## Existing Fix Reverified

Current electrical_panel_presentation.py:240-249 prints all source circuits
as a logical3P load register if the physical map is absent/partial; known way
assignments remain, unknown ones show NEEDS INPUT. Complete maps retain the
opposing odd/even physical format. Do not invent a factory map from C-ID parity.
Current retained main pages contain16+5 rows, all21 also in details.
Summary follows measured body; values use source A/B/C, not reference values.

Read-only independent audit rebuilt the panel from exact source and matched
retained model. Calculator/ledger/model circuit load, demand, phase and pole
fields match. Decimal sum26430.33/24990.33 matches panel totals. Existing
independent actual-DXF and workbook readers return no errors.

Newly executed focused regression:13PASS,117 deselected,0 failures/errors/skips
in6.00s. Includes absent/partial map, dense/balanced pagination, body gap and
actual blank/deleted/wrong-phase CAD rows, deleted/wrong-phase/off-center XLSX.
This is a focused run, not a fresh130/full matrix or deployed acceptance.

Receipt: `scratch/panel-rca-independent-final-20261014.json`.
Tests: `scratch/panel-rca-recheck-20261014.xml`.
Audit helper: `scratch/audit_panel_rca_20261014.py`.

## Additional Source Findings - Must Not Be Hidden

**HVAC eligibility:** orchestrator.py:2010 excludes only bathroom; every other
positive-area room receives occupants_per_room default2 and AC sizing.
constants.py:127-129 assigns zero base cooling density to Utility/Parking/Hallway,
but occupants add800BTU, then ac_unit_size chooses minimum9000BTU equipment.
The actual source contains AC Utility Room,AC Parking,AC Hallway Floor2,
each900W/1058.82VA. All feed dedicated electrical circuits via
orchestrator.py:615-638. This is source derivation, not the panel renderer.
Those three contribute3176.46VA; no load was removed/recalculated in this RCA.
Define explicit conditioned-space/AC-selection policy with source provenance
before engineering acceptance; keep legitimate selected AC loads.

**Supply alias conflict:** spec electrical.phases=3 but flat
electrical['supply.phases'].value=1, source=system_default. Calculated/model
phase_count=3. Resolver reads nested supply.phases then electrical.phases
(orchestrator.py:548-553). This confirms inconsistent source representations,
NOT that the current panel simultaneously uses1P/3P. Trace normalization and
all consumers; fail on conflicting authoritative input rather than hiding it.

**Physical engineering gaps:** circuit_slots/ways, usable_ways, module capacity
and bus rating remain unknown. Several service fields are profile defaults,
not engineer-approved equipment. Device hosts/heights/routes/protection and
photometry require separate checks. Source-conformant counts are not proof of
constructability, protection coordination, illumination or approved design.

## Closure And Prevention

- Preserve independent main AND detail row inventories and value readers;
  deleting a main row must fail even if totals/details remain correct.
- Whole-path device-ID -> room -> circuit -> calculator -> ledger -> SLD/
  schedule/BOQ reconciliation is still required on one complete current run.
- Add source-intent regressions for unconditioned rooms and conflicting supply
  fields before changing derivation; validate repeated views do not multiply BOQ.
- Current E201 full-package routing is still unresolved. Retained panel-local
  evidence does not authorize a deploy, PhasePASS, Ref80 or LOD350 claim.
- Required cloud/live file-open/native/human gates must inspect actual delivered
  bytes and source identity. No Actions/GCS uploads or new native run this turn.

Professional verdict: the shown blank table was a product defect, not missing
user instructions. Display correction is locally evidenced. Full electrical
design correctness remains NEEDS_EVIDENCE with the source findings above open.

## Independent Recheck On Current Dirty Worktree

`scratch/panel-rca-independent-reverified-20261014.json` is a fresh receipt,
not an overwritten previous result. The audit rebuilt the electrical model
from source SHA e0124f79bc703393feed9c786aa7c777e63196dfa464fcc43de96865626176c9
and compared calculator, ledger, placements, retained model, actual DXF and
actual XLSX. Inventory/value/DXF/workbook errors are all empty. Current main
rows are C-01-C-16 on E-602 and C-17-C-21 on E-602-02; the historical native
DXF still has zero main rows and all21 detail rows. Old/new totals must not be
compared across their different source identities.

This proves that the missing main rows were NOT caused by missing light,
receptacle, AC, heater or pump loads in the retained current source. The source
has separate lighting/receptacle circuits. It does not prove every intended
original-chat requirement survived compilation, nor certify the source's
HVAC selections, supply normalization or protective design. No equipment
selection, circuit quantity or engineering value was changed by this audit.

Git history inspected for electrical presentation/model tests shows commits
0a9ba79,256be74,f0dd160,0f5f512, but does not identify the introduction of the
uncommitted physical-map-dependent renderer branch. Do not assign a causal
commit or blame the user's original brief without the corresponding transcript
and code history. Acceptance prevention remains main AND detail visible-row
coverage, phase/value mutations and same-run live file-open evidence.
