"""Actual SLD PDF source-row, embedded-font and schematic-port readers."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import io
import json
import math
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont
import pymupdf
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from app.services.generators.base import GeneratorInput
from app.services.generators.electrical_models import ElectricalTopologyModel, build_electrical_models
from app.services.generators.electrical_symbol_registry import get_electrical_symbol
from app.services.generators.sld_generator import SLDGenerator


MM_PER_POINT = 25.4 / 72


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


def verify_sld_values(document, topology: ElectricalTopologyModel, electrical: dict[str, Any]) -> dict[str, Any]:
    source = {row["circuit_id"]: row for row in electrical["circuits"]}
    circuits = {circuit.circuit_id: circuit for circuit in topology.circuits}
    assert len(source) == len(electrical["circuits"]) == len(circuits) and set(source) == set(circuits)
    for identity, raw in source.items():
        circuit = circuits[identity]
        for field in ("load_va", "demand_load_va", "breaker_a", "current_a", "phase", "poles", "conductor_count", "ground_wire_mm2"):
            assert getattr(circuit, field) == raw[field], ("R16-SLD_RAW_VALUE", identity, field)
    assert math.isclose(sum(row["load_va"] for row in source.values()), topology.connected_load_va, abs_tol=.005)
    assert math.isclose(sum(row["demand_load_va"] for row in source.values()), topology.demand_load_va, abs_tol=.005)
    diagram, detail, rows = [], [], []
    for index, page in enumerate(document):
        assert abs(page.rect.width*MM_PER_POINT-420) < .01 and abs(page.rect.height*MM_PER_POINT-297) < .01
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
                expected = [circuit.circuit_id, circuit.description, circuit.load_type, circuit.phase,
                    str(circuit.poles), f"{circuit.load_va:g}", f"{circuit.demand_load_va:g}", f"{circuit.current_a:.2f}",
                    f"{circuit.breaker_type} {circuit.breaker_a:g}A", f"{circuit.ic_ka:g}", circuit.wire_label,
                    str(circuit.conductor_count), f"{circuit.ground_wire_mm2:g}", circuit.conduit_label,
                    f"{circuit.route_length_m:g}" if circuit.route_length_m is not None else "N/A",
                    f"{circuit.voltage_drop_pct:.2f}" if circuit.voltage_drop_pct is not None else "N/A",
                    circuit.rcd_type if circuit.requires_rcd else "NONE"]
                assert actual["values"] == expected, (
                    "R16-SLD_DETAIL_VALUE", index+1, circuit.circuit_id, expected, actual["values"])
                rows.append({"page": index+1, "circuit_id": circuit.circuit_id, "values": expected})
        else:
            raise AssertionError(f"R16-SLD_PAGE_UNIDENTIFIED: {index+1}")
    expected_counts = Counter({identity: 1 for identity in source})
    assert Counter(diagram) == expected_counts, ("R16-SLD_DIAGRAM_INVENTORY", diagram, sorted(source))
    assert Counter(detail) == expected_counts, ("R16-SLD_DETAIL_INVENTORY", detail, sorted(source))
    return {"pages": len(document), "circuit_count": len(source), "diagram_ids": diagram, "detail_ids": detail,
            "detail_rows": rows, "scope": "PRINTED_NUMERIC_PARITY_NOT_ENGINEERING_SAFETY"}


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
                elif span["text"].startswith(descriptions[identity]+" |"):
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
