"""Real immutable roof replay across Python versions, with no engine substitutes."""
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import pytest

from app.services.calculators.roof_geometry import solve_rectangular_roof, validate_roof_edge_trim


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def actual_roof():
    body = (ROOT / "src/backend/tests/fixtures/phase28i_e201_actual_budget_source_20261107.zip").read_bytes()
    assert sha256(body).hexdigest() == "e5d282f573a4357212f26cc9b213741380f223d7fa2134433e581681f9c7a88f"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        provenance = json.loads(archive.read("provenance.json"))
        package = archive.read("before-package.zip")
        assert sha256(package).hexdigest() == provenance["members_sha256"]["before-package.zip"]
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
    plane, = model["composition"]["roof"]["planes"]
    return plane["properties"]["solved_geometry"], plane["properties"]["edge_trim"]


def test_actual_frozen_v1_roof_replay_is_bit_exact_on_this_runtime(actual_roof):
    frozen, _trim = actual_roof
    before = deepcopy(frozen)
    actual = solve_rectangular_roof(roof_type=frozen["roof_family"], **frozen["inputs"])
    assert actual == frozen, "ROOF_V1_RUNTIME_DEPENDENT_FLOAT_SUM_OR_HASH"
    assert frozen == before


def test_actual_frozen_fascia_contract_remains_valid_without_source_changes(actual_roof):
    frozen, trim = actual_roof
    before = deepcopy((frozen, trim))
    assert validate_roof_edge_trim(trim, frozen) is trim
    assert (frozen, trim) == before


@pytest.mark.parametrize("change", ["roof_total", "roof_hash", "trim_drop", "trim_quantity", "trim_face", "trim_binding"])
def test_actual_roof_or_fascia_corruption_is_still_rejected(actual_roof, change):
    roof, trim = deepcopy(actual_roof)
    if change == "roof_total":
        roof["surface_area_m2"] += 1.
    elif change == "roof_hash":
        roof["geometry_sha256"] = "0" * 64
    elif change == "trim_drop":
        trim["fascia_drop_mm"] += 1.
    elif change == "trim_quantity":
        trim["quantities"]["fascia_length_m"] += 1.
    elif change == "trim_face":
        trim["faces"][0]["vertices_mm"][0][2] += 1.
    else:
        trim["roof_geometry_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT"):
        validate_roof_edge_trim(trim, roof)
