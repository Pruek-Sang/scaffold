"""Compare independently marked facade images. No dimensions or camera fit are inferred."""
from __future__ import annotations

import json
import math
import re
from typing import Any

from app.services.archetype_catalog import REGISTRY, load_reference_catalog

LANDMARKS = REGISTRY.with_name("pilot_landmarks_v1.json")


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
