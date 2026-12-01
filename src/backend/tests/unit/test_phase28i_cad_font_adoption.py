"""Canonical CAD migration on the actual frozen engine source, not dummy rooms."""
from dataclasses import asdict
from hashlib import sha256
import io
import json
import zipfile
import subprocess
import sys
import os
from copy import deepcopy

import ezdxf
from ezdxf import bbox
import pytest

from app.services.generators.cad_font_profile import FONT_FILENAME, FONT_FAMILY, FONT_SHA256
from app.services.generators.cad_package_contract import build_cad_package_contract, usable_cad_viewport_size_mm
from app.services.generators.cad_font_readback import PROFILE_MEMBER, verify_cad_font_package
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from app.services.generators.cad_rendered_drafting_gate import build_rendered_cad_drafting_report
from app.services.generators.drawing_set_model import build_drawing_set_model
from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator
from app.services.generators.discipline_dxf_package import (
    _draw_rcp_overview_legend, _draw_power_overview_legend, _xdata_values, _xdata_value,
)
from tests.unit.test_phase28i_rcp_stair_coverage import actual_semantic_source


def test_new_assembler_binds_standard_to_canonical_face_before_any_geometry():
    doc = CompositeAssembler().doc
    style = doc.styles.get('Standard')
    assert style.dxf.font == FONT_FILENAME, 'CAD_DEFAULT_FONT_NOT_CANONICAL'
    assert style.get_extended_font_data() == (FONT_FAMILY, False, False)
    assert style.dxf.width == 1. and style.dxf.oblique == 0.


def test_rendered_gate_rejects_missing_delivered_font_before_claiming_native_evaluation():
    from pathlib import Path
    fixture = Path(__file__).parents[1] / 'fixtures/phase28i_rcp_full_floor_canonical_generated_20261028.zip'
    with zipfile.ZipFile(fixture) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    verify_cad_font_package(fixture.read_bytes())
    del members['fonts/Sarabun-Regular.ttf']
    report = build_rendered_cad_drafting_report(json.loads(members['manifest.json']), members, {})
    assert report['verdict'] == 'FAIL'
    assert any('CAD_FONT_ASSET_MISSING' in error for error in report['errors']), report['errors']
    assert report['evaluated_sheet_count'] == 0


def test_actual_rcp_top_notes_fit_declared_canonical_paper_band():
    from pathlib import Path
    source = actual_semantic_source()
    contract = build_cad_package_contract(build_drawing_set_model(source), orientation='north')
    root = Path(__file__).resolve().parents[4]
    with zipfile.ZipFile(root / 'src/backend/tests/fixtures/phase28i_rcp_full_floor_generated_20261027.zip') as archive:
        floor = ezdxf.read(io.StringIO(archive.read('dxf/floor-1.dxf').decode()))
    notes = [row.plain_text() for row in floor.modelspace() if row.dxftype() in {'TEXT', 'MTEXT'}
             and 'RCP_NOTE' in _xdata_values(row)]
    assert len(notes) == 3 and any('E-102' in value for value in notes)
    for sheet in [sheet for file in contract.files for sheet in file.sheets
                  if sheet.model_kind == 'lighting_rcp' and sheet.floor_number == 1]:
        width = usable_cad_viewport_size_mm(sheet.viewport_policy)[0] - 4.
        document = CompositeAssembler().doc
        # Independent saved-style bbox with automatic native MTEXT wrapping.
        heights = []
        for value in notes:
            text = document.modelspace().add_mtext(value, dxfattribs={'char_height': 2.5, 'width': width})
            bounds = bbox.extents([text], fast=False)
            heights.append(bounds.size.y)
        required = 3. + sum(heights) + 1.5 * (len(notes)-1)
        assert sheet.viewport_policy.top_annotation_band_height_mm >= required, (
            sheet.sheet_id, sheet.viewport_policy.top_annotation_band_height_mm, required)


def test_actual_overview_legend_reserves_canonical_descenders_without_clearance_waiver():
    from pathlib import Path
    source = actual_semantic_source()
    contract = build_cad_package_contract(build_drawing_set_model(source), orientation='north')
    sheet = next(sheet for file in contract.files for sheet in file.sheets if sheet.sheet_id == 'E-101')
    root = Path(__file__).resolve().parents[4]
    with zipfile.ZipFile(root / 'src/backend/tests/fixtures/phase28i_rcp_full_floor_generated_20261027.zip') as archive:
        doc = ezdxf.read(io.StringIO(archive.read('E-ELECTRICAL.dxf').decode()))
    layout = doc.layout('E-101')
    viewport = next(row for row in layout.query('VIEWPORT') if row.dxf.id > 1 and row.dxf.status > 0)
    before = set(entity.dxf.handle for entity in layout)
    _draw_rcp_overview_legend(layout, sheet, viewport)
    texts = [entity for entity in layout.query('TEXT') if entity.dxf.handle not in before]
    assert len(texts) == 2 + len(sheet.rcp_detail_sheet_ids)
    bottom = viewport.dxf.center.y-viewport.dxf.height/2-sheet.viewport_policy.bottom_annotation_band_height_mm
    for entity in texts:
        bounds = bbox.extents([entity], fast=False)
        assert bounds.extmin.y >= bottom + 1.
        assert bounds.extmax.y <= bottom + sheet.viewport_policy.bottom_legend_reserved_height_mm - 1.


