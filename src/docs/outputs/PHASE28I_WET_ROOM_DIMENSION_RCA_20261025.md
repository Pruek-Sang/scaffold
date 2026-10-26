# Wet-Room Detail Dimensions RCA

Status: SOURCE_SELECTION_REPAIRED; delivered/native acceptance still open.
Full Goal remains active.
Requirement: bathroom addendum B2 / reference register BC14. Exact source
dimensions and legible paper ink are mandatory, not part of the 80% allowance.

## Evidence

Actual downloaded expanded-house package SHA256:
677a646dc6eca9fa517b3ba75b268151e273b7fa641a20364d7c271d55d61c71.
scratch/audit_phase28i_wet_room_dimensions.py returned exit1 against this ZIP.
Receipt:scratch/wet-room-dimensions-actual-red-20261025.json.
P701/P702/P703/P704 each have two actual upstream room DIMENSION entities,
but zero of those dimensions survive wet-room detail source selection.
P702 is kitchen; the other wet rooms remain individually source-owned.
No mock or substitute geometry. Audit reads real exported floor DXF and resolves
room identity through existing object marker and dim_id. This proves source
selection omission, not a complete delivered-native dimension evaluation.

## Root And Dependency

discipline_dxf_package._select_sanitary_entities strips A-DIMS intentionally
for sanitary overview clarity. _wet_room_detail_source reuses that selection
for detail sheets, so owned dimensions never reach detail composition.
Current native scale/drafting PASS does not detect absent detail dimensions;
it must not be represented as BC14/reference-completeness acceptance.

## Required Repair And Tests

Separate detail dimension ownership from overview selection. Preserve original
dim_id, exact measured endpoints and source-map linkage. Do not restore all
architectural dimensions to sanitary overview or include neighboring rooms.
Reflow dimension text/extension placement at actual detail scale, account for
dimension extents in crop/paper capacity, and protect numeric ink from leaders.
Split details when needed; no smaller fonts, falsified scale or moving fixtures.
Partial room crops must not falsely claim full-room dimensions without a clear
reference view. Independently inspect delivered DIMENSION/cache/source-map,
native plotted numeric ink and paper clearance. Include rotated room, neighbor
exclusion, partial crop, altered measurement and removed-dimension mutations.
Do not simply add entities and call source-selection PASS complete.

This is one confirmed B2 gap;chained fixture/opening dimensions,sections,
installation profiles,finishes and same-source3D remain separate open work.

## Source Selection Repair

Two real-DXF unit controls first failed WET_ROOM_OWNED_DIMENSIONS_MISSING_OR_FOREIGN
(wet-room-dimension-unit-red-20261025.xml),then2PASS after scoped repair.
_wet_room_detail_source now resolves its actual object marker to original
room-width/length dim_id and retains only those original DIMENSION entities.
No points/measurements/IDs changed;overview suppression unchanged. Ambiguous
owner markers reject. Unit controls assert exact same entity and2000/2500mm
measurements for two separate rooms plus absence from overview selection.
Actual exported four-room source audit now PASS selection with no missing IDs
(wet-room-dimensions-selection-fixed-20261025.json). Old ZIP not modified;
this is re-selection of its source,NOT regenerated native output acceptance.
Related regression785PASS35.93s,exit0 (wet-room-dimension-related-20261025.xml).
Partial crop behavior,dimension paper clearance,
source-map/native numeric ink and full current API still need verification.
Previous API6/native44 evidence predates this renderer change. No deploy.

## Full Replay Exposed Missing Detail DIMSTYLE

Actual expanded-source full regeneration terminated exit1 at
_render_discipline -> _normalize_text_for_scale:
ValueError:P-701 (wet_room_detail):missing dimension style SCAFFOLD-DIM-PLAN-1-25.
No ZIP/native PASS;failed output directory wet-room-dimension-expanded-replay-20261025.
Root:CompositeAssembler.SCAFFOLD_DIMSTYLE_DEFS starts at1:50 despite contracted
wet-room scale1:25. Restoring dimension entities exercises this missing style.
Added actual assembler/cache/measurement unit control,first1FAIL2PASS with the
same error (wet-room-dimstyle25-red-20261025.xml). Registered1:25 using existing
paper parameters:2.5mm text/ticks,0.625mm extension offset,1.25mm overrun.
After repair3PASS2.91s;endpoints and1800mm measurement unchanged,actual cache
checked with _dimension_graphics_errors. No scale relabel or guard suppression.
Full regeneration,broader regression and native still need rerun after this
additional production change. Prior785PASS predates DIMSTYLE registration.

## Completed Regeneration - 2026-10-26

After DIMSTYLE registration related suite786PASS35.70s,exit0.
Full actual frozen API-source regeneration completed exit0,truthPASS/errors[].
Source SHA308fd51a230aee7424b347b6261fbf67abefa5de513f1127fa3a4fd59a64bd7b
unchanged;new genuine local-only export,not API download or Cloud.
ZIP d0790fe21e6745ecf0a22d944be222fa69970be10d472e523abf4a38c3234db3,
scratch/wet-room-dimstyle25-expanded-replay-20261025/package.zip.
Independent serialized reader first rejects old actual ZIP with4missing
inventories,then verifies all8original dimensions on4new P7xx sheets,measurements
within1e-6mm absolute tolerance and1:25/2.5mm style. No generator selection
helper used by this reader. Receipt:wet-room-delivered-dimstyle25-20261026.json.
Scope is serialized inventory/value/style,NOT native visibility/crop proof.
Actual AutoCAD run started at acceptance-runs/wet-room-dimstyle25-native-20261026;
do not report native PASS until complete and readers/visual checks finish.

## Native Result - 2026-10-26

Actual AutoCAD roundtrip/AUDIT/plot completed exit0,44primary pages A9/E18/P15/S2.
Independent generic native reader exit0/PASS44,empty drafting/scale/schedule/
panel errors. Receipt:scratch/wet-room-dimstyle25-native-readers-20261026.json.
Viewed actual P701 PNG (p-sanitary-rendered-layouts/layout-12.png):1800x2200mm
dimensions now visible,not clipped or crossed by leaders at numeric text.
This is a single-sheet visual inspection,not all8printed values independently
proven. Direct PyMuPDF get_text lookup of expected numeric strings on4detail
pages returned no matches;do not count it as numeric PDF acceptance. Further
vector/native glyph reading or all4actual visual crops required.
Serialized8dimension values/stylePASS and generic native44PASS are separate
evidence scopes. Partial crops/chained dimensions/BC14full and bathroom B1-B10
remain open. No API/Cloud/deploy acceptance or new user-image gallery claimed.

## Native Visual Finding: Rotated Dimension Text

Inspected remaining actual P702/P703/P704 PNGs. P702 shows2700 and3000mm;
3000 is UPSIDE DOWN. P703/P704 show1800x2200mm. Prior generic native PASS
does not establish readable dimension orientation. Original images preserved.
P702 DXF model text rotation90deg plus viewport twist90deg produces180deg on
paper. Focused viewport test reproduces1FAIL6PASS:
DIMENSION_TEXT_UPSIDE_DOWN:180.0 (wet-room-dimension-paper-orientation-red XML).
_normalize_text_for_scale now changes only dimension text_rotation by180deg
when final paper angle lies strictly between90and270;rebuilds cached text,
preserving measurement endpoints. Focused7PASS5.00s;related790PASS43.91s,
exit0,wet-room-paper-orientation-related-20261026.xml.
New native run required;old44images are not repaired-image evidence.
Also observed P703 door swing through WC/shower area;source/clearance RCA
remains required. Do not hide fixtures or treat physical clearance as annotation.
