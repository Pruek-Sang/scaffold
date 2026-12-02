"""Real DXF dimension glyph placement, source preservation and frame invariance."""

import io
import math

import ezdxf
from ezdxf import bbox
import pytest

from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.dxf_architectural_views import _add_measurement_annotation


def drawing(start, end):
    document = ezdxf.new("R2010")
    document.appids.new(APPID_SCAFFOLD)
    document.layers.new("A-DIMS")
    tags = [
        (1000, "RCP_DIMENSION"),
        (1000, "source_status=calculated_from_room_boundaries"),
    ]
    count = _add_measurement_annotation(
        document.modelspace(),
        start=start,
        end=end,
        label="14.50 m",
        layer="A-DIMS",
        xdata=tags,
        text_height=130.0,
    )
    assert count == 4
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    assert len(reopened.modelspace()) == 4
    (text,) = reopened.modelspace().query("TEXT")
    lines = list(reopened.modelspace().query("LINE"))
    assert len(lines) == 3
    assert tuple(lines[0].dxf.start)[:2] == start and tuple(lines[0].dxf.end)[:2] == end
    assert text.dxf.text == "14.50 m" and text.dxf.height == 130.0
    assert [(tag.code, tag.value) for tag in text.get_xdata(APPID_SCAFFOLD)] == tags
    normal = (
        -(end[1] - start[1]) / math.dist(start, end) * 90.0,
        (end[0] - start[0]) / math.dist(start, end) * 90.0,
    )
    for line, point in zip(lines[1:], (start, end), strict=True):
        assert tuple(line.dxf.start)[:2] == pytest.approx(
            (point[0] - normal[0], point[1] - normal[1])
        )
        assert tuple(line.dxf.end)[:2] == pytest.approx(
            (point[0] + normal[0], point[1] + normal[1])
        )
    return text


@pytest.mark.parametrize("angle", [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0])
def test_dimension_text_is_readable_parallel_and_offset_normal_to_its_source(angle):
    start = (2075.0, 3075.0)
    end = (
        start[0] + 14500.0 * math.cos(math.radians(angle)),
        start[1] + 14500.0 * math.sin(math.radians(angle)),
    )
    text = drawing(start, end)
    rotation = float(text.dxf.rotation)
    assert -90.0 <= rotation <= 90.0, "M1_DIMENSION_TEXT_UPSIDE_DOWN"
    parallel = abs(math.sin(math.radians(rotation - angle)))
    assert parallel < 1e-10, "M1_DIMENSION_TEXT_NOT_PARALLEL_TO_MEASUREMENT"
    anchor = tuple(text.dxf.align_point)[:2]
    midpoint = ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
    delta = (anchor[0] - midpoint[0], anchor[1] - midpoint[1])
    assert math.hypot(*delta) == pytest.approx(130.0, abs=1e-8)
    tangent = (math.cos(math.radians(rotation)), math.sin(math.radians(rotation)))
    assert abs(delta[0] * tangent[0] + delta[1] * tangent[1]) < 1e-8, (
        "M1_DIMENSION_TEXT_USES_GLOBAL_Y_NOT_NORMAL_OFFSET"
    )


@pytest.mark.parametrize("origin", [(0.0, 0.0), (2075.0, 3075.0)])
@pytest.mark.parametrize("reverse", [False, True])
def test_vertical_measurement_glyph_ink_cannot_extend_right_into_the_plan(
    origin, reverse
):
    start, end = origin, (origin[0], origin[1] + 14500.0)
    text = drawing(*((end, start) if reverse else (start, end)))
    bounds = bbox.extents([text], fast=False)
    assert bounds.has_data
    assert bounds.extmax.x < origin[0], (
        "M2_VERTICAL_DIMENSION_GLYPH_INK_INTRUDES_INTO_SOURCE_PLAN"
    )


@pytest.mark.parametrize("start,end,twist", [((0., 8700.), (0., 0.), 0), ((0., 0.), (8700., 0.), 270)])
def test_frozen_roof_dimension_reads_upward_at_vertical_paper_bearing(start, end, twist):
    from app.services.generators.discipline_dxf_package import _fit_frozen_roof_dimensions

    document = ezdxf.new("R2010")
    document.appids.new(APPID_SCAFFOLD)
    modelspace = document.modelspace()
    tags = [(1000, "roof_plane_id=roof-1"), (1000, "geometry_sha256=frozen-source")]
    plane = modelspace.add_lwpolyline([(300, 300), (8000, 300), (8000, 8000), (300, 8000)], close=True)
    plane.set_xdata(APPID_SCAFFOLD, [(1000, "ROOF_PLANE"), *tags])
    _add_measurement_annotation(
        modelspace, start=start, end=end, label="8.70 m", layer="A-DIMS",
        xdata=[(1000, "ROOF_DIMENSION"), (1000, "width_mm=8700"), *tags],
    )
    strokes = [(line.dxf.start, line.dxf.end) for line in modelspace.query("LINE")]
    _fit_frozen_roof_dimensions(list(modelspace), 75., twist)
    label, = modelspace.query("TEXT")
    assert (label.dxf.rotation + twist) % 360 == pytest.approx(90.)
    assert label.dxf.text == "8.70 m"
    assert [(line.dxf.start, line.dxf.end) for line in modelspace.query("LINE")] == strokes


def test_east_site_dimension_follows_its_stroke_and_clears_the_frontage_marker():
    from app.services.generators.discipline_dxf_package import _reflow_site_annotations

    document = ezdxf.new("R2010")
    document.appids.new(APPID_SCAFFOLD)
    modelspace = document.modelspace()
    parcel = modelspace.add_lwpolyline([(0, 0), (20000, 0), (20000, 12000), (0, 12000)], close=True)
    parcel.set_xdata(APPID_SCAFFOLD, [(1000, "SITE_BOUNDARY")])
    access = modelspace.add_circle((20000, 6000), 125.)
    access.set_xdata(APPID_SCAFFOLD, [(1000, "SITE_ACCESS")])
    tags = [(1000, "SITE_DIMENSION"), (1000, "width_mm=12000"), (1000, "depth_mm=20000")]
    _add_measurement_annotation(
        modelspace, start=(20420., 12000.), end=(20420., 0.), label="12.00 m",
        layer="C-DIMS", xdata=tags, text_height=300.,
    )
    label, = modelspace.query("TEXT")
    label.dxf.rotation = 0.  # WCS projection restores the authored reading direction.
    label.set_placement((20100., 6000.), align=label.get_align_enum())
    strokes = [(line.dxf.start, line.dxf.end) for line in modelspace.query("LINE")]
    _reflow_site_annotations(list(modelspace))
    assert label.dxf.rotation == pytest.approx(90.)
    assert bbox.extents([label], fast=False).extmin.x > access.dxf.center.x + access.dxf.radius
    assert [(line.dxf.start, line.dxf.end) for line in modelspace.query("LINE")] == strokes


def test_dimension_text_ink_is_translation_invariant():
    a = drawing((0.0, 0.0), (0.0, 14500.0))
    b = drawing((2075.0, 3075.0), (2075.0, 17575.0))
    first, second = bbox.extents([a], fast=False), bbox.extents([b], fast=False)
    assert (
        second.extmin.x - first.extmin.x,
        second.extmin.y - first.extmin.y,
    ) == pytest.approx((2075.0, 3075.0))
    assert (
        second.extmax.x - first.extmax.x,
        second.extmax.y - first.extmax.y,
    ) == pytest.approx((2075.0, 3075.0))
