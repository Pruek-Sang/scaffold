# IngeCAD 0.6.6 Reference Policy

Date:2026-10-13. FOLLOW-UP AFTER PHASE28I CLOSURE; NOT ACTIVATED.

- Source: https://github.com/ingelibre/ingecad/releases/tag/v0.6.6
- Pinned commit: d2c69e7c5b34863c14f9a523fc26d8685ec09383.
- Selected33 files,503653 bytes at src/shared/third_party/ingecad_066_reference/upstream/.
- File hashes: adjacent UPSTREAM_MANIFEST.json. Original LICENSE/AUTHORS/SPDX
  retained. GPL-3.0-or-later: direct copying/distribution needs licensing review;
  do not infer compatibility with SCAFFOLD from public availability.
- Source only; no installer, converter binaries or upstream dependencies run.
  This selection is not a runnable extraction and must not join pytest/runtime.
- IngeCAD drawing units are document-dependent (INSUNITS), not invariably metres.
  IngeTrazo's metres rule is not transferable. SCAFFOLD model remains1:1mm.

## Useful Follow-Up And Adoption Boundary

|ID|Inspected source|Useful study|SCAFFOLD boundary / exit proof|
|---|---|---|---|
|IC01|formats/pdf_out.py, core/units.py, tests/test_plot.py|Explicit paper-per-model unit conversion; white-paper plot|Extend current scale oracle, independent geometry measurement; never Fit-to-page as scale proof|
|IC02|core/annotative.py, tests/test_annotative*.py|Separate annotation scale contexts from viewport zoom|Optional native annotative support only after import/export contract; verify multiple actual viewport scales, round-trip and source IDs|
|IC03|tools/dimension.py, tests/test_dimension*.py|Radial/diameter outside/inside terminators and native dimension display|Applicable true source geometry only; editable DIMENSION and value/arrow/native plot proof|
|IC04|core/text_justify.py, core/mtext_format.py, tests/test_mtext*|Justification, wrapping and real text representation|Improve existing text/table adapters; preserve model values, actual glyph bounds and centered3P numeric cells|
|IC05|core/plotstyles.py, tests/test_plotstyles.py|CTB lineweights/colors and monochrome readback|Keep existing layer/profile weights; upstream STB application is explicitly limited, not full compatibility|
|IC06|formats/dwg_bridge.py, core/xrefs.py, tests/test_dwg_bridge.py/test_xrefs.py|Converter isolation, file fidelity and external-reference round-trip|Future CAD import/editor only; process sandbox/timeouts, native re-open and XDATA/count/units/geometry proof. Not a new generation API|
|IC07|core/document.py/core/layouts.py|DXF-backed editable document/layout ownership|Future editor handoff with source revisions and recalculation invalidation; no arbitrary CAD edit becoming engineering truth|

Release claims are study leads, not SCAFFOLD feature proof. The upstream plot
test that checks PDF file size alone is weaker than our scale/content gates;
do not copy that acceptance bar. Preserve independent native measurement,
missing-feature mutations and every existing regression sentinel.

## Future LOD350 Work

IngeCAD is a2D editor, not an automatic LOD350 upgrade. First close Phase28I
with exact source-backed/current evidence; then scope model-element interfaces,
host/levels/clearances/penetrations and system coordination with real source.
No terrain/DEM/satellite/price/reference geometry becomes current project truth.
No automatic migration/auth/export API change. Keep this separate from the
current routing fix and PDF/XLSX correctness work.

Reproduction: scratch/select_ingecad_v066_reference.py copies only pinned source
bytes into a new owned directory and refuses overwrite/missing selected files.
Vendored source remains byte-identical, excluded from application Docker context.
