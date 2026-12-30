"""CAD Quality oracle for DXF ZIP packages.

Batch B/C/D parser side of the five-column evidence gate:
contract -> generator output -> parser -> positive proof -> negative proof.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
import zipfile
from io import BytesIO, StringIO
from typing import Any, cast

from ezdxf.entities import Dimension

from app.services.generators.cad_archive_integrity import (
    LEGACY_MANIFEST_SCHEMA, MANIFEST_SCHEMA, archive_path_errors, check_archive_inventory,
)
from app.services.generators.cad_font_readback import (
    CadFontReadbackError,
    cad_font_profile_required,
    verify_cad_font_package,
)
from app.services.generators.cad_label_width import scale_bar_ticks_aligned
from app.services.generators.cad_package_contract import paper_source_status_label
from app.services.generators.cross_artifact_verifier import cross_artifact_verify
from app.services.generators.drawing_sheet_scorecard import (
    build_auxiliary_sheet_scorecards,
)
from app.services.generators.electrical_model_proof import (
    check_electrical_topology_proof as _check_electrical_topology_proof,
    check_panel_schedule_proof,
    check_rendered_panel_source,
)
from app.services.generators.drawing_set_model import (
    STRUCTURAL_V2_SOURCE_COLLECTIONS,
    DrawingSetModelError,
    drawing_set_semantic_hash,
)
from app.services.generators.stair_plan_proof import check_stair_plan_ink
from app.services.generators.drawing_conventions import (
    CANONICAL_LAYER_BY_NAME,
    LEGACY_LAYER_NAMES,
    SCALE_BAR_MODEL_LENGTH_M,
    SCALE_BAR_SEGMENTS,
    floor_plan_drawing_title,
    floor_plan_sheet_number,
)
from app.services.generators.electrical_symbol_registry import (
    DXF_SYMBOL_UNIT_MM,
    device_inward_normal,
    get_electrical_symbol,
)

APPID_SCAFFOLD = "SCAFFOLD"
SOURCE_STATUS_VALUES = {"verified", "preliminary", "needs_data"}


def _extract_dim_id_from_xdata(entity: Any) -> str | None:
    try:
        xdata = entity.get_xdata(APPID_SCAFFOLD)
    except Exception:
        return None

    for tag in xdata:
        value = getattr(tag, "value", None)
        if isinstance(value, str) and value.startswith("dim_id="):
            return value.split("=", 1)[1]
    return None


def _extract_xdata_value(entity: Any, key: str) -> str | None:
    try:
        xdata = entity.get_xdata(APPID_SCAFFOLD)
    except Exception:
        return None
    prefix = f"{key}="
    for tag in xdata:
        value = getattr(tag, "value", None)
        if isinstance(value, str) and value.startswith(prefix):
            return value.split("=", 1)[1]
    return None


def _near(left: float, right: float, tolerance: float = 0.01) -> bool:
    return abs(left - right) <= tolerance


def _point_near(
    left: tuple[float, float],
    right: tuple[float, float],
    tolerance: float = 0.01,
) -> bool:
    return _near(left[0], right[0], tolerance) and _near(
        left[1], right[1], tolerance
    )


def _electrical_symbol_geometry_errors(
    document: Any,
    semantic_type: str,
) -> list[str]:
    """Compare delivered block primitives with the renderer-neutral registry."""

    definition = get_electrical_symbol(semantic_type)
    try:
        block = document.blocks.get(definition.dxf_block_name)
    except Exception:
        return [f"block {definition.dxf_block_name} is missing"]
    # Attribute definitions carry device data and draw nothing, so only the ink is compared.
    entities = [entity for entity in block if entity.dxftype() != "ATTDEF"]
    if len(entities) != len(definition.primitives):
        return [
            f"block {definition.dxf_block_name} primitive count "
            f"{len(entities)} != {len(definition.primitives)}"
        ]

    errors: list[str] = []
    for index, (entity, primitive) in enumerate(
        zip(entities, definition.primitives, strict=True)
    ):
        expected_type = {
            "line": "LINE",
            "circle": "CIRCLE",
            "rect": "LWPOLYLINE",
        }[primitive.kind]
        if entity.dxftype() != expected_type:
            errors.append(
                f"block {definition.dxf_block_name} primitive {index} "
                f"type {entity.dxftype()} != {expected_type}"
            )
            continue
        if primitive.kind == "line":
            expected_start, expected_end = primitive.points
            actual_start = (float(entity.dxf.start.x), float(entity.dxf.start.y))
            actual_end = (float(entity.dxf.end.x), float(entity.dxf.end.y))
            scaled_start = (
                expected_start[0] * DXF_SYMBOL_UNIT_MM,
                expected_start[1] * DXF_SYMBOL_UNIT_MM,
            )
            scaled_end = (
                expected_end[0] * DXF_SYMBOL_UNIT_MM,
                expected_end[1] * DXF_SYMBOL_UNIT_MM,
            )
            if not _point_near(actual_start, scaled_start) or not _point_near(
                actual_end, scaled_end
            ):
                errors.append(
                    f"block {definition.dxf_block_name} primitive {index} line geometry differs"
                )
        elif primitive.kind == "circle":
            center = (float(entity.dxf.center.x), float(entity.dxf.center.y))
            radius = float(entity.dxf.radius)
            if not _point_near(center, (0.0, 0.0)) or not _near(
                radius, primitive.radius * DXF_SYMBOL_UNIT_MM
            ):
                errors.append(
                    f"block {definition.dxf_block_name} primitive {index} circle geometry differs"
                )
        else:
            points = [(float(row[0]), float(row[1])) for row in entity.get_points("xy")]
            half_width = primitive.width * DXF_SYMBOL_UNIT_MM / 2.0
            half_height = primitive.height * DXF_SYMBOL_UNIT_MM / 2.0
            expected_points = [
                (-half_width, -half_height),
                (half_width, -half_height),
                (half_width, half_height),
                (-half_width, half_height),
            ]
            if not bool(entity.closed) or len(points) != len(expected_points) or any(
                not _point_near(actual, expected)
                for actual, expected in zip(points, expected_points, strict=True)
            ):
                errors.append(
                    f"block {definition.dxf_block_name} primitive {index} rectangle geometry differs"
                )
    return errors


def _electrical_insert_port(
    insert: Any,
    semantic_type: str,
    port_name: str,
) -> tuple[float, float] | None:
    definition = get_electrical_symbol(semantic_type)
    port = next((item for item in definition.ports if item.name == port_name), None)
    if port is None:
        return None
    if not (
        _near(float(insert.dxf.get("rotation", 0.0)), 0.0)
        and float(insert.dxf.get("xscale", 1.0)) > 0.0
        and _near(float(insert.dxf.get("xscale", 1.0)),
                  float(insert.dxf.get("yscale", 1.0)))
    ):
        return None
    point = insert.matrix44().transform(
        (port.x * DXF_SYMBOL_UNIT_MM, port.y * DXF_SYMBOL_UNIT_MM, 0.0)
    )
    return float(point.x), float(point.y)


def _check_electrical_sld_bytes(
    document: Any,
    floor_number: int,
    topology: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Verify symbols and connected ports from actual E-SLD DXF entities."""

    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    expected_hash = str(topology.get("model_hash") or "")
    expected_devices = {
        str(row.get("device_id") or ""): row
        for row in topology.get("devices", [])
        if isinstance(row, dict) and str(row.get("device_id") or "")
    }
    expected_connections = {
        str(row.get("connection_id") or ""): row
        for row in topology.get("connections", [])
        if isinstance(row, dict) and str(row.get("connection_id") or "")
    }
    inserts = [
        entity
        for entity in document.modelspace()
        if entity.dxftype() == "INSERT"
        and _extract_xdata_value(entity, "sheet_layout") == "E-SLD"
        and _extract_xdata_value(entity, "topology_device_id")
    ]
    actual_devices: dict[str, Any] = {}
    duplicate_devices: set[str] = set()
    for insert in inserts:
        device_id = str(_extract_xdata_value(insert, "topology_device_id") or "")
        if device_id in actual_devices:
            duplicate_devices.add(device_id)
        actual_devices[device_id] = insert

    exact_device_ids = (
        set(actual_devices) == set(expected_devices) and not duplicate_devices
    )
    checks.append(
        {
            "check": "electrical_sld_exact_device_ids",
            "floor": floor_number,
            "expected": sorted(expected_devices),
            "actual": sorted(actual_devices),
            "duplicates": sorted(duplicate_devices),
            "pass": exact_device_ids,
        }
    )
    if not exact_device_ids:
        errors.append(
            f"Floor {floor_number}: E-SLD device IDs differ from topology proof"
        )

    geometry_errors: list[str] = []
    for device_id in sorted(set(expected_devices) & set(actual_devices)):
        expected = expected_devices[device_id]
        insert = actual_devices[device_id]
        semantic_type = str(expected.get("semantic_type") or "")
        definition = get_electrical_symbol(semantic_type)
        actual_semantic = str(
            _extract_xdata_value(insert, "semantic_type") or ""
        )
        actual_ports = str(_extract_xdata_value(insert, "port_names") or "")
        expected_ports = ",".join(port.name for port in definition.ports)
        if actual_semantic != semantic_type:
            geometry_errors.append(f"{device_id}: semantic type differs")
        if str(insert.dxf.name) != definition.dxf_block_name:
            geometry_errors.append(f"{device_id}: block name differs")
        if actual_ports != expected_ports:
            geometry_errors.append(f"{device_id}: port list differs")
        if _extract_xdata_value(insert, "source_model_hash") != expected_hash:
            geometry_errors.append(f"{device_id}: source model hash differs")
        geometry_errors.extend(
            f"{device_id}: {message}"
            for message in _electrical_symbol_geometry_errors(
                document,
                semantic_type,
            )
        )
    checks.append(
        {
            "check": "electrical_sld_symbol_geometry_and_ports",
            "floor": floor_number,
            "errors": geometry_errors,
            "pass": not geometry_errors,
        }
    )
    if geometry_errors:
        errors.append(
            f"Floor {floor_number}: E-SLD symbol geometry/port failures: {geometry_errors}"
        )

    connection_entities = [
        entity
        for entity in document.modelspace()
        if entity.dxftype() == "LWPOLYLINE"
        and _extract_xdata_value(entity, "sheet_layout") == "E-SLD"
        and _extract_xdata_value(entity, "connection_id")
    ]
    actual_connections: dict[str, Any] = {}
    duplicate_connections: set[str] = set()
    for entity in connection_entities:
        connection_id = str(_extract_xdata_value(entity, "connection_id") or "")
        if connection_id in actual_connections:
            duplicate_connections.add(connection_id)
        actual_connections[connection_id] = entity

    connection_errors: list[str] = []
    if set(actual_connections) != set(expected_connections) or duplicate_connections:
        connection_errors.append("connection IDs differ from topology proof")
    for connection_id in sorted(set(expected_connections) & set(actual_connections)):
        expected = expected_connections[connection_id]
        entity = actual_connections[connection_id]
        from_device_id = str(expected.get("from_device_id") or "")
        to_device_id = str(expected.get("to_device_id") or "")
        from_port = str(expected.get("from_port") or "")
        to_port = str(expected.get("to_port") or "")
        line_style = str(expected.get("line_style") or "solid")
        exact_fields = {
            "from_device_id": from_device_id,
            "from_port": from_port,
            "to_device_id": to_device_id,
            "to_port": to_port,
            "line_style": line_style,
        }
        if any(
            _extract_xdata_value(entity, key) != value
            for key, value in exact_fields.items()
        ):
            connection_errors.append(f"{connection_id}: endpoint metadata differs")
            continue
        if _extract_xdata_value(entity, "source_model_hash") != expected_hash:
            connection_errors.append(f"{connection_id}: source model hash differs")
        source_insert = actual_devices.get(from_device_id)
        target_insert = actual_devices.get(to_device_id)
        if source_insert is None or target_insert is None:
            connection_errors.append(f"{connection_id}: endpoint device missing")
            continue
        source_type = str(expected_devices[from_device_id].get("semantic_type") or "")
        target_type = str(expected_devices[to_device_id].get("semantic_type") or "")
        expected_start = _electrical_insert_port(
            source_insert,
            source_type,
            from_port,
        )
        expected_end = _electrical_insert_port(target_insert, target_type, to_port)
        points = [(float(row[0]), float(row[1])) for row in entity.get_points("xy")]
        if (
            expected_start is None
            or expected_end is None
            or len(points) < 2
            or not _point_near(points[0], expected_start)
            or not _point_near(points[-1], expected_end)
        ):
            connection_errors.append(
                f"{connection_id}: polyline endpoints do not terminate at registry ports"
            )
        actual_linetype = str(entity.dxf.get("linetype", "BYLAYER")).upper()
        if line_style == "dashed" and actual_linetype != "DASHED":
            connection_errors.append(f"{connection_id}: dashed style not rendered")

    checks.append(
        {
            "check": "electrical_sld_exact_connections_and_ports",
            "floor": floor_number,
            "expected": len(expected_connections),
            "actual": len(actual_connections),
            "duplicates": sorted(duplicate_connections),
            "errors": connection_errors,
            "pass": not connection_errors,
        }
    )
    if connection_errors:
        errors.append(
            f"Floor {floor_number}: E-SLD connection failures: {connection_errors}"
        )
    return checks, errors


