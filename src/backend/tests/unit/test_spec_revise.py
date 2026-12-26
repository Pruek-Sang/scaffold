"""
Unit tests for SpecService.revise_spec — LOD 200‑300 inline parameter editing.

Tests:
  - revise_spec creates a new spec version
  - revise_spec deep-merges dotted-path edits correctly
  - revise_spec rejects non-latest spec
  - revise_spec rejects engineer-only fields for non-engineer
  - revise_spec preserves unedited fields
  - revise_spec increments version number
  - deep_merge helper handles nested dotted paths
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import uuid
from fastapi import HTTPException

from app.services.brief_materialization import _derive_lot_dimensions
from app.services.spec_service import (
    SpecService,
    deep_merge,
    reconcile_site_dimension_edits,
)


@pytest.mark.parametrize("field", ["plot_width_m", "lot_width"])
def test_revised_dimension_alias_drives_materialization(field: str) -> None:
    base = {"site": {"lot_width": 11.55, "plot_width_m": 11.55, "lot_depth": 17.32}}
    edits = {f"site.{field}": 12.0, "site.plot_depth_m": 16.0}
    revised = deep_merge(base, edits)
    reconcile_site_dimension_edits(revised, edits)
    assert _derive_lot_dimensions(revised)[:2] == (12.0, 16.0)
    assert base["site"]["lot_width"] == 11.55


def test_conflicting_dimension_alias_revision_is_rejected() -> None:
    edits = {"site.plot_width_m": 12.0, "site.lot_width": 14.0}
    revised = deep_merge({}, edits)
    with pytest.raises(HTTPException) as error:
        reconcile_site_dimension_edits(revised, edits)
    assert error.value.status_code == 422

# ---------------------------------------------------------------------------
# seed_roles override — prevents parent conftest from requiring a live DB
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def seed_roles() -> None:
    return None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_db() -> MagicMock:
    db = MagicMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    db.execute = AsyncMock(return_value=result)
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.flush = AsyncMock()
    db.rollback = AsyncMock()
    return db


@pytest.fixture
def service(mock_db: MagicMock) -> SpecService:
    return SpecService(mock_db)


@pytest.fixture(autouse=True)
def patch_revise_side_effects(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Keep revise_spec unit tests focused while proving side effects exist."""

    project = MagicMock()
    project.id = "00000000-0000-0000-0000-000000000001"
    monkeypatch.setattr(
        SpecService,
        "_verify_project_exists",
        AsyncMock(return_value=project),
    )
    summary = MagicMock()
    summary.model_dump.return_value = {
        "floors_created": 0,
        "floors_updated": 0,
        "rooms_created": 0,
        "rooms_updated": 0,
        "rooms_preserved": 0,
    }
    materialize_mock = AsyncMock(return_value=summary)
    monkeypatch.setattr(
        "app.services.spec_service.materialize_brief_to_rooms",
        materialize_mock,
    )
    return materialize_mock


@pytest.fixture
def project_id() -> Any:
    return "00000000-0000-0000-0000-000000000001"


@pytest.fixture
def spec_id() -> Any:
    return "00000000-0000-0000-0000-000000000010"


@pytest.fixture
def current_user() -> MagicMock:
    user = MagicMock()
    user.id = "00000000-0000-0000-0000-000000000100"
    user.role = "Project Owner"
    return user


def make_mock_spec(
    *,
    id: str = "00000000-0000-0000-0000-000000000010",
    project_id: str = "00000000-0000-0000-0000-000000000001",
    version: int = 1,
    is_latest: bool = True,
    spec_json: dict[str, Any] | None = None,
    status: str = "draft",
) -> MagicMock:
    spec = MagicMock()
    spec.id = id
    spec.project_id = project_id
    spec.version = version
    spec.is_latest = is_latest
    spec.status = status
    spec.spec_json = spec_json or {
        "site": {"plot_width_m": 12, "plot_depth_m": 20},
        "program": {"bedroom_count": 3, "bathroom_count": 2, "floor_count": 2},
        "architecture": {"wall_thickness_mm": 100},
    }
    return spec


# ---------------------------------------------------------------------------
# Tests: deep_merge helper
# ---------------------------------------------------------------------------