def test_actual_power_legend_reserves_canonical_descenders_without_clearance_waiver():
    from pathlib import Path
    source = actual_semantic_source()
    contract = build_cad_package_contract(build_drawing_set_model(source), orientation='north')
    sheet = next(sheet for file in contract.files for sheet in file.sheets if sheet.sheet_id == 'E-201')
    root = Path(__file__).resolve().parents[4]
    with zipfile.ZipFile(root / 'src/backend/tests/fixtures/phase28i_rcp_full_floor_generated_20261027.zip') as archive:
        doc = ezdxf.read(io.StringIO(archive.read('E-ELECTRICAL.dxf').decode()))
    layout = doc.layout('E-201')
    legends = [(_xdata_value(row, 'semantic_type'), row.dxf.text) for row in layout.query('TEXT')
               if 'POWER_OVERVIEW_LEGEND' in _xdata_values(row)]
    assert legends
    before = set(entity.dxf.handle for entity in layout)
    _draw_power_overview_legend(layout, sheet, legends)
    viewport = next(row for row in layout.query('VIEWPORT') if row.dxf.id > 1 and row.dxf.status > 0)
    bottom = viewport.dxf.center.y-viewport.dxf.height/2-sheet.viewport_policy.bottom_annotation_band_height_mm
    texts = [entity for entity in layout.query('TEXT') if entity.dxf.handle not in before]
    assert len(texts) == len(legends) + len(sheet.power_detail_sheet_ids)
    for entity in texts:
        bounds = bbox.extents([entity], fast=False)
        assert bounds.extmin.y >= bottom + 1.
        assert bounds.extmax.y <= bottom + sheet.viewport_policy.bottom_legend_reserved_height_mm - 1.


