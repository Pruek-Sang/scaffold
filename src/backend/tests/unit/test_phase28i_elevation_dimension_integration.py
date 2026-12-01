"""Real exported view ownership, cold font binding and final physical scale."""
from dataclasses import asdict
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import UUID
from zipfile import ZipFile, ZIP_DEFLATED

import ezdxf
from ezdxf import bbox
import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.cad_quality import _dimension_graphics_errors, verify_dxf_zip_quality
from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator
from app.services.generators.dxf_section_elevation_views import draw_elevation_views


ROOT = Path(__file__).parents[4]
FIXTURES = Path(__file__).parents[1] / "fixtures"
PACKAGE = FIXTURES / "phase28i_elevation_dimensions_actual_20261105.zip"


def actual_package():
    raw = PACKAGE.read_bytes()
    assert sha256(raw).hexdigest() == "bf16a82850a3af53af309eed61644baa3b86f6f27c42dc7b651155b5b1f151a7"
    with ZipFile(io.BytesIO(raw)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    return raw, bundle, json.loads(bundle["manifest.json"])


def tags(entity):
    return {str(t.value).split("=", 1)[0]: str(t.value).split("=", 1)[1]
            for t in entity.get_xdata("SCAFFOLD") if t.code == 1000 and "=" in str(t.value)} if entity.has_xdata("SCAFFOLD") else {}


@pytest.fixture(scope="module")
def cold_quality(tmp_path_factory):
    actual_package()
    empty = tmp_path_factory.mktemp("empty-quality-fonts")
    code = '''
import contextlib,hashlib,io,json,sys
with contextlib.redirect_stdout(sys.stderr):
    from pathlib import Path
    from ezdxf.fonts import fonts
    fonts.font_manager.clear()
    fonts.font_manager.build([sys.argv[2]],support_dirs=False)
    from app.services.generators.cad_quality import verify_dxf_zip_quality
    result=verify_dxf_zip_quality(Path(sys.argv[1]).read_bytes())
    bound=fonts.font_manager.has_font('Sarabun-Regular.ttf')
    digest=None
    if bound:
        face=fonts.make_font('Sarabun-Regular.ttf',3.)
        digest=hashlib.sha256(face.glyph_cache.font.reader.file.getvalue()).hexdigest()
print(json.dumps({'result':result,'bound':bound,'digest':digest}))
'''
    completed = subprocess.run([sys.executable, "-X", "utf8", "-c", code, str(PACKAGE), str(empty)],
        cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src/backend")},
        capture_output=True, text=True, encoding="utf-8", check=False)
    result = json.loads(completed.stdout) if completed.returncode == 0 else None
    return completed.returncode, result, completed.stdout+completed.stderr


def test_public_quality_binds_verified_package_face_before_any_metrics(cold_quality):
    returncode, result, stderr = cold_quality
    assert returncode == 0, stderr
    assert result["bound"], "PUBLIC_QUALITY_FONT_NOT_BOUND"
    assert result["digest"] == "226d4f368fbc0457990ddef2692679badfd2c1a4e89e5ac4d43c10ba7743b2f1"
    assert "no default font found" not in stderr, stderr
    check, = [r for r in result["result"]["checks"] if r["check"] == "cad_font_package"]
    assert check["pass"] and check["profile_id"] == "sarabun-regular-1.000"


def test_actual_floor_plan_inventory_does_not_borrow_auxiliary_dimensions():
    raw, _, _ = actual_package()
    verify_cad_font_package(raw)
    report = verify_dxf_zip_quality(raw)
    architecture, = [r for r in report["checks"] if r["check"] == "dimension_cached_numerical_ink"
                     and r.get("file") == "A-ARCH.dxf"]
    assert not architecture["pass"] and len(architecture["errors"]) == 6, architecture
    assert all("XDATA string exceeds 255 bytes" in e for e in architecture["errors"]), architecture
    assert report["verdict"] == "FAIL"  # Historical undersized legacy dimensions remain invalid.
    original_dimension_failures = [error for error in report["errors"]
                                   if error.startswith(("CAD_DIMENSION_GRAPHICS:", "Auxiliary sheets below"))]
    assert len(original_dimension_failures) == 37
    assert sum(error.startswith("Auxiliary sheets below") for error in original_dimension_failures) == 1
    # The checksum-locked archive predates panel field readback and the
    # current scorecard. Require the exact additional failures it exposes.
    panel_errors = [f"Panel capacity header lacks field label: {field}"
                    for field in ("usable_ways", "module_capacity") for _ in range(7)]
    for circuit in ("C-04", "C-05", "C-06", "C-07", "C-08", "C-09", "C-10", "C-12", "C-13", "C-14", "C-21"):
        panel_errors.extend((f"Panel detail value differs: {circuit}/breaker_a",
                             f"Panel rendered field differs: {circuit}/main_breaker_type"))
    expected_errors = [*original_dimension_failures, *panel_errors,
                       "Drawing sheet scorecard does not match recomputed DXF semantics"]
    assert sorted(report["errors"]) == sorted(expected_errors), report["errors"]


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "foreign_id"])
def test_delivered_elevation_inventory_still_requires_every_source_dimension(mutation):
    _, bundle, _ = actual_package()
    document = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
    target, = [e for e in document.modelspace().query("DIMENSION")
               if tags(e).get("cad_sheet_id") == "A-401" and tags(e).get("dim_id") == "elevation-EAST-wall-span"]
    if mutation == "missing":
        document.modelspace().delete_entity(target)
    elif mutation == "duplicate":
        document.modelspace().add_entity(target.copy())
    else:
        target.set_xdata("SCAFFOLD", [(tag.code, "dim_id=unrelated-dimension" if tag.code == 1000
                        and str(tag.value).startswith("dim_id=") else tag.value)
                        for tag in target.get_xdata("SCAFFOLD")])
    text = io.StringIO()
    document.write(text)
    bundle["A-ARCH.dxf"] = text.getvalue().encode()
    stream = io.BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        for name, body in bundle.items():
            archive.writestr(name, body)
    report = verify_dxf_zip_quality(stream.getvalue())
    row, = [r for r in report["checks"] if r["check"] == "dimension_cached_numerical_ink"
            and r.get("file") == "A-ARCH.dxf"]
    assert report["verdict"] == "FAIL" and not row["pass"]
    assert "CAD_DIMENSION_GRAPHICS: A-ARCH.dxf/A-401: missing/duplicate/unexpected source dimension IDs" in row["errors"], row


