"""Actual SLD PDF source-row, embedded-font and schematic-port readers."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import hashlib
import io
import json
import math
import zipfile
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont
import pymupdf
import ezdxf
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from app.services.generators.base import GeneratorInput
from app.services.generators.electrical_models import ElectricalTopologyModel, build_electrical_models
from app.services.generators.electrical_symbol_registry import get_electrical_symbol
from app.services.generators.sld_generator import SLDGenerator
from app.services.generators.cad_rendered_drafting_gate import _sld_geometry_metrics
from app.services.generators.electrical_model_proof import check_rendered_panel_source
from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.cad_truth_gate import verify_cad_package_truth


MM_PER_POINT = 25.4 / 72


def expected_sld_summary_notes(topology: ElectricalTopologyModel) -> dict[str, str]:
    """Independent raw-field expectations; never read the renderer's note property."""
    values = {
        "grounding.system": f"System: {topology.grounding['system']}",
        "grounding.earth_bar": f"Earth bar: {topology.grounding['earth_bar']}",
        "grounding.earth_electrode": f"Electrode: {topology.grounding['earth_electrode']}",
        "grounding.earth_resistance_ohm": f"Target: <= {topology.grounding['earth_resistance_ohm']:g} ohm",
        "grounding.elcb_rcd": topology.grounding["elcb_rcd"],
        "demand_load_va": f"Demand: {topology.demand_load_va:g} VA",
        "connected_load_va": f"Connected: {topology.connected_load_va:g} VA",
    }
    for field, label in (("demand_power_kw", "Demand"), ("connected_power_kw", "Connected")):
        value = getattr(topology, field)
        if value is not None:
            values[field] = f"{label} real power: {value:g} kW"
    return values


def _normalize_note(value: str) -> str:
    return "".join(character for character in value.casefold() if character.isalnum())


def verify_sld_summary_pdf(document, topology: ElectricalTopologyModel) -> list[dict[str, Any]]:
    eligible = []
    for page in document:
        content = page.get_text()
        if "SLD Grounding / Protection Continuation" in content:
            note_region = pymupdf.Rect(24 / MM_PER_POINT, 48 / MM_PER_POINT,
                                       page.rect.width - 24 / MM_PER_POINT, page.rect.height - 50 / MM_PER_POINT)
        elif "SCAFFOLD - SINGLE LINE DIAGRAM" in content:
            heading, = [span for span in spans(page) if span['text'] == "Grounding / Protection"]
            outlines = [item[1] for path in page.get_drawings() for item in path['items']
                        if item[0] == 're' and item[1].contains(pymupdf.Point(heading['origin']))]
            assert outlines, "SLD_SUMMARY_PDF_GROUNDING_BOX_MISSING"
            note_region = min(outlines, key=lambda rect: rect.get_area())
        else:
            continue
        ratios = embedded_cap_ratios(document, page)
        visible_traces = [trace for trace in page.get_texttrace()
                          if trace["type"] in {0, 1} and trace["opacity"] > 0]
        for span in spans(page):
            ratio = ratios.get(span["font"].split("+")[-1], 0.)
            visible = any(pymupdf.Rect(trace["bbox"]).intersects(pymupdf.Rect(span["bbox"]))
                          and trace["font"].split("+")[-1] == span["font"].split("+")[-1]
                          for trace in visible_traces)
            if (visible and span.get("color") != 0xFFFFFF and span.get("alpha", 255) > 0
                    and span["size"] * ratio * MM_PER_POINT + 1e-7 >= 2.5
                    and page.rect.contains(pymupdf.Rect(span["bbox"]))
                    and note_region.contains(pymupdf.Rect(span["bbox"]))):
                eligible.append(span["text"])
    text = _normalize_note(" ".join(eligible))
    result = []
    for field, message in expected_sld_summary_notes(topology).items():
        assert _normalize_note(message) in text, ("SLD_SUMMARY_PDF_MISSING_OR_UNREADABLE", field, message)
        result.append({"field": field, "message": message, "readable_inside_page": True})
    return result


