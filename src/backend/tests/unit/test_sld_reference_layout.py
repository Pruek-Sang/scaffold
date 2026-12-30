"""Read the generated vector PDF for ordinary projects, outside the pilot catalogue."""
from __future__ import annotations

from math import dist
import os
from pathlib import Path
from uuid import uuid4

import pymupdf
import pytest
from reportlab.lib.units import mm

from app.services.generators.base import GeneratorInput
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.electrical_symbol_registry import get_electrical_symbol
from app.services.generators.sld_generator import SLDGenerator


def _project(phases: int, count: int, long_ids: bool = False) -> GeneratorInput:
    circuits = []
    for n in range(1, count + 1):
        three_pole = phases == 3 and n == 1
        row = {
            "circuit_id": f"FEEDER-GARDEN-{n:02d}" if long_ids else f"C-{n:02d}",
            "name": f"Garden circuit {n}",
            "type": "general" if n % 2 else "lighting",
            "phase": "3ph" if three_pole else ("ABC"[(n - 1) % 3] if phases == 3 else "L1"),
            "power_w": 1800 if three_pole else 300 + 11 * n,
            "wire_mm2": 4 if three_pole else 2.5,
            "mcb_a": 16 if n % 2 else 10,
            "ic_ka": 10 if n % 2 else 6,
            "conduit_size_mm": 25 if three_pole else 20,
        }
        if n == 2:
            row.update(requires_rcd=True, rcd_type="RCCB 30mA", breaker_type="MCB")
        circuits.append(row)
    return GeneratorInput(
        project_id=uuid4(), design_run_id=uuid4(), spec_id=uuid4(), export_id=uuid4(),
        project_name="Garden residence", project_code=f"GR-{phases}P-{count}", spec_version=1, spec_json={"lod_level": 100},
        calc_results={"electrical": {
            "service_type": "3ph-400/230v" if phases == 3 else "1ph-230v",
            "panel_id": "DB-GARDEN", "main_breaker_a": 40,
            "demand_factor": 0.8, "circuits": circuits,
        }},
    )


def _spans(page):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                yield span["text"].strip(), pymupdf.Rect(span["bbox"]), line["dir"]


def _center(rect):
    return (rect.x0 + rect.x1) / 2


def _compact(text):
    return "".join(text.split()).casefold()


def _check_bays(page, circuits, index, start, end):
    width, height = page.rect.width, page.rect.height
    ink = list(_spans(page))
    horizontal = [(s, r) for s, r, direction in ink if direction[0] > .99]
    vertical = [(s, r) for s, r, direction in ink if direction[1] < -.99]

    def label(text):
        matches = [rect for s, rect in horizontal if s == text and (not text.endswith(" VA") or start < rect.y0 < end)]
        assert len(matches) == 1, (index, text, matches)
        return matches[0]

    title = label("SCAFFOLD - SINGLE LINE DIAGRAM")
    assert _center(title) > width / 2 and title.y1 < height / 3
    notes = label("Grounding / Protection")
    sheet = label(f"E-SLD-{index}")
    assert _center(notes) < width / 2 < _center(sheet)
    assert min(notes.y0, sheet.y0) > height / 2
    bus = [rect for s, rect in horizontal if "MAIN BUSBAR" in s]
    assert len(bus) == 1
    paths = [d for d in page.get_drawings() if d["type"] in {"s", "fs"}]
    rectangles = [item[1] for path in paths for item in path["items"] if item[0] == "re"]
    loads = [label("LOAD " + c.circuit_id) for c in circuits]
    centers = [_center(r) for r in loads]
    assert all(a.x1 < b.x0 for a, b in zip(loads, loads[1:]))
    assert max(r.y0 for r in loads) - min(r.y0 for r in loads) < .1 * mm
    assert bus[0].y1 < loads[0].y0 < notes.y0
    boundaries = [0, *((a + b) / 2 for a, b in zip(centers, centers[1:])), width]
    for i, (circuit, load) in enumerate(zip(circuits, loads, strict=True)):
        left, right = boundaries[i:i + 2]
        identity = label(circuit.circuit_id)
        assert left < identity.x0 < identity.x1 < right
        assert identity.y1 < load.y0
        assert any(rect.contains(load) and rect.width < width / 3 and rect.height < height / 5
                   for rect in rectangles), ("SLD_LOAD_BOX", circuit.circuit_id)
        rating = label(f"{circuit.load_va:g} VA")
        assert left < rating.x0 < rating.x1 < right and load.y1 < rating.y0 < notes.y0
        details = [(s, r) for s, r in vertical if left < _center(r) < right and start < r.y0 < r.y1 < load.y0]
        assert all(left <= r.x0 and r.x1 <= right and page.rect.contains(r) for _, r in details)
        for expected in (
            f"{circuit.breaker_display_type} {circuit.breaker_a:g}A {circuit.poles}P",
            f"IC {circuit.ic_ka:g} kA", circuit.wire_label, circuit.conduit_label, circuit.load_type,
        ):
            assert any(_compact(expected) in _compact(s) for s, _ in details), (
                "SLD_BAY_SOURCE", circuit.circuit_id, expected, details)
        assert any(circuit.phase in s.split() for s, _ in details), ("SLD_BAY_PHASE", circuit.circuit_id)
    if len(circuits) == 14:
        # A single horizontal distribution bus must span the outgoing devices.
        segments = [(item[1], item[2]) for path in paths for item in path["items"] if item[0] == "l"]
        assert any(abs(a.y - b.y) < .01 and abs(a.x - b.x) > width / 2
                   and bus[0].y0 < a.y < loads[0].y0 for a, b in segments)


