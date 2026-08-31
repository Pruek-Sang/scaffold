"""Phase 28I contracts that prevent semantic-only CAD acceptance."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile

import ezdxf
import fitz
import pytest

from app.services.generators.cad_package_contract import (
    CadPackageContract,
    build_cad_package_contract,
)
from app.services.generators.cad_truth_gate import (
    CadDraftingSheetResult,
    CadGateResult,
    aggregate_cad_acceptance,
    extract_cad_package_truth_facts,
)
from app.services.generators.cad_rendered_drafting_gate import (
    build_rendered_cad_drafting_report,
    rendered_image_key,
)
from app.services.generators.drawing_conventions import APPID_SCAFFOLD


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep pure CAD contract tests independent from DB role seeding."""


def _drawing_payload(*, structural: bool = True) -> dict[str, object]:
    return {
        "schema": "scaffold.drawing_set_model/1",
        "lineage": {
            "project_id": "10000000-0000-0000-0000-000000000001",
            "spec_id": "20000000-0000-0000-0000-000000000001",
            "design_run_id": "30000000-0000-0000-0000-000000000001",
            "export_id": "40000000-0000-0000-0000-000000000001",
        },
        "source_status": "derived_preliminary",
        "model_hash": "a" * 64,
        "validation": {
            "status": "PASS_WITH_WARNINGS" if structural else "PASS",
            "warnings": (
                [
                    {
                        "code": "column_intersection_needs_source_geometry",
                        "severity": "warning",
                        "source_path": "dxf_composition.footings[0]",
                        "message": "Column coordinates are absent.",
                        "entity_id": "F-01",
                    }
                ]
                if structural
                else []
            ),
            "errors": [],
            "counts": {},
        },
        "composition": {
            "floor_count": 2,
            "floors": [
                {
                    "floor_number": 1,
                    "rooms": [{"id": "ROOM-01", "room_type": "bathroom"}],
                    "openings": [{"id": "DOOR-01"}],
                    "wall_segments": [{"id": "WALL-01"}],
                },
                {
                    "floor_number": 2,
                    "rooms": [{"id": "ROOM-02", "room_type": "bedroom"}],
                    "openings": [{"id": "WINDOW-01"}],
                    "wall_segments": [{"id": "WALL-02"}],
                },
            ],
            "devices": [
                {"circuit_id": "C-01", "floor_number": 1},
                {"circuit_id": "C-02", "floor_number": 2},
            ],
            "fixtures": [
                {"fixture_id": "SAN-FX-01", "floor_number": 1, "room_id": "ROOM-01"}
            ],
            "routes": [
                {
                    "source_route_id": "SAN-RT-01",
                    "route_type": "drain",
                    "floor_number": 1,
                }
            ],
            "site_boundary": {"vertices": [[0, 0], [10000, 0], [10000, 12000], [0, 12000]]},
            "roof": {"planes": [{"id": "ROOF-01"}]},
            "section_lines": [{"section_id": "A-A"}],
            "footings": ({"footings": [{"id": "F-01", "column_id": "C-01"}]} if structural else None),
        },
    }


