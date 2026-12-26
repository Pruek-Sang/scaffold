"""Real isolated DB no-site sketch, not a mocked engineering or export adapter."""
from copy import deepcopy
import json
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models.bim_core import Assumption, Floor, Room, ProjectSpec
import uuid
from app.models.geometry_runtime import Opening, RoomBoundaryVertex, SiteBoundaryVertex, StairShaft, WallSegment
from app.services.brief_materialization import materialize_brief_to_rooms
from tests.services.test_brief_materialization import (
    test_project as test_project, test_spec_2floor as test_spec_2floor,
    test_spec_1floor as test_spec_1floor,
)

pytestmark = pytest.mark.asyncio


async def test_no_site_materializes_real_passages_without_inventing_land(test_session, test_project, test_spec_2floor):
    spec = deepcopy(test_spec_2floor.spec_json)
    spec.pop("site")
    spec["program"]["parking_count"] = {"value": 1, "source": "user", "confidence": 1.0}
    test_spec_2floor.spec_json = spec
    await test_session.flush()
    before = deepcopy(spec)

    async def source():
        result = {}
        for name, model, fields in (
            ("rooms", Room, ("room_code", "width_m", "length_m", "area_sqm")),
            ("vertices", RoomBoundaryVertex, ("room_id", "vertex_order", "x_m", "y_m")),
            ("stairs", StairShaft, ("shaft_label", "x_m", "y_m", "width_m", "length_m", "properties")),
        ):
            rows = (await test_session.execute(select(model).where(model.project_id == test_project.id)
                .execution_options(populate_existing=True))).scalars().all()
            result[name] = sorted(json.dumps({key: getattr(row, key) for key in fields}, sort_keys=True, default=str) for row in rows)
        return result

    await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
    await test_session.flush()
    captured = await source()
    assert test_spec_2floor.spec_json == before and "site" not in test_spec_2floor.spec_json
    assert list((await test_session.execute(select(SiteBoundaryVertex).where(
        SiteBoundaryVertex.project_id == test_project.id))).scalars()) == []
    rooms = (await test_session.execute(select(Room).where(Room.project_id == test_project.id))).scalars().all()
    expected = {"living_room": (4., 5.), "kitchen": (3., 3.), "dining_room": (3., 4.),
        "utility": (2., 2.), "bedroom": (4., 4.), "bathroom": (2., 2.5),
        "parking": (3., 5.5), "hallway": (1.5, 4.)}
    assert len(rooms) == 11
    assert all((float(row.width_m), float(row.length_m)) == expected[row.room_type] for row in rooms)
    stairs, = (await test_session.execute(select(StairShaft).where(StairShaft.project_id == test_project.id))).scalars().all()
    passages = (await test_session.execute(select(Opening).where(Opening.project_id == test_project.id,
        Opening.opening_subtype == "stair_passage"))).scalars().all()
    assert len(passages) == 2 and len({row.floor_id for row in passages}) == 2
    for row in passages:
        metadata = row.properties["stair_access"]
        assert metadata["stair_shaft_id"] == str(stairs.id)
        assert metadata["stair_geometry_sha256"] == stairs.properties["stair_geometry"]["geometry_sha256"]
        assert row.width_m == 1 and row.height_m == Decimal("2.8") and row.sill_height_m == 0
    disclosure, = (await test_session.execute(select(Assumption).where(
        Assumption.project_spec_id == test_spec_2floor.id, Assumption.field_path == "program.sketch_layout"))).scalars().all()
    assert "sketch" in disclosure.assumption_text and "not" in disclosure.assumption_text and "site" in disclosure.assumption_text
    await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
    await test_session.flush()
    assert await source() == captured
    assert test_spec_2floor.spec_json == before


