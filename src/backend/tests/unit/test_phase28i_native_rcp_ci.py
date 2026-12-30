"""CI-path replay of byte-exact native output; not a claimed live/cloud run."""

import hashlib
import ast
from copy import deepcopy
import io
import json
import os
import runpy
import shlex
from pathlib import Path
import subprocess
import sys
import zipfile

import ezdxf
import pytest
import yaml


ROOT = Path(__file__).resolve().parents[4]


def test_ci_runs_real_font_session_lifecycle_before_native_gate():
    workflow = yaml.safe_load((ROOT / '.github/workflows/ci-cd.yml').read_text(encoding='utf-8'))
    job = workflow['jobs']['post-deploy-native-autocad']
    steps = job['steps']
    lifecycle = [i for i, step in enumerate(steps)
                 if 'scratch/test_phase28i_native_font_session.ps1' in step.get('run', '')]
    native = [i for i, step in enumerate(steps)
              if 'scratch/run_native_autocad_gate.ps1' in step.get('run', '')]
    assert len(lifecycle) == len(native) == 1, 'NATIVE_FONT_CI_REAL_LIFECYCLE_MISSING_OR_DUPLICATED'
    assert lifecycle[0] < native[0]
    step = steps[lifecycle[0]]
    assert step['shell'] == 'pwsh'
    assert '-OutputDir "scratch/native-font-session-ci"' in step['run']
    assert not step.get('continue-on-error') and 'if' not in step
    assert not job.get('continue-on-error')


def _extract_actual_native(path, root, expected_sha):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected_sha
    with zipfile.ZipFile(path) as archive:
        provenance = json.loads(archive.read('provenance.json'))
        assert provenance['scope'] == 'LOCAL_ONLY_BYTE_EXACT_NATIVE_TRANSPORT_REPLAY_NOT_CLOUD_OR_CI'
        assert len(archive.namelist()) == len(set(archive.namelist()))
        for name, record in provenance['members'].items():
            body = archive.read(name)
            assert len(body) == record['bytes'] and hashlib.sha256(body).hexdigest() == record['sha256']
            destination = (root / name).resolve()
            assert destination.is_relative_to(root)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(body)
    with zipfile.ZipFile(root / 'package.zip') as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle['manifest.json'])
    assert all(manifest[key] == value and value for key, value in provenance['lineage'].items())
    return root, bundle, manifest


@pytest.fixture(scope='module')
def actual_native(tmp_path_factory):
    return _extract_actual_native(
        Path(__file__).parents[1] / 'fixtures/phase28i_native_rcp_ci_20261021.zip',
        tmp_path_factory.mktemp('actual-rcp-native-ci'),
        'a95249a0142118ac7873aa98278ab3904f18a83c5abba66854c1ba5b5ad0e979')


@pytest.fixture(scope='module')
def actual_regular(tmp_path_factory):
    path = Path(__file__).parents[1] / 'fixtures/phase28i_native_rcp_regular_20261021.zip'
    with zipfile.ZipFile(path) as archive:
        assert json.loads(archive.read('provenance.json'))['capture_mode'] == 'RCP_READER_ONLY'
    return _extract_actual_native(path, tmp_path_factory.mktemp('actual-rcp-native-regular'),
        '27614733bc0303ba0bd1f9b1c0e444e38fd2b9029a0df34221bc327fca8e2e4a')


@pytest.fixture(scope='module')
def actual_regular_report(actual_regular):
    from app.services.generators.cad_native_rcp_proof import build_native_rcp_report

    root, bundle, manifest = actual_regular
    contract = next(item for item in manifest['cad_package_contract']['discipline_files']
                    if item['file_name'] == 'E-ELECTRICAL.dxf')
    report = build_native_rcp_report(bundle[contract['file_name']],
        (root / 'native/e-electrical-layouts.pdf').read_bytes(), contract['sheets'])
    assert report['verdict'] == 'PASS' and report['errors'] == []
    assert report['applicable_sheet_count'] == 9 and len(report['records']) == 26
    assert all(row['match']['passed'] for row in report['records'])
    assert all(row['native_fonts'] == ['ArialMT'] and not row['glyph_overlap_pairs'] for row in report['font_records'])
    assert sum(row['measured_name_reference_pairs'] for row in report['font_records']) == 21
    assert sum(row['measured_compact_references'] for row in report['font_records']) == 21
    assert len(report['sensitivity_controls']) == 3 and all(row['rejected'] for row in report['sensitivity_controls'])
    return report


