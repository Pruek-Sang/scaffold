# CAD One-House Reality Probe

Probe input: deterministic two-floor one-house DXF composition with rooms, openings, electrical devices, sanitary routes, site boundary, roof, and footings.
Purpose: show what the current DXF generator actually emits before Phase 24 CAD Quality implementation.

## Package

- file_format: `zip`
- file_size_bytes: `15305`
- zip_manifest_present: `True`
- zip_entries: `dxf/floor-1.dxf, dxf/floor-2.dxf, manifest.json`

## Manifest Snapshot

- schema: `scaffold.dxf.manifest/1`
- design_run_id: `4a9df7d9-731d-5ef2-a3e2-70d42fcc5033`
- building_id: `f8a7999a-e7b6-5d1d-8f9b-4637a8859b0b`
- floor_count: `2`
- floors: `[{"floor_number": 1, "dxf_file": "dxf/floor-1.dxf", "sha256": "6586f3f82955faaf8f219380ea0e17cc1353de5946f91b06279f55131cb939bf", "bytes": 43982, "source_status": "verified"}, {"floor_number": 2, "dxf_file": "dxf/floor-2.dxf", "sha256": "f9331697fa79c83d286e91287e14d1dd9a0cdc2b90bf6a0259751774a24ef285", "bytes": 42346, "source_status": "verified"}]`

## dxf/floor-1.dxf

- dxfversion: `AC1024`
- INSUNITS: `4`
- layer_count: `16`
- entity_layers: `A-ANNO-NOTE, A-DIMS, A-DOOR, A-GRID, A-NORTH, A-ROOM-AREA, A-ROOM-NAME, A-TEXT, A-TITLE, A-WALL, A-WINDOW, E-LITE, E-POWR, S-PIPE-CW, S-PIPE-DR, X-SCAL-BAR`
- missing_layer_definitions: `E-LITE, E-POWR, S-PIPE-CW, S-PIPE-DR`
- validator_unknown_layers: `E-LITE, E-POWR, S-PIPE-CW, S-PIPE-DR`
- dimension_count: `4`
- dimension_styles_used: `Standard`
- dimensions_missing_dim_id_xdata: `[1, 2, 3, 4]`
- dimstyles: `{"Standard": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 2, "dimblk": "", "dimscale": 1.0}}`
- title_block_text_count: `6`
- paperspace_viewport_count: `0`
- scale_label_text: `[{"layout": "Model", "layer": "A-ANNO-NOTE", "text": "SCAFFOLD-BIM-GEOMETRY-v1.0 / SCALE 1:50"}, {"layout": "Layout1", "layer": "X-SCAL-BAR", "text": "0 1 2 3 4 5 m  SCALE 1:50"}]`
- has_site_boundary_layer: `False`
- has_roof_layer: `False`
- has_footing_layer: `False`

Entity counts:

```json
{
  "DIMENSION": 4,
  "INSERT": 2,
  "LINE": 17,
  "LWPOLYLINE": 6,
  "POINT": 3,
  "TEXT": 14
}
```

## dxf/floor-2.dxf

- dxfversion: `AC1024`
- INSUNITS: `4`
- layer_count: `16`
- entity_layers: `A-ANNO-NOTE, A-DIMS, A-GRID, A-NORTH, A-ROOM-AREA, A-ROOM-NAME, A-TEXT, A-TITLE, A-WALL, A-WINDOW, E-LITE, X-SCAL-BAR`
- missing_layer_definitions: `E-LITE`
- validator_unknown_layers: `E-LITE`
- dimension_count: `4`
- dimension_styles_used: `Standard`
- dimensions_missing_dim_id_xdata: `[1, 2, 3, 4]`
- dimstyles: `{"Standard": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 2, "dimblk": "", "dimscale": 1.0}}`
- title_block_text_count: `6`
- paperspace_viewport_count: `0`
- scale_label_text: `[{"layout": "Model", "layer": "A-ANNO-NOTE", "text": "SCAFFOLD-BIM-GEOMETRY-v1.0 / SCALE 1:50"}, {"layout": "Layout1", "layer": "X-SCAL-BAR", "text": "0 1 2 3 4 5 m  SCALE 1:50"}]`
- has_site_boundary_layer: `False`
- has_roof_layer: `False`
- has_footing_layer: `False`

Entity counts:

```json
{
  "DIMENSION": 4,
  "INSERT": 1,
  "LINE": 17,
  "LWPOLYLINE": 4,
  "POINT": 2,
  "TEXT": 13
}
```