async def test_original_small_site_program_change_stays_explicitly_infeasible(test_session, test_project, test_spec_1floor):
    from app.services.brief_materialization import _derive_lot_dimensions
    from app.services.site_spec_fields import SiteInputError

    await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_1floor)
    await test_session.flush()
    rows = (await test_session.execute(select(Room).where(Room.project_id == test_project.id))).scalars().all()
    before = {row.id: (row.room_code, row.width_m, row.length_m, row.area_sqm) for row in rows}
    test_spec_1floor.spec_json["program"]["bedroom_count"]["value"] = 4
    test_spec_1floor.spec_json["program"]["bathroom_count"]["value"] = 2
    test_spec_1floor.spec_json["site"]["car_count"]["value"] = 2
    spec = deepcopy(test_spec_1floor.spec_json)
    with pytest.raises(SiteInputError, match="Source room/stair layout cannot be proven") as caught:
        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_1floor)
    assert caught.value.detail["field_path"] == "site.layout"
    values = caught.value.detail["values"]
    lot_width, lot_depth, status = _derive_lot_dimensions(spec)
    assert status == "assumed_from_area" and spec["site"]["area_sqw"]["value"] == 50
    assert (values["lot_width_m"], values["lot_depth_m"]) == (lot_width, lot_depth)
    parking, = [row for row in values["room_program"] if row["code"] == "PARK-01"]
    assert (parking["width_m"], parking["length_m"], parking["dimension_source"]) == (6., 5.5, "calculated_from_brief")
    assert "all finite preliminary profiles infeasible" in values["reason"]
    actual = (await test_session.execute(select(Room).where(Room.project_id == test_project.id)
        .execution_options(populate_existing=True))).scalars().all()
    assert {row.id: (row.room_code, row.width_m, row.length_m, row.area_sqm) for row in actual} == before
    assert test_spec_1floor.spec_json == spec


@pytest.mark.parametrize("protected_kind", ["room", "vertex", "wall", "opening", "stair"])
@pytest.mark.parametrize("compact", [False, True, None], ids=["original", "compact", "no-site"])
async def test_confirmed_room_same_spec_preserves_exact_source_pose(test_session, test_project, test_spec_2floor, tmp_path,
        protected_kind, compact):
    if compact is None:
        test_spec_2floor.spec_json.pop("site")
        test_spec_2floor.spec_json["program"]["parking_count"] = {"value": 1, "source": "user"}
    elif compact:
        test_spec_2floor.spec_json["site"].update({
            "area_sqw": {"value": 50, "source": "user"},
            "plot_width_m": {"value": 10, "source": "user"},
            "plot_depth_m": {"value": 20, "source": "user"},
            "side_setback_m": {"value": 2, "source": "user"},
        })
    await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
    await test_session.flush()
    room = (await test_session.execute(select(Room).where(Room.project_id == test_project.id,
        Room.room_type == "living_room"))).scalar_one()
    if protected_kind == "room":
        room.status = "confirmed"
    else:
        model = {"vertex": RoomBoundaryVertex, "wall": WallSegment, "opening": Opening, "stair": StairShaft}[protected_kind]
        query = select(model).where(model.project_id == test_project.id) if model is StairShaft else select(model).where(model.room_id == room.id)
        (await test_session.execute(query.order_by(model.id).limit(1))).scalar_one().status = "confirmed"
    await test_session.flush()
    async def protected_source():
        snapshots = {}
        for name, model, fields in (
            ("room", Room, ("name", "room_type", "width_m", "length_m", "area_sqm", "status")),
            ("vertices", RoomBoundaryVertex, ("vertex_order", "x_m", "y_m", "source_spec_id")),
            ("walls", WallSegment, ("id", "segment_order", "start_x_m", "start_y_m", "end_x_m", "end_y_m", "height_m", "thickness_m")),
            ("openings", Opening, ("wall_segment_id", "width_m", "height_m", "position_along_wall_m", "properties")),
        ):
            query = select(model).where(model.id == room.id) if model is Room else select(model).where(model.room_id == room.id)
            rows = (await test_session.execute(query.execution_options(populate_existing=True))).scalars().all()
            snapshots[name] = sorted(json.dumps({key: getattr(row, key) for key in fields}, sort_keys=True, default=str) for row in rows)
        stair = (await test_session.execute(select(StairShaft).where(StairShaft.project_id == test_project.id)
            .execution_options(populate_existing=True))).scalar_one()
        snapshots["stair"] = deepcopy(stair.properties["stair_geometry"])
        return snapshots
    before = await protected_source()
    profile = (await test_session.execute(select(Assumption).where(Assumption.project_spec_id == test_spec_2floor.id,
        Assumption.field_path == ("program.sketch_layout" if compact is None else "program.room_profile")))).scalar_one()
    (tmp_path/"protected-source-before.json").write_text(json.dumps({"source": before,
        "profile": profile.assumption_text}, indent=2, default=str), encoding="utf-8")
    result = await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
    await test_session.flush()
    assert result.rooms_preserved == (0 if protected_kind == "stair" else 1)
    after = await protected_source()
    if protected_kind == "stair":
        assert after["stair"] == before["stair"]
        assert after["room"] == before["room"]
    else:
        assert after == before


