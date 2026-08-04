# CAD One-House Reality Probe

Probe input: an explicitly non-live two-floor residential Brief scenario passed through the production room-program, layout, adjacency, opening, and DXF pipeline.
The probe contains only source-driven architectural rooms, walls, doors, windows, and derived preliminary plan details. It does not invent MEP routes, site, roof, or footing source data.
Purpose: show what the current DXF generator actually emits before Phase 24 CAD Quality implementation.

## Package

- file_format: `zip`
- file_size_bytes: `41687`
- probe_scenario: `{"floor_count": 2, "bedroom_count": 3, "bathroom_count": 2, "car_count": 1, "layout_variant": "wet_core_left", "purpose": "local_non_live_pipeline_audit", "source_status": "derived_preliminary", "not_live_product_data": true}`
- zip_manifest_present: `True`
- zip_entries: `dxf/floor-1.dxf, dxf/floor-2.dxf, manifest.json, proofs/cross_artifact_verdict.json, proofs/dim_label_map_floor-1.json, proofs/dim_label_map_floor-2.json, proofs/dim_source_map_floor-1.json, proofs/dim_source_map_floor-2.json`

## Manifest Snapshot

- schema: `scaffold.dxf.manifest/2`
- design_run_id: `4a9df7d9-731d-5ef2-a3e2-70d42fcc5033`
- building_id: `f8a7999a-e7b6-5d1d-8f9b-4637a8859b0b`
- floor_count: `2`
- floors: `[{"floor_number": 1, "dxf_file": "dxf/floor-1.dxf", "sha256": "17469dab767c655511783b6a066f383e2678cc20677cfeda606047e9b96c2891", "bytes": 228825, "source_status": "preliminary", "drawing_scale": "1:50", "architectural_detail_entity_count": 29, "architectural_detail_source_status": "derived_preliminary", "circulation": {"status": "complete", "room_count": 6, "connected_room_count": 6, "component_count": 1}, "auxiliary_sheets": [{"layout_name": "RCP-F1", "drawing_title": "REFLECTED CEILING PLAN - FLOOR 1", "sheet_number": "A2-04", "drawing_scale": "1:75", "entity_count": 122, "source_status": "preliminary", "source_refs": ["bim.rooms:floor-1", "bim.electrical_device_placements:0", "derived_light_fixtures:10"], "model_kind": "reflected_ceiling_plan"}], "source_status_by_discipline": {"architecture": "preliminary", "electrical": "needs_data", "sanitary": "needs_data", "civil": "needs_data"}, "proofs": {"dim_source_map": "proofs/dim_source_map_floor-1.json", "dim_label_map": "proofs/dim_label_map_floor-1.json"}, "proof_hashes": {"dim_source_map": "d6af85538d920c36c656527d97d2595f5414f60720abfbc3582c0e8c8516af5d", "dim_label_map": "31726521a12d185ccfe52ef2cf18cb741bbda3e8f38d59531623cf4a26562e0d"}}, {"floor_number": 2, "dxf_file": "dxf/floor-2.dxf", "sha256": "d7684bf185d78ca65ea02e982c4ef67ef629a9e2bb00841a5106ad57fbd02e22", "bytes": 187787, "source_status": "preliminary", "drawing_scale": "1:50", "architectural_detail_entity_count": 19, "architectural_detail_source_status": "derived_preliminary", "circulation": {"status": "complete", "room_count": 5, "connected_room_count": 5, "component_count": 1}, "auxiliary_sheets": [{"layout_name": "RCP-F2", "drawing_title": "REFLECTED CEILING PLAN - FLOOR 2", "sheet_number": "A2-05", "drawing_scale": "1:75", "entity_count": 103, "source_status": "preliminary", "source_refs": ["bim.rooms:floor-2", "bim.electrical_device_placements:0", "derived_light_fixtures:8"], "model_kind": "reflected_ceiling_plan"}], "source_status_by_discipline": {"architecture": "preliminary", "electrical": "needs_data", "sanitary": "needs_data", "civil": "needs_data"}, "proofs": {"dim_source_map": "proofs/dim_source_map_floor-2.json", "dim_label_map": "proofs/dim_label_map_floor-2.json"}, "proof_hashes": {"dim_source_map": "d19fdb84d4e84e4bc9b986e14833f37ccff37ac12855e08693107da42ca7b607", "dim_label_map": "fcfe2e865b8a7531e2c23ac678012fd7f91a3dcee77c67b697058e25716c5981"}}]`

## dxf/floor-1.dxf

