"""Necessary parking portal consistency and metadata-ID independent entry intent."""
from __future__ import annotations

from dataclasses import asdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import ezdxf
import pytest

from tests.helpers.report_architectural_cad import recorded_architecture_composition, render_architectural_probe
from tests.helpers.report_parking_access import entry_identity_readback, parking_access_readback
from tests.helpers.report_rcp_cad import data


@pytest.fixture
def floor():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return next(row for row in recorded_architecture_composition(json.loads(raw)).floors if row.floor_number == 1)


def actual(floor, tmp_path):
    render_architectural_probe(floor, tmp_path)
    (tmp_path / "floor-source.json").write_text(json.dumps(asdict(floor), sort_keys=True, default=str), encoding="utf-8")
    return ezdxf.readfile(tmp_path / "partial-architecture-floor-1.dxf")


@pytest.mark.parametrize("audit", ["necessary_vehicle_width", "source_geometry"])
def test_actual_parking_depicted_vehicle_and_portals(floor, tmp_path: Path, audit: str):
    document = actual(floor, tmp_path)
    record = parking_access_readback(document, floor)
    (tmp_path / "parking-readback.json").write_text(json.dumps({"audit": audit, **record}, indent=2), encoding="utf-8")
    if audit == "necessary_vehicle_width":
        # This immutable recorded source predates the new source aperture rule.
        # Preserve its failure, rather than inventing a CAD-only vehicle opening.
        assert [(row["body_min_caliper_mm"], row["nominal_bottleneck_upper_bound_mm"],
                 row["necessary_depicted_vehicle_width"]) for row in record["vehicles"]] == [(1700., 900., False)]
        assert record["vehicle_portal_source_ink"] == []


@pytest.mark.parametrize("corruption", ["missing_car", "wrong_aperture", "car_outside"])
def test_parking_reader_detects_altered_actual_geometry(floor, tmp_path: Path, corruption: str):
    document = actual(floor, tmp_path)
    record = parking_access_readback(document, floor)
    if corruption == "wrong_aperture":
        symbol = document.entitydb[record["door_source_ink"][0]["symbol_handle"]]
        symbol.block().query("ARC").first.dxf.radius += 50
    else:
        car = document.entitydb[record["vehicles"][0]["body_handle"]]
        assert data(car)["quantity_source"] == "false"
        if corruption == "missing_car":
            document.modelspace().delete_entity(car)
        else:
            car.translate(100000, 0, 0)
    with pytest.raises(AssertionError, match="R16-PARKING_"):
        parking_access_readback(document, floor)


def test_actual_open_front_input_is_not_treated_as_closed_parking(floor, tmp_path: Path):
    variant = deepcopy(floor)
    parking = next(row for row in variant.rooms if row["room_type"] == "parking")
    hosts = {str(row["host_wall_segment_id"]) for row in variant.openings}
    candidates = [row for row in variant.wall_segments if str(row["room_id"]) == str(parking["id"])
                  and row["is_exterior"] and str(row["id"]) not in hosts]
    assert candidates
    wall = min(candidates, key=lambda row: (min(row["start_y_mm"], row["end_y_mm"]), row["segment_order"]))
    variant.wall_segments.remove(wall)
    document = actual(variant, tmp_path)
    record = parking_access_readback(document, variant)
    assert all(row["necessary_depicted_vehicle_width"] for row in record["vehicles"])
    assert any(row["room_id"] == str(parking["id"]) for row in record["open_boundary_upper_bounds"])
    (tmp_path / "open-front-input-readback.json").write_text(json.dumps({
        "scope": "EXPLICIT_UNIT_SOURCE_WALL_REMOVAL_NOT_PRODUCT_REPAIR_OR_VEHICLE_APPROVAL",
        "removed_source_wall": wall, "readback": record}, indent=2, default=str), encoding="utf-8")


@pytest.mark.parametrize("mode", ["uuid_relabel", "source_order"])
def test_actual_entry_is_not_selected_by_metadata_identity(floor, tmp_path: Path, mode: str):
    record = entry_identity_readback(floor, mode)
    (tmp_path / "entry-identity-readback.json").write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
    assert record["entry_semantics_retained"], f"GOAL-DETERMINISM/R16-A201-3: UUID-only input changes actual entrance: {record}"
    if mode == "source_order":
        assert record["all_opening_semantics_retained"], "Input order changes actual opening semantics"


def test_explicit_frontage_open_bay_is_source_sized_and_does_not_replace_locked_input(floor):
    from app.services.calculators.layout_engine import RoomLayout
    from app.services.calculators.opening_layout import derive_preliminary_openings
    import uuid

    rooms = [RoomLayout(room_id=uuid.UUID(str(row["id"])), name=row["name"], room_type=row["room_type"],
        x=row["x"], y=row["y"], width=row["width_m"], length=row["length_m"], area_m2=row["area_m2"],
        floor_id=floor.floor_id) for row in floor.rooms]
    parking, = [room for room in rooms if room.room_type == "parking"]
    original = deepcopy(rooms)
    opening, = [row for row in derive_preliminary_openings(rooms, vehicle_front_y_m=parking.y)
                if row.opening_subtype == "vehicle_open_front"]
    assert (opening.room_id, opening.wall_order, opening.width_m, opening.height_m, opening.opening_type,
            opening.swing_side, opening.swing_direction, opening.assembly_profile) == (
        parking.room_id, 1, parking.width-.2, 2.1, "opening", None, None, None)
    with pytest.raises(ValueError, match="does not contact actual source frontage"):
        derive_preliminary_openings(rooms, vehicle_front_y_m=parking.y+1.)
    preserved = derive_preliminary_openings(rooms, vehicle_front_y_m=parking.y+1.,
        noneditable_room_ids=frozenset({parking.room_id}))
    assert not any(row.room_id == parking.room_id for row in preserved), "Locked source got an invented opening"
    assert rooms == original
