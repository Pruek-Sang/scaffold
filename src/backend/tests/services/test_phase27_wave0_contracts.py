"""Phase 27 Wave 0 contract, ledger, and manifest guards."""

from __future__ import annotations

import uuid
from hashlib import sha256
from types import SimpleNamespace

import pytest

from app.services.document_quality_contracts import (
    PHASE27_CURRENT_DOCUMENT_CODES,
    contract_payload_for_document,
    current_house_document_codes,
    document_quality_contract_payloads,
    get_document_quality_contract,
    source_ledgers_by_document,
    validate_runtime_generator_registry,
)
from app.services.exports import DOCUMENT_GENERATORS, _build_generator_input, _phase27_quality_metadata
from app.services.generators import GeneratorInput
from app.services.house_source_ledger import (
    MANIFEST_SCHEMA,
    build_house_manifest,
    build_house_source_ledger,
    summarize_house_source_ledger,
)


def test_phase27_current_house_document_set_is_locked_to_16_docs() -> None:
    """Wave 0 keeps the current one-house deliverable set explicit."""
    assert current_house_document_codes() == PHASE27_CURRENT_DOCUMENT_CODES
    assert len(current_house_document_codes()) == 16
    assert set(current_house_document_codes()).issubset(DOCUMENT_GENERATORS)


def test_every_runtime_generator_has_quality_contract() -> None:
    """Runtime generators must not exist without an explicit quality contract."""
    validate_runtime_generator_registry(set(DOCUMENT_GENERATORS))
    payloads = document_quality_contract_payloads()
    assert set(DOCUMENT_GENERATORS).issubset(payloads)
    for code in PHASE27_CURRENT_DOCUMENT_CODES:
        payload = payloads[code]
        assert payload["status"] == "current_house_deliverable"
        assert payload["source_ledgers"], f"{code} must name source ledgers"
        assert payload["oracle"], f"{code} must name a required oracle"
        assert payload["live_proof_required"] is True


def test_contracts_define_cross_document_related_sources() -> None:
    """Cross-doc oracles need deterministic related-doc and ledger maps."""
    sld = get_document_quality_contract("SLD")
    load = get_document_quality_contract("LOAD-SCHEDULE")
    boq_elec = get_document_quality_contract("BOQ-ELEC")
    assert "LOAD-SCHEDULE" in sld.related_documents
    assert "BOQ-ELEC" in sld.related_documents
    assert "electrical" in load.source_ledgers
    assert "electrical" in boq_elec.source_ledgers

    ledger_map = source_ledgers_by_document()
    assert ledger_map["PIPE-LAYOUT"] == ("sanitary", "manifest")
    assert "structural" in ledger_map["REBAR-SCHEDULE"]


def test_generator_input_from_dict_accepts_wave0_extensions() -> None:
    """Existing payload deserialization remains backward-compatible."""
    data = {
        "project_id": str(uuid.uuid4()),
        "project_name": "Phase 27",
        "project_code": "P27",
        "design_run_id": str(uuid.uuid4()),
        "spec_version": 2,
        "document_contract": contract_payload_for_document("OWNER-SUMMARY"),
        "document_contracts": document_quality_contract_payloads(),
        "house_ledger": {"schema": "scaffold.house_source_ledger/1"},
        "house_manifest": {"schema": MANIFEST_SCHEMA},
    }
    parsed = GeneratorInput.from_dict(data)
    assert parsed.document_contract is not None
    assert parsed.document_contract["code"] == "OWNER-SUMMARY"
    assert "SLD" in parsed.document_contracts
    assert parsed.house_ledger["schema"] == "scaffold.house_source_ledger/1"
    assert parsed.house_manifest["schema"] == MANIFEST_SCHEMA


@pytest.mark.parametrize("value", [False, True, {"value": False, "source": "user"},
                                   {"value": True, "source": "user"}])
