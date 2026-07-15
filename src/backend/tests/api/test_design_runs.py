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
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.run_results import DesignRun
from app.services.design_runs import (
    create_design_run,
    execute_design_run,
    get_boq_for_run,
    get_calc_results_for_run,
    get_design_run,
    list_design_runs,
)

# Override global seed_roles fixture — these tests use mocked sessions
@pytest.fixture(autouse=True)
def seed_roles():
    """No-op override: design_runs tests use mocked AsyncSession."""
    return None


pytestmark = pytest.mark.asyncio(scope="module")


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


# ── Service: create_design_run ──────────────────────────────────────────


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

        fake_db.execute = AsyncMock(return_value=MagicMock(
            scalars=MagicMock(return_value=MagicMock(
                first=MagicMock(return_value=mock_profile)
            ))
        ))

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
        assert run.price_book_id is None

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

        fake_db.execute = AsyncMock(return_value=MagicMock(
            scalars=MagicMock(return_value=MagicMock(
                first=MagicMock(return_value=mock_profile)
            ))
        ))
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
        fake_db.execute = AsyncMock(return_value=MagicMock(
            scalars=MagicMock(return_value=MagicMock(
                first=MagicMock(return_value=None)
            ))
        ))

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


# ── Service: get_design_run / list_design_runs ──────────────────────────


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


class TestExecuteDesignRun:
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
        mock_run.price_book_id = None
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
        mock_spec.spec_json = {}

        mock_profile = MagicMock()
        mock_profile.id = mock_run.standard_profile_id
        mock_profile.name = "Test profile"
        mock_profile.version = "1"
        mock_profile.rules_json = {}

        # ── Mock Room ─────────────────────────────────────────────────
        from unittest.mock import PropertyMock

        mock_room = MagicMock()
        mock_room.id = uuid.uuid4()
        mock_room.floor_id = uuid.uuid4()
        mock_room.name = "Living Room"
        mock_room.name_th = None
        mock_room.width_m = 4.0
        mock_room.length_m = 5.0
        mock_room.room_type = "living_room"
        mock_room.sort_order = 0
        mock_room.area_sqm = 20.0
        type(mock_room).floor = PropertyMock(return_value=MagicMock(floor_number=1))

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
        calc_result.architecture = {"rooms": [], "warnings": []}
        calc_result.electrical = {"circuits": [], "warnings": []}
        calc_result.civil = {"warnings": []}
        calc_result.sanitary = {"warnings": []}
        calc_result.solar = {"skipped": True, "warnings": []}
        calc_result.boq = {"items": [], "warnings": []}
        calc_result.hvac = {"ac_rooms": [], "warnings": []}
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
        result = await execute_design_run(fake_db, run_id)

        # ── Verify ────────────────────────────────────────────────────
        assert result.status == "completed"
        assert result.result_summary is not None
        assert result.result_summary["discipline_count"] == 9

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
        mock_run.price_book_id = None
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
        mock_spec.spec_json = {}

        mock_profile = MagicMock()
        mock_profile.id = mock_run.standard_profile_id
        mock_profile.name = "Test profile"
        mock_profile.version = "1"
        mock_profile.rules_json = {}

        # ── Mock Room ─────────────────────────────────────────────────
        from unittest.mock import PropertyMock

        mock_room = MagicMock()
        mock_room.id = uuid.uuid4()
        mock_room.floor_id = uuid.uuid4()
        mock_room.name = "Living Room"
        mock_room.name_th = None
        mock_room.width_m = 4.0
        mock_room.length_m = 5.0
        mock_room.room_type = "living_room"
        mock_room.sort_order = 0
        mock_room.area_sqm = 20.0
        type(mock_room).floor = PropertyMock(return_value=MagicMock(floor_number=1))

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
                elif call_count == 6:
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

        with pytest.raises(ValueError, match="Mock calculator failure"):
            await execute_design_run(fake_db, run_id)

        assert mock_run.status == "failed"
        assert mock_run.result_summary is not None
        assert "error" in mock_run.result_summary


# ── Service: get_boq_for_run / get_calc_results_for_run ─────────────────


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
        mock_run.status = "completed"
        mock_run.input_snapshot = {}
        mock_run.result_summary = {"discipline_count": 9}
        mock_run.started_at = None
        mock_run.finished_at = None
        mock_run.created_at = None

        resp = DesignRunResponse.model_validate(mock_run)
        assert resp.status == "completed"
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
