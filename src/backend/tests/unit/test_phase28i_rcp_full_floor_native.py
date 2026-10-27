"""Actual AutoCAD circular control strokes: source phase and corruption checks."""
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import zipfile

import ezdxf
import pymupdf
import pytest

from app.services.generators.cad_native_rcp_proof import build_native_rcp_report


FIXTURE = Path(__file__).parents[1] / 'fixtures/phase28i_rcp_full_floor_native_20261027.zip'


def actual_native():
    body = FIXTURE.read_bytes()
    assert sha256(body).hexdigest() == 'a23f8896ce76cf188052cbadbeda4fce67081410f03f06681de5ee8e109b0e1b'
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        provenance = json.loads(archive.read('provenance.json'))
        assert provenance['scope'] == 'ACTUAL_LOCAL_REGRESSION_NATIVE_NOT_API_OR_CLOUD'
        for name, expected in provenance['sha256'].items():
            assert sha256(archive.read(name)).hexdigest() == expected
        source, pdf = archive.read('actual-source-package.zip'), archive.read('actual-electrical-native.pdf')
        receipt = json.loads(archive.read('actual-native-receipt.json').decode('utf-8-sig'))
    assert sha256(source).hexdigest() == receipt['source_zip_sha256']
    operation = next(row for row in receipt['native_operations'] if row['dxf_file'] == 'E-ELECTRICAL.dxf')
    assert sha256(pdf).hexdigest() == operation['plot']['pdf_sha256']
    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        dxf = archive.read('E-ELECTRICAL.dxf')
        manifest = json.loads(archive.read('manifest.json'))
    sheets = next(row['sheets'] for row in manifest['cad_package_contract']['discipline_files']
                  if row['discipline'] == 'electrical')
    return dxf, pdf, sheets


def test_actual_full_floor_native_arc_pattern_and_all_labels_match_source():
    dxf, pdf, sheets = actual_native()
    report = build_native_rcp_report(dxf, pdf, sheets)
    assert report['verdict'] == 'PASS', report['errors']
    assert report['tolerance_paper_mm'] == .05
    assert report['applicable_sheet_count'] == 3 and len(report['records']) == 32
    assert all(row['match']['passed'] for row in report['records'])
    document = ezdxf.read(io.StringIO(dxf.decode()))
    for row in report['records']:
        control = document.entitydb[row['handle']]
        arc = list(control.virtual_entities())[row['leg']]
        viewport = next(v for v in document.layout(row['sheet_id']).query('VIEWPORT') if v.dxf.id > 1)
        denominator = viewport.dxf.view_height / viewport.dxf.height
        length = arc.dxf.radius * math.radians((arc.dxf.end_angle - arc.dxf.start_angle) % 360) / denominator
        assert math.isclose(row['source_arc_length_paper_mm'], length, rel_tol=1e-12)
    assert all(not row['glyph_overlap_pairs'] for row in report['font_records'])
    assert {row['corruption'] for row in report['sensitivity_controls'] if row['rejected']} == {
        'missing_dash', 'duplicate_dash', 'displaced_dash'}


@pytest.mark.parametrize('mutation', ['missing_native_stroke', 'wrong_source_curve', 'wrong_source_pattern'])
def test_real_native_arc_reader_rejects_actual_stroke_or_source_corruption(mutation):
    dxf, pdf, sheets = actual_native()
    document = ezdxf.read(io.StringIO(dxf.decode()))
    control = next(e for e in document.modelspace() if e.has_xdata('SCAFFOLD')
                   and any(tag.value == 'RCP_CONTROL' for tag in e.get_xdata('SCAFFOLD')))
    if mutation == 'missing_native_stroke':
        with pymupdf.open(stream=pdf, filetype='pdf') as native:
            page = native[next(i for i, s in enumerate(sheets) if s['sheet_id'] == 'E-101')]
            before = page.get_drawings()
            drawing = next(d for d in before if d.get('layer') == control.dxf.layer and d['items'])
            rect = pymupdf.Rect(drawing['rect'])
            rect.x0 -= .01
            rect.y0 -= .01
            rect.x1 += .01
            rect.y1 += .01
            page.add_redact_annot(rect, fill=None)
            page.apply_redactions(images=0, text=0, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
            assert len(page.get_drawings()) < len(before), 'Mutation must actually remove native vectors'
            pdf = native.tobytes()
    else:
        if mutation == 'wrong_source_curve':
            points = list(control.get_points('xyb'))
            points[0] = (*points[0][:2], points[0][2] * 1.1)
            control.set_points(points, format='xyb')
        else:
            control.dxf.ltscale *= 1.1
        output = io.StringIO()
        document.write(output)
        dxf = output.getvalue().encode()
    report = build_native_rcp_report(dxf, pdf, sheets)
    assert report['verdict'] == 'FAIL'
    codes = [str(row.get('code') or row.get('codes')) for row in report['errors']]
    assert any('DASH' in code or 'STROKE_UNMATCHED' in code for code in codes), report['errors']
