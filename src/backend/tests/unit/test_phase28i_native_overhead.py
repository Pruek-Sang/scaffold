"""Actual two-floor API/native PDFs, no mocked metrology or fabricated plots."""

import hashlib
import io
import json
import math
from pathlib import Path
import zipfile

import ezdxf
import pymupdf
import pytest

from app.services.generators.cad_native_line_pattern import (
    match_native_dash_projection, resolve_simple_paper_dash_pattern,
)
from app.services.generators.cad_native_scale_proof import build_native_scale_report


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_native_overhead_20261021.zip"
FIXTURE_SHA = "ed8e7c85c001ea31cabfa7081ba57bb3e7ac4eb32477912699a21030ef98154c"


@pytest.fixture(scope="module")
def actual_overhead():
    raw = FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == FIXTURE_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    provenance = json.loads(files["provenance.json"])
    assert provenance["scope"] == "BYTE_EXACT_ACTUAL_API_NATIVE_OVERHEAD_NOT_FULL_ACCEPTANCE"
    for name, record in provenance["members"].items():
        assert hashlib.sha256(files[name]).hexdigest() == record["sha256"]
        assert len(files[name]) == record["bytes"]
    assert hashlib.sha256(files["package.zip"]).hexdigest() == provenance["source_zip_sha256"]
    with zipfile.ZipFile(io.BytesIO(files["package.zip"])) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    assert all(value and manifest[key] == value for key, value in provenance["lineage"].items())
    contract = {row["file_name"]: row for row in manifest["cad_package_contract"]["discipline_files"]}
    assert len(contract) == 4 and sum(len(row["sheets"]) for row in contract.values()) == 43
    return bundle, files, contract


@pytest.fixture(scope="module")
def actual_native_reports(actual_overhead):
    bundle, files, contract = actual_overhead
    return {name: build_native_scale_report(bundle[name], files[name.replace(".dxf", "-native.pdf")], row["sheets"])
            for name, row in contract.items()}


@pytest.mark.parametrize("name", ["A-ARCH.dxf", "E-ELECTRICAL.dxf", "P-SANITARY.dxf", "S-STRUCTURAL-PRELIM.dxf"])
def test_actual_all_native_pages_measure_source_geometry_not_single_dash(actual_overhead, actual_native_reports, name):
    report = actual_native_reports[name]
    assert len(report["checks"]) == len(actual_overhead[2][name]["sheets"])
    assert all(row["pass"] and row["tolerance_mm"] == .05 for row in report["checks"])
    assert report["verdict"] == "PASS", report["errors"]
    assert report["errors"] == []


@pytest.mark.parametrize("name,sheet,lengths", [
    ("A-ARCH.dxf", "A-202", [2., 2.6]),
    ("E-ELECTRICAL.dxf", "E-202", [2., 2.6]),
    ("E-ELECTRICAL.dxf", "E-202-Z03", [4., 5.2]),
    ("P-SANITARY.dxf", "P-202", [8./3, 52./15]),
])
def test_actual_short_stair_edges_preserve_both_axes(actual_native_reports, name, sheet, lengths):
    report = actual_native_reports[name]
    row, = [row for row in report["model_checks"] if row["sheet_id"] == sheet
            and row["check"] == "native_model_stair_overhead_projection"]
    assert len(row["measurements"]) == 2, f"REAL_SHORT_STAIR_AXES_DISCARDED:{sheet}:{row}"
    assert sorted(value["expected_length_mm"] for value in row["measurements"]) == pytest.approx(lengths)
    assert row["tolerance_mm"] == .05 and row["pass"], row
    assert all(value["pass"] and value["endpoint_error_mm"] <= .05 for value in row["measurements"])


@pytest.mark.parametrize("mutation", ["entity_ltscale", "global_ltscale", "paper_units", "continuous"])
def test_actual_pattern_mismatch_cannot_pass_from_correct_endpoints(actual_overhead, actual_native_reports, mutation):
    baseline = actual_native_reports["E-ELECTRICAL.dxf"]
    assert baseline["verdict"] == "PASS", f"REQUIRES_VALID_NATIVE_BASELINE:{baseline['errors']}"
    bundle, files, contract = actual_overhead
    doc = ezdxf.read(io.StringIO(bundle["E-ELECTRICAL.dxf"].decode("utf-8")))
    candidates = [entity for entity in doc.modelspace().query("LINE")
                  if "A-STAIR-OVERHEAD" in entity.dxf.layer]
    assert len(candidates) > 10
    if mutation == "entity_ltscale":
        for entity in candidates:
            entity.dxf.ltscale = 2.
    elif mutation == "global_ltscale":
        doc.header["$LTSCALE"] = 2.
    elif mutation == "paper_units":
        doc.header["$PSLTSCALE"] = 0
    else:
        for entity in candidates:
            entity.dxf.linetype = "CONTINUOUS"
    stream = io.StringIO()
    doc.write(stream)
    report = build_native_scale_report(stream.getvalue().encode("utf-8"), files["E-ELECTRICAL-native.pdf"],
                                       contract["E-ELECTRICAL.dxf"]["sheets"])
    assert report["verdict"] == "FAIL" and any("STAIR_OVERHEAD" in error for error in report["errors"]), report


