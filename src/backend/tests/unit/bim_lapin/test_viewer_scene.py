"""HTTP scope and source separation for the Canvas model."""
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.api.bim_lapin import _plan_response, _viewer_response, get_bim_scene
from app.services.calculators.eave_board import eave_board, follows_design
from app.services.calculators.entry_stair import entry_basis, entry_flight, read_basis


@pytest.mark.asyncio
async def test_viewer_refuses_foreign_project_before_loading_model(monkeypatch):
    from unittest.mock import AsyncMock, Mock

    from app.api import bim_lapin as api

    saved = Mock()
    monkeypatch.setattr(api, "_R2_ENABLED", True)
    monkeypatch.setattr(api.scene_store, "read_scene", saved)
    run = SimpleNamespace(id=UUID(int=1), project_id=UUID(int=2), status="pending")
    with pytest.raises(HTTPException) as err:
        await get_bim_scene(UUID(int=3), run, None)
    assert err.value.status_code == 404
    with pytest.raises(HTTPException) as err:
        await get_bim_scene(run.project_id, run, None)
    assert err.value.status_code == 409
    saved.assert_not_called()
    run.status, run.spec_id = "completed", UUID(int=4)
    db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(one=lambda: ("House", "A"))),
                         refresh=AsyncMock())
    with pytest.raises(HTTPException) as err:
        await get_bim_scene(UUID(int=3), run, db)
    assert err.value.status_code == 404
    saved.assert_not_called()
    db.execute.assert_not_awaited()
    saved.return_value = b'{"transport":"test"}'
    response = await get_bim_scene(run.project_id, run, db)
    assert response.headers["x-scene-source"] == "r2"
    assert response.headers["cache-control"] == "private, no-store"
    db.refresh.assert_not_awaited()
    saved.assert_called_once()
    # The 2D projection never loads or stores the full viewer payload.
    monkeypatch.setattr(api, "_build_scene_for_run", AsyncMock(side_effect=HTTPException(status_code=422)))
    with pytest.raises(HTTPException) as err:
        await get_bim_scene(run.project_id, run, db, view="plan")
    assert err.value.status_code == 422
    saved.assert_called_once()
    db.refresh.assert_awaited_once_with(run, attribute_names=["input_snapshot"])


@pytest.mark.asyncio
async def test_a_busy_database_asks_the_browser_to_try_again(monkeypatch):
    from asyncpg import exceptions as driver
    from fastapi import Depends
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.exc import OperationalError, TimeoutError as PoolTimeoutError
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from app.auth.dependencies import get_current_user
    from app.auth.jwt import create_access_token
    from app.core import database
    from app.core.config import settings
    from main import create_application

    app = create_application()

    async def busy():
        raise PoolTimeoutError("QueuePool limit of size 5 overflow 0 reached")

    app.add_api_route("/busy", busy)
    origin = settings.cors_origins_list[0]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/busy", headers={"Origin": origin if origin != "*" else "https://web.example.com"})
    assert (response.status_code, response.json()["detail"]["code"]) == (503, "server_busy")
    assert int(response.headers["retry-after"]) > 0 and "QueuePool" not in response.text
    # Without these a browser hides the answer and only reports a network error.
    assert response.headers["access-control-allow-origin"]
    assert "retry-after" in response.headers["access-control-expose-headers"].lower()

    # The same answer when the connection is lost while the signed-in user is read. The error is raised by
    # the session's own execute call, so no database is contacted and the SQLAlchemy version does not matter.
    failure, reads, written = [None], [], []

    async def execute(*_args, **_kwargs):
        reads.append(1)
        raise failure[0]

    async def write(_user=Depends(get_current_user)):
        written.append(1)

    def shapes(error):
        """The driver's error as it is, then as SQLAlchemy wraps it."""
        translated = Exception(str(error))
        translated.__cause__ = error
        return error, OperationalError("SELECT 'Authentication timed out'", {}, translated)

    app.add_api_route("/write", write, methods=["POST"])
    monkeypatch.setattr(database, "_engine", create_async_engine("postgresql+asyncpg://nobody@database.invalid/none"))
    monkeypatch.setattr(AsyncSession, "execute", execute)
    headers = {
        "Origin": origin if origin != "*" else "https://web.example.com",
        "Authorization": "Bearer " + create_access_token(str(UUID(int=1)), ["Project Owner"]),
    }
    run = f"/api/v1/design-runs/{UUID(int=2)}"
    reworded = driver.ProtocolViolationError("invalid message format")
    reworded.detail = "Authentication timed out"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        async def surfaces(method, path):
            """The original error leaves the application unchanged after a single read."""
            reads.clear()
            with pytest.raises(type(failure[0])) as caught:
                await client.request(method, path, headers=headers)
            assert caught.value is failure[0] and reads == [1] and not written

        for lost in (
            driver.ProtocolViolationError("Authentication timed out"),
            driver.ConnectionDoesNotExistError("connection was closed in the middle of operation"),
        ):
            for failure[0] in shapes(lost):
                for path in (run, f"{run}/exports/batches/{UUID(int=3)}"):
                    reads.clear()
                    response = await client.get(path, headers=headers)
                    assert (response.status_code, response.json()["detail"]["code"]) == (503, "server_busy"), path
                    assert int(response.headers["retry-after"]) > 0 and str(lost) not in response.text
                    assert response.headers["access-control-allow-origin"]
                    assert "retry-after" in response.headers["access-control-expose-headers"].lower()
                    # The server did not repeat the request by itself.
                    assert reads == [1]
                # A write is never offered for another attempt. It keeps its error and does nothing.
                await surfaces("POST", "/write")
        # Every other database error still surfaces, even one that quotes or details the same words.
        for other in (
            reworded,
            driver.ProtocolViolationError("invalid message format"),
            driver.ProtocolViolationError("unexpected message: SELECT 'Authentication timed out'"),
            driver.ConnectionDoesNotExistError("SELECT 'connection was closed in the middle of operation'"),
            driver.ConnectionFailureError("Authentication timed out"),
            driver.ConnectionDoesNotExistError("connection does not exist"),
            driver.ConnectionFailureError("connection failure"),
            driver.InvalidPasswordError("password authentication failed"),
            driver.UndefinedTableError("relation does not exist"),
        ):
            for failure[0] in shapes(other):
                await surfaces("GET", run)
        # The words alone prove nothing when no driver error stands behind them.
        failure[0] = OperationalError("SELECT 1", {}, Exception("Authentication timed out"))
        await surfaces("GET", run)
        # A missing or invalid token is refused before the database is asked.
        reads.clear()
        for token in ({}, {"Authorization": "Bearer invalid"}):
            response = await client.get(run, headers={"Origin": headers["Origin"], **token})
            assert (response.status_code, response.json()["detail"]["code"]) == (401, "E401001")
        assert not reads and not written


@pytest.mark.asyncio
async def test_the_3d_package_is_built_off_the_event_loop(monkeypatch):
    import threading

    from app.api import bim_lapin as api

    loop_thread, seen = threading.get_ident(), {}

    def record(name, result):
        def build(*_args, **_kwargs):
            seen[name] = threading.get_ident()
            return result
        return build

    async def no_rows(db, run_id):
        return []

    async def execute(query):
        return SimpleNamespace(scalars=lambda: SimpleNamespace(first=lambda: SimpleNamespace(name="T", code="P")))

    monkeypatch.setattr(api, "get_calc_results_for_run", no_rows)
    monkeypatch.setattr(api, "compile_bim_3d_scene", record("scene", {}))
    monkeypatch.setattr(api, "build_lapin_package_zip", record("zip", b"PK"))
    monkeypatch.setattr(api, "render_ifc4_step", record("ifc", "ISO-10303-21;"))
    run = SimpleNamespace(id=UUID(int=1), project_id=UUID(int=2), spec_id=UUID(int=3), status="completed",
                          input_snapshot={}, created_at=None, finished_at=None)
    db = SimpleNamespace(execute=execute)
    monkeypatch.setattr(api, "design_run_source_time", lambda *_: None)
    assert (await api.download_lapin_package(run, db, None)).body == b"PK"
    assert (await api.download_lapin_ifc(run, db, None)).body == b"ISO-10303-21;"
    assert set(seen) == {"scene", "zip", "ifc"} and loop_thread not in seen.values()