def _dimension_graphics_errors(
    document: Any, label: str, *, scales: dict[str, float] | None = None, default_scale: float | None = None,
) -> list[str]:
    """Read cached numerical ink independently of DIMENSION definition points."""
    errors: list[str] = []
    for dimension in document.modelspace().query("DIMENSION"):
        identity = _extract_dim_id_from_xdata(dimension) or dimension.dxf.handle
        context = f"CAD_DIMENSION_GRAPHICS: {label}/{identity}"
        if dimension.has_xdata(APPID_SCAFFOLD):
            lengths = [len(str(tag.value).encode("utf-8")) for tag in dimension.get_xdata(APPID_SCAFFOLD)
                       if tag.code == 1000]
            if lengths and max(lengths) > 255:
                errors.append(f"{context}: XDATA string exceeds 255 bytes ({max(lengths)} bytes)")
        try:
            style = dimension.get_dim_style()
            settings = style.dxf.all_existing_dxf_attribs()
            settings.update(dimension.get_acad_dstyle(style))
            text_style = settings.get("dimtxsty")
            if not text_style or text_style not in document.styles:
                errors.append(f"{context}: unresolved numerical text style")
            block = document.blocks.get(dimension.dxf.get("geometry", ""))
            if block is None:
                errors.append(f"{context}: missing cached geometry block")
                continue
            texts = [part for part in block if part.dxftype() in {"TEXT", "MTEXT"}]
            if len(texts) != 1:
                errors.append(f"{context}: expected one numerical label, found {len(texts)}")
                continue
            part = texts[0]
            text = part.plain_text().strip()
            sheet = (_extract_xdata_value(dimension, "cad_sheet_id")
                     or _extract_xdata_value(dimension, "sheet_layout") or "")
            scale = default_scale
            if sheet:
                if sheet not in document.layouts or sheet == "Model":
                    raise ValueError(f"unresolved dimension owner layout {sheet}")
                viewports = [v for v in document.layout(sheet).query("VIEWPORT")
                             if int(v.dxf.id) > 1 and int(v.dxf.status) > 0]
                if len(viewports) != 1:
                    raise ValueError(f"{sheet}: expected one active owning viewport, found {len(viewports)}")
                viewport = viewports[0]
                paper_height, view_height = float(viewport.dxf.height), float(viewport.dxf.view_height)
                if not all(math.isfinite(v) and v > 0 for v in (paper_height, view_height)):
                    raise ValueError(f"{sheet}: nonpositive/nonfinite viewport ratio")
                scale = view_height / paper_height
                declared = (scales or {}).get(sheet)
                if declared is not None and not math.isclose(scale, declared, abs_tol=1e-6):
                    errors.append(f"{context}: {sheet} declared scale differs from actual viewport 1:{scale:g}")
                for viewport in viewports:
                    if (int(viewport.dxf.id) > 1 and int(viewport.dxf.status) > 0
                            and dimension.dxf.layer.casefold() in {name.casefold() for name in viewport.frozen_layers}):
                        errors.append(f"{context}: dimension layer frozen in {sheet}")
            if scale is not None:
                height = float(part.dxf.get("char_height" if part.dxftype() == "MTEXT" else "height", 0))
                if not math.isfinite(height) or height / scale < 2.5 - 1e-6:
                    errors.append(f"{context}: numerical text below 2.5 paper mm at 1:{scale:g}")
                if not math.isclose(float(settings.get("dimscale", 1)), scale, abs_tol=1e-6):
                    errors.append(f"{context}: DIMSTYLE scale differs from viewport 1:{scale:g}")
            number = re.fullmatch(r"[-+]?\d+(?:\.\d+)?", text)
            # Current plan dimensions use decimal millimetres, not manual overrides.
            if (dimension.dimtype not in {0, 1} or settings.get("dimlunit", 2) != 2
                    or settings.get("dimpost", "") or dimension.dxf.get("text", "<>") not in {"", "<>"}):
                errors.append(f"{context}: unproven dimension format/override")
                continue
            expected = float(dimension.get_measurement()) * float(settings.get("dimlfac", 1))
            increment = float(settings.get("dimrnd", 0))
            if increment > 0:
                expected = round(expected / increment) * increment
            decimals = int(settings.get("dimdec", 2))
            if (not math.isfinite(expected) or number is None
                    or abs(float(text) - expected) > 0.5 * 10.0 ** -decimals + 1e-6):
                errors.append(f"{context}: cached label {text!r} differs from measured {expected:g} mm")
            for ink in (dimension, part):
                layer_name = ink.dxf.layer
                if layer_name == "0":
                    layer_name = dimension.dxf.layer
                layer = document.layers.get(layer_name)
                if (ink.dxf.get("invisible", 0) or layer.is_off() or layer.is_frozen()
                        or not layer.dxf.plot or ink.dxf.get("true_color") == 0xFFFFFF):
                    errors.append(f"{context}: hidden numerical ink on {layer_name}")
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            errors.append(f"{context}: unable to verify numerical ink: {exc}")
    return errors


def _read_dxf_dimension_measurements(
    dxf_bytes: bytes,
    floor_label: Any,
    *,
    source_layouts: set[str] | None = None,
) -> tuple[dict[str, float], list[str]]:
    try:
        import ezdxf
    except ImportError:
        return {}, ["ezdxf is required to parse DXF DIMENSION entities"]

    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
        tmp.write(dxf_bytes)
        tmp_path = tmp.name

    try:
        doc = ezdxf.readfile(tmp_path)
    except Exception as exc:
        return {}, [f"Floor {floor_label}: DXF parse failed: {exc}"]
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    errors: list[str] = []
    measurements: dict[str, float] = {}
    for index, entity in enumerate(doc.modelspace().query("DIMENSION"), start=1):
        owner = _extract_xdata_value(entity, "sheet_layout") or "Layout1"
        if owner not in doc.layouts:
            errors.append(f"Floor {floor_label}: DIMENSION #{index} unresolved source layout {owner}")
        if source_layouts is not None and owner not in source_layouts:
            continue
        dim_id = _extract_dim_id_from_xdata(entity)
        if not dim_id:
            errors.append(f"Floor {floor_label}: DIMENSION #{index} missing SCAFFOLD dim_id XDATA")
            continue
        try:
            measurement = entity.get_measurement()
        except Exception as exc:
            errors.append(f"Floor {floor_label}: DIMENSION {dim_id} measurement failed: {exc}")
            continue
        if measurement is None:
            errors.append(f"Floor {floor_label}: DIMENSION {dim_id} has no measurement")
            continue
        if dim_id in measurements:
            errors.append(f"Floor {floor_label}: duplicate DIMENSION dim_id {dim_id}")
        measurements[dim_id] = float(measurement)
    return measurements, errors