@pytest.mark.parametrize("mutation,diagnostic", [
    ("missing_owner", "unresolved dimension owner layout"),
    ("extra_viewport", "expected one active owning viewport"),
    ("zero_ratio", "nonpositive/nonfinite viewport ratio"),
    ("declared_ratio", "declared scale differs from actual viewport 1:75"),
])
def test_explicit_dimension_owner_cannot_fall_back_to_default_scale(mutation, diagnostic):
    raw, bundle, manifest = actual_package()
    verify_cad_font_package(raw)
    document = ezdxf.read(io.StringIO(bundle[manifest["floors"][0]["dxf_file"]].decode()))
    layout = document.layout("ELEV-EAST")
    viewport, = [v for v in layout.query("VIEWPORT") if v.dxf.id > 1]
    if mutation == "missing_owner":
        document.layouts.delete("ELEV-EAST")
    elif mutation == "extra_viewport":
        layout.add_viewport(center=(200, 100), size=(150, 150), view_center_point=(0, 0), view_height=7500)
    elif mutation == "zero_ratio":
        viewport.dxf.view_height = 0
    errors = _dimension_graphics_errors(document, "ACTUAL", default_scale=50,
        scales={"ELEV-EAST": 50} if mutation == "declared_ratio" else None)
    assert any("ACTUAL/elevation-EAST-wall-span" in e and diagnostic in e for e in errors), errors


@pytest.mark.parametrize("mutation,expected", [("missing", "CAD_FONT_ASSET_MISSING"),
                                              ("corrupt", "CAD_FONT_ASSET_HASH_MISMATCH")])
def test_public_quality_rejects_invalid_delivered_font_before_geometry(mutation, expected):
    _, bundle, _ = actual_package()
    name = "fonts/Sarabun-Regular.ttf"
    if mutation == "missing":
        del bundle[name]
    else:
        bundle[name] = bundle[name][:-1] + bytes([bundle[name][-1] ^ 1])
    stream = io.BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        for key, body in bundle.items():
            archive.writestr(key, body)
    report = verify_dxf_zip_quality(stream.getvalue())
    assert report["verdict"] == "FAIL" and any(expected in e for e in report["errors"]), report["errors"]
    assert not any(r["check"] == "dimension_cached_numerical_ink" for r in report["checks"])


