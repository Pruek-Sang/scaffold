from __future__ import annotations

import pytest

from app.services.engineer_signoff import (
    CANONICAL_DISCIPLINES,
    SignoffServiceError,
    _engineer_only_defaults,
    decode_signoff_notes,
    discipline_field_path,
    encode_signoff_notes,
    normalize_discipline,
    user_is_admin,
    user_is_engineer,
)
from app.services.package_bundles import (
    PACKAGE_DOCUMENT_CODES,
    normalize_audience,
    user_can_download_package,
)


def test_review_uses_compiled_engineer_fields_once_with_provenance() -> None:
    entry = {"value": 0, "is_engineer_only": True, "unit": "m", "source": "user",
             "standard": "test", "source_article": "A", "status": "preliminary"}
    spec = {"site": {"depth": entry, "other": {"value": 1}},
            "engineer_defaults": {"site.depth": 2, "legacy": 3}}
    fields = _engineer_only_defaults(spec)
    assert [row["key"] for row in fields] == ["legacy", "site.depth"]
    assert fields[0]["value"] == 3 and fields[1]["value"] == 0
    assert all(fields[1][key] == entry[key] for key in ("unit", "source", "standard", "source_article", "status"))


def test_package_bundle_counts_match_contract() -> None:
    assert len(PACKAGE_DOCUMENT_CODES["owner"]) == 6
    assert len(PACKAGE_DOCUMENT_CODES["engineer"]) == 15
    assert len(PACKAGE_DOCUMENT_CODES["contractor"]) == 9


def test_package_role_visibility_contract() -> None:
    assert user_can_download_package("preview", {"Project Owner"})
    assert not user_can_download_package("preview", {"Contractor"})
    assert user_can_download_package("owner", {"Project Owner"})
    assert user_can_download_package("engineer", {"Engineer"})
    assert user_can_download_package("contractor", {"Contractor"})
    assert not user_can_download_package("engineer", {"Project Owner"})
    assert user_can_download_package("contractor", {"Project Owner"})


