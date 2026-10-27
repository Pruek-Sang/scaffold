"""Actual native PDFs require source-resolved independent crop-axis proof."""
from __future__ import annotations

from hashlib import sha256
from copy import deepcopy
import io
import json
import math
from pathlib import Path
import zipfile

import ezdxf
import pymupdf
import pytest

from app.services.generators.cad_native_grid_proof import build_native_grid_axis_report
from app.services.generators.cad_native_scale_proof import build_native_scale_report


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_native_crop_axis_20261027.zip"


def actual_native_pair(discipline: str):
    body = FIXTURE.read_bytes()
    assert sha256(body).hexdigest() == "c12a8f77610948cf01c4091a984ba3880defcb009cd8955285b560c33d07cdf3"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        record = json.loads(archive.read("provenance.json"))
        assert record["scope"] == "ACTUAL_LOCAL_AUTOCAD_REGRESSION_REPLAY_NOT_CLOUD_OR_API"
        for name, expected in record["sha256"].items():
            assert sha256(archive.read(name)).hexdigest() == expected
        source = archive.read("source-package.zip")
        receipt = json.loads(archive.read("native-probe.json").decode("utf-8-sig"))
        assert sha256(source).hexdigest() == receipt["source_zip_sha256"]
        pdf_bytes = archive.read(f"{discipline}.pdf")
    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        contract = next(row for row in manifest["cad_package_contract"]["discipline_files"]
                        if row["discipline"] == discipline)
        dxf_bytes = archive.read(contract["file_name"])
        assert sha256(dxf_bytes).hexdigest() == contract["sha256"]
    operation = next(row for row in receipt["native_operations"] if row["dxf_file"] == contract["file_name"])
    assert sha256(pdf_bytes).hexdigest() == operation["plot"]["pdf_sha256"]
    return dxf_bytes, pdf_bytes, contract["sheets"]


@pytest.mark.parametrize("discipline,identity", [("electrical", "E-201-Z02"), ("sanitary", "P-211")])
def test_actual_native_crop_has_complete_independent_axis_proof(discipline: str, identity: str):
    dxf_bytes, pdf_bytes, sheets = actual_native_pair(discipline)
    report = build_native_scale_report(dxf_bytes, pdf_bytes, sheets)
    assert all(check["pass"] for check in report["checks"]), report["errors"]
    models = [check for check in report["model_checks"] if check["sheet_id"] == identity]
    assert len(models) == 1
    assert models[0]["pass"], models[0]["errors"]
    assert models[0]["check"] == "native_model_wall_and_source_grid_projection"
    wall_only = models[0]["wall_only_report"]
    assert not wall_only["pass"] and len(wall_only["measurements"]) >= 2
    assert all(item["pass"] for item in wall_only["measurements"])
    assert wall_only["errors"] == [f"CAD_NATIVE_MODEL_INVENTORY: {identity}: insufficient independent wall axis constraints"]
    assert models[0]["source_grid_axis_proof"]["verdict"] == "PASS"
    assert report["verdict"] == "PASS", report["errors"]


@pytest.mark.parametrize("discipline,identity", [("electrical", "E-201-Z02"), ("sanitary", "P-211")])
def test_actual_native_grid_strokes_match_full_source_phase(discipline: str, identity: str):
    dxf_bytes, pdf_bytes, sheets = actual_native_pair(discipline)
    report = build_native_scale_report(dxf_bytes, pdf_bytes, sheets)
    wall = next(row for row in report["model_checks"] if row["sheet_id"] == identity)
    document = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    sheet = next(row for row in sheets if row["sheet_id"] == identity)
    layout = document.layout(identity)
    viewport = next(v for v in layout.query("VIEWPORT") if v.dxf.id > 1 and v.dxf.status > 0)
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        grid = build_native_grid_axis_report(document, viewport, sheet, pdf[sheets.index(sheet)],
                                             wall["translation_only_mm"])
    assert grid["verdict"] == "PASS", grid["errors"]
    assert {row["coordinate"] for row in grid["axes"]} == {0, 1}
    assert all(row["pass"] and row["unmasked_source_ink_mm"] >= 5 for row in grid["axes"])


def _source_value(entity, name):
    prefix = name + "="
    return next((str(tag.value)[len(prefix):] for tag in entity.get_xdata("SCAFFOLD")
                 if tag.code == 1000 and str(tag.value).startswith(prefix)), "")


@pytest.mark.parametrize("discipline,identity", [("electrical", "E-201-Z02"), ("sanitary", "P-211")])
@pytest.mark.parametrize("mutation", ["shift", "length", "phase", "pattern", "delete_axis", "hide",
                                     "freeze", "owner", "source_layer", "duplicate", "mask_all", "mask_radius", "remove_mask"])
