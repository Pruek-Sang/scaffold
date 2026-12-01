"""Read actual ZIP/font/DXF bytes; never trust producer profile or PASS flags."""
from copy import deepcopy
import importlib
import importlib.util
import io
import json
from pathlib import Path
import warnings
import zipfile
import os
import subprocess
import sys

import ezdxf
import pytest

from app.services.generators.cad_font_profile import apply_cad_font_style, load_cad_font_profile


ROOT = Path(__file__).resolve().parents[4]
PROFILE = 'fonts/cad-font-profile.json'
FONT = 'fonts/Sarabun-Regular.ttf'
LICENSE = 'fonts/OFL-Sarabun.txt'


def reader():
    name = 'app.services.generators.cad_font_readback'
    assert importlib.util.find_spec(name) is not None, 'CAD_FONT_READBACK_MISSING: no independent delivered-byte/style proof'
    return importlib.import_module(name)


def editable_drawing(mutation=None):
    doc = ezdxf.new('R2010')
    style_name = apply_cad_font_style(doc, 'SCAFFOLD-CAD-REGULAR')
    text = doc.modelspace().add_text('SW-C-01-5', dxfattribs={'style': style_name, 'height': 3.})
    mtext = doc.layout().add_mtext('Room 2.5 mm\\U+00B2', dxfattribs={'style': style_name, 'char_height': 2.5})
    style = doc.styles.get(style_name)
    if mutation == 'face':
        style.dxf.font = 'Arial.ttf'
    elif mutation == 'extended_face':
        style.set_extended_font_data('Arial', italic=False, bold=False)
    elif mutation == 'italic':
        style.set_extended_font_data('Sarabun', italic=True, bold=False)
    elif mutation == 'bold':
        style.set_extended_font_data('Sarabun', italic=False, bold=True)
    elif mutation == 'oblique':
        style.dxf.oblique = 10.
    elif mutation == 'width':
        style.dxf.width = .8
    elif mutation == 'generation':
        style.dxf.generation_flags = 2
    elif mutation == 'standard':
        text.dxf.style = 'Standard'
    elif mutation == 'inline':
        mtext.text = '{\\fArial|b0|i0;Room}'
    elif mutation == 'unsupported':
        text.dxf.text = 'Device\U0010ffff'
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode()


def actual_members(mutation=None):
    profile = load_cad_font_profile()
    return {**profile.package_assets(), PROFILE: json.dumps(profile.to_payload()).encode(),
            'A-ARCH.dxf': editable_drawing(mutation)}


def package(members, *, duplicate=None):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, body in members.items():
            # Serialize the literal hostile name, without Windows path normalization.
            info = zipfile.ZipInfo('member')
            info.filename = name
            archive.writestr(info, body)
        if duplicate:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always', UserWarning)
                archive.writestr(duplicate, members[FONT])
            if duplicate in members:
                assert any('Duplicate name' in str(row.message) for row in caught)
    return stream.getvalue()


def test_actual_delivered_font_and_editable_styles_are_read_back_independently():
    result = reader().verify_cad_font_package(package(actual_members()))
    assert result == {'schema': 'scaffold.cad_font_readback/1', 'profile_id': 'sarabun-regular-1.000',
                      'font_sha256': load_cad_font_profile().to_payload()['font_sha256'],
                      'license_sha256': load_cad_font_profile().to_payload()['license_sha256'],
                      'files': [{'file_name': 'A-ARCH.dxf', 'text_count': 2,
                                 'styles': ['SCAFFOLD-CAD-REGULAR']}]}


def test_independent_fresh_process_binds_real_delivered_face_before_bbox(tmp_path):
    source = tmp_path / 'actual-font-package.zip'
    source.write_bytes(package(actual_members()))
    empty = tmp_path / 'empty-host-font-directory'
    empty.mkdir()
    code = '''
import contextlib,hashlib,json,sys
with contextlib.redirect_stdout(sys.stderr):
    from ezdxf.fonts import fonts
    fonts.font_manager.clear()
    fonts.font_manager.build([sys.argv[2]],support_dirs=False)
    from pathlib import Path
    from app.services.generators.cad_font_readback import verify_cad_font_package
    proof=verify_cad_font_package(Path(sys.argv[1]).read_bytes())
    assert fonts.font_manager.has_font('Sarabun-Regular.ttf'), 'CAD_READER_FONT_NOT_BOUND'
    font=fonts.make_font('Sarabun-Regular.ttf',3.)
    actual=hashlib.sha256(font.glyph_cache.font.reader.file.getvalue()).hexdigest()
print(json.dumps({'font_sha256':actual,'width':font.text_width('SW-C-01-5'),'proof':proof}))
'''
    completed = subprocess.run([sys.executable, '-X', 'utf8', '-c', code, str(source), str(empty)],
                               cwd=ROOT, env={**os.environ, 'PYTHONPATH': str(ROOT / 'src/backend')},
                               capture_output=True, text=True, encoding='utf-8', check=False)
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result['font_sha256'] == load_cad_font_profile().to_payload()['font_sha256']
    assert result['width'] == pytest.approx(19.77857142857143, abs=1e-10)
    assert result['proof']['files'] == [{'file_name': 'A-ARCH.dxf', 'text_count': 2,
                                       'styles': ['SCAFFOLD-CAD-REGULAR']}]


