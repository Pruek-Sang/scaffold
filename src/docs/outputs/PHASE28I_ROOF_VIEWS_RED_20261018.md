# Phase28I - Actual Roof View Geometry And Source-Coordination RED

## Task Identity

2026-10-18, Artesia self-inspection. R16-A401-1/A501-1, Goal ACTIVE,
protocol Phase3. Canonical worktree D:/Linux_Work/SCAFFOLD_canvas_detail,
codex/phase28-engineer-ready-cad, dirty HEAD
299a94b6693ba2fc1a2620d8b5be5b0708818763. Earlier dirty production changes
preserved. No production repair, external reviewer, push/deploy/Cloud mutation
or Actions upload. This packet does NOT close physical roof bearing.

## Authority References

AGENTS.md; active28-SPEC/CONTEXT/28I-PLAN, ROADMAP/STATE; Goal attachment
2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt. Original Obsidian
Artifacts/2026-10-16   Report issuse.md items5/6; source-RCA section4 and
ROOT_CAUSE_PLAN acceptance. SECOND_BRAIN_AGENT_OS, CAD_DOCUMENT_SKILL_ROUTING,
graph index/tooling, LIVE_ACCEPTANCE_TEST_PROTOCOL/REVIEW_PACKET_CONTRACT;
applicable CAD/graph/PDF skills and source drawing conventions apply.

## Acceptance Contract

1. MUST render/save/reopen actual four elevations and both persisted section
   contributors from immutable recorded input and fresh real API/design source.
   No full downloadable/native CAD success inferred from partial contributors.
2. MUST independently compare editable roof profiles to source XYZ: orthographic
   silhouette/observer-facing source faces and source fascia in four elevations;
   source face polygon/finite-section intersection and plane-equation Z for
   both cuts. Preserve source IDs/hashes, datums and no duplicated segments.
3. MUST expose the three existing coordination gaps for each roof/affected view:
   ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT,
   ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT,
   SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT. Require actual visible text/meaning,
   source roof/view/code ownership, not only status or XDATA. Component nominal
   1:50 text-height gate125model mm is NOT final viewport/paper/native approval.
4. MUST prove readers reject missing/shifted/hash-altered actual roof ink and
   accept isolated readable source notes while rejecting white/nonplot notes.
   Altered copies are reader controls only, never fixed product CAD.
5. MUST bind actual full sources/readbacks/JUnit/process exits, unchanged source
   hashes, actual DXF reopen/raster evidence and exact-owned project cleanup.
6. NON_GOAL here: physical bearing members/load path, valid storey roof hosts,
   full slab/wall/roof assembly intersection, all hidden lines/openings, final
   native scale/readability and Cloud/live/full regression. These remain
   acceptance requirements later, not waived or marked PASS.

## Root Cause And Dependency Map

Actual frozen roof properties.gaps contain all three coordination gaps above.
Actual edge_trim has a200mm preliminary fascia drop with authority status
ANALYTIC_GEOMETRY_NOT_STRUCTURAL_APPROVAL. A fascia face is not a beam or truss.
draw_elevation_views/roof_elevation_projection and _draw_frozen_roof_edges
project the actual source faces and trim. draw_section_views/_roof_face_cut
intersect finite cuts with source faces. Both drawing paths omit these existing
source coordination limitations. Their gap-note rails also omit a corresponding
source-roof note family. Existing covering/slab warnings and generic preliminary
labels do not disclose unresolved structural/host/soffit design per roof/view.

The tests separate this definite omission from the original physical complaint.
Actual geometry matches the frozen source; that does not prove the frozen
assembly supports itself. Do not silently lower eave6000 to5800 or invent
columns/rafters to make the roof look connected.

### Important Source Versus Visual Distinction

The actual side-elevation fascia bottom reaches5800mm while roof eave remains
6000mm; therefore the report's literal200mm visible edge-gap allegation is not
universal for this current component. Actual sectionA-A is clipped to source
stations0..10000 and has roof minimumZ6233.153829mm, max8564.692120mm. B-B runs
along source ridge at8564.692120mm. The record's independent upper-wall source
top is5800mm. Differences alone cannot establish an unsupported structure or
justify a fixed Z correction; no source bearing member was proved by this test.
Physical source/assembly investigation remains OPEN, not NOT_NEEDED.

## Changed Files