@pytest.mark.asyncio
async def test_actual_engine_export_delivers_readback_verified_font_without_source_mutation(tmp_path):
    source = actual_semantic_source()
    before = json.dumps(asdict(source), sort_keys=True, default=str)
    source_model_hash = build_drawing_set_model(source).model_hash
    result = await DXFGenerator().generate(source)
    (tmp_path / 'actual-canonical-source-package.zip').write_bytes(result.content)
    proof = verify_cad_font_package(result.content)
    assert proof['font_sha256'] == FONT_SHA256
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
        assert {row['file_name'] for row in proof['files']} == {
            name for name in members if name.endswith('.dxf')}
        manifest = json.loads(archive.read('manifest.json'))
        identity = manifest['cad_package_contract']['font_profile']
        assert identity['proof'] == PROFILE_MEMBER
        assert identity['sha256'] == sha256(archive.read(PROFILE_MEMBER)).hexdigest()
        assert manifest['drawing_set']['model_hash'] == source_model_hash
    truth = verify_cad_package_truth(result.content)
    sanitary = next(row for row in manifest['cad_package_contract']['discipline_files']
                    if row['discipline'] == 'sanitary')
    details = [row for row in sanitary['sheets'] if row['model_kind'] == 'wet_room_detail']
    assert details
    for sheet in details:
        check, = [row for row in truth['checks']
                  if row['check'] == f"{sanitary['file_name']}:{sheet['sheet_id']}:detail_wcs_coordinate_parity"]
        assert check['evidence']['final_crop_mm'] == pytest.approx(sheet['viewport_crop']['bounds_mm']), (
            'TOP_LEVEL_GATE_IGNORES_ACTUAL_WET_FRAME', sheet['sheet_id'], check)
        assert check['evidence']['final_crop_valid'] is True
        assert check['evidence']['expected_wall_edges'] == check['evidence']['plotted_wall_edges']
    assert truth['verdict'] == 'PASS', truth['errors']
    assert any(row['check'] == 'canonical_cad_font_readback' and row['pass'] for row in truth['checks'])
    assert before == json.dumps(asdict(source), sort_keys=True, default=str)
    empty = tmp_path / 'empty-host-fonts'
    empty.mkdir()
    code = '''
import contextlib,json,sys
with contextlib.redirect_stdout(sys.stderr):
    from ezdxf.fonts import fonts
    fonts.font_manager.clear()
    fonts.font_manager.build([sys.argv[2]],support_dirs=False)
    from pathlib import Path
    from app.services.generators.cad_truth_gate import verify_cad_package_truth
    report=verify_cad_package_truth(Path(sys.argv[1]).read_bytes())
print(json.dumps({'verdict':report['verdict'],'errors':report['errors'],'package_sha256':report['package_sha256']}))
raise SystemExit(0 if report['verdict']=='PASS' else 1)
'''
    completed = subprocess.run([sys.executable, '-X', 'utf8', '-c', code,
                               str(tmp_path / 'actual-canonical-source-package.zip'), str(empty)],
                               env={**os.environ, 'PYTHONPATH': os.pathsep.join(sys.path)},
                               capture_output=True, text=True, encoding='utf-8', check=False)
    (tmp_path / 'fresh-reader.log').write_text(completed.stdout+completed.stderr, encoding='utf-8')
    assert completed.returncode == 0, completed.stdout+completed.stderr
    fresh = json.loads(completed.stdout)
    assert fresh == {'verdict': 'PASS', 'errors': [], 'package_sha256': sha256(result.content).hexdigest()}
    for mutation in ('missing_font', 'missing_profile', 'manifest_hash'):
        mutated = dict(members)
        changed_manifest = deepcopy(manifest)
        if mutation == 'missing_font':
            del mutated['fonts/Sarabun-Regular.ttf']
        elif mutation == 'missing_profile':
            del mutated[PROFILE_MEMBER]
        else:
            changed_manifest['cad_package_contract']['font_profile']['sha256'] = '0'*64
        mutated['manifest.json'] = json.dumps(changed_manifest).encode()
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, body in mutated.items():
                archive.writestr(name, body)
        rejected = verify_cad_package_truth(stream.getvalue())
        assert rejected['verdict'] == 'FAIL', mutation
        checks = [row for row in rejected['checks'] if row['check'] == 'canonical_cad_font_readback']
        assert len(checks) == 1 and not checks[0]['pass'], (mutation, checks)

    for mutation in ('missing_wall', 'invalid_final_frame'):
        document = ezdxf.read(io.StringIO(members[sanitary['file_name']].decode('utf-8')))
        sheet = details[0]
        frame = sheet['viewport_crop']['bounds_mm']
        if mutation == 'missing_wall':
            candidates = []
            for entity in document.modelspace():
                if (_xdata_value(entity, 'cad_sheet_id') != sheet['sheet_id']
                        or _xdata_value(entity, 'source_layer') != 'A-WALL'):
                    continue
                bounds = bbox.extents([entity], fast=False)
                if (bounds.has_data and frame[0] <= bounds.extmin.x <= bounds.extmax.x <= frame[2]
                        and frame[1] <= bounds.extmin.y <= bounds.extmax.y <= frame[3]):
                    candidates.append(entity)
            assert candidates, 'ACTUAL_WET_FRAME_HAS_NO_SOURCE_WALL_CONTROL'
            document.modelspace().delete_entity(candidates[0])
            expected_check = 'detail_wcs_coordinate_parity'
        else:
            viewport, = [row for row in document.layout(sheet['sheet_id']).query('VIEWPORT')
                         if row.dxf.id > 1 and row.dxf.status > 0]
            tags = list(viewport.get_xdata('SCAFFOLD'))
            assert sum(tag.code == 1000 and str(tag.value).startswith('viewport_crop_bounds_mm=')
                       for tag in tags) == 1
            viewport.set_xdata('SCAFFOLD', [(tag.code, 'viewport_crop_bounds_mm=nan,0,1,1'
                if tag.code == 1000 and str(tag.value).startswith('viewport_crop_bounds_mm=')
                else tag.value) for tag in tags])
            expected_check = 'source_proven_detail_crop'
        output = io.StringIO()
        document.write(output)
        payload = output.getvalue().encode('utf-8')
        changed_manifest = deepcopy(manifest)
        row, = [row for row in changed_manifest['cad_package_contract']['discipline_files']
                if row['file_name'] == sanitary['file_name']]
        row['sha256'] = sha256(payload).hexdigest()
        altered = {**members, sanitary['file_name']: payload,
                   'manifest.json': json.dumps(changed_manifest).encode('utf-8')}
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, body in altered.items():
                archive.writestr(name, body)
        rejected = verify_cad_package_truth(stream.getvalue())
        check, = [row for row in rejected['checks']
                  if row['check'] == f"{sanitary['file_name']}:{sheet['sheet_id']}:{expected_check}"]
        assert rejected['verdict'] == 'FAIL' and check['pass'] is False, (mutation, check)
    assert before == json.dumps(asdict(source), sort_keys=True, default=str)
