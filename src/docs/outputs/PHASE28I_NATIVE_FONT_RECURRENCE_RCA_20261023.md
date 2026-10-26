# Phase28I Native Font Recurrence RCA - 2026-10-23

## Task Identity And Authority

Artesia self-review, canonical dirty SCAFFOLD_canvas_detail. Goal ACTIVE, NOT
COMPLETE. Previous turn PROGRESS: source-owned pump repair,171selected/6actual
tests and new real native failure changed the next action. No reviewers or
subagents. AGENTS,Goal attachment,STATE/ROADMAP/28I-PLAN,CAD skill,
AGENT_GRAPH_TOOLING and PHASE28I_ELECTRICAL_SPATIAL_SOURCE_RCA_20261023.md
re-read. Prior RCP_NATIVE_CI_REVIEW_20261021 and AC source review22Oct locate
actual evidence,not assumed current font behavior.

## Problem / Confirmed Evidence

New actual downloaded1P pump CAD package native4files42pages opens/AUDITs/
saves/reopens/plots cleanly. Generic scale/numeric proof PASS, but shared exact
RCP reader FAIL: E-101/E-102 Arial-ItalicMT instead of declared Regular.
16source arc legs pass. Full logs and bad PDF remain immutable in
scratch/acceptance-runs/pump-placement-native-20261023.

Earlier ac-panel-viewport-default1p-20261022 has an actual shared-reader PASS,
source DXF fd26d72d4bb452b84102d3a0ddbc9e5ffe63a86d63cfe3eacaab8d408322afdc,
PDF eeaf1e9bd3786bc65e628c31239b3cc99bfd0bb9cfa92c339c6a89411ea50175.
Prior ZIP identity975d6219cbce1762fece99dd104841300a2699cc8105984105dc961f7cb4ed67.
Validate retained source/PDF bytes and report before using it as a control.

Current read-only host inventory: approved HKCU Arial(TrueType) registration
exists; arial.ttf matches pinned Regular SHA256b3658eadae55e682b5f69eb64c439c1ecc8f196c0bb8d4756d145d13bc86476a;
GDI+ lists Arial Regular/Italic/Bold available, session1. These facts DO NOT
prove AutoCAD selects the correct face. Do not blindly repeat old registry
repair,overwrite an existing value,write HKLM,replace fonts or accept Italic.

## Dependency Mapping / Hypotheses Before Repair

- discipline_dxf_package.py::_rcp_text_style declares Arial.ttf and extended
  Arial/italicFalse/boldFalse. Inspect actual old/new source style/entity data,
  not just code. Other annotation styles/MTEXT inline flags may differ.
- AutoCAD DXF-open -> audited DWG -> reopen -> NativeCadPublisher/plot PDF
  can resolve the declared family using host resources/cache/font-map state.
  InstalledFontCollection presence alone is not that native resolution.
- cad_native_rcp_proof.py::_font_and_glyphs and build_native_rcp_report independently
  check real source descriptor and actual plotted spans. Preserve this gate,
  one-to-one arc matching and0.05paper-mm tolerance.
- Existing native harness source/package/layout/DWG/PDF hashes and media guards
  remain unchanged. A diagnostic subset must never be called full acceptance.

## Acceptance Contract

F1 MUST compare retained formerly-good source and new source on SAME current
host/harness before choosing product or host repair. Reopen exact unchanged
DXFs,hash-check original report/source/PDF,read all contracted electrical
layouts so the existing full-layout media assertions remain intact.

F2 MUST preserve old receipts/failed files and all style/geometry/scale/text.
No source font substitution,curve/text editing,registry mutation or fake PDF.
Use fresh owned diagnostic output paths;actual process exits and full logs.

F3 MUST use shared RCP reader on both new native PDFs. If both fail,do not
attribute the failure uniquely to the pump change; if only new fails,inspect
source/runtime differences. Either result is diagnostic,not Cloud acceptance.

F4 MUST genuine RED plus exact owner/function RCA before any production repair.
Keep text/number/scale/arc/readability/native/Ref80 and exact-SHA CI/cloud gates.
Current E201 Living Room name/area crowding also needs measured source/native
reread; do not declare it solved simply because font selection is repaired.

