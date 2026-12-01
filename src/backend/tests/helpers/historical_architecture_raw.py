"""Bounded old-to-new architecture presentation migration,with every raw tag checked."""
from __future__ import annotations

from collections import Counter
import io
import math

import ezdxf
from ezdxf import bbox
from ezdxf.lldxf.tagwriter import TagCollector
from shapely.geometry import LineString, Polygon

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_font_profile import canonical_cad_font
from app.services.generators.drawing_conventions import extract_orientation
from tests.helpers.report_orientation_cad import expected_site_orientation
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.report_roof_views import _visible_note, verify_roof_view_geometry


GAP_MARKERS = {"ELEVATION_ROOF_SOURCE_GAP", "SECTION_ROOF_SOURCE_GAP"}
POINTER_CODES = {*range(320, 370), *range(390, 400), 480, 481, 1005}
COORDINATE_CODES = {*range(10, 19), *range(20, 29), *range(30, 39)}
RAW_TOLERANCE_MM = 1e-7


def _handle(record):
    return next((value for code, value in record if code in {5, 105}), None)


def _coordinates(record, extra=()):
    return [(code, float(value)) for code, value in record if code in COORDINATE_CODES or code in extra]


def _close(first, second):
    return math.isfinite(first) and math.isfinite(second) and math.isclose(
        first, second, rel_tol=0, abs_tol=RAW_TOLERANCE_MM)


def _translated_coordinates(entity, record, delta):
    assert _close(delta[2], 0), "HISTORICAL_A_UNAPPROVED_Z_TRANSLATION"
    kind = entity.dxftype()
    source = _coordinates(record, (43, 44) if kind == "HATCH" else ())
    if kind == "HATCH":
        loaded = _coordinates(TagCollector.dxftags(entity), (43, 44))
        assert len(loaded) == len(source) and all(code == other_code and _close(value, observed)
            for (code, value), (other_code, observed) in zip(source, loaded, strict=True)), "HISTORICAL_A_SOURCE_COORDINATE_READER"
        clone = entity.copy()
        clone.translate(*delta)
        return _coordinates(TagCollector.dxftags(clone), (43, 44))
    position_fields = {
        "LINE": {10, 11}, "TEXT": {10, 11}, "MTEXT": {10}, "POINT": {10},
        "INSERT": {10}, "LWPOLYLINE": {10}, "DIMENSION": set(range(10, 17)),
    }
    assert kind in position_fields, ("HISTORICAL_A_UNSUPPORTED_TRANSLATION", kind)
    # Position fields move; MTEXT direction vectors and extrusion vectors do not.
    return [(code, value + delta[(code // 10) - 1] if 10 + code % 10 in position_fields[kind]
             and code < 38 else value) for code, value in source]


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
    current_records = [row for row in actual if not any(code == 1000 and value in GAP_MARKERS for code, value in row)]
    assert len(expected) == len(current_records) and len(actual) == len(expected) + len(added), "HISTORICAL_A_RAW_RECORD_INVENTORY"
    assert all(before[0] == after[0] for before, after in zip(expected, current_records, strict=True)), "HISTORICAL_A_RAW_TYPE_ORDER"
    mapping = {_handle(before): _handle(after) for before, after in zip(expected[1:], current_records[1:], strict=True)
               if _handle(before) is not None}
    assert len(set(mapping.values())) == len(mapping), "HISTORICAL_A_NONBIJECTIVE_HANDLES"
    unused_dimension_deltas = _unused_dimension_deltas(previous, current)
    dimension_views = {entity.dxf.geometry: data(entity).get("sheet_layout") for entity in previous.modelspace().query("DIMENSION")}
    translatable = {handle for handle, entity in previous.entitydb.items()
              if entity.is_alive and entity.dxftype() in {"LINE", "LWPOLYLINE", "TEXT", "MTEXT", "POINT", "INSERT", "HATCH", "DIMENSION"}}
    transformed = coordinates = 0
    section = block = None
    for before, after in zip(expected, current_records, strict=True):
        kind = before[0][1]
        if kind == "SECTION":
            section = before[1][1]
        if kind == "BLOCK":
            block = next(value for code, value in before if code == 2)
        handle = _handle(before) if section != "HEADER" else None
        migrated = list(before)
        if section == "HEADER":
            variable = None
            for index, (code, value) in enumerate(migrated):
                if code == 9:
                    variable = value
                elif variable == "$HANDSEED" and code == 5:
                    migrated[index] = code, format(int(value, 16) + len(added), "X")
        for index, (code, value) in enumerate(migrated):
            if code in POINTER_CODES or code in {5, 105} and section != "HEADER":
                migrated[index] = code, mapping.get(value, value)
        layout = (data(previous.entitydb[handle]).get("sheet_layout") if section == "ENTITIES" and handle in previous.entitydb
                  else dimension_views.get(block) if section == "BLOCKS" else None)
        translation = (deltas[layout] if layout in deltas else
                       unused_dimension_deltas.get(block) if section == "BLOCKS" else None)
        if translation is not None and handle in translatable:
            source_coordinates = _coordinates(before, (43, 44) if kind == "HATCH" else ())
            projected = _translated_coordinates(previous.entitydb[handle], before, translation)
            assert [code for code, _ in projected] == [code for code, _ in source_coordinates], (
                "HISTORICAL_A_TRANSLATION_COORDINATE_SHAPE", kind, handle, layout, block,
                source_coordinates, projected)
            iterator = iter(projected)
            for index, (code, value) in enumerate(migrated):
                if code in COORDINATE_CODES or kind == "HATCH" and code in {43, 44}:
                    axis, replacement = next(iterator)
                    assert code == axis
                    migrated[index] = code, replacement
            transformed += 1
        elif kind == "VIEWPORT" and handle in previous.entitydb and previous.entitydb[handle].dxf.id > 1:
            new = current.entitydb[mapping[handle]]
            _viewport_inside_ink(previous, current, previous.entitydb[handle], new)
            migrated = [(code, next(value for candidate_code, value in after if candidate_code == code)
                         if code in {12, 22} else value) for code, value in migrated]
        assert len(migrated) == len(after), ("HISTORICAL_A_RAW_TAG_INVENTORY", kind, handle)
        for (code, value), (other_code, observed) in zip(migrated, after, strict=True):
            assert code == other_code, ("HISTORICAL_A_RAW_TAG_ORDER", kind, handle, code, other_code)
            if isinstance(value, float):
                coordinates += 1
                assert _close(value, float(observed)), ("HISTORICAL_A_GEOMETRY_CHANGED", kind, handle, code, value, observed)
            else:
                assert value == observed, ("HISTORICAL_A_RAW_TAG_CHANGED", kind, handle, code, value, observed)
        if kind == "ENDBLK":
            block = None
        if kind == "ENDSEC":
            section = None
    return {"raw_records_compared": len(expected), "added_source_notes": len(added),
            "bijective_handle_count": len(mapping), "translated_records": transformed,
            "coordinates_compared": coordinates, "source_roof_views": len(roof["views"]),
            "unreferenced_dimension_blocks": len(unused_dimension_deltas)}