class TestDeepMerge:
    def test_single_nested_path(self) -> None:
        base = {"site": {"plot_width_m": 10}}
        result = deep_merge(base, {"site.plot_width_m": 14})
        assert result["site"]["plot_width_m"] == 14

    def test_multiple_dotted_paths(self) -> None:
        base = {"site": {}, "program": {}}
        result = deep_merge(
            base,
            {"site.plot_width_m": 14, "program.bedroom_count": 4},
        )
        assert result["site"]["plot_width_m"] == 14
        assert result["program"]["bedroom_count"] == 4

    def test_preserves_unchanged_fields(self) -> None:
        base = {"site": {"plot_width_m": 12, "plot_depth_m": 20}}
        result = deep_merge(base, {"site.plot_width_m": 14})
        assert result["site"]["plot_width_m"] == 14
        assert result["site"]["plot_depth_m"] == 20

    def test_deeply_nested_path(self) -> None:
        base = {"a": {"b": {"c": {"d": 1}}}}
        result = deep_merge(base, {"a.b.c.d": 99})
        assert result["a"]["b"]["c"]["d"] == 99

    def test_creates_intermediate_dicts(self) -> None:
        base: dict[str, Any] = {}
        result = deep_merge(base, {"x.y.z": "val"})
        assert result["x"]["y"]["z"] == "val"

    def test_original_unchanged(self) -> None:
        base = {"site": {"plot_width_m": 10}}
        _ = deep_merge(base, {"site.plot_width_m": 99})
        assert base["site"]["plot_width_m"] == 10

    def test_flat_key(self) -> None:
        base = {"key1": "old"}
        result = deep_merge(base, {"key1": "new"})
        assert result["key1"] == "new"


# ---------------------------------------------------------------------------
# Tests: revise_spec
# ---------------------------------------------------------------------------


