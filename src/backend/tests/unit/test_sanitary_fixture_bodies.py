"""The 3D view, the IFC file and the CAD plan draw the fixtures that the pipes of the same Run serve."""
from copy import deepcopy
import json
from uuid import UUID

import ezdxf
import pytest

from app.api.bim_lapin import _viewer_response
from app.services.bim_lapin.ifc4_writer import render_ifc4_step
from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene
from app.services.generators.dxf_generator import ArchitecturalDetailContributor
from app.services.plan_review import door_swing_problems
from app.services.sanitary_fixture_bodies import ASSUMED_MM, fixture_tags, freeze_layout, read_layout
from tests.unit.test_sanitary_wall_layout import DATA, HOUSES, _sanitary
from tests.helpers.cad_symbols import symbol_parts


def _geometry(house):
    row = deepcopy(DATA[house])
    source = row["sanitary_spatial_source"]
    levels = {s["floor_number"]: s["elevation_m"] for s in row["scene"]["storeys"]}
    kinds = {r["id"]: r["room_type"] for r in row["rooms"]}
    return {
        "spec_id": "spec", "design_run_id": row["run_id"], "pilot_layout": source["pilot_layout"],
        "floors": [{**f, "level_z_m": levels[f["floor_number"]], "slab_thickness_m": 0.15} for f in source["floors"]],
        "rooms": [{**r, "room_type": kinds.get(r["id"], "room")} for r in source["rooms"]],
        "boundaries": source["boundaries"], "room_boundary_vertices": source["boundaries"],
        "walls": source["walls"], "openings": source["openings"],
    }


def _scene(house, layout="frozen", sanitary=None):
    run = DATA[house]["run_id"]
    sanitary = sanitary or _sanitary(house)
    snapshot = {"architecture_geometry": _geometry(house)}
    if layout is not None:
        snapshot["sanitary_layout"] = freeze_layout(sanitary["fixtures"], run) if layout == "frozen" else layout
    # No pipe is needed here, only an empty and valid register.
    measured = {**sanitary, "route_measurements": {
        "model_hash": "0" * 64, "rows": [], "missing_z_count": 0, "plan_only_count": 0, "schematic_riser_count": 0}}
    return compile_bim_3d_scene(input_snapshot=snapshot, design_run_id=run, spec_id="spec", project_name="House",
                                project_code="P", sanitary_calc=measured)


def _outline(pieces):
    return (min(p["x_m"] for p in pieces), min(p["y_m"] for p in pieces), min(p["z_bottom_m"] for p in pieces),
            max(p["x_m"] + p["width_m"] for p in pieces), max(p["y_m"] + p["depth_m"] for p in pieces),
            max(p["z_bottom_m"] + p["height_m"] for p in pieces))


@pytest.mark.parametrize("house", HOUSES)
def test_3d_stands_where_the_pipes_go(house):
    sanitary = _sanitary(house)
    scene = _scene(house, sanitary=sanitary)
    levels = {s["floor_number"]: s["elevation_m"] for s in scene["storeys"]}
    pieces = {}
    for item in scene["furniture"]:
        if item.get("fixture_id"):
            pieces.setdefault(item["fixture_id"], []).append(item)
    assert pieces.keys() == {f["fixture_id"] for f in sanitary["fixtures"]}
    assert not [i for i in scene["furniture"] if i["category"] in ("water_closet", "cistern", "vanity", "basin", "shower_tray")]
    for fixture in sanitary["fixtures"]:
        x0, y0, z0, x1, y1, z1 = _outline(pieces[fixture["fixture_id"]])
        base = levels[fixture["floor_number"]]
        assert (x0 + x1) / 2 == pytest.approx(fixture["x_m"], abs=1e-3)
        assert y1 <= fixture["y_m"] + fixture["presentation"]["depth_mm"] / 2000 + 1e-3
        size = [round((b - a) * 1000) for a, b in ((x0, x1), (y0, y1), (z0, z1))]
        if fixture["fixture_type"] == "water_closet":  # 2531SC-WT-0 is 374 x 740 x 730 mm.
            assert size == [374, 740, 730] and z0 == pytest.approx(base)
            drain = fixture["source_ref"]["layout_ports"]["drain"]
            assert x0 < drain[0] < x1 and y0 < drain[1] < y1
        elif fixture["fixture_type"] == "lavatory":  # L710CDX2 is 500 x 450 x 182 mm.
            assert size == [500, 450, 182] and z1 == pytest.approx(base + ASSUMED_MM["basin_rim"] / 1000)
        elif fixture["fixture_type"] in ("shower", "floor_drain"):
            assert z0 == pytest.approx(base) and size[2] == 10


@pytest.mark.parametrize("house", HOUSES)
def test_no_door_swings_into_a_drawn_body(house):
    scene = _scene(house)
    bodies = [i for i in scene["furniture"] if i.get("fixture_id") or i["category"] == "kitchen_counter"]
    geometry = _geometry(house)
    assert [p for p in door_swing_problems(geometry, bodies) if "into wall" not in p] == []


@pytest.mark.parametrize("house", ["hip-left", "muji-right"])
def test_a_pick_in_the_viewer_names_the_fixture(house):
    scene = _scene(house)
    data = json.loads(bytes(_viewer_response(scene, UUID(int=1)).body))
    found = {}
    for style, ranges in data["element_ranges"].items():
        for part in ranges:
            if part["category"] == "sanitary_fixture":
                found.setdefault(part["id"], []).extend(
                    data["surfaces"][style][part["start"] * 9:(part["start"] + part["count"]) * 9])
    listed = {f["id"]: f for f in data["layers"]["fixtures"]}
    assert found.keys() == listed.keys()
    for key, numbers in found.items():
        corners = [numbers[axis::3] for axis in range(3)]
        drawn = [min(c) for c in corners] + [max(c) for c in corners]
        assert drawn == pytest.approx(listed[key]["body_m"], abs=2e-3)
        assert listed[key]["tag"] and listed[key]["shape_status"]


