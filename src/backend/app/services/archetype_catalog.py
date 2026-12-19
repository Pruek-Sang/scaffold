"""Preliminary house references. No geometry or billable quantities are inferred here."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, PositiveInt, model_validator

REGISTRY = Path(__file__).resolve().parents[1] / "assets/archetypes/catalog_v1.json"
REGISTRY_V2 = Path(__file__).resolve().parents[1] / "assets/archetypes/catalog_v2.json"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_VIEW_ID_RE = re.compile(r"^\d{2}$")


class Rectangle(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, strict=True)
    width: PositiveFloat
    depth: PositiveFloat

    @property
    def area(self) -> float:
        return self.width * self.depth

    def contains(self, other: "Rectangle") -> bool:
        return self.width >= other.width and self.depth >= other.depth


class ReferenceDefaults(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, strict=True, extra="allow")
    source_status: Literal["preliminary_archetype_default"]
    min_lot_m: Rectangle
    footprint_including_carport_m: Rectangle
    carport_clear_m: Rectangle
    target_usable_area_m2: PositiveFloat
    parking_count: Literal[1, 2]
    floor_profile: Literal[
        "single", "courtyard", "loft", "split_wings", "double_height", "two_storey"
    ]

    @model_validator(mode="after")
    def check_envelopes(self) -> "ReferenceDefaults":
        box = self.footprint_including_carport_m
        if not self.min_lot_m.contains(box) or not box.contains(self.carport_clear_m):
            raise ValueError("lot, footprint and carport dimensions are inconsistent")
        if self.carport_clear_m.width < (3 if self.parking_count == 1 else 5.5) or (
            self.carport_clear_m.depth < 5.5
        ):
            raise ValueError("parking program exceeds the catalog clear bay")
        return self

    @property
    def levels(self) -> int:
        return 1 if self.floor_profile in ("single", "courtyard") else 2

    def screen_area(self) -> dict[str, float | str]:
        # Deliberately generous ceiling. The actual floor polygons (including
        # loft edges, courtyard, stairs, voids and terraces) must come from 2D.
        gross = self.footprint_including_carport_m.area * self.levels
        upper_bound = gross - self.carport_clear_m.area
        if self.target_usable_area_m2 > gross:
            status = "EXCEEDS_GROSS_ENVELOPE"
        elif self.target_usable_area_m2 > upper_bound:
            status = "EXCEEDS_NONPARKING_ENVELOPE"
        else:
            status = "NEEDS_PLAN"
        return {
            "gross_ceiling_m2": round(gross, 4),
            "nonparking_ceiling_m2": round(upper_bound, 4),
            "status": status,
        }


class ArchetypeCapabilities(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    pilot_layout_supported: bool
    bounded_relayout_supported: bool
    interior_review_supported: bool
    assumed_open_terrace_matches_carport: bool
    multi_view_pack: bool
    roof_geometry_mode: str = Field(min_length=1)


class ImageDimensionsPx(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    width: PositiveInt
    height: PositiveInt


class ArchetypeView(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    view_id: str
    order_number: PositiveInt
    label_th: str = Field(min_length=1)
    role: Literal["exterior", "roof", "floor_1", "floor_2"]
    image_public_url: str = Field(min_length=1)
    repo_image_path: str = Field(min_length=1)
    image_sha256: str
    image_size_bytes: PositiveInt
    image_dimensions_px: ImageDimensionsPx

    @model_validator(mode="after")
    def check_view_integrity(self) -> "ArchetypeView":
        if not _VIEW_ID_RE.fullmatch(self.view_id):
            raise ValueError(f"invalid view_id {self.view_id!r}")
        if self.view_id != f"{self.order_number:02d}":
            raise ValueError(f"view_id {self.view_id!r} disagrees with order_number {self.order_number}")
        if not _SHA256_RE.fullmatch(self.image_sha256):
            raise ValueError(f"invalid view SHA-256 for view {self.view_id}")
        if ".." in self.image_public_url or not self.image_public_url.startswith("/archetypes/"):
            raise ValueError(f"invalid public URL for view {self.view_id}")
        if self.repo_image_path != f"src/frontend/public{self.image_public_url}":
            raise ValueError(f"mismatched repo path for view {self.view_id}")
        return self


def _validate_archetype_row(
    row: dict[str, Any],
    *,
    allowed_versions: set[str],
    index: dict[str, dict[str, Any]],
    pending: set[str],
) -> tuple[str, ReferenceDefaults]:
    key = row["archetype_id"]
    if (
        not isinstance(key, str)
        or row["version"] not in allowed_versions
        or key in index
        or key in pending
        or row["visual_reference_status"] != "CONCEPT_REFERENCE_ONLY"
    ):
        raise ValueError(f"invalid or duplicate reference {key}")
    raw = row["inferred_engineering_defaults"]
    defaults = ReferenceDefaults.model_validate(raw)
    levels = defaults.levels
    if row["storeys"] != levels or not key.startswith(f"SC-{levels}F-"):
        raise ValueError(f"inconsistent floor profile {key}")
    if raw["min_lot_m"]["area_sqw"] != round(defaults.min_lot_m.area / 4, 4):
        raise ValueError(f"inconsistent lot area {key}")
    if row["area_review"] != defaults.screen_area():
        raise ValueError(f"stale area review {key}")
    return key, defaults


def _validate_multiview_pack(key: str, row: dict[str, Any], caps: ArchetypeCapabilities) -> None:
    raw_views = row.get("views")
    if not caps.multi_view_pack:
        if raw_views is not None:
            raise ValueError(f"unexpected views on single-image reference {key}")
        return
    if not isinstance(raw_views, list) or not raw_views:
        raise ValueError(f"multi-view reference {key} requires non-empty views")
    seen_ids: set[str] = set()
    seen_orders: set[int] = set()
    by_id: dict[str, dict[str, Any]] = {}
    for raw_view in raw_views:
        view = ArchetypeView.model_validate(raw_view)
        if not view.image_public_url.startswith(f"/archetypes/v2/{key}/"):
            raise ValueError(f"view {view.view_id} URL does not belong to {key}")
        if view.view_id in seen_ids or view.order_number in seen_orders:
            raise ValueError(f"duplicate view {view.view_id} in {key}")
        seen_ids.add(view.view_id)
        seen_orders.add(view.order_number)
        by_id[view.view_id] = raw_view
    default_id = row.get("default_view_id")
    if not isinstance(default_id, str) or default_id not in by_id:
        raise ValueError(f"missing or invalid default_view_id for {key}")
    cover = by_id[default_id]
    for field in ("image_public_url", "repo_image_path", "image_sha256", "image_size_bytes", "image_dimensions_px"):
        if row.get(field) != cover.get(field):
            raise ValueError(f"cover {field} disagrees with default view {default_id} on {key}")
    grid = row.get("view_grid_order")
    if grid is not None:
        if not isinstance(grid, list) or not all(
            isinstance(line, list) and all(type(n) is int for n in line) for line in grid
        ):
            raise ValueError(f"invalid view_grid_order for {key}")
        flattened = [n for line in grid for n in line]
        if len(flattened) != len(seen_orders) or set(flattened) != seen_orders:
            raise ValueError(f"view_grid_order does not match views for {key}")


def load_reference_catalog(path: Path = REGISTRY) -> dict[str, dict[str, Any]]:
    """Index only pictured references. Reject stale derived values before use."""
    data = json.loads(path.read_bytes())
    pending = {slot["archetype_id"] for slot in data["optional_unrendered_slots"]}
    index: dict[str, dict[str, Any]] = {}
    for row in data["archetypes"]:
        key, _ = _validate_archetype_row(
            row,
            allowed_versions={data["catalog_version"]},
            index=index,
            pending=pending,
        )
        index[key] = row
    return index


def load_reference_catalog_v2(path: Path = REGISTRY_V2) -> dict[str, dict[str, Any]]:
    """Index versioned multi-view and legacy references with declared capability validation."""
    data = json.loads(path.read_bytes())
    expected_count = data.get("expected_archetype_count")
    if (
        not isinstance(data.get("catalog_version"), str)
        or not isinstance(expected_count, int)
        or expected_count <= 0
        or not isinstance(data.get("archetypes"), list)
        or len(data["archetypes"]) != expected_count
    ):
        raise ValueError("invalid v2 catalog header or archetype count")
    allowed_versions = {data["catalog_version"]}
    legacy_version = data.get("legacy_v1_catalog_version")
    if isinstance(legacy_version, str) and legacy_version:
        allowed_versions.add(legacy_version)
    pending = {slot["archetype_id"] for slot in data["optional_unrendered_slots"]}
    index: dict[str, dict[str, Any]] = {}
    for row in data["archetypes"]:
        key, _ = _validate_archetype_row(
            row,
            allowed_versions=allowed_versions,
            index=index,
            pending=pending,
        )
        caps = ArchetypeCapabilities.model_validate(row.get("capabilities"))
        _validate_multiview_pack(key, row, caps)
        index[key] = row
    return index


def find_reference_entry(
    archetype_id: str,
    catalog_version: str,
    *,
    path: Path = REGISTRY_V2,
) -> dict[str, Any] | None:
    """Resolve one registered reference by exact (archetype_id, version) pair."""
    row = load_reference_catalog_v2(path).get(archetype_id)
    if row is None or row["version"] != catalog_version:
        return None
    return row


def reference_capabilities(row: dict[str, Any]) -> dict[str, Any] | None:
    """Return declared capabilities for a verified (archetype_id, version) record."""
    registered = find_reference_entry(str(row.get("archetype_id", "")), str(row.get("version", "")))
    if registered is None:
        return None
    raw_caps = row.get("capabilities", registered["capabilities"])
    return ArchetypeCapabilities.model_validate(raw_caps).model_dump()


def supports_pilot_layout(archetype_id: str, catalog_version: str) -> bool:
    """Data-driven capability check for reviewed pilot layout templates."""
    row = find_reference_entry(archetype_id, catalog_version)
    return bool(row and row["capabilities"]["pilot_layout_supported"])


def supports_bounded_relayout(archetype_id: str, catalog_version: str | None = None) -> bool:
    """Data-driven capability check for bounded room re-layout policies."""
    row = load_reference_catalog_v2().get(archetype_id)
    if row is None:
        return False
    if catalog_version is not None and row["version"] != catalog_version:
        return False
    return bool(row["capabilities"]["bounded_relayout_supported"])


def fixed_frame_request(archetype_id: str, catalog_version: str) -> dict[str, Any]:
    """Return the frame that a house needs before two of its rooms can be swapped later."""
    if not supports_bounded_relayout(archetype_id, catalog_version):
        return {}
    row = find_reference_entry(archetype_id, catalog_version)
    assert row is not None
    box = row["inferred_engineering_defaults"]["footprint_including_carport_m"]
    return {
        "frame_study": "fixed-frame-1217-v1",
        "footprint_width_m": box["width"],
        "footprint_depth_m": box["depth"],
    }


def resolve_reference_view(
    row: dict[str, Any],
    selected_view_id: str | None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Validate and resolve a view inside a multi-view reference pack to the same house."""
    views = row.get("views")
    if selected_view_id is not None:
        if not isinstance(views, list) or not views:
            raise ValueError(f"{row['archetype_id']} does not support selected_view_id")
        match = next(
            (v for v in views if isinstance(v, dict) and v.get("view_id") == selected_view_id),
            None,
        )
        if not isinstance(match, dict):
            raise ValueError(f"unknown view_id {selected_view_id!r} for {row['archetype_id']}")
        return match, "user_view_selection"
    if isinstance(views, list) and views:
        default_id = row.get("default_view_id")
        match = next(
            (v for v in views if isinstance(v, dict) and v.get("view_id") == default_id),
            None,
        )
        if not isinstance(match, dict):
            raise ValueError(f"missing default view {default_id!r} for {row['archetype_id']}")
        return match, "catalog_default"
    return None, None


