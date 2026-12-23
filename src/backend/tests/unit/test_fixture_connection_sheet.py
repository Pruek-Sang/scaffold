"""Connection details of every fixture, checked on the designed pipes of the four V1 houses."""
import io
import math
from copy import deepcopy
from dataclasses import replace

import fitz
import pytest
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas

from app.services.generators.fixture_connection_sheet import (
    connection_notes,
    draw_fixture_connections,
    fixture_connections,
)
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from tests.unit.test_sanitary_wall_layout import DATA, HOUSES
from tests.unit.test_wet_room_sheet import _source

COUNTS = {"hip": {1: 5, 2: 8}, "muji": {1: 9}}


@pytest.mark.parametrize("house", HOUSES)
def test_every_fixture_and_port_is_listed_once_with_its_own_pipe(house, monkeypatch):
    source, model = _source(house, monkeypatch)
    found = fixture_connections(source, model)
    floors = [f["floor_number"] for f in found]
    assert {level: floors.count(level) for level in set(floors)} == COUNTS[house.split("-")[0]]
    register = source.calc_results["sanitary"]["route_measurements"]["fixture_ports"]
    assert sum(len(f["ports"]) for f in found) == len(register)
    pipes = {s.display_id: s for s in model.segments}
    for fixture in found:
        # A floor drain takes no water. Every other fixture has one drain and one cold connection.
        assert sorted(p["system"] for p in fixture["ports"]) == (
            ["drainage"] if fixture["kind"] == "floor_drain" else ["drainage", "supply_cold"]), fixture["tag"]
        assert fixture["wall_m"] == pytest.approx(0.15) or fixture["kind"] == "floor_drain", fixture["tag"]
        if fixture["kind"] in ("water_closet", "lavatory", "kitchen_sink"):
            assert fixture["side"] == "A", fixture["tag"]
        for port in fixture["ports"]:
            assert pipes[port["pipe"]].fixture_id == fixture["fixture_id"]


@pytest.mark.parametrize("house", HOUSES)
def test_levels_and_fall_follow_the_pipe(house, monkeypatch):
    source, model = _source(house, monkeypatch)
    pipes = {s.display_id: s for s in model.segments}
    outside = {50: 0.060, 100: 0.114}
    for fixture in fixture_connections(source, model):
        drain = next(p for p in fixture["ports"] if p["system"] == "drainage")
        pipe = pipes[drain["pipe"]]
        # A drain drops straight from the floor before it turns.
        turn = next(i for i in range(1, len(pipe.points)) if math.dist(pipe.points[i], pipe.points[i - 1]) > 0.005) - 1
        axis = pipe.elevations_m[turn]
        assert drain["run_axis_m"] == pytest.approx(axis)
        assert drain["run_under_m"] == pytest.approx(axis - outside[pipe.diameter_mm] / 2)
        assert drain["run_axis_m"] < drain["z_m"] - 0.15, fixture["tag"]
        # Drafted falls are 1:50 for DN50 and 1:100 for DN100. A short leg rounds to the millimetre.
        length = math.dist(pipe.points[turn], pipe.points[turn + 1])
        fall = length / drain["slope"]
        assert fall == pytest.approx(length / (50 if pipe.diameter_mm == 50 else 100), abs=0.0011), fixture["tag"]


def test_a_missing_pipe_is_named_and_its_levels_stay_empty(monkeypatch):
    source, model = _source("muji-left", monkeypatch)
    first = next(f for f in fixture_connections(source, model) if f["kind"] == "lavatory")
    drain = next(p for p in first["ports"] if p["system"] == "drainage")
    broken = replace(model, segments=[s for s in model.segments if s.display_id != drain["pipe"]])
    found = next(f for f in fixture_connections(source, broken) if f["tag"] == first["tag"])
    port = next(p for p in found["ports"] if p["system"] == "drainage")
    assert port["pipe"] is port["run_axis_m"] is port["run_under_m"] is port["slope"] is None
    assert first["tag"] in connection_notes([found])[0]
    assert not any("ไม่มีปลายท่อ" in note for note in connection_notes([first]))


def test_an_older_run_gets_no_detail(monkeypatch):
    source, model = _source("hip-left", monkeypatch)
    old = deepcopy(source)
    del old.calc_results["sanitary"]["route_measurements"]["fixture_ports"]
    assert fixture_connections(old, model) == []


@pytest.mark.parametrize("size", [A3, landscape(A3)])
@pytest.mark.parametrize("house", HOUSES)
def test_the_sheet_prints_every_port_and_the_true_toilet_profile(house, size, monkeypatch):
    source, model = _source(house, monkeypatch)
    found = fixture_connections(source, model)
    for level in sorted({f["floor_number"] for f in found}):
        fixtures = [f for f in found if f["floor_number"] == level]
        buffer = io.BytesIO()
        c = canvas.Canvas(buffer, pagesize=size)
        scale = draw_fixture_connections(
            PipeLayoutGenerator(), c, *size, source, fixtures, {"audit_tag": "audit"}, True, sheet_number=9)
        c.save()
        with fitz.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
            assert len(pdf) == 1
            page = pdf[0]
            text = " ".join(page.get_text().split())
            for fixture in fixtures:
                assert fixture["tag"] in text
                for port in fixture["ports"]:
                    assert f"{port['x_m']:.3f} {port['y_m']:.3f} {port['z_m']:+.3f}" in text
                    # In the table, and under its section unless the fixture has none.
                    assert text.count(port["pipe"]) >= (1 if fixture["kind"] == "floor_drain" else 2)
            assert "ไม่พบ" not in text and "HOLD" in text and f"SCALE 1:{scale}" in text
            # The tank part of the toilet is 190 mm deep and 730 mm high in the section.
            unit = 72 / 25.4 / scale
            boxes = [d["rect"] for d in page.get_drawings()]
            toilets = sum(f["kind"] == "water_closet" for f in fixtures)
            assert sum(abs(b.width - 190 * unit) < 0.2 and abs(b.height - 730 * unit) < 0.2 for b in boxes) == toilets
            assert all(page.rect.contains(fitz.Rect(word[:4])) for word in page.get_text("words"))


def test_the_slab_comes_from_the_storey_of_the_run(monkeypatch):
    source, _ = _source("hip-right", monkeypatch)
    storeys = {s["floor_number"]: s["slab_thickness_m"] for s in DATA["hip-right"]["scene"]["storeys"]}
    for port in source.calc_results["sanitary"]["route_measurements"]["fixture_ports"]:
        assert port["slab_mm"] == pytest.approx(storeys[port["floor_number"]] * 1000)
