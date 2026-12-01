"""Actual frozen CAD replay under real host or isolated installed DejaVu fonts."""
import argparse
import contextlib
from hashlib import sha256
import io
import json
import math
import os
import platform
from pathlib import Path
import sys
import zipfile

parser = argparse.ArgumentParser()
parser.add_argument('--font-profile', choices=['host', 'dejavu'], default='host')
parser.add_argument('--package', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
assert not args.output.exists()
with contextlib.redirect_stdout(sys.stderr):
    import ezdxf
    from ezdxf.entities import get_font_name
    from ezdxf.fonts import fonts
    if args.font_profile == 'dejavu':
        import matplotlib
        folder = Path(matplotlib.get_data_path()) / 'fonts/ttf'
        assert (folder / 'DejaVuSans.ttf').is_file()
        fonts.font_manager.clear()
        fonts.font_manager.build([str(folder)], support_dirs=False)
    from app.services.generators.cad_rendered_drafting_gate import _entity_bounds, _xdata_mapping, _xdata_values
    from app.services.generators.cad_truth_gate import verify_cad_package_truth
    source = args.package.read_bytes()
    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        document = ezdxf.read(io.StringIO(archive.read('E-ELECTRICAL.dxf').decode()))
    report = verify_cad_package_truth(source)
    rows = []
    for layout in document.layouts:
        callouts = [e for e in layout if 'POWER_DEVICE_CALLOUT' in _xdata_values(e)]
        for leader in callouts:
            if leader.dxftype() != 'LWPOLYLINE':
                continue
            identity = _xdata_mapping(leader).get('device_id')
            labels = [e for e in callouts if e.dxftype() in {'TEXT', 'MTEXT'}
                      and _xdata_mapping(e).get('device_id') == identity]
            landing = tuple(list(leader.get_points('xy'))[-1])
            measured = []
            for label in labels:
                name = get_font_name(label)
                bounds = _entity_bounds(label)
                distance = None if bounds is None else math.dist(landing, (
                    min(max(landing[0], bounds[0]), bounds[2]), min(max(landing[1], bounds[1]), bounds[3])))
                measured.append({'text': label.plain_text(), 'font_requested': name,
                                 'font_resolved': fonts.get_font_face(name)._asdict(),
                                 'bounds': bounds, 'distance': distance,
                                 'insert': tuple(label.dxf.insert), 'alignment': label.dxf.get('halign', 0)})
            rows.append({'sheet': layout.name, 'device_id': identity, 'landing': landing, 'labels': measured})
payload = {'profile': args.font_profile, 'revision': os.environ.get('GITHUB_SHA'),
           'source_package_sha256': sha256(source).hexdigest(),
           'reader_script_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
           'python': platform.python_version(), 'ezdxf': ezdxf.__version__,
           'fallback_font': fonts.font_manager.fallback_font_name(),
           'truth': report['verdict'], 'errors': report['errors'], 'callouts': rows}
args.output.write_text(json.dumps(payload, indent=2), encoding='utf-8')
print(json.dumps({'truth': payload['truth'], 'errors': payload['errors'], 'output': str(args.output)}))
raise SystemExit(0 if payload['truth'] == 'PASS' else 1)
