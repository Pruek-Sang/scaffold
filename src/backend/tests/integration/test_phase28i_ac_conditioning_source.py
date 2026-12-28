"""Actual API/DB/export propagation for preliminary and explicitly selected AC."""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
import io
import json
from pathlib import Path
from typing import Any
import uuid

import pypdf
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.discipline import ElectricalLoad
from app.models.geometry_runtime import ElectricalDevicePlacement
from app.services.exports import ExportService, _build_generator_input
from app.services.mep_design_basis import hash_mep_design_basis
from scratch.post_test_oracles import _load_schedule_snapshot
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _generate_export, _revise_spec, _run_design,
    canonical_standard_profile as canonical_standard_profile,
)


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("auto_apply_migrations",
    "canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")]


_ac_cases = pytest.mark.parametrize("phase_count,explicit_kitchen", [(1, False), (3, False), (1, True)],
                                    ids=["default-1p", "default-3p", "explicit-kitchen-1p"])


@_ac_cases
async def test_actual_conditioning_source_survives_db_cad_and_load_workbook(
    request: pytest.FixtureRequest, tmp_path: Path, phase_count: int, explicit_kitchen: bool,
) -> None:
    await _check_conditioning(request, tmp_path, phase_count, explicit_kitchen, with_dxf=False)


@_ac_cases
async def test_downloaded_conditioning_dxf_power_and_rcp(
    request: pytest.FixtureRequest, tmp_path: Path, phase_count: int, explicit_kitchen: bool,
) -> None:
    """Optional drawing archive readback on the same real source as the active document checks."""
    await _check_conditioning(request, tmp_path, phase_count, explicit_kitchen, with_dxf=True)


