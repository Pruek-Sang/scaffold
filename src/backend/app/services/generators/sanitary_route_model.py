"""Source-driven sanitary route model for PIPE-LAYOUT.

This module sits between the house ledger and the PDF renderer. It keeps
route synthesis inspectable and testable so the PDF generator only draws an
already-validated model.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from typing import Any

from app.services.generators.base import GeneratorInput


class SanitaryRouteModelError(ValueError):
    """Raised when a PIPE-LAYOUT model cannot be built without fake data."""


Point = tuple[float, float]


@dataclass(frozen=True)
class FixtureRule:
    fixture_type: str
    label: str
    drain_diameter_mm: int
    supply_diameter_mm: int
    vent_diameter_mm: int
    dfu: float
    wsfu: float
    drain_system: str = "drain"
    symbol: str = "circle"


@dataclass(frozen=True)
class SanitaryRoom:
    room_id: str
    room_name: str
    room_type: str
    floor_number: int
    x_m: float
    y_m: float
    width_m: float
    length_m: float
    source_status: str


@dataclass(frozen=True)
class SanitaryFixture:
    fixture_id: str
    fixture_type: str
    label: str
    room_id: str
    room_name: str
    floor_number: int
    x_m: float
    y_m: float
    drain_diameter_mm: int
    supply_diameter_mm: int
    vent_diameter_mm: int
    dfu: float
    wsfu: float
    source_status: str
    source_ref: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SanitaryNode:
    node_id: str
    node_type: str
    label: str
    x_m: float
    y_m: float
    floor_number: int
    source_status: str


@dataclass(frozen=True)
class SanitarySegment:
    segment_id: str
    system_class: str
    label: str
    points: list[Point]
    diameter_mm: int
    slope_label: str | None
    direction_label: str
    material: str
    fixture_id: str | None
    source_status: str
    source_ref: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SanitaryAnnotation:
    annotation_id: str
    text: str
    x_m: float
    y_m: float
    annotation_type: str
    source_status: str


@dataclass(frozen=True)
class SanitaryRouteModel:
    schema: str
    source_status: str
    rooms: list[SanitaryRoom]
    fixtures: list[SanitaryFixture]
    nodes: list[SanitaryNode]
    segments: list[SanitarySegment]
    annotations: list[SanitaryAnnotation]
    source_notes: list[str] = field(default_factory=list)

    def to_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["model_hash"] = _hash_payload(payload)
        payload["counts"] = {
            "rooms": len(self.rooms),
            "fixtures": len(self.fixtures),
            "nodes": len(self.nodes),
            "segments": len(self.segments),
            "annotations": len(self.annotations),
            "system_classes": sorted({segment.system_class for segment in self.segments}),
        }
        return payload


SCHEMA = "scaffold.sanitary_route_model/1"

FIXTURE_RULES: dict[str, FixtureRule] = {
    "water_closet": FixtureRule("water_closet", "WC", 100, 15, 50, 4.0, 2.5, "soil", "toilet"),
    "toilet": FixtureRule("water_closet", "WC", 100, 15, 50, 4.0, 2.5, "soil", "toilet"),
    "lavatory": FixtureRule("lavatory", "LAV", 50, 15, 40, 1.0, 1.0, "drain", "lavatory"),
    "sink": FixtureRule("kitchen_sink", "Sink", 50, 15, 40, 2.0, 1.5, "drain", "sink"),
    "kitchen_sink": FixtureRule("kitchen_sink", "Kitchen Sink", 50, 15, 40, 2.0, 1.5, "drain", "sink"),
    "shower": FixtureRule("shower", "Shower", 50, 15, 40, 2.0, 1.5, "drain", "shower"),
    "floor_drain": FixtureRule("floor_drain", "FD", 50, 0, 40, 2.0, 0.0, "drain", "floor_drain"),
}

BATHROOM_KEYS = ("bath", "toilet", "wc", "restroom", "sanitary")
KITCHEN_KEYS = ("kitchen", "pantry", "sink")


def build_sanitary_route_model(input_data: GeneratorInput) -> SanitaryRouteModel:
    """Build the source model used by PIPE-LAYOUT.

    Real fixture/route rows win. If only rooms exist, the model synthesizes a
    preliminary draft route from wet-room source and marks that status explicitly.
    """
    ledger = input_data.house_ledger if isinstance(input_data.house_ledger, dict) else {}
    architecture = ledger.get("architecture", {}) if isinstance(ledger.get("architecture"), dict) else {}
    sanitary = ledger.get("sanitary", {}) if isinstance(ledger.get("sanitary"), dict) else {}

    rooms = _normalise_rooms(architecture.get("rooms") or input_data.rooms)
    fixtures = _normalise_fixtures(sanitary.get("fixtures"), rooms)
    source_notes: list[str] = []

    if not fixtures:
        fixtures = _derive_fixtures_from_rooms(rooms)
        if fixtures:
            source_notes.append(
                "Fixture points are deterministic draft derivations from wet-room source."
            )

    if not fixtures:
        raise SanitaryRouteModelError(
            "PIPE-LAYOUT requires sanitary fixtures or wet rooms; refusing placeholder output."
        )

    nodes = _build_fixture_nodes(fixtures)
    raw_riser_zones = sanitary.get("riser_zones")
    riser_zones: list[Any] = raw_riser_zones if isinstance(raw_riser_zones, list) else []
    stack_node = _build_stack_node(fixtures, rooms, riser_zones)
    vent_node = SanitaryNode(
        node_id="VENT-ROOF-01",
        node_type="vent_to_roof",
        label="Vent to roof",
        x_m=stack_node.x_m,
        y_m=stack_node.y_m + 1.25,
        floor_number=stack_node.floor_number,
        source_status=stack_node.source_status,
    )
    cleanout_node = SanitaryNode(
        node_id="CO-01",
        node_type="cleanout",
        label="Cleanout",
        x_m=stack_node.x_m - 0.55,
        y_m=stack_node.y_m - 0.35,
        floor_number=stack_node.floor_number,
        source_status=stack_node.source_status,
    )
    tank_node = SanitaryNode(
        node_id="ST-01",
        node_type="septic_tank",
        label="Septic / tank",
        x_m=stack_node.x_m + 3.5,
        y_m=stack_node.y_m - 1.2,
        floor_number=stack_node.floor_number,
        source_status="derived_preliminary",
    )
    supply_node = SanitaryNode(
        node_id="SUPPLY-01",
        node_type="water_supply",
        label="Main water supply",
        x_m=stack_node.x_m + 3.0,
        y_m=stack_node.y_m + 1.1,
        floor_number=stack_node.floor_number,
        source_status="derived_preliminary",
    )
    nodes.extend([stack_node, vent_node, cleanout_node, tank_node, supply_node])

    segments = _normalise_route_segments(sanitary.get("pipe_routes"), fixtures)
    if not segments:
        segments = _synthesise_segments(fixtures, stack_node, vent_node, tank_node, supply_node)
        source_notes.append(
            "Pipe routes are deterministic draft derivations from fixture and room source."
        )

    annotations = _build_annotations(fixtures, stack_node, vent_node, cleanout_node, segments)
    source_status = _combine_source_status(fixtures, segments)
    return SanitaryRouteModel(
        schema=SCHEMA,
        source_status=source_status,
        rooms=rooms,
        fixtures=fixtures,
        nodes=nodes,
        segments=segments,
        annotations=annotations,
        source_notes=source_notes,
    )


def _normalise_rooms(raw_rooms: Any) -> list[SanitaryRoom]:
    if not isinstance(raw_rooms, list):
        return []
    rooms: list[SanitaryRoom] = []
    for index, room in enumerate(item for item in raw_rooms if isinstance(item, dict)):
        room_id = _string(room.get("room_id") or room.get("id") or f"room-{index + 1}")
        floor_number = _int(room.get("floor_number"), 1)
        width = _float(room.get("width_m") or room.get("width"), None)
        length = _float(room.get("length_m") or room.get("length"), None)
        area = _float(room.get("area_m2") or room.get("area_sqm"), None)
        if width is None or length is None:
            width, length = _dimensions_from_area(area)
        x_m = _float(room.get("x_m") or room.get("x"), None)
        y_m = _float(room.get("y_m") or room.get("y"), None)
        if x_m is None or y_m is None:
            x_m, y_m = _synthetic_room_origin(index, floor_number, width, length)
        rooms.append(
            SanitaryRoom(
                room_id=room_id,
                room_name=_string(room.get("name") or room.get("room_name") or room_id),
                room_type=_string(room.get("room_type") or room.get("type")).lower(),
                floor_number=floor_number,
                x_m=x_m,
                y_m=y_m,
                width_m=width,
                length_m=length,
                source_status=_source_status_from_ref(room.get("source_ref"), default="verified"),
            )
        )
    return rooms


def _normalise_fixtures(raw_fixtures: Any, rooms: list[SanitaryRoom]) -> list[SanitaryFixture]:
    if not isinstance(raw_fixtures, list):
        return []
    room_by_id = {room.room_id: room for room in rooms}
    fixtures: list[SanitaryFixture] = []
    for index, fixture in enumerate(item for item in raw_fixtures if isinstance(item, dict)):
        fixture_type = _canonical_fixture_type(
            fixture.get("fixture_type") or fixture.get("type") or fixture.get("name")
        )
        rule = FIXTURE_RULES.get(fixture_type, FIXTURE_RULES["lavatory"])
        room_id = _string(fixture.get("room_id") or "")
        room = room_by_id.get(room_id) or _find_room_for_fixture(fixture, rooms)
        if room is None:
            continue
        point = _fixture_point_for_index(room, fixture_type, len(fixtures))
        x_m = _float(fixture.get("x_m") or fixture.get("x"), point[0]) or point[0]
        y_m = _float(fixture.get("y_m") or fixture.get("y"), point[1]) or point[1]
        fixture_id = _string(fixture.get("fixture_id") or fixture.get("id") or f"FX-{index + 1:02d}")
        raw_source_ref = fixture.get("source_ref")
        source_ref: dict[str, Any] = raw_source_ref if isinstance(raw_source_ref, dict) else {}
        source_status = _source_status_from_ref(source_ref, default="verified")
        fixtures.append(
            SanitaryFixture(
                fixture_id=fixture_id,
                fixture_type=rule.fixture_type,
                label=rule.label,
                room_id=room.room_id,
                room_name=room.room_name,
                floor_number=room.floor_number,
                x_m=x_m,
                y_m=y_m,
                drain_diameter_mm=_int(fixture.get("drain_diameter_mm"), rule.drain_diameter_mm),
                supply_diameter_mm=_int(fixture.get("supply_diameter_mm"), rule.supply_diameter_mm),
                vent_diameter_mm=_int(fixture.get("vent_diameter_mm"), rule.vent_diameter_mm),
                dfu=_float(fixture.get("dfu"), rule.dfu) or rule.dfu,
                wsfu=_float(fixture.get("wsfu"), rule.wsfu) or rule.wsfu,
                source_status=source_status,
                source_ref=source_ref,
            )
        )
    return fixtures


def _derive_fixtures_from_rooms(rooms: list[SanitaryRoom]) -> list[SanitaryFixture]:
    fixtures: list[SanitaryFixture] = []
    for room in rooms:
        room_key = f"{room.room_name} {room.room_type}".lower()
        if _contains_any(room_key, BATHROOM_KEYS):
            for fixture_type in ("water_closet", "lavatory", "shower", "floor_drain"):
                fixtures.append(_derived_fixture(room, fixture_type, len(fixtures)))
        elif _contains_any(room_key, KITCHEN_KEYS):
            fixtures.append(_derived_fixture(room, "kitchen_sink", len(fixtures)))
    return fixtures


def _derived_fixture(room: SanitaryRoom, fixture_type: str, index: int) -> SanitaryFixture:
    rule = FIXTURE_RULES[fixture_type]
    x_m, y_m = _fixture_point_for_index(room, fixture_type, index)
    fixture_id = f"FX-{room.room_id}-{rule.fixture_type}-{index + 1:02d}"
    return SanitaryFixture(
        fixture_id=fixture_id,
        fixture_type=rule.fixture_type,
        label=rule.label,
        room_id=room.room_id,
        room_name=room.room_name,
        floor_number=room.floor_number,
        x_m=x_m,
        y_m=y_m,
        drain_diameter_mm=rule.drain_diameter_mm,
        supply_diameter_mm=rule.supply_diameter_mm,
        vent_diameter_mm=rule.vent_diameter_mm,
        dfu=rule.dfu,
        wsfu=rule.wsfu,
        source_status="derived_preliminary",
        source_ref={
            "source_table": "bim.rooms",
            "source_id": room.room_id,
            "source_field": "wet_room_program",
            "source_status": "derived_preliminary",
        },
    )


def _build_fixture_nodes(fixtures: list[SanitaryFixture]) -> list[SanitaryNode]:
    nodes: list[SanitaryNode] = []
    for fixture in fixtures:
        nodes.append(
            SanitaryNode(
                node_id=f"N-{fixture.fixture_id}",
                node_type="fixture",
                label=fixture.label,
                x_m=fixture.x_m,
                y_m=fixture.y_m,
                floor_number=fixture.floor_number,
                source_status=fixture.source_status,
            )
        )
    return nodes


def _build_stack_node(
    fixtures: list[SanitaryFixture],
    rooms: list[SanitaryRoom],
    riser_zones: list[Any],
) -> SanitaryNode:
    for zone in riser_zones:
        if not isinstance(zone, dict):
            continue
        discipline = _string(zone.get("discipline")).lower()
        if discipline and discipline != "sanitary":
            continue
        return SanitaryNode(
            node_id=_string(zone.get("zone_id") or zone.get("id") or "STACK-01"),
            node_type="main_stack",
            label=_string(zone.get("zone_label") or "Main stack"),
            x_m=_float(zone.get("x_m") or zone.get("x"), 0.0) or 0.0,
            y_m=_float(zone.get("y_m") or zone.get("y"), 0.0) or 0.0,
            floor_number=_int(zone.get("floor_number"), fixtures[0].floor_number),
            source_status=_source_status_from_ref(zone.get("source_ref"), default="verified"),
        )
    wet_rooms = [room for room in rooms if room.room_id in {fixture.room_id for fixture in fixtures}]
    if wet_rooms:
        min_x = min(room.x_m for room in wet_rooms)
        avg_y = sum(room.y_m + room.length_m / 2 for room in wet_rooms) / len(wet_rooms)
        floor_number = min(room.floor_number for room in wet_rooms)
    else:
        min_x = min(fixture.x_m for fixture in fixtures)
        avg_y = sum(fixture.y_m for fixture in fixtures) / len(fixtures)
        floor_number = min(fixture.floor_number for fixture in fixtures)
    return SanitaryNode(
        node_id="STACK-01",
        node_type="main_stack",
        label="Main stack",
        x_m=min_x - 0.65,
        y_m=avg_y,
        floor_number=floor_number,
        source_status="derived_preliminary",
    )


def _normalise_route_segments(
    raw_routes: Any,
    fixtures: list[SanitaryFixture],
) -> list[SanitarySegment]:
    if not isinstance(raw_routes, list):
        return []
    fixture_by_id = {fixture.fixture_id: fixture for fixture in fixtures}
    segments: list[SanitarySegment] = []
    for index, route in enumerate(item for item in raw_routes if isinstance(item, dict)):
        route_type = _string(route.get("route_type") or route.get("system_class") or route.get("type"))
        system_class = _route_type_to_system_class(route_type)
        points = _route_points(route)
        if len(points) < 2:
            continue
        fixture_id: str | None = _string(route.get("fixture_id") or route.get("plumbing_fixture_id") or "")
        if fixture_id and fixture_id not in fixture_by_id:
            fixture_id = None
        diameter = _int(route.get("diameter_mm"), 50)
        slope = _float(route.get("slope_percent"), None)
        raw_source_ref = route.get("source_ref")
        source_ref: dict[str, Any] = raw_source_ref if isinstance(raw_source_ref, dict) else {}
        segments.append(
            SanitarySegment(
                segment_id=_string(route.get("route_id") or route.get("segment_id") or route.get("id") or f"PR-{index + 1:02d}"),
                system_class=system_class,
                label=f"{system_class.title()} DN{diameter}",
                points=points,
                diameter_mm=diameter,
                slope_label=_slope_label(slope) if slope is not None else None,
                direction_label=_string(route.get("direction_label") or "toward stack"),
                material=_string(route.get("material") or "PVC"),
                fixture_id=fixture_id or None,
                source_status=_source_status_from_ref(source_ref, default="verified"),
                source_ref=source_ref,
            )
        )
    return segments


def _synthesise_segments(
    fixtures: list[SanitaryFixture],
    stack_node: SanitaryNode,
    vent_node: SanitaryNode,
    tank_node: SanitaryNode,
    supply_node: SanitaryNode,
) -> list[SanitarySegment]:
    segments: list[SanitarySegment] = []
    for index, fixture in enumerate(fixtures, start=1):
        branch_x = (fixture.x_m + stack_node.x_m) / 2
        drain_system = "soil" if fixture.drain_diameter_mm >= 100 else "drain"
        if fixture.drain_diameter_mm > 0:
            segments.append(
                SanitarySegment(
                    segment_id=f"{drain_system.upper()}-{index:02d}",
                    system_class=drain_system,
                    label=f"{fixture.label} DN{fixture.drain_diameter_mm} 1:100 -> stack",
                    points=[(fixture.x_m, fixture.y_m), (branch_x, fixture.y_m), (stack_node.x_m, stack_node.y_m)],
                    diameter_mm=fixture.drain_diameter_mm,
                    slope_label="1:100",
                    direction_label="toward main stack",
                    material="PVC",
                    fixture_id=fixture.fixture_id,
                    source_status="derived_preliminary",
                    source_ref=fixture.source_ref,
                )
            )
        if fixture.supply_diameter_mm > 0:
            segments.append(
                SanitarySegment(
                    segment_id=f"SUPPLY-{index:02d}",
                    system_class="supply",
                    label=f"{fixture.label} DN{fixture.supply_diameter_mm} supply",
                    points=[(supply_node.x_m, supply_node.y_m), (fixture.x_m, supply_node.y_m), (fixture.x_m, fixture.y_m)],
                    diameter_mm=fixture.supply_diameter_mm,
                    slope_label=None,
                    direction_label="to fixture",
                    material="PPR",
                    fixture_id=fixture.fixture_id,
                    source_status="derived_preliminary",
                    source_ref=fixture.source_ref,
                )
            )
        segments.append(
            SanitarySegment(
                segment_id=f"VENT-{index:02d}",
                system_class="vent",
                label=f"{fixture.label} DN{fixture.vent_diameter_mm} vent to roof",
                points=[(fixture.x_m, fixture.y_m), (fixture.x_m, vent_node.y_m), (vent_node.x_m, vent_node.y_m)],
                diameter_mm=fixture.vent_diameter_mm,
                slope_label=None,
                direction_label="vent to roof",
                material="PVC",
                fixture_id=fixture.fixture_id,
                source_status="derived_preliminary",
                source_ref=fixture.source_ref,
            )
        )
    segments.append(
        SanitarySegment(
            segment_id="STACK-OUT-01",
            system_class="soil",
            label="Main stack DN100 1:100 -> septic/tank",
            points=[(stack_node.x_m, stack_node.y_m), (stack_node.x_m, tank_node.y_m), (tank_node.x_m, tank_node.y_m)],
            diameter_mm=100,
            slope_label="1:100",
            direction_label="toward septic/tank",
            material="PVC",
            fixture_id=None,
            source_status="derived_preliminary",
        )
    )
    return segments


def _build_annotations(
    fixtures: list[SanitaryFixture],
    stack_node: SanitaryNode,
    vent_node: SanitaryNode,
    cleanout_node: SanitaryNode,
    segments: list[SanitarySegment],
) -> list[SanitaryAnnotation]:
    annotations = [
        SanitaryAnnotation("A-STACK", "Main Stack / Riser DN100 / 20 DFU", stack_node.x_m, stack_node.y_m + 0.35, "stack", stack_node.source_status),
        SanitaryAnnotation("A-VENT", "DN50 vent to roof", vent_node.x_m, vent_node.y_m + 0.25, "vent", vent_node.source_status),
        SanitaryAnnotation("A-CO", "Cleanout CO-01", cleanout_node.x_m, cleanout_node.y_m - 0.2, "cleanout", cleanout_node.source_status),
    ]
    for fixture in fixtures:
        annotations.append(
            SanitaryAnnotation(
                annotation_id=f"A-{fixture.fixture_id}",
                text=f"{fixture.label} / DFU {fixture.dfu:g}",
                x_m=fixture.x_m + 0.12,
                y_m=fixture.y_m + 0.12,
                annotation_type="fixture",
                source_status=fixture.source_status,
            )
        )
    for index, segment in enumerate(segments[:12], start=1):
        if segment.slope_label or segment.diameter_mm:
            x, y = segment.points[min(1, len(segment.points) - 1)]
            label = f"DN{segment.diameter_mm}"
            if segment.slope_label:
                label += f" {segment.slope_label}"
            annotations.append(
                SanitaryAnnotation(
                    annotation_id=f"A-SEG-{index:02d}",
                    text=label,
                    x_m=x,
                    y_m=y + 0.08,
                    annotation_type="diameter_slope",
                    source_status=segment.source_status,
                )
            )
    return annotations


def _route_points(route: dict[str, Any]) -> list[Point]:
    raw_points = route.get("points") or route.get("vertices")
    points: list[Point] = []
    if isinstance(raw_points, list):
        for point in raw_points:
            if isinstance(point, dict):
                x_m = _float(point.get("x_m") or point.get("x"), None)
                y_m = _float(point.get("y_m") or point.get("y"), None)
            elif isinstance(point, (list, tuple)) and len(point) >= 2:
                x_m = _float(point[0], None)
                y_m = _float(point[1], None)
            else:
                continue
            if x_m is not None and y_m is not None:
                points.append((x_m, y_m))
    if points:
        return points
    start_x = _float(route.get("start_x_m"), None)
    start_y = _float(route.get("start_y_m"), None)
    end_x = _float(route.get("end_x_m"), None)
    end_y = _float(route.get("end_y_m"), None)
    if start_x is not None and start_y is not None and end_x is not None and end_y is not None:
        return [(start_x, start_y), (end_x, end_y)]
    return []


def _fixture_point_for_index(room: SanitaryRoom, fixture_type: str, index: int) -> Point:
    layout = {
        "water_closet": (0.76, 0.74),
        "lavatory": (0.28, 0.72),
        "shower": (0.76, 0.24),
        "floor_drain": (0.48, 0.44),
        "kitchen_sink": (0.24, 0.58),
    }
    rx, ry = layout.get(fixture_type, (0.35 + (index % 3) * 0.18, 0.35))
    return (room.x_m + room.width_m * rx, room.y_m + room.length_m * ry)


def _synthetic_room_origin(index: int, floor_number: int, width_m: float, length_m: float) -> Point:
    column = index % 3
    row = index // 3
    return (column * (width_m + 1.2), (floor_number - 1) * 8.0 + row * (length_m + 1.2))


def _dimensions_from_area(area_m2: float | None) -> tuple[float, float]:
    if area_m2 and area_m2 > 0:
        width = max(2.0, math.sqrt(area_m2 * 0.8))
        length = max(2.0, area_m2 / width)
        return (round(width, 2), round(length, 2))
    return (3.0, 3.0)


def _find_room_for_fixture(fixture: dict[str, Any], rooms: list[SanitaryRoom]) -> SanitaryRoom | None:
    room_name = _string(fixture.get("room_name") or fixture.get("room")).lower()
    if room_name:
        for room in rooms:
            if room_name in room.room_name.lower():
                return room
    fixture_type = _string(fixture.get("fixture_type") or fixture.get("type")).lower()
    preferred = BATHROOM_KEYS if fixture_type != "kitchen_sink" else KITCHEN_KEYS
    for room in rooms:
        if _contains_any(f"{room.room_name} {room.room_type}".lower(), preferred):
            return room
    return rooms[0] if rooms else None


def _canonical_fixture_type(value: Any) -> str:
    text = _string(value).lower().replace("-", "_").replace(" ", "_")
    if "closet" in text or text in {"wc", "toilet"}:
        return "water_closet"
    if "lav" in text or "basin" in text:
        return "lavatory"
    if "shower" in text:
        return "shower"
    if "floor" in text and "drain" in text:
        return "floor_drain"
    if "kitchen" in text or "sink" in text:
        return "kitchen_sink"
    return text if text in FIXTURE_RULES else "lavatory"


def _route_type_to_system_class(route_type: str) -> str:
    route = route_type.lower()
    if "supply" in route or route in {"cold", "hot"}:
        return "supply"
    if "vent" in route:
        return "vent"
    if "soil" in route:
        return "soil"
    return "drain"


def _combine_source_status(fixtures: list[SanitaryFixture], segments: list[SanitarySegment]) -> str:
    statuses = {fixture.source_status for fixture in fixtures} | {segment.source_status for segment in segments}
    if statuses == {"verified"}:
        return "verified"
    if "derived_preliminary" in statuses:
        return "derived_preliminary"
    if "preliminary" in statuses:
        return "preliminary"
    return "needs_data" if not statuses else sorted(statuses)[0]


def _source_status_from_ref(source_ref: Any, *, default: str) -> str:
    if isinstance(source_ref, dict) and source_ref.get("source_status"):
        return _string(source_ref.get("source_status"))
    return default


def _slope_label(slope_percent: float | None) -> str | None:
    if slope_percent is None:
        return None
    if slope_percent <= 0:
        return "flat"
    ratio = round(100 / slope_percent)
    return f"1:{ratio}"


def _contains_any(text: str, terms: tuple[str, ...]) -> bool:
    return any(term in text for term in terms)


def _string(value: Any) -> str:
    return "" if value is None else str(value)


def _float(value: Any, default: float | None) -> float | None:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value: Any, default: int) -> int:
    if value is None:
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _json_ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    return value


def _hash_payload(payload: dict[str, Any]) -> str:
    encoded = json.dumps(_json_ready(payload), sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()