def verify_sld_summary_cad(document, topology: ElectricalTopologyModel, entities, *, scale: float,
                           viewport=None) -> list[dict[str, Any]]:
    from ezdxf import bbox
    notes = [entity for entity in entities if entity.dxftype() == "MTEXT"
             and entity.has_xdata("SCAFFOLD")
             and any(tag.value == "E_SLD_NOTE" for tag in entity.get_xdata("SCAFFOLD"))]
    assert len(notes) == 1, "SLD_SUMMARY_CAD_NOTE_INVENTORY"
    note = notes[0]
    layer = document.layers.get(note.dxf.layer)
    assert not layer.is_off() and not layer.is_frozen() and layer.dxf.get("plot", 1), "SLD_SUMMARY_CAD_HIDDEN_LAYER"
    assert note.dxf.get("true_color", layer.dxf.get("true_color", -1)) != 0xFFFFFF, "SLD_SUMMARY_CAD_WHITE"
    assert note.dxf.get("color", 256) != 255 and layer.dxf.color != 255, "SLD_SUMMARY_CAD_WHITE"
    assert not note.dxf.get("invisible", 0) and note.transparency < .98 and layer.transparency < .98, "SLD_SUMMARY_CAD_INVISIBLE"
    assert math.isfinite(scale) and scale > 0 and note.dxf.char_height / scale >= 2.5, "SLD_SUMMARY_CAD_TINY"
    measured = bbox.extents([note], fast=False)
    assert measured.has_data
    if viewport is not None:
        center = viewport.dxf.view_center_point
        height = float(viewport.dxf.view_height)
        width = height * float(viewport.dxf.width) / float(viewport.dxf.height)
        assert (measured.extmin.x >= center.x - width / 2 - 1e-6
                and measured.extmax.x <= center.x + width / 2 + 1e-6
                and measured.extmin.y >= center.y - height / 2 - 1e-6
                and measured.extmax.y <= center.y + height / 2 + 1e-6), "SLD_SUMMARY_CAD_CLIPPED"
    text = _normalize_note(note.plain_text())
    result = []
    for field, message in expected_sld_summary_notes(topology).items():
        assert _normalize_note(message) in text, ("SLD_SUMMARY_CAD_MISSING_FIELD", field, message)
        result.append({"field": field, "message": message, "paper_char_height_mm": note.dxf.char_height / scale})
    return result