## Next Execution

Bounded scratch diagnostic reuses unchanged native harness operations for two
actual E-ELECTRICAL.dxf files only,all electrical layouts per original manifest.
Record input/prior receipt/report/source/PDF/harness/probe/output hashes and
actual lineage. No engineering calculator/generator/DB or host mutation.
Goal and full native/Cloud closure remain OPEN while investigating.

## Same-Host Actual RED / Controlled Experiment Decision

Both unchanged actual electrical files open/AUDIT/reopen/plot19pages each on
same user/session1,harness bdee7ee5c96bb33010e1357cd6c09b301795a86acbbf983ab2458eb740c3a7a1,
AutoCAD W.122.0.0. Shared RCP reader now FAILS both E101/E102 with Arial-ItalicMT,
including the formerly-good file. Both actual source RCP styles remain
Arial.ttf,extended Arial/italicFalse/boldFalse,width1,oblique0,generationFlags0.
Thus pump generator changes are not necessary to reproduce this recurrence.
It still does not identify the complete host-resolution mechanism.
Original font-map readback has no Arial/Italic substitution entries;GDI+
availability/registered path remains insufficient as native proof.

Preserved scratch/acceptance-runs/native-font-same-host-20261023/ source-bound
same-host-comparison.json and shared-rcp-readback.json;native command exit0,
shared-reader exit1. Diagnostic probe/readers are scratch-only,not product
runtime/acceptance substitutions. Prior passed source/PDF/receipt hashes checked.

Microsoft documents AddFontResourceEx as session-scoped unless registry-backed,
and requires matching removal plus WM_FONTCHANGE notification. This makes a
bounded session-resource experiment appropriate under the previously approved
current-user font scope,NOT a repeat registry repair or machine-wide install:
https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-addfontresourceexa
https://learn.microsoft.com/en-us/windows/win32/gdi/font-installation-and-deletion
Autodesk confirms native substitution can happen even with an installed font;
font-map/style/native output must be checked separately:
https://help.autodesk.com/view/ACADWEB/ENU/?caas=caas%2Fsfdcarticles%2Fsfdcarticles%2FFonts-not-being-displayed-as-expected-in-AutoCAD.html

F5 experimental scope: add ONLY existing pinned arial.ttf as temporary session
font resource while comparing the SAME two sources,then remove exactly the
reference added,even on failure. Read/hash HKCU/HKLM font keys/system file before
and after;no registry setters,font replacement,substitution map or source edit.
All native children finish before removal. Preserve baseline FAIL and use new
output paths. Then compare again without resource if the result changes;no
permanent fix or CI/Cloud success inferred from one controlled positive.

## Controlled ABA Result And Bounded Repair Contract

Actual shared-reader results on BOTH exact sources: baseline FAIL, existing
Arial session resource loaded PASS, resource removed FAIL again. Each phase
opens/AUDITs/saves/reopens/plots all19 electrical layouts per source. No source
bytes,style,reader tolerance,harness or AutoCAD version changed. Receipts:
scratch/acceptance-runs/native-font-{same-host,session-loaded,after-removal}-20261023/
shared-rcp-readback.json;actual reader exits1/0/1. The session experiment reports
added1,removed_exact_added_resource=true,font_file_and_registry_unchanged=true.
This identifies a session font-resolution dependency,not a complete explanation
of Windows font-cache internals or proof for a different CI service identity.

Owner before repair: scratch/run_native_autocad_gate.ps1::Invoke-AutoCadScript
starts AutoCAD without preparing the declared Regular font in the current
Windows session. Existing HKCU registration and GDI+ enumeration do not ensure
that native face. Bound the repair to this native execution boundary: load the
existing Windows arial.ttf resource before the child,keep it until the child
exits,and remove exactly that added reference in finally. Never install/copy
fonts,write registry,alter FONTMAP or change source/PDF data. Record actual
font SHA/user/session/add/remove/registry-before-after digests per command;
missing font/load/notification/release/drift failures block execution. The
existing exact native-font/glyph/arc reader remains the independent oracle.