@pytest.mark.parametrize('mutation,code', [
    ('profile_missing', 'CAD_FONT_PROFILE_MISSING'), ('font_missing', 'CAD_FONT_ASSET_MISSING'),
    ('license_missing', 'CAD_FONT_LICENSE_MISSING'), ('font_changed', 'CAD_FONT_ASSET_HASH_MISMATCH'),
    ('license_changed', 'CAD_FONT_LICENSE_HASH_MISMATCH'), ('profile_wrong', 'CAD_FONT_PROFILE_MISMATCH'),
    ('profile_extra', 'CAD_FONT_PROFILE_MISMATCH'), ('profile_duplicate_key', 'CAD_FONT_PROFILE_INVALID'),
    ('profile_invalid', 'CAD_FONT_PROFILE_INVALID'), ('no_drawing', 'CAD_FONT_DRAWING_MISSING'),
    ('broken_drawing', 'CAD_FONT_DRAWING_INVALID'), ('extra_font', 'CAD_FONT_UNDECLARED_ASSET'),
])
def test_real_delivered_asset_and_profile_mutations_fail_precisely(mutation, code):
    module = reader()
    members = deepcopy(actual_members())
    if mutation in {'profile_missing', 'font_missing', 'license_missing'}:
        del members[{'profile_missing': PROFILE, 'font_missing': FONT, 'license_missing': LICENSE}[mutation]]
    elif mutation in {'font_changed', 'license_changed'}:
        key = FONT if mutation == 'font_changed' else LICENSE
        members[key] += b'changed'
    elif mutation.startswith('profile_'):
        payload = json.loads(members[PROFILE])
        if mutation == 'profile_wrong':
            payload['font_sha256'] = '0' * 64
        elif mutation == 'profile_extra':
            payload['producer_says_pass'] = True
        members[PROFILE] = (b'{"schema":"first","schema":"second"}' if mutation == 'profile_duplicate_key'
                            else b'not-json' if mutation == 'profile_invalid' else json.dumps(payload).encode())
    elif mutation == 'no_drawing':
        del members['A-ARCH.dxf']
    elif mutation == 'broken_drawing':
        members['A-ARCH.dxf'] = b'not-a-drawing'
    else:
        members['fonts/Other.ttf'] = members[FONT]
    with pytest.raises(module.CadFontReadbackError, match=code):
        module.verify_cad_font_package(package(members))


@pytest.mark.parametrize('mutation', ['face', 'extended_face', 'italic', 'bold', 'oblique', 'width',
                                     'generation', 'standard', 'inline', 'unsupported'])
def test_actual_saved_active_style_and_text_cannot_hide_an_unverified_face(mutation):
    module = reader()
    expected = ('CAD_FONT_INLINE_OVERRIDE' if mutation == 'inline' else
                'CAD_FONT_GLYPH_MISSING' if mutation == 'unsupported' else 'CAD_FONT_STYLE_MISMATCH')
    with pytest.raises(module.CadFontReadbackError, match=expected):
        module.verify_cad_font_package(package(actual_members(mutation)))


@pytest.mark.parametrize('duplicate', [FONT, 'FONTS/SARABUN-REGULAR.TTF'])
def test_duplicate_and_case_colliding_real_zip_members_are_rejected(duplicate):
    module = reader()
    with pytest.raises(module.CadFontReadbackError, match='CAD_FONT_PACKAGE_DUPLICATE_MEMBER'):
        module.verify_cad_font_package(package(actual_members(), duplicate=duplicate))


@pytest.mark.parametrize('unsafe', ['../fonts/Sarabun-Regular.ttf', 'fonts/../Other.ttf',
                                   'fonts\\Sarabun-Regular.ttf', '/fonts/Sarabun-Regular.ttf'])
def test_reader_never_extracts_or_accepts_unsafe_member_paths(unsafe):
    module = reader()
    members = actual_members()
    members[unsafe] = members[FONT]
    with pytest.raises(module.CadFontReadbackError, match='CAD_FONT_PACKAGE_UNSAFE_MEMBER'):
        module.verify_cad_font_package(package(members))


def test_retained_actual_legacy_package_is_not_relabelled_canonical():
    module = reader()
    body = (ROOT / 'src/backend/tests/fixtures/phase28i_rcp_full_floor_generated_20261027.zip').read_bytes()
    with pytest.raises(module.CadFontReadbackError, match='CAD_FONT_PROFILE_MISSING'):
        module.verify_cad_font_package(body)


def test_adding_a_valid_profile_to_real_legacy_cad_cannot_fake_canonical_adoption():
    module = reader()
    path = ROOT / 'src/backend/tests/fixtures/phase28i_rcp_full_floor_generated_20261027.zip'
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    profile = load_cad_font_profile()
    members.update(profile.package_assets())
    members[PROFILE] = json.dumps(profile.to_payload()).encode()
    with pytest.raises(module.CadFontReadbackError, match='CAD_FONT_STYLE_MISMATCH.*A-ARCH.dxf/Standard'):
        module.verify_cad_font_package(package(members))
