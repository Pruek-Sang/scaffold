"""Real retained RCP source: pair validation and true curved-ink consumers."""

from copy import deepcopy
import math

import pytest
from ezdxf.math import Matrix44
from ezdxf.path import make_path
from shapely.geometry import LineString, Point, Polygon

from app.services.generators.base import DXFDeviceInput, DXFFloorInput
from app.services.generators.cad_rendered_drafting_gate import _polyline_segments
from app.services.generators.discipline_dxf_package import _obstacle_segments
from tests.helpers.report_rcp_cad import data, markers, rcp_control_convention, render_actual_rcp
from tests.helpers.report_sanitary_cad import retained_sanitary_input
from tests.helpers.report_rcp_export import verify_rcp_sheet_controls
from tests.helpers.cad_symbols import symbol_parts


@pytest.fixture
def actual_inputs():
    payload = retained_sanitary_input()["model"]["composition"]
    return ([DXFFloorInput.from_dict(row) for row in payload["floors"]],
            [DXFDeviceInput.from_dict(row) for row in payload["devices"]])


@pytest.mark.parametrize("alias", ["controlled_device_ids", "controls", "controlled_devices"])
@pytest.mark.parametrize("mutation", ["cross_room", "duplicate", "invalid_list"])
def test_actual_source_control_pairs_reject_invalid_relationships_before_drawing(actual_inputs, tmp_path, alias, mutation):
    floors, devices = actual_inputs
    floor = floors[0]
    switch = next(row for row in devices if row.device_type == "switch" and row.floor_number == floor.floor_number)
    targets = switch.properties.pop("controlled_device_ids")
    assert isinstance(targets, list) and targets
    if mutation == "cross_room":
        other = next(row for row in devices if row.device_type == "light" and row.floor_number == floor.floor_number
                     and row.room_id != switch.room_id)
        switch.properties[alias] = [str(other.id)]
        error = "RCP_CONTROL_ROOM_CONFLICT"
    elif mutation == "duplicate":
        switch.properties[alias] = [targets[0], targets[0]]
        error = "RCP_CONTROL_DUPLICATE_SOURCE"
    else:
        switch.properties[alias] = "not-a-source-id-list"
        error = "RCP_CONTROL_SOURCE_NEEDS_DATA"
    before = deepcopy((floor, devices))
    with pytest.raises(ValueError, match=error):
        render_actual_rcp(floor, devices, tmp_path)
    assert (floor, devices) == before, "Invalid source must not be silently repaired or retargeted"


@pytest.mark.parametrize("floor_number", [1, 2])
def test_actual_curved_controls_stay_inside_source_room_and_keep_every_value(actual_inputs, tmp_path, floor_number):
    floors, devices = actual_inputs
    floor = next(row for row in floors if row.floor_number == floor_number)
    before = deepcopy((floor, devices))
    document = render_actual_rcp(floor, devices, tmp_path)
    rows = rcp_control_convention(document, floor, devices)
    assert all(row["curved"] and row["dashed"] for row in rows)
    rooms = {str(room["id"]): Polygon(room["boundary_vertices"])
             for room in floor.rooms}
    for row in rows:
        entity = document.entitydb[row["entity_handle"]]
        points = [tuple(point)[:2] for point in make_path(entity).flattening(.01)]
        assert row["switch_room_id"] == row["light_room_id"]
        assert rooms[row["switch_room_id"]].buffer(1.).covers(LineString(points)), (
            f"RCP_CURVE_ESCAPES_SOURCE_ROOM:{row['switch_id']}:{row['light_id']}")
        assert data(entity)["room_id"] == row["switch_room_id"]
        assert data(entity)["control_relation"] == "symbolic_not_physical_cable"
        for symbol in symbol_parts(document.modelspace()):
            if (symbol.dxftype() != "CIRCLE" or not {"RCP_LIGHT", "RCP_SWITCH"}.intersection(markers(symbol))
                    or data(symbol)["device_id"] in {row["switch_id"], row["light_id"]}):
                continue
            assert LineString(points).distance(Point(symbol.dxf.center.x, symbol.dxf.center.y)) >= symbol.dxf.radius+25.-1e-6, (
                f"RCP_CURVE_CROSSES_UNPAIRED_SYMBOL:{row['switch_id']}:{data(symbol)['device_id']}")
    assert (floor, devices) == before


