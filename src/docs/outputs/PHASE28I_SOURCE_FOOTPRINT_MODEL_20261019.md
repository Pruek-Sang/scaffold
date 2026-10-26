# Phase28I Source-Owned Ground Coverage And X3 Footprint Topology

## Task Identity / Context

2026-10-19 Artesia; canonical dirty SCAFFOLD_canvas_detail worktree. Previous
goal turn PROGRESS: road/source/PDF depth and exact-scale page fit repaired;
real downloaded X3 self-intersection newly confirmed. Full Goal remains ACTIVE.
Read AGENTS/referenced Goal/28I-PLAN/STATE, prior SITE_FRONTAGE_REPAIR packet,
BIM Native source-of-truth/cache, source consumers and live/review contracts.
CAD/graph/PDF/web-testing skills apply; no external reviewer/subagent.

## RCA Before Production Changes

1. _geometry_payload_from_loaded_rows drops floor/wall/boundary identity before
   geometry_loader parses PDF geometry. _parse_building_footprint and direct-DB
   footprint code collect unique wall endpoints across floors, then X3 closes
   that unordered list as one polygon. The four actual downloads self-intersect.
2. Source inspection also disproves an easy closed-exterior-ring assumption:
   ground floor has13exterior segments and13dangles/0closed polygons; upper
   floor12dangles/0closed polygons. Actual ground ordered room union is valid
   66.5m2; upper59m2. A bounding box/convex hull or arbitrary line stitching would
   invent unsourced floor/stair/gap area. Existing CAD A-101 already projects
   ground_floor.rooms through SITE_BUILDING_ROOM; align X3's known coverage to
   those same source polygons, NOT an invented complete wall envelope.
3. GeometryData's single vertex list cannot represent holes/disconnected
   components or carry floor/owner/gap provenance. Add a source-owned typed
   coverage model with explicit region rings, owner IDs and missing-envelope/
   non-room-surface gaps. Room coverage is not GFA, slab quantity or a complete
   building footprint. Complete wall/non-room topology stays a hard Goal blocker.
4. SitePlanGenerator must render compound paths preserving holes, choose its
   label within actual geometry and expose missing-source notes/metadata. Never
   paint an invalid legacy ring, infer a floor from UUID text, or fill missing
   stair reservations as slab. Keep scale/rooms/positions/calculations unchanged.
5. X3 exists as an export backend but is absent from documentsCatalog, so the
   user has no ordinary X3 Generate/Preview/Download card. Add a pure catalog
   assertion and real UI RED before exposing it through the existing card path;
   then prove topology RED through actual browser download before backend repair.

This is an interim truthful source view, NOT a smaller final acceptance target.
The original Goal still requires full source/model/domain closure including
physical building/roof containment, complete non-room geometry, compass/Ref80,
numbers/business documents, native/full regression/exact-SHA CI/Cloud/live.

## Algorithm / Dependency Basis

