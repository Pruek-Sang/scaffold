# Phase28I RCP C5 Font And Boundary Root Cause

Previous goal turn PROGRESS, not completion. Canonical SCAFFOLD_canvas_detail.
Read current AGENTS/Goal/phase/context/skill router/Second Brain/CAD skill,
RCP_CURVE_REPAIR_RCA and review, actual source/native E-101-R06. CodeGraph
_reflow_rcp_device_annotations and agent BM25 ctx_314af45787_0008/
ctx_e0bf31f285_0000 locate current owner/dependencies; docs graph links read.
No reviewer/subagent, production edit, push or deploy before this RCA.

## Verified Sources Before Repair

1. Actual source E-ELECTRICAL.dxf style SCAFFOLD-RCP-ARIAL declares Arial.ttf,
   width1, no ACAD XDATA; get_extended_font_data returns empty family/false/false.
   R06 label6B0 text Lighting fixture + reference L-C-01-4, height150, column
   width1512.8922237380627. ezdxf actual Arial Regular measures first line
   1362.8922237380627, so its predicted two-line column fits.
2. Actual saved/reopened DWG read-only Core Console entget reports arialbd.ttf
   and ACAD family Arial /1071=33554466, BOLD bit33554432 present. Actual native
   PDF declares Arial-BoldMT; R06 splits Lighting / fixture / L-C-01-4 into
   THREE lines. L-C-01-5 / L-C-01-4 visibly overlap. Console exit0, source DWG
   not saved or modified; scratch/rcp-c5-native-font-diagnostics-20261021.log
   is UTF16 output. FONTMAP has no Arial entry. This is native face selection
   disagreement, not missing device source or changed engineering numbers.
3. discipline_dxf_package creates RCP Arial styles in several paths using only
   font filename, never explicit family/regular flags. Layout uses regular
   font metrics, while native selected Bold. Lock explicit matching font family,
   italic and bold metadata via existing DXF API; do not patch widths/fonts per ID.
4. cad_rendered_drafting_gate::_model_metrics RCP-boundary branch reads raw
   LWPOLYLINE vertices, so it can report chord6C3 through label6B0 even where
   actual curved ink differs. Its general _polyline_segments already resolves
   curves correctly. Reuse that actual-ink owner, retaining every segment/closing
   edge/clearance and other existing boundary checks. No RCP_CONTROL exclusion.
5. _reflow_rcp_device_annotations sorts by opaque device UUID. Source-equivalent
   ID/order sensitivity must be measured before changing this; no assertion of
   nondeterminism cause without actual RED. Source anchors/values stay immutable.

