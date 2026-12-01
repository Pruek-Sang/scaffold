"""Independent architecture source and retained DXF record checks."""
from __future__ import annotations

from collections import Counter
import io
import math

import ezdxf
from ezdxf import bbox
from ezdxf.lldxf.types import TYPE_TABLE
from shapely.geometry import LineString, Polygon

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_font_profile import canonical_cad_font
from app.services.generators.drawing_conventions import extract_orientation
from tests.helpers.report_orientation_cad import expected_site_orientation
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.report_roof_views import _visible_note, verify_roof_view_geometry


GAP_MARKERS = {"ELEVATION_ROOF_SOURCE_GAP", "SECTION_ROOF_SOURCE_GAP"}
POINTER_CODES = {*range(320, 370), *range(390, 400), 480, 481, 1005}
RAW_TOLERANCE_MM = 1e-7


def _handle(record):
    return next((value for code, value in record if code in {5, 105}), None)


def _close(first, second):
    return math.isfinite(first) and math.isfinite(second) and math.isclose(
        first, second, rel_tol=0, abs_tol=RAW_TOLERANCE_MM)


def assert_retained_raw_records(expected, actual, *, error_prefix, geometry_error=None):
    """Compare all retained tags and handle links with the established DXF numeric precision."""
    assert len(expected) == len(actual), (
        f"{error_prefix}_RAW_RECORD_INVENTORY", len(expected), len(actual),
    )
    for before, after in zip(expected, actual, strict=True):
        kind, handle = before[0][1], _handle(before)
        assert before[0] == after[0], (f"{error_prefix}_RAW_TYPE_ORDER", before[0], after[0])
        assert len(before) == len(after), (f"{error_prefix}_RAW_TAG_INVENTORY", kind, handle)
        for (code, value), (other_code, observed) in zip(before, after, strict=True):
            assert code == other_code, (f"{error_prefix}_RAW_TAG_ORDER", kind, handle, code, other_code)
            if value == observed:
                continue
            error = f"{error_prefix}_RAW_TAG_CHANGED"
            if TYPE_TABLE.get(code) is float:
                if _close(float(value), float(observed)):
                    continue
                error = geometry_error or error
            raise AssertionError((error, kind, handle, code, value, observed))


def _source_notes(document, composition, *, layout_field="cad_sheet_id"):
    expected = Counter()
    for plane in composition.roof.planes:
        solved = plane["properties"]["solved_geometry"]
        layouts = [f"ELEV-{direction}" for direction in ("NORTH", "SOUTH", "EAST", "WEST")]
        for section in composition.section_lines:
            cut = LineString([(section.start_x_mm, section.start_y_mm),
                              (section.end_x_mm, section.end_y_mm)])
            if any(Polygon([point[:2] for point in face["vertices_mm"]]).intersection(cut).length > 1e-7
                   for face in solved["faces"]):
                layouts.append(f"SECTION-{section.section_id}")
        expected.update((layout, str(plane["id"]), code)
                        for layout in layouts for code in sorted(set(plane["properties"]["gaps"])))
    notes = [entity for entity in document.modelspace() if markers(entity) & GAP_MARKERS]
    observed = Counter((data(entity).get("sheet_layout"), data(entity).get("roof_plane_id"),
                        data(entity).get("gap_code")) for entity in notes)
    assert expected and observed == expected, ("HISTORICAL_A_SOURCE_NOTE_INVENTORY", expected, observed)
    for entity in notes:
        binding = data(entity)
        plane, = [row for row in composition.roof.planes if str(row["id"]) == binding["roof_plane_id"]]
        assert entity.dxftype() == "TEXT" and entity.dxf.text == binding["gap_code"].replace("_", " "), "HISTORICAL_A_SOURCE_NOTE_TEXT"
        assert binding["source_id"] == str(plane["id"]) and binding["source_table"] == "scaffold.roof_planes.properties.gaps"
        assert binding["geometry_sha256"] == plane["properties"]["solved_geometry"]["geometry_sha256"]
        assert binding["source_status"] == "needs_engineer_input" and _visible_note(document, entity), "HISTORICAL_A_SOURCE_NOTE_VISIBILITY"
        viewport, = [row for row in document.layout(binding[layout_field]).query("VIEWPORT") if row.dxf.id > 1]
        scale = viewport.dxf.view_height / viewport.dxf.height
        assert entity.dxf.height / scale >= 2.5 - 1e-9, "HISTORICAL_A_SOURCE_NOTE_FONT"
        measured = bbox.extents([entity], fast=False)
        assert measured.has_data
        for other in notes:
            if other is entity or data(other)["sheet_layout"] != binding["sheet_layout"]:
                continue
            bounds = bbox.extents([other], fast=False)
            assert measured.extmax.y + scale <= bounds.extmin.y + 1e-7 or bounds.extmax.y + scale <= measured.extmin.y + 1e-7, "HISTORICAL_A_SOURCE_NOTE_OVERLAP"
    return {entity.dxf.handle for entity in notes}