@pytest.mark.parametrize('mutation', ['valid', 'missing_arc', 'forged_font', 'looser_tolerance',
                                    'missing_name', 'duplicate_sheet', 'missing_sensitivity'])
def test_actual_regular_native_receipt_must_match_independent_replay(
    actual_regular, actual_regular_report, capsys, mutation,
):
    root, _bundle, _manifest = actual_regular
    native = json.loads((root / 'native/native-autocad-verdict.json').read_text())['packages'][0]
    proof = {'dxf_file': 'E-ELECTRICAL.dxf', **deepcopy(actual_regular_report)}
    if mutation == 'missing_arc':
        proof['records'].pop()
    elif mutation == 'forged_font':
        proof['font_records'][0]['native_fonts'] = ['Arial-BoldMT']
    elif mutation == 'looser_tolerance':
        proof['tolerance_paper_mm'] = .5
    elif mutation == 'missing_name':
        proof['font_records'][1]['measured_name_reference_pairs'] = 0
    elif mutation == 'duplicate_sheet':
        proof['font_records'].append(deepcopy(proof['font_records'][0]))
    elif mutation == 'missing_sensitivity':
        proof['sensitivity_controls'].clear()
    rendered = {'native_rcp_reports': [proof]}
    gate = runpy.run_path(str(ROOT / 'scratch/governance/assert_live_acceptance_evidence.py'))
    if mutation == 'valid':
        gate['validate_native_rcp'](native, rendered, root, root / 'native')
    else:
        with pytest.raises(SystemExit) as stopped:
            gate['validate_native_rcp'](native, rendered, root, root / 'native')
        assert stopped.value.code == 1
        assert 'native/RCP receipt differs from actual PDF' in capsys.readouterr().err


def test_actual_native_wrong_face_blocks_shared_builder(actual_native, tmp_path):
    root, _bundle, _manifest = actual_native
    output = tmp_path / 'replayed-rendered-verdict.json'
    env = {**os.environ, 'PYTHONPATH': str(ROOT / 'src/backend') + os.pathsep + str(ROOT / 'src') + os.pathsep + str(ROOT)}
    completed = subprocess.run([
        sys.executable, str(ROOT / 'scratch/build_cad_rendered_drafting_evidence.py'),
        '--package-zip', str(root / 'package.zip'), '--native-dir', str(root / 'native'),
        '--output', str(output),
    ], cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', check=False)
    assert output.is_file(), completed.stdout + completed.stderr
    result = json.loads(output.read_text(encoding='utf-8'))
    assert result['evaluated_sheet_count'] == result['expected_sheet_count'] == 39
    assert completed.returncode == 1 and result['verdict'] == 'FAIL', (
        'NATIVE_RCP_CI_WRONG_FACE_WAS_ADMITTED', completed.returncode, result['verdict'], result['errors'])
    assert any('NATIVE_RCP_FACE_DISAGREES_WITH_LAYOUT' in error for error in result['errors'])
    reports = result['lineage']['packages'][0]['native_rcp_reports']
    assert len(reports) == 1 and reports[0]['dxf_file'] == 'E-ELECTRICAL.dxf'
    assert len(reports[0]['font_records']) == 9
    assert len(reports[0]['records']) == 26
    assert all(row['match']['passed'] for row in reports[0]['records'])
    assert all(row['native_fonts'] == ['Arial-ItalicMT'] for row in reports[0]['font_records'])


def test_aggregator_must_execute_native_rcp_replay():
    path = ROOT / 'scratch/governance/assert_live_acceptance_evidence.py'
    gate = runpy.run_path(str(path))
    assert callable(gate.get('validate_native_rcp')), 'NATIVE_RCP_CI_NO_ANTI_FORGERY_REPLAY'
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'main')
    assert any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
               and node.func.id == 'validate_native_rcp' for node in ast.walk(main)), 'NATIVE_RCP_CI_REPLAY_NOT_CALLED'


@pytest.mark.parametrize('mutation', ['missing_receipt', 'forged_pass', 'duplicate', 'stale_pdf',
                                    'wrong_zip', 'unsafe_pdf', 'source_hash', 'missing_discipline'])
