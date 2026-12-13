"""HTTP scope and source separation for the Canvas model."""
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.api.bim_lapin import _viewer_response, get_bim_scene


@pytest.mark.asyncio
async def test_viewer_refuses_foreign_project_before_loading_model():
    run = SimpleNamespace(id=UUID(int=1), project_id=UUID(int=2), status="pending")
    with pytest.raises(HTTPException) as err:
        await get_bim_scene(UUID(int=3), run, None)
    assert err.value.status_code == 404
    with pytest.raises(HTTPException) as err:
        await get_bim_scene(run.project_id, run, None)
    assert err.value.status_code == 409


def test_viewer_rejects_empty_geometry():
    with pytest.raises(ValueError, match="No renderable"):
        _viewer_response({}, UUID(int=1))


def test_viewer_does_not_publish_unrelated_snapshot_or_invent_axes():
    import json

    scene = {
        "schema": "scaffold.bim_3d_scene/1", "units": "m", "coordinate_system": "WCS",
        "lineage": {"design_run_id": "r"}, "storeys": [], "walls": [],
        "foundations": [], "pedestals": [], "input_snapshot": {"price": "private"},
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
