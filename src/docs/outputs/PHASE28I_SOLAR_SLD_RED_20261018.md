# Phase28I - Actual Solar SLD Source-Warning RED

## Current Display Completeness Repair - 2026-11-13

Existing whole SLD/Solar modules:18PASS2FAIL20.95s. Ready/installed still omit
all3source limitation strings from visible ink;old known R16-E601-2,not a new
calculation defect. Logs/XML:scratch/phase28i-current-sld. RCA unchanged:
_solar_contract preserves warnings in topology.solar but SLDGenerator never
draws them. Add readable wrapped warnings from that same payload on schedule
pages,with pagination reserving their measured height. Do not alter source
warnings,limits,equipment,PV quantities or promote provisional approval.
Keep original unit/API none/ready/installed and altered-output controls;
no mocked warnings or special project IDs. Business correctness stays deferred;
this is source-to-visible-document completeness required by the current scope.

After producer repair:21PASS2FAIL20.98s. Both remaining failures are reader
negative-control PRECONDITIONS:they append white/tiny warnings to an actual
PDF that now already contains readable warnings,so the reader correctly finds
the original visible text. Before inserting each altered-output control,remove
only real warning ink on that COPY and prove all source messages are absent.
Then assert metadata-only/white/tiny remain unreadable;unchanged original PDF
must still expose every warning. Do not weaken the reader or product criteria.

## Task Identity

2026-10-18, Artesia self-inspection, active Phase28I/R16-E601-2.
Canonical worktree D:/Linux_Work/SCAFFOLD_canvas_detail, branch
codex/phase28-engineer-ready-cad, dirty HEAD
299a94b6693ba2fc1a2620d8b5be5b0708818763. Goal ACTIVE, protocol Phase3;
this is baseline evidence, NOT a production repair or engineering approval.
No external reviewer/subagent, push/deploy, Cloud mutation or Actions upload.
Existing dirty production edits predate this continuation and were preserved.

## Authority References

- AGENTS.md; active28-SPEC.md,28-CONTEXT.md,28I-PLAN.md; STATE/ROADMAP.
- Goal attachment2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt.
- Original Obsidian Artifacts/2026-10-16   Report issuse.md, original issue12.2.
- PHASE28I_REPORT_20261016_ROOT_CAUSE_PLAN.md and
  PHASE28I_REPORT_SOURCE_RCA_20261016.md, Solar pre-test RCA.
- SECOND_BRAIN_AGENT_OS.md, CAD_DOCUMENT_SKILL_ROUTING.md, graph tooling/index.
- LIVE_ACCEPTANCE_TEST_PROTOCOL.md and REVIEW_PACKET_CONTRACT.md.
- aether-scaffold, graphify, scaffold-cad-quality-gate and PDF skills.

## Acceptance Contract

1. MUST execute actual calculators and real API Brief/revision/design/SLD
   generation/download for none, ready, installed. Use30m2 as explicit TEST INPUT,
   not a surveyed or architecture-derived usable PV area. No core mocks.
2. MUST retain all actual source AC targets, independently verify daily energy,
   unrounded sizing/panel count/area arithmetic, and all21printed circuit rows/
   17detail fields. Never subtract PV from connected/demand circuit totals.
3. MUST distinguish no PV, future dashed reservation and installed on-grid chain;
   installed-only raw/persisted BOQ quantities agree with source. This is quantity
   and intent parity, NOT catalog suitability, physical installation or pricing.
4. MUST disclose all existing root/nested source limitations in actual PDF page
   text, visibly within page and declared embedded-font cap height>=2.5paper mm.
   Metadata-only text is not sufficient. No changed meaning/numbers to pass.
5. MUST prove reader sensitivity on separately altered real-output copies:
   missing actual PV label, metadata-only warning, visible readable warning,
   too-small warning and white warning. These copies are NOT repaired outputs.
6. MUST bind exact source, metadata/topology/manifest/download hashes, real
   project/spec/run/export and independently confirm exact-owned cleanup.
7. NON_GOAL: validated manufacturer/string/utility/service limits, all roof
   placement regions, installed wiring, current E-601 CAD/native or Cloud/UI
   acceptance. These remain required later, not silently waived.