Authoritative references (read, not copied code):
[Autodesk STYLE](https://help.autodesk.com/cloudhelp/2026/ENU/AutoCAD-DXF/files/GUID-EF68AF7C-13EF-45A1-8175-ED6CE66C8FC9.htm)
documents primary filename and TrueType flags;
[ezdxf STYLE extended data](https://ezdxf.readthedocs.io/en/stable/dxfinternals/tables/style_table.html)
documents family and italic/bold metadata. This supports encoding explicit
regular selection; it does not independently prove the host's fallback cause.

## Acceptance / Order

- C5a MUST RED actual curved boundary versus independent true-ink oracle, plus
  false-negative curved-hit and positive straight/closing-edge regressions.
- C5b MUST RED emitted RCP style family/regular flags from real saved source/
  actual generation path before production repair. Then explicit same regular
  face in fresh native DWG/PDF, no font-size/coordinate/scale/value change.
- C5c MUST measure source-equivalent ID/order layout; fix only after genuine
  RED, using geometry/text ordering rather than case identifiers if needed.
- C5d MUST retain all pairs/symbols/labels/values, full downloaded RCP ink
  assertions and source/dependency freeze. Rerun selected broad regression,
  real3API, independent cleanup/source audit and fresh native 1F/2F output.
- C5e MUST inspect fresh native R06 names/glyphs/scale, not reuse old PDF as
  corrected output. C4 exact-SHA CI/cloud/live and remaining full Goal stay OPEN.

All old FAIL logs/snapshots remain. Human edit DEFERRED; business-document
correctness discussion deferred, complete available display still required.

## Executed Red Before Production

scratch/report-rcp-c5-red-20261021.log/XML:4FAIL2PASS13.29s, exit1,
0errors/skips. Both curved-ink cases independently select actual source-room
positions where curve/chord predicates disagree; current RCP reader reverses
the expected collision result. Both existing/new RCP-style emission cases save/
reopen real CAD and lack explicit family metadata. Retained native Bold/three-
line overlap facts and source-equivalent reversed device IDs PASS as controls.
No evidence justifies changing UUID ordering in this bounded source case; keep
it unchanged rather than claim it caused this actual failure.
Actual fixture1086589bytes SHA25688fd4fbe4788c75aef2ebbcf68e8d0d238c08ccfac2de583e75b7089af4d22d9
contains byte-exact real API package/source/native PDF and bound provenance.
Initial diagnostic import/attribute typos were instrumentation errors only,
not counted as product RED; raw pytest has no errors.

First repair748PASS58.82s. Additional representation/closing-edge differential
controls exposed missing ARC readback (1FAIL7PASS15.06s) and a closing edge
omission introduced by the first RCP branch reuse (2FAIL7PASS16.29s). These raw
FAIL receipts stay. Extend true-ink helper to actual ARC; preserve implicit
straight closed-polyline last->first edge explicitly in the RCP branch. Do NOT
change unrelated straight-polyline callers or exclude source control geometry.

Corrected751PASS59.16s,0errors/skips, exit0,
scratch/report-rcp-c5-repaired-20261021.log/XML. Includes exact9C5cases and all
previous717truth-contract +31real-curve/source tests without deselection.
Complete actual API RCP download reader now also requires explicit regular
metadata and zero actual annotation/curve-boundary/text/leader/printable errors.
WCS north uses its separate existing SHX style; it is not a font-driven RCP
annotation. No orientation/text geometry or existing north gate is waived.

Native extra reader now checks actual PDF used font names, full internal-device
name/reference paragraphs and inter-device glyph rectangles. Reference-only
MTEXT is allowed ONLY for source-contract linked_overview, per existing user
approval; those native references are counted separately, never called full
names. Full-detail retains mandatory two-line name/reference readback. Existing
API reader still checks full-name details and source-linked overview contracts.
Before-fix actual9RCP pages produce20font/wrapped-name errors, exit1:
scratch/report-rcp-c5-native-font-red-20261021.json/log. Raw old PDF untouched.

## Cross-Environment Finding / Not Yet Closed

Read actual Docker/Dockerfile.backend: both base/production slim apt steps
install curl only; only explicit font asset COPY is app/assets/fonts (Sarabun).
Local Windows has Arial Regular/Bold and ezdxf resolves actual Arial Regular.
This Dockerfile inspection does NOT prove the running Cloud font inventory;
no Cloud image or font-manager fallback was executed here. It establishes an
unverified runtime-parity dependency, NOT proof that local Arial metrics exist
in Cloud. Before deploy, verify actual image font resolution/metric identity,
then exact-SHA Cloud-generated CAD/native glyph evidence. Do not redistribute
proprietary Windows fonts, silently accept a fallback, fit source geometry,
or call this solved by local PASS. Read scratch/build_cad_rendered_drafting_evidence.py
and workflow ci-cd.yml native evaluation at1572: extra local arc/font reader
is NOT yet promoted into that shared native gate. C4 CI/live promotion and
font-runtime parity remain required next work even if local C5 turns green.

## Full Frozen Baseline And Reader Scope Correction

Frozen1063source33494abb58f1a0fad8ead7ad2c7c872395addbd7fffccc9257546c436e1838c9:
1335PASS702.77s,0errors/skips; actual API2FAIL1PASS354.87s, exits0/1. Three
complete ZIPs still generated/downloaded. Failures are new test reader's
`assert text` at model-only R03/R08: zero model annotations are legitimate
when all six source-backed fields are external Paper Space. Actual R03 has
6paper labels, exact name/name/name/reference/reference/ceiling fields and
ALL6explicit Arial Regular metadata. No drawing/source omission was found here.
This is instrumentation scope failure, NOT a claimed engineering regression.

Preserved exact fresh output613948byte fixture SHA256
f88ecb81890a103bdefe876d52f34d6b00960e14553ea9a7b6b2caa082061ae3.
New explicit paper-only R03/R05 controls2FAIL8.45s before reader correction;
9other tests deselected ONLY for this targeted RED probe, not regression suite.
Fix includes actual source-backed RCP_ROOM_CALLOUT/RCP_DEVICE_CALLOUT text,
NOT arbitrary title/footer/legend admission or a removed nonempty condition.
Count/font/actual6fields/zero critical metrics assertions remain mandatory.

Production repair bytes are held unchanged from1335baseline. Following this
test-reader-only change, rerun focused753cases and real3API under NEW freeze,
then independently assert ZERO production delta versus1335baseline. Do not
relabel earlier1335run as executed against later test-reader bytes; retain both
logs/exits/manifests. Full repo/CI/cloud/live gates are not narrowed or closed.

## Executed Retry And Stronger Native Result

New freeze1064source f8d0eb0e7f7d8bfd1aa2b68796ae67b3937c77c68da397831f4ab646835775fe:
753PASS64.79s plus real3API PASS389.17s,0errors/skips, exits0/0. Independent
audit exit0:3ZIP/20power/20RCP namespaces/68controls,4corruptions rejected,
3owned projects absent. ZERO production delta versus1335baseline. Receipt SHA
7af6806aa7419681921f86de689a643f292f2d5134d0fafb40bf7baf3547c686.
Source/dependencies1064files reverified after native; before later status edits.

Fresh one-floor39pages and two-floor43pages4files each: AUDIT0/0 and generic
native drafting/scale/schedule/panel inspection PASS/exit0. Actual R06 image
visually inspected: full names now two lines, no visible overlapping names.
Stronger native reader nevertheless FAIL/exit1: all11RCP pages use
Arial-ItalicMT despite explicit source Arial Regular.42source arc legs match
fixed source pattern;48full-name/reference pairs and21compact references read,
zero checked inter-device glyph overlaps. Font mismatch is NOT waived.
Native source STYLE readback retains familyArial/1071=34 (regular), primary
filename empty after native import. Root binding remains unresolved by metadata.

Controlled real-model geometry-preserving R06-only calibration variants:
baseline/lowercase/absolute-path all Arial-ItalicMT; family Arial Regular has
no TrueType font (fallback); file-only absolute path Arial-BoldMT. No variant
is a fix or corrected API export. Old failed v1 instrumentation requested only
one saved layout from an all-layout DWG and was rejected; kept intact. v2 uses
an explicit diagnostic paper-layout subset with all model attributes unchanged.
Do not ship a machine path, filename-case workaround or invalid family name.

Read-only Windows registry inspection found ZERO arial.ttf registrations in
HKLM/HKCU Fonts, while Bold/Italic entries exist. Existing physical
C:/Windows/Fonts/arial.ttf names itself Arial / Regular / ArialMT. No Arial
font-map entry found. This is concrete host availability inconsistency; causal
closure still requires approved repair + fresh native readback. Generic LISP
findfile returned nil for all three filenames; that alone is NOT proof of GDI
availability. Requested user approval for restoring ONLY current-user font
registration, backing up prior state, no font-file replacement/redistribution.
No registry write performed without approval. Do not call C5 complete.

Raw receipts retain both generic PASS and stronger FAIL. New aggregate
scratch/report-rcp-c5-{onefloor,twofloor}-native-combined-20261021.json is FAIL
and binds both originals by source/native-receipt SHA. Any gallery must use the
combined verdict, not publish generic PASS as whole native approval.