def verify_downloaded_cad_sld_parity(content: bytes, topology: ElectricalTopologyModel) -> dict[str, Any]:
    """Read real CAD ink/cells/ports as well as its hash-protected source graph."""
    truth = verify_cad_package_truth(content)
    assert truth['verdict'] == 'PASS', ('SLD_CAD_PACKAGE_SOURCE_TRUTH_FAILED', truth['errors'])
    font = verify_cad_font_package(content)
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest['cad_package_contract']['delivery_status'] == 'DISCIPLINE_PACKAGE_TRUTH_VERIFIED_NEEDS_DRAFTING_NATIVE_HUMAN_LIVE', (
            'SLD_CAD_PACKAGE_DECLARED_TRUTH_FAILED', manifest['cad_package_contract']['delivery_status'])
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        raw_topology = archive.read(manifest["electrical_topology"]["proof"])
        raw_panel = archive.read(manifest["panel_schedule"]["proof"])
        assert hashlib.sha256(raw_topology).hexdigest() == manifest["electrical_topology"]["sha256"]
        assert hashlib.sha256(raw_panel).hexdigest() == manifest["panel_schedule"]["sha256"]
        assert json.loads(raw_topology) == topology.to_payload(), "SLD_CAD_PDF_SOURCE_GRAPH_DIFFERS"
        panel = json.loads(raw_panel)
        assert panel["circuits"] == [asdict(circuit) for circuit in topology.circuits]
        electrical = next(row for row in contract["files"] if row["discipline"] == "electrical")
        document = ezdxf.read(io.StringIO(archive.read(electrical["file_name"]).decode("utf-8-sig")))
    def data(entity) -> dict[str, str]:
        if not entity.has_xdata("SCAFFOLD"):
            return {}
        return dict(str(tag.value).split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                    if tag.code == 1000 and "=" in str(tag.value))
    sld_sheets = [sheet for sheet in electrical["sheets"] if sheet["model_kind"] == "electrical_single_line_diagram"]
    assert len(sld_sheets) == 1
    sheet = sld_sheets[0]
    entities = [entity for entity in document.modelspace() if data(entity).get("cad_sheet_id") == sheet["sheet_id"]]
    symbols = [entity for entity in entities if entity.dxftype() == "INSERT" and data(entity).get("topology_device_id")]
    assert Counter(data(entity)["topology_device_id"] for entity in symbols) == Counter({device.device_id: 1 for device in topology.devices})
    expected_types = {device.device_id: device.semantic_type for device in topology.devices}
    assert all(data(entity)["semantic_type"] == expected_types[data(entity)["topology_device_id"]] for entity in symbols)
    connections = [data(entity) for entity in entities if data(entity).get("connection_id")]
    assert Counter(row["connection_id"] for row in connections) == Counter({edge.connection_id: 1 for edge in topology.connections})
    expected_edges = {edge.connection_id: edge for edge in topology.connections}
    for row in connections:
        edge = expected_edges[row["connection_id"]]
        for field in ("from_device_id", "from_port", "to_device_id", "to_port", "line_style"):
            assert row[field] == getattr(edge, field), (edge.connection_id, field)
    checks = _sld_geometry_metrics(document, entities, sheet)
    assert checks["sld_symbol_count"] == len(topology.devices)
    assert checks["sld_connection_count"] == len(topology.connections)
    for field in ("sld_missing_label_count", "sld_empty_symbol_definition_count",
                  "sld_invalid_symbol_recipe_count", "sld_disconnected_connection_count"):
        assert checks[field] == 0, (field, checks)
    cell_errors = check_rendered_panel_source(document, panel)
    assert cell_errors == [], cell_errors
    text = " ".join(entity.plain_text() for entity in document.modelspace().query("TEXT MTEXT"))
    def normalize(value: str) -> str:
        return "".join(character for character in value.casefold() if character.isalnum())
    for message in topology.solar_limitation_messages:
        assert normalize(message) in normalize(text), ("SLD_CAD_PDF_LIMITATION_MISSING", message)
    viewport, = [entity for entity in document.layout(sheet["sheet_id"]).query("VIEWPORT") if entity.dxf.id > 1]
    summary = verify_sld_summary_cad(document, topology, entities,
        scale=float(viewport.dxf.view_height) / float(viewport.dxf.height), viewport=viewport)
    return {"scope": "ACTUAL_DOWNLOADED_CAD_E601_AND_E602_NOT_NATIVE_OR_CLOUD",
            "lineage": {key: manifest[key] for key in ("project_id", "spec_id", "design_run_id", "export_id")},
            "model_hash": topology.to_payload()["model_hash"], "circuit_count": len(topology.circuits),
            "font": font,
            "port_checks": checks, "visible_panel_cell_errors": cell_errors,
            "source_summary_notes": summary,
            "package_truth_verdict": truth['verdict'],
            "source_limitation_messages": topology.solar_limitation_messages}


async def render_actual_sld(source: GeneratorInput, directory: Path, *, pdf_bytes: bytes | None = None):
    before = json.dumps(asdict(source), sort_keys=True, default=str)
    topology, _panel = build_electrical_models(source)
    if pdf_bytes is None:
        pdf_bytes = (await SLDGenerator().generate(source)).content
    assert json.dumps(asdict(source), sort_keys=True, default=str) == before
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SLD.pdf").write_bytes(pdf_bytes)
    (directory / "source-input.json").write_text(before, encoding="utf-8")
    (directory / "topology-model.json").write_text(json.dumps(topology.to_payload(), indent=2), encoding="utf-8")
    return pymupdf.open(directory / "SLD.pdf"), topology