def _view_deltas(previous, current):
    before = {data(entity)["sheet_layout"]: entity for entity in previous.modelspace()
              if markers(entity) & {"ELEVATION_GROUND", "SECTION_GROUND"}}
    after = {data(entity)["sheet_layout"]: entity for entity in current.modelspace()
             if markers(entity) & {"ELEVATION_GROUND", "SECTION_GROUND"}}
    assert before and before.keys() == after.keys(), "HISTORICAL_A_VIEW_INVENTORY"
    return {layout: tuple(after[layout].dxf.start - entity.dxf.start) for layout, entity in before.items()}


def assert_source_dimension_projection(previous, current, source: GeneratorInput, *, view_deltas, geometry_error):
    """Bind native dimensions to the same witnesses through the verified coordinate frame."""
    composition = source.dxf_composition
    assert composition is not None and composition.site_boundary is not None
    north, _titles = expected_site_orientation(composition.site_boundary, extract_orientation(source.spec_json))
    rotation = math.atan2(north[0], north[1])
    degrees = math.degrees(rotation) % 360.0
    cosine, sine = math.cos(rotation), math.sin(rotation)

    def by_source(document):
        dimensions = {}
        for entity in document.modelspace().query("DIMENSION"):
            binding = data(entity)
            identity = (binding["cad_sheet_id"], binding["dim_id"])
            assert identity not in dimensions, ("HISTORICAL_DIMENSION_SOURCE_DUPLICATE", identity)
            dimensions[identity] = entity
        return dimensions

    old_rows, new_rows = by_source(previous), by_source(current)
    assert old_rows and old_rows.keys() == new_rows.keys(), "HISTORICAL_DIMENSION_SOURCE_INVENTORY"
    for identity, old in old_rows.items():
        new = new_rows[identity]
        expected, actual = data(old), data(new)
        is_world = expected["coordinate_frame"] == "WCS"
        if is_world:
            assert _close(float(expected.pop("wcs_rotation_deg")), 0.0), "HISTORICAL_DIMENSION_ARCHIVED_FRAME"
            assert _close(float(actual.pop("wcs_rotation_deg")), degrees), "HISTORICAL_DIMENSION_CURRENT_FRAME"
        assert expected == actual, ("HISTORICAL_DIMENSION_SOURCE_TAGS", identity)

        delta = view_deltas.get(expected.get("sheet_layout"), (0., 0., 0.))
        for field in ("defpoint2", "defpoint3"):
            point = getattr(old.dxf, field)
            target = (cosine * point.x - sine * point.y, sine * point.x + cosine * point.y, point.z) if is_world else (
                point.x + delta[0], point.y + delta[1], point.z + delta[2],
            )
            observed = tuple(getattr(new.dxf, field))
            assert all(_close(a, b) for a, b in zip(target, observed, strict=True)), (
                geometry_error, identity, field, target, observed,
            )
        assert _close(float(old.get_measurement()), float(new.get_measurement())), (geometry_error, identity)
        old_ink, new_ink = ([part.plain_text() for part in row.virtual_entities() if part.dxftype() == "MTEXT"]
                            for row in (old, new))
        assert len(old_ink) == 1 and new_ink == old_ink, ("HISTORICAL_DIMENSION_LABEL_INK", identity, old_ink, new_ink)


