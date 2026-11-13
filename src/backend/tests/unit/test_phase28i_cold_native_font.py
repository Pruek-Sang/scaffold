"""Cold actual native readers cannot borrow the producer's warmed font cache."""
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

import pytest


ROOT = Path(__file__).parents[4]
FIXTURES = Path(__file__).parents[1] / "fixtures"


def actual():
    record = json.loads((FIXTURES / "phase28i_actual_sanitary_native_20261104.provenance.json").read_text())
    for field in ("probe", "pdf", "source_package"):
        assert sha256((FIXTURES / record[field+"_file"]).read_bytes()).hexdigest() == record[field+"_sha256"]
    probe = json.loads((FIXTURES / record["probe_file"]).read_text(encoding="utf-8-sig"))
    assert probe["source_zip_sha256"] == record["source_package_sha256"]
    operation, = [r for r in probe["native_operations"] if r["dxf_file"] == "P-SANITARY.dxf"]
    assert operation["plot"]["pdf_sha256"] == record["pdf_sha256"]
    assert operation["plot"]["plot_input_sha256"] == operation["native"]["output_dwg_sha256"]
    with ZipFile(FIXTURES / record["source_package_file"]) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        row, = [r for r in manifest["cad_package_contract"]["discipline_files"] if r["file_name"] == "P-SANITARY.dxf"]
        assert sha256(archive.read(row["file_name"])).hexdigest() == operation["native"]["source_dxf_sha256"] == row["sha256"]
    return record, probe


def run_child(code, *args):
    completed = subprocess.run([sys.executable, "-X", "utf8", "-c", code, *map(str, args)], cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src/backend")}, capture_output=True,
        text=True, encoding="utf-8", check=False)
    assert completed.returncode == 0, completed.stdout+completed.stderr
    assert "no default font found" not in completed.stderr, completed.stderr
    return json.loads(completed.stdout)


@pytest.mark.parametrize("warm", [False, True])
def test_actual_sanitary_reader_uses_exact_face_before_its_own_bbox(tmp_path, warm):
    record, _ = actual()
    empty = tmp_path / "empty-font-directory"
    empty.mkdir()
    code = '''
import contextlib,hashlib,io,json,sys,zipfile
with contextlib.redirect_stdout(sys.stderr):
    from pathlib import Path
    from ezdxf.fonts import fonts
    fonts.font_manager.clear()
    fonts.font_manager.build([sys.argv[3]],support_dirs=False)
    from app.services.generators.sanitary_schedule_native_proof import build_native_sanitary_schedule_report
    from app.services.generators.cad_font_readback import verify_cad_font_package
    raw=Path(sys.argv[1]).read_bytes()
    if sys.argv[4]=='True': verify_cad_font_package(raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        manifest=json.loads(archive.read('manifest.json'))
        row,=[r for r in manifest['cad_package_contract']['discipline_files'] if r['file_name']=='P-SANITARY.dxf']
        dxf=archive.read(row['file_name'])
    report=build_native_sanitary_schedule_report(dxf,Path(sys.argv[2]).read_bytes(),[s['sheet_id'] for s in row['sheets']])
    assert fonts.font_manager.has_font('Sarabun-Regular.ttf'),'NATIVE_READER_FONT_NOT_BOUND'
    font=fonts.make_font('Sarabun-Regular.ttf',3.)
    loaded=hashlib.sha256(font.glyph_cache.font.reader.file.getvalue()).hexdigest()
print(json.dumps({'font_sha256':loaded,'report':report}))
'''
    result = run_child(code, FIXTURES / record["source_package_file"], FIXTURES / record["pdf_file"], empty, warm)
    assert result["font_sha256"] == "226d4f368fbc0457990ddef2692679badfd2c1a4e89e5ac4d43c10ba7743b2f1"
    report = result["report"]
    assert report["verdict"] == "PASS" and report["errors"] == [], report["errors"]
    assert report["native_pdf_sha256"] == record["pdf_sha256"]
    assert len(report["sheets"]) == 4 and {s["sheet_id"] for s in report["sheets"]} == {"P-601", "P-602", "P-602-02", "P-602-03"}
    for sheet in report["sheets"]:
        assert sheet["checks"] and all(c["pass"] for c in sheet["checks"])
        for check in sheet["checks"]:
            normalize = (lambda text: "".join(text.split())) if check["field"] == "CATALOG" else (lambda text: " ".join(text.split()))
            assert normalize(check["expected_text"]) == normalize(check["observed_text"])
            assert check["cap_height_mm"] >= (3.5 if check["field"] == "SCHEDULE_TITLE" else 2.5)-1e-3


@pytest.mark.parametrize("mutation", ["incomplete_inventory", "missing_asset", "changed_asset"])
def test_native_cli_font_preflight_precedes_downstream_evidence(tmp_path, mutation):
    record, probe = actual()
    raw = (FIXTURES / record["source_package_file"]).read_bytes()
    if mutation == "incomplete_inventory":
        probe["native_operations"] = []
    else:
        with ZipFile(io.BytesIO(raw)) as archive:
            members = {name: archive.read(name) for name in archive.namelist()}
        asset = "fonts/Sarabun-Regular.ttf"
        if mutation == "missing_asset":
            del members[asset]
        else:
            members[asset] = members[asset][:-1] + bytes([members[asset][-1] ^ 1])
        stream = io.BytesIO()
        with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
            for name, body in members.items():
                archive.writestr(name, body)
        raw = stream.getvalue()
        probe["source_zip_sha256"] = sha256(raw).hexdigest()
    package = tmp_path / "source.zip"
    package.write_bytes(raw)
    (tmp_path / "local-native-probe.json").write_text(json.dumps(probe), encoding="utf-8")
    empty = tmp_path / "empty-font-directory"
    empty.mkdir()
    code = '''
import contextlib,hashlib,json,runpy,sys
with contextlib.redirect_stdout(sys.stderr):
    from ezdxf.fonts import fonts
    fonts.font_manager.clear()
    fonts.font_manager.build([sys.argv[3]],support_dirs=False)
    root,package,empty,output,mutation=sys.argv[1:]
    sys.argv=['scratch/inspect_current_cad_native.py','--root',root,'--package-zip',package,'--output',output]
    try:
        runpy.run_path(sys.argv[0],run_name='__main__')
    except ValueError as error:
        kind=type(error).__name__
        code=getattr(error,'code',None)
        message=str(error)
    else:
        raise AssertionError('Invalid real evidence was accepted')
    if mutation=='incomplete_inventory':
        assert kind=='ValueError' and message=='Native probe is incomplete for manifest discipline inventory'
        assert fonts.font_manager.has_font('Sarabun-Regular.ttf'),'NATIVE_CLI_METRICS_PRECEDE_FONT_PREFLIGHT'
        font=fonts.make_font('Sarabun-Regular.ttf',3.)
        assert hashlib.sha256(font.glyph_cache.font.reader.file.getvalue()).hexdigest()=='226d4f368fbc0457990ddef2692679badfd2c1a4e89e5ac4d43c10ba7743b2f1'
    else:
        assert kind=='CadFontReadbackError' and code=={'missing_asset':'CAD_FONT_ASSET_MISSING','changed_asset':'CAD_FONT_ASSET_HASH_MISMATCH'}[mutation],(kind,code,message)
print(json.dumps({'kind':kind,'code':code,'message':message}))
'''
    result = run_child(code, tmp_path, package, empty, tmp_path / "result.json", mutation)
    assert result["kind"] == ("ValueError" if mutation == "incomplete_inventory" else "CadFontReadbackError")
    assert not (tmp_path / "result.json").exists()