def test_actual_native_grid_proof_rejects_wrong_source_geometry_and_incomplete_evidence(discipline, identity, mutation):
    dxf_bytes, pdf_bytes, source_sheets = actual_native_pair(discipline)
    report = build_native_scale_report(dxf_bytes, pdf_bytes, source_sheets)
    wall = next(row for row in report["model_checks"] if row["sheet_id"] == identity)
    document = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    sheets = deepcopy(source_sheets)
    sheet = next(row for row in sheets if row["sheet_id"] == identity)
    layout = document.layout(identity)
    viewport = next(v for v in layout.query("VIEWPORT") if v.dxf.id > 1 and v.dxf.status > 0)
    grids = [e for e in document.modelspace() if _source_value(e, "cad_sheet_id") == identity
             and _source_value(e, "source_layer") == "A-GRID"]
    line = next(e for e in grids if e.dxftype() == "LINE")
    if mutation == "shift":
        line.translate(20., 20., 0.)
    elif mutation == "length":
        line.dxf.end = line.dxf.start + (line.dxf.end-line.dxf.start)*1.01
    elif mutation == "phase":
        line.dxf.end = line.dxf.end + (0., 10., 0.)
    elif mutation == "pattern":
        line.dxf.ltscale = 1.1
    elif mutation == "delete_axis":
        owner = _source_value(line, "axis")
        for entity in grids:
            if entity.dxftype() == "LINE" and _source_value(entity, "axis") == owner:
                document.modelspace().delete_entity(entity)
    elif mutation == "hide":
        line.dxf.invisible = 1
    elif mutation == "freeze":
        viewport.frozen_layers = [*viewport.frozen_layers, line.dxf.layer]
    elif mutation == "owner":
        sheet["viewport_crop_source_id"] = "unowned-crop"
    elif mutation == "source_layer":
        line.set_xdata("SCAFFOLD", [(tag.code, "source_layer=A-ROOM" if str(tag.value) == "source_layer=A-GRID"
                                   else tag.value) for tag in line.get_xdata("SCAFFOLD")])
    elif mutation == "duplicate":
        document.modelspace().add_entity(line.copy())
    elif mutation in {"mask_all", "mask_radius", "remove_mask"}:
        circles = [entity for entity in grids if entity.dxftype() == "CIRCLE"]
        assert circles, "Actual evidence must contain source grid bubbles"
        for entity in circles:
            if mutation == "remove_mask":
                document.modelspace().delete_entity(entity)
            else:
                entity.dxf.radius = 1e6 if mutation == "mask_all" else entity.dxf.radius + 10.
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        grid = build_native_grid_axis_report(document, viewport, sheet, pdf[sheets.index(sheet)],
                                             wall["translation_only_mm"])
    assert grid["verdict"] == "FAIL", (mutation, grid)
    assert any(error.startswith("CAD_NATIVE_GRID_") and identity in error for error in grid["errors"])
    assert sha256(dxf_bytes).hexdigest() == sha256(actual_native_pair(discipline)[0]).hexdigest()


@pytest.mark.parametrize("discipline,identity", [("electrical", "E-201-Z02"), ("sanitary", "P-211")])
@pytest.mark.parametrize("mutation", ["shift_wall", "remove_wall", "duplicate_wall"])
def test_grid_evidence_never_waives_missing_or_wrong_real_wall(discipline, identity, mutation):
    dxf_bytes, pdf_bytes, sheets = actual_native_pair(discipline)
    document = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    walls = [e for e in document.modelspace() if e.has_xdata("SCAFFOLD")
             and _source_value(e, "cad_sheet_id") == identity and _source_value(e, "source_layer") == "A-WALL"
             and e.dxftype() == "LINE"]
    assert len(walls) == 2
    if mutation == "shift_wall":
        walls[0].translate(20., 20., 0.)
    elif mutation == "remove_wall":
        document.modelspace().delete_entity(walls[0])
    else:
        document.modelspace().add_entity(walls[0].copy())
    output = io.StringIO()
    document.write(output)
    report = build_native_scale_report(output.getvalue().encode(), pdf_bytes, sheets)
    assert report["verdict"] == "FAIL"
    target = next(row for row in report["model_checks"] if row["sheet_id"] == identity)
    assert not target["pass"]
    assert "source_grid_axis_proof" not in target
    assert any(identity in error and error.startswith("CAD_NATIVE_MODEL_") for error in target["errors"])


