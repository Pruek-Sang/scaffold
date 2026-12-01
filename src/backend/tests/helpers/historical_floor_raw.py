"""Complete bounded standalone migration, never a semantic-only golden waiver."""
from __future__ import annotations

import io

import ezdxf
from ezdxf import bbox
from ezdxf.lldxf.tagwriter import TagCollector

from app.services.generators.cad_font_profile import canonical_cad_font
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.electrical_symbol_registry import DXF_SYMBOL_UNIT_MM, SLD_PAPER_UNITS_MM, SLD_PRESENTATION_PROFILE
from tests.helpers.historical_architecture_raw import POINTER_CODES, _close, _handle, _source_notes, _viewport_inside_ink
from tests.helpers.historical_electrical_raw import _connection, _label, _patch, _text
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.report_roof_views import verify_roof_view_geometry
from tests.helpers.report_sld_pdf import expected_sld_summary_notes
from tests.helpers.report_standalone_sld import verify_standalone_sld


def _tags(entity):
    collector = TagCollector(dxfversion="AC1024", optional=False)
    entity.export_dxf(collector)
    return tuple((tag.code, str(tag.value)) for tag in collector.tags)


def _copy_exact(entity, record):
    assert _tags(entity) == record, ("HISTORICAL_FLOOR_SOURCE_READER_CHANGED_TAGS", entity.dxf.handle)
    clone = entity.copy()
    clone.dxf.handle, clone.dxf.owner = entity.dxf.handle, entity.dxf.owner
    return clone


def assert_legacy_auxiliary_translation(previous, current, layout, shift_mm):
    """Compare each source entity and the paper viewport after a legacy bay move."""
    x_fields = {"LINE": {10, 11}, "TEXT": {10, 11}, "MTEXT": {10},
                "LWPOLYLINE": {10}, "CIRCLE": {10}, "HATCH": {10, 43}}
    before, after = ([entity for entity in document.modelspace() if data(entity).get("sheet_layout") == layout]
                     for document in (previous, current))
    assert before and len(before) == len(after), "LEGACY_AUXILIARY_ENTITY_INVENTORY"
    count = 0
    for old, new in zip(before, after, strict=True):
        kind = old.dxftype()
        assert kind == new.dxftype() and kind in x_fields, "LEGACY_AUXILIARY_ENTITY_TYPE"
        expected, actual = TagCollector.dxftags(old), TagCollector.dxftags(new)
        assert [tag.code for tag in expected] == [tag.code for tag in actual], "LEGACY_AUXILIARY_TAG_INVENTORY"
        inside_hatch_paths = kind != "HATCH"
        for left, right in zip(expected, actual, strict=True):
            if left.code == 91:  # Hatch elevation coordinates precede the boundary paths.
                inside_hatch_paths = True
            value = left.value
            if left.code == 5:
                value = new.dxf.handle
            elif inside_hatch_paths and left.code in x_fields[kind]:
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
    old_note, = [entity for entity in previous.modelspace() if "E_SLD_NOTE" in markers(entity)]
    full_note = old_note.text + "\\P" + "\\P".join(expected_sld_summary_notes(topology).values())
    model_records = coordinates = 0
    for before, after in zip(before_rows, after_rows, strict=True):
        kind = before[0][1]
        handle = _handle(before) if kind != "SECTION" else None
        old = previous.entitydb.get(handle)
        new = current.entitydb.get(mapping.get(handle))
        migrated, observed = before, after
        if old is not None and data(old).get("sheet_layout") == "E-SLD":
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
        elif kind == "VIEWPORT" and old is not None and old.dxf.id > 1 and old.get_layout().name in roof_layouts:
            _viewport_inside_ink(previous, current, old, new, layout_field="sheet_layout")
            migrated = _patch(before, {22: new.dxf.view_center_point.y})
        elif kind == "TEXT" and old is not None and old.get_layout().name == "E-SLD" and "PAPER_NOTE" in markers(old):
            migrated = _patch(before, {1: old.dxf.text.replace(f" / SCALE 1:{old_viewport.dxf.view_height / old_viewport.dxf.height:g}", " / SCALE NTS")})
        elif kind == "LAYOUT" and (1, "E-SLD") in before:
            migrated = _patch(before, {4: "ISO_full_bleed_A2_(594.00_x_420.00_MM)", 44: 594., 45: 420., 11: 594., 21: 420.})
        elif kind == "TABLE" and (2, "STYLE") in before:
            migrated = _patch(before, {70: str(int(next(value for code, value in before if code == 70)) + 1)})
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
            if isinstance(value, float):
                coordinates += 1
                assert _close(value, float(actual_value)), ("HISTORICAL_FLOOR_RAW_GEOMETRY_CHANGED", kind, handle, code, value, actual_value)
            else:
                assert value == actual_value, ("HISTORICAL_FLOOR_RAW_TAG_CHANGED", kind, handle, code, value, actual_value)
    return {"raw_records_compared": len(before_rows), "added_source_notes": len(added), "added_styles": 1,
        "removed_nts_scale_bar_records": len(removed), "bijective_handles": len(mapping),
        "source_sld_model_records": model_records, "source_roof_views": len(roof["views"]),
        "recreated_paper_records": len(paper_handles), "changed_paper_coordinates": coordinates}