## Root Cause And Dependency Map

orchestrator._calc_solar consumes authoritative electrical AC circuits. For this
recorded/fresh source it targets9AC circuits C-12..C-20, including already
reported unwanted ACs. Daily energy79.2kWh/(5PSH*0.8derate)=19.8kWp;
ceil(19800/550)=36modules. Source roof required84.15m2 versus explicit30m2
test input produces a roof warning. Source string_voc and mppt are also false
against their calculator DEFAULT limits, with nested messages.

electrical_models._solar_contract retains calculation fields and merges extra
spec/provenance fields. _topology_devices distinguishes ready PV-FUTURE from
installed five-device on-grid chain. SLDGenerator.generate retains full solar
metadata and uses _draw_sheet/_draw_topology_graph/_draw_device_label, but does
not render these three limitation messages on any actual PDF page. Real
downloads confirm the source-to-visible-document gap, not just a source search.

No automatic claim that19.8kWp is installed or exceeds approved main/meter:
ready is future intent; supply phase, selected equipment and utility approval
must be resolved from actual authority. The source600V/500V default thresholds
are NOT verified product ratings. Do not replace the candidate by5..8.8kWp,
remove source AC targets, raise limits, or equate gross roof with usable PV area.
Correct upstream eligibility must propagate through solar/SLD/BOQ later.

## Changed Files

| File | Scope |
|---|---|
|tests/helpers/report_solar_sld.py|Actual source/target/arithmetic/topology/BOQ and visible warning readers|
|tests/services/test_phase28i_report_solar_sld.py|6intent/audit cases plus5reader controls using real generator output|
|tests/helpers/report_panel_cad.py|Optional explicit solar input variation; original default/IDs retained|
|tests/helpers/report_sld_pdf.py|Extract unchanged embedded-font metric loop as shared helper|
|tests/integration/test_phase28h_design_run_roundtrip.py|3real API revisions/design/downloads with full source/BOQ/readback|
|scratch/run_phase28i_sanitary_baseline.py|New solar_sld target; previous families/default preserved|
|scratch/audit_phase28i_solar_sld_baseline.py|Independent reopen/source/hash/JUnit/control/cleanup receipt|
|RCA/coverage/phase/Goal/Obsidian|Executed bounded result and remaining full-scope gates|

No production calculator/schema/renderer/supply/geometry was repaired here.

## Evidence Matrix

| Requirement | Actual evidence | Status | Remaining gap |
|---|---|---|---|
|1|11unit cases and3fresh real API cases, no errors/skips|EXECUTED|Not pure UI input or original historical export|
|2|9ACtargets/79.2kWh/19.8kWp/36modules/84.15m2 and21source rows/17fields|BOUNDED_CONTROL|Original AC eligibility defect and all physical/equipment safety remain|
|3|none0PV; ready1future dashed node/no installed BOQ; installed5PVnodes/4BOQkinds with module36,other sets1|BOUNDED_CONTROL|Selection, string distribution, ratings/utility/BOQprice approval remain|
|4|ready+installed hide3source messages in actual unit and API PDF pages|ASSERTION_RED|No renderer repair|
|5|Visible12pt black accepted;4.8pt/white/metadata-only rejected; deleted PVlabel rejected|BOUNDED_CONTROL|Not all occlusion/glyph/native accessibility cases|
|6|1007source freeze;14actual PDFs and3altered controls reopened;12owned projects absent|EVIDENCE_BOUND|No full regression or actual CI/Cloud|
|7|Explicit remaining boundaries below|OPEN|No engineering/native/LOD350/Goal PASS|

## Verification Log

Cwd canonical worktree; Python scratch/tooling/phase28i-checks/Scripts/python.exe
-X utf8. Real isolated local PostgreSQL55439/scaffold_report_red_20261016.
No mock/skip/xfail, swallowed assertion or production case special-casing.