@pytest.fixture(scope="module", params=["E-201-Z02", "E-202"])
def actual_native_axis(actual_overhead, actual_native_reports, request):
    bundle, files, _ = actual_overhead
    native = actual_native_reports["E-ELECTRICAL.dxf"]
    assert native["verdict"] == "PASS", f"REQUIRES_INTACT_NATIVE_DASH_BASELINE:{native['errors']}"
    row, = [row for row in native["model_checks"] if row["sheet_id"] == request.param
            and row["check"] == "native_model_stair_overhead_projection"]
    measured = max(row["measurements"], key=lambda value: value["expected_length_mm"])
    doc = ezdxf.read(io.StringIO(bundle["E-ELECTRICAL.dxf"].decode("utf-8")))
    entity = doc.entitydb[measured["source_handle"]]
    assert entity.dxftype() == "LINE"
    view, = [value for value in doc.layout(request.param).query("VIEWPORT") if value.dxf.id > 1]
    matrix = view.get_transformation_matrix()
    a, b = (tuple(matrix.transform(point))[:2] for point in (entity.dxf.start, entity.dxf.end))
    length = math.dist(a, b)
    direction = ((b[0]-a[0])/length, (b[1]-a[1])/length)
    registration = row["translation_only_mm"]
    page_index, = [value["page_index"] for value in native["checks"] if value["sheet_id"] == request.param]
    segments = []
    with pymupdf.open(stream=files["E-ELECTRICAL-native.pdf"], filetype="pdf") as pdf:
        page = pdf[page_index]
        for draw in page.get_drawings():
            if draw.get("layer") != entity.dxf.layer:
                continue
            assert draw["type"] == "s" and draw.get("stroke_opacity", 1.) >= .9
            for item in draw["items"]:
                assert item[0] == "l", "Actual fixture strokes are independent native LINE fragments"
                points = [(p.x*25.4/72-registration[0], (page.rect.height-p.y)*25.4/72-registration[1])
                          for p in item[1:]]
                if max(abs(direction[0]*(p[1]-a[1])-direction[1]*(p[0]-a[0])) for p in points) > .05:
                    continue
                projected = [sum(direction[i]*(p[i]-a[i]) for i in range(2)) for p in points]
                if min(max(projected), length)-max(min(projected), 0.) <= .05:
                    continue
                segments.append(tuple(points if projected[0] <= projected[1] else points[::-1]))
    segments.sort(key=lambda segment: sum(direction[i]*(segment[0][i]-a[i]) for i in range(2)))
    pattern = resolve_simple_paper_dash_pattern(doc, entity, view.dxf.view_height/view.dxf.height)
    assert pattern == (.25, .125) and len(segments) >= 7
    baseline = match_native_dash_projection(a, b, segments, pattern, .05)
    assert baseline.passed and baseline.endpoint_error_mm <= .05, baseline
    assert len(baseline.intervals_mm) == len(baseline.expected_intervals_mm) == len(segments)
    return a, b, tuple(segments), pattern, direction


@pytest.mark.parametrize("mutation", ["erase", "duplicate", "bridge_gap", "move_one", "rescale", "shift_all", "pattern_scale", "fine_pattern"])
def test_actual_native_fragments_reject_corruption_without_fitting(actual_native_axis, mutation):
    a, b, original, pattern, direction = actual_native_axis
    assert match_native_dash_projection(a, b, original, pattern, .05).passed
    segments = list(original)
    middle = len(segments)//2
    if mutation == "erase":
        del segments[middle]
    elif mutation == "duplicate":
        segments.insert(middle, segments[middle])
    elif mutation == "bridge_gap":
        segments[middle:middle+2] = [(segments[middle][0], segments[middle+1][1])]
    elif mutation == "move_one":
        segments[middle] = tuple((p[0]-.2*direction[1], p[1]+.2*direction[0]) for p in segments[middle])
    elif mutation == "rescale":
        segments = [tuple((a[0]+1.02*(p[0]-a[0]), a[1]+1.02*(p[1]-a[1])) for p in segment) for segment in segments]
    elif mutation == "shift_all":
        segments = [tuple((p[0]+.2*direction[0], p[1]+.2*direction[1]) for p in segment) for segment in segments]
    elif mutation == "pattern_scale":
        pattern = tuple(2*value for value in pattern)
    else:
        pattern = (1e-12, 5e-13)
    result = match_native_dash_projection(a, b, segments, pattern, .05)
    assert not result.passed and result.error_codes, f"UNDETECTED_NATIVE_FRAGMENT_CORRUPTION:{mutation}:{result}"
    expected = {"erase": "DASH_FRAGMENT_INVENTORY", "duplicate": "DASH_DUPLICATE_OVERLAP",
                "bridge_gap": "DASH_FRAGMENT_INVENTORY", "move_one": "DASH_FRAGMENT_INVENTORY",
                "rescale": "DASH_ENDPOINT_MISMATCH", "shift_all": "DASH_ENDPOINT_MISMATCH",
                "pattern_scale": "DASH_FRAGMENT_INVENTORY", "fine_pattern": "DASH_FRAGMENT_INVENTORY"}
    assert expected[mutation] in result.error_codes