def _floor_power_errors(
    entities: list[Any],
    devices: list[dict[str, Any]],
    floor_number: int,
    manifest: dict[str, Any],
) -> list[dict[str, str | None]]:
    """Validate placement markers against the frozen drawing and loads against circuit data."""
    problems: list[dict[str, str | None]] = []
    rows = {
        str(d["id"]): d for d in devices
        if d.get("id") and d.get("floor_number") in (floor_number, None)
    }
    drawing = manifest.get("drawing_set") or {}
    digest = drawing.get("model_hash") if isinstance(drawing, dict) else None
    audit = manifest.get("audit_tag")
    value = _extract_xdata_value
    panels = {k for k, d in rows.items() if d.get("device_type") == "distribution_panel"}
    expected = {(k, role) for k in panels for role in ("INSERT", "TEXT", "LINE")}
    for key_id, device in rows.items():
        wall_props = device.get("properties")
        if (device.get("device_type") in ("receptacle", "outlet", "air_conditioner", "ventilation_fan")
                and not device.get("topology_device_id") and isinstance(wall_props, dict)
                and wall_props.get("render_scope") != "electrical_sld"
                and device_inward_normal(wall_props) is not None):
            expected.add((key_id, "LINE"))
    seen: set[tuple[str, str]] = set()
    symbols: dict[str, list[Any]] = {}
    for entity in entities:
        if entity.dxftype() == "INSERT":
            ident = value(entity, "device_id") or ""
            symbols.setdefault(ident, []).append(entity)
            if ident and value(entity, "host_wall_segment_id") and value(entity, "wall_inward_normal_xy"):
                expected.add((ident, "LINE"))

    for entity in entities:
        kind = entity.dxftype()
        ident = value(entity, "device_id") or ""
        try:
            tags = [tag.value for tag in entity.get_xdata(APPID_SCAFFOLD)]
        except Exception:
            tags = []
        marker = "EQUIPMENT_WALL_SIDE" in tags
        is_panel = (ident in panels or value(entity, "type") == "distribution_panel"
                    or value(entity, "semantic_type") == "panel_bus")
        if not marker and not is_panel:
            semantic = {key: value(entity, key) for key in (
                "circuit_id", "phase", "breaker_a", "wire_size_mm2", "conductor_count",
                "ground_wire_mm2", "load_va", "source_status", "source_table",
                "source_id", "source_model_hash",
            )}
            if not all(semantic.values()):
                problems.append({"handle": str(entity.dxf.get("handle", "")), **semantic})
            continue

        if marker:
            ident = value(entity, "linked_device_id") or ""
        row = rows.get(ident, {})
        wall = value(entity, "host_wall_segment_id")
        props = row.get("properties") or {}
        key = (ident, kind)
        valid = bool(
            ident and wall and wall == row.get("host_wall_segment_id")
            and isinstance(props, dict) and wall == props.get("host_wall_segment_id")
            and audit and audit in tags and key in expected and key not in seen
            and entity.dxf.layer == "E-POWER"
        )
        seen.add(key)
        try:
            x, y = float(row["x_mm"]), float(row["y_mm"])
            normal = device_inward_normal(props)
            if normal is None:
                raise ValueError("Missing wall normal")
            nx, ny = normal
            if marker:
                peers = symbols.get(ident, [])
                valid = bool(
                    valid and kind == "LINE" and not is_panel and len(peers) == 1
                    and value(peers[0], "host_wall_segment_id") == wall
                    and value(peers[0], "wall_inward_normal_xy") == f"{nx:g},{ny:g}"
                    and _near(math.cos(math.radians(peers[0].dxf.rotation + 90)), nx, 1e-5)
                    and _near(math.sin(math.radians(peers[0].dxf.rotation + 90)), ny, 1e-5)
                    and _near(peers[0].dxf.insert.x, x) and _near(peers[0].dxf.insert.y, y)
                    and _near(entity.dxf.start.x, x - 188 * nx) and _near(entity.dxf.start.y, y - 188 * ny)
                    and _near(entity.dxf.end.x, x - 88 * nx) and _near(entity.dxf.end.y, y - 88 * ny)
                )
            else:
                ref = row.get("source_ref") or {}
                delta = 100 if kind == "TEXT" else 0
                valid = bool(
                    valid and ident in panels and kind in {"INSERT", "TEXT"}
                    and "DEVICE" in tags and value(entity, "type") == "distribution_panel"
                    and value(entity, "semantic_type") == "panel_bus"
                    and value(entity, "wall_inward_normal_xy") == f"{nx:g},{ny:g}"
                    and (kind != "INSERT" or entity.dxf.name == get_electrical_symbol("panel_bus").dxf_block_name)
                    and value(entity, "source_table") == ref.get("source_table") == "bim.electrical_device_placements"
                    and value(entity, "source_id") == ref.get("source_id") == ident
                    and value(entity, "source_status") == row.get("source_status")
                    and not value(entity, "circuit_id")
                    and value(entity, "source_model_kind") == "scaffold.drawing_set_model/1"
                    and isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)
                    and value(entity, "source_model_hash") == digest
                    and _near(entity.dxf.insert.x, x + delta) and _near(entity.dxf.insert.y, y + delta)
                    and (kind != "TEXT" or entity.dxf.text == row.get("label"))
                )
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            valid = False
        if not valid:
            problems.append({"handle": str(entity.dxf.get("handle", "")), "device_id": ident,
                             "reason": "wall_side" if marker else "panel_placement"})
    for ident, role in sorted(expected - seen):
        problems.append({"device_id": ident, "reason": f"missing_{role}"})
    return problems


