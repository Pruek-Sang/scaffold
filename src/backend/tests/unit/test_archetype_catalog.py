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
from app.services.reference_proportions import review_pilot_projection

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


def _hip_proposal() -> dict:
    # study2/facade-1217/2-present.png measured in the 1280 x 720 overlay.
    return {
        "hand": "left", "size_px": [1280, 720], "image_size_px": [2560, 1440],
        "image_sha256": "079e13641e3d4453f343d3d627424e154653cd907c87389f256c7db48abd74cf",
        "x_px": {
            "garage_outer": 253, "opposite": 1034, "upper_corner": 242,
            "eave_near": 189, "break_near": 581, "break_far": 762, "eave_far": 1109,
        },
        "y_px": {},
    }


def test_hip_eave_on_wrong_side_cannot_be_averaged_away() -> None:
    result = review_pilot_projection("SC-2F-HIP", _hip_proposal())
    assert result["status"] == "FAIL"
    assert result["wrong_side"] == ["eave_inset", "upper_corner_inset"]
    inset = result["measurements"]["eave_inset"]
    assert inset["reference"] == pytest.approx(94 / 884)
    assert inset["observed"] == pytest.approx(-64 / 781)
    assert round(inset["delta_percentage_points"], 1) == -18.8
    assert result["measurements"]["near_wing"]["observed"] == pytest.approx(392 / 920)

    # Synthetic reflected coordinates verify orientation only.
    right = _hip_proposal()
    right.update(hand="right", image_sha256="a" * 64)
    right["x_px"] = {key: 1279 - x for key, x in right["x_px"].items()}
    reflected = review_pilot_projection("SC-2F-HIP", right)
    assert reflected["measurements"] == result["measurements"]
    assert reflected["wrong_side"] == result["wrong_side"]
    right["x_px"].update(eave_near=940, upper_corner=900)
    screen = review_pilot_projection("SC-2F-HIP", right)
    assert screen["wrong_side"] == []
    assert screen["status"] == "NEEDS_EVIDENCE"


def test_muji_apparent_eave_rise_is_an_image_ratio_only() -> None:
    result = review_pilot_projection("SC-1F-MUJI", {
        "hand": "left", "size_px": [1280, 720], "image_size_px": [2560, 1440],
        "image_sha256": "a034373f5b08999a158b336f1b229ce5f8af9bcd46c7c33abdf06bc398992503",
        "x_px": {
            "garage_outer": 141, "opposite": 1080, "garage_inner": 470,
            "porch_post": 702, "eave_near": 443, "eave_far": 1164,
        },
        "y_px": {"eave_near": 264, "eave_far": 293},
    })
    assert result["status"] == "NEEDS_EVIDENCE"
    measures = result["measurements"]
    assert measures["garage_fraction"]["observed"] == pytest.approx(329 / 939)
    assert measures["apparent_eave_rise"]["reference"] == pytest.approx(70 / 815)
    assert measures["apparent_eave_rise"]["observed"] == pytest.approx(29 / 721)


def test_hip_right_garage_from_independently_marked_proposal() -> None:
    # study2/facade-1217/3-present.png, full image, front eave corners.
    result = review_pilot_projection("SC-2F-HIP", {
        "hand": "right", "size_px": [2560, 1440], "image_size_px": [2560, 1440],
        "image_sha256": "5d77dc4bc2bf5c2e3f5328a51d97b7d3e2d4e4aa7172266891feedf5019b6a8d",
        "x_px": {
            "garage_outer": 2054, "opposite": 490, "upper_corner": 2076,
            "eave_near": 2184, "break_near": 1368, "break_far": 995, "eave_far": 338,
        },
        "y_px": {},
    })
    assert result["status"] == "FAIL"
    assert result["wrong_side"] == ["eave_inset", "upper_corner_inset"]
    assert result["measurements"]["eave_inset"]["observed"] == pytest.approx(-130 / 1564)
    assert result["measurements"]["upper_corner_inset"]["observed"] == pytest.approx(-22 / 1564)


def test_muji_right_garage_from_independently_marked_proposal() -> None:
    # study2/facade-1217/1-present.png, full image. Image Y increases downwards.
    result = review_pilot_projection("SC-1F-MUJI", {
        "hand": "right", "size_px": [2560, 1440], "image_size_px": [2560, 1440],
        "image_sha256": "3d206027a30a7ac50849acb6d9bb5d33d203766aa166915690d4132328c61b77",
        "x_px": {
            "garage_outer": 2277, "opposite": 397, "garage_inner": 1620,
            "porch_post": 1154, "eave_near": 1677, "eave_far": 235,
        },
        "y_px": {"eave_near": 528, "eave_far": 582},
    })
    assert result["status"] == "NEEDS_EVIDENCE"
    assert result["measurements"]["garage_fraction"]["observed"] == pytest.approx(657 / 1880)
    assert result["measurements"]["apparent_eave_rise"]["observed"] == pytest.approx(54 / 1442)


@pytest.mark.parametrize("bad", ["hidden", "missing", "hand", "scale", "digest", "same", "outside"])
def test_invalid_landmarks_cannot_be_used_as_camera_evidence(bad: str) -> None:
    proposal = _hip_proposal()
    if bad == "hidden":
        proposal["x_px"]["eave_near"] = None
    elif bad == "missing":
        del proposal["x_px"]["upper_corner"]
    elif bad == "hand":
        proposal["hand"] = "right"
    elif bad == "scale":
        proposal["size_px"] = [1280, 960]
    elif bad == "digest":
        proposal["image_sha256"] = "unknown"
    elif bad == "same":
        proposal["image_sha256"] = load_reference_catalog()["SC-2F-HIP"]["image_sha256"]
    else:
        proposal["x_px"]["upper_corner"] = 1280
    with pytest.raises(ValueError):
        review_pilot_projection("SC-2F-HIP", proposal)
