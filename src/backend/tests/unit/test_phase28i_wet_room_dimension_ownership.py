"""Real DXF unit controls for source-owned wet-room detail dimensions."""
import ezdxf
import pytest

from app.services.generators.discipline_dxf_package import (
    _select_sanitary_entities,
    _wet_room_detail_source,
    _xdata_value,
)


def test_actual_detail_scale_rebuilds_dimension_cache_without_moving_endpoints():
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.discipline_dxf_package import _normalize_text_for_scale
    from app.services.generators.cad_quality import _dimension_graphics_errors

    doc = CompositeAssembler().doc
    dim = doc.modelspace().add_aligned_dim(
        (0, 0), (1800, 0), distance=300, dimstyle="SCAFFOLD-DIM-PLAN-1-50",
        dxfattribs={"layer": "A-DIMS"})
    dim.render()
    before = tuple(dim.dimension.dxf.defpoint2), tuple(dim.dimension.dxf.defpoint3)
    _, solution = _normalize_text_for_scale([dim.dimension], "1:25")
    assert solution.scale == 25
    assert dim.dimension.dxf.dimstyle == "SCAFFOLD-DIM-PLAN-1-25"
    assert dim.dimension.get_measurement() == 1800
    assert before == (tuple(dim.dimension.dxf.defpoint2), tuple(dim.dimension.dxf.defpoint3))
    style = doc.dimstyles.get(dim.dimension.dxf.dimstyle)
    assert style.dxf.dimscale == 25 and style.dxf.dimtxt == 2.5
    assert not _dimension_graphics_errors(doc, "DETAIL-25", default_scale=25)


@pytest.mark.parametrize("selected", [1, 2])
def test_detail_keeps_only_its_original_room_dimensions(selected):
    doc = ezdxf.new("R2013")
    doc.appids.new("SCAFFOLD")
    expected = {}
    for index in (1, 2):
        x = (index-1)*3000
        outline = doc.modelspace().add_lwpolyline(
            [(x, 0), (x+2000, 0), (x+2000, 2500), (x, 2500)],
            close=True, dxfattribs={"layer": "A-ROOM"})
        outline.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, f"object-{index}"),
                                     (1000, f"room_id=room-{index}")])
        fixture = doc.modelspace().add_circle((x+1000, 1000), 200, dxfattribs={"layer": "S-FIXT"})
        fixture.set_xdata("SCAFFOLD", [(1000, f"room_id=room-{index}"),
                                     (1000, f"fixture_id=fixture-{index}")])
        for suffix, end, base, angle in (
            ("width", (x+2000, 0), (x, -300), 0),
            ("length", (x, 2500), (x-300, 0), 90),
        ):
            dim = doc.modelspace().add_linear_dim(
                base=base, p1=(x, 0), p2=end, angle=angle, dxfattribs={"layer": "A-DIMS"})
            dim.render()
            identity = f"room-{index}-{suffix}"
            dim.dimension.set_xdata("SCAFFOLD", [(1000, "DIM"), (1000, f"dim_id={identity}")])
            if index == selected:
                expected[identity] = dim.dimension
    result = _wet_room_detail_source(doc, f"room-{selected}")
    assert result is not None
    actual = {_xdata_value(e, "dim_id"): e for e in result[0] if e.dxftype() == "DIMENSION"}
    assert set(actual) == set(expected), "WET_ROOM_OWNED_DIMENSIONS_MISSING_OR_FOREIGN"
    for identity, entity in expected.items():
        assert actual[identity] is entity
        assert actual[identity].get_measurement() == (2000 if identity.endswith("width") else 2500)
    overview = _select_sanitary_entities(doc, {"A-ROOM", "S-FIXT", "A-DIMS"})
    assert not any(e.dxftype() == "DIMENSION" for e in overview)


@pytest.mark.parametrize("twist", [0, 90])
@pytest.mark.parametrize("angle", [0, 90])
def test_dimension_text_remains_upright_in_final_paper_view(twist, angle):
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.discipline_dxf_package import _normalize_text_for_scale
    from app.services.generators.cad_package_contract import CadViewportPolicy

    doc = CompositeAssembler().doc
    end = (1800, 0) if angle == 0 else (0, 2200)
    dim = doc.modelspace().add_linear_dim(
        base=(300, 300), p1=(0, 0), p2=end, angle=angle,
        dimstyle="SCAFFOLD-DIM-PLAN-1-50", dxfattribs={"layer": "A-DIMS"})
    dim.render()
    points = tuple(dim.dimension.dxf.defpoint2), tuple(dim.dimension.dxf.defpoint3)
    _, solution = _normalize_text_for_scale([dim.dimension], "1:25",
        viewport_policy=CadViewportPolicy(preferred_scale=25, allowed_scales=(25,), allowed_twists_deg=(twist,)))
    text = [e for e in dim.dimension.virtual_entities() if e.dxftype() == "MTEXT"]
    assert len(text) == 1
    paper_angle = (text[0].get_rotation() + solution.twist_deg) % 360
    assert paper_angle <= 90 or paper_angle >= 270, f"DIMENSION_TEXT_UPSIDE_DOWN:{paper_angle}"
    assert points == (tuple(dim.dimension.dxf.defpoint2), tuple(dim.dimension.dxf.defpoint3))
