"""Complete bounded standalone migration, never a semantic-only golden waiver."""
from __future__ import annotations

import io
import math

import ezdxf
from ezdxf import bbox
from ezdxf.lldxf.tagwriter import TagCollector
from shapely.geometry import LineString, box

from app.services.generators.cad_font_profile import canonical_cad_font
from app.services.generators.drawing_conventions import extract_orientation
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.electrical_symbol_registry import DXF_SYMBOL_UNIT_MM, SLD_PAPER_UNITS_MM, SLD_PRESENTATION_PROFILE
from tests.helpers.historical_architecture_raw import (
    POINTER_CODES, _close, _handle, _source_notes, _unused_dimension_deltas, _viewport_inside_ink,
)
from tests.helpers.historical_electrical_raw import _connection, _label, _patch, _text
from tests.helpers.report_architectural_cad import kitchen_counter_door_collisions
from tests.helpers.report_orientation_cad import expected_site_orientation
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.report_roof_views import verify_roof_view_geometry
from tests.helpers.report_sld_pdf import expected_sld_summary_notes
from tests.helpers.report_standalone_sld import verify_standalone_sld


_BAY_X_FIELDS = {
    "LINE": {10, 11}, "TEXT": {10, 11}, "MTEXT": {10}, "LWPOLYLINE": {10},
    "CIRCLE": {10}, "HATCH": {10, 43}, "POINT": {10}, "INSERT": {10},
    "DIMENSION": set(range(10, 17)),
}


def _tags(entity):
    collector = TagCollector(dxfversion="AC1024", optional=False)
    entity.export_dxf(collector)
    return tuple((tag.code, str(tag.value)) for tag in collector.tags)


def _copy_exact(entity, record):
    assert _tags(entity) == record, ("HISTORICAL_FLOOR_SOURCE_READER_CHANGED_TAGS", entity.dxf.handle)
    clone = entity.copy()
    clone.dxf.handle, clone.dxf.owner = entity.dxf.handle, entity.dxf.owner
    return clone


def _legacy_x_translation(record, kind, dx):
    assert kind in _BAY_X_FIELDS, ("HISTORICAL_FLOOR_UNSUPPORTED_BAY_TRANSLATION", kind)
    inside_hatch_paths = kind != "HATCH"
    translated = []
    for code, value in record:
        if code == 91:
            inside_hatch_paths = True
        translated.append((code, float(value) + dx if inside_hatch_paths and code in _BAY_X_FIELDS[kind] else value))
    return tuple(translated)


def assert_legacy_auxiliary_translation(previous, current, layout, shift_mm):
    """Compare each source entity and the paper viewport after a legacy bay move."""
    before, after = ([entity for entity in document.modelspace() if data(entity).get("sheet_layout") == layout]
                     for document in (previous, current))
    assert before and len(before) == len(after), "LEGACY_AUXILIARY_ENTITY_INVENTORY"
    count = 0
    for old, new in zip(before, after, strict=True):
        kind = old.dxftype()
        assert kind == new.dxftype() and kind in _BAY_X_FIELDS, "LEGACY_AUXILIARY_ENTITY_TYPE"
        expected, actual = TagCollector.dxftags(old), TagCollector.dxftags(new)
        assert [tag.code for tag in expected] == [tag.code for tag in actual], "LEGACY_AUXILIARY_TAG_INVENTORY"
        inside_hatch_paths = kind != "HATCH"
        for left, right in zip(expected, actual, strict=True):
            if left.code == 91:  # Hatch elevation coordinates precede the boundary paths.
                inside_hatch_paths = True
            value = left.value
            if left.code == 5:
                value = new.dxf.handle
            elif inside_hatch_paths and left.code in _BAY_X_FIELDS[kind]:
                value += shift_mm
            matches = _close(value, right.value) if isinstance(value, float) else value == right.value
            assert matches, ("LEGACY_AUXILIARY_GEOMETRY_OR_SOURCE_TAG", layout, new.dxf.handle, left, right)
        count += len(expected)
    old_view, = [view for view in previous.layout(layout).query("VIEWPORT") if view.dxf.id > 1]
    new_view, = [view for view in current.layout(layout).query("VIEWPORT") if view.dxf.id > 1]
    assert (old_view.dxf.width, old_view.dxf.height, old_view.dxf.view_height) == (
        new_view.dxf.width, new_view.dxf.height, new_view.dxf.view_height), "LEGACY_AUXILIARY_SCALE_CHANGED"
    assert _close(old_view.dxf.view_center_point.x + shift_mm, new_view.dxf.view_center_point.x)
    assert _close(old_view.dxf.view_center_point.y, new_view.dxf.view_center_point.y)
    return len(before), count