def test_generator_feature_flags_preserve_scalar_truth_through_export_adapter(value) -> None:
    from dataclasses import asdict

    project_id, spec_id, run_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    snapshot = {"version": 1, "has_solar": value, "has_ev": value}
    run = SimpleNamespace(id=run_id, project_id=project_id, spec_id=spec_id, input_snapshot=snapshot)
    result = _build_generator_input(run, SimpleNamespace(id=project_id, name="Flags", code="FLAGS"),
                                    [], [], [], geom_data={})
    expected = value["value"] if isinstance(value, dict) else value
    assert result.has_solar is expected and result.has_ev is expected
    readback = GeneratorInput.from_dict(asdict(result))
    assert readback.has_solar is expected and readback.has_ev is expected
    wrapped = GeneratorInput.from_dict({"project_id": str(project_id), "design_run_id": str(run_id),
                                        "has_solar": value, "has_ev": value})
    assert wrapped.has_solar is expected and wrapped.has_ev is expected


@pytest.mark.parametrize("value", ["false", "true", 1, {"source": "unknown"}])
def test_generator_feature_flags_reject_ambiguous_truthiness(value) -> None:
    with pytest.raises(ValueError, match="has_ev.*boolean"):
        GeneratorInput.from_dict({"project_id": str(uuid.uuid4()), "design_run_id": str(uuid.uuid4()),
                                  "has_ev": value})


def test_house_source_ledger_builds_discipline_summaries_from_existing_data() -> None:
    """Wave 0 ledger uses supplied model/calc/BOQ data without DB migration."""
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    room_id = uuid.uuid4()
    rooms = [
        {
            "id": room_id,
            "name": "Living Room",
            "room_type": "living",
            "width_m": 5,
            "length_m": 4,
            "area_m2": 20,
            "floor_id": uuid.uuid4(),
            "floor_number": 1,
            "floor_name": "Ground Floor",
            "source_ref": {
                "source_table": "bim.rooms",
                "source_id": str(room_id),
                "source_field": "program",
                "source_status": "user_provided",
            },
        }
    ]
    calc_results = {
        "electrical": {
            "service_type": "1P-230V",
            "panel_id": "LP-1",
            "circuits": [
                {
                    "circuit_id": "C-01",
                    "description": "Lighting",
                    "load_va": 600,
                    "phase": "L1",
                    "breaker": "MCB 10A",
                    "wire": "2x2.5 sq.mm",
                    "conduit": "PVC 1/2in",
                }
            ],
        },
        "sanitary": {
            "fixtures": [{"fixture_id": "WC-01", "fixture_type": "WC", "room_name": "Bath"}],
            "pipe_routes": [{"route_id": "DR-01", "diameter_mm": 100, "slope_percent": 1}],
            "pump_basis": {"demand_lpm": 40},
        },
        "structural": {
            "members": [{"member_id": "B-01", "member_type": "beam"}],
            "rebar": [{"bar_mark": "T12-01", "dia_mm": 12, "total_qty": 8}],
            "load_assumptions": {"live_load_kn_m2": 2.0},
        },
    }
    boq_items = [
        {
            "discipline": "electrical",
            "section": "Wiring",
            "description": "IEC01 THW cable",
            "quantity": 12,
            "unit": "m",
            "unit_price_thb": 10,
            "total_price_thb": 120,
            "quantity_trace": {"C-01": 12},
        }
    ]

    ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="House",
        project_code="H-001",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=rooms,
        calc_results=calc_results,
        boq_items=boq_items,
        spec_json={"version": 1},
    )
    summary = summarize_house_source_ledger(ledger)
    # User and calculator sources are traceable, but they are not engineer-verified.
    assert ledger["source_status_summary"]["architecture"] == "user_provided"
    assert ledger["architecture"]["rooms"][0]["source_ref"] == {
        "source_table": "bim.rooms",
        "source_id": str(room_id),
        "source_field": "program",
        "source_status": "user_provided",
    }
    assert ledger["source_status_summary"]["electrical"] == "user_provided"
    assert summary["counts"]["rooms"] == 1
    assert summary["counts"]["electrical_circuits"] == 1
    assert summary["counts"]["sanitary_fixtures"] == 1
    assert summary["counts"]["structural_members"] == 1
    assert summary["counts"]["boq_items"] == 1
    assert ledger["boq"]["items"][0]["price_source_status"] == "verified"