1. Initial runner --family solar_sld --output
   scratch/report-solar-sld-baseline-20261018:
   unit2FAIL6PASS13.29s/API2FAIL1PASS23.76s,0errors/skips, exits1/1.
   1007source hashes unchanged, manifest
   bf6e4726023ca82b1842132beafe9e940425b7d630326fa0a677f23e9a4cbc0c.
2. Added source-target completeness and three visible/small/white reader
   controls. scratch/report-solar-sld-proof-20261018:
   unit5FAIL6PASS11.05s/API2FAIL1PASS21.30s. Three extra FAILs were test control
   construction errors: reusing a PDF subset font to write new text extracted
   NULs. Original logs preserved; these are NOT product RED.
3. Used actual full packaged font for control-only output. Intermediate
   scratch/report-solar-sld-canonical-proof-20261018:
   unit3FAIL8PASS10.38s/API2FAIL1PASS21.63s. One control FAIL traced to font
   resource name 'Sarabun Regular' versus extracted span 'Sarabun-Regular'.
   Normalized font-name typography in the new warning reader, NOT engineering
   values or existing SLD reader thresholds. Original logs preserved.
4. Definitive runner --family solar_sld --output
   scratch/report-solar-sld-reader-proof-20261018:
   unit2FAIL9PASS10.09s/API2FAIL1PASS21.12s,0errors/skips, exits1/1.
   1007unchanged source hashes; manifestSHA256
   e58ff25588543abbcc5acd7aafd53ed22fe2699385efb8f652e985fb814df79c.
5. Independent auditor --base scratch/report-solar-sld-reader-proof-20261018:
   actual exit0,14product PDFs and3separate altered reader-control PDFs reopened,
   full source/metadata/topology/manifest hashes and intent/arithmetic/quantities
   bound;12exact-owned projects across4runs absent. receipt.json retained.
   Auditor0 confirms genuine RED and bounded controls, NOT product acceptance.
6. Ruff helper/unit/API/runner/auditor exit0. Related existing SLD family rerun
   scratch/report-sld-solar-reader-regression-20261018:
   unit4FAIL5PASS19.62s/API2FAIL16.99s,0errors/skips, exits1/1, same1007source
   manifest as the definitive Solar run. Independent prior SLD auditor exit0:
   11actual PDFs reopened;6owned projects across its declared runs absent.
   Earlier cap-height/bus-port RED and source controls remain unchanged after
   helper extraction. This is retained bounded baseline, NOT full regression PASS.
7. Canonical5entry checkpoints and original Obsidian report updated. Vault
   before108886bytes/SHA256
   fb698ccc7eb5feaababd7089c0219674fd95f56838d42522edaf6bc4ba12962f;
   after113289bytes/SHA256
   ae8a6664047b97f947c80a31c9f19f6b9d2126123cadbad4cd884887da9356e5.
   Exact old-byte prefix verified unchanged after append, not reconstructed.

## Visual And Runtime Evidence

Actual API ready SLD first page was rasterized and viewed at
scratch/report-solar-sld-reader-proof-20261018/actual-api-ready-sld.png.
It shows actual source PV READY candidate and no source-warning block. Existing
small text and schematic branch/bus defects remain under the earlier SLD packet.
Raster is diagnostic actual PDF evidence, not a newly native-published CAD house.
No canonical Latest CAD Snapshot was replaced by this partial test project.
Complete unit.log/api.log/JUnit/source/topology/readbacks/download PDFs and
receipt.json remain local. Actions uploads0.

## Known Risks And Unverified Items

R16-E601-2 is PARTIAL_RED, not fully closed. Usable roof polygons/shading/access/
structure, source AC eligibility, selected panel/inverter/string/MPPT assumptions,
service/feed/protection/utility approval, all source warnings and cross-document
propagation need corrective work and full checks. Font/page-text checks cannot
prove no overpainting, every glyph or native plotting. Existing E601text/ports,
other report rows, all36baseline, full regression, real exact-SHA CI/Cloud/live,
historical sanitary hash and business/PDF/Excel/BOQ remain OPEN. Actual human
CAD edit DEFERRED, not PASS. No production repair until baseline gate or an
explicit sequencing change; no Goal or LOD350 completion claim.
