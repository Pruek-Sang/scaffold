"""Independent actual-output inter-line clearance, not producer box declarations."""
from collections import defaultdict
from hashlib import sha256
import io
from pathlib import Path
import zipfile

import ezdxf
import pytest
from app.services.generators.dxf_generator import DXFGenerator
from tests.unit.test_phase28i_rcp_stair_coverage import actual_semantic_source

from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.cad_rendered_drafting_gate import _entity_bounds, _xdata_mapping


def clearance_failures(body):
    verify_cad_font_package(body)
    failures, pairs = [], 0
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        for name in ('A-ARCH.dxf', 'E-ELECTRICAL.dxf'):
            doc = ezdxf.read(io.StringIO(archive.read(name).decode()))
            for layout in doc.layouts:
                blocks = defaultdict(list)
                for label in layout.query('TEXT'):
                    data = _xdata_mapping(label)
                    identity = data.get('room_id') or data.get('device_id')
                    if identity and data.get('callout_side'):
                        blocks[identity].append(label)
                for identity, labels in blocks.items():
                    if len(labels) != 2:
                        continue
                    bounds = [_entity_bounds(label) for label in labels]
                    assert all(bound is not None for bound in bounds)
                    a, b = bounds
                    gap = max(a[0]-b[2], b[0]-a[2], a[1]-b[3], b[1]-a[3])
                    pairs += 1
                    if gap < .5-1e-9:
                        failures.append((name, layout.name, identity, gap))
    assert pairs > 0
    return failures


def test_retained_actual_bad_pitch_still_exposes_clearance_defect():
    path = Path(__file__).parents[1] / 'fixtures/phase28i_rcp_full_floor_canonical_generated_20261028.zip'
    failures = clearance_failures(path.read_bytes())
    assert failures and any(abs(row[-1]-.29)<1e-9 for row in failures)


@pytest.mark.asyncio
async def test_new_actual_generation_keeps_half_mm_clearance(tmp_path):
    result = await DXFGenerator().generate(actual_semantic_source())
    (tmp_path/'actual-callout-pitch-package.zip').write_bytes(result.content)
    failures = clearance_failures(result.content)
    assert not failures, ('CAD_TWO_LINE_CLEARANCE_LT_0_5_MM', failures)
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        assert sha256(archive.read('SCAFFOLD.dws')).hexdigest() == (
            'e264e68b8a0c507890c7b5d92fcd8d4db5cd874e865362ce7125e7bf22ff8118'
        ), 'Actual generated package must carry the native registry/usage-verified DWS'