def spans(page) -> list[dict[str, Any]]:
    return [span for block in page.get_text("dict")["blocks"] if block["type"] == 0
            for line in block["lines"] for span in line["spans"]]


def detail_rows(page, identities: set[str]) -> list[dict[str, Any]]:
    extracted = spans(page)
    rectangles = [item[1] for drawing in page.get_drawings() if drawing["type"] in {"s", "fs"}
                  and isinstance(drawing["width"], (int, float)) and abs(drawing["width"]-.65) < .001
                  for item in drawing["items"] if item[0] == "re"]
    result = []
    for span in extracted:
        if span["text"] not in identities:
            continue
        matches = [rectangle for rectangle in rectangles if rectangle.contains(pymupdf.Point(span["origin"]))]
        assert len(matches) == 1, ("R16-SLD_DETAIL_GRID", span["text"])
        first = matches[0]
        cells = sorted((rectangle for rectangle in rectangles if abs(rectangle.y0-first.y0) < .01
                        and abs(rectangle.y1-first.y1) < .01 and rectangle.x0 >= first.x0-.01), key=lambda rectangle: rectangle.x0)
        assert len(cells) == 17, ("R16-SLD_DETAIL_GRID_COUNT", span["text"], len(cells))
        values = []
        for cell in cells:
            words = sorted(page.get_text("words", clip=cell), key=lambda word: (word[5], word[6], word[7]))
            values.append(" ".join(word[4] for word in words))
        result.append({"circuit_id": span["text"], "cells": [tuple(cell) for cell in cells], "values": values})
    return result


def _printed_load_type(code: str) -> str:
    """Approved SLD wording, independent of the generator's label formatter."""
    labels = {
        "air_conditioner": "Air conditioner",
        "water_heater": "Water heater",
        "ev_charger": "EV charger",
        "water_pump": "Water pump",
    }
    return labels.get(code, code.replace("_", " "))


