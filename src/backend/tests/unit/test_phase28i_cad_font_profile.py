"""Actual licensed CAD font bytes and glyph renderer binding, with no core mocks."""
from hashlib import sha256
import importlib
import importlib.util
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

import ezdxf
from ezdxf import bbox
import pytest


ROOT = Path(__file__).resolve().parents[4]
ASSETS = ROOT / 'src/backend/app/assets/fonts'
FONT_SHA = '226d4f368fbc0457990ddef2692679badfd2c1a4e89e5ac4d43c10ba7743b2f1'
LICENSE_SHA = 'b26cae1321380296ba8311b632a397d5eac11b47197f9d0aa0b9310f1531ad60'


def profile_module():
    name = 'app.services.generators.cad_font_profile'
    assert importlib.util.find_spec(name) is not None, 'CAD_FONT_PROFILE_MISSING: no exact shared resource/binding contract'
    return importlib.import_module(name)


def copied_assets(tmp_path):
    folder = tmp_path / 'actual-fonts'
    folder.mkdir()
    for name in ('Sarabun-Regular.ttf', 'OFL-Sarabun.txt'):
        shutil.copyfile(ASSETS / name, folder / name)
    return folder


def test_canonical_font_profile_has_exact_source_identity_and_portable_assets():
    module = profile_module()
    profile = module.load_cad_font_profile()
    payload = profile.to_payload()
    assert payload == {
        'schema': 'scaffold.cad_font_profile/1', 'profile_id': 'sarabun-regular-1.000',
        'filename': 'Sarabun-Regular.ttf', 'family': 'Sarabun', 'style': 'Regular',
        'postscript_name': 'Sarabun-Regular', 'version': 'Version 1.000; ttfautohint (v1.6)',
        'font_sha256': FONT_SHA, 'license_sha256': LICENSE_SHA, 'license': 'OFL-1.1',
        'font_member': 'fonts/Sarabun-Regular.ttf', 'license_member': 'fonts/OFL-Sarabun.txt',
        'upstream_commit': '7d82a06388d70ec34312df7e7cede76ba8bbf7b5',
        'required_ezdxf_version': '1.4.5', 'required_fonttools_version': '4.67.0',
    }
    assert profile.resource_path == (ASSETS / 'Sarabun-Regular.ttf').resolve()
    assert sha256(profile.asset_bytes()).hexdigest() == FONT_SHA
    members = profile.package_assets()
    assert set(members) == {'fonts/Sarabun-Regular.ttf', 'fonts/OFL-Sarabun.txt'}
    assert sha256(members['fonts/OFL-Sarabun.txt']).hexdigest() == LICENSE_SHA
    assert 'Copyright 2018 The Sarabun Project Authors' in members['fonts/OFL-Sarabun.txt'].decode()
    assert str(ROOT) not in json.dumps(payload)


def test_pinned_assets_cannot_change_bytes_through_git_line_endings():
    paths = ['src/backend/app/assets/fonts/Sarabun-Regular.ttf',
             'src/backend/app/assets/fonts/OFL-Sarabun.txt']
    raw = subprocess.check_output(['git', 'check-attr', '-z', 'text', '--', *paths], cwd=ROOT)
    values = raw.decode().rstrip('\0').split('\0')
    assert len(values) == 6
    actual = {values[i]: (values[i + 1], values[i + 2]) for i in range(0, len(values), 3)}
    assert actual == {name: ('text', 'unset') for name in paths}, 'CAD_FONT_GIT_BYTES_NOT_PINNED'


def test_font_measurement_dependencies_are_exactly_pinned():
    from packaging.requirements import Requirement
    lines = (ROOT / 'src/backend/requirements.txt').read_text().splitlines()
    requirements = [Requirement(line.split('#', 1)[0].strip()) for line in lines
                    if line.split('#', 1)[0].strip()]
    actual = {row.name.lower(): str(row.specifier) for row in requirements}
    assert actual.get('ezdxf') == '==1.4.5', 'CAD_FONT_MEASUREMENT_STACK_UNPINNED'
    assert actual.get('fonttools') == '==4.67.0', 'CAD_FONT_MEASUREMENT_STACK_UNPINNED'


@pytest.mark.parametrize('mutation,code', [
    ('missing_font', 'CAD_FONT_ASSET_MISSING'), ('changed_font', 'CAD_FONT_ASSET_HASH_MISMATCH'),
    ('wrong_real_face', 'CAD_FONT_ASSET_HASH_MISMATCH'), ('missing_license', 'CAD_FONT_LICENSE_MISSING'),
    ('changed_license', 'CAD_FONT_LICENSE_HASH_MISMATCH'),
])
def test_actual_font_asset_corruption_is_rejected(tmp_path, mutation, code):
    module = profile_module()
    folder = copied_assets(tmp_path)
    font, license_path = folder / 'Sarabun-Regular.ttf', folder / 'OFL-Sarabun.txt'
    if mutation == 'missing_font':
        font.unlink()
    elif mutation == 'changed_font':
        body = bytearray(font.read_bytes())
        body[-1] ^= 1
        font.write_bytes(body)
    elif mutation == 'wrong_real_face':
        shutil.copyfile(ASSETS / 'Sarabun-Bold.ttf', font)
    elif mutation == 'missing_license':
        license_path.unlink()
    else:
        license_path.write_bytes(license_path.read_bytes() + b'changed')
    with pytest.raises(module.CadFontProfileError, match=code):
        module.load_cad_font_profile(folder)