async def _check_conditioning(
    request: pytest.FixtureRequest, tmp_path: Path, phase_count: int, explicit_kitchen: bool, *, with_dxf: bool,
) -> None:
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    engine = request.getfixturevalue("test_engine")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    project = await request.getfixturevalue("project_factory")(name="P28I AC SOURCE POLICY")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    prompt = ("two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
              "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
              "architecture electrical sanitary structural BOQ gable roof solar-ready")
    brief = await _create_brief_spec(client, headers, project["id"], content=prompt)
    edits: dict[str, Any] = {"electrical.phases": phase_count, "electrical.voltage": 230.,
                             "electrical.voltage_ll": 400. if phase_count == 3 else 230.}
    selected_kitchen = None
    if explicit_kitchen:
        from app.models.bim_core import Room
        async with factory() as session:
            kitchen = (await session.execute(select(Room).where(
                Room.project_id == uuid.UUID(project["id"]), Room.room_type == "kitchen"))).scalars().one()
            selected_kitchen = str(kitchen.id)
        edits["electrical.loads"] = [{"circuit_id": "AC-OWNER-KITCHEN", "name": "Owner kitchen AC",
            "type": "air_conditioner", "room_id": selected_kitchen, "power_w": 1800.,
            "quantity": 2, "power_factor": .8, "demand_factor": .75, "source": "user"}]
    spec = await _revise_spec(client, headers, project["id"], brief["spec_id"], edits)
    run, calculations, boq = await _run_design(client, headers, project["id"], spec["id"])
    rooms = run["input_snapshot"]["architecture_geometry"]["rooms"]
    room_by_id = {row["id"]: row for row in rooms}
    eligible = {row["id"] for row in rooms if row["room_type"] == "bedroom"}
    assert len(eligible) == 3
    assert {"parking", "utility", "hallway", "kitchen"} <= {row["room_type"] for row in rooms}
    ac = [row for row in calculations["electrical"]["circuits"] if row["type"] == "air_conditioner"]
    expected_rooms = {selected_kitchen} if explicit_kitchen else eligible
    expected_count = 2 if explicit_kitchen else 3
    (tmp_path / "source-readback.json").write_text(json.dumps({"prompt": prompt, "edits": edits,
        "run": run, "calculations": calculations, "boq": boq}, indent=2, default=str), encoding="utf-8")
    assert len(ac) == (1 if explicit_kitchen else 3)
    assert {room_id for row in ac for room_id in row["source_room_ids"]} == expected_rooms
    assert sum(row["quantity"] for row in ac) == expected_count
    if explicit_kitchen:
        assert ac[0]["circuit_id"] == "AC-OWNER-KITCHEN"
        assert ac[0]["power_w"] == 3600. and ac[0]["connected_load_va"] == 4500.
        assert ac[0]["demand_load_va"] == 3375.
    else:
        assert all(room_by_id[key]["room_type"] not in {"parking", "utility", "hallway", "kitchen", "living_room", "dining_room"}
                   for row in ac for key in row["room_ids"])
    basis = run["input_snapshot"]["mep_design_basis"]
    assert basis["design_basis_hash"] == hash_mep_design_basis(basis)
    assert basis["effective_rules"]["hvac"]["conditioning_policy"] == {
        "profile_id": "residential-conditioned-room-intent/1",
        "room_types": ["bedroom"]}
    async with factory() as session:
        devices = list((await session.execute(select(ElectricalDevicePlacement).where(
            ElectricalDevicePlacement.design_run_id == uuid.UUID(run["id"]),
            ElectricalDevicePlacement.device_type == "air_conditioner"))).scalars())
        loads = list((await session.execute(select(ElectricalLoad).where(
            ElectricalLoad.design_run_id == uuid.UUID(run["id"]),
            ElectricalLoad.load_type == "air_conditioner"))).scalars())
        assert len(devices) == expected_count and {str(row.room_id) for row in devices} == expected_rooms
        assert sum(row.quantity for row in loads) == expected_count
        assert {row.load_code: float(row.connected_load_va) for row in loads} == {
            row["circuit_id"]: row["connected_load_va"] for row in ac}
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    (tmp_path / "source-input.json").write_text(json.dumps(asdict(source), indent=2, default=str), encoding="utf-8")
    composition = source.dxf_composition
    assert composition is not None
    cad_ac = [row for row in composition.devices if row.device_type == "air_conditioner"]
    assert len(cad_ac) == expected_count and {str(row.room_id) for row in cad_ac} == expected_rooms
    assert {str(row.id): (row.x_mm, row.y_mm) for row in cad_ac} == {
        str(row.id): (float(row.x_m)*1000., float(row.y_m)*1000.) for row in devices}
    actual = {}
    for code, name in (("LOAD-SCHEDULE", "load-schedule.xlsx"), ("SLD", "sld.pdf")):
        item = await _generate_export(client, headers, run["id"], code)
        (tmp_path / name).write_bytes(item["content"])
        actual[code] = item
    drawing = {}
    if with_dxf:
        from app.services.generators.cad_truth_gate import verify_cad_package_truth
        from tests.helpers.report_power_export import verify_downloaded_power_sheets, verify_downloaded_rcp_sheets

        actual["FLR-PLAN-DXF"] = await _generate_export(client, headers, run["id"], "FLR-PLAN-DXF")
        package = actual["FLR-PLAN-DXF"]["content"]
        (tmp_path / "package.zip").write_bytes(package)
        truth = verify_cad_package_truth(package)
        assert truth["verdict"] == "PASS" and truth["errors"] == [], truth
        power = verify_downloaded_power_sheets(package, source, actual["FLR-PLAN-DXF"]["export_id"])
        (tmp_path / "power-sheets.json").write_text(json.dumps(power, indent=2), encoding="utf-8")
        assert all(not row["critical_failures"] for row in power), {
            row["sheet_id"]: row["critical_failures"] for row in power if row["critical_failures"]}
        rcp = verify_downloaded_rcp_sheets(package, source)
        drawing = {"package_sha256": sha256(package).hexdigest(), "power": power, "rcp": rcp}
    snapshot = _load_schedule_snapshot(actual["LOAD-SCHEDULE"]["content"])
    displayed = {row["Circuit ID"]: row for row in snapshot["actual_rows"]}
    circuits = calculations["electrical"]["circuits"]
    assert set(displayed) == {row["circuit_id"] for row in circuits}
    for circuit in circuits:
        assert float(displayed[circuit["circuit_id"]]["Connected VA"]) == pytest.approx(circuit["connected_load_va"], abs=.01)
        assert float(displayed[circuit["circuit_id"]]["Demand VA"]) == pytest.approx(circuit["demand_load_va"], abs=.01)
    assert snapshot["connected_total"] == pytest.approx(calculations["electrical"]["total_connected_va"], abs=.02)
    assert snapshot["demand_total"] == pytest.approx(calculations["electrical"]["total_demand_va"], abs=.02)
    sld = pypdf.PdfReader(io.BytesIO(actual["SLD"]["content"]))
    sld_text = "\n".join(page.extract_text() or "" for page in sld.pages)
    assert all(row["circuit_id"] in sld_text.split() for row in ac)
    quantities = [row for row in calculations["boq"]["items"] if row.get("catalog_code") == "ELEC-AC-UNIT"]
    assert sum(row["quantity"] for row in quantities) == expected_count
    (tmp_path / "verified-readback.json").write_text(json.dumps({"scope": "LOCAL_REAL_API_NOT_NATIVE_OR_CLOUD",
        "project_id": project["id"], "spec_id": spec["id"], "design_run_id": run["id"],
        "ac_rooms": sorted(expected_rooms), "ac_count": expected_count,
        **drawing,
        "artifacts": {code: {key: value for key, value in item.items() if key != "content"}
                      for code, item in actual.items()}}, indent=2), encoding="utf-8")
