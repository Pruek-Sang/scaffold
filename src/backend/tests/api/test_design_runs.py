"""
Integration tests for Design Runs API + Service Layer.
=======================================================

Tests:
  - Service: create_design_run, execute_design_run (mocked calculator engine)
  - Service: get_design_run, list_design_runs, get_boq_for_run,
    get_calc_results_for_run
  - API: POST /projects/{id}/design-runs (create + execute)
  - API: GET /projects/{id}/design-runs (list)
  - API: GET /design-runs/{id} (single)
  - API: GET /design-runs/{id}/calc-results
  - API: GET /design-runs/{id}/boq

NOTE: Full integration tests with real DB require fixtures from conftest.py.
      Service-layer tests use mocked DB session when run in isolation.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalog import CatalogEntry
from app.models.geometry_runtime import Opening, RoomBoundaryVertex, WallSegment
from app.models.run_results import BOQItem, CalcResult, DesignRun
from app.services.architecture_snapshot import ANCILLARY_GEOMETRY_FIELDS
from app.services.design_runs import (
    _find_catalog_entry,
    create_design_run,
    execute_design_run,
    get_boq_for_run,
    get_calc_results_for_run,
    get_design_run,
    list_design_runs,
)
from app.services.geometry_selection import AtomicRoomGeometrySelection

# Override global seed_roles fixture — these tests use mocked sessions
@pytest.fixture(autouse=True)
def seed_roles():
    """No-op override: design_runs tests use mocked AsyncSession."""
    return None


@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("code", ["NEEDS_ENGINEER_INPUT", "NEEDS_ENGINEER_RECONFIRMATION"])
async def test_actual_run_http_route_returns_stair_conflict_not_500(monkeypatch, code):
    """Real ASGI route, mocked identity/session; not live or isolation proof."""
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from app.api import design_runs as routes
    from app.services.calculators.stair_geometry import StairGeometryInputError

    project, user = SimpleNamespace(id=uuid.uuid4()), SimpleNamespace(id=uuid.uuid4())
    db = MagicMock()
    db.rollback = AsyncMock()
    app = FastAPI()
    app.include_router(routes.router, prefix="/api/v1")
    target = next(r for r in routes.router.routes
                  if getattr(r, "endpoint", None) == routes.create_and_run_design)
    async def project_override():
        return project
    async def user_override():
        return user
    async def db_override():
        return db
    overrides = {"project": project_override, "current_user": user_override, "db": db_override}
    for dependency in target.dependant.dependencies:
        app.dependency_overrides[dependency.call] = overrides[dependency.name]
    monkeypatch.setattr(routes, "create_design_run", AsyncMock(return_value=SimpleNamespace(id=uuid.uuid4())))
    monkeypatch.setattr(routes, "execute_design_run", AsyncMock(
        side_effect=StairGeometryInputError(f"{code}: locked room overlaps stair")))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://unit.test") as client:
        response = await client.post(f"/api/v1/projects/{project.id}/design-runs",
                                     json={"spec_id": str(uuid.uuid4())})
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == {"code": code, "message": "locked room overlaps stair",
                                         "field_path": "program.stair_design"}
    db.rollback.assert_awaited_once()


# ── Fixtures ─────────────────────────────────────────────────────────────


@pytest.fixture
def fake_db() -> AsyncMock:
    """Return a mocked AsyncSession for service-layer tests."""
    return AsyncMock(spec=AsyncSession)


@pytest.fixture
def sample_project_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def sample_spec_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def sample_user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def sample_price_book_id() -> uuid.UUID:
    return uuid.uuid4()


def _scalar_result(
    *,
    first: object | None = None,
    all_items: list[object] | None = None,
) -> MagicMock:
    return MagicMock(
        scalars=MagicMock(
            return_value=MagicMock(
                first=MagicMock(return_value=first),
                all=MagicMock(return_value=[] if all_items is None else all_items),
            )
        )
    )


def _room_geometry_fixture(
    *,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
) -> tuple[SimpleNamespace, AtomicRoomGeometrySelection]:
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    floor = SimpleNamespace(
        id=floor_id,
        project_id=project_id,
        floor_number=1,
        name="Ground Floor",
        area_sqm=20.0,
        level_z_m=0.0,
        z_top_m=3.0,
        slab_thickness_m=0.125,
        status="preliminary",
        source_spec_id=spec_id,
    )
    room = SimpleNamespace(
        id=room_id,
        project_id=project_id,
        floor_id=floor_id,
        floor=floor,
        room_code="GF-LIVING-01",
        name="Living Room",
        name_th=None,
        room_type="living_room",
        area_sqm=20.0,
        width_m=4.0,
        length_m=5.0,
        sort_order=0,
        status="preliminary",
        source="ai",
        confidence=0.82,
        source_spec_id=spec_id,
    )
    coordinates = [(0.0, 0.0), (4.0, 0.0), (4.0, 5.0), (0.0, 5.0)]
    boundaries = [
        RoomBoundaryVertex(
            id=uuid.uuid4(),
            room_id=room_id,
            project_id=project_id,
            floor_id=floor_id,
            vertex_order=index,
            x_m=x_m,
            y_m=y_m,
            is_arc_midpoint=False,
            source_spec_id=spec_id,
            design_run_id=None,
            status="preliminary",
            source="ai",
            confidence=0.82,
        )
        for index, (x_m, y_m) in enumerate(coordinates)
    ]
    walls = []
    for index, (start, end) in enumerate(
        zip(coordinates, coordinates[1:] + coordinates[:1], strict=True)
    ):
        walls.append(
            WallSegment(
                id=uuid.uuid4(),
                room_id=room_id,
                project_id=project_id,
                floor_id=floor_id,
                segment_order=index,
                start_x_m=start[0],
                start_y_m=start[1],
                end_x_m=end[0],
                end_y_m=end[1],
                thickness_m=0.15,
                height_m=3.0,
                wall_type_code="A-WALL-EXT",
                is_exterior=True,
                is_structural=False,
                adjacent_wall_segment_id=None,
                finish_interior=None,
                finish_exterior=None,
                source_spec_id=spec_id,
                design_run_id=None,
                status="preliminary",
                source="ai",
                confidence=0.82,
            )
        )
    opening = Opening(
        id=uuid.uuid4(),
        wall_segment_id=walls[0].id,
        room_id=room_id,
        project_id=project_id,
        floor_id=floor_id,
        opening_type="door",
        opening_subtype="entry_single_swing",
        width_m=0.9,
        height_m=2.1,
        sill_height_m=0.0,
        position_along_wall_m=1.0,
        swing_direction="in",
        swing_side="left",
        connects_to_room_id=None,
        properties={"source_status": "derived_preliminary"},
        source_spec_id=spec_id,
        design_run_id=None,
        status="preliminary",
        source="brief_materialization",
        confidence=0.82,
    )
    return room, AtomicRoomGeometrySelection(
        boundaries=boundaries,
        walls=walls,
        openings=[opening],
        lineage_by_room={room_id: "baseline_room_unit"},
    )


# ── Service: create_design_run ──────────────────────────────────────────


@pytest.mark.asyncio(loop_scope="module")
class TestCreateDesignRun:
    """Service: create_design_run()"""

    async def test_create_pending_run(
        self,
        fake_db: AsyncMock,
        sample_project_id: uuid.UUID,
        sample_spec_id: uuid.UUID,
        sample_user_id: uuid.UUID,
    ) -> None:
        """Creating a design run returns a DesignRun with status='pending'."""
        # Mock StandardProfile lookup
        mock_profile = MagicMock()
        mock_profile.id = uuid.uuid4()
        mock_profile.name = "WST 2001-56"
        mock_profile.is_active = True
        mock_price_book = MagicMock()
        mock_price_book.id = uuid.uuid4()

        mock_spec = SimpleNamespace(
            id=sample_spec_id,
            project_id=sample_project_id,
            spec_json={},
        )
        # The default run looks for a separate, optional preliminary edition.
        no_draft = MagicMock()
        no_draft.mappings.return_value.all.return_value = []
        fake_db.execute = AsyncMock(side_effect=[
            _scalar_result(first=mock_spec),
            _scalar_result(first=mock_profile),
            _scalar_result(first=mock_price_book),
            no_draft,
        ])

        # Mock commit + refresh
        fake_db.commit = AsyncMock()
        fake_db.refresh = AsyncMock()

        run = await create_design_run(
            db=fake_db,
            project_id=sample_project_id,
            spec_id=sample_spec_id,
            user_id=sample_user_id,
        )

        assert isinstance(run, DesignRun)
        assert run.status == "pending"
        assert run.project_id == sample_project_id
        assert run.spec_id == sample_spec_id
        assert run.created_by == sample_user_id
        assert run.standard_profile_id == mock_profile.id
        assert run.price_book_id == mock_price_book.id
        assert "preliminary_price_book" not in run.input_snapshot
        assert "preliminary_price_origin" not in run.input_snapshot

    async def test_create_run_with_price_book(
        self,
        fake_db: AsyncMock,
        sample_project_id: uuid.UUID,
        sample_spec_id: uuid.UUID,
        sample_user_id: uuid.UUID,
        sample_price_book_id: uuid.UUID,
    ) -> None:
        """Creating a run with price_book_id sets it on the run."""
        mock_profile = MagicMock()
        mock_profile.id = uuid.uuid4()
        mock_profile.is_active = True

        mock_spec = SimpleNamespace(
            id=sample_spec_id,
            project_id=sample_project_id,
        )
        fake_db.execute = AsyncMock(side_effect=[
            _scalar_result(first=mock_spec),
            _scalar_result(first=mock_profile),
        ])
        fake_db.commit = AsyncMock()
        fake_db.refresh = AsyncMock()

        run = await create_design_run(
            db=fake_db,
            project_id=sample_project_id,
            spec_id=sample_spec_id,
            user_id=sample_user_id,
            price_book_id=sample_price_book_id,
        )

        assert run.price_book_id == sample_price_book_id

    async def test_create_run_no_active_profile(
        self,
        fake_db: AsyncMock,
        sample_project_id: uuid.UUID,
        sample_spec_id: uuid.UUID,
        sample_user_id: uuid.UUID,
    ) -> None:
        """No active StandardProfile raises HTTPException 409."""
        mock_spec = SimpleNamespace(
            id=sample_spec_id,
            project_id=sample_project_id,
        )
        fake_db.execute = AsyncMock(side_effect=[
            _scalar_result(first=mock_spec),
            _scalar_result(first=None),
        ])

        from fastapi import HTTPException

        with pytest.raises(HTTPException) as exc_info:
            await create_design_run(
                db=fake_db,
                project_id=sample_project_id,
                spec_id=sample_spec_id,
                user_id=sample_user_id,
            )

        assert exc_info.value.status_code == 409
        assert "StandardProfile" in exc_info.value.detail

    async def test_create_run_rejects_spec_from_another_project(
        self,
        fake_db: AsyncMock,
        sample_project_id: uuid.UUID,
        sample_spec_id: uuid.UUID,
        sample_user_id: uuid.UUID,
    ) -> None:
        """A design run cannot bind a spec outside the requested project."""
        fake_db.execute = AsyncMock(return_value=_scalar_result(first=None))

        from fastapi import HTTPException

        with pytest.raises(HTTPException) as exc_info:
            await create_design_run(
                db=fake_db,
                project_id=sample_project_id,
                spec_id=sample_spec_id,
                user_id=sample_user_id,
            )

        assert exc_info.value.status_code == 404
        assert "does not belong" in exc_info.value.detail


# ── Service: get_design_run / list_design_runs ──────────────────────────


@pytest.mark.asyncio(loop_scope="module")
class TestGetDesignRun:
    """Service: get_design_run()"""

    async def test_get_existing_run(
        self,
        fake_db: AsyncMock,
    ) -> None:
        """Getting an existing run returns the DesignRun."""
        run_id = uuid.uuid4()
        mock_run = MagicMock(spec=DesignRun)
        mock_run.id = run_id
        mock_run.status = "completed"

        fake_db.execute = AsyncMock(return_value=MagicMock(
            scalars=MagicMock(return_value=MagicMock(
                first=MagicMock(return_value=mock_run)
            ))
        ))

        result = await get_design_run(fake_db, run_id)
        assert result is not None
        assert result.id == run_id

    async def test_get_missing_run(
        self,
        fake_db: AsyncMock,
    ) -> None:
        """Getting a non-existent run returns None."""
        fake_db.execute = AsyncMock(return_value=MagicMock(
            scalars=MagicMock(return_value=MagicMock(
                first=MagicMock(return_value=None)
            ))
        ))

        result = await get_design_run(fake_db, uuid.uuid4())
        assert result is None


@pytest.mark.asyncio(loop_scope="module")
class TestListDesignRuns:
    """Service: list_design_runs()"""

    async def test_list_runs(
        self,
        fake_db: AsyncMock,
        sample_project_id: uuid.UUID,
    ) -> None:
        """Listing runs returns items and total count."""
        mock_runs = [MagicMock(spec=DesignRun) for _ in range(3)]

        fake_db.execute = AsyncMock(side_effect=[
            # First call: SELECT for items
            MagicMock(scalars=MagicMock(return_value=MagicMock(
                all=MagicMock(return_value=mock_runs)
            ))),
            # Second call: COUNT
            MagicMock(scalar_one=MagicMock(return_value=3)),
        ])

        items, total = await list_design_runs(fake_db, sample_project_id)
        assert len(items) == 3
        assert total == 3


# ── Service: execute_design_run (with mocked calculator) ────────────────


@pytest.mark.asyncio(loop_scope="module")
class TestExecuteDesignRun:
    async def test_catalog_resolution_requires_exact_selected_code(
        self,
        fake_db: AsyncMock,
    ) -> None:
        assert (
            await _find_catalog_entry(
                fake_db,
                discipline="civil",
                kind="concrete_material",
            )
            is None
        )
        fake_db.execute.assert_not_awaited()

    """Service: execute_design_run() with mocked calculator engine."""

    @patch(
        "app.services.calculators.orchestrator.calculate_house",
        new_callable=AsyncMock,
    )
    async def test_execute_success(
        self,
        mock_calc_house: AsyncMock,
        fake_db: AsyncMock,
    ) -> None:
        """Successful execution marks run as 'completed' with summary."""
        run_id = uuid.uuid4()
        project_id = uuid.uuid4()
        spec_id = uuid.uuid4()

        # ── Mock DesignRun ────────────────────────────────────────────
        mock_run = MagicMock(spec=DesignRun)
        mock_run.id = run_id
        mock_run.project_id = project_id
        mock_run.spec_id = spec_id
        mock_run.standard_profile_id = uuid.uuid4()
        mock_run.price_book_id = uuid.uuid4()
        mock_run.status = "pending"
        mock_run.input_snapshot = {}
        mock_run.result_summary = None
        mock_run.started_at = None
        mock_run.finished_at = None

        # ── Mock Project ──────────────────────────────────────────────
        mock_project = MagicMock()
        mock_project.id = project_id

        # ── Mock ProjectSpec ──────────────────────────────────────────
        mock_spec = MagicMock()
        mock_spec.version = 3
        mock_spec.spec_json = {
            "program": {
                "floor_count": 1,
                "bedroom_count": 1,
                "bathroom_count": 1,
                "parking_count": 0,
            }
        }

        mock_profile = MagicMock()
        mock_profile.id = mock_run.standard_profile_id
        mock_profile.name = "Test profile"
        mock_profile.version = "1"
        mock_profile.rules_json = {}

        # ── Mock Room ─────────────────────────────────────────────────
        mock_room, architecture_geometry = _room_geometry_fixture(
            project_id=project_id,
            spec_id=spec_id,
        )

        # ── Sequential DB execute responses ───────────────────────────
        # execute_design_run calls db.execute in this order:
        #   1. SELECT DesignRun (selectinload) → mock_run
        #   2. commit (mark running) — no execute
        #   3. SELECT Project → mock_project
        #   4. SELECT ProjectSpec → mock_spec
        #   5. SELECT Room (all) → [mock_room]
        #   6. commit (input_snapshot) — no execute
        #   7. Calculator runs (mocked)
        #   8. 9x flush for CalcResult — no execute (db.add + flush)
        #   9. _fetch_boq_items_for_run → [] (empty)
        #  10. commit + refresh

        call_count = 0

        def _make_execute_side_effect():
            async def _execute(stmt):
                nonlocal call_count
                call_count += 1
                if call_count == 1:
                    # DesignRun with selectinload
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            first=MagicMock(return_value=mock_run)
                        ))
                    )
                elif call_count == 2:
                    # Project
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            first=MagicMock(return_value=mock_project)
                        ))
                    )
                elif call_count == 3:
                    # ProjectSpec
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            first=MagicMock(return_value=mock_spec)
                        ))
                    )
                elif call_count == 4:
                    # StandardProfile
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            first=MagicMock(return_value=mock_profile)
                        ))
                    )
                elif call_count == 5:
                    # Rooms (all)
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            all=MagicMock(return_value=[mock_room])
                        ))
                    )
                else:
                    # _fetch_boq_items_for_run and any other calls → empty
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            all=MagicMock(return_value=[]),
                            first=MagicMock(return_value=None),
                        ))
                    )
            return _execute

        fake_db.execute = AsyncMock(side_effect=_make_execute_side_effect())
        fake_db.commit = AsyncMock()
        fake_db.refresh = AsyncMock()
        fake_db.flush = AsyncMock()
        fake_db.add = MagicMock()

        # ── Mock calculator result ────────────────────────────────────
        from app.services.calculators.orchestrator import HouseCalculationResult

        calc_result = HouseCalculationResult()
        calc_result.architecture = {
            "rooms": [
                {
                    "room_id": str(mock_room.id),
                    "name": mock_room.name,
                    "area_m2": float(mock_room.area_sqm),
                    "floor_number": mock_room.floor.floor_number,
                    "source_status": "persisted_geometry",
                }
            ],
            "floor_count": 1,
            "room_inventory_scope": "all_floors",
            "warnings": [],
        }
        calc_result.electrical = {
            "service_type": "1ph-230v",
            "phase_count": 1,
            "phases": 1,
            "voltage_ln": 230.0,
            "voltage_ll": 230.0,
            "panel_id": "LP-1",
            "circuits": [
                {
                    "circuit_id": "C-01",
                    "name": "Lighting",
                    "description": "Lighting",
                    "room_ids": [str(mock_room.id)],
                    "type": "lighting",
                    "connected_load_va": 600.0,
                    "load_va": 600.0,
                    "demand_factor": 0.8,
                    "demand_load_va": 480.0,
                    "current_a": 2.61,
                    "phase": "L1",
                    "poles": 1,
                    "wire_mm2": 1.5,
                    "ampacity_a": 15.0,
                    "mcb_a": 10.0,
                    "breaker_a": 10.0,
                    "conduit_size_mm": 20.0,
                    "voltage_drop_formula_profile": (
                        "schneider-eig-steady-load-rx/1"
                    ),
                    "source_status": "calculated",
                }
            ],
            "total_connected_va": 600.0,
            "total_demand_va": 480.0,
            "demand_factor": 0.8,
            "main_current_a": 2.09,
            "main_current_basis": "single_phase_demand_va_over_voltage_ln",
            "main_breaker_a": 10.0,
            "warnings": [],
        }
        from app.services.calculators.orchestrator import _calc_civil, _calc_sanitary

        calculation_spec = {
            "floors": 1,
            "occupants": 2,
            "has_water_tank": False,
            "has_solar": False,
            "rooms": [
                {
                    "id": str(mock_room.id),
                    "name": mock_room.name,
                    "type": mock_room.room_type,
                    "room_type": mock_room.room_type,
                    "area_m2": float(mock_room.area_sqm),
                    "floor_number": mock_room.floor.floor_number,
                    "source_status": "persisted_geometry",
                }
            ],
        }
        calc_result.sanitary = _calc_sanitary(calculation_spec)
        calc_result.solar = {"intent": "none", "system_type": "on_grid", "skipped": True, "warnings": []}
        calc_result.hvac = {"ac_rooms": [], "warnings": []}
        calc_result.civil = _calc_civil(calculation_spec, calc_result)
        calc_result.boq = {"items": [], "warnings": []}
        calc_result.earthing = {"warnings": []}
        calc_result.rcd_compliance = {"warnings": []}
        calc_result.duration_ms = 1234
        calc_result.discipline_count = 9
        calc_result.discipline_results = {d: "ok" for d in [
            "architecture", "electrical", "civil", "sanitary", "solar",
            "boq", "hvac", "earthing", "rcd_compliance",
        ]}
        mock_calc_house.return_value = calc_result

        # ── Execute ───────────────────────────────────────────────────
        empty_ancillary: dict[str, list[object]] = {key: [] for key in ANCILLARY_GEOMETRY_FIELDS}
        priced_catalog = MagicMock(spec=CatalogEntry)
        priced_catalog.id = uuid.uuid4()
        with (
            patch(
                "app.services.geometry_selection.load_atomic_room_geometry",
                new_callable=AsyncMock,
                return_value=architecture_geometry,
            ),
            patch(
                "app.services.architecture_snapshot.load_architecture_ancillary_geometry",
                new_callable=AsyncMock,
                return_value=empty_ancillary,
            ),
            patch(
                "app.services.design_runs._resolve_boq_catalog_price",
                new_callable=AsyncMock,
                return_value=(
                    priced_catalog,
                    100.0,
                    {
                        "price_source_status": "PROVISIONAL",
                        "unit_price": 100.0,
                        "currency": "THB",
                        "source_meta": {
                            "supplier": "Test supplier",
                            "source_url": "https://example.com/item",
                            "captured_date": "2026-08-14",
                            "region": "TH-CENTRAL",
                            "vat_basis": "VAT_INCLUDED",
                            "status": "PROVISIONAL",
                        },
                    },
                ),
            ),
        ):
            result = await execute_design_run(fake_db, run_id)

        # ── Verify ────────────────────────────────────────────────────
        assert result.status == "completed"
        assert result.result_summary is not None
        assert result.result_summary["discipline_count"] == 9
        electrical_result = next(
            call.args[0]
            for call in fake_db.add.call_args_list
            if isinstance(call.args[0], CalcResult)
            and call.args[0].discipline == "electrical"
        )
        assert (
            electrical_result.output_data["calculation_evidence_manifest"][
                "discipline"
            ]
            == "electrical"
        )
        added_objects = [call.args[0] for call in fake_db.add.call_args_list]
        priced_boq_items = [
            item for item in added_objects if isinstance(item, BOQItem)
        ]
        assert priced_boq_items
        assert all(
            item.catalog_entry_id == priced_catalog.id for item in priced_boq_items
        )
        assert all(
            item.price_snapshot["price_source_status"]
            == "PROVISIONAL"
            for item in priced_boq_items
        )
        assert not any(isinstance(item, CatalogEntry) for item in added_objects)

    @patch(
        "app.services.calculators.orchestrator.calculate_house",
        new_callable=AsyncMock,
    )
    async def test_execute_calculator_error(
        self,
        mock_calc_house: AsyncMock,
        fake_db: AsyncMock,
    ) -> None:
        """Calculator exception marks run as 'failed' and re-raises."""
        run_id = uuid.uuid4()
        project_id = uuid.uuid4()
        spec_id = uuid.uuid4()

        # ── Mock DesignRun ────────────────────────────────────────────
        mock_run = MagicMock(spec=DesignRun)
        mock_run.id = run_id
        mock_run.project_id = project_id
        mock_run.spec_id = spec_id
        mock_run.standard_profile_id = uuid.uuid4()
        mock_run.price_book_id = uuid.uuid4()
        mock_run.status = "pending"
        mock_run.input_snapshot = {}
        mock_run.result_summary = None
        mock_run.started_at = None
        mock_run.finished_at = None

        # ── Mock Project ──────────────────────────────────────────────
        mock_project = MagicMock()
        mock_project.id = project_id

        # ── Mock ProjectSpec ──────────────────────────────────────────
        mock_spec = MagicMock()
        mock_spec.version = 3
        mock_spec.spec_json = {
            "program": {
                "floor_count": 1,
                "bedroom_count": 1,
                "bathroom_count": 1,
                "parking_count": 0,
            }
        }

        mock_profile = MagicMock()
        mock_profile.id = mock_run.standard_profile_id
        mock_profile.name = "Test profile"
        mock_profile.version = "1"
        mock_profile.rules_json = {}

        # ── Mock Room ─────────────────────────────────────────────────
        mock_room, architecture_geometry = _room_geometry_fixture(
            project_id=project_id,
            spec_id=spec_id,
        )

        call_count = 0

        def _make_execute_side_effect():
            async def _execute(stmt):
                nonlocal call_count
                call_count += 1
                if call_count == 1:
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            first=MagicMock(return_value=mock_run)
                        ))
                    )
                elif call_count == 2:
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            first=MagicMock(return_value=mock_project)
                        ))
                    )
                elif call_count == 3:
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            first=MagicMock(return_value=mock_spec)
                        ))
                    )
                elif call_count == 4:
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            first=MagicMock(return_value=mock_profile)
                        ))
                    )
                elif call_count == 5:
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            all=MagicMock(return_value=[mock_room])
                        ))
                    )
                elif fake_db.rollback.await_count and stmt.column_descriptions[0]["entity"] is DesignRun:
                    # Failure persistence re-loads the committed run after rollback.
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            first=MagicMock(return_value=mock_run)
                        ))
                    )
                else:
                    return MagicMock(
                        scalars=MagicMock(return_value=MagicMock(
                            all=MagicMock(return_value=[]),
                            first=MagicMock(return_value=None),
                        ))
                    )
            return _execute

        fake_db.execute = AsyncMock(side_effect=_make_execute_side_effect())
        fake_db.commit = AsyncMock()
        fake_db.refresh = AsyncMock()
        fake_db.flush = AsyncMock()
        fake_db.add = MagicMock()

        # Calculator raises ValueError AFTER DB queries succeed
        mock_calc_house.side_effect = ValueError("Mock calculator failure")

        empty_ancillary: dict[str, list[object]] = {key: [] for key in ANCILLARY_GEOMETRY_FIELDS}
        with (
            patch(
                "app.services.geometry_selection.load_atomic_room_geometry",
                new_callable=AsyncMock,
                return_value=architecture_geometry,
            ),
            patch(
                "app.services.architecture_snapshot.load_architecture_ancillary_geometry",
                new_callable=AsyncMock,
                return_value=empty_ancillary,
            ),
            pytest.raises(ValueError, match="Mock calculator failure"),
        ):
            await execute_design_run(fake_db, run_id)

        assert mock_run.status == "failed"
        assert mock_run.result_summary is not None
        assert "error" in mock_run.result_summary


# ── Service: get_boq_for_run / get_calc_results_for_run ─────────────────


@pytest.mark.asyncio(loop_scope="module")
class TestGetBOQAndCalcResults:
    """Service: get_boq_for_run(), get_calc_results_for_run()"""

    async def test_get_boq_for_run(
        self,
        fake_db: AsyncMock,
    ) -> None:
        """get_boq_for_run returns BOQ items."""
        run_id = uuid.uuid4()
        fake_db.execute = AsyncMock(return_value=MagicMock(
            scalars=MagicMock(return_value=MagicMock(
                all=MagicMock(return_value=[])
            ))
        ))

        items = await get_boq_for_run(fake_db, run_id)
        assert items == []

    async def test_get_calc_results_for_run(
        self,
        fake_db: AsyncMock,
    ) -> None:
        """get_calc_results_for_run returns calc results."""
        run_id = uuid.uuid4()
        fake_db.execute = AsyncMock(return_value=MagicMock(
            scalars=MagicMock(return_value=MagicMock(
                all=MagicMock(return_value=[])
            ))
        ))

        items = await get_calc_results_for_run(fake_db, run_id)
        assert items == []


# ── Schema tests ─────────────────────────────────────────────────────────


class TestSchemas:
    """Pydantic schema validation for design runs."""

    def test_create_design_run_request(self) -> None:
        """CreateDesignRunRequest validates correctly."""
        from app.schemas.design_runs import CreateDesignRunRequest

        spec_id = uuid.uuid4()
        req = CreateDesignRunRequest(spec_id=spec_id)
        assert req.spec_id == spec_id
        assert req.price_book_id is None

        pb_id = uuid.uuid4()
        req2 = CreateDesignRunRequest(spec_id=spec_id, price_book_id=pb_id)
        assert req2.price_book_id == pb_id

    def test_design_run_response_from_attributes(self) -> None:
        """DesignRunResponse can be built from model_validate."""
        from app.schemas.design_runs import DesignRunResponse

        # Create a mock with from_attributes
        mock_run = MagicMock(spec=DesignRun)
        mock_run.id = uuid.uuid4()
        mock_run.project_id = uuid.uuid4()
        mock_run.spec_id = uuid.uuid4()
        mock_run.price_book_id = uuid.uuid4()
        mock_run.status = "completed"
        mock_run.input_snapshot = {}
        mock_run.result_summary = {"discipline_count": 9}
        mock_run.started_at = None
        mock_run.finished_at = None
        mock_run.created_at = None

        resp = DesignRunResponse.model_validate(mock_run)
        assert resp.status == "completed"
        assert resp.spec_id == mock_run.spec_id
        assert resp.price_book_id == mock_run.price_book_id
        assert resp.result_summary == {"discipline_count": 9}

    def test_boq_summary_response(self) -> None:
        """BOQSummaryResponse aggregates correctly."""
        from app.schemas.design_runs import BOQItemResponse, BOQSummaryResponse

        items = [
            BOQItemResponse(
                id=uuid.uuid4(),
                discipline="electrical",
                description="Cable",
                quantity=10.0,
                unit="m",
                unit_price_thb=50.0,
                total_price_thb=500.0,
                price_snapshot={},
                created_at=None,  # type: ignore[arg-type]
            ),
            BOQItemResponse(
                id=uuid.uuid4(),
                discipline="civil",
                description="Concrete",
                quantity=5.0,
                unit="m³",
                unit_price_thb=2000.0,
                total_price_thb=10000.0,
                price_snapshot={},
                created_at=None,  # type: ignore[arg-type]
            ),
        ]

        summary = BOQSummaryResponse(
            items=items,
            grand_total_thb=10500.0,
            discipline_totals={"electrical": 500.0, "civil": 10000.0},
            item_count=2,
        )
        assert summary.grand_total_thb == 10500.0
        assert summary.item_count == 2
