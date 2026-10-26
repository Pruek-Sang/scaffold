# Phase28I - Actual SLD PDF Source, Text And Bus-Port RED

## Task Identity

2026-10-18 Asia/Bangkok, Artesia self-test/self-review; STOP protocol Phase3.
Canonical dirty checkout D:/Linux_Work/SCAFFOLD_canvas_detail, HEAD
299a94b6693ba2fc1a2620d8b5be5b0708818763. Goal ACTIVE, full36baseline incomplete.
Status ACTUAL_SLD_PDF_ASSERTION_RED; no production repair/push/deploy.

## Authority References And Context Receipt

Route: document generator/geometry, CONTEXT_ROUTER. AGENTS, ROADMAP/STATE,
28-SPEC/28-CONTEXT/28I-PLAN and referenced Goal retain source truth, readable
CAD/PDF/XLSX text, min2.5paper mm and strict actual-file/native/Cloud gates.
Report item12/R16-E601-3 and R16-X-1 cover visible bus/branch topology, principal
text and same-source document correctness. Root mechanism was recorded in RCA
section5 BEFORE new tests. LIVE_ACCEPTANCE_TEST_PROTOCOL/REVIEW_PACKET_CONTRACT,
CAD_DOCUMENT_SKILL_ROUTING, CAD/PDF skills and graph tooling retain scoped proof.
No external reviewer/subagent or copied upstream engineering values.

CodeGraph exact SLDGenerator query and source inspection traced real calculator/
enrichment -> shared ElectricalTopologyModel -> SLDGenerator -> actual API PDF
download. Current source _draw_device_label sets4.8pt; _draw_row can shrink to
3.4pt. _draw_topology_graph changes branch startX to breakerX, while final
_topology_layout scale override makes the panel-bus symbol4mm per unit. The
printed phase bus therefore does not span those branch starts.
Document graph entry: src/docs/50_LLM_WIKI/generated/scaffold_docs_graph_index.md.
These navigation results are not CAD/runtime acceptance.

## Acceptance Contract

1. MUST: real recomputation1P/3P and fresh actual Brief/spec-revise/design/
   PostgreSQL/API SLD downloads; no substituted calculator or PDF results.
2. MUST: exact source circuit inventory once in diagrams and once in detail;
   all17visible detail-cell values per circuit agree with the source. Read real
   logical grid cells/words, not hidden model metadata or a fixed single baseline.
3. MUST: principal circuit/load/RCD text and EVERY detail cell have at least
   2.5paper mm embedded-font declared cap height and remain inside the page.
   This is font-metric metrology, not final glyph-outline/native CAD proof.
4. MUST: actual printed branch paths touch the source bus port or its actual
   contiguous bus ink. Real horizontal distributed bus taps are permitted;
   unrelated line crossings are not treated as electrical junctions.
5. MUST: genuine RED/logs/exits/source freeze and independent exact-owned cleanup;
   altered actual-PDF copies must be rejected by the inventory/value reader.
6. NON_GOAL of this checkpoint: full E-601 CAD/native, physical wiring/safety,
   current semantic browser gate or full Goal acceptance. Those remain OPEN.

## Verified RCA And Measurements

Both fresh actual API PDFs retain21circuits and4A3 landscape pages:2diagram
pages and2detail schedules. Source raw fields, circuit identity and every detail
value are correct within this source variation, not safety/eligibility approval.

All408measured principal/detail spans per API PDF use4.8pt embedded Sarabun.
Embedded OS/2 cap height is700/1000em: physical declared cap height is
1.185333380434248mm, below2.5mm. Coverage includes all17detail fields per circuit,
not just the CKT column. The reader supports real cell bounds/multiline words;
it does not force future fixes to keep one tiny baseline or a fixed page count.

20of21printed panel-bus-to-breaker paths do not contact the source phase bus
port or its visible connected bus ink. For example C-01's start is about
108.20paper mm from that bus ink, despite its JSON source graph edge being
present. The target breaker port is reached; the far end floats away from the
phase bus. Actual rasters show the disconnected branch starts. This is a
SCHEMATIC PDF connectivity defect, NOT proof of actual installed cable faults.

The reader obtains the actual graph frame from PDF strokes, uses the source
declared symbol ports and production placement mapping to locate device ports,
then independently reads actual PDF path endpoints/bus strokes. This proves
port/ink consistency, not independent overall equipment-layout design. It follows
contiguous horizontal bus extensions only on the source bus plane, so ordinary
crossings elsewhere cannot manufacture a pass. Other N/PE/junction/clash/native
predicates remain required; this is not a general circuit simulation engine.

## Changed Files

| File | Change / ownership |
|---|---|
|src/backend/tests/helpers/report_sld_pdf.py|Actual PDF generation/readback, logical-cell values, embedded cap metrics and printed bus-port oracle|
|src/backend/tests/services/test_phase28i_report_sld_pdf.py|9actual-source cases including3altered-real-PDF reader controls|
|src/backend/tests/integration/test_phase28h_design_run_roundtrip.py|2actual API1P/3P SLD downloads with exact source/manifest/file checks|
|scratch/run_phase28i_sanitary_baseline.py|Explicit sld family; previous targets/default unchanged|
|scratch/audit_phase28i_sld_baseline.py|Independent reopen/source/manifest/cleanup and real PDF rasters|
|RCA/coverage/phase/Goal/Obsidian|Latest scoped evidence and remaining gaps|

