"""Package byte-exact actual local native output for repeatable CI reader tests."""

import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--reader-only', action='store_true')
    parser.add_argument('--transport-output', type=Path)
    args = parser.parse_args()
    assert not args.output.exists(), 'Keep previous evidence immutable'
    root = args.root.resolve()
    if args.transport_output is not None:
        assert args.transport_output.resolve().parent == root and not args.transport_output.exists()
    receipt_bytes = (root / 'local-native-probe.json').read_bytes()
    receipt = json.loads(receipt_bytes.decode('utf-8-sig'))
    package = args.package.read_bytes()
    assert digest(package) == receipt['source_zip_sha256']
    members = {'package.zip': package, 'original-local-native-probe.json': receipt_bytes}
    disciplines = []
    with zipfile.ZipFile(args.package) as source:
        manifest = json.loads(source.read('manifest.json'))
        for key in ('project_id', 'spec_id', 'design_run_id', 'export_id'):
            assert receipt[key] == manifest[key]
        for operation in receipt['native_operations']:
            name, native, plot = operation['dxf_file'], operation['native'], operation['plot']
            contract = next(item for item in manifest['cad_package_contract']['discipline_files'] if item['file_name'] == name)
            has_rcp = any(sheet['model_kind'] == 'lighting_rcp' for sheet in contract['sheets'])
            assert digest(source.read(name)) == native['source_dxf_sha256']
            assert native['output_dwg_sha256'] == plot['plot_input_sha256']
            assets = [(native['output_dwg'], native['output_dwg_sha256']),
                      (plot['pdf_file'], plot['pdf_sha256'])]
            assets.extend((image['filename'], image['sha256']) for image in plot['rendered_layout_images'])
            for filename, sha in assets:
                path = (root / filename).resolve()
                assert path.is_relative_to(root)
                body = path.read_bytes()
                assert digest(body) == sha
                if not args.reader_only or has_rcp and filename in {native['output_dwg'], plot['pdf_file']}:
                    members['native/' + filename] = body
            assert all(native[key] == 0 for key in (
                'open_audit_errors_found', 'open_audit_errors_fixed',
                'reopen_audit_errors_found', 'reopen_audit_errors_fixed'))
            disciplines.append({
                'dxf_file': name, 'source_dxf_sha256': native['source_dxf_sha256'],
                'output_dwg': native['output_dwg'], 'output_dwg_sha256': native['output_dwg_sha256'],
                'output_dwg_byte_size': native['output_dwg_byte_size'],
                'native_plot_input': plot['plot_input'], 'native_plot_input_sha256': plot['plot_input_sha256'],
                'native_plot_input_byte_size': plot['plot_input_byte_size'],
                'native_plot_pdf': plot['pdf_file'], 'native_plot_pdf_sha256': plot['pdf_sha256'],
                'native_plot_pdf_byte_size': plot['pdf_byte_size'], 'native_plot_page_count': plot['page_count'],
                'contracted_layout_count': plot['expected_layout_count'],
                'rendered_layout_images': plot['rendered_layout_images'],
            })
    identity = {key: receipt[key] for key in ('project_id', 'spec_id', 'design_run_id', 'export_id')}
    transport = {
        'scope': 'LOCAL_ONLY_BYTE_EXACT_NATIVE_TRANSPORT_REPLAY_NOT_CLOUD_OR_CI',
        'verdict': 'PASS',  # Only the actual open/AUDIT/save/reopen/plot transport, not drafting.
        'commit_sha': None, 'github_run_id': None, 'gateway_url': None, **identity,
        'packages': [{'scenario': 'canonical', **identity,
                      'source_zip': {'filename': 'package.zip', 'sha256': digest(package)},
                      'disciplines': disciplines}],
    }
    members['native/native-autocad-verdict.json'] = json.dumps(transport, indent=2).encode()
    provenance = {
        'scope': transport['scope'], 'source_root': str(root), 'lineage': identity,
        'capture_mode': 'RCP_READER_ONLY' if args.reader_only else 'FULL_NATIVE_REPLAY',
        'members': {name: {'sha256': digest(body), 'bytes': len(body)} for name, body in members.items()},
    }
    members['provenance.json'] = json.dumps(provenance, indent=2).encode()
    with zipfile.ZipFile(args.output, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, body in members.items():
            archive.writestr(name, body)
    if args.transport_output is not None:
        args.transport_output.write_bytes(members['native/native-autocad-verdict.json'])
    print(json.dumps({'sha256': digest(args.output.read_bytes()), 'bytes': args.output.stat().st_size,
                      'members': len(members), 'scope': transport['scope']}))


if __name__ == '__main__':
    main()