def verify_sld_values(document, topology: ElectricalTopologyModel, electrical: dict[str, Any],
                      *, paper_size_mm: tuple[float, float] = (420., 297.)) -> dict[str, Any]:
    for field, raw_field in (("connected_power_kw", "total_connected_w"), ("demand_power_kw", "total_demand_w")):
        raw = electrical.get(raw_field)
        if raw is not None:
            assert isinstance(raw, (int, float)) and not isinstance(raw, bool) and math.isfinite(raw), (
                "SLD_RAW_REAL_POWER_NONFINITE", raw_field, raw)
        expected_kw = round(raw / 1000., 3) if raw is not None else None
        assert getattr(topology, field) == expected_kw, ("SLD_RAW_REAL_POWER_MISMATCH", field, raw_field,
                                                       raw, expected_kw, getattr(topology, field))
    summary = verify_sld_summary_pdf(document, topology)
    source = {row["circuit_id"]: row for row in electrical["circuits"]}
    circuits = {circuit.circuit_id: circuit for circuit in topology.circuits}
    breaker_labels = {}
    assert len(source) == len(electrical["circuits"]) == len(circuits) and set(source) == set(circuits)
    for identity, raw in source.items():
        circuit = circuits[identity]
        for field in ("load_va", "demand_load_va", "breaker_a", "current_a", "phase", "poles", "conductor_count", "ground_wire_mm2"):
            assert getattr(circuit, field) == raw[field], ("R16-SLD_RAW_VALUE", identity, field)
        source_type = str(raw.get("type") or raw.get("load_type") or "general").strip()
        assert circuit.load_type == source_type, ("R16-SLD_RAW_VALUE", identity, "load_type")
        protection = str(raw.get("rcd_type") or "").strip()
        if raw.get("requires_rcd") and protection.upper().split()[:1] == ["RCBO"]:
            breaker_labels[identity] = protection
        else:
            breaker_labels[identity] = "MCCB" if raw["breaker_a"] > 63 else "MCB"
    assert math.isclose(sum(row["load_va"] for row in source.values()), topology.connected_load_va, abs_tol=.005)
    assert math.isclose(sum(row["demand_load_va"] for row in source.values()), topology.demand_load_va, abs_tol=.005)
    diagram, detail, rows = [], [], []
    for index, page in enumerate(document):
        assert abs(page.rect.width*MM_PER_POINT-paper_size_mm[0]) < .01 and abs(page.rect.height*MM_PER_POINT-paper_size_mm[1]) < .01
        content = page.get_text()
        extracted = [span for span in spans(page) if span["text"].strip()]
        if "SCAFFOLD - SINGLE LINE DIAGRAM" in content:
            diagram.extend(span["text"].split(maxsplit=1)[0] for span in extracted
                           if span["text"].split(maxsplit=1)[0] in source)
        elif "SLD Circuit Detail Schedule" in content:
            actual_rows = detail_rows(page, set(source))
            detail.extend(row["circuit_id"] for row in actual_rows)
            for actual in actual_rows:
                circuit = circuits[actual["circuit_id"]]
                expected = [circuit.circuit_id, circuit.description, _printed_load_type(circuit.load_type), circuit.phase,
                    str(circuit.poles), f"{circuit.load_va:g}", f"{circuit.demand_load_va:g}", f"{circuit.current_a:.2f}",
                    f"{breaker_labels[circuit.circuit_id]} {circuit.breaker_a:g}A", f"{circuit.ic_ka:g}", circuit.wire_label,
                    str(circuit.conductor_count), f"{circuit.ground_wire_mm2:g}", circuit.conduit_label,
                    f"{circuit.route_length_m:g}" if circuit.route_length_m is not None else "N/A",
                    f"{circuit.voltage_drop_pct:.2f}" if circuit.voltage_drop_pct is not None else "N/A",
                    circuit.rcd_type if circuit.requires_rcd else "NONE"]
                assert actual["values"] == expected, (
                    "R16-SLD_DETAIL_VALUE", index+1, circuit.circuit_id, expected, actual["values"])
                rows.append({"page": index+1, "circuit_id": circuit.circuit_id, "values": expected})
        elif "SLD Grounding / Protection Continuation" in content:
            assert "Note sheet " in content and f"Panel {topology.panel_id}" in content
        else:
            raise AssertionError(f"R16-SLD_PAGE_UNIDENTIFIED: {index+1}")
    expected_counts = Counter({identity: 1 for identity in source})
    assert Counter(diagram) == expected_counts, ("R16-SLD_DIAGRAM_INVENTORY", diagram, sorted(source))
    assert Counter(detail) == expected_counts, ("R16-SLD_DETAIL_INVENTORY", detail, sorted(source))
    return {"pages": len(document), "circuit_count": len(source), "diagram_ids": diagram, "detail_ids": detail,
            "detail_rows": rows, "source_summary_notes": summary,
            "scope": "PRINTED_NUMERIC_PARITY_NOT_ENGINEERING_SAFETY"}


def embedded_cap_ratios(document, page) -> dict[str, float]:
    ratios = {}
    for xref, _extension, _kind, name, *_rest in page.get_fonts(full=True):
        raw = document.extract_font(xref)[3]
        if raw:
            font = TTFont(io.BytesIO(raw))
            assert "OS/2" in font and getattr(font["OS/2"], "sCapHeight", 0) > 0, "R16-SLD_FONT_CAP_UNPROVEN"
            ratios[name.split("+")[-1]] = float(font["OS/2"].sCapHeight) / float(font["head"].unitsPerEm)
            font.close()
    return ratios


