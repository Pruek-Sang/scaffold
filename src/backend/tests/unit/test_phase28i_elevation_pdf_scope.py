"""Auxiliary dimension proofs must not masquerade as floor-plan PDF labels."""
import asyncio
from dataclasses import asdict, replace
from hashlib import sha256
import io
import json
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import ezdxf
import pymupdf
import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators.cross_artifact_verifier import cross_artifact_verify
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator


FIXTURES = Path(__file__).parents[1] / "fixtures"


@pytest.fixture(scope="module")
def actual_floor_pdf():
    raw = (FIXTURES / "phase28i_actual_complete_power_source_20261029.json").read_bytes()
    assert sha256(raw).hexdigest() == "cc5026434bdf196713df1465374cbf3d735aa74de151d3fffa4dd0bc21ab2a2d"
    package = (FIXTURES / "phase28i_elevation_dimensions_actual_20261105.zip").read_bytes()
    assert sha256(package).hexdigest() == "bf16a82850a3af53af309eed61644baa3b86f6f27c42dc7b651155b5b1f151a7"
    source = GeneratorInput.from_dict(json.loads(raw))
    before = asdict(source)
    pdf = asyncio.run(FloorPlanPDFGenerator().generate(source)).content
    assert asdict(source) == before
    with ZipFile(io.BytesIO(package)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    for field in ("project_id", "spec_id", "design_run_id"):
        assert str(getattr(source, field)) == manifest[field]
    bundle["FLOOR-PLAN.pdf"] = pdf
    return bundle, manifest


def test_actual_plan_pdf_checks_plan_labels_without_requiring_elevation_labels(actual_floor_pdf):
    bundle, manifest = actual_floor_pdf
    report = cross_artifact_verify(bundle)
    missing = [e for e in report["errors"] if "no matching label was found" in e]
    assert missing == [], missing
    checks = [r for r in report["checks"] if r["check"] == "dim_label_vs_source_map"]
    assert len(checks) == 2 and all(r["pass"] for r in checks), checks
    assert sum(row["entity_type"] == "elevation" for floor in manifest["floors"]
               for row in json.loads(bundle[floor["proofs"]["dim_source_map"]])["entries"]) == 12
    scopes = [r for r in report["checks"] if r["check"] == "dimension_pdf_view_scope"]
    assert sum(len(r["auxiliary_dim_ids"]) for r in scopes) == 12
    assert all(not r["auxiliary_pdf_verified"] for r in scopes)
    assert any("auxiliary dimension PDF labels are NOT VERIFIED" in warning for warning in report["warnings"])


def test_identical_floor_plan_pdf_from_another_run_cannot_satisfy_pairing(actual_floor_pdf):
    original, manifest = actual_floor_pdf
    source_path = FIXTURES / "phase28i_actual_complete_power_source_20261029.json"
    source = GeneratorInput.from_dict(json.loads(source_path.read_bytes()))
    wrong_run = uuid4()
    assert str(wrong_run) != manifest["design_run_id"]
    other_pdf = asyncio.run(FloorPlanPDFGenerator().generate(replace(
        source, design_run_id=wrong_run, export_id=uuid4(),
    ))).content
    report = cross_artifact_verify({**original, "FLOOR-PLAN.pdf": other_pdf})

    assert report["verdict"] == "FAIL"
    assert any("PDF design run differs from CAD" in error for error in report["errors"])
    scopes = [check for check in report["checks"] if check["check"] == "dim_label_vs_source_map"]
    assert len(scopes) == 2 and all(check["pass"] for check in scopes)


def test_real_plan_label_removal_still_fails_exact_source_dimension(actual_floor_pdf):
    original, manifest = actual_floor_pdf
    bundle = dict(original)
    floor = manifest["floors"][0]
    source_map = json.loads(bundle[floor["proofs"]["dim_source_map"]])
    source, = [r for r in source_map["entries"] if r["dim_id"] == "floor-1-overall-width"]
    numeral = f"{source['expected_mm']:.0f}"
    with pymupdf.open(stream=bundle["FLOOR-PLAN.pdf"], filetype="pdf") as pdf:
        page = pdf[0]
        hits = page.search_for(numeral)
        assert hits, (numeral, page.get_text())
        for rectangle in hits:
            page.add_redact_annot(rectangle, fill=False)
        page.apply_redactions(images=0, graphics=0)
        bundle["FLOOR-PLAN.pdf"] = pdf.tobytes()
    report = cross_artifact_verify(bundle)
    assert report["verdict"] == "FAIL"
    assert any("floor-1-overall-width" in e and "no matching label" in e for e in report["errors"]), report["errors"]
    check, = [r for r in report["checks"] if r["check"] == "dim_label_vs_source_map" and r["floor"] == "1"]
    assert not check["pass"]


def test_unreadable_real_pdf_reports_extraction_failure_without_map_fallback(actual_floor_pdf):
    bundle = {**actual_floor_pdf[0], "FLOOR-PLAN.pdf": actual_floor_pdf[0]["FLOOR-PLAN.pdf"][:100]}
    report = cross_artifact_verify(bundle)
    assert report["verdict"] == "FAIL"
    assert any("FLOOR-PLAN.pdf" in e and "PDF dimension extraction failed" in e for e in report["errors"]), report["errors"]


def test_unknown_native_owner_cannot_hide_plan_label_requirement(actual_floor_pdf):
    original, manifest = actual_floor_pdf
    bundle = dict(original)
    path = manifest["floors"][0]["dxf_file"]
    document = ezdxf.read(io.StringIO(bundle[path].decode()))
    target, = [e for e in document.modelspace().query("DIMENSION")
               if any(t.code == 1000 and t.value == "dim_id=floor-1-overall-width" for t in e.get_xdata("SCAFFOLD"))]
    target.set_xdata("SCAFFOLD", [*target.get_xdata("SCAFFOLD"), (1000, "sheet_layout=UNDECLARED-VIEW")])
    stream = io.StringIO()
    document.write(stream)
    bundle[path] = stream.getvalue().encode()
    report = cross_artifact_verify(bundle)
    assert report["verdict"] == "FAIL"
    assert any("floor-1-overall-width" in e and "unresolved source view owner UNDECLARED-VIEW" in e
               for e in report["errors"]), report["errors"]