def _cad_truth_facts_package(
    *,
    tamper_model_hash: bool = False,
    tamper_proof_hash: bool = False,
    tamper_truth_count: bool = False,
) -> bytes:
    drawing = _drawing_payload(structural=False)
    composition = drawing["composition"]
    assert isinstance(composition, dict)
    floors = composition["floors"]
    assert isinstance(floors, list)
    floors[0]["footprint"] = [[0, 0], [10000, 0], [10000, 12000], [0, 12000]]
    floors[0]["rooms"][0]["boundary_vertices"] = [
        [0, 0],
        [2000, 0],
        [2000, 3000],
        [0, 3000],
    ]
    floors[1]["footprint"] = [[0, 0], [10000, 0], [10000, 10000], [0, 10000]]
    floors[1]["rooms"][0]["boundary_vertices"] = [
        [5000, 0],
        [9000, 0],
        [9000, 4000],
        [5000, 4000],
    ]
    contract = build_cad_package_contract(
        drawing,
        orientation="north",
        orientation_source_status="explicit_design_input",
    )
    contract_payload = contract.to_payload()
    truth_payload = contract.truth_manifest.to_payload()
    if tamper_truth_count:
        truth_payload["exact_counts"]["rooms"] = 999

    proof_content = {
        "proofs/drawing_set_model.json": json.dumps(
            drawing, sort_keys=True, separators=(",", ":")
        ).encode(),
        "proofs/cad_package_contract.json": json.dumps(
            contract_payload, sort_keys=True, separators=(",", ":")
        ).encode(),
        "proofs/cad_truth_manifest.json": json.dumps(
            truth_payload, sort_keys=True, separators=(",", ":")
        ).encode(),
    }
    proof_hashes = {
        path: hashlib.sha256(content).hexdigest()
        for path, content in proof_content.items()
    }
    if tamper_proof_hash:
        proof_hashes["proofs/drawing_set_model.json"] = "0" * 64
    lineage = drawing["lineage"]
    assert isinstance(lineage, dict)
    manifest = {
        "project_id": lineage["project_id"],
        "spec_id": lineage["spec_id"],
        "design_run_id": lineage["design_run_id"],
        "export_id": lineage["export_id"],
        "floor_count": 2,
        "drawing_set": {
            "model_hash": "b" * 64 if tamper_model_hash else drawing["model_hash"],
            "proofs": {"model": "proofs/drawing_set_model.json"},
            "proof_hashes": {"model": proof_hashes["proofs/drawing_set_model.json"]},
        },
        "cad_package_contract": {
            "target_files": [item.file_name for item in contract.files],
            "proofs": {
                "package_contract": "proofs/cad_package_contract.json",
                "truth_manifest": "proofs/cad_truth_manifest.json",
            },
            "proof_hashes": {
                "package_contract": proof_hashes[
                    "proofs/cad_package_contract.json"
                ],
                "truth_manifest": proof_hashes["proofs/cad_truth_manifest.json"],
            },
        },
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "manifest.json",
            json.dumps(manifest, sort_keys=True, separators=(",", ":")),
        )
        for path, content in proof_content.items():
            archive.writestr(path, content)
    return output.getvalue()


def _drafting_fixture() -> tuple[dict[str, object], dict[str, bytes], dict[str, bytes]]:
    document = ezdxf.new("R2010")
    document.units = ezdxf.units.MM
    document.appids.add(APPID_SCAFFOLD)
    modelspace = document.modelspace()
    for index in range(6):
        entity = modelspace.add_line(
            (0.0, index * 700.0),
            (9_000.0, index * 700.0),
        )
        entity.set_xdata(
            APPID_SCAFFOLD,
            [(1000, "cad_sheet_id=T-001")],
        )
    for index in range(3):
        entity = modelspace.add_text(
            f"LABEL-{index + 1}",
            dxfattribs={"height": 300.0},
        )
        entity.set_placement((600.0 + index * 2_800.0, 4_800.0))
        entity.set_xdata(
            APPID_SCAFFOLD,
            [(1000, "cad_sheet_id=T-001")],
        )

    document.layouts.rename("Layout1", "T-001")
    layout = document.layouts.get("T-001")
    layout.dxf.plot_configuration_file = "DWG To PDF.pc3"
    layout.set_plot_style("SCAFFOLD-MONO.ctb", show=True)
    viewport = layout.add_viewport(
        center=(140.0, 100.0),
        size=(250.0, 160.0),
        view_center_point=(4_500.0, 2_500.0),
        view_height=7_000.0,
        dxfattribs={"status": 1},
    )
    viewport.dxf.id = 2
    stream = io.StringIO()
    document.write(stream)
    dxf_bytes = stream.getvalue().encode("utf-8")

    image_document = fitz.open()
    page = image_document.new_page(width=1_200, height=800)
    page.draw_rect(fitz.Rect(90, 70, 1_110, 650), color=(0.0, 0.0, 0.0))
    for offset in range(140, 650, 60):
        page.draw_line(
            fitz.Point(130, offset),
            fitz.Point(1_070, offset),
            color=(0.0, 0.0, 0.0),
            width=2.0,
        )
    image_bytes = page.get_pixmap(alpha=False).tobytes("png")
    image_document.close()

    sheet = {
        "sheet_id": "T-001",
        "viewport_scale": "1:100",
    }
    manifest: dict[str, object] = {
        "cad_package_contract": {
            "discipline_files": [
                {
                    "file_name": "T-TEST.dxf",
                    "discipline": "test",
                    "sheets": [sheet],
                }
            ]
        }
    }
    return (
        manifest,
        {"T-TEST.dxf": dxf_bytes},
        {rendered_image_key("T-TEST.dxf", "T-001"): image_bytes},
    )