def _unused_dimension_deltas(previous, current):
    def references(document):
        return {entity.dxf.get("name" if entity.dxftype() == "INSERT" else "geometry")
                for entity in document.entitydb.values()
                if entity.is_alive and entity.dxftype() in {"INSERT", "DIMENSION"}}
    old_references, new_references = references(previous), references(current)
    result = {}
    for block in previous.blocks:
        name = block.name
        if not name.startswith("*D") or name in old_references:
            continue
        assert name not in new_references, ("HISTORICAL_A_ORPHAN_BECAME_REFERENCED", name)
        counterpart = current.blocks.get(name)
        assert len(block) == len(counterpart) and len(block) > 1, "HISTORICAL_A_ORPHAN_BLOCK_INVENTORY"
        old_bounds, new_bounds = bbox.extents(block, fast=False), bbox.extents(counterpart, fast=False)
        assert old_bounds.has_data and new_bounds.has_data, "HISTORICAL_A_ORPHAN_BLOCK_GEOMETRY"
        result[name] = tuple(new_bounds.extmin - old_bounds.extmin)
    return result


def _viewport_inside_ink(previous, current, old, new, *, layout_field="cad_sheet_id"):
    assert old.dxf.id > 1 and new.dxf.id > 1
    scale = new.dxf.view_height / new.dxf.height
    assert _close(scale, old.dxf.view_height / old.dxf.height), "HISTORICAL_A_VIEWPORT_SCALE"
    layout = new.get_layout().name
    entities = [entity for entity in current.modelspace() if data(entity).get(layout_field) == layout]
    bounds = bbox.extents(entities, fast=False)
    assert entities and bounds.has_data, "HISTORICAL_A_VIEWPORT_SOURCE_INK"
    center = new.dxf.view_center_point
    width = new.dxf.width * scale
    height = new.dxf.view_height
    tolerance = .01 * scale
    assert (bounds.extmin.x >= center.x - width / 2 - tolerance
            and bounds.extmax.x <= center.x + width / 2 + tolerance
            and bounds.extmin.y >= center.y - height / 2 - tolerance
            and bounds.extmax.y <= center.y + height / 2 + tolerance), "HISTORICAL_A_VIEWPORT_CLIPS_INK"


def assert_architecture_raw_migration(expected, actual, previous_bytes, current_bytes, source):
    canonical_cad_font(1.)
    previous = ezdxf.read(io.StringIO(previous_bytes.decode("utf-8-sig")))
    current = ezdxf.read(io.StringIO(current_bytes.decode("utf-8-sig")))
    composition = source.dxf_composition
    roof = verify_roof_view_geometry(current, composition)
    added = _source_notes(current, composition)
    deltas = _view_deltas(previous, current)
    assert_source_dimension_projection(previous, current, source, view_deltas=deltas,
                                       geometry_error="HISTORICAL_A_GEOMETRY_CHANGED")
    old_section, = [view for view in previous.layout("A-401").query("VIEWPORT") if view.dxf.id > 1]
    new_section, = [view for view in current.layout("A-401").query("VIEWPORT") if view.dxf.id > 1]
    _viewport_inside_ink(previous, current, old_section, new_section)
    assert_retained_raw_records(expected, actual, error_prefix="HISTORICAL_A",
                                geometry_error="HISTORICAL_A_GEOMETRY_CHANGED")
    return {
        "raw_records_compared": len(actual),
        "raw_tags_compared": sum(map(len, actual)),
        "source_dimensions": len(current.modelspace().query("DIMENSION")),
        "added_source_notes": len(added),
        "source_roof_views": len(roof["views"]),
    }
