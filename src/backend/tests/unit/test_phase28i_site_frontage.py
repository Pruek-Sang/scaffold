"""Source flag semantics and real PDF paths, without a canvas or engine mock."""
from __future__ import annotations

import asyncio
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import uuid

import pytest
import pymupdf

from app.services.generators.base import GeneratorInput
from app.services.generators.geometry_loader import load_geometry
from app.services.generators.site_plan_generator import SitePlanGenerator
from tests.helpers.report_site_frontage import pdf_road_readback, boundary_page_readback


@pytest.fixture
def recorded_site():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    record = json.loads(raw)
    return record, deepcopy(record["runtime_snapshot"]["architecture_geometry"]["ancillary_geometry"]["site_boundary_vertices"])


def test_flag_loader_retains_each_source_outgoing_edge_with_unknown_width(recorded_site):
    _, vertices = recorded_site
    before = deepcopy(vertices)
    geo = load_geometry({"site_boundary_vertices": list(reversed(vertices))})
    expected = [(i, (i+1) % len(vertices)) for i, row in enumerate(sorted(vertices, key=lambda r: r["vertex_order"]))
                if row["properties"].get("is_road_frontage")]
    assert len(expected) == 2  # Preserve historical defect as input, do not edit the recorded evidence.
    assert [(r.start_vertex_index, r.end_vertex_index) for r in geo.road_frontages] == expected
    assert all(r.road_width_m is None for r in geo.road_frontages), "FRONTAGE_UNKNOWN_WIDTH_INVENTED"
    assert vertices == before


def test_explicit_road_without_width_does_not_acquire_an_eight_metre_default(recorded_site):
    _, vertices = recorded_site
    geo = load_geometry({"site_boundary_vertices": vertices, "project": {"properties": {
        "road_frontage": [{"start_vertex_index": 0, "end_vertex_index": 1, "road_name": "SURVEY WIDTH PENDING"}]}}})
    assert len(geo.road_frontages) == 1 and geo.road_frontages[0].road_width_m is None


@pytest.mark.parametrize("flag_count", [0, 1, 2])
def test_each_explicit_corner_road_is_drawn_once_independent_of_flag_count(recorded_site, tmp_path, flag_count):
    record, vertices = recorded_site
    for index, row in enumerate(vertices):
        row["properties"]["is_road_frontage"] = index < flag_count
    payload = {"site_boundary_vertices": vertices, "project": {"properties": {"road_frontage": [
        {"start_vertex_index": 0, "end_vertex_index": 1, "road_name": "SOURCE ROAD A", "road_width_m": 6.},
        {"start_vertex_index": 1, "end_vertex_index": 2, "road_name": "SOURCE ROAD B", "road_width_m": 8.},
    ]}}}
    before = deepcopy(payload)
    geo = load_geometry(payload)
    source = GeneratorInput(project_id=uuid.UUID(record["provenance"]["project_id"]),
        design_run_id=uuid.UUID(record["provenance"]["design_run_id"]), project_name="Recorded site road inputs",
        project_code="FRONTAGE-INPUT-VARIATION", spec_version=1, spec_json=payload, geometry_data=geo)
    result = asyncio.run(SitePlanGenerator().generate(source))
    (tmp_path / "actual-site.pdf").write_bytes(result.content)
    actual = pdf_road_readback(result.content, geo)
    # The adaptive portrait sheet fits both source roads at a true 1:100.
    assert actual["road_paths"] == 2
    assert sorted(actual["paper_lengths_mm"]) == pytest.approx([100, 200], abs=.001)
    assert actual["scale"] == "1:100"
    assert [r.road_width_m for r in geo.road_frontages] == [6., 8.]
    assert payload == before


def test_no_source_road_stays_empty(recorded_site):
    _, vertices = recorded_site
    for row in vertices:
        row["properties"]["is_road_frontage"] = False
    assert load_geometry({"site_boundary_vertices": vertices}).road_frontages == []


def test_actual_pdf_depth_is_not_the_opposite_width_edge(recorded_site, tmp_path):
    record, vertices = recorded_site
    source = GeneratorInput(project_id=uuid.UUID(record["provenance"]["project_id"]),
        design_run_id=uuid.UUID(record["provenance"]["design_run_id"]), project_name="Recorded numeric site source",
        project_code="SITE-DIMENSIONS", spec_version=1, spec_json={"site_boundary_vertices": vertices})
    result = asyncio.run(SitePlanGenerator().generate(source))
    (tmp_path / "actual-site-dimensions.pdf").write_bytes(result.content)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        text = document[0].get_text()
        width = document[0].search_for("Lot Width: 10.0m")
        roads = document[0].search_for("ROAD FRONTAGE")
        assert len(width) == 1 and roads
        assert all(not width[0].intersects(road) for road in roads)
    assert "Lot Width: 10.0m" in text and "Lot Depth: 20.0m" in text, ("FRONTAGE_SITE_DIMENSION_VALUE", text)