No PDF/DXF generator, calculation, symbol registry or wiring logic was changed.
Existing dirty production edits predate this continuation. PDF outputs are
generated by the real application, not handcrafted replacements.

## Evidence Matrix

| Requirement | Verification | Status | Remaining gap |
|---|---|---|---|
|1|Actual unit recomputation and fresh real API SLD export/download|BOUNDED_CONTROL|No new E-601 CAD/native/Cloud generation|
|2|Exact21circuit diagram/detail IDs and17detail fields each;3PDF corruption controls|BOUNDED_CONTROL|Upstream conductor/AC/stair/protection defects remain|
|3|All408principal/detail text spans per fresh API PDF below2.5mm|ASSERTION_RED|No typography/pagination repair; legend/other notes/native ink still open|
|4|20of21actual printed branch starts do not join their phase bus|ASSERTION_RED|No schematic routing repair; other net/port/junction semantics open|
|5|998source files unchanged;11PDFs reopened;6owned projects absent|EVIDENCE_BOUND|Not full regression, actual CI or Cloud acceptance|

## Verification Log

Cwd D:/Linux_Work/SCAFFOLD_canvas_detail. Python
scratch/tooling/phase28i-checks/Scripts/python.exe -X utf8.
Environment names: PYTHONPATH, DATABASE_URL, DATABASE_SSL, DEBUG,
SCAFFOLD_SKIP_DB_SEED(unit only). API uses owned local PostgreSQL55439.
No mocks, skips/xfail, request interception, fake server or core-result stubs.

1. Initial scratch/report-sld-baseline-20261018: unit6FAIL3PASS6.08s and API
   failures from a None line-width on fill-only PDF backgrounds. This is an
   ORACLE TypeError, NOT the product RED. Logs/freeze remain unchanged.
2. After selecting actual stroke paths, scratch/report-sld-proof-20261018:
   unit4FAIL5PASS5.82s, API2FAIL14.44s, actual exits1/1. First independent audit
   reopened11PDFs and verified4then-owned projects absent; receipt retained.
   That first text check covered principal ID spans, not all detail cells.
3. Self-review strengthened coverage to every detail cell plus diagram load/RCD
   text and actual logical grid/word grouping. No acceptance minimum or product
   behavior changed. Same inventory/port criteria retained; first results kept.
4. Definitive command:
   `scratch/run_phase28i_sanitary_baseline.py --output scratch/report-sld-fulltext-proof-20261018 --family sld`.
   Unit9cases4FAIL5PASS19.76s, API2cases2FAIL17.63s;0errors/skips, actual exits1/1.
   The4unit failures are2text and2bus cases.2numeric controls plus3altered-output
   reader controls pass. API cases record BOTH defect sets before asserting.
5. Before/after998-source freeze matched. Manifest SHA256
   62d46cb6747e904c81a78c4394574e498e288a18e085f496cfc29889632b31a8.
6. `scratch/audit_phase28i_sld_baseline.py --base scratch/report-sld-fulltext-proof-20261018`:
   exit0;11actual uncorrupted PDFs independently reopened, manifest/source values
   checked; all6exact-owned projects across3runs independently absent. It rendered
   two diagnostic PNGs from the real API PDF. Audit exit0 binds RED, not correctness.
7. Ruff helper/unit/API/runner/auditor: exit0. Not the full regression suite.

The earlier native-panel glyph helper's subset-cmap AttributeError was a separate
read-only diagnostic, not an executed engineering RED. The SLD reader uses the
embedded OS/2 cap metric explicitly and fails when that metric is unproven.

## Visual And Runtime Evidence

Definitive root scratch/report-sld-fulltext-proof-20261018 contains full unit.log/
api.log tracebacks, JUnit, commands/exits, source-manifest.json, actual PDF/source
models/readbacks and independent receipt.json. actual-sld-first-page.png and
actual-bus-closeup.png are genuine PDF rasters, visually inspected. No redrawn
or fabricated corrected diagram. Canonical Latest CAD house images unchanged.
No Actions upload, push/deploy or Cloud/auth/database mutation.

Three sensitivity controls redact one actual diagram label, add a duplicate
label, or replace one actual printed connected-VA value. Isolated PDF copies
are rejected; original saved files remain unmodified and are never presented
as corrected output. Source graph counts are not used to excuse missing ink.

## Known Risks And Unverified Items

Current E-601 CAD/native could differ from the PDF renderer; do not generalize
these measurements to CAD without its own exact-file proof. N/PE separation,
all junction/port/symbol collisions, truncated long labels, legend/other text,
actual glyph-outline metrology, protection/utility/PV applicability, full36
baseline, business/prices/BOQ, full regression and actual CI/Cloud remain OPEN.
Human actual CAD editing is DEFERRED. No production repair before the full
required baseline gate or explicit human sequencing change; Goal not complete.
