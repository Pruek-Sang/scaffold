"""Check the wet-room details independently from the layout solver and quantities."""
from types import SimpleNamespace

import pytest

from app.services.generators import fixture_connection_sheet as connections
from app.services.generators.wet_room_details import detail_for, drain_fall, floor_notes, floor_section, service_notes
from app.services.generators.wet_room_sheet import section_notes


def _detail():
    return {
        "design_run_id": "run", "room_id": "bath", "floor_number": 1,
        "model_hash": "model", "source_ref": "detail-A",
        "slab_drop_mm": 35,
        "layers": [{"kind": "waterproofing", "material": "WP", "thickness_mm": 2},
                   {"material": "screed", "thickness_mm": 23}, {"material": "tile", "thickness_mm": 10}],
        "drain_fixture_id": "fd", "grate_z_m": -.02,
        "services": {"basin": {"drain_segment_id": "d1", "drain_wall_mm": 3}},
    }


def test_finished_floor_and_drain_slope_require_both_surface_levels():
    detail = _detail()
    section = floor_section(0., detail)
    assert section["concrete_m"] == pytest.approx(-.035)
    assert section["finish_m"] == pytest.approx(0.)
    room = {"level_m": 0., "detail": detail}
    drain = {"fixture_id": "fd", "x_m": 2., "y_m": 0.}
    assert "+1.00%" in drain_fall(room, drain, (0., 0.))
    assert "WP 2" in " ".join(floor_notes(room))
    assert "HOLD" in drain_fall(room, dict(drain, fixture_id="other"), (0., 0.))
    detail["grate_z_m"] = 0.
    assert "ไม่ลาด" in drain_fall(room, drain, (0., 0.))
    detail["slab_drop_mm"] = 0.
    assert floor_section(0., detail)["finish_m"] == pytest.approx(.035)
    assert "HOLD" in " ".join(floor_notes(room))
    for missing in (None, -1, False, float("nan")):
        detail["slab_drop_mm"] = missing
        assert floor_section(0., detail)["finish_m"] is None
        assert "HOLD" in drain_fall(room, drain, (0., 0.))
    assert "รอระบบกันซึม" in " ".join(floor_notes({"level_m": 0., "detail": {}}))


@pytest.mark.parametrize("field", ["design_run_id", "room_id", "floor_number", "model_hash", "source_ref"])
def test_details_of_other_runs_or_other_points_never_supply_a_level(field):
    record = _detail()
    register = {"model_hash": "model", "wet_room_details": {"bath": record}}
    assert detail_for(register, "run", "bath", 1) == record
    record[field] = None
    rejected = detail_for(register, "run", "bath", 1)
    assert rejected == {"unbound": True}
    assert floor_section(.5, rejected)["finish_m"] is None


def test_service_positions_and_basin_port_use_finished_faces_and_the_real_door_arc():
    basin = {"kind": "lavatory", "fixture_id": "basin", "tag": "LAV-1", "side": "A", "body_m": [1, 1.4, 1.5, 1.98]}
    room = {
        "clear_m": (0., 0., 2., 2.), "level_m": 0., "fixtures": [basin], "detail": _detail(),
        "openings": [{"kind": "door", "sweep_m": [(0, 0), (0, 1), (1, 0)]}],
        "ports": [{**basin, "system": "supply_cold", "out_m": .03}],
    }
    assert "ขอบหลังในผัง 10 มม." in " ".join(section_notes(room))
    assert "รอเขตซ่อม" in service_notes(room)[0]
    record = room["detail"]["services"]["basin"]
    record.update(access_box_m=[0., 0., .4, .5], trap_xy_m=[0., 0.], cleanout_xy_m=[1., 1.])
    text, = service_notes(room)
    assert "ทับหรือแตะวงเปิด" in text and "ดักกลิ่น (0.000,0.000) ทับวงเปิด" in text
    assert "รอจุดล้าง" not in text and "รอเขตซ่อม" not in text
    room["openings"][0]["sweep_m"] = None
    assert "รอวงเปิด" in service_notes(room)[0]


def test_internal_invert_uses_wall_of_the_exact_pipe_and_never_substitutes_level_zero(monkeypatch):
    detail = _detail()
    row = {"fixture_id": "basin", "tag": "LAV-1", "room_id": "bath", "floor_number": 1,
           "kind": "lavatory", "body_m": [1, 1.4, 1.5, 1.98]}
    monkeypatch.setattr(connections, "read_layout", lambda *args: [row])
    port = {"fixture_id": "basin", "tag": "LAV-1", "system": "drainage", "x_m": 1., "y_m": 1.75,
            "z_m": 0., "level_basis": "ASSUMED", "above_floor_mm": 0.}
    register = {"fixture_ports": [port], "model_hash": "model", "wet_room_details": {"bath": detail}}
    source = SimpleNamespace(design_run_id="run",
        spec_json={"architecture_geometry": {"floors": [{"id": "F1", "floor_number": 1, "level_z_m": 0.}], "walls": []}},
        calc_results={"sanitary": {"route_measurements": register, "fixtures": [
            {"fixture_id": "basin", "source_ref": {"layout_room_m": [0., 0., 2., 2.]}}]}})
    pipe = SimpleNamespace(segment_id="d1", display_id="DR-1", system_class="drain", material="PVC",
                           fixture_id="basin", diameter_mm=50, points=[(1., 1.75), (1., 1.75), (1., .75)],
                           elevations_m=[0., -.15, -.17])
    model = SimpleNamespace(rooms=[], segments=[pipe])
    found = connections.fixture_connections(source, model)
    assert found[0]["slab_drop_mm"] == 35
    drain = found[0]["ports"][0]
    assert drain["run_under_m"] == pytest.approx(-.18)
    assert drain["invert_m"] == pytest.approx(-.177)
    assert "DR-1 -0.177" in " ".join(connections.connection_notes(found))
    assert connections._rows(found)[0][6] == "+0.000" and connections._rows(found)[0][-1] == "A"
    detail["services"]["basin"]["drain_segment_id"] = "other"
    port["level_basis"] = "PRODUCT"
    found = connections.fixture_connections(source, model)
    assert found[0]["ports"][0]["invert_m"] is None and connections._rows(found)[0][-1] == "P"
    port["z_m"] = None
    found = connections.fixture_connections(source, model)
    assert connections._rows(found)[0][6] == "–" and found[0]["ports"][0]["pipe"] is None
    assert "ขาดระดับจุดต่อ" in " ".join(connections.connection_notes(found))
