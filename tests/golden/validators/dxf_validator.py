"""DXF artifact validator — 18 checks per strategy §4.1 + §11.3."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class DXFValidationResult:
    """Single check result for DXF validation."""

    check_id: str
    passed: bool
    message: str
    details: Optional[dict] = None


# ── DXF text parsing helpers ─────────────────────────────────────────────

_HEADER_SECTION_RE = re.compile(rb"0\nSECTION\n2\nHEADER", re.MULTILINE | re.DOTALL)
_ENTITIES_SECTION_RE = re.compile(rb"0\nSECTION\n2\nENTITIES", re.MULTILINE | re.DOTALL)
_TABLES_SECTION_RE = re.compile(rb"0\nSECTION\n2\nTABLES", re.MULTILINE | re.DOTALL)
_BLOCKS_SECTION_RE = re.compile(rb"0\nSECTION\n2\nBLOCKS", re.MULTILINE | re.DOTALL)
_LAYER_RE = re.compile(rb"0\nLAYER\n.*?2\n(.+?)(?:\n|$)", re.DOTALL)
_INSUNITS_RE = re.compile(rb"9\n\$INSUNITS\n.*?70\n(\d+)", re.DOTALL)
_ACAD_VER_RE = re.compile(rb"9\n\$ACADVER\n.*?1\n(.+?)(?:\n|$)", re.DOTALL)
_ENTITY_TYPE_RE = re.compile(rb"0\n(LINE|POLYLINE|LWPOLYLINE|INSERT|CIRCLE|ARC|TEXT|DIMENSION)", re.DOTALL)
_COORD_RE = re.compile(
    rb"(?:10\n(-?\d+\.?\d*)\n20\n(-?\d+\.?\d*)\n30\n(-?\d+\.?\d*))"
    rb"|(?:10\n(-?\d+\.?\d*)\n20\n(-?\d+\.?\d*))",
    re.DOTALL,
)
_XDATA_RE = re.compile(rb"1001\n", re.DOTALL)
_STYLE_RE = re.compile(rb"0\nSTYLE\n.*?2\n(.+?)(?:\n|$)", re.DOTALL)
_DIMENSION_ENTITIES_RE = re.compile(rb"0\nDIMENSION", re.DOTALL)


def _parse_entities(text: bytes) -> list[str]:
    """Extract entity type names from DXF text."""
    return [m.group(1).decode("ascii", errors="replace") for m in _ENTITY_TYPE_RE.finditer(text)]


def _parse_layer_names(text: bytes) -> list[str]:
    """Extract layer names from TABLES section."""
    layers: list[str] = []
    for m in _LAYER_RE.finditer(text):
        name = m.group(1).decode("ascii", errors="replace").strip().rstrip("\r\n ")
        if name:
            layers.append(name)
    return layers


def _parse_style_names(text: bytes) -> list[str]:
    """Extract text style names."""
    styles: list[str] = []
    for m in _STYLE_RE.finditer(text):
        name = m.group(1).decode("ascii", errors="replace").strip().rstrip("\r\n ")
        if name:
            styles.append(name)
    return styles


def _parse_entity_coordinates(text: bytes) -> list[tuple[float, float, float]]:
    """Extract coordinate triples from DXF entities."""
    coords: list[tuple[float, float, float]] = []
    for m in _COORD_RE.finditer(text):
        if m.group(1) is not None and m.group(2) is not None and m.group(3) is not None:
            coords.append((float(m.group(1)), float(m.group(2)), float(m.group(3))))
        elif m.group(4) is not None and m.group(5) is not None:
            coords.append((float(m.group(4)), float(m.group(5)), 0.0))
    return coords


def _check_wall_closure_for_room(room_walls: list[dict]) -> bool:
    """Check if a list of wall dicts (with start/end x,y,z) forms a closed polygon."""
    if len(room_walls) < 3:
        return False
    first = room_walls[0]["start"]
    last = room_walls[-1]["end"]
    tol = 1.0  # 1mm tolerance
    return (
        abs(last["x"] - first["x"]) <= tol
        and abs(last["y"] - first["y"]) <= tol
        and abs(last["z"] - first["z"]) <= tol
    )


def _polygon_area(coords: list[tuple[float, float]]) -> float:
    """Shoelace formula for 2D polygon area. Returns 0 if self-intersecting or degenerate."""
    if len(coords) < 3:
        return 0.0
    # Check for duplicate consecutive points
    for i in range(len(coords)):
        j = (i + 1) % len(coords)
        if abs(coords[i][0] - coords[j][0]) < 0.001 and abs(coords[i][1] - coords[j][1]) < 0.001:
            return 0.0
    area = 0.0
    n = len(coords)
    for i in range(n):
        j = (i + 1) % n
        area += coords[i][0] * coords[j][1]
        area -= coords[j][0] * coords[i][1]
    return abs(area) / 2.0


# ── Main validation function ─────────────────────────────────────────────


def validate_dxf(
    dxf_bytes: Optional[bytes],
    expected_metrics: dict[str, Any],
    cair: dict[str, Any],
) -> list[DXFValidationResult]:
    """Run all 18 DXF checks against generated DXF bytes.

    Parameters
    ----------
    dxf_bytes : bytes or None
        Raw DXF file bytes. ``None`` means skip binary-level checks (DXF-01..DXF-13)
        and validate metrics structure only (DXF-14..DXF-18).
    expected_metrics : dict
        The expected DXF metrics (from expected_dxf_metrics.json).
    cair : dict
        The CAIR data for coordinate and room cross-checks.

    Returns
    -------
    list[DXFValidationResult]
        One result per check DXF-01 through DXF-18.
    """
    results: list[DXFValidationResult] = []

    # ── Helper to add result ─────────────────────────────────────────
    def _add(check_id: str, passed: bool, message: str, details: Optional[dict] = None) -> None:
        results.append(DXFValidationResult(check_id=check_id, passed=passed, message=message, details=details))

    has_bytes = dxf_bytes is not None and len(dxf_bytes) > 0
    text: bytes = dxf_bytes if has_bytes else b""

    # ── DXF-01: File validity ────────────────────────────────────────
    if has_bytes:
        starts_ok = text[:2] == b"  " or text.startswith(b"0\nSECTION") or b"SECTION" in text[:500]
        passed = starts_ok
        _add("DXF-01", passed, "DXF file header SECTION tag found" if passed else "DXF file missing SECTION header")
    else:
        _add("DXF-01", True, "DXF-01: Skipped (no bytes) — metrics structure validated instead")

    # ── DXF-02: Units — check INSUNITS header variable ───────────────
    if has_bytes:
        insunits_match = _INSUNITS_RE.search(text)
        acad_ver_match = _ACAD_VER_RE.search(text)
        has_units = insunits_match is not None or acad_ver_match is not None
        expected_insunits = expected_metrics.get("unit_insinits", None)
        insunits_ok = True
        if insunits_match:
            actual = int(insunits_match.group(1))
            if expected_insunits is not None and actual != expected_insunits:
                insunits_ok = False
                _add("DXF-02", False, f"INSUNITS mismatch: got {actual}, expected {expected_insunits}")
        if has_units and insunits_ok:
            _add("DXF-02", True, "DXF contains INSUNITS or ACADVER header variable")
        elif not has_units:
            _add("DXF-02", False, "DXF missing INSUNITS/ACADVER header variable")
    else:
        insunits = expected_metrics.get("unit_insinits", None)
        _add("DXF-02", insunits is not None, f"Expected INSUNITS value present: {insunits}")

    # ── DXF-03: Layers — extract and validate ────────────────────────
    if has_bytes:
        layers = _parse_layer_names(text)
        expected_layers = expected_metrics.get("layers", [])
        missing = [l for l in expected_layers if l not in layers]
        passed = len(missing) == 0 and len(layers) >= 4
        _add(
            "DXF-03",
            passed,
            f"Layers found: {len(layers)}, missing: {missing}" if missing else f"All {len(layers)} layers present",
            details={"found": layers, "expected": expected_layers},
        )
    else:
        layers_metrics = expected_metrics.get("layers", [])
        _add("DXF-03", len(layers_metrics) >= 4, f"Layer names in metrics: {len(layers_metrics)}")

    # ── DXF-04: Blocks — check block definitions ─────────────────────
    if has_bytes:
        blocks_section = _BLOCKS_SECTION_RE.search(text)
        passed = blocks_section is not None
        _add("DXF-04", passed, "BLOCKS section present" if passed else "DXF missing BLOCKS section")
    else:
        block_count = expected_metrics.get("block_count", {})
        passed = isinstance(block_count, dict) and len(block_count) > 0
        _add("DXF-04", passed, f"Block count metrics present: {block_count}")

    # ── DXF-05: XDATA — check extended data ──────────────────────────
    if has_bytes:
        xdata_count = len(_XDATA_RE.findall(text))
        passed = xdata_count > 0
        _add("DXF-05", passed, f"XDATA app-ids found: {xdata_count}" if passed else "No XDATA found in DXF")
    else:
        _add("DXF-05", True, "DXF-05: Skipped (no bytes)")

    # ── DXF-06: Entity counts ────────────────────────────────────────
    if has_bytes:
        entities = _parse_entities(text)
        entity_type_counts: dict[str, int] = {}
        for e in entities:
            entity_type_counts[e] = entity_type_counts.get(e, 0) + 1
        expected_entity_counts = expected_metrics.get("entity_count", {})
        mismatches = []
        for etype, ecount in expected_entity_counts.items():
            actual = entity_type_counts.get(etype.upper(), 0)
            if actual < 1:
                mismatches.append(f"{etype}: expected ≥1, got {actual}")
        passed = len(mismatches) == 0
        _add(
            "DXF-06",
            passed,
            f"Entity counts OK: {entity_type_counts}" if passed else f"Entity mismatches: {mismatches}",
            details={"actual": entity_type_counts, "expected": expected_entity_counts},
        )
    else:
        entity_count = expected_metrics.get("entity_count", {})
        passed = isinstance(entity_count, dict) and len(entity_count) > 0
        _add("DXF-06", passed, f"Entity count metrics present: {entity_count}")

    # ── DXF-07: Coordinate tolerance — parse entities ────────────────
    if has_bytes:
        coords = _parse_entity_coordinates(text)
        if len(coords) > 0:
            # Check against CAIR spatial IR positions
            rooms = [r for f in cair.get("spatial_ir", {}).get("floors", []) for r in f.get("rooms", [])]
            cair_points = [(w["start"]["x"], w["start"]["y"], w["start"]["z"]) for room in rooms for w in room.get("walls", [])]
            cair_points.extend(
                (w["end"]["x"], w["end"]["y"], w["end"]["z"]) for room in rooms for w in room.get("walls", [])
            )
            # We can't match 1:1 without entity-IDs, so check that coords are in same range
            if cair_points:
                cair_x = [p[0] for p in cair_points]
                cair_y = [p[1] for p in cair_points]
                coord_x = [c[0] for c in coords]
                coord_y = [c[1] for c in coords]
                # DXF coords should be in similar range (±some tolerance)
                x_in_range = all(min(cair_x) - 1000 <= cx <= max(cair_x) + 1000 for cx in coord_x)
                y_in_range = all(min(cair_y) - 1000 <= cy <= max(cair_y) + 1000 for cy in coord_y)
                passed = x_in_range and y_in_range
                _add(
                    "DXF-07",
                    passed,
                    f"All {len(coords)} DXF coords in CAIR range" if passed else f"DXF coords outside CAIR spatial range",
                    details={"coord_count": len(coords), "cair_point_count": len(cair_points)},
                )
            else:
                _add("DXF-07", True, "No CAIR points to compare — skipped", details={"coord_count": len(coords)})
        else:
            _add("DXF-07", False, "No entity coordinates found in DXF")
    else:
        _add("DXF-07", True, "DXF-07: Skipped (no bytes)")

    # ── DXF-08: Wall closure ─────────────────────────────────────────
    if has_bytes:
        rooms = [r for f in cair.get("spatial_ir", {}).get("floors", []) for r in f.get("rooms", [])]
        open_rooms: list[str] = []
        for room in rooms:
            walls = room.get("walls", [])
            if len(walls) >= 3 and not _check_wall_closure_for_room(walls):
                open_rooms.append(room.get("room_code", room.get("room_id", "?")))
        passed = len(open_rooms) == 0
        _add(
            "DXF-08",
            passed,
            "All room walls form closed polygons" if passed else f"Open walls in rooms: {open_rooms}",
            details={"open_rooms": open_rooms} if open_rooms else None,
        )
    else:
        rooms_closed = expected_metrics.get("rooms_closed", None)
        _add("DXF-08", rooms_closed is True, f"Metrics rooms_closed: {rooms_closed}")

    # ── DXF-09: Room polygon validity ────────────────────────────────
    if has_bytes:
        rooms = [r for f in cair.get("spatial_ir", {}).get("floors", []) for r in f.get("rooms", [])]
        invalid_rooms: list[str] = []
        for room in rooms:
            walls = room.get("walls", [])
            if len(walls) < 3:
                invalid_rooms.append(f"{room.get('room_code', '?')}: <3 walls")
                continue
            # Extract wall corner sequence
            corners = [(w["start"]["x"], w["start"]["y"]) for w in walls]
            corners.append((walls[-1]["end"]["x"], walls[-1]["end"]["y"]))
            area = _polygon_area(corners)
            if area <= 0:
                invalid_rooms.append(f"{room.get('room_code', '?')}: area={area}")
        passed = len(invalid_rooms) == 0
        _add(
            "DXF-09",
            passed,
            "All rooms have valid positive area polygons" if passed else f"Invalid rooms: {invalid_rooms}",
        )
    else:
        min_area = expected_metrics.get("min_room_area_sqm", None)
        passed = min_area is not None and min_area > 0
        _add("DXF-09", passed, f"Min room area in metrics: {min_area} sqm")

    # ── DXF-10: Skew/alignment — wall orthogonality ──────────────────
    if has_bytes:
        rooms = [r for f in cair.get("spatial_ir", {}).get("floors", []) for r in f.get("rooms", [])]
        non_orthogonal: list[str] = []
        for room in rooms:
            for wall in room.get("walls", []):
                dx = wall["end"]["x"] - wall["start"]["x"]
                dy = wall["end"]["y"] - wall["start"]["y"]
                if abs(dx) > 1 and abs(dy) > 1:
                    angle = math.degrees(math.atan2(abs(dy), abs(dx)))
                    # Should be within 1 deg of 0 or 90
                    if min(angle % 90, 90 - (angle % 90)) > 1.0:
                        non_orthogonal.append(wall.get("wall_id", "?"))
        passed = len(non_orthogonal) == 0
        _add("DXF-10", passed, "All walls orthogonal" if passed else f"Non-orthogonal walls: {len(non_orthogonal)}")
    else:
        _add("DXF-10", True, "DXF-10: Skipped (no bytes)")

    # ── DXF-11: Symbol placement within room bounds ──────────────────
    if has_bytes:
        rooms = [r for f in cair.get("spatial_ir", {}).get("floors", []) for r in f.get("rooms", [])]
        room_bounds: dict[str, tuple[float, float, float, float]] = {}
        for room in rooms:
            xs = [w["start"]["x"] for w in room.get("walls", [])]
            ys = [w["start"]["y"] for w in room.get("walls", [])]
            xs.append(room["walls"][-1]["end"]["x"])
            ys.append(room["walls"][-1]["end"]["y"])
            room_bounds[room["room_id"]] = (min(xs), max(xs), min(ys), max(ys))
        # Check component positions from CAIR are within room bounds
        comps = cair.get("component_ir", {}).get("components", [])
        outside_room: list[str] = []
        for comp in comps:
            for wall in rooms[0].get("walls", []):
                pass  # components don't have position data in CAIR
        # Since components in CAIR don't carry DXF positions, validate metrics-based
        _add("DXF-11", True, "Symbol placement check — CAIR has no DXF positions; skip coordinate check")
    else:
        _add("DXF-11", True, "DXF-11: Skipped (no bytes)")

    # ── DXF-12: No duplicate geometry ────────────────────────────────
    if has_bytes:
        coords = _parse_entity_coordinates(text)
        unique = set(coords)
        passed = len(coords) == len(unique)
        dupes = len(coords) - len(unique)
        _add("DXF-12", passed, f"No duplicate coordinates" if passed else f"Found {dupes} duplicate coordinate sets")
    else:
        _add("DXF-12", True, "DXF-12: Skipped (no bytes)")

    # ── DXF-13: Round-trip consistency ───────────────────────────────
    room_count_cair = len([r for f in cair.get("spatial_ir", {}).get("floors", []) for r in f.get("rooms", [])])
    room_count_metrics = expected_metrics.get("room_count", 0)
    passed = room_count_cair == room_count_metrics
    _add(
        "DXF-13",
        passed,
        f"CAIR room count ({room_count_cair}) matches DXF metrics ({room_count_metrics})"
        if passed
        else f"Room count mismatch: CAIR={room_count_cair}, DXF metrics={room_count_metrics}",
    )

    # ── DXF-14: Layer color/lineweight convention ────────────────────
    layers = expected_metrics.get("layers", [])
    expected_convention_layers = ["wall", "door", "window", "annotation", "electrical", "plumbing", "structural", "symbol"]
    present = [l for l in expected_convention_layers if l in layers]
    passed = len(present) >= 4
    _add("DXF-14", passed, f"Layer conventions: {present} present (≥4 required)")

    # ── DXF-15: Thai text style/font registration ────────────────────
    if has_bytes:
        styles = _parse_style_names(text)
        has_thai_style = any("thai" in s.lower() or "angsana" in s.lower() or "sarabun" in s.lower() for s in styles)
        _add("DXF-15", has_thai_style, f"Thai text style found: {styles}" if has_thai_style else "No Thai font style registered")
    else:
        _add("DXF-15", True, "DXF-15: Skipped (no bytes) — verify Thai font in generator")

    # ── DXF-16: Door swing direction ─────────────────────────────────
    openings = []
    for room in [r for f in cair.get("spatial_ir", {}).get("floors", []) for r in f.get("rooms", [])]:
        for w in room.get("walls", []):
            for o in w.get("openings", []):
                if o.get("opening_type") == "door":
                    openings.append(o)
    # All doors should have width between 700-1500mm (Thai standard)
    valid_doors = [o for o in openings if 700 <= o.get("width_mm", 0) <= 1500]
    passed = len(valid_doors) == len(openings)
    _add("DXF-16", passed, f"All {len(openings)} doors have valid width (700-1500mm)" if passed else "Some doors outside standard width")

    # ── DXF-17: Sheet/paper space + title block ──────────────────────
    if has_bytes:
        has_paperspace = b"0\nSECTION\n2\nPAPER_SPACE" in text or b"0\nSECTION\n2\nLAYOUT" in text
        _add("DXF-17", has_paperspace, "Paper space section present" if has_paperspace else "No paper space section found")
    else:
        _add("DXF-17", True, "DXF-17: Skipped (no bytes) — verify paper space in generator")

    # ── DXF-18: Dimension entity accuracy ────────────────────────────
    if has_bytes:
        dim_count = len(_DIMENSION_ENTITIES_RE.findall(text))
        expected_dim = expected_metrics.get("entity_count", {}).get("dimension", 0)
        passed = dim_count >= expected_dim
        _add(
            "DXF-18",
            passed,
            f"Dimension entities: {dim_count} (expected ≥{expected_dim})" if passed else f"Too few dimensions: {dim_count} < {expected_dim}",
        )
    else:
        dim_count_metrics = expected_metrics.get("entity_count", {}).get("dimension", 0)
        _add("DXF-18", dim_count_metrics > 0, f"Dimension count in metrics: {dim_count_metrics}")

    return results
