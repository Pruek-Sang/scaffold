"""Source-driven sanitary route model for PIPE-LAYOUT.

This module sits between the house ledger and the PDF renderer. It keeps
route synthesis inspectable and testable so the PDF generator only draws an
already-validated model.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_EVEN

import json
import math
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from typing import Any

from app.services.calculators.stair_geometry import ENCLOSED_STOREYS_CIRCULATION_RULE
from app.services.house_traits import has_template
from app.services.generators.base import GeneratorInput
from app.services.generators.sanitary_fixture_presentation import resolve_fixture_presentation


class SanitaryRouteModelError(ValueError):
    """Raised when a PIPE-LAYOUT model cannot be built without fake data."""


Point = tuple[float, float]


@dataclass(frozen=True)
class FixtureRule:
    fixture_type: str
    label: str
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
    slope_label: str
    source_status: str
    source_ref: dict[str, Any] = field(default_factory=dict)
    display_id: str = ""
    presentation: dict[str, Any] = field(default_factory=dict)
    catalog_ref: str | None = None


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
    floor_number: int | None = None
    start_floor_number: int | None = None
    end_floor_number: int | None = None
    display_id: str = ""
    # Parallel source elevations; an empty list means XY-only, not level zero.
    elevations_m: list[float | None] = field(default_factory=list)

    @property
    def is_interfloor_riser(self) -> bool:
        return (
            self.direction_label.strip().casefold() == "vertical riser"
            and self.start_floor_number is not None and self.end_floor_number is not None
            and self.start_floor_number != self.end_floor_number
        )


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
    roof_vent: dict[str, Any] | None = None

    def to_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.roof_vent is None:
            payload.pop("roof_vent")
        payload["model_hash"] = _hash_payload(_route_model_semantic_payload(self))
        payload["counts"] = {
            "rooms": len(self.rooms),
            "fixtures": len(self.fixtures),
            "nodes": len(self.nodes),
            "segments": len(self.segments),
            "annotations": len(self.annotations),
            "system_classes": sorted({segment.system_class for segment in self.segments}),
        }
        payload["validation"] = _validate_route_connectivity(
            self.fixtures,
            self.segments,
            self.nodes,
        )
        return payload


SCHEMA = "scaffold.sanitary_route_model/2"
SEMANTIC_SCHEMA = "scaffold.sanitary_route_model.semantic/1"

FIXTURE_RULES: dict[str, FixtureRule] = {
    "water_closet": FixtureRule("water_closet", "WC", "soil", "toilet"),
    "toilet": FixtureRule("water_closet", "WC", "soil", "toilet"),
    "lavatory": FixtureRule("lavatory", "LAV", "drain", "lavatory"),
    "sink": FixtureRule("kitchen_sink", "Sink", "drain", "sink"),
    "kitchen_sink": FixtureRule("kitchen_sink", "Kitchen Sink", "drain", "sink"),
    "shower": FixtureRule("shower", "Shower", "drain", "shower"),
    "floor_drain": FixtureRule("floor_drain", "FD", "drain", "floor_drain"),
}

BATHROOM_KEYS = ("bath", "toilet", "wc", "restroom", "sanitary")
KITCHEN_KEYS = ("kitchen", "pantry", "sink")


def with_riser_labels(model: SanitaryRouteModel) -> SanitaryRouteModel:
    """Use the same two-storey reference on each plan without changing a frozen quantity or model hash."""
    risers = [replace(seg, floor_number=None) for seg in model.segments if seg.is_interfloor_riser and seg.elevations_m]
    if not risers:
        return model
    _, labelled = _assign_display_ids([], risers)
    labels = {seg.segment_id: seg.display_id for seg in labelled}
    return replace(model, segments=[
        replace(seg, display_id=labels[seg.segment_id]) if seg.segment_id in labels else seg for seg in model.segments
    ])


def _assign_display_ids(
    fixtures: list[SanitaryFixture], segments: list[SanitarySegment]
) -> tuple[list[SanitaryFixture], list[SanitarySegment]]:
    """Bind human references before any renderer filters or rotates the model.

    Sequence within a floor/type uses engineering placement, never database
    identity or viewport position. Room crops, rail placement and input-list
    order therefore cannot renumber the same fixture between a plan, detail
    and schedule or between equivalent design runs.
    """
    fixture_codes = {
        "water_closet": "WC", "lavatory": "LAV", "shower": "SHR",
        "floor_drain": "FD", "kitchen_sink": "KS",
    }
    system_codes = {
        "supply": "CW", "supply_cold": "CW", "supply_hot": "HW", "soil": "DR",
        "waste": "DR", "drain": "DR", "vent": "VT",
    }
    fixture_ids: dict[str, str] = {}
    route_ids: dict[str, str] = {}
    counts: dict[str, int] = {}
    for fixture in sorted(
        fixtures,
        key=lambda item: (
            item.floor_number,
            item.y_m,
            item.x_m,
            item.fixture_type,
            item.room_name.casefold(),
            item.label.casefold(),
            item.drain_diameter_mm,
            item.supply_diameter_mm,
            item.vent_diameter_mm,
            item.dfu,
            item.wsfu,
            item.slope_label,
            item.source_status,
            item.fixture_id,
        ),
    ):
        if fixture.fixture_id in fixture_ids:
            raise SanitaryRouteModelError(f"Duplicate fixture ID: {fixture.fixture_id}")
        code = fixture_codes.get(fixture.fixture_type)
        if code is None:
            raise SanitaryRouteModelError(f"Unsupported fixture reference type: {fixture.fixture_type}")
        prefix = f"L{fixture.floor_number:02d}-{code}"
        counts[prefix] = counts.get(prefix, 0) + 1
        fixture_ids[fixture.fixture_id] = f"{prefix}-{counts[prefix]:02d}"
    counts.clear()
    for segment in sorted(
        segments,
        key=lambda item: (
            item.floor_number is None,
            item.floor_number if item.floor_number is not None else -1,
            item.start_floor_number if item.start_floor_number is not None else -1,
            item.end_floor_number if item.end_floor_number is not None else -1,
            item.system_class,
            fixture_ids.get(item.fixture_id or "", ""),
            tuple(item.points),
            item.diameter_mm,
            item.slope_label or "",
            item.direction_label,
            item.material,
            item.label,
            item.source_status,
            item.segment_id,
        ),
    ):
        if segment.segment_id in route_ids:
            raise SanitaryRouteModelError(f"Duplicate route ID: {segment.segment_id}")
        code = system_codes.get(segment.system_class)
        if code is None:
            raise SanitaryRouteModelError(f"Unsupported pipe reference system: {segment.system_class}")
        if segment.floor_number is None and (
            segment.start_floor_number is None or segment.end_floor_number is None
        ):
            raise SanitaryRouteModelError(f"Route reference has no source floor: {segment.segment_id}")
        floor_ref = (
            f"L{segment.floor_number:02d}"
            if segment.floor_number is not None
            else f"R{segment.start_floor_number:02d}-{segment.end_floor_number:02d}"
        )
        prefix = f"{floor_ref}-{code}"
        counts[prefix] = counts.get(prefix, 0) + 1
        route_ids[segment.segment_id] = f"{prefix}-{counts[prefix]:02d}"
    return (
        [replace(item, display_id=fixture_ids[item.fixture_id]) for item in fixtures],
        [replace(item, display_id=route_ids[item.segment_id]) for item in segments],
    )


def _legacy_stack_origin(
    stack: SanitaryNode, register: dict[str, Any], routes: list[dict[str, Any]],
) -> SanitaryNode:
    """Prevent reselecting a different wet wall for a pre-axis-binding single stack."""
    if not register.get("model_hash") or "axis_binding" in register:
        return stack
    saved = [r for r in routes if isinstance(r, dict) and r.get("route_id") == "STACK-OUT-01"]
    if len(saved) != 1:
        return stack
    ref = saved[0].get("source_ref") or {}
    origin = (saved[0].get("points") or [None])[0]
    if (ref.get("source_table") != "bim.plumbing_segments"
            or ref.get("source_model_hash") != register["model_hash"]
            or saved[0].get("floor_number") != stack.floor_number):
        return stack
    if not isinstance(origin, dict) or not all(
        type(origin.get(k)) in (float, int) and math.isfinite(origin[k]) for k in ("x_m", "y_m")
    ):
        raise SanitaryRouteModelError("Invalid saved stack origin")
    return replace(stack, x_m=origin["x_m"], y_m=origin["y_m"])


def _frozen_stack_axes(
    source: GeneratorInput, stacks: list[SanitaryNode], rooms: list[SanitaryRoom],
    fixtures: list[SanitaryFixture], routes: list[dict[str, Any]],
) -> tuple[list[SanitaryNode], str | None]:
    """Replay pre-register multi-storey axes only for a verifiable issued drawing.

    The historical room-centre arithmetic retains sub-millimetre precision
    lost in serialized risers. All saved axes and the final semantic digest
    must agree. New designs and explicit riser locations never use this path.
    """
    drawing = source.dxf_composition
    if not drawing or not drawing.routes or not drawing.fixtures or not routes:
        return stacks, None
    references = [item.source_ref or {} for item in drawing.routes] + [
        item.source_ref or {} for item in drawing.fixtures
    ]
    digest = references[0].get("source_model_hash")
    if not isinstance(digest, str) or len(digest) != 64 or any(
        ref.get("source_table") != "scaffold.sanitary_route_model"
        or ref.get("source_model_hash") != digest for ref in references
    ):
        return stacks, None
    if any(not isinstance(row, dict) for row in routes):
        return stacks, None
    risers = [
        row for row in routes if row.get("route_type") == "soil"
        and row.get("start_floor_number") is not None
        and row.get("end_floor_number") != row["start_floor_number"]
    ]
    if len(risers) != len(stacks) - 1:
        return stacks, None
    wet_ids = {f.room_id for f in fixtures}
    wet = [room for room in rooms if room.room_id in wet_ids]
    if not wet:
        return stacks, None
    original_x = min(room.x_m for room in wet) - 0.65
    replay = []
    for node in stacks:
        hosts = [room for room in wet if room.floor_number == node.floor_number]
        if not hosts:
            return stacks, None
        original_y = sum(room.y_m + room.length_m / 2 for room in hosts) / len(hosts)
        replay.append(replace(node, x_m=original_x, y_m=original_y))
    for lower, upper in zip(replay, replay[1:], strict=False):
        links = [r for r in risers if r["start_floor_number"] == lower.floor_number
                 and r.get("end_floor_number") == upper.floor_number]
        if len(links) != 1:
            return stacks, None
        row = links[0]
        ref = row.get("source_ref") or {}
        if ref.get("source_table") != "bim.plumbing_segments" or not ref.get("source_model_hash"):
            return stacks, None
        points = _route_points(row)
        if len(points) < 2 or any(
            math.dist(xy, (node.x_m, node.y_m)) > 0.0001
            for xy, node in ((points[0], lower), (points[-1], upper))
        ):
            return stacks, None
    return replay, digest


def build_sanitary_route_model(input_data: GeneratorInput) -> SanitaryRouteModel:
    """Build the source model used by PIPE-LAYOUT.

    Real fixture/route rows win. If only rooms exist, the model synthesizes a
    preliminary draft route from wet-room source and marks that status explicitly.
    """
    ledger = input_data.house_ledger if isinstance(input_data.house_ledger, dict) else {}
    architecture = ledger.get("architecture", {}) if isinstance(ledger.get("architecture"), dict) else {}
    sanitary = ledger.get("sanitary", {}) if isinstance(ledger.get("sanitary"), dict) else {}
    if not sanitary:
        calc_results = (
            input_data.calc_results
            if isinstance(input_data.calc_results, dict)
            else {}
        )
        calculated_sanitary = calc_results.get("sanitary")
        if isinstance(calculated_sanitary, dict):
            sanitary = calculated_sanitary
    constraints = _required_route_constraints(sanitary.get("route_constraints"))

    rooms = _normalise_rooms(architecture.get("rooms") or input_data.rooms)
    raw_fixtures = sanitary.get("fixtures")
    if isinstance(raw_fixtures, list) and input_data.dxf_composition is not None:
        protected = {item.fixture_id: {**item.presentation, "rotation_deg": item.rotation_deg}
                     for item in input_data.dxf_composition.fixtures
                     if item.fixture_id and item.presentation
                     and item.presentation.get("status") != "derived_preliminary"}
        raw_fixtures = [
            {**row, "presentation": protected[str(row.get("fixture_id") or row.get("id"))]}
            if isinstance(row, dict) and str(row.get("fixture_id") or row.get("id")) in protected
            else row for row in raw_fixtures
        ]
    fixtures = _normalise_fixtures(raw_fixtures, rooms)
    source_notes: list[str] = []

    if not fixtures:
        raise SanitaryRouteModelError(
            "PIPE-LAYOUT requires calculator-owned sanitary fixtures; refusing placeholder output."
        )

    nodes = _build_fixture_nodes(fixtures)
    raw_riser_zones = sanitary.get("riser_zones")
    riser_zones: list[Any] = raw_riser_zones if isinstance(raw_riser_zones, list) else []
    stack_nodes = _build_stack_nodes(fixtures, rooms, riser_zones)
    register = ((input_data.calc_results or {}).get("sanitary") or {}).get("route_measurements") or {}
    frozen_digest = None
    if len(stack_nodes) == 1 and not riser_zones:
        stack_nodes[0] = _legacy_stack_origin(stack_nodes[0], register, sanitary.get("pipe_routes") or [])
    elif (not riser_zones and len(stack_nodes) > 1 and not register
          and not constraints.get("wastewater_terminal") and not _uses_enclosed_source(input_data)):
        stack_nodes, frozen_digest = _frozen_stack_axes(
            input_data, stack_nodes, rooms, fixtures, sanitary.get("pipe_routes") or [],
        )
    terminal = constraints.get("wastewater_terminal")
    # New drafts freeze the common axis at creation. An older snapshot with
    # the same pilot layout retains its own stack, routes and model hash.
    handedness = 1.0
    draft_axis = input_data.spec_json.get("pilot_wc_axis")
    if draft_axis is not None:
        from app.services.pilot_stack_review import FOOTING_SCHEMA, common_wc_axis

        if riser_zones or terminal is not None or [s.floor_number for s in stack_nodes] != [1, 2]:
            raise SanitaryRouteModelError("Pilot stack conflicts with project routing inputs")
        hosts = [{"room_id": f.room_id, "floor_number": f.floor_number, "fixture_type": f.fixture_type}
                 for f in fixtures]
        proof = common_wc_axis(
            input_data.spec_json, {"fixtures": hosts, "route_constraints": constraints},
            screen_vent=draft_axis.get("schema") in ("scaffold.pilot_wc_axis/2", FOOTING_SCHEMA),
            clear_footings=draft_axis.get("schema") == FOOTING_SCHEMA,
        )
        if draft_axis != proof:
            raise SanitaryRouteModelError("Pilot stack differs from frozen WC hosts or structural projection")
        handedness = -1.0 if draft_axis["mirror_x"] else 1.0
        stack_nodes = [replace(s, x_m=draft_axis["x_m"], y_m=draft_axis["y_m"]) for s in stack_nodes]
    if _uses_enclosed_source(input_data) and terminal is not None and not riser_zones:
        tank_point = float(terminal["x_m"]), float(terminal["y_m"])
        original = stack_nodes[0]
        outlet = _site_stack_outlet(original, tank_point, constraints, {})
        initial = _coordinate_site_drain(input_data, outlet).source_ref["field_coordination"]
        if initial["status"] == "NEEDS_CLEAR_FOUNDATION_ROUTE" and initial["blocked_endpoints"]["stack"]:
            # A tank ordinate is not a riser location. Try another point on the
            # same wet-room wall, retaining the stack if no such point exists.
            host = next((room for room in rooms if room.floor_number == original.floor_number
                         and math.isclose(_wet_service_x(room), original.x_m, abs_tol=1e-4)
                         and room.y_m <= original.y_m <= room.y_m + room.length_m), None)
            candidate = replace(original, y_m=min(max(tank_point[1], host.y_m + 0.3),
                                host.y_m + host.length_m - 0.3)) if host and host.length_m > 0.6 else original
            frozen_routes = sanitary.get("pipe_routes") or []
            frozen_outlet = next((row for row in frozen_routes if row.get("route_id") == outlet.segment_id), None)
            frozen_start = (frozen_outlet.get("points") or [None])[0] if frozen_outlet else None
            owns_candidate = not frozen_routes or (
                isinstance(frozen_start, dict)
                and math.isclose(float(frozen_start.get("x_m", math.nan)), candidate.x_m, abs_tol=1e-4)
                and math.isclose(float(frozen_start.get("y_m", math.nan)), candidate.y_m, abs_tol=1e-4)
            )
            outlet = _site_stack_outlet(candidate, tank_point, constraints, {})
            check = _coordinate_site_drain(input_data, outlet).source_ref["field_coordination"]
            if owns_candidate and check["status"] == "PLAN_CLEAR_NEEDS_INVERTS":
                stack_nodes[0] = candidate
                source_notes.append("The draft ground stack moved to an unobstructed footing-plan corridor.")
    stack_by_floor = {node.floor_number: node for node in stack_nodes}
    highest_floor = max(stack_by_floor)
    vent_y = ((draft_axis or {}).get("vent") or {}).get("y_m")
    vent_nodes = [
        SanitaryNode(
            node_id=f"VENT-F{stack.floor_number:02d}",
            node_type="vent_to_roof" if stack.floor_number == highest_floor else "vent_riser",
            label="Vent to roof" if stack.floor_number == highest_floor else "Vent riser",
            x_m=stack.x_m,
            y_m=stack.y_m + 1.0 if vent_y is None else vent_y,
            floor_number=stack.floor_number,
            source_status=stack.source_status,
        )
        for stack in stack_nodes
    ]
    roof_vent = _coordinate_roof_vent(input_data, fixtures, rooms, vent_nodes[-1])
    roof_vent_node: SanitaryNode | None = None
    if roof_vent is not None:
        status = roof_vent["status"]
        if status == "PRELIMINARY_INTERSECTION":
            roof_vent_node = replace(vent_nodes[-1], x_m=roof_vent["x_m"], y_m=roof_vent["y_m"])
            vent_nodes[-1] = replace(vent_nodes[-1], node_id=f'{roof_vent_node.node_id}-RISER',
                                     node_type="vent_riser", label="Vent riser")
        source_notes.append(f"Roof vent coordination: {status}.")
    vent_by_floor = {node.floor_number: node for node in vent_nodes}
    ground_stack = stack_by_floor[min(stack_by_floor)]
    cleanout_node = SanitaryNode(
        node_id="CO-01",
        node_type="cleanout",
        label="Cleanout",
        x_m=ground_stack.x_m - handedness * 0.55,
        y_m=ground_stack.y_m - 0.35,
        floor_number=ground_stack.floor_number,
        source_status=_string(constraints.get("source_status")),
    )
    if terminal is None:
        tank_x, tank_y = ground_stack.x_m + handedness * 3.5, ground_stack.y_m - 1.2
    else:
        tank_x, tank_y = float(terminal["x_m"]), float(terminal["y_m"])
        if not math.isfinite(tank_x) or not math.isfinite(tank_y):
            raise SanitaryRouteModelError("Wastewater terminal coordinates must be finite")
        source_notes.append("Wastewater terminal plan location is source-bound; verify invert levels and field clearance.")
    tank_node = SanitaryNode(
        node_id="ST-01",
        node_type="septic_tank",
        label=_string(constraints.get("sewer_destination")),
        x_m=tank_x,
        y_m=tank_y,
        floor_number=ground_stack.floor_number,
        source_status="derived_preliminary",
    )
    # A soil stack that steps aside for a footing does not take the water riser with it.
    water_step = 0.0
    moved = (draft_axis or {}).get("moved_for_footings")
    if moved and input_data.spec_json.get("site_drain_lane_version"):
        water_step = float(moved["preferred_y_m"]) - ground_stack.y_m
    supply_nodes = [
        SanitaryNode(
            node_id=f"SUPPLY-F{stack.floor_number:02d}",
            node_type="water_supply" if stack.floor_number == ground_stack.floor_number else "supply_riser",
            label=(
                "Main water supply"
                if stack.floor_number == ground_stack.floor_number
                else "Supply riser"
            ),
            x_m=stack.x_m + handedness * 3.0,
            y_m=round(stack.y_m + 0.65 + water_step, 4) if water_step else stack.y_m + 0.65,
            floor_number=stack.floor_number,
            source_status="derived_preliminary",
        )
        for stack in stack_nodes
    ]
    supply_by_floor = {node.floor_number: node for node in supply_nodes}
    nodes.extend([*stack_nodes, *vent_nodes, cleanout_node, tank_node, *supply_nodes])
    if roof_vent_node is not None:
        nodes.append(roof_vent_node)

    segments = _normalise_route_segments(
        sanitary.get("pipe_routes"),
        fixtures,
        constraints,
    )
    derived_segments = _synthesise_segments(
        fixtures,
        rooms,
        stack_by_floor,
        vent_by_floor,
        tank_node,
        supply_by_floor,
        constraints=constraints,
        handedness=handedness,
    )
    if not segments:
        segments = derived_segments
        source_notes.append(
            "Pipe routes are deterministic draft derivations from fixture and room source."
        )
    else:
        segments, added_count = _complete_fixture_routes(segments, derived_segments, fixtures)
        if added_count:
            source_notes.append(
                f"Completed {added_count} missing fixture route connections as traceable preliminary derivations."
            )
    if input_data.spec_json.get("sanitary_route_design_version") and register.get("designed_terminal"):
        # A measured stack already has elevations. The XY-only site search below
        # must never move it, or leave ST-01 at the original schematic position.
        from app.services.mep_design_basis import sanitary_axis_digest

        saved = register["designed_terminal"]
        by_id = {row["segment_id"]: row for row in register["rows"]}
        routes = sanitary.get("pipe_routes") or []
        if (len(routes) != len(by_id) or len(by_id) != len(register["rows"])
                or {row["route_id"] for row in routes} != by_id.keys()):
            raise SanitaryRouteModelError("Measured route inventory differs from its frozen register")
        for row in routes:
            key = row["route_id"]
            ref = row.get("source_ref") or {}
            if (ref.get("source_table") != "bim.plumbing_segments"
                    or ref.get("source_model_hash") != register["model_hash"]
                    or sanitary_axis_digest(key, row.get("fixture_id"), row["points"]) != by_id[key]["axis_sha256"]):
                raise SanitaryRouteModelError(f"Measured axis {key} differs from its frozen register")
        saved_outlet = next((s for s in segments if s.segment_id == "STACK-OUT-01"), None)
        if (saved_outlet is None or saved["node_id"] != tank_node.node_id
                or math.dist(saved_outlet.points[-1], (saved["x_m"], saved["y_m"])) > 1e-4
                or (terminal is not None and math.dist(saved_outlet.points[-1], (tank_x, tank_y)) > 1e-4)):
            raise SanitaryRouteModelError("Measured outlet differs from its wastewater terminal")
        nodes = [replace(n, x_m=saved["x_m"], y_m=saved["y_m"]) if n.node_id == tank_node.node_id else n
                 for n in nodes]
        if roof_vent_node is not None:
            offset = next((s for s in segments if s.segment_id == "VENT-ROOF-OFFSET"), None)
            if (offset is None or math.dist(offset.points[-1], (roof_vent_node.x_m, roof_vent_node.y_m)) > 1e-4
                    or math.dist(offset.points[0], (vent_nodes[-1].x_m, vent_nodes[-1].y_m)) > 1e-4):
                raise SanitaryRouteModelError("Measured offset differs from its upper riser or roof terminal")
        vent_axis = next((s for s in segments if s.segment_id == "VENT-MAIN-01"), None)
        vent_end = register.get("designed_vent")
        if vent_end is not None:
            original_vent = vent_nodes[-1]
            if (vent_axis is None or roof_vent_node is not None or vent_end["node_id"] != original_vent.node_id
                    or math.dist(vent_axis.points[-1], (vent_end["x_m"], vent_end["y_m"])) > 1e-4
                    or math.dist(vent_axis.points[-1], (original_vent.x_m, original_vent.y_m))
                    > (0.6001 if original_vent.source_status == "derived_preliminary" else 1e-4)):
                raise SanitaryRouteModelError("Measured vent differs from its roof terminal")
            vent_nodes[-1] = replace(original_vent, x_m=vent_end["x_m"], y_m=vent_end["y_m"])
            nodes = [vent_nodes[-1] if n.node_id == original_vent.node_id else n for n in nodes]
    for index, segment in enumerate(segments):
        if (segment.segment_id != "STACK-OUT-01" or segment.source_status != "derived_preliminary"
                or any(level is not None for level in segment.elevations_m)):
            continue
        coordinated = _coordinate_site_drain(input_data, segment)
        status = coordinated.source_ref["field_coordination"]["status"]
        if terminal is None:
            if status == "NEEDS_SITE_AND_FOUNDATION_SOURCE":
                # A legacy draft with no new site evidence retains its issued route identity.
                continue
            if draft := _draft_exterior_site_drain(input_data, segment):
                coordinated = draft
                end_x, end_y = draft.points[-1]
                nodes = [replace(node, x_m=end_x, y_m=end_y) if node.node_id == tank_node.node_id else node
                         for node in nodes]
                source_notes.append("Draft sewer terminal is on the sourced site outside the ground floor plate.")
            else:
                check = coordinated.source_ref["field_coordination"]
                coordinated = replace(coordinated, source_ref={
                    **coordinated.source_ref,
                    "field_coordination": {
                        **check, "status": "NEEDS_EXTERIOR_TERMINAL", "provisional_route_status": check["status"],
                    },
                })
                source_notes.append("An exterior sewer terminal clear of the footing plan is pending.")
        segments[index] = coordinated
        status = coordinated.source_ref["field_coordination"]["status"]
        source_notes.append(f"Site drain coordination: {status}.")
    if roof_vent_node is not None and roof_vent is not None:
        riser = vent_nodes[-1]
        roof_path = _dedupe_points([(riser.x_m, riser.y_m), (roof_vent_node.x_m, riser.y_m),
                                    (roof_vent_node.x_m, roof_vent_node.y_m)])
        if len(roof_path) > 1 and not any(row.segment_id == "VENT-ROOF-OFFSET" for row in segments):
            segments.append(SanitarySegment(
                segment_id="VENT-ROOF-OFFSET", system_class="vent", label="Draft route to roof vent",
                points=roof_path, diameter_mm=roof_vent["nominal_diameter_mm"], slope_label=None,
                direction_label="toward roof vent", material=str(constraints["vent_material"]),
                fixture_id=None, source_status="derived_preliminary", floor_number=riser.floor_number,
                source_ref={"room_id": roof_vent["room_id"], "roof_face": roof_vent["face_id"],
                            "review_status": "needs_attic_clearance_and_vent_levels"},
            ))

    validation = _validate_route_connectivity(fixtures, segments, nodes)
    if not validation["is_complete"]:
        raise SanitaryRouteModelError(
            "PIPE-LAYOUT route model is incomplete: " + "; ".join(validation["errors"])
        )

    fixtures, segments = _assign_display_ids(fixtures, segments)
    annotated_vents = [*vent_nodes[:-1], roof_vent_node] if roof_vent_node else vent_nodes
    annotations = _build_annotations(fixtures, stack_nodes, annotated_vents, cleanout_node, segments)
    source_status = _combine_source_status(fixtures, segments)
    model = SanitaryRouteModel(
        schema=SCHEMA,
        source_status=source_status,
        rooms=rooms,
        fixtures=fixtures,
        nodes=nodes,
        segments=segments,
        annotations=annotations,
        source_notes=source_notes,
        roof_vent=roof_vent,
    )
    if frozen_digest and _hash_payload(_route_model_semantic_payload(model)) != frozen_digest:
        raise SanitaryRouteModelError("Saved riser drawing no longer matches its sanitary model hash")
    return model


def _uses_enclosed_source(input_data: GeneratorInput) -> bool:
    composition = input_data.dxf_composition
    frozen = (input_data.spec_json.get("architecture_geometry") or {}).get("ancillary_geometry") or {}
    shafts = frozen.get("stair_shafts") or (composition.stair_sources if composition is not None else ())
    return any(
        shaft.get("properties", {}).get("input_provenance", {}).get("circulation_rule") == ENCLOSED_STOREYS_CIRCULATION_RULE
        for shaft in shafts
    )


def _coordinate_roof_vent(
    input_data: GeneratorInput, fixtures: list[SanitaryFixture], rooms: list[SanitaryRoom],
    vent: SanitaryNode,
) -> dict[str, Any] | None:
    """Find a draft vertical penetration inside one sourced roof face."""
    from shapely.geometry import LineString, Point as PlanPoint, Polygon

    from app.services.generators.roof_structure_model import validate_roof_structure_layout

    composition = input_data.dxf_composition
    if not _uses_enclosed_source(input_data):
        return None
    frozen = (input_data.spec_json.get("architecture_geometry") or {}).get("ancillary_geometry") or {}
    planes = frozen.get("roof_planes") or (composition.roof.planes if composition and composition.roof else ())
    if not planes:
        return {"status": "NEEDS_ROOF_GEOMETRY"}
    boundary_verts_by_roof: dict[str, list[list[float]]] = {}
    for bv in sorted(
        frozen.get("roof_plane_boundary_vertices") or (),
        key=lambda row: int(row.get("vertex_order", 0)),
    ):
        rid = str(bv.get("roof_plane_id") or "")
        if rid:
            boundary_verts_by_roof.setdefault(rid, []).append(
                [float(bv["x_m"]) * 1000.0, float(bv["y_m"]) * 1000.0]
            )
    source_roofs = []
    for roof in planes:
        solved = roof.get("properties", {}).get("solved_geometry") or {}
        roof_for_check = (
            roof
            if "vertices" in roof
            else {**roof, "vertices": boundary_verts_by_roof.get(str(roof.get("id") or ""), [])}
        )
        structure = validate_roof_structure_layout(roof_for_check)
        if structure and structure.roof_geometry_sha256 != solved.get("geometry_sha256"):
            raise SanitaryRouteModelError("Vent check references stale roof framing")
        frames = [
            (LineString([member.start_mm[:2], member.end_mm[:2]])
             if member.start_mm[:2] != member.end_mm[:2] else PlanPoint(*member.start_mm[:2]))
            .buffer(member.width_mm / 2)
            for member in structure.members
        ] if structure else []
        source_roofs.append((roof, solved, frames))
    served = {fixture.room_id: fixture for fixture in fixtures
              if fixture.floor_number == vent.floor_number and fixture.vent_diameter_mm > 0}
    nominal_diameter = max((fixture.vent_diameter_mm for fixture in served.values()), default=0)
    for room in sorted(rooms, key=lambda row: (row.room_type != "bathroom", row.room_name)):
        if room.room_id not in served:
            continue
        for fx, fy in ((.5, .5), (.25, .5), (.75, .5), (.5, .25), (.5, .75)):
            matches = []
            x = round((room.x_m + room.width_m * fx) * 1000, 3)
            y = round((room.y_m + room.length_m * fy) * 1000, 3)
            pipe = PlanPoint(x, y).buffer(nominal_diameter / 2)
            for roof, solved, frames in source_roofs:
                if any(member.intersects(pipe) for member in frames):
                    continue
                for face in solved.get("faces", ()):
                    vertices = face["vertices_mm"]
                    plane = Polygon([point[:2] for point in vertices])
                    nx, ny, nz = face["normal"]
                    if not plane.is_valid or abs(nz) < 1e-8 or not plane.contains_properly(pipe):
                        continue
                    px, py, pz = vertices[0]
                    z = pz - (nx * (x - px) + ny * (y - py)) / nz
                    matches.append((z, str(roof["id"]), str(face["id"]), len(frames)))
            if matches:
                z, roof_id, face_id, frame_count = max(matches)
                return {"status": "PRELIMINARY_INTERSECTION", "node_id": vent.node_id,
                        "roof_id": roof_id, "face_id": face_id, "room_id": room.room_id,
                        "x_m": x / 1000, "y_m": y / 1000, "roof_z_m": round(z / 1000, 4),
                        "nominal_diameter_mm": nominal_diameter,
                        "framing_plan_members_screened": frame_count,
                        "required_review": ["available_sleeve", "framing_clearance", "flashing", "terminal_clearance"]}
    return {"status": "NEEDS_CLEAR_ROOF_FACE"}


def _coordinate_site_drain(input_data: GeneratorInput, segment: SanitarySegment) -> SanitarySegment:
    """Find a preliminary pipe route clear of the frozen footing footprints in plan."""
    from shapely.geometry import LineString, Point as PlanPoint, Polygon, box
    from shapely.ops import unary_union

    composition = input_data.dxf_composition
    snapshot = input_data.spec_json.get("architecture_geometry") or {}
    ancillary = snapshot.get("ancillary_geometry") or {}
    foundations = ancillary.get("foundations_v2") or []
    vertices = sorted(ancillary.get("site_boundary_vertices") or (), key=lambda row: row["vertex_order"])
    points = ([(float(row["x_m"]), float(row["y_m"])) for row in vertices] if vertices else
              [(x / 1000, y / 1000) for x, y in composition.site_boundary.vertices]
              if composition and composition.site_boundary else [])
    if len(points) < 3 or not foundations:
        return replace(segment, source_ref={**segment.source_ref, "field_coordination": {
            "status": "NEEDS_SITE_AND_FOUNDATION_SOURCE",
        }})
    radius_m = segment.diameter_mm / 2000
    if input_data.spec_json.get("site_drain_lane_version"):
        # Runs without this mark keep their issued lanes. The pipe router measures from the outside of the pipe. A lane that is only clear by the nominal
        # radius counts as a crossing there, and the whole main then drops below the founding level.
        from app.services.calculators.pipe_dimensions import pipe_size
        from app.services.sanitary_route_design import CLEARANCE_M

        radius_m = pipe_size(segment.material, segment.diameter_mm).outside_mm / 2000 + CLEARANCE_M
    plot = Polygon(points)
    corridor = plot.buffer(-radius_m)
    footings = []
    for foundation in foundations:
        x, y, width, length = (float(foundation[key]) for key in ("x_m", "y_m", "width_m", "length_m"))
        if not all(math.isfinite(value) for value in (x, y, width, length)) or min(width, length) <= 0:
            raise SanitaryRouteModelError("Invalid frozen foundation outline for sanitary coordination")
        footings.append(box(x - radius_m, y - radius_m, x + width + radius_m, y + length + radius_m))
    occupied = unary_union(footings)
    floors = snapshot.get("floors") or []
    ground = min(floors, key=lambda row: row["floor_number"]) if floors else {}
    grade_beams = []
    for index, beam in enumerate(ancillary.get("beams_v2") or ancillary.get("grade_beams") or [], 1):
        floor_number = beam.get("floor_number")
        if floor_number is not None and floor_number != ground.get("floor_number", 1):
            continue
        if floor_number is None and beam.get("floor_id") not in (None, ground.get("id")):
            continue
        width = beam.get("width_m")
        if not isinstance(width, (int, float)) or not math.isfinite(width) or width <= 0:
            continue
        axis = LineString([
            (beam["start_x_m"], beam["start_y_m"]), (beam["end_x_m"], beam["end_y_m"]),
        ])
        outline = axis.buffer(width / 2, cap_style="flat").buffer(radius_m)
        if not outline.is_empty:
            code = str(beam.get("beam_code") or beam.get("id") or f"B-{index:02d}")
            grade_beams.append((code, outline))
    start, end = segment.points[0], segment.points[-1]
    if not all(math.isfinite(value) for value in (*start, *end)):
        raise SanitaryRouteModelError("Wastewater coordinates must be finite")
    x1, y1 = start
    x2, y2 = end
    bounds = [outline.bounds for outline in footings] + [outline.bounds for _, outline in grade_beams]
    x_lanes = {x1, x2, *(edge + offset for row in bounds for edge in (row[0], row[2])
                          for offset in (-.01, .01))}
    y_lanes = {y1, y2, *(edge + offset for row in bounds for edge in (row[1], row[3])
                          for offset in (-.01, .01))}
    rear = (segment.source_ref.get("draft_terminal") or {}).get("side") == "rear" and _site_draft(input_data)
    # Include a lane in the open rear yard beyond the last footing. Its offset is
    # derived from this plan, and every proposed segment still has to clear the plot.
    rear_lanes = []
    if rear and (edge := max(bound[3] for bound in bounds)) < y2:
        lane = (edge + y2) / 2
        rear_lanes = [(start, (x, y1), (x, lane), (x2, lane), end) for x in sorted(x_lanes)]
    candidates = (
        *rear_lanes,
        *((start, (x, y1), (x, y2), end) for x in sorted(x_lanes)),
        *((start, (x1, y), (x2, y), end) for y in sorted(y_lanes)),
    )
    eligible = []
    for corners in candidates:
        points = _dedupe_points(list(corners))
        if len(points) < 2:
            continue
        route = LineString(points)
        if route.is_simple and corridor.covers(route) and occupied.disjoint(route):
            crossings = sorted(code for code, outline in grade_beams if outline.intersects(route))
            eligible.append((len(crossings), route.length, len(points), points, crossings))
    if not eligible:
        blocked_endpoints = {
            key: [str(row.get("footing_code", "Unnamed footing"))
                  for row, outline in zip(foundations, footings, strict=True)
                  if outline.covers(PlanPoint(*point))]
            for key, point in (("stack", start), ("tank", end))
        }
        return replace(segment, source_ref={**segment.source_ref, "field_coordination": {
            "status": "NEEDS_CLEAR_FOUNDATION_ROUTE", "checked_footings": len(footings),
            "blocked_endpoints": blocked_endpoints, "start_m": start, "tank_m": end,
        }})
    # A side inlet facing back towards the discharge would run across the incoming
    # pipe. Where possible approach a new rear tank from the house, retaining the
    # footing checks and the grade-beam report for the actual legs.
    if rear:
        approach = [row for row in eligible if row[3][-2][0] == x2 and row[3][-2][1] < y2]
        eligible = approach or eligible
    _, length, _, points, crossings = min(eligible)
    slope_label = segment.slope_label or ""
    rise, separator, run = slope_label.partition(":")
    drop = length * float(rise) / float(run) if separator and rise.isdigit() and run.isdigit() and int(run) else None
    return replace(segment, points=points, source_ref={**segment.source_ref, "field_coordination": {
        "status": "PLAN_CLEAR_NEEDS_INVERTS", "checked_footings": len(footings),
        "checked_grade_beams": len(grade_beams), "grade_beam_plan_crossings": crossings,
        "length_m": round(length, 4), "required_drop_m": round(drop, 4) if drop is not None else None,
        "required_review": ["ground_levels", "inverts", "grade_beam_and_services_clearance"],
    }})


def _site_draft(input_data: GeneratorInput) -> bool:
    """Only choose a tank location for new coordinated drafts, never a measured Run."""
    spec = input_data.spec_json
    sanitary = (input_data.calc_results or {}).get("sanitary") or {}
    pilot = (spec.get("architecture_geometry") or {}).get("pilot_layout") or {}
    return bool(spec.get("sanitary_route_design_version") and has_template(pilot)
                and not sanitary.get("route_measurements") and not sanitary.get("pipe_routes")
                and not (sanitary.get("route_constraints") or {}).get("wastewater_terminal"))


def _draft_exterior_site_drain(input_data: GeneratorInput, segment: SanitarySegment) -> SanitarySegment | None:
    """Choose a source-bound draft terminal and a clear plan route to it."""
    from app.services.calculators.sanitary import select_wastewater_terminal

    architecture = input_data.spec_json.get("architecture_geometry") or {}
    candidates = []
    for side in ("left", "right", "front", "rear"):
        try:
            terminal = select_wastewater_terminal(side, architecture)
        except ValueError:
            continue
        end = (terminal["x_m"], terminal["y_m"])
        candidate = replace(
            segment, points=[segment.points[0], end],
            source_ref={**segment.source_ref, "draft_terminal": terminal},
        )
        coordinated = _coordinate_site_drain(input_data, candidate)
        check = coordinated.source_ref["field_coordination"]
        if check["status"] == "PLAN_CLEAR_NEEDS_INVERTS":
            # Keep both side yards free for the service runs. A side-yard point at the
            # middle of a lane may fit the terminal but leave no space for the tank and IC.
            if (side == "rear" and _site_draft(input_data) and coordinated.points[-2][0] == end[0]
                    and coordinated.points[-2][1] < end[1]):
                return coordinated
            candidates.append((len(check["grade_beam_plan_crossings"]), check["length_m"], side, coordinated))
    return min(candidates, key=lambda row: row[:3])[3] if candidates else None


def _complete_fixture_routes(
    actual: list[SanitarySegment],
    derived: list[SanitarySegment],
    fixtures: list[SanitaryFixture],
) -> tuple[list[SanitarySegment], int]:
    """Fill only missing fixture/system links while preserving actual routes."""
    actual_segment_ids = {segment.segment_id for segment in actual}
    required: set[tuple[str, str]] = set()
    for fixture in fixtures:
        required.add((fixture.fixture_id, "soil" if fixture.drain_diameter_mm >= 100 else "drain"))
        required.add((fixture.fixture_id, "vent"))
        if fixture.supply_diameter_mm > 0:
            required.add((fixture.fixture_id, "supply"))
    present = {
        (segment.fixture_id, segment.system_class)
        for segment in actual
        if segment.fixture_id is not None
        and segment.diameter_mm > 0
        and (
            segment.system_class not in {"drain", "soil"}
            or segment.slope_label is not None
        )
    }
    additions = [
        segment
        for segment in derived
        if (
            segment.fixture_id is None
            and segment.segment_id not in actual_segment_ids
        )
        or (
            segment.fixture_id is not None
            and (segment.fixture_id, segment.system_class) in required - present
        )
    ]
    return [*actual, *additions], len(additions)


def _validate_route_connectivity(
    fixtures: list[SanitaryFixture],
    segments: list[SanitarySegment],
    nodes: list[SanitaryNode],
) -> dict[str, Any]:
    by_fixture: dict[str, set[str]] = {fixture.fixture_id: set() for fixture in fixtures}
    invalid_segments: list[str] = []
    non_orthogonal_derived: list[str] = []
    missing_slope: list[str] = []
    for segment in segments:
        elevation_count_ok = not segment.elevations_m or len(segment.elevations_m) == len(segment.points)
        if len(segment.points) < 2 or any(
            start == end and not (
                elevation_count_ok and segment.elevations_m
                and segment.elevations_m[index] is not None
                and segment.elevations_m[index + 1] is not None
                and segment.elevations_m[index] != segment.elevations_m[index + 1]
            )
            for index, (start, end) in enumerate(zip(segment.points, segment.points[1:], strict=False))
        ) or not elevation_count_ok:
            invalid_segments.append(segment.segment_id)
        if segment.source_status == "derived_preliminary" and any(
            start[0] != end[0] and start[1] != end[1]
            for start, end in zip(segment.points, segment.points[1:], strict=False)
        ):
            non_orthogonal_derived.append(segment.segment_id)
        if (
            segment.system_class in {"drain", "soil"}
            and not segment.is_interfloor_riser
            and segment.slope_label is None
        ):
            missing_slope.append(segment.segment_id)
        if segment.fixture_id in by_fixture:
            by_fixture[segment.fixture_id].add(segment.system_class)

    disconnected: list[str] = []
    for fixture in fixtures:
        required_systems = [
            "soil" if fixture.drain_diameter_mm >= 100 else "drain",
            "vent",
        ]
        if fixture.supply_diameter_mm > 0:
            required_systems.append("supply")
        for system_class in required_systems:
            if not _fixture_reaches_system_terminal(
                fixture,
                system_class,
                segments,
                nodes,
            ):
                disconnected.append(f"{fixture.fixture_id}:{system_class}")

    errors: list[str] = []
    for fixture in fixtures:
        classes = by_fixture[fixture.fixture_id]
        drain_class = "soil" if fixture.drain_diameter_mm >= 100 else "drain"
        required = {drain_class, "vent"}
        if fixture.supply_diameter_mm > 0:
            required.add("supply")
        missing = sorted(required - classes)
        if missing:
            errors.append(f"{fixture.fixture_id} missing {','.join(missing)}")
    if invalid_segments:
        errors.append("invalid zero-length segments: " + ",".join(sorted(invalid_segments)))
    if non_orthogonal_derived:
        errors.append("non-orthogonal derived segments: " + ",".join(sorted(non_orthogonal_derived)))
    if missing_slope:
        errors.append("drain/soil segments missing slope: " + ",".join(sorted(missing_slope)))
    if disconnected:
        errors.append(
            "fixture routes disconnected from system terminal: "
            + ",".join(sorted(disconnected))
        )
    return {
        "is_complete": not errors,
        "errors": errors,
        "fixture_systems": {key: sorted(value) for key, value in by_fixture.items()},
        "invalid_segment_ids": sorted(invalid_segments),
        "non_orthogonal_derived_ids": sorted(non_orthogonal_derived),
        "missing_slope_segment_ids": sorted(missing_slope),
        "disconnected_fixture_systems": sorted(disconnected),
    }


_CONNECTIVITY_TOLERANCE_M = 0.05


def _fixture_reaches_system_terminal(
    fixture: SanitaryFixture,
    system_class: str,
    segments: list[SanitarySegment],
    nodes: list[SanitaryNode],
) -> bool:
    """Check floor-aware XY connectivity, not physical XYZ port connectivity."""
    accepted_classes = {system_class}
    terminal_types: set[str]
    if system_class in {"drain", "soil"}:
        accepted_classes = {"drain", "soil"}
        terminal_types = {"septic_tank", "public_sewer"}
    elif system_class == "vent":
        terminal_types = {"vent_to_roof"}
    else:
        terminal_types = {"water_supply"}

    graph: dict[tuple[int, int, int], set[tuple[int, int, int]]] = {}
    for segment in segments:
        if segment.system_class not in accepted_classes:
            continue
        vertices = _segment_route_vertices(segment, fixture)
        for start, end in zip(vertices, vertices[1:], strict=False):
            graph.setdefault(start, set()).add(end)
            graph.setdefault(end, set()).add(start)

    start = _route_vertex(fixture.floor_number, service_point(fixture, system_class))
    targets = {
        _route_vertex(node.floor_number, (node.x_m, node.y_m))
        for node in nodes
        if node.node_type in terminal_types
    }
    if start not in graph or not targets:
        return False

    pending = [start]
    visited = {start}
    while pending:
        current = pending.pop()
        if current in targets:
            return True
        for neighbor in graph.get(current, set()):
            if neighbor not in visited:
                visited.add(neighbor)
                pending.append(neighbor)
    return False


def _segment_route_vertices(
    segment: SanitarySegment,
    fixture: SanitaryFixture,
) -> list[tuple[int, int, int]]:
    """Map 2D drawing points to floor-aware route vertices.

    A riser is one logical edge between its first point on the lower floor and
    its last point on the upper floor. Same-floor branches retain every bend so
    detached geometry cannot pass merely because a segment carries a fixture id.
    """
    fallback_floor = (
        fixture.floor_number
        if segment.fixture_id == fixture.fixture_id
        else segment.floor_number
    )
    start_floor = segment.start_floor_number or segment.floor_number or fallback_floor
    end_floor = segment.end_floor_number or segment.floor_number or fallback_floor
    if start_floor is None or end_floor is None or len(segment.points) < 2:
        return []
    if start_floor != end_floor:
        return [
            _route_vertex(start_floor, segment.points[0]),
            _route_vertex(end_floor, segment.points[-1]),
        ]
    return [_route_vertex(start_floor, point) for point in segment.points]


def _route_vertex(floor_number: int, point: Point) -> tuple[int, int, int]:
    x, y = _snap_point(point)
    return floor_number, x, y


def _snap_point(point: Point) -> tuple[int, int]:
    # Routes already serialize source metres to0.1mm. Canonicalize before
    # cell rounding so binary neighbors of one source point cannot split it.
    quantum = Decimal("0.0001")
    cell = Decimal(str(_CONNECTIVITY_TOLERANCE_M))
    x, y = (int((Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_EVEN)/cell)
        .to_integral_value(rounding=ROUND_HALF_EVEN)) for value in point)
    return x, y


def _normalise_rooms(raw_rooms: Any) -> list[SanitaryRoom]:
    if not isinstance(raw_rooms, list):
        return []
    rooms: list[SanitaryRoom] = []
    generated_room_index_by_floor: dict[int, int] = {}
    for index, room in enumerate(item for item in raw_rooms if isinstance(item, dict)):
        room_id = _string(room.get("room_id") or room.get("id") or f"room-{index + 1}")
        floor_number = _int(room.get("floor_number"), 1)
        width = _float(room.get("width_m") or room.get("width"), None)
        length = _float(room.get("length_m") or room.get("length"), None)
        area = _float(room.get("area_m2") or room.get("area_sqm"), None)
        if width is None or length is None:
            width, length = _dimensions_from_area(area)
        x_m = _float(_first_defined(room.get("x_m"), room.get("x")), None)
        y_m = _float(_first_defined(room.get("y_m"), room.get("y")), None)
        source_status = _source_status_from_ref(
            room.get("source_ref"), default="user_provided"
        )
        if x_m is None or y_m is None:
            # Each DXF floor plan owns its own local coordinate plane. A
            # synthetic floor-two room must not inherit a floor-one Y offset,
            # otherwise its derived pipe geometry can enlarge another floor's
            # model-space viewport.
            local_index = generated_room_index_by_floor.get(floor_number, 0)
            x_m, y_m = _synthetic_room_origin(local_index, width, length)
            generated_room_index_by_floor[floor_number] = local_index + 1
            source_status = "derived_preliminary"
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
                source_status=source_status,
            )
        )
    return rooms


def _normalise_fixtures(raw_fixtures: Any, rooms: list[SanitaryRoom]) -> list[SanitaryFixture]:
    if not isinstance(raw_fixtures, list):
        return []
    room_by_id = {room.room_id: room for room in rooms}
    fixtures: list[SanitaryFixture] = []
    for index, fixture in enumerate(item for item in raw_fixtures if isinstance(item, dict)):
        raw_fixture_id = _string(fixture.get("fixture_id") or fixture.get("id") or "")
        raw_fixture_type = _string(
            fixture.get("fixture_type") or fixture.get("type") or fixture.get("name") or ""
        )
        if not raw_fixture_id:
            raise SanitaryRouteModelError(
                f"Sanitary fixture source row {index + 1} is missing fixture_id."
            )
        if not raw_fixture_type:
            raise SanitaryRouteModelError(
                f"Sanitary fixture {raw_fixture_id} is missing fixture_type."
            )
        raw_quantity = fixture.get("quantity")
        if raw_quantity is not None:
            try:
                quantity = float(raw_quantity)
            except (TypeError, ValueError) as exc:
                raise SanitaryRouteModelError(
                    f"Sanitary fixture {raw_fixture_id} has invalid quantity {raw_quantity!r}."
                ) from exc
            if isinstance(raw_quantity, bool) or not math.isfinite(quantity) or quantity != 1.0:
                raise SanitaryRouteModelError(
                    f"Sanitary fixture {raw_fixture_id} quantity must be 1; "
                    "grouped rows must be expanded into unique fixture IDs upstream."
                )
        fixture_type = _canonical_fixture_type(raw_fixture_type)
        rule = FIXTURE_RULES.get(fixture_type)
        if rule is None:
            raise SanitaryRouteModelError(
                f"Sanitary fixture {raw_fixture_id} has unsupported fixture_type "
                f"{raw_fixture_type!r}."
            )
        room_id = _string(fixture.get("room_id") or "")
        room = room_by_id.get(room_id) or _find_room_for_fixture(fixture, rooms)
        if room is None:
            continue
        point = _fixture_point_for_index(room, fixture_type, len(fixtures))
        raw_x_m = _float(
            _first_defined(fixture.get("x_m"), fixture.get("x")), None
        )
        raw_y_m = _float(
            _first_defined(fixture.get("y_m"), fixture.get("y")), None
        )
        x_m = raw_x_m if raw_x_m is not None else point[0]
        y_m = raw_y_m if raw_y_m is not None else point[1]
        if not (
            room.x_m <= x_m <= room.x_m + room.width_m
            and room.y_m <= y_m <= room.y_m + room.length_m
        ):
            raise SanitaryRouteModelError(
                f"Sanitary fixture {raw_fixture_id} coordinate "
                f"({x_m:g}, {y_m:g}) is outside referenced room {room.room_id} "
                f"bounds ({room.x_m:g}, {room.y_m:g})-"
                f"({room.x_m + room.width_m:g}, {room.y_m + room.length_m:g})."
            )
        raw_source_ref = fixture.get("source_ref")
        source_ref: dict[str, Any] = raw_source_ref if isinstance(raw_source_ref, dict) else {}
        # Exports use the placement row as their lineage. Preserve its frozen
        # calculation points as well, or replay reconnects at the symbol centre.
        properties = fixture.get("properties") or {}
        saved = properties.get("source_ref") if isinstance(properties, dict) else None
        if isinstance(saved, dict) and "layout_ports" in saved:
            if "layout_ports" in source_ref and source_ref["layout_ports"] != saved["layout_ports"]:
                raise SanitaryRouteModelError("Conflicting fixture connection points")
            source_ref = {**source_ref, **{key: saved[key] for key in (
                "layout_ports", "layout_body_m", "layout_check", "placement_policy_id",
            ) if key in saved}}
        source_status = _source_status_from_ref(
            source_ref, default=_string(fixture.get("source_status") or "needs_data")
        )
        if raw_x_m is None or raw_y_m is None:
            # The point is deterministically placed from a persisted room or
            # program-derived room. It is usable as a preliminary layout, but
            # must never masquerade as a surveyed fixture coordinate.
            source_status = "derived_preliminary"
            calculation_source_ref = dict(source_ref)
            source_ref = {
                **calculation_source_ref,
                "source_id": source_ref.get("source_id") or room.room_id,
                "source_table": source_ref.get("source_table") or "bim.rooms",
                "source_field": "fixture_layout_rule",
                "source_status": source_status,
                "calculation_source_ref": calculation_source_ref,
            }
        fixtures.append(
            SanitaryFixture(
                fixture_id=raw_fixture_id,
                fixture_type=rule.fixture_type,
                label=rule.label,
                room_id=room.room_id,
                room_name=room.room_name,
                floor_number=room.floor_number,
                x_m=x_m,
                y_m=y_m,
                drain_diameter_mm=_required_positive_int(
                    fixture.get("drain_diameter_mm"),
                    f"{raw_fixture_id}.drain_diameter_mm",
                ),
                supply_diameter_mm=_required_nonnegative_int(
                    fixture.get("supply_diameter_mm"),
                    f"{raw_fixture_id}.supply_diameter_mm",
                ),
                vent_diameter_mm=_required_positive_int(
                    fixture.get("vent_diameter_mm"),
                    f"{raw_fixture_id}.vent_diameter_mm",
                ),
                dfu=_required_nonnegative_float(
                    fixture.get("dfu"), f"{raw_fixture_id}.dfu"
                ),
                wsfu=_required_nonnegative_float(
                    fixture.get("wsfu"), f"{raw_fixture_id}.wsfu"
                ),
                slope_label=_required_text(
                    fixture.get("slope_label"), f"{raw_fixture_id}.slope_label"
                ),
                source_status=source_status,
                source_ref=source_ref,
                presentation=resolve_fixture_presentation(rule.fixture_type, fixture),
                catalog_ref=str(fixture["catalog_ref"]) if fixture.get("catalog_ref") else None,
            )
        )
    fixture_ids = [fixture.fixture_id for fixture in fixtures]
    if len(fixture_ids) != len(set(fixture_ids)):
        duplicates = sorted(
            fixture_id
            for fixture_id in set(fixture_ids)
            if fixture_ids.count(fixture_id) > 1
        )
        raise SanitaryRouteModelError(
            "Sanitary fixture source contains duplicate fixture_id values: "
            + ", ".join(duplicates)
        )
    return fixtures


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


def _wet_service_x(room: SanitaryRoom) -> float:
    """Follow the wet-side pipe axis, inside the room rather than in a wall aperture."""
    return room.x_m + min(0.20, room.width_m * 0.08)


def _build_stack_nodes(
    fixtures: list[SanitaryFixture],
    rooms: list[SanitaryRoom],
    riser_zones: list[Any],
) -> list[SanitaryNode]:
    explicit_by_floor: dict[int, SanitaryNode] = {}
    for zone in riser_zones:
        if not isinstance(zone, dict):
            continue
        discipline = _string(zone.get("discipline")).lower()
        if discipline and discipline != "sanitary":
            continue
        floor_number = _int(zone.get("floor_number"), fixtures[0].floor_number)
        explicit_by_floor[floor_number] = SanitaryNode(
            node_id=_string(zone.get("zone_id") or zone.get("id") or "STACK-01"),
            node_type="main_stack",
            label=_string(zone.get("zone_label") or "Main stack"),
            x_m=_float(_first_defined(zone.get("x_m"), zone.get("x")), 0.0)
            or 0.0,
            y_m=_float(_first_defined(zone.get("y_m"), zone.get("y")), 0.0)
            or 0.0,
            floor_number=floor_number,
            source_status=_source_status_from_ref(zone.get("source_ref"), default="needs_data"),
        )
    fixture_room_ids = {fixture.room_id for fixture in fixtures}
    wet_rooms = [room for room in rooms if room.room_id in fixture_room_ids]
    floor_numbers = sorted({fixture.floor_number for fixture in fixtures})
    # Prefer a continuous wet wall across storeys. Only use actual fixture
    # coordinates when there is no room geometry on the corresponding floor.
    def wall_rank(room: SanitaryRoom) -> tuple[int, bool, float, float, str]:
        mid = room.y_m + room.length_m / 2
        shared = {r.floor_number for r in wet_rooms if math.isclose(_wet_service_x(r), _wet_service_x(room), abs_tol=1e-4)
                  and r.y_m < mid < r.y_m + r.length_m}
        return (-len(shared), room.room_type not in {"bathroom", "toilet", "wc", "restroom"},
                room.x_m, room.y_m, room.room_id)

    ground_wall: tuple[float, float] | None = None
    stacks: list[SanitaryNode] = []
    for floor_number in floor_numbers:
        explicit = explicit_by_floor.get(floor_number)
        if explicit is not None:
            stacks.append(explicit)
            continue
        floor_rooms = [room for room in wet_rooms if room.floor_number == floor_number]
        floor_fixtures = [fixture for fixture in fixtures if fixture.floor_number == floor_number]
        if ground_wall and any(math.isclose(_wet_service_x(r), ground_wall[0], abs_tol=1e-4)
                               and r.y_m < ground_wall[1] < r.y_m + r.length_m for r in floor_rooms):
            service_x, center_y = ground_wall
        elif floor_rooms:
            host = min(floor_rooms, key=wall_rank)
            service_x, center_y = _wet_service_x(host), host.y_m + host.length_m / 2
            if ground_wall is None:
                ground_wall = (service_x, center_y)
        else:
            service_x, center_y = floor_fixtures[0].x_m, floor_fixtures[0].y_m
        stacks.append(
            SanitaryNode(
                node_id=f"STACK-F{floor_number:02d}",
                node_type="main_stack",
                label=f"Main Stack F{floor_number}",
                x_m=service_x,
                y_m=center_y,
                floor_number=floor_number,
                source_status="derived_preliminary",
            )
        )
    return stacks


def _normalise_route_segments(
    raw_routes: Any,
    fixtures: list[SanitaryFixture],
    rules: dict[str, Any],
) -> list[SanitarySegment]:
    if not isinstance(raw_routes, list):
        return []
    fixture_by_id = {fixture.fixture_id: fixture for fixture in fixtures}
    segments: list[SanitarySegment] = []
    for index, route in enumerate(item for item in raw_routes if isinstance(item, dict)):
        raw_properties = route.get("properties")
        properties: dict[str, Any] = raw_properties if isinstance(raw_properties, dict) else {}
        start_floor_value = route.get("start_floor_number")
        if start_floor_value is None or start_floor_value == "":
            start_floor_value = properties.get("start_floor_number")
        end_floor_value = route.get("end_floor_number")
        if end_floor_value is None or end_floor_value == "":
            end_floor_value = properties.get("end_floor_number")
        route_type = _string(route.get("route_type") or route.get("system_class") or route.get("type"))
        system_class = _route_type_to_system_class(route_type)
        points, elevations = _route_coordinates(route)
        if len(points) < 2:
            continue
        fixture_id: str | None = _string(route.get("fixture_id") or route.get("plumbing_fixture_id") or "")
        if fixture_id and fixture_id not in fixture_by_id:
            fixture_id = None
        diameter = _required_positive_int(
            route.get("diameter_mm"),
            f"Sanitary route {index + 1}.diameter_mm",
        )
        slope = _float(route.get("slope_percent"), None)
        explicit_slope_label = _string(
            route.get("slope_label") or properties.get("slope_label")
        )
        raw_source_ref = route.get("source_ref")
        source_ref: dict[str, Any] = raw_source_ref if isinstance(raw_source_ref, dict) else {}
        floor_number = (
            fixture_by_id[fixture_id].floor_number
            if fixture_id in fixture_by_id
            else _int(route.get("floor_number"), 1)
        )
        segments.append(
            SanitarySegment(
                segment_id=_string(route.get("route_id") or route.get("segment_id") or route.get("id") or f"PR-{index + 1:02d}"),
                system_class=system_class,
                label=f"{system_class.title()} DN{diameter}",
                points=points,
                elevations_m=elevations,
                diameter_mm=diameter,
                slope_label=(
                    explicit_slope_label
                    or (_slope_label(slope) if slope is not None else None)
                ),
                direction_label=_string(
                    route.get("direction_label")
                    or properties.get("direction_label")
                    or properties.get("direction")
                    or "toward stack"
                ),
                material=_required_text(
                    route.get("material")
                    or rules.get(
                        "supply_material"
                        if system_class == "supply"
                        else "vent_material"
                        if system_class == "vent"
                        else "drain_material"
                    ),
                    f"Sanitary route {index + 1}.material",
                ),
                fixture_id=fixture_id or None,
                source_status=_source_status_from_ref(source_ref, default="needs_data"),
                source_ref=source_ref,
                floor_number=floor_number,
                start_floor_number=_int(
                    start_floor_value,
                    floor_number,
                ),
                end_floor_number=_int(
                    end_floor_value,
                    floor_number,
                ),
            )
        )
    return segments


def _synthesise_segments(
    fixtures: list[SanitaryFixture],
    rooms: list[SanitaryRoom],
    stack_by_floor: dict[int, SanitaryNode],
    vent_by_floor: dict[int, SanitaryNode],
    tank_node: SanitaryNode,
    supply_by_floor: dict[int, SanitaryNode],
    *,
    constraints: dict[str, Any],
    handedness: float = 1.0,
) -> list[SanitarySegment]:
    drain_material = _required_text(
        constraints.get("drain_material"), "route_constraints.drain_material"
    )
    vent_material = _required_text(
        constraints.get("vent_material"), "route_constraints.vent_material"
    )
    supply_material = _required_text(
        constraints.get("supply_material"), "route_constraints.supply_material"
    )
    soil_diameter = _required_positive_int(
        constraints.get("soil_diameter_mm"),
        "route_constraints.soil_diameter_mm",
    )
    vent_diameter = _required_positive_int(
        constraints.get("vent_diameter_mm"),
        "route_constraints.vent_diameter_mm",
    )
    riser_supply_diameter = _required_positive_int(
        constraints.get("riser_supply_diameter_mm"),
        "route_constraints.riser_supply_diameter_mm",
    )
    segments: list[SanitarySegment] = []
    room_by_id = {room.room_id: room for room in rooms}
    system_route_source_ref = {
        "source_table": "bim.rooms",
        "source_ids": sorted(room_by_id),
        "source_field": "boundary_vertices|floor_number",
        "calculation": "deterministic_service_route_synthesis",
        "route_constraints_hash": _hash_payload(constraints),
        "source_status": "derived_preliminary",
    }
    for index, fixture in enumerate(fixtures, start=1):
        room = room_by_id.get(fixture.room_id)
        stack_node = stack_by_floor[fixture.floor_number]
        vent_node = vent_by_floor[fixture.floor_number]
        supply_node = supply_by_floor[fixture.floor_number]
        drain_system = "soil" if fixture.drain_diameter_mm >= 100 else "drain"
        if fixture.drain_diameter_mm > 0:
            fixture_slope = fixture.slope_label
            segments.append(
                SanitarySegment(
                    segment_id=f"{drain_system.upper()}-{index:02d}",
                    system_class=drain_system,
                    label=f"{fixture.label} DN{fixture.drain_diameter_mm} {fixture_slope} -> stack",
                    points=_orthogonal_service_path(fixture, room, (stack_node.x_m, stack_node.y_m), "drain"),
                    diameter_mm=fixture.drain_diameter_mm,
                    slope_label=fixture_slope,
                    direction_label="toward main stack",
                    material=drain_material,
                    fixture_id=fixture.fixture_id,
                    source_status="derived_preliminary",
                    source_ref=fixture.source_ref,
                    floor_number=fixture.floor_number,
                )
            )
        if fixture.supply_diameter_mm > 0:
            segments.append(
                SanitarySegment(
                    segment_id=f"SUPPLY-{index:02d}",
                    system_class="supply",
                    label=f"{fixture.label} DN{fixture.supply_diameter_mm} supply",
                    points=list(reversed(_orthogonal_service_path(
                        fixture, room, (supply_node.x_m, supply_node.y_m), "supply"))),
                    diameter_mm=fixture.supply_diameter_mm,
                    slope_label=None,
                    direction_label="to fixture",
                    material=supply_material,
                    fixture_id=fixture.fixture_id,
                    source_status="derived_preliminary",
                    source_ref=fixture.source_ref,
                    floor_number=fixture.floor_number,
                )
            )
        segments.append(
            SanitarySegment(
                segment_id=f"VENT-{index:02d}",
                system_class="vent",
                label=f"{fixture.label} DN{fixture.vent_diameter_mm} vent to roof",
                points=_orthogonal_service_path(fixture, room, (vent_node.x_m, vent_node.y_m), "vent"),
                diameter_mm=fixture.vent_diameter_mm,
                slope_label=None,
                direction_label="vent to roof",
                material=vent_material,
                fixture_id=fixture.fixture_id,
                source_status="derived_preliminary",
                source_ref=fixture.source_ref,
                floor_number=fixture.floor_number,
            )
        )
    ground_stack = stack_by_floor[min(stack_by_floor)]
    segments.append(_site_stack_outlet(ground_stack, (tank_node.x_m, tank_node.y_m),
                                       constraints, system_route_source_ref))
    floors = sorted(stack_by_floor)
    for lower_floor, upper_floor in zip(floors, floors[1:], strict=False):
        for system_class, lower_node, upper_node, diameter in (
            ("soil", stack_by_floor[lower_floor], stack_by_floor[upper_floor], soil_diameter),
            ("vent", vent_by_floor[lower_floor], vent_by_floor[upper_floor], vent_diameter),
            (
                "supply",
                supply_by_floor[lower_floor],
                supply_by_floor[upper_floor],
                riser_supply_diameter,
            ),
        ):
            segments.append(
                SanitarySegment(
                    segment_id=f"{system_class.upper()}-RISER-F{lower_floor:02d}-F{upper_floor:02d}",
                    system_class=system_class,
                    label=f"{system_class.title()} riser DN{diameter}",
                    points=_dedupe_points(
                        [
                            (lower_node.x_m, lower_node.y_m),
                            (lower_node.x_m + handedness * 0.25, lower_node.y_m),
                            (lower_node.x_m + handedness * 0.25, upper_node.y_m),
                            (upper_node.x_m + handedness * 0.25, upper_node.y_m),
                            (upper_node.x_m, upper_node.y_m),
                        ]
                    ),
                    diameter_mm=diameter,
                    slope_label=None,
                    direction_label="vertical riser",
                    material=(
                        supply_material
                        if system_class == "supply"
                        else vent_material
                        if system_class == "vent"
                        else drain_material
                    ),
                    fixture_id=None,
                    source_status="derived_preliminary",
                    source_ref=system_route_source_ref,
                    floor_number=None,
                    start_floor_number=lower_floor,
                    end_floor_number=upper_floor,
                )
            )
    return segments


def _site_stack_outlet(
    stack: SanitaryNode, tank: Point, constraints: dict[str, Any], source: dict[str, Any],
) -> SanitarySegment:
    diameter = _required_positive_int(constraints.get("soil_diameter_mm"), "route_constraints.soil_diameter_mm")
    slope = _required_text(constraints.get("soil_slope_label"), "route_constraints.soil_slope_label")
    return SanitarySegment(
        segment_id="STACK-OUT-01", system_class="soil",
        label=f"Main stack DN{diameter} {slope} -> sewer destination",
        points=[(stack.x_m, stack.y_m), (stack.x_m, tank[1]), tank],
        diameter_mm=diameter, slope_label=slope, direction_label="toward septic/tank",
        material=_required_text(constraints.get("drain_material"), "route_constraints.drain_material"),
        fixture_id=None, source_status="derived_preliminary", source_ref=source, floor_number=stack.floor_number,
    )


def service_point(fixture: SanitaryFixture, system_class: str) -> Point:
    """Plan point where a pipe meets the fixture. Older layouts have only the symbol centre."""
    ports = fixture.source_ref.get("layout_ports") or {}
    point = ports.get("supply" if system_class == "supply" else "drain")
    return (float(point[0]), float(point[1])) if point else (fixture.x_m, fixture.y_m)


def _orthogonal_service_path(
    fixture: SanitaryFixture,
    room: SanitaryRoom | None,
    target: Point,
    system_class: str,
) -> list[Point]:
    """Route along the nearest service wall before leaving the wet room."""
    x, y = service_point(fixture, system_class)
    if room is None:
        elbow = (x, target[1])
        return _dedupe_points([(x, y), elbow, target])
    left = _wet_service_x(room)
    right = room.x_m + room.width_m - min(0.20, room.width_m * 0.08)
    service_x = left if abs(target[0] - left) <= abs(target[0] - right) else right
    return _dedupe_points(
        [
            (x, y),
            (service_x, y),
            (service_x, target[1]),
            target,
        ]
    )


def _dedupe_points(points: list[Point]) -> list[Point]:
    result: list[Point] = []
    for point in points:
        rounded = (round(point[0], 4), round(point[1], 4))
        if not result or rounded != result[-1]:
            result.append(rounded)
    return result


def _build_annotations(
    fixtures: list[SanitaryFixture],
    stack_nodes: list[SanitaryNode],
    vent_nodes: list[SanitaryNode],
    cleanout_node: SanitaryNode,
    segments: list[SanitarySegment],
) -> list[SanitaryAnnotation]:
    soil_diameter = max(
        (segment.diameter_mm for segment in segments if segment.system_class == "soil"),
        default=0,
    )
    vent_diameter = max(
        (segment.diameter_mm for segment in segments if segment.system_class == "vent"),
        default=0,
    )
    annotations = [
        SanitaryAnnotation(
            f"A-STACK-F{stack.floor_number:02d}",
            f"Main Stack F{stack.floor_number} / DN{soil_diameter}",
            stack.x_m,
            stack.y_m + 0.35,
            "stack",
            stack.source_status,
        )
        for stack in stack_nodes
    ]
    annotations.extend(
        SanitaryAnnotation(
            f"A-VENT-F{vent.floor_number:02d}",
            (
                f"DN{vent_diameter} vent to roof"
                if vent.node_type == "vent_to_roof"
                else f"DN{vent_diameter} vent riser"
            ),
            vent.x_m,
            vent.y_m + 0.25,
            "vent",
            vent.source_status,
        )
        for vent in vent_nodes
    )
    annotations.append(
        SanitaryAnnotation("A-CO", "Cleanout CO-01", cleanout_node.x_m, cleanout_node.y_m - 0.2, "cleanout", cleanout_node.source_status)
    )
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
    # Choose the overview subset by stable model references, not DB row order.
    # Otherwise equivalent exports can annotate different routes and hash apart.
    annotation_segments = sorted(
        segments,
        key=lambda segment: (
            segment.floor_number is None,
            segment.floor_number if segment.floor_number is not None else -1,
            segment.display_id,
            segment.system_class,
            tuple(segment.points),
            segment.diameter_mm,
        ),
    )
    for index, segment in enumerate(annotation_segments[:12], start=1):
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
    return _route_coordinates(route)[0]


def _route_coordinates(route: dict[str, Any]) -> tuple[list[Point], list[float | None]]:
    """Preserve supplied bends/Z; never repair a malformed vertex by dropping it."""
    identity = _string(route.get("route_id") or route.get("segment_id") or route.get("id"))
    path = f"Sanitary route {identity or '<unidentified>'} coordinate"
    levels = route.get("elevations_m")
    if levels is not None and not isinstance(levels, list):
        raise SanitaryRouteModelError(f"{path}: elevations_m must be an array")
    raw_points = route.get("points")
    if raw_points is None:
        raw_points = route.get("vertices")
    if raw_points is None or raw_points == []:
        if not any(f"{end}_{axis}_{unit}" in route for end in ("start", "end")
                   for axis in ("x", "y", "z") for unit in ("m", "mm")):
            if levels:
                raise SanitaryRouteModelError(f"{path}: elevations without XY vertices")
            return [], []
        raw_points = [
            {f"{axis}_{unit}": route[f"{end}_{axis}_{unit}"]
             for axis in ("x", "y", "z") for unit in ("m", "mm")
             if f"{end}_{axis}_{unit}" in route}
            for end in ("start", "end")
        ]
    if not isinstance(raw_points, list) or len(raw_points) < 2:
        raise SanitaryRouteModelError(f"{path}: requires at least two source vertices")
    points: list[Point] = []
    elevations: list[float | None] = []
    if levels and len(levels) != len(raw_points):
        raise SanitaryRouteModelError(f"{path}: elevation/vertex count mismatch")
    for index, point in enumerate(raw_points):
        location = f"{path}[{index}]"
        if isinstance(point, dict):
            xyz = [_route_axis_m(point, axis, location) for axis in ("x", "y", "z")]
        elif isinstance(point, (list, tuple)) and len(point) in (2, 3):
            xyz = [_route_coordinate_number(value, location) for value in point]
            if len(xyz) == 2:
                xyz.append(None)
        else:
            raise SanitaryRouteModelError(f"{location}: malformed source vertex")
        x_m, y_m, z_m = xyz
        if levels:
            parallel_z = _route_coordinate_number(levels[index], f"{location}.elevations_m")
            if parallel_z is not None:
                if z_m is not None and not math.isclose(z_m, parallel_z, rel_tol=0., abs_tol=1e-9):
                    raise SanitaryRouteModelError(f"{location}: conflicting elevations_m and vertex Z")
                z_m = parallel_z
        if x_m is None or y_m is None:
            raise SanitaryRouteModelError(f"{location}: missing X/Y source coordinate")
        points.append((x_m, y_m))
        elevations.append(z_m)
    return points, elevations if any(value is not None for value in elevations) else []


def _route_coordinate_number(value: Any, path: str) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise SanitaryRouteModelError(f"{path}: invalid source coordinate") from exc
    if isinstance(value, bool) or not math.isfinite(result):
        raise SanitaryRouteModelError(f"{path}: source coordinate must be finite numeric data")
    return result


def _route_axis_m(point: dict[str, Any], axis: str, path: str) -> float | None:
    candidates: list[float] = []
    for key, factor in ((f"{axis}_m", 1.), (axis, 1.), (f"{axis}_mm", .001)):
        value = _route_coordinate_number(point.get(key), f"{path}.{key}")
        if value is not None:
            candidates.append(value * factor)
    if not candidates:
        return None
    if any(not math.isclose(value, candidates[0], rel_tol=0., abs_tol=1e-9) for value in candidates[1:]):
        raise SanitaryRouteModelError(f"{path}.{axis}: conflicting source coordinate units/aliases")
    return candidates[0]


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


def _synthetic_room_origin(index: int, width_m: float, length_m: float) -> Point:
    column = index % 3
    row = index // 3
    return (column * (width_m + 1.2), row * (length_m + 1.2))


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
    return text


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
    if statuses == {"engineer_verified"}:
        return "engineer_verified"
    if "derived_preliminary" in statuses:
        return "derived_preliminary"
    if "preliminary" in statuses:
        return "derived_preliminary"
    if "calculated" in statuses or "user_provided" in statuses:
        return "calculated"
    return "needs_data"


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


def _required_route_constraints(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise SanitaryRouteModelError(
            "PIPE-LAYOUT requires calculator-owned route_constraints."
        )
    constraints = dict(raw)
    for key in (
        "soil_diameter_mm",
        "waste_diameter_mm",
        "vent_diameter_mm",
        "supply_diameter_mm",
        "riser_supply_diameter_mm",
    ):
        _required_positive_int(constraints.get(key), f"route_constraints.{key}")
    for key in (
        "minimum_slope",
        "soil_slope_label",
        "drain_material",
        "vent_material",
        "supply_material",
        "sewer_destination",
        "source_status",
    ):
        _required_text(constraints.get(key), f"route_constraints.{key}")
    if not isinstance(constraints.get("slope_by_diameter_mm"), dict):
        raise SanitaryRouteModelError(
            "route_constraints.slope_by_diameter_mm must be a mapping."
        )
    if constraints.get("cleanout_required") is not True:
        raise SanitaryRouteModelError(
            "PIPE-LAYOUT baseline requires an explicit cleanout rule."
        )
    return constraints


def _required_text(value: Any, label: str) -> str:
    text = _string(value).strip()
    if not text:
        raise SanitaryRouteModelError(f"{label} is required.")
    return text


def _required_nonnegative_float(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise SanitaryRouteModelError(f"{label} must be numeric.")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise SanitaryRouteModelError(f"{label} must be numeric.") from exc
    if not math.isfinite(result) or result < 0:
        raise SanitaryRouteModelError(f"{label} must be non-negative.")
    return result


def _required_nonnegative_int(value: Any, label: str) -> int:
    result = _required_nonnegative_float(value, label)
    if not result.is_integer():
        raise SanitaryRouteModelError(f"{label} must be a whole number.")
    return int(result)


def _required_positive_int(value: Any, label: str) -> int:
    result = _required_nonnegative_int(value, label)
    if result <= 0:
        raise SanitaryRouteModelError(f"{label} must be positive.")
    return result


def _string(value: Any) -> str:
    return "" if value is None else str(value)


def _first_defined(*values: Any) -> Any:
    return next((value for value in values if value is not None), None)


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


_RUN_SCOPED_SOURCE_REF_KEYS = {
    "created_at",
    "design_run_id",
    "export_id",
    "generated_at",
    "project_id",
    "source_id",
    "source_ids",
    "spec_id",
    "updated_at",
}


def _semantic_json_ready(value: Any, *, inside_source_ref: bool = False) -> Any:
    """Remove persistence identity only from route-model hash material.

    Full source references remain in the payload for audit and DXF XDATA. A
    repeated design run may create new database row UUIDs, but those UUIDs are
    not an engineering change and therefore must not alter the semantic hash.
    """

    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for raw_key, item in value.items():
            key = str(raw_key)
            if inside_source_ref and key in _RUN_SCOPED_SOURCE_REF_KEYS:
                continue
            result[key] = _semantic_json_ready(
                item,
                inside_source_ref=(
                    inside_source_ref
                    or key in {"source_ref", "calculation_source_ref"}
                ),
            )
        return result
    if isinstance(value, (list, tuple)):
        return [
            _semantic_json_ready(item, inside_source_ref=inside_source_ref)
            for item in value
        ]
    return value


def _semantic_sort_key(value: dict[str, Any]) -> str:
    return json.dumps(_json_ready(value), sort_keys=True, separators=(",", ":"))


def _semantic_source_ref(source_ref: dict[str, Any]) -> dict[str, Any]:
    ready = _semantic_json_ready(source_ref, inside_source_ref=True)
    return ready if isinstance(ready, dict) else {}


def _route_model_semantic_payload(model: SanitaryRouteModel) -> dict[str, Any]:
    """Project route facts without database row identity or list order.

    Persistence identifiers remain in ``to_payload`` for traceability. They are
    intentionally excluded here because exports can re-materialize equivalent
    room, fixture and route rows inside the same design run.
    """
    room_by_id: dict[str, dict[str, Any]] = {}
    rooms: list[dict[str, Any]] = []
    for room in model.rooms:
        semantic_room = {
            "room_name": room.room_name,
            "room_type": room.room_type,
            "floor_number": room.floor_number,
            "x_m": room.x_m,
            "y_m": room.y_m,
            "width_m": room.width_m,
            "length_m": room.length_m,
            "source_status": room.source_status,
        }
        room_by_id[room.room_id] = semantic_room
        rooms.append(semantic_room)

    fixture_by_id: dict[str, dict[str, Any]] = {}
    fixtures: list[dict[str, Any]] = []
    for fixture in model.fixtures:
        semantic_fixture = {
            "fixture_type": fixture.fixture_type,
            "label": fixture.label,
            "room": room_by_id.get(
                fixture.room_id,
                {
                    "room_name": fixture.room_name,
                    "floor_number": fixture.floor_number,
                    "source_status": "unresolved_reference",
                },
            ),
            "room_name": fixture.room_name,
            "floor_number": fixture.floor_number,
            "x_m": fixture.x_m,
            "y_m": fixture.y_m,
            "drain_diameter_mm": fixture.drain_diameter_mm,
            "supply_diameter_mm": fixture.supply_diameter_mm,
            "vent_diameter_mm": fixture.vent_diameter_mm,
            "dfu": fixture.dfu,
            "wsfu": fixture.wsfu,
            "slope_label": fixture.slope_label,
            "source_status": fixture.source_status,
            "source_ref": _semantic_source_ref(fixture.source_ref),
            "display_id": fixture.display_id,
            "presentation": fixture.presentation,
        }
        if fixture.catalog_ref is not None:
            semantic_fixture["catalog_ref"] = fixture.catalog_ref
        fixture_by_id[fixture.fixture_id] = semantic_fixture
        fixtures.append(semantic_fixture)

    nodes = [
        {
            "node_type": node.node_type,
            "label": node.label,
            "x_m": node.x_m,
            "y_m": node.y_m,
            "floor_number": node.floor_number,
            "source_status": node.source_status,
        }
        for node in model.nodes
    ]
    segments = [
        {
            "system_class": segment.system_class,
            "label": segment.label,
            "points": segment.points,
            "diameter_mm": segment.diameter_mm,
            "slope_label": segment.slope_label,
            "direction_label": segment.direction_label,
            "material": segment.material,
            "fixture": (
                fixture_by_id.get(segment.fixture_id)
                if segment.fixture_id is not None
                else None
            ),
            "source_status": segment.source_status,
            "source_ref": _semantic_source_ref(segment.source_ref),
            "floor_number": segment.floor_number,
            "start_floor_number": segment.start_floor_number,
            "end_floor_number": segment.end_floor_number,
            "display_id": segment.display_id,
            **({"elevations_m": segment.elevations_m} if segment.elevations_m else {}),
        }
        for segment in model.segments
    ]
    annotations = [
        {
            "text": annotation.text,
            "x_m": annotation.x_m,
            "y_m": annotation.y_m,
            "annotation_type": annotation.annotation_type,
            "source_status": annotation.source_status,
        }
        for annotation in model.annotations
    ]

    return {
        "semantic_schema": SEMANTIC_SCHEMA,
        "route_model_schema": model.schema,
        "source_status": model.source_status,
        "rooms": sorted(rooms, key=_semantic_sort_key),
        "fixtures": sorted(fixtures, key=_semantic_sort_key),
        "nodes": sorted(nodes, key=_semantic_sort_key),
        "segments": sorted(segments, key=_semantic_sort_key),
        "annotations": sorted(annotations, key=_semantic_sort_key),
        "source_notes": sorted(model.source_notes),
    }


def _hash_payload(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        _semantic_json_ready(payload),
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256(encoded).hexdigest()