def test_viewer_rejects_empty_geometry():
    with pytest.raises(ValueError, match="No renderable"):
        _viewer_response({}, UUID(int=1))


def test_viewer_does_not_publish_unrelated_snapshot_or_invent_axes():
    import json

    scene = {
        "schema": "scaffold.bim_3d_scene/1", "units": "m", "coordinate_system": "WCS",
        "lineage": {"design_run_id": "r"}, "storeys": [], "walls": [],
        "foundations": [], "pedestals": [], "lintels": [], "input_snapshot": {"price": "private"},
        "slabs": [{"exterior_m": [[0, 0], [1, 0], [1, 1], [0, 1]], "thickness_m": 0.1, "z_top_m": 0}],
        "sanitary": {"missing_z": 1, "pipes": [
            {"basis": "plan_projection_only", "points": [[0, 1, None], [2, 1, 0]]}
        ]},
    }
    result = _viewer_response(scene, UUID(int=2))
    data = json.loads(bytes(result.body))
    assert result.headers["Cache-Control"] == "private, no-store"
    assert "input_snapshot" not in data
    assert data["surfaces"]["slab_interior"] and data["project_id"] == str(UUID(int=2))
    assert data["layers"]["xyz"] == []
    assert data["layers"]["xy"][0]["points"][0][2] is None