@pytest.mark.asyncio
@pytest.mark.parametrize("phases,count,long_ids", [(1, 14, False), (3, 15, False), (1, 15, True), (3, 29, False)])
async def test_new_project_bays_are_readable_and_follow_each_source(phases, count, long_ids, pytestconfig):
    source = _project(phases, count, long_ids)
    topology, _ = build_electrical_models(source)
    assert topology.phase_count == phases
    result = await SLDGenerator().generate(source)
    if os.getenv("GITHUB_ACTIONS") == "true" and pytestconfig.getoption("xmlpath"):
        folder = Path(pytestconfig.getoption("xmlpath")).resolve().parent
        (folder / f"SLD-{phases}ph-{count}-{'long' if long_ids else 'standard'}.pdf").write_bytes(result.content)
    by_id = {c.circuit_id: c for c in topology.circuits}
    with pymupdf.open(stream=result.content, filetype="pdf") as doc:
        text = _compact(" ".join(page.get_text() for page in doc))
        for forbidden in ("1,000 kVA", "22.81 kA", "ACB 3P 1600AF", "22 kV", "500 MVA",
                          "HV HRC FUSE", "ChatGPT", "Claude", "Minimize"):
            assert _compact(forbidden) not in text, forbidden
        assert "preliminary" in text
        counts, seen = [], []
        for page in doc:
            footer = [bounds for text, bounds, _ in _spans(page)
                      if all(key + " ____" in text for key in ("รุ่น", "ผู้เขียน", "ผู้ตรวจ", "ผู้รับรอง", "เลขใบอนุญาต"))
                      and "Generated " in text and "NOT FOR CONSTRUCTION" in text]
            assert len(footer) == 1 and page.rect.contains(footer[0])
            if "SLD Circuit Detail Schedule" in page.get_text():
                table = [span for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
                         for span in line["spans"] if span["text"] in by_id]
                assert table and min(s["size"] for s in table) >= 16.99
            if "SCAFFOLD - SINGLE LINE DIAGRAM" not in page.get_text():
                continue
            margin = 12 * mm
            frame = pymupdf.Rect(margin, margin, page.rect.width - margin, page.rect.height - margin)
            all_spans = [span for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
                         for span in line["spans"] if span["text"].strip()]
            if count == 14 and not long_ids:
                vertical = [span for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
                            if tuple(line["dir"]) == (0., -1.) for span in line["spans"] if span["text"].strip()]
                assert vertical and min(s["size"] for s in vertical) >= 21.99
            for span in all_spans:
                if span["text"] in by_id or span["text"].startswith("LOAD ") or span["text"].endswith(" VA"):
                    assert span["size"] >= 14.9, ("SLD_SMALL_TERMINAL", span["text"], span["size"])
            for label, bounds, _ in _spans(page):
                if label.startswith("PRELIMINARY ENGINEER HANDOFF"):
                    assert bounds.y0 > frame.y1 and page.rect.contains(bounds)
                else:
                    assert frame.contains(bounds), ("SLD_FRAME_CLIP", label, bounds)
                if "kWh" in label:
                    assert label.casefold().count("meter") == 1
            if page.number:
                assert "FROM ELECTRICAL PUBLIC" not in page.get_text()
                assert f"FROM E-SLD-{page.number}" in page.get_text()
                assert f"CONTINUED TO E-SLD-{page.number + 1}" in " ".join(doc[page.number - 1].get_text().split())
            else:
                assert page.get_text().count("FROM ELECTRICAL PUBLIC") == 1
            groups = {}
            for s, r, _ in _spans(page):
                if s in by_id:
                    groups.setdefault(round(r.y0, 1), []).append((_center(r), s))
            assert 1 <= len(groups) <= 2
            if len(groups) == 2:
                assert "CONTINUED TO BELOW LEFT" in page.get_text() and "FROM ABOVE RIGHT" in page.get_text()
            starts = sorted(groups)
            assert topology.panel_id in page.get_text()
            assert _compact(topology.voltage_label) in _compact(page.get_text())
            for start, end in zip(starts, starts[1:] + [page.rect.height], strict=True):
                ids = [s for _, s in sorted(groups[start])]
                assert 1 <= len(ids) <= 14
                counts.append(len(ids))
                seen.extend(ids)
                _check_bays(page, [by_id[key] for key in ids], page.number + 1, start, end)
        assert seen == [row["circuit_id"] for row in source.calc_results["electrical"]["circuits"]]
        assert len(counts) == result.metadata["diagram_row_count"]
        assert result.metadata["diagram_sheet_count"] == (len(counts) + 1) // 2
        if not long_ids:
            assert counts == {14: [14], 15: [8, 7], 29: [10, 10, 9]}[count]


