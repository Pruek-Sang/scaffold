"""Register actual E4 symbols, label inventories and schedules against Run coordinates."""

import math
import re
from typing import Any

import pymupdf


def _e4_outlet_centers(page: Any) -> list[Any]:
    surface_card = (241 / 255, 245 / 255, 249 / 255)
    drafting_ink = (30 / 255, 36 / 255, 44 / 255)
    legacy_yellow = (1.0, 0.9, 0.4)
    centers = []
    for item in page.get_drawings():
        fill = item.get("fill")
        if not fill:
            continue
        is_modern = (
            math.dist(fill, surface_card) < 0.01
            and item.get("color") is not None
            and math.dist(item["color"], drafting_ink) < 0.01
        )
        is_legacy = math.dist(fill, legacy_yellow) < 0.01
        if is_modern or is_legacy:
            centers.append((item["rect"].tl + item["rect"].br) / 2)
    return centers


def _e4_room_subtitles(page: Any, floor: Any) -> tuple[dict[str, str], dict[str, int]]:
    from app.services.generators.receptacle_plan_generator import _short_room_caption

    lines = [line.strip() for line in page.get_text().splitlines()]
    # Separate plan viewport captions from the receptacle schedule table so
    # narrow-room compact captions (e.g. "Utility" / "Bath 1") never collide
    # with full room names in the schedule, and tiny rooms that intentionally
    # omit overlapping plan captions are still verified by schedule row counts.
    schedule_idx = next(
        (
            idx
            for idx, line in enumerate(lines)
            if "RECEPTACLE SCHEDULE" in line or "ตารางรายการเต้ารับ" in line
        ),
        len(lines),
    )
    legend_idx = next(
        (
            idx
            for idx in range(schedule_idx, len(lines))
            if "LEGEND & NOTES" in lines[idx] or "สัญลักษณ์และข้อกำหนดติดตั้ง" in lines[idx]
        ),
        len(lines),
    )
    plan_lines = lines[:schedule_idx]
    schedule_lines = lines[schedule_idx:legend_idx]
    subtitles: dict[str, str] = {}
    schedule_counts: dict[str, int] = {}
    for room in floor.rooms:
        name = room["name"]
        schedule_counts[name] = sum(1 for line in schedule_lines if line == name)
        for candidate in dict.fromkeys((name, _short_room_caption(name))):
            if candidate in plan_lines:
                pos = plan_lines.index(candidate)
                if pos + 1 < len(plan_lines):
                    subtitles[name] = plan_lines[pos + 1]
                    break
    return subtitles, schedule_counts


def _verify_e4_source_coordinates(page: Any, floor: Any, devices: list[Any]) -> float:
    """Find the model-to-paper transform from actual drawn wall endpoints."""
    wall_paths = [
        item for item in page.get_drawings()
        if item["color"] and math.dist(item["color"], (0.2, 0.2, 0.2)) < 0.001
        and abs(item["width"] - 0.55) < 0.001
    ]
    wall_points = [
        point for item in wall_paths for kind, *points in item["items"]
        if kind == "l" for point in points
    ]
    wx = [segment[f"{end}_x_mm"] for segment in floor.wall_segments for end in ("start", "end")]
    wy = [segment[f"{end}_y_mm"] for segment in floor.wall_segments for end in ("start", "end")]
    px = [point.x for point in wall_points]
    py = [point.y for point in wall_points]
    scale_x = (max(px) - min(px)) / (max(wx) - min(wx))
    scale_y = (max(py) - min(py)) / (max(wy) - min(wy))
    if abs(scale_x - scale_y) >= 1e-6:
        raise ValueError(f"E4 non-uniform wall transform: scale_x={scale_x}, scale_y={scale_y}")
    printed_scales = {int(v) for v in re.findall(r"\bSCALE\s+1:(\d+)\b", page.get_text(), re.I)}
    measured_scale = (72.0 / 25.4) / scale_x
    if len(printed_scales) != 1 or abs(measured_scale - next(iter(printed_scales))) > 0.05:
        raise ValueError(
            f"E4 printed scale {printed_scales} differs from measured PDF vector scale {measured_scale:.3f}"
        )
    remaining = _e4_outlet_centers(page)
    if len(remaining) != len(devices):
        raise ValueError(f"E4 outlet count mismatch: drawn={len(remaining)} vs expected={len(devices)}")
    errors = []
    for device in devices:
        expected = (
            min(px) + (device.x_mm - min(wx)) * scale_x,
            min(py) + (max(wy) - device.y_mm) * scale_y,
        )
        nearest = min(remaining, key=lambda point: math.dist(point, expected))
        errors.append(math.dist(nearest, expected))
        remaining.remove(nearest)
    max_error = max(errors)
    if max_error >= 0.01:
        raise ValueError(f"E4 outlet coordinate drift: max_error={max_error:.6f} pt")
    return max_error


def verify_power_pdf(content, composition):
    offsets = []
    with pymupdf.open(stream=content, filetype="pdf") as document:
        for page, floor in zip(document, composition.floors, strict=True):
            devices = [row for row in composition.devices
                       if row.floor_number == floor.floor_number and row.device_type == "receptacle"]
            page_text = page.get_text()
            labels = re.findall(r"(?m)^\s*(R-C-[^\s/]+)", page_text)
            expected = [device.label for device in devices]
            if not expected or any(label is None for label in expected) or sorted(labels) != sorted(
                label for label in expected if label is not None
            ):
                raise ValueError(f"E4 outlet IDs differ from Run on floor {floor.floor_number}")
            collapsed = " ".join(page_text.split())
            for device in devices:
                protection = (device.rcd_type or "RCD pending") if device.requires_rcd else ""
                circuit = device.circuit_id if device.circuit_id != device.label else ""
                schedule_value = " / ".join(part for part in (device.label, protection, circuit) if part)
                if schedule_value not in collapsed:
                    raise ValueError(f"E4 schedule differs from Run circuit or protection for {device.label}")
            subtitles, schedule_counts = _e4_room_subtitles(page, floor)
            for room in floor.rooms:
                # Run rooms retain UUIDs, whereas the device contract serializes room_id.
                count = sum(device.room_id == str(room["id"]) for device in devices)
                expected_note = f"{count} {'outlet' if count == 1 else 'outlets'}" if count else "Outlets pending"
                if room["name"] in subtitles:
                    if subtitles[room["name"]] != expected_note:
                        raise ValueError(f"E4 outlet count differs from Run in room {room['id']}")
                if schedule_counts.get(room["name"], 0) != count:
                    raise ValueError(f"E4 schedule count differs from Run in room {room['id']}")
            offsets.append(_verify_e4_source_coordinates(page, floor, devices))

    return max(offsets)
