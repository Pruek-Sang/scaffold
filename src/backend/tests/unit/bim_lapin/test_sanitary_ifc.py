"""IFC exports must distinguish documented plan positions from measured 3D axes."""
from __future__ import annotations

import copy
import math
from types import SimpleNamespace
from uuid import UUID

import pytest

from app.services.bim_lapin import compile_bim_3d_scene, render_ifc4_step
from app.services.generators.base import GeneratorInput
from app.services.generators.bim_model_generator import BIMModelGenerator

RUN = "d31f8563-71d5-4a8f-b16f-d78f4f23ec02"
SPEC = "d5f2ca38-4316-45b3-884f-f2d0400dc8f8"


def sources():
    floor = {"id": "f1", "floor_number": 1, "level_z_m": 0.0}
    room = {"id": "r1", "floor_id": "f1", "room_type": "bathroom", "name": "WC"}
    spec = {"architecture_geometry": {"design_run_id": RUN, "spec_id": SPEC,
            "floors": [floor], "rooms": [room], "walls": [], "boundaries": [], "openings": []}}
    fx = {"fixture_id": "FX-1", "room_id": "r1", "floor_number": 1, "fixture_type": "wc",
          "x_m": 2.0, "y_m": 3.0, "source_status": "derived_preliminary",
          "presentation": {"width_mm": 500, "depth_mm": 700, "rotation_deg": 90}}
    row = {"segment_id": "DRAIN-1", "floor": 1, "system": "drain", "diameter_mm": 50,
           "material": "PVC", "length_basis": "plan_projection_only", "length_m": 1, "missing_z": 2}
    calc = {"fixtures": [fx], "route_measurements": {"rows": [row], "model_hash": "a"*64,
            "missing_z_count": 2, "plan_only_count": 1, "schematic_riser_count": 0}}
    pipe = {"route_id": "DRAIN-1", "route_type": "drain", "floor_number": 1, "diameter_mm": 50,
            "fixture_id": "FX-1", "material": "PVC", "source_ref": {"source_table": "bim.plumbing_segments",
            "source_id": "p1", "source_model_hash": "a"*64, "source_status": "derived_preliminary"},
            "points": [{"x_m": 2, "y_m": 3}, {"x_m": 3, "y_m": 3}]}
    return spec, calc, [pipe]


def compile_case(spec, calc, pipes):
    return compile_bim_3d_scene(
        design_run_id=RUN, spec_id=SPEC, project_name="Test", project_code="P",
        input_snapshot=spec, sanitary_calc=calc, sanitary_routes=pipes,
    )


def _pixels(png):
    from io import BytesIO
    from PIL import Image

    with Image.open(BytesIO(png)) as im:
        return {color for _, color in im.getcolors(im.width * im.height)}


def test_preview_xy_never_invents_height_and_measured_zero_draws():
    from app.services.bim_lapin.preview_renderer import render_sanitary_plan, render_scene_preview_png
    from app.services.bim_lapin.scene_compiler import coordination_layers

    scene = compile_case(*sources())
    layers = coordination_layers(scene)
    assert len(layers["xy"]) == 1 and layers["missing_z"] == 2 and not layers["xyz"]
    assert (0, 131, 121) in _pixels(render_sanitary_plan(scene, "f1", 400, 250))
    pipe = layers["xy"][0]
    pipe["basis"] = "source_xyz_centerline"
    with pytest.raises(ValueError, match="complete XYZ"):
        coordination_layers(scene)
    pipe["points"] = [[2, 3, 0], [3, 3, -0.2]]
    assert not coordination_layers(scene)["xy"]
    # The same axis must remain visible in plan when its Z becomes known.
    assert (0, 131, 121) in _pixels(render_sanitary_plan(scene, "f1", 400, 250))
    assert (0, 131, 121) not in _pixels(render_sanitary_plan(scene, "f2", 400, 250))
    img = render_scene_preview_png(scene, width=360, height=300, coordination_view="sanitary")
    assert (0, 175, 201) in _pixels(img)


