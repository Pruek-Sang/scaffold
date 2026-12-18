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
from app.services.reference_proportions import (
    load_reference_landmarks_v2,
    propose_silhouette_bounds,
    review_pilot_projection,
    review_pilot_projection_v2,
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


def test_v2_reference_assets_and_disjoint_landmarks() -> None:
    data = load_reference_landmarks_v2()
    assert data["schema"] == "scaffold.pilot_landmarks/2"
    muji = data["references"]["SC-1F-MUJI"]
    assert muji["reference_version"] == "2.0.0"
    assert muji["image_sha256"] == "78ec2a61a02d2e3d63985139ce655b3f4d8eb7546d07613f62c54ea9a8bf1ed7"
    assert not muji["repo_image_path"].startswith("scratch/")
    sheet = muji["overview_sheet"]
    assert sheet["image_sha256"] == "ff73f1b092d0f0cc1afce00a15083aecec6ad5df1523341a04e215b328ebd2fd"
    assert len(sheet["visible_views"]) == 11
    assert sheet["inferred_from_plan_views"] == ["08_back_right_45", "09_top_roof"]
    cam = muji["camera_metadata"]
    assert set(cam["calibration_anchors"]).isdisjoint(set(cam["verification_points"]))


def test_v2_muji_feature_order_and_wrong_side_failures() -> None:
    # Perspective-consistent left candidate within v2 tolerances
    obs_left = {
        "hand": "left",
        "size_px": [1344, 756],
        "image_size_px": [1344, 756],
        "image_sha256": "1" * 64,
        "x_px": {
            "garage_outer": 330,
            "garage_front_col": 618,
            "garage_inner": 770,
            "glazing_center": 826,
            "entry_door": 904,
            "porch_post": 938,
            "round_window": 1068,
            "opposite": 1120,
            "eave_near": 840,
            "eave_far": 1172,
        },
        "y_px": {"eave_near": 294, "eave_far": 320, "round_window": 408},
    }
    ok_left = review_pilot_projection_v2("SC-1F-MUJI", obs_left)
    assert ok_left["status"] == "PROPORTIONS_WITHIN_V2_LIMITS"
    assert ok_left["wrong_side"] == []
    assert ok_left["out_of_tolerance"] == []
    assert ok_left["inferred_from_plan_views"] == ["08_back_right_45", "09_top_roof"]

    # Mirrored right candidate preserves identical signed ratios
    obs_right = {
        **obs_left,
        "hand": "right",
        "image_sha256": "2" * 64,
        "x_px": {k: 1343 - v for k, v in obs_left["x_px"].items()},
    }
    ok_right = review_pilot_projection_v2("SC-1F-MUJI", obs_right)
    assert ok_right["status"] == "PROPORTIONS_WITHIN_V2_LIMITS"
    assert ok_right["wrong_side"] == []

    # Circular window on wrong side of porch post MUST FAIL even when other ratios look close
    wrong_round = {
        **obs_left,
        "image_sha256": "3" * 64,
        "x_px": {**obs_left["x_px"], "round_window": 890},
    }
    bad_round = review_pilot_projection_v2("SC-1F-MUJI", wrong_round)
    assert bad_round["status"] == "FAIL"
    assert "round_window_beyond_porch_post" in bad_round["wrong_side"]

    # Porch post placed on wrong side of entry door MUST FAIL
    wrong_post = {
        **obs_left,
        "image_sha256": "4" * 64,
        "x_px": {**obs_left["x_px"], "porch_post": 870},
    }
    bad_post = review_pilot_projection_v2("SC-1F-MUJI", wrong_post)
    assert bad_post["status"] == "FAIL"
    assert "porch_post_beyond_door" in bad_post["wrong_side"]

    # HIP eave on wrong side of garage column MUST FAIL in v2 as well
    bad_hip = review_pilot_projection_v2("SC-2F-HIP", _hip_proposal())
    assert bad_hip["status"] == "FAIL"
    assert bad_hip["wrong_side"] == ["eave_inset", "upper_corner_inset"]


def test_silhouette_bounds_proposal_marks_preliminary_only() -> None:
    import io

    from PIL import ImageDraw

    img = Image.new("RGB", (160, 100), (240, 245, 250))
    draw = ImageDraw.Draw(img)
    draw.polygon([(30, 80), (80, 20), (130, 80)], fill=(90, 95, 105))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    res = propose_silhouette_bounds(buf.getvalue())
    assert res["status"] == "PRELIMINARY_PROPOSAL_ONLY"
    assert res["size_px"] == [160, 100]
    assert res["bbox_px"] == {"min_x": 30, "max_x": 130, "min_y": 20, "max_y": 80}
    assert res["ridge_peak_px"] == [80, 20]

    blank = Image.new("RGB", (64, 64), (255, 255, 255))
    blank_buf = io.BytesIO()
    blank.save(blank_buf, format="PNG")
    with pytest.raises(ValueError, match="No foreground"):
        propose_silhouette_bounds(blank_buf.getvalue())


def test_v2_projection_negative_guards_missing_hand_swap_and_self_ref() -> None:
    from app.services.reference_proportions import load_reference_landmarks_v2

    refs = load_reference_landmarks_v2()["references"]
    muji_ref = refs["SC-1F-MUJI"]
    base = {
        "hand": "left",
        "size_px": list(muji_ref["size_px"]),
        "image_size_px": list(muji_ref["size_px"]),
        "image_sha256": "a" * 64,
        "x_px": dict(muji_ref["x_px"]),
        "y_px": dict(muji_ref["y_px"]),
    }
    # 1. Swapping hand on unmirrored coordinates must fail baseline sign check
    with pytest.raises(ValueError, match="Invalid baseline or hand"):
        review_pilot_projection_v2("SC-1F-MUJI", {**base, "hand": "right"})
    # 2. Missing landmark must fail explicitly
    missing_x = {k: v for k, v in base["x_px"].items() if k != "porch_post"}
    with pytest.raises(ValueError, match="Missing observed landmark"):
        review_pilot_projection_v2("SC-1F-MUJI", {**base, "x_px": missing_x})
    # 3. Reusing reference SHA-256 as candidate must be rejected
    with pytest.raises(ValueError, match="cannot serve as its own candidate"):
        review_pilot_projection_v2("SC-1F-MUJI", {**base, "image_sha256": muji_ref["image_sha256"]})
    # 4. Out-of-bounds / hidden landmark must be rejected
    with pytest.raises(ValueError, match="visible point"):
        review_pilot_projection_v2("SC-1F-MUJI", {**base, "x_px": {**base["x_px"], "round_window": -5}})
    # 5. HIP eave on wrong side must FAIL even if far_wing passes
    hip_ref = refs["SC-2F-HIP"]
    hip_bad = {
        "hand": "left",
        "size_px": list(hip_ref["size_px"]),
        "image_size_px": list(hip_ref["size_px"]),
        "image_sha256": "b" * 64,
        "x_px": {**hip_ref["x_px"], "eave_near": 150, "upper_corner": 210},
        "y_px": {},
    }
    res_hip = review_pilot_projection_v2("SC-2F-HIP", hip_bad)
    assert res_hip["status"] == "FAIL"
    assert res_hip["wrong_side"] == ["eave_inset", "upper_corner_inset"]
    assert res_hip["measurements"]["far_wing"]["within_tolerance"] is True


def test_v2_catalog_preserves_v1_houses_and_verifies_kaze_9_views(tmp_path: Path) -> None:
    from copy import deepcopy

    from fastapi import HTTPException

    from app.schemas.brief import HouseReference
    from app.services.archetype_catalog import (
        REGISTRY_V2,
        find_reference_entry,
        load_reference_catalog_v2,
        supports_bounded_relayout,
        supports_pilot_layout,
        views_manifest_digest,
    )
    from app.services.bounded_relayout import validate_house_model_proposal
    from app.services.brief_configuration import resolve_reference

    public = SRC / "frontend/public"
    v2_manifest = public / "archetypes/v2/manifest.json"
    v2_raw = json.loads(REGISTRY_V2.read_bytes())
    assert json.loads(v2_manifest.read_bytes()) == v2_raw
    assert v2_raw["catalog_version"] == "2.0.0"
    assert v2_raw["expected_archetype_count"] == 13

    v1_rows = load_reference_catalog()
    v2_rows = load_reference_catalog_v2()
    assert len(v2_rows) == 13 and "SC-2F-COMPACT" not in v2_rows

    # All 12 legacy v1 houses remain byte-equivalent on v1 fields with version 1.0.1
    for key, v1_row in v1_rows.items():
        v2_row = v2_rows[key]
        assert {k: v for k, v in v2_row.items() if k != "capabilities"} == v1_row
        assert supports_pilot_layout(key, "1.0.1") is (key in {"SC-1F-MUJI", "SC-2F-HIP"})
        assert supports_bounded_relayout(key, "1.0.1") is (key in {"SC-1F-MUJI", "SC-2F-HIP"})
        assert supports_pilot_layout(key, "2.0.0") is False

    # SC-2F-KAZE registers cleanly with 9 verified PNG views & declared non-pilot capabilities
    kaze = v2_rows["SC-2F-KAZE"]
    assert kaze["version"] == "2.0.0"
    assert kaze["assumptions_status"] == "ASSUMED"
    assert kaze["default_view_id"] == "07"
    assert kaze["view_grid_order"] == [[1, 2, 3], [6, 5, 4], [7, 8, 9]]
    assert len(kaze["views"]) == 9
    assert supports_pilot_layout("SC-2F-KAZE", "2.0.0") is False
    assert supports_bounded_relayout("SC-2F-KAZE", "2.0.0") is False
    assert pilot_interior_review(kaze) is None
    assert find_reference_entry("SC-2F-KAZE", "1.0.1") is None
    assert find_reference_entry("SC-2F-KAZE", "2.0.0") == kaze

    pack_hash = views_manifest_digest(kaze)
    assert isinstance(pack_hash, str) and len(pack_hash) == 64

    seen_view_hashes: set[str] = set()
    for view in kaze["views"]:
        path = public / view["image_public_url"].lstrip("/")
        assert view["repo_image_path"] == f"src/frontend/public{view['image_public_url']}"
        assert path.stat().st_size == view["image_size_bytes"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == view["image_sha256"]
        with Image.open(path) as img:
            img.load()
            assert img.format == "PNG"
            assert view["image_dimensions_px"] == {"width": img.width, "height": img.height}
        resolved = resolve_reference(
            HouseReference(
                archetype_id="SC-2F-KAZE",
                catalog_version="2.0.0",
                selected_view_id=view["view_id"],
            )
        )
        assert resolved["archetype_id"] == "SC-2F-KAZE"
        assert resolved["catalog_version"] == "2.0.0"
        assert resolved["image_sha256"] == kaze["image_sha256"]
        assert resolved["views_manifest_sha256"] == pack_hash
        assert resolved["selected_view_id"] == view["view_id"]
        assert resolved["selected_view_sha256"] == view["image_sha256"]
        assert resolved["selected_view_source"] == "user_view_selection"
        assert "interior_review" not in resolved
        seen_view_hashes.add(view["image_sha256"])
    assert len(seen_view_hashes) == 9

    # Omitting selected_view_id resolves to the same house with catalog default view 07
    default_resolved = resolve_reference(HouseReference(archetype_id="SC-2F-KAZE", catalog_version="2.0.0"))
    assert default_resolved["archetype_id"] == "SC-2F-KAZE"
    assert default_resolved["selected_view_id"] == "07"
    assert default_resolved["selected_view_source"] == "catalog_default"

    # Negative guards: invalid view IDs, view ID on single-view v1 house, wrong version
    for bad_ref in (
        HouseReference(archetype_id="SC-2F-KAZE", catalog_version="2.0.0", selected_view_id="00"),
        HouseReference(archetype_id="SC-2F-KAZE", catalog_version="2.0.0", selected_view_id="10"),
        HouseReference(archetype_id="SC-2F-KAZE", catalog_version="1.0.1", selected_view_id="09"),
        HouseReference(archetype_id="SC-1F-MUJI", catalog_version="1.0.1", selected_view_id="09"),
        HouseReference(archetype_id="SC-1F-MUJI", catalog_version="2.0.0"),
    ):
        with pytest.raises(HTTPException) as exc_info:
            resolve_reference(bad_ref)
        assert exc_info.value.status_code == 422

    # Corrupted v2 manifest guards (count mismatch, bad view hash, duplicate view, bad grid)
    for fault in ("count", "bad_sha", "dup_view", "bad_grid", "cover_mismatch"):
        mutated = deepcopy(v2_raw)
        kaze_mut = next(r for r in mutated["archetypes"] if r["archetype_id"] == "SC-2F-KAZE")
        if fault == "count":
            mutated["expected_archetype_count"] = 12
        elif fault == "bad_sha":
            kaze_mut["views"][0]["image_sha256"] = "not-a-sha256"
        elif fault == "dup_view":
            kaze_mut["views"][1]["view_id"] = kaze_mut["views"][0]["view_id"]
        elif fault == "bad_grid":
            kaze_mut["view_grid_order"] = [[1, 2, 3], [6, 5, 4], [7, 8, 8]]
        else:
            kaze_mut["image_sha256"] = "0" * 64
        bad_path = tmp_path / f"bad_v2_{fault}.json"
        bad_path.write_text(json.dumps(mutated), encoding="utf-8")
        with pytest.raises(ValueError):
            load_reference_catalog_v2(bad_path)

    # HouseModelProposal accepts folded_parapet without forcing gable
    folded = validate_house_model_proposal(
        {
            "schema": "scaffold.house_model_proposal/1",
            "units": "m",
            "coordinate_system": "WCS_Z_UP",
            "archetype_hint": "SC-2F-KAZE",
            "storeys": 2,
            "envelope_width_m": 14.0,
            "envelope_depth_m": 13.0,
            "roof_family": "folded_parapet",
            "source_images": ["/archetypes/v2/SC-2F-KAZE/06-roof.png"],
        }
    )
    assert folded["status"] == "INCOMPLETE_DRAFT"
    assert folded["engineering_approved"] is False