class TestReviseSpec:
    """Tests for SpecService.revise_spec."""

    @pytest.mark.parametrize("fails", [False, True, "unexpected"])
    async def test_actual_spec_creation_waits_for_stair_materialization_before_commit(
        self, service, mock_db, project_id, spec_id, current_user, monkeypatch, fails,
    ):
        from app.services import spec_service as module
        from app.services.calculators.stair_geometry import StairGeometryInputError
        from app.services.brief_materialization import MaterializationSummary

        trace = []
        monkeypatch.setattr(service, "_get_spec_or_404", AsyncMock(return_value=make_mock_spec(id=spec_id)))
        monkeypatch.setattr(service, "_check_signed_locks", AsyncMock())
        monkeypatch.setattr(service, "_check_engineer_fields", AsyncMock())
        monkeypatch.setattr(service, "_mark_all_not_latest", AsyncMock())
        monkeypatch.setattr(service, "_get_next_version", AsyncMock(return_value=2))

        async def flush():
            trace.append("flush")
            mock_db.add.call_args.args[0].id = uuid.uuid4()

        async def commit():
            trace.append("commit")

        async def materialize(**kwargs):
            trace.append("materialize")
            mock_db.commit.assert_not_awaited()
            assert kwargs["project_spec"] is mock_db.add.call_args.args[0]
            if fails == "unexpected":
                raise RuntimeError("unexpected materializer failure")
            if fails:
                raise StairGeometryInputError("NEEDS_ENGINEER_RECONFIRMATION: room overlaps stair")
            return MaterializationSummary()

        async def emit(event, payload):
            assert trace[-1] in {"commit", "spec.created"}
            trace.append(event)

        mock_db.flush.side_effect, mock_db.commit.side_effect = flush, commit
        monkeypatch.setattr(module, "materialize_brief_to_rooms", AsyncMock(side_effect=materialize))
        event_mock = AsyncMock(side_effect=emit)
        monkeypatch.setattr(module.EventBus, "emit", event_mock)
        if fails == "unexpected":
            with pytest.raises(RuntimeError, match="unexpected materializer failure"):
                await service.revise_spec(project_id, spec_id, {"site.plot_width_m": 14}, current_user)
            mock_db.commit.assert_not_awaited()
            mock_db.rollback.assert_awaited_once()
            event_mock.assert_not_awaited()
        elif fails:
            with pytest.raises(HTTPException) as error:
                await service.revise_spec(project_id, spec_id, {"site.plot_width_m": 14}, current_user)
            assert error.value.status_code == 409
            assert error.value.detail == {"code": "NEEDS_ENGINEER_RECONFIRMATION",
                "message": "room overlaps stair", "field_path": "program.stair_design"}
            mock_db.commit.assert_not_awaited()
            mock_db.rollback.assert_awaited_once()
            event_mock.assert_not_awaited()
        else:
            result = await service.revise_spec(project_id, spec_id, {"site.plot_width_m": 14}, current_user)
            assert result.version == 2
            assert trace == ["flush", "materialize", "commit", "spec.created", "spec.revised"]
            mock_db.commit.assert_awaited_once()
            mock_db.rollback.assert_not_awaited()

    @patch.object(SpecService, "_get_spec_or_404")
    @patch.object(SpecService, "_check_signed_locks")
    @patch.object(SpecService, "_check_engineer_fields")
    @patch.object(SpecService, "create_spec")
    @patch("app.services.spec_service.EventBus.emit")
    async def test_revise_creates_new_version(
        self,
        mock_emit: AsyncMock,
        mock_create_spec: AsyncMock,
        mock_check_engineer: AsyncMock,
        mock_check_locks: AsyncMock,
        mock_get_spec: AsyncMock,
        service: SpecService,
        project_id: Any,
        spec_id: Any,
        current_user: MagicMock,
        patch_revise_side_effects: AsyncMock,
    ) -> None:
        """revise_spec should create a new version via create_spec."""
        existing = make_mock_spec(id=spec_id, is_latest=True)
        mock_get_spec.return_value = existing

        new_spec = make_mock_spec(
            id="new-spec-uuid",
            version=2,
            is_latest=True,
            spec_json=deep_merge(existing.spec_json, {"site.plot_width_m": 14}),
        )
        mock_create_spec.return_value = new_spec

        result = await service.revise_spec(
            project_id=project_id,
            spec_id=spec_id,
            edits={"site.plot_width_m": 14},
            current_user=current_user,
        )

        mock_get_spec.assert_awaited_once_with(project_id, spec_id, lock_for_update=True)
        mock_check_locks.assert_called_once_with(spec_id)
        mock_create_spec.assert_called_once()
        assert mock_create_spec.call_args[1]["source_type"] == "inline_edit"
        assert mock_create_spec.call_args[1]["spec_json"]["site"]["plot_width_m"] == 14
        patch_revise_side_effects.assert_awaited_once()
        assert patch_revise_side_effects.call_args.kwargs["project_spec"] == new_spec
        assert result == new_spec
        assert mock_create_spec.call_args.kwargs["_defer_commit"] is True
        assert [call.args[0] for call in mock_emit.call_args_list] == ["spec.created", "spec.revised"]

    @patch.object(SpecService, "_get_spec_or_404")
    @patch.object(SpecService, "_check_signed_locks")
    @patch.object(SpecService, "_check_engineer_fields")
    @patch.object(SpecService, "create_spec")
    @patch("app.services.spec_service.EventBus.emit")
    async def test_revise_deep_merges_correctly(
        self,
        mock_emit: AsyncMock,
        mock_create_spec: AsyncMock,
        mock_check_engineer: AsyncMock,
        mock_check_locks: AsyncMock,
        mock_get_spec: AsyncMock,
        service: SpecService,
        project_id: Any,
        spec_id: Any,
        current_user: MagicMock,
    ) -> None:
        """Deep merge should apply dotted edits and preserve other fields."""
        existing = make_mock_spec(id=spec_id, is_latest=True)
        mock_get_spec.return_value = existing

        new_spec = make_mock_spec(
            id="new-spec-uuid",
            version=2,
            spec_json=deep_merge(existing.spec_json, {"program.bedroom_count": 4}),
        )
        mock_create_spec.return_value = new_spec

        result = await service.revise_spec(
            project_id=project_id,
            spec_id=spec_id,
            edits={"program.bedroom_count": 4},
            current_user=current_user,
        )

        merged = mock_create_spec.call_args[1]["spec_json"]
        # Edited field should have new value
        assert merged["program"]["bedroom_count"] == 4
        # Unedited fields preserved
        assert merged["program"]["bathroom_count"] == 2
        assert merged["site"]["plot_width_m"] == 12
        assert merged["architecture"]["wall_thickness_mm"] == 100
        assert result == new_spec

    @patch.object(SpecService, "_get_spec_or_404")
    async def test_revise_rejects_non_latest(
        self,
        mock_get_spec: AsyncMock,
        service: SpecService,
        project_id: Any,
        spec_id: Any,
        current_user: MagicMock,
    ) -> None:
        """Revising a non-latest spec should raise 409."""
        mock_get_spec.return_value = make_mock_spec(id=spec_id, is_latest=False)

        with pytest.raises(Exception) as exc_info:
            await service.revise_spec(
                project_id=project_id,
                spec_id=spec_id,
                edits={"site.plot_width_m": 14},
                current_user=current_user,
            )

        assert exc_info.value.status_code == 409  # type: ignore[union-attr]
        assert "latest version" in str(exc_info.value.detail).lower()  # type: ignore[union-attr]

    @patch.object(SpecService, "_get_spec_or_404")
    @patch.object(SpecService, "_check_signed_locks")
    @patch.object(SpecService, "_check_engineer_fields")
    @patch.object(SpecService, "create_spec")
    async def test_revise_checks_engineer_fields(
        self,
        mock_create_spec: AsyncMock,
        mock_check_engineer: AsyncMock,
        mock_check_locks: AsyncMock,
        mock_get_spec: AsyncMock,
        service: SpecService,
        project_id: Any,
        spec_id: Any,
        current_user: MagicMock,
    ) -> None:
        """Engineer-only field edit without engineer role should raise 403."""
        existing = make_mock_spec(id=spec_id, is_latest=True)
        mock_get_spec.return_value = existing

        mock_check_engineer.side_effect = Exception("403: engineer-only")
        mock_check_engineer.side_effect.status_code = 403  # type: ignore[attr-defined]

        with pytest.raises(Exception) as exc_info:
            await service.revise_spec(
                project_id=project_id,
                spec_id=spec_id,
                edits={"structural_beam_specs.load_kn": 50},
                current_user=current_user,
            )

        mock_check_engineer.assert_called_once()
        assert exc_info.value.status_code == 403
        # Verify the root field was extracted for engineer check
        call_args = mock_check_engineer.call_args[0]
        assert "structural_beam_specs" in call_args[0]

    @patch.object(SpecService, "_get_spec_or_404")
    @patch.object(SpecService, "_check_signed_locks")
    @patch.object(SpecService, "_check_engineer_fields")
    @patch.object(SpecService, "create_spec")
    async def test_revise_preserves_unchanged_fields(
        self,
        mock_create_spec: AsyncMock,
        mock_check_engineer: AsyncMock,
        mock_check_locks: AsyncMock,
        mock_get_spec: AsyncMock,
        service: SpecService,
        project_id: Any,
        spec_id: Any,
        current_user: MagicMock,
    ) -> None:
        """All fields not in the edits dict should remain as-is."""
        existing = make_mock_spec(id=spec_id, is_latest=True)
        mock_get_spec.return_value = existing
        mock_create_spec.return_value = make_mock_spec(version=2)

        await service.revise_spec(
            project_id=project_id,
            spec_id=spec_id,
            edits={"site.plot_width_m": 14},
            current_user=current_user,
        )

        merged = mock_create_spec.call_args[1]["spec_json"]
        assert merged["program"]["bedroom_count"] == 3
        assert merged["program"]["bathroom_count"] == 2
        assert merged["program"]["floor_count"] == 2
        assert merged["architecture"]["wall_thickness_mm"] == 100
        assert merged["site"]["plot_depth_m"] == 20
        assert merged["site"]["plot_width_m"] == 14

    @patch.object(SpecService, "_get_spec_or_404")
    @patch.object(SpecService, "_check_signed_locks")
    @patch.object(SpecService, "_check_engineer_fields")
    @patch.object(SpecService, "create_spec")
    @patch("app.services.spec_service.EventBus.emit")
    async def test_revise_increments_version(
        self,
        mock_emit: AsyncMock,
        mock_create_spec: AsyncMock,
        mock_check_engineer: AsyncMock,
        mock_check_locks: AsyncMock,
        mock_get_spec: AsyncMock,
        service: SpecService,
        project_id: Any,
        spec_id: Any,
        current_user: MagicMock,
    ) -> None:
        """New spec should have an incremented version."""
        existing = make_mock_spec(id=spec_id, version=1, is_latest=True)
        mock_get_spec.return_value = existing

        new_spec = make_mock_spec(
            id="new-spec-uuid", version=2, is_latest=True,
        )
        mock_create_spec.return_value = new_spec

        result = await service.revise_spec(
            project_id=project_id,
            spec_id=spec_id,
            edits={"site.plot_width_m": 14},
            current_user=current_user,
        )

        assert result.version == 2
    @patch.object(SpecService, "_get_spec_or_404")
    @patch.object(SpecService, "_check_signed_locks")
    async def test_revise_rejects_signed_locks(
        self,
        mock_check_locks: AsyncMock,
        mock_get_spec: AsyncMock,
        service: SpecService,
        project_id: Any,
        spec_id: Any,
        current_user: MagicMock,
    ) -> None:
        """Editing a spec with signed discipline locks should raise 409."""
        existing = make_mock_spec(id=spec_id, is_latest=True)
        mock_get_spec.return_value = existing

        mock_check_locks.side_effect = Exception(
            "Spec has approved discipline sign-offs",
        )
        mock_check_locks.side_effect.status_code = 409  # type: ignore[attr-defined]

        with pytest.raises(Exception):
            await service.revise_spec(
                project_id=project_id,
                spec_id=spec_id,
                edits={"site.plot_width_m": 14},
                current_user=current_user,
            )

        mock_check_locks.assert_called_once_with(spec_id)