def test_actual_native_aggregator_rejects_missing_forged_or_bad_proof(actual_native, capsys, mutation):
    root, bundle, manifest = actual_native
    gate = runpy.run_path(str(ROOT / 'scratch/governance/assert_live_acceptance_evidence.py'))
    assert callable(gate.get('validate_native_rcp')), 'NATIVE_RCP_CI_NO_ANTI_FORGERY_REPLAY'
    from app.services.generators.cad_native_rcp_proof import build_native_rcp_report

    original = json.loads((root / 'native/native-autocad-verdict.json').read_text())['packages'][0]
    native = deepcopy(original)
    row = next(item for item in native['disciplines'] if item['dxf_file'] == 'E-ELECTRICAL.dxf')
    contract = next(item for item in manifest['cad_package_contract']['discipline_files']
                    if item['file_name'] == row['dxf_file'])
    pdf = (root / 'native' / row['native_plot_pdf']).read_bytes()
    report = {'dxf_file': row['dxf_file'], **build_native_rcp_report(bundle[row['dxf_file']], pdf, contract['sheets'])}
    assert report['verdict'] == 'FAIL' and len(report['font_records']) == 9
    rendered = {'native_rcp_reports': [report]}
    if mutation == 'missing_receipt':
        rendered.clear()
    elif mutation == 'forged_pass':
        report['verdict'], report['errors'] = 'PASS', []
    elif mutation == 'duplicate':
        rendered['native_rcp_reports'].append(deepcopy(report))
    elif mutation == 'stale_pdf':
        row['native_plot_pdf_sha256'] = 'a'*64
    elif mutation == 'wrong_zip':
        native['source_zip']['sha256'] = 'b'*64
    elif mutation == 'unsafe_pdf':
        row['native_plot_pdf'] = '../e-electrical-layouts.pdf'
    elif mutation == 'source_hash':
        row['source_dxf_sha256'] = 'c'*64
    elif mutation == 'missing_discipline':
        native['disciplines'].remove(row)
        rendered['native_rcp_reports'].clear()
    with pytest.raises(SystemExit) as stopped:
        gate['validate_native_rcp'](native, rendered, root, root / 'native')
    assert stopped.value.code == 1
    expected = {
        'missing_receipt': 'native/RCP report inventory', 'forged_pass': 'Native RCP actual glyphs/curves FAIL',
        'duplicate': 'native/RCP report inventory', 'stale_pdf': 'Native RCP source/PDF hash or size differs',
        'wrong_zip': 'Native RCP source ZIP binding mismatch', 'unsafe_pdf': 'Native RCP PDF path is invalid',
        'source_hash': 'Native RCP source/PDF hash or size differs', 'missing_discipline': 'native/RCP discipline inventory',
    }[mutation]
    assert expected in capsys.readouterr().err


def test_native_ci_both_reader_environments_install_actual_arc_dependencies():
    workflow = yaml.safe_load((ROOT / '.github/workflows/ci-cd.yml').read_text(encoding='utf-8'))
    wanted = {'Install rendered CAD drafting oracle', 'Install final native numeric-cell reader'}
    steps = [step for job in workflow['jobs'].values() for step in job.get('steps', []) if step.get('name') in wanted]
    assert len(steps) == len(wanted) == 2
    for step in steps:
        command = shlex.split(step['run'])
        pins = set(command)
        if '-r' in command:
            requirement = command[command.index('-r') + 1]
            path = (ROOT / requirement).resolve()
            assert path.is_relative_to(ROOT)
            pins.update(line.split('#', 1)[0].strip() for line in path.read_text(encoding='utf-8').splitlines())
        assert {'shapely==2.1.2', 'networkx==3.6.1'} <= pins, step['name']


@pytest.fixture(scope='module')
def native_rcp_report(actual_native):
    from app.services.generators.cad_native_rcp_proof import build_native_rcp_report

    root, bundle, manifest = actual_native
    contract = next(item for item in manifest['cad_package_contract']['discipline_files']
                    if item['file_name'] == 'E-ELECTRICAL.dxf')
    pdf = (root / 'native/e-electrical-layouts.pdf').read_bytes()
    report = build_native_rcp_report(bundle['E-ELECTRICAL.dxf'], pdf, contract['sheets'])
    return report, bundle['E-ELECTRICAL.dxf'], pdf, contract['sheets']