def test_house_source_ledger_does_not_fabricate_missing_room_provenance() -> None:
    room_id = uuid.uuid4()
    ledger = build_house_source_ledger(
        project_id=uuid.uuid4(),
        project_name="Unproven",
        project_code="UNPROVEN-001",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        rooms=[
            {
                "id": room_id,
                "name": "Unproven Room",
                "width_m": 3.0,
                "length_m": 4.0,
                "floor_number": 1,
            }
        ],
        calc_results={},
        boq_items=[],
        spec_json={"version": 1},
    )

    source_ref = ledger["architecture"]["rooms"][0]["source_ref"]
    assert source_ref == {
        "source_table": "",
        "source_id": "",
        "source_field": "",
        "source_status": "needs_data",
    }
    assert ledger["source_status_summary"]["architecture"] == "needs_data"


def test_electrical_ledger_preserves_calculation_formula_evidence() -> None:
    ledger = build_house_source_ledger(
        project_id=uuid.uuid4(),
        project_name="Formula Evidence House",
        project_code="FORMULA-001",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        rooms=[],
        calc_results={
            "electrical": {
                "service_type": "1ph-230v",
                "circuits": [
                    {
                        "circuit_id": "C-01",
                        "description": "Kitchen outlets",
                        "connected_load_va": 2400,
                        "power_factor": 0.95,
                        "current_a": 10.43,
                        "wire_mm2": 4.0,
                        "wire_source_status": "calculated",
                        "conduit_size_mm": 25,
                        "voltage_drop_pct": 1.234,
                        "voltage_drop_limit_pct": 3.0,
                        "voltage_drop_source_status": "calculated",
                        "voltage_drop_formula_profile": "IEC-60364-5-52@project/1",
                        "conductor_temperature_c": 35.0,
                        "reactance_ohm_per_km": 0.08,
                        "source_status": "calculated",
                        "source_ref": {
                            "source_table": "bim.project_specs",
                            "source_field": "electrical.loads",
                            "formula_id": "electrical.branch-circuit/1",
                        },
                    }
                ],
            }
        },
        boq_items=[],
        spec_json={"version": 1},
    )

    circuit = ledger["electrical"]["circuits"][0]
    assert circuit["wire_source_status"] == "calculated"
    assert circuit["voltage_drop_pct"] == 1.234
    assert circuit["voltage_drop_limit_pct"] == 3.0
    assert circuit["voltage_drop_source_status"] == "calculated"
    assert circuit["voltage_drop_formula_profile"] == "IEC-60364-5-52@project/1"
    assert circuit["power_factor"] == 0.95
    assert circuit["conductor_temperature_c"] == 35.0
    assert circuit["reactance_ohm_per_km"] == 0.08
    assert circuit["source_ref"]["formula_id"] == "electrical.branch-circuit/1"


@pytest.mark.parametrize(
    "untrusted_status",
    ["needs_data", "unknown", "unverified", "none", "arbitrary_status"],
)
def test_house_source_ledger_blanks_untrusted_room_provenance(
    untrusted_status: str,
) -> None:
    room_id = uuid.uuid4()
    ledger = build_house_source_ledger(
        project_id=uuid.uuid4(),
        project_name="Untrusted",
        project_code="UNTRUSTED-001",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        rooms=[
            {
                "id": room_id,
                "name": "Untrusted Room",
                "width_m": 3.0,
                "length_m": 4.0,
                "floor_number": 1,
                "source_ref": {
                    "source_table": "bim.rooms",
                    "source_id": str(room_id),
                    "source_field": "program",
                    "source_status": untrusted_status,
                },
            }
        ],
        calc_results={},
        boq_items=[],
        spec_json={"version": 1},
    )

    assert ledger["architecture"]["rooms"][0]["source_ref"] == {
        "source_table": "",
        "source_id": "",
        "source_field": "",
        "source_status": "needs_data",
    }
    assert ledger["source_status_summary"]["architecture"] == "needs_data"


