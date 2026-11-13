"""Real captured CAD and normal outputs must not depend on the replay clock."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import ezdxf
from ezdxf.lldxf.tagger import ascii_tags_loader
import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator


FIXTURES = Path(__file__).parents[1] / "fixtures"
SOURCE = FIXTURES / "phase28i_actual_complete_power_source_20261029.json"
SAVED = FIXTURES / "phase28i_elevation_dimension_native_source_20261105.zip"
SOURCE_SHA = "cc5026434bdf196713df1465374cbf3d735aa74de151d3fffa4dd0bc21ab2a2d"
SAVED_SHA = "4cb839e2b024346c2d5ed3e3a5025bd85e76ce0f4b8168d3d155d59468d0b4dc"
MEMBERS = ("A-ARCH.dxf", "E-ELECTRICAL.dxf", "P-SANITARY.dxf",
           "S-STRUCTURAL-PRELIM.dxf", "dxf/floor-1.dxf", "dxf/floor-2.dxf")


def actual_input():
    raw, saved = SOURCE.read_bytes(), SAVED.read_bytes()
    assert sha256(raw).hexdigest() == SOURCE_SHA
    assert sha256(saved).hexdigest() == SAVED_SHA
    source = json.loads(raw)
    provenance = json.loads(SOURCE.with_suffix(".provenance.json").read_bytes())
    assert provenance["source_sha256"] == SOURCE_SHA
    with ZipFile(io.BytesIO(saved)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    for key in ("project_id", "spec_id", "design_run_id"):
        assert source[key] == manifest[key]
    assert source["export_id"] is None
    assert provenance["original_export_id"] == manifest["export_id"]
    source["export_id"] = manifest["export_id"]
    return GeneratorInput.from_dict(source)


def captured(member):
    assert sha256(SAVED.read_bytes()).hexdigest() == SAVED_SHA
    with ZipFile(SAVED) as archive:
        return archive.read(member)


def serialized(body, source=None):
    assembler = CompositeAssembler()
    assembler.doc = ezdxf.read(io.StringIO(body.decode("utf-8")))
    return (assembler.write_buffer() if source is None
            else assembler.write_buffer(input_data=source))


def raw_headers(body):
    headers, in_header, name = {}, False, None
    for tag in ascii_tags_loader(io.StringIO(body.decode("utf-8"))):
        if tag.code == 2 and tag.value == "HEADER":
            in_header = True
        elif in_header and tag.code == 0 and tag.value == "ENDSEC":
            break
        elif in_header and tag.code == 9:
            name = tag.value
            assert name not in headers
            headers[name] = []
        elif in_header and name is not None:
            headers[name].append((tag.code, tag.value))
    assert "$ACADVER" in headers
    return headers


@pytest.mark.parametrize("member", MEMBERS)
def test_actual_saved_member_serializes_identically_without_global_test_mode(member):
    body = captured(member)
    assert ezdxf.options.write_fixed_meta_data_for_testing is False
    left, right = serialized(body), serialized(body)
    assert left == right, f"CAD_REPEAT_METADATA: full serialized bytes differ: {member}"
    assert ezdxf.options.write_fixed_meta_data_for_testing is False
    assert sha256(SAVED.read_bytes()).hexdigest() == SAVED_SHA


def test_actual_interleaved_serializers_do_not_share_metadata_or_geometry():
    source_a, source_b = captured(MEMBERS[0]), captured(MEMBERS[1])
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b, a_again, b_again = list(pool.map(serialized, (source_a, source_b, source_a, source_b)))
    assert a == a_again and b == b_again, "CAD_REPEAT_INTERLEAVED: output depends on another drawing"
    assert a != b
    assert raw_headers(a)["$FINGERPRINTGUID"] != raw_headers(b)["$FINGERPRINTGUID"]
    assert ezdxf.options.write_fixed_meta_data_for_testing is False


@pytest.mark.parametrize("bad_timestamp", (None, "", "not-a-date", "2026-10-29T14:22:42", True))
def test_claimed_snapshot_timestamp_must_be_valid_and_timezone_aware(bad_timestamp):
    source = actual_input()
    source.house_manifest["generated_at"] = bad_timestamp
    before = deepcopy(source)
    with pytest.raises(ValueError, match="CAD_SERIALIZATION_SOURCE.*generated_at"):
        serialized(captured(MEMBERS[0]), source)
    assert source == before


@pytest.mark.parametrize("field", ("project_id", "spec_id", "design_run_id"))
def test_snapshot_time_cannot_be_borrowed_from_foreign_lineage(field):
    source = actual_input()
    source.house_manifest[field] = source.house_manifest["ledger_hash"]
    with pytest.raises(ValueError, match=f"CAD_SERIALIZATION_SOURCE.*{field}"):
        serialized(captured(MEMBERS[0]), source)


async def test_actual_whole_normal_generator_repeats_all_six_members_and_source_date(tmp_path):
    source = actual_input()
    before = asdict(source)
    original = SAVED.read_bytes()
    left = await DXFGenerator().generate(source)
    (tmp_path / "normal-left.zip").write_bytes(left.content)
    right = await DXFGenerator().generate(source)
    (tmp_path / "normal-right.zip").write_bytes(right.content)
    assert asdict(source) == before
    differences = []
    with ZipFile(io.BytesIO(original)) as old, ZipFile(io.BytesIO(left.content)) as a, ZipFile(io.BytesIO(right.content)) as b:
        assert sorted(n for n in a.namelist() if n.endswith(".dxf")) == sorted(MEMBERS)
        assert sorted(n for n in b.namelist() if n.endswith(".dxf")) == sorted(MEMBERS)
        for member in MEMBERS:
            if a.read(member) != b.read(member):
                differences.append(member)
        for name in ("proofs/calculation_truth_audit.json", "proofs/standards_report.json",
                     "proofs/drawing_set_model.json", "proofs/drawing_set_source_map.json"):
            assert a.read(name) == b.read(name) == old.read(name), name
        title_dates = {
            entity.dxf.text
            for member in MEMBERS
            for entity in ezdxf.read(io.StringIO(a.read(member).decode())).entitydb.values()
            if entity.is_alive and entity.dxftype() == "ATTRIB" and entity.dxf.tag == "DATE"
        }
    assert title_dates == {"2026-10-29"}, f"CAD_SOURCE_DATE: {title_dates} != frozen snapshot date"
    assert differences == [], f"CAD_REPEAT_METADATA: unequal complete CAD member bytes: {differences}"
    for output in (left.content, right.content):
        truth = verify_cad_package_truth(output)
        assert truth["verdict"] == "PASS", truth["errors"]
    assert sha256(SOURCE.read_bytes()).hexdigest() == SOURCE_SHA
    assert sha256(SAVED.read_bytes()).hexdigest() == SAVED_SHA
