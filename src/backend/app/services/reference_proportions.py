"""Compare independently marked facade images. No dimensions or camera fit are inferred."""
from __future__ import annotations

import hashlib
import io
import json
import math
from pathlib import Path
import re
from typing import Any

import numpy as np
from PIL import Image

from app.services.archetype_catalog import REGISTRY, load_reference_catalog

LANDMARKS = REGISTRY.with_name("pilot_landmarks_v1.json")
LANDMARKS_V2 = REGISTRY.with_name("pilot_landmarks_v2.json")
REPO_ROOT = Path(__file__).resolve().parents[4]


def _measure(observation: dict[str, Any], rules: dict[str, list[str]]) -> dict[str, float]:
    width, height = observation["size_px"]
    if not all(type(n) is int and n > 0 for n in (width, height)):
        raise ValueError("Invalid observation image size")
    hand = observation["hand"]
    if hand not in ("left", "right"):
        raise ValueError("Missing garage hand")
    xs, ys = observation["x_px"], observation["y_px"]
    for coordinates, bound in ((xs, width), (ys, height)):
        if not isinstance(coordinates, dict) or any(
            type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v < bound
            for v in coordinates.values()
        ):
            raise ValueError("Landmark must be a visible point inside the image")

    # Always measure from the garage side. Pixel y is positive down on either hand.
    direction = 1 if hand == "left" else -1
    result: dict[str, float] = {}
    for name, (axis, start, end, near, far) in rules.items():
        span = direction * (xs[far] - xs[near])
        if span <= 0 or axis not in ("x", "y"):
            raise ValueError(f"Invalid baseline or hand for {name}")
        delta = direction * (xs[end] - xs[start]) if axis == "x" else ys[end] - ys[start]
        result[name] = delta / span
    return result


def review_pilot_projection(
    archetype_id: str, observation: dict[str, Any],
) -> dict[str, Any]:
    """Screen signed image ratios before any geometry or cost acceptance.

    The image digest identifies the marked source. The observation canvas may
    be uniformly resized, with no cropping, relative to that source.
    """
    data = json.loads(LANDMARKS.read_bytes())
    if data["schema"] != "scaffold.pilot_landmarks/1":
        raise ValueError("Unexpected landmark revision")
    ref = data["references"].get(archetype_id)
    if ref is None:
        raise ValueError(f"No reviewed landmarks for {archetype_id}")
    catalog = load_reference_catalog()[archetype_id]
    dimensions = catalog["image_dimensions_px"]
    if (ref["catalog_version"] != catalog["version"]
            or ref["image_sha256"] != catalog["image_sha256"]
            or ref["size_px"] != [dimensions["width"], dimensions["height"]]):
        raise ValueError("Stale reference landmarks")
    digest = observation.get("image_sha256")
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Missing candidate image SHA-256")
    if digest == ref["image_sha256"]:
        raise ValueError("A reference image cannot serve as its own candidate")
    rules = ref["measurements"]
    target = _measure(ref, rules)
    try:
        observed = _measure(observation, rules)
        width, height = observation["size_px"]
        original_w, original_h = observation["image_size_px"]
    except KeyError as exc:
        raise ValueError(f"Missing observed landmark or field: {exc}") from exc
    if (not all(type(n) is int and n > 0 for n in (original_w, original_h))
            or width * original_h != height * original_w):
        raise ValueError("Inconsistent observation and image aspect ratios")
    wrong_side = [
        k for k in ref["required_side"] if target[k] * observed[k] <= 0
    ]
    return {
        "archetype_id": archetype_id, "hand": observation["hand"],
        "landmark_schema": data["schema"], "catalog_version": ref["catalog_version"],
        "reference_sha256": ref["image_sha256"], "candidate_sha256": digest,
        "status": "FAIL" if wrong_side else "NEEDS_EVIDENCE",
        "wrong_side": wrong_side,
        "measurements": {
            k: {"reference": target[k], "observed": observed[k],
                "delta_percentage_points": (observed[k] - target[k]) * 100}
            for k in rules
        },
        "pending": ["independent_camera_calibration", "repeatability_limits",
                    "plan_elevation_section_and_run_alignment"],
    }


def _verify_repo_asset(repo_rel_path: str, expected_sha256: str, expected_size_px: list[int]) -> Path:
    if repo_rel_path.startswith("scratch/") or ".." in Path(repo_rel_path).parts:
        raise ValueError("Reference asset must live under reviewed repository assets, not scratch/")
    path = REPO_ROOT / repo_rel_path
    if not path.is_file():
        raise ValueError(f"Missing reviewed reference asset: {repo_rel_path}")
    actual_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual_sha != expected_sha256:
        raise ValueError(f"Reference asset digest mismatch for {repo_rel_path}")
    with Image.open(path) as img:
        if [img.width, img.height] != expected_size_px:
            raise ValueError(f"Reference asset dimensions mismatch for {repo_rel_path}")
    return path