def test_house_source_ledger_blanks_trusted_ref_when_dimensions_are_missing() -> None:
    room_id = uuid.uuid4()
    ledger = build_house_source_ledger(
        project_id=uuid.uuid4(),
        project_name="Incomplete Geometry",
        project_code="INC-GEO-001",
        design_run_id=uuid.uuid4(),
        spec_version=1,
        rooms=[
            {
                "id": room_id,
                "name": "Missing Geometry",
                "width_m": None,
                "length_m": None,
                "floor_number": 1,
                "source_ref": {
                    "source_table": "bim.rooms",
                    "source_id": str(room_id),
                    "source_field": "program",
                    "source_status": "user_provided",
                },
            }
        ],
        calc_results={},
        boq_items=[],
        spec_json={"version": 1},
    )

    assert ledger["architecture"]["rooms"][0]["source_ref"] == {
        "source_table": "",
        "source_id": "",
        "source_field": "",
        "source_status": "needs_data",
    }
    assert ledger["source_status_summary"]["architecture"] == "needs_data"


def test_house_source_ledger_maps_existing_sanitary_geometry_rows_without_migration() -> None:
    """Sanitary ledger must consume current DB geometry rows before asking for migration."""
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    fixture_id = uuid.uuid4()
    route_id = uuid.uuid4()
    geom_data = {
        "plumbing_fixture_placements": [
            SimpleNamespace(
                id=fixture_id,
                fixture_type="water_closet",
                room_id=room_id,
                floor_id=floor_id,
                x_m=1.5,
                y_m=2.0,
                rotation_deg=0,
                supply_type="cold",
                drain_size_mm=100,
                properties={"fixture_code": "WC-01"},
                status="verified",
                source="db",
            )
        ],
        "pipe_routes": [
            SimpleNamespace(
                id=route_id,
                route_type="drainage",
                room_id=room_id,
                floor_id=floor_id,
                start_x_m=1.5,
                start_y_m=2.0,
                start_z_m=0.0,
                end_x_m=0.5,
                end_y_m=2.0,
                end_z_m=0.0,
                diameter_mm=100,
                material="PVC",
                slope_percent=1.0,
                properties={},
                status="verified",
                source="db",
            )
        ],
        "route_vertices": [
            SimpleNamespace(
                pipe_route_id=route_id,
                x_m=1.5,
                y_m=2.0,
                z_m=0.0,
                role="fixture",
                vertex_order=1,
            ),
            SimpleNamespace(
                pipe_route_id=route_id,
                x_m=0.5,
                y_m=2.0,
                z_m=0.0,
                role="riser_down",
                vertex_order=2,
            ),
        ],
        "riser_zones": [
            SimpleNamespace(
                id=uuid.uuid4(),
                zone_label="Sanitary Stack S1",
                discipline="sanitary",
                floor_id=floor_id,
                x_m=0.5,
                y_m=2.0,
                width_m=0.6,
                depth_m=0.4,
                properties={},
                status="verified",
                source="db",
            )
        ],
    }

    ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="House",
        project_code="H-GEOM",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=[
            {
                "id": str(room_id),
                "name": "Bathroom",
                "room_type": "bathroom",
                "width_m": 2.5,
                "length_m": 3.0,
                "area_m2": 7.5,
                "floor_id": str(floor_id),
                "floor_number": 1,
            }
        ],
        calc_results={},
        boq_items=[],
        spec_json={"version": 1},
        geom_data=geom_data,
    )

    sanitary = ledger["sanitary"]
    assert sanitary["fixtures"][0]["fixture_id"] == str(fixture_id)
    assert sanitary["fixtures"][0]["x_m"] == 1.5
    assert sanitary["pipe_routes"][0]["route_id"] == str(route_id)
    assert sanitary["pipe_routes"][0]["points"][0]["role"] == "fixture"
    assert sanitary["riser_zones"][0]["zone_label"] == "Sanitary Stack S1"
    assert summarize_house_source_ledger(ledger)["counts"]["pipe_routes"] == 1


