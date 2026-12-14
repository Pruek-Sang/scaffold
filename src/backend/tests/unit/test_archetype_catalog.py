import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image

from app.services.archetype_catalog import (
    REGISTRY,
    ReferenceDefaults,
    load_reference_catalog,
    pilot_interior_review,
)

SRC = Path(__file__).resolve().parents[3]


def test_public_references_and_images_match_backend() -> None:
    public = SRC / "frontend/public"
    manifest = public / "archetypes/v1/manifest.json"
    assert json.loads(manifest.read_bytes()) == json.loads(REGISTRY.read_bytes())
    rows = load_reference_catalog()
    assert len(rows) == 12 and "SC-2F-COMPACT" not in rows
    for key, row in rows.items():
        url = f"/archetypes/v1/{key}.jpg"
        assert row["image_public_url"] == url
        assert row["repo_image_path"] == f"src/frontend/public{url}"
        path = public / url.lstrip("/")
        assert path.stat().st_size == row["image_size_bytes"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["image_sha256"]
        with Image.open(path) as image:
            image.load()
            assert image.format == "JPEG"
            assert row["image_dimensions_px"] == {
                "width": image.width,
                "height": image.height,
            }


def test_bounds_do_not_become_measured_area() -> None:
    rows = load_reference_catalog()
    assert rows["SC-1F-MUJI"]["area_review"] == {
        "gross_ceiling_m2": 110.25,
        "nonparking_ceiling_m2": 93.75,
        "status": "EXCEEDS_NONPARKING_ENVELOPE",
    }
    assert rows["SC-1F-HIP"]["area_review"]["status"] == "EXCEEDS_GROSS_ENVELOPE"
    assert rows["SC-2F-HIP"]["area_review"]["status"] == "NEEDS_PLAN"
    for suffix, profile in (
        ("LOFT", "loft"),
        ("DBLVOL", "double_height"),
        ("SPLIT", "split_wings"),
    ):
        row = rows[f"SC-2F-{suffix}"]
        assert row["inferred_engineering_defaults"]["floor_profile"] == profile
        assert row["storeys"] == 2
    split = rows["SC-2F-SPLIT"]
    assert split["observed_visual_traits"]["carport_visible_bays"] is None
    assert split["inferred_engineering_defaults"]["parking_count"] == 2


def test_pilot_targets_exclude_the_ground_bay_once_and_only_hip_has_an_open_terrace() -> None:
    rows = load_reference_catalog()
    reviews = {key: pilot_interior_review(row) for key, row in rows.items()}
    assert {key for key, check in reviews.items() if check} == {"SC-1F-MUJI", "SC-2F-HIP"}
    for key, target, bay, terrace, ceiling, gap in (
        ("SC-1F-MUJI", 105, 16.5, 0, 93.75, 11.25),
        ("SC-2F-HIP", 192, 30.25, 30.25, 170.5, 21.5),
    ):
        check = reviews[key]
        assert check and check["requires_plan_measurement"]
        assert check["catalog_target_m2"] == target
        assert (check["carport_m2"], check["assumed_open_terrace_m2"]) == (bay, terrace)
        assert (check["interior_ceiling_m2"], check["minimum_shortfall_m2"]) == (ceiling, gap)
        assert ceiling + bay + terrace == rows[key]["area_review"]["gross_ceiling_m2"]
        assert pilot_interior_review({**rows[key], "version": "2.0.0"}) is None
    assert rows == load_reference_catalog()


def test_reject_double_parking_in_single_bay() -> None:
    raw = load_reference_catalog()["SC-1F-MUJI"]["inferred_engineering_defaults"]
    with pytest.raises(ValueError, match="parking program"):
        ReferenceDefaults.model_validate({**raw, "parking_count": 2})


@pytest.mark.parametrize("field", ["duplicate", "lot", "area", "profile"])
def test_stale_or_ambiguous_catalog_is_rejected(tmp_path: Path, field: str) -> None:
    data = json.loads(REGISTRY.read_bytes())
    row = data["archetypes"][0]
    if field == "duplicate":
        data["archetypes"].append(row)
    elif field == "lot":
        row["inferred_engineering_defaults"]["min_lot_m"]["area_sqw"] = 0
    elif field == "profile":
        row["storeys"] = 3
    else:
        row["area_review"]["status"] = "APPROVED"
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        load_reference_catalog(path)