def _check_floor_dxf_contract(
    dxf_bytes: bytes,
    floor_entry: dict[str, Any],
    floor_count: int,
    electrical_topology: dict[str, Any] | None = None,
    lineage: dict[str, Any] | None = None,
    drawing_devices: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Inspect the delivered DXF, including its paper-space sheet contract."""
    try:
        import ezdxf
        from ezdxf import bbox
    except ImportError:
        return [], ["ezdxf is required for strict DXF contract verification"]

    floor_number = int(floor_entry.get("floor_number", 1))
    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        doc = ezdxf.read(StringIO(dxf_bytes.decode("utf-8", errors="strict")))
    except (UnicodeDecodeError, TypeError):
        # ezdxf.read expects a text stream; keep the byte-to-file path as the
        # compatibility fallback for files containing non-ASCII metadata.
        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
            tmp.write(dxf_bytes)
            tmp_path = tmp.name
        try:
            doc = ezdxf.readfile(tmp_path)
        except Exception as exc:
            return [], [f"Floor {floor_number}: strict DXF parse failed: {exc}"]
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    except Exception as exc:
        return [], [f"Floor {floor_number}: strict DXF parse failed: {exc}"]

    version_ok = doc.dxfversion >= "AC1024"
    units_ok = doc.header.get("$INSUNITS") == 4
    checks.extend(
        [
            {
                "check": "dxf_version",
                "floor": floor_number,
                "value": doc.dxfversion,
                "pass": version_ok,
            },
            {
                "check": "dxf_units_mm",
                "floor": floor_number,
                "value": doc.header.get("$INSUNITS"),
                "pass": units_ok,
            },
        ]
    )
    if not version_ok:
        errors.append(f"Floor {floor_number}: DXF version must be AC1024 or newer")
    if not units_ok:
        errors.append(f"Floor {floor_number}: DXF $INSUNITS must be 4 (millimeters)")

    for name, spec in CANONICAL_LAYER_BY_NAME.items():
        lookup_name = "Defpoints" if name == "DEFPOINTS" else name
        try:
            layer = doc.layers.get(lookup_name)
        except Exception:
            errors.append(f"Floor {floor_number}: canonical layer '{name}' missing")
            continue
        actual_lineweight = int(layer.dxf.get("lineweight", 0))
        lineweight_ok = actual_lineweight == spec.lineweight
        checks.append(
            {
                "check": "canonical_layer_lineweight",
                "floor": floor_number,
                "layer": name,
                "expected": spec.lineweight,
                "actual": actual_lineweight,
                "pass": lineweight_ok,
            }
        )
        if not lineweight_ok:
            errors.append(
                f"Floor {floor_number}: layer {name} lineweight "
                f"{actual_lineweight} != {spec.lineweight}"
            )

    try:
        viewport_layer = doc.layers.get("X-VPORT")
        viewport_nonplot = int(viewport_layer.dxf.get("plot", 1)) == 0
    except Exception:
        viewport_nonplot = False
    checks.append(
        {
            "check": "viewport_layer_nonplot",
            "floor": floor_number,
            "pass": viewport_nonplot,
        }
    )
    if not viewport_nonplot:
        errors.append(f"Floor {floor_number}: X-VPORT must be non-plot")

    allowed_layers = set(CANONICAL_LAYER_BY_NAME)
    model_layers = {
        str(getattr(entity.dxf, "layer", ""))
        for entity in doc.modelspace()
    }
    invalid_model_layers = sorted(
        layer
        for layer in model_layers
        if layer in LEGACY_LAYER_NAMES
        or layer in {"0", "DEFPOINTS", "Defpoints"}
        or layer not in allowed_layers
    )
    checks.append(
        {
            "check": "modelspace_canonical_layers",
            "floor": floor_number,
            "invalid_layers": invalid_model_layers,
            "pass": not invalid_model_layers,
        }
    )
    if invalid_model_layers:
        errors.append(
            f"Floor {floor_number}: invalid modelspace layers {invalid_model_layers}"
        )

    electrical_entities = [
        entity
        for entity in doc.modelspace()
        if str(getattr(entity.dxf, "layer", "")) in {"E-LIGHT", "E-POWER"}
    ]
    invalid_electrical_semantics = _floor_power_errors(
        electrical_entities, drawing_devices or [], floor_number, lineage or {},
    )
    checks.append(
        {
            "check": "electrical_circuit_source_xdata",
            "floor": floor_number,
            "entity_count": len(electrical_entities),
            "invalid": invalid_electrical_semantics,
            "pass": not invalid_electrical_semantics,
        }
    )
    if invalid_electrical_semantics:
        errors.append(
            f"Floor {floor_number}: electrical entities must carry complete "
            f"calculation-model XDATA: {invalid_electrical_semantics}"
        )

    sanitary_entities = [
        entity
        for entity in doc.modelspace()
        if str(getattr(entity.dxf, "layer", "")) in {"S-PIPE", "S-VENT"}
    ]
    invalid_pipe_semantics: list[dict[str, str | None]] = []
    for entity in sanitary_entities:
        layer_name = str(entity.dxf.layer)
        pipe_type = _extract_xdata_value(entity, "pipe_type")
        route_id = _extract_xdata_value(entity, "route_id")
        source_table = _extract_xdata_value(entity, "source_table")
        source_id = _extract_xdata_value(entity, "source_id")
        source_model_hash = _extract_xdata_value(entity, "source_model_hash")
        type_ok = (
            pipe_type in {"CW", "HW", "DR"}
            if layer_name == "S-PIPE"
            else pipe_type == "VT"
        )
        source_ok = bool(route_id and source_table and source_id and source_model_hash)
        if not type_ok or not source_ok:
            invalid_pipe_semantics.append(
                {
                    "handle": str(entity.dxf.get("handle", "")),
                    "layer": layer_name,
                    "pipe_type": pipe_type,
                    "route_id": route_id,
                    "source_table": source_table,
                    "source_id": source_id,
                    "source_model_hash": source_model_hash,
                }
            )
    checks.append(
        {
            "check": "sanitary_pipe_type_xdata",
            "floor": floor_number,
            "entity_count": len(sanitary_entities),
            "invalid": invalid_pipe_semantics,
            "pass": not invalid_pipe_semantics,
        }
    )
    if invalid_pipe_semantics:
        errors.append(
            f"Floor {floor_number}: sanitary routes must carry canonical "
            f"pipe_type XDATA: {invalid_pipe_semantics}"
        )

    sanitary_fixtures = [
        entity
        for entity in doc.modelspace()
        if str(getattr(entity.dxf, "layer", "")) == "S-FIXT"
    ]
    valid_fixture_statuses = {
        "engineer_verified",
        "verified",
        "calculated",
        "derived_preliminary",
        "preliminary",
        "profile_default",
        "user_provided",
        "needs_data",
    }
    invalid_fixture_semantics: list[dict[str, str | None]] = []
    for entity in sanitary_fixtures:
        fixture_id = _extract_xdata_value(entity, "fixture_id")
        fixture_type = _extract_xdata_value(entity, "fixture_type")
        source_table = _extract_xdata_value(entity, "source_table")
        source_id = _extract_xdata_value(entity, "source_id")
        source_status = _extract_xdata_value(entity, "source_status")
        source_model_hash = _extract_xdata_value(entity, "source_model_hash")
        fixture_ok = (
            bool(fixture_id)
            and bool(fixture_type)
            and source_table
            in {
                "bim.plumbing_fixture_placements",
                "scaffold.sanitary_route_model",
            }
            and bool(source_id)
            and source_status in valid_fixture_statuses
            and (
                source_table == "bim.plumbing_fixture_placements"
                or bool(source_model_hash)
            )
        )
        if not fixture_ok:
            invalid_fixture_semantics.append(
                {
                    "handle": str(entity.dxf.get("handle", "")),
                    "fixture_id": fixture_id,
                    "fixture_type": fixture_type,
                    "source_table": source_table,
                    "source_id": source_id,
                    "source_status": source_status,
                    "source_model_hash": source_model_hash,
                }
            )
    checks.append(
        {
            "check": "sanitary_fixture_source_xdata",
            "floor": floor_number,
            "entity_count": len(sanitary_fixtures),
            "invalid": invalid_fixture_semantics,
            "pass": not invalid_fixture_semantics,
        }
    )
    if invalid_fixture_semantics:
        errors.append(
            f"Floor {floor_number}: sanitary fixtures must carry persisted "
            f"fixture source XDATA: {invalid_fixture_semantics}"
        )

    undefined_dimstyles = sorted(
        {
            str(entity.dxf.dimstyle)
            for entity in doc.modelspace().query("DIMENSION")
            if str(entity.dxf.dimstyle) not in doc.dimstyles
        }
    )
    checks.append(
        {
            "check": "dimension_styles_resolve",
            "floor": floor_number,
            "undefined": undefined_dimstyles,
            "pass": not undefined_dimstyles,
        }
    )
    if undefined_dimstyles:
        errors.append(
            f"Floor {floor_number}: undefined DIMSTYLE references {undefined_dimstyles}"
        )

    try:
        graphics_scale = float(str(floor_entry["drawing_scale"]).split(":")[1])
        if not math.isfinite(graphics_scale) or graphics_scale <= 0:
            raise ValueError("nonpositive/nonfinite scale")
    except (KeyError, IndexError, TypeError, ValueError):
        graphics_scale = None
    graphics_errors = _dimension_graphics_errors(doc, f"Floor {floor_number}", default_scale=graphics_scale)
    checks.append({"check": "dimension_cached_numerical_ink", "floor": floor_number,
                   "pass": not graphics_errors, "errors": graphics_errors})
    errors.extend(graphics_errors)

    try:
        layout = doc.layout("Layout1")
    except Exception:
        return checks, errors + [f"Floor {floor_number}: Layout1 missing"]

    viewports = [
        entity
        for entity in layout
        if entity.dxftype() == "VIEWPORT"
        and int(entity.dxf.get("status", 0)) > 0
    ]
    valid_viewports = [
        viewport
        for viewport in viewports
        if str(viewport.dxf.get("layer", "")) == "X-VPORT"
    ]
    checks.append(
        {
            "check": "active_paperspace_viewport",
            "floor": floor_number,
            "count": len(valid_viewports),
            "pass": len(valid_viewports) == 1,
        }
    )
    if len(valid_viewports) != 1:
        errors.append(
            f"Floor {floor_number}: expected one active Layout1 viewport on X-VPORT, "
            f"found {len(valid_viewports)}"
        )

    expected_scale_text = str(floor_entry.get("drawing_scale", ""))
    try:
        expected_scale = int(expected_scale_text.split(":", 1)[1])
    except (IndexError, TypeError, ValueError):
        expected_scale = 0
        errors.append(
            f"Floor {floor_number}: invalid manifest drawing_scale={expected_scale_text!r}"
        )

    if len(valid_viewports) == 1 and expected_scale > 0:
        viewport = cast(Any, valid_viewports[0])
        actual_scale = float(viewport.dxf.view_height) / float(viewport.dxf.height)
        viewport_scale_ok = math.isclose(
            actual_scale,
            float(expected_scale),
            rel_tol=0.0,
            abs_tol=1e-6,
        )
        checks.append(
            {
                "check": "viewport_scale",
                "floor": floor_number,
                "expected": expected_scale,
                "actual": actual_scale,
                "pass": viewport_scale_ok,
            }
        )
        if not viewport_scale_ok:
            errors.append(
                f"Floor {floor_number}: viewport scale 1:{actual_scale:g} "
                f"!= manifest 1:{expected_scale}"
            )

        frozen_layer_names = {
            str(layer_name)
            for layer_name in viewport.frozen_layers
        }
        floor_plan_entities = [
            entity
            for entity in doc.modelspace()
            if _extract_xdata_value(entity, "sheet_layout") is None
            and str(entity.dxf.get("layer", "")) not in frozen_layer_names
        ]
        model_extents = bbox.extents(floor_plan_entities, fast=True)
        if model_extents.has_data:
            center = viewport.dxf.view_center_point
            half_height = float(viewport.dxf.view_height) / 2.0
            half_width = half_height * (
                float(viewport.dxf.width) / float(viewport.dxf.height)
            )
            tolerance = 1.0
            viewport_fit = (
                float(model_extents.extmin.x) >= float(center.x) - half_width - tolerance
                and float(model_extents.extmax.x) <= float(center.x) + half_width + tolerance
                and float(model_extents.extmin.y) >= float(center.y) - half_height - tolerance
                and float(model_extents.extmax.y) <= float(center.y) + half_height + tolerance
            )
            checks.append(
                {
                    "check": "modelspace_fits_viewport",
                    "floor": floor_number,
                    "model_bbox": [
                        float(model_extents.extmin.x),
                        float(model_extents.extmin.y),
                        float(model_extents.extmax.x),
                        float(model_extents.extmax.y),
                    ],
                    "viewport_frozen_layers": sorted(frozen_layer_names),
                    "pass": viewport_fit,
                }
            )
            if not viewport_fit:
                errors.append(
                    f"Floor {floor_number}: modelspace extents exceed Layout1 viewport"
                )

    auxiliary_sheets = floor_entry.get("auxiliary_sheets", [])
    for auxiliary in auxiliary_sheets if isinstance(auxiliary_sheets, list) else []:
        if not isinstance(auxiliary, dict):
            errors.append(
                f"Floor {floor_number}: auxiliary sheet manifest entry must be an object"
            )
            continue
        layout_name = str(auxiliary.get("layout_name", ""))
        matching_entities = [
            entity
            for entity in doc.modelspace()
            if _extract_xdata_value(entity, "sheet_layout") == layout_name
        ]
        expected_entity_count = int(auxiliary.get("entity_count", 0) or 0)
        entity_count_ok = (
            bool(layout_name)
            and expected_entity_count > 0
            and len(matching_entities) == expected_entity_count
        )
        checks.append(
            {
                "check": "auxiliary_sheet_entity_lineage",
                "floor": floor_number,
                "layout": layout_name,
                "expected_entity_count": expected_entity_count,
                "actual_entity_count": len(matching_entities),
                "pass": entity_count_ok,
            }
        )
        if not entity_count_ok:
            errors.append(
                f"Floor {floor_number}: {layout_name or '<unnamed>'} entity lineage "
                f"count {len(matching_entities)} != manifest {expected_entity_count}"
            )
            continue

        try:
            auxiliary_layout = doc.layout(layout_name)
        except Exception:
            errors.append(f"Floor {floor_number}: auxiliary layout {layout_name} missing")
            continue

        auxiliary_title_blocks = list(
            auxiliary_layout.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]')
        )
        auxiliary_title_attrs: dict[str, str] = {}
        auxiliary_title_heights: dict[str, float] = {}
        if len(auxiliary_title_blocks) == 1:
            auxiliary_title_attrs = {
                str(attribute.dxf.tag): str(attribute.dxf.text)
                for attribute in auxiliary_title_blocks[0].attribs
            }
            auxiliary_title_heights = {
                str(attribute.dxf.tag): float(attribute.dxf.height)
                for attribute in auxiliary_title_blocks[0].attribs
            }
        expected_auxiliary_scale = str(auxiliary.get("display_scale", auxiliary.get("drawing_scale", "")))
        expected_auxiliary_status = str(auxiliary.get("source_status", "needs_data"))
        auxiliary_title_xdata = (
            {
                key: value
                for key in ("source_status", "design_run_id", "export_id")
                if (value := _extract_xdata_value(auxiliary_title_blocks[0], key))
            }
            if len(auxiliary_title_blocks) == 1
            else {}
        )
        auxiliary_title_ok = (
            len(auxiliary_title_blocks) == 1
            and (auxiliary.get("display_scale") is None
                 or (auxiliary.get("model_kind") == "electrical_single_line_diagram"
                     and auxiliary["display_scale"] == "NTS"))
            and auxiliary_title_attrs.get("SHEET_NUMBER")
            == str(auxiliary.get("sheet_number", ""))
            and auxiliary_title_attrs.get("DRAWING_TITLE")
            == str(auxiliary.get("drawing_title", ""))
            and auxiliary_title_attrs.get("SCALE") == expected_auxiliary_scale
            and auxiliary_title_attrs.get("SOURCE_STATUS")
            == paper_source_status_label(expected_auxiliary_status)
            and bool(auxiliary_title_attrs.get("DESIGN_RUN_ID"))
            and bool(auxiliary_title_attrs.get("EXPORT_ID"))
            and auxiliary_title_xdata.get("source_status")
            == expected_auxiliary_status
            and auxiliary_title_xdata.get("design_run_id")
            == str((lineage or {}).get("design_run_id") or "")
            and auxiliary_title_xdata.get("export_id")
            == str((lineage or {}).get("export_id") or "")
            and bool(auxiliary_title_heights)
            and all(height >= 2.5 for height in auxiliary_title_heights.values())
        )
        checks.append(
            {
                "check": "auxiliary_sheet_title_block",
                "floor": floor_number,
                "layout": layout_name,
                "sheet": auxiliary_title_attrs.get("SHEET_NUMBER"),
                "title": auxiliary_title_attrs.get("DRAWING_TITLE"),
                "scale": auxiliary_title_attrs.get("SCALE"),
                "source_status": auxiliary_title_attrs.get("SOURCE_STATUS"),
                "pass": auxiliary_title_ok,
            }
        )
        if not auxiliary_title_ok:
            errors.append(
                f"Floor {floor_number}: {layout_name} title block must identify "
                f"{auxiliary.get('sheet_number')} / {auxiliary.get('drawing_title')} / "
                f"{expected_auxiliary_scale} / {expected_auxiliary_status}"
            )

        auxiliary_viewports = [
            entity
            for entity in auxiliary_layout
            if entity.dxftype() == "VIEWPORT"
            and int(entity.dxf.get("status", 0)) > 0
            and str(entity.dxf.get("layer", "")) == "X-VPORT"
        ]
        viewport_count_ok = len(auxiliary_viewports) == 1
        checks.append(
            {
                "check": "auxiliary_sheet_viewport",
                "floor": floor_number,
                "layout": layout_name,
                "count": len(auxiliary_viewports),
                "pass": viewport_count_ok,
            }
        )
        if not viewport_count_ok:
            errors.append(
                f"Floor {floor_number}: {layout_name} must have one active X-VPORT viewport"
            )
            continue

        auxiliary_scale_text = str(auxiliary.get("drawing_scale", ""))
        try:
            auxiliary_scale = int(auxiliary_scale_text.split(":", 1)[1])
        except (IndexError, TypeError, ValueError):
            auxiliary_scale = 0
        auxiliary_viewport = auxiliary_viewports[0]
        actual_auxiliary_scale = (
            float(auxiliary_viewport.dxf.view_height)
            / float(auxiliary_viewport.dxf.height)
        )
        scale_ok = auxiliary_scale > 0 and math.isclose(
            actual_auxiliary_scale,
            float(auxiliary_scale),
            rel_tol=0.0,
            abs_tol=1e-6,
        )
        auxiliary_extents = bbox.extents(matching_entities, fast=True)
        center = auxiliary_viewport.dxf.view_center_point
        half_height = float(auxiliary_viewport.dxf.view_height) / 2.0
        half_width = half_height * (
            float(auxiliary_viewport.dxf.width)
            / float(auxiliary_viewport.dxf.height)
        )
        tolerance = 1.0
        viewport_fit = auxiliary_extents.has_data and (
            float(auxiliary_extents.extmin.x) >= float(center.x) - half_width - tolerance
            and float(auxiliary_extents.extmax.x) <= float(center.x) + half_width + tolerance
            and float(auxiliary_extents.extmin.y) >= float(center.y) - half_height - tolerance
            and float(auxiliary_extents.extmax.y) <= float(center.y) + half_height + tolerance
        )
        checks.append(
            {
                "check": "auxiliary_sheet_scale_and_fit",
                "floor": floor_number,
                "layout": layout_name,
                "expected_scale": auxiliary_scale,
                "actual_scale": actual_auxiliary_scale,
                "scale_pass": scale_ok,
                "viewport_fit": viewport_fit,
                "pass": scale_ok and viewport_fit,
            }
        )
        if not scale_ok:
            errors.append(
                f"Floor {floor_number}: {layout_name} viewport scale "
                f"1:{actual_auxiliary_scale:g} != manifest {auxiliary_scale_text}"
            )
        if not viewport_fit:
            errors.append(
                f"Floor {floor_number}: {layout_name} entities exceed its viewport"
            )

    title_blocks = list(layout.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]'))
    title_attrs: dict[str, str] = {}
    if len(title_blocks) == 1:
        title_attrs = {
            str(attribute.dxf.tag): str(attribute.dxf.text)
            for attribute in title_blocks[0].attribs
        }
    expected_title = floor_plan_drawing_title(floor_number, floor_count)
    expected_sheet = floor_plan_sheet_number(floor_number)
    title_attribute_heights = {
        str(attribute.dxf.tag): float(attribute.dxf.height)
        for attribute in title_blocks[0].attribs
    } if len(title_blocks) == 1 else {}
    title_text_height_ok = (
        bool(title_attribute_heights)
        and all(height >= 2.5 for height in title_attribute_heights.values())
    )
    title_ok = (
        len(title_blocks) == 1
        and title_attrs.get("SHEET_NUMBER") == expected_sheet
        and title_attrs.get("DRAWING_TITLE") == expected_title
        and title_attrs.get("SCALE") == expected_scale_text
        and bool(title_attrs.get("DESIGN_RUN_ID"))
        and bool(title_attrs.get("EXPORT_ID"))
        and title_text_height_ok
    )
    checks.append(
        {
            "check": "floor_title_block",
            "floor": floor_number,
            "sheet": title_attrs.get("SHEET_NUMBER"),
            "title": title_attrs.get("DRAWING_TITLE"),
            "minimum_text_height_mm": (
                min(title_attribute_heights.values())
                if title_attribute_heights
                else None
            ),
            "pass": title_ok,
        }
    )
    if not title_ok:
        errors.append(
            f"Floor {floor_number}: title block must identify "
            f"{expected_sheet} / {expected_title} / {expected_scale_text}"
        )

    scale_bar_entities = [
        entity
        for entity in layout
        if str(entity.dxf.get("layer", "")) == "X-SCBAR"
    ]
    scale_bar_segments = [
        entity
        for entity in scale_bar_entities
        if entity.dxftype() == "LWPOLYLINE"
    ]
    scale_bar_labels = [
        entity
        for entity in scale_bar_entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
    ]
    scale_denominator = int(expected_scale_text.split(":", 1)[1])
    expected_bar_width_mm = (
        SCALE_BAR_MODEL_LENGTH_M * 1000.0 / scale_denominator
    )
    segment_extents: list[tuple[float, float]] = []
    for segment in scale_bar_segments:
        xs = [
            float(point[0])
            for point in cast(Any, segment).get_points("xy")
        ]
        if xs:
            segment_extents.append((min(xs), max(xs)))
    measured_bar_width_mm = (
        max(extent[1] for extent in segment_extents)
        - min(extent[0] for extent in segment_extents)
        if segment_extents
        else 0.0
    )
    label_text = " ".join(
        str(
            entity.dxf.text
            if entity.dxftype() == "TEXT"
            else cast(Any, entity).text
        )
        for entity in scale_bar_labels
    )
    scale_bar_ok = (
        len(scale_bar_segments) == SCALE_BAR_SEGMENTS
        and math.isclose(
            measured_bar_width_mm,
            expected_bar_width_mm,
            rel_tol=0.01,
        )
        and f"{int(SCALE_BAR_MODEL_LENGTH_M)} m" in label_text
        and expected_scale_text in label_text
        and scale_bar_ticks_aligned(scale_bar_segments, scale_bar_labels)
    )
    checks.append(
        {
            "check": "paperspace_scale_bar",
            "floor": floor_number,
            "entity_count": len(scale_bar_entities),
            "segment_count": len(scale_bar_segments),
            "measured_width_mm": measured_bar_width_mm,
            "expected_width_mm": expected_bar_width_mm,
            "label": label_text,
            "pass": scale_bar_ok,
        }
    )
    if not scale_bar_ok:
        errors.append(
            f"Floor {floor_number}: paper-space scale bar must contain "
            f"{SCALE_BAR_SEGMENTS} segments measuring "
            f"{expected_bar_width_mm:.3f} mm (+/-1%) and a matching label"
        )

    auxiliary_sheets = floor_entry.get("auxiliary_sheets", [])
    has_electrical_sld = any(
        isinstance(auxiliary, dict) and auxiliary.get("layout_name") == "E-SLD"
        for auxiliary in auxiliary_sheets
        if isinstance(auxiliary_sheets, list)
    )
    if has_electrical_sld:
        topology_available = electrical_topology is not None
        checks.append(
            {
                "check": "electrical_topology_proof_available",
                "floor": floor_number,
                "pass": topology_available,
            }
        )
        if electrical_topology is None:
            errors.append(
                f"Floor {floor_number}: E-SLD exists without electrical topology proof"
            )
        else:
            sld_checks, sld_errors = _check_electrical_sld_bytes(
                doc,
                floor_number,
                electrical_topology,
            )
            checks.extend(sld_checks)
            errors.extend(sld_errors)

    return checks, errors


def verify_dxf_zip_quality(
    zip_bytes: bytes,
    *,
    floor_plan_pdf_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Verify a DXF ZIP package against the Phase 24 CAD quality contract."""
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    try:
        zf = zipfile.ZipFile(BytesIO(zip_bytes))
    except zipfile.BadZipFile:
        return {"verdict": "FAIL", "checks": [], "errors": ["Not a valid ZIP file"]}

    names = zf.namelist()
    path_errors = archive_path_errors(names)
    if path_errors:
        zf.close()
        return {"verdict": "FAIL", "checks": [{"check": "archive_integrity", "pass": False}],
                "errors": path_errors, "archive_integrity_status": "FAIL"}
    bundle = {name: zf.read(name) for name in names}

    if "manifest.json" not in names:
        zf.close()
        return {"verdict": "FAIL", "checks": [], "errors": ["manifest.json missing from ZIP"]}

    try:
        manifest = json.loads(bundle["manifest.json"])
    except (json.JSONDecodeError, TypeError, UnicodeDecodeError) as exc:
        zf.close()
        return {
            "verdict": "FAIL",
            "checks": [],
            "errors": [f"manifest.json is invalid: {exc}"],
        }

    if not isinstance(manifest, dict):
        zf.close()
        return {"verdict": "FAIL", "checks": [], "errors": ["manifest.json must be a mapping"]}
    schema = manifest.get("schema", "")
    inventory_checks, inventory_errors, archive_integrity_status = check_archive_inventory(manifest, bundle)
    checks.extend(inventory_checks)
    errors.extend(inventory_errors)
    # Metrics must not depend on another caller warming process-global fonts.
    if cad_font_profile_required(manifest.get("cad_package_contract"), bundle):
        try:
            font_proof = verify_cad_font_package(zip_bytes)
        except CadFontReadbackError as exc:
            zf.close()
            return {"verdict": "FAIL", "checks": [{"check": "cad_font_package", "pass": False,
                    "error_code": exc.code}], "errors": [str(exc)]}
        checks.append({"check": "cad_font_package", "pass": True,
                       "profile_id": font_proof["profile_id"], "font_sha256": font_proof["font_sha256"]})
    schema_ok = isinstance(schema, str) and schema in {LEGACY_MANIFEST_SCHEMA, MANIFEST_SCHEMA}
    if schema == "scaffold.dxf.manifest/1":
        errors.append("Manifest schema v1 - missing proofs/proof_hashes (requires v2)")
    elif not schema_ok:
        errors.append(f"Invalid or unsupported manifest schema: {schema}")
    checks.append({
        "check": "manifest_schema",
        "value": schema,
        "pass": schema_ok,
    })

    building_id = manifest.get("building_id", "")
    design_run_id = manifest.get("design_run_id", "")
    building_ok = building_id != design_run_id and building_id != ""
    checks.append({
        "check": "building_id_neq_design_run_id",
        "pass": building_ok,
        "building_id": building_id,
    })
    if not building_ok:
        errors.append(f"building_id must differ from design_run_id - both are '{building_id}'")

    drawing_devices: list[dict[str, Any]] = []
    drawing_checks, drawing_errors = _check_drawing_set_proofs(manifest, bundle, drawing_devices)
    checks.extend(drawing_checks)
    errors.extend(drawing_errors)

    electrical_topology, topology_checks, topology_errors = (
        _check_electrical_topology_proof(manifest, bundle)
    )
    checks.extend(topology_checks)
    errors.extend(topology_errors)
    _panel, panel_checks, panel_errors = check_panel_schedule_proof(manifest, bundle, electrical_topology)
    checks.extend(panel_checks)
    errors.extend(panel_errors)
    if _panel is not None:
        import ezdxf
        content = bundle.get("E-ELECTRICAL.dxf")
        if content is None:
            visible_panel_errors = ["Panel source exists but the electrical discipline DXF is missing"]
        else:
            try:
                panel_document = ezdxf.read(StringIO(content.decode("utf-8", errors="strict")))
                visible_panel_errors = check_rendered_panel_source(panel_document, _panel)
            except (ezdxf.DXFError, ValueError, UnicodeDecodeError) as exc:
                visible_panel_errors = [f"Unable to verify rendered panel source: {exc}"]
        checks.append({"check": "panel_visible_source_parity", "pass": not visible_panel_errors})
        errors.extend(visible_panel_errors)

    scorecard_checks, scorecard_errors = _check_sheet_scorecard_proof(
        manifest,
        bundle,
    )
    checks.extend(scorecard_checks)
    errors.extend(scorecard_errors)

    import ezdxf

    for discipline in (manifest.get("cad_package_contract") or {}).get("discipline_files", []):
        name = discipline.get("file_name", "")
        try:
            document = ezdxf.read(StringIO(bundle[name].decode("utf-8", errors="strict")))
            scales = {row["sheet_id"]: float(row["viewport_scale"].split(":")[1])
                      for row in discipline.get("sheets", [])}
            graphics_errors = _dimension_graphics_errors(document, name, scales=scales)
            for sheet in discipline.get("sheets", []):
                kind = sheet.get("model_kind")
                if kind not in {"floor_plan", "building_elevations"}:
                    continue
                expected: dict[str, float] = {}
                for source_floor in manifest.get("floors", []):
                    if kind == "floor_plan":
                        if source_floor["floor_number"] != sheet["floor_number"]:
                            continue
                        source_layouts = {"Layout1"}
                    else:
                        source_layouts = {row["layout_name"] for row in source_floor.get("auxiliary_sheets", [])
                                          if row.get("model_kind") == "building_elevation"}
                        if not source_layouts:
                            continue
                    source_values, source_errors = _read_dxf_dimension_measurements(
                        bundle[source_floor["dxf_file"]], source_floor["floor_number"],
                        source_layouts=source_layouts)
                    graphics_errors.extend(source_errors)
                    if expected.keys() & source_values.keys():
                        graphics_errors.append(f"CAD_DIMENSION_GRAPHICS: {name}/{sheet['sheet_id']}: "
                                               "duplicate source dimension IDs across floors")
                    expected.update(source_values)
                dimensions = [e for e in document.modelspace().query("DIMENSION")
                              if _extract_xdata_value(e, "cad_sheet_id") == sheet["sheet_id"]]
                actual = {}
                for dimension in dimensions:
                    if not isinstance(dimension, Dimension):
                        raise ValueError("Dimension measurement requires an actual DXF DIMENSION entity")
                    actual[_extract_dim_id_from_xdata(dimension)] = float(dimension.get_measurement())
                if not expected or actual.keys() != expected.keys() or len(actual) != len(dimensions):
                    graphics_errors.append(f"CAD_DIMENSION_GRAPHICS: {name}/{sheet['sheet_id']}: "
                                           "missing/duplicate/unexpected source dimension IDs")
                for identity, measured in actual.items():
                    if identity in expected and not _near(measured, expected[identity]):
                        graphics_errors.append(f"CAD_DIMENSION_GRAPHICS: {name}/{sheet['sheet_id']}/{identity}: "
                                               f"projected {measured} mm differs from source {expected[identity]} mm")
        except (ezdxf.DXFError, KeyError, IndexError, StopIteration, TypeError, ValueError, UnicodeDecodeError) as exc:
            graphics_errors = [f"CAD_DIMENSION_GRAPHICS: {name}: unable to read delivered DXF: {exc}"]
        checks.append({"check": "dimension_cached_numerical_ink", "file": name,
                       "pass": not graphics_errors, "errors": graphics_errors})
        errors.extend(graphics_errors)

    for floor in manifest.get("floors", []):
        status = floor.get("source_status", "")
        if status == "verified":
            errors.append(
                f"Floor {floor.get('floor_number')}: source_status='verified' "
                "forbidden without full live proof chain"
            )
            checks.append({
                "check": "source_status_not_verified",
                "floor": floor.get("floor_number"),
                "pass": False,
            })

    for floor in manifest.get("floors", []):
        fn = floor.get("floor_number", "?")
        proofs = floor.get("proofs", {})
        proof_hashes = floor.get("proof_hashes", {})
        dxf_path = floor.get("dxf_file", "")
        dxf_measurements: dict[str, float] = {}

        if not dxf_path:
            errors.append(f"Floor {fn}: dxf_file path missing from manifest")
            checks.append({"check": "dxf_file_path", "floor": fn, "pass": False})
        elif dxf_path not in names:
            errors.append(f"Floor {fn}: DXF file '{dxf_path}' not in ZIP")
            checks.append({"check": "dxf_file_exists", "floor": fn, "pass": False})
        else:
            checks.append({"check": "dxf_file_exists", "floor": fn, "pass": True})
            dxf_bytes = bundle[dxf_path]
            expected_dxf_sha = floor.get("sha256", "")
            if expected_dxf_sha:
                actual_dxf_sha = hashlib.sha256(dxf_bytes).hexdigest()
                dxf_hash_ok = actual_dxf_sha == expected_dxf_sha
                checks.append({"check": "dxf_hash", "floor": fn, "pass": dxf_hash_ok})
                if not dxf_hash_ok:
                    errors.append(f"Floor {fn}: DXF hash mismatch")

            dxf_measurements, dxf_errors = _read_dxf_dimension_measurements(dxf_bytes, fn)
            errors.extend(dxf_errors)
            checks.append({
                "check": "dxf_dim_id_xdata",
                "floor": fn,
                "dim_count": len(dxf_measurements),
                "pass": bool(dxf_measurements) and not dxf_errors,
            })
            floor_checks, floor_errors = _check_floor_dxf_contract(
                dxf_bytes,
                floor,
                int(manifest.get("floor_count") or len(manifest.get("floors", []))),
                electrical_topology,
                manifest,
                drawing_devices,
            )
            checks.extend(floor_checks)
            errors.extend(floor_errors)

        if not proofs:
            errors.append(f"Floor {fn}: missing proofs object")
            checks.append({"check": "proofs_present", "floor": fn, "pass": False})
            continue

        checks.append({"check": "proofs_present", "floor": fn, "pass": True})

        ds_map_path = proofs.get("dim_source_map", "")
        if not ds_map_path:
            errors.append(f"Floor {fn}: dim_source_map path missing from proofs")
            checks.append({"check": "dim_source_map_path", "floor": fn, "pass": False})
            continue

        if ds_map_path not in names:
            errors.append(f"Floor {fn}: dim_source_map file '{ds_map_path}' not in ZIP")
            checks.append({"check": "dim_source_map_exists", "floor": fn, "pass": False})
            continue

        checks.append({"check": "dim_source_map_exists", "floor": fn, "pass": True})

        ds_map_bytes = bundle[ds_map_path]
        actual_sha = hashlib.sha256(ds_map_bytes).hexdigest()
        expected_sha = proof_hashes.get("dim_source_map", "")
        hash_ok = actual_sha == expected_sha
        checks.append({"check": "dim_source_map_hash", "floor": fn, "pass": hash_ok})
        if not hash_ok:
            errors.append(
                f"Floor {fn}: dim_source_map hash mismatch - "
                f"expected {expected_sha[:16]}... got {actual_sha[:16]}..."
            )

        try:
            ds_map = json.loads(ds_map_bytes)
        except json.JSONDecodeError:
            errors.append(f"Floor {fn}: dim_source_map is not valid JSON")
            checks.append({"check": "dim_source_map_valid_json", "floor": fn, "pass": False})
            continue

        dim_entries = ds_map.get("entries", [])
        dim_ids_in_map: set[str] = set()
        checks.append({
            "check": "dim_source_map_entries",
            "floor": fn,
            "dim_count": len(dim_entries),
            "pass": len(dim_entries) >= 2,
        })
        if len(dim_entries) < 2:
            errors.append(f"Floor {fn}: dim_source_map has {len(dim_entries)} entries - need >= 2")

        for entry_index, entry in enumerate(dim_entries, start=1):
            dim_id = entry.get("dim_id")
            if not isinstance(dim_id, str) or not dim_id:
                errors.append(f"Floor {fn}: dim_source_map entry #{entry_index} missing dim_id")
                continue
            dim_ids_in_map.add(dim_id)

            value_m = entry.get("value_m")
            if not isinstance(value_m, (int, float)) or value_m <= 0:
                errors.append(f"Floor {fn}: {dim_id} has invalid value_m={value_m!r}")

            expected_mm = entry.get("expected_mm")
            if expected_mm is None and isinstance(value_m, (int, float)):
                expected_mm = float(value_m) * 1000.0
            if not isinstance(expected_mm, (int, float)):
                errors.append(f"Floor {fn}: {dim_id} missing numeric expected_mm")
                continue
            tolerance_mm = float(entry.get("tolerance_mm", 1.0))

            source_status = entry.get("source_status")
            if source_status not in SOURCE_STATUS_VALUES:
                errors.append(f"Floor {fn}: {dim_id} has invalid source_status={source_status!r}")

            if dim_id not in dxf_measurements:
                errors.append(f"Floor {fn}: dim_source_map id {dim_id} missing from DXF DIMENSION XDATA")
                continue

            actual_mm = dxf_measurements[dim_id]
            if not math.isclose(actual_mm, float(expected_mm), abs_tol=tolerance_mm):
                errors.append(
                    f"Floor {fn}: {dim_id} measurement mismatch "
                    f"expected {float(expected_mm):.3f}mm got {actual_mm:.3f}mm "
                    f"(tol {tolerance_mm:.3f}mm)"
                )

        extra_dxf_ids = set(dxf_measurements) - dim_ids_in_map
        if extra_dxf_ids:
            errors.append(f"Floor {fn}: DXF DIMENSION ids missing from dim_source_map: {sorted(extra_dxf_ids)}")

    for floor in manifest.get("floors", []):
        fn = floor.get("floor_number", "?")
        ssd = floor.get("source_status_by_discipline")
        if ssd is None:
            errors.append(f"Floor {fn}: source_status_by_discipline missing")
            checks.append({"check": "source_status_by_discipline", "floor": fn, "pass": False})
        else:
            checks.append({"check": "source_status_by_discipline", "floor": fn, "pass": True})

    zf.close()

    local_errors = list(errors)
    if floor_plan_pdf_bytes is not None:
        bundle["evidence/floor-plan.pdf"] = floor_plan_pdf_bytes
    cross_report = cross_artifact_verify(bundle)
    checks.append(
        {
            "check": "cross_artifact_floor_plan_pdf",
            "verdict": cross_report.get("verdict"),
            "pass": cross_report.get("verdict") == "PASS",
        }
    )

    if errors:
        verdict = "FAIL"
    elif cross_report.get("verdict") == "FAIL":
        verdict = "FAIL"
        errors.extend(
            f"Cross-artifact: {message}"
            for message in cross_report.get("errors", [])
        )
    elif cross_report.get("verdict") == "PASS":
        verdict = "PASS"
    else:
        verdict = "NEEDS_EVIDENCE"

    from app.services.generators.cad_preliminary_review import preliminary_roof_review

    draft = preliminary_roof_review(
        manifest, bundle, checks, local_errors, cross_report.get("verdict"),
    ) if local_errors else None
    return {
        **({"preliminary_roof_review": draft} if draft is not None else {}),
        "verdict": verdict,
        "local_verdict": "PASS" if not local_errors else "FAIL",
        "checks": checks,
        "errors": errors,
        "warnings": cross_report.get("warnings", []),
        "cross_artifact": cross_report,
        "archive_integrity_status": archive_integrity_status,
    }


def _check_sheet_scorecard_proof(
    manifest: dict[str, Any],
    bundle: dict[str, bytes],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Verify the embedded scorecard hash and recompute it from DXF semantics."""

    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    auxiliary_sheet_count = int(manifest.get("auxiliary_sheet_count") or 0)
    registry = manifest.get("sheet_scorecards")
    if auxiliary_sheet_count <= 0 and not isinstance(registry, dict):
        return checks, errors
    if not isinstance(registry, dict):
        return (
            [{"check": "drawing_sheet_scorecard_registry", "pass": False}],
            ["Manifest drawing_sheet_scorecard proof block is missing"],
        )

    proof_path = registry.get("proof")
    proof_exists = isinstance(proof_path, str) and proof_path in bundle
    checks.append(
        {
            "check": "drawing_sheet_scorecard_proof_exists",
            "path": proof_path,
            "pass": proof_exists,
        }
    )
    if not proof_exists:
        return checks, ["Drawing sheet scorecard proof is missing from ZIP"]
    if not isinstance(proof_path, str):
        return checks, ["Drawing sheet scorecard proof path is invalid"]

    proof_bytes = bundle[proof_path]
    actual_hash = hashlib.sha256(proof_bytes).hexdigest()
    hash_ok = actual_hash == registry.get("sha256")
    checks.append(
        {
            "check": "drawing_sheet_scorecard_hash",
            "pass": hash_ok,
        }
    )
    if not hash_ok:
        errors.append("Drawing sheet scorecard proof hash mismatch")

    try:
        embedded = json.loads(proof_bytes)
    except (json.JSONDecodeError, TypeError) as exc:
        checks.append(
            {"check": "drawing_sheet_scorecard_json", "pass": False}
        )
        errors.append(f"Drawing sheet scorecard proof is invalid JSON: {exc}")
        return checks, errors
    checks.append({"check": "drawing_sheet_scorecard_json", "pass": True})

    recomputed = build_auxiliary_sheet_scorecards(manifest, bundle)
    anti_forgery_ok = embedded == recomputed
    checks.append(
        {
            "check": "drawing_sheet_scorecard_anti_forgery",
            "pass": anti_forgery_ok,
        }
    )
    if not anti_forgery_ok:
        errors.append("Drawing sheet scorecard does not match recomputed DXF semantics")

    count_ok = (
        int(embedded.get("sheet_count") or 0) == auxiliary_sheet_count
        and registry.get("sheet_count") == auxiliary_sheet_count
    )
    checks.append(
        {
            "check": "drawing_sheet_scorecard_count",
            "expected": auxiliary_sheet_count,
            "actual": embedded.get("sheet_count"),
            "pass": count_ok,
        }
    )
    if not count_ok:
        errors.append("Drawing sheet scorecard count does not match manifest")

    local_pass = recomputed.get("local_verdict") == "PASS"
    checks.append(
        {
            "check": "drawing_sheet_scorecard_local_contract",
            "pass": local_pass,
            "failed_sheets": [
                scorecard.get("layout_name")
                for scorecard in recomputed.get("scorecards", [])
                if scorecard.get("local_verdict") != "PASS"
            ],
            "failed_sheet_details": recomputed.get("failure_details", []),
        }
    )
    if auxiliary_sheet_count > 0 and not local_pass:
        errors.extend(
            str(message)
            for message in recomputed.get("errors", [])
        )
        if not recomputed.get("errors"):
            errors.append("Drawing sheet scorecard local contract did not pass")
    return checks, errors


def _check_drawing_set_proofs(
    manifest: dict[str, Any],
    bundle: dict[str, bytes],
    devices_out: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Verify that the renderer consumed an intact validated drawing model."""

    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    drawing_set = manifest.get("drawing_set")
    if not isinstance(drawing_set, dict):
        return (
            [{"check": "drawing_set_manifest", "pass": False}],
            ["Manifest drawing_set proof block is missing"],
        )

    checks.append({"check": "drawing_set_manifest", "pass": True})
    expected_schema = "scaffold.drawing_set_model/1"
    schema_ok = drawing_set.get("schema") == expected_schema
    checks.append(
        {
            "check": "drawing_set_schema",
            "value": drawing_set.get("schema"),
            "pass": schema_ok,
        }
    )
    if not schema_ok:
        errors.append(
            f"Drawing set schema must be {expected_schema}; got {drawing_set.get('schema')!r}"
        )

    proof_paths = drawing_set.get("proofs")
    proof_hashes = drawing_set.get("proof_hashes")
    if not isinstance(proof_paths, dict) or not isinstance(proof_hashes, dict):
        checks.append({"check": "drawing_set_proof_registry", "pass": False})
        errors.append("Drawing set proofs/proof_hashes registry is missing")
        return checks, errors
    checks.append({"check": "drawing_set_proof_registry", "pass": True})

    decoded: dict[str, dict[str, Any]] = {}
    for proof_name in ("model", "validation", "source_map"):
        path = proof_paths.get(proof_name)
        expected_hash = proof_hashes.get(proof_name)
        exists = isinstance(path, str) and path in bundle
        checks.append(
            {
                "check": f"drawing_set_{proof_name}_exists",
                "path": path,
                "pass": exists,
            }
        )
        if not exists:
            errors.append(f"Drawing set {proof_name} proof is missing from ZIP")
            continue
        if not isinstance(path, str):
            errors.append(f"Drawing set {proof_name} proof path is invalid")
            continue
        payload = bundle[path]
        actual_hash = hashlib.sha256(payload).hexdigest()
        hash_ok = isinstance(expected_hash, str) and actual_hash == expected_hash
        checks.append(
            {
                "check": f"drawing_set_{proof_name}_hash",
                "pass": hash_ok,
            }
        )
        if not hash_ok:
            errors.append(f"Drawing set {proof_name} proof hash mismatch")
        try:
            value = json.loads(payload)
        except (json.JSONDecodeError, TypeError) as exc:
            checks.append(
                {
                    "check": f"drawing_set_{proof_name}_json",
                    "pass": False,
                }
            )
            errors.append(f"Drawing set {proof_name} proof is invalid JSON: {exc}")
            continue
        if not isinstance(value, dict):
            errors.append(f"Drawing set {proof_name} proof must be an object")
            continue
        checks.append(
            {"check": f"drawing_set_{proof_name}_json", "pass": True}
        )
        decoded[proof_name] = value

    model = decoded.get("model")
    validation = decoded.get("validation")
    source_map = decoded.get("source_map")
    if model is not None:
        try:
            actual_model_hash = drawing_set_semantic_hash(
                schema=model.get("schema"),
                source_status=model.get("source_status"),
                composition=model.get("composition"),
            )
        except DrawingSetModelError as error:
            checks.append({"check": "drawing_set_snapshot_provenance", "pass": False})
            errors.append(str(error))
            actual_model_hash = None
        model_hash_ok = (
            actual_model_hash == model.get("model_hash")
            and actual_model_hash == drawing_set.get("model_hash")
        )
        checks.append(
            {"check": "drawing_set_semantic_hash", "pass": model_hash_ok}
        )
        if not model_hash_ok:
            errors.append("Drawing set semantic model hash mismatch")
        expected_lineage = {
            "project_id": str(manifest.get("project_id") or ""),
            "spec_id": str(manifest.get("spec_id") or ""),
            "design_run_id": str(manifest.get("design_run_id") or ""),
            "export_id": str(manifest.get("export_id") or ""),
        }
        lineage_ok = model.get("lineage") == expected_lineage
        checks.append(
            {"check": "drawing_set_lineage", "pass": lineage_ok}
        )
        if not lineage_ok:
            errors.append("Drawing set lineage does not match DXF manifest")
        if devices_out is not None and model_hash_ok and lineage_ok:
            composition = model.get("composition")
            devices = composition.get("devices") if isinstance(composition, dict) else None
            if isinstance(devices, list):
                devices_out.extend(d for d in devices if isinstance(d, dict))
        if validation is not None and model.get("validation") != validation:
            errors.append("Drawing set validation proof differs from model payload")
        if source_map is not None and model.get("source_map") != source_map:
            errors.append("Drawing set source map proof differs from model payload")
        composition = model.get("composition") or {}
        shafts = composition.get("stair_shafts") or ([composition["stair_shaft"]] if composition.get("stair_shaft") else [])
        if any((shaft.get("properties") or {}).get("stair_geometry") is not None for shaft in shafts):
            import ezdxf

            stair_errors = []
            try:
                for floor in manifest.get("floors", []):
                    document = ezdxf.read(StringIO(bundle[floor["dxf_file"]].decode("utf-8", errors="strict")))
                    stair_errors.extend(check_stair_plan_ink(
                        document, shafts, floor_number=int(floor["floor_number"]),
                        scale=float(floor["drawing_scale"].split(":")[1]),
                    ))
                registry = manifest.get("cad_package_contract") or {}
                rotation = 0.0
                if registry:
                    path = registry["proofs"]["package_contract"]
                    contract_bytes = bundle[path]
                    if hashlib.sha256(contract_bytes).hexdigest() != registry["proof_hashes"]["package_contract"]:
                        raise ValueError("stair coordinate contract hash mismatch")
                    contract = json.loads(contract_bytes)
                    rotation = float(contract["coordinate_system"]["building_rotation_deg"])
                for discipline in registry.get("discipline_files", []):
                    document = ezdxf.read(StringIO(bundle[discipline["file_name"]].decode("utf-8", errors="strict")))
                    for sheet in discipline.get("sheets", []):
                        if sheet.get("model_kind") not in {"floor_plan", "power_plan", "sanitary_plan"}:
                            continue
                        stair_errors.extend(check_stair_plan_ink(
                            document, shafts, floor_number=int(sheet["floor_number"]),
                            scale=float(sheet["viewport_scale"].split(":")[1]),
                            sheet_id=sheet["sheet_id"], rotation_deg=rotation,
                            translation=tuple(sheet["presentation_bay_translation_mm"]),
                            active_layers=set(sheet["active_layers"]),
                            source_crop_bounds_mm=(tuple(sheet["viewport_crop_bounds_mm"])
                                if sheet.get("viewport_crop_mode") else None),
                        ))
            except (ezdxf.DXFError, KeyError, TypeError, ValueError, UnicodeDecodeError) as exc:
                stair_errors.append(f"CAD_STAIR_PLAN: unable to verify delivered geometry: {exc}")
            checks.append({"check": "stair_visible_source_parity", "pass": not stair_errors,
                           "errors": stair_errors})
            errors.extend(stair_errors)

    if validation is not None:
        status = validation.get("status")
        validation_ok = status in {"PASS", "PASS_WITH_WARNINGS"} and not validation.get("errors")
        checks.append(
            {
                "check": "drawing_set_validation",
                "status": status,
                "pass": validation_ok,
            }
        )
        if not validation_ok:
            errors.append("Drawing set validation did not pass before rendering")

    if source_map is not None:
        entries = source_map.get("entries")
        count_ok = (
            source_map.get("schema") == "scaffold.drawing_set_source_map/1"
            and isinstance(entries, list)
            and source_map.get("entry_count") == len(entries)
            and len(entries) > 0
        )
        checks.append(
            {"check": "drawing_set_source_map", "pass": count_ok}
        )
        if not count_ok:
            errors.append("Drawing set source map is incomplete")
        target_errors = _drawing_source_target_errors(model, entries)
        checks.append({"check": "drawing_set_source_map_targets", "pass": not target_errors,
                       "errors": target_errors})
        errors.extend(target_errors)
    return checks, errors


def _drawing_source_target_errors(model: dict | None, entries: object) -> list[str]:
    """Independently bind delivered map paths to delivered instance IDs."""
    composition = model.get("composition") if isinstance(model, dict) else None
    if not isinstance(composition, dict) or not isinstance(entries, list):
        return ["Drawing set source map targets require a model and entry list"]
    expected: dict[str, tuple[str, str]] = {}

    def add_rows(
        prefix: str, rows: object, kind: str, id_keys: tuple[str, ...],
        fallback: str = "", *, require_identity: bool = False,
    ) -> None:
        if not isinstance(rows, list):
            raise ValueError(f"{prefix} must be a list")
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ValueError(f"{prefix}[{index}] must be a mapping")
            identity = next((str(row[key]) for key in id_keys if row.get(key)), "")
            if not identity:
                if require_identity:
                    raise ValueError(f"{prefix}[{index}] must carry its source identity")
                identity = f"{fallback or kind}-{index + 1}"
            expected[f"{prefix}[{index}]"] = (kind, identity)

    try:
        floors = composition.get("floors", [])
        if not isinstance(floors, list):
            raise ValueError("floors must be a list")
        for index, floor in enumerate(floors):
            if not isinstance(floor, dict):
                raise ValueError(f"floors[{index}] must be a mapping")
            prefix = f"dxf_composition.floors[{index}]"
            expected[prefix] = ("floor", str(floor.get("floor_id") or ""))
            for collection, kind in (("rooms", "room"), ("wall_segments", "wall"), ("openings", "opening")):
                add_rows(f"{prefix}.{collection}", floor.get(collection, []), kind, ("id",),
                         f"floor-{floor.get('floor_number')}-{kind}")
        for collection, kind, keys in (
            ("devices", "electrical_device", ("id", "route_id")),
            ("fixtures", "sanitary_fixture", ("fixture_id", "route_id")),
            ("routes", "sanitary_route", ("source_route_id", "route_id")),
            ("stair_shafts", "stair_shaft", ("id", "route_id")),
            ("columns", "structural_column", ("id", "route_id")),
            ("section_lines", "section_line", ("section_id",)),
        ):
            add_rows(f"dxf_composition.{collection}", composition.get(collection, []), kind, keys)
        if "structural_v2" in composition:
            civil_v2 = composition["structural_v2"]
            if not isinstance(civil_v2, dict):
                raise ValueError("structural_v2 must be a mapping")
            for collection, kind, key in STRUCTURAL_V2_SOURCE_COLLECTIONS:
                if collection == "ring_beams" and collection not in civil_v2:
                    continue
                add_rows(
                    f"dxf_composition.structural_v2.{collection}", civil_v2.get(collection),
                    kind, (key,), require_identity=True,
                )
        from app.services.generators.roof_drainage_model import validate_roof_drainage_layout

        roof = composition.get("roof") or {}
        if not isinstance(roof, dict) or not isinstance(roof.get("planes", []), list):
            raise ValueError("roof planes must be a list")
        for plane_index, plane in enumerate(roof.get("planes", [])):
            if not isinstance(plane, dict):
                raise ValueError(f"roof.planes[{plane_index}] must be a mapping")
            from app.services.generators.roof_structure_model import validate_roof_structure_layout
            from app.services.generators.roof_bearing_model import validate_roof_bearings

            structure = validate_roof_structure_layout(plane)
            bearings = validate_roof_bearings(plane, structure, composition)
            if structure is not None:
                prefix = f"dxf_composition.roof.planes[{plane_index}].properties"
                for collection, kind, identities in (
                    ("structure_layout.members", "roof_member", tuple(member.id for member in structure.members)),
                    ("structure_bearings.bearings", "roof_bearing", tuple(bearing.id for bearing in bearings)),
                ):
                    for index, identity in enumerate(identities):
                        expected[f"{prefix}.{collection}[{index}]"] = (kind, f"{structure.roof_plane_id}:{identity}")
            drainage = validate_roof_drainage_layout(plane)
            if drainage is None:
                continue
            layout = plane["properties"]["drainage_layout"]
            for kind, collection in (("gutter", "gutters"), ("outlet", "outlets"), ("flow_path", "flow_paths")):
                for index, item in enumerate(layout[collection]):
                    path = f"dxf_composition.roof.planes[{plane_index}].properties.drainage_layout.{collection}[{index}]"
                    expected[path] = (f"roof_drainage_{kind}", f"{drainage.roof_plane_id}:{item['id']}")
    except (TypeError, ValueError) as exc:
        return [f"Drawing set source map target inventory invalid: {exc}"]
    errors: list[str] = []
    seen: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"Drawing set source map target entry {index} is not a mapping")
            continue
        path = str(entry.get("source_path") or "")
        actual = (str(entry.get("entity_type") or ""), str(entry.get("entity_id") or ""))
        if path in seen or expected.get(path) != actual:
            errors.append(f"Drawing set source map target {path}: expected {expected.get(path)}, got {actual}"
                          + (" (duplicate path)" if path in seen else ""))
        seen.add(path)
    for path in sorted(expected.keys() - seen):
        errors.append(f"Drawing set source map target missing: {path} / {expected[path]}")
    return errors