@pytest.mark.parametrize("discipline,identity", [("electrical", "E-201-Z02"), ("sanitary", "P-211")])
def test_real_native_pdf_grid_dash_removal_is_detected(discipline, identity):
    dxf_bytes, pdf_bytes, sheets = actual_native_pair(discipline)
    report = build_native_scale_report(dxf_bytes, pdf_bytes, sheets)
    target = next(row for row in report["model_checks"] if row["sheet_id"] == identity)
    document = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    sheet = next(row for row in sheets if row["sheet_id"] == identity)
    viewport = next(v for v in document.layout(identity).query("VIEWPORT") if v.dxf.id > 1 and v.dxf.status > 0)
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        page = pdf[sheets.index(sheet)]
        before = build_native_grid_axis_report(document, viewport, sheet, page, target["translation_only_mm"])
        assert before["verdict"] == "PASS"
        axis = max(before["axes"], key=lambda row: row["unmasked_source_ink_mm"])
        eligible = [(a, b) for a, b in axis["native_intervals_mm"] if b-a > .5]
        low, high = eligible[len(eligible)//2]
        point = [axis["fixed_paper_mm"], axis["fixed_paper_mm"]]
        point[axis["coordinate"]] = (low+high)/2
        dx, dy = target["translation_only_mm"]
        x, y = (point[0]+dx)*72/25.4, page.rect.height-(point[1]+dy)*72/25.4
        original_paths = sum(drawing.get("layer") == axis["layer"] for drawing in page.get_drawings())
        page.add_redact_annot(pymupdf.Rect(x-.2, y-.2, x+.2, y+.2), fill=False)
        page.apply_redactions(images=0, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED, text=0)
        assert sum(drawing.get("layer") == axis["layer"] for drawing in page.get_drawings()) < original_paths
        after = build_native_grid_axis_report(document, viewport, sheet, page, target["translation_only_mm"])
        assert after["verdict"] == "FAIL", after
        assert any(error.startswith("CAD_NATIVE_GRID_INK") for error in after["errors"])
        assert sha256(pdf.tobytes()).hexdigest() != sha256(pdf_bytes).hexdigest()


@pytest.mark.parametrize("discipline,identity", [("electrical", "E-201-Z02"), ("sanitary", "P-211")])
@pytest.mark.parametrize("transform", ["reverse_endpoints", "rotate_source_and_view"])
def test_real_source_grid_phase_and_projection_metamorphic_controls(discipline, identity, transform):
    from ezdxf.math import Matrix44

    dxf_bytes, pdf_bytes, sheets = actual_native_pair(discipline)
    baseline = build_native_scale_report(dxf_bytes, pdf_bytes, sheets)
    source_report = next(row for row in baseline["model_checks"] if row["sheet_id"] == identity)
    document = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    sheet = deepcopy(next(row for row in sheets if row["sheet_id"] == identity))
    page_index = next(i for i, row in enumerate(sheets) if row["sheet_id"] == identity)
    viewport = next(v for v in document.layout(identity).query("VIEWPORT") if v.dxf.id > 1 and v.dxf.status > 0)
    owned = [e for e in document.modelspace() if e.has_xdata("SCAFFOLD") and _source_value(e, "cad_sheet_id") == identity]
    if transform == "reverse_endpoints":
        for entity in owned:
            if entity.dxftype() == "LINE" and _source_value(entity, "source_layer") == "A-GRID":
                entity.dxf.start, entity.dxf.end = entity.dxf.end, entity.dxf.start
    else:
        rotation = Matrix44.z_rotate(-math.pi/2)
        for entity in owned:
            entity.transform(rotation)
        bounds = sheet["viewport_crop_bounds_mm"]
        corners = [rotation.transform((x, y, 0)) for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3])]
        rotated = (min(p.x for p in corners), min(p.y for p in corners), max(p.x for p in corners), max(p.y for p in corners))
        viewport.set_xdata("SCAFFOLD", [(tag.code, "viewport_crop_bounds_mm="+",".join(str(v) for v in rotated)
                                        if str(tag.value).startswith("viewport_crop_bounds_mm=") else tag.value)
                                       for tag in viewport.get_xdata("SCAFFOLD")])
        viewport.dxf.view_twist_angle = 90
        sheet["viewport_twist_deg"] = 90
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        result = build_native_grid_axis_report(document, viewport, sheet, pdf[page_index],
                                               source_report["translation_only_mm"])
    assert result["verdict"] == "PASS", (transform, result["errors"])
    assert {row["coordinate"] for row in result["axes"]} == {0, 1}