@pytest.mark.asyncio
async def test_preview_accepts_partial_draft_but_never_an_empty_or_release_package(monkeypatch):
    import io
    import json
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4
    from zipfile import ZipFile

    from app.services import package_bundles as bundles

    project = SimpleNamespace(id=uuid4(), code="DRAFT", name="Example")
    run = SimpleNamespace(id=uuid4(), spec_id=uuid4(), created_at=datetime.now(timezone.utc),
                          input_snapshot={"preliminary_basis": {}})
    monkeypatch.setattr(bundles, "_get_project_or_error", AsyncMock(return_value=project))
    monkeypatch.setattr(bundles, "_get_latest_design_run_or_error", AsyncMock(return_value=run))
    exports = {}
    monkeypatch.setattr(bundles, "_load_export_map", AsyncMock(return_value=exports))
    args = (AsyncMock(), project.id, "preview", {"Project Owner"})
    with pytest.raises(bundles.PackageBundleError) as empty:
        await bundles.build_project_package(*args)
    assert empty.value.code == "preview_empty"
    for code, fmt in [("BOQ-ARCH", "xlsx"), ("C3", "pdf"), ("BIM-MODEL", "ifc"), ("AUTOLISP", "lsp")]:
        exports[code] = SimpleNamespace(id=uuid4(), format=fmt, content=b"x" * 200, export_metadata={},
                                        design_run_id=run.id, file_size_bytes=199 if fmt == "ifc" else 200)
    package = await bundles.build_project_package(*args)
    assert package.filename.startswith("PRELIMINARY_")
    with ZipFile(io.BytesIO(package.content)) as archive:
        assert archive.read("cover.pdf").startswith(b"%PDF")
        assert bundles.PREVIEW_WARNING in archive.read("README-PRELIMINARY.txt").decode("utf-8-sig")
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["status"] == "PRELIMINARY" and manifest["construction_release"] is False
        assert {key: manifest[key] for key in ("project_id", "spec_id", "design_run_id")} == {
            "project_id": str(project.id), "spec_id": str(run.spec_id), "design_run_id": str(run.id),
        }
        assert "BIM-MODEL" in manifest["unavailable_codes"]
        assert manifest["expected_document_count"] == 32
        assert len(manifest["unavailable_codes"]) == 30
        # A script that an older run issued stays out of the package.
        assert not [name for name in archive.namelist() if name.endswith(".lsp")]
        assert "AUTOLISP" not in archive.read("README-PRELIMINARY.txt").decode("utf-8-sig")
        entry, combinations = manifest["documents"]
        assert combinations["doc_code"] == "C3"
        assert archive.read(combinations["filename"]) == exports["C3"].content
        assert entry["filename"] == "preview/PRELIMINARY_01_BOQ-ARCH.xlsx"
        assert archive.read(entry["filename"]) == exports["BOQ-ARCH"].content

    from app.services.exports import DOCUMENT_GENERATORS, ExportService

    codes = bundles.OPTIONAL_PACKAGE_DOCUMENT_CODES["preview"]
    assert len(codes) == 32 and set(codes) == set(DOCUMENT_GENERATORS)
    for code in codes:
        fmt = ("ifc" if code == "BIM-MODEL"
               else "zip" if code == "FLR-PLAN-DXF" else "pdf")
        exports[code] = SimpleNamespace(id=uuid4(), format=fmt, content=code.encode() * 110,
                                        export_metadata={}, design_run_id=run.id,
                                        file_size_bytes=len(code) * 110)
    render_index = AsyncMock(return_value=b"%PDF" + b"0" * 200)
    monkeypatch.setattr(ExportService, "render_package_index", render_index)
    full = await bundles.build_project_package(*args)
    with ZipFile(io.BytesIO(full.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["document_count"] == 32 and not manifest["unavailable_codes"]
        assert {d["doc_code"] for d in manifest["documents"]} == set(codes)
        assert all(d["design_run_id"] == str(run.id) for d in manifest["documents"])
        assert not manifest["construction_release"]
        assert len(render_index.await_args.args[-1]) == 32

    exports["C3"].design_run_id = uuid4()
    exports["X2"].format = "lsp"
    scoped = await bundles.build_project_package(*args)
    with ZipFile(io.BytesIO(scoped.content)) as archive:
        assert set(json.loads(archive.read("manifest.json"))["unavailable_codes"]) == {"X2", "C3"}


@pytest.mark.asyncio
async def test_owner_package_names_the_documents_it_does_not_hold_yet(monkeypatch):
    import io
    import json
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4
    from zipfile import ZipFile

    import pymupdf

    from app.services import package_bundles as bundles
    from app.services.exports import ExportService
    from app.services.generators.cover_sheet_content import DOCUMENTS

    project = SimpleNamespace(id=uuid4(), code="DRAFT", name="Example")
    run = SimpleNamespace(id=uuid4(), spec_id=uuid4(), created_at=datetime.now(timezone.utc), input_snapshot={})
    required = bundles.PACKAGE_DOCUMENT_CODES["owner"]
    expected = {*required, *bundles.OPTIONAL_PACKAGE_DOCUMENT_CODES["owner"]}
    exports = {code: SimpleNamespace(id=uuid4(), format="pdf", content=b"x" * 200, export_metadata={},
                                     design_run_id=run.id, file_size_bytes=200)
               for code in expected - {"A-00", "A-12"}}
    monkeypatch.setattr(bundles, "_get_project_or_error", AsyncMock(return_value=project))
    monkeypatch.setattr(bundles, "_get_latest_design_run_or_error", AsyncMock(return_value=run))
    monkeypatch.setattr(bundles, "_load_export_map", AsyncMock(return_value=exports))
    monkeypatch.setattr(ExportService, "render_package_index", AsyncMock(return_value=b"%PDF" + b"0" * 200))

    async def package():
        bundle = await bundles.build_project_package(AsyncMock(), project.id, "owner", {"Project Owner"})
        with ZipFile(io.BytesIO(bundle.content)) as archive:
            with pymupdf.open(stream=archive.read("cover.pdf"), filetype="pdf") as cover:
                assert len(cover) == 1
                manifest = json.loads(archive.read("manifest.json"))
                assert {key: manifest[key] for key in ("project_id", "spec_id", "design_run_id")} == {
                    "project_id": str(project.id), "spec_id": str(run.spec_id), "design_run_id": str(run.id),
                }
                assert all(d["design_run_id"] == str(run.id) for d in manifest["documents"])
                return manifest, cover[0].get_text()

    manifest, cover = await package()
    assert set(manifest["unavailable_codes"]) == {"A-00", "A-12"}
    assert manifest["expected_document_count"] == len(expected) == manifest["document_count"] + 2
    assert all(code in cover and DOCUMENTS[code][1] in cover for code in ("A-00", "A-12"))

    for code in ("A-00", "A-12"):
        exports[code] = SimpleNamespace(id=uuid4(), format="pdf", content=b"x" * 200, export_metadata={},
                                        design_run_id=run.id, file_size_bytes=200)
    manifest, cover = await package()
    assert manifest["unavailable_codes"] == [] and manifest["document_count"] == len(expected)
    assert "ยังไม่มีในชุดนี้" not in cover


def test_normalize_audience_accepts_zip_suffix() -> None:
    assert normalize_audience("engineer.zip") == "engineer"
    with pytest.raises(SignoffServiceError):
        normalize_discipline("landscape")


def test_signoff_disciplines_and_aliases() -> None:
    assert CANONICAL_DISCIPLINES == ("architecture", "electrical", "sanitary", "civil")
    assert normalize_discipline("arch") == "architecture"
    assert normalize_discipline("elec") == "electrical"
    assert normalize_discipline("sani") == "sanitary"
    assert normalize_discipline("civ") == "civil"
    assert discipline_field_path("civil") == "discipline:civil"


def test_signoff_role_helpers() -> None:
    assert user_is_engineer({"Engineer"})
    assert user_is_engineer({"Design Engineer"})
    assert user_is_admin({"Admin"})
    assert not user_is_engineer({"Project Owner"})


def test_signoff_notes_round_trip() -> None:
    encoded = encode_signoff_notes(
        discipline="architecture",
        license_number="วส-1234",
        comment="Reviewed and accepted",
        event="approved",
    )
    decoded = decode_signoff_notes(encoded)
    assert decoded["discipline"] == "architecture"
    assert decoded["license_number"] == "วส-1234"
    assert decoded["comment"] == "Reviewed and accepted"
    assert decoded["event"] == "approved"

@pytest.mark.parametrize(
    "change",
    ["none", "wrong_run", "wrong_spec", "missing_binding", "superseded", "in_progress",
     "revoked", "wrong_discipline", "validation_failed", "missing_export", "unsigned", "draft_only"],
)
@pytest.mark.asyncio
async def test_contractor_review_is_bound_to_one_completed_run(monkeypatch, change):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from app.services import engineer_signoff as service

    project = SimpleNamespace(id=uuid4(), name="Unit test")
    spec = SimpleNamespace(id=uuid4(), version=1, spec_json={})
    run = SimpleNamespace(id=uuid4(), spec_id=spec.id, project_id=project.id,
                          status="completed", input_snapshot={})
    if change == "draft_only":
        run.input_snapshot["preliminary_basis"] = {"status": "REFERENCE_ONLY"}
    if change == "in_progress":
        run.status = "running"
    if change == "wrong_spec":
        run.spec_id = uuid4()
    records = {}
    for subject in CANONICAL_DISCIPLINES:
        binding = run.id
        if subject == "civil":
            if change == "wrong_run":
                binding = uuid4()
            if change == "missing_binding":
                binding = None
        records[subject] = SimpleNamespace(
            id=uuid4(), project_spec_id=spec.id, status="approved",
            field_path=discipline_field_path(subject), signed_by=uuid4(),
            signed_at=datetime.now(timezone.utc), role_at_signing="Design Engineer",
            notes=encode_signoff_notes(
                discipline="electrical" if change == "wrong_discipline" and subject == "civil" else subject,
                license_number="local-test", comment="fixture", event="approved", design_run_id=binding,
            ),
        )
    if change == "revoked":
        records["civil"].status = "revoked"
    if change == "unsigned":
        records["civil"].signed_by = None
    db = AsyncMock()
    every_code = {code for codes in service.DISCIPLINE_REQUIRED_EXPORTS.values() for code in codes}
    for name, result in {
        "_get_project_and_latest_spec": (project, spec),
        "_get_latest_run_for_spec": run,
        "_get_signoffs_for_spec": records,
        "_validation_blockers": [{"result": "fail"}] if change == "validation_failed" else [],
        "_issued_export_codes": every_code - {"SLD"} if change == "missing_export" else every_code,
    }.items():
        monkeypatch.setattr(service, name, AsyncMock(return_value=result))
    selected = uuid4() if change == "superseded" else run.id
    assert await service.has_complete_project_signoff(db, project.id, selected) is (change == "none")
    if change in {"draft_only", "unsigned", "validation_failed", "missing_export"}:
        from app.services import package_bundles as bundles

        monkeypatch.setattr(bundles, "_get_project_or_error", AsyncMock(return_value=project))
        monkeypatch.setattr(bundles, "_get_latest_design_run_or_error", AsyncMock(return_value=run))
        with pytest.raises(bundles.PackageBundleError) as locked:
            await bundles.build_project_package(db, project.id, "contractor", {"Project Owner"})
        assert locked.value.status_code == 409
        detail = locked.value.to_detail()
        assert detail["code"] == "contractor_pack_locked"
        if change == "draft_only":
            assert detail["lock_reason"] == "preliminary_basis"
            assert "new run" in str(detail["message"])
        else:
            assert "lock_reason" not in detail
        with pytest.raises(bundles.PackageBundleError) as forbidden:
            await bundles.build_project_package(db, project.id, "contractor", set())
        assert forbidden.value.status_code == 403
        assert "lock_reason" not in forbidden.value.to_detail()
    review = await service.get_engineer_review(db, project.id)
    row = next(item for item in review["discipline_status"] if item["discipline"] == "civil")
    if change in {"wrong_run", "missing_binding", "wrong_discipline", "unsigned", "wrong_spec", "in_progress"}:
        assert row["status"] != "signed" and not row["signed_at"] and not row["license_number"]
    if change == "none":
        assert row["status"] == "signed"
    assert len(review["signoff_history"]) == 4
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_discipline_signatures_cannot_be_written_or_relabelled_as_generic_fields(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from fastapi import HTTPException

    from app.api import sign_offs
    from app.schemas.sign_off import SignOffCreate, SignOffUpdate

    monkeypatch.setattr(sign_offs, "_verify_spec_belongs_to_project", AsyncMock())
    row = SimpleNamespace(field_path=discipline_field_path("civil"))
    monkeypatch.setattr(sign_offs, "_get_sign_off_or_404", AsyncMock(return_value=row))
    args = dict(spec_id=uuid4(), project=SimpleNamespace(id=uuid4()), db=AsyncMock(), current_user=SimpleNamespace(id=uuid4()))
    with pytest.raises(HTTPException) as exc:
        await sign_offs.create_sign_off(
            payload=SignOffCreate(field_path=row.field_path, role_at_signing="Design Engineer"), **args,
        )
    assert exc.value.status_code == 409
    with pytest.raises(HTTPException) as exc:
        await sign_offs.update_sign_off(sign_off_id=uuid4(), payload=SignOffUpdate(notes="test"), **args)
    assert exc.value.status_code == 409

@pytest.mark.asyncio
async def test_signing_rejects_a_changed_review_before_writing_and_pins_the_saved_run(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock
    from uuid import uuid4

    from app.services import engineer_signoff as service

    project = SimpleNamespace(id=uuid4())
    spec = SimpleNamespace(id=uuid4(), is_latest=True)
    run = SimpleNamespace(id=uuid4(), status="completed", project_id=project.id, spec_id=spec.id)
    db = AsyncMock()
    db.add = MagicMock()
    db.execute.return_value = MagicMock()
    db.execute.return_value.scalars.return_value.first.return_value = None
    for name, result in {
        "_get_project_and_latest_spec": (project, spec),
        "_get_latest_run_for_spec": run,
        "_validation_blockers": [],
        "_issued_export_codes": set(service.DISCIPLINE_REQUIRED_EXPORTS["civil"]),
        "_record_signoff_events": None,
        "generate_audit_pack_export": None,
    }.items():
        monkeypatch.setattr(service, name, AsyncMock(return_value=result))
    args = dict(db=db, project_id=project.id, role_names={"Engineer"}, user_id=uuid4(),
                license_number="test-only", comment="fixture", disciplines=["civil"])
    for delta, code in [
        ({"design_run_id": uuid4()}, "stale_design_run"),
        ({"license_number": "  "}, "invalid_signoff"),
        ({"disciplines": ["civil", "civ"]}, "invalid_discipline"),
    ]:
        with pytest.raises(SignoffServiceError) as exc:
            await service.sign_disciplines(**{**args, **delta})
        assert exc.value.code == code
        db.add.assert_not_called()
        db.commit.assert_not_awaited()
    signed = await service.sign_disciplines(**args, design_run_id=run.id)
    assert signed["signed"][0]["design_run_id"] == str(run.id)
    row = db.add.call_args.args[0]
    assert service._signed_for_run(row, "civil", run, spec.id)
    run.id = uuid4()
    assert not service._signed_for_run(row, "civil", run, spec.id)
    db.commit.assert_awaited_once()


@pytest.mark.parametrize("region", ["central_bkk", "north", "northeast", "east", "west", "south"])
@pytest.mark.parametrize(("selection", "expected", "phase"), [
    ("ไฟฟ้า 1 เฟส ตู้ปลั๊กออน", "thai_standard_plugon", 1),
    ("ไฟฟ้า 1 เฟส ตู้ DIN-Rail", "full_rcbo_din_rail", 1),
    ("ไฟฟ้า 3 เฟส", "three_phase_load_center", 3),
])
@pytest.mark.asyncio
async def test_brief_preliminary_reference_round_trip(region, selection, expected, phase, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock
    from uuid import uuid4

    from app.api.brief import _brief_draft_reference
    from app.services import engineer_signoff as service
    from app.services.calculators import estimate_reference
    from app.services.design_runs import create_design_run
    from app.services.mep_design_basis import effective_mep_rules
    from app.services.runtime_spec import apply_regional_soil
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    prompt = "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันเหนือ อยู่ 4 คน จอดรถ 1 คัน\n"
    result = map_brief_text(prompt + selection)
    compiled = SpecCompiler([]).compile(result.mapping, result.confidence)
    assert compiled["electrical"]["phases"]["value"] == phase
    db = Mock(commit=AsyncMock(), refresh=AsyncMock(), execute=AsyncMock())
    spec, standard = Mock(), Mock()
    spec.scalars().first.return_value = SimpleNamespace(spec_json=compiled)
    standard.scalars().first.return_value = SimpleNamespace(id=uuid4())
    db.execute.side_effect = [spec, standard]
    monkeypatch.setattr(estimate_reference, "load_preliminary_book", AsyncMock(return_value=None))
    run = await create_design_run(db, uuid4(), uuid4(), uuid4(), price_book_id=uuid4(), region_code=region)
    snapshot = run.input_snapshot
    basis = snapshot["preliminary_basis"]
    assert basis == estimate_reference.preliminary_basis(region, expected)
    assert snapshot["auto_panel"] is False
    assert snapshot["preliminary_price_origin"] == "bundled"
    assert snapshot["preliminary_price_book"] == estimate_reference.preliminary_price_data()
    reference = _brief_draft_reference()
    assert reference.edition == basis["edition"]
    assert set(reference.regions) == set(estimate_reference.regional_factors())
    preview = reference.regions[region]
    assert apply_regional_soil(snapshot, basis)
    assert snapshot["civil"]["regional_bearing_kpa"] == preview.bearing_kpa
    assert snapshot["civil"]["soil_test_required"] is True
    assert preview.pile == (snapshot["civil"]["foundation_mode"] == "pile_cap")
    snapshot["electrical"] = {"phases": phase, "supply.phases": {"value": 1}}
    rules = effective_mep_rules({}, "electrical")
    snapshot["mep_design_basis"] = {"effective_rules": {"electrical": rules}}
    fields = service._regional_review_fields
    assert fields(run, run.project_id, run.spec_id) == []
    run.status = "completed"
    assert fields(run, uuid4(), run.spec_id) == []
    assert fields(run, run.project_id, uuid4()) == []
    rows = fields(run, run.project_id, run.spec_id)
    assert len(rows) == len({row["key"] for row in rows}) == 12
    assert all(row["status"] == "engineer_only" for row in rows)
    values = {row["key"]: row["value"] for row in rows}
    assert values["regional.panel_profile"] == expected
    assert values["regional.material_factor"] == preview.material_factor
    assert values["regional.labor_factor"] == preview.labor_factor
    assert values["regional.regional_bearing_kpa"] == preview.bearing_kpa
    assert values["run_electrical.phases"] == phase
    project = SimpleNamespace(id=run.project_id, name="Brief")
    version = SimpleNamespace(id=run.spec_id, version=2, spec_json=compiled)
    for name, result in {
        "_get_project_and_latest_spec": (project, version), "_get_latest_run_for_spec": run,
        "_get_signoffs_for_spec": {}, "_validation_blockers": [],
        "_issued_export_codes": {code for codes in service.DISCIPLINE_REQUIRED_EXPORTS.values() for code in codes},
    }.items():
        monkeypatch.setattr(service, name, AsyncMock(return_value=result))
    hidden = await service.get_engineer_review(db, run.project_id)
    assert hidden["engineer_only_props"] == []
    shown = await service.get_engineer_review(db, run.project_id, include_engineer_fields=True)
    assert all(row in shown["engineer_only_props"] for row in rows)
    assert not await service.has_complete_project_signoff(db, run.project_id, run.id)
    for key in ("voltage_ln", "voltage_ll", "power_factor", "branch_conductor_count_1ph", "branch_conductor_count_3ph"):
        assert values[f"run_electrical.{key}"] == getattr(reference, key)
    override = {"civil": {"soil_bearing_kpa": 157}}
    assert apply_regional_soil(override, basis) is None
    snapshot["civil"] = override["civil"]
    assert not any("regional_bearing" in row["key"] for row in fields(run, run.project_id, run.spec_id))


def test_brief_invalid_or_absent_cabinet():
    from app.services.design_runs import _brief_panel_profile

    assert _brief_panel_profile({}) is None
    assert _brief_panel_profile({"program": {"electrical_phases": 1}}) is None
    for phases, panel in [(1, "three_phase_load_center"), (3, "thai_standard_plugon"), (1, "unknown")]:
        with pytest.raises(ValueError, match="disagree"):
            _brief_panel_profile({"program": {"electrical_phases": phases, "panel_profile": panel}})