def test_legacy_dimension_reader_resolves_own_viewport_not_main_floor_default():
    raw, bundle, manifest = actual_package()
    verify_cad_font_package(raw)
    document = ezdxf.read(io.StringIO(bundle[manifest["floors"][0]["dxf_file"]].decode()))
    errors = _dimension_graphics_errors(document, "ACTUAL", default_scale=200)
    elevation = [e for e in errors if "/elevation-" in e and "XDATA" not in e]
    assert len(elevation) == 24, elevation
    assert all("1:75" in e and "1:200" not in e for e in elevation), elevation


def test_actual_auxiliary_producer_fits_dimensions_to_final_viewport():
    raw = (FIXTURES / "phase28i_actual_complete_power_source_20261029.json").read_bytes()
    assert sha256(raw).hexdigest() == "cc5026434bdf196713df1465374cbf3d735aa74de151d3fffa4dd0bc21ab2a2d"
    source = GeneratorInput.from_dict(json.loads(raw))
    before = asdict(source)
    asm = CompositeAssembler()
    summaries = DXFGenerator()._draw_auxiliary_views(asm, source, [], "ACTUAL_AUX_SCALE_REPLAY",
        UUID(str(source.design_run_id)), UUID("6e2a0469-18c0-410c-9ead-2118af64101a"), "north",
        start_offset_x=0, include_roof=False, include_site=False, include_sanitary=False,
        include_electrical=False, include_sections=False, building_floors=source.dxf_composition.floors)
    assert asdict(source) == before
    assert {s["layout_name"] for s in summaries} == {f"ELEV-{d}" for d in ("SOUTH", "NORTH", "WEST", "EAST")}
    assert len(list(asm.msp.query("DIMENSION"))) == 12
    for summary in summaries:
        owner = summary["layout_name"]
        viewport, = [v for v in asm.doc.layout(owner).query("VIEWPORT") if v.dxf.id > 1 and v.dxf.status > 0]
        scale = viewport.dxf.view_height / viewport.dxf.height
        assert float(summary["drawing_scale"].split(":")[1]) == scale
        rows = [e for e in asm.msp.query("DIMENSION") if tags(e).get("sheet_layout") == owner]
        assert len(rows) == 3
        assert sorted(e.get_measurement() for e in rows) == ([3000, 5800, 8500] if owner in {"ELEV-SOUTH", "ELEV-NORTH"} else [3000, 5800, 12660])
        for dimension in rows:
            assert dimension.get_dim_style().dxf.dimscale == scale, (owner, scale, dimension.dxf.dimstyle)
            label, = [e for e in dimension.virtual_entities() if e.dxftype() == "MTEXT"]
            assert label.dxf.char_height / scale == pytest.approx(2.5)
        bounds = bbox.extents([e for e in asm.msp if tags(e).get("sheet_layout") == owner])
        assert bounds.size.y / scale <= viewport.dxf.height


def test_native_elevation_xdata_preserves_all_source_owners_without_oversize_strings():
    source = GeneratorInput.from_dict(json.loads((FIXTURES / "phase28i_actual_complete_power_source_20261029.json").read_bytes()))
    asm = CompositeAssembler()
    views = draw_elevation_views(asm.msp, source.dxf_composition.floors, None,
        offset_x=0, offset_y=0, audit_tag="ACTUAL_NATIVE_XDATA_CONTROL", stair_shafts=source.dxf_composition.stair_sources)
    proofs = {r["dim_id"]: r for view in views for r in view.dimension_sources}
    assert len(proofs) == 12
    for dimension in asm.msp.query("DIMENSION"):
        identity = tags(dimension)["dim_id"]
        strings = [str(t.value) for t in dimension.get_xdata("SCAFFOLD") if t.code == 1000]
        assert all(len(value.encode("utf-8")) <= 255 for value in strings), (identity, strings)
        owners = [value.split("=", 1)[1] for value in strings if value.startswith("source_id=")]
        assert owners == proofs[identity]["source_ids"], (identity, owners, proofs[identity])


def test_quality_rejects_historical_native_truncating_xdata_with_exact_dimension_owner():
    raw, bundle, _ = actual_package()
    verify_cad_font_package(raw)
    document = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
    errors = _dimension_graphics_errors(document, "A-ARCH.dxf", scales={"A-401": 150})
    native_errors = [e for e in errors if "XDATA string exceeds 255 bytes" in e]
    assert len(native_errors) == 6 and all("elevation-" in e for e in native_errors), errors