def _sld_drafting_fixture() -> tuple[dict[str, object], dict[str, bytes], dict[str, bytes]]:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    for block_name in ("SCAFFOLD-E-UTILITY", "SCAFFOLD-E-FUSE"):
        block = document.blocks.new(block_name)
        block.add_line((-120.0, 0.0), (120.0, 0.0))

    utility = modelspace.add_blockref("SCAFFOLD-E-UTILITY", (1_000.0, 5_000.0))
    utility.set_xdata(
        APPID_SCAFFOLD,
        [
            (1000, "E_SLD_UTILITY_SUPPLY"),
            (1000, "cad_sheet_id=T-001"),
            (1000, "topology_device_id=UTILITY"),
            (1000, "semantic_type=utility_supply"),
            (1000, "port_names=outgoing"),
        ],
    )
    fuse = modelspace.add_blockref("SCAFFOLD-E-FUSE", (1_000.0, 3_000.0))
    fuse.set_xdata(
        APPID_SCAFFOLD,
        [
            (1000, "E_SLD_FUSE"),
            (1000, "cad_sheet_id=T-001"),
            (1000, "topology_device_id=FUSE"),
            (1000, "semantic_type=fuse"),
            (1000, "port_names=incoming,outgoing"),
        ],
    )
    connection = modelspace.add_lwpolyline(
        ((1_000.0, 4_850.0), (1_000.0, 3_150.0))
    )
    connection.set_xdata(
        APPID_SCAFFOLD,
        [
            (1000, "E_SLD_CONNECTION"),
            (1000, "cad_sheet_id=T-001"),
            (1000, "connection_id=CONN-1"),
            (1000, "from_device_id=UTILITY"),
            (1000, "from_port=outgoing"),
            (1000, "to_device_id=FUSE"),
            (1000, "to_port=incoming"),
        ],
    )
    for device_id, y in (("UTILITY", 5_600.0), ("FUSE", 2_400.0)):
        label = modelspace.add_text(device_id, dxfattribs={"height": 300.0})
        label.set_placement((1_500.0, y))
        label.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, "E_SLD_LABEL"),
                (1000, "cad_sheet_id=T-001"),
                (1000, f"topology_device_id={device_id}"),
                (1000, "cad_text_contract=true"),
                (1000, "text_zone_width_mm=2000"),
                (1000, "text_zone_height_mm=600"),
            ],
        )

    sheet = manifest["cad_package_contract"]["discipline_files"][0]["sheets"][0]
    sheet["model_kind"] = "electrical_single_line_diagram"
    stream = io.StringIO()
    document.write(stream)
    return manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images


def test_semantic_presence_cannot_produce_final_pass_without_hard_gates() -> None:
    verdict = aggregate_cad_acceptance(
        semantic_presence=CadGateResult.pass_("semantic_presence", score=100.0),
        truth=CadGateResult.pass_("truth", score=100.0),
        drafting_sheets=(
            CadDraftingSheetResult(
                sheet_id="A-201",
                score=92.0,
                category_scores={
                    "composition": 90.0,
                    "readability": 90.0,
                    "drafting_conventions": 90.0,
                    "editability": 90.0,
                },
            ),
        ),
        native=None,
        human=None,
    )

    assert verdict.verdict == "NEEDS_EVIDENCE"
    assert verdict.semantic_presence_score == 100.0
    assert verdict.blocking_gates == ("native", "human")


