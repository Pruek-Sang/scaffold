"""
Integration tests for ``materialize_brief_to_rooms`` — needs async DB session.
=============================================================================
Tests:
  1. Creates floors (2 floors for a 2-floor spec).
  2. Creates rooms.
  3. Idempotent (no duplicate rows on re-run).
  4. Does not overwrite confirmed rooms.
"""

from __future__ import annotations

import uuid
import hashlib
import json
import math
from collections import Counter
from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bim_core import BriefMappingRun, Floor, Project, ProjectSpec, Room
from app.models.geometry_runtime import (
    Footing,
    Opening,
    RoofPlane,
    RoofPlaneBoundaryVertex,
    RoomBoundaryVertex,
    SectionLineORM,
    SiteBoundaryVertex,
    StairShaft,
    StructuralColumn,
    StructuralGrid,
    WallSegment,
)
from app.models.admin import User
from app.services.brief_materialization import materialize_brief_to_rooms
from app.services.geometry_selection import load_atomic_room_geometry

# Mark all tests as asyncio
pytestmark = pytest.mark.asyncio


class TestStairMaterializationContract:
    """No-DB adapter checks; real DB assertions remain in the integration suite."""

    @staticmethod
    def db_for(rows):
        result = MagicMock()
        result.scalars.return_value.all.return_value = rows
        db = MagicMock()
        db.execute = AsyncMock(return_value=result)
        db.flush, db.delete = AsyncMock(), AsyncMock()
        return db

    async def test_plans_reserve_same_wcs_on_served_floors_and_persist_detached_geometry(self):
        from app.services import brief_materialization as service
        from app.services.exports import _map_dxf_stair_shafts

        project = SimpleNamespace(id=uuid.uuid4())
        spec = SimpleNamespace(id=uuid.uuid4(), spec_json={})
        plans = service._plan_brief_stairs(spec.spec_json, 2, 3)
        before = deepcopy(plans)
        assert len(plans) == 1
        assert service._stair_reservations(plans, 1) == service._stair_reservations(plans, 2)
        assert service._stair_reservations(plans, 3) == ()
        db = self.db_for([])
        assert await service._preflight_stair_rows(db, project.id, spec.id, plans) == []
        floors = {1: SimpleNamespace(id=uuid.uuid4(), level_z_m=Decimal(0)),
                  2: SimpleNamespace(id=uuid.uuid4(), level_z_m=Decimal(3))}
        await service._persist_stair_sources(db, project, spec, floors, plans, [])
        row = db.add.call_args.args[0]
        assert isinstance(row, StairShaft)
        assert row.floor_id == floors[1].id
        assert (row.width_m, row.length_m) == (Decimal("2.2"), Decimal("4.08"))
        assert row.source_spec_id == spec.id and row.design_run_id is None
        run = SimpleNamespace(id=uuid.uuid4(), project_id=project.id, spec_id=spec.id)
        mapped = _map_dxf_stair_shafts(run, [row])[0]
        assert mapped["properties"]["stair_geometry"] == plans[0]["geometry"]
        assert mapped["width_mm"] == 2200 and mapped["length_mm"] == 4080
        row.properties["stair_geometry"]["flights"][0]["risers"][0]["index"] = 999
        assert plans == before
        assert mapped["properties"]["stair_geometry"] == before[0]["geometry"]
        # Reconciliation updates an editable row, not a second row/run snapshot.
        db.add.reset_mock()
        await service._persist_stair_sources(db, project, spec, floors, plans, [row])
        db.add.assert_not_called()
        assert row.properties["stair_geometry"] == before[0]["geometry"]

    @pytest.mark.parametrize("selection", ["invalid", {"type": "spiral"},
        {"profile": None}, {"profile": {"unknown": 1}}, {"width": 1},
        {"origin_x_mm": -1}, {"origin_x_mm": 0.01}, {"origin_x_mm": 1e308},
        {"available_width_mm": 2199}, {"profile": {"target_rise_mm": 1e-300}},
    ])
    async def test_invalid_selection_rejects_before_room_writes(self, selection):
        from app.services import brief_materialization as service
        spec = SimpleNamespace(id=uuid.uuid4(), spec_json={"program": {
            "floor_count": 2, "bedroom_count": 3, "bathroom_count": 2,
            "parking_count": 1, "stair_design": selection}})
        db = self.db_for([])
        with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT:.*stair"):
            await service.materialize_brief_to_rooms(db=db, project=SimpleNamespace(id=uuid.uuid4()),
                                                     project_spec=spec)
        db.execute.assert_not_awaited()
        db.add.assert_not_called()
        db.flush.assert_not_awaited()

    async def test_single_floor_does_not_get_interfloor_stairs(self):
        from app.services import brief_materialization as service
        assert service._plan_brief_stairs({}, 1, 3) == []
        with pytest.raises(ValueError, match="requires two or more floors"):
            service._plan_brief_stairs({"program": {"stair_design": {}}}, 1, 3)

    @pytest.mark.parametrize("height", [0, -1, True, "unknown", float("nan"), float("inf")])
    async def test_invalid_storey_height_has_no_silent_three_metre_fallback(self, height):
        from app.services import brief_materialization as service
        spec = SimpleNamespace(id=uuid.uuid4(), spec_json={"program": {
            "floor_count": 2, "bedroom_count": 3, "bathroom_count": 2, "parking_count": 1},
            "engineering": {"floor_to_floor_m": height}})
        db = self.db_for([])
        with pytest.raises(ValueError, match="stair floor_to_floor_m is invalid"):
            await service.materialize_brief_to_rooms(db=db, project=SimpleNamespace(id=uuid.uuid4()), project_spec=spec)
        db.execute.assert_not_awaited()
        db.add.assert_not_called()

    async def test_three_storeys_use_persisted_level_rounding_and_one_reserved_envelope(self):
        from app.services import brief_materialization as service
        plans = service._plan_brief_stairs({}, 3, 3.0004)
        assert len(plans) == 2
        assert plans[0]["geometry"]["top_level_mm"] == plans[1]["geometry"]["bottom_level_mm"] == 3000
        assert plans[1]["geometry"]["top_level_mm"] == pytest.approx(6001)
        assert len(service._stair_reservations(plans, 2)) == 1

    @pytest.mark.parametrize("status,source,managed", [
        ("confirmed", "ai", True), ("preliminary", "engineer", True),
        ("preliminary", "user", True), ("preliminary", "ai", False),
    ])
    async def test_owned_or_unknown_stair_is_not_overwritten(self, status, source, managed):
        from app.services import brief_materialization as service
        row = SimpleNamespace(status=status, source=source, source_spec_id=uuid.uuid4(),
            shaft_label="STAIR-F01-F02", properties={"source_rule": service.STAIR_SOLVER_ID if managed else "custom"})
        before = deepcopy(vars(row))
        db = self.db_for([row])
        with pytest.raises(ValueError, match="NEEDS_ENGINEER_RECONFIRMATION"):
            await service._preflight_stair_rows(db, uuid.uuid4(), uuid.uuid4(),
                                                service._plan_brief_stairs({}, 2, 3))
        assert vars(row) == before
        db.add.assert_not_called()
        db.delete.assert_not_awaited()

    async def test_same_spec_confirmed_stair_can_be_read_without_rewriting(self):
        from app.services import brief_materialization as service
        project, spec = SimpleNamespace(id=uuid.uuid4()), SimpleNamespace(id=uuid.uuid4(), spec_json={})
        plans = service._plan_brief_stairs({}, 2, 3)
        plan = plans[0]
        row = SimpleNamespace(status="confirmed", source="engineer", source_spec_id=spec.id,
            floor_id=uuid.uuid4(),
            properties={"stair_geometry": deepcopy(plan["geometry"]), "keep": "engineer annotation"},
            **{key: value for key, value in plan.items() if key != "geometry"})
        before = deepcopy(vars(row))
        db = self.db_for([row])
        assert await service._preflight_stair_rows(db, project.id, spec.id, plans) == [row]
        floors = {1: SimpleNamespace(id=row.floor_id, level_z_m=Decimal(0)),
                  2: SimpleNamespace(id=uuid.uuid4(), level_z_m=Decimal(3))}
        await service._persist_stair_sources(db, project, spec, floors, plans, [row])
        assert vars(row) == before
        db.add.assert_not_called()
        db.delete.assert_not_awaited()

    async def test_persist_rejects_wrong_floor_level_before_adding_stair(self):
        from app.services import brief_materialization as service
        project, spec = SimpleNamespace(id=uuid.uuid4()), SimpleNamespace(id=uuid.uuid4(), spec_json={})
        plans = service._plan_brief_stairs({}, 2, 3)
        floors = {1: SimpleNamespace(id=uuid.uuid4(), level_z_m=Decimal(0)),
                  2: SimpleNamespace(id=uuid.uuid4(), level_z_m=Decimal("3.2"))}
        db = self.db_for([])
        with pytest.raises(ValueError, match="disagrees with persisted floor levels"):
            await service._persist_stair_sources(db, project, spec, floors, plans, [])
        db.add.assert_not_called()
        db.flush.assert_not_awaited()

    @pytest.mark.parametrize("corners,expected_error", [
        ([(0, 0), (2, 0), (2, 2), (0, 2)], "overlaps stair"),
        ([(2.2, 0), (4.2, 0), (4.2, 2), (2.2, 2)], None),
    ])
    async def test_actual_persisted_room_clearance_not_planner_declaration(self, corners, expected_error):
        from app.services import brief_materialization as service
        room_id = uuid.uuid4()
        db = self.db_for([SimpleNamespace(room_id=room_id, x_m=x, y_m=y) for x, y in corners])
        reservations = service._stair_reservations(service._plan_brief_stairs({}, 2, 3), 1)
        floor = SimpleNamespace(id=uuid.uuid4(), floor_number=1)
        if expected_error:
            with pytest.raises(ValueError, match=expected_error):
                await service._assert_stair_room_clearance(db, floor, reservations)
        else:
            await service._assert_stair_room_clearance(db, floor, reservations)


