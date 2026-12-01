"""Actual frozen source must reject forged stair opening destinations/dimensions."""
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile
import uuid

import pytest

from app.services.architecture_snapshot import load_architecture_geometry_snapshot


def snapshot():
    body = (Path(__file__).parents[1]/"fixtures/phase28i_stair_access_snapshot_20261024.zip").read_bytes()
    assert sha256(body).hexdigest() == "f7fc7cb39fad28fbbbbb8154131738b0b7a6582fd4ebb672ca19d060f59faf81"
    with ZipFile(io.BytesIO(body)) as archive:
        result = json.loads(archive.read("snapshot.json"))
    assert result["scope"] == "ACTUAL_API_STAIR_ACCESS_FROZEN_SNAPSHOT_NOT_NATIVE"
    return result["snapshot"]


def load(payload):
    return load_architecture_geometry_snapshot({"architecture_geometry": payload},
        project_id=uuid.UUID(payload["project_id"]), spec_id=uuid.UUID(payload["spec_id"]),
        design_run_id=uuid.UUID(payload["design_run_id"]))


def test_actual_stair_access_snapshot_restores_exact_real_destinations():
    payload = snapshot()
    before = deepcopy(payload)
    restored = load(payload)
    observed = [row for row in restored.openings if (row.properties or {}).get("stair_access")]
    assert len(observed) == 2
    expected = {row["id"]: row for row in payload["openings"] if (row.get("properties") or {}).get("stair_access")}
    for row in observed:
        original = expected[str(row.id)]
        assert row.opening_type == "opening" and row.connects_to_room_id is None
        assert float(row.height_m) == original["height_m"] == 2.8
        assert row.properties == original["properties"]
    assert payload == before


@pytest.mark.parametrize("field,value", [("stair_shaft_id", "00000000-0000-0000-0000-000000000001"),
    ("landing_id", "LANDING-TURN"), ("served_floor_id", "00000000-0000-0000-0000-000000000001"),
    ("stair_geometry_sha256", "0"*64), ("profile_id", "unverified-profile")])
def test_frozen_access_rejects_mismatched_destination_source(field, value):
    payload = snapshot()
    opening = next(row for row in payload["openings"] if (row.get("properties") or {}).get("stair_access"))
    opening["properties"]["stair_access"][field] = value
    with pytest.raises(ValueError, match="STAIR_ACCESS_SOURCE"):
        load(payload)


@pytest.mark.parametrize("field,value", [("width_m", .9), ("height_m", 2.7), ("sill_height_m", .1)])
def test_frozen_access_rejects_aperture_dimensions_inconsistent_with_recipe(field, value):
    payload = snapshot()
    opening = next(row for row in payload["openings"] if (row.get("properties") or {}).get("stair_access"))
    opening[field] = value
    with pytest.raises(ValueError, match="STAIR_ACCESS_SOURCE"):
        load(payload)