def test_preview_electrical_panels_and_source_guard():
    from app.services.bim_lapin.preview_renderer import render_scene_preview_png
    from app.services.bim_lapin.scene_compiler import coordination_layers

    spec, _, _ = sources()
    devices = [dict(id=str(i), floor_id="f1", x_m=i, y_m=1, type=kind, mounting_height_m=h)
               for i, (kind, h) in enumerate([("outlet", 0), ("light", 2.4), ("switch", None)])]

    def compile_devices():
        return compile_bim_3d_scene(design_run_id=RUN, spec_id=SPEC, input_snapshot=spec,
                                    project_name="Test", project_code="P", electrical_devices=devices)

    scene = compile_devices()
    layers = coordination_layers(scene)
    assert layers["power"][0]["z_m"] == 0
    assert [d["z_m"] for d in layers["lighting"]] == [2.4, None]
    red, yellow = (215, 56, 56), (255, 207, 36)
    for view, expected in [("combined", {red, yellow}), ("lighting", {yellow}), ("power", {red})]:
        png = render_scene_preview_png(scene, width=360, height=300, coordination_view=view)
        assert _pixels(png) & {red, yellow} == expected
    with pytest.raises(ValueError, match="Unknown coordination"):
        render_scene_preview_png(scene, coordination_view="other")
    scene["electrical_devices"].append(scene["electrical_devices"][0])
    with pytest.raises(ValueError, match="Ambiguous"):
        coordination_layers(scene)
    spec["architecture_geometry"]["design_run_id"] = "foreign"
    with pytest.raises(ValueError, match="lineage mismatch"):
        compile_devices()
    spec["architecture_geometry"]["design_run_id"] = RUN
    devices[0]["mounting_height_m"] = False
    with pytest.raises(ValueError, match="invalid source"):
        compile_devices()


def test_preview_legacy_stack_only_from_issued_origin():
    from app.services.generators.sanitary_route_model import (
        SanitaryNode, SanitaryRouteModelError, _legacy_stack_origin,
    )

    stack = SanitaryNode("s", "stack", "S", 1, 1, 1, "derived_preliminary")
    _, calc, routes = sources()
    reg = calc["route_measurements"]
    routes[0]["route_id"] = "STACK-OUT-01"
    assert _legacy_stack_origin(stack, reg, routes).x_m == 2
    assert _legacy_stack_origin(stack, dict(reg, axis_binding="sha256/1"), routes) is stack
    assert _legacy_stack_origin(stack, dict(reg, model_hash="b"*64), routes) is stack
    assert _legacy_stack_origin(stack, reg, [dict(routes[0], floor_number=2)]) is stack
    assert _legacy_stack_origin(stack, reg, routes * 2) is stack
    routes[0]["points"][0]["x_m"] = math.nan
    with pytest.raises(SanitaryRouteModelError, match="Invalid saved stack"):
        _legacy_stack_origin(stack, reg, routes)


def test_no_fabricated_height_or_body():
    args = sources()
    orig = copy.deepcopy(args)
    scene = compile_case(*args)
    content = render_ifc4_step(scene)
    assert content == render_ifc4_step(compile_case(*args)) and args == orig
    assert content.count("=IFCPIPESEGMENT(") == content.count("=IFCSANITARYTERMINAL(") == 1
    assert ".TOILETPAN." in content and "DRAIN-1" in content and "FX-1" in content
    assert "plan_projection_only" in content and "source_xyz_centerline" not in content
    assert "FootPrint" in content and "ClashReady" in content
    assert content.count("'ClashReady',$,IFCBOOLEAN(.F.)") == 2


@pytest.mark.parametrize("change", [
    "foreign_run", "foreign_spec", "room", "floor", "fixture_duplicate", "route_duplicate",
    "hash", "nan", "inf", "zero_dn", "dn_mismatch", "wrong_z", "short", "length", "host",
    "count", "system", "conflicting_floor", "unknown_id", "negative_width", "boolean_x",
])
def test_rejects_inconsistent_sources(change):
    spec, calc, pipes = sources()
    f, r, p = calc["fixtures"][0], calc["route_measurements"]["rows"][0], pipes[0]
    if change == "foreign_run":
        spec["architecture_geometry"]["design_run_id"] = "other"
    elif change == "foreign_spec":
        spec["architecture_geometry"]["spec_id"] = "other"
    elif change == "room":
        f["room_id"] = "no"
    elif change == "floor":
        f["floor_number"] = 2
    elif change == "fixture_duplicate":
        calc["fixtures"].append(dict(f))
    elif change == "route_duplicate":
        pipes.append(dict(p))
    elif change == "hash":
        p["source_ref"]["source_model_hash"] = "b"*64
    elif change == "nan":
        f["x_m"] = math.nan
    elif change == "inf":
        p["points"][0]["y_m"] = math.inf
    elif change == "zero_dn":
        r["diameter_mm"] = 0
    elif change == "dn_mismatch":
        p["diameter_mm"] = 40
    elif change == "wrong_z":
        p["points"][1]["z_m"] = 0
    elif change == "short":
        p["points"].pop()
    elif change == "length":
        r["length_m"] = 2
    elif change == "host":
        p["fixture_id"] = "FX-2"
    elif change == "count":
        calc["route_measurements"]["missing_z_count"] = 0
    elif change == "system":
        p["route_type"] = "vent"
    elif change == "conflicting_floor":
        p["floor_number"] = 2
    elif change == "unknown_id":
        p["route_id"] = "ghost"
    elif change == "negative_width":
        f["presentation"]["width_mm"] = -1
    elif change == "boolean_x":
        f["x_m"] = False
    with pytest.raises(ValueError):
        compile_case(spec, calc, pipes)