F6: real Windows lifecycle test verifies cleanup on success AND a thrown
operation;no mocked Win32 APIs/core calculation/native PDF. Full same-source
native replay through repaired owner must PASS both cases,then remain unaffected
by external source drift. Existing bad-native fixtures must still be rejected.
No claim of full regression,Ref80,Cloud,Session0 or overall Goal closure.

## Changed Files / Verification Log

- scratch/run_native_autocad_gate.ps1: real native child boundary now owns a
  temporary existing Regular resource;serialized per Windows session,finally
  release,WM_FONTCHANGE and file/registry digest sidecars. No product generator,
  calculator,geometry,source DXF,font-map or registry writer changed.
- scratch/test_phase28i_native_font_session.ps1: actual Win32 success/error
  lifecycle,propagated error and identity/hash/digest checks,not a native PDF
  acceptance substitute. Own RED exit1 NATIVE_FONT_SESSION_BOUNDARY_MISSING;
  after repair exit0 with both cases checked.
- scratch/probe_phase28i_native_font_comparison.ps1 and
  scratch/read_phase28i_native_font_comparison.py: immutable real API sources,
  actual AutoCAD full electrical inventories,source-bound shared PDF reader.
- .github/workflows/ci-cd.yml and unit/test_phase28i_native_rcp_ci.py: explicit
  real lifecycle step before native gate,with an unsuppressed ordering contract.
  RED1FAIL for missing step;first wiring37PASS1FAIL because commands shared a
  step. Corrected to separate steps,not a weakened assertion. Logs retained.

Repaired owner actual replay: native-font-boundary-repair-20261023 has2sources
times19layouts,all clean AUDIT/open/save/reopen/plot. Shared reader exit0,
both verdicts PASS,errors=[],16arc legs each.6native command resource sidecars:
all added1,removed=true,completed=true,2notifications=true,unchanged font/keys.
Harness56631886b5f891138be72876205b5e1dd3c0542bec6b790727db5a11fca76f9d.
Reader receipt and native actual process result are separate;neither is Cloud.

Earlier2-file regression37PASS119.30s exit0,JUnit
5d34b9fd4cfd024c28c1b1ba3335299ce26c1f2253e86e64150867f1e7568ea1.
It preserves rejection of actual archived Italic PDFs,missing/forged native
proof,changed arcs/glyph/line inventory and hash-seed nondeterminism. Final
38-case rerun after CI step correction completed:38PASS153.61s,exit0,
0errors/skips. Durable native-font-boundary-confirm-regression-20261023-result.json,
JUnit00a9cf120cfda11b67f8da619829f767057bfed17114c51fd69efbb27cca5081.
Workflow5315aa6154619553292301514e35dfc6b4d01524b7178e9ba057dba14a349463.
Earlier failed first-wiring receipt remains unchanged. Ruff2files exit0.

## Visual And Runtime Evidence / Known Risks

current-rendered-layouts/layout-03.png is exact current source E-201 replotted
by native AutoCAD,not a newly generated API source or an edited screenshot.
Living Room now reads as one complete ArialMT span (bounds813.68,585.60 to
890.70,599.46 PDF points) and looks readable. Area12.8m2 is visibly separate;
that SHX-outline area is not an extracted PDF text span,so this is not a new
automated all-room/leader/dimension readability verdict. Source geometry and
scale unchanged. Keep broader crowding/Ref80 checks open rather than passing
them from this single image. E101/E102 shared reader checks actual font/glyphs.

This bounded repair prepares the executing native child session only. It does
NOT repair an arbitrary separately launched GUI AutoCAD session permanently,
distribute/install Arial,or prove font availability in service/Session0/Cloud.
CI step is code/config only until an actual exact-SHA runner executes it.
Existing timeouts/native process failure behavior are not replaced by a fake
success. Full A/P/S replay,full suites and exact-SHA CI/Cloud/live remain open.
No new API/DB run,no push/deploy/Actions upload this turn. Goal ACTIVE.

## Evidence Matrix And Unverified Items

