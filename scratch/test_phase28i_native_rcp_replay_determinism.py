"""Actual immutable native RCP evidence must replay identically across hash seeds."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def test_actual_native_rcp_replay_is_hash_seed_independent():
    fixture = ROOT / 'src/backend/tests/fixtures/phase28i_native_rcp_ci_20261021.zip'
    assert hashlib.sha256(fixture.read_bytes()).hexdigest() == 'a95249a0142118ac7873aa98278ab3904f18a83c5abba66854c1ba5b5ad0e979'
    code = '''
import contextlib,io,json,sys,zipfile
with contextlib.redirect_stdout(sys.stderr):
    from app.services.generators.cad_native_rcp_proof import build_native_rcp_report
    with zipfile.ZipFile(sys.argv[1]) as outer:
        pdf=outer.read('native/e-electrical-layouts.pdf')
        with zipfile.ZipFile(io.BytesIO(outer.read('package.zip'))) as package:
            manifest=json.loads(package.read('manifest.json'))
            dxf=package.read('E-ELECTRICAL.dxf')
    contract=next(row for row in manifest['cad_package_contract']['discipline_files'] if row['file_name']=='E-ELECTRICAL.dxf')
    report=build_native_rcp_report(dxf,pdf,contract['sheets'])
print(json.dumps(report,sort_keys=True))
'''
    outputs = []
    for seed in ('1', '2', '3', '4'):
        completed = subprocess.run([sys.executable, '-X', 'utf8', '-c', code, str(fixture)], cwd=ROOT,
            env={**os.environ, 'PYTHONHASHSEED': seed,
                 'PYTHONPATH': str(ROOT / 'src/backend') + os.pathsep + str(ROOT / 'src')},
            capture_output=True, text=True, encoding='utf-8', check=False)
        assert completed.returncode == 0, completed.stderr
        report = json.loads(completed.stdout)
        assert len(report['records']) == 26 and all(row['match']['passed'] for row in report['records'])
        assert len(report['errors']) == 9 and report['verdict'] == 'FAIL'
        outputs.append(report)
    for seed, report in zip(('2', '3', '4'), outputs[1:], strict=True):
        differences = [i for i, (a, b) in enumerate(zip(outputs[0]['records'], report['records'], strict=True)) if a != b]
        assert report == outputs[0], ('NATIVE_RCP_HASH_SEED_CHANGED_EXACT_RECEIPT', seed, differences)