def test_house_source_ledger_reconciles_materialized_fixture_with_calc_row() -> None:
    """A materialized placement and its calc source represent one logical fixture."""
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    logical_fixture_id = "FX-BATH-01-WC"
    placement_id = uuid.uuid4()

    ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="House",
        project_code="H-MEP",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=[
            {
                "id": str(room_id),
                "name": "Bathroom",
                "room_type": "bathroom",
                "width_m": 2.5,
                "length_m": 3.0,
                "area_m2": 7.5,
                "floor_id": str(floor_id),
                "floor_number": 1,
            }
        ],
        calc_results={
            "sanitary": {
                "fixture_count": 1,
                "fixtures": [
                    {
                        "fixture_id": logical_fixture_id,
                        "fixture_type": "water_closet",
                        "room_id": str(room_id),
                        "floor_number": 1,
                        "wsfu": 2.5,
                        "dfu": 3.0,
                        "supply_diameter_mm": 20,
                        "drain_diameter_mm": 100,
                        "vent_diameter_mm": 50,
                        "source_status": "derived_preliminary",
                    }
                ],
            }
        },
        boq_items=[],
        spec_json={"version": 1},
        geom_data={
            "plumbing_fixture_placements": [
                SimpleNamespace(
                    id=placement_id,
                    fixture_type="water_closet",
                    room_id=room_id,
                    floor_id=floor_id,
                    x_m=1.25,
                    y_m=1.75,
                    rotation_deg=0,
                    supply_type="cold_water",
                    drain_size_mm=100,
                    properties={"fixture_id": logical_fixture_id},
                    status="derived_preliminary",
                    source="sanitary_route_model",
                )
            ]
        },
    )

    fixtures = ledger["sanitary"]["fixtures"]
    assert len(fixtures) == 1
    assert fixtures[0]["fixture_id"] == logical_fixture_id
    assert fixtures[0]["x_m"] == 1.25
    assert fixtures[0]["wsfu"] == 2.5
    assert fixtures[0]["dfu"] == 3.0
    assert fixtures[0]["source_ref"]["source_id"] == str(placement_id)


def test_house_manifest_maps_every_current_doc_to_same_run_and_ledger() -> None:
    """The one-house manifest skeleton must answer which files form the house."""
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="House",
        project_code="H-002",
        design_run_id=design_run_id,
        spec_version=3,
        rooms=[],
        calc_results={},
        boq_items=[],
        spec_json={"version": 3},
    )
    manifest = build_house_manifest(
        project_id=project_id,
        project_name="House",
        project_code="H-002",
        design_run_id=design_run_id,
        spec_version=3,
        house_ledger=ledger,
    )
    assert manifest["schema"] == MANIFEST_SCHEMA
    assert manifest["design_run_id"] == str(design_run_id)
    assert manifest["ledger_hash"] == ledger["ledger_hash"]
    assert manifest["current_house_document_codes"] == list(PHASE27_CURRENT_DOCUMENT_CODES)
    assert {doc["doc_code"] for doc in manifest["documents"]} == set(PHASE27_CURRENT_DOCUMENT_CODES)
    assert all(doc["status"] == "pending_export" for doc in manifest["documents"])