def sld_cap_metrics(document, topology: ElectricalTopologyModel) -> list[dict[str, Any]]:
    identities = {circuit.circuit_id for circuit in topology.circuits}
    descriptions = {circuit.circuit_id: circuit.description for circuit in topology.circuits}
    load_prefixes = {circuit.circuit_id: f"LOAD {circuit.circuit_id} {_printed_load_type(circuit.load_type)} |"
                     for circuit in topology.circuits}
    results = []
    for index, page in enumerate(document):
        font_ratios = embedded_cap_ratios(document, page)
        cell_owners = [(pymupdf.Rect(cell), row["circuit_id"], field)
                       for row in detail_rows(page, identities) for field, cell in enumerate(row["cells"])] if "SLD Circuit Detail Schedule" in page.get_text() else []
        tested_fields: dict[str, set[int]] = {identity: set() for identity in identities}
        for span in spans(page):
            if not span["text"].strip():
                continue
            first = span["text"].split(maxsplit=1)[0]
            if cell_owners:
                matches = [(owner, field) for cell, owner, field in cell_owners if cell.contains(pymupdf.Point(span["origin"]))]
                if not matches:
                    continue
                assert len(matches) == 1
                identity, field = matches[0]
                tested_fields[identity].add(field)
                role = f"detail_cell_{field}"
            else:
                matches = [circuit.circuit_id for circuit in topology.circuits
                           if circuit.circuit_id in span["text"].replace("|", " ").split()
                           or span["text"].startswith(circuit.description+" |")]
                if not matches:
                    continue
                assert len(matches) == 1
                identity = matches[0]
                if first == identity:
                    role = "diagram_breaker"
                elif span["text"].startswith((descriptions[identity]+" |", load_prefixes[identity])):
                    role = "diagram_load"
                else:
                    role = "diagram_rcd"
            if identity not in identities:
                continue
            font_name = span["font"].split("+")[-1]
            assert font_name in font_ratios, ("R16-SLD_FONT_UNPROVEN", font_name)
            results.append({"page": index+1, "circuit_id": identity, "role": role, "text": span["text"], "font": font_name,
                            "font_size_pt": span["size"], "declared_cap_height_mm": span["size"]*font_ratios[font_name]*MM_PER_POINT,
                            "bounds_points": span["bbox"], "inside_page": bool(page.rect.contains(pymupdf.Rect(span["bbox"])))})
        if cell_owners:
            for identity in {owner for _cell, owner, _field in cell_owners}:
                assert tested_fields[identity] == set(range(17)), ("R16-SLD_DETAIL_FONT_COVERAGE", identity)
    for identity in identities:
        roles = {row["role"] for row in results if row["circuit_id"] == identity}
        assert {"diagram_breaker", "diagram_load", *(f"detail_cell_{field}" for field in range(17))} <= roles
    return results


def _stroke_lines(path: dict[str, Any]) -> list[LineString]:
    result = []
    for item in path["items"]:
        if item[0] == "l":
            result.append(LineString([tuple(item[1]), tuple(item[2])]))
        elif item[0] == "re":
            rectangle = item[1]
            result.append(LineString([tuple(rectangle.tl), tuple(rectangle.tr), tuple(rectangle.br),
                                      tuple(rectangle.bl), tuple(rectangle.tl)]))
    return result


