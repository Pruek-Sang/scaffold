"""Real DXF crop selection: fixture labels follow owners, not stray text bounds."""
from __future__ import annotations

import ezdxf
import pytest
from ezdxf.lldxf.tagwriter import TagCollector

from app.services.generators.discipline_dxf_package import _sanitary_plan_zone_source
from app.services.generators.sanitary_fixture_presentation import (
    draw_fixture_contours,
    resolve_fixture_presentation,
)


def _source_tags(space):
    result = []
    for entity in space:
        collector = TagCollector()
        entity.export_dxf(collector)
        result.append(tuple(collector.tags))
    return tuple(result)


@pytest.mark.parametrize("kind", ["TEXT", "MTEXT"])
@pytest.mark.parametrize("position", ["outside", "partial", "inside"])
@pytest.mark.parametrize("fixture_type", ["water_closet", "lavatory", "shower"])
@pytest.mark.parametrize("rotation", [0., 37., 90., 180.])
def test_raw_fixture_label_cannot_enter_crop_without_its_complete_owner(kind, position, fixture_type, rotation):
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    for layer in ("S-FIXT", "S-TEXT", "S-PIPE"):
        document.layers.new(layer)
    space = document.modelspace()
    y = {"outside": 3000., "partial": 1800., "inside": 1000.}[position]
    owner = [(1000, "SANITARY_FIXTURE"), (1000, "fixture_id=fixture-1")]
    contours = draw_fixture_contours(space, fixture_type=fixture_type,
        presentation=resolve_fixture_presentation(fixture_type, {}), center=(1000., y),
        rotation_deg=rotation, layer="S-FIXT", xdata=owner)
    if kind == "TEXT":
        label = space.add_text("SHOWER DN50", dxfattribs={"insert": (100., 500.), "height": 30., "layer": "S-TEXT"})
    else:
        label = space.add_mtext("SHOWER DN50", dxfattribs={"insert": (100., 500.), "char_height": 30., "width": 300., "layer": "S-TEXT"})
    label.set_xdata("SCAFFOLD", owner)
    # Crossing route has the same connected fixture ID but is still real geometry.
    pipe = space.add_line((1000., -100.), (1000., 3500.), dxfattribs={"layer": "S-PIPE"})
    pipe.set_xdata("SCAFFOLD", [(1000, "PIPE"), (1000, "fixture_id=fixture-1"), (1000, "route_id=route-1")])
    before = _source_tags(space)
    selected = _sanitary_plan_zone_source(document, (0., 0., 2000., 2000.))
    assert (label in selected) is (position == "inside"), "SANITARY_CROP_ORPHAN_FIXTURE_LABEL"
    assert all((contour in selected) is (position == "inside") for contour in contours)
    assert pipe in selected, "SANITARY_CROP_CROSSING_ROUTE_DROPPED"
    # Ownership filter must not mutate/delete the full source document.
    assert _source_tags(space) == before
    owned_crop = _sanitary_plan_zone_source(document, (0., 0., 4000., 4000.))
    assert label in owned_crop and all(contour in owned_crop for contour in contours) and pipe in owned_crop