def test_explicit_zero_and_vertical_axis_survive():
    spec, calc, pipes = sources()
    reg = calc["route_measurements"]
    reg.update(missing_z_count=0, plan_only_count=0)
    reg["rows"][0].update(length_basis="source_xyz_centerline", missing_z=0)
    pipes[0]["points"] = [{"x_m": 2, "y_m": 3, "z_m": 0}, {"x_m": 2, "y_m": 3, "z_m": -1}]
    text = render_ifc4_step(compile_case(spec, calc, pipes))
    assert "'Axis','Curve3D'" in text and "source_xyz_centerline" in text
    assert "IFCSWEPTDISKSOLID(" not in text


def test_legacy_missing_path_is_not_promoted():
    spec, calc, pipes = sources()
    text = render_ifc4_step(compile_case(spec, calc, []))
    assert "path_unavailable" in text
    assert "IFCPIPESEGMENT(" in text and "IFCSANITARYTERMINAL(" in text
    assert "IFCPIPESEGMENT(" not in render_ifc4_step(compile_case(spec, None, []))


def test_schematic_riser_does_not_become_measurable_pipe():
    spec, calc, pipes = sources()
    spec["architecture_geometry"]["floors"].append({"floor_number": 2, "id": "f2", "level_z_m": 3.2})
    reg = calc["route_measurements"]
    reg.update(plan_only_count=0, schematic_riser_count=1)
    reg["rows"][0].update(floor=None, from_floor=1, to_floor=2, length_basis="schematic_riser", length_m=None)
    pipes[0].update(floor_number=None, start_floor_number=1, end_floor_number=2)
    scene = compile_case(spec, calc, pipes)
    assert "IFCPIPESEGMENT(" not in render_ifc4_step(scene)
    assert scene["sanitary"]["schematic_ids"] == ["DRAIN-1"]


@pytest.mark.asyncio
async def test_generator_and_lapin_use_same_route_data(monkeypatch):
    from app.api import bim_lapin as api

    spec, calc, pipes = sources()
    payload = GeneratorInput(project_id=UUID(RUN), project_name="Test", project_code="P",
        design_run_id=UUID(RUN), spec_id=UUID(SPEC), spec_version=1, spec_json=spec,
        calc_results={"sanitary": calc}, house_ledger={"sanitary": {"pipe_routes": pipes}})
    output = await BIMModelGenerator().generate(payload)
    assert output.content.count(b"IFCPIPESEGMENT(") == 1
    assert b"IFCSANITARYTERMINAL(" in output.content
    persisted = SimpleNamespace(id="p1", segment_type="drain", diameter_mm=50, pipe_material="PVC",
        source_status="derived_preliminary", properties={"segment_id": "DRAIN-1", "fixture_id": "FX-1",
        "floor_number": 1, "points": pipes[0]["points"], "lineage": {"source_model_hash": "a"*64}})
    project = SimpleNamespace(code="P", name="Test")

    async def result_rows(db, run_id):
        return [SimpleNamespace(discipline="sanitary", output_data=calc)]

    async def execute(query):
        return SimpleNamespace(scalars=lambda: SimpleNamespace(first=lambda: project, all=lambda: [persisted]))

    monkeypatch.setattr(api, "get_calc_results_for_run", result_rows)
    run = SimpleNamespace(id=UUID(RUN), spec_id=UUID(SPEC), project_id=UUID(RUN),
                          status="completed", input_snapshot=spec)
    scene, _ = await api._build_scene_for_run(SimpleNamespace(execute=execute), run)
    assert render_ifc4_step(scene).encode() == output.content


