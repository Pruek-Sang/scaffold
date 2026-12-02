"""Test the scope and provenance of New Run catalog defaults."""

import json
from pathlib import Path
from types import SimpleNamespace

from app.services.calculators.preliminary_wall_catalog import assign_preliminary_brick_types


def test_seeded_wall_defaults_preserve_explicit_types_and_structural_scope():
    repo = Path(__file__).resolve().parents[4]
    catalog = json.loads((repo / "src/database/seeds/geometry_type_catalog_seed_v1.json").read_text(encoding="utf-8"))
    types = [SimpleNamespace(**item, id=item["code"]) for item in catalog["wall_types"]]
    common = {"source": "ai", "status": "preliminary", "is_structural": False}
    walls = [
        {**common, "id": "eligible", "thickness_m": 0.10},
        {**common, "id": "fifteen_cm_infill", "thickness_m": 0.15},
        {**common, "id": "declared", "thickness_m": 0.10, "wall_type_code": "USER_TYPE"},
        {**common, "id": "structural", "thickness_m": 0.15, "is_structural": True},
        {**common, "id": "no_nonstructural_match", "thickness_m": 0.175},
    ]
    report = assign_preliminary_brick_types(walls, types)
    assert [row.get("wall_type_code") for row in walls] == [
        "wall_brick_100", "wall_brick_150_nonbearing", "USER_TYPE", None, None,
    ]
    parameter, infill = report["parameters"]
    assert parameter["catalog_entry_id"] == "wall_brick_100"
    assert parameter["status"] == "PRELIMINARY"
    assert infill["catalog_entry_id"] == "wall_brick_150_nonbearing"
    assert "77-2565" in infill["standard_ref"]
    assert infill["review_status"] == "ENGINEER REVIEW REQUIRED"
    finding, = report["findings"]
    assert finding["wall_id"] == "no_nonstructural_match" and finding["status"] == "NEEDS_EVIDENCE"