- dxfversion: `AC1024`
- INSUNITS: `4`
- layer_count: `39`
- entity_layers: `A-ANNO, A-CEIL, A-DIMS, A-DOOR, A-FIXT, A-GRID, A-ROOM, A-WALL, A-WIND, E-LIGHT, E-TEXT, X-NORT, X-SCBAR, X-TBLK, X-VPORT`
- missing_layer_definitions: `none`
- validator_unknown_layers: `none`
- dimension_count: `14`
- dimension_styles_used: `SCAFFOLD-DIM-PLAN-1-50`
- dimensions_missing_dim_id_xdata: `[]`
- dimstyles: `{"Standard": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 2, "dimblk": "", "dimscale": 1.0}, "SCAFFOLD-DIM-PLAN-1-50": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 50.0}, "SCAFFOLD-DIM-PLAN-1-75": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 75.0}, "SCAFFOLD-DIM-PLAN-1-100": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 100.0}, "SCAFFOLD-DIM-PLAN-1-150": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 150.0}, "SCAFFOLD-DIM-PLAN-1-200": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 200.0}, "SCAFFOLD-DIM-PLAN-1-250": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 250.0}, "SCAFFOLD-DIM-PLAN-1-500": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 500.0}, "SCAFFOLD-DIM-ELEV-1-50": {"dimtxt": 2.5, "dimasz": 3.0, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "", "dimscale": 50.0}, "SCAFFOLD-DIM-ELEV-1-100": {"dimtxt": 2.5, "dimasz": 3.0, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "", "dimscale": 100.0}, "SCAFFOLD-DIM-DETAIL-1-20": {"dimtxt": 1.8, "dimasz": 1.8, "dimexo": 0.5, "dimexe": 1.0, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 20.0}}`
- title_block_text_count: `28`
- paperspace_viewport_count: `2`
- scale_label_text: `[]`
- has_site_boundary_layer: `False`
- has_roof_layer: `False`
- has_footing_layer: `False`

Entity counts:

```json
{
  "ARC": 6,
  "CIRCLE": 32,
  "DIMENSION": 14,
  "LINE": 287,
  "LWPOLYLINE": 23,
  "POINT": 1,
  "TEXT": 37
}
```

## dxf/floor-2.dxf

- dxfversion: `AC1024`
- INSUNITS: `4`
- layer_count: `39`
- entity_layers: `A-ANNO, A-CEIL, A-DIMS, A-DOOR, A-FIXT, A-GRID, A-ROOM, A-WALL, A-WIND, E-LIGHT, E-TEXT, X-NORT, X-SCBAR, X-TBLK, X-VPORT`
- missing_layer_definitions: `none`
- validator_unknown_layers: `none`
- dimension_count: `12`
- dimension_styles_used: `SCAFFOLD-DIM-PLAN-1-50`
- dimensions_missing_dim_id_xdata: `[]`
- dimstyles: `{"Standard": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 2, "dimblk": "", "dimscale": 1.0}, "SCAFFOLD-DIM-PLAN-1-50": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 50.0}, "SCAFFOLD-DIM-PLAN-1-75": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 75.0}, "SCAFFOLD-DIM-PLAN-1-100": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 100.0}, "SCAFFOLD-DIM-PLAN-1-150": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 150.0}, "SCAFFOLD-DIM-PLAN-1-200": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 200.0}, "SCAFFOLD-DIM-PLAN-1-250": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 250.0}, "SCAFFOLD-DIM-PLAN-1-500": {"dimtxt": 2.5, "dimasz": 2.5, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 500.0}, "SCAFFOLD-DIM-ELEV-1-50": {"dimtxt": 2.5, "dimasz": 3.0, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "", "dimscale": 50.0}, "SCAFFOLD-DIM-ELEV-1-100": {"dimtxt": 2.5, "dimasz": 3.0, "dimexo": 0.625, "dimexe": 1.25, "dimdec": 0, "dimblk": "", "dimscale": 100.0}, "SCAFFOLD-DIM-DETAIL-1-20": {"dimtxt": 1.8, "dimasz": 1.8, "dimexo": 0.5, "dimexe": 1.0, "dimdec": 0, "dimblk": "_OBLIQUE", "dimscale": 20.0}}`
- title_block_text_count: `28`
- paperspace_viewport_count: `2`
- scale_label_text: `[]`
- has_site_boundary_layer: `False`
- has_roof_layer: `False`
- has_footing_layer: `False`

Entity counts:

```json
{
  "ARC": 4,
  "CIRCLE": 16,
  "DIMENSION": 12,
  "LINE": 222,
  "LWPOLYLINE": 22,
  "POINT": 1,
  "TEXT": 32
}
```
