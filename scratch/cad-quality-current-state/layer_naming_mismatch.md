# Layer Naming Mismatch Report

Scope: current generator layer names vs `drawing_conventions.py`, `format_validators.py`, and CAD Quality/Composition docs.

Key risk: if live data emits electrical/sanitary entities, current validators may fail or tests may not exercise those entities.

| layer | in_generator_emit_path | in_current_probe_entities | in_drawing_conventions | in_format_validator | in_cad_quality_doc_expected | verdict |
| --- | --- | --- | --- | --- | --- | --- |
| A-ANNO | False | False | False | False | True | MISMATCH |
| A-ANNO-NOTE | False | True | True | True | False | OK |
| A-DIMS | False | True | True | True | False | OK |
| A-DOOR | False | True | True | True | False | OK |
| A-ELEV | False | False | False | True | False | MISMATCH |
| A-GRID | False | True | True | True | False | OK |
| A-GRID-IDEN | False | False | True | False | False | MISMATCH |
| A-NORTH | False | True | True | True | False | OK |
| A-OPENING | False | False | True | False | False | MISMATCH |
| A-ROOF | False | False | False | True | False | MISMATCH |
| A-ROOM-AREA | False | True | True | True | False | OK |
| A-ROOM-NAME | False | True | True | True | False | OK |
| A-TEXT | False | True | True | True | False | OK |
| A-TITLE | True | True | True | True | True | OK |
| A-WALL | False | True | True | True | False | OK |
| A-WINDOW | False | True | True | True | False | OK |
| C-BEAM | False | False | False | True | False | MISMATCH |
| C-COL | False | False | False | True | False | MISMATCH |
| C-DIMS | False | False | False | True | False | MISMATCH |
| C-FOOT | False | False | False | True | False | MISMATCH |
| C-TEXT | False | False | False | True | False | MISMATCH |
| E-CIRC | False | False | False | False | True | MISMATCH |
| E-DIMS | False | False | False | True | False | MISMATCH |
| E-LIGHT | False | False | False | True | False | MISMATCH |
| E-LITE | True | True | False | False | True | MISMATCH |
| E-PANEL | False | False | False | True | False | MISMATCH |
| E-POWER | False | False | False | True | False | MISMATCH |
| E-POWR | True | True | False | False | True | MISMATCH |
| E-TEXT | False | False | False | True | False | MISMATCH |
| S-DIMS | False | False | False | True | False | MISMATCH |
| S-FIXT | False | False | False | False | True | MISMATCH |
| S-PIPE | False | False | False | True | False | MISMATCH |
| S-PIPE-CW | True | True | False | False | True | MISMATCH |
| S-PIPE-DR | True | True | False | False | True | MISMATCH |
| S-PIPE-VT | False | False | False | False | True | MISMATCH |
| S-TEXT | False | False | False | True | False | MISMATCH |
| S-VENT | False | False | False | True | False | MISMATCH |
| X-DIMS | False | False | False | True | False | MISMATCH |
| X-ROAD | False | False | False | True | False | MISMATCH |
| X-ROOF | False | False | False | True | False | MISMATCH |
| X-SCAL-BAR | True | True | True | True | True | OK |
| X-SITE | False | False | False | True | False | MISMATCH |
| X-TBLK | False | False | False | False | True | MISMATCH |
| X-TEXT | False | False | False | True | False | MISMATCH |

Canonical decision needed: Claude should lock E/S/C/X layer names once, then Cipher should update generator, conventions, validators, and CAD quality parser together.
