"""Actual captured API source; no replacement solver/DB/rendering logic."""
from copy import deepcopy
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import uuid
from zipfile import ZipFile

import pytest
from shapely.geometry import LineString, Polygon, box


def source():
    raw = (Path(__file__).parents[1]/"fixtures/phase28i_stair_hosted_access_source_20261024.zip").read_bytes()
    assert sha256(raw).hexdigest() == "68c251cc3fbeaa2d07c255dc1f7a7218ff9286425c32985ec6b2a4090c230316"
    with ZipFile(io.BytesIO(raw)) as archive:
        result = json.loads(archive.read("source.json"))
    assert result["scope"] == "ACTUAL_API_STAIR_HOSTED_ACCESS_INPUT_NOT_PRODUCT_OUTPUT"
    return result


def derive(floor, shafts):
    from app.services.calculators.stair_access import derive_stair_access_openings

    return derive_stair_access_openings(floor_id=floor["floor_id"], floor_number=floor["floor_number"],
        level_z_mm=floor["level_z_mm"], rooms=floor["rooms"], walls=floor["wall_segments"], shafts=shafts)


@pytest.mark.parametrize("floor_index", [0, 1])
def test_actual_public_landing_gets_source_hosted_full_height_passage(floor_index):
    payload = source()
    before = deepcopy(payload)
    floor = payload["floors"][floor_index]
    passages, reserved = derive(floor, payload["shafts"])
    assert len(passages) == 1
    passage = passages[0]
    wall = next(row for row in floor["wall_segments"] if str(row["id"]) == passage.host_wall_id)
    assert passage.height_mm == wall["height_mm"] == 2800
    assert passage.width_mm == 1000 and passage.position_along_wall_mm >= 0
    line = LineString([(wall["start_x_mm"], wall["start_y_mm"]), (wall["end_x_mm"], wall["end_y_mm"])])
    start = line.interpolate(passage.position_along_wall_mm)
    end = line.interpolate(passage.position_along_wall_mm+passage.width_mm)
    aperture = LineString([start, end])
    shaft = payload["shafts"][0]
    geometry = shaft["properties"]["stair_geometry"]
    landing = next(row for row in geometry["landings"] if row["role"] == "floor_access" and row["level_mm"] == floor["level_z_mm"])
    assert aperture.intersection(Polygon([point[:2] for point in landing["vertices_mm"]]).boundary).length == pytest.approx(1000, abs=.01)
    metadata = passage.properties["stair_access"]
    assert (metadata["stair_shaft_id"], metadata["landing_id"], metadata["served_floor_id"], metadata["stair_geometry_sha256"]) == (
        str(shaft["id"]), landing["id"], str(floor["floor_id"]), geometry["geometry_sha256"])
    assert any(low <= passage.position_along_wall_mm and passage.position_along_wall_mm+1000 <= high
        for low, high in reserved[passage.host_wall_id])
    assert payload == before
    shuffled = deepcopy(floor)
    shuffled["rooms"].reverse()
    shuffled["wall_segments"].reverse()
    assert derive(shuffled, list(reversed(payload["shafts"]))) == (passages, reserved)


def test_structural_host_is_not_silently_cut():
    payload = source()
    floor = payload["floors"][0]
    passages, _reserved = derive(floor, payload["shafts"])
    wall = next(row for row in floor["wall_segments"] if str(row["id"]) == passages[0].host_wall_id)
    wall["is_structural"] = True
    with pytest.raises(ValueError, match="STRUCTURAL|structural"):
        derive(floor, payload["shafts"])


def test_invalid_stair_hash_cannot_create_a_passage():
    payload = source()
    payload["shafts"][0]["properties"]["stair_geometry"]["geometry_sha256"] = "0"*64
    with pytest.raises(ValueError, match="checksum"):
        derive(payload["floors"][0], payload["shafts"])


def test_no_public_contact_does_not_fabricate_a_room_or_opening():
    payload = source()
    for room in payload["floors"][0]["rooms"]:
        room["room_type"] = room["type"] = "bedroom"
    with pytest.raises(ValueError, match="public|PUBLIC"):
        derive(payload["floors"][0], payload["shafts"])


@pytest.mark.parametrize("source_gap", [False, True])
def test_stair_landing_contact_distinguishes_float_conversion_from_actual_gap(source_gap):
    payload = source()
    floor = payload["floors"][0]
    expected, = derive(floor, payload["shafts"])[0]
    wall = next(row for row in floor["wall_segments"] if str(row["id"]) == expected.host_wall_id)
    floor["wall_segments"] = [wall]
    axis = "x" if wall["start_x_mm"] == wall["end_x_mm"] else "y"
    first, second = f"start_{axis}_mm", f"end_{axis}_mm"
    assert wall[first] == wall[second]
    wall[first] = wall[second] = wall[first] + 0.1 if source_gap else math.nextafter(wall[first], -math.inf)
    before = deepcopy(payload)
    if source_gap:
        with pytest.raises(ValueError, match="no public wall"):
            derive(floor, payload["shafts"])
    else:
        passages, reserve = derive(floor, payload["shafts"])
        assert passages == [expected]
        assert any(high - low >= expected.width_mm for low, high in reserve[expected.host_wall_id])
    assert payload == before


def test_exterior_openings_respect_actual_stair_reservations_without_losing_entry():
    from app.services.calculators.layout_engine import RoomLayout
    from app.services.calculators.opening_layout import derive_preliminary_openings

    payload = source()
    floor = payload["floors"][0]
    _passages, reserved = derive(floor, payload["shafts"])
    layouts = []
    for room in floor["rooms"]:
        polygon = Polygon(room["boundary_vertices"])
        left, bottom, right, top = polygon.bounds
        layouts.append(RoomLayout(uuid.UUID(room["id"]), room["name"], left/1000, bottom/1000,
            (right-left)/1000, (top-bottom)/1000, polygon.area/1e6, room["room_type"], uuid.UUID(floor["floor_id"])))
    walls = {str(row["id"]): row for row in floor["wall_segments"]}
    spans = {(uuid.UUID(walls[key]["room_id"]), walls[key]["segment_order"]):
        [(low/1000, high/1000) for low, high in intervals] for key, intervals in reserved.items()}
    before = deepcopy((layouts, spans))
    openings = derive_preliminary_openings(layouts, reserved_wall_spans=spans)
    assert (layouts, spans) == before
    entry = [row for row in openings if row.opening_type == "door" and row.connects_to_room_id is None]
    assert len(entry) == 1 and entry[0].width_m >= .7
    geometry = payload["shafts"][0]["properties"]["stair_geometry"]["reservation_mm"]
    envelope = box(geometry["x"], geometry["y"], geometry["x"]+geometry["width"], geometry["y"]+geometry["length"])
    for opening in openings:
        if opening.opening_type == "door" and opening.connects_to_room_id is not None:
            continue
        wall = next(row for row in walls.values() if row["room_id"] == str(opening.room_id)
            and row["segment_order"] == opening.wall_order)
        host = LineString([(wall["start_x_mm"], wall["start_y_mm"]), (wall["end_x_mm"], wall["end_y_mm"])])
        segment = LineString([host.interpolate(opening.position_along_wall_m*1000),
            host.interpolate((opening.position_along_wall_m+opening.width_m)*1000)])
        assert segment.intersection(envelope).length <= .01, "EXTERIOR_OPENING_FACES_STAIR_SHAFT"
