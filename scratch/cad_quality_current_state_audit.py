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
from math import isclose, isfinite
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


def inspect_probe_package(content: bytes, generation: dict[str, Any], validator_layers: set[str]) -> dict[str, Any]:
    """Read actual generated bytes; never treat producer metadata as a verdict."""
    sys.path.insert(0, str(ROOT / "src/backend"))
    from app.services.generators.cad_font_readback import verify_cad_font_package
    from app.services.generators.cad_quality import verify_dxf_zip_quality
    from app.services.generators.cad_truth_gate import verify_cad_package_truth

    # Bind the delivered face before any independent geometry/text metrics.
    font = verify_cad_font_package(content)
    package: dict[str, Any] = {
        "generation": generation,
        "zip_manifest_present": False,
        "zip_entries": [],
        "manifest": None,
        "dxf_files": [],
        "errors": [],
    }
    composition = {}
    if generation["file_format"] == "zip":
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            package["zip_entries"] = sorted(zf.namelist())
            if "manifest.json" in zf.namelist():
                package["zip_manifest_present"] = True
                package["manifest"] = json.loads(zf.read("manifest.json").decode("utf-8"))
                model_path = (package["manifest"].get("drawing_set") or {}).get("proofs", {}).get("model")
                if model_path in zf.namelist():
                    composition = json.loads(zf.read(model_path))["composition"]
            for name in sorted(n for n in zf.namelist() if n.lower().endswith(".dxf")):
                package["dxf_files"].append(analyze_dxf_bytes(zf.read(name), name, validator_layers))
    else:
        package["dxf_files"].append(analyze_dxf_bytes(content, "FLR-PLAN-DXF.dxf", validator_layers))
    package["readback"] = {
        "scope": "LOCAL_DECLARED_PROBE_NOT_API_OR_CLOUD",
        "package_sha256": hashlib.sha256(content).hexdigest(),
        "manifest_sha256": hashlib.sha256(json.dumps(
            package["manifest"], sort_keys=True, separators=(",", ":")
        ).encode("utf-8")).hexdigest(),
        "dxf_sha256": {item["label"]: item["sha256"] for item in package["dxf_files"]},
        "font": font,
        "quality": verify_dxf_zip_quality(content),
        "truth": verify_cad_package_truth(content),
        "source_coverage": {
            **{key: len(composition.get(key) or []) for key in (
                "floors", "devices", "fixtures", "routes", "riser_zones", "section_lines")},
            **{key: bool(composition.get(key)) for key in ("roof", "site_boundary")},
        },
    }
    return package


def run_probe(validator_layers: set[str], *, package_path: Path | None = None) -> dict[str, Any]:
    generated = asyncio.run(generate_probe_package())
    content = generated.pop("content")
    if package_path is not None:
        package_path.parent.mkdir(parents=True, exist_ok=True)
        package_path.write_bytes(content)
    return inspect_probe_package(content, generated, validator_layers)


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
                if not isfinite(ratio) or not isclose(ratio, scale, rel_tol=1e-12, abs_tol=1e-9):
                    errors.append(f"SCALE_RATIO:{identity}: handle={view.get('handle')} expected={scale} observed={ratio}")
            if f"scale=1:{scale}" not in view.get("xdata", []):
                errors.append(f"SCALE_TAG:{identity}: handle={view.get('handle')} expected=1:{scale}")
        labels = [label for label in drawing.get("title_scales", [])
                  if label.get("layout") == layout and label.get("plottable") is True]
        if len(labels) != 1 or labels[0].get("value", "").strip() != f"1:{scale}":
            errors.append(f"SCALE_LABEL:{identity}: expected one plotted1:{scale}, observed={labels}")
    return errors