| File | Scope |
|---|---|
|tests/helpers/report_roof_views.py|Actual view contributors; independent source XYZ/fascia/visible-gap readers|
|tests/services/test_phase28i_report_roof_views.py|4audit cases,3altered-geometry controls,3visibility controls|
|tests/integration/test_phase28h_design_run_roundtrip.py|2fresh real API/design/frozen-source component cases|
|scratch/run_phase28i_sanitary_baseline.py|New roof_views family; previous targets/default retained|
|scratch/audit_phase28i_roof_view_baseline.py|Independent source/DXF/readback/JUnit/pixels/cleanup receipt|
|RCA/coverage/phase/Goal/Obsidian|Specific disclosure RED, remaining physical criteria and source contradiction|

No production geometry, solver, level, renderer or schema was changed here.
Existing JSON retains these gaps; no DB migration is inferred.

## Evidence Matrix

| Requirement | Actual evidence | Status | Remaining gap |
|---|---|---|---|
|1|10unit actual-component executions,2fresh API/design inputs;12DXFs reopened|EVIDENCE_BOUND|Not complete CAD export, persisted export ID or native run|
|2|All4roof elevations/fascia and2finite source roof cuts agree; hash/editable edge controls|BOUNDED_CONTROL|Roof profile only, not all walls/slabs/support/hidden-line safety|
|3|12elevation and6section source gap/view instances absent per API component|ASSERTION_RED|No source-note repair; physical design still unresolved|
|4|Missing line,10mm shifted cut,wrong hash caught; readable notes accepted,white/nonplot rejected|BOUNDED_CONTROL|Altered test copies are not corrected product output|
|5|1011source hashes unchanged;12actual DXFs+3control copies reopened;2owned projects absent|EVIDENCE_BOUND|Not full regression/Cloud|
|6|Physical/native/live boundaries retained explicitly|OPEN|No R16-A401/A501 complete PASS or LOD350 claim|

## Verification Log

Cwd canonical worktree; Python scratch/tooling/phase28i-checks/Scripts/python.exe
-X utf8. Real owned isolated PostgreSQL55439/scaffold_report_red_20261016.
No core mocks, skips/xfail, swallowed exceptions or special production cases.

1. Runner --family roof_views --output scratch/report-roof-view-baseline-20261018:
   actual unit2FAIL8PASS6.18s/API2FAIL20.21s,0errors/skips, exits1/1.
   First run is genuine source-disclosure assertion RED, not collection/setup
   error. Correct geometry controls were not forced to fail.
2. Before/after1011source hashes matched, manifestSHA256
   f54453a2012b7efa70cc7de2798fe8c26b6ff462bc5c946a74ace050767ecb9b.
3. Independent auditor --base scratch/report-roof-view-baseline-20261018:
   actual exit0,12real saved/reopened DXFs plus3separate altered visibility
   controls; full source hashes/IDs/readbacks bound,2owned projects absent.
   Actual raster dark-pixel checks nonblank. Receipt0 establishes genuine
   partial RED and controls, NOT physical/native/Goal acceptance.
4. Ruff new helper/unit/API/runner/auditor exit0. No claim that all repo tests
   or older known-red report families passed; complete regression remains OPEN.
5. Canonical5entry checkpoints and Goal attachment synchronized. Original vault
   before117660bytes/SHA256
   87f50d68a014fcad81691fe3ee97351dc23403938d878e668b5e43176046c486;
   after121962bytes/SHA256
   25ea5935bdc89d0816f241da0e476be3d9ae9b599795ba5d75e997483ece3c4c.
   Complete original-byte prefix checked unchanged after append.

## Visual And Runtime Evidence

Actual API component rasters viewed:
scratch/report-roof-view-baseline-20261018/actual-west-elevation.png and
actual-section-A-A.png. Current side fascia reaches upper wall top in projection;
section roof/upper walls remain visually separated with no bearing assembly
proven. Existing roof-material/slab/opening assembly warnings are visible;
the three source roof coordination gaps are absent. Raster text is thin under
this modelspace renderer; it is not native CTB/paper/readability proof. Renderer
warned about fixed limits versus equal aspect; all selected bounds were framed,
but pixel checks establish nonblank only, not plotted scale or every glyph.
No canonical Latest CAD Snapshot replaced with these partial/test images.
Full unit/API tracebacks, JUnit, source/composition, actual DXFs, altered control
copies and receipt.json retained locally. Actions uploads0.

## Known Risks And Unverified Items

R16-A401-1 andR16-A501-1 PARTIAL_RED only for undisclosed existing limitations.
Physical bearing/source load path, per-storey irregular roof hosts, soffit/
roof/wall/slab intersections, current full drawing-set composition/scale/fonts/
hidden lines, historical sanitary hash, document truth/business outputs,
full36baseline, production repairs/full regression and exact-SHA CI/Cloud remain
OPEN. Human actual CAD edit DEFERRED. Do not treat warning disclosure as a
replacement for physical coordination or permission to close these report rows.