def test_truth_failure_is_hard_failure_even_when_every_other_gate_passes() -> None:
    verdict = aggregate_cad_acceptance(
        semantic_presence=CadGateResult.pass_("semantic_presence", score=100.0),
        truth=CadGateResult.fail("truth", "circuit C-02 breaker mismatch", score=99.0),
        drafting_sheets=(
            CadDraftingSheetResult(
                sheet_id="E-601",
                score=100.0,
                category_scores={"all": 100.0},
            ),
        ),
        native=CadGateResult.pass_("native"),
        human=CadGateResult.pass_("human"),
    )

    assert verdict.verdict == "FAIL"
    assert "truth" in verdict.blocking_gates
    assert "circuit C-02 breaker mismatch" in verdict.failure_reasons


def test_drafting_requires_each_sheet_and_each_category_to_reach_80() -> None:
    verdict = aggregate_cad_acceptance(
        semantic_presence=CadGateResult.pass_("semantic_presence", score=100.0),
        truth=CadGateResult.pass_("truth", score=100.0),
        drafting_sheets=(
            CadDraftingSheetResult(
                sheet_id="P-201",
                score=88.0,
                category_scores={"composition": 92.0, "readability": 79.0},
            ),
        ),
        native=CadGateResult.pass_("native"),
        human=CadGateResult.pass_("human"),
    )

    assert verdict.verdict == "FAIL"
    assert "drafting" in verdict.blocking_gates
    assert any("P-201" in reason and "readability" in reason for reason in verdict.failure_reasons)


def test_final_pass_requires_truth_drafting_native_and_human_evidence() -> None:
    verdict = aggregate_cad_acceptance(
        semantic_presence=CadGateResult.pass_("semantic_presence", score=91.0),
        truth=CadGateResult.pass_("truth", score=100.0),
        drafting_sheets=(
            CadDraftingSheetResult(
                sheet_id="A-201",
                score=82.0,
                category_scores={"composition": 80.0, "readability": 84.0},
            ),
        ),
        native=CadGateResult.pass_("native"),
        human=CadGateResult.pass_("human"),
    )

    assert verdict.verdict == "PASS"
    assert verdict.blocking_gates == ()


def test_package_contract_is_discipline_based_and_model_driven() -> None:
    contract = build_cad_package_contract(
        _drawing_payload(),
        orientation=None,
        orientation_source_status=None,
    )

    assert isinstance(contract, CadPackageContract)
    files = {item.discipline: item for item in contract.files}
    assert {item.file_name for item in files.values()} == {
        "A-ARCH.dxf",
        "E-ELECTRICAL.dxf",
        "P-SANITARY.dxf",
        "S-STRUCTURAL-PRELIM.dxf",
    }
    assert {sheet.floor_number for sheet in files["architecture"].sheets if sheet.model_kind == "floor_plan"} == {1, 2}
    assert {sheet.floor_number for sheet in files["electrical"].sheets if sheet.model_kind == "lighting_rcp"} == {1, 2}
    assert {sheet.floor_number for sheet in files["sanitary"].sheets if sheet.model_kind == "sanitary_plan"} == {1, 2}
    assert files["structural"].final_status == "NEEDS_ENGINEER_INPUT"
    assert contract.coordinate_system.units == "millimeters"
    assert contract.coordinate_system.x_axis == "EAST"
    assert contract.coordinate_system.y_axis == "NORTH"
    assert contract.coordinate_system.orientation == "north"
    assert contract.coordinate_system.source_status == "derived_preliminary"
    assert set(contract.required_package_files) == {
        "manifest.json",
        "cross-artifact-trace.json",
        "standards-report.json",
        "assumptions-and-gaps.pdf",
        "SCAFFOLD.dws",
        "plot-styles/SCAFFOLD-MONO.ctb",
    }