@pytest.mark.parametrize("orientation", ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"])
def test_compass_caption_stays_clear_of_site_table_and_plan_heading(recorded_site, orientation):
    record, vertices = recorded_site
    source = GeneratorInput(
        project_id=uuid.UUID(record["provenance"]["project_id"]),
        design_run_id=uuid.UUID(record["provenance"]["design_run_id"]),
        project_name="Site compass",
        project_code="SITE-COMPASS",
        spec_version=1,
        spec_json={"site_boundary_vertices": vertices, "front_orientation": orientation},
    )
    result = asyncio.run(SitePlanGenerator().generate(source))
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        page = document[0]
        matches = [word[:4] for word in page.get_text("words") if word[4] == "North"]
        (caption,) = map(pymupdf.Rect, matches)
        (table,) = page.search_for("(SITE & SETBACKS)")
        (heading,) = page.search_for("SITE PLAN & SETBACKS")
        table_title_start = min(
            line["bbox"][0]
            for block in page.get_text("dict")["blocks"] if "lines" in block
            for line in block["lines"]
            if any("ข้อมูลที่ดินและระยะร่น" in span["text"] for span in line["spans"])
            and abs(line["bbox"][1] - table.y0) < 1
        )
        assert caption.x1 + 4 * 72 / 25.4 <= table_title_start
        assert heading.y1 <= caption.y0
        paths = page.get_drawings()
        mm = 72 / 25.4
        (circle,) = [
            path["rect"] for path in paths
            if len(path["items"]) == 4 and all(item[0] == "c" for item in path["items"])
            and abs(path["rect"].width - 15 * mm) < .01
        ]
        center = (circle.tl + circle.br) / 2
        (tip,) = [
            end for path in paths if len(path["items"]) == 1 and path["items"][0][0] == "l"
            for _, start, end in path["items"]
            if abs(start - center) < .01 and abs(abs(end - start) - 11 * mm) < .01
        ]
        dx, dy = (tip - center) / (11 * mm)
        separation = min(
            (corner.x - tip.x) * dx + (corner.y - tip.y) * dy
            for corner in (caption.tl, caption.tr, caption.bl, caption.br)
        )
        assert math.isfinite(separation) and separation >= 2 * mm


def test_actual_source_boundary_fits_the_adaptive_a3_sheet(recorded_site, tmp_path):
    record, vertices = recorded_site
    source = GeneratorInput(project_id=uuid.UUID(record["provenance"]["project_id"]),
        design_run_id=uuid.UUID(record["provenance"]["design_run_id"]), project_name="Recorded adaptive site",
        project_code="SITE-PAPER-FIT", spec_version=1, spec_json={"site_boundary_vertices": vertices})
    result = asyncio.run(SitePlanGenerator().generate(source))
    (tmp_path / "actual-site-fit.pdf").write_bytes(result.content)
    record = boundary_page_readback(result.content)
    assert record["page_mm"] == pytest.approx([297., 420.], abs=.001)
    assert record["boundary_paths"] == 4 and record["scale"] == "1:100"
    assert sorted(record["boundary_lengths_mm"]) == pytest.approx([100, 100, 200, 200], abs=.001)


@pytest.mark.parametrize("origin,width,assumed", [
    ("derived_preliminary", 6.0, True), ("user_provided", 6.0, False),
    ("user_provided", 8.5, False), ("derived_preliminary", None, False),
])
def test_x3_marks_a_draft_width_by_source_instead_of_the_number(recorded_site, origin, width, assumed):
    record, vertices = recorded_site
    payload = {"site_boundary_vertices": vertices, "project": {"properties": {"road_frontage": [
        {"start_vertex_index": 0, "end_vertex_index": 1, "road_name": "SOUTH ROAD",
         "road_width_m": width, "source_status": origin},
    ]}}}
    source = GeneratorInput(project_id=uuid.UUID(record["provenance"]["project_id"]),
                            design_run_id=uuid.UUID(record["provenance"]["design_run_id"]),
                            project_name="Road width source", project_code="SITE-SOURCE",
                            spec_version=1, spec_json=payload, geometry_data=load_geometry(payload))
    result = asyncio.run(SitePlanGenerator().generate(source))
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        text = " ".join(document[0].get_text().split())
    assert ("ASSUMED WIDTH" in text) is assumed
    if width is not None:
        assert f"WIDTH {width:.2f}m" in text
    else:
        assert "WIDTH 6.00m" not in text