@pytest.mark.parametrize("consumer", ["placement", "reader"])
def test_real_control_curve_ink_is_not_replaced_by_its_chord(actual_inputs, tmp_path, consumer):
    floors, devices = actual_inputs
    document = render_actual_rcp(floors[0], devices, tmp_path)
    original = next(entity for entity in document.modelspace() if "RCP_CONTROL" in markers(entity))
    actual = rcp_control_convention(document, floors[0], devices)
    row = next(row for row in actual if row["entity_handle"] == original.dxf.handle)
    a, b = row["start_mm"], row["end_mm"]
    # A controlled corruption/encoding of one actual source relation, not a mock.
    curve = document.modelspace().add_lwpolyline([(a[0], a[1], .25), (b[0], b[1], 0.)],
        format="xyb", dxfattribs={"layer": original.dxf.layer})
    curve.set_xdata("SCAFFOLD", [(tag.code, tag.value) for tag in original.get_xdata("SCAFFOLD")])
    assert data(curve)["switch_id"] == row["switch_id"]
    reference = [tuple(point)[:2] for point in make_path(curve).flattening(.01)]
    segments = _obstacle_segments([curve]) if consumer == "placement" else _polyline_segments(curve)
    assert len(segments) > 1, f"CURVED_CONTROL_COLLAPSED_TO_CHORD:{consumer}"
    chord = math.dist(a, b)
    def departure(p):
        return abs((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))/chord
    assert max(departure(p) for segment in segments for p in segment) == pytest.approx(
        max(departure(p) for p in reference), abs=1.)


@pytest.mark.parametrize("alias", ["controlled_device_ids", "controls", "controlled_devices"])
def test_actual_valid_alias_keeps_exact_control_pairs_and_source(actual_inputs, tmp_path, alias):
    floors, devices = actual_inputs
    floor = floors[0]
    selected = [row for row in devices if row.device_type == "switch" and row.floor_number == floor.floor_number]
    expected = {(str(row.id), str(target)) for row in selected for target in row.properties["controlled_device_ids"]}
    targets = selected[0].properties.pop("controlled_device_ids")
    selected[0].properties[alias] = targets
    before = deepcopy((floor, devices))
    document = render_actual_rcp(floor, devices, tmp_path)
    actual = [(data(entity)["switch_id"], data(entity)["controlled_device_id"]) for entity in document.modelspace()
              if "RCP_CONTROL" in markers(entity)]
    assert len(actual) == len(set(actual)) and set(actual) == expected
    assert (floor, devices) == before


@pytest.mark.parametrize("rotation", [0., 90., 213.])
@pytest.mark.parametrize("corruption", ["straight", "continuous", "moved_anchor", "missing", "room_boundary"])
def test_serialized_sheet_reader_rejects_real_curve_corruptions(actual_inputs, tmp_path, rotation, corruption):
    floors, devices = actual_inputs
    floor = floors[0]
    document = render_actual_rcp(floor, devices, tmp_path)
    identity = f"E-1{floor.floor_number:02d}"
    # This component has no remote-floor controls; the sheet reader still
    # requires its declared paperspace namespace for continuation inventory.
    document.layouts.new(identity)
    for entity in document.modelspace():
        if entity.has_xdata("SCAFFOLD"):
            entity.set_xdata("SCAFFOLD", [*entity.get_xdata("SCAFFOLD"), (1000, f"cad_sheet_id={identity}")])
        entity.transform(Matrix44.z_rotate(-math.radians(rotation)))
        entity.translate(75000., -25000., 0.)
    path = tmp_path / "serialized-sheet.dxf"
    document.saveas(path)
    import ezdxf

    document = ezdxf.readfile(path)
    sheet = {"sheet_id": identity}
    baseline = verify_rcp_sheet_controls(document, sheet, floor, devices, rotation)
    assert baseline["remote_controls"] == []
    wanted = {(str(row.id), str(target)) for row in devices if row.device_type == "switch"
              and row.floor_number == floor.floor_number for target in row.properties["controlled_device_ids"]}
    assert {(row["switch_id"], row["light_id"]) for row in baseline["controls"]} == wanted
    entity = next(row for row in document.modelspace() if "RCP_CONTROL" in markers(row))
    if corruption == "straight":
        entity.set_points([(x, y, 0.) for x, y, _bulge in entity.get_points("xyb")], format="xyb")
        error = "RCP_EXPORT_STRAIGHT_CONTROL"
    elif corruption == "continuous":
        entity.dxf.linetype = "CONTINUOUS"
        error = "RCP_EXPORT_CONTINUOUS_CONTROL"
    elif corruption == "moved_anchor":
        entity.translate(25., 0., 0.)
        error = "RCP_EXPORT_CONTROL_ANCHOR"
    elif corruption == "missing":
        document.modelspace().delete_entity(entity)
        error = "RCP_EXPORT_CONTROL_INVENTORY"
    else:
        boundary = next(row for row in document.modelspace() if row.dxftype() == "LWPOLYLINE"
                        and "RCP_ROOM" in markers(row))
        boundary.translate(25., 0., 0.)
        error = "RCP_EXPORT_ROOM_COORDINATES"
    with pytest.raises(AssertionError, match=error):
        verify_rcp_sheet_controls(document, sheet, floor, devices, rotation)