@pytest.mark.parametrize("conflict", ["dimension", "polygon", "destination"])
async def test_protected_source_conflicts_reject_without_replacing_owned_rows(test_session, test_project, test_spec_2floor, conflict):
    await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
    await test_session.flush()
    room = (await test_session.execute(select(Room).where(Room.project_id == test_project.id,
        Room.room_type == "living_room"))).scalar_one()
    room.status = "confirmed"
    if conflict == "dimension":
        test_spec_2floor.spec_json["program"]["room_dimensions"] = {room.room_code: {"width_m": 5., "length_m": 5.}}
    elif conflict == "polygon":
        vertex = (await test_session.execute(select(RoomBoundaryVertex).where(RoomBoundaryVertex.room_id == room.id)
            .order_by(RoomBoundaryVertex.vertex_order).limit(1))).scalar_one()
        vertex.x_m += Decimal("0.1")
    else:
        # A real forest edge can be hosted by either adjacent Room. Select an
        # actual ground-floor host rather than assume Living owns that door.
        opening = (await test_session.execute(select(Opening).join(Floor, Floor.id == Opening.floor_id).where(
            Opening.project_id == test_project.id, Floor.floor_number == 1,
            Opening.opening_type == "door", Opening.connects_to_room_id.is_not(None))
            .order_by(Opening.id).limit(1))).scalar_one()
        room = await test_session.get(Room, opening.room_id)
        assert room is not None
        room.status = "confirmed"
        other_floor_room = (await test_session.execute(select(Room).where(Room.project_id == test_project.id,
            Room.room_type == "bedroom").limit(1))).scalar_one()
        opening.connects_to_room_id = other_floor_room.id
    await test_session.flush()
    before = (room.width_m, room.length_m, room.area_sqm, room.source_spec_id)
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_RECONFIRMATION:.*protected"):
        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
    await test_session.refresh(room)
    assert (room.width_m, room.length_m, room.area_sqm, room.source_spec_id) == before
    assert room.status == "confirmed"


async def test_one_floor_protected_room_replay_uses_same_constraints(test_session, test_project, test_spec_1floor):
    await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_1floor)
    await test_session.flush()
    room = (await test_session.execute(select(Room).where(Room.project_id == test_project.id,
        Room.room_type == "living_room"))).scalar_one()
    room.status = "confirmed"
    vertices = (await test_session.execute(select(RoomBoundaryVertex).where(RoomBoundaryVertex.room_id == room.id)
        .order_by(RoomBoundaryVertex.vertex_order))).scalars().all()
    before = [(v.id, v.x_m, v.y_m) for v in vertices]
    result = await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_1floor)
    await test_session.flush()
    vertices = (await test_session.execute(select(RoomBoundaryVertex).where(RoomBoundaryVertex.room_id == room.id)
        .order_by(RoomBoundaryVertex.vertex_order).execution_options(populate_existing=True))).scalars().all()
    assert result.rooms_preserved == 1 and [(v.id, v.x_m, v.y_m) for v in vertices] == before


async def test_protected_stair_rebase_updates_spec_lineage_not_geometry(test_session, test_project, test_spec_2floor):
    await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
    await test_session.flush()
    stair = (await test_session.execute(select(StairShaft).where(StairShaft.project_id == test_project.id))).scalar_one()
    stair.status = "confirmed"
    before = deepcopy(stair.properties["stair_geometry"])
    pose = stair.x_m, stair.y_m, stair.width_m, stair.length_m
    rule = stair.properties["input_provenance"]["placement_rule"]
    assert rule == "SCAFFOLD-ENCLOSED-STOREYS/1"
    next_spec = ProjectSpec(id=uuid.uuid4(), project_id=test_project.id, version=2, status="draft", lod_level=100,
        source_type="brief_mode", created_by=test_project.owner_id, is_latest=True,
        spec_json=deepcopy(test_spec_2floor.spec_json))
    test_session.add(next_spec)
    await test_session.flush()
    await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=next_spec)
    await test_session.flush()
    await test_session.refresh(stair)
    assert stair.source_spec_id == next_spec.id
    assert stair.properties["input_provenance"]["source_spec_id"] == str(next_spec.id)
    assert stair.properties["stair_geometry"] == before
    assert (stair.x_m, stair.y_m, stair.width_m, stair.length_m) == pose
    assert stair.properties["input_provenance"]["placement_rule"] == rule
    assert stair.status == "confirmed"