def _archived_projected_footings(current, composition):
    projections = {}
    for section in composition.section_lines:
        start = (section.start_x_mm, section.start_y_mm)
        cut = LineString((start, (section.end_x_mm, section.end_y_mm)))
        direction = ((section.end_x_mm - start[0]) / cut.length, (section.end_y_mm - start[1]) / cut.length)
        name = f"SECTION-{section.section_id}"
        ground, = [entity for entity in current.modelspace().query("LINE")
                   if data(entity).get("sheet_layout") == name and "SECTION_GROUND" in markers(entity)]
        candidates = []
        for row in composition.footings.footings:
            x, y = row["x_mm"], row["y_mm"]
            footprint = box(x, y, x + row["width_mm"], y + row["length_mm"])
            assert cut.intersection(footprint).length == 0, "HISTORICAL_FLOOR_EXPECTED_PROJECTION"
            distance = cut.distance(footprint)
            candidates.append((distance, x, y, row["id"], footprint, row))
        distance, _x, _y, _identity, footprint, row = min(candidates, key=lambda item: item[:4])
        stations = [sum((point - origin) * unit for point, origin, unit in zip(corner, start, direction, strict=True))
                    for corner in footprint.exterior.coords]
        projections[name] = (ground.dxf.start.x + min(stations), ground.dxf.start.x + max(stations), distance, row)
    return projections


def _assert_section_caption_rail(document, layout, scale):
    ink = [entity for entity in document.modelspace() if data(entity).get("sheet_layout") == layout]
    geometry = bbox.extents([entity for entity in ink if entity.dxftype() not in {"TEXT", "MTEXT"}], fast=False)
    captions = [entity for entity in ink if "SECTION_NOTE" in markers(entity)]
    assert len(captions) == 2 and {caption.dxf.text for caption in captions} == {
        "FOUNDATION IN PROJECTION", "OPENING IN PROJECTION",
    }
    previous_top = geometry.extmin.y - 4 * scale
    for caption in sorted(captions, key=lambda item: item.dxf.text):
        bounds = bbox.extents([caption], fast=False)
        assert _close(caption.dxf.height, max(150., 2.5 * scale)) and _close(caption.dxf.rotation, 0.)
        assert _close(bounds.extmin.x, geometry.extmin.x) and _close(bounds.extmax.y, previous_top), (
            "HISTORICAL_FLOOR_SECTION_CAPTION_RAIL", layout, caption.dxf.text, bounds.extmax.y, previous_top)
        previous_top = bounds.extmin.y - 1.5 * scale


