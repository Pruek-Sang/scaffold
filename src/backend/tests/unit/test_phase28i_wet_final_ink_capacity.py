"""Actual connected-door context and final dimension ink must share paper capacity."""
from copy import deepcopy
from collections import Counter
from dataclasses import asdict, replace
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import traceback
from zipfile import ZipFile

import ezdxf
from ezdxf import bbox
import pytest
from shapely.geometry import LineString, box

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_package_contract import build_cad_package_contract
from app.services.generators.cad_truth_gate import _sanitary_part_plot_failure
from app.services.generators.cad_rendered_drafting_gate import _model_metrics
from app.services.generators.discipline_dxf_package import _render_discipline
from app.services.generators.drawing_conventions import build_audit_tag
from app.services.generators.drawing_set_model import build_drawing_set_model
from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator
from app.services.generators.sanitary_schedule_presentation import build_sanitary_schedule_presentation


FIXTURES = Path(__file__).parents[1] / "fixtures"


def tags(entity):
    return dict(str(tag.value).split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                if tag.code == 1000 and "=" in str(tag.value)) if entity.has_xdata("SCAFFOLD") else {}


def _assert_final_wall_context(source_document, document, sheet_id, final_bounds, rotation_deg):
    crop = box(*final_bounds)

    def segments(candidate, projected):
        result = Counter()
        for wall in candidate.modelspace().query("LINE"):
            data = tags(wall)
            if (data.get("source_layer") if projected else wall.dxf.layer) != "A-WALL":
                continue
            if projected and data.get("cad_sheet_id") != sheet_id:
                continue
            if not wall.has_xdata("SCAFFOLD") or not any(t.value == "WALL" for t in wall.get_xdata("SCAFFOLD")):
                continue
            assert wall.dxf.start.z == wall.dxf.end.z == 0.0
            points = (wall.dxf.start, wall.dxf.end)
            endpoints = [tuple(point)[:2] if projected else _wcs_point(point, rotation_deg)[:2]
                         for point in points]
            clipped = LineString(endpoints).intersection(crop)
            if clipped.length <= 1e-6:
                continue
            assert clipped.geom_type == "LineString" and len(clipped.coords) == 2
            result[(data["wall_id"], data["room_id"], data["source_status"],
                    tuple(sorted((round(x, 6), round(y, 6)) for x, y in clipped.coords)))] += 1
        return result

    expected, actual = segments(source_document, False), segments(document, True)
    assert expected, "WET_FINAL_WALL_SOURCE_EMPTY"
    assert actual == expected, ("WET_FINAL_WALL_SOURCE", sheet_id,
                                "missing", expected-actual, "extra", actual-expected)


def _wcs_point(point, rotation_deg):
    angle = math.radians(-rotation_deg)
    x, y, z = point
    return x * math.cos(angle) - y * math.sin(angle), x * math.sin(angle) + y * math.cos(angle), z