def test_build_generator_input_attaches_contract_ledger_and_manifest() -> None:
    """ExportService input builder wires Wave 0 data into generator inputs."""
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    design_run = SimpleNamespace(
        id=design_run_id,
        project_id=project_id,
        spec_id=spec_id,
        input_snapshot={"version": 7, "has_solar": False, "has_ev": False},
    )
    project = SimpleNamespace(id=project_id, name="Phase 27 House", code="P27-HOUSE")
    room = SimpleNamespace(
        id=room_id,
        name="Living Room",
        room_type="living",
        width_m=5,
        length_m=4,
        area_sqm=20,
        floor_id=floor_id,
        _floor_name="Ground Floor",
        _floor_number=1,
        status="preliminary",
        source="ai",
        source_spec_id=spec_id,
        _floor_source_spec_id=spec_id,
    )
    calc_result = SimpleNamespace(
        discipline="electrical",
        output_data={
            "service_type": "1P-230V",
            "circuits": [{"circuit_id": "C-01", "description": "Lighting", "load_va": 600}],
        },
    )
    boq_item = SimpleNamespace(
        discipline="electrical",
        section="Wiring",
        description="IEC01 THW cable",
        quantity=12,
        unit="m",
        unit_price_thb=10,
        total_price_thb=120,
        quantity_traces=[],
    )

    generator_input = _build_generator_input(
        design_run,
        project,
        [room],
        [calc_result],
        [boq_item],
        geom_data={},
    )

    assert generator_input.spec_version == 7
    assert "OWNER-SUMMARY" in generator_input.document_contracts
    assert generator_input.document_contract is None
    assert generator_input.house_ledger["architecture"]["rooms"][0]["room_id"] == str(room_id)
    assert generator_input.house_ledger["electrical"]["circuits"][0]["circuit_id"] == "C-01"
    assert generator_input.house_manifest["schema"] == MANIFEST_SCHEMA
    assert generator_input.house_manifest["ledger_hash"] == generator_input.house_ledger["ledger_hash"]
    room_snapshot = generator_input.house_manifest["source_snapshots"][
        "architecture_rooms"
    ][0]
    assert room_snapshot["room_id"] == str(room_id)
    assert room_snapshot["source_ref"]["source_id"] == str(room_id)


def test_build_generator_input_preserves_missing_room_dimensions() -> None:
    """Export input must not manufacture the historical 3x4 room default."""

    project_id = uuid.uuid4()
    room_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    generator_input = _build_generator_input(
        SimpleNamespace(
            id=uuid.uuid4(),
            project_id=project_id,
            spec_id=spec_id,
            input_snapshot={"version": 1},
        ),
        SimpleNamespace(id=project_id, name="Incomplete", code="INC-001"),
        [
            SimpleNamespace(
                id=room_id,
                name="Missing Dimensions",
                room_type="bedroom",
                width_m=None,
                length_m=None,
                area_sqm=None,
                floor_id=uuid.uuid4(),
                _floor_name="Ground Floor",
                _floor_number=1,
                status="preliminary",
                source="ai",
                source_spec_id=spec_id,
                _floor_source_spec_id=spec_id,
            )
        ],
        [],
        [],
        geom_data={},
    )

    assert generator_input.rooms[0]["width_m"] is None
    assert generator_input.rooms[0]["length_m"] is None
    assert generator_input.rooms[0]["area_m2"] is None
    assert generator_input.rooms[0]["source_ref"] == {
        "source_table": "bim.rooms",
        "source_id": str(room_id),
        "source_field": "program",
        "source_status": "needs_data",
    }
    assert generator_input.house_ledger["source_status_summary"]["architecture"] == "needs_data"
    assert generator_input.house_manifest["source_snapshots"][
        "architecture_rooms"
    ][0]["width_m"] is None
    assert generator_input.house_manifest["source_snapshots"][
        "architecture_rooms"
    ][0]["source_ref"] == {
        "source_table": "",
        "source_id": "",
        "source_field": "",
        "source_status": "needs_data",
    }

    quality_metadata = _phase27_quality_metadata(
        generator_input=generator_input,
        doc_code="AUTOLISP",
        export_id=uuid.uuid4(),
        file_format="LSP",
        content=b"(defun c:SCAFFOLD-SETUP () (princ))",
        generator_metadata={},
    )
    assert quality_metadata["source_status_summary"]["architecture"] == "needs_data"


