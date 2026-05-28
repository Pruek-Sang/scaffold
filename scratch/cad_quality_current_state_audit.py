"""Generate a read-only CAD Quality Gate current-state evidence pack.

This script does not modify product code or acceptance tests. It builds a
deterministic one-house DXF package with the current generator, parses it with
ezdxf, and writes audit reports under scratch/cad-quality-current-state/.
"""

from __future__ import annotations

import asyncio
import io
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_DNS, UUID, uuid5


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
    xdata_total = 0
    xdata_by_layer: Counter[str] = Counter()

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
        "scale_bar_related_entity_count": scale_bar_entities,
        "has_site_boundary_layer": any(layer.startswith("X-SITE") for layer in entity_layers),
        "has_roof_layer": any(layer.startswith("X-ROOF") or layer.startswith("A-ROOF") for layer in entity_layers),
        "has_footing_layer": any(layer.startswith("C-FOOT") for layer in entity_layers),
    }


def build_probe_input() -> Any:
    from app.services.generators.base import (
        DXFCompositionInput,
        DXFDeviceInput,
        DXFFloorInput,
        DXFFootingInput,
        DXFRouteInput,
        DXFRoofInput,
        DXFSiteBoundaryInput,
        GeneratorInput,
    )

    floors = [
        DXFFloorInput(
            floor_id=stable_uuid("floor-1"),
            floor_number=1,
            level_z_mm=0.0,
            footprint=[(0, 0), (7000, 0), (7000, 5000), (0, 5000)],
            rooms=[
                {
                    "id": str(stable_uuid("f1-living")),
                    "name": "Living",
                    "room_type": "living",
                    "x": 0.0,
                    "y": 0.0,
                    "width_m": 4.0,
                    "length_m": 5.0,
                    "area_m2": 20.0,
                },
                {
                    "id": str(stable_uuid("f1-bedroom")),
                    "name": "Bedroom",
                    "room_type": "bedroom",
                    "x": 4.0,
                    "y": 0.0,
                    "width_m": 3.0,
                    "length_m": 5.0,
                    "area_m2": 15.0,
                },
            ],
            wall_segments=[],
            openings=[
                {
                    "id": str(stable_uuid("f1-door")),
                    "opening_type": "DOOR",
                    "position_along_wall_mm": 1200.0,
                },
                {
                    "id": str(stable_uuid("f1-window")),
                    "opening_type": "WINDOW",
                    "position_along_wall_mm": 4200.0,
                },
            ],
        ),
        DXFFloorInput(
            floor_id=stable_uuid("floor-2"),
            floor_number=2,
            level_z_mm=3000.0,
            footprint=[(0, 0), (7000, 0), (7000, 5000), (0, 5000)],
            rooms=[
                {
                    "id": str(stable_uuid("f2-bedroom-1")),
                    "name": "Bedroom 2",
                    "room_type": "bedroom",
                    "x": 0.0,
                    "y": 0.0,
                    "width_m": 3.5,
                    "length_m": 5.0,
                    "area_m2": 17.5,
                },
                {
                    "id": str(stable_uuid("f2-bedroom-2")),
                    "name": "Bedroom 3",
                    "room_type": "bedroom",
                    "x": 3.5,
                    "y": 0.0,
                    "width_m": 3.5,
                    "length_m": 5.0,
                    "area_m2": 17.5,
                },
            ],
            wall_segments=[],
            openings=[
                {
                    "id": str(stable_uuid("f2-window")),
                    "opening_type": "WINDOW",
                    "position_along_wall_mm": 3000.0,
                }
            ],
        ),
    ]
    devices = [
        DXFDeviceInput(stable_uuid("f1-light"), "ceiling_light", "ceiling", 1800.0, 1800.0, label="L1", floor_number=1),
        DXFDeviceInput(stable_uuid("f1-power"), "power_receptacle", "wall", 5500.0, 600.0, label="P1", floor_number=1),
        DXFDeviceInput(stable_uuid("f2-light"), "ceiling_light", "ceiling", 2400.0, 1800.0, label="L2", floor_number=2),
    ]
    routes = [
        DXFRouteInput(
            route_id=stable_uuid("f1-cold-water"),
            route_type="cold_water",
            diameter_mm=20.0,
            slope_percent=None,
            vertices=[{"x_mm": 500.0, "y_mm": 4500.0}, {"x_mm": 6500.0, "y_mm": 4500.0}],
            floor_number=1,
        ),
        DXFRouteInput(
            route_id=stable_uuid("f1-drain"),
            route_type="drainage",
            diameter_mm=100.0,
            slope_percent=1.0,
            vertices=[{"x_mm": 1000.0, "y_mm": 4200.0}, {"x_mm": 6000.0, "y_mm": 4200.0}],
            floor_number=1,
        ),
    ]
    composition = DXFCompositionInput(
        building_id=stable_uuid("building-001"),
        profile="one_house_probe",
        floor_count=2,
        stair_shaft=None,
        riser_zones=[],
        source_status="verified",
        floors=floors,
        devices=devices,
        routes=routes,
        site_boundary=DXFSiteBoundaryInput(vertices=[(0, 0), (16000, 0), (16000, 12000), (0, 12000)]),
        roof=DXFRoofInput(planes=[{"id": str(stable_uuid("roof-main")), "slope_percent": 30.0}]),
        footings=DXFFootingInput(footings=[{"id": str(stable_uuid("footing-f1")), "x_mm": 0, "y_mm": 0}]),
    )
    return GeneratorInput(
        project_id=stable_uuid("project"),
        project_name="CAD Quality Probe House",
        project_code="CAD-PROBE",
        design_run_id=stable_uuid("design-run"),
        spec_version=1,
        export_id=stable_uuid("export"),
        rooms=[],
        calc_results={},
        spec_json={
            "floor_count": 2,
            "orientation": "north",
            "dxf_composition_mode": "mode_1",
            "lod_level": 200,
        },
        dxf_composition=composition,
    )


