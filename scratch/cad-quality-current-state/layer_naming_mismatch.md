# Layer Naming Mismatch Report

Scope: current generator layer names vs `drawing_conventions.py`, `format_validators.py`, and CAD Quality/Composition docs.

Key risk: if live data emits electrical/sanitary entities, current validators may fail or tests may not exercise those entities.

| layer | in_generator_emit_path | in_current_probe_entities | in_drawing_conventions | in_format_validator | in_cad_quality_doc_expected | verdict |
| --- | --- | --- | --- | --- | --- | --- |
| A-ANNO | False | True | True | True | True | OK |
| A-ANNO-NOTE | False | False | False | True | False | MISMATCH |
| A-CEIL | False | True | True | True | False | OK |
| A-DIMS | False | True | True | True | False | OK |
| A-DOOR | False | True | True | True | False | OK |
| A-ELEV | False | False | True | True | False | OK |
| A-FIXT | False | True | True | True | False | OK |
| A-GRID | False | True | True | True | False | OK |
| A-GRID-IDEN | False | False | False | True | False | MISMATCH |
| A-NORTH | False | False | False | True | False | MISMATCH |
| A-OPENING | False | False | False | True | False | MISMATCH |
| A-ROOF | False | False | True | True | False | OK |
| A-ROOM | False | True | True | True | False | OK |
| A-ROOM-AREA | False | False | False | True | False | MISMATCH |
| A-ROOM-NAME | False | False | False | True | False | MISMATCH |
| A-ROOM-TEXT | False | False | False | True | False | MISMATCH |
| A-TEXT | False | False | False | True | False | MISMATCH |
| A-TITLE | True | False | False | True | True | MISMATCH |
| A-WALL | False | True | True | True | False | OK |
| A-WALL-HATCH | False | False | True | True | False | OK |
| A-WIND | False | True | True | True | False | OK |
| A-WINDOW | False | False | False | True | False | MISMATCH |
| C-BEAM | False | False | True | True | False | OK |
| C-COL | False | False | True | True | False | OK |
| C-DIMS | False | False | True | True | False | OK |
| C-FOOT | False | False | True | True | False | OK |
| C-GRID | False | False | True | True | False | OK |
| C-REBAR | False | False | True | True | False | OK |
| C-ROAD | False | False | True | True | False | OK |
| C-SETBACK | False | False | True | True | False | OK |
| C-SITE | False | False | True | True | False | OK |
| C-TEXT | False | False | True | True | False | OK |
| E-CIRC | False | False | True | True | True | OK |
| E-DIMS | False | False | True | True | False | OK |
| E-LIGHT | False | True | True | True | False | OK |
| E-LITE | True | False | False | True | True | MISMATCH |
| E-PANEL | False | False | True | True | False | OK |
| E-POWER | False | False | True | True | False | OK |
| E-POWR | True | False | False | True | True | MISMATCH |
| E-TEXT | False | True | True | True | False | OK |
| S-DIMS | False | False | False | True | False | MISMATCH |
| S-FIXT | False | False | True | True | True | OK |
| S-PIPE | False | False | True | True | False | OK |
| S-PIPE-CW | True | False | False | True | True | MISMATCH |
| S-PIPE-DR | True | False | False | True | True | MISMATCH |
| S-PIPE-VT | False | False | False | True | True | MISMATCH |
| S-RISER | False | False | True | True | False | OK |
| S-TEXT | False | False | True | True | False | OK |
| S-VENT | False | False | True | True | False | OK |
| X-DIMS | False | False | False | True | False | MISMATCH |
| X-GRID | False | False | False | True | False | MISMATCH |
| X-NORT | False | True | True | True | False | OK |
| X-NORTH | False | False | False | True | False | MISMATCH |
| X-ROAD | False | False | False | True | False | MISMATCH |
| X-ROOF | False | False | False | True | False | MISMATCH |
| X-SCAL-BAR | True | False | False | True | True | MISMATCH |
| X-SCBAR | False | True | True | True | False | OK |
| X-SITE | False | False | False | True | False | MISMATCH |
| X-TBLK | False | True | True | True | True | OK |
| X-TEXT | False | False | False | True | False | MISMATCH |
| X-VPORT | False | True | True | True | False | OK |

Canonical decision needed: Claude should lock E/S/C/X layer names once, then Cipher should update generator, conventions, validators, and CAD quality parser together.