@pytest.mark.parametrize(
    ("vertex_status", "expected_status"),
    [
        ("needs_data", "needs_data"),
        ("verified", "engineer_verified"),
        ("preliminary", "derived_preliminary"),
    ],
)
def test_boundary_status_is_preserved_through_composition_manifest_and_export(
    vertex_status: str,
    expected_status: str,
) -> None:
    """Boundary coordinates must not manufacture engineer verification."""

    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    vertices = [
        SimpleNamespace(
            room_id=room_id,
            floor_id=floor_id,
            vertex_order=index,
            x_m=x_m,
            y_m=y_m,
            status=vertex_status,
        )
        for index, (x_m, y_m) in enumerate(
            ((1.0, 2.0), (4.0, 2.0), (4.0, 6.0), (1.0, 6.0)),
            start=1,
        )
    ]
    generator_input = _build_generator_input(
        SimpleNamespace(
            id=design_run_id,
            project_id=project_id,
            spec_id=spec_id,
            input_snapshot={"version": 1},
        ),
        SimpleNamespace(id=project_id, name="Boundary", code="BND-001"),
        [
            SimpleNamespace(
                id=room_id,
                name="Boundary Room",
                room_type="bedroom",
                width_m=3.0,
                length_m=4.0,
                area_sqm=12.0,
                floor_id=floor_id,
                _floor_name="Ground Floor",
                _floor_number=1,
                status="preliminary",
                source="ai",
                source_spec_id=spec_id,
                _floor_source_spec_id=spec_id,
            )
        ],
        [],
        [],
        geom_data={"room_boundary_vertices": vertices},
    )

    composition_room = generator_input.dxf_composition.floors[0].rooms[0]
    ledger_room = generator_input.house_ledger["architecture"]["rooms"][0]
    manifest_room = generator_input.house_manifest["source_snapshots"][
        "architecture_rooms"
    ][0]
    expected_ref = {
        "source_table": "bim.room_boundary_vertices",
        "source_id": str(room_id),
        "source_field": "boundary/geometry",
        "source_status": expected_status,
    }
    assert composition_room["source_ref"] == expected_ref
    assert ledger_room["source_ref"] == expected_ref
    assert manifest_room["source_ref"] == expected_ref
    assert (
        generator_input.house_ledger["source_status_summary"]["architecture"]
        == expected_status
    )

    metadata = _phase27_quality_metadata(
        generator_input=generator_input,
        doc_code="AUTOLISP",
        export_id=uuid.uuid4(),
        file_format="LSP",
        content=b"(defun c:SCAFFOLD-SETUP () (princ))",
        generator_metadata={},
    )
    assert metadata["source_status_summary"]["architecture"] == expected_status


def test_phase27_export_quality_metadata_binds_manifest_export_and_hash() -> None:
    """Export metadata must prove the generated bytes for the same doc/export id."""
    project_id = uuid.uuid4()
    design_run_id = uuid.uuid4()
    export_id = uuid.uuid4()
    ledger = build_house_source_ledger(
        project_id=project_id,
        project_name="House",
        project_code="H-003",
        design_run_id=design_run_id,
        spec_version=1,
        rooms=[],
        calc_results={},
        boq_items=[],
        spec_json={"version": 1},
    )
    manifest = build_house_manifest(
        project_id=project_id,
        project_name="House",
        project_code="H-003",
        design_run_id=design_run_id,
        spec_version=1,
        house_ledger=ledger,
    )
    generator_input = GeneratorInput(
        project_id=project_id,
        project_name="House",
        project_code="H-003",
        design_run_id=design_run_id,
        spec_version=1,
        house_ledger=ledger,
        house_manifest=manifest,
        document_contracts=document_quality_contract_payloads(),
    )
    content = b"%PDF-1.4\nphase27 proof bytes"

    metadata = _phase27_quality_metadata(
        generator_input=generator_input,
        doc_code="OWNER-SUMMARY",
        export_id=export_id,
        file_format="pdf",
        content=content,
        generator_metadata={},
    )

    assert metadata["document_quality_contract"]["code"] == "OWNER-SUMMARY"
    assert metadata["requires_engineer_signoff"] is True
    assert metadata["engineer_signoff_status"] == "pending"
    assert metadata["house_ledger_summary"]["ledger_hash"] == ledger["ledger_hash"]
    assert metadata["source_status_summary"] == ledger["source_status_summary"]
    assert "source_statuses" not in metadata
    bound_docs = {
        document["doc_code"]: document
        for document in metadata["house_manifest"]["documents"]
    }
    owner_summary = bound_docs["OWNER-SUMMARY"]
    assert owner_summary["status"] == "generated"
    assert owner_summary["export_id"] == str(export_id)
    assert owner_summary["file_hash_sha256"] == sha256(content).hexdigest()
