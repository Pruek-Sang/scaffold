"""Source-driven auxiliary architectural views for the editable DXF package.

These contributors only translate persisted/Brief-derived geometry into CAD
entities.  They never upgrade preliminary geometry to engineer-verified data.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from ezdxf import bbox
from ezdxf.entities import MText, Text
from ezdxf.enums import TextEntityAlignment
from ezdxf.layouts import Modelspace
from ezdxf.math import Vec2
from shapely.affinity import translate
from shapely.geometry.base import BaseGeometry

from app.services.generators.base import (
    DXFDeviceInput,
    DXFFloorInput,
    DXFRoofInput,
    DXFRouteInput,
    DXFSiteBoundaryInput,
)
from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD,
    RCP_BASELINE_NOTE, RCP_FINISH_GAP_NOTE, RCP_FINISH_EXPLICIT_NOTE,
    canonical_sanitary_pipe_type,
    xdata_strings,
)
from app.services.generators.dxf_instance_attributes import RCP_DEVICE_ATTRS, add_properties, place_symbol
from app.services.generators.electrical_models import ElectricalTopologyModel
from app.services.generators.electrical_sld_presentation import position_sld_notes
from app.services.generators.ceiling_finish_model import validate_ceiling_finishes, finish_grid_segments
from app.services.generators.electrical_symbol_registry import (
    DXF_SYMBOL_UNIT_MM,
    get_electrical_symbol,
    lighting_plan_device_kind,
)
from app.services.generators.geometry_loader import validate_frozen_roof_geometry
from app.services.calculators.roof_geometry import DECLARED_ROOF_SOLVERS
from app.services.generators.roof_material_presentation import fit_declared_roof_slope_arrow
from app.services.calculators.roof_coverage_source import NOTE as ROOF_COVERAGE_NOTE, OUTLINE as ROOF_COVERAGE_OUTLINE
from app.services.calculators.roof_coverage_source import read_roof_storey_coverage
from app.services.generators.rcp_control_geometry import (
    CONTROL_RECIPE, DOOR_CONTROL_RECIPE, RCP_LIGHT_RADIUS_MM, RCP_SWITCH_RADIUS_MM,
    control_curve_vertices, saved_control_vertices,
)
from app.services.generators.roof_material_presentation import (
    RECIPE_VERSION, make_roof_covering_hatch, roof_covering_note, roof_plan_material_visibility,
)
from app.services.generators.roof_sheet_review import review_text, roof_sheet_review
from app.services.generators.roof_drainage_model import (
    effective_roof_gap_codes,
    HYDRAULICS_SOURCE_PATH,
    OUTLET_CAPACITY_MARKER,
    PLAN_SCOPE,
    RoofDrainageHydraulics,
    RoofDrainageLayout,
    RoofFlowPath,
    outlet_capacity_note_lines,
    roof_structure_preliminary_complete,
    validate_roof_drainage_hydraulics,
    validate_roof_drainage_layout,
)
from app.services.generators.roof_structure_model import (
    ROOF_MEMBER_AXIS,
    SOURCE_PATH as ROOF_STRUCTURE_SOURCE_PATH,
    RoofStructureLayout,
    validate_roof_structure_layout,
)


@dataclass(frozen=True)
class ArchitecturalSheetView:
    """Paper-space contract for a model-space auxiliary view."""

    layout_name: str
    drawing_title: str
    sheet_number: str
    bounds: tuple[float, float, float, float]
    entity_count: int
    source_status: str
    source_refs: tuple[str, ...]
    model_kind: str
    dimension_sources: tuple[dict[str, Any], ...] = ()


def _value(item: object, key: str, default: object = None) -> object:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _number(value: object, default: float = 0.0) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return default
    return default


def _integer(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


_SLD_EXACT_FIELDS = (
    "circuit_id",
    "description",
    "load_type",
    "phase",
    "poles",
    "load_va",
    "demand_load_va",
    "current_a",
    "breaker_type",
    "breaker_a",
    "ic_ka",
    "wire_size_mm2",
    "conductor_count",
    "ground_wire_mm2",
    "wire_label",
    "conduit_label",
    "conduit_size_mm",
    "route_length_m",
    "voltage_drop_pct",
    "rcd_type",
    "requires_rcd",
)


def _electrical_sld_positions(
    topology: ElectricalTopologyModel,
    *,
    offset_x: float,
    offset_y: float,
) -> dict[str, tuple[float, float]]:
    """Lay out topology only; all electrical values stay calculation-owned."""

    # The surge device stands on the bus like one more way, after the last circuit.
    ways = len(topology.circuits) + any(device.device_id == "SPD" for device in topology.devices)
    circuit_columns = max(1, min(11, ways))
    circuit_rows = max(1, (ways + circuit_columns - 1) // circuit_columns)
    circuit_spacing_mm = 5000.0
    # A row must clear the plotted four-line terminal label above the next
    # row's breaker caption after 2.5 mm text normalization.
    circuit_row_spacing_mm = 13000.0
    branch_start_x = offset_x + 7500.0
    panel_x = offset_x + 1200.0
    panel_y = offset_y + 12000.0 + (circuit_rows - 1) * circuit_row_spacing_mm
    positions: dict[str, tuple[float, float]] = {}
    for index, device_id in enumerate(
        ("UTILITY", "INCOMING-FUSE", "METER", "CT", "MAIN-BREAKER")
    ):
        positions[device_id] = (panel_x, panel_y + 8500.0 - index * 1700.0)
    positions["PANEL-BUS"] = (panel_x, panel_y)
    positions.update(
        {
            "PHASE-INDICATOR": (panel_x + 2200.0, panel_y + 1000.0),
            "NEUTRAL-BUS": (panel_x, panel_y - 2800.0),
            "GROUND-BUS": (panel_x + 1800.0, panel_y - 2800.0),
            "EARTH": (panel_x + 1800.0, panel_y - 4400.0),
        }
    )

    for index, circuit in enumerate(topology.circuits):
        row, column = divmod(index, circuit_columns)
        x = branch_start_x + column * circuit_spacing_mm
        breaker_y = panel_y - 2500.0 - row * circuit_row_spacing_mm
        positions[f"BREAKER-{circuit.circuit_id}"] = (x, breaker_y)
        if circuit.has_separate_rcd:
            positions[f"RCD-{circuit.circuit_id}"] = (x, breaker_y - 1800.0)
            load_y = breaker_y - 4200.0
        else:
            load_y = breaker_y - 3000.0
        positions[f"LOAD-{circuit.circuit_id}"] = (x, load_y)
    if ways > len(topology.circuits):
        row, column = divmod(ways - 1, circuit_columns)
        x = branch_start_x + column * circuit_spacing_mm
        breaker_y = panel_y - 2500.0 - row * circuit_row_spacing_mm
        positions["SPD-BREAKER"] = (x, breaker_y)
        positions["SPD"] = (x, breaker_y - 3000.0)

    solar_device_ids = [
        device.device_id
        for device in topology.devices
        if device.device_id.startswith("PV-")
    ]
    if solar_device_ids:
        solar_step = 5000.0
        branch_end_x = branch_start_x + (circuit_columns - 1) * circuit_spacing_mm
        solar_start_x = max(
            branch_start_x,
            branch_end_x - (len(solar_device_ids) - 1) * solar_step,
        )
        for index, device_id in enumerate(solar_device_ids):
            positions[device_id] = (
                solar_start_x + index * solar_step,
                panel_y + 5000.0,
            )
    return positions


def _electrical_port_point(
    position: tuple[float, float],
    semantic_type: str,
    port_name: str,
) -> tuple[float, float]:
    definition = get_electrical_symbol(semantic_type)
    port = next((item for item in definition.ports if item.name == port_name), None)
    if port is None:
        raise ValueError(f"{semantic_type} has no port {port_name!r}")
    return (
        position[0] + port.x * DXF_SYMBOL_UNIT_MM,
        position[1] + port.y * DXF_SYMBOL_UNIT_MM,
    )


def _orthogonal_connection_points(
    start: tuple[float, float],
    end: tuple[float, float],
) -> list[tuple[float, float]]:
    if abs(start[0] - end[0]) < 0.001 or abs(start[1] - end[1]) < 0.001:
        return [start, end]
    middle_y = (start[1] + end[1]) / 2.0
    return [start, (start[0], middle_y), (end[0], middle_y), end]


def _electrical_device_marker(semantic_type: str) -> str:
    return f"E_SLD_{semantic_type.upper()}"


def draw_electrical_sld_view(
    msp: Modelspace,
    topology: ElectricalTopologyModel,
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
) -> ArchitecturalSheetView:
    """Render one editable SLD sheet from the shared topology and symbol ports."""

    layout_name = "E-SLD"
    topology_payload = topology.to_payload()
    model_hash = str(topology_payload["model_hash"])
    positions = _electrical_sld_positions(
        topology,
        offset_x=offset_x,
        offset_y=offset_y,
    )
    devices_by_id = {device.device_id: device for device in topology.devices}
    entity_count = 0
    rendered_entities: list[Any] = []

    for device in topology.devices:
        position = positions.get(device.device_id)
        if position is None:
            raise ValueError(f"Missing E-SLD position for {device.device_id}")
        definition = get_electrical_symbol(device.semantic_type)
        source_ref = device.source_ref if isinstance(device.source_ref, dict) else {}
        values = [
            _electrical_device_marker(device.semantic_type),
            f"sheet_layout={layout_name}",
            f"topology_device_id={device.device_id}",
            f"semantic_type={device.semantic_type}",
            f"port_names={','.join(port.name for port in definition.ports)}",
            f"source_status={device.source_status}",
            "source_table=scaffold.electrical_topology_model",
            f"source_id={device.device_id}",
            f"source_model_hash={model_hash}",
            f"calculation_source_path={source_ref.get('source_path', '')}",
            *(
                f"{field_name}={device.attributes.get(field_name, '')}"
                for field_name in _SLD_EXACT_FIELDS
            ),
            audit_tag,
        ]
        layer = "E-CIRC" if device.semantic_type == "future_connection" else "E-PANEL"
        insert = msp.add_blockref(
            definition.dxf_block_name,
            position,
            dxfattribs={
                "layer": layer,
                "linetype": "DASHED"
                if device.semantic_type == "future_connection"
                else "BYLAYER",
            },
        )
        insert.set_xdata(APPID_SCAFFOLD, xdata_strings(*values))
        rendered_entities.append(insert)
        entity_count += 1

        label_text = device.label
        label_zone_width = 2800.0
        label_zone_height = 900.0
        label: Any
        if device.semantic_type == "branch_breaker":
            label_text = (
                f"{device.attributes.get('circuit_id', '')} | "
                f"{device.attributes.get('phase', '')} | "
                f"{device.attributes.get('poles', '')}P "
                f"{device.attributes.get('breaker_a', '')}AT | "
                f"IC {device.attributes.get('ic_ka', '')}kA"
            )
        elif device.semantic_type == "surge_breaker":
            label_text = str(device.label).replace("CB SPD ", "CB SPD / ")
        elif device.semantic_type == "surge_protection":
            label_text = (
                f"{device.label} / {device.attributes['type']} / Imax {device.attributes['imax_ka']}kA / "
                f"Up {device.attributes['up_kv']}kV / PE TO G BUS"
            )
        elif device.semantic_type == "load_terminal":
            label_text = (
                f"{device.attributes.get('description', device.label)} | "
                f"{device.attributes.get('load_va', '')}VA | "
                f"{device.attributes.get('wire_label', '')} | "
                f"{device.attributes.get('conduit_label', '')}"
            )
        if device.semantic_type == "branch_breaker":
            label = msp.add_mtext(
                (
                    f"{device.attributes.get('circuit_id', '')} / "
                    f"{device.attributes.get('phase', '')}"
                    "\\P"
                    f"{device.attributes.get('poles', '')}P "
                    f"{device.attributes.get('breaker_a', '')}AT"
                    "\\P"
                    f"IC {device.attributes.get('ic_ka', '')}kA"
                ),
                dxfattribs={
                    "layer": "E-TEXT",
                    "char_height": 220.0,
                    "width": 4000.0,
                },
            )
            label.set_location((position[0] + 500.0, position[1] + 1500.0))
            label_zone_width = 4000.0
            label_zone_height = 2800.0
        elif device.semantic_type == "load_terminal":
            label = msp.add_mtext(
                (
                    f"{device.attributes.get('description', device.label)}"
                    "\\P"
                    f"{device.attributes.get('load_va', '')}VA"
                    "\\P"
                    f"{device.attributes.get('wire_label', '')}"
                    "\\P"
                    f"{device.attributes.get('conduit_label', '')}"
                ),
                dxfattribs={
                    "layer": "E-TEXT",
                    "char_height": 220.0,
                    "width": 4000.0,
                },
            )
            label.set_location((position[0] + 500.0, position[1] + 800.0))
            label_zone_width = 4000.0
            label_zone_height = 5500.0
        elif device.semantic_type in {"surge_breaker", "surge_protection"}:
            label = msp.add_mtext(
                label_text.replace(" / ", "\\P"),
                dxfattribs={"layer": "E-TEXT", "char_height": 220.0, "width": 4000.0},
            )
            below = device.semantic_type == "surge_protection"
            label.set_location((position[0] + 500.0, position[1] + (800.0 if below else 1500.0)))
            label_zone_width = 4000.0
            label_zone_height = 3500.0 if below else 2800.0
        elif device.semantic_type == "rcd":
            label_text = str(device.attributes.get("rcd_type") or "RCD 30mA")
            label = msp.add_mtext(
                label_text,
                dxfattribs={
                    "layer": "E-TEXT",
                    "char_height": 220.0,
                    "width": 4000.0,
                },
            )
            # Keep the RCD caption below the breaker data band after all SLD
            # text is normalized to the 2.5 mm plotted minimum.
            label.set_location((position[0] + 500.0, position[1]))
            label_zone_width = 4000.0
            label_zone_height = 1800.0
        elif device.semantic_type in {
            "future_connection",
            "pv_array",
            "dc_isolator",
            "inverter",
            "ac_isolator",
            "pv_protection",
        }:
            label = msp.add_mtext(
                str(label_text).replace(" / ", "\\P"),
                dxfattribs={
                    "layer": "E-TEXT",
                    "char_height": 220.0,
                    "width": 4500.0,
                },
            )
            label.set_location((position[0] - 2100.0, position[1] + 1500.0))
            label_zone_width = 4500.0
            label_zone_height = 3500.0
        else:
            label = msp.add_mtext(
                str(label_text),
                dxfattribs={
                    "layer": "E-TEXT",
                    "char_height": 220.0,
                    "width": 6500.0,
                },
            )
            label_zone_width = 6500.0
            label_zone_height = 2200.0
            label.set_location((position[0] + 400.0, position[1] + 500.0))
            if device.semantic_type == "utility_supply":
                label.dxf.width = 8000.0
                label_zone_width = 8000.0
            elif device.semantic_type == "main_breaker":
                # Unknown device type can wrap below the main: keep its full
                # warning in a separate left band, clear of N/PE/earth labels.
                label.dxf.width = 6500.0
                label.set_location((position[0] - 11500.0, position[1] + 500.0))
                label_zone_width = 6500.0
                label_zone_height = 6000.0
            elif device.semantic_type == "phase_indicator":
                label.dxf.width = 4500.0
                label.set_location((position[0] + 1200.0, position[1] + 1000.0))
                label_zone_width = 4500.0
            elif device.semantic_type == "neutral_bus":
                label.dxf.width = 3500.0
                label.set_location((position[0] - 4000.0, position[1] + 500.0))
                label_zone_width = 3500.0
            elif device.semantic_type == "ground_bus":
                label.dxf.width = 3000.0
                label.set_location((position[0] + 600.0, position[1] - 800.0))
                label_zone_width = 3000.0
            elif device.semantic_type == "earth":
                label.dxf.width = 4500.0
                label.set_location((position[0] - 5000.0, position[1] + 500.0))
                label_zone_width = 4500.0
        label.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "E_SLD_LABEL",
                f"sheet_layout={layout_name}",
                f"topology_device_id={device.device_id}",
                f"semantic_type={device.semantic_type}",
                f"source_id={device.device_id}",
                f"source_model_hash={model_hash}",
                "cad_text_contract=true",
                f"text_zone_width_mm={label_zone_width:g}",
                f"text_zone_height_mm={label_zone_height:g}",
                f"display_text_length={len(str(label_text))}",
                audit_tag,
            ),
        )
        rendered_entities.append(label)
        entity_count += 1

    for connection in topology.connections:
        source = devices_by_id[connection.from_device_id]
        target = devices_by_id[connection.to_device_id]
        start = _electrical_port_point(
            positions[source.device_id],
            source.semantic_type,
            connection.from_port,
        )
        end = _electrical_port_point(
            positions[target.device_id],
            target.semantic_type,
            connection.to_port,
        )
        if (
            source.semantic_type == "panel_bus"
            and target.semantic_type in {"branch_breaker", "surge_breaker"}
        ):
            # Clear of the ground bus, its earth sign and its caption, and short of the first column.
            # A Run from before the surge device keeps the sheet it was issued with.
            trunk_x = (positions[source.device_id][0] + 5_400.0 if "SPD-BREAKER" in positions
                       else start[0] + 2_000.0)
            row_bus_y = end[1] + 2_050.0
            connection_points = [
                start,
                (trunk_x, start[1]),
                (trunk_x, row_bus_y),
                (end[0], row_bus_y),
                end,
            ]
        else:
            connection_points = _orthogonal_connection_points(start, end)
        line = msp.add_lwpolyline(
            connection_points,
            dxfattribs={
                "layer": "E-CIRC",
                "linetype": "DASHED"
                if connection.line_style == "dashed"
                else "BYLAYER",
            },
        )
        line.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "E_SLD_CONNECTION",
                f"sheet_layout={layout_name}",
                f"connection_id={connection.connection_id}",
                f"from_device_id={connection.from_device_id}",
                f"from_port={connection.from_port}",
                f"to_device_id={connection.to_device_id}",
                f"to_port={connection.to_port}",
                f"line_style={connection.line_style}",
                "source_table=scaffold.electrical_topology_model",
                f"source_id={connection.connection_id}",
                f"source_model_hash={model_hash}",
                audit_tag,
            ),
        )
        rendered_entities.append(line)
        entity_count += 1

    min_x = min(position[0] for position in positions.values()) - 1400.0
    min_y = min(position[1] for position in positions.values()) - 1400.0
    max_x = max(position[0] for position in positions.values()) + 3000.0
    max_y = max(position[1] for position in positions.values()) + 1400.0
    note = msp.add_mtext(
        "\\P".join([
            f"{topology.service_type} | CONNECTED {topology.connected_load_va:g} VA | "
            f"DEMAND {topology.demand_load_va:g} VA | "
            "PRELIMINARY ENGINEER BASELINE - VERIFY PROTECTION AND UTILITY APPROVAL",
            *topology.summary_note_messages.values(),
            *topology.solar_limitation_messages,
        ]),
        dxfattribs={
            "layer": "E-TEXT",
            "char_height": 220.0,
            "width": max(max_x - min_x, 10_000.0),
        },
    )
    note.set_location((min_x, max_y))
    note.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            "E_SLD_NOTE",
            f"sheet_layout={layout_name}",
            f"phase_count={topology.phase_count}",
            f"panel_id={topology.panel_id}",
            f"source_id={topology.panel_id}",
            f"source_model_hash={model_hash}",
            audit_tag,
        ),
    )
    rendered_entities.append(note)
    entity_count += 1
    # Standalone DXF views may be read before any paper-space normalization.
    position_sld_notes(rendered_entities, gap=2.0 * note.dxf.char_height)

    rendered_extents = bbox.extents(rendered_entities, fast=True)
    if rendered_extents.has_data:
        min_x = min(min_x, float(rendered_extents.extmin.x))
        min_y = min(min_y, float(rendered_extents.extmin.y))
        max_x = max(max_x, float(rendered_extents.extmax.x))
        max_y = max(max_y, float(rendered_extents.extmax.y))

    return ArchitecturalSheetView(
        layout_name=layout_name,
        drawing_title="ELECTRICAL SINGLE LINE DIAGRAM",
        sheet_number="E1-01",
        bounds=(min_x, min_y, max_x, max_y + 4_000.0),
        entity_count=entity_count,
        source_status=topology.source_status,
        source_refs=tuple(
            [f"topology_model_hash:{model_hash}"]
            + [f"topology_device:{device.device_id}" for device in topology.devices]
            + [
                f"topology_connection:{connection.connection_id}"
                for connection in topology.connections
            ]
        ),
        model_kind="electrical_single_line_diagram",
    )


def _vertical_riser_floors(route: DXFRouteInput) -> tuple[int, int] | None:
    """Return the persisted inter-floor span for a sanitary riser."""
    start_floor = _integer(route.start_floor_number)
    end_floor = _integer(route.end_floor_number)
    direction = (route.direction_label or "").strip().lower()
    if direction != "vertical riser" or start_floor is None or end_floor is None:
        return None
    if start_floor == end_floor:
        return None
    return (min(start_floor, end_floor), max(start_floor, end_floor))


def _sanitary_sheet_status(routes: list[DXFRouteInput]) -> str:
    statuses = {(route.source_status or "needs_data").lower() for route in routes}
    if statuses and statuses <= {"verified", "engineer_verified"}:
        return "verified"
    if statuses and statuses <= {
        "verified",
        "engineer_verified",
        "preliminary",
        "derived_preliminary",
        "profile_default",
        "calculated",
        "user_provided",
    }:
        return "preliminary"
    return "needs_data"


def _room_points(room: object) -> list[tuple[float, float]]:
    vertices = _value(room, "boundary_vertices", []) or []
    points: list[tuple[float, float]] = []
    if isinstance(vertices, Iterable) and not isinstance(vertices, (str, bytes)):
        for vertex in vertices:
            if isinstance(vertex, dict):
                points.append(
                    (
                        _number(vertex.get("x_mm", vertex.get("x", 0.0))),
                        _number(vertex.get("y_mm", vertex.get("y", 0.0))),
                    )
                )
            elif isinstance(vertex, (list, tuple)) and len(vertex) >= 2:
                points.append((_number(vertex[0]), _number(vertex[1])))
    if len(points) >= 3:
        return points

    width_m = _number(_value(room, "width_m", _value(room, "width", 0.0)))
    length_m = _number(_value(room, "length_m", _value(room, "length", 0.0)))
    if width_m <= 0 or length_m <= 0:
        return []
    x_mm = _number(_value(room, "x", 0.0)) * 1000.0
    y_mm = _number(_value(room, "y", 0.0)) * 1000.0
    return [
        (x_mm, y_mm),
        (x_mm + width_m * 1000.0, y_mm),
        (x_mm + width_m * 1000.0, y_mm + length_m * 1000.0),
        (x_mm, y_mm + length_m * 1000.0),
    ]


def _bounds(points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    return (
        min(point[0] for point in points),
        min(point[1] for point in points),
        max(point[0] for point in points),
        max(point[1] for point in points),
    )


def _point_in_polygon(
    point: tuple[float, float], polygon: list[tuple[float, float]]
) -> bool:
    x, y = point
    inside = False
    previous = polygon[-1]
    for current in polygon:
        x1, y1 = previous
        x2, y2 = current
        crosses = (y1 > y) != (y2 > y)
        if crosses:
            intersection_x = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < intersection_x:
                inside = not inside
        previous = current
    return inside


def _scanline_segments(
    polygon: list[tuple[float, float]],
    coordinate: float,
    *,
    vertical: bool,
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    intersections: list[float] = []
    previous = polygon[-1]
    for current in polygon:
        px, py = previous
        cx, cy = current
        start = px if vertical else py
        end = cx if vertical else cy
        if min(start, end) <= coordinate < max(start, end) and start != end:
            ratio = (coordinate - start) / (end - start)
            other = py + ratio * (cy - py) if vertical else px + ratio * (cx - px)
            intersections.append(other)
        previous = current
    intersections.sort()
    segments = []
    for index in range(0, len(intersections) - 1, 2):
        first = intersections[index]
        second = intersections[index + 1]
        if vertical:
            segments.append(((coordinate, first), (coordinate, second)))
        else:
            segments.append(((first, coordinate), (second, coordinate)))
    return segments


def _add_light_symbol(
    msp: Modelspace,
    point: tuple[float, float],
    label: str,
    xdata: list[tuple[int, str]],
) -> int:
    x, y = point
    symbol = place_symbol(msp, "SC_E_RCP_LIGHT", [
        ("circle", point, RCP_LIGHT_RADIUS_MM),
        ("line", (x - 85.0, y - 85.0), (x + 85.0, y + 85.0)),
        ("line", (x - 85.0, y + 85.0), (x + 85.0, y - 85.0)),
    ], point, layer="E-LIGHT", xdata=xdata)
    add_properties(symbol, RCP_DEVICE_ATTRS, xdata, 2 * RCP_LIGHT_RADIUS_MM, 2 * RCP_LIGHT_RADIUS_MM)
    escaped = label.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
    text = msp.add_mtext(get_electrical_symbol("lighting_fixture").label + r"\P" + escaped,
                         dxfattribs={"layer": "E-TEXT", "char_height": 150.0})
    text.set_location(Vec2(x + 160.0, y + 100.0))
    text.set_xdata(APPID_SCAFFOLD, xdata)
    return 2


def _device_properties(device: DXFDeviceInput) -> dict[str, object]:
    return device.properties if isinstance(device.properties, dict) else {}


def _is_switch(device: DXFDeviceInput) -> bool:
    return lighting_plan_device_kind(device.device_type) == "switch"


def _controlled_device_ids(device: DXFDeviceInput) -> list[str]:
    properties = _device_properties(device)
    raw = properties.get("controlled_device_ids", properties.get("controls", properties.get("controlled_devices", [])))
    if not isinstance(raw, list):
        raise ValueError("RCP_CONTROL_SOURCE_NEEDS_DATA")
    result = [str(value) for value in raw]
    if len(result) != len(set(result)):
        raise ValueError("RCP_CONTROL_DUPLICATE_SOURCE")
    return result


def _add_switch_symbol(
    msp: Modelspace,
    point: tuple[float, float],
    label: str,
    xdata: list[tuple[int, str]],
) -> int:
    x, y = point
    symbol = place_symbol(msp, "SC_E_RCP_SWITCH", [
        ("circle", point, RCP_SWITCH_RADIUS_MM),
        ("line", (x - 70.0, y - 70.0), (x + 70.0, y + 70.0)),
    ], point, layer="E-POWER", xdata=xdata)
    add_properties(symbol, RCP_DEVICE_ATTRS, xdata, 2 * RCP_SWITCH_RADIUS_MM, 2 * RCP_SWITCH_RADIUS_MM)
    escaped = label.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
    text = msp.add_mtext("Switch" + r"\P" + escaped,
                         dxfattribs={"layer": "E-TEXT", "char_height": 150.0})
    text.set_location(Vec2(x + 145.0, y - 45.0))
    text.set_xdata(APPID_SCAFFOLD, xdata)
    return 2


def _add_measurement_annotation(
    msp: Modelspace,
    *,
    start: tuple[float, float],
    end: tuple[float, float],
    label: str,
    layer: str,
    xdata: list[tuple[int, str]],
    text_height: float = 130.0,
) -> int:
    line = msp.add_line(start, end, dxfattribs={"layer": layer})
    line.set_xdata(APPID_SCAFFOLD, xdata)
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length = max(math.hypot(dx, dy), 1.0)
    normal = (-dy / length * 90.0, dx / length * 90.0)
    for point in (start, end):
        tick = msp.add_line(
            (point[0] - normal[0], point[1] - normal[1]),
            (point[0] + normal[0], point[1] + normal[1]),
            dxfattribs={"layer": layer},
        )
        tick.set_xdata(APPID_SCAFFOLD, xdata)
    # Keep the readable direction and label side stable when endpoints reverse.
    rotation = math.degrees(math.atan2(dy, dx)) % 180.0
    if rotation > 90.0:
        rotation -= 180.0
    radians = math.radians(rotation)
    text = msp.add_text(
        label,
        dxfattribs={"layer": layer, "height": text_height, "rotation": rotation},
    )
    text.set_placement(
        Vec2(
            (start[0] + end[0]) / 2.0 - math.sin(radians) * text_height,
            (start[1] + end[1]) / 2.0 + math.cos(radians) * text_height,
        ),
        align=TextEntityAlignment.CENTER,
    )
    text.set_xdata(APPID_SCAFFOLD, xdata)
    return 4


def _rcp_light_source_fields(device: DXFDeviceInput) -> list[str]:
    fields = (
        "circuit_no", "description", "load_type", "phase", "poles", "breaker_a",
        "breaker_type", "ic_ka", "wire_size_mm2", "conductor_count", "ground_wire_mm2",
        "wire_label", "conduit_label", "conduit_size_mm", "load_va", "demand_load_va",
        "demand_factor", "current_a", "route_length_m", "voltage_drop_pct", "rcd_type",
        "requires_rcd", "source_status",
    )
    source_ref = device.source_ref if isinstance(device.source_ref, dict) else {}
    return [f"{name}={getattr(device, name) if getattr(device, name) is not None else ''}"
            for name in fields] + [
        f"source_table={source_ref.get('source_table', '')}",
        f"source_id={source_ref.get('source_id', device.circuit_id or '')}",
        f"source_model_hash={source_ref.get('source_model_hash', '') or ''}",
    ]


def _stair_device_polygon(floor: DXFFloorInput, device: DXFDeviceInput, stair_sources: list[dict]) -> list[tuple[float, float]]:
    from app.services.stair_surface_source import validate_stair_surfaces

    shafts = [shaft for shaft in stair_sources
              if str(shaft.get("id")) == device.properties.get("stair_shaft_id")]
    if len(shafts) != 1 or device.room_id is not None:
        raise ValueError("RCP_STAIR_SOURCE_NEEDS_DATA")
    shaft = shafts[0]
    geometry = shaft.get("properties", {}).get("stair_geometry", {})
    source = validate_stair_surfaces(shaft, bottom_level_mm=geometry.get("bottom_level_mm"),
                                    top_level_mm=geometry.get("top_level_mm"))
    if (source is None or source["geometry_sha256"] != device.properties.get("stair_geometry_sha256")
            or not device.properties.get("control_group_id")):
        raise ValueError("RCP_STAIR_SOURCE_CONFLICT")
    landings = [row for row in source["landings"]
                if row["id"] == device.properties.get("landing_id") and row["role"] == "floor_access"]
    if len(landings) != 1 or not math.isclose(float(landings[0]["level_mm"]), floor.level_z_mm, abs_tol=.001):
        raise ValueError("RCP_STAIR_LANDING_FLOOR_CONFLICT")
    polygon = [(float(point[0]), float(point[1])) for point in landings[0]["vertices_mm"]]
    if not _point_in_polygon((device.x_mm, device.y_mm), polygon):
        raise ValueError("RCP_STAIR_ANCHOR_OUTSIDE_LANDING")
    return polygon


def _rcp_devices_for_floor(
    floor: DXFFloorInput, devices: list[DXFDeviceInput],
    room_polygons: Sequence[tuple[object, object, list[tuple[float, float]]]],
    stair_sources: list[dict] | None = None,
) -> list[DXFDeviceInput]:
    placeable = [device for device in devices if lighting_plan_device_kind(device.device_type)]
    by_id = {str(device.id): device for device in placeable}
    if len(by_id) != len(placeable):
        raise ValueError("RCP_DEVICE_ID_CONFLICT")
    polygons = {str(room_id): polygon for room_id, _name, polygon in room_polygons}
    if len(polygons) != len(room_polygons) or not all(polygons):
        raise ValueError("RCP_ROOM_ID_CONFLICT")
    selected: list[DXFDeviceInput] = []
    for device in placeable:
        if device.properties.get("stair_shaft_id"):
            shafts = [shaft for shaft in stair_sources or []
                      if str(shaft.get("id")) == device.properties["stair_shaft_id"]]
            if (len(shafts) != 1 or device.floor_number not in (
                    shafts[0]["bottom_floor_number"], shafts[0]["top_floor_number"])):
                raise ValueError("RCP_STAIR_FLOOR_SOURCE_CONFLICT")
            if device.floor_number == floor.floor_number:
                _stair_device_polygon(floor, device, stair_sources or [])
                selected.append(device)
            continue
        room_id = str(device.room_id or "")
        if not room_id or (room_id not in polygons and device.floor_number == floor.floor_number):
            raise ValueError("RCP_DEVICE_ROOM_NEEDS_DATA")
        if room_id not in polygons:
            continue
        if device.floor_number is not None and device.floor_number != floor.floor_number:
            raise ValueError("RCP_DEVICE_FLOOR_CONFLICT")
        point = (device.x_mm, device.y_mm)
        polygon = polygons[room_id]
        on_boundary = False
        # Wall-hosted points may lie on the room edge, within export tolerance.
        # The entrance light hangs on the outer face of the front wall of the room that owns it.
        reach = 400.0 if (device.mounting == "wall" and not _is_switch(device)
                          and device.properties.get("placement_basis") == "scaffold.entry_light/1") else 1.0
        for start, end in zip(polygon, polygon[1:] + polygon[:1]):
            dx, dy = end[0] - start[0], end[1] - start[1]
            length_squared = dx * dx + dy * dy
            ratio = min(1.0, max(0.0, ((point[0] - start[0]) * dx
                                      + (point[1] - start[1]) * dy) / length_squared)) if length_squared else 0.0
            if math.dist(point, (start[0] + ratio * dx, start[1] + ratio * dy)) <= reach:
                on_boundary = True
                break
        if (not all(math.isfinite(value) for value in point)
                or not (_point_in_polygon(point, polygon) or on_boundary)):
            raise ValueError("RCP_DEVICE_ANCHOR_OUTSIDE_SOURCE_ROOM")
        selected.append(device)
    for switch in selected:
        if not _is_switch(switch):
            continue
        controls = _controlled_device_ids(switch)
        for controlled_id in controls:
            target = by_id.get(str(controlled_id))
            if target is None or lighting_plan_device_kind(target.device_type) != "lighting_fixture":
                raise ValueError("RCP_CONTROL_DEVICE_NEEDS_DATA")
            if switch.properties.get("stair_shaft_id"):
                if (target.circuit_id != switch.circuit_id
                        or any(target.properties.get(key) != switch.properties.get(key)
                               for key in ("stair_shaft_id", "control_group_id", "stair_geometry_sha256"))):
                    raise ValueError("RCP_STAIR_CONTROL_SCOPE_CONFLICT")
                continue
            if str(target.room_id or "") not in polygons:
                raise ValueError("RCP_CONTROL_FLOOR_NEEDS_DETAIL")
            if str(target.room_id) != str(switch.room_id):
                raise ValueError("RCP_CONTROL_ROOM_CONFLICT")
    return selected


def draw_reflected_ceiling_view(
    msp: Modelspace,
    floor: DXFFloorInput,
    devices: list[DXFDeviceInput],
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
    ceiling_height_m: float | None,
    stair_sources: list[dict] | None = None,
) -> ArchitecturalSheetView | None:
    """Draw an RCP from room geometry and persisted electrical placements."""

    layout_name = f"RCP-F{floor.floor_number}"
    room_polygons = [
        (_value(room, "id", ""), _value(room, "name", "Room"), _room_points(room))
        for room in floor.rooms
    ]
    room_polygons = [item for item in room_polygons if len(item[2]) >= 3]
    if not room_polygons:
        return None

    all_points = [
        point for _room_id, _room_name, polygon in room_polygons for point in polygon
    ]
    min_x, min_y, max_x, max_y = _bounds(all_points)
    all_floor_devices = _rcp_devices_for_floor(floor, devices, room_polygons, stair_sources)
    light_devices = [
        device
        for device in all_floor_devices
        if lighting_plan_device_kind(device.device_type) == "lighting_fixture"
    ]
    switch_devices = [device for device in all_floor_devices if _is_switch(device)]
    # A room outline alone is not an RCP. Omit the sheet until the upstream
    # electrical placement model supplies editable fixture or switch sources.
    if not light_devices and not switch_devices:
        return None
    entity_count = 0
    missing_light_room_count = 0
    finishes = validate_ceiling_finishes([floor])

    for room_id, room_name, polygon in room_polygons:
        finish = finishes.get(str(room_id))
        shifted = [(x + offset_x, y + offset_y) for x, y in polygon]
        room_xdata = xdata_strings(
            "RCP_ROOM",
            f"sheet_layout={layout_name}",
            f"room_id={room_id}",
            "source_status=preliminary",
            audit_tag,
        )
        boundary = msp.add_lwpolyline(
            shifted, close=True, dxfattribs={"layer": "A-CEIL"}
        )
        boundary.set_xdata(APPID_SCAFFOLD, room_xdata)
        entity_count += 1

        if finish is not None:
            for start, end in finish_grid_segments(finish, polygon):
                line = msp.add_line((start[0] + offset_x, start[1] + offset_y),
                                    (end[0] + offset_x, end[1] + offset_y),
                                    dxfattribs={"layer": "A-CEIL"})
                line.set_xdata(APPID_SCAFFOLD, xdata_strings(
                    "RCP_GRID", f"sheet_layout={layout_name}", *finish.source_tags, audit_tag))
                entity_count += 1

        room_min_x, room_min_y, room_max_x, room_max_y = _bounds(polygon)
        room_lights = [
            device
            for device in light_devices
            if str(device.room_id) == str(room_id)
        ]
        if not room_lights:
            missing_light_room_count += 1
        for device in room_lights:
            entity_count += _add_light_symbol(
                msp,
                (device.x_mm + offset_x, device.y_mm + offset_y),
                device.label or "Source code needs input",
                xdata_strings(
                    "RCP_LIGHT",
                    f"sheet_layout={layout_name}",
                    f"room_id={room_id}",
                    f"device_id={device.id}",
                    f"circuit_id={device.circuit_id or ''}",
                    *_rcp_light_source_fields(device),
                    audit_tag,
                ),
            )

        for field, value, height, inset in (
            ("name", str(room_name), 150.0, 260.0),
            ("ceiling", f"CLG {finish.height_mm / 1000:.2f}m" if finish else
             f"CLG {ceiling_height_m:.2f}m" if ceiling_height_m else "CLG VERIFY", 125.0, 500.0),
        ):
            escaped = value.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
            room_label = msp.add_mtext(
                escaped,
                dxfattribs={"layer": "A-ANNO", "char_height": height,
                            "width": max(room_max_x - room_min_x - 360.0, 150.0)},
            )
            room_label.set_location(
                Vec2(room_min_x + offset_x + 180.0, room_max_y + offset_y - inset),
            )
            if finish is not None and finish.kind == "rectangular_grid":
                room_label.set_bg_color("canvas", scale=1.15)
            room_label.set_xdata(APPID_SCAFFOLD, [
                *room_xdata, *xdata_strings(f"room_label_field={field}", f"room_label_value={value}"),
                *(xdata_strings(*finish.source_tags) if finish and field == "ceiling" else []),
            ])
            entity_count += 1

    for device in light_devices:
        if not device.properties.get("stair_shaft_id"):
            continue
        entity_count += _add_light_symbol(
            msp, (device.x_mm + offset_x, device.y_mm + offset_y),
            device.label or "Source code needs input",
            xdata_strings("RCP_LIGHT", f"sheet_layout={layout_name}",
                          f"device_id={device.id}", f"circuit_id={device.circuit_id}",
                          *_rcp_light_source_fields(device),
                          f"stair_shaft_id={device.properties['stair_shaft_id']}", audit_tag),
        )
    light_by_id = {str(device.id): device for device in devices
                   if lighting_plan_device_kind(device.device_type) == "lighting_fixture"}
    polygons_by_id = {str(identity): polygon for identity, _, polygon in room_polygons}
    controlled_light_ids: set[str] = set()
    for switch in switch_devices:
        switch_ref = switch.source_ref if isinstance(switch.source_ref, dict) else {}
        entity_count += _add_switch_symbol(
            msp,
            (switch.x_mm + offset_x, switch.y_mm + offset_y),
            switch.label or "Source code needs input",
            xdata_strings(
                "RCP_SWITCH",
                f"sheet_layout={layout_name}",
                f"device_id={switch.id}",
                f"room_id={switch.room_id or ''}",
                f"circuit_id={switch.circuit_id or ''}",
                f"phase={switch.phase or ''}",
                f"breaker_a={switch.breaker_a if switch.breaker_a is not None else ''}",
                f"wire_size_mm2={switch.wire_size_mm2 if switch.wire_size_mm2 is not None else ''}",
                f"conductor_count={switch.conductor_count if switch.conductor_count is not None else ''}",
                f"ground_wire_mm2={switch.ground_wire_mm2 if switch.ground_wire_mm2 is not None else ''}",
                f"load_va={switch.load_va if switch.load_va is not None else ''}",
                f"mounting_height_mm={switch.mounting_height_mm if switch.mounting_height_mm is not None else ''}",
                f"host_wall_segment_id={switch.host_wall_segment_id or ''}",
                f"source_status={switch.source_status}",
                f"source_table={switch_ref.get('source_table', '')}",
                f"source_id={switch_ref.get('source_id', switch.id)}",
                f"source_model_hash={switch_ref.get('source_model_hash', '') or ''}",
                audit_tag,
            ),
        )
        controlled_ids = _controlled_device_ids(switch)
        review_rows = 0
        for controlled_id in controlled_ids:
            light = light_by_id.get(controlled_id)
            if light is None:
                continue
            if switch.properties.get("stair_shaft_id") and light.floor_number != floor.floor_number:
                continuation = msp.add_text(
                    f"{switch.label} TO {light.label} / E-1{light.floor_number:02d}",
                    dxfattribs={"layer": "E-TEXT", "height": 125.0},
                )
                continuation.set_placement((switch.x_mm + offset_x + 180,
                                            switch.y_mm + offset_y - 250))
                continuation.set_xdata(APPID_SCAFFOLD, xdata_strings(
                    "RCP_CONTROL_CONTINUATION", "RCP_NOTE", f"sheet_layout={layout_name}",
                    f"switch_id={switch.id}", f"controlled_device_id={controlled_id}",
                    f"target_floor={light.floor_number}", "control_relation=symbolic_not_physical_cable",
                    audit_tag,
                ))
                entity_count += 1
                continue
            controlled_light_ids.add(controlled_id)
            start, end = (switch.x_mm, switch.y_mm), (light.x_mm, light.y_mm)
            vertices = saved_control_vertices(switch.properties, controlled_id, start, end)
            recipe = DOOR_CONTROL_RECIPE
            if vertices is None:
                recipe = CONTROL_RECIPE
                vertices = control_curve_vertices(
                    start, end,
                    (_stair_device_polygon(floor, switch, stair_sources or []) if switch.properties.get("stair_shaft_id")
                     else polygons_by_id[str(switch.room_id)]),
                    protected_symbols=[((other.x_mm, other.y_mm),
                        RCP_SWITCH_RADIUS_MM if _is_switch(other) else RCP_LIGHT_RADIUS_MM)
                        for other in all_floor_devices if other.id not in {switch.id, light.id}],
                )
            if not vertices:
                note = msp.add_text(f"{switch.label} > {light.label}: REVIEW DOOR CLEARANCE",
                                    dxfattribs={"layer": "E-TEXT", "height": 125.0})
                note.set_placement((switch.x_mm + offset_x + 180,
                                    switch.y_mm + offset_y - 250 - review_rows * 200))
                review_rows += 1
                # RCP_NOTE rows move to the paper note band, clear of the lights and labels.
                note.set_xdata(APPID_SCAFFOLD, xdata_strings(
                    "RCP_CONTROL_NEEDS_REVIEW", "RCP_NOTE", f"sheet_layout={layout_name}", f"switch_id={switch.id}",
                    f"controlled_device_id={controlled_id}", audit_tag,
                ))
                entity_count += 1
                continue
            control = msp.add_lwpolyline([(x+offset_x, y+offset_y, bulge) for x, y, bulge in vertices],
                format="xyb", dxfattribs={"layer": "E-CIRC"})
            control.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "RCP_CONTROL",
                    f"sheet_layout={layout_name}",
                    f"switch_id={switch.id}",
                    f"controlled_device_id={controlled_id}",
                    f"room_id={switch.room_id}",
                    f"control_geometry_recipe={recipe}",
                    "control_relation=symbolic_not_physical_cable",
                    f"circuit_id={switch.circuit_id or light.circuit_id or ''}",
                    f"source_status={switch.source_status}",
                    audit_tag,
                ),
            )
            entity_count += 1

    dimension_xdata = xdata_strings(
        "RCP_DIMENSION",
        f"sheet_layout={layout_name}",
        f"floor_number={floor.floor_number}",
        f"width_mm={max_x - min_x:g}",
        f"depth_mm={max_y - min_y:g}",
        "source_status=calculated_from_room_boundaries",
        audit_tag,
    )
    entity_count += _add_measurement_annotation(
        msp,
        start=(min_x + offset_x, min_y + offset_y - 300.0),
        end=(max_x + offset_x, min_y + offset_y - 300.0),
        label=f"{(max_x - min_x) / 1000.0:.2f} m",
        layer="A-DIMS",
        xdata=dimension_xdata,
    )
    entity_count += _add_measurement_annotation(
        msp,
        start=(min_x + offset_x - 300.0, min_y + offset_y),
        end=(min_x + offset_x - 300.0, max_y + offset_y),
        label=f"{(max_y - min_y) / 1000.0:.2f} m",
        layer="A-DIMS",
        xdata=dimension_xdata,
    )

    schedule_rows: dict[tuple[str, str], int] = {}
    for device in light_devices:
        key = (device.device_type, device.catalog_ref or "UNSPECIFIED CATALOG")
        schedule_rows[key] = schedule_rows.get(key, 0) + 1
    legend_lines = [
        "RCP LEGEND / MATERIAL SCHEDULE",
        f"LIGHT FIXTURES: {len(light_devices)}",
        f"SWITCHES: {len(switch_devices)}",
        f"CONTROLLED LIGHTS: {len(controlled_light_ids)}",
        *(
            f"{kind.upper()} / {catalog}: {count}"
            for (kind, catalog), count in sorted(schedule_rows.items())
        ),
    ]
    for index, row in enumerate(legend_lines):
        legend = msp.add_text(
            row,
            dxfattribs={"layer": "E-TEXT", "height": 145.0 if index == 0 else 120.0},
        )
        legend.set_placement(
            Vec2(max_x + offset_x + 900.0, max_y + offset_y - index * 230.0)
        )
        legend.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "RCP_LEGEND" if index == 0 else "RCP_MATERIAL_SCHEDULE",
                f"sheet_layout={layout_name}",
                f"row={index}",
                "source_status=calculated_from_device_placements",
                audit_tag,
            ),
        )
        entity_count += 1

    for index, (room_id, room_name, _) in enumerate(room_polygons, start=len(legend_lines)):
        finish = finishes.get(str(room_id))
        if finish is None:
            continue
        finish_label = msp.add_text(f"{room_name}: {finish.label}",
                           dxfattribs={"layer": "E-TEXT", "height": 120.0})
        finish_label.set_placement(Vec2(max_x + offset_x + 900., max_y + offset_y - index * 230.))
        finish_label.set_xdata(APPID_SCAFFOLD, xdata_strings(
            "RCP_MATERIAL_SCHEDULE", "RCP_FINISH", f"sheet_layout={layout_name}",
            f"row={index}", *finish.source_tags, audit_tag))
        entity_count += 1

    from app.services.generators.ceiling_finish_model import exposure_label

    exposed = {str(r["id"]): exposure_label(r) for r in floor.rooms if exposure_label(r)}
    missing_finishes = {str(identity) for identity, _, _ in room_polygons} - set(finishes) - set(exposed)
    ceiling_note = msp.add_text(
        RCP_FINISH_GAP_NOTE if missing_finishes else
        "NO SUSPENDED CEILING / " + ", ".join(exposed.values()) if exposed else RCP_FINISH_EXPLICIT_NOTE,
        dxfattribs={"layer": "A-ANNO", "height": 150.0},
    )
    ceiling_note.set_placement(Vec2(min_x + offset_x, max_y + offset_y + 850.0))
    ceiling_note.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            "RCP_NOTE",
            f"sheet_layout={layout_name}",
            "source_status=needs_data" if missing_finishes else "source_status=preliminary",
            *(f"exposure_room_id={key}" for key in exposed),
            *( ("gap=CEILING_FINISH_SOURCE_REQUIRED",) if missing_finishes else
               tuple(f"finish_id={finish.finish_id}" for finish in finishes.values()) ),
            audit_tag,
        ),
    )
    entity_count += 1

    note = msp.add_text(
        RCP_BASELINE_NOTE,
        dxfattribs={"layer": "A-ANNO", "height": 180.0},
    )
    note.set_placement(Vec2(min_x + offset_x, max_y + offset_y + 500.0))
    note.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            "RCP_NOTE",
            f"sheet_layout={layout_name}",
            "source_status=preliminary",
            audit_tag,
        ),
    )
    entity_count += 1

    return ArchitecturalSheetView(
        layout_name=layout_name,
        drawing_title=f"REFLECTED CEILING PLAN - FLOOR {floor.floor_number}",
        sheet_number=f"A2-{3 + floor.floor_number:02d}",
        bounds=(
            min_x + offset_x - 800.0,
            min_y + offset_y - 800.0,
            max_x + offset_x + 5200.0,
            max_y + offset_y + 1200.0,
        ),
        entity_count=entity_count,
        source_status="needs_data" if missing_finishes else "preliminary",
        source_refs=(
            f"bim.rooms:floor-{floor.floor_number}",
            f"electrical_topology_devices:{len(light_devices)}",
            f"switch_devices:{len(switch_devices)}",
            f"explicit_control_relations:{len(controlled_light_ids)}",
            f"rooms_without_light_source:{missing_light_room_count}",
            "ceiling_finish:needs_engineer_input" if missing_finishes else "ceiling_finish:explicit_source",
        ),
        model_kind="reflected_ceiling_plan",
    )


def draw_sanitary_riser_view(
    msp: Modelspace,
    routes: list[DXFRouteInput],
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
) -> ArchitecturalSheetView | None:
    """Draw inter-floor sanitary routes as an editable schematic sheet.

    A vertical riser has no valid two-dimensional floor-plan extent. Keeping it
    in the plan viewport would either crop the plan or silently change its
    scale, so this view preserves the same route IDs on a dedicated sheet.
    """
    layout_name = "SAN-RISER"
    risers = [
        (route, floors)
        for route in routes
        if (floors := _vertical_riser_floors(route)) is not None
    ]
    if not risers:
        return None

    floor_numbers = sorted(
        {
            floor_number
            for _route, (start_floor, end_floor) in risers
            for floor_number in (start_floor, end_floor)
        }
    )
    floor_step_mm = 3000.0
    baseline_y = offset_y + 700.0
    first_x = offset_x + 700.0
    riser_spacing_mm = 1400.0
    final_x = first_x + max(len(risers) - 1, 0) * riser_spacing_mm
    grid_end_x = final_x + 1000.0
    entity_count = 0

    for floor_number in floor_numbers:
        y = baseline_y + (floor_number - floor_numbers[0]) * floor_step_mm
        level_xdata = xdata_strings(
            "SAN_RISER_LEVEL",
            f"sheet_layout={layout_name}",
            f"floor_number={floor_number}",
            audit_tag,
        )
        level_line = msp.add_line(
            (first_x - 350.0, y),
            (grid_end_x, y),
            dxfattribs={"layer": "A-GRID", "linetype": "DASHED"},
        )
        level_line.set_xdata(APPID_SCAFFOLD, level_xdata)
        level_label = msp.add_text(
            f"FLOOR {floor_number}",
            dxfattribs={"layer": "S-TEXT", "height": 130.0},
        )
        level_label.set_placement(Vec2(first_x - 1200.0, y + 90.0))
        level_label.set_xdata(APPID_SCAFFOLD, level_xdata)
        entity_count += 2

    source_refs: list[str] = []
    for index, (route, (start_floor, end_floor)) in enumerate(risers):
        x = first_x + index * riser_spacing_mm
        start_y = baseline_y + (start_floor - floor_numbers[0]) * floor_step_mm
        end_y = baseline_y + (end_floor - floor_numbers[0]) * floor_step_mm
        pipe_layer = (
            "S-VENT" if "vent" in route.route_type.strip().lower() else "S-PIPE"
        )
        semantic_id = route.source_route_id or str(route.route_id)
        source_ref = route.source_ref if isinstance(route.source_ref, dict) else {}
        source_refs.append(str(source_ref.get("source_id") or route.route_id))
        pipe_type = canonical_sanitary_pipe_type(route.route_type)
        xdata = xdata_strings(
            "SANITARY_RISER",
            f"sheet_layout={layout_name}",
            f"route_id={semantic_id}",
            f"persisted_route_id={route.route_id}",
            f"type={route.route_type}",
            f"pipe_type={pipe_type}",
            f"slope_percent={route.slope_percent if route.slope_percent is not None else ''}",
            f"fixture_id={route.fixture_id or ''}",
            f"material={route.material or ''}",
            f"direction_label={route.direction_label or ''}",
            f"floor_number={route.floor_number if route.floor_number is not None else ''}",
            f"start_floor_number={start_floor}",
            f"end_floor_number={end_floor}",
            "direction=vertical riser",
            f"diameter_mm={route.diameter_mm:g}",
            f"source_status={route.source_status}",
            f"source_table={source_ref.get('source_table', '')}",
            f"source_id={source_ref.get('source_id', route.route_id)}",
            f"source_model_hash={source_ref.get('source_model_hash', '') or ''}",
            audit_tag,
        )
        pipe = msp.add_line(
            (x, start_y),
            (x, end_y),
            dxfattribs={"layer": pipe_layer},
        )
        pipe.set_xdata(APPID_SCAFFOLD, xdata)
        for y in (start_y, end_y):
            penetration = msp.add_circle(
                (x, y),
                95.0,
                dxfattribs={"layer": "S-RISER"},
            )
            penetration.set_xdata(APPID_SCAFFOLD, xdata)
        route_label = msp.add_text(
            f"{route.route_type.upper()} RISER DN{route.diameter_mm:g} F{start_floor}-F{end_floor}",
            dxfattribs={"layer": "S-TEXT", "height": 95.0},
        )
        route_label.set_placement(
            Vec2(x + 210.0, start_y + 220.0),
            align=TextEntityAlignment.LEFT,
        )
        route_label.dxf.rotation = 90.0
        route_label.set_xdata(APPID_SCAFFOLD, xdata)
        entity_count += 4

    note_xdata = xdata_strings(
        "SAN_RISER_NOTE",
        f"sheet_layout={layout_name}",
        "source_status=preliminary",
        audit_tag,
    )
    note_text = "SANITARY RISER DIAGRAM - PRELIMINARY; VERIFY PENETRATIONS AND COORDINATION"
    note_height = 100.0
    note_x = first_x - 1100.0
    note = msp.add_text(
        note_text,
        dxfattribs={"layer": "S-TEXT", "height": note_height},
    )
    note.set_placement(
        Vec2(note_x, baseline_y - 450.0),
        align=TextEntityAlignment.LEFT,
    )
    note.set_xdata(APPID_SCAFFOLD, note_xdata)
    entity_count += 1

    top_y = baseline_y + (floor_numbers[-1] - floor_numbers[0]) * floor_step_mm
    note_right_x = note_x + len(note_text) * note_height * 0.85 + 400.0
    return ArchitecturalSheetView(
        layout_name=layout_name,
        drawing_title="SANITARY RISER DIAGRAM",
        sheet_number="S1-01",
        bounds=(
            first_x - 1600.0,
            baseline_y - 750.0,
            max(grid_end_x + 1700.0, note_right_x),
            top_y + 500.0,
        ),
        entity_count=entity_count,
        source_status=_sanitary_sheet_status([route for route, _floors in risers]),
        source_refs=tuple(source_refs),
        model_kind="sanitary_riser_diagram",
    )


def _draw_solved_roof_plane(
    msp: Modelspace, plane: dict[str, Any], *, offset_x: float, offset_y: float, audit_tag: str,
    drainage: RoofDrainageLayout | None, hydraulics: RoofDrainageHydraulics | None,
    structure: RoofStructureLayout | None,
    visible_regions: dict[tuple[str,str],BaseGeometry] | None = None,
    connection_lines: tuple[str, ...] = (),
    frame_source_sha256: str = "",
    frame_report: dict[str, Any] | None = None,
) -> int:
    """Project frozen roof faces; dimensions/notes are presentation, not takeoff."""
    solved = validate_frozen_roof_geometry(
        plane["properties"]["solved_geometry"], plane["vertices"]
    )
    actual_hash = solved["geometry_sha256"]
    source_boundary = solved["boundary_mm"]
    plane_id = str(plane.get("id") or plane.get("label") or "roof")
    count = 0

    def paper_model_point(point: list[float]) -> tuple[float, float]:
        return point[0]+offset_x, point[1]+offset_y

    def tags(marker: str, *extra: str, source_status: str = "derived_preliminary") -> list[tuple[int, str]]:
        return xdata_strings(marker, "sheet_layout=ROOF-PLAN", f"roof_plane_id={plane_id}",
                             f"geometry_sha256={actual_hash}", f"source_status={source_status}", *extra, audit_tag)

    boundary_points = [paper_model_point(point) for point in source_boundary]
    boundary = msp.add_lwpolyline(boundary_points, close=True, dxfattribs={"layer": "A-ROOF"})
    assessment_tags = []
    if frame_report is not None and roof_structure_preliminary_complete(frame_report):
        assessment_tags.append(f"assessed_frame_sha256={frame_report['source_sha256']}")
    boundary.set_xdata(APPID_SCAFFOLD, tags("ROOF_PLANE", *assessment_tags))
    count += 1
    if structure is not None:
        for index, member in enumerate(structure.members):
            start, end = ((point[0]+offset_x, point[1]+offset_y)
                          for point in (member.start_mm, member.end_mm))
            axis = msp.add_line(start, end, dxfattribs={
                "layer": "A-ROOF", "linetype": "DASHED", "color": 7, "lineweight": 13,
            })
            axis.set_xdata(APPID_SCAFFOLD, tags(
                ROOF_MEMBER_AXIS, f"roof_member_id={member.id}",
                f"structure_layout_sha256={structure.layout_sha256}",
                f"source_path={ROOF_STRUCTURE_SOURCE_PATH}.members[{index}]",
                f"width_mm={member.width_mm:.17g}", f"depth_mm={member.depth_mm:.17g}",
                source_status=("derived_preliminary" if member.evidence_ref.startswith("draft_design:")
                               else "explicit_design_input"),
            ))
            count += 1
    min_x, min_y, max_x, max_y = _bounds(boundary_points)
    width, depth = solved["plan_dimensions_mm"]
    for face in solved["faces"]:
        vertices = [paper_model_point(point) for point in face["vertices_mm"]]
        face_entity = msp.add_lwpolyline(vertices, close=True, dxfattribs={"layer": "A-ROOF", "lineweight": 13})
        face_entity.set_xdata(APPID_SCAFFOLD, tags("ROOF_FACE", f"roof_face_id={face['id']}"))
        hatch = make_roof_covering_hatch(
            vertices, str(plane.get("material") or ""), face["fall_direction_xy"],
            model_per_paper_mm=50.0,
            visible_region=(translate(visible_regions[plane_id,str(face["id"])],xoff=offset_x,yoff=offset_y)
                            if visible_regions is not None else None),
        )
        if hatch is not None:
            msp.add_entity(hatch)
            hatch.set_xdata(APPID_SCAFFOLD, tags(
                "ROOF_MATERIAL", f"roof_face_id={face['id']}", f"recipe={RECIPE_VERSION}",
                "graphic_notation_only=true", f"material={plane['material']}",
            ))
            count += 1
        # Preserve frozen v1 arrow ink across Python's float-sum algorithms.
        anchor_x = anchor_y = 0.0
        for x, y in vertices:
            anchor_x += x
            anchor_y += y
        anchor = (anchor_x / len(vertices), anchor_y / len(vertices))
        fall_x, fall_y = face["fall_direction_xy"]
        length = min(width, depth)*0.12
        if solved["solver_id"] in DECLARED_ROOF_SOLVERS:
            arrow_strokes = fit_declared_roof_slope_arrow(vertices,(fall_x,fall_y),length,160.)
            anchor, end = arrow_strokes[0]
            head_points = [point for _,point in arrow_strokes[1:]]
        else:
            end = (anchor[0]+fall_x*length, anchor[1]+fall_y*length)
            head_points = [(end[0]-fall_x*160+fall_y*sign*80,end[1]-fall_y*160-fall_x*sign*80)
                           for sign in (-1.,1.)]
        arrow = msp.add_line(anchor, end, dxfattribs={"layer": "A-ROOF"})
        arrow.set_xdata(APPID_SCAFFOLD, tags("ROOF_SLOPE", f"roof_face_id={face['id']}", f"slope_deg={solved['inputs']['slope_deg']:g}"))
        count += 2
        for point in head_points:
            head = msp.add_line(end, point, dxfattribs={"layer": "A-ROOF"})
            head.set_xdata(APPID_SCAFFOLD, tags("ROOF_SLOPE_HEAD", f"roof_face_id={face['id']}"))
            count += 1
    for key, marker in (("ridges", "ROOF_RIDGE"), ("hips", "ROOF_HIP"), ("eaves", "ROOF_EAVE"), ("verges", "ROOF_VERGE")):
        for edge in solved[key]:
            edge_entity = msp.add_line(paper_model_point(edge[0]), paper_model_point(edge[1]), dxfattribs={"layer": "A-ROOF"})
            edge_entity.set_xdata(APPID_SCAFFOLD, tags(marker))
            count += 1
    if drainage is not None:
        layout_tags = (f"layout_scope={PLAN_SCOPE}", f"layout_sha256={drainage.layout_sha256}",
                       f"source_path={drainage.source_path}")
        for marker, items in (("ROOF_GUTTER", drainage.gutters), ("ROOF_DRAIN_FLOW", drainage.flow_paths)):
            for item in items:
                entity = msp.add_lwpolyline(
                    [(x+offset_x, y+offset_y) for x, y in item.points_mm],
                    dxfattribs={"layer": "A-ROOF"},
                )
                targets = ((f"roof_face_id={item.roof_face_id}", f"gutter_id={item.gutter_id}",
                            f"outlet_id={item.outlet_id}") if isinstance(item, RoofFlowPath) else ())
                entity.set_xdata(APPID_SCAFFOLD, tags(marker, *layout_tags, *targets,
                    f"drainage_item_id={item.id}", source_status=drainage.source_status))
                count += 1
        for outlet in drainage.outlets:
            circle = msp.add_circle(
                (outlet.position_mm[0]+offset_x, outlet.position_mm[1]+offset_y),
                radius=outlet.diameter_mm/2, dxfattribs={"layer": "A-ROOF"},
            )
            circle.set_xdata(APPID_SCAFFOLD, tags("ROOF_DOWNSPOUT", *layout_tags,
                f"drainage_item_id={outlet.id}", f"gutter_id={outlet.gutter_id}",
                f"diameter_mm={outlet.diameter_mm:g}", source_status=drainage.source_status))
            count += 1
    pitch = solved["inputs"]["slope_deg"]
    overhang_m = solved["inputs"]["overhang_mm"]/1000.0
    material = str(plane.get("material") or "VERIFY MATERIAL").replace("_", " ").upper()
    notes = [
        ("ROOF_NOTE", f"{solved['roof_family'].replace('_', ' ').upper()} / PITCH {pitch:g} DEG / {material} / OVERHANG {overhang_m:.2f}m"),
        ("ROOF_AREA", f"PLAN AREA {solved['plan_area_m2']:.2f}m2 / ROOF AREA {solved['surface_area_m2']:.2f}m2"),
    ]
    frozen_gaps = effective_roof_gap_codes((*plane["properties"].get("gaps", ()), *solved["gaps"]), hydraulics, frame_report)
    review = roof_sheet_review(plane, hydraulics, structure)
    review_tags = {}
    for discipline in ("DRAINAGE", "STRUCTURE"):
        code = f"ROOF_{discipline}_NEEDS_ENGINEER_INPUT"
        if code in frozen_gaps:
            marker = f"ROOF_{discipline}_NEEDS_DATA"
            notes.append((marker, review_text(review, code, f"ROOF {discipline}: NEEDS ENGINEER INPUT")))
            if review:
                review_tags[marker] = (f"draft_sha256={review['draft_sha256']}", f"gap_code={code}")
    notes.append(("ROOF_MATERIAL_NOTE", roof_covering_note(str(plane.get("material") or ""))))
    coverage = read_roof_storey_coverage(plane)
    cover_tags = () if coverage is None else (f"coverage_sha256={coverage['coverage_sha256']}",)
    if coverage is not None:
        notes.append((ROOF_COVERAGE_NOTE, "DASHED: FLOOR COVERAGE ONLY - NOT SOLVED ROOF SURFACES"))
    for index, (marker, text) in enumerate(notes):
        note_entity: MText | Text
        if marker in {"ROOF_NOTE", "ROOF_MATERIAL_NOTE"}:
            note_entity = msp.add_mtext(text, dxfattribs={"layer": "A-ANNO", "char_height": 150.0,
                                                   "width": min(14000.0, max(width, 5000.0))})
            note_entity.set_location((min_x, min_y-850.0-index*320.0))
        else:
            note_entity = msp.add_text(text, dxfattribs={"layer": "A-ANNO", "height": 150.0})
            note_entity.set_placement(Vec2(min_x, min_y-850.0-index*320.0))
        extras = cover_tags if marker == ROOF_COVERAGE_NOTE else review_tags.get(marker, ())
        note_entity.set_xdata(APPID_SCAFFOLD, tags(marker, *extras))
        count += 1
    if coverage is not None:
        for zone in coverage["zones"]:
            for part_index, part in enumerate(zone["regions"]):
                for ring_index, ring in enumerate([part["exterior_mm"], *part["holes_mm"]]):
                    outline = msp.add_lwpolyline([paper_model_point(point) for point in ring], close=True,
                        dxfattribs={"layer": "A-ROOF-EDGE", "linetype": "DASHED", "lineweight": 18})
                    outline.set_xdata(APPID_SCAFFOLD, tags(ROOF_COVERAGE_OUTLINE, *cover_tags,
                        f"floor_id={zone['floor_id']}", f"floor_number={zone['floor_number']}",
                        f"part_index={part_index}", f"ring_index={ring_index}"))
                    count += 1
    if connection_lines:
        from app.services.calculators.roof_connection_welds import CONNECTION_NOTE_MARKER

        lines = [line.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
                 for line in connection_lines]
        note = msp.add_mtext(r"\P".join(lines), dxfattribs={
            "layer": "A-ANNO", "char_height": 150., "width": 14000.,
        })
        note.set_location((min_x, min_y-850.-len(notes)*320.))
        note.set_xdata(APPID_SCAFFOLD, tags(CONNECTION_NOTE_MARKER,
            "source_path=properties.frame_analysis_report", f"frame_source_sha256={frame_source_sha256}"))
        count += 1
    if hydraulics is not None:
        lines = [line.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
                 for line in outlet_capacity_note_lines(hydraulics)]
        note = msp.add_mtext(r"\P".join(lines), dxfattribs={"layer": "A-ANNO", "char_height": 150.0,
                                                        "width": 14000.0})
        hyd_offset = (len(connection_lines) * 260.0 + 300.0) if connection_lines else 0.0
        note.set_location((min_x, min_y - 850.0 - len(notes) * 320.0 - hyd_offset))
        note.set_xdata(APPID_SCAFFOLD, tags(OUTLET_CAPACITY_MARKER,
            f"source_path={HYDRAULICS_SOURCE_PATH}", f"layout_sha256={hydraulics.layout_sha256}"))
        count += 1
    count += _add_measurement_annotation(msp, start=(min_x, min_y-320), end=(max_x, min_y-320),
        label=f"{width/1000:.2f} m", layer="A-DIMS", xdata=tags("ROOF_DIMENSION", f"width_mm={width:g}"))
    count += _add_measurement_annotation(msp, start=(min_x-320, min_y), end=(min_x-320, max_y),
        label=f"{depth/1000:.2f} m", layer="A-DIMS", xdata=tags("ROOF_DIMENSION", f"depth_mm={depth:g}"))
    return count


def draw_roof_plan_view(
    msp: Modelspace,
    roof: DXFRoofInput | None,
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
    frame_context: dict[str, Any] | None = None,
) -> ArchitecturalSheetView | None:
    """Draw roof outline and editable preliminary ridge/drainage evidence."""

    layout_name = "ROOF-PLAN"
    if roof is None:
        return None
    roof_sources = []
    connection_notes = {}
    frame_hashes = {}
    frame_reports = {}
    for plane in roof.planes:
        source_properties = plane.get("properties")
        if isinstance(source_properties, dict) and "solved_geometry" in source_properties:
            validate_frozen_roof_geometry(source_properties["solved_geometry"], plane.get("vertices", []))
        drainage = validate_roof_drainage_layout(plane)
        hydraulics = validate_roof_drainage_hydraulics(plane, drainage)
        structure = validate_roof_structure_layout(plane)
        frame_input = (plane.get("properties") or {}).get("frame_analysis")
        from app.services.calculators.roof_connection_welds import connection_note_lines, has_connection_note_source

        if has_connection_note_source(frame_input, (source_properties or {}).get("structure_bearings")):
            from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis

            if frame_context is None:
                raise ValueError("Roof connection notes require actual frame columns and floors")
            report = validate_roof_frame_analysis(plane, frame_context)
            if report is not None:
                identity = str(plane["id"])
                connection_notes[identity] = connection_note_lines(report)
                frame_hashes[identity] = report["source_sha256"]
                frame_reports[identity] = report
        if len(plane.get("vertices", [])) >= 3:
            roof_sources.append((plane, drainage, hydraulics, structure))
    valid_planes = [
        plane for plane, _, _, _ in roof_sources
    ]
    if not valid_planes:
        return None
    all_points = [
        (_number(point[0]), _number(point[1]))
        for plane in valid_planes
        for point in plane["vertices"]
    ]
    min_x, min_y, max_x, max_y = _bounds(all_points)
    entity_count = 0
    source_refs: list[str] = []
    statuses: list[str] = []
    has_solved = False
    solved_sources = {str(plane.get("id") or plane.get("label") or "roof"):
                      plane["properties"]["solved_geometry"] for plane in valid_planes
                      if "solved_geometry" in (plane.get("properties") or {})}
    visible_regions = roof_plan_material_visibility(solved_sources) if len(solved_sources) > 1 else None

    for plane, drainage, hydraulics, structure in roof_sources:
        points = [
            (float(point[0]) + offset_x, float(point[1]) + offset_y)
            for point in plane["vertices"]
        ]
        status = str(plane.get("source_status") or "preliminary")
        statuses.append(status)
        source_ref = plane.get("source_ref") or {}
        source_refs.append(
            str(
                source_ref.get("source_id")
                or plane.get("id")
                or plane.get("label")
                or "roof"
            )
        )
        raw_properties = plane.get("properties")
        properties: dict[str, Any] = (
            dict(raw_properties) if isinstance(raw_properties, dict) else {}
        )
        if "solved_geometry" in properties:
            entity_count += _draw_solved_roof_plane(
                msp, plane, offset_x=offset_x, offset_y=offset_y, audit_tag=audit_tag,
                drainage=drainage, hydraulics=hydraulics, structure=structure,
                visible_regions=visible_regions,
                connection_lines=connection_notes.get(str(plane["id"]), ()),
                frame_source_sha256=frame_hashes.get(str(plane["id"]), ""),
                frame_report=frame_reports.get(str(plane["id"])),
            )
            has_solved = True
            continue
        xdata = xdata_strings(
            "ROOF_PLANE",
            f"sheet_layout={layout_name}",
            f"roof_plane_id={source_refs[-1]}",
            f"source_status={status}",
            audit_tag,
        )
        boundary = msp.add_lwpolyline(
            points, close=True, dxfattribs={"layer": "A-ROOF"}
        )
        boundary.set_xdata(APPID_SCAFFOLD, xdata)
        entity_count += 1

        plane_min_x, plane_min_y, plane_max_x, plane_max_y = _bounds(points)
        center_x = (plane_min_x + plane_max_x) / 2.0
        center_y = (plane_min_y + plane_max_y) / 2.0
        roof_type = str(plane.get("roof_type_code") or "roof").replace("_", " ").upper()
        slope = float(plane.get("slope_deg") or 0.0)
        material = (
            str(plane.get("material") or "VERIFY MATERIAL").replace("_", " ").upper()
        )
        overhang = float(plane.get("overhang_mm") or 0.0)

        # Ridge/hip geometry is an editable drafting baseline derived from the persisted plane boundary.
        width = plane_max_x - plane_min_x
        height = plane_max_y - plane_min_y
        if width >= height:
            ridge_start = (plane_min_x + width * 0.25, center_y)
            ridge_end = (plane_max_x - width * 0.25, center_y)
        else:
            ridge_start = (center_x, plane_min_y + height * 0.25)
            ridge_end = (center_x, plane_max_y - height * 0.25)
        ridge = msp.add_line(ridge_start, ridge_end, dxfattribs={"layer": "A-ROOF"})
        ridge.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "ROOF_RIDGE",
                f"sheet_layout={layout_name}",
                "source_status=derived_preliminary",
                audit_tag,
            ),
        )
        entity_count += 1
        if "hip" in roof_type.casefold() or "ปั้นหยา" in roof_type:
            for corner in [
                (plane_min_x, plane_min_y),
                (plane_max_x, plane_min_y),
                (plane_max_x, plane_max_y),
                (plane_min_x, plane_max_y),
            ]:
                target = (
                    ridge_start
                    if math.dist(corner, ridge_start) <= math.dist(corner, ridge_end)
                    else ridge_end
                )
                hip = msp.add_line(corner, target, dxfattribs={"layer": "A-ROOF"})
                hip.set_xdata(
                    APPID_SCAFFOLD,
                    xdata_strings(
                        "ROOF_HIP",
                        f"sheet_layout={layout_name}",
                        "source_status=derived_preliminary",
                        audit_tag,
                    ),
                )
                entity_count += 1

        direction = math.radians(float(plane.get("slope_direction_deg") or 90.0))
        arrow_length = min(width, height) * 0.22
        arrow_end = (
            center_x + math.cos(direction) * arrow_length,
            center_y + math.sin(direction) * arrow_length,
        )
        arrow = msp.add_line(
            (center_x, center_y), arrow_end, dxfattribs={"layer": "A-ROOF"}
        )
        arrow.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "ROOF_SLOPE",
                f"sheet_layout={layout_name}",
                f"slope_deg={slope:g}",
                audit_tag,
            ),
        )
        entity_count += 1

        annotation = msp.add_text(
            f"{roof_type} / SLOPE {slope:g} DEG / {material} / OVERHANG {overhang / 1000.0:.2f}m",
            dxfattribs={"layer": "A-ANNO", "height": 170.0},
        )
        annotation.set_placement(Vec2(plane_min_x + 250.0, center_y + 350.0))
        annotation.set_xdata(APPID_SCAFFOLD, xdata)
        entity_count += 1

        plan_area_m2 = _polygon_area(points) / 1_000_000.0
        cosine = math.cos(math.radians(slope))
        surface_area_m2 = plan_area_m2 / cosine if cosine > 0.01 else plan_area_m2
        area_xdata = xdata_strings(
            "ROOF_AREA",
            f"sheet_layout={layout_name}",
            f"roof_plane_id={source_refs[-1]}",
            f"plan_area_m2={plan_area_m2:.3f}",
            f"surface_area_m2={surface_area_m2:.3f}",
            f"slope_deg={slope:g}",
            "derivation=plan_area/cos(slope)",
            f"source_status={status}",
            audit_tag,
        )
        area_label = msp.add_text(
            f"PLAN AREA {plan_area_m2:.2f}m2 / ROOF AREA {surface_area_m2:.2f}m2",
            dxfattribs={"layer": "A-ANNO", "height": 155.0},
        )
        area_label.set_placement(Vec2(plane_min_x + 250.0, center_y + 80.0))
        area_label.set_xdata(APPID_SCAFFOLD, area_xdata)
        entity_count += 1

        dimension_xdata = xdata_strings(
            "ROOF_DIMENSION",
            f"sheet_layout={layout_name}",
            f"roof_plane_id={source_refs[-1]}",
            f"width_mm={width:g}",
            f"depth_mm={height:g}",
            "source_status=calculated_from_roof_boundary",
            audit_tag,
        )
        entity_count += _add_measurement_annotation(
            msp,
            start=(plane_min_x, plane_min_y - 320.0),
            end=(plane_max_x, plane_min_y - 320.0),
            label=f"{width / 1000.0:.2f} m",
            layer="A-DIMS",
            xdata=dimension_xdata,
        )
        entity_count += _add_measurement_annotation(
            msp,
            start=(plane_min_x - 320.0, plane_min_y),
            end=(plane_min_x - 320.0, plane_max_y),
            label=f"{height / 1000.0:.2f} m",
            layer="A-DIMS",
            xdata=dimension_xdata,
        )

        drainage_type = str(properties.get("drainage_type") or "")
        downspout_points = [
            (float(point[0]) + offset_x, float(point[1]) + offset_y)
            for point in plane.get("downspout_positions", [])
            if isinstance(point, (list, tuple)) and len(point) >= 2
        ]
        if "gutter" in drainage_type.casefold() and downspout_points:
            gutter = msp.add_lwpolyline(
                points, close=True, dxfattribs={"layer": "A-ROOF"}
            )
            gutter.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "ROOF_GUTTER",
                    f"sheet_layout={layout_name}",
                    f"roof_plane_id={source_refs[-1]}",
                    f"drainage_type={drainage_type}",
                    f"source_status={status}",
                    audit_tag,
                ),
            )
            entity_count += 1

        for index, point in enumerate(downspout_points, start=1):
            downspout = msp.add_circle(
                point,
                radius=120.0,
                dxfattribs={"layer": "A-ROOF"},
            )
            downspout.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "ROOF_DOWNSPOUT",
                    f"sheet_layout={layout_name}",
                    f"downspout_id=DP-{index}",
                    f"source_status={status}",
                    audit_tag,
                ),
            )
            entity_count += 1
            flow = msp.add_line(
                (center_x, center_y), point, dxfattribs={"layer": "A-ROOF"}
            )
            flow.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "ROOF_DRAIN_FLOW",
                    f"sheet_layout={layout_name}",
                    f"roof_plane_id={source_refs[-1]}",
                    f"downspout_id=DP-{index}",
                    "source_status=derived_from_roof_drainage",
                    audit_tag,
                ),
            )
            entity_count += 1

        if drainage_type and not downspout_points:
            missing = msp.add_text(
                "ROOF DRAINAGE NEEDS DATA: DOWNSPOUT POSITIONS",
                dxfattribs={"layer": "A-ANNO", "height": 145.0},
            )
            missing.set_placement(Vec2(plane_min_x + 250.0, plane_min_y + 250.0))
            missing.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "ROOF_DRAINAGE_NEEDS_DATA",
                    f"sheet_layout={layout_name}",
                    f"drainage_type={drainage_type}",
                    "source_status=needs_data",
                    audit_tag,
                ),
            )
            entity_count += 1

    return ArchitecturalSheetView(
        layout_name=layout_name,
        drawing_title="ROOF PLAN",
        sheet_number="A2-06",
        bounds=(
            min_x + offset_x - 900.0,
            min_y + offset_y - (1850.0 if has_solved else 900.0),
            max_x + offset_x + 1400.0,
            max_y + offset_y + 1400.0,
        ),
        entity_count=entity_count,
        source_status="verified"
        if statuses
        and all(status in {"verified", "engineer_verified"} for status in statuses)
        else "preliminary",
        source_refs=tuple(source_refs),
        model_kind="roof_plan",
    )


def _polygon_area(points: list[tuple[float, float]]) -> float:
    return (
        abs(
            sum(
                points[index][0] * points[(index + 1) % len(points)][1]
                - points[(index + 1) % len(points)][0] * points[index][1]
                for index in range(len(points))
            )
        )
        / 2.0
    )


def draw_site_plan_view(
    msp: Modelspace,
    site: DXFSiteBoundaryInput | None,
    ground_floor: DXFFloorInput,
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
    orientation: str,
    preserve_frozen_annotations: bool = False,
) -> ArchitecturalSheetView | None:
    """Draw cadastral baseline from persisted lot vertices and building rooms."""

    layout_name = "SITE-PLAN"
    if site is None or len(site.vertices) < 3:
        return None
    first_entity = len(msp)
    points = [(x + offset_x, y + offset_y) for x, y in site.vertices]
    min_x, min_y, max_x, max_y = _bounds(points)
    entity_count = 0
    xdata = xdata_strings(
        "SITE_BOUNDARY",
        f"sheet_layout={layout_name}",
        f"source_status={site.source_status}",
        f"source_table={site.source_ref.get('source_table', 'bim.site_boundary_vertices')}",
        audit_tag,
    )
    boundary = msp.add_lwpolyline(points, close=True, dxfattribs={"layer": "C-SITE"})
    boundary.set_xdata(APPID_SCAFFOLD, xdata)
    entity_count += 1
    site_centroid = (
        sum(point[0] for point in points) / len(points),
        sum(point[1] for point in points) / len(points),
    )

    road_frontages = site.road_frontages or [
        {
            "road_id": f"edge-{start_index}-{end_index}",
            "start_vertex_index": start_index,
            "end_vertex_index": end_index,
            "road_name": "ROAD FRONTAGE",
            "road_width_m": None,
            "source_status": "needs_data",
            "source_ref": {"source_path": "site_boundary.road_frontage_edges"},
        }
        for start_index, end_index in site.road_frontage_edges
    ]
    for road_row in road_frontages:
        start_index = _integer(road_row.get("start_vertex_index"))
        end_index = _integer(road_row.get("end_vertex_index"))
        if start_index is None or end_index is None:
            continue
        if start_index >= len(points) or end_index >= len(points):
            continue
        road = msp.add_line(
            points[start_index], points[end_index], dxfattribs={"layer": "C-ROAD"}
        )
        road_name = str(road_row.get("road_name") or "ROAD FRONTAGE")
        road_width = _number(road_row.get("road_width_m"), -1.0)
        road_status = str(road_row.get("source_status") or "needs_data")
        road.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "ROAD_FRONTAGE",
                f"sheet_layout={layout_name}",
                f"edge={start_index}-{end_index}",
                f"road_id={road_row.get('road_id', '')}",
                f"road_name={road_name}",
                f"road_width_m={road_width if road_width >= 0 else ''}",
                f"source_status={road_status}",
                audit_tag,
            ),
        )
        road_label = msp.add_text(
            f"{road_name} / WIDTH {road_width:.2f}m"
            if road_width >= 0
            else f"{road_name} / WIDTH NEEDS DATA",
            dxfattribs={"layer": "C-TEXT", "height": 300.0},
        )
        midpoint = (
            (points[start_index][0] + points[end_index][0]) / 2.0,
            (points[start_index][1] + points[end_index][1]) / 2.0,
        )
        edge = (
            points[end_index][0] - points[start_index][0],
            points[end_index][1] - points[start_index][1],
        )
        edge_length = math.hypot(*edge)
        outward = (0.0, -1.0)
        if edge_length > 1.0:
            outward = (-edge[1] / edge_length, edge[0] / edge_length)
            toward_centroid = (
                site_centroid[0] - midpoint[0],
                site_centroid[1] - midpoint[1],
            )
            if (
                outward[0] * toward_centroid[0]
                + outward[1] * toward_centroid[1]
            ) > 0.0:
                outward = (-outward[0], -outward[1])
        road_label.set_placement(
            Vec2(
                midpoint[0] + outward[0] * 950.0,
                midpoint[1] + outward[1] * 950.0,
            ),
            align=TextEntityAlignment.CENTER,
        )
        road_label.set_xdata(APPID_SCAFFOLD, road.get_xdata(APPID_SCAFFOLD))
        entity_count += 2

    for utility in site.utility_connections:
        utility_x = _number(utility.get("x_mm"), float("nan"))
        utility_y = _number(utility.get("y_mm"), float("nan"))
        if not math.isfinite(utility_x) or not math.isfinite(utility_y):
            continue
        point = (utility_x + offset_x, utility_y + offset_y)
        utility_xdata = xdata_strings(
            "SITE_UTILITY",
            f"sheet_layout={layout_name}",
            f"feature_id={utility.get('feature_id', '')}",
            f"feature_type={utility.get('feature_type', '')}",
            f"source_status={utility.get('source_status', 'needs_data')}",
            audit_tag,
        )
        marker = msp.add_circle(point, radius=150.0, dxfattribs={"layer": "C-SITE"})
        marker.set_xdata(APPID_SCAFFOLD, utility_xdata)
        label_entity = msp.add_text(
            str(utility.get("label") or utility.get("feature_type") or "UTILITY"),
            dxfattribs={"layer": "C-TEXT", "height": 300.0},
        )
        label_entity.set_placement(Vec2(point[0] + 220.0, point[1] + 80.0))
        label_entity.set_xdata(APPID_SCAFFOLD, utility_xdata)
        entity_count += 2

    for access in site.access_points:
        access_x = _number(access.get("x_mm"), float("nan"))
        access_y = _number(access.get("y_mm"), float("nan"))
        if not math.isfinite(access_x) or not math.isfinite(access_y):
            continue
        point = (access_x + offset_x, access_y + offset_y)
        access_xdata = xdata_strings(
            "SITE_ACCESS",
            f"sheet_layout={layout_name}",
            f"feature_id={access.get('feature_id', '')}",
            f"feature_type={access.get('feature_type', '')}",
            f"source_status={access.get('source_status', 'needs_data')}",
            audit_tag,
        )
        access_marker = msp.add_circle(
            point, radius=220.0, dxfattribs={"layer": "C-ROAD"}
        )
        access_marker.set_xdata(APPID_SCAFFOLD, access_xdata)
        access_label = msp.add_text(
            str(access.get("label") or "SITE ACCESS"),
            dxfattribs={"layer": "C-TEXT", "height": 300.0},
        )
        toward_centroid = (
            site_centroid[0] - point[0],
            site_centroid[1] - point[1],
        )
        centroid_distance = math.hypot(*toward_centroid)
        if centroid_distance > 1.0:
            access_label_point = (
                point[0] + toward_centroid[0] / centroid_distance * 650.0,
                point[1] + toward_centroid[1] / centroid_distance * 650.0,
            )
        else:
            access_label_point = (point[0] + 280.0, point[1] + 650.0)
        access_label.set_placement(
            Vec2(*access_label_point),
            align=TextEntityAlignment.CENTER,
        )
        access_label.set_xdata(APPID_SCAFFOLD, access_xdata)
        entity_count += 2

    for drainage in site.drainage_routes:
        raw_points = drainage.get("points", [])
        drainage_points = [
            (_number(point[0]) + offset_x, _number(point[1]) + offset_y)
            for point in raw_points
            if isinstance(point, (list, tuple)) and len(point) >= 2
        ]
        if len(drainage_points) < 2:
            continue
        drainage_xdata = xdata_strings(
            "SITE_DRAINAGE",
            f"sheet_layout={layout_name}",
            f"feature_id={drainage.get('feature_id', '')}",
            f"feature_type={drainage.get('feature_type', '')}",
            f"source_status={drainage.get('source_status', 'needs_data')}",
            audit_tag,
        )
        route = msp.add_lwpolyline(
            drainage_points,
            dxfattribs={"layer": "C-SITE"},
        )
        route.set_xdata(APPID_SCAFFOLD, drainage_xdata)
        route_label = msp.add_text(
            str(drainage.get("label") or "SITE DRAINAGE"),
            dxfattribs={"layer": "C-TEXT", "height": 300.0},
        )
        route_label.set_placement(
            Vec2(drainage_points[0][0] + 180.0, drainage_points[0][1] + 180.0)
        )
        route_label.set_xdata(APPID_SCAFFOLD, drainage_xdata)
        entity_count += 2

    front_m = max(0.0, site.setback_rules.get("front_m", 0.0))
    rear_m = max(0.0, site.setback_rules.get("rear_m", 0.0))
    left_m = max(0.0, site.setback_rules.get("left_m", 0.0))
    right_m = max(0.0, site.setback_rules.get("right_m", 0.0))
    setback_min_x = min_x + left_m * 1000.0
    setback_max_x = max_x - right_m * 1000.0
    setback_min_y = min_y + front_m * 1000.0
    setback_max_y = max_y - rear_m * 1000.0
    if (
        site.setback_rules
        and any(value > 0.0 for value in (front_m, rear_m, left_m, right_m))
        and setback_min_x < setback_max_x
        and setback_min_y < setback_max_y
    ):
        setback_xdata = xdata_strings(
            "SITE_SETBACK",
            f"sheet_layout={layout_name}",
            f"front_m={front_m:g}",
            f"rear_m={rear_m:g}",
            f"left_m={left_m:g}",
            f"right_m={right_m:g}",
            "source_status=brief_derived",
            audit_tag,
        )
        envelope = msp.add_lwpolyline(
            [
                (setback_min_x, setback_min_y),
                (setback_max_x, setback_min_y),
                (setback_max_x, setback_max_y),
                (setback_min_x, setback_max_y),
            ],
            close=True,
            dxfattribs={"layer": "C-SETBACK"},
        )
        envelope.set_xdata(APPID_SCAFFOLD, setback_xdata)
        setback_label = msp.add_text(
            f"SETBACK F{front_m:g} R{rear_m:g} L{left_m:g} R{right_m:g} m",
            dxfattribs={"layer": "C-TEXT", "height": 300.0},
        )
        setback_label.set_placement(Vec2(setback_min_x + 200.0, setback_min_y + 200.0))
        setback_label.set_xdata(APPID_SCAFFOLD, setback_xdata)
        entity_count += 2

    for room in ground_floor.rooms:
        polygon = _room_points(room)
        if len(polygon) < 3:
            continue
        footprint = msp.add_lwpolyline(
            [(x + offset_x, y + offset_y) for x, y in polygon],
            close=True,
            dxfattribs={"layer": "A-WALL"},
        )
        footprint.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "SITE_BUILDING_ROOM",
                f"sheet_layout={layout_name}",
                f"room_id={_value(room, 'id', '')}",
                "source_status=preliminary",
                audit_tag,
            ),
        )
        entity_count += 1

    area_m2 = _polygon_area(site.vertices) / 1_000_000.0
    width_m = (
        max(point[0] for point in site.vertices)
        - min(point[0] for point in site.vertices)
    ) / 1000.0
    depth_m = (
        max(point[1] for point in site.vertices)
        - min(point[1] for point in site.vertices)
    ) / 1000.0
    label = msp.add_text(
        f"LOT {width_m:.2f} x {depth_m:.2f}m / {area_m2:.2f}m2 / {area_m2 / 4.0:.2f} sq.wah",
        dxfattribs={"layer": "C-TEXT", "height": 300.0},
    )
    label.set_placement(Vec2(min_x, max_y + 500.0))
    label.set_xdata(APPID_SCAFFOLD, xdata)
    entity_count += 1

    dimension_xdata = xdata_strings(
        "SITE_DIMENSION",
        f"sheet_layout={layout_name}",
        f"width_mm={(max_x - min_x):g}",
        f"depth_mm={(max_y - min_y):g}",
        "source_status=calculated_from_site_boundary",
        audit_tag,
    )
    entity_count += _add_measurement_annotation(
        msp,
        start=(min_x, min_y - 420.0),
        end=(max_x, min_y - 420.0),
        label=f"{width_m:.2f} m",
        layer="C-DIMS",
        xdata=dimension_xdata,
        text_height=300.0,
    )
    entity_count += _add_measurement_annotation(
        msp,
        start=(min_x - 420.0, min_y),
        end=(min_x - 420.0, max_y),
        label=f"{depth_m:.2f} m",
        layer="C-DIMS",
        xdata=dimension_xdata,
        text_height=300.0,
    )

    missing_features = [
        name
        for name, values in (
            ("UTILITIES", site.utility_connections),
            ("ACCESS", site.access_points),
            ("DRAINAGE", site.drainage_routes),
        )
        if not values
    ]
    if missing_features:
        needs_data = msp.add_text(
            "SITE NEEDS DATA: " + ", ".join(missing_features),
            dxfattribs={"layer": "A-ANNO", "height": 300.0},
        )
        needs_data.set_placement(Vec2(min_x, max_y + 1_300.0))
        needs_data.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "SITE_FEATURES_NEEDS_DATA",
                f"sheet_layout={layout_name}",
                "missing=" + ",".join(missing_features),
                "source_status=needs_data",
                audit_tag,
            ),
        )
        entity_count += 1

    from app.services.generators.drawing_orientation import resolve_drawing_orientation
    angle = math.radians(resolve_drawing_orientation(orientation, site).north_arrow_deg)
    north_origin = (max_x - 600.0, max_y - 600.0)
    north_end = (
        north_origin[0] + math.cos(angle) * 600.0,
        north_origin[1] + math.sin(angle) * 600.0,
    )
    arrow = msp.add_line(north_origin, north_end, dxfattribs={"layer": "C-TEXT"})
    arrow.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            "SITE_NORTH",
            f"sheet_layout={layout_name}",
            f"orientation={orientation}",
            audit_tag,
        ),
    )
    north = msp.add_text("N", dxfattribs={"layer": "C-TEXT", "height": 350.0})
    north.set_placement(Vec2(north_end[0] + 80.0, north_end[1] + 80.0))
    north.set_xdata(APPID_SCAFFOLD, xdata)
    entity_count += 2

    note = msp.add_text(
        "SITE BASELINE - VERIFY SURVEY, SETBACKS, ROAD LEVELS AND SERVICES",
        dxfattribs={"layer": "A-ANNO", "height": 300.0},
    )
    note.set_placement(Vec2(min_x, max_y + 900.0))
    note.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            "SITE_NOTE",
            f"sheet_layout={layout_name}",
            "source_status=preliminary",
            audit_tag,
        ),
    )
    entity_count += 1

    bounds = (min_x - 1200.0, min_y - 1300.0, max_x + 1200.0, max_y + 1800.0)
    if not preserve_frozen_annotations:
        # Floor layouts print independently of A-101. Use the same measurement
        # and service lanes before fitting this viewport, in the floor frame.
        from app.services.generators.discipline_dxf_package import _reflow_site_annotations

        rows = [msp[i] for i in range(first_entity, len(msp))]
        _reflow_site_annotations(rows, floor_sheet=True)
        # Keep the source bearing. The shaft alone cannot distinguish N from S.
        center = Vec2(min_x - 2500.0, max_y + 1200.0)
        direction = Vec2.from_angle(angle)
        tip = center + direction * 600.0
        arrow.dxf.start = center - direction * 600.0
        arrow.dxf.end = tip
        base = tip - direction * 350.0
        wing = direction.orthogonal() * 200.0
        head = msp.add_lwpolyline(
            [base - wing, tip, base + wing], dxfattribs={"layer": "C-TEXT"},
        )
        head.set_xdata(APPID_SCAFFOLD, arrow.get_xdata(APPID_SCAFFOLD))
        north.set_placement(center + Vec2(0, 950), align=TextEntityAlignment.CENTER)
        entity_count += 1
        ink = bbox.extents([*rows, head], fast=False)
        bounds = (
            min(bounds[0], ink.extmin.x - 300.0), min(bounds[1], ink.extmin.y - 300.0),
            max(bounds[2], ink.extmax.x + 300.0), max(bounds[3], ink.extmax.y + 300.0),
        )

    return ArchitecturalSheetView(
        layout_name=layout_name,
        drawing_title="SITE PLAN",
        sheet_number="A2-01",
        bounds=bounds,
        entity_count=entity_count,
        source_status="verified"
        if site.source_status in {"verified", "engineer_verified"}
        else "preliminary",
        source_refs=(
            str(site.source_ref.get("source_table", "bim.site_boundary_vertices")),
        )
        + (("brief.site.setbacks",) if site.setback_rules else ()),
        model_kind="site_plan",
    )
