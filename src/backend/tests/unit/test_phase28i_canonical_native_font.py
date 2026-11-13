"""Actual same-source native PDFs: verified face versus retained real fallback."""
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import ezdxf
import pytest

from app.services.generators.cad_native_rcp_proof import build_native_rcp_report


@pytest.fixture(scope='module')
def actual():
    path = Path(__file__).parents[1] / 'fixtures/phase28i_canonical_native_font_20261028.zip'
    assert sha256(path.read_bytes()).hexdigest() == 'f2ace59d55541c17c200fe15e06530b27d38f7915256bcbfdfc50face97fc53d'
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    provenance = json.loads(members['provenance.json'])
    assert provenance['scope'] == 'ACTUAL_LOCAL_NATIVE_FONT_REGRESSION_NOT_API_CLOUD_OR_FULL_ACCEPTANCE'
    for name, digest in provenance['sha256'].items():
        assert sha256(members[name]).hexdigest() == digest
    with zipfile.ZipFile(io.BytesIO(members['package.zip'])) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        source = archive.read('E-ELECTRICAL.dxf')
    contract, = [r for r in manifest['cad_package_contract']['discipline_files'] if r['file_name']=='E-ELECTRICAL.dxf']
    return members, source, contract['sheets']


def test_actual_canonical_native_font_glyph_inventory_and_curves(actual):
    members, source, sheets = actual
    result = build_native_rcp_report(source, members['good.pdf'], sheets)
    assert result['verdict'] == 'PASS', result['errors']
    assert result['errors'] == [] and len(result['records']) == 32
    assert result['font_records']
    assert all(r['native_fonts'] == ['Sarabun-Regular'] for r in result['font_records'])


def test_actual_previous_fallback_is_still_rejected(actual):
    members, source, sheets = actual
    result = build_native_rcp_report(source, members['bad.pdf'], sheets)
    assert result['verdict'] == 'FAIL'
    assert any(r['code']=='NATIVE_RCP_FACE_DISAGREES_WITH_LAYOUT' for r in result['errors'])


@pytest.mark.parametrize('mutation', ['missing', 'wrong_family', 'wrong_file'])
def test_saved_source_font_mutations_cannot_receive_native_pass(actual, mutation):
    members, source, sheets = actual
    doc = ezdxf.read(io.StringIO(source.decode()))
    style = doc.styles.get('SCAFFOLD-RCP-REGULAR')
    if mutation == 'missing':
        doc.styles.remove('SCAFFOLD-RCP-REGULAR')
    elif mutation == 'wrong_family':
        style.set_extended_font_data('Arial', italic=False, bold=False)
    else:
        style.dxf.font = 'Arial.ttf'
    stream = io.StringIO()
    doc.write(stream)
    result = build_native_rcp_report(stream.getvalue().encode(), members['good.pdf'], sheets)
    assert result['verdict'] == 'FAIL'
    assert any(r['code']=='NATIVE_RCP_SOURCE_REGULAR_FACE_UNSPECIFIED' for r in result['errors'])