def test_actual_native_reader_keeps_good_arcs_and_rejects_bad_font(native_rcp_report):
    report = native_rcp_report[0]
    assert report['verdict'] == 'FAIL' and report['tolerance_paper_mm'] == .05
    assert report['applicable_sheet_count'] == 9
    assert len(report['records']) == 26 and all(row['match']['passed'] for row in report['records'])
    assert len(report['errors']) == 9
    assert {row['code'] for row in report['errors']} == {'NATIVE_RCP_FACE_DISAGREES_WITH_LAYOUT'}
    assert all(not row['glyph_overlap_pairs'] for row in report['font_records'])
    assert sum(row['measured_name_reference_pairs'] for row in report['font_records']) == 21
    assert sum(row['measured_compact_references'] for row in report['font_records']) == 21
    assert {row['corruption'] for row in report['sensitivity_controls']} == {'missing_dash', 'duplicate_dash', 'displaced_dash'}
    assert all(row['rejected'] for row in report['sensitivity_controls'])
    assert json.loads(json.dumps(report)) == report, 'NATIVE_RCP_RECEIPT_MUST_REPLAY_AFTER_JSON_TRANSPORT'


@pytest.mark.parametrize('mutation', ['curvature', 'pattern'])
def test_actual_native_arc_corruption_is_not_hidden_by_font_failure(native_rcp_report, mutation):
    from app.services.generators.cad_native_rcp_proof import build_native_rcp_report

    _baseline, dxf, pdf, sheets = native_rcp_report
    doc = ezdxf.read(io.StringIO(dxf.decode('utf-8-sig')))
    control = next(entity for entity in doc.modelspace() if entity.has_xdata('SCAFFOLD')
                   and any(tag.value == 'RCP_CONTROL' for tag in entity.get_xdata('SCAFFOLD')))
    if mutation == 'curvature':
        points = list(control.get_points('xyb'))
        assert points[0][2] != 0
        points[0] = (points[0][0], points[0][1], points[0][2]*1.5)
        control.set_points(points, format='xyb')
    else:
        control.dxf.ltscale = float(control.dxf.ltscale)*1.5
    stream = io.StringIO()
    doc.write(stream)
    changed = build_native_rcp_report(stream.getvalue().encode(), pdf, sheets)
    codes = {row.get('code') for row in changed['errors']}
    assert changed['verdict'] == 'FAIL'
    assert 'NATIVE_RCP_FACE_DISAGREES_WITH_LAYOUT' in codes
    assert codes.intersection({'NATIVE_ARC_SOURCE_DASH_UNMATCHED', 'NATIVE_ARC_SOURCE_PATTERN_INVENTORY'})
    assert any(not row['match']['passed'] for row in changed['records'])


@pytest.mark.parametrize('mutation', ['missing_sheet', 'reordered', 'duplicate_sheet'])
def test_native_rcp_full_page_inventory_cannot_be_narrowed(native_rcp_report, mutation):
    from app.services.generators.cad_native_rcp_proof import build_native_rcp_report

    _baseline, dxf, pdf, sheets = native_rcp_report
    changed = deepcopy(sheets)
    if mutation == 'missing_sheet':
        changed.pop()
    elif mutation == 'reordered':
        changed.reverse()
    else:
        changed[-1] = deepcopy(changed[0])
    with pytest.raises(ValueError, match='NATIVE_RCP_SOURCE_SHEET_INVENTORY'):
        build_native_rcp_report(dxf, pdf, changed)


def test_real_non_rcp_discipline_is_not_falsely_required_to_have_rcp_font(actual_native):
    from app.services.generators.cad_native_rcp_proof import build_native_rcp_report

    root, bundle, manifest = actual_native
    contract = next(item for item in manifest['cad_package_contract']['discipline_files'] if item['file_name'] == 'A-ARCH.dxf')
    report = build_native_rcp_report(bundle['A-ARCH.dxf'], (root / 'native/a-arch-layouts.pdf').read_bytes(), contract['sheets'])
    assert report == {'schema': 'scaffold.native_rcp_proof/1', 'tolerance_paper_mm': .05,
                      'sheet_count': 8, 'applicable_sheet_count': 0, 'records': [],
                      'sensitivity_controls': [], 'font_records': [], 'errors': [], 'verdict': 'PASS'}


def test_real_native_exact_replay_is_hash_seed_independent():
    diagnostic = runpy.run_path(str(ROOT / 'scratch/test_phase28i_native_rcp_replay_determinism.py'))
    diagnostic['test_actual_native_rcp_replay_is_hash_seed_independent']()