def test_structural_file_is_not_generated_without_structural_source() -> None:
    contract = build_cad_package_contract(
        _drawing_payload(structural=False),
        orientation="east",
        orientation_source_status="explicit_design_input",
    )

    assert all(item.discipline != "structural" for item in contract.files)
    assert contract.not_generated[0].discipline == "structural"
    assert contract.not_generated[0].status == "NOT_GENERATED"
    assert contract.coordinate_system.orientation == "east"
    assert contract.coordinate_system.source_status == "explicit_design_input"


def test_contract_payload_is_deterministic_and_contains_required_lineage() -> None:
    first = build_cad_package_contract(_drawing_payload()).to_payload()
    second = build_cad_package_contract(_drawing_payload()).to_payload()

    assert first == second
    assert first["schema"] == "scaffold.cad_package_contract/1"
    assert first["lineage"]["design_run_id"] == "30000000-0000-0000-0000-000000000001"
    assert first["drawing_model_hash"] == "a" * 64
    assert "HVAC" in first["unsupported_capabilities"]
    assert "FIRE_PROTECTION" in first["unsupported_capabilities"]


def test_cad_truth_fact_extractor_recomputes_spatial_and_count_contracts() -> None:
    package = _cad_truth_facts_package()

    facts = extract_cad_package_truth_facts(package)

    assert facts["package_sha256"] == hashlib.sha256(package).hexdigest()
    assert facts["drawing_model_hash"] == "a" * 64
    assert facts["floor_count"] == 2
    assert facts["floor_numbers"] == [1, 2]
    assert facts["room_count"] == 2
    assert facts["bathroom_count"] == 1
    assert facts["wet_core_side_by_floor"] == {"1": "left", "2": "none"}
    assert facts["site_boundary_bbox_mm"] == {
        "min_x": 0.0,
        "min_y": 0.0,
        "max_x": 10000.0,
        "max_y": 12000.0,
        "width": 10000.0,
        "depth": 12000.0,
    }
    assert facts["coordinate_contract"]["units"] == "millimeters"
    assert facts["coordinate_contract"]["orientation"] == "north"
    assert facts["target_files"] == [
        "A-ARCH.dxf",
        "E-ELECTRICAL.dxf",
        "P-SANITARY.dxf",
    ]
    assert len(facts["floor_geometry_hash"]) == 64
    assert len(facts["spatial_contract_hash"]) == 64


def test_cad_truth_fact_extractor_rejects_proof_hash_tampering() -> None:
    with pytest.raises(ValueError, match="CAD proof hash mismatch"):
        extract_cad_package_truth_facts(
            _cad_truth_facts_package(tamper_proof_hash=True)
        )


def test_cad_truth_fact_extractor_rejects_model_and_count_drift() -> None:
    with pytest.raises(ValueError, match="CAD drawing model hash drift"):
        extract_cad_package_truth_facts(
            _cad_truth_facts_package(tamper_model_hash=True)
        )
    with pytest.raises(ValueError, match="CAD rooms count drift"):
        extract_cad_package_truth_facts(
            _cad_truth_facts_package(tamper_truth_count=True)
        )


def test_rendered_drafting_gate_reads_exact_dxf_and_png_sheet_set() -> None:
    manifest, bundle, images = _drafting_fixture()

    report = build_rendered_cad_drafting_report(manifest, bundle, images)

    assert report["verdict"] == "PASS", report["errors"]
    assert report["expected_sheet_count"] == 1
    assert report["evaluated_sheet_count"] == 1
    assert report["minimum_sheet_score"] >= 80.0
    assert report["minimum_category_score"] >= 80.0
    assert report["sheets"][0]["metrics"]["text_count"] == 3