@pytest.mark.asyncio
async def test_outgoing_paths_start_at_the_actual_device_including_separate_rcd():
    source = _project(1, 3)
    topology, _ = build_electrical_models(source)
    result = await SLDGenerator().generate(source)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        page = document[0]
        frame = (12 * mm, 12 * mm, page.rect.width - 24 * mm, page.rect.height - 24 * mm)
        positions, scales = SLDGenerator()._topology_layout(topology, frame)
        devices = {d.device_id: d for d in topology.devices}

        def port(device, role):
            symbol = get_electrical_symbol(devices[device].semantic_type)
            p = next(p for p in symbol.ports if p.name == role)
            x, y = positions[device]
            sx, sy = scales[device]
            return x + p.x * sx, page.rect.height - (y + p.y * sy)

        wires = []
        for drawing in page.get_drawings():
            if drawing["type"] not in {"s", "fs"}:
                continue
            lines = [i for i in drawing["items"] if i[0] == "l"]
            if lines:
                wires.append((tuple(lines[0][1]), tuple(lines[-1][2])))
        expected = [
            ("BREAKER-C-01", "LOAD-C-01"),
            ("BREAKER-C-02", "RCD-C-02"),
            ("RCD-C-02", "LOAD-C-02"),
            ("BREAKER-C-03", "LOAD-C-03"),
        ]
        for source_id, target_id in expected:
            start = port(source_id, "outgoing")
            end = port(target_id, "incoming")
            assert start[1] < end[1]
            assert any(dist(start, a) < .05 * mm and dist(end, b) < .05 * mm for a, b in wires), (
                "SLD_DEVICE_BYPASSED", source_id, target_id)


@pytest.mark.asyncio
async def test_solar_ready_drop_clears_continuation_text():
    source = _project(3, 21)
    source.calc_results["solar"] = {"intent": "ready", "pv_kw": 7.42, "panel_count": 14}
    result = await SLDGenerator().generate(source)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        page = document[0]
        note, = page.search_for("CONTINUED TO BELOW LEFT")
        # Read the actual vertical stroke passing the caption on its way to the bus.
        ties = [a.x for path in page.get_drawings() for item in path["items"] if item[0] == "l"
                for a, b in [(item[1], item[2])] if abs(a.x - b.x) < .01 and a.x > page.rect.width * .9
                and min(a.y, b.y) < note.y0 and max(a.y, b.y) > note.y1]
        assert ties and min(ties) - note.x1 >= 3 * mm
