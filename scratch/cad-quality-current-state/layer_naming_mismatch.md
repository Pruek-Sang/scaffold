# Layer Naming Mismatch Report

Scope: current generator layer names vs `drawing_conventions.py`, `format_validators.py`, and CAD Quality/Composition docs.

Inventory only: historical doc aliases and declarations do not prove general runtime emissions. Empty validator registries are NOT_EVALUATED, not PASS. This local probe has no MEP source.

| layer | in_generator_emit_path | in_current_probe_entities | in_drawing_conventions | in_format_validator | in_cad_quality_doc_expected | verdict |
| --- | --- | --- | --- | --- | --- | --- |
| A-ANNO | NOT_SCANNED; actual emissions listed separately | True | True | False | True | NOT_EVALUATED |
| A-CEIL | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| A-DIMS | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |
| A-DIMS-F1 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-DIMS-F2 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-DOOR | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |
| A-DOOR-F1 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-DOOR-F2 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-ELEV | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |
| A-FIXT | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |
| A-FIXT-F1 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-FIXT-F2 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-GRID | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |
| A-GRID-F1 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-GRID-F2 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-OPEN-FRAME | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| A-OPEN-GLAZ | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| A-OPEN-TONE | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| A-ROOF | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| A-ROOF-EDGE | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| A-ROOF-HATCH | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| A-ROOM | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |
| A-ROOM-F1 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-ROOM-F2 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-STAIR | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| A-STAIR-OVERHEAD | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| A-TITLE | NOT_SCANNED; actual emissions listed separately | False | False | False | True | NOT_EVALUATED |
| A-WALL | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |
| A-WALL-F1 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-WALL-F2 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-WALL-HATCH | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| A-WIND | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |
| A-WIND-F1 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| A-WIND-F2 | NOT_SCANNED; actual emissions listed separately | True | False | False | False | MISMATCH |
| C-BEAM | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| C-COL | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| C-DIMS | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| C-FOOT | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| C-GRID | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| C-REBAR | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| C-ROAD | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| C-SETBACK | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| C-SITE | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| C-TEXT | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| E-CIRC | NOT_SCANNED; actual emissions listed separately | False | True | False | True | NOT_EVALUATED |
| E-DIMS | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| E-LIGHT | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| E-LITE | NOT_SCANNED; actual emissions listed separately | False | False | False | True | NOT_EVALUATED |
| E-PANEL | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| E-POWER | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| E-POWR | NOT_SCANNED; actual emissions listed separately | False | False | False | True | NOT_EVALUATED |
| E-TEXT | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-ANNO | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-BEAM | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-COLS | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-DIMS | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-FIXT | NOT_SCANNED; actual emissions listed separately | False | True | False | True | NOT_EVALUATED |
| S-FOOT | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-GRID | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-PIPE | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-PIPE-CW | NOT_SCANNED; actual emissions listed separately | False | False | False | True | NOT_EVALUATED |
| S-PIPE-DR | NOT_SCANNED; actual emissions listed separately | False | False | False | True | NOT_EVALUATED |
| S-PIPE-VT | NOT_SCANNED; actual emissions listed separately | False | False | False | True | NOT_EVALUATED |
| S-REBAR | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-RISER | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-TEXT | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| S-VENT | NOT_SCANNED; actual emissions listed separately | False | True | False | False | NOT_EVALUATED |
| X-NORT | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |
| X-SCAL-BAR | NOT_SCANNED; actual emissions listed separately | False | False | False | True | NOT_EVALUATED |
| X-SCBAR | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |
| X-TBLK | NOT_SCANNED; actual emissions listed separately | True | True | False | True | NOT_EVALUATED |
| X-VPORT | NOT_SCANNED; actual emissions listed separately | True | True | False | False | NOT_EVALUATED |

Use current drawing_conventions.py and independent quality checks as authority. No external reviewer or live proof is implied by this inventory.