@pytest.fixture(scope="module")
def actual_source():
    source_bytes = (FIXTURES / "phase28i_semantic_rcp_stair_source_20261027.zip").read_bytes()
    package_bytes = (FIXTURES / "phase28i_rcp_full_floor_generated_20261027.zip").read_bytes()
    assert sha256(source_bytes).hexdigest() == "d2e91b8b670b7d93ed372098815941fb078a47a0cccc3f153c279fa1d2b1e563"
    assert sha256(package_bytes).hexdigest() == "a2c601df13d6542387505d281bb0316f7200a1396c6a214b1ab59f8adde5c865"
    with ZipFile(io.BytesIO(source_bytes)) as archive:
        source = GeneratorInput.from_dict(json.loads(archive.read("source-input.json")))
    with ZipFile(io.BytesIO(package_bytes)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for key in ("project_id", "spec_id", "design_run_id", "export_id"):
            assert str(getattr(source, key)) == manifest[key]
        floors = {}
        for floor in manifest["floors"]:
            raw = archive.read(floor["dxf_file"])
            assert sha256(raw).hexdigest() == floor["sha256"]
            floors[floor["floor_number"]] = raw
    return source, floors


@pytest.mark.parametrize("twist", (0, 90))
@pytest.mark.parametrize("sheet_id", ("P-701", "P-702", "P-703"))
def test_actual_final_wet_ink_fits_declared_paper_without_scale_or_source_change(actual_source, sheet_id, twist, tmp_path):
    original, floor_bytes = actual_source
    source = deepcopy(original)
    before = asdict(source)
    model = build_drawing_set_model(source).to_payload()
    presentation = build_sanitary_schedule_presentation(model)
    contract = build_cad_package_contract(model, orientation="north", sanitary_presentation=presentation)
    rotation_deg = contract.coordinate_system.building_rotation_deg
    sanitary, = [row for row in contract.files if row.discipline == "sanitary"]
    sheet, = [row for row in sanitary.sheets if row.sheet_id == sheet_id]
    # Presentation-only controls of the same actual source, not extra API projects.
    sheet = replace(sheet, viewport_policy=replace(sheet.viewport_policy, allowed_twists_deg=(twist,)))
    floors = {key: ezdxf.read(io.StringIO(body.decode("utf-8-sig"))) for key, body in floor_bytes.items()}
    try:
        artifact = _render_discipline(discipline_contract=replace(sanitary, sheets=(sheet,)),
            package_contract=contract, drawing_set_payload=model, electrical_topology=None,
            source_documents=floors, input_data=source,
            audit_tag=build_audit_tag(source.project_code, source.spec_version, source.design_run_id, source.export_id),
            assembler_factory=CompositeAssembler, draw_paper_space=DXFGenerator()._draw_paper_space,
            sanitary_presentation=presentation)
    except ValueError as error:
        for frame, _line in traceback.walk_tb(error.__traceback__):
            if frame.f_code.co_name != "_normalize_text_for_scale":
                continue
            local = frame.f_locals
            rows = []
            for entity in local["entities"]:
                extent = bbox.extents([entity], fast=False)
                if extent.has_data:
                    rows.append({"type": entity.dxftype(), "tags": tags(entity),
                                 "bounds": [extent.extmin.x, extent.extmin.y, extent.extmax.x, extent.extmax.y]})
            (tmp_path / "failed-final-frame.json").write_text(json.dumps({
                "scope": "ACTUAL_SANITARY_PROJECTION_AFTER_EXCEPTION_NOT_FULL_PACKAGE_OR_NATIVE",
                "error": str(error), "sheet": asdict(sheet), "bounds": local.get("bounds"),
                "source_crop": local.get("viewport_bounds"), "entities": rows,
            }, indent=2), encoding="utf-8")
            local["entities"][0].doc.saveas(tmp_path / "failed-final-frame.dxf")
        assert asdict(source) == before
        raise
    assert asdict(source) == before and source == original
    (tmp_path / artifact.file_name).write_bytes(artifact.content)
    document = ezdxf.read(io.StringIO(artifact.content.decode("utf-8-sig")))
    summary, = artifact.sheets
    viewport, = [row for row in document.layout(sheet_id).query("VIEWPORT") if row.dxf.id > 1]
    assert viewport.dxf.view_height / viewport.dxf.height == 25
    assert viewport.dxf.view_twist_angle == twist
    assert summary["display_scale"] == summary["viewport_scale"] == "1:25"
    dimensions = list(document.modelspace().query("DIMENSION"))
    assert len(dimensions) == 2
    original_dimensions = {tags(row).get("dim_id"): row for floor in floors.values()
                           for row in floor.modelspace().query("DIMENSION")}
    for dimension in dimensions:
        original_dimension = original_dimensions[tags(dimension)["dim_id"]]
        assert dimension.get_measurement() == pytest.approx(original_dimension.get_measurement(), abs=1e-6)
        assert tuple(dimension.dxf.defpoint2) == pytest.approx(
            _wcs_point(original_dimension.dxf.defpoint2, rotation_deg), abs=1e-6)
        assert tuple(dimension.dxf.defpoint3) == pytest.approx(
            _wcs_point(original_dimension.dxf.defpoint3, rotation_deg), abs=1e-6)
        number, = [part for part in dimension.virtual_entities() if part.dxftype() == "MTEXT"]
        assert float(number.plain_text().replace(",", "")) == pytest.approx(dimension.get_measurement(), abs=1e-6)
        assert number.dxf.char_height / 25 >= 2.5-1e-9
    protected = [row for row in document.modelspace()
                 if row.dxftype() == "DIMENSION" or tags(row).get("source_layer") == "A-DOOR"]
    assert protected and [_sanitary_part_plot_failure(document, row, sheet_id) for row in protected] == [None]*len(protected)
    metrics = _model_metrics(document, summary, {})
    assert metrics["viewport_clipped_entity_count"] == 0, metrics["viewport_clipped_entity_examples"]
    assert metrics["dimension_geometry_collision_count"] == 0, metrics["dimension_geometry_collision_examples"]
    final_bounds = summary["viewport_crop"]["bounds_mm"]
    _assert_final_wall_context(floors[sheet.floor_number], document, sheet_id, final_bounds, rotation_deg)
    if sheet_id == "P-702" and twist == 0:
        for corruption in ("deleted", "moved", "duplicated", "wrong_id"):
            changed = ezdxf.read(io.StringIO(artifact.content.decode("utf-8-sig")))
            crop = box(*final_bounds)
            target = next(wall for wall in changed.modelspace().query("LINE")
                if tags(wall).get("cad_sheet_id") == sheet_id
                and tags(wall).get("source_layer") == "A-WALL"
                and LineString([tuple(wall.dxf.start)[:2], tuple(wall.dxf.end)[:2]]).intersection(crop).length > 1e-6)
            if corruption == "deleted":
                changed.modelspace().delete_entity(target)
            elif corruption == "moved":
                target.translate(1.0, 1.0, 0.0)
            elif corruption == "duplicated":
                changed.modelspace().add_entity(target.copy())
            else:
                target.set_xdata("SCAFFOLD", [(t.code, "wall_id=unbound-wall" if str(t.value).startswith("wall_id=") else t.value)
                                              for t in target.get_xdata("SCAFFOLD")])
            with pytest.raises(AssertionError, match="WET_FINAL_WALL_SOURCE"):
                _assert_final_wall_context(floors[sheet.floor_number], changed, sheet_id, final_bounds, rotation_deg)