@pytest.mark.parametrize("mutation", ["byblock", "invalid_entity_scale", "invalid_global_scale", "invalid_paper_scale"])
def test_actual_source_pattern_resolution_honors_dxf_validation(actual_overhead, mutation):
    bundle, _, _ = actual_overhead
    doc = ezdxf.read(io.StringIO(bundle["E-ELECTRICAL.dxf"].decode("utf-8")))
    entity = next(entity for entity in doc.modelspace().query("LINE") if "A-STAIR-OVERHEAD" in entity.dxf.layer)
    assert resolve_simple_paper_dash_pattern(doc, entity, 100.) == (.25, .125)
    if mutation == "byblock":
        entity.dxf.linetype = "BYBLOCK"
    elif mutation == "invalid_entity_scale":
        entity.dxf.ltscale = float("nan")
        assert entity.dxf.ltscale == 1., "ezdxf sanitizes invalid entity scale before metrology"
        assert resolve_simple_paper_dash_pattern(doc, entity, 100.) == (.25, .125)
        return
    elif mutation == "invalid_global_scale":
        doc.header["$LTSCALE"] = -1.
    else:
        doc.header["$PSLTSCALE"] = 2
    with pytest.raises(ValueError, match="source.*(linetype|scale)"):
        resolve_simple_paper_dash_pattern(doc, entity, 100.)


@pytest.mark.parametrize("turns", range(4))
def test_actual_native_dash_metrology_preserves_rigid_source_frames(actual_native_axis, turns):
    a, b, original, pattern, _ = actual_native_axis
    theta = turns*math.pi/2

    def transform(point):
        return (point[0]*math.cos(theta)-point[1]*math.sin(theta)+19.375,
                point[0]*math.sin(theta)+point[1]*math.cos(theta)-57.125)

    baseline = match_native_dash_projection(a, b, original, pattern, .05)
    result = match_native_dash_projection(transform(a), transform(b),
        [(transform(c), transform(d)) for c, d in original], pattern, .05)
    assert baseline.passed and result.passed, result
    assert result.measured_length_mm == pytest.approx(baseline.measured_length_mm, abs=1e-10)
    assert len(result.expected_intervals_mm) == len(baseline.expected_intervals_mm)
    for current, before in zip(result.intervals_mm, baseline.intervals_mm, strict=True):
        assert current == pytest.approx(before, abs=1e-10)


def test_actual_clipped_native_dashes_keep_full_source_pattern_phase(actual_native_axis):
    a, b, original, pattern, direction = actual_native_axis
    baseline = match_native_dash_projection(a, b, original, pattern, .05)
    assert baseline.passed
    left, right = baseline.expected_intervals_mm[1], baseline.expected_intervals_mm[-2]
    lo, hi = left[0]+.04*(left[1]-left[0]), right[0]+.24*(right[1]-right[0])
    clipped = []
    for c, d in original:
        t0, t1 = (sum(direction[i]*(p[i]-a[i]) for i in range(2)) for p in (c, d))
        low, high = max(lo, t0), min(hi, t1)
        if high <= low:
            continue
        clipped.append(tuple(tuple(c[i]+(d[i]-c[i])*(value-t0)/(t1-t0) for i in range(2))
                             for value in (low, high)))
    start = tuple(a[i]+lo*direction[i] for i in range(2))
    end = tuple(a[i]+hi*direction[i] for i in range(2))
    result = match_native_dash_projection(start, end, clipped, pattern, .05, source_extent=(a, b))
    assert result.passed and result.endpoint_error_mm <= .05, result
    rephased = match_native_dash_projection(start, end, clipped, pattern, .05)
    assert not rephased.passed and "DASH_PATTERN_POSITION_MISMATCH" in rephased.error_codes
