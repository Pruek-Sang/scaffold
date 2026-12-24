"""A-12 historical roof closures retain their cut geometry without a declared finish."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.services.bim_lapin.preview_renderer import _structure_mesh, render_scene_preview_png
from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene
from app.services.bim_lapin.section_cut_mesh import SectionCut, cut_faces
from app.services.generators.arch_3d_section_sheet import cut_specifications
from tests.unit.test_phase3_4_bim_and_sheets import _sample_snapshot

_UNSPECIFIED = "ยังไม่ระบุวัสดุฝ้า"
_CUT = SectionCut("A-A", (0.0, 1.0), (6.0, 1.0))


def _report(boards: list[dict[str, Any]]) -> dict[str, Any]:
    scene: dict[str, Any] = {"ceilings": boards, "walls": [], "slabs": []}
    report: dict[str, Any] = {}
    render_scene_preview_png(
        scene, mode="technical_hidden_line", width=240, height=160, supersample=1,
        show_site=False, section=_CUT, section_report=report,
    )
    return report


def test_historical_roof_closure_keeps_the_cut_and_its_opening() -> None:
    snapshot = _sample_snapshot()
    geometry = snapshot["architecture_geometry"]
    upper = next(floor for floor in geometry["floors"] if floor["floor_number"] == 2)
    boundary = sorted(
        (point for point in geometry["boundaries"] if point["floor_id"] == upper["id"]),
        key=lambda point: point["vertex_order"],
    )
    # The upper room spans 6 x 3 m. Cut across a 1 m opening in its plate.
    upper["floor_plate_source"] = {"regions": [{
        "exterior_m": [[point["x_m"], point["y_m"]] for point in boundary],
        "holes_m": [[[2.0, 0.5], [3.0, 0.5], [3.0, 1.5], [2.0, 1.5]]],
    }]}
    scene = compile_bim_3d_scene(
        design_run_id=str(uuid.uuid5(uuid.NAMESPACE_DNS, "legacy-ceiling-section")),
        project_name="Legacy closure", project_code="P-LEGACY",
        spec_id=snapshot["spec_id"], input_snapshot=snapshot,
    )
    board, = scene["ceilings"]
    assert "material_ref" not in board
    triangles, owners = _structure_mesh({"ceilings": [board]}, first_id=7)
    assert owners == {7: ("ceiling", None)}
    _, faces = cut_faces(triangles, _CUT)
    style, face = faces[7]
    assert style == "ceiling"
    assert face.bounds == pytest.approx((0.0, board["z_top_m"] - 0.02, 6.0, board["z_top_m"]))
    assert face.area == pytest.approx((6.0 - 1.0) * 0.02)
    report = _report([board])
    assert report["materials"] == ["cut_board"]
    assert report["codes"] == {"ceiling": [_UNSPECIFIED]}
    assert cut_specifications(scene, [], [report]) == {"cut_board": _UNSPECIFIED}
    assert "material_ref" not in board


@pytest.mark.parametrize("legacy_crosses", [False, True])
def test_specified_finish_survives_and_only_cut_closures_are_named(legacy_crosses: bool) -> None:
    finish = "ARCH-CEIL-GYP9"
    known: dict[str, Any] = {
        "id": "finish-1", "material_ref": finish, "z_top_m": 2.72, "thickness_m": 0.02,
        "exterior_m": [[0, 0], [3, 0], [3, 2], [0, 2]],
    }
    y = 0 if legacy_crosses else 2
    legacy: dict[str, Any] = {
        "id": "ceil-slab-2", "z_top_m": 5.98, "thickness_m": 0.02,
        "exterior_m": [[3, y], [6, y], [6, y + 2], [3, y + 2]],
    }
    report = _report([known, legacy])
    expected = [finish, _UNSPECIFIED] if legacy_crosses else [finish]
    assert report["materials"] == ["cut_board"]
    assert report["codes"] == {"ceiling": expected}
    notes = cut_specifications({"walls": [], "slabs": []}, [], [report])
    assert notes == {"cut_board": ", ".join(expected)}