@pytest.mark.parametrize("missing", [True, False])
def test_real_zero_elevation_distinguishable_from_missing(missing):
    spec, calc, pipes = sources()
    reg = calc["route_measurements"]
    pipes[0]["points"][0]["z_m"] = 0
    if not missing:
        pipes[0]["points"][1]["z_m"] = 0
    count = int(missing)
    reg.update(missing_z_count=count, plan_only_count=count)
    reg["rows"][0].update(missing_z=count, length_basis="plan_projection_only" if missing else "source_xyz_centerline")
    text = render_ifc4_step(compile_case(spec, calc, pipes))
    assert ("'Axis','Curve3D'" in text) == (not missing)
    assert text.count("'ClashReady',$,IFCBOOLEAN(.F.)") == 2


@pytest.mark.parametrize("fault", ["nan_z", "wrong_basis", "duplicate_point", "bad_floor", "no_label",
                                   "bad_count", "altered_length", "swapped_source_id"])
def test_source_contract_fail_closed(fault):
    spec, calc, pipes = sources()
    reg = calc["route_measurements"]
    row = reg["rows"][0]
    if fault == "nan_z":
        pipes[0]["points"][0]["z_m"] = float("nan")
    elif fault == "wrong_basis":
        row["length_basis"] = "source_xyz_centerline"
    elif fault == "duplicate_point":
        pipes[0]["points"].append(dict(pipes[0]["points"][-1]))
        row["missing_z"] = reg["missing_z_count"] = 3
    elif fault == "bad_floor":
        row["floor"] = True
    elif fault == "no_label":
        row["system"] = pipes[0]["route_type"] = ""
    elif fault == "bad_count":
        reg["plan_only_count"] = False
    elif fault == "altered_length":
        row["length_m"] = 1.002
    elif fault == "swapped_source_id":
        pipes.append(dict(pipes[0], route_id="DRAIN-2"))
        reg["rows"].append(dict(row, segment_id="DRAIN-2"))
        reg.update(missing_z_count=4, plan_only_count=2)
    with pytest.raises(ValueError):
        compile_case(spec, calc, pipes)


def test_xyz_cannot_be_claimed_without_the_persisted_axis():
    spec, calc, _ = sources()
    reg = calc["route_measurements"]
    reg.update(missing_z_count=0, plan_only_count=0)
    reg["rows"][0].update(length_basis="source_xyz_centerline", missing_z=0)
    with pytest.raises(ValueError, match="Missing persisted XYZ"):
        compile_case(spec, calc, [])


@pytest.mark.parametrize("fault", ["shift", "reverse", "fixture", "no_axis", "missing_hash", "duplicate_room"])
def test_persisted_axis_binding_rejects_same_length_substitution(fault):
    from app.services.mep_design_basis import sanitary_axis_digest

    spec, calc, pipes = sources()
    reg = calc["route_measurements"]
    row = reg["rows"][0]
    reg["axis_binding"] = "sha256/1"
    row["axis_sha256"] = sanitary_axis_digest("DRAIN-1", "FX-1", pipes[0]["points"])
    assert "FootPrint" in render_ifc4_step(compile_case(spec, calc, pipes))
    if fault == "shift":
        for point in pipes[0]["points"]:
            point["x_m"] += 1
    elif fault == "reverse":
        pipes[0]["points"].reverse()
    elif fault == "fixture":
        calc["fixtures"].append(dict(calc["fixtures"][0], fixture_id="FX-2"))
        pipes[0]["fixture_id"] = "FX-2"
    elif fault == "no_axis":
        pipes.clear()
    elif fault == "missing_hash":
        del row["axis_sha256"]
    elif fault == "duplicate_room":
        spec["architecture_geometry"]["rooms"].append(dict(spec["architecture_geometry"]["rooms"][0]))
    with pytest.raises(ValueError):
        compile_case(spec, calc, pipes)


def test_axis_binding_distinguishes_missing_elevation_and_zero():
    from app.services.mep_design_basis import sanitary_axis_digest

    point = dict(x_m=0, y_m=1)
    digest = sanitary_axis_digest("A", None, [point])
    assert digest == sanitary_axis_digest("A", None, [dict(x_m=0.0, y_m=1.0, z_m=None)])
    assert digest != sanitary_axis_digest("A", None, [dict(point, z_m=0)])
    assert digest != sanitary_axis_digest("B", None, [point])


