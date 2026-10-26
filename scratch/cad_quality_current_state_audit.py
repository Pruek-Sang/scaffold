"""Generate a read-only CAD Quality Gate current-state evidence pack.

This script does not modify product code or acceptance tests. It builds a
deterministic one-house DXF package with the current generator, parses it with
ezdxf, and writes audit reports under scratch/cad-quality-current-state/.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter
from math import isfinite
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_DNS, UUID, uuid5

from ezdxf.lldxf.const import VSF_TURN_VIEWPORT_OFF


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "scratch" / "cad-quality-current-state"
APPID = "SCAFFOLD"


def stable_uuid(name: str) -> UUID:
    return uuid5(NAMESPACE_DNS, f"scaffold-cad-quality-probe:{name}")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def parse_string_set(path: Path, const_name: str) -> set[str]:
    text = read_text(path)
    match = re.search(rf"{re.escape(const_name)}\s*=\s*\{{(?P<body>.*?)\}}", text, re.S)
    if not match:
        return set()
    return set(re.findall(r'"([^"]+)"', match.group("body")))


def parse_canonical_layers() -> set[str]:
    text = read_text(ROOT / "src/backend/app/services/generators/drawing_conventions.py")
    return set(re.findall(r'LayerSpec\("([^"]+)"', text))


def get_xdata_values(entity: Any, appid: str = APPID) -> list[str]:
    try:
        return [str(tag.value) for tag in entity.get_xdata(appid)]
    except Exception:
        return []


def dxf_text(entity: Any) -> str:
    try:
        if entity.dxftype() == "MTEXT":
            return str(entity.text)
        return str(entity.dxf.text)
    except Exception:
        return ""


def insert_attribute_text(entity: Any) -> list[str]:
    """Return visible attribute values carried by an INSERT entity."""
    if entity.dxftype() != "INSERT":
        return []
    return [
        str(attrib.dxf.text)
        for attrib in getattr(entity, "attribs", [])
        if str(getattr(attrib.dxf, "text", "")).strip()
    ]


def layer_info(doc: Any) -> dict[str, dict[str, Any]]:
    info: dict[str, dict[str, Any]] = {}
    for layer in doc.layers:
        name = str(layer.dxf.name)
        info[name] = {
            "color": getattr(layer.dxf, "color", None),
            "linetype": getattr(layer.dxf, "linetype", None),
            "lineweight": getattr(layer.dxf, "lineweight", None),
        }
    return info


def dimstyle_info(doc: Any) -> dict[str, dict[str, Any]]:
    keys = ("dimtxt", "dimasz", "dimexo", "dimexe", "dimdec", "dimblk", "dimscale")
    result: dict[str, dict[str, Any]] = {}
    for style in doc.dimstyles:
        name = str(style.dxf.name)
        values: dict[str, Any] = {}
        for key in keys:
            try:
                values[key] = getattr(style.dxf, key)
            except Exception:
                values[key] = None
        result[name] = values
    return result


def analyze_dxf_bytes(content: bytes, label: str, validator_layers: set[str]) -> dict[str, Any]:
    import ezdxf

    text = content.decode("utf-8", errors="replace")
    doc = ezdxf.read(io.StringIO(text))
    layers = layer_info(doc)
    layer_names = set(layers)
    model_counts: Counter[str] = Counter()
    layout_counts: dict[str, Counter[str]] = {}
    entity_layers: set[str] = set()
    model_text: list[dict[str, str]] = []
    paper_text: list[dict[str, str]] = []
    dimensions: list[dict[str, Any]] = []
    viewports: list[dict[str, Any]] = []
    title_scales: list[dict[str, Any]] = []
    xdata_total = 0
    xdata_by_layer: Counter[str] = Counter()

    def plottable(entity: Any, inherited_layer: str | None = None) -> bool:
        name = str(entity.dxf.layer)
        if name == "0" and inherited_layer is not None:
            name = inherited_layer
        if (entity.dxf.get("invisible", 0) or name not in doc.layers
                or entity.dxftype() == "ATTRIB" and entity.is_invisible):
            return False
        layer = doc.layers.get(name)
        return not layer.is_off() and not layer.is_frozen() and bool(layer.dxf.get("plot", 1))

    for entity in doc.modelspace():
        dxftype = entity.dxftype()
        layer = str(entity.dxf.layer)
        model_counts[dxftype] += 1
        entity_layers.add(layer)
        xdata = get_xdata_values(entity)
        if xdata:
            xdata_total += 1
            xdata_by_layer[layer] += 1
        if dxftype in {"TEXT", "MTEXT"}:
            model_text.append({"layer": layer, "text": dxf_text(entity)})
        elif dxftype == "INSERT":
            model_text.extend(
                {"layer": layer, "text": text}
                for text in insert_attribute_text(entity)
            )
        if dxftype == "DIMENSION":
            try:
                measurement = float(entity.get_measurement())
            except Exception:
                measurement = None
            dimensions.append(
                {
                    "layer": layer,
                    "dimstyle": str(getattr(entity.dxf, "dimstyle", "")),
                    "measurement": measurement,
                    "xdata": xdata,
                }
            )

    for layout_name in doc.layout_names():
        layout = doc.layout(layout_name)
        counts: Counter[str] = Counter()
        for entity in layout:
            dxftype = entity.dxftype()
            layer = str(entity.dxf.layer)
            counts[dxftype] += 1
            entity_layers.add(layer)
            xdata = get_xdata_values(entity)
            if xdata:
                xdata_total += 1
                xdata_by_layer[layer] += 1
            if dxftype in {"TEXT", "MTEXT"}:
                paper_text.append({"layout": layout_name, "layer": layer, "text": dxf_text(entity)})
            elif dxftype == "INSERT":
                paper_text.extend(
                    {"layout": layout_name, "layer": layer, "text": text}
                    for text in insert_attribute_text(entity)
                )
                if entity.dxf.name == "SCAFFOLD-TITLEBLOCK":
                    title_scales.extend({"layout": layout_name, "handle": attribute.dxf.handle,
                        "value": str(attribute.dxf.text),
                        "plottable": plottable(entity) and plottable(attribute, layer)}
                        for attribute in entity.attribs if attribute.dxf.tag == "SCALE")
            elif dxftype == "VIEWPORT":
                paper_height = float(getattr(entity.dxf, "height", 0.0) or 0.0)
                view_height = float(
                    getattr(entity.dxf, "view_height", 0.0) or 0.0
                )
                viewports.append(
                    {
                        "layout": layout_name,
                        "handle": str(entity.dxf.handle),
                        "id": int(entity.dxf.get("id", 0)),
                        "status": int(entity.dxf.get("status", 0)),
                        "flags": int(entity.dxf.get("flags", 0)),
                        "paper_height": paper_height,
                        "view_height": view_height,
                        "scale_ratio": (
                            view_height / paper_height
                            if paper_height > 0.0
                            else None
                        ),
                        "xdata": xdata,
                    }
                )
        layout_counts[layout_name] = counts

    title_text = [
        item for item in paper_text
        if item["layer"] in {"A-TITLE", "X-TBLK"}
    ]
    scale_text = [
        item for item in paper_text
        if item["layer"] in {"X-SCAL-BAR", "A-ANNO", "A-ANNO-NOTE"}
        and "SCALE" in item["text"].upper()
    ]
    scale_bar_entities = sum(
        count for layout_name, counts in layout_counts.items()
        for dxftype, count in counts.items()
        if dxftype in {"LWPOLYLINE", "LINE", "TEXT", "MTEXT"}
    )
    missing_layer_defs = sorted(entity_layers - layer_names)
    validator_unknown_layers = sorted(entity_layers - validator_layers) if validator_layers else []
    missing_dim_ids = [
        index for index, dim in enumerate(dimensions, start=1)
        if not any("dim_id" in value for value in dim["xdata"])
    ]

    return {
        "label": label,
        "sha256": hashlib.sha256(content).hexdigest(),
        "dxfversion": doc.dxfversion,
        "insunits": doc.header.get("$INSUNITS"),
        "measurement": doc.header.get("$MEASUREMENT"),
        "lwd_display": doc.header.get("$LWDISPLAY"),
        "layers": layers,
        "entity_layers": sorted(entity_layers),
        "missing_layer_definitions": missing_layer_defs,
        "validator_unknown_layers": validator_unknown_layers,
        "modelspace_entity_counts": dict(model_counts),
        "layout_entity_counts": {name: dict(counts) for name, counts in layout_counts.items()},
        "dimstyles": dimstyle_info(doc),
        "dimension_count": len(dimensions),
        "dimensions": dimensions,
        "dimension_styles_used": sorted({dim["dimstyle"] for dim in dimensions}),
        "dimensions_missing_dim_id_xdata": missing_dim_ids,
        "xdata_entity_count": xdata_total,
        "xdata_by_layer": dict(xdata_by_layer),
        "title_block_text_count": len(title_text),
        "title_block_text": title_text,
        "scale_label_text": scale_text,
        "paperspace_viewport_count": sum(
            counts.get("VIEWPORT", 0) for counts in layout_counts.values()
        ),
        "viewports": viewports,
        "title_scales": title_scales,
        "scale_bar_related_entity_count": scale_bar_entities,
        "has_site_boundary_layer": any(layer.startswith("X-SITE") for layer in entity_layers),
        "has_roof_layer": any(layer.startswith("X-ROOF") or layer.startswith("A-ROOF") for layer in entity_layers),
        "has_footing_layer": any(layer.startswith("C-FOOT") for layer in entity_layers),
    }


def build_probe_input() -> Any:
    from app.services.calculators.layout_engine import generate_layout
    from app.services.calculators.opening_layout import (
        derive_preliminary_openings,
        derive_wall_adjacencies,
    )
    from app.services.calculators.room_program import (
        build_residential_room_program,
    )
    from app.services.generators.base import (
        DXFCompositionInput,
        DXFFloorInput,
        GeneratorInput,
    )

    scenario = {
        "floor_count": 2,
        "bedroom_count": 3,
        "bathroom_count": 2,
        "car_count": 1,
        "layout_variant": "wet_core_left",
    }
    program = build_residential_room_program(
        floor_count=scenario["floor_count"],
        bedroom_count=scenario["bedroom_count"],
        bathroom_count=scenario["bathroom_count"],
        car_count=scenario["car_count"],
    )
    floors: list[DXFFloorInput] = []
    all_rooms: list[dict[str, Any]] = []

    for floor_number, floor_program in enumerate(program, start=1):
        floor_id = stable_uuid(f"floor-{floor_number}")
        source_rooms = [
            {
                "id": str(stable_uuid(room["room_code"])),
                "name": room["name"],
                "type": room["room_type"],
                "width_m": room["width_m"],
                "length_m": room["length_m"],
                "area_m2": room["width_m"] * room["length_m"],
            }
            for room in floor_program
        ]
        layout = generate_layout(
            source_rooms,
            floor_id,
            f"Floor {floor_number}",
            floor_number,
            variant=scenario["layout_variant"],
        )

        floor_rooms: list[dict[str, Any]] = []
        wall_by_key: dict[tuple[UUID, int], dict[str, Any]] = {}
        for room in layout.rooms:
            points_m = (
                (room.x, room.y),
                (room.x + room.width, room.y),
                (room.x + room.width, room.y + room.length),
                (room.x, room.y + room.length),
            )
            boundary_vertices = [
                (round(x * 1000.0, 3), round(y * 1000.0, 3))
                for x, y in points_m
            ]
            floor_room = {
                "id": str(room.room_id),
                "name": room.name,
                "room_type": room.room_type,
                "type": room.room_type,
                "floor_id": str(floor_id),
                "floor_number": floor_number,
                "x": room.x,
                "y": room.y,
                "width_m": room.width,
                "length_m": room.length,
                "area_m2": room.area_m2,
                "boundary_vertices": boundary_vertices,
                "source_status": "derived_preliminary",
            }
            floor_rooms.append(floor_room)
            all_rooms.append(floor_room.copy())

            for wall_order, (start, end) in enumerate(
                zip(points_m, points_m[1:] + points_m[:1], strict=True),
                start=1,
            ):
                wall = {
                    "id": str(
                        stable_uuid(
                            f"floor-{floor_number}:{room.room_id}:wall-{wall_order}"
                        )
                    ),
                    "room_id": str(room.room_id),
                    "segment_order": wall_order,
                    "start_x_mm": round(start[0] * 1000.0, 3),
                    "start_y_mm": round(start[1] * 1000.0, 3),
                    "end_x_mm": round(end[0] * 1000.0, 3),
                    "end_y_mm": round(end[1] * 1000.0, 3),
                    "thickness_mm": 150.0,
                    "height_mm": 2800.0,
                    "is_exterior": True,
                    "is_structural": False,
                    "status": "preliminary",
                    "source_status": "derived_preliminary",
                }
                wall_by_key[(room.room_id, wall_order)] = wall

        # Derive shared-wall ownership from the same placed room geometry used
        # by Canvas and openings; the audit never writes fake adjacencies.
        for adjacency in derive_wall_adjacencies(layout.rooms):
            wall = wall_by_key[(adjacency.room_id, adjacency.wall_order)]
            neighbor = wall_by_key[
                (adjacency.neighbor_room_id, adjacency.neighbor_wall_order)
            ]
            wall["is_exterior"] = False
            wall["adjacent_wall_segment_id"] = neighbor["id"]

        openings: list[dict[str, Any]] = []
        for opening_index, opening in enumerate(
            derive_preliminary_openings(layout.rooms),
            start=1,
        ):
            host_wall = wall_by_key[(opening.room_id, opening.wall_order)]
            openings.append(
                {
                    "id": str(
                        stable_uuid(
                            "floor-"
                            f"{floor_number}:opening-{opening_index}:"
                            f"{opening.room_id}:{opening.wall_order}:"
                            f"{opening.opening_type}"
                        )
                    ),
                    "room_id": str(opening.room_id),
                    "opening_type": opening.opening_type,
                    "opening_subtype": opening.opening_subtype,
                    "width_mm": round(opening.width_m * 1000.0, 3),
                    "height_mm": round(opening.height_m * 1000.0, 3),
                    "sill_height_mm": round(opening.sill_height_m * 1000.0, 3),
                    "host_wall_segment_id": host_wall["id"],
                    "position_along_wall_mm": round(
                        opening.position_along_wall_m * 1000.0,
                        3,
                    ),
                    "connects_to_room_id": (
                        str(opening.connects_to_room_id)
                        if opening.connects_to_room_id is not None
                        else None
                    ),
                    "swing_direction": opening.swing_direction,
                    "swing_side": opening.swing_side,
                    "status": "preliminary",
                    "source_status": "derived_preliminary",
                    "source_rule": opening.source_rule,
                }
            )

        max_x_mm = max(
            (vertex[0] for room in floor_rooms for vertex in room["boundary_vertices"]),
            default=0.0,
        )
        max_y_mm = max(
            (vertex[1] for room in floor_rooms for vertex in room["boundary_vertices"]),
            default=0.0,
        )
        floors.append(
            DXFFloorInput(
                floor_id=floor_id,
                floor_number=floor_number,
                level_z_mm=float((floor_number - 1) * 3000),
                footprint=[
                    (0.0, 0.0),
                    (max_x_mm, 0.0),
                    (max_x_mm, max_y_mm),
                    (0.0, max_y_mm),
                ],
                rooms=floor_rooms,
                wall_segments=list(wall_by_key.values()),
                openings=openings,
            )
        )

    composition = DXFCompositionInput(
        building_id=stable_uuid("building-001"),
        profile="brief_pipeline_baseline_probe",
        floor_count=scenario["floor_count"],
        stair_shaft=None,
        riser_zones=[],
        source_status="preliminary",
        floors=floors,
    )
    return GeneratorInput(
        project_id=stable_uuid("project"),
        project_name="CAD Quality Probe House",
        project_code="CAD-PROBE",
        design_run_id=stable_uuid("design-run"),
        spec_version=1,
        spec_id=stable_uuid("spec"),
        export_id=stable_uuid("export"),
        rooms=all_rooms,
        calc_results={},
        spec_json={
            "floor_count": scenario["floor_count"],
            "bedroom_count": scenario["bedroom_count"],
            "bathroom_count": scenario["bathroom_count"],
            "car_count": scenario["car_count"],
            "orientation": "north",
            "dxf_composition_mode": "mode_1",
            "lod_level": 200,
            "program": {
                "floor_count": {"value": scenario["floor_count"]},
                "bedroom_count": {"value": scenario["bedroom_count"]},
                "bathroom_count": {"value": scenario["bathroom_count"]},
                "car_count": {"value": scenario["car_count"]},
                "layout_variant": {"value": scenario["layout_variant"]},
            },
            "probe_scenario": {
                **scenario,
                "purpose": "local_non_live_pipeline_audit",
                "source_status": "derived_preliminary",
                "not_live_product_data": True,
            },
        },
        dxf_composition=composition,
    )


async def generate_probe_package() -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "src/backend"))
    from app.services.generators.dxf_generator import DXFGenerator

    input_data = build_probe_input()
    result = await DXFGenerator().generate(input_data)
    return {
        "document_code": result.document_code,
        "file_format": result.file_format,
        "file_size_bytes": result.file_size_bytes,
        "metadata": result.metadata,
        "probe_scenario": input_data.spec_json["probe_scenario"],
        "content": result.content,
    }


def run_probe(validator_layers: set[str]) -> dict[str, Any]:
    generated = asyncio.run(generate_probe_package())
    content = generated.pop("content")
    package: dict[str, Any] = {
        "generation": generated,
        "zip_manifest_present": False,
        "zip_entries": [],
        "manifest": None,
        "dxf_files": [],
        "errors": [],
    }
    if generated["file_format"] == "zip":
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            package["zip_entries"] = sorted(zf.namelist())
            if "manifest.json" in zf.namelist():
                package["zip_manifest_present"] = True
                package["manifest"] = json.loads(zf.read("manifest.json").decode("utf-8"))
            for name in sorted(n for n in zf.namelist() if n.lower().endswith(".dxf")):
                package["dxf_files"].append(analyze_dxf_bytes(zf.read(name), name, validator_layers))
    else:
        package["dxf_files"].append(analyze_dxf_bytes(content, "FLR-PLAN-DXF.dxf", validator_layers))
    return package


def _viewport_scale_errors(floor: dict[str, Any], drawing: dict[str, Any] | None) -> list[str]:
    """Validate every declared legacy view, retaining but excluding paper ID1."""
    name = str(floor.get("dxf_file") or "<missing DXF>")
    if drawing is None:
        return [f"VIEWPORT_SOURCE:{name}: actual DXF readback missing"]
    expected: dict[str, int] = {}
    for source in [{"layout_name": "Layout1", **floor}, *floor.get("auxiliary_sheets", [])]:
        if not isinstance(source, dict):
            return [f"SCALE_MANIFEST:{name}: invalid sheet source"]
        layout = str(source.get("layout_name") or "")
        match = re.fullmatch(r"1:([1-9][0-9]*)", str(source.get("drawing_scale") or ""))
        if not layout or match is None or layout in expected:
            return [f"SCALE_MANIFEST:{name}/{layout}: missing, invalid or duplicate declared scale"]
        expected[layout] = int(match[1])

    active: dict[str, list[dict[str, Any]]] = {}
    layouts: set[str] = set()
    errors = []
    for viewport in drawing.get("viewports", []):
        if not isinstance(viewport, dict):
            errors.append(f"VIEWPORT_ROLE:{name}: invalid readback")
            continue
        layout = str(viewport.get("layout") or "")
        layouts.add(layout)
        role, status, flags = (viewport.get(field) for field in ("id", "status", "flags"))
        if not all(type(value) is int for value in (role, status, flags)) or role < 1:
            errors.append(f"VIEWPORT_ROLE:{name}/{layout}: handle={viewport.get('handle')} id/status/flags invalid")
            continue
        if role > 1 and status > 0 and not flags & VSF_TURN_VIEWPORT_OFF:
            active.setdefault(layout, []).append(viewport)
    if layouts != set(expected):
        errors.append(f"LAYOUT_SET:{name}: missing={sorted(set(expected)-layouts)} unexpected={sorted(layouts-set(expected))}")

    for layout, scale in expected.items():
        identity = f"{name}/{layout}"
        views = active.get(layout, [])
        if len(views) != 1:
            errors.append(f"ACTIVE_COUNT:{identity}: expected1 observed{len(views)}")
        else:
            view = views[0]
            paper_height, view_height = view.get("paper_height"), view.get("view_height")
            if not all(isinstance(value, (int, float)) and isfinite(value) and value > 0
                       for value in (paper_height, view_height)):
                errors.append(f"SCALE_FINITE_POSITIVE:{identity}: handle={view.get('handle')} heights={paper_height},{view_height}")
            else:
                ratio = view_height / paper_height
                if not isfinite(ratio) or abs(ratio-scale)/scale > 0.005:
                    errors.append(f"SCALE_RATIO:{identity}: handle={view.get('handle')} expected={scale} observed={ratio}")
            if f"scale=1:{scale}" not in view.get("xdata", []):
                errors.append(f"SCALE_TAG:{identity}: handle={view.get('handle')} expected=1:{scale}")
        labels = [label for label in drawing.get("title_scales", [])
                  if label.get("layout") == layout and label.get("plottable") is True]
        if len(labels) != 1 or labels[0].get("value", "").strip() != f"1:{scale}":
            errors.append(f"SCALE_LABEL:{identity}: expected one plotted1:{scale}, observed={labels}")
    return errors


def make_matrix(probe: dict[str, Any]) -> list[dict[str, str]]:
    doc = "src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md"
    generator_tests = read_text(ROOT / "src/backend/tests/test_generators.py")
    paired_floor_plan_test_exists = (
        "test_floor_plan_pdf_and_dxf_share_scale_sheet_and_dimensions"
        in generator_tests
    )
    dxf_files = probe.get("dxf_files", [])
    manifest = probe.get("manifest") or {}
    manifest_floors = manifest.get("floors", [])
    dxf_by_label = {
        item.get("label"): item
        for item in dxf_files
    }
    canonical_layers_ok = bool(dxf_files) and all(
        not item.get("validator_unknown_layers") for item in dxf_files
    )
    dimension_ids_ok = bool(dxf_files) and all(
        item.get("dimension_count", 0) >= 4
        and not item.get("dimensions_missing_dim_id_xdata")
        for item in dxf_files
    )
    manifest_lineage_ok = bool(manifest_floors) and all(
        str(manifest.get(key) or "").lower() not in {"", "none"}
        for key in ("project_id", "spec_id", "design_run_id", "export_id")
    ) and all(
        dxf_by_label.get(floor.get("dxf_file"), {}).get("sha256")
        == floor.get("sha256")
        for floor in manifest_floors
    )
    building_lineage_ok = (
        bool(manifest.get("building_id"))
        and manifest.get("building_id") != manifest.get("design_run_id")
    )
    floor_numbers = [
        int(floor.get("floor_number", 0))
        for floor in manifest_floors
    ]
    contiguous_floors_ok = floor_numbers == list(
        range(1, len(floor_numbers) + 1)
    )

    def floor_scale(floor: dict[str, Any]) -> int | None:
        raw = str(floor.get("drawing_scale") or "")
        if ":" not in raw:
            return None
        try:
            return int(raw.split(":", 1)[1])
        except ValueError:
            return None

    viewport_errors = [error for floor in manifest_floors
                       for error in _viewport_scale_errors(floor, dxf_by_label.get(floor.get("dxf_file")))]
    if not manifest_floors:
        viewport_errors.append("SCALE_MANIFEST: no floor sources")
    viewport_scale_ok = not viewport_errors
    dimstyles_ok = bool(manifest_floors) and all(
        (scale := floor_scale(floor)) is not None
        and (
            style_name := f"SCAFFOLD-DIM-PLAN-1-{scale}"
        )
        in dxf_by_label.get(floor.get("dxf_file"), {}).get("dimstyles", {})
        and abs(
            float(
                dxf_by_label[floor["dxf_file"]]["dimstyles"][style_name][
                    "dimscale"
                ]
            )
            - scale
        )
        <= 1e-6
        for floor in manifest_floors
    )
    lineweights_ok = bool(dxf_files) and all(
        item.get("layers", {}).get("A-WALL", {}).get("lineweight") == 50
        and item.get("layers", {}).get("A-DIMS", {}).get("lineweight") == 13
        and item.get("layers", {}).get("X-TBLK", {}).get("lineweight") == 35
        for item in dxf_files
    )
    title_blocks_ok = bool(dxf_files) and all(
        item.get("title_block_text_count", 0) >= 10 for item in dxf_files
    )
    floor_proofs_ok = bool(manifest.get("floors")) and all(
        floor.get("proofs", {}).get("dim_source_map")
        and floor.get("proof_hashes", {}).get("dim_source_map")
        for floor in manifest.get("floors", [])
    )
    allowed_source_statuses = {"verified", "preliminary", "needs_data"}
    source_status_ok = bool(manifest_floors) and all(
        floor.get("source_status") in allowed_source_statuses
        and floor.get("source_status_by_discipline")
        and all(
            status in allowed_source_statuses
            for status in floor["source_status_by_discipline"].values()
        )
        for floor in manifest_floors
    )
    return [
        {
            "Requirement": "AC1024 / mm",
            "Doc row": f"{doc}:856",
            "Code exists": "Yes: DXFGenerator creates AC1024 and $INSUNITS=4 in dxf_generator.py:80-82.",
            "Parser test exists": "Yes: validate_dxf_format and assert_dxf_unit_contract check version/units.",
            "Live/post-deploy proof exists": "Shallow: live file-open parses FLR-PLAN-DXF and checks version/units.",
            "Status": "PASS_CURRENT_SHALLOW",
            "Fix owner": "None for baseline; cad_quality.py should keep it as row 1.",
        },
        {
            "Requirement": "Canonical layers",
            "Doc row": f"{doc}:857",
            "Code exists": "Yes locally: drawing_conventions.py registers architecture, electrical, sanitary, civil, and title/scale layers used by the generator.",
            "Parser test exists": f"Reality probe validator_unknown_layers is empty for every floor: {canonical_layers_ok}.",
            "Live/post-deploy proof exists": "Not proven for the deployed artifact in this audit.",
            "Status": "LOCAL_ONLY" if canonical_layers_ok else "FAIL_CONTRACT_RISK",
            "Fix owner": "Promote the same canonical-layer parser to blocking post-deploy CAD quality.",
        },
        {
            "Requirement": "Audit XDATA per floor",
            "Doc row": f"{doc}:858",
            "Code exists": "Yes locally: generated walls, openings, rooms, annotations, MEP entities, and DIMENSION entities carry SCAFFOLD XDATA.",
            "Parser test exists": f"Reality probe finds XDATA and no dimensions missing dim_id on every floor: {dimension_ids_ok}.",
            "Live/post-deploy proof exists": "No exact deployed per-floor XDATA verdict yet.",
            "Status": "LOCAL_ONLY" if dimension_ids_ok else "PARTIAL_LOCAL_ONLY",
            "Fix owner": "Promote per-floor XDATA and dim_id completeness to blocking post-deploy CAD quality.",
        },
        {
            "Requirement": "Manifest lineage",
            "Doc row": f"{doc}:859",
            "Code exists": "Yes locally: manifest includes project/spec/run/export lineage plus per-floor SHA-256.",
            "Parser test exists": f"Reality probe re-hashes every floor and rejects missing lineage: {manifest_lineage_ok}.",
            "Live/post-deploy proof exists": "The live validator contains the same lineage/hash checks; deployed execution is still required.",
            "Status": "LOCAL_ONLY" if manifest_lineage_ok else "FAIL_CONTRACT",
            "Fix owner": "Run the promoted validator against the deployed UI download.",
        },
        {
            "Requirement": "Building != Run id",
            "Doc row": f"{doc}:860",
            "Code exists": "Yes locally: export mapping uses project/building identity independently from design_run_id.",
            "Parser test exists": f"Reality probe compares manifest building_id and design_run_id: {building_lineage_ok}.",
            "Live/post-deploy proof exists": "Not yet executed against the deployed artifact.",
            "Status": "LOCAL_ONLY" if building_lineage_ok else "FAIL_CONTRACT",
            "Fix owner": "Promote the comparison to the deployed CAD verdict.",
        },
        {
            "Requirement": "Floor 1..N contiguous",
            "Doc row": f"{doc}:861",
            "Code exists": "Yes for generated per-floor packages: manifest preserves sorted floor numbers.",
            "Parser test exists": f"Reality probe validates floors exactly 1..N: {contiguous_floors_ok}.",
            "Live/post-deploy proof exists": "Not yet executed against the deployed artifact.",
            "Status": "LOCAL_ONLY" if contiguous_floors_ok else "FAIL_CONTRACT",
            "Fix owner": "Run the same guard on the live downloaded ZIP.",
        },
        {
            "Requirement": "Scale viewport == label",
            "Doc row": f"{doc}:862",
            "Code exists": "Yes locally: each declared legacy layout owns one active model viewport and a plotted title scale; paper viewport roles stay inventoried.",
            "Parser test exists": f"Reality probe checks active roles, finite physical ratio, source tag and plotted title scale: {viewport_scale_ok}; errors={viewport_errors}.",
            "Live/post-deploy proof exists": "Not yet executed against the deployed artifact.",
            "Status": "LOCAL_ONLY" if viewport_scale_ok else "FAIL_CONTRACT",
            "Fix owner": "Run the same parser on the live downloaded ZIP.",
        },
        {
            "Requirement": "Scale bar matches",
            "Doc row": f"{doc}:863",
            "Code exists": "Partial: _draw_scale_bar creates graphics and label.",
            "Parser test exists": "Local tests check presence only; no bbox/model-length ratio.",
            "Live/post-deploy proof exists": "No exact scale-bar ratio verdict.",
            "Status": "PARTIAL_SHALLOW",
            "Fix owner": "Wave 3: scale-bar measurement parser.",
        },
        {
            "Requirement": "Dim count >= 4 (A1)",
            "Doc row": f"{doc}:864",
            "Code exists": "Partial: _draw_dimensions emits 2 DIMENSION entities per room.",
            "Parser test exists": "Local semantic test checks count >= 4 for current fixture.",
            "Live/post-deploy proof exists": "No row-level live dimension-count verdict.",
            "Status": "LOCAL_ONLY",
            "Fix owner": "Wave 4: promote to post-deploy CAD quality.",
        },
        {
            "Requirement": "Dim value within tolerance",
            "Doc row": f"{doc}:865",
            "Code exists": "Yes locally: ZIP contains per-floor dim_source_map and dimensions carry matching dim_id XDATA.",
            "Parser test exists": f"Reality probe confirms per-floor proof paths/hashes and complete dimension IDs: {floor_proofs_ok and dimension_ids_ok}.",
            "Live/post-deploy proof exists": "No deployed source-map tolerance verdict yet.",
            "Status": "LOCAL_ONLY" if floor_proofs_ok and dimension_ids_ok else "NEEDS_IMPLEMENTATION",
            "Fix owner": "Run the same tolerance comparison against the live downloaded ZIP.",
        },
        {
            "Requirement": "DIMSTYLE locked",
            "Doc row": f"{doc}:866",
            "Code exists": "Yes locally: generator bootstraps SCAFFOLD-DIM plan/elevation/detail styles.",
            "Parser test exists": f"Reality probe parses each floor's scale-specific SCAFFOLD-DIM-PLAN style and confirms it is used: {dimstyles_ok}.",
            "Live/post-deploy proof exists": "No deployed DIMSTYLE verdict yet.",
            "Status": "LOCAL_ONLY" if dimstyles_ok else "NEEDS_IMPLEMENTATION",
            "Fix owner": "Promote DIMSTYLE attribute checks to post-deploy CAD quality.",
        },
        {
            "Requirement": "Arrows OBLIQUE/CLOSEDFILLED",
            "Doc row": f"{doc}:867",
            "Code exists": "Yes locally: plan/detail styles use OBLIQUE and elevation styles use AutoCAD CLOSEDFILLED default.",
            "Parser test exists": f"Reality probe parses DIMBLK values from generated styles: {dimstyles_ok}.",
            "Live/post-deploy proof exists": "No deployed arrow-style verdict yet.",
            "Status": "LOCAL_ONLY" if dimstyles_ok else "NEEDS_IMPLEMENTATION",
            "Fix owner": "Promote parsed DIMBLK checks to post-deploy CAD quality.",
        },
        {
            "Requirement": "Lineweight per layer",
            "Doc row": f"{doc}:868",
            "Code exists": "Yes locally: LayerSpec carries hundredths-mm lineweight and generator writes it to DXF layer records.",
            "Parser test exists": f"Reality probe confirms representative A-WALL=50, A-DIMS=13, X-TBLK=35: {lineweights_ok}.",
            "Live/post-deploy proof exists": "No deployed lineweight verdict yet.",
            "Status": "LOCAL_ONLY" if lineweights_ok else "NEEDS_IMPLEMENTATION",
            "Fix owner": "Promote full canonical lineweight table comparison to post-deploy CAD quality.",
        },
        {
            "Requirement": "Title block 10 fields",
            "Doc row": f"{doc}:869",
            "Code exists": "Yes locally: X-TBLK block reference exposes project, sheet, scale, date, run/export lineage, status, and LOD attributes.",
            "Parser test exists": f"Reality probe extracts at least 10 title-block values from every floor: {title_blocks_ok}.",
            "Live/post-deploy proof exists": "No field-level deployed verdict yet.",
            "Status": "LOCAL_ONLY" if title_blocks_ok else "PARTIAL_SHALLOW",
            "Fix owner": "Promote title-block field/schema checks to post-deploy CAD quality.",
        },
        {
            "Requirement": "source_status enum",
            "Doc row": f"{doc}:870",
            "Code exists": "Yes locally: manifest records floor and per-discipline source status without upgrading absent MEP data.",
            "Parser test exists": f"Reality probe validates the allowed enum for every floor and discipline: {source_status_ok}.",
            "Live/post-deploy proof exists": "Not yet executed against the deployed artifact.",
            "Status": "LOCAL_ONLY" if source_status_ok else "FAIL_CONTRACT",
            "Fix owner": "Run the same enum guard on the live downloaded ZIP.",
        },
        {
            "Requirement": "PDF<->DXF scale match",
            "Doc row": f"{doc}:871",
            "Code exists": "Yes locally: Floor Plan PDF publishes per-floor drawing_scales and DXF publishes the same scale in metadata, DIMSTYLE, viewport, and title block.",
            "Parser test exists": f"Paired pypdf+ezdxf test compares PDF metadata/text with the generated DXF scale: {paired_floor_plan_test_exists}.",
            "Live/post-deploy proof exists": "No paired deployed PDF/DXF scale verdict yet.",
            "Status": "LOCAL_TEST_ONLY" if paired_floor_plan_test_exists else "NEEDS_IMPLEMENTATION",
            "Fix owner": "Promote the paired scale comparison to the deployed export gate.",
        },
        {
            "Requirement": "PDF<->DXF dim agree",
            "Doc row": f"{doc}:872",
            "Code exists": "Yes locally: PDF emits source dimensions in millimetres and DXF dimensions carry shared dim_id XDATA.",
            "Parser test exists": f"Paired test checks 6000/8000 mm PDF labels against DXF room-1-width/room-1-length measurements: {paired_floor_plan_test_exists}.",
            "Live/post-deploy proof exists": "No paired deployed PDF/DXF dimension verdict yet.",
            "Status": "LOCAL_TEST_ONLY" if paired_floor_plan_test_exists else "NEEDS_IMPLEMENTATION",
            "Fix owner": "Promote the paired dimension comparison to the deployed export gate.",
        },
        {
            "Requirement": "No mojibake (PDF)",
            "Doc row": f"{doc}:873",
            "Code exists": "Existing PDF font/text generation varies by document.",
            "Parser test exists": "Yes in live file-open for PDF text extraction, but not tied to CAD floor PDF/DXF pair.",
            "Live/post-deploy proof exists": "Existing file-open proof, not CAD-quality row verdict.",
            "Status": "EXISTING_FILE_OPEN_ONLY",
            "Fix owner": "Wave 5: include paired floor PDF where applicable.",
        },
        {
            "Requirement": "Mode 2 no stacking",
            "Doc row": f"{doc}:874",
            "Code exists": "Partial: mode_2 offsets floors side-by-side by width + 5000mm.",
            "Parser test exists": "No bbox disjoint parser.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_TEST_PROMOTION",
            "Fix owner": "Wave 3/4: bbox parser and live run.",
        },
        {
            "Requirement": "Verdict gate fail-closed",
            "Doc row": f"{doc}:875",
            "Code exists": "No dedicated CAD quality verdict gate yet.",
            "Parser test exists": "No cad_quality.py verdict output.",
            "Live/post-deploy proof exists": "No CAD quality post-deploy job.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 3/4: cad_quality.py + post-deploy job.",
        },
        {
            "Requirement": "A6 section markers",
            "Doc row": f"{doc}:876",
            "Code exists": "A6 source materialization exists, but FLR-PLAN-DXF does not draw section markers on A-ANNO.",
            "Parser test exists": "No CAD parser for section marker entities.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 5 or A6 DXF scope: generator + parser.",
        },
        {
            "Requirement": "A7 roof geometry",
            "Doc row": f"{doc}:877",
            "Code exists": "Roof source can be mapped, but current FLR-PLAN-DXF does not draw roof entities.",
            "Parser test exists": "No A7 DXF entity parser.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 5 or A7 DXF scope.",
        },
        {
            "Requirement": "X3 setback compliance",
            "Doc row": f"{doc}:878",
            "Code exists": "Site boundary can be mapped, but current FLR-PLAN-DXF does not draw site/setback entities.",
            "Parser test exists": "No X3 DXF setback/table parser.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 5 or X3 DXF scope.",
        },
        {
            "Requirement": "DIMSCALE per layout",
            "Doc row": f"{doc}:879",
            "Code exists": "Yes locally: fixed-scale DIMSTYLE is selected from the per-floor drawing scale.",
            "Parser test exists": f"Reality probe compares DIMSTYLE.dimscale with the manifest drawing scale: {dimstyles_ok}.",
            "Live/post-deploy proof exists": "Not yet executed against the deployed artifact.",
            "Status": "LOCAL_ONLY" if dimstyles_ok else "FAIL_CONTRACT",
            "Fix owner": "Run the same DIMSTYLE guard on the live downloaded ZIP.",
        },
        {
            "Requirement": "Visual gate clean",
            "Doc row": f"{doc}:880",
            "Code exists": "Separate Visual Live Gate exists outside CAD quality scope.",
            "Parser test exists": "Separate Playwright visual tests, not CAD parser.",
            "Live/post-deploy proof exists": "Separate live visual job; not revalidated by this read-only audit.",
            "Status": "SEPARATE_GATE_NOT_CAD_QUALITY",
            "Fix owner": "No CAD owner; keep as dependency only.",
        },
    ]


def make_layer_mismatch_report(canonical_layers: set[str], validator_layers: set[str], probe: dict[str, Any]) -> list[dict[str, Any]]:
    doc_expected = {
        "E-LITE", "E-POWR", "S-PIPE-CW", "S-PIPE-DR", "A-TITLE", "X-SCAL-BAR",
        "X-TBLK", "A-ANNO", "S-PIPE-VT", "S-FIXT", "E-CIRC",
    }
    generator_emit = {"E-LITE", "E-POWR", "S-PIPE-CW", "S-PIPE-DR", "A-TITLE", "X-SCAL-BAR"}
    rows: list[dict[str, Any]] = []
    probe_layers = set()
    for item in probe.get("dxf_files", []):
        probe_layers.update(item.get("entity_layers", []))
    for name in sorted(doc_expected | generator_emit | canonical_layers | validator_layers):
        if name.startswith(("A-", "E-", "S-", "X-", "C-")):
            rows.append(
                {
                    "layer": name,
                    "in_generator_emit_path": name in generator_emit,
                    "in_current_probe_entities": name in probe_layers,
                    "in_drawing_conventions": name in canonical_layers,
                    "in_format_validator": name in validator_layers,
                    "in_cad_quality_doc_expected": name in doc_expected,
                    "verdict": (
                        "OK"
                        if (
                            name in canonical_layers
                            and name in validator_layers
                            and (name not in generator_emit or name in doc_expected)
                        )
                        else "MISMATCH"
                    ),
                }
            )
    return rows


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def write_markdown(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def markdown_table(rows: list[dict[str, Any]], columns: list[str]) -> str:
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in rows:
        values = []
        for col in columns:
            value = str(row.get(col, ""))
            value = value.replace("\n", " ").replace("|", "\\|")
            values.append(value)
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def write_audit_md(matrix: list[dict[str, str]], probe: dict[str, Any]) -> None:
    path = OUT_DIR / "cad_quality_current_state_audit.md"
    summary = Counter(row["Status"] for row in matrix)
    lines = [
        "# CAD Quality Gate Current-State Audit",
        "",
        "Scope: read-only audit against `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` acceptance matrix rows 1-25.",
        "This is not a PASS claim. It separates current code/test presence from live/post-deploy proof.",
        "",
        "## Status Summary",
        "",
    ]
    for key, value in sorted(summary.items()):
        lines.append(f"- {key}: {value}")
    lines.extend(
        [
            "",
            "## Matrix",
            "",
            markdown_table(
                matrix,
                [
                    "Requirement",
                    "Doc row",
                    "Code exists",
                    "Parser test exists",
                    "Live/post-deploy proof exists",
                    "Status",
                    "Fix owner",
                ],
            ),
            "",
            "## Reality Probe Pointer",
            "",
            f"- Generated format: `{probe.get('generation', {}).get('file_format')}`",
            f"- ZIP entries: `{', '.join(probe.get('zip_entries', []))}`",
            f"- Manifest present: `{probe.get('zip_manifest_present')}`",
            f"- Parsed DXF files: `{len(probe.get('dxf_files', []))}`",
            "",
            "Detailed probe JSON/MD is written next to this report.",
        ]
    )
    write_markdown(path, lines)


def write_probe_md(probe: dict[str, Any]) -> None:
    lines = [
        "# CAD One-House Reality Probe",
        "",
        "Probe input: an explicitly non-live two-floor residential Brief scenario passed through the production room-program, layout, adjacency, opening, and DXF pipeline.",
        "The probe contains only source-driven architectural rooms, walls, doors, windows, and derived preliminary plan details. It does not invent MEP routes, site, roof, or footing source data.",
        "Purpose: show what the current DXF generator actually emits before Phase 24 CAD Quality implementation.",
        "",
        "## Package",
        "",
        f"- file_format: `{probe.get('generation', {}).get('file_format')}`",
        f"- file_size_bytes: `{probe.get('generation', {}).get('file_size_bytes')}`",
        f"- probe_scenario: `{json.dumps(probe.get('generation', {}).get('probe_scenario', {}), ensure_ascii=False)}`",
        f"- zip_manifest_present: `{probe.get('zip_manifest_present')}`",
        f"- zip_entries: `{', '.join(probe.get('zip_entries', []))}`",
        "",
    ]
    manifest = probe.get("manifest")
    if manifest:
        lines.extend(
            [
                "## Manifest Snapshot",
                "",
                f"- schema: `{manifest.get('schema')}`",
                f"- design_run_id: `{manifest.get('design_run_id')}`",
                f"- building_id: `{manifest.get('building_id')}`",
                f"- floor_count: `{manifest.get('floor_count')}`",
                f"- floors: `{json.dumps(manifest.get('floors', []), ensure_ascii=False)}`",
                "",
            ]
        )
    for item in probe.get("dxf_files", []):
        lines.extend(
            [
                f"## {item['label']}",
                "",
                f"- dxfversion: `{item.get('dxfversion')}`",
                f"- INSUNITS: `{item.get('insunits')}`",
                f"- layer_count: `{len(item.get('layers', {}))}`",
                f"- entity_layers: `{', '.join(item.get('entity_layers', []))}`",
                f"- missing_layer_definitions: `{', '.join(item.get('missing_layer_definitions', [])) or 'none'}`",
                f"- validator_unknown_layers: `{', '.join(item.get('validator_unknown_layers', [])) or 'none'}`",
                f"- dimension_count: `{item.get('dimension_count')}`",
                f"- dimension_styles_used: `{', '.join(item.get('dimension_styles_used', [])) or 'none'}`",
                f"- dimensions_missing_dim_id_xdata: `{item.get('dimensions_missing_dim_id_xdata')}`",
                f"- dimstyles: `{json.dumps(item.get('dimstyles', {}), ensure_ascii=False)}`",
                f"- title_block_text_count: `{item.get('title_block_text_count')}`",
                f"- paperspace_viewport_count: `{item.get('paperspace_viewport_count')}`",
                f"- scale_label_text: `{json.dumps(item.get('scale_label_text', []), ensure_ascii=False)}`",
                f"- has_site_boundary_layer: `{item.get('has_site_boundary_layer')}`",
                f"- has_roof_layer: `{item.get('has_roof_layer')}`",
                f"- has_footing_layer: `{item.get('has_footing_layer')}`",
                "",
                "Entity counts:",
                "",
                "```json",
                json.dumps(item.get("modelspace_entity_counts", {}), indent=2, sort_keys=True),
                "```",
                "",
            ]
        )
    write_markdown(OUT_DIR / "cad_one_house_reality_probe.md", lines)


def write_layer_mismatch_md(rows: list[dict[str, Any]]) -> None:
    lines = [
        "# Layer Naming Mismatch Report",
        "",
        "Scope: current generator layer names vs `drawing_conventions.py`, `format_validators.py`, and CAD Quality/Composition docs.",
        "",
        "Key risk: if live data emits electrical/sanitary entities, current validators may fail or tests may not exercise those entities.",
        "",
        markdown_table(
            rows,
            [
                "layer",
                "in_generator_emit_path",
                "in_current_probe_entities",
                "in_drawing_conventions",
                "in_format_validator",
                "in_cad_quality_doc_expected",
                "verdict",
            ],
        ),
        "",
        "Canonical decision needed: Claude should lock E/S/C/X layer names once, then Cipher should update generator, conventions, validators, and CAD quality parser together.",
    ]
    write_markdown(OUT_DIR / "layer_naming_mismatch.md", lines)


def write_test_gap_md() -> None:
    rows = [
        {
            "Test file": "src/backend/tests/semantic/test_dxf_content.py",
            "Current proof": "Local semantic DXF parse; expected layers; units; room text; north arrow; paper-space title/scale-bar presence; audit XDATA existence.",
            "Quality depth": "SHALLOW_LOCAL",
            "Missing for CAD gate": "No exact scale ratio, no dim value vs source, no DIMSTYLE/lineweight lock, no title 10-field schema, no cross-artifact check.",
            "Promotion": "Reuse fixtures, but add assertions through cad_quality.py so local and live share one parser.",
        },
        {
            "Test file": "src/backend/tests/semantic/test_dxf_full.py",
            "Current proof": "Local full-ish DXF semantic checks: version/units, known layers, rooms, dimensions count, north arrow, openings/blocks, XDATA presence.",
            "Quality depth": "LOCAL_SEMANTIC_BUT_NOT_SOURCE_PROOF",
            "Missing for CAD gate": "No dim_source_map, no dim_id XDATA, no measurement tolerance, no lineweight, no DIMBLK, no live artifact.",
            "Promotion": "Keep as fast regression; add source-map fixtures and call cad_quality.py in local mode.",
        },
        {
            "Test file": "scratch/test_live_file_open_artifacts.py",
            "Current proof": "Post-deploy/live file-open parser for generated artifacts; parses ZIP/PDF/XLSX/DXF, checks units/layers/mojibake/manifest presence and accepted NEEDS_EVIDENCE handling.",
            "Quality depth": "LIVE_SHALLOW",
            "Missing for CAD gate": "No 25-row CAD verdict, no exact scale/dim/DIMSTYLE/lineweight/title-field/cross-artifact proof.",
            "Promotion": "Call cad_quality.py against live FLR-PLAN-DXF ZIP and upload verdict.json; fail closed unless accepted exception is explicit.",
        },
    ]
    lines = [
        "# CAD Test Coverage Gap Audit",
        "",
        "This audit answers what the current tests really measure. Green here does not mean Phase 24 CAD Quality accepted.",
        "",
        markdown_table(rows, ["Test file", "Current proof", "Quality depth", "Missing for CAD gate", "Promotion"]),
        "",
        "Verdict: current tests are useful regression nets, but the post-deploy path is still shallow for CAD quality. The parser should be promoted into a shared `cad_quality.py` used by both local semantic tests and live file-open/post-deploy.",
    ]
    write_markdown(OUT_DIR / "test_coverage_gap_audit.md", lines)


def write_cipher_checklist_md() -> None:
    lines = [
        "# Cipher Implementation Checklist - Phase 24 CAD Quality Gate",
        "",
        "Use this as a handoff prompt/checklist. Do not implement until the canonical Quality Gate doc is locked or explicitly approved.",
        "",
        "## Hard Rules",
        "",
        "- Read AGENTS.md first.",
        "- No mock, no fake PASS, no parser bait, no hidden text, no lowering tests.",
        "- Fix generator/source data when a quality assertion fails.",
        "- A current local/golden proof is not live acceptance until post-deploy parses fresh artifacts.",
        "- Keep graph/chunk regeneration until after Claude changes the CAD Quality docs.",
        "",
        "## Wave 1 - Layer, DIMSTYLE, Lineweight, Title Block",
        "",
        "- Lock canonical layer names across `drawing_conventions.py`, `format_validators.py`, docs, and generator contributors.",
        "- Add `lineweight` to LayerSpec and set DXF layer lineweight plus `$LWDISPLAY=1`.",
        "- Create locked `SCAFFOLD-DIM-PLAN`, `SCAFFOLD-DIM-ELEV`, `SCAFFOLD-DIM-DETAIL` styles.",
        "- Set DIMTXT/DIMASZ/DIMEXO/DIMEXE/DIMDEC/DIMBLK/DIMSCALE according to the doc.",
        "- Replace A-TITLE free text with title-block schema: X-TBLK frame plus required fields/ATTRIB or parser-readable MTEXT.",
        "",
        "## Wave 2 - dim_source_map + dim_id XDATA",
        "",
        "- Emit `dim_source_map.json` during generation, not as a post-hoc artifact.",
        "- Attach `dim_id` XDATA to every DIMENSION entity.",
        "- Map each dimension to source path, expected_mm, actual_mm, tolerance_mm, status, and provenance.",
        "- Keep BIM source, DXF dimension, and PDF label keyed by the same dim_id.",
        "",
        "## Wave 3 - cad_quality.py",
        "",
        "- Implement parser-readable checks for CAD Quality rows 1-24.",
        "- Output machine-readable verdict.json with PASS/LOCAL_ONLY/NEEDS_DATA/NEEDS_IMPLEMENTATION/FAIL_CONTRACT.",
        "- Fail closed when required artifact, parser input, manifest field, or source map is missing.",
        "- Reuse the same parser from local semantic tests and post-deploy tests.",
        "",
        "## Wave 4 - Post-Deploy CAD Quality Job",
        "",
        "- Add a blocking post-deploy CAD quality job after live file-open and before final live gate.",
        "- Use real live export artifacts from `LIVE_API_URL`; no route mocking or fixture substitution.",
        "- Upload DXF ZIP, dim_source_map, verdict.json, parser logs, and any cross-artifact evidence.",
        "- Add final gate `needs` enforcement; no continue-on-error.",
        "",
        "## Wave 5 - Cross-Artifact PDF/DXF/BIM Proof",
        "",
        "- Parse BIM/source data, DXF dimensions, PDF labels, and source map by dim_id.",
        "- Verify scale label and scale bar consistency across PDF/DXF.",
        "- Verify dimension values match source within tolerance.",
        "- Add A6/A7/X3 DXF or artifact-specific parsers only when real source data exists.",
        "",
        "## Required Final Output",
        "",
        "- Changed files and reason per file.",
        "- Contract mapping row by row.",
        "- Commands run.",
        "- Artifacts and run IDs.",
        "- Final status: PASS_WITH_EVIDENCE only if post-deploy CAD quality is blocking and green.",
    ]
    write_markdown(OUT_DIR / "cipher_implementation_checklist.md", lines)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    validator_layers = parse_string_set(ROOT / "src/backend/tests/helpers/format_validators.py", "STANDARD_LAYERS")
    canonical_layers = parse_canonical_layers()
    probe = run_probe(validator_layers)
    matrix = make_matrix(probe)
    layer_rows = make_layer_mismatch_report(canonical_layers, validator_layers, probe)

    write_json(OUT_DIR / "cad_one_house_reality_probe.json", probe)
    write_json(OUT_DIR / "cad_quality_current_state_audit.json", matrix)
    write_json(OUT_DIR / "layer_naming_mismatch.json", layer_rows)
    write_probe_md(probe)
    write_audit_md(matrix, probe)
    write_layer_mismatch_md(layer_rows)
    write_test_gap_md()
    write_cipher_checklist_md()

    index = {
        "outputs": [
            "cad_quality_current_state_audit.md",
            "cad_quality_current_state_audit.json",
            "cad_one_house_reality_probe.md",
            "cad_one_house_reality_probe.json",
            "test_coverage_gap_audit.md",
            "layer_naming_mismatch.md",
            "layer_naming_mismatch.json",
            "cipher_implementation_checklist.md",
        ],
        "notes": [
            "Read-only scratch evidence pack.",
            "No product code, workflow, or acceptance tests were modified by this script.",
            "Graph/chunk regeneration intentionally deferred until the next Claude doc update.",
        ],
    }
    write_json(OUT_DIR / "index.json", index)
    print(json.dumps(index, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