def test_rendered_drafting_gate_rejects_missing_and_blank_render() -> None:
    manifest, bundle, images = _drafting_fixture()
    missing_report = build_rendered_cad_drafting_report(manifest, bundle, {})
    assert missing_report["verdict"] == "FAIL"
    assert any("Missing AutoCAD-rendered PNG" in error for error in missing_report["errors"])

    image_document = fitz.open()
    page = image_document.new_page(width=1_200, height=800)
    blank_bytes = page.get_pixmap(alpha=False).tobytes("png")
    image_document.close()
    key = next(iter(images))
    blank_report = build_rendered_cad_drafting_report(
        manifest,
        bundle,
        {key: blank_bytes},
    )
    assert blank_report["verdict"] == "FAIL"
    assert blank_report["sheets"][0]["category_scores"]["composition"] < 80.0
    assert blank_report["sheets"][0]["category_scores"]["render_integrity"] < 80.0


def test_rendered_drafting_gate_rejects_overlapping_text_from_dxf() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    duplicate = document.modelspace().add_text(
        "COLLISION",
        dxfattribs={"height": 300.0},
    )
    duplicate.set_placement((600.0, 4_800.0))
    duplicate.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=T-001")])
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["collision_pair_count"] >= 1
    assert sheet["category_scores"]["readability"] < 80.0


def test_rendered_drafting_gate_rejects_room_label_on_grid_axis() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    room_label = modelspace.add_text(
        "BATHROOM",
        dxfattribs={"height": 300.0},
    )
    room_label.set_placement((1_000.0, 3_800.0))
    room_label.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "ROOM"), (1000, "cad_sheet_id=T-001")],
    )
    grid = modelspace.add_line((0.0, 3_800.0), (9_000.0, 3_800.0))
    grid.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "GRID"), (1000, "cad_sheet_id=T-001")],
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["room_label_grid_clearance_violation_count"] == 1
    assert sheet["category_scores"]["readability"] == 0.0


def test_rendered_drafting_gate_rejects_callout_through_room_label() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    room_label = modelspace.add_text(
        "BATHROOM",
        dxfattribs={"height": 300.0},
    )
    room_label.set_placement((1_000.0, 3_800.0))
    room_label.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "ROOM"), (1000, "cad_sheet_id=T-001")],
    )
    leader = modelspace.add_lwpolyline(
        ((500.0, 3_800.0), (5_000.0, 3_800.0))
    )
    leader.set_xdata(
        APPID_SCAFFOLD,
        [
            (1000, "SANITARY_ROUTE_CALLOUT"),
            (1000, "cad_sheet_id=T-001"),
            (1000, "route_id=R-LABEL-COLLISION"),
        ],
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert (
        sheet["metrics"]["room_label_callout_clearance_violation_count"] == 1
    )
    assert sheet["category_scores"]["readability"] == 0.0


def test_rendered_drafting_gate_rejects_crossing_sanitary_callouts() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    for index, points in enumerate(
        (
            ((1_000.0, 1_000.0), (8_000.0, 4_000.0)),
            ((1_000.0, 4_000.0), (8_000.0, 1_000.0)),
        ),
        start=1,
    ):
        leader = modelspace.add_lwpolyline(points)
        leader.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, "SANITARY_ROUTE_CALLOUT"),
                (1000, "cad_sheet_id=T-001"),
                (1000, f"route_id=R-{index}"),
            ],
        )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["leader_count"] == 2
    assert sheet["metrics"]["leader_intersection_count"] == 1
    assert sheet["category_scores"]["readability"] < 80.0


def test_rendered_drafting_gate_rejects_overlapping_sanitary_callouts() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    for index, points in enumerate(
        (
            ((1_000.0, 1_000.0), (5_000.0, 1_000.0), (5_000.0, 3_000.0)),
            ((3_000.0, 1_000.0), (7_000.0, 1_000.0), (7_000.0, 4_000.0)),
        ),
        start=1,
    ):
        leader = modelspace.add_lwpolyline(points)
        leader.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, "SANITARY_ROUTE_CALLOUT"),
                (1000, "cad_sheet_id=T-001"),
                (1000, f"route_id=R-{index}"),
            ],
        )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["leader_intersection_count"] == 0
    assert sheet["metrics"]["leader_overlap_count"] == 1
    assert sheet["category_scores"]["readability"] < 80.0


