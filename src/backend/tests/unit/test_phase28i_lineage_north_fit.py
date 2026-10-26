"""Non-graphic provenance and final-ink north placement must not inflate scale."""
from io import StringIO

import ezdxf
from ezdxf import bbox
import pytest

from app.services.generators.dxf_generator import CompositeAssembler
from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
from app.services.generators.discipline_dxf_package import _draw_wcs_north_arrow, _normalize_text_for_scale


def test_lineage_is_roundtrip_metadata_not_a_plotted_origin_point():
    assembler = CompositeAssembler()
    physical = assembler.msp.add_line((10000., 20000.), (20000., 30000.), dxfattribs={"layer": "A-WALL"})
    before = bbox.extents((physical,))
    assembler.add_anchor((0., 0.), "actual-unit-audit", 1, "project-1", "spec-1", "run-1", "export-1")
    after = bbox.extents(assembler.msp)
    assert tuple(after.extmin) == tuple(before.extmin) and tuple(after.extmax) == tuple(before.extmax), "LINEAGE_METADATA_INFLATES_GRAPHIC_EXTENTS"
    assert len(list(assembler.msp)) == 1
    document = ezdxf.read(StringIO(assembler.write_buffer().decode("utf-8")))
    record = document.rootdict["SCAFFOLD_LINEAGE_F1"]
    values = [tag.value for tag in record.tags]
    for expected in ("actual-unit-audit", "floor:1", "project_id:project-1", "spec_id:spec-1",
                     "design_run_id:run-1", "export_id:export-1"):
        assert expected in values
    assert any(tag.code == 10 and tuple(tag.value) == (0., 0., 0.) for tag in record.tags)


def test_lineage_xrecord_uses_native_normal_group_codes_not_xdata_codes():
    assembler = CompositeAssembler()
    assembler.add_anchor((12., 34.), "audit", 2, "project", "spec", "run", "export")
    record = assembler.doc.rootdict["SCAFFOLD_LINEAGE_F2"]
    assert [tag.code for tag in record.tags] == [1, 1, 1, 1, 1, 1, 10], "INVALID_NATIVE_XRECORD_PAYLOAD_CODES"
    assert tuple(record.tags[-1].value) == (12., 34., 0.)


@pytest.mark.parametrize("translation", [(0., 0.), (100000., 200000.), (-100000., -200000.)])
def test_sanitary_north_uses_final_ink_not_detached_annotation_extents(translation):
    assembler = CompositeAssembler()
    space = assembler.msp
    dx, dy = translation
    body = space.add_lwpolyline([(5000.+dx, 10000.+dy), (17000.+dx, 10000.+dy),
                                (17000.+dx, 26000.+dy), (5000.+dx, 26000.+dy)],
                               close=True, dxfattribs={"layer": "A-WALL"})
    policy = CadViewportPolicy(preferred_scale=50, allowed_scales=(50, 75, 100),
        allowed_twists_deg=(0, 90), annotation_rail_width_mm=46.,
        top_annotation_band_height_mm=12., bottom_annotation_band_height_mm=35.)
    sheet = CadSheetContract("P-201", "P-201", "SANITARY PLAN", "sanitary_plan", 1,
                             (), "preliminary", "1:50", viewport_policy=policy)
    north, _ = _draw_wcs_north_arrow(assembler.doc, space, sheet=sheet, discipline="sanitary",
        bounds=(5000.+dx, 10000.+dy, 27000.+dx, 36000.+dy), building_rotation_deg=0.)
    vertices = tuple(body.get_points("xyb"))
    bounds, solution = _normalize_text_for_scale([body, *north], "1:50", viewport_policy=policy,
        sheet_context="P-201", model_kind="sanitary_plan")
    assert solution.scale == 100
    assert tuple(body.get_points("xyb")) == vertices
    stem = north[0]
    assert tuple(stem.dxf.end-stem.dxf.start) == (0., 800., 0.)
    assert stem.dxf.start.x == pytest.approx(17900.+dx)
    assert stem.dxf.start.y == pytest.approx(25100.+dy)
    assert north[-1].plain_text() == "N" and north[-1].dxf.height >= 250.
    assert bounds[2]-bounds[0] < 14000. and bounds[3]-bounds[1] < 18000.