class TestOpeningAssemblyMaterializationContract:
    """Source adapter checks, distinct from the real database suite below."""

    @staticmethod
    def selection(*, frame_face=32, frame_depth=88):
        from app.services.calculators.opening_layout import (
            OpeningAssemblyProfile, OpeningSectionAssemblyProfile,
        )
        return {"window": {
            "face": OpeningAssemblyProfile("selected-window-face", "window", frame_face,
                18, 36, 2, True, source_status="explicit_design_input",
                source_rule="test.explicit_spec/1").as_dict(),
            "section": OpeningSectionAssemblyProfile("selected-window-depth", "window",
                frame_depth, 38, 6, 7, "explicit_design_input", "test.explicit_spec/1").as_dict(),
        }}

    @classmethod
    def inputs(cls, *, protected_bathroom=False, frame_face=32, frame_depth=88):
        project = SimpleNamespace(id=uuid.uuid4())
        floor = SimpleNamespace(id=uuid.uuid4())
        spec = SimpleNamespace(id=uuid.uuid4(), spec_json={"catalog": {
            "opening_assemblies": {"value": cls.selection(frame_face=frame_face, frame_depth=frame_depth),
                                   "source": "user", "confidence": 1.0}}})
        rooms = [SimpleNamespace(id=uuid.uuid4(), name="Bedroom", room_type="bedroom",
            status="preliminary", source="ai", area_sqm=16),
            SimpleNamespace(id=uuid.uuid4(), name="Bathroom", room_type="bathroom",
                status="confirmed" if protected_bathroom else "preliminary", source="ai", area_sqm=5)]
        vertices, walls = [], []
        for room, corners in zip(rooms, [[(0, 0), (4, 0), (4, 4), (0, 4)],
                                        [(4.2, 0), (6.2, 0), (6.2, 2.5), (4.2, 2.5)]], strict=True):
            vertices.extend(SimpleNamespace(room_id=room.id, x_m=x, y_m=y,
                status="preliminary", source="ai") for x, y in corners)
            walls.extend(SimpleNamespace(id=uuid.uuid4(), room_id=room.id, segment_order=order,
                thickness_m=Decimal("0.12"), source_spec_id=uuid.uuid4(), status="preliminary",
                source="ai", is_exterior=True, adjacent_wall_segment_id=None,
                wall_type_code="wall_brick_150_nonbearing") for order in range(1, 5))
        old = [Opening(id=uuid.uuid4(), room_id=room.id, status="preliminary", source="ai",
            properties={"retained": room.name}) for room in rooms]
        results = []
        for rows in (rooms, vertices, walls, old):
            result = MagicMock()
            result.scalars.return_value.all.return_value = rows
            results.append(result)
        db = MagicMock()
        db.execute = AsyncMock(side_effect=results)
        db.flush, db.delete = AsyncMock(), AsyncMock()
        return db, project, floor, spec, walls, old

    @pytest.mark.parametrize("catalog", [[], "invalid", {"opening_assemblies": {"window": {"section": {}}}},
        {"opening_assemblies": {"window": {"catalog_code": "TEST", "catalog_sha256": "invalid"}}},
        {"opening_assemblies": {"window": {"catalog_code": "TEST", "catalog_sha256": "a" * 64, "face": {}}}},
    ])
    async def test_invalid_selection_is_rejected_before_materialization_queries(self, catalog):
        from app.services.calculators.opening_layout import OpeningAssemblyInputError
        db = MagicMock()
        db.execute = AsyncMock(side_effect=AssertionError("Preflight must reject before querying DB"))
        db.flush = AsyncMock()
        with pytest.raises(OpeningAssemblyInputError, match="assembly") as rejection:
            await materialize_brief_to_rooms(db=db, project=SimpleNamespace(id=uuid.uuid4()),
                project_spec=SimpleNamespace(id=uuid.uuid4(), spec_json={"catalog": catalog}))
        db.execute.assert_not_awaited()
        db.flush.assert_not_awaited()
        db.add.assert_not_called()
        assert str(rejection.value).startswith("NEEDS_ENGINEER_INPUT: ")

    @pytest.mark.parametrize("wrapped", [False, True])
    async def test_selected_profiles_persist_with_spec_lineage_and_missing_depth_stays_a_gap(self, wrapped):
        from app.services.brief_materialization import _refresh_preliminary_floor_openings
        db, project, floor, spec, _, old = self.inputs()
        selected = spec.spec_json["catalog"]["opening_assemblies"]["value"]["window"]
        if not wrapped:
            spec.spec_json["catalog"]["opening_assemblies"] = spec.spec_json["catalog"]["opening_assemblies"]["value"]
        before = deepcopy(spec.spec_json)
        await _refresh_preliminary_floor_openings(db=db, project=project, project_spec=spec,
            floor=floor, layout_variant="wet_core_left")
        added = [call.args[0] for call in db.add.call_args_list]
        assert {opening.opening_type for opening in added} == {"door", "window"}
        assert spec.spec_json == before
        assert {call.args[0].id for call in db.delete.call_args_list} == {opening.id for opening in old}
        for opening in added:
            assert opening.source_spec_id == spec.id and opening.design_run_id is None
            assert opening.status == "preliminary" and opening.source == "ai"
            if opening.opening_type == "window":
                assert opening.properties["assembly_profile"] == selected["face"]
                assert opening.properties["section_assembly_profile"] == selected["section"]
                assert opening.properties["assembly_input_ref"] == {"spec_id": str(spec.id),
                    "field_path": "catalog.opening_assemblies", "selection_key": "window"}
                ref = opening.properties["assembly_input_ref"]
                node = spec.spec_json
                for part in ref["field_path"].split("."):
                    node = node[part]
                if "value" in node:
                    node = node["value"]
                assert node[ref["selection_key"]] == selected
            else:
                assert "section_assembly_profile" not in opening.properties
                assert "assembly_input_ref" not in opening.properties

    async def test_host_fit_failure_preserves_all_existing_rows(self):
        from app.services.brief_materialization import _refresh_preliminary_floor_openings
        from app.services.calculators.opening_layout import OpeningAssemblyInputError
        db, project, floor, spec, walls, old = self.inputs(frame_depth=120)
        before = [dict(vars(wall)) for wall in walls]
        old_properties = [deepcopy(opening.properties) for opening in old]
        with pytest.raises(OpeningAssemblyInputError, match="host wall") as rejection:
            await _refresh_preliminary_floor_openings(db=db, project=project, project_spec=spec,
                floor=floor, layout_variant="wet_core_left")
        assert [vars(wall) for wall in walls] == before
        assert [opening.properties for opening in old] == old_properties
        db.delete.assert_not_awaited()
        db.flush.assert_not_awaited()
        db.add.assert_not_called()
        assert str(rejection.value).startswith("NEEDS_ENGINEER_INPUT: ")

    async def test_new_selection_does_not_revalidate_or_replace_protected_room_openings(self):
        from app.services.brief_materialization import _refresh_preliminary_floor_openings
        db, project, floor, spec, walls, old = self.inputs(protected_bathroom=True, frame_face=310)
        protected = old[1]
        before = deepcopy(protected.properties)
        protected_walls = [wall for wall in walls if wall.room_id == protected.room_id]
        before_walls = [dict(vars(wall)) for wall in protected_walls]
        await _refresh_preliminary_floor_openings(db=db, project=project, project_spec=spec,
            floor=floor, layout_variant="wet_core_left")
        assert protected.properties == before
        assert [vars(wall) for wall in protected_walls] == before_walls
        assert protected not in [call.args[0] for call in db.delete.call_args_list]
        added = [call.args[0] for call in db.add.call_args_list]
        assert added and all(opening.room_id != protected.room_id for opening in added)

    @classmethod
    def catalog_data(cls, *, frame_depth=88):
        return {
            "schema": "scaffold.catalog_opening_assembly/1",
            "opening_type": "window", "opening_subtypes": ["sliding"],
            "version": "test-design-v1", "source_ref": "scaffold://tests/owned-joinery/v1",
            "selection": cls.selection(frame_depth=frame_depth)["window"],
            "aperture_limits_mm": {"width_min": 500, "width_max": 2000,
                                   "height_min": 500, "height_max": 2000},
        }

    @classmethod
    def catalog_inputs(cls, *, wrapped=True):
        db, project, floor, spec, walls, old = cls.inputs()
        data = cls.catalog_data()
        digest = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                          allow_nan=False).encode()).hexdigest()
        entry = SimpleNamespace(id=uuid.uuid4(), code="TEST-OWNED-WINDOW-V1",
            kind="opening_assembly", unit="set", discipline="architectural", is_active=True,
            data=data)
        reference = {"catalog_code": entry.code, "catalog_sha256": digest}
        value = {"window": reference}
        spec.spec_json["catalog"]["opening_assemblies"] = (
            {"value": value, "source": "user", "confidence": 1.0} if wrapped else value)
        result = MagicMock()
        result.scalars.return_value.all.return_value = [entry]
        db.execute.side_effect = [result, *list(db.execute.side_effect)]
        return db, project, floor, spec, walls, old, entry, reference

    @pytest.mark.parametrize("wrapped", [False, True])
    async def test_catalog_selection_is_pinned_and_persisted_before_renderer(self, wrapped):
        from app.services.brief_materialization import _refresh_preliminary_floor_openings
        db, project, floor, spec, _, _, entry, reference = self.catalog_inputs(wrapped=wrapped)
        before = deepcopy(spec.spec_json)
        await _refresh_preliminary_floor_openings(db=db, project=project, project_spec=spec,
            floor=floor, layout_variant="wet_core_left")
        added = [call.args[0] for call in db.add.call_args_list]
        windows = [row for row in added if row.opening_type == "window"]
        assert windows and all(row.catalog_ref == entry.code for row in windows)
        for row in windows:
            assert row.properties["assembly_profile"] == entry.data["selection"]["face"]
            assert row.properties["section_assembly_profile"] == entry.data["selection"]["section"]
            assert row.properties["assembly_catalog_ref"] == {
                "catalog_entry_id": str(entry.id), "code": entry.code,
                "data_sha256": reference["catalog_sha256"], "version": entry.data["version"],
                "source_ref": entry.data["source_ref"], "opening_subtypes": ["sliding"],
                "aperture_limits_mm": entry.data["aperture_limits_mm"],
            }
            assert row.properties["assembly_input_ref"]["selection_key"] == "window"
        assert all(row.catalog_ref is None for row in added if row.opening_type == "door")
        assert spec.spec_json == before
        frozen = deepcopy(windows[0].properties)
        entry.data["selection"]["section"]["frame_depth_mm"] = 999
        entry.data["aperture_limits_mm"]["width_min"] = 999
        assert windows[0].properties == frozen
        assert db.execute.await_count == 5  # One batch catalog query, then floor source queries.

    @pytest.mark.parametrize("corruption,reason", [
        ("missing", "not found"), ("inactive", "inactive"), ("wrong_kind", "wrong kind"),
        ("checksum", "checksum differs"), ("missing_depth", "physical depth is missing"),
        ("missing_source", "version/source is missing"), ("subtype", "subtype does not match"),
        ("aperture_range", "aperture range does not fit"),
    ])
    async def test_catalog_selection_rejects_drift_or_unsupported_product_without_deleting_openings(self, corruption, reason):
        from app.services.brief_materialization import _refresh_preliminary_floor_openings
        from app.services.calculators.opening_layout import OpeningAssemblyInputError
        db, project, floor, spec, walls, old, entry, reference = self.catalog_inputs()
        if corruption == "missing":
            result = MagicMock()
            result.scalars.return_value.all.return_value = []
            db.execute.side_effect = [result, *list(db.execute.side_effect)[1:]]
        elif corruption == "inactive":
            entry.is_active = False
        elif corruption == "wrong_kind":
            entry.kind = "cable"
        elif corruption == "checksum":
            entry.data["version"] = "mutated-without-new-selection"
        else:
            if corruption == "missing_depth":
                entry.data["selection"].pop("section")
            elif corruption == "missing_source":
                entry.data["source_ref"] = ""
            elif corruption == "subtype":
                entry.data["opening_subtypes"] = ["tilt_and_slide"]
            elif corruption == "aperture_range":
                entry.data["aperture_limits_mm"]["width_min"] = 1000
            reference["catalog_sha256"] = hashlib.sha256(json.dumps(entry.data,
                sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        old_walls, old_properties = [dict(vars(row)) for row in walls], [deepcopy(row.properties) for row in old]
        with pytest.raises(OpeningAssemblyInputError, match=reason) as rejection:
            await _refresh_preliminary_floor_openings(db=db, project=project, project_spec=spec,
                floor=floor, layout_variant="wet_core_left")
        assert [vars(row) for row in walls] == old_walls
        assert [row.properties for row in old] == old_properties
        db.delete.assert_not_awaited()
        db.flush.assert_not_awaited()
        db.add.assert_not_called()
        assert str(rejection.value).startswith("NEEDS_ENGINEER_INPUT: ")


class TestRoofMaterializationContract:
    """In-memory adapter contracts; not a substitute for the DB suite below."""

    @staticmethod
    def inputs(*, protected_vertex: bool = False, protected_plane: bool = False):
        project = SimpleNamespace(id=uuid.uuid4())
        spec = SimpleNamespace(id=uuid.uuid4(), spec_json={"roof": {"type": "hip_roof", "slope": 30.0, "overhang_m": 0.0}})
        plane = SimpleNamespace(id=uuid.uuid4(), source="engineer" if protected_plane else "ai", status="preliminary", design_run_id=None, properties={}, source_spec_id=uuid.uuid4())
        vertices = [SimpleNamespace(vertex_order=i, source="engineer" if protected_vertex and i == 1 else "ai", status="preliminary", x_m=Decimal("1"), y_m=Decimal("2"), z_m=Decimal("3")) for i in range(1, 5)]
        plane_result, vertices_result = MagicMock(), MagicMock()
        plane_result.scalars.return_value.first.return_value = plane
        vertices_result.scalars.return_value.all.return_value = vertices
        db = MagicMock()
        carport_result = MagicMock()
        carport_result.scalars.return_value.first.return_value = None
        db.execute = AsyncMock(side_effect=[plane_result, vertices_result, carport_result])
        db.flush = AsyncMock()
        return db, project, spec, plane, vertices

    @pytest.mark.parametrize("protected_vertex,protected_plane", [(True, False), (False, True)])
    async def test_protected_roof_returns_before_mutating_any_part(self, monkeypatch, protected_vertex, protected_plane):
        from app.services import brief_materialization as service
        db, project, spec, plane, vertices = self.inputs(protected_vertex=protected_vertex, protected_plane=protected_plane)
        old_plane = dict(vars(plane))
        old_vertices = [dict(vars(vertex)) for vertex in vertices]
        extent = AsyncMock(return_value=(0, 0, 10, 6))
        monkeypatch.setattr(service, "_project_wall_extent", extent)
        await service._ensure_roof_plane(db, project, spec, 2, None)
        assert vars(plane) == old_plane
        assert [vars(vertex) for vertex in vertices] == old_vertices
        extent.assert_not_awaited()
        db.add.assert_not_called()

    async def test_persists_solved_faces_and_preserves_explicit_zero_overhang(self, monkeypatch):
        from app.services import brief_materialization as service
        db, project, spec, plane, vertices = self.inputs()
        monkeypatch.setattr(service, "_project_wall_extent", AsyncMock(return_value=(0, 0, 10, 6)))
        await service._ensure_roof_plane(db, project, spec, 2, None)
        assert float(plane.overhang_m) == 0.0
        solved = plane.properties["solved_geometry"]
        assert len(solved["faces"]) == 4
        assert solved["plan_area_m2"] == pytest.approx(60.0)
        assert float(plane.ridge_elevation_m) * 1000 == pytest.approx(solved["ridge_elevation_mm"], abs=0.5)
        assert "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT" in plane.properties["gaps"]
        assert plane.properties["source_ref"]["spec_id"] == str(spec.id)
        assert plane.properties["input_provenance"]["overhang_m"]["status"] == "explicit_design_input"
        assert [float(vertex.x_m) for vertex in vertices] == [0, 10, 10, 0]
        assert not plane.properties.get("downspout_positions")
        trim = plane.properties["edge_trim"]
        assert trim["fascia_drop_mm"] == 200
        assert trim["source_status"] == "profile_default"
        assert plane.properties["input_provenance"]["fascia_drop_mm"]["profile_id"] == trim["profile_id"]
        assert trim["roof_geometry_sha256"] == solved["geometry_sha256"]
        assert "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT" in plane.properties["gaps"]

    @pytest.mark.parametrize("drop", [180, 320])
    async def test_explicit_fascia_drop_is_frozen_before_rendering(self, monkeypatch, drop):
        from app.services import brief_materialization as service
        db, project, spec, plane, _ = self.inputs()
        spec.spec_json["roof"]["fascia_drop_mm"] = {"value": drop, "source": "engineer"}
        monkeypatch.setattr(service, "_project_wall_extent", AsyncMock(return_value=(0, 0, 10, 6)))
        await service._ensure_roof_plane(db, project, spec, 2, None)
        assert plane.properties["edge_trim"]["fascia_drop_mm"] == drop
        assert plane.properties["edge_trim"]["quantities"]["fascia_face_area_m2"] == pytest.approx(32*drop/1000)
        assert plane.properties["input_provenance"]["fascia_drop_mm"]["status"] == "explicit_design_input"

    async def test_invalid_fascia_preserves_existing_aggregate(self, monkeypatch):
        from app.services import brief_materialization as service
        db, project, spec, plane, vertices = self.inputs()
        spec.spec_json["roof"]["fascia_drop_mm"] = -50
        old_plane, old_vertices = dict(vars(plane)), [dict(vars(vertex)) for vertex in vertices]
        monkeypatch.setattr(service, "_project_wall_extent", AsyncMock(return_value=(0, 0, 10, 6)))
        with pytest.raises(ValueError, match="fascia"):
            await service._ensure_roof_plane(db, project, spec, 2, None)
        assert vars(plane) == old_plane
        assert [vars(vertex) for vertex in vertices] == old_vertices
        db.flush.assert_not_awaited()

    async def test_invalid_input_does_not_partially_rebase_existing_roof(self, monkeypatch):
        from app.services import brief_materialization as service
        db, project, spec, plane, vertices = self.inputs()
        spec.spec_json["roof"]["slope"] = "unknown"
        old_plane, old_vertices = dict(vars(plane)), [dict(vars(vertex)) for vertex in vertices]
        monkeypatch.setattr(service, "_project_wall_extent", AsyncMock(return_value=(0, 0, 10, 6)))
        with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT"):
            await service._ensure_roof_plane(db, project, spec, 2, None)
        assert vars(plane) == old_plane
        assert [vars(vertex) for vertex in vertices] == old_vertices

    @pytest.mark.parametrize("overrides", [
        {"overhang_m": 9.9996},
        {"footprint_mm": [[999999999.96, 0], [1000009999.96, 0], [1000009999.96, 6000], [999999999.96, 6000]]},
        {"slope": 0.004},
        {"slope": 89.9996, "footprint_mm": [[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01]]},
    ])
    async def test_rounded_storage_overflow_rejected_before_mutating_roof(self, monkeypatch, overrides):
        from app.services import brief_materialization as service
        from app.services.calculators.roof_geometry import RoofGeometryInputError

        db, project, spec, plane, vertices = self.inputs()
        spec.spec_json["roof"].update(overrides)
        old_plane, old_vertices = dict(vars(plane)), [dict(vars(vertex)) for vertex in vertices]
        monkeypatch.setattr(service, "_project_wall_extent", AsyncMock(return_value=(0, 0, 10, 6)))
        with pytest.raises(RoofGeometryInputError, match="persisted numeric range"):
            await service._ensure_roof_plane(db, project, spec, 2, None)
        assert vars(plane) == old_plane
        assert [vars(vertex) for vertex in vertices] == old_vertices
        db.flush.assert_not_awaited()


# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def test_project(test_session: AsyncSession) -> Project:
    """Create a minimal project for testing. Includes a real User for FK."""
    user = User(
        id=uuid.uuid4(),
        email=f"mat-test-{uuid.uuid4().hex[:8]}@scaffold.test",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
        display_name="Materialization Test User",
        is_active=True,
        is_superuser=False,
    )
    test_session.add(user)
    await test_session.flush()

    project = Project(
        id=uuid.uuid4(),
        owner_id=user.id,
        code=f"test-{uuid.uuid4().hex[:8]}",
        name="Test Materialization Project",
        status="draft",
    )
    test_session.add(project)
    await test_session.flush()
    return project


@pytest_asyncio.fixture
async def test_spec_2floor(
    test_session: AsyncSession, test_project: Project
) -> ProjectSpec:
    """Create a 2-floor ProjectSpec."""
    spec = ProjectSpec(
        id=uuid.uuid4(),
        project_id=test_project.id,
        version=1,
        status="draft",
        lod_level=100,
        spec_json={
            "program": {
                "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
                "bedroom_count": {"value": 3, "source": "user", "confidence": 1.0},
                "bathroom_count": {"value": 2, "source": "user", "confidence": 1.0},
            },
            "site": {
                "car_count": {"value": 1, "source": "user", "confidence": 1.0},
                "area_sqw": {"value": 80, "source": "user", "confidence": 1.0},
                "front_orientation": {
                    "value": "south",
                    "source": "user",
                    "confidence": 1.0,
                },
            },
            "roof": {
                "type": {"value": "hip_roof", "source": "user", "confidence": 1.0},
                "slope": {"value": 28, "source": "user", "confidence": 1.0},
                "material": {"value": "concrete_tile", "source": "user", "confidence": 1.0},
                "overhang_m": {"value": 0.45, "source": "user", "confidence": 1.0},
            },
        },
        source_type="brief_mode",
        created_by=test_project.owner_id,
        is_latest=True,
    )
    test_session.add(spec)
    await test_session.flush()
    return spec


@pytest_asyncio.fixture
async def test_spec_1floor(
    test_session: AsyncSession, test_project: Project
) -> ProjectSpec:
    """Create a 1-floor ProjectSpec."""
    spec = ProjectSpec(
        id=uuid.uuid4(),
        project_id=test_project.id,
        version=2,
        status="draft",
        lod_level=100,
        spec_json={
            "program": {
                "floor_count": {"value": 1, "source": "user", "confidence": 1.0},
                "bedroom_count": {"value": 2, "source": "user", "confidence": 1.0},
                "bathroom_count": {"value": 1, "source": "user", "confidence": 1.0},
            },
            "site": {
                "car_count": {"value": 0, "source": "user", "confidence": 1.0},
                "area_sqw": {"value": 50, "source": "user", "confidence": 1.0},
                "front_orientation": {
                    "value": "north",
                    "source": "user",
                    "confidence": 1.0,
                },
            },
        },
        source_type="brief_mode",
        created_by=test_project.owner_id,
        is_latest=True,
    )
    test_session.add(spec)
    await test_session.flush()
    return spec


# ── Tests ────────────────────────────────────────────────────────────────────


class TestBriefMaterialization:
    """Suite: materialize_brief_to_rooms() behaviour."""

    async def test_protected_nullable_opening_subtype_survives_real_database_replay(
        self, auto_apply_migrations, test_session: AsyncSession, test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
        openings = (await test_session.execute(select(Opening).where(
            Opening.project_id == test_project.id, Opening.opening_type == "window")
            .order_by(Opening.id))).scalars().all()
        assert openings
        for opening in openings:
            opening.opening_subtype = None
            opening.source, opening.status = "engineer", "confirmed"
        await test_session.flush()
        fields = ("id", "room_id", "wall_segment_id", "floor_id", "opening_type", "opening_subtype",
                  "width_m", "height_m", "sill_height_m", "position_along_wall_m", "source", "status")
        before = deepcopy([tuple(getattr(opening, key) for key in fields) for opening in openings])
        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
        for opening in openings:
            await test_session.refresh(opening)
        assert [tuple(getattr(opening, key) for key in fields) for opening in openings] == before

    async def test_actual_missing_stair_floor_level_rejects_before_opening_replacement(
        self, auto_apply_migrations, test_session: AsyncSession, test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        from app.services.brief_materialization import _refresh_preliminary_floor_openings
        from app.services.calculators.opening_layout import OpeningAssemblyInputError
        from app.services.calculators.layout_engine import select_layout_variant

        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
        floor = (await test_session.execute(select(Floor).where(
            Floor.project_id == test_project.id, Floor.floor_number == 1))).scalar_one()
        stairs = list((await test_session.execute(select(StairShaft).where(
            StairShaft.project_id == test_project.id))).scalars().all())
        assert stairs
        rows = list((await test_session.execute(select(Opening).where(
            Opening.floor_id == floor.id).order_by(Opening.id))).scalars().all())
        assert rows
        before = [(row.id, row.wall_segment_id, row.width_m, row.height_m, row.position_along_wall_m) for row in rows]
        floor.level_z_m = None
        await test_session.flush()
        with pytest.raises(OpeningAssemblyInputError, match="stair passage requires source floor level"):
            await _refresh_preliminary_floor_openings(db=test_session, project=test_project,
                project_spec=test_spec_2floor, floor=floor, stair_sources=stairs,
                layout_variant=select_layout_variant(test_spec_2floor.spec_json, test_project.id))
        retained = list((await test_session.execute(select(Opening).where(
            Opening.floor_id == floor.id).order_by(Opening.id))).scalars().all())
        assert [(row.id, row.wall_segment_id, row.width_m, row.height_m, row.position_along_wall_m)
                for row in retained] == before
        assert floor.level_z_m is None

    async def test_owned_opening_selection_survives_database_and_frozen_run(
        self, auto_apply_migrations, test_session: AsyncSession, test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        from app.services.architecture_snapshot import (
            ARCHITECTURE_SNAPSHOT_KEY, build_architecture_geometry_snapshot,
            load_architecture_geometry_snapshot, load_architecture_ancillary_geometry,
        )
        from sqlalchemy.orm import selectinload

        async def rows():
            rooms = list((await test_session.execute(select(Room)
                .where(Room.project_id == test_project.id).options(selectinload(Room.floor))
                .execution_options(populate_existing=True))).scalars().all())
            geometry = {}
            for name, model in (("boundaries", RoomBoundaryVertex), ("walls", WallSegment), ("openings", Opening)):
                geometry[name] = list((await test_session.execute(select(model)
                    .where(model.project_id == test_project.id, model.design_run_id.is_(None))
                    .execution_options(populate_existing=True))).scalars().all())
            return rooms, geometry

        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
        _, legacy = await rows()
        def aperture_signature(items):
            return sorted((str(row.room_id), str(row.wall_segment_id), row.opening_type,
                row.width_m, row.height_m, row.sill_height_m, row.position_along_wall_m) for row in items)
        before = aperture_signature(legacy["openings"])
        assert all("section_assembly_profile" not in row.properties for row in legacy["openings"])
        selection = TestOpeningAssemblyMaterializationContract.selection()
        test_spec_2floor.spec_json = {**deepcopy(test_spec_2floor.spec_json), "catalog": {
            "opening_assemblies": {"value": selection, "source": "user", "confidence": 1.0}}}
        await test_session.flush()
        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
        await test_session.flush()
        room_rows, selected = await rows()
        assert aperture_signature(selected["openings"]) == before
        assert all(row.properties["section_assembly_profile"] == selection["window"]["section"]
            for row in selected["openings"] if row.opening_type == "window")
        from app.models.catalog import CatalogEntry
        entry = CatalogEntry(id=uuid.uuid4(), kind="opening_assembly", code=f"TEST-JOINERY-{uuid.uuid4().hex}",
            name="Controlled DB joinery selection", unit="set", discipline="architectural", is_active=True,
            data=TestOpeningAssemblyMaterializationContract.catalog_data())
        test_session.add(entry)
        await test_session.flush()
        def pinned_reference(data):
            return {"window": {"catalog_code": entry.code, "catalog_sha256": hashlib.sha256(
                json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()}}
        test_spec_2floor.spec_json = {**deepcopy(test_spec_2floor.spec_json), "catalog": {
            "opening_assemblies": {"value": pinned_reference(entry.data), "source": "user", "confidence": 1.0}}}
        await test_session.flush()
        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
        await test_session.flush()
        room_rows, selected = await rows()
        assert aperture_signature(selected["openings"]) == before
        assert all(row.catalog_ref == entry.code and row.properties["assembly_catalog_ref"]["catalog_entry_id"] == str(entry.id)
            for row in selected["openings"] if row.opening_type == "window")
        run_id = uuid.uuid4()
        ancillary = await load_architecture_ancillary_geometry(test_session,
            project_id=test_project.id, spec_id=test_spec_2floor.id)
        payload = build_architecture_geometry_snapshot(project_id=test_project.id, spec_id=test_spec_2floor.id,
            design_run_id=run_id, rooms=room_rows, **selected, ancillary_geometry=ancillary,
            lineage_by_room={room.id: "baseline_room_unit" for room in room_rows})
        restored = load_architecture_geometry_snapshot({ARCHITECTURE_SNAPSHOT_KEY: payload},
            project_id=test_project.id, spec_id=test_spec_2floor.id, design_run_id=run_id)
        assert restored is not None
        passages = [row for row in restored.openings if row.opening_subtype == "stair_passage"]
        assert len(passages) == 2
        expected_passages = {str(row.id): row.properties for row in selected["openings"]
            if row.opening_subtype == "stair_passage"}
        assert {str(row.id): row.properties for row in passages} == expected_passages
        missing_destination = deepcopy(payload)
        missing_destination["ancillary_geometry"]["stair_shafts"] = []
        with pytest.raises(ValueError, match="STAIR_ACCESS_SOURCE"):
            load_architecture_geometry_snapshot({ARCHITECTURE_SNAPSHOT_KEY: missing_destination},
                project_id=test_project.id, spec_id=test_spec_2floor.id, design_run_id=run_id)
        frozen = deepcopy(payload)
        entry.data = TestOpeningAssemblyMaterializationContract.catalog_data(frame_depth=96)
        await test_session.flush()
        from app.services.calculators.opening_layout import OpeningAssemblyInputError
        with pytest.raises(OpeningAssemblyInputError, match="catalog checksum differs"):
            await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
        _, unchanged = await rows()
        assert aperture_signature(unchanged["openings"]) == before
        assert all(row.properties["section_assembly_profile"] == selection["window"]["section"]
            for row in unchanged["openings"] if row.opening_type == "window")
        test_spec_2floor.spec_json = {**deepcopy(test_spec_2floor.spec_json), "catalog": {
            "opening_assemblies": {"value": pinned_reference(entry.data), "source": "user", "confidence": 1.0}}}
        await test_session.flush()
        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_2floor)
        await test_session.flush()
        _, next_rows = await rows()
        assert all(row.properties["section_assembly_profile"] == entry.data["selection"]["section"]
            for row in next_rows["openings"] if row.opening_type == "window")
        assert payload == frozen
        assert all(row.properties["section_assembly_profile"] == selection["window"]["section"]
            for row in restored.openings if row.opening_type == "window")
        assert all(row.design_run_id == run_id and row.source_spec_id == test_spec_2floor.id
            for row in restored.openings)

    async def test_creates_floors(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Should create 2 Floor rows for a 2-floor spec."""
        summary = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        assert summary.floors_created == 2
        assert summary.rooms_created > 0

        # Verify floors in DB
        stmt = (
            select(Floor)
            .where(Floor.project_id == test_project.id)
            .order_by(Floor.floor_number)
        )
        result = await test_session.execute(stmt)
        floors = result.scalars().all()

        assert len(floors) == 2
        assert floors[0].floor_number == 1
        assert floors[0].name == "Ground Floor"
        assert floors[0].status == "preliminary"
        assert floors[0].source_spec_id == test_spec_2floor.id

        assert floors[1].floor_number == 2
        assert floors[1].name == "Floor 2"
        assert floors[1].status == "preliminary"

    async def test_creates_rooms(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Should create Room rows for each floor."""
        summary = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        assert summary.rooms_created > 0

        # Verify rooms in DB
        stmt = (
            select(Room)
            .where(Room.project_id == test_project.id)
            .order_by(Room.sort_order)
        )
        result = await test_session.execute(stmt)
        rooms = result.scalars().all()

        assert len(rooms) > 0

        # Check room properties on first room
        first = rooms[0]
        assert first.status == "preliminary"
        assert first.source == "ai"
        assert first.source_spec_id == test_spec_2floor.id
        assert first.source_mapping_run_id is None

        # Check that room types are populated correctly
        room_types = {r.room_type for r in rooms}
        assert "living_room" in room_types
        assert "bedroom" in room_types
        assert "bathroom" in room_types
        assert sum(room.room_type == "bedroom" for room in rooms) == 3
        assert sum(room.room_type == "bathroom" for room in rooms) == 2
        assert sum(room.room_type == "parking" for room in rooms) == 1

        stairs = list((await test_session.execute(select(StairShaft).where(
            StairShaft.project_id == test_project.id, StairShaft.design_run_id.is_(None),
        ))).scalars().all())
        assert len(stairs) == 1
        stair = stairs[0]
        assert stair.source_spec_id == test_spec_2floor.id
        solved = stair.properties["stair_geometry"]
        assert len(solved["flights"]) == 2
        assert solved["flights"][-1]["end_level_mm"] == 3000
        assert solved["headroom"]["status"] == "needs_data"
        # The clear stair and the framed opening are separate dimensions.
        profile = solved["profile"]
        clear_width = 2 * profile["clear_width_mm"] + profile["flight_gap_mm"]
        clear_length = (
            profile["forecourt_depth_mm"]
            + (len(solved["flights"][0]["risers"]) - 1) * solved["net_going_mm"]
            + profile["landing_depth_mm"]
        )
        assert (clear_width, clear_length) == (2200, 4080)
        edge = profile["framing_edge_allowance_mm"] + 2 * profile["guard_post_setback_mm"]
        assert edge == 160
        opening = solved["reservation_mm"]
        assert (opening["width"], opening["length"]) == (clear_width + 2 * edge, clear_length + edge)
        assert (stair.width_m * 1000, stair.length_m * 1000) == (opening["width"], opening["length"])

        # Verify geometry elements
        # Room boundaries
        stmt_rbv = select(RoomBoundaryVertex).where(
            RoomBoundaryVertex.project_id == test_project.id
        )
        res_rbv = await test_session.execute(stmt_rbv)
        vertices = res_rbv.scalars().all()
        assert len(vertices) == len(rooms) * 4  # 4 vertices per room

        # Wall segments
        stmt_ws = select(WallSegment).where(WallSegment.project_id == test_project.id)
        res_ws = await test_session.execute(stmt_ws)
        walls = res_ws.scalars().all()
        stair_walls = [wall for wall in walls if wall.wall_type_code == "stairwell_exterior_enclosure"]
        assert {wall.floor_id for wall in stair_walls} == {room.floor_id for room in rooms}
        assert all(wall.is_exterior for wall in stair_walls)
        assert Counter(wall.room_id for wall in walls if wall not in stair_walls) == {
            room.id: 4 for room in rooms
        }

        # Openings
        stmt_op = select(Opening).where(Opening.project_id == test_project.id)
        res_op = await test_session.execute(stmt_op)
        openings = res_op.scalars().all()
        assert openings
        doors = [opening for opening in openings if opening.opening_type == "door"]
        windows = [opening for opening in openings if opening.opening_type == "window"]
        assert doors
        assert windows
        wall_by_id = {wall.id: wall for wall in walls}
        assert all(opening.wall_segment_id in wall_by_id for opening in openings)
        assert all(
            opening.connects_to_room_id is not None
            or opening.opening_subtype == "entry_single_swing"
            for opening in doors
        )
        assert all(wall_by_id[window.wall_segment_id].is_exterior for window in windows)
        passages = [opening for opening in openings if opening.opening_subtype == "stair_passage"]
        assert len(passages) == 2 and len({opening.floor_id for opening in passages}) == 2
        cased = [opening for opening in openings if opening.opening_subtype == "cased_opening"]
        assert cased and all(opening.opening_type == "opening" and opening.connects_to_room_id is not None
                             for opening in cased)
        carport_edges = [opening for opening in openings
                         if opening.opening_subtype in {"vehicle_open_front", "carport_open_side"}]
        assert len(openings) == len(doors) + len(windows) + len(passages) + len(cased) + len(carport_edges)
        for opening in doors:
            assert opening.properties["source_rule"] == (
                "brief_room_public_topology_entry_v2" if opening.opening_subtype == "entry_single_swing"
                else "brief_room_public_topology_v2")
        assert all(opening.properties["source_rule"] == "brief_room_public_topology_v2" for opening in windows)
        from app.services.calculators.opening_layout import validate_opening_assembly
        assert all(validate_opening_assembly(opening.properties["assembly_profile"], opening.opening_type)
                   for opening in [*doors, *windows])
        for opening in passages:
            metadata = opening.properties["stair_access"]
            host = wall_by_id[opening.wall_segment_id]
            assert opening.opening_type == "opening" and opening.connects_to_room_id is None
            assert opening.properties["source_rule"] == "SCAFFOLD-PUBLIC-STAIR-PASSAGE/1"
            assert metadata["schema"] == "scaffold.stair_access_opening/1"
            assert metadata["stair_shaft_id"] == str(stair.id)
            assert metadata["stair_geometry_sha256"] == solved["geometry_sha256"]
            assert metadata["served_floor_id"] == str(opening.floor_id)
            assert opening.width_m*1000 == solved["profile"]["clear_width_mm"]
            assert opening.height_m == host.height_m and opening.sill_height_m == 0
            assert "assembly_profile" not in opening.properties and opening.catalog_ref is None

    async def test_room_program_changes_with_brief_counts_without_stale_rows(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_1floor: ProjectSpec,
    ) -> None:
        test_spec_1floor.spec_json["site"].update({
            "area_sqw": {"value": 150, "source": "user", "confidence": 1.0},
            "plot_width_m": {"value": 20, "source": "user", "confidence": 1.0},
            "plot_depth_m": {"value": 30, "source": "user", "confidence": 1.0},
        })
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        first_result = await test_session.execute(
            select(Room).where(Room.project_id == test_project.id)
        )
        first_rooms = list(first_result.scalars().all())
        assert sum(room.room_type == "bedroom" for room in first_rooms) == 2
        assert sum(room.room_type == "bathroom" for room in first_rooms) == 1
        assert not any(room.room_type == "parking" for room in first_rooms)

        test_spec_1floor.spec_json["program"]["bedroom_count"]["value"] = 4
        test_spec_1floor.spec_json["program"]["bathroom_count"]["value"] = 2
        test_spec_1floor.spec_json["site"]["car_count"]["value"] = 2
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        second_result = await test_session.execute(
            select(Room).where(Room.project_id == test_project.id)
        )
        second_rooms = list(second_result.scalars().all())
        assert sum(room.room_type == "bedroom" for room in second_rooms) == 4
        assert sum(room.room_type == "bathroom" for room in second_rooms) == 2
        parking = [room for room in second_rooms if room.room_type == "parking"]
        assert len(parking) == 1
        assert float(parking[0].width_m) == 6.0

    async def test_layout_variant_moves_preliminary_rooms_without_overlap(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_1floor: ProjectSpec,
    ) -> None:
        test_spec_1floor.spec_json["program"]["layout_variant"] = {
            "value": "wet_core_left",
            "source": "user",
            "confidence": 1.0,
        }
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        left_result = await test_session.execute(
            select(RoomBoundaryVertex)
            .where(RoomBoundaryVertex.project_id == test_project.id)
            .order_by(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order)
        )
        left_vertices = list(left_result.scalars().all())
        left_by_room: dict[uuid.UUID, list[tuple[float, float]]] = {}
        for vertex in left_vertices:
            left_by_room.setdefault(vertex.room_id, []).append(
                (float(vertex.x_m), float(vertex.y_m))
            )

        spec_v2 = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=3,
            status="draft",
            lod_level=100,
            spec_json={
                **test_spec_1floor.spec_json,
                "program": {
                    **test_spec_1floor.spec_json["program"],
                    "layout_variant": {
                        "value": "wet_core_right",
                        "source": "user",
                        "confidence": 1.0,
                    },
                },
            },
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_v2)
        await test_session.flush()
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=spec_v2,
        )
        right_result = await test_session.execute(
            select(RoomBoundaryVertex)
            .where(RoomBoundaryVertex.project_id == test_project.id)
            .order_by(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order)
        )
        right_vertices = list(right_result.scalars().all())
        right_by_room: dict[uuid.UUID, list[tuple[float, float]]] = {}
        for vertex in right_vertices:
            right_by_room.setdefault(vertex.room_id, []).append(
                (float(vertex.x_m), float(vertex.y_m))
            )

        assert left_by_room.keys() == right_by_room.keys()
        rooms_result = await test_session.execute(
            select(Room).where(Room.project_id == test_project.id)
        )
        bathroom_ids = {
            room.id
            for room in rooms_result.scalars().all()
            if room.room_type in {"bathroom", "toilet", "wc", "restroom"}
        }
        assert bathroom_ids
        for side, boundaries in (("left", left_by_room), ("right", right_by_room)):
            all_x = [x for points in boundaries.values() for x, _ in points]
            center_x = (min(all_x) + max(all_x)) / 2
            for room_id in bathroom_ids:
                room_x = [x for x, _ in boundaries[room_id]]
                room_center = (min(room_x) + max(room_x)) / 2
                if side == "left":
                    assert room_center < center_x
                else:
                    assert room_center > center_x
        assert any(
            left_by_room[room_id] != right_by_room[room_id] for room_id in left_by_room
        )
        rectangles = []
        for points in right_by_room.values():
            xs = [point[0] for point in points]
            ys = [point[1] for point in points]
            rectangles.append((min(xs), min(ys), max(xs), max(ys)))
        for index, first in enumerate(rectangles):
            for second in rectangles[index + 1 :]:
                assert (
                    first[2] <= second[0]
                    or second[2] <= first[0]
                    or first[3] <= second[1]
                    or second[3] <= first[1]
                )

    @pytest.mark.parametrize("initial_variant,target_variant", [
        ("wet_core_left", "wet_core_left"),
        ("wet_core_left", "wet_core_right"),
        ("wet_core_right", "wet_core_left"),
        ("wet_core_right", "wet_core_right"),
    ])
    async def test_confirmed_wall_protects_the_whole_room_geometry_unit(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_1floor: ProjectSpec,
        initial_variant: str,
        target_variant: str,
        tmp_path,
    ) -> None:
        initial_spec = deepcopy(test_spec_1floor.spec_json)
        initial_spec["program"]["layout_variant"] = {
            "value": initial_variant, "source": "user", "confidence": 1.0,
        }
        test_spec_1floor.spec_json = initial_spec
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        room_result = await test_session.execute(
            select(Room)
            .where(Room.project_id == test_project.id)
            .order_by(Room.sort_order)
        )
        room = room_result.scalars().first()
        assert room is not None
        wall_result = await test_session.execute(
            select(WallSegment)
            .where(WallSegment.room_id == room.id)
            .order_by(WallSegment.segment_order)
        )
        wall = wall_result.scalars().first()
        assert wall is not None
        wall.status = "confirmed"
        wall.source = "engineer"
        vertex_result = await test_session.execute(
            select(RoomBoundaryVertex)
            .where(RoomBoundaryVertex.room_id == room.id)
            .order_by(RoomBoundaryVertex.vertex_order)
        )
        before = [
            (float(vertex.x_m), float(vertex.y_m))
            for vertex in vertex_result.scalars().all()
        ]

        await test_session.flush()

        async def actual_state():
            models = (Room, RoomBoundaryVertex, WallSegment, Opening)
            state = {}
            for model in models:
                clause = model.id == room.id if model is Room else model.room_id == room.id
                rows = (await test_session.execute(select(model).where(clause))).scalars().all()
                state[model.__name__] = sorted(json.dumps({column.key: getattr(row, column.key)
                    for column in model.__table__.columns}, sort_keys=True, default=str) for row in rows)
            return state

        protected_before = await actual_state()
        assert len(protected_before["Room"]) == 1
        assert len(protected_before["RoomBoundaryVertex"]) == len(protected_before["WallSegment"]) == 4
        assert protected_before["Opening"]
        target_spec = deepcopy(test_spec_1floor.spec_json)
        target_spec["program"]["layout_variant"] = {
            "value": target_variant,
            "source": "user",
            "confidence": 1.0,
        }
        test_spec_1floor.spec_json = target_spec
        await test_session.flush()
        dimensions_before = {row.room_code: (row.width_m, row.length_m, row.area_sqm)
            for row in (await test_session.execute(select(Room).where(Room.project_id == test_project.id))).scalars()}
        await materialize_brief_to_rooms(
            db=test_session, project=test_project, project_spec=test_spec_1floor)
        await test_session.flush()
        assert await actual_state() == protected_before
        dimensions_after = {row.room_code: (row.width_m, row.length_m, row.area_sqm)
            for row in (await test_session.execute(select(Room).where(Room.project_id == test_project.id))).scalars()}
        assert dimensions_after == dimensions_before
        vertex_result = await test_session.execute(
            select(RoomBoundaryVertex)
            .where(RoomBoundaryVertex.room_id == room.id)
            .order_by(RoomBoundaryVertex.vertex_order)
        )
        after = [
            (float(vertex.x_m), float(vertex.y_m))
            for vertex in vertex_result.scalars().all()
        ]
        assert after == before

    @pytest.mark.parametrize("corruption", ["missing_host", "foreign_host", "overflow"])
    async def test_protected_incoming_aperture_rejects_corrupt_host(
        self, test_session: AsyncSession, test_project: Project,
        test_spec_1floor: ProjectSpec, corruption: str,
    ) -> None:
        from app.services.calculators.room_program import build_residential_room_program
        from app.services.protected_layout_source import load_protected_program_source

        from sqlalchemy.exc import IntegrityError

        await materialize_brief_to_rooms(
            db=test_session, project=test_project, project_spec=test_spec_1floor)
        opening = (await test_session.execute(select(Opening).where(
            Opening.project_id == test_project.id,
            Opening.connects_to_room_id.is_not(None),
            Opening.opening_type == "door").order_by(Opening.id))).scalars().first()
        assert opening is not None
        target_wall = (await test_session.execute(select(WallSegment).where(
            WallSegment.room_id == opening.connects_to_room_id,
            WallSegment.design_run_id.is_(None)).order_by(WallSegment.segment_order))).scalars().first()
        assert target_wall is not None
        target_wall.status, target_wall.source = "confirmed", "engineer"
        await test_session.flush()
        if corruption == "missing_host":
            original_host = opening.wall_segment_id
            with pytest.raises(IntegrityError, match='null value in column "wall_segment_id"'):
                async with test_session.begin_nested():
                    opening.wall_segment_id = None
                    await test_session.flush()
            await test_session.refresh(opening)
            assert opening.wall_segment_id == original_host
            return
        elif corruption == "foreign_host":
            opening.wall_segment_id = target_wall.id
        else:
            opening.position_along_wall_m = Decimal("9999")
        await test_session.flush()
        before = {column.key: deepcopy(getattr(opening, column.key))
                  for column in Opening.__table__.columns}
        message = ("exceeds source host" if corruption == "overflow" else "has invalid source owner")
        with pytest.raises(ValueError, match=f"NEEDS_ENGINEER_RECONFIRMATION: incoming protected aperture {message}"):
            await load_protected_program_source(test_session, project_id=test_project.id,
                program=build_residential_room_program(
                    floor_count=1, bedroom_count=2, bathroom_count=1, car_count=0),
                world_origin_m=(0., 0.), stairs=[])
        await test_session.refresh(opening)
        assert {column.key: getattr(opening, column.key)
                for column in Opening.__table__.columns} == before

    @pytest.mark.parametrize("edge_index", range(6))
    async def test_protected_room_retains_actual_incoming_door_constraint(
        self, test_session: AsyncSession, test_project: Project, test_spec_1floor: ProjectSpec,
        edge_index: int, tmp_path,
    ) -> None:
        from app.services import brief_materialization as service
        from app.services.calculators.protected_layout_constraints import program_room_id
        from app.services.calculators.room_program import build_residential_room_program
        from app.services.protected_layout_source import load_protected_program_source

        spec = deepcopy(test_spec_1floor.spec_json)
        spec["program"]["layout_variant"] = {"value": "wet_core_left", "source": "user", "confidence": 1.}
        test_spec_1floor.spec_json = spec
        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_1floor)
        door_edges = (await test_session.execute(select(Opening).where(
            Opening.project_id == test_project.id, Opening.opening_type == "door",
            Opening.connects_to_room_id.is_not(None)).order_by(Opening.id))).scalars().all()
        assert len(door_edges) == 6
        incoming = door_edges[edge_index]
        target = await test_session.get(Room, incoming.connects_to_room_id)
        host = await test_session.get(Room, incoming.room_id)
        host_wall = await test_session.get(WallSegment, incoming.wall_segment_id)
        target_wall = (await test_session.execute(select(WallSegment).where(
            WallSegment.room_id == target.id).order_by(WallSegment.segment_order))).scalars().first()
        target_wall.status, target_wall.source = "confirmed", "engineer"
        await test_session.flush()
        width, depth, _ = service._derive_lot_dimensions(spec)
        rules = service._site_design_intent(spec, width, depth)["setback_rules"]
        bounds = service._SiteLayoutBounds(width, depth, rules["front_m"], rules["rear_m"], rules["left_m"], rules["right_m"])
        source = await load_protected_program_source(test_session, project_id=test_project.id,
            program=build_residential_room_program(floor_count=1, bedroom_count=2, bathroom_count=1, car_count=0),
            world_origin_m=bounds.origin, stairs=[])
        assert source is not None and source.room_ids == frozenset({target.id})
        order = host_wall.segment_order
        axis = 1 if order in (1, 3) else 0
        direction = 1 if order in (1, 2) else -1
        base = float(host_wall.start_x_m if axis == 1 else host_wall.start_y_m)-bounds.origin[1-axis]
        start, end = sorted((base+direction*float(incoming.position_along_wall_m),
                             base+direction*float(incoming.position_along_wall_m+incoming.width_m)))
        coordinate = float(host_wall.start_y_m if axis == 1 else host_wall.start_x_m)-bounds.origin[axis]
        expected = (program_room_id(1, host.room_code), axis, int(order in (2, 3)), coordinate, start, end)
        matching = [row for row in source.constraints.internal_apertures if row[0] == expected[0]]
        assert any(row[:3] == expected[:3] and row[3:] == pytest.approx(expected[3:], rel=0., abs=1e-9)
                   for row in matching), f"INCOMING_DOOR_CONSTRAINT_MISSING: {incoming.id} host={host.room_code} target={target.room_code}"
        retained, = [row for row in source.incoming_apertures if row.opening_id == incoming.id]
        assert retained.host_room_id == host.id and retained.target_room_id == target.id
        assert retained.host_wall_id == host_wall.id and retained.wall_order == order
        preserved_columns = ("id", "wall_segment_id", "room_id", "project_id", "floor_id", "opening_type",
            "opening_subtype", "catalog_ref", "width_m", "height_m", "sill_height_m", "swing_direction",
            "swing_side", "connects_to_room_id", "properties", "source_spec_id", "status", "source", "confidence")
        incoming_before = deepcopy({key: getattr(incoming, key) for key in preserved_columns})
        offset_before = incoming.position_along_wall_m
        target_before = deepcopy({column.key: getattr(target, column.key) for column in Room.__table__.columns})
        resolved = deepcopy(test_spec_1floor.spec_json)
        resolved["program"]["layout_variant"] = {"value": "area_rows", "source": "user", "confidence": 1.}
        test_spec_1floor.spec_json = resolved
        await test_session.flush()
        await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=test_spec_1floor)
        await test_session.flush()
        await test_session.refresh(incoming)
        await test_session.refresh(host_wall)
        await test_session.refresh(target)
        assert {key: getattr(incoming, key) for key in preserved_columns} == incoming_before
        assert {column.key: getattr(target, column.key) for column in Room.__table__.columns} == target_before
        new_base = host_wall.start_x_m if axis == 1 else host_wall.start_y_m
        new_coordinate = host_wall.start_y_m if axis == 1 else host_wall.start_x_m
        new_span = sorted((new_base+direction*incoming.position_along_wall_m,
                           new_base+direction*(incoming.position_along_wall_m+incoming.width_m)))
        assert new_coordinate == retained.coordinate_m
        assert new_span == [retained.start_m, retained.end_m], "INCOMING_DOOR_WORLD_SPAN_DRIFT"
        (tmp_path / "actual-incoming-aperture-reflow.json").write_text(json.dumps({
            "scope": "ACTUAL_LOCAL_DB_PROTECTED_APERTURE_REFLOW_NOT_UI_OR_CLOUD",
            "opening_id": str(incoming.id), "host": host.room_code, "target": target.room_code,
            "offset_before_m": str(offset_before), "offset_after_m": str(incoming.position_along_wall_m),
            "world_coordinate_m": str(retained.coordinate_m), "world_span_m": list(map(str, new_span)),
            "incoming_metadata_unchanged": True, "protected_room_metadata_unchanged": True,
        }, indent=2), encoding="utf-8")

    async def test_repairs_incomplete_preliminary_geometry_without_losing_mapping_provenance(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_1floor: ProjectSpec,
    ) -> None:
        """A legacy preliminary room is rebuilt from its current Brief source."""
        mapping_run = BriefMappingRun(
            project_id=test_project.id,
            mapping_json={},
            unresolved_json=[],
            confidence_json={},
            status="confirmed",
            created_by=test_project.owner_id,
            resulting_project_spec_id=test_spec_1floor.id,
        )
        test_session.add(mapping_run)
        await test_session.flush()
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
            source_mapping_run_id=mapping_run.id,
        )

        room_result = await test_session.execute(
            select(Room)
            .where(Room.project_id == test_project.id)
            .order_by(Room.sort_order)
        )
        rooms = list(room_result.scalars().all())
        damaged_room = rooms[0]
        wall_result = await test_session.execute(
            select(WallSegment).where(WallSegment.room_id == damaged_room.id)
        )
        for wall in wall_result.scalars().all():
            await test_session.delete(wall)
        await test_session.flush()

        broken = await load_atomic_room_geometry(
            test_session,
            project_id=test_project.id,
            spec_id=test_spec_1floor.id,
            design_run_id=None,
            room_ids=[room.id for room in rooms],
        )
        assert broken.lineage_by_room[damaged_room.id] == "incomplete"

        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        repaired = await load_atomic_room_geometry(
            test_session,
            project_id=test_project.id,
            spec_id=test_spec_1floor.id,
            design_run_id=None,
            room_ids=[room.id for room in rooms],
        )
        assert set(repaired.lineage_by_room.values()) == {"baseline_room_unit"}

        refreshed_rooms = (
            await test_session.execute(
                select(Room).where(Room.project_id == test_project.id)
            )
        ).scalars().all()
        assert all(room.source_mapping_run_id == mapping_run.id for room in refreshed_rooms)

    async def test_materializes_a6_a7_x3_geometry_sources(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Should create preliminary source rows for section, roof, and site documents."""

        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        section_result = await test_session.execute(
            select(SectionLineORM).where(SectionLineORM.project_id == test_project.id)
        )
        sections = section_result.scalars().all()
        assert {section.section_id for section in sections} == {"A-A", "B-B"}
        assert all(section.status == "preliminary" for section in sections)

        roof_result = await test_session.execute(
            select(RoofPlane).where(RoofPlane.project_id == test_project.id)
        )
        roof_planes = roof_result.scalars().all()
        roofs_by_label = {roof.plane_label: roof for roof in roof_planes}
        assert set(roofs_by_label) == {"R1", "R2-CARPORT"}
        main_roof = roofs_by_label["R1"]
        carport_roof = roofs_by_label["R2-CARPORT"]
        assert carport_roof.floor_id != main_roof.floor_id
        assert carport_roof.source_spec_id == main_roof.source_spec_id == test_spec_2floor.id
        assert carport_roof.properties["open_sided_canopy"] is True
        canopy = carport_roof.properties["solved_geometry"]
        host = carport_roof.properties["attachment_geometry"]
        canopy_x = [row[0] for row in canopy["boundary_mm"]]
        parking_x = [row[0] for row in host["parking_outline_mm"]]
        if canopy["inputs"]["slope_direction_deg"] == 0.0:
            assert min(canopy_x) == pytest.approx(min(parking_x) + 75.0)
            assert max(canopy_x) == pytest.approx(max(parking_x) + 300.0)
        else:
            assert max(canopy_x) == pytest.approx(max(parking_x) - 75.0)
            assert min(canopy_x) == pytest.approx(min(parking_x) - 300.0)
        assert main_roof.status == "preliminary"
        assert float(main_roof.slope_deg) == 28.0
        assert float(main_roof.overhang_m) == 0.45
        assert main_roof.roof_type_code == "hip_roof"
        assert main_roof.material == "concrete_tile"
        solved = main_roof.properties["solved_geometry"]
        datum = main_roof.properties["input_provenance"]["eave_elevation_mm"]
        wall_outer_edge_rise_mm = (450.0 - 75.0) * math.tan(math.radians(28.0))
        assert datum["scope"] == "architectural_datum_not_structural_bearing"
        assert datum["roof_rise_from_eave_to_wall_mm"] == pytest.approx(wall_outer_edge_rise_mm)
        assert solved["eave_elevation_mm"] + wall_outer_edge_rise_mm == pytest.approx(datum["wall_top_mm"])
        for section in sections:
            assert str(main_roof.id) in section.properties["cut_extent_roof_plane_ids"]
            axis = 0 if section.section_id == "A-A" else 1
            extent = ((section.start_x_m, section.end_x_m) if axis == 0
                      else (section.start_y_m, section.end_y_m))
            roof_stations = [row[axis] for row in solved["boundary_mm"]]
            assert float(extent[0]) * 1000 <= min(roof_stations) + 0.1
            assert float(extent[1]) * 1000 >= max(roof_stations) - 0.1

        roof_vertex_result = await test_session.execute(
            select(RoofPlaneBoundaryVertex).where(
                RoofPlaneBoundaryVertex.project_id == test_project.id
            )
        )
        assert Counter(row.roof_plane_id for row in roof_vertex_result.scalars().all()) == {
            main_roof.id: 4, carport_roof.id: 4,
        }

        site_result = await test_session.execute(
            select(SiteBoundaryVertex)
            .where(SiteBoundaryVertex.project_id == test_project.id)
            .order_by(SiteBoundaryVertex.vertex_order)
        )
        site_vertices = site_result.scalars().all()
        assert len(site_vertices) == 4
        assert site_vertices[0].properties["is_road_frontage"] is True
        assert site_vertices[0].properties["setback_rules"] == {
            "front_m": 3.0,
            "rear_m": 2.0,
            "left_m": 1.5,
            "right_m": 1.5,
        }
        assert {
            row["type"]
            for row in site_vertices[0].properties["utility_connections"]
        } == {"water_service_candidate", "electrical_service_candidate"}
        assert site_vertices[0].properties["access_points"][0]["source_status"] == (
            "derived_preliminary"
        )
        drainage = site_vertices[0].properties["drainage_routes"][0]
        assert drainage["source_status"] == "derived_preliminary"
        assert len(drainage["points"]) == 3
        assert all(
            "utility_connections" not in vertex.properties
            for vertex in site_vertices[1:]
        )
        assert all(vertex.status == "preliminary" for vertex in site_vertices)

        grid_result = await test_session.execute(
            select(StructuralGrid).where(StructuralGrid.project_id == test_project.id)
        )
        grids = grid_result.scalars().all()
        assert len(grids) == 4
        assert {grid.axis_direction for grid in grids} == {"X", "Y"}

        column_result = await test_session.execute(
            select(StructuralColumn).where(
                StructuralColumn.project_id == test_project.id
            )
        )
        columns = column_result.scalars().all()
        assert len(columns) == 4
        assert all(column.status == "preliminary" for column in columns)

        footing_result = await test_session.execute(
            select(Footing).where(Footing.project_id == test_project.id)
        )
        footings = footing_result.scalars().all()
        assert len(footings) == 4
        assert {footing.footing_type for footing in footings} == {"isolated"}
        assert all(float(footing.bearing_capacity_kpa or 0) > 0 for footing in footings)

    async def test_brief_geometry_is_spec_level_not_mapping_run_geometry(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """A BriefMappingRun UUID must never masquerade as a DesignRun UUID."""
        mapping_run = BriefMappingRun(
            project_id=test_project.id,
            mapping_json={},
            unresolved_json=[],
            confidence_json={},
            status="confirmed",
            created_by=test_project.owner_id,
            resulting_project_spec_id=test_spec_2floor.id,
        )
        test_session.add(mapping_run)
        await test_session.flush()

        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=mapping_run.id,
        )

        geometry_models = (
            SectionLineORM,
            RoofPlane,
            SiteBoundaryVertex,
            StructuralGrid,
            StructuralColumn,
            Footing,
        )
        for model in geometry_models:
            result = await test_session.execute(
                select(model).where(model.project_id == test_project.id)
            )
            rows = result.scalars().all()
            assert rows, model.__name__
            assert all(row.source_spec_id == test_spec_2floor.id for row in rows)
            assert all(row.design_run_id is None for row in rows)

    async def test_idempotent(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Re-running materialization should not create duplicates."""
        # First run
        first = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        # Second run
        second = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        # Second run should create nothing new
        assert second.floors_created == 0
        assert second.rooms_created == 0
        assert second.rooms_preserved == 0

        # Total floors should still be 2
        stmt = select(Floor).where(Floor.project_id == test_project.id)
        result = await test_session.execute(stmt)
        assert len(result.scalars().all()) == first.floors_created

        for model in (StructuralGrid, StructuralColumn, Footing):
            row_result = await test_session.execute(
                select(model).where(model.project_id == test_project.id)
            )
            assert len(row_result.scalars().all()) == 4
        stairs = list((await test_session.execute(select(StairShaft).where(
            StairShaft.project_id == test_project.id, StairShaft.design_run_id.is_(None),
        ))).scalars().all())
        assert len(stairs) == 1
        assert stairs[0].properties["stair_geometry"]["riser_count"] == 17

    async def test_revised_spec_updates_preliminary_floor_source_data(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Inline LOD edits must rematerialize source data, not only the spec row."""

        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        floor_result = await test_session.execute(
            select(Floor)
            .where(Floor.project_id == test_project.id)
            .order_by(Floor.floor_number)
        )
        floors_v1 = floor_result.scalars().all()
        room_result = await test_session.execute(
            select(Room).where(Room.project_id == test_project.id)
        )
        rooms_v1 = room_result.scalars().all()
        assert floors_v1
        assert rooms_v1
        assert float(floors_v1[0].slab_thickness_m) == pytest.approx(0.15)

        spec_v2 = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=2,
            status="draft",
            lod_level=100,
            spec_json={
                **test_spec_2floor.spec_json,
                "structure": {
                    "slab_thickness_mm": {
                        "value": 125,
                        "source": "owner_inline_edit",
                        "confidence": 1.0,
                    },
                },
            },
            source_type="inline_edit",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_v2)
        await test_session.flush()

        summary = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=spec_v2,
            source_mapping_run_id=None,
        )

        assert summary.floors_created == 0
        assert summary.floors_updated == 2
        assert summary.rooms_created == 0
        assert summary.rooms_updated == len(rooms_v1)

        floor_result = await test_session.execute(
            select(Floor)
            .where(Floor.project_id == test_project.id)
            .order_by(Floor.floor_number)
        )
        floors_v2 = floor_result.scalars().all()
        assert len(floors_v2) == len(floors_v1)
        assert all(floor.source_spec_id == spec_v2.id for floor in floors_v2)
        assert all(
            float(floor.slab_thickness_m) == pytest.approx(0.125) for floor in floors_v2
        )
        for model in (
            SiteBoundaryVertex,
            SectionLineORM,
            RoofPlane,
            StructuralGrid,
            StructuralColumn,
            Footing,
        ):
            geometry_result = await test_session.execute(
                select(model).where(model.project_id == test_project.id)
            )
            geometry_rows = list(geometry_result.scalars().all())
            assert geometry_rows, model.__name__
            assert all(row.source_spec_id == spec_v2.id for row in geometry_rows)

    @pytest.mark.parametrize("layout_variant", ["wet_core_left", "wet_core_right"])
    async def test_does_not_overwrite_confirmed_rooms(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
        tmp_path,
        layout_variant: str,
    ) -> None:
        """Rooms with status=confirmed should not be overwritten."""
        initial = deepcopy(test_spec_2floor.spec_json)
        initial["program"]["layout_variant"] = {"value": layout_variant, "source": "user"}
        test_spec_2floor.spec_json = initial
        # First run to create floors
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        # Manually set one room to "confirmed"
        stmt = select(Room).where(Room.project_id == test_project.id).limit(1)
        result = await test_session.execute(stmt)
        confirmed_room = result.scalars().first()
        assert confirmed_room is not None
        original_room_code = confirmed_room.room_code
        original_room_dimensions = (confirmed_room.width_m, confirmed_room.length_m, confirmed_room.area_sqm)
        protected_vertices = list((await test_session.execute(select(RoomBoundaryVertex).where(
            RoomBoundaryVertex.room_id == confirmed_room.id).order_by(RoomBoundaryVertex.vertex_order))).scalars().all())
        original_vertices = [(row.id, row.x_m, row.y_m) for row in protected_vertices]
        confirmed_room.status = "confirmed"
        await test_session.flush()

        # Second run using a different spec version
        spec_v2 = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=2,
            status="draft",
            lod_level=100,
            spec_json={
                "program": {
                    "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
                    "bedroom_count": {"value": 4, "source": "user", "confidence": 1.0},
                    "bathroom_count": {"value": 3, "source": "user", "confidence": 1.0},
                    "parking_count": {"value": 1, "source": "user", "confidence": 1.0},
                    "layout_variant": {"value": layout_variant, "source": "user"},
                },
                "site": {
                    "area_sqw": {"value": 100, "source": "user", "confidence": 1.0},
                    "front_orientation": {
                        "value": "east",
                        "source": "user",
                        "confidence": 1.0,
                    },
                },
            },
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_v2)
        await test_session.flush()

        from app.services.site_spec_fields import SiteInputError
        try:
            second = await materialize_brief_to_rooms(
                db=test_session, project=test_project, project_spec=spec_v2, source_mapping_run_id=None)
        except SiteInputError as exc:
            (tmp_path / "actual-protected-reconciliation-error.json").write_text(
                json.dumps(exc.detail, indent=2, default=str), encoding="utf-8")
            raise

        # The confirmed room should be preserved
        assert second.rooms_preserved >= 1

        # Verify the confirmed room wasn't changed
        stmt = select(Room).where(Room.id == confirmed_room.id)
        result = await test_session.execute(stmt)
        reloaded = result.scalars().first()
        assert reloaded is not None
        assert reloaded.status == "confirmed"
        assert reloaded.room_code == original_room_code
        assert (reloaded.width_m, reloaded.length_m, reloaded.area_sqm) == original_room_dimensions
        vertices = list((await test_session.execute(select(RoomBoundaryVertex).where(
            RoomBoundaryVertex.room_id == confirmed_room.id).order_by(RoomBoundaryVertex.vertex_order)
            .execution_options(populate_existing=True))).scalars().all())
        assert [(row.id, row.x_m, row.y_m) for row in vertices] == original_vertices
        actual_rooms = list((await test_session.execute(select(Room).where(Room.project_id == test_project.id))).scalars().all())
        assert sum(row.room_type == "bedroom" for row in actual_rooms) == 4
        assert sum(row.room_type == "bathroom" for row in actual_rooms) == 3
        from app.models.bim_core import Assumption
        profile = (await test_session.execute(select(Assumption).where(Assumption.project_spec_id == spec_v2.id,
            Assumption.field_path == "program.room_profile"))).scalar_one()
        assert profile.assumption_text.startswith("Selected residential_compact")
        hallway, = [row for row in actual_rooms if row.room_type == "hallway"]
        assert hallway.length_m > Decimal("4.0")
        assert f"{hallway.room_code}" in profile.assumption_text
        assert f"{float(hallway.length_m):g}m" in profile.assumption_text
        design = (await test_session.execute(select(Assumption).where(Assumption.project_spec_id == spec_v2.id,
            Assumption.field_path == "program.hallway_design"))).scalar_one()
        recorded = json.loads(design.assumption_text)
        assert recorded["source_spec_id"] == str(spec_v2.id)
        assert recorded["rule"] == "SCAFFOLD-PRELIMINARY-HALLWAY-EXTENSION/1"
        chosen, = recorded["rooms"]
        assert chosen["room_code"] == hallway.room_code
        assert Decimal(str(chosen["width_m"])) == hallway.width_m
        assert Decimal(str(chosen["length_m"])) == hallway.length_m
        assert chosen["initial_length_m"] == 4.
        before_replay = {row.id: (row.room_code, row.width_m, row.length_m, row.area_sqm) for row in actual_rooms}
        async def geometry_image():
            image = {}
            for model, fields in (
                (RoomBoundaryVertex, ("id", "room_id", "vertex_order", "x_m", "y_m")),
                (WallSegment, ("id", "room_id", "start_x_m", "start_y_m", "end_x_m", "end_y_m")),
                (Opening, ("id", "room_id", "wall_segment_id", "width_m", "height_m", "position_along_wall_m", "properties")),
                (StairShaft, ("id", "x_m", "y_m", "properties")),
            ):
                rows = (await test_session.execute(select(model).where(model.project_id == test_project.id)
                    .execution_options(populate_existing=True))).scalars().all()
                image[model.__name__] = sorted(json.dumps({key: getattr(row, key) for key in fields},
                    sort_keys=True, default=str) for row in rows)
            return image
        saved_geometry = await geometry_image()
        try:
            await materialize_brief_to_rooms(db=test_session, project=test_project, project_spec=spec_v2)
        except SiteInputError as exc:
            (tmp_path / "actual-protected-replay-error.json").write_text(
                json.dumps({"error": exc.detail, "recorded_hallway": recorded,
                    "source_geometry": saved_geometry}, indent=2, default=str), encoding="utf-8")
            raise
        replays = (await test_session.execute(select(Room).where(Room.project_id == test_project.id)
            .execution_options(populate_existing=True))).scalars().all()
        assert {row.id: (row.room_code, row.width_m, row.length_m, row.area_sqm) for row in replays} == before_replay
        assert await geometry_image() == saved_geometry, "RECORDED_HALLWAY_REPLAY_REPACKED_SAME_SPEC_SOURCE"
        await test_session.refresh(design)
        assert json.loads(design.assumption_text) == recorded

    async def test_1floor_spec_creates_one_floor(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_1floor: ProjectSpec,
    ) -> None:
        """A 1-floor spec should create exactly 1 floor."""
        summary = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
            source_mapping_run_id=None,
        )

        assert summary.floors_created == 1
        assert summary.rooms_created > 0

        stmt = select(Floor).where(Floor.project_id == test_project.id)
        result = await test_session.execute(stmt)
        floors = result.scalars().all()
        assert len(floors) == 1
        assert floors[0].floor_number == 1

        stairs = list((await test_session.execute(select(StairShaft).where(
            StairShaft.project_id == test_project.id,
        ))).scalars().all())
        assert stairs == []

    async def test_legacy_program_car_parking_preserves_source_value(
        self,
        test_session: AsyncSession,
        test_project: Project,
    ) -> None:
        """Legacy canonical briefs must retain their sourced parking count."""
        from app.models.bim_core import Assumption, MissingInput

        spec = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=3,
            status="draft",
            lod_level=100,
            spec_json={
                "program": {
                    "floor_count": {"value": 1, "source": "user"},
                    "bedroom_count": {"value": 2, "source": "user"},
                    "bathroom_count": {"value": 1, "source": "user"},
                    "car_parking": {"value": 2, "source": "user"},
                }
            },
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec)
        await test_session.flush()

        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=spec,
        )

        parking_result = await test_session.execute(
            select(Room).where(
                Room.project_id == test_project.id,
                Room.source_spec_id == spec.id,
                Room.room_type == "parking",
            )
        )
        parking = parking_result.scalars().one()
        assert float(parking.width_m) == pytest.approx(6.0)
        assert float(parking.length_m) == pytest.approx(5.5)

        parking_assumption_count = await test_session.scalar(
            select(func.count())
            .select_from(Assumption)
            .where(
                Assumption.project_spec_id == spec.id,
                Assumption.field_path.in_(
                    (
                        "program.parking_count",
                        "program.car_parking",
                        "program.car_count",
                    )
                ),
            )
        )
        parking_missing_count = await test_session.scalar(
            select(func.count())
            .select_from(MissingInput)
            .where(
                MissingInput.project_spec_id == spec.id,
                MissingInput.field_path.in_(
                    (
                        "program.parking_count",
                        "program.car_parking",
                        "program.car_count",
                    )
                ),
            )
        )
        assert parking_assumption_count == 0
        assert parking_missing_count == 0

    async def test_numeric_coercion_and_validation(
        self,
        test_session: AsyncSession,
        test_project: Project,
    ) -> None:
        """Should support numeric coercion and raise NEEDS_CLARIFICATION on invalid strings."""
        from app.models.bim_core import Assumption, MissingInput

        # Case 1: Coercible string "2 floors" / "3 bedrooms"
        spec_coercible = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=3,
            status="draft",
            lod_level=100,
            spec_json={
                "program": {
                    "floor_count": {"value": "2 floors", "source": "user"},
                    "bedroom_count": {"value": "3 bedrooms", "source": "user"},
                    "bathroom_count": {"value": "2 bathrooms", "source": "user"},
                    "parking_count": {"value": "1 car", "source": "user"},
                }
            },
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_coercible)
        await test_session.flush()

        summary = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=spec_coercible,
        )
        assert summary.floors_created == 2

        # Case 2: Ambiguous/invalid string raises ValueError with NEEDS_CLARIFICATION
        spec_invalid = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=4,
            status="draft",
            lod_level=100,
            spec_json={
                "program": {
                    "floor_count": {"value": "สี่ชั้น", "source": "user"},
                }
            },
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_invalid)
        await test_session.flush()

        with pytest.raises(ValueError, match="NEEDS_CLARIFICATION"):
            await materialize_brief_to_rooms(
                db=test_session,
                project=test_project,
                project_spec=spec_invalid,
            )

        # Case 3: Missing required fields are recorded, then materialization
        # fails instead of persisting a default house program.
        spec_missing = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=5,
            status="draft",
            lod_level=100,
            spec_json={},  # missing program keys
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_missing)
        await test_session.flush()

        with pytest.raises(ValueError, match="NEEDS_CLARIFICATION"):
            await materialize_brief_to_rooms(
                db=test_session,
                project=test_project,
                project_spec=spec_missing,
            )
        # Check assumptions/missing inputs database records.
        stmt_ass = select(Assumption).where(
            Assumption.project_spec_id == spec_missing.id
        )
        res_ass = await test_session.execute(stmt_ass)
        assumptions = res_ass.scalars().all()
        assert len(assumptions) == 4
        assert any(a.field_path == "program.floor_count" for a in assumptions)
        assert any(a.field_path == "program.bedroom_count" for a in assumptions)
        assert any(a.field_path == "program.bathroom_count" for a in assumptions)
        assert any(a.field_path == "program.parking_count" for a in assumptions)

        stmt_mi = select(MissingInput).where(
            MissingInput.project_spec_id == spec_missing.id
        )
        res_mi = await test_session.execute(stmt_mi)
        missing_inputs = res_mi.scalars().all()
        assert len(missing_inputs) == 4


@pytest.mark.parametrize("mirror", [False, True])
async def test_sc_muji_pilot(test_session, test_project, test_spec_1floor, mirror):
    from app.schemas.brief import HouseReference
    from app.services.brief_configuration import resolve_reference

    spec = test_spec_1floor
    ref = HouseReference(archetype_id="SC-1F-MUJI", catalog_version="1.0.1")

    def leaf(n):
        return {"value": n, "source": "user", "confidence": 1.0}

    spec.spec_json = {
        "program": {
            k: leaf(v)
            for k, v in dict(
                floor_count=1, bedroom_count=2, bathroom_count=2, parking_count=1
            ).items()
        },
        "site": {
            "plot_width_m": leaf(16),
            "plot_depth_m": leaf(22),
            "front_orientation": leaf("south"),
        },
        "brief_configuration": {
            "reference": resolve_reference(ref),
            "pilot_layout": {
                **ref.model_dump(),
                "area_policy": "measured_preliminary",
                "mirror_x": mirror,
            },
        },
    }
    await test_session.flush()
    await materialize_brief_to_rooms(
        db=test_session, project=test_project, project_spec=spec
    )
    rows = (
        await test_session.scalars(
            select(Room).where(Room.project_id == test_project.id)
        )
    ).all()

    ledger = spec.spec_json["brief_configuration"]["pilot_area_ledger"]
    floor = ledger["floors"][0]
    assert ledger["net_interior_m2"] == 63.21
    assert len(rows) == 10
    assert set(str(r.id) for r in rows) == {r["room_id"] for r in floor["rooms"]}
    assert sum(floor["areas_m2"].values()) == pytest.approx(floor["gross_m2"])
    assert floor["areas_m2"]["carport"] == 17.7975
    assert floor["circulation"] == "complete"
    assert [
        (cut["subtype"], cut["width_m"])
        for cut in floor["cuts"]
        if cut["subtype"] == "vehicle_open_front"
    ] == [("vehicle_open_front", 3.1)]
    roofs = (
        await test_session.scalars(
            select(RoofPlane).where(RoofPlane.project_id == test_project.id)
        )
    ).all()
    assert {q.plane_label: q.roof_type_code for q in roofs} == {
        "R1": "gable_roof",
        "R2-CARPORT": "mono_pitch_roof",
    }
    await materialize_brief_to_rooms(
        db=test_session, project=test_project, project_spec=spec
    )
    after = spec.spec_json["brief_configuration"]["pilot_area_ledger"]
    assert after["floors"][0]["rooms"] == floor["rooms"]
    assert after["floors"][0]["areas_m2"] == floor["areas_m2"]
    from app.services.architecture_snapshot import (
        ARCHITECTURE_SNAPSHOT_KEY,
        build_architecture_geometry_snapshot,
        load_architecture_geometry_snapshot,
        load_architecture_ancillary_geometry,
    )
    from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene
    from app.api.bim_lapin import _viewer_response
    from sqlalchemy.orm import selectinload

    gable = next(q for q in roofs if q.plane_label == "R1")
    start, end = gable.properties["solved_geometry"]["ridges"][0]
    assert start[0] != end[0] and start[1] == end[1]
    from shapely.geometry import Point, Polygon

    outlines = [
        Polygon([(x, y) for x, y, _ in q.properties["solved_geometry"]["boundary_mm"]])
        for q in roofs
    ]
    assert outlines[0].intersection(outlines[1]).area == pytest.approx(0.0, abs=1e-6)
    assert outlines[0].distance(outlines[1]) < 1e-6
    rooms = list(
        (
            await test_session.scalars(
                select(Room)
                .options(selectinload(Room.floor))
                .where(Room.project_id == test_project.id)
            )
        ).all()
    )
    geometry = {}
    for name, model in (
        ("boundaries", RoomBoundaryVertex),
        ("walls", WallSegment),
        ("openings", Opening),
    ):
        geometry[name] = list(
            (
                await test_session.scalars(
                    select(model).where(
                        model.project_id == test_project.id,
                        model.design_run_id.is_(None),
                    )
                )
            ).all()
        )
    run_id = uuid.uuid4()
    ancillary = await load_architecture_ancillary_geometry(
        test_session, project_id=test_project.id, spec_id=spec.id
    )
    from app.services.calculators.floor_plate_source import FLOOR_PLATE_RULE
    from app.services.calculators.wall_datum_source import WALL_DATUM_RULE

    snapshot = build_architecture_geometry_snapshot(
        project_id=test_project.id,
        spec_id=spec.id,
        floor_plate_policy=FLOOR_PLATE_RULE,
        wall_datum_policy=WALL_DATUM_RULE,
        design_run_id=run_id,
        rooms=rooms,
        **geometry,
        ancillary_geometry=ancillary,
        lineage_by_room={room.id: "baseline_room_unit" for room in rooms},
    )
    snapshot["pilot_layout"] = spec.spec_json["brief_configuration"]["pilot_layout"]
    frozen = json.loads(
        json.dumps({**spec.spec_json, ARCHITECTURE_SNAPSHOT_KEY: snapshot})
    )
    restored = load_architecture_geometry_snapshot(
        frozen, project_id=test_project.id, spec_id=spec.id, design_run_id=run_id
    )
    assert restored is not None
    assert {str(o.id) for o in restored.openings} == {
        c["opening_id"] for c in after["floors"][0]["cuts"]
    }
    from app.services.bim_lapin import render_ifc4_step

    scene = compile_bim_3d_scene(
        design_run_id=str(run_id),
        project_name=test_project.name,
        project_code=test_project.code,
        spec_id=str(spec.id),
        input_snapshot=frozen,
    )
    assert len(scene["openings"]) == len(restored.openings)
    body = json.loads(_viewer_response(scene, test_project.id).body)
    assert "wall_ext" in body["surfaces"] and any(
        k.startswith("roof/") for k in body["surfaces"]
    )
    assert all(math.isfinite(n) for coords in body["surfaces"].values() for n in coords)
    from app.services.calculators.civil_v2.framing_load_path import build_framing_grid
    from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile
    from app.services.calculators.opening_layout import validate_opening_assembly
    from app.services.bim_lapin.preview_renderer import _round_infill

    grid = build_framing_grid(
        snapshot, resolve_civil_v2_profile(spec.spec_json)["framing_policy"]
    )
    expected = {
        (x, y) for x in grid.x_axes for y in grid.y_axes if grid.supports(x, y, 1)
    }
    assert {(c["x_m"], c["y_m"]) for c in scene["columns"]} == expected
    # This fixture uses the default 1.50 m side setback plus half a 150 mm wall.
    # The 10.35 m frame mirrors about X=6.75 m. Its wet and bedroom partitions
    # are 3.60 m and 3.30 m from the bedroom-side perimeter, respectively.
    assert len(expected) == 11
    wet_x, bedroom_x = (5.175, 4.875) if mirror else (8.325, 8.625)
    assert grid.axis_moves == (
        {"axis": "X", "from_m": wet_x, "to_m": bedroom_x, "columns_off_wall": [1, 0]},
    )
    dining_id = next(r["id"] for r in snapshot["rooms"] if r["room_code"] == "DIN-01")
    dining = grid.room_polys[dining_id]
    assert dining.bounds[0 if mirror else 2] == bedroom_x
    assert (bedroom_x, 3.075) in expected
    assert not any(dining.contains(Point(x, y)) for x, y in expected)
    assert len(scene["openings"]) == 20
    assert spec.spec_json["site"]["front_orientation"]["value"] == "south"
    fixed = next(
        o for o in scene["openings"] if o["opening_subtype"] == "fixed_circular_infill"
    )
    assert fixed["center_m"][0] == pytest.approx(3.225 if mirror else 10.275)
    entry = next(
        o for o in scene["openings"] if o["opening_subtype"] == "entry_single_swing"
    )
    assert entry["center_m"][1] == pytest.approx(3.675)
    assert entry["center_m"][0] == pytest.approx(5.925 if mirror else 7.575)
    assert entry["swing_side"] == ("left" if mirror else "right")
    assert {style for tris, style, _ in _round_infill(fixed, None) if tris} == {
        "wall_ext",
        "frame",
        "glass",
    }
    ifc = render_ifc4_step(scene)
    assert ifc.count("IFCWINDOW('") == sum(o["opening_type"] == "window" for o in scene["openings"])
    assert ifc.count(",'fixed_circular_infill',") == 1
    # Basins and other round fixtures share the plain circle profile, so match the glass by size.
    glass_radius = fixed["width_m"] / 2 - fixed["frame_face_m"]
    assert ifc.count(f"IFCCIRCLEPROFILEDEF(.AREA.,$,$,{glass_radius:.4f})") == 1
    assert ifc.count("IFCCIRCLEHOLLOWPROFILEDEF(") == 1
    for tris, _, _ in _round_infill(fixed, 1.35):
        assert all(p[2] <= 1.350001 for tri in tris for p in tri)
    for op in restored.openings:
        if op.opening_type == "window":
            validate_opening_assembly(op.properties["assembly_profile"], "window")
    # A rectangular envelope would charge the back of the carport a second time.
    assert not any(
        Polygon(sl["exterior_m"], sl["holes_m"]).covers(
            Point(10.275 if mirror else 3.225, 12.0)
        )
        for sl in scene["slabs"]
    )

    from copy import deepcopy

    async def coordinates():
        return sorted(
            (
                await test_session.execute(
                    select(
                        RoomBoundaryVertex.room_id,
                        RoomBoundaryVertex.vertex_order,
                        RoomBoundaryVertex.x_m,
                        RoomBoundaryVertex.y_m,
                    ).where(
                        RoomBoundaryVertex.project_id == test_project.id,
                        RoomBoundaryVertex.design_run_id.is_(None),
                    )
                )
            ).all()
        )

    async def choose_hand(hand):
        change = deepcopy(spec.spec_json)
        config = change["brief_configuration"]
        config["pilot_layout"]["mirror_x"] = hand
        config.pop("pilot_area_ledger", None)
        spec.is_latest = False
        await test_session.flush()
        revision = ProjectSpec(
            id=uuid.uuid4(), project_id=test_project.id,
            version=spec.version + 1, status="draft", lod_level=100,
            spec_json=change, source_type="brief_mode",
            created_by=test_project.owner_id, is_latest=True,
        )
        test_session.add(revision)
        await test_session.flush()
        return revision

    async def supports():
        return {
            (c.id, c.column_label, f.id): (float(c.x_m), float(c.y_m), float(f.x_m), float(f.y_m))
            for c, f in (
                await test_session.execute(
                    select(StructuralColumn, Footing)
                    .join(Footing, Footing.column_id == StructuralColumn.id)
                    .where(
                        StructuralColumn.project_id == test_project.id,
                        StructuralColumn.design_run_id.is_(None),
                        Footing.design_run_id.is_(None),
                    )
                )
            ).all()
        }

    originals = await supports()
    assert len(originals) == len(expected)
    assert {(x, y) for x, y, _, _ in originals.values()} == expected
    before = await coordinates()
    assert before
    for hand in (not mirror, mirror):
        spec = await choose_hand(hand)
        await materialize_brief_to_rooms(
            db=test_session, project=test_project, project_spec=spec
        )
        assert spec.spec_json["site"]["front_orientation"]["value"] == "south"
        assert spec.spec_json["brief_configuration"]["pilot_area_ledger"]["net_interior_m2"] == 63.21
        assert (await coordinates() == before) == (hand == mirror)
        moved = await supports()
        assert moved.keys() == originals.keys()
        for key, (x, y, fx, fy) in originals.items():
            target = (x, y, fx, fy) if hand == mirror else (13.5 - x, y, 13.5 - fx - 1.2, fy)
            assert moved[key] == pytest.approx(target)

    locked = rooms[0]
    locked.status = "confirmed"
    await test_session.flush()
    spec = await choose_hand(not mirror)
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_RECONFIRMATION: cannot replace protected geometry"):
        await materialize_brief_to_rooms(
            db=test_session, project=test_project, project_spec=spec
        )
    assert await coordinates() == before
    assert await supports() == originals
    await test_session.refresh(locked)
    assert locked.status == "confirmed"