async def generate_probe_package() -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "src/backend"))
    from app.services.generators.dxf_generator import DXFGenerator

    result = await DXFGenerator().generate(build_probe_input())
    return {
        "document_code": result.document_code,
        "file_format": result.file_format,
        "file_size_bytes": result.file_size_bytes,
        "metadata": result.metadata,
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


def make_matrix() -> list[dict[str, str]]:
    doc = "src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md"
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
            "Code exists": "Partial: drawing_conventions.py has A/* and X-SCAL-BAR only; generator emits E-LITE/E-POWR/S-PIPE-CW/S-PIPE-DR without layer registration.",
            "Parser test exists": "Partial: validators check layer membership but currently use older E-LIGHT/E-POWER/S-PIPE names.",
            "Live/post-deploy proof exists": "Shallow: live file-open checks layers only for generated artifact; it may not exercise E/S entities.",
            "Status": "FAIL_CONTRACT_RISK",
            "Fix owner": "Wave 1: canonical layer table + validator/doc alignment.",
        },
        {
            "Requirement": "Audit XDATA per floor",
            "Doc row": f"{doc}:858",
            "Code exists": "Partial: add_anchor writes SCAFFOLD XDATA per floor; many entities have XDATA but dimensions do not carry dim_id.",
            "Parser test exists": "Local tests check XDATA existence, not per-floor completeness.",
            "Live/post-deploy proof exists": "No exact live row verdict.",
            "Status": "PARTIAL_LOCAL_ONLY",
            "Fix owner": "Wave 2: XDATA schema and parser completeness.",
        },
        {
            "Requirement": "Manifest lineage",
            "Doc row": f"{doc}:859",
            "Code exists": "Partial: mode_1 ZIP writes manifest.json with sha256 and floor list.",
            "Parser test exists": "Partial: live file-open checks manifest presence, not full lineage/hash contract.",
            "Live/post-deploy proof exists": "Shallow manifest presence only.",
            "Status": "PARTIAL_SHALLOW",
            "Fix owner": "Wave 3: cad_quality manifest checks.",
        },
        {
            "Requirement": "Building != Run id",
            "Doc row": f"{doc}:860",
            "Code exists": "No in export mapping: exports.py:378 sets building_id = design_run.id.",
            "Parser test exists": "No manifest comparison guard.",
            "Live/post-deploy proof exists": "No.",
            "Status": "FAIL_CONTRACT",
            "Fix owner": "Wave 2/3: export mapping must use real building row id; parser must compare.",
        },
        {
            "Requirement": "Floor 1..N contiguous",
            "Doc row": f"{doc}:861",
            "Code exists": "Partial: manifest records supplied floor numbers; generator does not enforce contiguous numbering.",
            "Parser test exists": "No exact manifest floors[] contiguous guard.",
            "Live/post-deploy proof exists": "No exact row verdict.",
            "Status": "NEEDS_TEST_PROMOTION",
            "Fix owner": "Wave 3: manifest verifier.",
        },
        {
            "Requirement": "Scale viewport == label",
            "Doc row": f"{doc}:862",
            "Code exists": "No real viewport scale proof; title/label says 1:50.",
            "Parser test exists": "No viewport ratio parser.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 3/4: cad_quality scale parser + generator viewport or explicit scale proof.",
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
            "Code exists": "No: no dim_source_map.json and dimensions have no dim_id XDATA.",
            "Parser test exists": "No.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 2: dim_source_map + dim_id XDATA.",
        },
        {
            "Requirement": "DIMSTYLE locked",
            "Doc row": f"{doc}:866",
            "Code exists": "No locked SCAFFOLD-DIM-* styles; dimensions use default style.",
            "Parser test exists": "No.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 1: DIMSTYLE bootstrap.",
        },
        {
            "Requirement": "Arrows OBLIQUE/CLOSEDFILLED",
            "Doc row": f"{doc}:867",
            "Code exists": "No DIMBLK lock.",
            "Parser test exists": "No.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 1: DIMSTYLE terminator lock.",
        },
        {
            "Requirement": "Lineweight per layer",
            "Doc row": f"{doc}:868",
            "Code exists": "No: LayerSpec has name/color/linetype/description only; _ensure_layers does not set lineweight.",
            "Parser test exists": "No.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 1: LayerSpec lineweight + parser.",
        },
        {
            "Requirement": "Title block 10 fields",
            "Doc row": f"{doc}:869",
            "Code exists": "Partial: A-TITLE frame and 6 text rows only; no X-TBLK, no 10 ATTRIB/MTEXT fields.",
            "Parser test exists": "Presence-only local tests.",
            "Live/post-deploy proof exists": "No field-level live verdict.",
            "Status": "PARTIAL_SHALLOW",
            "Fix owner": "Wave 1: title block schema.",
        },
        {
            "Requirement": "source_status enum",
            "Doc row": f"{doc}:870",
            "Code exists": "Partial: manifest floors include source_status; title block does not expose it and export mapping marks verified if any geometry exists.",
            "Parser test exists": "Partial metadata/source status checks exist outside CAD quality.",
            "Live/post-deploy proof exists": "No CAD row verdict.",
            "Status": "PARTIAL_RISK",
            "Fix owner": "Wave 3: per-discipline source status validation.",
        },
        {
            "Requirement": "PDF<->DXF scale match",
            "Doc row": f"{doc}:871",
            "Code exists": "No cross-artifact join.",
            "Parser test exists": "No pypdf+ezdxf scale comparison.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 5: cross-artifact verifier.",
        },
        {
            "Requirement": "PDF<->DXF dim agree",
            "Doc row": f"{doc}:872",
            "Code exists": "No dim_id shared key.",
            "Parser test exists": "No.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 5, after Wave 2.",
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
            "Code exists": "No layout DIMSCALE/annotative decision enforced.",
            "Parser test exists": "No.",
            "Live/post-deploy proof exists": "No.",
            "Status": "NEEDS_IMPLEMENTATION",
            "Fix owner": "Wave 1 plus Claude decision on fixed-scale vs annotative.",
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
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_probe_md(probe: dict[str, Any]) -> None:
    lines = [
        "# CAD One-House Reality Probe",
        "",
        "Probe input: deterministic two-floor one-house DXF composition with rooms, openings, electrical devices, sanitary routes, site boundary, roof, and footings.",
        "Purpose: show what the current DXF generator actually emits before Phase 24 CAD Quality implementation.",
        "",
        "## Package",
        "",
        f"- file_format: `{probe.get('generation', {}).get('file_format')}`",
        f"- file_size_bytes: `{probe.get('generation', {}).get('file_size_bytes')}`",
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
    (OUT_DIR / "cad_one_house_reality_probe.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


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
    (OUT_DIR / "layer_naming_mismatch.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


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
    (OUT_DIR / "test_coverage_gap_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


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
    (OUT_DIR / "cipher_implementation_checklist.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    validator_layers = parse_string_set(ROOT / "src/backend/tests/helpers/format_validators.py", "STANDARD_LAYERS")
    canonical_layers = parse_canonical_layers()
    probe = run_probe(validator_layers)
    matrix = make_matrix()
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