def test_tags_follow_the_pipe_drawings():
    from types import SimpleNamespace

    from app.services.generators.sanitary_route_model import build_sanitary_route_model

    row = DATA["hip-left"]
    sanitary = _sanitary("hip-left")
    model = build_sanitary_route_model(SimpleNamespace(
        house_ledger={"architecture": {"rooms": row["rooms"]}, "sanitary": sanitary}, calc_results={"sanitary": sanitary},
        rooms=row["rooms"], dxf_composition=None, spec_json={}, design_run_id=row["run_id"]))
    assert {f.fixture_id: f.display_id for f in model.fixtures} == fixture_tags(sanitary["fixtures"])


def test_ifc_holds_each_body_once():
    scene = _scene("hip-left")
    text = render_ifc4_step(scene)
    for fixture in scene["sanitary"]["fixtures"]:
        parts = [i for i in scene["furniture"] if i.get("fixture_id") == fixture["id"]]
        assert text.count(f"Body of fixture {fixture['id']},") == len(parts)


@pytest.mark.parametrize("house", ["hip-left", "muji-right"])
def test_cad_plan_uses_the_same_rectangles(house):
    scene = _scene(house)
    rows = freeze_layout(_sanitary(house)["fixtures"], DATA[house]["run_id"])["fixtures"]
    for space in scene["spaces"]:
        fixtures = tuple(r for r in rows if r["room_id"] == space["room_id"])
        if not fixtures:
            continue
        xs, ys = ([p[axis] * 1000 for p in space["polygon_m"]] for axis in (0, 1))
        msp = ezdxf.new().modelspace()
        ArchitecturalDetailContributor().contribute(
            msp, room_type=space["room_type"], room_id=space["room_id"], rx=min(xs) + 5000, ry=min(ys),
            rw=max(xs) - min(xs), rh=max(ys) - min(ys), audit_tag="AUDIT", fixtures=fixtures, offset_mm=(5000.0, 0.0))
        drawn = sorted((round(min(p[0] for p in e.get_points("xy"))), round(min(p[1] for p in e.get_points("xy"))))
                       for e in symbol_parts(msp) if e.dxftype() == "LWPOLYLINE")
        expected = sorted((round(i["x_m"] * 1000 + 5000), round(i["y_m"] * 1000)) for i in scene["furniture"]
                          if i["room_id"] == space["room_id"] and i["shape"] == "rect")
        assert drawn == expected


def _edited(change):
    layout = freeze_layout(_sanitary("hip-left")["fixtures"], DATA["hip-left"]["run_id"])
    change(layout)
    return layout


@pytest.mark.parametrize("change, message", [
    (lambda layout: layout["fixtures"][0].update(x_m=layout["fixtures"][0]["x_m"] + 0.01), "was changed"),
    (lambda layout: layout["fixtures"][0]["body_m"].__setitem__(2, 99.0), "was changed"),
    (lambda layout: layout["fixtures"].pop(), "was changed"),
    (lambda layout: layout.update(design_run_id=DATA["hip-right"]["run_id"]), "belongs to run"),
    (lambda layout: layout.update(schema="other"), "Unknown sanitary layout"),
    (lambda layout: layout.update(fixtures={}), "Invalid sanitary layout fixtures"),
    (lambda layout: layout.update(fixtures=[None]), "Invalid sanitary layout fixtures"),
    (lambda layout: layout.update(fixtures=[]), "Invalid sanitary layout fixtures"),
])
def test_a_moved_resized_or_foreign_record_is_refused(change, message):
    with pytest.raises(ValueError, match=message):
        _scene("hip-left", _edited(change))


def test_a_calculation_that_disagrees_with_the_record_is_refused():
    run = DATA["hip-left"]["run_id"]
    sanitary = _sanitary("hip-left")
    layout = freeze_layout(sanitary["fixtures"], run)
    for key, value in (("x_m", 9.0), ("room_id", "other")):
        moved = deepcopy(sanitary)
        moved["fixtures"][0][key] = value
        with pytest.raises(ValueError, match="does not match"):
            read_layout(layout, run, moved)
    duplicate = deepcopy(sanitary)
    duplicate["fixtures"].append(duplicate["fixtures"][0])
    with pytest.raises(ValueError, match="does not match"):
        read_layout(layout, run, duplicate)
    assert len(read_layout(json.loads(json.dumps(layout)), run, sanitary)) == 13


def test_a_run_without_the_record_keeps_its_drawing():
    old = _sanitary("hip-left", None)
    assert freeze_layout(old["fixtures"], "run") is None
    categories = {i["category"] for i in _scene("hip-left", None, old)["furniture"]}
    assert {"water_closet", "cistern", "vanity"} <= categories and "sanitary_fixture" not in categories


def test_an_unknown_model_is_an_assumed_box():
    sanitary = _sanitary("hip-left")
    toilet = next(f for f in sanitary["fixtures"] if f["fixture_type"] == "water_closet")
    toilet["presentation"].pop("connection_reference")
    toilet["presentation"]["profile_id"] = "SCAFFOLD-SAN-PRELIM-FOOTPRINT/1"
    row = next(r for r in freeze_layout(sanitary["fixtures"], "run")["fixtures"] if r["fixture_id"] == toilet["fixture_id"])
    assert row["model"] is None and row["shape_status"] == "ASSUMED_BOX"
