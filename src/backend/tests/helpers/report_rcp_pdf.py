"""Independent actual E3 PDF vectors, printed scale, source inventory and font ink."""
from __future__ import annotations

from collections import Counter
import math
import re
from typing import Any

import networkx as nx
import pymupdf
from shapely.geometry import Polygon

from app.services.generators.base import GeneratorInput
from app.services.generators.electrical_symbol_registry import lighting_plan_device_kind
from tests.helpers.report_sld_pdf import embedded_cap_ratios, spans


POINTS_PER_MM = 72.0 / 25.4
PAPERS_MM = {"A3": (420., 297.), "A2": (594., 420.),
             "A1": (841., 594.), "A0": (1189., 841.)}


def _color(actual, expected) -> bool:
    return actual is not None and len(actual) == len(expected) and all(
        math.isclose(a, b, abs_tol=1e-4) for a, b in zip(actual, expected, strict=True)
    )


def _outline(path) -> Polygon:
    items = path["items"]
    assert items, "RCP_ROOM_OUTLINE_EMPTY"
    if len(items) == 1 and items[0][0] == "re":
        rect = items[0][1]
        points = [rect.tl, rect.tr, rect.br, rect.bl]
    elif len(items) == 1 and items[0][0] == "qu":
        quad = items[0][1]
        points = [quad.ul, quad.ur, quad.lr, quad.ll]
    else:
        assert all(item[0] == "l" for item in items), "RCP_ROOM_OUTLINE_NOT_LINEAR"
        points = [item[1] for item in items] + [items[-1][2]]
        assert path["closePath"] or math.dist(points[0], points[-1]) < 1e-4, "RCP_ROOM_OUTLINE_OPEN"
    polygon = Polygon(points)
    assert polygon.is_valid and polygon.area > 0, "RCP_ROOM_OUTLINE_INVALID"
    return polygon


def room_outline_paths(page) -> list[dict[str, Any]]:
    paths = []
    for path in page.get_drawings():
        if path["fill"] is not None or not _color(path["color"], (.2, .2, .2)):
            continue
        items = path["items"]
        closed = path["closePath"] or len(items) == 1 and items[0][0] in {"re", "qu"}
        if items and items[0][0] == items[-1][0] == "l":
            closed = closed or math.dist(items[0][1], items[-1][2]) < 1e-4
        if closed and path["width"] > 0:
            paths.append(path)
    return paths


def _match(expected, actual, tolerance: float, label: str) -> None:
    assert len(expected) == len(actual) and expected, (label, len(expected), len(actual))
    graph = nx.Graph()
    source_nodes = [("source", key) for key in expected]
    graph.add_nodes_from(source_nodes, bipartite=0)
    graph.add_nodes_from([("pdf", index) for index in range(len(actual))], bipartite=1)
    for key, geometry in expected.items():
        for index, observed in enumerate(actual):
            distance = (geometry.exterior.hausdorff_distance(observed.exterior)
                        if isinstance(geometry, Polygon) else math.dist(geometry, observed))
            if distance <= tolerance:
                graph.add_edge(("source", key), ("pdf", index))
    match = nx.algorithms.bipartite.maximum_matching(graph, top_nodes=source_nodes)
    missing = [key for _, key in source_nodes if ("source", key) not in match]
    assert not missing and len(match) == 2 * len(expected), (label, "unmatched", missing, "tolerance_pt", tolerance)