@pytest.mark.parametrize("status,expected", [
    ("engineer_verified", "confirmed"), ("derived_preliminary", "inferred"),
    ("calculated", "inferred"), ("user_provided", "unverified"), ("needs_data", "unverified"),
])
def test_vertex_provenance_preserves_real_zero_and_missing(status, expected):
    from app.services.mep_design_basis import sanitary_axis_digest, sanitary_elevation_evidence

    spec, calc, pipes = sources()
    route, = pipes
    route["points"][0]["z_m"] = 0.0
    route["source_ref"]["source_status"] = status
    register = calc["route_measurements"]
    row, = register["rows"]
    register.update(axis_binding="sha256/1", missing_z_count=1, elevation_binding="vertex/1")
    row.update(missing_z=1, axis_sha256=sanitary_axis_digest("DRAIN-1", "FX-1", route["points"]),
               elevation_evidence=sanitary_elevation_evidence(route["points"], status))
    assert row["elevation_evidence"] == {
        "source_status": status, "vertices": [expected, "missing"], "zero_indices": [0],
    }
    assert "FootPrint" in render_ifc4_step(compile_case(spec, calc, pipes))
    row["elevation_evidence"]["vertices"][1] = "confirmed"
    with pytest.raises(ValueError, match="elevation provenance"):
        compile_case(spec, calc, pipes)
    del row["elevation_evidence"]
    with pytest.raises(ValueError, match="elevation provenance"):
        compile_case(spec, calc, pipes)


@pytest.mark.parametrize("invalid", [False, float("inf"), float("nan"), "0"])
def test_invalid_elevation_does_not_create_a_real_zero(invalid):
    from app.services.mep_design_basis import sanitary_elevation_evidence

    with pytest.raises(ValueError, match="elevation"):
        sanitary_elevation_evidence([{"z_m": invalid}], "engineer_verified")


def test_draft_routes_keep_world_axes_and_reference_points_separate_from_indoor_takeoff():
    from app.services.bim_lapin.scene_compiler import coordination_layers
    from app.services.sanitary_site_works import SCHEMA
    from tests.helpers.coordination_readback import check_step

    spec, calc, pipes = sources()
    spec["architecture_geometry"]["floors"][0]["level_z_m"] = .5
    site = {"id": "SW-01", "from": "CW-01", "to": "WM-01", "diameter_mm": 25, "length_m": 1.,
            "system": "supply", "points": [[0., 0., -.3], [0., 1., -.3]]}
    calc["route_measurements"]["site_works"] = {
        "model_hash": "a"*64, "schema": SCHEMA, "status": "PARTIAL", "pipes": [site],
        "nodes": [{"id": key, "x_m": 0., "y_m": float(i), "level_m": -.3, "kind": "meter", "name": key,
                   "system": "supply"} for i, key in enumerate(["CW-01", "WM-01"])]}
    axis = {"id": "C-01:1", "circuit_id": "C-01", "from": "LP-1", "to": "S1", "layer": "lighting",
            "dn_mm": 20, "length_m": 2., "conductors": 3, "points": [[1, 1, 1], [1, 1, 2], [2, 1, 2]]}
    def compile_axes(axes):
        return compile_bim_3d_scene(design_run_id=RUN, spec_id=SPEC, project_name="Test", project_code="P",
            input_snapshot=spec, sanitary_calc=calc, sanitary_routes=pipes, electrical_routes=axes,
            electrical_devices=[{"id":"S1","type":"switch","floor_id":"f1","mounting_height_m":1.5,"x_m":2.,"y_m":1.,
                                 "source_status":"preliminary", "mounting":"wall", "label":"S1", "circuit_id":"C-01"}])
    scene = compile_axes([axis])
    viewer = {"storeys": scene["storeys"], "layers": coordination_layers(scene)}
    assert viewer["layers"]["site_status"] == "PARTIAL"
    assert not viewer["layers"]["xyz"] and len(viewer["layers"]["xy"]) == 1
    text = render_ifc4_step(scene)
    check_step(text, viewer)
    for field in ("ConduitLength", "SitePipeLength"):
        with pytest.raises(AssertionError):
            check_step(text.replace(field, "CentrelineLength"), viewer)
    shifted = copy.deepcopy(viewer)
    for point in shifted["layers"]["conduits"][0]["points"]:
        point[0] += .1
    with pytest.raises(AssertionError):
        check_step(text, shifted)
    with pytest.raises(ValueError, match="duplicate"):
        compile_axes([axis, axis])
    with pytest.raises(ValueError, match="length"):
        compile_axes([{**axis, "length_m": 99}])
    calc["route_measurements"]["site_works"]["model_hash"] = "b"*64
    with pytest.raises(ValueError, match="another sanitary model"):
        compile_axes([axis])
