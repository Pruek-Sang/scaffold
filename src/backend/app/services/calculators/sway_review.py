"""Verdict on the sway of a frozen lateral analysis, wind and seismic apart (REF22).

A check without a result is unknown and never passes. Only frozen values are read, so a Run made before this module
gets the same verdict as a new one. The limits are those the analysis already used. No limit is added here.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

WIND_DRIFT_REVIEW = 400  # The bare frame needs an engineer beyond h/400. It is a review criterion, not a code limit.
SEISMIC_EXEMPT = frozenset({"EXEMPT_LOW_RISE_HOUSE", "CATEGORY_A_NOT_REQUIRED"})


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def wind_sway(storey: Mapping[str, Any]) -> bool | None:
    """Whether the wind sway stays within the review criterion, or None without a result."""
    ratio: Any = storey.get("wind_drift_ratio")
    if _number(ratio) and ratio >= 0:
        return bool(ratio >= WIND_DRIFT_REVIEW)
    # A frame that does not move has no ratio.
    return True if ratio is None and _number(storey.get("wind_drift_mm")) and storey["wind_drift_mm"] == 0 else None


def seismic_sway(storey: Mapping[str, Any]) -> bool | None:
    """The frozen seismic result, or None without one. A pass that its own numbers contradict is a failure."""
    passed = storey.get("passed")
    pairs: list[tuple[Any, Any]] = [(storey.get("seismic_drift_mm"), storey.get("seismic_drift_limit_mm")),
             (storey.get("stability"), storey.get("stability_limit"))]
    if not isinstance(passed, bool) or not all(_number(value) for pair in pairs for value in pair):
        return None
    return passed and all(value <= limit for value, limit in pairs)


def seismic_exempt(record: Mapping[str, Any]) -> bool:
    return str((record.get("seismic") or {}).get("status")) in SEISMIC_EXEMPT


def lateral_verdict(record: Mapping[str, Any]) -> dict[str, Any]:
    """What failed, what exceeds a review criterion and what has no result. ``passed`` is None while a check is open."""
    storeys = record.get("storeys") or []
    failed = [str(name) for name in record.get("failed") or ()]
    review: list[str] = []
    open_wind: list[str] = []
    open_seismic: list[str] = []
    for row in storeys:
        place = f"ชั้น {row['storey']} แกน {row['axis']}"
        wind, seismic = wind_sway(row), seismic_sway(row)
        if wind is False:
            review.append(f"การเซจากลม{place} h/{row['wind_drift_ratio']} เกินเกณฑ์ h/{WIND_DRIFT_REVIEW}")
        elif wind is None:
            open_wind.append(place)
        if seismic is False and f"การเซ{place}" not in failed:
            failed.append(f"การเซ{place}")
        elif seismic is None and not seismic_exempt(record):
            open_seismic.append(place)
    unchecked = [] if storeys else ["การเซจากลมและแผ่นดินไหวทุกชั้น"]
    for name, places in (("การเซจากลม", open_wind), ("การเซจากแผ่นดินไหว", open_seismic)):
        if places:
            unchecked.append(name + ("ทุกชั้น" if len(places) == len(storeys) else " " + ", ".join(places)))
    if "failed" not in record:
        unchecked.append("กำลังขององค์อาคาร")
    slide = record.get("sliding")
    if slide is None or slide.get("passed") is None:
        unchecked.append("การไถลของฐานราก")
    return {"passed": False if failed or review else None if unchecked else True,
            "failed": failed, "review": review, "unchecked": unchecked}


def lateral_verdict_text(record: Mapping[str, Any]) -> str:
    """The verdict in one line. It names every open check beside a failure."""
    verdict = lateral_verdict(record)
    parts = [f"{title}: {', '.join(verdict[key])}" for key, title in (
        ("failed", "ไม่ผ่าน ต้องแก้แบบ"), ("review", "เกินเกณฑ์ตรวจทาน รอวิศวกรตัดสิน"), ("unchecked", "ยังไม่ได้ตรวจ")) if verdict[key]]
    return " · ".join(parts) or "ผ่านเบื้องต้น รอวิศวกรรับรอง"


__all__ = ["SEISMIC_EXEMPT", "WIND_DRIFT_REVIEW", "lateral_verdict", "lateral_verdict_text", "seismic_exempt", "seismic_sway", "wind_sway"]
