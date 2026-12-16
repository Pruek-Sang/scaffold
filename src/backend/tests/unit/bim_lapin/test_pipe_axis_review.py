"""RF05 axis controls in metres, independent of the draft pilot geometry."""
import pytest

from app.services.bim_lapin.pipe_axis_review import screen_pipe_axes


def scene(*points):
    return {
        "lineage": {"design_run_id": "test-run"},
        "storeys": [{"id": "floor-A"}],
        "beams": [{"id": "B-1", "start_m": [0, 0], "end_m": [4, 0], "width_m": .2,
                   "top_z_m": 3., "depth_m": .4}],
        "slabs": [{"id": "F-1", "exterior_m": [[0, 0], [4, 0], [4, 4], [0, 4]],
                   "holes_m": [[[1, 1], [1, 2], [2, 2], [2, 1]]], "z_top_m": .0,
                   "thickness_m": .15}],
        "sanitary": {"pipes": [{"id": "P-1", "points": points}],
                     "schematic_ids": ["schematic"]},
    }


@pytest.mark.parametrize("start,finish,hit", [
    ((2, -1, 2.8), (2, 1, 2.8), "B-1"),
    ((2, -1, 3.1), (2, 1, 3.1), None),
    ((2, -1, 1.), (2, 1, 3.), None),  # Z overlaps elsewhere on a sloping leg.
    ((2, -1, 2.), (2, 1, 3.6), "B-1"),
    ((2, 0, 2.), (2, 0, 3.1), "B-1"),
    ((3, 1, 1.), (3, 1, -.3), "F-1"),
    ((3, 1, 0.), (3, 1, .3), "F-1"),
    ((1.5, 1.5, 1.), (1.5, 1.5, -.3), None),  # real opening
])
def test_source_span_and_holes(start, finish, hit):
    for first, last in ((start, finish), (finish, start)):
        audit = screen_pipe_axes(scene(first, last))
        assert audit["complete_axes"] == 1
        assert [r["element_id"] for r in audit["hard_axis_intersections"]] == ([hit] if hit else [])
        assert audit["status"] == ("CONFLICT" if hit else "NEEDS_EVIDENCE")
        if hit:
            x, y, z = audit["hard_axis_intersections"][0]["xyz_m"]
            if hit == "B-1":
                assert 0 <= x <= 4 and -.1 <= y <= .1 and 2.6 <= z <= 3
            else:
                assert -.15 <= z <= 0
        assert audit["schematic_risers"] == ["schematic"]


def test_partial_axis_checks_known_leg_without_assuming_unknown_zero():
    audit = screen_pipe_axes(scene((2, -1, 2.8), (2, 1, 2.8), (2, 3, None)))
    assert audit["xyz_leg_solid_tests"] == 2
    assert audit["unresolved_axes"] == [{"pipe_id": "P-1", "reason": "missing_z", "vertices": [2]}]
    assert audit["complete_axes"] == 0
    assert [r["element_id"] for r in audit["hard_axis_intersections"]] == ["B-1"]
    coverage = audit["pair_coverage"]
    assert coverage["beams"] == {"tested": 1, "missing": 1, "not_applicable": 0}
    assert coverage["slabs"] == {"tested": 1, "missing": 1, "not_applicable": 0}
    assert coverage["conduit_and_tray_xyz"]["missing"] == 2
    assert coverage["shaft_and_sleeve_authorization"]["missing"] == 2
    assert coverage["cabinet"]["missing"] == 2
    assert coverage["schematic_risers"] == {"tested": 0, "missing": 0, "not_applicable": 1}


def test_cabinet_and_work_projection_are_separate():
    panel = {"panel_id": "LP-1", "floor_id": "floor-A", "placement_review": {
        "source_sha256": "b" * 64, "floor_id": "floor-A", "panel_id": "LP-1",
        "cabinet_xy_m": [[0, 1], [.2, 1], [.2, 2], [0, 2]], "bottom_z_m": 1., "top_z_m": 1.5,
        "working_xy_m": [[.2, 1], [1, 1], [1, 2], [.2, 2]],
    }}
    result = screen_pipe_axes(scene((.5, .5, None), (.5, 2.5, None)), panel)
    assert not result["hard_axis_intersections"] and len(result["work_area_projections"]) == 1
    assert result["complete_axes"] == 0 and result["panel_work_area"] == "plan_only"
    assert result["pair_coverage"]["panel_plan"]["tested"] == 1
    upper = scene((.5, .5, None), (.5, 2.5, None))
    upper["storeys"].append({"id": "floor-B"})
    upper["sanitary"]["pipes"][0]["floor_id"] = "floor-B"
    other = screen_pipe_axes(upper, panel)
    assert not other["work_area_projections"]
    assert other["pair_coverage"]["panel_plan"]["not_applicable"] == 1
    upper["sanitary"]["pipes"][0]["cross_storey"] = True
    assert screen_pipe_axes(upper, panel)["work_area_projections"]
    body = screen_pipe_axes(scene((.1, .5, 1.2), (.1, 2.5, 1.2)), panel)
    assert not body["work_area_projections"]
    assert [r["element_id"] for r in body["hard_axis_intersections"]] == ["LP-1"]
    with pytest.raises(ValueError, match="mismatch"):
        screen_pipe_axes(scene((.1, .5, 1.2), (.1, 2.5, 1.2)), dict(panel, floor_id="wrong"))


def test_non_finite_xyz_is_rejected():
    with pytest.raises(ValueError, match="Invalid pipe coordinate"):
        screen_pipe_axes(scene((1, 2, .2), (2, 2, float("nan"))))


@pytest.mark.asyncio
async def test_export_and_viewer_report_same_unresolved_pipe():
    from uuid import UUID

    from app.services.bim_lapin.scene_compiler import coordination_layers
    from app.services.generators.base import GeneratorInput
    from app.services.generators.bim_model_generator import BIMModelGenerator
    from tests.unit.bim_lapin.test_sanitary_ifc import RUN, SPEC, compile_case, sources

    spec, calc, pipes = sources()
    layers = coordination_layers(compile_case(spec, calc, pipes))
    output = await BIMModelGenerator().generate(GeneratorInput(
        project_id=UUID(RUN), project_name="Test", project_code="P", spec_id=UUID(SPEC),
        design_run_id=UUID(RUN), spec_version=1, spec_json=spec,
        calc_results={"sanitary": calc}, house_ledger={"sanitary": {"pipe_routes": pipes}},
    ))
    review = layers["pipe_axis_review"]
    assert review == output.metadata["pipe_axis_review"]
    assert review["run_id"] == RUN
    assert review["complete_axes"] == 0 and review["xyz_leg_solid_tests"] == 0
    assert review["unresolved_axes"][0]["vertices"] == [0, 1]
    assert output.metadata["sanitary_clash_ready"] is False
