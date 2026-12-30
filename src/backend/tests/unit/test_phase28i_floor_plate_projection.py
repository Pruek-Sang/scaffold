"""Full floor topology must survive projections;pose variants are not live designs."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json

import pytest
from shapely import union_all
from shapely.affinity import scale
from shapely.geometry import LineString, Point, Polygon, box

from app.services.generators.architectural_plan_geometry import (
    elevation_facades, elevation_storey_projection, elevation_wall_heights,
    section_slab_projection,
)
from tests.unit.test_phase28i_floor_plate_source import (
    actual, actual_architecture_composition, independent_region, move_room, supplied,
)


def source_case(kind):
    source = actual()
    number = 1
    probe = None
    if kind == "disconnected":
        parking, = [room for room in source["rooms"] if room["name"] == "Parking"]
        move_room(source, parking["id"], 30, 0)
        vertices = [row for row in source["boundaries"] if row["room_id"] == parking["id"]]
        probe = Polygon([(v["x_m"], v["y_m"]) for v in vertices]).centroid
    elif kind == "hole":
        shaft, = source["ancillary_geometry"]["stair_shafts"]
        void = Polygon([(v[0]/1000, v[1]/1000) for v in shaft["properties"]["stair_geometry"]["upper_void_vertices_mm"]])
        number = shaft["top_floor_number"]
        owner, = [floor for floor in source["floors"] if floor["floor_number"] == number]
        bedrooms = [room for room in source["rooms"] if room["floor_id"] == owner["id"] and room["room_type"] == "bedroom"][:2]
        assert len(bedrooms) == 2
        for index, room in enumerate(bedrooms):
            vertices = [row for row in source["boundaries"] if row["room_id"] == room["id"]]
            x, y = min(v["x_m"] for v in vertices), min(v["y_m"] for v in vertices)
            move_room(source, room["id"], void.centroid.x-room["width_m"]/2-x,
                void.centroid.y-room["length_m"]+index*room["length_m"]-y)
        probe = void.centroid
    supplied(source)
    composition = actual_architecture_composition(source)
    floor, = [floor for floor in composition.floors if floor.floor_number == number]
    original, = [row for row in source["floors"] if row["floor_number"] == number]
    region = independent_region(source, original)
    if kind == "disconnected":
        assert region.geom_type == "MultiPolygon"
    elif kind == "hole":
        parts = [region] if isinstance(region, Polygon) else list(region.geoms)
        assert sum(len(part.interiors) for part in parts) >= 1
    if probe is None:
        probe = region.representative_point()
    return source, composition, floor, scale(region, xfact=1000, yfact=1000, origin=(0, 0)), (probe.x*1000, probe.y*1000)


@pytest.mark.parametrize("kind", ["normal", "disconnected", "hole"])
@pytest.mark.parametrize("axis", [0, 1])
def test_section_cut_preserves_actual_floor_voids_components_and_physical_levels(kind, axis):
    source, composition, floor, region, probe = source_case(kind)
    before = deepcopy(floor.floor_plate_source)
    lo_x, lo_y, hi_x, hi_y = region.bounds
    start, end = (((lo_x-100, probe[1]), (hi_x+100, probe[1])) if axis == 0
                  else ((probe[0], lo_y-100), (probe[0], hi_y+100)))
    cut = LineString([start, end])
    intersection = region.intersection(cut)
    lines = [intersection] if intersection.geom_type == "LineString" else list(intersection.geoms)
    expected = []
    for line in lines:
        if line.geom_type != "LineString" or line.length <= .01:
            continue
        distances = [cut.project(Point(point)) for point in line.coords]
        expected.append((min(distances), floor.level_z_mm-floor.slab_thickness_mm, max(distances), floor.level_z_mm))
    actual_spans, gaps = section_slab_projection(floor, start, end)
    assert not gaps, f"FLOOR_PLATE_SECTION_FALSE_SOURCE_GAP: {kind}/{axis}: {gaps}"
    assert len(actual_spans) == len(expected)
    for actual_span, expected_span in zip(sorted(actual_spans), sorted(expected), strict=True):
        assert actual_span == pytest.approx(expected_span, abs=1e-6)
    assert floor.floor_plate_source == before


@pytest.mark.parametrize("kind", ["normal", "disconnected", "hole"])
@pytest.mark.parametrize("direction", ["NORTH", "SOUTH", "EAST", "WEST"])
def test_elevation_preserves_actual_projected_floor_component_intervals(kind, direction):
    source, composition, floor, region, probe = source_case(kind)
    facade, = [face for face in elevation_facades(composition.floors) if face.direction == direction]
    heights = elevation_wall_heights(composition.floors)
    slabs, gaps = elevation_storey_projection(facade, heights)
    assert not any(gap.startswith(("FLOOR_SLAB_SOURCE_MISSING", "FLOOR_SLAB_OUTLINE_MISSING")) for gap in gaps), (
        f"FLOOR_PLATE_ELEVATION_FALSE_SOURCE_GAP: {kind}/{direction}: {gaps}")
    parts = [region] if isinstance(region, Polygon) else list(region.geoms)
    intervals = union_all([box(min(facade.project(point) for point in part.exterior.coords), 0,
                              max(facade.project(point) for point in part.exterior.coords), 1) for part in parts])
    merged = [intervals] if isinstance(intervals, Polygon) else list(intervals.geoms)
    expected = sorted((part.bounds[0], floor.level_z_mm-floor.slab_thickness_mm,
                       part.bounds[2], floor.level_z_mm) for part in merged)
    actual_bounds = sorted(slab.bounds for slab in slabs if slab.floor_id == str(floor.floor_id))
    assert len(actual_bounds) == len(expected), "Floor projection may not bridge disconnected visible spans"
    for actual_bounds_row, expected_row in zip(actual_bounds, expected, strict=True):
        assert actual_bounds_row == pytest.approx(expected_row, abs=1e-6)


@pytest.mark.parametrize("kind", ["normal", "disconnected", "hole"])
def test_actual_elevation_renderer_saved_dxf_matches_independent_floor_reader(kind, tmp_path):
    import ezdxf
    from app.services.generators.cad_truth_gate import (
        _read_wall_head_source,
        _verify_elevation_storeys,
        _xdata_mapping,
        _xdata_markers,
    )
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.dxf_section_elevation_views import draw_elevation_views

    source, composition, floor, region, probe = source_case(kind)
    before = deepcopy(composition)
    document = CompositeAssembler().doc
    views = draw_elevation_views(document.modelspace(), composition.floors, None,
        offset_x=1000, offset_y=2000, audit_tag="actual-floor-projection-control",
        stair_shafts=composition.stair_shafts)
    assert len(views) == 4
    path = tmp_path / f"actual-{kind}-floor-elevations.dxf"
    document.saveas(path)
    reopened = ezdxf.readfile(path)
    audit = reopened.audit()
    assert not audit.errors and not audit.fixes, "Actual renderer output must reopen without repairs"
    entities = list(reopened.modelspace())
    checks, errors = [], []
    floors = [asdict(floor) for floor in composition.floors]
    floors_by_id = {str(floor["floor_id"]): floor for floor in floors}
    wall_heads = {
        str(wall["id"]): _read_wall_head_source(floor, wall, floors_by_id, .05)
        for floor in floors
        for wall in floor["wall_segments"]
        if wall.get("is_exterior") and wall.get("wall_head_assembly") is not None
    }
    for facade in elevation_facades(composition.floors):
        ground, = [row for row in entities if "ELEVATION_GROUND" in _xdata_markers(row)
                   and _xdata_mapping(row).get("direction") == facade.direction]
        # The floor oracle receives the source wall inventory already selected
        # for this facade;it must independently derive the slab spans themselves.
        owners = {str(wall["id"]): (str(owner.floor_id), wall) for owner,wall in facade.walls}
        _verify_elevation_storeys(entities=entities, floors=floors, wall_heads=wall_heads,
            direction=facade.direction, axis=facade.axis, reverse=facade.reverse,
            view_min=facade.view_min_mm, view_max=facade.view_max_mm, ground=ground,
            expected_walls=owners, file_name=path.name, tolerance_mm=.05, checks=checks, errors=errors)
    assert len(checks) == 4
    assert errors == [], f"FLOOR_PLATE_SAVED_DXF_ORACLE_MISMATCH: {errors}"
    assert composition == before


@pytest.mark.parametrize("kind", ["normal", "disconnected", "hole"])
@pytest.mark.parametrize("axis", [0, 1])
def test_actual_section_saved_dxf_matches_independent_floor_interval_reader(kind, axis, tmp_path):
    import ezdxf
    from app.services.generators.base import DXFSectionLineInput
    from app.services.generators.cad_truth_gate import _verify_section_slab_projection
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.dxf_section_elevation_views import draw_section_views

    source, composition, floor, region, probe = source_case(kind)
    before = deepcopy(composition)
    lo_x, lo_y, hi_x, hi_y = region.bounds
    start, end = (((lo_x-100, probe[1]), (hi_x+100, probe[1])) if axis == 0
                  else ((probe[0], lo_y-100), (probe[0], hi_y+100)))
    cut = DXFSectionLineInput(section_id=f"FLOOR-CONTROL-{axis}",
        start_x_mm=start[0], start_y_mm=start[1], end_x_mm=end[0], end_y_mm=end[1], view_direction="NORTH")
    document = CompositeAssembler().doc
    views = draw_section_views(document.modelspace(), composition.floors, None, None, [cut],
        offset_x=1000, offset_y=2000, audit_tag="actual-floor-section-control",
        stair_shafts=composition.stair_shafts)
    assert len(views) == 1
    path = tmp_path / f"actual-{kind}-{axis}-floor-section.dxf"
    document.saveas(path)
    reopened = ezdxf.readfile(path)
    audit = reopened.audit()
    assert not audit.errors and not audit.fixes, "Actual section must reopen without repairs"
    checks, errors = [], []
    _verify_section_slab_projection(document=reopened, file_name=path.name,
        composition={"floors": [asdict(floor) for floor in composition.floors],
            "section_lines": [asdict(cut)], "stair_shafts": deepcopy(composition.stair_shafts)},
        tolerance_mm=.05, checks=checks, errors=errors)
    assert len(checks) == 2
    assert errors == [], f"FLOOR_PLATE_SAVED_SECTION_ORACLE_MISMATCH: {errors}"
    assert composition == before


@pytest.mark.parametrize("mutation,expected", [("units", "units"), ("owner", "owner"),
    ("area", "net area"), ("hash", "hash"), ("overlap", "overlapping components")])
def test_projection_rejects_corrupt_claimed_profile_even_with_recomputed_hash(mutation, expected):
    source, composition, floor, region, probe = source_case("normal")
    profile = floor.floor_plate_source
    if mutation == "units":
        profile["units"] = "mm"
    elif mutation == "owner":
        profile["floor_id"] = next(row["id"] for row in source["floors"] if row["id"] != str(floor.floor_id))
    elif mutation == "area":
        profile["net_area_m2"] += 1
    elif mutation == "overlap":
        profile["regions"].append(deepcopy(profile["regions"][0]))
    if mutation == "hash":
        profile["profile_sha256"] = "0"*64
    else:
        profile["profile_sha256"] = sha256(json.dumps({k:v for k,v in profile.items() if k!="profile_sha256"},
            sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    with pytest.raises(ValueError, match=f"FLOOR_PLATE_SOURCE.*{expected}"):
        section_slab_projection(floor, (region.bounds[0]-100, probe[1]), (region.bounds[2]+100, probe[1]))


def test_cut_outside_a_valid_floor_is_empty_not_a_source_gap_or_exception():
    source, composition, floor, region, probe = source_case("normal")
    x, y = region.bounds[2]+100, region.bounds[3]+100
    assert section_slab_projection(floor, (x, y), (x, y+100)) == ((), ())


def test_section_cannot_subtract_an_invented_extra_void_from_a_frozen_floor():
    source, composition, floor, region, probe = source_case("normal")
    point = region.representative_point()
    void = ((point.x-5, point.y-5), (point.x+5, point.y-5),
            (point.x+5, point.y+5), (point.x-5, point.y+5))
    with pytest.raises(ValueError, match="FLOOR_PLATE_SOURCE.*void differs"):
        section_slab_projection(floor, (region.bounds[0]-100, probe[1]), (region.bounds[2]+100, probe[1]),
            proposed_voids=(void,))


def test_old_floor_without_profile_keeps_its_missing_outline_gap():
    composition = actual_architecture_composition(actual())
    floor = composition.floors[0]
    assert floor.floor_plate_source is None and floor.footprint == []
    spans, gaps = section_slab_projection(floor, (-100, 100), (10000, 100))
    assert spans == ()
    assert gaps == (f"FLOOR_SLAB_OUTLINE_MISSING:L{floor.floor_number}",)