def test_rendered_drafting_gate_allows_shared_initial_callout_segment() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    for index, points in enumerate(
        (
            ((1_000.0, 1_000.0), (5_000.0, 1_000.0), (5_000.0, 3_000.0)),
            ((1_000.0, 1_000.0), (6_000.0, 1_000.0), (6_000.0, 4_000.0)),
        ),
        start=1,
    ):
        leader = modelspace.add_lwpolyline(points)
        leader.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, "SANITARY_ROUTE_CALLOUT"),
                (1000, "cad_sheet_id=T-001"),
                (1000, f"route_id=R-{index}"),
            ],
        )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "PASS", report["errors"]
    sheet = report["sheets"][0]
    assert sheet["metrics"]["leader_intersection_count"] == 0
    assert sheet["metrics"]["leader_overlap_count"] == 0


def test_rendered_drafting_gate_rejects_sld_connection_off_symbol_ports() -> None:
    manifest, bundle, images = _sld_drafting_fixture()
    baseline = build_rendered_cad_drafting_report(manifest, bundle, images)
    assert baseline["verdict"] == "PASS", baseline["errors"]

    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    connection = next(
        entity
        for entity in document.modelspace().query("LWPOLYLINE")
        if "E_SLD_CONNECTION" in [
            str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)
        ]
    )
    connection.set_points(((1_000.0, 4_500.0), (1_000.0, 3_150.0)))
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["sld_disconnected_connection_count"] == 1
    assert sheet["category_scores"]["drafting_conventions"] == 0.0


def test_rendered_drafting_gate_rejects_truncated_schedule_cells() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    truncated = document.modelspace().add_text(
        "ROUTE-IDENTIFIER...",
        dxfattribs={"height": 300.0},
    )
    truncated.set_placement((600.0, 6_000.0))
    truncated.set_xdata(
        APPID_SCAFFOLD,
        [
            (1000, "SCHEDULE_CELL"),
            (1000, "cad_sheet_id=T-001"),
            (1000, "cad_text_contract=true"),
            (1000, "text_zone_width_mm=6000"),
            (1000, "text_zone_height_mm=700"),
            (1000, "schedule_field=PIPE ID"),
            (1000, "display_truncated=true"),
        ],
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["truncated_schedule_cell_count"] == 1
    assert sheet["category_scores"]["readability"] == 0.0


def test_rendered_drafting_gate_rejects_viewport_clipping() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    clipped = document.modelspace().add_text(
        "OUTSIDE VIEWPORT",
        dxfattribs={"height": 300.0},
    )
    clipped.set_placement((40_000.0, 40_000.0))
    clipped.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=T-001")])
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["viewport_clipped_entity_count"] == 1
    assert sheet["category_scores"]["composition"] == 0.0


def test_rendered_drafting_gate_rejects_viewport_outside_printable_area() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    layout = document.layout("T-001")
    layout.dxf.paper_width = 297.0
    layout.dxf.paper_height = 210.0
    layout.dxf.left_margin = 10.0
    layout.dxf.right_margin = 10.0
    layout.dxf.top_margin = 20.0
    layout.dxf.bottom_margin = 20.0
    viewport = next(entity for entity in layout.query("VIEWPORT") if entity.dxf.id > 1)
    viewport.dxf.center = (140.0, 170.0)
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["viewport_outside_printable_area_count"] == 1
    assert sheet["category_scores"]["composition"] == 0.0


def test_rendered_drafting_gate_rejects_plot_contract_tampering() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    document.layout("T-001").dxf.current_style_sheet = ""
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    assert report["sheets"][0]["category_scores"]["drafting_conventions"] < 80.0