def _contract_row_refs() -> dict[int, str]:
    path = "src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md"
    rows = {}
    in_matrix = False
    for number, line in enumerate(read_text(ROOT / path).splitlines(), 1):
        if line.startswith("## "):
            in_matrix = line.startswith("## 12. Acceptance Matrix")
        match = re.match(r"\| (\d+) \|", line) if in_matrix else None
        if match:
            key = int(match[1])
            if key in rows:
                raise ValueError(f"CAD_AUDIT_CONTRACT_DUPLICATE_ROW:{key}")
            rows[key] = f"{path}:{number}"
    if set(rows) != set(range(1, 26)):
        raise ValueError(f"CAD_AUDIT_CONTRACT_ROW_SET:{sorted(rows)}")
    return rows


def _readback_binding_errors(probe: dict[str, Any]) -> list[str]:
    observed = probe.get("readback")
    if not observed:
        return []
    actual = {item["label"]: item["sha256"] for item in probe.get("dxf_files", [])}
    errors = []
    if actual != observed.get("dxf_sha256"):
        errors.append("READBACK_BINDING: parsed DXF identities differ from independently inspected bytes")
    manifest_hash = hashlib.sha256(
        json.dumps(probe.get("manifest"), sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    if manifest_hash != observed.get("manifest_sha256"):
        errors.append("READBACK_BINDING: manifest differs from independently inspected package")
    if observed.get("truth", {}).get("package_sha256") != observed.get("package_sha256"):
        errors.append("READBACK_BINDING: truth receipt does not identify the inspected package")
    return errors


def _quality_observation(probe: dict[str, Any], names: set[str]) -> tuple[str, str]:
    binding_errors = _readback_binding_errors(probe)
    if binding_errors:
        return "FAIL_CONTRACT", "; ".join(binding_errors)
    quality = probe.get("readback", {}).get("quality", {})
    checks = [item for item in [
        *quality.get("checks", []), *quality.get("cross_artifact", {}).get("checks", [])
    ] if item.get("check") in names]
    missing = names - {item["check"] for item in checks}
    if not checks or missing:
        return "NEEDS_TEST_PROMOTION", f"NOT_EXECUTED: independent checks missing={sorted(missing or names)}"
    failed = [item for item in checks if item.get("pass") is not True]
    status = "FAIL_CONTRACT" if failed else "LOCAL_ONLY"
    return status, f"Actual verify_dxf_zip_quality readback: checks={sorted(names)} count={len(checks)} failures={failed}"


def make_matrix(probe: dict[str, Any]) -> list[dict[str, str]]:
    refs = _contract_row_refs()
    drawings = probe.get("dxf_files", [])
    manifest = probe.get("manifest") or {}
    floors = manifest.get("floors", [])
    by_name = {item["label"]: item for item in drawings}
    floor_drawings = [by_name.get(floor.get("dxf_file")) for floor in floors]
    rows: list[dict[str, str]] = []

    def add(number: int, requirement: str, code: str, evidence: str,
            status: str, owner: str = "Verify the same checks on exact-revision deployed downloads.") -> None:
        rows.append({
            "Requirement": requirement, "Doc row": refs[number],
            "Code exists": code, "Parser test exists": evidence,
            "Live/post-deploy proof exists":
                "NOT_EXECUTED: current-source Cloud/native/UI evidence is not supplied by this local audit.",
            "Status": status, "Fix owner": owner,
        })

    def measured(number: int, requirement: str, code: str, checks: set[str]) -> None:
        status, evidence = _quality_observation(probe, checks)
        add(number, requirement, code, evidence, status)

    unit_errors = [f"{item['label']}: version={item.get('dxfversion')} INSUNITS={item.get('insunits')}"
                   for item in drawings if item.get("dxfversion") != "AC1024" or item.get("insunits") != 4]
    units_ok = bool(drawings) and not unit_errors
    add(1, "AC1024 / mm", "Yes: DXFGenerator emits version and units; actual DXFs are parsed.",
        f"Read {len(drawings)} DXFs; errors={unit_errors}", "LOCAL_ONLY" if units_ok else "FAIL_CONTRACT")
    measured(2, "Canonical layers", "Yes: drawing_conventions.py registry and cad_quality.py layer readers.",
             {"modelspace_canonical_layers"})
    xdata = {floor.get("dxf_file"): {
        "entities": (drawing or {}).get("xdata_entity_count"),
        "missing_dim_ids": (drawing or {}).get("dimensions_missing_dim_id_xdata"),
    } for floor, drawing in zip(floors, floor_drawings)}
    missing_ids = [name for name, item in xdata.items() if item["missing_dim_ids"]]
    add(3, "Audit XDATA per floor", "Yes: generator emits SCAFFOLD XDATA and dimension source IDs.",
        f"Actual per-floor inventory={xdata}; complete per-entity/export lineage is not checked by this summary.",
        "FAIL_CONTRACT" if missing_ids else "NEEDS_TEST_PROMOTION",
        "Promote full required entity/export XDATA coverage, not only dimension-ID presence.")

    lineage_ok = bool(floors) and all(str(manifest.get(key) or "").lower() not in {"", "none"}
        for key in ("project_id", "spec_id", "design_run_id", "export_id")) and all(
        by_name.get(floor.get("dxf_file"), {}).get("sha256") == floor.get("sha256") for floor in floors)
    add(4, "Manifest lineage", "Yes: manifest identity and per-floor byte hashes.",
        f"Actual floor-file hashes and project/spec/run/export nonempty={lineage_ok}; semantic proof joins are separate quality checks.",
        "LOCAL_ONLY" if lineage_ok else "FAIL_CONTRACT")
    building_ok = bool(manifest.get("building_id")) and manifest.get("building_id") != manifest.get("design_run_id")
    add(5, "Building != Run id", "Yes: exports.py maps building identity independently of the run.",
        f"Actual building={manifest.get('building_id')} run={manifest.get('design_run_id')}",
        "LOCAL_ONLY" if building_ok else "FAIL_CONTRACT")
    numbers = [floor.get("floor_number") for floor in floors]
    contiguous = bool(numbers) and all(type(value) is int for value in numbers) and numbers == list(range(1, len(numbers) + 1))
    declared_count_ok = type(manifest.get("floor_count")) is int and manifest["floor_count"] == len(numbers)
    add(6, "Floor 1..N contiguous", "Yes: manifest records floor order and count.",
        f"Actual floors={numbers}; declared_count={manifest.get('floor_count')}",
        "LOCAL_ONLY" if contiguous and declared_count_ok else "FAIL_CONTRACT")
    viewport_errors = [error for floor in floors
                       for error in _viewport_scale_errors(floor, by_name.get(floor.get("dxf_file")))]
    if not floors:
        viewport_errors.append("SCALE_MANIFEST: no floor sources")
    add(7, "Scale viewport == label", "Yes: each declared legacy layout owns an active model viewport and visible title scale.",
        f"Actual roles, finite physical ratio, source tag and plotted title scale; errors={viewport_errors}",
        "FAIL_CONTRACT" if viewport_errors else "LOCAL_ONLY")
    measured(8, "Scale bar matches", "Yes: scale-bar graphics and cad_quality.py physical bar reader.",
             {"paperspace_scale_bar"})

    dimension_counts = {floor.get("dxf_file"): (drawing or {}).get("dimension_count", 0)
                        for floor, drawing in zip(floors, floor_drawings)}
    dims_ok = bool(dimension_counts) and all(count >= 4 for count in dimension_counts.values())
    add(9, "Dim count >= 4 (A1)", "Yes: source-driven DXF DIMENSION entities.",
        f"Actual primary floor dimension counts={dimension_counts}",
        "LOCAL_ONLY" if dims_ok else "FAIL_CONTRACT")
    measured(10, "Dim value within tolerance", "Yes: cad_quality.py joins dim_source_map to actual DXF dimension measurements.",
             {"dxf_dim_agreement"})
    add(11, "DIMSTYLE locked", "Yes: drawing_conventions.py and generator fixed-scale style bootstrap.",
        "Actual style attributes are inventoried in probe DXFs; this audit does not compare every locked attribute/override.",
        "NEEDS_TEST_PROMOTION", "Compare all required DIMSTYLE attributes and effective entity overrides.")
    add(12, "Arrows OBLIQUE/CLOSEDFILLED", "Yes: generator emits named dimension styles and arrow blocks.",
        "DIMBLK values are inventoried; no complete per-dimension terminator/block/size comparison executed here.",
        "NEEDS_TEST_PROMOTION", "Inspect effective DIMBLK, DIMASZ and block identity per dimension.")
    measured(13, "Lineweight per layer", "Yes: drawing_conventions.py LayerSpec and cad_quality.py canonical table comparison.",
             {"canonical_layer_lineweight"})
    measured(14, "Title block 10 fields", "Yes: title-block emitter and cad_quality.py field-schema readback.",
             {"floor_title_block"})
    allowed = {"verified", "preliminary", "needs_data"}
    source_status_ok = bool(floors) and all(
        floor.get("source_status") in allowed and isinstance(floor.get("source_status_by_discipline"), dict)
        and bool(floor["source_status_by_discipline"])
        and all(status in allowed for status in floor["source_status_by_discipline"].values())
        for floor in floors)
    add(15, "source_status enum", "Yes: manifest floor/discipline source statuses.",
        f"Actual enum membership={source_status_ok}; enum validity never certifies missing source as verified.",
        "LOCAL_ONLY" if source_status_ok else "FAIL_CONTRACT")

    for number, requirement in ((16, "PDF<->DXF scale match"), (17, "PDF<->DXF dim agree"), (18, "No mojibake (PDF)")):
        add(number, requirement, "Yes: floor_plan_pdf_generator.py and cross_artifact_verifier.py support paired outputs.",
            "NOT_EXECUTED: no paired PDF was supplied to this local probe. A test function name is not execution evidence.",
            "NEEDS_DATA", "Supply the actual same-run floor-plan PDF; execute paired scale/dimension/glyph checks.")
    add(19, "Mode 2 no stacking", "Yes: dxf_generator.py supports combined-floor presentation.",
        "NOT_EXECUTED: this generated probe is mode_1, not a measured mode_2 disjoint-bounds run.",
        "NEEDS_TEST_PROMOTION", "Execute combined mode and measure every required floor bounding box.")

    readback = probe.get("readback", {})
    binding_errors = _readback_binding_errors(probe)
    quality = readback.get("quality", {})
    truth = readback.get("truth", {})
    executed = quality.get("verdict") in {"PASS", "FAIL", "NEEDS_EVIDENCE"} and truth.get("verdict") in {"PASS", "FAIL"}
    add(20, "Verdict gate fail-closed", "Yes: cad_quality.py::verify_dxf_zip_quality and cad_truth_gate.py::verify_cad_package_truth.",
        f"Actual independent quality={quality.get('verdict')} local={quality.get('local_verdict')} errors={quality.get('errors')}; "
        f"truth={truth.get('verdict')} errors={truth.get('errors')}; binding={binding_errors}. "
        "Reader rejection is local gate evidence, NOT package acceptance or deployed gate execution.",
        "FAIL_CONTRACT" if binding_errors else "LOCAL_ONLY" if executed else "NEEDS_TEST_PROMOTION")

    coverage = readback.get("source_coverage", {})
    for number, requirement, key, code in (
        (21, "A6 section markers", "section_lines", "dxf_generator.py section marker path and dxf_section_elevation_views.py::draw_section_views"),
        (22, "A7 roof geometry", "roof", "dxf_architectural_views.py::draw_roof_plan_view and roof/source truth readers"),
        (23, "X3 setback compliance", "site_boundary", "dxf_architectural_views.py::draw_site_plan_view and site geometry/source readers"),
    ):
        present = coverage.get(key)
        add(number, requirement, f"Yes: {code}.",
            f"Actual declared composition source {key}={present}; no complete row-specific compliance verdict is inferred from absent or merely present source.",
            "NEEDS_TEST_PROMOTION" if present else "NEEDS_DATA",
            f"Use actual {key} source and inspect every relevant emitted sheet/instance; never invent source to pass.")

    add(24, "DIMSCALE per layout", "Yes: fixed-scale styles and per-sheet viewport contracts.",
        "Primary style attributes are inventoried; this audit has not joined every effective dimension style to every auxiliary layout.",
        "NEEDS_TEST_PROMOTION", "Execute complete per-layout style/override association and physical text-size checks.")
    add(25, "Visual gate clean", "Yes: separate browser visual and native-rendered gates.",
        "NOT_EXECUTED: this CLI does not open a browser or native AutoCAD.",
        "SEPARATE_GATE_NOT_CAD_QUALITY", "Run actual deployed UI/native visual checks on the same export.")
    return rows


def audit_exit_code(probe: dict[str, Any], matrix: list[dict[str, str]]) -> int:
    readback = probe.get("readback", {})
    if (probe.get("errors") or _readback_binding_errors(probe)
            or any(row["Status"] == "FAIL_CONTRACT" for row in matrix)
            or readback.get("quality", {}).get("verdict") == "FAIL"
            or readback.get("truth", {}).get("verdict") == "FAIL"):
        return 1
    # Successful report writing is not acceptance of absent local/live proof.
    if not matrix or any(row["Status"] != "PASS_WITH_EVIDENCE" for row in matrix):
        return 2
    return 0


def make_layer_mismatch_report(canonical_layers: set[str], validator_layers: set[str], probe: dict[str, Any]) -> list[dict[str, Any]]:
    doc_expected = {
        "E-LITE", "E-POWR", "S-PIPE-CW", "S-PIPE-DR", "A-TITLE", "X-SCAL-BAR",
        "X-TBLK", "A-ANNO", "S-PIPE-VT", "S-FIXT", "E-CIRC",
    }
    rows: list[dict[str, Any]] = []
    probe_layers = set()
    for item in probe.get("dxf_files", []):
        probe_layers.update(item.get("entity_layers", []))
    for name in sorted(doc_expected | probe_layers | canonical_layers | validator_layers):
        if name.startswith(("A-", "E-", "S-", "X-", "C-")):
            rows.append(
                {
                    "layer": name,
                    "in_generator_emit_path": "NOT_SCANNED; actual emissions listed separately",
                    "in_current_probe_entities": name in probe_layers,
                    "in_drawing_conventions": name in canonical_layers,
                    "in_format_validator": name in validator_layers,
                    "in_cad_quality_doc_expected": name in doc_expected,
                    "verdict": (
                        "MISMATCH" if name in probe_layers and name not in canonical_layers
                        else "NOT_EVALUATED" if not validator_layers
                        else "MISMATCH" if name in probe_layers and name not in validator_layers
                        else "INVENTORY_ONLY"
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
        f"Package SHA-256: `{probe.get('readback', {}).get('package_sha256')}`.",
        f"Independent quality: `{probe.get('readback', {}).get('quality', {}).get('verdict')}`; "
        f"independent truth: `{probe.get('readback', {}).get('truth', {}).get('verdict')}`; "
        f"audit exit code: `{audit_exit_code(probe, matrix)}`.",
        f"Source coverage: `{json.dumps(probe.get('readback', {}).get('source_coverage', {}), sort_keys=True)}`.",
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
        "Purpose: inspect current generated bytes with independent font, CAD quality and source-truth readers. Local declared probe only, not Brief/API/native/Cloud acceptance.",
        "",
        "## Package",
        "",
        f"- file_format: `{probe.get('generation', {}).get('file_format')}`",
        f"- file_size_bytes: `{probe.get('generation', {}).get('file_size_bytes')}`",
        f"- package_sha256: `{probe.get('readback', {}).get('package_sha256')}`",
        f"- independent_quality: `{probe.get('readback', {}).get('quality', {}).get('verdict')}`",
        f"- independent_truth: `{probe.get('readback', {}).get('truth', {}).get('verdict')}`",
        f"- source_coverage: `{json.dumps(probe.get('readback', {}).get('source_coverage', {}), sort_keys=True)}`",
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
        "Inventory only: historical doc aliases and declarations do not prove general runtime emissions. Empty validator registries are NOT_EVALUATED, not PASS. This local probe has no MEP source.",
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
        "Use current drawing_conventions.py and independent quality checks as authority. No external reviewer or live proof is implied by this inventory.",
    ]
    write_markdown(OUT_DIR / "layer_naming_mismatch.md", lines)


def write_test_gap_md(matrix: list[dict[str, str]]) -> None:
    rows = [{"Requirement": item["Requirement"], "Executed observation": item["Parser test exists"],
             "Status": item["Status"], "Remaining proof": item["Fix owner"]} for item in matrix]
    write_markdown(OUT_DIR / "test_coverage_gap_audit.md", [
        "# CAD Executed Coverage And Remaining Proof",
        "",
        "This report describes this actual local probe, not a source-name scan of the test suite.",
        "Existing test files and implemented parsers are not proof that a required scenario was executed.",
        "No PDF, native or Cloud proof is inferred. See the retained package and independent readback JSON.",
        "",
        markdown_table(rows, ["Requirement", "Executed observation", "Status", "Remaining proof"]),
    ])


def write_cipher_checklist_md() -> None:
    write_markdown(OUT_DIR / "cipher_implementation_checklist.md", [
        "# Current CAD Evidence Closure Checklist",
        "",
        "- Read current AGENTS, Goal attachment, Phase28I plan and CAD_DOCUMENT_SKILL_ROUTING.",
        "- Preserve source/model numbers, equipment inventory, exact physical scale and approved layout rules.",
        "- Preserve RED evidence; no core mocks, suppressions, hidden geometry or weaker assertions.",
        "- Inspect current generated bytes with canonical font binding before text metrics.",
        "- Use the 25-row matrix's measured status and exact missing source/check owner.",
        "- Source absent is NEEDS_DATA, not missing implementation and never PASS.",
        "- Code/test presence, report generation and local parser success are not live acceptance.",
        "- Execute full relevant regression and exact-revision CI/native/Cloud user journeys.",
        "- Compare actual deployed Generate/Preview/Download with local geometry/numbers/scale/detail.",
        "- Bind Obsidian images to their actual export and source/code/font/template identity.",
        "- Human editing and independent business review remain user-DEFERRED, not PASS.",
        "- Use compact receipts and only critical failed-sheet evidence in Actions storage.",
        "- Refresh canonical CodeGraph/docs graph/agent RAG after final source and document changes.",
        "",
        "Exit codes: 1 observed contract failure; 2 incomplete/unproven acceptance; 0 only fully evidenced acceptance.",
        "This local CLI cannot supply the required live/native/browser evidence.",
    ])


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    validator_layers = parse_string_set(ROOT / "src/backend/tests/helpers/format_validators.py", "STANDARD_LAYERS")
    canonical_layers = parse_canonical_layers()
    probe = run_probe(validator_layers, package_path=OUT_DIR / "local-declared-probe.zip")
    matrix = make_matrix(probe)
    layer_rows = make_layer_mismatch_report(canonical_layers, validator_layers, probe)

    write_json(OUT_DIR / "cad_one_house_reality_probe.json", probe)
    write_json(OUT_DIR / "cad_quality_current_state_audit.json", matrix)
    write_json(OUT_DIR / "layer_naming_mismatch.json", layer_rows)
    write_probe_md(probe)
    write_audit_md(matrix, probe)
    write_layer_mismatch_md(layer_rows)
    write_test_gap_md(matrix)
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
            "local-declared-probe.zip",
        ],
        "scope": "LOCAL_DECLARED_PROBE_NOT_API_OR_CLOUD",
        "package_sha256": probe["readback"]["package_sha256"],
        "quality_verdict": probe["readback"]["quality"]["verdict"],
        "truth_verdict": probe["readback"]["truth"]["verdict"],
        "exit_code": audit_exit_code(probe, matrix),
        "notes": [
            "Read-only scratch evidence pack.",
            "No product code, workflow, or acceptance tests were modified by this script.",
            "No live/native/Cloud execution is performed or inferred by this local audit.",
        ],
    }
    write_json(OUT_DIR / "index.json", index)
    print(json.dumps(index, indent=2))
    return index["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