def test_already_loaded_profile_cannot_hide_later_resource_corruption(tmp_path):
    module = profile_module()
    folder = copied_assets(tmp_path)
    profile = module.load_cad_font_profile(folder)
    font = folder / 'Sarabun-Regular.ttf'
    font.write_bytes(font.read_bytes()[:-1])
    with pytest.raises(module.CadFontProfileError, match='CAD_FONT_ASSET_HASH_MISMATCH'):
        profile.asset_bytes()
    with pytest.raises(module.CadFontProfileError, match='CAD_FONT_ASSET_HASH_MISMATCH'):
        profile.package_assets()


def test_actual_font_covers_english_thai_and_units_and_rejects_missing_glyph():
    module = profile_module()
    profile = module.load_cad_font_profile()
    profile.assert_supported('SW-C-01-5 Lighting fixture 2.5 mm\u00b2 \u00b0C \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33')
    with pytest.raises(module.CadFontProfileError, match='CAD_FONT_GLYPH_MISSING.*U\\+10FFFF'):
        profile.assert_supported('Device\U0010ffff')


@pytest.mark.parametrize('height', [0., -1., float('nan'), float('inf'), True, '3', None, 10**1000])
def test_profile_rejects_invalid_physical_cap_height(height):
    module = profile_module()
    with pytest.raises(module.CadFontProfileError, match='CAD_FONT_CAP_HEIGHT_INVALID'):
        module.canonical_cad_font(height)


def test_profile_binds_actual_glyph_renderer_and_saved_editable_dxf_style():
    module = profile_module()
    from ezdxf.fonts.fonts import TrueTypeFont
    profile = module.load_cad_font_profile()
    font = module.canonical_cad_font(3.)
    assert isinstance(font, TrueTypeFont)
    assert sha256(font.glyph_cache.font.reader.file.getvalue()).hexdigest() == FONT_SHA
    document = ezdxf.new('R2010')
    style = module.apply_cad_font_style(document, 'SCAFFOLD-CAD-REGULAR')
    entity = document.modelspace().add_text('SW-C-01-5', dxfattribs={'style': style, 'height': 3.})
    bounds = bbox.extents([entity], fast=False)
    assert bounds.has_data and abs(bounds.size.x - font.text_width('SW-C-01-5')) < 1e-9
    stream = io.StringIO()
    document.write(stream)
    saved = ezdxf.read(io.StringIO(stream.getvalue()))
    actual = saved.styles.get(style)
    assert actual.dxf.font == profile.to_payload()['filename']
    assert actual.get_extended_font_data() == ('Sarabun', False, False)
    assert actual.dxf.width == 1. and actual.dxf.oblique == 0.
    assert len(saved.modelspace().query('TEXT')) == 1
    assert saved.modelspace().query('TEXT')[0].dxf.text == 'SW-C-01-5'


@pytest.mark.parametrize('environment', ['available_wrong_face_only', 'preloaded_wrong_real_face'])
def test_actual_isolated_font_environment_never_silently_falls_back(tmp_path, environment):
    profile_module()
    folder = tmp_path / 'wrong-face'
    folder.mkdir()
    shutil.copyfile(ASSETS / 'Sarabun-Bold.ttf', folder / 'Sarabun-Regular.ttf')
    code = '''
import contextlib,hashlib,json,sys
from pathlib import Path
with contextlib.redirect_stdout(sys.stderr):
    from ezdxf.fonts import fonts
    fonts.font_manager.clear()
    fonts.font_manager.build([sys.argv[2]],support_dirs=False)
    if sys.argv[1]=='preloaded_wrong_real_face':
        fonts.font_manager.scan_folder(Path(sys.argv[2]))
        fonts.make_font('Sarabun-Regular.ttf',3.)
    from app.services.generators.cad_font_profile import canonical_cad_font,CadFontProfileError
    try:
        font=canonical_cad_font(3.)
    except CadFontProfileError as error:
        print(json.dumps({'error':str(error)}),file=sys.__stdout__)
        raise
print(json.dumps({'font_sha256':hashlib.sha256(font.glyph_cache.font.reader.file.getvalue()).hexdigest(),
                  'width_mm':font.text_width('SW-C-01-5')}))
'''
    import os
    completed = subprocess.run([sys.executable, '-X', 'utf8', '-c', code, environment, str(folder)], cwd=ROOT,
                               env={**os.environ, 'PYTHONPATH': str(ROOT / 'src/backend')},
                               capture_output=True, text=True, encoding='utf-8', check=False)
    payload = json.loads(completed.stdout)
    if environment == 'available_wrong_face_only':
        assert completed.returncode == 0, completed.stderr
        assert payload['font_sha256'] == FONT_SHA
        assert math.isclose(payload['width_mm'], 19.77857142857143, abs_tol=1e-10)
    else:
        assert completed.returncode != 0
        assert 'CAD_FONT_RUNTIME_BINDING_MISMATCH' in payload['error']
