"""Shared hash/count validation for frozen electrical topology evidence."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, SupportsFloat, SupportsIndex

from typing_extensions import Buffer
from app.services.generators.panel_workbook_registry import read_panel_registry


def check_electrical_topology_proof(
    manifest: dict[str, Any],
    bundle: dict[str, bytes],
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], list[str]]:
    registry = manifest.get("electrical_topology")
    if registry is None:
        return None, [], []
    if not isinstance(registry, dict):
        return None, [{"check": "electrical_topology_registry", "pass": False}], [
            "Electrical topology proof registry must be an object",
        ]

    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    proof_path = str(registry.get("proof") or "")
    proof_bytes = bundle.get(proof_path)
    proof_exists = bool(proof_path and proof_bytes is not None)
    checks.append({"check": "electrical_topology_proof_exists", "path": proof_path, "pass": proof_exists})
    if not proof_exists or proof_bytes is None:
        return None, checks, ["Electrical topology proof is missing from ZIP"]

    hash_ok = hashlib.sha256(proof_bytes).hexdigest() == str(registry.get("sha256") or "")
    checks.append({"check": "electrical_topology_proof_hash", "pass": hash_ok})
    if not hash_ok:
        errors.append("Electrical topology proof hash mismatch")
    try:
        payload = json.loads(proof_bytes)
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
        checks.append({"check": "electrical_topology_proof_json", "pass": False})
        return None, checks, [*errors, f"Electrical topology proof is invalid JSON: {exc}"]
    if not isinstance(payload, dict):
        checks.append({"check": "electrical_topology_proof_json", "pass": False})
        return None, checks, [*errors, "Electrical topology proof payload must be an object"]
    checks.append({"check": "electrical_topology_proof_json", "pass": True})

    hash_payload = dict(payload)
    supplied_model_hash = str(hash_payload.pop("model_hash", ""))
    hash_payload.pop("counts", None)
    recomputed_model_hash = hashlib.sha256(json.dumps(
        hash_payload, sort_keys=True, default=str, separators=(",", ":"),
    ).encode("utf-8")).hexdigest()
    model_hash_ok = (
        bool(supplied_model_hash)
        and supplied_model_hash == recomputed_model_hash
        and supplied_model_hash == str(registry.get("model_hash") or "")
    )
    checks.append({"check": "electrical_topology_model_hash", "pass": model_hash_ok})
    if not model_hash_ok:
        errors.append("Electrical topology semantic model hash mismatch")

    devices = payload.get("devices")
    connections = payload.get("connections")
    counts_ok = (
        isinstance(devices, list) and isinstance(connections, list)
        and type(registry.get("device_count")) is int
        and type(registry.get("connection_count")) is int
        and len(devices) == registry["device_count"]
        and len(connections) == registry["connection_count"]
    )
    checks.append({"check": "electrical_topology_counts", "pass": counts_ok})
    if not counts_ok:
        errors.append("Electrical topology device/connection counts mismatch")
    # A consumer must never derive optional-equipment absence from corrupt proof.
    return (None if errors else payload), checks, errors


def check_rendered_panel_source(document: Any, model: dict[str, Any]) -> list[str]:
    """Compare actual exported cell text to frozen source, not layout output."""
    cells: dict[tuple[str, str], list[tuple[Any, str]]] = {}
    label_versions: set[str] = set()
    for entity in document.modelspace().query("MTEXT"):
        try:
            data = dict(str(tag.value).split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                        if tag.code == 1000 and "=" in str(tag.value))
        except ValueError:
            continue
        field = data.get("schedule_field")
        if not field:
            continue
        if field == "header_capacity":
            label_versions.add(data.get("panel_labels", "legacy"))
        text = " ".join(entity.plain_text().split())
        cells.setdefault((data.get("circuit_id", ""), field), []).append((entity.dxf.insert.y, text))
    if len(label_versions) > 1 or not label_versions <= {"legacy", "en/1", "th/1"}:
        return ["Inconsistent or unknown CAD panel label version"]
    return _check_panel_cell_source(
        cells, model, localized=label_versions == {"th/1"}, plotted=label_versions == {"en/1"},
    ) + _check_panel_cell_placement(document)


def _panel_centred_field(field: str) -> bool:
    """Reviewer-owned semantic columns; never import the compositor policy."""
    return (field in {"main_poles", "main_breaker_a", "main_ic_ka", "main_conduit_size_mm", "main_load_va",
                      "connected_load_va", "demand_load_va", "main_current_a", "main_breaker_a"}
            or field.startswith("main_slot_") and field not in {"main_slot_0", "main_slot_13"}
            or field.startswith("main_phase_")
            or field.startswith(("phase_", "classification_", "demand_classification_")) and not field.endswith("_label"))


def _check_panel_cell_placement(document: Any) -> list[str]:
    """Read actual grid vertices and MTEXT layout, independent of emitted zone tags."""
    from ezdxf.tools.text_size import mtext_size

    def data(entity: Any) -> dict[str, str]:
        if not entity.has_xdata("SCAFFOLD"):
            return {}
        return dict(str(tag.value).split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                    if tag.code == 1000 and "=" in str(tag.value))

    grids: dict[tuple[str, str, str], list[tuple[float, float, float, float]]] = {}
    errors = []
    for border in document.modelspace().query("LWPOLYLINE"):
        tags = data(border)
        if not tags.get("schedule_field"):
            continue
        points = list(border.get_points("xy"))
        if not border.closed or len(points) != 4:
            errors.append(f"CAD_CELL_GRID_INVALID: {tags.get('cad_sheet_id')}/{tags.get('schedule_field')}")
            continue
        xs, ys = [point[0] for point in points], [point[1] for point in points]
        key = (tags.get("cad_sheet_id", ""), tags.get("circuit_id", ""), tags.get("schedule_field", ""))
        grids.setdefault(key, []).append((min(xs), min(ys), max(xs), max(ys)))
    for entity in document.modelspace().query("MTEXT"):
        tags = data(entity)
        field = tags.get("schedule_field", "")
        if not field:
            continue
        key = (tags.get("cad_sheet_id", ""), tags.get("circuit_id", ""), field)
        identity = "/".join(key)
        matches = [box for box in grids.get(key, [])
                   if box[0] <= entity.dxf.insert.x <= box[2] and box[1] <= entity.dxf.insert.y <= box[3]]
        if len(matches) != 1:
            errors.append(f"CAD_CELL_GRID_INVALID: {identity}: expected one containing logical cell, observed {len(matches)}")
            continue
        x0, y0, x1, y1 = matches[0]
        if _panel_centred_field(field):
            dx, dy = entity.dxf.insert.x - (x0 + x1) / 2, entity.dxf.insert.y - (y0 + y1) / 2
            if (entity.dxf.attachment_point != 5 or r"\pxqc;" not in entity.text
                    or abs(dx) > 50 or abs(dy) > 50):
                errors.append(f"CAD_CELL_ALIGNMENT: {identity}: centre delta {dx / 100:.3f},{dy / 100:.3f} paper mm; limit 0.5")
        measured = mtext_size(entity)
        if measured.total_width > x1 - x0 - 200 + .01 or measured.total_height > y1 - y0 - 200 + .01:
            errors.append(f"CAD_TEXT_CLIPPED: {identity}: measured text exceeds actual inset grid")
        if float(entity.dxf.char_height) < 250 - .01:
            errors.append(f"CAD_TEXT_TOO_SMALL: {identity}")
    for sheet_id in {key[0] for key in grids}:
        body = [box for (sheet, cid, field), boxes in grids.items()
                if sheet == sheet_id and cid and field.startswith("main_") for box in boxes]
        summaries = [box for (sheet, _cid, field), boxes in grids.items()
                     if sheet == sheet_id and (field == "feeder" or field.startswith(("phase_", "classification_")))
                     for box in boxes]
        if body and summaries:
            gap = (min(box[1] for box in body) - max(box[3] for box in summaries)) / 100
            if gap < -.01 or gap > 2.1:
                errors.append(f"CAD_PANEL_BODY_GAP: {sheet_id}: summary gap {gap:.3f} paper mm; limit 2.1")
    return errors


def check_workbook_panel_source(workbook: Any, model: dict[str, Any]) -> list[str]:
    """Read actual visible cells and formulas; the index is a locator, not truth."""
    try:
        index = read_panel_registry(workbook)
    except (KeyError, TypeError, ValueError):
        return ["Panel workbook presentation registry missing or invalid"]
    errors: list[str] = []
    if index.get("source_model_hash") != model["model_hash"]:
        errors.append("Panel workbook source hash differs")
    if index.get("adapter_profile") != "XLSX-ARIAL-CELLS-COURIER10-A3/4":
        errors.append("Panel workbook physical adapter profile differs")
    if workbook._fonts[0].name != "Courier New" or workbook._fonts[0].sz != 10:
        errors.append("CAD_PRINT_METRIC: workbook Normal font metric differs")
    support = {"PER-ROOM-LOAD", "DEMAND-CALC", "VD-DETAIL", "COMPLIANCE"}
    allowed_sheets = support | {page.get("sheet_name") for page in index.get("pages", [])}
    if {sheet.title for sheet in workbook if sheet.sheet_state == "visible"} != allowed_sheets:
        errors.append("Panel workbook has missing or unexpected visible worksheets")
    for name in support:
        if name not in workbook.sheetnames:
            errors.append(f"Panel support worksheet missing: {name}")
            continue
        sheet = workbook[name]
        if f"{model['phase_count']}-PHASE" not in str(sheet['A1'].value):
            errors.append(f"Panel support phase title differs: {name}")
        if (str(sheet.page_setup.paperSize) != str(sheet.PAPERSIZE_A3)
                or sheet.page_setup.scale != 100 or sheet.sheet_properties.pageSetUpPr.fitToPage):
            errors.append(f"Panel support print scaling differs: {name}")
        if any(cell.value is not None and (cell.font.sz is None or cell.font.sz < 12
                   or cell.alignment.shrink_to_fit) for row in sheet for cell in row):
            errors.append(f"Panel support text is unreadable: {name}")
        for row in sheet.iter_rows(min_row=4):
            for cell in row:
                if isinstance(cell.value, (int, float)) or cell.data_type == "f":
                    if cell.alignment.horizontal != "center" or cell.alignment.vertical != "center" or cell.alignment.wrap_text:
                        errors.append(f"CAD_CELL_ALIGNMENT: workbook/{name}/{cell.coordinate}: numeric value not centred")
    cells: dict[tuple[str, str], list[tuple[float, str]]] = {}
    seen: set[tuple[str, str]] = set()
    for page in index.get("pages", []):
        if page.get("sheet_name") not in workbook.sheetnames:
            errors.append("Panel workbook page is missing")
            continue
        sheet = workbook[page["sheet_name"]]
        if sheet.sheet_state != "visible":
            errors.append("Panel workbook page is hidden")
        if str(sheet.page_setup.paperSize) != str(sheet.PAPERSIZE_A3) or sheet.page_setup.scale != 100 or sheet.sheet_properties.pageSetUpPr.fitToPage:
            errors.append("Panel workbook physical print profile differs")
        allowed_addresses = {record["address"] for record in page.get("cells", [])} | set(page.get("notes", []))
        for row in sheet:
            if any(cell.value is not None and cell.coordinate not in allowed_addresses for cell in row):
                errors.append("Panel workbook has unindexed visible content")
                break
        for record in page.get("cells", []):
            address = record["address"]
            if (sheet.title, address) in seen:
                errors.append("Panel workbook cell locator is duplicated")
            seen.add((sheet.title, address))
            target = sheet[address]
            field, cid = record["field"], record["circuit_id"]
            if _panel_centred_field(field) and target.value is not None and str(target.value).strip():
                if target.alignment.horizontal != "center" or target.alignment.vertical != "center":
                    errors.append(f"CAD_CELL_ALIGNMENT: workbook/{sheet.title}/{cid}/{field}: numeric cell not centred")
                if (isinstance(target.value, (int, float)) or target.data_type == "f") and target.alignment.wrap_text:
                    errors.append(f"CAD_TEXT_CLIPPED: workbook/{sheet.title}/{cid}/{field}: numeric cell wraps")
            if sheet.row_dimensions[target.row].hidden or sheet.column_dimensions[target.column_letter].hidden:
                errors.append("Panel workbook source cell is hidden")
            value = target.value
            if target.data_type == "f":
                column = {"connected_load_va": "E", "demand_load_va": "G"}.get(field)
                expected = f"=SUM('PER-ROOM-LOAD'!{column}4:{column}{len(model['circuits']) + 3})"
                if column is None or value != expected:
                    errors.append(f"Panel workbook formula differs: {field}")
                    value = "INVALID FORMULA"
                else:
                    source_values = [workbook["PER-ROOM-LOAD"].cell(row, 5 if column == "E" else 7).value
                                     for row in range(4, len(model["circuits"]) + 4)]
                    if not all(isinstance(number, (int, float)) for number in source_values):
                        errors.append("Panel workbook formula source is not numeric")
                        value = "INVALID SOURCE"
                    else:
                        value = sum(source_values)
            y = -sum(sheet.row_dimensions[row].height or sheet.sheet_format.defaultRowHeight
                     for row in range(1, target.row))
            if isinstance(value, (int, float)) and _panel_centred_field(field):
                rounded = f"{value:.2f}".rstrip("0").rstrip(".")
                decimal_places = len(rounded.partition(".")[2])
                expected_format = "0" + ("." + "0" * decimal_places if decimal_places else "")
                unit = ""
                if field == "main_conduit_size_mm":
                    unit = " mm"
                elif field in {"connected_load_va", "demand_load_va"} or field.startswith(("classification_", "demand_classification_")):
                    unit = " VA"
                elif not cid and field in {"main_current_a", "main_breaker_a"}:
                    unit = " A"
                expected_format += f'"{unit}"' if unit else ""
                expected_format += "_ "  # /4 reserves exactly one space width.
                if target.number_format != expected_format:
                    errors.append(f"CAD_NUMERIC_DISPLAY: workbook/{sheet.title}/{cid}/{field}: "
                                  f"expected {expected_format!r}, observed {target.number_format!r}")
            text = " ".join(str(value if value is not None else "").split())
            cells.setdefault((cid, field), []).append((y, text))
    try:
        room = workbook["PER-ROOM-LOAD"]
        phases = ["L1"] if model["phase_count"] == 1 else ["A", "B", "C"]
        headers = [cell.value for cell in room[3]]
        if [value for value in headers if isinstance(value, str) and value.endswith(" Demand VA")] != [f"{p} Demand VA" for p in phases]:
            errors.append("Panel support phase columns differ from source service")
        for row, circuit in enumerate(model["circuits"], 4):
            active = [phase for phase, va in circuit["phase_columns"].items() if va > 0]
            for support_column, phase in enumerate(phases, 13):
                expected_allocation = circuit["demand_load_va"] / len(active) if phase in active else 0.0
                value = room.cell(row, support_column).value
                if not isinstance(value, (int, float)) or abs(value - expected_allocation) > 0.005:
                    errors.append(f"Panel support phase allocation differs: {circuit['circuit_id']}/{phase}")
            for source_column, field in ((1, "circuit_id"), (4, "description"), (5, "load_va"), (7, "demand_load_va"),
                                  (8, "phase"), (9, "current_a"), (10, "breaker_a"), (11, "wire_size_mm2"), (12, "conduit_size_mm")):
                if room.cell(row, source_column).value != circuit[field]:
                    errors.append(f"Panel workbook calculation source differs: {circuit['circuit_id']}/{field}")
    except (KeyError, TypeError):
        errors.append("Panel workbook calculation source is missing")
    # Historical workbooks and CAD retain the original machine vocabulary.
    localized = any(row[0] == "load_labels" and row[1] == "th/1"
                    for row in workbook["metadata"].iter_rows(values_only=True))
    return errors + _check_panel_cell_source(cells, model, localized=localized)


def _check_panel_cell_source(
    cells: dict[tuple[str, str], list[tuple[float, str]]], model: dict[str, Any], *, localized: bool = False,
    plotted: bool = False,
) -> list[str]:
    from app.services.generators.electrical_panel_presentation import panel_source_label

    pending = "รอวิศวกรระบุ" if localized else "NEEDS ENGINEER INPUT"
    errors: list[str] = []

    def exact(circuit_id: str, field: str, expected: object) -> None:
        values = [text for _, text in cells.get((circuit_id, field), [])]
        if values != [" ".join(str(expected).split())]:
            errors.append(f"Panel rendered field differs: {circuit_id}/{field}")

    def numeric(circuit_id: str, field: str, expected: object) -> None:
        values = [text for _, text in cells.get((circuit_id, field), [])]
        try:
            if not isinstance(expected, (str, Buffer, SupportsFloat, SupportsIndex)):
                raise TypeError("unsupported numeric source")
            number = float(re.findall(r"[-+]?[0-9]+(?:\.[0-9]+)?", values[0])[-1])
            valid = len(values) == 1 and abs(number - float(expected)) <= 0.005001
        except (ValueError, TypeError, IndexError):
            valid = False
        if not valid:
            errors.append(f"Panel rendered numeric field differs: {circuit_id}/{field}")

    if not cells:
        return ["Panel reference template cells are missing"]
    actual_ids = {cid for cid, _field in cells if cid}
    expected_ids = {circuit["circuit_id"] for circuit in model["circuits"]}
    if actual_ids != expected_ids:
        errors.append("Panel rendered circuit ID set differs from source")
    capacity_values = [text for _, text in cells.get(("", "header_capacity"), [])]
    capacity = model.get("panel_basis", {})
    capacity_fields = ("usable_ways", "module_capacity")
    capacity_pending = any(capacity.get(field, {}).get("value") is None for field in capacity_fields)
    if not capacity_values:
        errors.append("Panel capacity header missing")
    for value in capacity_values:
        parts = value.split(" / ")
        if len(parts) != 3 or parts[0] != f"{len(expected_ids)} circuits":
            errors.append("Panel actual circuit-count header differs")
            continue
        for part, name, unit in zip(parts[1:], capacity_fields, ("ways", "modules"), strict=True):
            source = capacity.get(name, {})
            if capacity_pending:
                prefix = f"{unit.capitalize()}: "
                if not part.startswith(prefix):
                    errors.append(f"Panel capacity header lacks field label: {name}")
                    continue
                part = part.removeprefix(prefix)
            if source.get("value") is None:
                valid = part == pending
            else:
                match = re.match(r"([0-9]+) " + unit + r" \[(.+)\]$", part)
                status = source["source_status"]
                label = panel_source_label(status) if localized else status.replace("_", " ").upper() if plotted else status
                valid = match is not None and int(match[1]) == source["value"] and match[2] == label
            if not valid:
                errors.append(f"Panel capacity header differs: {name}")
    for name in ("bus_rating_a", "main_ic_ka"):
        source = model.get("panel_basis", {}).get(name, {})
        values = [text for _, text in cells.get(("", "header_" + name), [])]
        if not values:
            errors.append(f"Panel basis header missing: {name}")
        for value in values:
            if source.get("value") is None:
                valid = value == pending
            else:
                match = re.match(r"([-+0-9.]+)\s+", value)
                valid = match is not None and abs(float(match[1]) - float(source["value"])) <= 0.005001
            if not valid:
                errors.append(f"Panel basis header differs: {name}")
    for name in ("connected_load_va", "demand_load_va", "main_current_a", "main_breaker_a"):
        numeric("", name, model[name])
    for field, label in (("connected_load_va", "CONNECTED"), ("demand_load_va", "DEMAND"),
                         ("main_current_a", "MAIN DEMAND CURRENT"), ("main_breaker_a", "MAIN BREAKER")):
        exact("", field + "_label", label)
    if model["phase_count"] == 3:
        for name in ("phase_totals_va", "phase_currents_a", "phase_demand_totals_va", "phase_demand_currents_a"):
            for phase in ("A", "B", "C"):
                numeric("", name + "_" + phase, model[name][phase])
    for key, expected in model["load_classification"].items():
        exact("", "classification_" + key + "_label", key if model["phase_count"] == 1 else key + " / connected, demand")
        numeric("", "classification_" + key, expected)
        if model["phase_count"] == 3:
            numeric("", "demand_classification_" + key, model["demand_load_classification"][key])
    layout = model.get("panel_layout", {})
    ways = {way["slot"]: way for way in layout.get("ways", [])}
    for circuit in model["circuits"]:
        cid = circuit["circuit_id"]
        protection = str(circuit.get("rcd_type") or "").strip()
        breaker_type = (
            protection if circuit["requires_rcd"] and re.match(r"RCBO(?:\s|$)", protection, re.I)
            else circuit["breaker_type"]
        )
        details = cells.get((cid, "protective_detail"), [])
        if len(details) != 1 or not details[0][1].startswith(" ".join(f"{cid} - {circuit['description']}".split())):
            errors.append(f"Panel detail identity missing or differs: {cid}")
        else:
            text = details[0][1]
            for field, prefix, unit in (("load_va", "Connected", "VA"), ("demand_load_va", "demand", "VA"),
                                        ("current_a", "current", "A"), ("breaker_a", breaker_type, "A"),
                                        ("ic_ka", "IC", "kA"), ("route_length_m", "Route", "m"),
                                        ("voltage_drop_pct", "VD", "%")):
                if circuit.get(field) is None:
                    continue
                match = re.search(re.escape(prefix) + r"\s+([-+0-9.]+)\s*" + re.escape(unit), text)
                if not match or abs(float(match[1]) - float(circuit[field])) > 0.005001:
                    errors.append(f"Panel detail value differs: {cid}/{field}")
            for expected in (circuit["wire_label"], circuit["conduit_label"], f"{circuit['poles']}P",
                             f"{circuit['conductor_count']} conductors", f"Phase {circuit['phase']} /",
                             "RCD REQUIRED;" if circuit["requires_rcd"] else "RCD NOT REQUIRED"):
                if " ".join(str(expected).split()) not in text:
                    errors.append(f"Panel detail protection/cable differs: {cid}/{expected}")
        if model["phase_count"] == 1:
            exact(cid, "main_breaker_type", breaker_type)
            for field in ("circuit_id", "description", "wire_label"):
                exact(cid, "main_" + field, circuit[field])
            for field in ("poles", "breaker_a", "ic_ka", "conduit_size_mm", "load_va"):
                numeric(cid, "main_" + field, circuit[field])
        elif layout.get("layout_kind") == "hip_din_4x18" or set(layout.get("circuit_slots", {})) != expected_ids:
            exact(cid, "main_breaker_type", breaker_type)
            for field in ("circuit_id", "description", "wire_label"):
                exact(cid, "main_" + field, circuit[field])
            for field in ("poles", "breaker_a", "ic_ka"):
                numeric(cid, "main_" + field, circuit[field])
            for phase in ("A", "B", "C"):
                numeric(cid, "main_phase_" + phase, circuit["phase_columns"][phase])
            slots = layout.get("circuit_slots", {}).get(cid, [])
            exact(cid, "main_way_assignment", ", ".join(str(slot) for slot in slots) or ("รอข้อมูล" if localized else "NEEDS INPUT"))
        else:
            slots = layout.get("circuit_slots", {}).get(cid, [])
            if slots:
                odd_device = ways[slots[0]]["side"] == "odd"
                actual_slots = [text for _, text in cells.get((cid, "main_slot_3" if odd_device else "main_slot_10"), [])]
                if sorted(actual_slots) != sorted(str(slot) for slot in slots):
                    errors.append(f"Panel physical slot inventory differs: {cid}")
                exact(cid, "main_slot_0" if odd_device else "main_slot_13", f"{circuit['description']} {cid}")
                numeric(cid, "main_slot_1" if odd_device else "main_slot_12", circuit["breaker_a"])
                numeric(cid, "main_slot_2" if odd_device else "main_slot_11", circuit["poles"])
            for index, slot in enumerate(layout.get("circuit_slots", {}).get(cid, [])):
                way = ways[slot]
                odd = way["side"] == "odd"
                field = "main_slot_3" if odd else "main_slot_10"
                matches = [(entity, text) for entity, text in cells.get((cid, field), []) if text == str(slot)]
                if len(matches) != 1:
                    errors.append(f"Panel physical slot differs: {cid}/{slot}")
                    continue
                row_y = matches[0][0]
                expected_pole_cells: dict[int, str] = {}
                if way["phase"] in ("A", "B", "C"):
                    column = 4 + ("A", "B", "C").index(way["phase"]) * 2 + (0 if odd else 1)
                    expected_pole_cells[column] = str(float(circuit["phase_columns"][way["phase"]])).removesuffix(".0")
                for column, value in expected_pole_cells.items():
                    actual = [text for y, text in cells.get((cid, f"main_slot_{column}"), []) if abs(y - row_y) < 0.01]
                    try:
                        valid = len(actual) == 1 and abs(float(actual[0]) - float(value)) <= 0.005001
                    except ValueError:
                        valid = False
                    if not valid:
                        errors.append(f"Panel physical pole cell differs: {cid}/{slot}/{column}")
    return errors


def check_panel_schedule_proof(
    manifest: dict[str, Any], bundle: dict[str, bytes], topology: dict[str, Any] | None,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], list[str]]:
    """Bind full panel source to bytes and its sibling electrical topology."""
    registry = manifest.get("panel_schedule")
    if registry is None:
        if topology is not None and "panel_basis" in topology:
            return None, [{"check": "panel_schedule_registry", "pass": False}], ["Panel schedule registry is missing from a current electrical package"]
        return None, [], []  # Historical packages predate the additive registry.
    checks: list[dict[str, Any]] = []
    if not isinstance(registry, dict):
        return None, [{"check": "panel_schedule_registry", "pass": False}], ["Panel schedule registry must be an object"]
    content = bundle.get(str(registry.get("proof") or ""))
    hash_ok = content is not None and hashlib.sha256(content).hexdigest() == registry.get("sha256")
    checks.append({"check": "panel_schedule_proof_hash", "pass": hash_ok})
    if not hash_ok:
        return None, checks, ["Panel schedule proof is missing or its byte hash differs"]
    assert content is not None
    try:
        payload = json.loads(content)
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError):
        return None, [*checks, {"check": "panel_schedule_proof_json", "pass": False}], ["Panel schedule proof JSON is invalid"]
    if not isinstance(payload, dict):
        return None, [*checks, {"check": "panel_schedule_proof_json", "pass": False}], ["Panel schedule proof must be an object"]
    base = dict(payload)
    model_hash = base.pop("model_hash", None)
    base.pop("counts", None)
    recomputed = hashlib.sha256(json.dumps(base, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    model_ok = model_hash == registry.get("model_hash") == recomputed
    checks.append({"check": "panel_schedule_model_hash", "pass": model_ok})
    circuits = payload.get("circuits")
    count_ok = isinstance(circuits, list) and type(registry.get("circuit_count")) is int and len(circuits) == registry["circuit_count"]
    checks.append({"check": "panel_schedule_circuit_count", "pass": count_ok})
    parity = topology is not None and all(payload.get(name) == topology.get(name) for name in (
        "circuits", "service_equipment", "panel_basis", "panel_layout", "phase_count",
        "panel_id", "connected_load_va", "demand_load_va", "main_breaker_a", "main_current_a",
        "main_current_basis", "phase_demand_totals_va", "phase_demand_currents_a",
    ))
    checks.append({"check": "panel_schedule_topology_source_parity", "pass": parity})
    errors = []
    if not model_ok:
        errors.append("Panel schedule semantic model hash differs")
    if not count_ok:
        errors.append("Panel schedule circuit count differs")
    if not parity:
        errors.append("Panel schedule source fields differ from topology proof")
    return (None if errors else payload), checks, errors
