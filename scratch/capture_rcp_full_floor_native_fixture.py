"""Preserve actual full-floor source/PDF bytes and their native provenance."""
from hashlib import sha256
import json
from pathlib import Path
import zipfile

root = Path('scratch/acceptance-runs/rcp-full-floor-native-20261027')
source = Path('src/backend/tests/fixtures/phase28i_rcp_full_floor_generated_20261027.zip').read_bytes()
receipt_bytes = (root / 'local-native-probe.json').read_bytes()
receipt = json.loads(receipt_bytes.decode('utf-8-sig'))
assert receipt['source_zip_sha256'] == sha256(source).hexdigest()
operation = next(row for row in receipt['native_operations'] if row['dxf_file'] == 'E-ELECTRICAL.dxf')
pdf = (root / operation['plot']['pdf_file']).read_bytes()
assert sha256(pdf).hexdigest() == operation['plot']['pdf_sha256']
members = {'actual-source-package.zip': source, 'actual-electrical-native.pdf': pdf,
           'actual-native-receipt.json': receipt_bytes}
provenance = {'scope': 'ACTUAL_LOCAL_REGRESSION_NATIVE_NOT_API_OR_CLOUD',
              'sha256': {name: sha256(body).hexdigest() for name, body in members.items()}}
members['provenance.json'] = json.dumps(provenance, indent=2).encode()
target = Path('src/backend/tests/fixtures/phase28i_rcp_full_floor_native_20261027.zip')
assert not target.exists()
with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
    for name, body in members.items():
        archive.writestr(name, body)
print(json.dumps({'path': str(target), 'sha256': sha256(target.read_bytes()).hexdigest(), 'bytes': target.stat().st_size}))