def sld_branch_bus_contacts(document, topology: ElectricalTopologyModel) -> list[dict[str, Any]]:
    ids = {circuit.circuit_id for circuit in topology.circuits}
    results = []
    for index, page in enumerate(document):
        if "SCAFFOLD - SINGLE LINE DIAGRAM" not in page.get_text():
            continue
        page_ids = {span["text"].split(maxsplit=1)[0] for span in spans(page)
                    if span["text"].strip() and span["text"].split(maxsplit=1)[0] in ids}
        page_topology = SLDGenerator._page_topology(topology, [circuit for circuit in topology.circuits if circuit.circuit_id in page_ids])
        drawings = [drawing for drawing in page.get_drawings()
                    if drawing["type"] in {"s", "fs"} and isinstance(drawing["width"], (int, float))]
        frames = [drawing["rect"] for drawing in drawings if any(item[0] == "re" for item in drawing["items"])
                  and .5*page.rect.width < drawing["rect"].width < .8*page.rect.width
                  and drawing["rect"].height > .5*page.rect.height]
        assert len(frames) == 1, "R16-SLD_ACTUAL_FRAME_UNPROVEN"
        frame = frames[0]
        positions, scales = SLDGenerator()._topology_layout(page_topology,
            (frame.x0, page.rect.height-frame.y1, frame.width, frame.height))
        devices = {device.device_id: device for device in page_topology.devices}

        def port(identity: str, name: str) -> Point:
            definition = get_electrical_symbol(devices[identity].semantic_type)
            source = next(value for value in definition.ports if value.name == name)
            x, y = positions[identity]
            sx, sy = scales[identity]
            return Point(x+source.x*sx, page.rect.height-y-source.y*sy)

        bus_x, bus_y = positions["PANEL-BUS"]
        bus_sx, bus_sy = scales["PANEL-BUS"]
        region = pymupdf.Rect(bus_x-bus_sx-.3, page.rect.height-bus_y-bus_sy-.3,
                              bus_x+bus_sx+.3, page.rect.height-bus_y+bus_sy+.3)
        bus_paths = [line for drawing in drawings if abs(drawing["width"]-.8) < .001 and region.contains(drawing["rect"])
                     for line in _stroke_lines(drawing)]
        assert bus_paths, "R16-SLD_VISIBLE_BUS_INK_UNPROVEN"
        bus_ink = unary_union(bus_paths)
        wires = [drawing for drawing in drawings if abs(drawing["width"]-.75) < .001]
        # A real distributed bus can extend along its port plane. Follow only
        # actual contiguous horizontal ink there, not arbitrary wire crossings.
        level = page.rect.height-bus_y
        extensions = [line for drawing in wires for line in _stroke_lines(drawing)
                      if line.length > .05/MM_PER_POINT and all(abs(y-level)*MM_PER_POINT < .05 for _x, y in line.coords)]
        while extensions:
            connected = [line for line in extensions if line.distance(bus_ink)*MM_PER_POINT <= .05]
            if not connected:
                break
            bus_ink = unary_union([bus_ink, *connected])
            extensions = [line for line in extensions if line not in connected]
        for edge in page_topology.connections:
            if edge.from_device_id != "PANEL-BUS" or not edge.to_device_id.startswith("BREAKER-"):
                continue
            target, source = port(edge.to_device_id, edge.to_port), port(edge.from_device_id, edge.from_port)
            candidates = []
            for drawing in wires:
                lines = _stroke_lines(drawing)
                if not lines:
                    continue
                ends = [Point(lines[0].coords[0]), Point(lines[-1].coords[-1])]
                for end_index, endpoint in enumerate(ends):
                    if endpoint.distance(target)*MM_PER_POINT < .05:
                        other = ends[1-end_index]
                        candidates.append({"path_seqno": drawing["seqno"], "start_points": tuple(other.coords)[0],
                                           "distance_to_source_port_mm": other.distance(source)*MM_PER_POINT,
                                           "distance_to_visible_bus_ink_mm": other.distance(bus_ink)*MM_PER_POINT})
            assert candidates, ("R16-SLD_BREAKER_PORT_PATH_MISSING", edge.connection_id)
            best = min(candidates, key=lambda row: min(row["distance_to_source_port_mm"], row["distance_to_visible_bus_ink_mm"]))
            results.append({"page": index+1, "connection_id": edge.connection_id, "target_device_id": edge.to_device_id,
                            "target_port_points": tuple(target.coords)[0], "source_port_points": tuple(source.coords)[0],
                            **best, "connected": min(best["distance_to_source_port_mm"], best["distance_to_visible_bus_ink_mm"]) <= .05})
    assert len(results) == len(topology.circuits)
    return results
