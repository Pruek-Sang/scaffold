"""Nominal fixture symbols cannot advertise gap-free physical installation."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import ast
import inspect
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
import ezdxf

from app.services.generators.cad_package_contract import (
    build_cad_package_contract, with_sanitary_fixture_source_gaps,
)
from app.services.generators.cad_truth_gate import _verify_sheet_contracts, verify_cad_package_truth


FIXTURES = Path(__file__).parents[1] / "fixtures"
CASES = (
    ("one-floor", "phase28i_floor_plate_api_one_floor_20261106.zip",
     "bfcf4b1ee1bc7731e3bef625d916b7c074de210afa5740f0f491562d4bfec350"),
    ("expanded", "phase28i_floor_plate_api_expanded_20261106.zip",
     "086865e437b4cacde1e598cdaf825f0b69ded7c04bc510ed07c7c64e4ae05e14"),
)
REQUIRED = {"SANITARY_FIXTURE_HOST_SOURCE_GAP", "SANITARY_FIXTURE_OUTLET_SOURCE_GAP",
            "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP"}


def test_all_direct_sheet_reader_callers_supply_the_required_source_inventory():
    signature = inspect.signature(_verify_sheet_contracts)
    assert signature.parameters["composition"].default is inspect.Parameter.empty
    required = {name for name, field in signature.parameters.items()
                if field.kind is inspect.Parameter.KEYWORD_ONLY and field.default is inspect.Parameter.empty}
    backend = Path(__file__).parents[2]
    omissions, owners = [], set()
    for directory in (backend / "app", backend / "tests"):
        for path in directory.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id == _verify_sheet_contracts.__name__):
                    owner = path.relative_to(backend).as_posix()
                    owners.add(owner)
                    missing = required - {keyword.arg for keyword in node.keywords}
                    if missing:
                        omissions.append(f"{owner}:{node.lineno}:{','.join(sorted(missing))}")
    assert omissions == [], f"CAD_SHEET_READER_REQUIRED_SOURCE_CALLERS: {omissions}"
    assert {"app/services/generators/cad_truth_gate.py",
            "tests/unit/test_phase28i_sanitary_installation_disclosure.py"} <= owners


@pytest.fixture(params=CASES, ids=[case[0] for case in CASES])
def actual_package(request):
    _case, name, expected = request.param
    path = FIXTURES / name
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == expected
    with ZipFile(io.BytesIO(raw)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model_body = archive.read(manifest["drawing_set"]["proofs"]["model"])
        assert sha256(model_body).hexdigest() == manifest["drawing_set"]["proof_hashes"]["model"]
        model = json.loads(model_body)
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
    fixtures = model["composition"]["fixtures"]
    assert fixtures and all(row["presentation"]["host_status"] == "needs_engineer_input" for row in fixtures)
    assert all("physical_outlet_needs_engineer_input" in row["presentation"]["port_status"] for row in fixtures)
    return path, raw, manifest, model, contract


def test_actual_pending_fixture_source_reaches_every_relevant_sheet_and_gap_ledger(actual_package):
    path, raw, manifest, model, old_contract = actual_package
    before = deepcopy(model)
    coordinate = old_contract["coordinate_system"]
    package = build_cad_package_contract(model, orientation=coordinate["orientation"],
        orientation_source_status=coordinate["source_status"],
        lineage_override={key:manifest[key] for key in ("project_id", "spec_id", "design_run_id", "export_id")})
    sanitary, = [file for file in package.files if file.discipline == "sanitary"]
    assert REQUIRED <= {gap.code for gap in sanitary.gaps}, "SANITARY_INSTALLATION_GAPS_MISSING_FROM_LEDGER"
    for sheet in sanitary.sheets:
        assert REQUIRED <= set(sheet.gap_codes), f"SANITARY_INSTALLATION_GAPS_MISSING:{sheet.sheet_id}"
        assert sheet.source_status == "needs_engineer_input", sheet.sheet_id
    assert model == before and path.read_bytes() == raw


def test_actual_gap_free_footer_is_rejected_despite_matching_old_contract(actual_package):
    path, raw, _manifest, _model, old_contract = actual_package
    sanitary, = [file for file in old_contract["files"] if file["discipline"] == "sanitary"]
    detail, = [sheet for sheet in sanitary["sheets"] if sheet["sheet_id"] == "P-701"]
    assert not detail["gap_codes"]
    truth = verify_cad_package_truth(raw)
    assert truth["verdict"] == "FAIL", "SANITARY_FALSE_GAP_FREE_DISCLOSURE_ACCEPTED"
    failed, = [row for row in truth["checks"]
               if row["check"] == "P-SANITARY.dxf:P-701:fixture_installation_disclosure"]
    assert failed["pass"] is False
    assert REQUIRED <= set(failed["evidence"]["missing_gap_codes"])
    assert failed["evidence"]["fixture_ids"]
    assert path.read_bytes() == raw


def current_contract(actual_package):
    _path, _raw, manifest, model, old = actual_package
    coordinate = old["coordinate_system"]
    return build_cad_package_contract(
        model, orientation=coordinate["orientation"],
        orientation_source_status=coordinate["source_status"],
        lineage_override={key: manifest[key] for key in ("project_id", "spec_id", "design_run_id", "export_id")},
    )


def test_actual_fixture_scope_preserves_existing_gaps_and_is_idempotent(actual_package):
    _path, _raw, _manifest, model, _old = actual_package
    package = current_contract(actual_package)
    assert with_sanitary_fixture_source_gaps(package, model["composition"]) == package
    empty = deepcopy(model["composition"])
    empty["fixtures"] = []
    assert with_sanitary_fixture_source_gaps(package, empty) is package
    # Exercise a real inventory subset, not a fabricated fixture/room/profile.
    selected = deepcopy(model["composition"])
    selected["fixtures"] = selected["fixtures"][:1]
    base = replace(package, files=tuple(
        replace(file, sheets=tuple(replace(sheet, gap_codes=tuple(
            code for code in sheet.gap_codes if code not in REQUIRED)) for sheet in file.sheets),
            gaps=tuple(gap for gap in file.gaps if gap.code not in REQUIRED))
        if file.discipline == "sanitary" else file for file in package.files))
    bound = with_sanitary_fixture_source_gaps(base, selected)
    for before, after in zip(base.files, bound.files, strict=True):
        if before.discipline != "sanitary":
            assert before is after
            continue
        assert set(before.gaps) <= set(after.gaps)
        for original, sheet in zip(before.sheets, after.sheets, strict=True):
            applicable = [row for row in selected["fixtures"] if sheet.floor_number is None
                          or row["floor_number"] == sheet.floor_number]
            if sheet.model_kind == "wet_room_detail":
                applicable = [row for row in applicable if row["room_id"] == sheet.viewport_crop_source_id]
            assert set(original.gap_codes) <= set(sheet.gap_codes)
            assert (REQUIRED <= set(sheet.gap_codes)) is bool(applicable), sheet.sheet_id
            assert replace(sheet, gap_codes=original.gap_codes,
                           source_status=original.source_status) == original


@pytest.mark.parametrize("mutation", (
    "none", "missing_sheet_code", "missing_ledger_code", "advisory_ledger",
    "nonblocking_ledger", "duplicate_ledger", "verified_sheet", "foreign_room", "foreign_floor",
    "verified_nominal_profile", "verified_file", "wrong_ledger_discipline",
))
def test_saved_real_paper_reader_rejects_forged_installation_disclosure(actual_package, tmp_path, mutation):
    path, raw, manifest, model, _old = actual_package
    package = current_contract(actual_package)
    sanitary, = [file for file in package.to_payload()["files"] if file["discipline"] == "sanitary"]
    detail, = [sheet for sheet in sanitary["sheets"] if sheet["sheet_id"] == "P-701"]
    first_code = sorted(REQUIRED)[0]
    target = next(gap for gap in sanitary["gaps"] if gap["code"] == first_code)
    composition = deepcopy(model["composition"])
    if mutation == "missing_sheet_code":
        detail["gap_codes"] = tuple(code for code in detail["gap_codes"] if code != first_code)
    elif mutation == "missing_ledger_code":
        sanitary["gaps"].remove(target)
    elif mutation == "advisory_ledger":
        target["severity"] = "advisory"
    elif mutation == "nonblocking_ledger":
        target["blocks_final"] = False
    elif mutation == "duplicate_ledger":
        sanitary["gaps"].append(deepcopy(target))
    elif mutation == "verified_sheet":
        detail["source_status"] = "verified"
    elif mutation == "verified_file":
        sanitary["final_status"] = "READY_FOR_CONSTRUCTION"
    elif mutation == "wrong_ledger_discipline":
        target["discipline"] = "electrical"
    elif mutation == "foreign_room":
        detail["viewport_crop_source_id"] = "not-an-actual-room"
    elif mutation == "foreign_floor":
        detail["floor_number"] = max(row["floor_number"] for row in composition["floors"]) + 1
    elif mutation == "verified_nominal_profile":
        for row in composition["fixtures"]:
            row["presentation"]["host_status"] = "verified"
            row["presentation"]["port_status"] = "verified"
        detail["gap_codes"] = ()
        sanitary["gaps"] = [gap for gap in sanitary["gaps"] if gap["code"] not in REQUIRED]
    with ZipFile(io.BytesIO(raw)) as archive:
        document = ezdxf.read(io.StringIO(archive.read("P-SANITARY.dxf").decode("utf-8-sig")))
    saved = tmp_path / "actual-sanitary-paper.dxf"
    document.saveas(saved)
    reopened = ezdxf.readfile(saved)
    audit = reopened.audit()
    assert not audit.errors and not audit.fixes
    summary, = [file for file in manifest["cad_package_contract"]["discipline_files"]
                if file["file_name"] == "P-SANITARY.dxf"]
    checks, errors = [], []
    _verify_sheet_contracts(document=reopened, file_name="P-SANITARY.dxf", discipline="sanitary",
        contract=sanitary, sheet_summaries=summary["sheets"], lineage=package.lineage,
        drawing_model_hash=package.drawing_model_hash, composition=composition, checks=checks, errors=errors)
    check, = [row for row in checks if row["check"] == "P-SANITARY.dxf:P-701:fixture_installation_disclosure"]
    assert check["pass"] is (mutation == "none"), (mutation, check)
    if mutation not in {"foreign_room", "foreign_floor"}:
        expected = sorted(str(row["fixture_id"]) for row in composition["fixtures"]
                          if row["room_id"] == detail["viewport_crop_source_id"]
                          and row["floor_number"] == detail["floor_number"])
        assert check["evidence"]["fixture_ids"] == expected
    assert path.read_bytes() == raw