Use the existing pinned Shapely2.1.2, not hand-rolled topology or imported GPL
runtime code. [union_all](https://shapely.readthedocs.io/en/2.1.2/reference/shapely.union_all.html)
combines actual ordered room polygons without a snap grid;
[polygonize_full](https://shapely.readthedocs.io/en/2.1.2/reference/shapely.polygonize_full.html)
provides explicit cut/dangle/invalid-ring diagnostics, not permission to invent
an enclosure. Upstream IngeTrazo policy remains reference-only/metres versus
CAD millimetres; no upstream files/code are copied or activated.

## Acceptance Contract

|ID|Level|Criterion|
|---|---|---|
|FP1|MUST|Payload retains actual floor/room/wall IDs; ground selection matches existing CAD, never mixed-floor endpoints or missing-owner guesses|
|FP2|MUST|Valid deterministic source-region rings/components/holes; exact known ground room coverage, no area in voids/gaps, no source input mutation|
|FP3|MUST|Invalid/nonfinite/arc/mixed ownership fails closed with explicit source gaps; exterior/non-room closure gaps remain visible and do not become PASS|
|FP4|MUST|Actual PDF fills match independent ground-source geometry at declared1:50 with valid rings, preserved holes, no clipped page/source-label loss|
|FP5|MUST|No-mock unit/actual DB/API and real browser download RED before repair; source/hash/manifest/cleanup and regressions, not file-exists/HTTP200 only|
|FP6|MUST|Normal X3 UI card/real Generate/Preview/Download, same bytes as preview and manifest, actual canvas ink; no mocked route or seeded auth|
|FP7|MUST|No whole-X3/complete-footprint/native/Ref80/cloud/Goal PASS while source-wall/non-room/site or other required gates remain OPEN|

## Planned Work / Current Boundary

No new portable tests or production changes for this model at packet creation.
Existing retained-download topology checker is genuinely RED on4actual pairs;
promote it to portable source/unit, real integration and browser-file assertions.
Capture every exit/trace before its dependency repair. Add X3 only after its
own catalog/UI RED, then rerun to reach actual malformed-PDF RED. Keep all
older failure evidence and the building/roof/compass/business gates unchanged.

### Executed Initial RED / Catalog Dependency

Before production changes: actual source unit13assertion FAIL4.27s; real API
5FAIL2PASS31.58s (3new footprint failures and2retained building/roof failures),
zero errors/skips, actual exits1/1;1031source hashes unchanged. Pure X3 catalog
test1FAIL and production-built real browser1FAIL at X3_USER_PATH_MISSING;
actual registration/login/create/Brief/run/Documents reached, no route/shim/
startup replacement. Exact-owned1user/1project cleaned; original ID sets intact.
Source freeze verified again. This UI RED proves absent ordinary X3 controls,
not topology. Add the existing backend document to the existing catalog and
retain exact catalog expectations; then rerun to reach the actual PDF check.

### Discovered Optional-Export Manifest Blocker / RCA Before Repair

Catalog compatibility59PASS. Second production-built browser run reached actual
X3 generation but failed manifest inventory (expected1X3, actual0), before PDF
topology verification. This is a distinct metadata RED, not the promised UI
topology RED. bind_export_to_house_manifest only updates existing rows, while
build_house_manifest intentionally defaults to the required Phase27 set without
optional X3/A7. Bind recognized optional exports via their registered contract;
preserve the required set, identity, input immutability and one-row rebinding.
Unknown codes must fail closed. Add portable RED first; then retry actual UI.
Exact-owned1user/1project cleaned;1031source files verified unchanged.

## Implementation / Changed Files

- generators/site_footprint.py: frozen source-floor/region/ring/hole/owner model;
  ordered ground-room union, deterministic normalization, explicit invalid-input
  gaps. Never endpoint stitching, hull, buffer repair, snap grid or stair fill.
  Full non-room surface coverage has no source contract here, so its gap stays
  present. Exterior linework is diagnosed without closing dangling segments.
- exports.py: preserve actual floor, room, boundary and wall identity in the PDF
  adapter. No room dimensions, engineering inputs, site positions or snapshot
  bytes are changed. No migration.
- generators/geometry_loader.py: snapshot and direct-DB readers share the same
  source-owned coverage builder. Legacy flat points only for one simple region,
  never flattened holes/components. Direct DB remains a current-source reader;
  this is NOT proof of historical selected-run immutability.
- generators/site_plan_generator.py: actual even-odd compound PDF paths, valid
  label point and visible PARTIAL SOURCE notes/metadata. Same physical1:50,
  standard fitting paper and prior fonts. No filled missing stair/slab area.
- house_source_ledger.py: recognized optional export contracts get a real bound
  manifest row; required-house set unchanged. Unknown contracts fail closed.
- documentsCatalog.ts and DocumentsPage.test.tsx: expose existing X3 through
  ordinary controls and preserve exact inventory expectations.
- New portable unit/API helpers, actual-browser test/config and scratch runners:
  no core mocks, seeded browser auth, interception, skip/xfail or suppression.
  Older compatibility tests do contain injected controls; not acceptance proof.

## Evidence Matrix / Executed Verification

|Contract|Observed evidence|Status boundary|
|---|---|---|
|FP1|actual adapter IDs; snapshot/direct DB actual PostgreSQL source owners|LOCAL_PROVEN known room coverage; full floor/envelope still OPEN|
|FP2|source-order/upper-floor invariance, courtyard and disconnected regions, unchanged input|LOCAL_PROVEN known room coverage, not complete building footprint|
|FP3|6invalid-source cases emit no regions; actual13dangle ground source retains wall/non-room gaps|LOCAL_PROVEN fail-closed scope; gap is not fixed-source PASS|
|FP4|actual downloaded PDF source equality and explicit1:50; courtyard/disconnected actual PDF tests|LOCAL_PROVEN coverage only; whole sheet/native/Ref80 still OPEN|
|FP5|genuine unit/API/browser RED before dependent fixes, raw XML/logs and frozen sources|LOCAL_PROVEN targeted scope; full local/CI/Cloud matrix OPEN|
|FP6|real production-built register/login/project/Brief/run/Documents/Generate/Preview/Download; preview/download/manifest same bytes|LOCAL_PROVEN one isolated user journey; broader isolation/live deployment OPEN|
|FP7|visible PARTIAL SOURCE + needs_data; no overall acceptance or deployment claim|Reporting enforced; original Goal unchanged|

Executed in canonical worktree, Python phase28i-checks environment:

1. Initial source cohort:13unit FAIL; actual API5FAIL2PASS31.58s, no errors/skips.
2. Added PDF hole/component tests before backend repair:15unit FAIL4.02s.
3. Catalog1FAIL and first real UI missing-card RED. Catalog fix yields59PASS
   (DocumentsPage58 plus pure catalog1, compatibility not no-mock throughout).
4. Second UI failed optional-export manifest omission before reaching topology.
   Separate unit3FAIL0.92s before manifest fix; then manifest+Phase27 contracts
   33PASS3.20s. No code-specific optional-X3/A7 branch.
5. Third real UI reached actual preview/download and failed FP_PDF_INVALID_RING,
   Ring Self-intersection[979.3701171875 1337.95324707031]. Kept real file/source,
   matching hash, screenshot and raw traceback; exact-owned cleanup successful.
6. Source-model repair:15unit PASS3.18s initial, frozen full cohort15PASS/API
   2FAIL5PASS39.24s. Three new source/snapshot/directDB/download cases pass;
   original building_setback/roof_lot_containment remain assertion RED.
7. Retained document adapter/semantic/X3 checks39PASS1.05s, no weakened tests.
8. Production-built actual UI1PASS16.0s, process exit0, no startup/route/Konva
   replacement. Same X3 bytes in Blob/download/manifest, actual preview canvas
   ink. Exact-owned1user/1project removed, all preexisting ID sets preserved.
9. Independent actual browser file/source readback:66.5m2 known ground rooms,
   area difference0.000045475427456763935m2 and paper Hausdorff0.0000968085394567mm;
   retained owner floor/IDs and needs_data/gaps. Altered actual source ground
   +100mm and substituted upper floor both rejected by coverage assertion.
   Actual PDF scaled90pct independently measures81pct area and is rejected by
   scaled anchor-stroke guard; NOT claimed as an isolated geometry-scale error.
   First audit incorrectly expected coverage error here, but anchor fires first;
   this was audit instrumentation, not product RED. Corrected scope/expectation
   and reran fresh output, no product/oracle change.8recorded project IDs absent.
10. Ruff on all touched production/new test files exit0. No formatter churn.

Stable1033source/dependency hashes during source/API/UI cohorts. Chronological
delta audit proves catalog-only -> manifest-only -> topology production repair;
all pre-repair raw evidence retained. Later docs/checkpoint/index edits must be
recorded separately rather than represented as tested production changes.

### Visual Readback / Remaining Hard Blockers

Actual browser screenshot and full actual PDF page inspected. Ground coverage
no longer self-intersects, but building/setback/roof physical placement is still
wrong. X3 title block/footer extends beyond usable page, road and width labels
are crowded, compass/frontage source consistency and complete wall/stair/floor
surfaces remain OPEN. This focused oracle tests fill containment, not ALL text
containment. No full-sheet readability, complete footprint, GFA/slab quantity,
native AutoCAD/Ref80, full report36/business/full-suite/CI/Cloud PASS is claimed.
Human actual CAD editing remains DEFERRED. No push/deploy/evidence upload.

## Local Evidence

- scratch/report-source-footprint-red-20261019/{unit,api}.log and XML
- scratch/report-source-footprint-pdf-void-red-20261019.log
- scratch/report-source-footprint-manifest-red-20261019.log
- scratch/report-source-footprint-manifest-repair-20261019.log
- scratch/report-source-footprint-ui-{catalog,topology,file}-red-20261019/
- scratch/report-source-footprint-repair-20261019/{unit,api}.log and XML
- scratch/report-source-footprint-document-compat-20261019.log and XML
- scratch/report-source-footprint-catalog-repair-20261019.log
- scratch/report-source-footprint-ui-repair-20261019/{browser.log,runner-receipt.json}
- scratch/report-source-footprint-ui-repair-20261019/browser/ actual file/source/screenshot
- scratch/report-source-footprint-audited-final-20261019/{receipt.json,actual-X3-page.png}

Next: retain physical site/roof RED; repair complete source wall/non-room model
and placement from source rules after per-defect RCA/RED, then projected PDF/CAD
and exact-scale/text/native/live checks. Room coverage never replaces that final
acceptance target. Follow approved dependency sequence, not a global-baseline
block, and do not relax the original release criteria.

## Final Regression / Handoff Checkpoint

No production/test edits after the1033file source freeze. Final CAD cohort:
annotation289PASS60.15s; actual full-package API3PASS427.22s. Reopened all3ZIPs,
20power sheets with no critical drafting failures and3A-ARCH road edges (one
source edge each), no native or whole-sheet Ref80 claim. Brief compatibility
194PASS2.02s/74PASS19.97s includes existing injected controls. Site validation
27PASS/API2FAIL8PASS30.92s retains ONLY the two physical building/roof failures;
does not close compass, full building floor coverage or all original report rows.

Final independent receipt:
scratch/report-source-footprint-verified-20261019/receipt.json
rechecks XML, actual PDF/source ownership/hash/controls, all20power sheets and
CAD road multiplicity, identical per-cohort source manifests, and33distinct
recorded owned project IDs absent from actual DB. Exit0 is evidence integrity,
not a green release. Raw actual site API exit remains1. Browser exact-owned
cleanup also preserved all preexisting project/user IDs. No cloud/native/CI
evidence fabricated and no Actions storage used.

Canonical Goal, AGENTS, STATE, ROADMAP,28I-PLAN and root-cause amendment now
carry this PARTIAL_LOCAL_PROVEN checkpoint and retain full original scope.
Subsequent checkpoint edits affect AGENTS/docs/indexes, not tested product or
test code. No code/test change is hidden behind a later documentation update.
