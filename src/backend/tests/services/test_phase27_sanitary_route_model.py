"""Phase 27F sanitary route model regression tests."""

from __future__ import annotations

import asyncio
import uuid
from copy import deepcopy
from dataclasses import asdict, replace
from types import SimpleNamespace
from typing import Any

import pytest

from app.services.generators import GeneratorInput
from app.services.generators.base import DXFCompositionInput, DXFFixtureInput, DXFSiteBoundaryInput
from app.services.generators.sanitary_route_model import (
    SanitaryFixture,
    SanitaryRouteModelError,
    SanitarySegment,
    _assign_display_ids,
    _coordinate_site_drain,
    _normalise_route_segments,
    build_sanitary_route_model,
)
from app.services.calculators.orchestrator import calculate_house
from app.services.design_runs import _attach_calculation_evidence
from app.services.house_source_ledger import build_house_source_ledger
from app.services.mep_design_basis import build_mep_design_basis


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep this pure route-model suite independent from DB role seeding."""


def _explicit_route(points: list[object]) -> dict[str, object]:
    return {
        "route_id": "SOURCE-XYZ-01", "route_type": "supply_cold",
        "points": points, "diameter_mm": 25, "material": "PVC",
        "floor_number": 1,
        "source_ref": {"source_table": "bim.pipe_routes", "source_status": "user_provided"},
    }


@pytest.mark.parametrize("legacy_grade_beam", [False, True])
def test_draft_site_drain_detours_without_inventing_inverts(legacy_grade_beam: bool) -> None:
    data = _generator_input(bathrooms=1, include_kitchen=False)
    data.dxf_composition = DXFCompositionInput(
        building_id=uuid.uuid4(), profile="test", floor_count=1, stair_shaft=None, riser_zones=[],
        source_status="derived_preliminary",
        site_boundary=DXFSiteBoundaryInput(vertices=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)]),
    )
    ancillary = {"foundations_v2": [{"x_m": 3, "y_m": 2, "width_m": 1, "length_m": 2}]}
    if legacy_grade_beam:
        ancillary["foundations_v2"][0]["y_m"] = 4.5
        ancillary["grade_beams"] = [{
            "start_x_m": 3.5, "start_y_m": 2., "end_x_m": 3.5, "end_y_m": 4., "width_m": 0.2,
        }]
    data.spec_json["architecture_geometry"] = {"ancillary_geometry": ancillary}
    original = SanitarySegment(
        segment_id="STACK-OUT-01", system_class="soil", label="To tank", points=[(1., 3.), (7., 3.)],
        diameter_mm=100, slope_label="1:100", direction_label="to tank", material="PVC", fixture_id=None,
        source_status="derived_preliminary",
    )

    route = _coordinate_site_drain(data, original)

    assert route.points[0] == original.points[0] and route.points[-1] == original.points[-1]
    assert len(route.points) == 4
    check = route.source_ref["field_coordination"]
    assert check["status"] == "PLAN_CLEAR_NEEDS_INVERTS"
    assert check["checked_grade_beams"] == int(legacy_grade_beam)
    assert check["grade_beam_plan_crossings"] == []
    assert check["required_drop_m"] == pytest.approx(check["length_m"] / 100, abs=0.0001)
    assert route.elevations_m == []


def test_draft_site_drain_keeps_the_outside_of_the_pipe_clear_of_a_pad() -> None:
    """A lane that clears a pad by the nominal radius only is a crossing for the pipe router."""
    from shapely.geometry import LineString, box

    data = _generator_input(bathrooms=1, include_kitchen=False)
    data.dxf_composition = DXFCompositionInput(
        building_id=uuid.uuid4(), profile="test", floor_count=1, stair_shaft=None, riser_zones=[],
        source_status="derived_preliminary",
        site_boundary=DXFSiteBoundaryInput(vertices=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)]),
    )
    data.spec_json["architecture_geometry"] = {"ancillary_geometry": {
        "foundations_v2": [{"x_m": 3, "y_m": 2, "width_m": 1, "length_m": 2}]}}
    original = SanitarySegment(
        segment_id="STACK-OUT-01", system_class="soil", label="To tank", points=[(1., 3.), (7., 3.)],
        diameter_mm=100, slope_label="1:100", direction_label="to tank", material="PVC", fixture_id=None,
        source_status="derived_preliminary",
    )
    pad, outside, gap = box(3, 2, 4, 4), 0.114 / 2, 0.010
    issued = _coordinate_site_drain(data, original)
    assert LineString(issued.points).distance(pad) < outside + gap
    data.spec_json["site_drain_lane_version"] = 1
    route = _coordinate_site_drain(data, original)
    assert route.source_ref["field_coordination"]["status"] == "PLAN_CLEAR_NEEDS_INVERTS"
    assert LineString(route.points).distance(pad) >= outside + gap


@pytest.mark.parametrize("encoding", ["metres", "millimetres", "tuple", "endpoints"])
def test_source_route_preserves_xyz_through_model_and_mapper(encoding: str) -> None:
    from app.services.generators.mep_dxf_mapper import _map_sanitary_routes

    expected = [(0., 0., -0.25), (3., 0., 0.), (3., 4., 2.)]
    if encoding == "metres":
        raw = [{"x_m": x, "y_m": y, "z_m": z} for x, y, z in expected]
    elif encoding == "millimetres":
        raw = [{"x_mm": x*1000, "y_mm": y*1000, "z_mm": z*1000} for x, y, z in expected]
    else:
        raw = list(expected)
    source = _explicit_route(raw)
    if encoding == "endpoints":
        source.pop("points")
        expected = [expected[0], expected[-1]]
        source.update({f"{end}_{axis}_m": point[i]
                       for end, point in zip(("start", "end"), expected, strict=True)
                       for i, axis in enumerate(("x", "y", "z"))})
    frozen = deepcopy(source)
    segments = _normalise_route_segments([source], [], {})
    segment = segments[0]
    assert segment.points == [(x, y) for x, y, _ in expected]
    assert segment.elevations_m == [z for _, _, z in expected]
    data = _generator_input(bathrooms=1, include_kitchen=False)
    composition = DXFCompositionInput(building_id=uuid.uuid4(), profile="test", floor_count=1,
                                     stair_shaft=None, riser_zones=[], source_status="user_provided")
    mapped = _map_sanitary_routes(data, composition, segments, "source-hash")
    assert [(p["x_mm"], p["y_mm"], p["z_mm"]) for p in mapped[0].vertices] == [
        (x*1000, y*1000, z*1000) for x, y, z in expected
    ]
    assert source == frozen


def test_missing_route_elevation_is_not_a_zero_elevation() -> None:
    from app.services.generators.mep_dxf_mapper import _map_sanitary_routes

    points = [{"x_m": 0, "y_m": 0, "z_m": 0}, {"x_m": 3, "y_m": 0},
              {"x_m": 3, "y_m": 4, "z_m": -1}]
    segment = _normalise_route_segments([_explicit_route(points)], [], {})[0]
    assert segment.elevations_m == [0., None, -1.]
    data = _generator_input(bathrooms=1, include_kitchen=False)
    composition = DXFCompositionInput(building_id=uuid.uuid4(), profile="test", floor_count=1,
                                     stair_shaft=None, riser_zones=[], source_status="user_provided")
    vertices = _map_sanitary_routes(data, composition, [segment], "source-hash")[0].vertices
    assert vertices[0]["z_mm"] == 0
    assert "z_mm" not in vertices[1]
    assert vertices[2]["z_mm"] == -1000


@pytest.mark.parametrize("bad_point", [
    {"x_m": 1, "y_m": 0, "z_m": float("nan")},
    {"x_m": 1, "y_m": 0, "z_m": float("inf")},
    {"x_m": 1, "y_m": 0, "z_m": "wrong"},
    {"x_m": 1, "y_m": 0, "z_m": True},
    {"x_m": 1, "y_m": 0, "z_m": 1, "z_mm": 2000},
    {"x_m": 1, "x_mm": 3000, "y_m": 0},
    {"x_m": None, "y_m": 0},
    (1, float("inf"), 0),
])
def test_source_route_rejects_bad_or_conflicting_coordinates_without_dropping_bends(bad_point: object) -> None:
    source = _explicit_route([{"x_m": 0, "y_m": 0, "z_m": 0}, bad_point,
                              {"x_m": 3, "y_m": 4, "z_m": 2}])
    with pytest.raises(SanitaryRouteModelError, match="SOURCE-XYZ-01.*coordinate"):
        _normalise_route_segments([source], [], {})


@pytest.mark.parametrize("use_vertices", [True, False])
def test_persisted_route_ledger_preserves_missing_coordinates_not_fabricated_origin(use_vertices: bool) -> None:
    data = _generator_input(bathrooms=1, include_kitchen=False)
    route_id = uuid.uuid4()
    route = SimpleNamespace(id=route_id, route_type="supply_cold", diameter_mm=25,
                            material="PVC", properties={"floor_number": 1},
                            start_x_m=0., start_y_m=0., start_z_m=0.,
                            end_x_m=None, end_y_m=4., end_z_m=None)
    vertices = [SimpleNamespace(pipe_route_id=route_id, vertex_order=i,
                               x_m=x, y_m=y, z_m=z)
                for i, (x, y, z) in enumerate([(0., 0., 0.), (None, 4., None)])]
    ledger = build_house_source_ledger(
        project_id=data.project_id, project_name=data.project_name, project_code=data.project_code,
        design_run_id=data.design_run_id, spec_version=1, rooms=data.rooms,
        calc_results=data.calc_results, boq_items=[], spec_json=data.spec_json,
        geom_data={"pipe_routes": [route], "route_vertices": vertices if use_vertices else []},
    )
    source = ledger["sanitary"]["pipe_routes"][0]
    assert source["points"][0]["z_m"] == 0
    assert source["points"][1]["z_m"] is None
    assert source["points"][1]["x_m"] is None
    with pytest.raises(SanitaryRouteModelError, match="coordinate"):
        _normalise_route_segments([source], [], {})


@pytest.mark.parametrize("bad_z", [float("nan"), float("inf"), "wrong", True])
def test_persisted_pipe_ledger_rejects_invalid_z_instead_of_downgrading_to_missing(bad_z: object) -> None:
    data = _generator_input(bathrooms=1, include_kitchen=False)
    route = SimpleNamespace(id="BAD-Z-ROUTE", properties={}, route_type="supply_cold",
                            diameter_mm=25, material="PVC", start_x_m=0., start_y_m=0.,
                            start_z_m=bad_z, end_x_m=3., end_y_m=0., end_z_m=0.)
    with pytest.raises(ValueError, match="BAD-Z-ROUTE.start_z_m.*coordinate"):
        build_house_source_ledger(
            project_id=data.project_id, project_name=data.project_name, project_code=data.project_code,
            design_run_id=data.design_run_id, spec_version=1, rooms=data.rooms,
            calc_results=data.calc_results, boq_items=[], spec_json=data.spec_json,
            geom_data={"pipe_routes": [route]},
        )


def test_route_hash_changes_for_actual_elevation_not_database_identity() -> None:
    baseline = build_sanitary_route_model(_generator_input(bathrooms=1, include_kitchen=False))
    segment = baseline.segments[0]
    first = replace(segment, elevations_m=[0.] * len(segment.points))
    second = replace(first, elevations_m=[-0.25] * len(segment.points))
    first_model = replace(baseline, segments=[first, *baseline.segments[1:]])
    second_model = replace(baseline, segments=[second, *baseline.segments[1:]])
    assert first_model.to_payload()["model_hash"] != baseline.to_payload()["model_hash"]
    assert second_model.to_payload()["model_hash"] != first_model.to_payload()["model_hash"]
    renamed = replace(first_model, segments=[replace(first, segment_id="NEW-DB-ID"), *baseline.segments[1:]])
    assert renamed.to_payload()["model_hash"] == first_model.to_payload()["model_hash"]


def test_vertical_route_with_real_elevations_is_not_zero_length() -> None:
    from app.services.generators.sanitary_route_model import _validate_route_connectivity

    segment = _normalise_route_segments([_explicit_route([(2., 3., 0.), (2., 3., 3.)])], [], {})[0]
    assert _validate_route_connectivity([], [segment], [])["invalid_segment_ids"] == []
    broken = replace(segment, elevations_m=[0., 0.])
    assert _validate_route_connectivity([], [broken], [])["invalid_segment_ids"] == [segment.segment_id]


def test_materialized_geometry_uses_xyz_length_only_when_all_elevations_are_sourced() -> None:
    from app.services.mep_materializer import _sanitary_segment_geometry

    segment = _normalise_route_segments([_explicit_route([(0., 0., 0.), (3., 0., 4.)])], [], {})[0]
    points, length, basis = _sanitary_segment_geometry(segment)
    assert points == [{"x_m": 0., "y_m": 0., "z_m": 0.}, {"x_m": 3., "y_m": 0., "z_m": 4.}]
    assert length == 5.
    assert basis == "source_xyz_centerline"
    points, length, basis = _sanitary_segment_geometry(replace(segment, elevations_m=[0., None]))
    assert "z_m" not in points[1]
    assert length == 3.
    assert basis == "plan_projection_only"


@pytest.mark.parametrize("storage", ["pipe_vertices", "pipe_endpoints", "plumbing_segment"])
def test_source_xyz_survives_persisted_ledger_model_mapper_round_trip(storage: str) -> None:
    import math
    from app.services.generators.mep_dxf_mapper import _map_sanitary_routes
    from app.services.mep_materializer import _sanitary_segment_geometry

    data = _generator_input(bathrooms=1, include_kitchen=False)
    original = build_sanitary_route_model(data)
    target = original.segments[0]
    coordinates = [{"x_m": x, "y_m": y, "z_m": -.25-index*.125}
                   for index, (x, y) in enumerate(target.points)]
    properties = {"segment_id": target.segment_id, "floor_number": 1,
                  "fixture_id": target.fixture_id, "points": coordinates}
    db_id = uuid.uuid4()
    source = SimpleNamespace(id=db_id, route_type=target.system_class,
                             segment_type=target.system_class, properties=properties,
                             diameter_mm=target.diameter_mm, material=target.material,
                             pipe_material=target.material, slope_percent=2., status="user_provided",
                             source_status="user_provided", flow_basis={})
    for end, point in zip(("start", "end"), (coordinates[0], coordinates[-1]), strict=True):
        for axis in ("x", "y", "z"):
            setattr(source, f"{end}_{axis}_m", point[f"{axis}_m"])
    geom_data = {"plumbing_segments": [source]} if storage == "plumbing_segment" else {"pipe_routes": [source]}
    if storage == "pipe_vertices":
        geom_data["route_vertices"] = [
            SimpleNamespace(pipe_route_id=db_id, vertex_order=i, **point)
            for i, point in reversed(list(enumerate(coordinates)))
        ]
    elif storage == "pipe_endpoints":
        coordinates = [coordinates[0], coordinates[-1]]
    ledger = build_house_source_ledger(
        project_id=data.project_id, project_name=data.project_name, project_code=data.project_code,
        design_run_id=data.design_run_id, spec_version=1, rooms=data.rooms,
        calc_results=data.calc_results, boq_items=[], spec_json=data.spec_json, geom_data=geom_data,
    )
    rebuilt = build_sanitary_route_model(replace(data, house_ledger=ledger))
    route = next(item for item in rebuilt.segments if item.source_ref.get("source_id") == str(db_id))
    assert route.points == [(point["x_m"], point["y_m"]) for point in coordinates]
    assert route.elevations_m == [point["z_m"] for point in coordinates]
    frozen = deepcopy((data.calc_results, ledger))
    composition = DXFCompositionInput(building_id=uuid.uuid4(), profile="test", floor_count=1,
                                     stair_shaft=None, riser_zones=[], source_status="user_provided")
    mapped = _map_sanitary_routes(data, composition, [route], rebuilt.to_payload()["model_hash"])
    assert [v["z_mm"] for v in mapped[0].vertices] == [p["z_m"]*1000 for p in coordinates]
    persisted_points, length, basis = _sanitary_segment_geometry(route)
    assert persisted_points == coordinates
    expected = sum(math.dist((a["x_m"], a["y_m"], a["z_m"]), (b["x_m"], b["y_m"], b["z_m"]))
                   for a, b in zip(coordinates, coordinates[1:], strict=False))
    assert length == pytest.approx(expected, abs=1e-9)
    assert basis == "source_xyz_centerline"
    assert (data.calc_results, ledger) == frozen


@pytest.mark.parametrize("mutation", ["clean", "zero", "missing", "nan", "boolean", "xy", "reordered"])
def test_live_cross_artifact_reader_checks_actual_ordered_xyz_not_hash_alone(mutation: str) -> None:
    from app.services.cross_artifact_trace import build_sanitary_artifact_trace, _compare_sanitary_to_dxf
    from app.services.generators.mep_dxf_mapper import _map_sanitary_routes, _map_sanitary_fixtures

    data = _generator_input(bathrooms=1, include_kitchen=False)
    baseline = build_sanitary_route_model(data)
    source = baseline.segments[0]
    source = replace(source, elevations_m=[-.25] * len(source.points))
    model = replace(baseline, segments=[source, *baseline.segments[1:]])
    composition = DXFCompositionInput(building_id=uuid.uuid4(), profile="test", floor_count=1,
                                     stair_shaft=None, riser_zones=[], source_status="user_provided")
    model_hash = model.to_payload()["model_hash"]
    composition.fixtures = _map_sanitary_fixtures(data, composition, model.fixtures, model_hash)
    composition.routes = _map_sanitary_routes(data, composition, model.segments, model_hash)
    drawing = {"composition": asdict(composition)}
    target = next(row for row in drawing["composition"]["routes"] if row["source_route_id"] == source.segment_id)
    if mutation == "zero":
        target["vertices"][0]["z_mm"] = 0.
    elif mutation == "missing":
        target["vertices"][0].pop("z_mm")
    elif mutation == "nan":
        target["vertices"][0]["z_mm"] = float("nan")
    elif mutation == "boolean":
        target["vertices"][0]["z_mm"] = True
    elif mutation == "xy":
        target["vertices"][0]["x_mm"] += 1000.
    elif mutation == "reordered":
        target["vertices"].reverse()
    errors, checks = [], []
    _compare_sanitary_to_dxf(build_sanitary_artifact_trace(model), drawing, errors, checks)
    if mutation != "clean":
        assert errors, "Mutated coordinates were accepted with the original source-model hash"
    xyz_checks = [row for row in checks if row["check"] == "sanitary_route_dxf_coordinate_parity"]
    assert len(xyz_checks) == 1
    assert xyz_checks[0]["pass"] is (mutation == "clean"), errors
    if mutation != "clean":
        assert any(source.segment_id in path for path in xyz_checks[0]["mismatch_paths"])
        assert errors


def test_confirmed_fixture_footprint_survives_route_projection_without_recalculation() -> None:
    data = _generator_input(bathrooms=1, include_kitchen=False)
    baseline = build_sanitary_route_model(data)
    target = next(fixture for fixture in baseline.fixtures if fixture.fixture_type == "lavatory")
    frozen = deepcopy((data.calc_results, data.house_ledger))
    data.dxf_composition = DXFCompositionInput(
        building_id=uuid.uuid4(), profile="test", floor_count=1, stair_shaft=None,
        riser_zones=[], source_status="derived_preliminary",
        fixtures=[DXFFixtureInput(id=uuid.uuid4(), fixture_id=target.fixture_id,
                                 fixture_type="lavatory", x_mm=target.x_m*1000, y_mm=target.y_m*1000,
                                 presentation={"width_mm": 650, "depth_mm": 420, "rotation_deg": 90,
                                               "profile_id": "confirmed-catalog-profile"})],
    )
    current = build_sanitary_route_model(data)
    resolved = next(fixture for fixture in current.fixtures if fixture.fixture_id == target.fixture_id)
    assert resolved.presentation["width_mm"] == 650
    assert resolved.presentation["depth_mm"] == 420
    assert resolved.presentation["rotation_deg"] == 90
    assert resolved.presentation["profile_id"] == "confirmed-catalog-profile"
    assert [replace(fixture, presentation={}) for fixture in current.fixtures] == [
        replace(fixture, presentation={}) for fixture in baseline.fixtures
    ]
    assert current.segments == baseline.segments
    assert (data.calc_results, data.house_ledger) == frozen


def _generator_input(*, bathrooms: int = 1, include_kitchen: bool = True) -> GeneratorInput:
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    rooms = [
        {
            "id": str(uuid.uuid4()),
            "name": "Living",
            "room_type": "living",
            "width_m": 5.0,
            "length_m": 4.0,
            "area_m2": 20.0,
            "floor_id": str(floor_id),
            "floor_number": 1,
            "floor_name": "Ground Floor",
        }
    ]
    for index in range(bathrooms):
        rooms.append(
            {
                "id": f"bath-{index + 1}",
                "name": f"Bathroom {index + 1}",
                "room_type": "bathroom",
                "width_m": 2.4,
                "length_m": 2.8,
                "area_m2": 6.72,
                "floor_id": str(floor_id),
                "floor_number": 1,
                "floor_name": "Ground Floor",
            }
        )
    if include_kitchen:
        rooms.append(
            {
                "id": "kitchen-1",
                "name": "Kitchen",
                "room_type": "kitchen",
                "width_m": 3.0,
                "length_m": 3.0,
                "area_m2": 9.0,
                "floor_id": str(floor_id),
                "floor_number": 1,
                "floor_name": "Ground Floor",
            }
        )
    runtime_spec = {
        "floors": 1,
        "occupants": max(1, bathrooms * 2),
        "rooms": [
            {
                **room,
                "type": room["room_type"],
                "width": room["width_m"],
                "length": room["length_m"],
            }
            for room in rooms
        ],
        "electrical": {"supply": {"voltage": 230, "phases": 1}},
        "standard_profile": {
            "id": "phase28-route-model-test",
            "version": "1",
            "rules": {},
        },
    }
    runtime_spec["mep_design_basis"] = build_mep_design_basis(runtime_spec)
    calculated = asyncio.run(calculate_house(runtime_spec))
    calc_results = _attach_calculation_evidence(
        calculated.to_dict(), runtime_spec
    )
    ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="Route Model House",
        project_code="RM-001",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results=calc_results,
        boq_items=[],
        spec_json={"version": 1, **runtime_spec},
    )
    return GeneratorInput(
        project_id=project_id,
        project_name="Route Model House",
        project_code="RM-001",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results=calc_results,
        spec_json={"version": 1, "lod_level": 200, **runtime_spec},
        house_ledger=ledger,
        mep_design_basis=runtime_spec["mep_design_basis"],
    )


def test_one_bathroom_and_kitchen_build_expected_fixture_and_route_model() -> None:
    model = build_sanitary_route_model(_generator_input(bathrooms=1, include_kitchen=True))
    fixture_types = {fixture.fixture_type for fixture in model.fixtures}
    system_classes = {segment.system_class for segment in model.segments}
    annotation_text = "\n".join(annotation.text for annotation in model.annotations)

    assert {"water_closet", "lavatory", "shower", "floor_drain", "kitchen_sink"}.issubset(fixture_types)
    assert {"supply", "drain", "soil", "vent"}.issubset(system_classes)
    assert "DN100" in annotation_text
    assert "1:100" in annotation_text
    assert {
        segment.slope_label
        for segment in model.segments
        if segment.system_class == "soil" and segment.direction_label != "vertical riser"
    } == {"1:100"}
    assert {
        segment.slope_label
        for segment in model.segments
        if segment.system_class == "drain"
    } == {"1:50"}
    assert "Main Stack" in annotation_text
    assert "Cleanout" in annotation_text
    assert model.source_status == "derived_preliminary"


def test_source_catalog_selection_survives_route_model_and_dxf_projection_without_quantity_changes() -> None:
    from app.services.generators.mep_dxf_mapper import _map_sanitary_fixtures

    data = _generator_input(bathrooms=1, include_kitchen=False)
    original = build_sanitary_route_model(data)
    source = next(row for row in data.house_ledger["sanitary"]["fixtures"] if row["fixture_type"] == "lavatory")
    source["catalog_ref"] = "BASIN-650-NORTH"
    frozen = deepcopy((data.calc_results, data.house_ledger))
    current = build_sanitary_route_model(data)
    target = next(row for row in current.fixtures if row.fixture_type == "lavatory")
    assert target.catalog_ref == "BASIN-650-NORTH"
    assert [replace(row, catalog_ref=None) for row in current.fixtures] == original.fixtures
    assert current.segments == original.segments
    assert current.to_payload()["model_hash"] != original.to_payload()["model_hash"]
    composition = DXFCompositionInput(building_id=uuid.uuid4(), profile="test", floor_count=1,
                                      stair_shaft=None, riser_zones=[], source_status="derived_preliminary")
    mapped = _map_sanitary_fixtures(data, composition, current.fixtures, current.to_payload()["model_hash"])
    assert next(row for row in mapped if row.fixture_id == target.fixture_id).catalog_ref == target.catalog_ref
    composition.fixtures = mapped
    repeated = _map_sanitary_fixtures(data, composition, current.fixtures, current.to_payload()["model_hash"])
    # Remapping retains the preexisting provenance as persisted_source_ref.
    assert [replace(row, source_ref={}) for row in repeated] == [replace(row, source_ref={}) for row in mapped]
    assert all(row.source_ref["source_model_hash"] == current.to_payload()["model_hash"] for row in repeated)
    composition.fixtures = [replace(row, catalog_ref="OTHER-SOURCE") if row.fixture_id == target.fixture_id else row
                            for row in mapped]
    with pytest.raises(ValueError, match="conflicting catalog sources"):
        _map_sanitary_fixtures(data, composition, current.fixtures, current.to_payload()["model_hash"])
    assert (data.calc_results, data.house_ledger) == frozen


def test_two_bathrooms_produce_more_fixture_and_route_evidence() -> None:
    one_bath = build_sanitary_route_model(_generator_input(bathrooms=1, include_kitchen=True))
    two_baths = build_sanitary_route_model(_generator_input(bathrooms=2, include_kitchen=True))

    assert len(two_baths.fixtures) > len(one_bath.fixtures)
    assert len(two_baths.segments) > len(one_bath.segments)
    assert two_baths.to_payload()["model_hash"] != one_bath.to_payload()["model_hash"]


def test_zero_origin_rooms_keep_fixture_coordinates_inside_referenced_room() -> None:
    input_data = _generator_input(bathrooms=2, include_kitchen=True)
    source_rooms = input_data.house_ledger["architecture"]["rooms"]
    for room in source_rooms:
        room["x_m"] = 0.0
        room["y_m"] = 0.0

    model = build_sanitary_route_model(input_data)
    room_by_id = {room.room_id: room for room in model.rooms}

    assert all(room.x_m == 0.0 and room.y_m == 0.0 for room in model.rooms)
    for fixture in model.fixtures:
        room = room_by_id[fixture.room_id]
        assert room.x_m <= fixture.x_m <= room.x_m + room.width_m, fixture.fixture_id
        assert room.y_m <= fixture.y_m <= room.y_m + room.length_m, fixture.fixture_id


def test_explicit_fixture_coordinate_outside_referenced_room_fails_closed() -> None:
    input_data = _generator_input(bathrooms=1, include_kitchen=False)
    room = next(
        row
        for row in input_data.house_ledger["architecture"]["rooms"]
        if (row.get("id") or row.get("room_id")) == "bath-1"
    )
    room["x_m"] = 0.0
    room["y_m"] = 0.0
    fixture = input_data.house_ledger["sanitary"]["fixtures"][0]
    fixture["x_m"] = room["width_m"] + 2.0
    fixture["y_m"] = room["length_m"] + 2.0
    fixture["source_ref"] = {
        "source_id": fixture["fixture_id"],
        "source_table": "bim.plumbing_fixture_placements",
        "source_status": "user_provided",
    }

    with pytest.raises(SanitaryRouteModelError, match="outside referenced room"):
        build_sanitary_route_model(input_data)


def test_room_route_label_checks_alternate_lanes_when_its_anchor_is_congested() -> None:
    from app.services.generators.pipe_layout_generator import PipeLayoutGenerator

    bounds = (20.0, 20.0, 320.0, 250.0)
    obstacles = [(35.0, 92.0, 287.0, 152.0)]
    placement = PipeLayoutGenerator._place_route_label(
        "L01-VT-05 DN50 vent", 140.0, 115.0, obstacles, bounds=bounds,
    )
    assert placement is not None
    _, _, (left, bottom, right, top) = placement
    assert bounds[0] <= left <= right <= bounds[2]
    assert bounds[1] <= bottom <= top <= bounds[3]
    assert top < 92.0 or bottom > 152.0
    assert PipeLayoutGenerator._place_route_label(
        "L01-VT-05 DN50 vent", 140.0, 115.0, [bounds], bounds=bounds,
    ) is None


def test_route_label_stays_off_the_pipes_and_is_led_to_its_own() -> None:
    from shapely.geometry import LineString, box

    from app.services.generators.pipe_layout_generator import PipeLayoutGenerator

    bounds = (0.0, 0.0, 400.0, 300.0)
    pipes = [LineString([(150, 20), (150, 280)]), LineString([(40, 130), (360, 130)]), LineString([(190, 20), (190, 280)])]
    found = PipeLayoutGenerator()._route_label_spot("L01-VT-05 DN50 vent", 150.0, 130.0, [], bounds, [], [], pipes)
    assert found is not None
    (_, _, label), leader = found
    assert all(box(*label).disjoint(pipe) for pipe in pipes) and box(*bounds).covers(box(*label))
    assert (leader is None) == (box(*label).distance(LineString([(150, 130), (150, 130.01)])) <= 8)
    # Without room beside the pipes the caller can still ask for a spot that only avoids other text.
    crowd = [LineString([(0, y), (400, y)]) for y in range(0, 301, 8)]
    assert PipeLayoutGenerator()._route_label_spot("L01-VT-05", 150.0, 130.0, [], bounds, [], [], crowd) is None
    assert PipeLayoutGenerator()._route_label_spot("L01-VT-05", 150.0, 130.0, [], bounds, [], [], []) is not None


def test_pipe_plan_draws_source_geometry_and_bar_at_the_printed_scale() -> None:
    import pymupdf

    from app.services.generators.pipe_layout_generator import PipeLayoutGenerator

    input_data = _generator_input(bathrooms=2, include_kitchen=True)
    model = build_sanitary_route_model(input_data)
    result = asyncio.run(PipeLayoutGenerator().generate(input_data))
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        overview = pdf[0]
        scale, = result.metadata["drawing_scales"][0]
        assert overview.search_for(f"SCALE 1:{scale}")
        assert f"SCALE 1:{scale} @ A3" in overview.get_text()
        assert result.metadata["overview_sheet_count"] == 1
        shapes = overview.get_drawings()
        bars = [shape["rect"].width * 25.4 / 72 for shape in shapes
                if shape["color"] == pytest.approx((0.05, 0.05, 0.05))
                and shape["rect"].height == pytest.approx(6, abs=.001)
                and len(shape["items"]) == 1 and shape["items"][0][0] == "re"]
        assert bars == pytest.approx([1000 / scale, 1000 / scale], abs=.001)
        printed_room_sizes = sorted(
            (shape["rect"].width * 25.4 / 72, shape["rect"].height * 25.4 / 72)
            for shape in shapes if shape["color"] == pytest.approx((0.12, 0.12, 0.12))
            and shape["width"] == pytest.approx(1.2) and len(shape["items"]) == 1
            and shape["items"][0][0] == "re"
        )
        source_rooms = {fixture.room_id for fixture in model.fixtures if fixture.floor_number == 1}
        expected_sizes = sorted((room.width_m * 1000 / scale, room.length_m * 1000 / scale)
                                for room in model.rooms if room.room_id in source_rooms)
        for actual, expected in zip(printed_room_sizes, expected_sizes, strict=True):
            assert actual == pytest.approx(expected, abs=.001)

        # Enlarging a room view must also enlarge its two one-metre bars.
        rooms = PipeLayoutGenerator._wet_rooms(model)
        for index, scales in enumerate(result.metadata["drawing_scales"][1:]):
            detail = pdf[index + 1]
            paths = detail.get_drawings()
            bars_mm = sorted(shape["rect"].width * 25.4 / 72 for shape in paths
                             if shape["color"] == pytest.approx((0.05, 0.05, 0.05))
                             and shape["rect"].height == pytest.approx(6, abs=.001)
                             and len(shape["items"]) == 1 and shape["items"][0][0] == "re")
            assert bars_mm == pytest.approx(sorted(1000 / s for s in scales for _ in range(2)), abs=.001)
            boxes = [shape["rect"] for shape in paths if shape["color"] == pytest.approx((0.12, 0.12, 0.12))
                     and shape["width"] == pytest.approx(1.2) and len(shape["items"]) == 1
                     and shape["items"][0][0] == "re"]
            for room, box, denominator in zip(rooms[index * 2:index * 2 + 2], boxes, scales, strict=True):
                assert detail.search_for(f"SCALE 1:{denominator}")
                assert detail.rect.contains(box)
                assert box.width * 25.4 / 72 == pytest.approx(room.width_m * 1000 / denominator, abs=.001)
                assert box.height * 25.4 / 72 == pytest.approx(room.length_m * 1000 / denominator, abs=.001)


def test_human_references_keep_source_identity_through_reordering_and_room_crop() -> None:
    from app.services.generators.pipe_layout_generator import PipeLayoutGenerator

    input_data = _generator_input(bathrooms=2, include_kitchen=True)
    model = build_sanitary_route_model(input_data)
    expected_fixtures = {item.fixture_id: item.display_id for item in model.fixtures}
    expected_routes = {item.segment_id: item.display_id for item in model.segments}
    assert len(set(expected_fixtures.values())) == len(expected_fixtures)
    assert len(set(expected_routes.values())) == len(expected_routes)
    # Reorder the frozen model, not upstream synthesis which creates route IDs.
    fixtures, segments = _assign_display_ids(list(reversed(model.fixtures)), list(reversed(model.segments)))
    assert {item.fixture_id: item.display_id for item in fixtures} == expected_fixtures
    assert {item.segment_id: item.display_id for item in segments} == expected_routes
    for room in PipeLayoutGenerator._wet_rooms(model):
        detail = PipeLayoutGenerator()._room_view(model, room.room_id)
        assert all(item.display_id == expected_fixtures[item.fixture_id] for item in detail.fixtures)
        assert all(item.display_id == expected_routes[item.segment_id] for item in detail.segments)


@pytest.mark.parametrize("ordering", ["reverse", "rotate", "id", "system", "floor"])
def test_materialized_route_order_preserves_annotations_and_semantic_hash(ordering: str) -> None:
    data = _generator_input(bathrooms=2, include_kitchen=True)
    derived = build_sanitary_route_model(data)
    assert len(derived.segments) > 12
    routes = [dict(asdict(segment), route_id=segment.segment_id)
              for segment in derived.segments]
    data.house_ledger["sanitary"]["pipe_routes"] = routes
    baseline = build_sanitary_route_model(data)
    original = deepcopy(data)
    if ordering == "reverse":
        reordered = list(reversed(routes))
    elif ordering == "rotate":
        reordered = routes[7:] + routes[:7]
    else:
        field = {"id": "segment_id", "system": "system_class", "floor": "floor_number"}[ordering]
        reordered = sorted(routes, key=lambda row: str(row[field]))
    data.house_ledger["sanitary"]["pipe_routes"] = reordered
    expected_input = deepcopy(data)
    actual = build_sanitary_route_model(data)
    assert data == expected_input, "Route-model construction mutated its source"
    assert {row.segment_id: asdict(row) for row in actual.segments} == {
        row.segment_id: asdict(row) for row in baseline.segments}
    assert sorted(map(str, map(asdict, actual.annotations))) == sorted(
        map(str, map(asdict, baseline.annotations)))
    assert actual.to_payload()["model_hash"] == baseline.to_payload()["model_hash"]
    changed = replace(baseline, segments=[replace(baseline.segments[0], diameter_mm=125),
                                        *baseline.segments[1:]])
    assert changed.to_payload()["model_hash"] != baseline.to_payload()["model_hash"]
    assert original.house_ledger["sanitary"]["pipe_routes"] == routes


def test_route_model_hash_ignores_run_scoped_source_ids_but_keeps_audit_refs() -> None:
    baseline = build_sanitary_route_model(
        _generator_input(bathrooms=1, include_kitchen=True)
    )
    baseline_fixture = baseline.fixtures[0]
    changed_source_ref = {
        **baseline_fixture.source_ref,
        "source_id": str(uuid.uuid4()),
        "design_run_id": str(uuid.uuid4()),
    }
    rerun = replace(
        baseline,
        fixtures=[
            replace(baseline_fixture, source_ref=changed_source_ref),
            *baseline.fixtures[1:],
        ],
    )

    assert baseline.to_payload()["model_hash"] == rerun.to_payload()["model_hash"]
    assert rerun.to_payload()["fixtures"][0]["source_ref"] == changed_source_ref


def test_route_model_hash_ignores_linked_persistence_ids() -> None:
    baseline = build_sanitary_route_model(
        _generator_input(bathrooms=2, include_kitchen=True)
    )
    room_ids = {
        room.room_id: f"persisted-room-{index:02d}"
        for index, room in enumerate(reversed(baseline.rooms), start=1)
    }
    fixture_ids = {
        fixture.fixture_id: f"persisted-fixture-{index:02d}"
        for index, fixture in enumerate(reversed(baseline.fixtures), start=1)
    }
    segment_ids = {
        segment.segment_id: f"persisted-route-{index:02d}"
        for index, segment in enumerate(reversed(baseline.segments), start=1)
    }
    rerun = replace(
        baseline,
        rooms=[
            replace(room, room_id=room_ids[room.room_id])
            for room in baseline.rooms
        ],
        fixtures=[
            replace(
                fixture,
                fixture_id=fixture_ids[fixture.fixture_id],
                room_id=room_ids[fixture.room_id],
                source_ref={
                    **fixture.source_ref,
                    "source_id": f"rerun-fixture-row-{index:02d}",
                },
            )
            for index, fixture in enumerate(baseline.fixtures, start=1)
        ],
        nodes=[
            replace(
                node,
                node_id=(
                    f"N-{fixture_ids[node.node_id.removeprefix('N-')]}"
                    if node.node_id.removeprefix("N-") in fixture_ids
                    else f"rerun-{node.node_id}"
                ),
            )
            for node in baseline.nodes
        ],
        segments=[
            replace(
                segment,
                segment_id=segment_ids[segment.segment_id],
                fixture_id=(
                    fixture_ids[segment.fixture_id]
                    if segment.fixture_id is not None
                    else None
                ),
                source_ref={
                    **segment.source_ref,
                    "source_id": f"rerun-route-row-{index:02d}",
                },
            )
            for index, segment in enumerate(baseline.segments, start=1)
        ],
        annotations=[
            replace(annotation, annotation_id=f"rerun-{annotation.annotation_id}")
            for annotation in baseline.annotations
        ],
    )

    assert baseline.to_payload()["model_hash"] == rerun.to_payload()["model_hash"]


def test_human_display_ids_are_stable_when_persistence_ids_change() -> None:
    baseline = build_sanitary_route_model(
        _generator_input(bathrooms=2, include_kitchen=True)
    )
    room_ids = {
        room.room_id: f"room-{index:02d}"
        for index, room in enumerate(reversed(baseline.rooms), start=1)
    }
    fixture_ids = {
        fixture.fixture_id: f"fixture-{index:02d}"
        for index, fixture in enumerate(reversed(baseline.fixtures), start=1)
    }
    segment_ids = {
        segment.segment_id: f"route-{index:02d}"
        for index, segment in enumerate(reversed(baseline.segments), start=1)
    }
    rerun_fixtures = [
        replace(
            fixture,
            fixture_id=fixture_ids[fixture.fixture_id],
            room_id=room_ids[fixture.room_id],
            display_id="",
        )
        for fixture in baseline.fixtures
    ]
    rerun_segments = [
        replace(
            segment,
            segment_id=segment_ids[segment.segment_id],
            fixture_id=(
                fixture_ids[segment.fixture_id]
                if segment.fixture_id is not None
                else None
            ),
            display_id="",
        )
        for segment in baseline.segments
    ]
    rerun_fixtures, rerun_segments = _assign_display_ids(
        rerun_fixtures, rerun_segments
    )

    def fixture_key(item: SanitaryFixture) -> tuple[object, ...]:
        return (
            item.floor_number,
            item.fixture_type,
            item.x_m,
            item.y_m,
        )

    def route_key(item: SanitarySegment) -> tuple[object, ...]:
        return (
            item.floor_number,
            item.start_floor_number,
            item.end_floor_number,
            item.system_class,
            tuple(item.points),
            item.diameter_mm,
        )

    assert {
        fixture_key(item): item.display_id for item in baseline.fixtures
    } == {fixture_key(item): item.display_id for item in rerun_fixtures}
    assert {
        route_key(item): item.display_id for item in baseline.segments
    } == {route_key(item): item.display_id for item in rerun_segments}


def test_route_model_hash_changes_when_engineering_content_changes() -> None:
    baseline = build_sanitary_route_model(
        _generator_input(bathrooms=1, include_kitchen=True)
    )
    baseline_fixture = baseline.fixtures[0]
    changed = replace(
        baseline,
        fixtures=[
            replace(
                baseline_fixture,
                drain_diameter_mm=baseline_fixture.drain_diameter_mm + 25,
            ),
            *baseline.fixtures[1:],
        ],
    )

    assert baseline.to_payload()["model_hash"] != changed.to_payload()["model_hash"]


def test_no_fixture_or_wet_room_source_fails_instead_of_placeholder() -> None:
    with pytest.raises(SanitaryRouteModelError):
        build_sanitary_route_model(_generator_input(bathrooms=0, include_kitchen=False))


def test_missing_calculator_fixture_value_fails_instead_of_using_renderer_default() -> None:
    input_data = _generator_input(bathrooms=1, include_kitchen=False)
    input_data.house_ledger["sanitary"]["fixtures"][0].pop("wsfu")

    with pytest.raises(SanitaryRouteModelError, match="wsfu must be numeric"):
        build_sanitary_route_model(input_data)


def test_route_model_consumes_frozen_custom_slope_without_recalculating_it() -> None:
    input_data = _generator_input(bathrooms=1, include_kitchen=False)
    sanitary = input_data.house_ledger["sanitary"]
    sanitary["fixtures"][0]["slope_label"] = "1:75"
    sanitary["route_constraints"]["soil_slope_label"] = "1:75"

    model = build_sanitary_route_model(input_data)

    first_fixture_id = sanitary["fixtures"][0]["fixture_id"]
    fixture_drain = next(
        segment
        for segment in model.segments
        if segment.fixture_id == first_fixture_id
        and segment.system_class in {"drain", "soil"}
    )
    assert fixture_drain.slope_label == "1:75"


def test_every_fixture_has_supply_drain_or_soil_and_vent_coverage() -> None:
    model = build_sanitary_route_model(_generator_input(bathrooms=1, include_kitchen=True))

    for fixture in model.fixtures:
        fixture_segments = [segment for segment in model.segments if segment.fixture_id == fixture.fixture_id]
        if fixture.supply_diameter_mm > 0:
            assert any(segment.system_class == "supply" for segment in fixture_segments), fixture.fixture_id
        assert any(segment.system_class in {"drain", "soil"} for segment in fixture_segments), fixture.fixture_id
        assert any(segment.system_class == "vent" for segment in fixture_segments), fixture.fixture_id

    assert any(node.node_type == "main_stack" for node in model.nodes)
    assert any(node.node_type == "vent_to_roof" for node in model.nodes)


def test_frozen_segment_order_preserves_unknown_rows_points_and_hash_sensitivity() -> None:
    order = ["VENT-07", "DRAIN-08", "SUPPLY-01"]
    rows = [
        {"id": f"db-{i}", "segment_type": key.split("-")[0].lower(), "diameter_mm": 50,
         "properties": {"segment_id": key, "points": [
             {"x_m": 4, "y_m": 2}, {"x_m": 1, "y_m": 2, "z_m": 1.8},
         ]}}
        for i, key in enumerate([*order, "VENT-09", "VENT-04"])
    ]
    frozen = deepcopy(rows)

    def ledger(segments, schedule):
        return build_house_source_ledger(
            project_id="p", project_name="test", project_code="T", design_run_id="r",
            spec_version=1, rooms=[], boq_items=[], spec_json={},
            calc_results={"sanitary": {"route_measurements": {
                "rows": [{"segment_id": key} for key in schedule],
            }}},
            geom_data={"plumbing_segments": segments}, source_timestamp="2026-12-17T00:00:00+00:00",
        )

    baseline = ledger(rows, order)
    assert ledger(rows[2:] + rows[:2], order) == baseline
    assert rows == frozen
    routes = baseline["sanitary"]["pipe_routes"]
    assert [r["route_id"] for r in routes] == [*order, "VENT-04", "VENT-09"]
    assert routes[0]["points"] == frozen[0]["properties"]["points"]
    assert [r["route_id"] for r in ledger(rows, [])["sanitary"]["pipe_routes"]] == [
        row["properties"]["segment_id"] for row in rows
    ]
    altered = deepcopy(rows)
    altered[1]["properties"]["points"][0]["x_m"] += 0.001
    assert ledger(altered, order)["ledger_hash"] != baseline["ledger_hash"]


def test_frozen_fixture_schedule_survives_database_row_reordering() -> None:
    """A new query plan can return the same placement batches in a different order."""
    schedule = [{"fixture_id": f"FX-{n:02}", "type": "lavatory"} for n in range(13)]
    placements = [
        {"id": f"p-{12-n}", "properties": {"fixture_id": row["fixture_id"]}, "x_m": n, "y_m": 4}
        for n, row in enumerate(schedule)
    ]

    def ledger(rows: list[dict[str, Any]]) -> dict[str, Any]:
        return build_house_source_ledger(
            project_id="p", project_name="test", project_code="T", design_run_id="r",
            spec_version=1, rooms=[], boq_items=[], spec_json={},
            calc_results={"sanitary": {"fixtures": schedule}},
            geom_data={"plumbing_fixture_placements": rows},
            source_timestamp="2026-12-16T00:00:00+00:00",
        )

    baseline = ledger(placements)
    shuffled = placements[5:9] + placements[:5] + placements[9:]
    original = deepcopy(shuffled)
    assert ledger(shuffled) == baseline
    assert shuffled == original
    assert [x["fixture_id"] for x in baseline["sanitary"]["fixtures"]] == [x["fixture_id"] for x in schedule]
    altered = deepcopy(placements)
    altered[5]["x_m"] += 0.01
    assert ledger(altered)["ledger_hash"] != baseline["ledger_hash"]