| Contract | Executed evidence | Status / gap |
|---|---|---|
| F1 same-host discrimination |2unchanged source DXFs,full19page inventories per case | LOCAL_CHECKED;not all scenarios |
| F2 source/host preservation |ABA font-file/registry digests,prior receipt/source/PDF hashes | LOCAL_CHECKED;no install/registry write |
| F3 actual independent oracle |Shared exact Regular/glyph/arc reader,FAIL/PASS/FAIL phases | LOCAL_CHECKED;not Cloud |
| F4 RED/RCA before repair |Actual native ABA;owner declaration;missing lifecycle RED | LOCAL_CHECKED |
| F5 exact resource release |Original experiment and6repaired native command sidecars | LOCAL_CHECKED current user/session1 |
| F6 lifecycle/regression |Real Win32 success/error cleanup +38selected controls | LOCAL_CHECKED;full suite still open |
| Native CI/live parity |Unsuppressed preceding lifecycle step;ordering test | CONFIG_ONLY;no real run/SHA/Cloud proof |
| Full Goal |No completion claim | OPEN;A/P/S/full suites/Ref80/source/value/stair/routing/cloud |

Vault append guard confirmed:entire228253-byte old report prefix retained;
new230350-byte SHA2568fdbcbdb946f8c1e64955a01b72fec0a79b36ee635f7cbb9da21bd7698be927c.
Entire earlier Latest Snapshot body remains exact byte suffix after new header.
Actual source-bound E101/E201 images copied without image edits;new note
Artifacts/2026-10-23 Native Font Session - Local Verification.md,not replacement
for older accepted/failed galleries. Final named-input freeze verifies only
workflow,AGENTS/native harness/one test changed vs prior1107manifest;no product
engine/generator/dependency changes. Review packet:
PHASE28I_NATIVE_FONT_SESSION_REVIEW_PACKET_20261023.md.

## Approved Current-User Recheck - 2026-10-24

User reiterated permission for HKCU-only Arial repair. Read-only current check
finds Arial (TrueType) already points to C:/WINDOWS/Fonts/arial.ttf, exact pinned
SHA256 b3658eadae55e682b5f69eb64c439c1ecc8f196c0bb8d4756d145d13bc86476a.
No native process was running. Registration repair was therefore NOT repeated;
no Registry/font-file/source-code change is necessary for this recheck.

Context receipt: current AGENTS/Goal attachment/STATE, this RCA and its review
packet, PUBLIC_LAYOUT_SOURCE_RCA_20261024, CAD quality skill and Agent Graph
Tooling read. CodeGraph context covers build_native_rcp_report/_font_and_glyphs;
docs graph/Graphify routes read. Agent BM25 retrieved ctx_493cdfe4df_0007,
ctx_12aad289c4_0023,ctx_b34a97f931_0007. Only evidence documentation appended.

Reopened the unchanged real two-floor API ZIP with SHA256
276af58aee79939f268b91f56f8685abe8497bf7800a8fc685c415877086a894 using existing
probe_current_cad_native.ps1. Fresh evidence root:
scratch/acceptance-runs/approved-font-native-recheck-20261024.
Native execution exit0: A9/E16/P12/S2=39pages, every open/save/reopen AUDIT0/0
and actual plot completed. Twelve native font-session receipts verify added1,
exact release, two successful notifications and unchanged font/registry hashes.
Existing real Win32 success AND propagated-error cleanup test also exit0:
scratch/approved-font-lifecycle-recheck-20261024/{success,failure}.json.

Shared RCP reader exit0, PASS18actual arc legs, both E101/E102 ArialMT,
31name/reference pairs, no checked glyph overlaps,errors[]. Receipt:
scratch/approved-font-native-rcp-recheck-20261024.json, SHA256
2853fa70be6be7e2e94a50c3dc17f3deaa5a24470b5a6466a99216f282db0c5d.
E201 actual native PNG visually inspected,not a new all-sheet Ref80 verdict.

Generic reader remains exit1/FAIL on the SAME known issue:
CAD_NATIVE_MODEL_INVENTORY: E-202-Z02: insufficient independent stair_overhead
axis constraints. Drafting/schedule/panel error lists empty,not full native PASS.
Receipt scratch/approved-font-native-generic-recheck-20261024.json SHA256
c36fbb71ff817f802401bf62f2d998db01ae982d3764623c50c31499b2756e3c.
Actual stair approach,full regression,Ref80,exact-SHA CI/Cloud/live remain OPEN.
No deploy,Actions upload,engine change,permanent GUI-font or Cloud-parity claim.