def load_reference_landmarks_v2(path: Path = LANDMARKS_V2) -> dict[str, Any]:
    """Load and integrity-check versioned v2 reference landmarks without scratch dependencies."""
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or data.get("schema") != "scaffold.pilot_landmarks/2":
        raise ValueError("Unexpected v2 landmark schema")
    refs = data.get("references")
    if not isinstance(refs, dict) or not refs:
        raise ValueError("Empty v2 landmark registry")
    for archetype_id, ref in refs.items():
        _verify_repo_asset(ref["repo_image_path"], ref["image_sha256"], ref["size_px"])
        sheet = ref.get("overview_sheet")
        if sheet is not None:
            _verify_repo_asset(sheet["repo_image_path"], sheet["image_sha256"], sheet["size_px"])
        cam = ref.get("camera_metadata") or {}
        anchors = set(cam.get("calibration_anchors") or ())
        verify = set(cam.get("verification_points") or ())
        if not anchors or not verify or anchors & verify:
            raise ValueError(f"Calibration anchors and verification points must be disjoint for {archetype_id}")
    return data


def propose_silhouette_bounds(image_bytes: bytes, *, background_delta: float = 12.0) -> dict[str, Any]:
    """Propose outer building silhouette & ridge peak pixels from a clean solid/clay render.

    Pure PIL/NumPy pre-marking proposal only — never replaces reviewed architectural landmarks.
    """
    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w, _ = rgb.shape
    if h < 16 or w < 16:
        raise ValueError("Image too small for silhouette proposal")
    # Estimate clean sky/canvas background from left/right column margins per row.
    bg_row = 0.5 * (rgb[:, :4, :].mean(axis=1) + rgb[:, -4:, :].mean(axis=1))
    diff = np.linalg.norm(rgb - bg_row[:, None, :], axis=2)
    mask = diff > background_delta
    ys, xs = np.nonzero(mask)
    if xs.size == 0:
        raise ValueError("No foreground building silhouette detected")
    min_x, max_x = int(xs.min()), int(xs.max())
    min_y, max_y = int(ys.min()), int(ys.max())
    top_xs = xs[ys == min_y]
    peak_x = int(round(float(top_xs.mean())))
    return {
        "status": "PRELIMINARY_PROPOSAL_ONLY",
        "size_px": [w, h],
        "bbox_px": {"min_x": min_x, "max_x": max_x, "min_y": min_y, "max_y": max_y},
        "ridge_peak_px": [peak_x, min_y],
        "foreground_fraction": round(float(xs.size) / float(w * h), 6),
    }


def review_pilot_projection_v2(
    archetype_id: str,
    observation: dict[str, Any],
    *,
    landmarks_path: Path = LANDMARKS_V2,
) -> dict[str, Any]:
    """Screen signed image ratios and feature order against versioned v2 reference assets."""
    data = load_reference_landmarks_v2(landmarks_path)
    ref = data["references"].get(archetype_id)
    if ref is None:
        raise ValueError(f"No reviewed v2 landmarks for {archetype_id}")
    digest = observation.get("image_sha256")
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Missing candidate image SHA-256")
    if digest == ref["image_sha256"]:
        raise ValueError("A reference image cannot serve as its own candidate")
    rules: dict[str, list[str]] = ref["measurements"]
    target = _measure(ref, rules)
    try:
        observed = _measure(observation, rules)
        width, height = observation["size_px"]
        original_w, original_h = observation["image_size_px"]
    except KeyError as exc:
        raise ValueError(f"Missing observed landmark or field: {exc}") from exc
    if (not all(type(n) is int and n > 0 for n in (original_w, original_h))
            or width * original_h != height * original_w):
        raise ValueError("Inconsistent observation and image aspect ratios")
    wrong_side = [k for k in ref["required_side"] if target[k] * observed[k] <= 0]
    tolerances: dict[str, float] = ref.get("tolerances_pp") or {}
    measurements: dict[str, dict[str, Any]] = {}
    out_of_tolerance: list[str] = []
    for k in rules:
        delta_pp = (observed[k] - target[k]) * 100.0
        entry: dict[str, Any] = {
            "reference": target[k],
            "observed": observed[k],
            "delta_percentage_points": delta_pp,
        }
        if k in tolerances:
            within = abs(delta_pp) <= tolerances[k]
            entry["tolerance_pp"] = tolerances[k]
            entry["within_tolerance"] = within
            if not within:
                out_of_tolerance.append(k)
        measurements[k] = entry
    status = "FAIL" if (wrong_side or out_of_tolerance) else "PROPORTIONS_WITHIN_V2_LIMITS"
    sheet = ref.get("overview_sheet")
    return {
        "archetype_id": archetype_id,
        "hand": observation["hand"],
        "landmark_schema": data["schema"],
        "reference_version": ref["reference_version"],
        "catalog_version": ref["catalog_version"],
        "reference_sha256": ref["image_sha256"],
        "candidate_sha256": digest,
        "status": status,
        "wrong_side": wrong_side,
        "out_of_tolerance": out_of_tolerance,
        "calibration_anchors": list(ref["camera_metadata"]["calibration_anchors"]),
        "verification_points": list(ref["camera_metadata"]["verification_points"]),
        "overview_views": list(sheet["visible_views"]) if isinstance(sheet, dict) else [],
        "inferred_from_plan_views": list(sheet["inferred_from_plan_views"]) if isinstance(sheet, dict) else [],
        "measurements": measurements,
        "pending": ["plan_elevation_section_and_run_alignment"],
    }
