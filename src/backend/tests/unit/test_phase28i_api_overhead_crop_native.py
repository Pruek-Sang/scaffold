"""Actual downloaded/native CAD: a crop boundary may end in a source dash gap."""
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import zipfile

import ezdxf
import pymupdf
import pytest

from app.services.generators.cad_native_scale_proof import build_native_scale_report


FIXTURE = Path(__file__).parents[1] / 'fixtures/phase28i_api_native_overhead_crop_20261027.zip'


def actual_api_native():
    body = FIXTURE.read_bytes()
    assert sha256(body).hexdigest() == '7137cf97097a79e3ddfbb86ed7d2967bb18e9088abc090e1bf0d7c1996b25693'
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        provenance = json.loads(archive.read('provenance.json'))
        assert provenance['scope'] == 'ACTUAL_LOCAL_API_DB_DOWNLOAD_NATIVE_NOT_CLOUD'
        for name, digest in provenance['sha256'].items():
            assert sha256(archive.read(name)).hexdigest() == digest
        source = archive.read('actual-source-package.zip')
        pdf = archive.read('actual-sanitary-native.pdf')
        receipt = json.loads(archive.read('actual-native-receipt.json').decode('utf-8-sig'))
    assert receipt['scope'] == 'LOCAL_ONLY_API_DB_DOWNLOAD'
    assert sha256(source).hexdigest() == receipt['source_zip_sha256']
    operation = next(row for row in receipt['native_operations'] if row['dxf_file'] == 'P-SANITARY.dxf')
    assert sha256(pdf).hexdigest() == operation['plot']['pdf_sha256']
    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        dxf = archive.read('P-SANITARY.dxf')
    for key in ('project_id', 'spec_id', 'design_run_id', 'export_id'):
        assert receipt[key] == manifest[key]
    sheets = next(row['sheets'] for row in manifest['cad_package_contract']['discipline_files']
                  if row['discipline'] == 'sanitary')
    return dxf, pdf, sheets


def test_actual_api_native_clipped_overhead_matches_source_ink_not_empty_gap():
    dxf, pdf, sheets = actual_api_native()
    report = build_native_scale_report(dxf, pdf, sheets)
    assert report['verdict'] == 'PASS', report['errors']
    proof = next(row for row in report['model_checks'] if row['sheet_id'] == 'P-212'
                 and row['check'] == 'native_model_stair_overhead_projection')
    row = next(row for row in proof['measurements'] if row['source_handle'] == '4C3')
    source_ink = row['line_pattern']['source_intervals_mm']
    assert row['expected_length_mm'] - source_ink[-1][1] > .05
    assert math.isclose(row['expected_length_mm'], 5.507047619047626, abs_tol=1e-9)
    assert row['endpoint_error_mm'] < .05 and row['pass']
    assert not row['line_pattern']['errors']
    assert abs(row['measured_length_mm'] - (source_ink[-1][1] - source_ink[0][0])) < .05


@pytest.mark.parametrize('mutation', ['missing_native_dash', 'wrong_source_extent', 'wrong_source_pattern'])
def test_actual_clipped_overhead_still_rejects_missing_ink_and_wrong_source(mutation):
    dxf, pdf, sheets = actual_api_native()
    document = ezdxf.read(io.StringIO(dxf.decode()))
    entity = document.entitydb['4C3']
    if mutation == 'missing_native_dash':
        with pymupdf.open(stream=pdf, filetype='pdf') as native:
            page = native[next(i for i, row in enumerate(sheets) if row['sheet_id'] == 'P-212')]
            before = page.get_drawings()
            drawing = next(row for row in before if row.get('layer') == entity.dxf.layer and row['items'])
            rect = pymupdf.Rect(drawing['rect'])
            rect.x0 -= .01
            rect.y0 -= .01
            rect.x1 += .01
            rect.y1 += .01
            page.add_redact_annot(rect, fill=None)
            page.apply_redactions(images=0, text=0, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
            assert len(page.get_drawings()) < len(before)
            pdf = native.tobytes()
    else:
        if mutation == 'wrong_source_extent':
            point = entity.dxf.start
            entity.dxf.start = (point.x, point.y + 80, point.z)
        else:
            entity.dxf.ltscale *= 1.3
        output = io.StringIO()
        document.write(output)
        dxf = output.getvalue().encode()
    report = build_native_scale_report(dxf, pdf, sheets)
    assert report['verdict'] == 'FAIL'
    assert any('CAD_NATIVE_MODEL_STAIR_OVERHEAD' in row for row in report['errors']), report['errors']