def assert_floor_raw_migration(expected, actual, previous_bytes, current_bytes, source):
    canonical_cad_font(1.)
    previous = ezdxf.read(io.StringIO(previous_bytes.decode("utf-8-sig")))
    current = ezdxf.read(io.StringIO(current_bytes.decode("utf-8-sig")))
    new_style = current.styles.get("SCAFFOLD-SLD-SANS")
    style_before = next(row for row in expected if row[0] == (0, "STYLE") and (2, "Standard") in row)
    style_after = next(row for row in actual if row[0] == (0, "STYLE") and (2, "SCAFFOLD-SLD-SANS") in row)
    assert style_after == _patch(style_before, {5: new_style.dxf.handle, 2: "SCAFFOLD-SLD-SANS"}), "HISTORICAL_FLOOR_NEW_STYLE"
    topology, _panel = build_electrical_models(source)
    layout = current.layout("E-SLD")
    viewport, = [entity for entity in layout.query("VIEWPORT") if entity.dxf.id > 1]
    scale = viewport.dxf.view_height / viewport.dxf.height
    assert _close(scale, 150.), "HISTORICAL_FLOOR_NTS_PRESENTATION_RATIO"
    entities = [entity for entity in current.modelspace() if data(entity).get("sheet_layout") == "E-SLD"]
    source_checks = verify_standalone_sld(current, topology,
        {"display_scale": "NTS", "drawing_scale": "1:150", "entity_count": len(topology.devices) * 2 + len(topology.connections) + 1})
    assert _close(source_checks["summary_clearance_mm"], 3.), "HISTORICAL_FLOOR_SUMMARY_CLEARANCE"
    roof = verify_roof_view_geometry(current, source.dxf_composition)
    added = _source_notes(current, source.dxf_composition, layout_field="sheet_layout")
    old_layout = previous.layout("E-SLD")
    removed = {entity.dxf.handle for entity in old_layout if "SCALE_BAR" in markers(entity)}
    assert len(removed) == 6 and not [entity for entity in layout if "SCALE_BAR" in markers(entity)], "HISTORICAL_FLOOR_NTS_SCALE_BAR"
    before_rows = [row for row in expected if _handle(row) not in removed]
    after_rows = [row for row in actual if _handle(row) not in added | {new_style.dxf.handle}]
    assert len(before_rows) == len(after_rows) and len(actual) == len(expected) - len(removed) + len(added) + 1, "HISTORICAL_FLOOR_RAW_RECORD_INVENTORY"
    assert all(before[0] == after[0] for before, after in zip(before_rows, after_rows, strict=True)), "HISTORICAL_FLOOR_RAW_TYPE_ORDER"
    mapping = {_handle(before): _handle(after) for before, after in zip(before_rows[1:], after_rows[1:], strict=True)
               if _handle(before) is not None}
    assert len(set(mapping.values())) == len(mapping), "HISTORICAL_FLOOR_NONBIJECTIVE_HANDLES"
    old_symbols = {data(entity)["topology_device_id"]: entity for entity in previous.modelspace()
                   if entity.dxftype() == "INSERT" and data(entity).get("sheet_layout") == "E-SLD"}
    symbols = {data(entity)["topology_device_id"]: entity for entity in entities if entity.dxftype() == "INSERT"}
    assert old_symbols.keys() == symbols.keys(), "HISTORICAL_FLOOR_SYMBOL_INVENTORY"
    shifts = [(new.dxf.insert.x - old_symbols[key].dxf.insert.x, new.dxf.insert.y - old_symbols[key].dxf.insert.y)
              for key, new in symbols.items()]
    shift = shifts[0]
    assert all(_close(delta[0], shift[0]) and _close(delta[1], 0.) for delta in shifts), "HISTORICAL_FLOOR_NONRIGID_SLD_SHIFT"
    dx = shift[0]
    translated_symbols = {key: entity.copy() for key, entity in old_symbols.items()}
    for entity in translated_symbols.values():
        entity.translate(dx, 0., 0.)
    other = bbox.extents([entity for entity in current.modelspace() if entity not in entities], fast=True)
    drawing = bbox.extents(entities, fast=True)
    target_center = other.extmax.x + (574. / 2 + 5.) * scale
    assert _close(viewport.dxf.view_center_point.x, target_center) and _close(
        viewport.dxf.view_center_point.x, (drawing.extmin.x + drawing.extmax.x) / 2), "HISTORICAL_FLOOR_ISOLATED_BAY_ANCHOR"
    assert _close(viewport.dxf.view_center_point.y, (drawing.extmin.y + drawing.extmax.y) / 2), "HISTORICAL_FLOOR_VIEWPORT_CENTER"
    title, = list(layout.query("INSERT"))
    paper_handles = {entity.dxf.handle for entity in layout} | {entity.dxf.handle for entity in title.attribs} | {title.seqend.dxf.handle}
    old_title, = list(old_layout.query("INSERT"))
    old_title_handles = {old_title.dxf.handle, *(entity.dxf.handle for entity in old_title.attribs)}
    old_viewports = {entity.dxf.handle: entity for entity in old_layout.query("VIEWPORT")}
    old_viewport, = [entity for entity in old_viewports.values() if entity.dxf.id > 1]
    roof_layouts = {data(current.entitydb[handle])["sheet_layout"] for handle in added}
    legacy_layouts = {data(entity)["sheet_layout"] for entity in previous.modelspace()
                      if data(entity).get("sheet_layout") not in (None, "E-SLD")}
    legacy_viewports = {}
    for name in sorted(legacy_layouts):
        prior, = [view for view in previous.layout(name).query("VIEWPORT") if view.dxf.id > 1]
        next_view, = [view for view in current.layout(name).query("VIEWPORT") if view.dxf.id > 1]
        _viewport_inside_ink(previous, current, prior, next_view, layout_field="sheet_layout")
        legacy_viewports[name] = (prior, next_view, next_view.dxf.view_center_point.x - prior.dxf.view_center_point.x)
    north, titles = expected_site_orientation(source.dxf_composition.site_boundary, extract_orientation(source.spec_json))
    elevation_titles = {f"ELEV-{direction}": value for direction, value in titles.items()}
    elevation_title_attributes = {
        titleblock.get_attrib("DRAWING_TITLE").dxf.handle: text
        for name, text in elevation_titles.items()
        if name in legacy_layouts
        for titleblock in previous.layout(name).query("INSERT")
    }
    old_arrow, = [entity for entity in previous.modelspace() if "SITE_NORTH" in markers(entity)]
    arrow_length = old_arrow.dxf.start.distance(old_arrow.dxf.end)
    adjusted_tip = (old_arrow.dxf.start.x + legacy_viewports["SITE-PLAN"][2] + north[0] * arrow_length,
                    old_arrow.dxf.start.y + north[1] * arrow_length)
    plan_north, = [entity for entity in previous.modelspace().query('LINE[layer=="X-NORT"]')
                   if data(entity).get("orientation")]
    plan_anchor = plan_north.dxf.start
    plan_delta = plan_north.dxf.end - plan_anchor
    plan_rotation = math.atan2(north[1], north[0]) - math.atan2(plan_delta.y, plan_delta.x)
    plan_cos, plan_sin = math.cos(plan_rotation), math.sin(plan_rotation)

    def rotate_plan_north(point):
        dx, dy = point.x - plan_anchor.x, point.y - plan_anchor.y
        return (plan_anchor.x + plan_cos * dx - plan_sin * dy, plan_anchor.y + plan_sin * dx + plan_cos * dy)

    plan_tip = rotate_plan_north(plan_north.dxf.end)
    floor = min(source.dxf_composition.floors, key=lambda row: row.floor_number)
    reflected_kitchens = {str(row["room_id"]) for row in kitchen_counter_door_collisions(previous, floor)}
    assert reflected_kitchens and not kitchen_counter_door_collisions(current, floor), "HISTORICAL_FLOOR_COUNTER_SWEEPS"
    kitchen_center_lines = {}
    for room in floor.rooms:
        if str(room["id"]) in reflected_kitchens:
            ordinates = [point[1] for point in room["boundary_vertices"]]
            kitchen_center_lines[str(room["id"])] = min(ordinates) + max(ordinates)
    cached_dimensions = {entity.dxf.geometry: legacy_viewports[layout][2]
                         for entity in previous.modelspace().query("DIMENSION")
                         if (layout := data(entity).get("sheet_layout")) in legacy_layouts}
    for name, delta in _unused_dimension_deltas(previous, current).items():
        assert _close(delta[1], 0.) and _close(delta[2], 0.), ("HISTORICAL_FLOOR_CACHE_RELOCATION", name, delta)
        cached_dimensions[name] = delta[0]
    projections = _archived_projected_footings(current, source.dxf_composition)
    for name in projections:
        next_view = legacy_viewports[name][1]
        _assert_section_caption_rail(current, name, next_view.dxf.view_height / next_view.dxf.height)
    old_note, = [entity for entity in previous.modelspace() if "E_SLD_NOTE" in markers(entity)]
    full_note = old_note.text + "\\P" + "\\P".join(expected_sld_summary_notes(topology).values())
    model_records = coordinates = 0
    block = None
    for before, after in zip(before_rows, after_rows, strict=True):
        kind = before[0][1]
        if kind == "BLOCK":
            block = next(value for code, value in before if code == 2)
        elif kind == "ENDBLK":
            block = None
        handle = _handle(before) if kind != "SECTION" else None
        old = previous.entitydb.get(handle)
        new = current.entitydb.get(mapping.get(handle))
        old_binding = data(old) if old is not None else {}
        old_sheet = old_binding.get("sheet_layout")
        migrated, observed = before, after
        if old_sheet == "E-SLD":
            clone = _copy_exact(old, before)
            clone.translate(dx, 0., 0.)
            if kind == "INSERT":
                unit = SLD_PAPER_UNITS_MM[data(new)["semantic_type"]] * scale / DXF_SYMBOL_UNIT_MM
                clone.dxf.xscale = clone.dxf.yscale = clone.dxf.zscale = unit
                clone.set_xdata("SCAFFOLD", [(tag.code, tag.value) for tag in clone.get_xdata("SCAFFOLD")]
                    + [(1000, f"presentation_profile={SLD_PRESENTATION_PROFILE}")])
            elif kind == "MTEXT" and "E_SLD_LABEL" in markers(old):
                fields, zones = _label(clone, new, symbols)
                clone.dxf.insert = (fields[10], fields[20], clone.dxf.insert.z)
                clone.dxf.char_height, clone.dxf.width, clone.dxf.style = fields[40], fields[41], "SCAFFOLD-SLD-SANS"
                clone.text = _text(old.text)
                clone.set_xdata("SCAFFOLD", [(tag.code, tag.value) for tag in clone.get_xdata("SCAFFOLD")
                    if not str(tag.value).startswith(("text_zone_width_mm=", "text_zone_height_mm="))]
                    + [(1000, value) for value in zones.values()])
                observed = _patch(after, text=_text(new.text))
            elif kind == "MTEXT" and "E_SLD_NOTE" in markers(old):
                assert _text(new.text) == _text(full_note), "HISTORICAL_FLOOR_SUMMARY_SOURCE_FIELDS"
                clone.dxf.char_height = 2.5 * scale
                clone.dxf.insert = (old.dxf.insert.x + dx, new.dxf.insert.y, old.dxf.insert.z)
                clone.text = _text(full_note)
                observed = _patch(after, text=_text(new.text))
            elif kind == "LWPOLYLINE" and data(old).get("connection_id"):
                points = _connection(clone, new, translated_symbols, symbols)
                clone.set_points(points, format="xy")
            else:
                raise AssertionError(("HISTORICAL_FLOOR_UNSUPPORTED_SLD_ENTITY", kind, handle))
            migrated = _tags(clone)
            if kind == "MTEXT":
                migrated = _patch(migrated, text=_text(clone.text))
            model_records += 1
        elif handle in old_title_handles:
            migrated = _patch(before, {code: float(value) + 174. for code, value in before if code in {10, 11}})
            if kind == "ATTRIB" and old.dxf.tag == "SCALE":
                migrated = _patch(migrated, {1: "NTS"})
        elif handle in old_viewports:
            if old_viewports[handle].dxf.id == 1:
                migrated = _patch(before, {10: 297., 20: 210., 12: 297., 22: 210., 40: 594. * 1.1, 41: 420. * 1.1, 45: 420. * 1.1})
            else:
                migrated = _patch(before, {10: 297., 20: 243.5, 40: 574., 41: 333.,
                    12: target_center, 22: (drawing.extmin.y + drawing.extmax.y) / 2, 45: scale * 333.},
                    xdata={"scale=": "scale=1:150"})
        elif kind == "VIEWPORT" and old is not None and old.dxf.id > 1 and old.get_layout().name in legacy_layouts:
            name = old.get_layout().name
            fields = {12: old.dxf.view_center_point.x + legacy_viewports[name][2]}
            if name in roof_layouts:
                fields[22] = new.dxf.view_center_point.y
            migrated = _patch(before, fields)
        elif kind == "TEXT" and old is not None and old.get_layout().name == "E-SLD" and "PAPER_NOTE" in markers(old):
            migrated = _patch(before, {1: old.dxf.text.replace(f" / SCALE 1:{old_viewport.dxf.view_height / old_viewport.dxf.height:g}", " / SCALE NTS")})
        elif kind == "LAYOUT" and (1, "E-SLD") in before:
            migrated = _patch(before, {4: "ISO_full_bleed_A2_(594.00_x_420.00_MM)", 44: 594., 45: 420., 11: 594., 21: 420.})
        elif kind == "TABLE" and (2, "STYLE") in before:
            migrated = _patch(before, {70: str(int(next(value for code, value in before if code == 70)) + 1)})
        elif handle in elevation_title_attributes:
            migrated = _patch(before, {1: elevation_title_attributes[handle]})
        elif old is not None and kind in {"LINE", "TEXT"} and old.dxf.layer == "X-NORT" and "NORTH" in markers(old):
            if kind == "LINE":
                sx, sy = rotate_plan_north(old.dxf.start)
                ex, ey = rotate_plan_north(old.dxf.end)
                migrated = _patch(before, {10: sx, 20: sy, 11: ex, 21: ey})
            else:
                tx, ty = plan_tip[0] - plan_north.dxf.end.x, plan_tip[1] - plan_north.dxf.end.y
                migrated = _patch(before, {10: old.dxf.insert.x + tx, 20: old.dxf.insert.y + ty,
                                          11: old.dxf.align_point.x + tx, 21: old.dxf.align_point.y + ty})
        elif old is not None and kind in {"CIRCLE", "LWPOLYLINE"} and old.dxf.layer == "A-FIXT" and (
                room := old_binding.get("room_id")) in kitchen_center_lines:
            opposite_y = kitchen_center_lines[room]
            if kind == "CIRCLE":
                migrated = _patch(before, {20: opposite_y - old.dxf.center.y})
            else:
                ordinates = [point[1] for point in old.get_points("xy")]
                translation = opposite_y - min(ordinates) - max(ordinates)
                migrated = tuple((code, float(value) + translation if code == 20 else value) for code, value in before)
        elif old_sheet in legacy_layouts:
            name = old_sheet
            migrated = _legacy_x_translation(before, kind, legacy_viewports[name][2])
            if kind == "TEXT" and "ELEVATION_TITLE" in markers(old):
                migrated = _patch(migrated, {1: elevation_titles[name]})
            elif old is old_arrow:
                migrated = _patch(migrated, {11: adjusted_tip[0], 21: adjusted_tip[1]})
            elif name == "SITE-PLAN" and kind == "TEXT" and old.dxf.text == "N" and "SITE_BOUNDARY" in markers(old):
                x = adjusted_tip[0] + old.dxf.insert.x - old_arrow.dxf.end.x
                y = adjusted_tip[1] + old.dxf.insert.y - old_arrow.dxf.end.y
                migrated = _patch(migrated, {10: x, 11: x, 20: y, 21: y})
            elif "SECTION_FOOTING" in markers(old):
                left, right, distance, footing = projections[name]
                ordinates = [point[0] for point in old.get_points("xy")]
                assert _close(right - left, max(ordinates) - min(ordinates))
                migrated = []
                for code, value in _legacy_x_translation(before, kind, left - min(ordinates)):
                    if code == 1000 and value.startswith("footing_id="):
                        migrated.extend(((1000, f"footing_id={footing['id']}"), (1000, f"wall_id={footing['wall_segment_id']}")))
                    elif code == 1000 and value.startswith("offset_from_cut_mm="):
                        migrated.append((1000, f"offset_from_cut_mm={distance:.1f}"))
                    else:
                        migrated.append((code, value))
            elif kind == "TEXT" and "SECTION_NOTE" in markers(old):
                migrated = _patch(migrated, {10: new.dxf.insert.x, 20: new.dxf.insert.y, 40: new.dxf.height,
                                              11: new.dxf.align_point.x, 21: new.dxf.align_point.y})
                if old_binding.get("footing_id"):
                    migrated = _patch(migrated, xdata={"footing_id=": f"footing_id={projections[name][3]['id']}"})
        elif block in cached_dimensions and kind != "BLOCK" and cached_dimensions[block]:
            migrated = _legacy_x_translation(before, kind, cached_dimensions[block])
            if kind == "MTEXT" and any(code == 11 for code, _ in after):
                direction = []
                for code, value in migrated:
                    if code == 50:
                        angle = math.radians(float(value))
                        direction.extend(((11, math.cos(angle)), (21, math.sin(angle)), (31, 0.)))
                    else:
                        direction.append((code, value))
                migrated = tuple(direction)
        if kind == "SECTION" and (2, "HEADER") in before:
            variable = None
            changed = []
            for code, value in migrated:
                if code == 9:
                    variable = value
                if variable == "$HANDSEED" and code == 5:
                    value = format(int(value, 16) + len(added) + 1 + len(paper_handles) + 1, "X")
                changed.append((code, value))
            migrated = tuple(changed)
        else:
            migrated = tuple((code, mapping.get(value, value) if code in POINTER_CODES or code in {5, 105} else value)
                             for code, value in migrated)
        assert len(migrated) == len(observed), ("HISTORICAL_FLOOR_RAW_TAG_INVENTORY", kind, handle, migrated, observed)
        for (code, value), (other_code, actual_value) in zip(migrated, observed, strict=True):
            assert code == other_code, ("HISTORICAL_FLOOR_RAW_TAG_ORDER", kind, handle, code, other_code)
            if kind == "INSERT" and block in cached_dimensions and cached_dimensions[block] and code == 50:
                assert _close((float(value) - float(actual_value) + 180.) % 360. - 180., 0.), (
                    "HISTORICAL_FLOOR_RAW_ANGLE_CHANGED", handle, value, actual_value)
            elif ((old_sheet in legacy_layouts and code in range(20, 37))
                    or (kind == "MTEXT" and code == 41 and old_sheet in legacy_layouts | {"E-SLD"})):
                assert _close(float(value), float(actual_value)), (
                    "HISTORICAL_FLOOR_RAW_GEOMETRY_CHANGED", kind, handle, code, value, actual_value)
            elif isinstance(value, float):
                coordinates += 1
                assert _close(value, float(actual_value)), ("HISTORICAL_FLOOR_RAW_GEOMETRY_CHANGED", kind, handle, code, value, actual_value)
            else:
                assert value == actual_value, ("HISTORICAL_FLOOR_RAW_TAG_CHANGED", kind, handle, code, value, actual_value)
    return {"raw_records_compared": len(before_rows), "added_source_notes": len(added), "added_styles": 1,
        "removed_nts_scale_bar_records": len(removed), "bijective_handles": len(mapping),
        "source_sld_model_records": model_records, "source_roof_views": len(roof["views"]),
        "recreated_paper_records": len(paper_handles), "checked_numeric_tags": coordinates}