def assert_rcp_pdf_source(content: bytes, source: GeneratorInput, metadata: dict[str, Any]) -> list[dict[str, Any]]:
    assert source.dxf_composition is not None
    floors = {floor.floor_number: floor for floor in source.dxf_composition.floors}
    assert floors and len(floors) == len(source.dxf_composition.floors), "RCP_SOURCE_FLOOR_IDENTITY"
    devices = [device for device in source.dxf_composition.devices
               if lighting_plan_device_kind(device.device_type) in {"lighting_fixture", "switch"}]
    assert len({str(device.id) for device in devices}) == len(devices)
    assert Counter(metadata["device_ids"]) == Counter(str(device.id) for device in devices)
    assert metadata["fixture_count"] == sum(lighting_plan_device_kind(d.device_type) == "lighting_fixture" for d in devices)
    assert metadata["switch_count"] == sum(lighting_plan_device_kind(d.device_type) == "switch" for d in devices)
    page_records = metadata["pages"]
    assert Counter(row["floor_number"] for row in page_records) == Counter(floors.keys())
    paper = PAPERS_MM[metadata["sheet_size"]]
    results = []
    with pymupdf.open(stream=content, filetype="pdf") as document:
        assert len(document) == len(floors), "RCP_PDF_PAGE_INVENTORY"
        for page, record in zip(document, page_records, strict=True):
            floor = floors[record["floor_number"]]
            assert page.rotation == 0 and page.mediabox == page.cropbox, "RCP_PDF_PAGE_FRAME"
            assert all(abs(actual / POINTS_PER_MM - expected) <= .1
                       for actual, expected in zip((page.rect.width, page.rect.height), paper, strict=True)), "RCP_PAPER_SIZE"
            scale = record["drawing_scale"]
            assert type(scale) is int and scale > 0
            printed = {int(value) for value in re.findall(r"\bSCALE\s+1:(\d+)\b", page.get_text(), re.I)}
            assert printed == {scale}, ("RCP_PRINTED_SCALE", floor.floor_number, printed, scale)
            room_ids = [str(room["id"]) for room in floor.rooms]
            assert room_ids and len(room_ids) == len(set(room_ids))
            assert Counter(record["room_ids"]) == Counter(room_ids), "RCP_PAGE_ROOM_SOURCE"
            page_devices = [device for device in devices if device.floor_number == floor.floor_number]
            assert Counter(record["device_ids"]) == Counter(str(d.id) for d in page_devices), "RCP_PAGE_DEVICE_SOURCE"
            source_polygons = {}
            for room in floor.rooms:
                points = room["boundary_vertices"]
                polygon = Polygon(points)
                assert polygon.is_valid and polygon.area > 0, ("RCP_SOURCE_ROOM_BOUNDARY", room["id"])
                source_polygons[str(room["id"])] = polygon
            drawings = page.get_drawings()
            actual_rooms = [_outline(path) for path in room_outline_paths(page)]
            assert len(actual_rooms) == len(source_polygons), ("RCP_ROOM_OUTLINES", floor.floor_number, len(actual_rooms), len(source_polygons))
            factor = POINTS_PER_MM / scale
            tx = min(p.bounds[0] for p in actual_rooms) - min(p.bounds[0] for p in source_polygons.values()) * factor
            ty = min(p.bounds[1] for p in actual_rooms) + max(p.bounds[3] for p in source_polygons.values()) * factor
            def project(x, y):
                return tx + x * factor, ty - y * factor
            expected_rooms = {identity: Polygon([project(x, y) for x, y in polygon.exterior.coords])
                              for identity, polygon in source_polygons.items()}
            _match(expected_rooms, actual_rooms, factor, "RCP_PHYSICAL_ROOM_SCALE")
            for kind, fill in (("lighting_fixture", (.95, .85, .2)), ("switch", (.3, .3, .3))):
                expected = {str(device.id): project(device.x_mm, device.y_mm)
                            for device in page_devices if lighting_plan_device_kind(device.device_type) == kind}
                observed = []
                for path in drawings:
                    if not _color(path["fill"], fill):
                        continue
                    rect = path["rect"]
                    width, height = ((6., 6.) if kind == "lighting_fixture" else (4., 3.))
                    assert abs(rect.width / POINTS_PER_MM - width) < .01 and abs(rect.height / POINTS_PER_MM - height) < .01, "RCP_SYMBOL_PHYSICAL_SIZE"
                    observed.append(((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2 if kind == "lighting_fixture" else rect.y0))
                if expected or observed:
                    _match(expected, observed, factor, "RCP_DEVICE_SOURCE_POSITION")
            visible = " ".join(page.get_text().split())
            for room in floor.rooms:
                name = " ".join(str(room["name"]).split())
                assert name and name in visible, ("RCP_ROOM_NAME_MISSING", room["id"], name)
            for device in page_devices:
                label = " ".join(str(device.label or "").split())
                assert label and label in visible, ("RCP_DEVICE_LABEL_MISSING", str(device.id), label)
            ratios = embedded_cap_ratios(document, page)
            heights = []
            for span in spans(page):
                if not span["text"].strip():
                    continue
                assert pymupdf.Rect(page.rect).contains(pymupdf.Rect(span["bbox"])), ("RCP_TEXT_CLIPPED", floor.floor_number, span["text"])
                font = span["font"].split("+")[-1]
                assert font in ratios, ("RCP_EMBEDDED_FONT_UNPROVEN", font)
                heights.append(span["size"] * ratios[font] / POINTS_PER_MM)
            assert heights and min(heights) >= 2.5 - .001, ("RCP_TEXT_TOO_SMALL", floor.floor_number, min(heights, default=0))
            results.append({"floor": floor.floor_number, "scale": scale, "paper": metadata["sheet_size"],
                            "rooms": len(room_ids), "devices": len(page_devices), "minimum_cap_mm": min(heights)})
    return results