def views_manifest_digest(row: dict[str, Any]) -> str | None:
    """Stable SHA-256 across all verified views of a multi-view house reference."""
    views = row.get("views")
    if not isinstance(views, list) or not views:
        return None
    canonical = [
        {
            "view_id": v["view_id"],
            "order_number": v["order_number"],
            "role": v["role"],
            "image_sha256": v["image_sha256"],
        }
        for v in sorted(views, key=lambda item: item["order_number"])
    ]
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def pilot_interior_review(row: dict[str, Any]) -> dict[str, Any] | None:
    """Screen the catalogue target only. Never substitute this ceiling for a floor polygon."""
    caps = reference_capabilities(row)
    if caps is None or not caps["interior_review_supported"]:
        return None
    key = row["archetype_id"]
    defaults = ReferenceDefaults.model_validate(row["inferred_engineering_defaults"])
    bay = defaults.carport_clear_m.area
    # The ground bay is already excluded. Only archetypes declaring an open terrace
    # over the carport exclude that second bay pending measured 2D boundaries.
    terrace = bay if caps["assumed_open_terrace_matches_carport"] else 0.0
    ceiling = round(float(row["area_review"]["nonparking_ceiling_m2"]) - terrace, 4)
    target = defaults.target_usable_area_m2
    return {
        "archetype_id": key,
        "basis": "CATALOG_INTERIOR_BEFORE_WALLS",
        "catalog_target_m2": target,
        "carport_m2": round(bay, 4),
        "assumed_open_terrace_m2": round(terrace, 4),
        "interior_ceiling_m2": ceiling,
        "minimum_shortfall_m2": round(max(0.0, target - ceiling), 4),
        "requires_plan_measurement": True,
    }
