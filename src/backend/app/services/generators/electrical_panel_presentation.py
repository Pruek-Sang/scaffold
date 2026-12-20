"""Source-only, paper-mm panel composition shared by CAD and workbook adapters."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import ceil
import re
from typing import Any, Literal, Mapping, Sequence, SupportsFloat, SupportsIndex

from ezdxf.fonts.fonts import TrueTypeFont

from app.services.generators.cad_font_profile import canonical_cad_font
from app.services.generators.electrical_models import branch_breaker_display_type


PANEL_PROFILE = "SCAFFOLD-PANEL-A3/2"
PANEL_MODEL_PER_PAPER_MM = 100.0
BODY_LEFT, BODY_RIGHT, BODY_BOTTOM, BODY_TOP = 11.0, 409.0, 79.0, 286.0
TEXT_HEIGHT = 2.5
MTEXT_LINE_HEIGHT_FACTOR = 1.7
ONE_PHASE_WIDTHS = (20, 110, 16, 20, 28, 22, 64, 30, 24, 24, 40)
THREE_PHASE_REGISTER_WIDTHS = (20, 100, 16, 22, 28, 22, 58, 36, 32, 32, 32)
THREE_PHASE_WIDTHS = (100, 24, 12, 18, 30, 30, 30, 18, 12, 24, 100)


@dataclass(frozen=True)
class PanelCell:
    x: float
    top: float
    width: float
    height: float
    lines: tuple[str, ...]
    field: str
    circuit_id: str = ""
    text_height: float = TEXT_HEIGHT
    major: bool = False
    alignment: Literal["left", "center"] = "left"
    numeric: bool = False


@dataclass(frozen=True)
class PanelPage:
    sheet_id: str
    title: str
    cells: tuple[PanelCell, ...]
    kind: str


@dataclass(frozen=True)
class PanelPresentation:
    profile: str
    source_model_hash: str
    pages: tuple[PanelPage, ...]


def _number(value: object, unit: str = "") -> str:
    if value is None:
        return "NEEDS ENGINEER INPUT"
    if not isinstance(value, (str, bytes, bytearray, SupportsFloat, SupportsIndex)):
        raise TypeError("Panel number must have a numeric representation")
    return f"{float(value):.2f}".rstrip("0").rstrip(".") + unit


def _wrap(text: str, width: float, font: TrueTypeFont | None = None) -> tuple[str, ...]:
    if font is None:
        font = canonical_cad_font(TEXT_HEIGHT)
    result: list[str] = []
    for paragraph in text.splitlines() or [""]:
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}".strip()
            if font.text_width(candidate) <= width - 2:
                line = candidate
                continue
            if line:
                result.append(line)
            if font.text_width(word) > width - 2:
                raise ValueError(f"Panel field word cannot fit at readable size: {word!r}")
            line = word
        result.append(line)
    return tuple(result)


def _row(cells: list[PanelCell], y: float, values: Sequence[object], widths: Sequence[float],
         fields: Sequence[str], *, minimum: float = 6, circuit_id: str = "", major: bool = False,
         text_height: float = TEXT_HEIGHT, left: float = BODY_LEFT) -> float:
    numeric_fields = {"poles", "breaker_a", "ic_ka", "conduit_size_mm", "load_va"}
    numeric_flags = []
    alignments: list[Literal["left", "center"]] = []
    lines: list[tuple[str, ...]] = []
    font = canonical_cad_font(text_height)
    for value, width, field in zip(values, widths, fields, strict=True):
        centred = field.removeprefix("main_") in numeric_fields or field in {
            "connected_load_va", "demand_load_va", "main_current_a", "main_breaker_a",
        }
        centred |= field.startswith("main_slot_") and field not in {"main_slot_0", "main_slot_13"}
        centred |= field.startswith("main_phase_")
        centred |= field.startswith(("phase_", "classification_", "demand_classification_")) and not field.endswith("_label")
        text = str(value)
        numeric = centred and re.fullmatch(r"[-+]?[0-9]+(?:\.[0-9]+)?(?:\s+(?:VA|A|kA|mm)|%)?", text) is not None
        if numeric:
            if font.text_width(text) > width - 2:
                raise ValueError(f"Panel numeric value cannot fit without wrapping: {field}={text}")
            lines.append((text,))
        else:
            lines.append(_wrap(text, width, font))
        numeric_flags.append(numeric)
        alignments.append("center" if centred or field in {"group_header", "column_header", "main_circuit_id"}
                          or field.startswith("header_label_") else "left")
    height = max(minimum, max(len(value) for value in lines) * text_height * MTEXT_LINE_HEIGHT_FACTOR + 2)
    x = left
    for content, width, field, alignment, numeric in zip(lines, widths, fields, alignments, numeric_flags, strict=True):
        cells.append(PanelCell(x, y, float(width), height, content, field, circuit_id, text_height, major, alignment, numeric))
        x += width
    return y - height


def _basis_field(model: Mapping[str, Any], name: str, unit: str = "") -> str:
    source = model.get("panel_basis", {}).get(name, {})
    if source.get("value") is None:
        return "NEEDS ENGINEER INPUT"
    value = source["value"]
    display = _number(value, unit) if isinstance(value, (int, float)) else str(value)
    return f"{display}\n[{source.get('source_status', 'needs_data')}]"


def _main(model: Mapping[str, Any]) -> str:
    source = model.get("service_equipment", {})
    kind, poles = source.get("main_breaker_type", {}), source.get("main_breaker_poles", {})
    return f"{kind.get('value') or 'TYPE NEEDS INPUT'} / " + (
        f"{poles['value']}P" if poles.get("value") is not None else "POLES NEED INPUT"
    ) + f" / {_number(model.get('main_breaker_a'), ' A')}"


def _heading(model: Mapping[str, Any], project_name: str, title: str) -> tuple[list[PanelCell], float]:
    cells: list[PanelCell] = []
    y = _row(cells, BODY_TOP, [f"{model['voltage_label']} PANEL BOARD {model['panel_id']} - {title}"],
             [398], ["panel_title"], minimum=10, major=True, text_height=3.5)
    ways_text = _basis_field(model, "usable_ways", " ways")
    modules_text = _basis_field(model, "module_capacity", " modules")
    capacity = (
        f"{len(model['circuits'])} circuits /\nWays: {ways_text} /\nModules: {modules_text}"
        if "NEEDS ENGINEER INPUT" in (ways_text, modules_text)
        else f"{len(model['circuits'])} circuits / {ways_text} / {modules_text}"
    )
    groups = [
        ("PANEL", model["panel_id"], "CAPACITY", capacity, "PROJECT", project_name),
        ("UPSTREAM", _basis_field(model, "upstream_panel"), "BUS RATING", _basis_field(model, "bus_rating_a", " A"), "LOCATION", _basis_field(model, "panel_location")),
        ("MAIN DEVICE", _main(model), "MAIN IC", _basis_field(model, "main_ic_ka", " kA"), "MOUNTING", _basis_field(model, "panel_mounting")),
    ]
    header_fields = (
        ("panel_id", "capacity", "project"),
        ("upstream_panel", "bus_rating_a", "panel_location"),
        ("main_device", "main_ic_ka", "panel_mounting"),
    )
    for values, field_names in zip(groups, header_fields, strict=True):
        y = _row(cells, y, values, [40, 398 / 3 - 40] * 3,
                 [field for name in field_names for field in ("header_label_" + name, "header_" + name)], minimum=8)
    return cells, y - 2


def _footer(model: Mapping[str, Any], cells: list[PanelCell], top: float, phase_count: int) -> float:
    y = top
    if phase_count == 3:
        layout = model.get("panel_layout", {})
        register = (layout.get("layout_kind") == "hip_din_4x18" or set(layout.get("circuit_slots", {})) != {c["circuit_id"] for c in model["circuits"]})
        for label, field in (("CONNECTED VA", "phase_totals_va"), ("CURRENT A", "phase_currents_a"),
                             ("DEMAND VA", "phase_demand_totals_va"), ("DEMAND A", "phase_demand_currents_a")):
            values = [label, *(_number(model[field].get(phase)) for phase in ("A", "B", "C"))]
            fields = [field + "_label", *[field + "_" + phase for phase in ("A", "B", "C")]]
            if not register:
                values.append("")
                fields.append(field + "_padding_label")
            y = _row(cells, y, values, [302, 32, 32, 32] if register else [154, 30, 30, 30, 154], fields, minimum=6)
        y -= 2
    classes = model["load_classification"]
    left_width = 159.2 if phase_count == 1 else 258.7
    right_width = 398 - left_width
    left_y, right_y = y, y
    if phase_count == 1:
        # These are engineering gaps, not a feeder selected from the main AT.
        h = max(36, len(classes) * 6)
        cells.append(PanelCell(BODY_LEFT, y, 159.2, h, _wrap("FEEDER: NEEDS ENGINEER INPUT\nProtective and cable details: E-602-D01", 159.2), "feeder"))
        left_y = y
        for key, value in sorted(classes.items()):
            left_y = _row(cells, left_y, [key, _number(value, " VA")], [90, 49.3],
                          ["classification_" + key + "_label", "classification_" + key], left=BODY_LEFT + 159.2)
        right_width = 99.5
    else:
        for key, value in sorted(classes.items()):
            left_y = _row(cells, left_y, [key + " / connected, demand", _number(value, " VA"),
                                        _number(model["demand_load_classification"].get(key), " VA")],
                          [128.7, 65, 65], ["classification_" + key + "_label", "classification_" + key,
                                          "demand_classification_" + key])
    right_x = BODY_RIGHT - right_width
    for field, label, unit in (("connected_load_va", "CONNECTED", " VA"), ("demand_load_va", "DEMAND", " VA"),
                               ("main_current_a", "MAIN DEMAND CURRENT", " A"), ("main_breaker_a", "MAIN BREAKER", " A")):
        right_y = _row(cells, right_y, [label, _number(model.get(field), unit)],
                       [right_width * .6, right_width * .4], [field + "_label", field], left=right_x)
    bottom = min(left_y, right_y, y - 36)
    return _row(cells, bottom - 2, ["Protection, RCD and feeder source: see E-602-D01. NOT FOR CONSTRUCTION."],
                [398], ["protective_note"], minimum=6)


def _branch_breaker_label(circuit: Mapping[str, Any]) -> str:
    return branch_breaker_display_type(
        str(circuit["breaker_type"]), bool(circuit["requires_rcd"]), str(circuit.get("rcd_type") or ""),
    )


def _one_phase_groups(model: Mapping[str, Any]) -> list[tuple[str, list[list[object]]]]:
    result = []
    for circuit in model["circuits"]:
        label = str(circuit["conduit_label"])
        _size, _sep, material = label.partition(" mm ")
        result.append((circuit["circuit_id"], [[
            circuit["circuit_id"], circuit["description"], circuit["poles"],
            _number(circuit["breaker_a"]), _branch_breaker_label(circuit), _number(circuit["ic_ka"]),
            circuit["wire_label"], "NEEDS INPUT", _number(circuit["conduit_size_mm"], " mm"),
            material or "NEEDS INPUT", _number(circuit["load_va"]),
        ]]))
    return result


def _identity_column_widths(widths: Sequence[float], circuits: Sequence[Mapping[str, Any]]) -> tuple[float, ...]:
    """Keep source IDs whole, borrowing only available description whitespace."""
    font = canonical_cad_font(TEXT_HEIGHT)
    # Whole-mm tracks avoid sub-print-resolution slivers against header edges.
    identity_width = ceil(max([float(widths[0]), *(font.text_width(str(row["circuit_id"])) + 2 for row in circuits)]))
    extra = identity_width - widths[0]
    if extra == 0:
        return tuple(widths)
    words = ["DESCRIPTION", *(word for row in circuits for word in str(row["description"]).split())]
    minimum_description = max(font.text_width(word) for word in words) + 2
    if widths[1] - extra < minimum_description:
        raise ValueError("Panel source identity and description require a larger readable paper profile")
    return (identity_width, widths[1] - extra, *widths[2:])


def _panel_page_breaks(heights: Sequence[float], continuation_capacity: float, final_capacity: float) -> frozenset[int]:
    """Keep device groups intact and balance paper usage at the minimum page count."""
    prefix = [0.0]
    for height in heights:
        prefix.append(prefix[-1] + height)
    best: dict[int, tuple[int, float, tuple[int, ...]]] = {0: (0, 0., ())}
    for end in range(1, len(heights) + 1):
        options = []
        for start in range(end - 1, -1, -1):
            used = prefix[end] - prefix[start]
            if used > continuation_capacity + .001:
                break
            if start in best:
                count, cost, breaks = best[start]
                options.append((count + 1, cost + (continuation_capacity - used) ** 2, (*breaks, end)))
        if options:
            best[end] = min(options)
    final_options = []
    for start in range(len(heights)):
        used = prefix[-1] - prefix[start]
        if start in best and used <= final_capacity + .001:
            count, cost, breaks = best[start]
            final_options.append((count + 1, cost + (final_capacity - used) ** 2, breaks))
    if not final_options:
        raise ValueError("Panel device group exceeds a readable page including final totals")
    return frozenset(min(final_options)[2])


def _main_pages(model: Mapping[str, Any], project_name: str) -> list[PanelPage]:
    phase_count = model["phase_count"]
    widths: Sequence[float] = ONE_PHASE_WIDTHS if phase_count == 1 else (100, 24, 12, 18, 15, 15, 15, 15, 15, 15, 18, 12, 24, 100)
    labels = ("CKT", "DESCRIPTION", "POLES", "AT A", "TYPE", "IC kA", "CONDUCTORS + PE", "TYPE", "SIZE", "TYPE", "VA") if phase_count == 1 else (
        "DESCRIPTION", "BKR A", "P", "SLOT", "ODD", "EVEN", "ODD", "EVEN", "ODD", "EVEN", "SLOT", "P", "BKR A", "DESCRIPTION")
    groups = _one_phase_groups(model) if phase_count == 1 else []
    layout = model.get("panel_layout", {})
    register = phase_count == 3 and (layout.get("layout_kind") == "hip_din_4x18" or set(layout.get("circuit_slots", {})) != {c["circuit_id"] for c in model["circuits"]})
    if register:
        widths = THREE_PHASE_REGISTER_WIDTHS
        labels = ("CKT", "DESCRIPTION", "POLES", "AT A", "TYPE", "IC kA", "CONDUCTORS + PE", "WAYS", "A VA", "B VA", "C VA")
        groups = [(circuit["circuit_id"], [[
            circuit["circuit_id"], circuit["description"], circuit["poles"], _number(circuit["breaker_a"]),
            _branch_breaker_label(circuit), _number(circuit["ic_ka"]), circuit["wire_label"],
            ", ".join(str(slot) for slot in layout.get("circuit_slots", {}).get(circuit["circuit_id"], [])) or "NEEDS INPUT",
            *(_number(circuit["phase_columns"][phase]) for phase in ("A", "B", "C")),
        ]]) for circuit in model["circuits"]]
    if phase_count == 1 or register:
        widths = _identity_column_widths(widths, model["circuits"])
    row_owners: dict[int, dict[str, str]] = {}
    if phase_count == 3 and not register and layout.get("circuit_slots"):
        ways = {way["slot"]: way for way in layout["ways"]}
        by_id = {circuit["circuit_id"]: circuit for circuit in model["circuits"]}
        # Whole device groups are kept together. Opposite-side devices retain
        # their explicit source row, rather than pairing circuit ID parity.
        rows: dict[int, list[object]] = {}
        for circuit_id, slots in layout["circuit_slots"].items():
            circuit = by_id[circuit_id]
            for index, slot in enumerate(slots):
                way = ways[slot]
                row_owners.setdefault(way["row"], {})[way["side"]] = circuit_id
                values = rows.setdefault(way["row"], [""] * 14)
                odd = way["side"] == "odd"
                offset = 0 if odd else 10
                side = [f"{circuit['description']}\n{circuit_id}" if index == 0 else "|", _number(circuit["breaker_a"]) if index == 0 else "", circuit["poles"] if index == 0 else "", slot]
                values[offset:offset + 4] = side if odd else list(reversed(side))
                phase = way["phase"]
                if phase in ("A", "B", "C"):
                    column = 4 + ("A", "B", "C").index(phase) * 2 + (0 if odd else 1)
                    values[column] = _number(circuit["phase_columns"][phase])
        if rows:
            # Merge overlapping device row intervals, not the whole panel.
            # This preserves multi-pole devices while allowing page breaks.
            intervals = sorted((min(ways[s]["row"] for s in slots), max(ways[s]["row"] for s in slots))
                               for slots in layout["circuit_slots"].values())
            merged: list[list[int]] = []
            for start, end in intervals:
                if merged and start <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], end)
                else:
                    merged.append([start, end])
            groups = [("", [rows.get(index, [""] * 14) for index in range(start, end + 1)])
                      for start, end in merged]
    pages: list[PanelPage] = []

    def page_cells(cells: list[PanelCell]) -> tuple[PanelCell, ...]:
        if phase_count == 1 or register:
            return tuple(cells)
        merged = list(cells)
        for cid, slots in layout.get("circuit_slots", {}).items():
            side = ways[slots[0]]["side"]
            for column in ((0, 1, 2) if side == "odd" else (11, 12, 13)):
                field = f"main_slot_{column}"
                owned = sorted((cell for cell in merged if cell.circuit_id == cid and cell.field == field),
                               key=lambda cell: -cell.top)
                if len(owned) <= 1:
                    continue
                first, last = owned[0], owned[-1]
                merged = [cell for cell in merged if cell not in owned]
                merged.append(replace(first, height=first.top - (last.top - last.height)))
        return tuple(merged)

    current, y = _heading(model, project_name, "SCHEDULE")
    footer_probe: list[PanelCell] = []
    footer_height = BODY_TOP - _footer(model, footer_probe, BODY_TOP, phase_count) + 10
    limit = BODY_BOTTOM + footer_height

    def headers() -> None:
        nonlocal y
        if register:
            y = _row(current, y, ["LP-1 DIN 4x18M / PRELIMINARY - VERIFY DEVICE WIDTHS AND DISTRIBUTION"
                                  if layout.get("layout_kind") == "hip_din_4x18"
                                  else "LOAD REGISTER - PHYSICAL WAY MAP NEEDS ENGINEER INPUT"],
                     [398], ["physical_way_gap"], minimum=7, major=True)
            y = _row(current, y, labels, widths, ["column_header"] * len(labels), minimum=7)
            return
        groups_values = ["", "", "", "CB", "WIRE", "CONDUIT", ""] if phase_count == 1 else ["ODD SIDE", "A", "B", "C", "EVEN SIDE"]
        groups_widths = [*widths[:3], sum(widths[3:6]), sum(widths[6:8]),
                         sum(widths[8:10]), widths[10]] if phase_count == 1 else [154, 30, 30, 30, 154]
        y = _row(current, y, groups_values, groups_widths, ["group_header"] * len(groups_values), minimum=7, major=True)
        y = _row(current, y, labels, widths, ["column_header"] * len(labels), minimum=7)

    headers()

    def rows_for_page(values: list[list[object]], top: float, circuit_id: str) -> tuple[list[PanelCell], float]:
        result: list[PanelCell] = []
        for row in values:
            start = len(result)
            fields = (["circuit_id", "description", "poles", "breaker_a", "breaker_type", "ic_ka",
                       "wire_label", "wire_type", "conduit_size_mm", "conduit_type", "load_va"]
                      if phase_count == 1 else
                      ["circuit_id", "description", "poles", "breaker_a", "breaker_type", "ic_ka",
                       "wire_label", "way_assignment", "phase_A", "phase_B", "phase_C"]
                      if register else [f"slot_{index}" for index in range(len(row))])
            top = _row(result, top, row, widths if len(row) == len(widths) else [398],
                       ["main_" + field for field in fields], circuit_id=circuit_id)
            if phase_count == 3 and not register and len(row) == 14:
                slot = row[3] or row[10]
                if not isinstance(slot, (int, str)):
                    raise ValueError("Panel way must be a source integer slot")
                owners = row_owners[ways[int(slot)]["row"]]
                for index in range(14):
                    side = "odd" if index < 4 or (4 <= index < 10 and index % 2 == 0) else "even"
                    result[start + index] = replace(result[start + index], circuit_id=owners.get(side, ""))
        return result, top

    heights = [y - rows_for_page(group_rows, y, circuit_id)[1] for circuit_id, group_rows in groups]
    breaks = _panel_page_breaks(heights, y - BODY_BOTTOM - 8, y - limit)
    for group_index, (circuit_id, group_rows) in enumerate(groups):
        candidate, end_y = rows_for_page(group_rows, y, circuit_id)
        if group_index in breaks:
            if not any(cell.field.startswith("main_") for cell in current):
                raise ValueError("Panel device group cannot fit without splitting; source layout needs a supported zone profile")
            next_id = f"E-602-{len(pages)+2:02d}"
            _row(current, y, [f"Circuit schedule continued: {next_id}. Panel totals on final schedule page."],
                 [398], ["continuation_note"], minimum=6)
            pages.append(PanelPage("E-602" if not pages else f"E-602-{len(pages)+1:02d}", "PANEL AND LOAD SCHEDULE", page_cells(current), "main"))
            current, y = _heading(model, project_name, "SCHEDULE CONTINUED")
            headers()
            candidate, end_y = rows_for_page(group_rows, y, circuit_id)
        current.extend(candidate)
        y = end_y
    _footer(model, current, y - 2, phase_count)
    pages.append(PanelPage("E-602" if not pages else f"E-602-{len(pages)+1:02d}", "PANEL AND LOAD SCHEDULE", page_cells(current), "main"))
    return pages


def _details(model: Mapping[str, Any], project_name: str) -> list[PanelPage]:
    pages: list[PanelPage] = []
    cells, y = _heading(model, project_name, "PROTECTION AND CABLE DETAIL")
    for circuit in model["circuits"]:
        circuit_id = circuit["circuit_id"]
        slots = model.get("panel_layout", {}).get("circuit_slots", {}).get(circuit_id)
        if circuit["breaker_type"] == "RCBO":
            rcd = "REQUIRED; INTEGRAL RCBO"
        elif circuit["requires_rcd"]:
            rcd = "REQUIRED; TYPE/SENSITIVITY NEED SOURCE"
        else:
            rcd = "NOT REQUIRED BY SOURCE PROFILE"
        values = [
            f"{circuit_id} - {circuit['description']}",
            f"Phase {circuit['phase']} / {circuit['poles']}P / ways {slots if slots else 'NEEDS INPUT'}",
            f"{_branch_breaker_label(circuit)} {_number(circuit['breaker_a'], ' A')} / IC {_number(circuit['ic_ka'], ' kA')}; RCD {rcd}",
            f"Connected {_number(circuit['load_va'], ' VA')} / demand {_number(circuit['demand_load_va'], ' VA')} / current {_number(circuit['current_a'], ' A')}",
            f"Wire {circuit['wire_label']} / {circuit['conductor_count']} conductors / TYPE NEEDS INPUT; conduit {circuit['conduit_label']}",
            f"Route {_number(circuit.get('route_length_m'), ' m')} / VD {_number(circuit.get('voltage_drop_pct'), '%')} / limit {_number(circuit.get('voltage_drop_limit_pct'), '%')} / {circuit['source_status']}",
        ]
        if circuit.get("source_ref", {}).get("photometry_status") == "NEEDS_ENGINEER_INPUT":
            values.append("Lumen, optics, mounting and illumination: NEEDS ENGINEER INPUT")
        candidate: list[PanelCell] = []
        end_y = _row(candidate, y, ["\n".join(values)], [398], ["protective_detail"], circuit_id=circuit_id, minimum=8)
        if end_y < BODY_BOTTOM + 8:
            if not any(cell.field == "protective_detail" for cell in cells):
                raise ValueError("Panel circuit detail cannot fit on a readable page")
            pages.append(PanelPage(f"E-602-D{len(pages)+1:02d}", "PANEL PROTECTION AND CABLE DETAIL", tuple(cells), "detail"))
            cells, y = _heading(model, project_name, "PROTECTION AND CABLE DETAIL CONTINUED")
            candidate = []
            end_y = _row(candidate, y, ["\n".join(values)], [398], ["protective_detail"], circuit_id=circuit_id, minimum=8)
            if end_y < BODY_BOTTOM + 8:
                raise ValueError("Panel circuit detail exceeds a readable page")
        cells.extend(candidate)
        y = end_y
    pages.append(PanelPage(f"E-602-D{len(pages)+1:02d}", "PANEL PROTECTION AND CABLE DETAIL", tuple(cells), "detail"))
    return pages


_SOURCE_LABELS = {
    "profile_default": "ค่าตั้งต้น",
    "explicit_design_input": "ตามแบบ",
    "calculated": "ค่าคำนวณ",
    "user_provided": "ผู้ใช้ระบุ",
    "engineer_verified": "วิศวกรยืนยัน",
    "needs_data": "ข้อมูลไม่ครบ",
    "needs_engineer_input": "รอวิศวกรระบุ",
    "derived_preliminary": "คำนวณเบื้องต้น",
    "preliminary": "เบื้องต้น",
}


def panel_source_label(status: str) -> str:
    return _SOURCE_LABELS.get(status.lower(), "รอตรวจสอบ")


def panel_cad_text(field: str, text: str) -> str:
    """Keep the plotted engineering register in English and preserve entered identities."""
    if field == "page_index":
        return text.removesuffix(f" / {PANEL_PROFILE}")
    if field in {
        "header_capacity", "header_upstream_panel", "header_bus_rating_a", "header_panel_location",
        "header_main_ic_ka", "header_panel_mounting",
    }:
        return re.sub(r"\[([a-z_]+)\](?=\s*(?:/|$))",
                      lambda m: "[" + m[1].replace("_", " ").upper() + "]", text)
    if field == "protective_detail":
        identity, separator, body = text.rpartition("\nPhase ")
        if separator:
            return identity + separator + re.sub(
                r"(?m)( / )([a-z_]+)$", lambda m: m[1] + m[2].replace("_", " ").upper(), body,
            )
    return text


def panel_display_text(field: str, text: str) -> str:
    """Localize generated fields only. Preserve project names, room names and IDs."""
    if field == "page_index":
        return text.removesuffix(f" / {PANEL_PROFILE}")
    if field in {"main_wire_type", "main_conduit_type", "main_way_assignment"}:
        return "รอข้อมูล" if " ".join(text.split()) == "NEEDS INPUT" else text
    if field == "physical_way_gap":
        return text.replace("LOAD REGISTER - PHYSICAL WAY MAP NEEDS ENGINEER INPUT",
                            "ตารางโหลด · ผังช่องติดตั้งรอวิศวกรระบุ")
    if field == "feeder":
        return text.replace("FEEDER: NEEDS ENGINEER INPUT", "สายป้อนรอวิศวกรระบุ").replace(
            "Protective and cable details:", "ดูอุปกรณ์ป้องกันและสายที่",
        )
    if field == "header_main_device":
        return text.replace("TYPE NEEDS INPUT", "รอระบุชนิด").replace("POLES NEED INPUT", "รอจำนวนขั้ว")
    if field in {
        "header_capacity", "header_upstream_panel", "header_bus_rating_a", "header_panel_location",
        "header_main_ic_ka", "header_panel_mounting",
    }:
        text = text.replace("NEEDS ENGINEER INPUT", "รอวิศวกรระบุ")
        return re.sub(r"\[([a-z_]+)\](?=\s*(?:/|$))", lambda m: f"[{panel_source_label(m[1])}]", text)
    if field == "protective_detail":
        # Never rewrite the circuit ID or the customer's description.
        identity, separator, body = text.rpartition("\nPhase ")
        if not separator:
            return text
        body = (body.replace("ways NEEDS INPUT", "ช่องรอระบุ")
                .replace("TYPE NEEDS INPUT", "รอชนิดสาย")
                .replace("TYPE/SENSITIVITY NEED SOURCE", "รอชนิดและความไว")
                .replace("Lumen, optics, mounting and illumination: NEEDS ENGINEER INPUT",
                         "รอวิศวกรระบุข้อมูลโคม การติดตั้ง และความส่องสว่าง")
                .replace("NEEDS ENGINEER INPUT", "รอวิศวกรระบุ"))
        body = re.sub(r"(?m)( / )([a-z_]+)$", lambda m: m[1] + panel_source_label(m[2]), body)
        return identity + separator + body
    return text


def build_panel_presentation(model: Mapping[str, Any], project_name: str) -> PanelPresentation:
    pages = _main_pages(model, project_name) + _details(model, project_name)
    count = len(pages)
    result: list[PanelPage] = []
    for index, page in enumerate(pages, 1):
        cells = list(page.cells)
        _row(cells, BODY_BOTTOM + 7, [f"{page.sheet_id} / page {index} of {count} / Panel {model['panel_id']} / {PANEL_PROFILE}"],
             [398], ["page_index"], minimum=6)
        if any(cell.x < BODY_LEFT or cell.x + cell.width > BODY_RIGHT + 0.01 or cell.top > BODY_TOP or cell.top - cell.height < BODY_BOTTOM - 0.01 for cell in cells):
            raise ValueError("Panel presentation exceeds its A3 paper body")
        result.append(PanelPage(page.sheet_id, page.title, tuple(cells), page.kind))
    return PanelPresentation(PANEL_PROFILE, str(model["model_hash"]), tuple(result))