def test_viewer_sends_structure_and_quantities_without_prices_or_double_counting():
    import json
    from hashlib import sha256

    from app.api.bim_lapin import _viewer_takeoff

    calculated = {
        "civil": {"civil_v2": {"rebar_takeoff": {
            "concrete_rows": [
                {"member_id": "F1", "category": "footing", "net_volume_m3": 0.5, "formwork_m2": 2.0},
                {"member_id": "B1", "category": "grade_beam", "floor_number": 1,
                 "net_volume_m3": 0.25, "formwork_m2": 1.5},
            ],
            "rebar_rows": [
                {"member_id": "B1", "category": "grade_beam", "weight_kg": 10.11},
                {"member_id": "B1", "category": "grade_beam", "weight_kg": 2.2},
            ],
        }}},
        "boq": {"items": [
            {"section": "grade_beam_concrete", "discipline": "civil", "quantity": 0.25, "unit": "m3"},
            {"section": "masonry", "discipline": "architecture", "quantity": 12, "unit": "m2",
             "quantity_evidence_id": "boq.masonry.f1", "unit_price_thb": 990, "description": "private"},
        ]},
    }
    takeoff = _viewer_takeoff(calculated)
    broken = {"schema": "scaffold.architecture_geometry_snapshot/2",
              "ancillary_geometry": {"roof_planes": [{"id": "r"}]}}
    corners = [[0.0, 0.0, 3000.0], [4000.0, 0.0, 3000.0], [4000.0, 5000.0, 3000.0], [0.0, 5000.0, 3000.0]]
    solved = {"schema_version": 1, "boundary_mm": corners, "surface_area_m2": 20.0,
              "units": {"coordinates": "mm", "area": "m2", "angle": "deg"}}
    solved["geometry_sha256"] = sha256(
        json.dumps(solved, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    roofed = {"ancillary_geometry": {
        "roof_planes": [{"id": "r", "plane_label": "R1", "material": "metal", "properties": {"solved_geometry": solved}}],
        # Stored order does not matter. The vertex order does.
        "roof_plane_boundary_vertices": [
            {"roof_plane_id": "r", "vertex_order": i, "x_m": x / 1000, "y_m": y / 1000}
            for i, (x, y, _) in reversed(list(enumerate(corners)))],
    }}
    roof_line = {"id": "finish.roof.r", "section": "roof_covering", "floor_id": None, "quantity": 20.0, "unit": "m2"}
    assert _viewer_takeoff({}, roofed) == {"members": [], "steel_kg": {}, "lines": [roof_line]}
    # A second plane without a surface would make the sum look complete, so nothing is shown.
    roofed["ancillary_geometry"]["roof_planes"].append({"id": "r2"})
    assert _viewer_takeoff({}, roofed) is None
    assert _viewer_takeoff({}, broken) is None and _viewer_takeoff({"boq": {"items": []}}) is None
    scene = {
        "schema": "scaffold.bim_3d_scene/1", "units": "m", "coordinate_system": "WCS",
        "lineage": {"design_run_id": "r"}, "storeys": [], "walls": [],
        "foundations": [], "pedestals": [], "lintels": [],
        "slabs": [{"exterior_m": [[0, 0], [1, 0], [1, 1], [0, 1]], "thickness_m": 0.1, "z_top_m": 0}],
        "sanitary": {"missing_z": 0, "pipes": []},
        "beams": [{"id": "b", "code": "B1"}], "piles": [], "ceilings": [{"id": "c"}],
        "roof_tie_beams": [{"id": "derived"}], "takeoff": takeoff,
    }
    body = bytes(_viewer_response(scene, UUID(int=2)).body)
    data = json.loads(body)
    assert [data[key] for key in ("beams", "piles", "ceilings")] == [scene[k] for k in ("beams", "piles", "ceilings")]
    assert "roof_tie_beams" not in data and b"private" not in body and b"990" not in body
    assert data["takeoff"] == {
        "members": [
            {"id": "F1", "category": "footing", "floor_number": None, "footing_code": None,
             "concrete_m3": 0.5, "formwork_m2": 2.0},
            {"id": "B1", "category": "grade_beam", "floor_number": 1, "footing_code": None,
             "concrete_m3": 0.25, "formwork_m2": 1.5},
        ],
        "steel_kg": {"grade_beam": 12.31},
        # The civil line repeats the member register, so it is left out.
        "lines": [{"id": "boq.masonry.f1", "section": "masonry", "floor_id": "f1", "quantity": 12.0, "unit": "m2"}],
    }


def test_plan_view_sends_systems_and_structure_without_surfaces_or_snapshot():
    import json

    pipe = {"id": "P-1", "basis": "source_xyz_centerline", "points": [[0, 1, 0], [2, 1, 0]]}
    flat = {"id": "P-2", "basis": "plan_projection_only", "points": [[0, 1, None], [2, 1, 0]]}
    scene = {
        "schema": "scaffold.bim_3d_scene/1", "units": "m", "coordinate_system": "WCS",
        "lineage": {"design_run_id": "r"}, "storeys": [{"id": "f1", "elevation_m": 0.4}],
        "walls": [], "foundations": [], "pedestals": [], "input_snapshot": {"price": "private"},
        "grids": [{"id": "g", "axis_label": "A", "axis_direction": "X", "position_m": 1.5}],
        "columns": [{"id": "c"}], "beams": [{"id": "b"}], "roof_tie_beams": [{"id": "derived"}],
        "electrical_devices": [{"id": "l", "type": "light", "floor_id": "f1", "mounting_height_m": None}],
        "sanitary": {"missing_z": 1, "schematic_ids": ["R-1"], "pipes": [pipe, flat]},
    }
    result = _plan_response(scene, UUID(int=2))
    data = json.loads(bytes(result.body))
    assert result.headers["Cache-Control"] == "private, no-store"
    assert data["schema"] == "scaffold.bim_plan/1" and data["project_id"] == str(UUID(int=2))
    assert not {"surfaces", "element_ranges", "input_snapshot", "roof_tie_beams"} & data.keys()
    assert [data[key] for key in ("grids", "columns", "beams")] == [
        scene[key] for key in ("grids", "columns", "beams")
    ]
    # A light without a known height stays without a level, and a riser without a position is only named.
    assert data["layers"]["lighting"][0]["z_m"] is None
    assert (data["layers"]["xyz"], data["layers"]["xy"]) == ([pipe], [flat])
    assert data["layers"]["schematic_ids"] == ["R-1"]


def test_cp1_muji_architectural_geometry_left_and_right(monkeypatch) -> None:
    import json
    import math
    from functools import partial

    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    from app.services.bim_lapin import compile_bim_3d_scene, render_ifc4_step
    from app.services.bim_lapin.preview_renderer import render_scene_preview_png
    from app.services.calculators.roof_geometry import (
        build_roof_edge_trim,
        solve_declared_mono_roof,
        solve_rectangular_roof,
    )

    for mirror_x in (False, True):
        fid = "00000000-0000-0000-0000-000000000101"
        park_id = "00000000-0000-0000-0000-000000000201"
        liv_id = "00000000-0000-0000-0000-000000000202"
        # House envelope X in [3.3, 10.35] (left carport) or [0.0, 7.05] (right carport)
        hx0, hx1 = (0.0, 7.05) if mirror_x else (3.3, 10.35)
        px0, px1 = (7.05, 10.35) if mirror_x else (0.0, 3.3)
        liv_x0, liv_x1 = (3.3, 7.05) if mirror_x else (3.3, 7.05)
        hy0, hy1 = 0.0, 10.35
        py0, py1 = 0.0, 6.0
        wall_m = 0.15
        wall_top_mm = 3350.0
        attachment_x = hx1 if mirror_x else hx0
        verge = attachment_x + (1 if mirror_x else -1) * (wall_m / 2.0)

        r1_fp = [(hx0 * 1000, hy0 * 1000), (hx1 * 1000, hy0 * 1000), (hx1 * 1000, hy1 * 1000), (hx0 * 1000, hy1 * 1000)]
        r1_solved = partial(solve_rectangular_roof, gable_ridge_axis="X", attached_verge_x_mm=verge * 1000.0)(
            footprint_mm=r1_fp,
            roof_type="gable_roof",
            slope_deg=30.0,
            eave_elevation_mm=wall_top_mm - 800.0 * math.tan(math.radians(30.0)),
            overhang_mm=800.0,
            slope_direction_deg=0.0,
        )
        r1_trim = build_roof_edge_trim(r1_solved, fascia_drop_mm=200.0, source_status="profile_default")

        face_x = attachment_x + (wall_m / 2.0 if mirror_x else -wall_m / 2.0)
        low_x = face_x if mirror_x else px0 - 0.3
        high_x = px1 + 0.3 if mirror_x else face_x
        cp_roof_fp = [
            (low_x * 1000, (py0 - 0.3) * 1000),
            (high_x * 1000, (py0 - 0.3) * 1000),
            (high_x * 1000, (py1 + 0.3) * 1000),
            (low_x * 1000, (py1 + 0.3) * 1000),
        ]
        cp_fp = [(px0 * 1000, py0 * 1000), (px1 * 1000, py0 * 1000), (px1 * 1000, py1 * 1000), (px0 * 1000, py1 * 1000)]
        cp_solved = solve_declared_mono_roof(
            footprint_mm=cp_roof_fp,
            roof_type="mono_pitch_roof",
            slope_deg=5.0,
            eave_elevation_mm=wall_top_mm - 225.0 * math.tan(math.radians(5.0)),
            overhang_mm=0.0,
            slope_direction_deg=0.0 if mirror_x else 180.0,
        )
        cp_trim = build_roof_edge_trim(cp_solved, fascia_drop_mm=200.0, source_status="profile_default")

        # Entry door offset so it sits toward the bedroom side (away from carport)
        door_pos = 0.41 if mirror_x else 2.44
        cols_xy = [
            (0.0, 0.0), (0.0, 6.0), (3.3, 0.0), (3.3, 6.0), (3.3, 10.35),
            (7.05, 0.0), (7.05, 6.0), (7.05, 10.35), (10.35, 0.0), (10.35, 10.35),
        ]
        snapshot = {
            "brief_configuration": {
                "pilot_layout": {
                    "archetype_id": "SC-1F-MUJI",
                    "catalog_version": "1.0.1",
                    "area_policy": "measured_preliminary",
                    "mirror_x": mirror_x,
                    "frame_study": "fixed-frame-1217-v1",
                }
            },
            "architecture_geometry": {
                "floors": [{"id": fid, "floor_number": 1, "name": "Ground Floor", "level_z_m": 0.4, "floor_to_floor_m": 3.0}],
                "rooms": [
                    {"id": park_id, "floor_id": fid, "room_code": "PARK-01", "name": "Parking", "room_type": "parking"},
                    {"id": liv_id, "floor_id": fid, "room_code": "LIV-01", "name": "Living", "room_type": "living_room"},
                ],
                "boundaries": [
                    {"room_id": park_id, "floor_id": fid, "vertex_order": 1, "x_m": px0, "y_m": py0},
                    {"room_id": park_id, "floor_id": fid, "vertex_order": 2, "x_m": px1, "y_m": py0},
                    {"room_id": park_id, "floor_id": fid, "vertex_order": 3, "x_m": px1, "y_m": py1},
                    {"room_id": park_id, "floor_id": fid, "vertex_order": 4, "x_m": px0, "y_m": py1},
                    {"room_id": liv_id, "floor_id": fid, "vertex_order": 1, "x_m": liv_x0, "y_m": 0.6},
                    {"room_id": liv_id, "floor_id": fid, "vertex_order": 2, "x_m": liv_x1, "y_m": 0.6},
                    {"room_id": liv_id, "floor_id": fid, "vertex_order": 3, "x_m": liv_x1, "y_m": 10.35},
                    {"room_id": liv_id, "floor_id": fid, "vertex_order": 4, "x_m": liv_x0, "y_m": 10.35},
                ],
                "walls": [
                    {"id": "w-front", "floor_id": fid, "start_x_m": liv_x0, "start_y_m": 0.6, "end_x_m": liv_x1, "end_y_m": 0.6, "thickness_m": wall_m, "height_m": 2.95, "is_exterior": True},
                    {"id": "w-right", "floor_id": fid, "start_x_m": hx1, "start_y_m": hy0, "end_x_m": hx1, "end_y_m": hy1, "thickness_m": wall_m, "height_m": 2.95, "is_exterior": True},
                    {"id": "w-back", "floor_id": fid, "start_x_m": hx1, "start_y_m": hy1, "end_x_m": hx0, "end_y_m": hy1, "thickness_m": wall_m, "height_m": 2.95, "is_exterior": True},
                    {"id": "w-left", "floor_id": fid, "start_x_m": hx0, "start_y_m": hy1, "end_x_m": hx0, "end_y_m": hy0, "thickness_m": wall_m, "height_m": 2.95, "is_exterior": True},
                ],
                "openings": [
                    {
                        "id": "op-entry",
                        "wall_segment_id": "w-front",
                        "floor_id": fid,
                        "opening_type": "door",
                        "opening_subtype": "entry_single_swing",
                        "width_m": 0.9,
                        "height_m": 2.1,
                        "sill_height_m": 0.0,
                        "position_along_wall_m": door_pos,
                    },
                ],
                "ancillary_geometry": {
                    "columns_v2": [
                        {
                            "id": f"col-{i}", "label": f"C{i}", "grid_ref": f"G{i}", "floor_id": fid,
                            "floor_number": 1, "x_m": cx, "y_m": cy, "section_width_m": 0.2, "section_depth_m": 0.2,
                            "z_bottom_m": 0.4, "height_m": 2.95,
                        }
                        for i, (cx, cy) in enumerate(cols_xy, start=1)
                    ],
                    "roof_planes": [
                        {
                            "id": "r1-main", "plane_label": "R1", "floor_id": fid, "roof_type_code": "gable_roof",
                            "slope_deg": 30.0, "eave_elevation_m": round(r1_solved["eave_elevation_mm"] / 1000.0, 4),
                            "properties": {
                                "solved_geometry": r1_solved,
                                "edge_trim": r1_trim,
                                "input_provenance": {"eave_elevation_mm": {"wall_top_mm": wall_top_mm}},
                            },
                        },
                        {
                            "id": "r2-cp", "plane_label": "R2-CARPORT", "floor_id": fid, "roof_type_code": "mono_pitch_roof",
                            "slope_deg": 5.0, "eave_elevation_m": round(cp_solved["eave_elevation_mm"] / 1000.0, 4),
                            "properties": {
                                "solved_geometry": cp_solved,
                                "edge_trim": cp_trim,
                                "attachment_geometry": {
                                    "exterior_face_x_mm": face_x * 1000.0,
                                    "free_edge_overhang_mm": 300.0,
                                    "parking_outline_mm": cp_fp,
                                },
                            },
                        },
                    ],
                },
            },
        }
        scene = compile_bim_3d_scene(
            design_run_id="00000000-0000-0000-0000-000000000999",
            project_name="MUJI CP1 Test",
            project_code="MUJI",
            spec_id="00000000-0000-0000-0000-000000000888",
            input_snapshot=snapshot,
        )
        # 1. Exact 10 structural columns preserved (porch post lives in entry_porch)
        assert len(scene["columns"]) == 10
        # 2. Carport portal emits 3-sided plastered parapet beam with matching coping style
        portals = [pw for pw in scene["parapet_walls"] if pw["id"].startswith("carport-portal-")]
        assert len(portals) == 3
        assert all(pw["style_key"] == "wall_ext" and pw["coping_style_key"] == "wall_ext" for pw in portals)
        # 3. Gable eave soffits stay within house X bounds (no protruding gable-end shelf)
        gable_soffits = [sf for sf in scene["roof_soffit"] if sf["id"].startswith("soffit-1-")]
        assert len(gable_soffits) == 2
        for sf in gable_soffits:
            xs = [pt[0] for pt in sf["exterior_m"]]
            assert min(xs) >= hx0 - 0.01 and max(xs) <= hx1 + 0.01
        # 4. Recessed porch emits grounded slab, 2 steps, porch post on far side of door, zero floating canopy
        porch_ids = {p["id"] for p in scene["entry_porch"]}
        assert not any(pid.startswith("porch-canopy-") for pid in porch_ids)
        post = next(p for p in scene["entry_porch"] if p["id"].startswith("porch-post-"))
        entry = next(o for o in scene["openings"] if o["opening_subtype"] == "entry_single_swing")
        if mirror_x:
            assert post["center_m"][0] < entry["center_m"][0]
        else:
            assert post["center_m"][0] > entry["center_m"][0]
        # A new Run hangs every eave board at the designed level, and the entry board stops where the eave board starts.
        ruled = compile_bim_3d_scene(
            design_run_id="00000000-0000-0000-0000-000000000999", project_name="MUJI CP1 Test", project_code="MUJI",
            spec_id="00000000-0000-0000-0000-000000000888", input_snapshot={**snapshot, "eave_board_rule": "roof_design/1"},
        )
        before = {sf["id"]: sf for sf in scene["roof_soffit"]}
        boards = {sf["id"]: sf for sf in ruled["roof_soffit"] if not sf["id"].startswith("soffit-carport")}
        level = eave_board({"solved_geometry": r1_solved, "edge_trim": r1_trim})["level_mm"] / 1000
        assert level == pytest.approx(r1_solved["eave_elevation_mm"] / 1000 - 0.2)
        assert {sf["z_bottom_m"] for sf in boards.values()} == {round(level, 4)}
        assert all(sf["z_bottom_m"] - level > 0.12 for key, sf in before.items() if key in boards)
        entry_shape = Polygon(boards.pop("soffit-porch-recess-op-entry")["exterior_m"])
        eaves = unary_union([Polygon(sf["exterior_m"]) for sf in boards.values()])
        assert Polygon(before["soffit-porch-recess-op-entry"]["exterior_m"]).intersection(eaves).area > 0.5
        assert entry_shape.intersection(eaves).area < 1e-6 and entry_shape.distance(eaves) < 1e-6
        old_x = [p[0] for p in before["soffit-porch-recess-op-entry"]["exterior_m"]]
        # From the wall face to the building outline, as wide as the way between the side walls.
        assert entry_shape.area == pytest.approx((max(old_x) - min(old_x)) * (0.6 - wall_m / 2))
        # The verge boards follow the roof slope at the same drop. Seen from below, all boards fill the billed outline once.
        verges = [sf for sf in ruled["roof_soffit"] if sf["id"].startswith("soffit-verge")]
        assert len(verges) == 4 and not any(sf["id"].startswith("soffit-verge") for sf in scene["roof_soffit"])
        billed = eave_board({"solved_geometry": r1_solved, "edge_trim": r1_trim})["ring"].area / 1e6
        assert eaves.area == pytest.approx(billed, abs=0.01)
        assert sum(Polygon(sf["exterior_m"]).area for sf in boards.values()) == pytest.approx(billed, abs=0.01)
        for sf in verges:
            assert "ASSUMED" in sf["description"]
            for x, y, z in sf["vertices_wcs_m"]:
                run_in = min(y - r1_solved["boundary_mm"][0][1] / 1000, r1_solved["boundary_mm"][2][1] / 1000 - y)
                assert z == pytest.approx(level + run_in * math.tan(math.radians(30)), abs=1e-3)
        ruled_step = render_ifc4_step(ruled)
        assert ruled_step.count("ASSUMED closed verge soffit") == 4
        assert render_scene_preview_png(ruled)
        porch = {p["id"]: p for p in ruled["entry_porch"]}
        top = porch["porch-post-op-entry"]["z_bottom_m"] + porch["porch-post-op-entry"]["height_m"]
        assert top == pytest.approx(level, abs=1e-4)
        assert all(f["z_bottom_m"] < level < f["z_bottom_m"] + f["height_m"] for f in ruled["roof_fascia"])
        with pytest.raises(ValueError, match="eave board rule"):
            follows_design({"eave_board_rule": "other"})
        # 5. Clay solid geometry preview, IFC4 STEP, and single Viewer3D JSON all consume the same scene
        clay = render_scene_preview_png(scene, mode="clay_solid", width=320, height=200, supersample=1, show_site=False)
        assert clay.startswith(b"\x89PNG\r\n\x1a\n")
        ifc = render_ifc4_step(scene)
        assert "IFCROOF" in ifc and "IFCWALL" in ifc
        payload = bytes(_viewer_response(scene, UUID(int=7)).body)
        viewer_body = json.loads(payload)
        _check_private_3d_copy(monkeypatch, payload)
        assert "wall_ext" in viewer_body["surfaces"] and "roof/soffit" in viewer_body["surfaces"]


def _check_private_3d_copy(monkeypatch, payload):
    """Use the compiled scene; substitute only the external bucket transport."""
    import io
    from dataclasses import replace
    from unittest.mock import Mock

    from app.services.bim_lapin import scene_store as store

    run = SimpleNamespace(id=UUID(int=0x999), project_id=UUID(int=7), spec_id=UUID(int=0x888))
    ref = store.SceneRef.for_run(run, "MUJI CP1 Test", "MUJI")
    storage = Mock()
    monkeypatch.setattr(store, "_client", lambda: storage)
    assert store.write_scene(ref, payload)
    posted = storage.put_object.call_args.kwargs
    assert posted["Bucket"] == "scaffold-agy-3d" and posted["Key"] == ref.key
    assert posted["CacheControl"] == "private, no-store"
    assert "ACL" not in posted and "MUJI" not in ref.key

    def receive(**kwargs):
        data = posted["Body"]
        return {"ContentLength": len(data), "Body": io.BytesIO(data), "Metadata": posted["Metadata"]}

    storage.get_object.side_effect = receive
    assert store.read_scene(ref) == payload
    for other in (replace(ref, project="other"), replace(ref, run="other"), replace(ref, spec="other"),
                  replace(ref, title_version="other")):
        assert other.key != ref.key
        assert store.read_scene(other) is None
        assert not store.write_scene(other, payload)
    assert replace(ref, revision="other").key != ref.key
    posted["Metadata"]["sha256"] = "0" * 64
    assert store.read_scene(ref) is None
    posted["Body"] = b"invalid"
    assert store.read_scene(ref) is None
    storage.get_object.side_effect = storage.put_object.side_effect = TimeoutError()
    assert store.read_scene(ref) is None and not store.write_scene(ref, payload)


def test_cp6_viewer_response_emits_per_element_triangle_ranges_for_merged_surfaces() -> None:
    import json

    scene = {
        "schema": "scaffold.bim_3d_scene/1",
        "units": "m",
        "coordinate_system": "WCS",
        "lineage": {"design_run_id": "run-cp6", "spec_id": "spec-cp6"},
        "storeys": [{"id": "f1", "floor_number": 1, "elevation_m": 0.0}],
        "walls": [
            {
                "id": "wall-south", "floor_id": "f1", "start_m": [0.0, 0.0], "end_m": [4.0, 0.0],
                "length_m": 4.0, "thickness_m": 0.15, "height_m": 2.95, "is_exterior": True,
            },
            {
                "id": "wall-north", "floor_id": "f1", "start_m": [0.0, 4.0], "end_m": [4.0, 4.0],
                "length_m": 4.0, "thickness_m": 0.15, "height_m": 2.95, "is_exterior": True,
            },
        ],
        "openings": [],
        "slabs": [],
        "foundations": [],
        "pedestals": [],
        "lintels": [],
        "sanitary": {"missing_z": 0, "pipes": []},
    }
    body = json.loads(bytes(_viewer_response(scene, UUID(int=9)).body))
    wall_coords = body["surfaces"]["wall_ext"]
    wall_ranges = body["element_ranges"]["wall_ext"]
    assert [r["id"] for r in wall_ranges] == ["wall-south", "wall-north"]
    assert all(r["category"] == "wall" and r["floor_id"] == "f1" for r in wall_ranges)
    assert wall_ranges[0]["start"] == 0
    assert wall_ranges[1]["start"] == wall_ranges[0]["count"]
    assert sum(r["count"] for r in wall_ranges) == len(wall_coords) // 9


def test_viewer_names_each_stair_part_with_the_code_on_the_drawings() -> None:
    import json

    from app.services.bim_lapin import compile_bim_3d_scene
    from app.services.bim_lapin.preview_renderer import _build_scene_mesh
    from app.services.calculators.stair_components import stair_part_codes
    from tests.unit.test_stair_details import _house

    house = _house()
    for opening in house["openings"]:
        opening["opening_type"] = "window" if opening["id"] == "window" else "opening"
    scene = compile_bim_3d_scene(
        design_run_id="00000000-0000-0000-0000-000000000999", project_name="Stair", project_code="ST",
        spec_id="00000000-0000-0000-0000-000000000888", input_snapshot={"architecture_geometry": house},
    )
    scene["stair_codes"] = stair_part_codes(house, scene)
    body = json.loads(bytes(_viewer_response(scene, UUID(int=9)).body))
    shown = {r["id"] for rows in body["element_ranges"].values() for r in rows if r["category"] == "stair"}
    marks = {key: body["part_marks"][key]["mark"] for key in shown}
    assert {"ST1-FLIGHT-1", "ST1-FLIGHT-2", "ST1-LANDING-TURN", "ST1-FLIGHT-1-RAIL"} <= set(marks.values())
    assert len(set(marks.values())) == len(shown) and "shaft" not in shown
    # The printed pictures keep the stair as one part, with the same faces.
    whole: dict[int, dict[str, str | None]] = {}
    parts: dict[int, dict[str, str | None]] = {}
    first, _ = _build_scene_mesh(scene, mode="cover_shaded", element_meta_out=whole)
    second, _ = _build_scene_mesh(scene, mode="cover_shaded", element_meta_out=parts, stair_parts=True)
    assert {m["id"] for m in whole.values() if m["category"] == "stair"} == {"shaft"}
    assert [t[3:] for t in first] == [t[3:] for t in second]


def test_cp1_r03_declared_l_hip_roof_solver_and_negative_guards() -> None:
    import math

    from app.services.calculators.roof_drainage_draft import propose_eave_drainage
    from app.services.calculators.roof_geometry import (
        DECLARED_HIP_SOLVER_ID,
        RoofGeometryInputError,
        build_roof_edge_trim,
        solve_declared_hip_roof,
        validate_roof_edge_trim,
    )
    from app.services.generators.geometry_loader import validate_frozen_roof_geometry

    hip_left = [
        (7875.0, 3075.0), (12425.0, 3075.0), (12425.0, 13925.0),
        (2075.0, 13925.0), (2075.0, 8875.0), (7875.0, 8875.0),
    ]
    hip_right = [(14500.0 - x, y) for x, y in reversed(hip_left)]

    left = solve_declared_hip_roof(
        footprint_mm=hip_left, roof_type="hip_roof", slope_deg=25.0,
        eave_elevation_mm=5368.665, overhang_mm=1000.0,
    )
    right = solve_declared_hip_roof(
        footprint_mm=hip_right, roof_type="hip_roof", slope_deg=25.0,
        eave_elevation_mm=5368.665, overhang_mm=1000.0,
    )
    assert left["solver_id"] == right["solver_id"] == DECLARED_HIP_SOLVER_ID
    assert left["roof_family"] == right["roof_family"] == "hip"
    assert len(left["faces"]) == len(right["faces"]) == 6
    assert len(left["ridges"]) == len(right["ridges"]) == 2
    assert len(left["hips"]) == len(right["hips"]) == 6
    assert math.isclose(left["plan_area_m2"], right["plan_area_m2"], rel_tol=1e-9)
    assert math.isclose(left["surface_area_m2"], right["surface_area_m2"], rel_tol=1e-9)
    assert math.isclose(left["ridge_elevation_mm"], right["ridge_elevation_mm"], abs_tol=1e-6)
    for solved in (left, right):
        assert validate_frozen_roof_geometry(solved, solved["boundary_mm"]) == solved
        trim = build_roof_edge_trim(solved, fascia_drop_mm=200.0, source_status="profile_default")
        assert validate_roof_edge_trim(trim, solved) == trim
        outlets = {}
        for face in solved["faces"]:
            pts = face["vertices_mm"]
            # Match face's single source eave midpoint as drainage outlet
            eave_pts = [p for p in pts if math.isclose(p[2], solved["eave_elevation_mm"], abs_tol=1e-4)]
            mid = ((eave_pts[0][0] + eave_pts[1][0]) / 2.0, (eave_pts[0][1] + eave_pts[1][1]) / 2.0)
            outlets[face["id"]] = (mid, 100.0)
        drainage = propose_eave_drainage(
            {"id": "r1-hip", "vertices": [p[:2] for p in solved["boundary_mm"]], "properties": {"solved_geometry": solved}},
            outlets,
        )
        assert len(drainage["gutters"]) == 6 and len(drainage["outlets"]) == 6

    # Negative guards: wrong roof type, non-L polygon, tampered trim checksum
    with pytest.raises(RoofGeometryInputError):
        solve_declared_hip_roof(
            footprint_mm=hip_left, roof_type="gable_roof", slope_deg=25.0,
            eave_elevation_mm=5400.0, overhang_mm=800.0,
        )
    with pytest.raises(RoofGeometryInputError):
        solve_declared_hip_roof(
            footprint_mm=[(0.0, 0.0), (5000.0, 0.0), (5000.0, 4000.0), (2500.0, 6000.0), (0.0, 4000.0)],
            roof_type="hip_roof", slope_deg=25.0, eave_elevation_mm=5400.0, overhang_mm=600.0,
        )
    bad_trim = build_roof_edge_trim(left, fascia_drop_mm=200.0, source_status="profile_default")
    bad_trim["checksum"] = "0" * 64
    with pytest.raises(RoofGeometryInputError):
        validate_roof_edge_trim(bad_trim, left)


def test_cp1_r03_muji_slim_portal_and_hip_open_glass_balcony_scene() -> None:
    import json
    from functools import partial

    from app.services.bim_lapin import compile_bim_3d_scene
    from app.services.calculators.roof_geometry import (
        build_roof_edge_trim,
        solve_declared_hip_roof,
        solve_declared_mono_roof,
        solve_rectangular_roof,
    )

    # 1. MUJI fixed-frame: slim flush portal beam (<= 0.45 m) & porch cladding below soffit
    fid = "00000000-0000-0000-0000-000000000301"
    park_id = "00000000-0000-0000-0000-000000000302"
    liv_id = "00000000-0000-0000-0000-000000000303"
    r1 = partial(solve_rectangular_roof, gable_ridge_axis="X", attached_verge_x_mm=5300.0)(
        footprint_mm=[(5375.0, 3075.0), (12425.0, 3075.0), (12425.0, 13425.0), (5375.0, 13425.0)],
        roof_type="gable_roof", slope_deg=26.0, eave_elevation_mm=3444.0, overhang_mm=600.0,
    )
    cp = solve_declared_mono_roof(
        footprint_mm=[(1975.0, 2975.0), (5300.0, 2975.0), (5300.0, 8975.0), (1975.0, 8975.0)],
        roof_type="mono_pitch_roof", slope_deg=2.0, eave_elevation_mm=3444.0, overhang_mm=0.0,
        slope_direction_deg=180.0,
    )
    muji_snap = {
        "brief_configuration": {"pilot_layout": {"archetype_id": "SC-1F-MUJI", "mirror_x": False, "frame_study": "fixed-frame-1217-v1"}},
        "architecture_geometry": {
            "floors": [{"id": fid, "floor_number": 1, "name": "Ground Floor", "level_z_m": 0.5, "floor_to_floor_m": 3.0}],
            "rooms": [
                {"id": park_id, "floor_id": fid, "room_code": "PARK-01", "name": "Parking", "room_type": "parking"},
                {"id": liv_id, "floor_id": fid, "room_code": "LIV-01", "name": "Living", "room_type": "living_room"},
            ],
            "boundaries": [
                {"room_id": park_id, "floor_id": fid, "vertex_order": 1, "x_m": 2.075, "y_m": 3.075},
                {"room_id": park_id, "floor_id": fid, "vertex_order": 2, "x_m": 5.375, "y_m": 3.075},
                {"room_id": park_id, "floor_id": fid, "vertex_order": 3, "x_m": 5.375, "y_m": 8.875},
                {"room_id": park_id, "floor_id": fid, "vertex_order": 4, "x_m": 2.075, "y_m": 8.875},
                {"room_id": liv_id, "floor_id": fid, "vertex_order": 1, "x_m": 5.375, "y_m": 3.675},
                {"room_id": liv_id, "floor_id": fid, "vertex_order": 2, "x_m": 9.125, "y_m": 3.675},
                {"room_id": liv_id, "floor_id": fid, "vertex_order": 3, "x_m": 9.125, "y_m": 13.425},
                {"room_id": liv_id, "floor_id": fid, "vertex_order": 4, "x_m": 5.375, "y_m": 13.425},
            ],
            "walls": [
                {"id": "w-front", "floor_id": fid, "start_x_m": 5.375, "start_y_m": 3.675, "end_x_m": 9.125, "end_y_m": 3.675, "thickness_m": 0.15, "height_m": 3.2, "is_exterior": True},
            ],
            "openings": [
                {"id": "op-door", "wall_segment_id": "w-front", "floor_id": fid, "opening_type": "door", "opening_subtype": "entry_single_swing", "width_m": 0.9, "height_m": 2.1, "sill_height_m": 0.0, "position_along_wall_m": 2.44},
            ],
            "ancillary_geometry": {
                "columns_v2": [
                    {"id": "c-cp1", "label": "C-A1", "grid_ref": "A-1", "floor_id": fid, "floor_number": 1, "x_m": 2.075, "y_m": 3.075, "section_width_m": 0.2, "section_depth_m": 0.2, "z_bottom_m": 0.5, "height_m": 2.8},
                ],
                "beams_v2": [
                    {"id": "b-cp", "beam_code": "GB-01", "floor_id": fid, "floor_number": 1, "start_x_m": 2.075, "start_y_m": 3.075, "end_x_m": 2.075, "end_y_m": 8.875, "width_m": 0.2, "depth_m": 0.4, "top_z_m": 0.35},
                    {"id": "b-main", "beam_code": "GB-02", "floor_id": fid, "floor_number": 1, "start_x_m": 5.375, "start_y_m": 3.075, "end_x_m": 12.425, "end_y_m": 3.075, "width_m": 0.2, "depth_m": 0.4, "top_z_m": 0.35},
                ],
                "roof_planes": [
                    {"id": "r1", "plane_label": "R1", "floor_id": fid, "roof_type_code": "gable_roof", "slope_deg": 26.0, "eave_elevation_m": 3.444, "properties": {"solved_geometry": r1, "edge_trim": build_roof_edge_trim(r1, fascia_drop_mm=200.0, source_status="profile_default")}},
                    {"id": "r2", "plane_label": "R2-CARPORT", "floor_id": fid, "roof_type_code": "mono_pitch_roof", "slope_deg": 2.0, "eave_elevation_m": 3.444, "properties": {"solved_geometry": cp, "edge_trim": build_roof_edge_trim(cp, fascia_drop_mm=200.0, source_status="profile_default"), "attachment_geometry": {"exterior_face_x_mm": 5300.0, "free_edge_overhang_mm": 100.0, "parking_outline_mm": [(2075, 3075), (5375, 3075), (5375, 8875), (2075, 8875)]}}},
                ],
            },
        },
    }
    muji_scene = compile_bim_3d_scene(
        design_run_id="00000000-0000-0000-0000-000000000901",
        project_name="MUJI Slim Portal", project_code="MUJI",
        spec_id="00000000-0000-0000-0000-000000000902", input_snapshot=muji_snap,
    )
    portals = [pw for pw in muji_scene["parapet_walls"] if pw["id"].startswith("carport-portal-")]
    assert len(portals) == 3
    assert all(0.32 <= pw["height_m"] <= 0.45 for pw in portals)
    wood_clads = [p for p in muji_scene["entry_porch"] if p["id"].startswith("porch-wood-")]
    soffit_recess = next(sf for sf in muji_scene["roof_soffit"] if sf["id"].startswith("soffit-porch-recess-"))
    assert all(p["z_bottom_m"] + p["height_m"] <= soffit_recess["z_bottom_m"] + 1e-4 for p in wood_clads)
    assert [rb["id"] for rb in muji_scene["roof_tie_beams"]] == ["rb-b-main"]

    # Negative/positive guard: R2-CARPORT eave must clear 2.60 m ceiling + 4 mm board + 100 mm plenum (3204 mm).
    from typing import Any

    from app.services.calculators.preliminary_ceiling_catalog import resolve_preliminary_ceiling_finishes
    from app.services.muji_preliminary import ceiling_references, draft_defaults

    def _park_ceiling_geom(cp_solved_case: dict[str, Any]) -> dict[str, Any]:
        r1_verts = [
            {"roof_plane_id": "r1", "vertex_order": idx, "x_m": p[0] / 1000.0, "y_m": p[1] / 1000.0, "z_m": p[2] / 1000.0}
            for idx, p in enumerate(r1["boundary_mm"], start=1)
        ]
        r2_verts = [
            {"roof_plane_id": "r2", "vertex_order": idx, "x_m": p[0] / 1000.0, "y_m": p[1] / 1000.0, "z_m": p[2] / 1000.0}
            for idx, p in enumerate(cp_solved_case["boundary_mm"], start=1)
        ]
        return {
            "spec_id": "00000000-0000-0000-0000-000000000902",
            "floors": [{"id": fid, "floor_number": 1, "level_z_m": 0.5, "slab_thickness_m": 0.15}],
            "rooms": [{"id": park_id, "floor_id": fid, "room_type": "parking", "status": "preliminary"}],
            "boundaries": muji_snap["architecture_geometry"]["boundaries"][:4],
            "walls": [{"id": "w-park", "room_id": park_id, "floor_id": fid, "height_m": 3.2}],
            "openings": [],
            "ancillary_geometry": {
                "roof_planes": [
                    {"id": "r1", "properties": {"solved_geometry": r1}},
                    {"id": "r2", "properties": {"solved_geometry": cp_solved_case}},
                ],
                "roof_plane_boundary_vertices": r1_verts + r2_verts,
            },
        }

    draft_ceil = ceiling_references(draft_defaults())
    ok_finishes, _ = resolve_preliminary_ceiling_finishes(
        _park_ceiling_geom(cp), {"ceiling_targets_m": {"parking": 2.8}}, (), draft_systems=draft_ceil,
    )
    assert len(ok_finishes) == 1
    assert ok_finishes[0]["material_ref"] == "ARCH-SOFFIT-V3"
    assert ok_finishes[0]["height_above_floor_mm"] == pytest.approx(2800.0)
    cp_too_low = solve_declared_mono_roof(
        footprint_mm=[(1975.0, 2975.0), (5300.0, 2975.0), (5300.0, 8975.0), (1975.0, 8975.0)],
        roof_type="mono_pitch_roof", slope_deg=2.0, eave_elevation_mm=3180.0, overhang_mm=0.0,
        slope_direction_deg=180.0,
    )
    dropped_finishes, _ = resolve_preliminary_ceiling_finishes(
        _park_ceiling_geom(cp_too_low), {}, (), draft_systems=draft_ceil,
    )
    assert dropped_finishes == []

    # 2. HIP fixed-frame: 6-face L-hip roof (1.0 m catalog overhang), hollow soffit, glass balustrade & curb stub guard
    f1, f2 = "00000000-0000-0000-0000-000000000401", "00000000-0000-0000-0000-000000000402"
    hip_l_fp = [(7875.0, 3075.0), (12425.0, 3075.0), (12425.0, 13925.0), (2075.0, 13925.0), (2075.0, 8875.0), (7875.0, 8875.0)]
    hip_solved = solve_declared_hip_roof(
        footprint_mm=hip_l_fp, roof_type="hip_roof", slope_deg=25.0, eave_elevation_mm=5368.665, overhang_mm=1000.0,
    )
    hip_snap = {
        "brief_configuration": {"pilot_layout": {"archetype_id": "SC-2F-HIP", "mirror_x": False, "frame_study": "fixed-frame-1217-v1"}},
        "architecture_geometry": {
            "floors": [
                {"id": f1, "floor_number": 1, "name": "Ground Floor", "level_z_m": 0.0, "floor_to_floor_m": 3.0},
                {"id": f2, "floor_number": 2, "name": "Floor 2", "level_z_m": 3.0, "floor_to_floor_m": 3.0},
            ],
            "rooms": [
                {"id": "r-entry", "floor_id": f1, "room_code": "ENTRY-01", "name": "Entry", "room_type": "foyer"},
                {"id": "r-foyer2", "floor_id": f2, "room_code": "FOYER-02", "name": "Foyer 2", "room_type": "hallway"},
                {"id": "r-terr2", "floor_id": f2, "room_code": "TERR-02", "name": "Terrace", "room_type": "terrace"},
            ],
            "boundaries": [
                {"room_id": "r-entry", "floor_id": f1, "vertex_order": 1, "x_m": 10.395, "y_m": 3.075},
                {"room_id": "r-entry", "floor_id": f1, "vertex_order": 2, "x_m": 12.425, "y_m": 3.075},
                {"room_id": "r-entry", "floor_id": f1, "vertex_order": 3, "x_m": 12.425, "y_m": 7.315},
                {"room_id": "r-entry", "floor_id": f1, "vertex_order": 4, "x_m": 10.395, "y_m": 7.315},
                {"room_id": "r-foyer2", "floor_id": f2, "vertex_order": 1, "x_m": 10.395, "y_m": 3.075},
                {"room_id": "r-foyer2", "floor_id": f2, "vertex_order": 2, "x_m": 12.425, "y_m": 3.075},
                {"room_id": "r-foyer2", "floor_id": f2, "vertex_order": 3, "x_m": 12.425, "y_m": 7.315},
                {"room_id": "r-foyer2", "floor_id": f2, "vertex_order": 4, "x_m": 10.395, "y_m": 7.315},
                {"room_id": "r-terr2", "floor_id": f2, "vertex_order": 1, "x_m": 2.075, "y_m": 3.075},
                {"room_id": "r-terr2", "floor_id": f2, "vertex_order": 2, "x_m": 7.875, "y_m": 3.075},
                {"room_id": "r-terr2", "floor_id": f2, "vertex_order": 3, "x_m": 7.875, "y_m": 8.875},
                {"room_id": "r-terr2", "floor_id": f2, "vertex_order": 4, "x_m": 2.075, "y_m": 8.875},
            ],
            "walls": [
                {"id": "w-entry", "floor_id": f1, "start_x_m": 10.395, "start_y_m": 3.075, "end_x_m": 12.425, "end_y_m": 3.075, "thickness_m": 0.15, "height_m": 2.85, "is_exterior": True},
                {"id": "w-f1-back", "floor_id": f1, "start_x_m": 2.075, "start_y_m": 13.925, "end_x_m": 12.425, "end_y_m": 13.925, "thickness_m": 0.15, "height_m": 2.85, "is_exterior": True},
                {"id": "w-f2-foyer", "floor_id": f2, "start_x_m": 10.395, "start_y_m": 3.075, "end_x_m": 12.425, "end_y_m": 3.075, "thickness_m": 0.15, "height_m": 2.8, "is_exterior": True},
                {"id": "w-f2-terr", "floor_id": f2, "start_x_m": 2.075, "start_y_m": 3.075, "end_x_m": 7.875, "end_y_m": 3.075, "thickness_m": 0.15, "height_m": 2.8, "is_exterior": True},
                {"id": "w-f2-back", "floor_id": f2, "start_x_m": 2.075, "start_y_m": 13.925, "end_x_m": 12.425, "end_y_m": 13.925, "thickness_m": 0.15, "height_m": 2.8, "is_exterior": True},
            ],
            "openings": [
                {"id": "op-hip-entry", "wall_segment_id": "w-entry", "floor_id": f1, "opening_type": "door", "opening_subtype": "entry_single_swing", "width_m": 0.9, "height_m": 2.1, "sill_height_m": 0.0, "position_along_wall_m": 0.56},
                {"id": "op-hip-f2-win", "wall_segment_id": "w-f2-foyer", "floor_id": f2, "opening_type": "window", "opening_subtype": "sliding", "width_m": 1.0, "height_m": 1.5, "sill_height_m": 0.85, "position_along_wall_m": 0.45},
                {"id": "op-hip-balcony", "wall_segment_id": "w-f2-terr", "floor_id": f2, "opening_type": "opening", "opening_subtype": "terrace_open_side", "width_m": 5.56, "height_m": 2.6, "sill_height_m": 0.2, "position_along_wall_m": 0.12},
            ],
            "ancillary_geometry": {
                "columns_v2": [
                    {"id": "c-terr-stub", "column_label": "C-A1-F2", "floor_id": f2, "floor_number": 2, "x_m": 2.075, "y_m": 3.075, "section_width_m": 0.2, "section_depth_m": 0.2, "z_bottom_m": 3.0, "height_m": 0.2, "properties": {"terrace_curb_stub": True, "grid_ref": "A-1"}},
                    {"id": "c-f2-mid", "column_label": "C-B1-F2", "floor_id": f2, "floor_number": 2, "x_m": 7.875, "y_m": 3.075, "section_width_m": 0.2, "section_depth_m": 0.2, "z_bottom_m": 3.0, "height_m": 2.8, "properties": {"grid_ref": "B-1"}},
                    {"id": "c-f2-far", "column_label": "C-C1-F2", "floor_id": f2, "floor_number": 2, "x_m": 12.425, "y_m": 3.075, "section_width_m": 0.2, "section_depth_m": 0.2, "z_bottom_m": 3.0, "height_m": 2.8, "properties": {"grid_ref": "C-1"}},
                ],
                "beams_v2": [
                    {"id": "b-terr", "beam_code": "B2-01", "floor_id": f2, "floor_number": 2, "start_x_m": 2.075, "start_y_m": 3.075, "end_x_m": 7.875, "end_y_m": 3.075, "width_m": 0.2, "depth_m": 0.4, "top_z_m": 3.0, "storey_column_ids": ["c-terr-stub", "c-f2-mid"]},
                    {"id": "b-terr-eave", "beam_code": "B2-03", "floor_id": f2, "floor_number": 2, "start_x_m": 6.975, "start_y_m": 3.075, "end_x_m": 7.875, "end_y_m": 3.075, "width_m": 0.2, "depth_m": 0.4, "top_z_m": 3.0, "storey_column_ids": ["c-terr-stub", "c-f2-mid"]},
                    {"id": "b-foyer", "beam_code": "B2-02", "floor_id": f2, "floor_number": 2, "start_x_m": 7.875, "start_y_m": 3.075, "end_x_m": 12.425, "end_y_m": 3.075, "width_m": 0.2, "depth_m": 0.4, "top_z_m": 3.0, "storey_column_ids": ["c-f2-mid", "c-f2-far"]},
                ],
                "roof_planes": [
                    {"id": "r1-hip", "plane_label": "R1", "floor_id": f2, "roof_type_code": "hip_roof", "slope_deg": 25.0, "eave_elevation_m": 5.369, "properties": {"solved_geometry": hip_solved, "edge_trim": build_roof_edge_trim(hip_solved, fascia_drop_mm=200.0, source_status="profile_default")}},
                ],
            },
        },
    }
    hip_scene = compile_bim_3d_scene(
        design_run_id="00000000-0000-0000-0000-000000000903",
        project_name="HIP L-Roof Glass Balcony", project_code="HIP",
        spec_id="00000000-0000-0000-0000-000000000904", input_snapshot=hip_snap,
    )
    assert len(hip_scene["roof_planes"]) == 6
    assert any(sf.get("holes_m") for sf in hip_scene["roof_soffit"])
    # All Floor 2 slab beams remain in scene['beams']; only the roof-bearing span emits RB-* at eave Z
    # (even b-terr-eave under the 1.0 m eave is excluded because it bears on a terrace_curb_stub).
    assert sorted(b["id"] for b in hip_scene["beams"]) == ["b-foyer", "b-terr", "b-terr-eave"]
    assert [rb["id"] for rb in hip_scene["roof_tie_beams"]] == ["rb-b-foyer"]
    assert hip_scene["roof_tie_beams"][0]["top_z_m"] == pytest.approx(5.3687, abs=1e-4)
    porch_ids = [p["id"] for p in hip_scene["entry_porch"]]
    assert not any(pid.startswith("porch-canopy-") for pid in porch_ids)
    assert any(pid.startswith("porch-portico-slab-") for pid in porch_ids)
    assert any(pid.startswith("hip-upper-clad-") for pid in porch_ids)
    body = json.loads(bytes(_viewer_response(hip_scene, UUID(int=11)).body))
    glass_ids = {r["id"] for r in body["element_ranges"].get("glass", [])}
    assert "op-hip-balcony" in glass_ids and "op-hip-f2-win" in glass_ids

    # 3. A new Run freezes its levels. Every step then stands on the ground and has the same rise.
    canopy_snap = {"architecture_geometry": muji_snap["architecture_geometry"]}
    hip_floor = min(f["level_z_m"] for f in hip_snap["architecture_geometry"]["floors"])
    for snap, floor_m, drop_m in ((muji_snap, 0.5, 0.02), (canopy_snap, 0.5, 0.0), (hip_snap, hip_floor, 0.0)):
        for height_m, steps in ((0.5, 2), (0.15, 0), (0.02, 0), (1.0, 5)):
            ground = round(floor_m - height_m, 4)
            scene = compile_bim_3d_scene(
                design_run_id="00000000-0000-0000-0000-000000000905", project_name="Entry", project_code="E",
                spec_id="00000000-0000-0000-0000-000000000906",
                input_snapshot={**snap, "entry_stair": {**entry_basis(floor_m), "ground_level_m": ground}},
            )
            assert scene["ground_level_m"] == ground == scene["site_pad"]["z_top_m"]
            (platform,) = [p for p in scene["entry_porch"] if p["id"].startswith("porch-slab-")]
            top = platform["z_bottom_m"] + platform["height_m"]
            assert top == pytest.approx(floor_m - drop_m) and platform["z_bottom_m"] <= ground
            tops = [top]
            for step in (p for p in scene["entry_porch"] if p["id"].startswith("porch-step-")):
                assert step["z_bottom_m"] == ground
                tops.append(step["z_bottom_m"] + step["height_m"])
            assert len(tops) == steps + 1, (height_m, tops)
            rises = [high - low for high, low in zip(tops, [*tops[1:], ground])]
            assert rises == pytest.approx([(height_m - drop_m) / (steps + 1)] * (steps + 1), abs=2e-4)
            assert max(rises) <= 0.175 + 1e-6


def test_entry_levels_name_their_source_and_refuse_a_wrong_order() -> None:
    filled = {"site": {"datum": "WCS_FILLED_GROUND"}}
    assert (entry_basis(0.5, filled)["ground_level_m"], entry_basis(0.5, filled)["ground_source"]) == (
        0.0, "house_draft_filled_ground")
    assert (entry_basis(0.0)["ground_level_m"], entry_basis(0.0)["ground_source"]) == (-0.15, "assumed_ground")
    level = entry_basis(0.0, filled)
    assert entry_flight(level, 0.0).riser_count == 0 and entry_flight(level, 0.0).step_tops_m == []
    assert entry_flight(level, 0.48).step_tops_m == [0.32, 0.16]
    with pytest.raises(ValueError, match="below"):
        entry_flight(level, -0.2)
    with pytest.raises(ValueError, match="finite"):
        entry_basis(float("nan"))
    with pytest.raises(ValueError, match="Unknown"):
        read_basis({"entry_stair": {"rule": "other"}})
    assert read_basis({}) is None
