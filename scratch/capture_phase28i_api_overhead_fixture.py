"""Retain actual API source/native sanitary bytes for clipped-dash RCA."""
from hashlib import sha256
import json
from pathlib import Path
import zipfile

root = Path('scratch/acceptance-runs/rcp-semantic-api-native-20261027')
source = Path('scratch/phase28i-semantic-rcp-api-final-20261027/test_real_semantic_api_rcp_exp0/package.zip').read_bytes()
receipt_bytes = (root / 'local-native-probe.json').read_bytes()
receipt = json.loads(receipt_bytes.decode('utf-8-sig'))
assert receipt['scope'] == 'LOCAL_ONLY_API_DB_DOWNLOAD'
assert receipt['source_zip_sha256'] == sha256(source).hexdigest()
operation = next(row for row in receipt['native_operations'] if row['dxf_file'] == 'P-SANITARY.dxf')
pdf = (root / operation['plot']['pdf_file']).read_bytes()
assert sha256(pdf).hexdigest() == operation['plot']['pdf_sha256']
members = {'actual-source-package.zip': source, 'actual-sanitary-native.pdf': pdf,
           'actual-native-receipt.json': receipt_bytes}
provenance = {'scope': 'ACTUAL_LOCAL_API_DB_DOWNLOAD_NATIVE_NOT_CLOUD',
              'sha256': {name: sha256(body).hexdigest() for name, body in members.items()}}
members['provenance.json'] = json.dumps(provenance, indent=2).encode()
target = Path('src/backend/tests/fixtures/phase28i_api_native_overhead_crop_20261027.zip')
assert not target.exists()
with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
    for name, body in members.items():
        archive.writestr(name, body)
print(json.dumps({'path': str(target), 'sha256': sha256(target.read_bytes()).hexdigest(), 'bytes': target.stat().st_size}))
