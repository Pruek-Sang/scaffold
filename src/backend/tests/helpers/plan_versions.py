"""Compare the printed floor plans of one house before a room swap, after it and after swapping back."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any
from uuid import UUID

import pymupdf

FIXED = ("opening_chains", "grid_chains", "columns", "entry_parts")


def _printed(content: bytes) -> list[dict[str, Any]]:
    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        pages = []
        for page in pdf:
            text = " ".join(page.get_text().split())
            pages.append({"size": (round(page.rect.width, 1), round(page.rect.height, 1)),
                          "areas": Counter(re.findall(r"\d+\.\d m²", text)),
                          "lengths": Counter(re.findall(r"\d+ mm\b", text)),
                          "scale": re.findall(r"SCALE 1:(\d+)", text)})
        return pages


def _fixed(record: dict[str, Any]) -> dict[str, Any]:
    """The part of a page record a room swap may not touch, without row IDs."""
    kept = {key: record[key] for key in FIXED if key in record}
    chains = {side: chain["points_mm"] for side, chain in kept.pop("opening_chains").items()}
    return {**kept, "columns": sorted(kept["columns"]), "opening_points_mm": chains}


async def check_plan_versions(session: Any, run_ids: list[str]) -> None:
    """Same paper, scale, outline and room areas in all three. The last one repeats every length of the first."""
    from app.services.package_bundles import _load_export_map

    plans = []
    for run_id in run_ids:
        issued = await _load_export_map(session, UUID(run_id), codes={"FLR-PLAN-PDF"})
        plan = issued["FLR-PLAN-PDF"]
        plans.append((_printed(bytes(plan.content)), plan.export_metadata))
    (first, source), *others = plans
    for number, (pages, metadata) in enumerate(others, 2):
        assert metadata["drawing_scales"] == source["drawing_scales"], number
        for index, (page, original) in enumerate(zip(pages, first, strict=True), 1):
            for key in ("size", "scale", "areas"):
                assert page[key] == original[key], (number, index, key, page[key], original[key])
        for record, original in zip(metadata["setting_out"], source["setting_out"], strict=True):
            assert _fixed(record) == _fixed(original), (number, record["floor_number"])
    back, _ = others[-1]
    assert [page["lengths"] for page in back] == [page["lengths"] for page in first]
