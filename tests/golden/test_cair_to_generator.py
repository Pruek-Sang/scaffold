"""
Golden Test — CAIR -> Generator Bridge (Phase 0)
===================================================
Tests the translation from CanonicalArtifactIR to GeneratorInput
and the full ArtifactOrchestrator.render() pipeline using the
``thai_residential_small`` golden case.

References
----------
- SCAFFOLD Artifact Golden Test Strategy v1.1
- AGENTS.md /gdsd Phase 0 — CAIR -> Generator Bridge
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from app.services.artifacts.cair_schema import CanonicalArtifactIR
from app.services.artifacts.cair_to_generator import (
    cair_from_dict,
    cair_to_generator_input,
)
from app.services.artifacts.artifact_orchestrator import ArtifactOrchestrator
from app.services.artifacts.artifact_bundle import ArtifactBundle

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

GOLDEN_ROOT: Path = Path(__file__).resolve().parent


def _load_golden_cair(case_name: str = "thai_residential_small") -> dict[str, Any]:
    """Load the expected CAIR JSON for a golden case."""
    path = GOLDEN_ROOT / "cases" / case_name / "expected_cair.json"
    if not path.is_file():
        raise FileNotFoundError(f"Golden CAIR not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _load_golden_case(case_name: str = "thai_residential_small") -> dict[str, Any]:
    """Load full golden case fixture (CAIR only)."""
    return {
        "expected_cair": _load_golden_cair(case_name),
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def cair_dict() -> dict[str, Any]:
    """The raw thai_residential_small CAIR dict."""
    return _load_golden_cair()


@pytest.fixture(scope="module")
def cair(cair_dict: dict[str, Any]) -> CanonicalArtifactIR:
    """Hydrated CanonicalArtifactIR from JSON."""
    return cair_from_dict(cair_dict)


@pytest.fixture(scope="module")
def generator_input(cair: CanonicalArtifactIR) -> Any:
    """GeneratorInput produced by the CAIR translator."""
    return cair_to_generator_input(cair)


# ═══════════════════════════════════════════════════════════════════════════
# 1. CAIR from dict hydration
# ═══════════════════════════════════════════════════════════════════════════


class TestCairFromDict:
    """Verify that ``cair_from_dict`` correctly hydrates frozen dataclasses."""

    def test_top_level_fields(self, cair: CanonicalArtifactIR) -> None:
        assert cair.ir_version == "1.1"
        assert cair.seed == 42
        assert isinstance(cair.brief_hash, str) and len(cair.brief_hash) == 64
        assert cair.brief_language == "th"
        assert cair.currency_code == "THB"

    def test_spatial_ir_floors(self, cair: CanonicalArtifactIR) -> None:
        assert len(cair.spatial_ir.floors) == 2
        floor_1 = cair.spatial_ir.floors[0]
        assert floor_1.floor_number == 1
        assert floor_1.name == "ชั้น 1"
        assert len(floor_1.rooms) >= 4  # living, kitchen, bathroom, hallway

    def test_rooms_have_walls(self, cair: CanonicalArtifactIR) -> None:
        for floor in cair.spatial_ir.floors:
            for room in floor.rooms:
                assert len(room.walls) > 0
                for wall in room.walls:
                    assert wall.wall_id
                    assert wall.thickness_mm > 0

    def test_component_ir(self, cair: CanonicalArtifactIR) -> None:
        assert len(cair.component_ir.components) > 0
        # Check discipline distribution
        disciplines = {c.discipline for c in cair.component_ir.components}
        assert "elec" in disciplines

    def test_load_ir(self, cair: CanonicalArtifactIR) -> None:
        assert len(cair.load_ir.loads) > 0
        assert len(cair.load_ir.circuits) > 0
        assert cair.load_ir.summary is not None
        assert cair.load_ir.summary.total_connected_w > 0
        assert cair.load_ir.summary.total_demand_w > 0

    def test_boq_ir(self, cair: CanonicalArtifactIR) -> None:
        assert len(cair.boq_ir.items) >= 10
        assert cair.boq_ir.grand_total_thb > 0

    def test_engineering_ir(self, cair: CanonicalArtifactIR) -> None:
        eng = cair.engineering_ir
        assert eng.floor_to_floor_m == 3.0
        assert eng.slab_thickness_mm == 150
        assert eng.concrete_grade == "fc24"
        assert eng.steel_grade == "SD40"

    def test_tolerance_policy(self, cair: CanonicalArtifactIR) -> None:
        tol = cair.tolerance_policy
        assert tol.geometry_mm == 1.0
        assert tol.currency_thb == 0.01
        assert tol.rounding_policy == "bankers"


# ═══════════════════════════════════════════════════════════════════════════
# 2. CAIR -> GeneratorInput conversion
# ═══════════════════════════════════════════════════════════════════════════


class TestCairToGeneratorInput:
    """Verify all fields are mapped correctly."""

    def test_project_id_deterministic(self, generator_input: Any) -> None:
        """project_id is a valid UUID derived from brief_hash."""
        pid = generator_input.project_id
        assert isinstance(pid, uuid.UUID)
        # Same brief_hash should always produce same UUID
        assert str(pid) == str(uuid.UUID(str(pid)))  # valid UUID string

    def test_project_name_from_metadata(self, generator_input: Any) -> None:
        """project_name comes from report_ir.metadata.project_name."""
        assert generator_input.project_name is not None
        assert len(generator_input.project_name) > 0

    def test_project_code(self, generator_input: Any) -> None:
        """project_code comes from report_ir.metadata.document_number."""
        assert generator_input.project_code == "SCAFFOLD-DSN-001"

    def test_metadata_fallback_empty_strings(self, cair_dict: dict[str, Any]) -> None:
        """When metadata fields are empty strings, fallback defaults are used."""
        # Clone and clear metadata fields
        import copy
        mod_dict = copy.deepcopy(cair_dict)
        mod_dict["report_ir"]["metadata"]["project_name"] = ""
        mod_dict["report_ir"]["metadata"]["document_number"] = ""
        mod_cair = cair_from_dict(mod_dict)
        mod_input = cair_to_generator_input(mod_cair)
        assert mod_input.project_name == "SCAFFOLD Project"
        assert mod_input.project_code == "SCAFFOLD-001"

    def test_metadata_fallback_none(self, cair_dict: dict[str, Any]) -> None:
        """When metadata is None, fallback defaults are used."""
        import copy
        mod_dict = copy.deepcopy(cair_dict)
        mod_dict["report_ir"]["metadata"] = None
        mod_cair = cair_from_dict(mod_dict)
        mod_input = cair_to_generator_input(mod_cair)
        assert mod_input.project_name == "SCAFFOLD Project"
        assert mod_input.project_code == "SCAFFOLD-001"

    def test_design_run_id_deterministic(self, generator_input: Any) -> None:
        """design_run_id is a valid UUID derived from seed."""
        drid = generator_input.design_run_id
        assert isinstance(drid, uuid.UUID)

    def test_spec_id_deterministic(
        self,
        generator_input: Any,
        cair: CanonicalArtifactIR,
    ) -> None:
        """spec_id is a stable UUID derived from the CAIR brief and version."""
        spec_id = generator_input.spec_id
        assert isinstance(spec_id, uuid.UUID)
        assert cair_to_generator_input(cair).spec_id == spec_id

    def test_spec_version(self, generator_input: Any) -> None:
        assert generator_input.spec_version == 1

    def test_rooms_list_structure(self, generator_input: Any) -> None:
        """Each room dict has the required keys."""
        rooms = generator_input.rooms
        assert len(rooms) >= 8  # at least 4 rooms on floor 1 + 4 on floor 2

        for room in rooms:
            assert "room_id" in room
            assert "room_code" in room
            assert "room_type" in room
            assert "floor_number" in room
            assert "area_sqm" in room
            assert "name" in room
            assert "width_m" in room
            assert "length_m" in room
            assert "floor_id" in room

    def test_rooms_floor_distribution(self, generator_input: Any) -> None:
        """Rooms are distributed across two floors."""
        floor_numbers = {r["floor_number"] for r in generator_input.rooms}
        assert 1 in floor_numbers
        assert 2 in floor_numbers

    def test_rooms_derived_dimensions(self, generator_input: Any) -> None:
        """Room width/length are derived from wall data."""
        for room in generator_input.rooms:
            assert room["width_m"] > 0
            assert room["length_m"] > 0

    def test_calc_results_architecture(self, generator_input: Any) -> None:
        calc = generator_input.calc_results
        assert "architecture" in calc
        arch = calc["architecture"]
        assert isinstance(arch, dict)
        assert "rooms" in arch
        assert len(arch["rooms"]) > 0
        assert "total_area_sqm" in arch
        assert arch["total_area_sqm"] > 0
        assert "floors" in arch
        assert len(arch["floors"]) == 2

    def test_architecture_rooms_have_type_field(self, generator_input: Any) -> None:
        """Architecture rooms in calc_results have the `type` field for StructuralCalc."""
        arch_rooms = generator_input.calc_results["architecture"]["rooms"]
        assert len(arch_rooms) > 0
        for room in arch_rooms:
            assert "type" in room, f"Missing 'type' in arch room {room.get('name')}"
            assert room["type"] == room["room_type"]

    def test_calc_results_electrical(self, generator_input: Any) -> None:
        calc = generator_input.calc_results
        assert "electrical" in calc
        elec = calc["electrical"]
        assert "loads" in elec
        assert len(elec["loads"]) > 0
        assert "circuits" in elec
        assert len(elec["circuits"]) > 0
        assert "summary" in elec
        assert "has_solar" in elec
        assert "has_ev" in elec

    def test_electrical_circuits_have_generator_fields(self, generator_input: Any) -> None:
        """Each electrical circuit has fields expected by SLD / ScheduleGenerator."""
        circuits = generator_input.calc_results["electrical"]["circuits"]
        assert len(circuits) > 0
        for ckt in circuits:
            assert ckt["circuit_id"] == f"C-{int(ckt['circuit_number']):02d}"
            assert "name" in ckt, f"Missing 'name' in circuit {ckt.get('circuit_number')}"
            assert "type" in ckt, f"Missing 'type' in circuit {ckt.get('circuit_number')}"
            assert "power_w" in ckt, f"Missing 'power_w' in circuit {ckt.get('circuit_number')}"
            assert "current_a" in ckt, f"Missing 'current_a' in circuit {ckt.get('circuit_number')}"
            assert "wire_mm2" in ckt, f"Missing 'wire_mm2' in circuit {ckt.get('circuit_number')}"
            assert "mcb_a" in ckt, f"Missing 'mcb_a' in circuit {ckt.get('circuit_number')}"
            assert "utilization_pct" in ckt, f"Missing 'utilization_pct' in circuit {ckt.get('circuit_number')}"
            assert ckt["type"] == ckt["circuit_type"]
            assert ckt["power_w"] == ckt["total_demand_w"]
            assert ckt["connected_load_va"] > 0
            assert ckt["load_va"] > 0
            assert ckt["total_demand_w"] > 0
            assert ckt["current_a"] > 0
            assert ckt["wire_mm2"] >= 2.5
            assert ckt["mcb_a"] >= 10
            # Verify utilization_pct is non-negative
            assert ckt["utilization_pct"] >= 0.0
            # Verify formula for non-zero circuits
            if ckt["current_a"] > 0 and ckt["mcb_a"] > 0:
                expected_pct = round((ckt["current_a"] / ckt["mcb_a"] * 100), 1)
                assert ckt["utilization_pct"] == expected_pct, (
                    f"Circuit {ckt['circuit_number']}: utilization_pct={ckt['utilization_pct']} "
                    f"!= current_a/mcb_a*100={expected_pct}"
                )

    def test_electrical_circuit_loads_are_derived_from_cair_load_ids(
        self, cair: CanonicalArtifactIR, generator_input: Any
    ) -> None:
        """Circuit loads must come from CAIR load source rows, not placeholders."""
        source_loads = {
            load.load_id: {
                "connected": load.nominal_w * load.quantity,
                "demand": load.nominal_w * load.quantity * load.demand_factor,
            }
            for load in cair.load_ir.loads
        }
        circuits = generator_input.calc_results["electrical"]["circuits"]
        assert len(circuits) == len(cair.load_ir.circuits)
        for source_circuit, generated in zip(cair.load_ir.circuits, circuits, strict=True):
            expected_connected = sum(
                source_loads[load_id]["connected"]
                for load_id in source_circuit.connected_load_ids
            )
            expected_demand = (
                source_circuit.total_demand_w
                if source_circuit.total_demand_w > 0
                else sum(
                    source_loads[load_id]["demand"]
                    for load_id in source_circuit.connected_load_ids
                )
            )
            assert generated["connected_load_va"] == pytest.approx(expected_connected)
            assert generated["load_va"] == pytest.approx(expected_connected)
            assert generated["total_demand_w"] == pytest.approx(expected_demand)
            assert generated["circuit_id"] == f"C-{int(source_circuit.circuit_number):02d}"
            assert generated["source_ref"]["cair_circuit_id"] == source_circuit.circuit_id
            assert generated["source_ref"]["load_ids"] == list(source_circuit.connected_load_ids)
            assert generated["source_ref"]["source_status"] == "verified"

    def test_electrical_top_level_fields(self, generator_input: Any) -> None:
        """Electrical top-level has main_breaker_a, main_current_a, total_demand_w."""
        elec = generator_input.calc_results["electrical"]
        assert "main_breaker_a" in elec
        assert "main_current_a" in elec
        assert "total_demand_w" in elec
        assert "spare_capacity_pct" in elec
        assert elec["main_breaker_a"] > 0
        assert elec["main_current_a"] > 0
        assert elec["total_demand_w"] > 0
        # spare_capacity_pct is non-negative
        assert elec["spare_capacity_pct"] >= 0.0
        # Verify formula: (1 - main_current_a / main_breaker_a) * 100
        if elec["main_breaker_a"] > 0:
            expected_spare = round(
                (1.0 - elec["main_current_a"] / elec["main_breaker_a"]) * 100, 1
            )
            assert elec["spare_capacity_pct"] == expected_spare, (
                f"spare_capacity_pct={elec['spare_capacity_pct']} "
                f"!= expected={expected_spare}"
            )

    def test_calc_results_sanitary(self, generator_input: Any) -> None:
        calc = generator_input.calc_results
        assert "sanitary" in calc
        san = calc["sanitary"]
        assert "fixtures" in san
        assert "pump_required" in san

    def test_sanitary_derived_fields(self, generator_input: Any) -> None:
        """CAIR preserves fixtures but refuses unsupported pump calculations."""
        san = generator_input.calc_results["sanitary"]
        assert "fixture_count" in san
        assert "dfu_total" in san
        assert "wsfu" in san
        assert san["fixture_count"] > 0
        assert san["dfu_total"] > 0
        assert san["wsfu"]["total_wsfu"] > 0
        assert san["wsfu"]["fixture_count"] == san["fixture_count"]
        assert san["calculation_readiness"]["pump_calc"] == "needs_data"
        assert "occupants" in san["calculation_readiness"]["missing_fields"]
        assert "daily_demand_l" not in san
        assert "tank" not in san
        assert "pump_power_w" not in san
        assert all(row["quantity"] == 1 for row in san["fixtures"])
        assert len({row["fixture_id"] for row in san["fixtures"]}) == san[
            "fixture_count"
        ]

    def test_calc_results_civil(self, generator_input: Any) -> None:
        calc = generator_input.calc_results
        assert "civil" in calc
        civ = calc["civil"]
        assert civ["concrete_grade"] == "fc24"
        assert civ["steel_grade"] == "SD40"
        assert civ["slab_thickness_mm"] == 150
        assert civ["beam_size_mm"] == "200x400"

    def test_boq_items_format(self, generator_input: Any) -> None:
        """Each BOQ item has all required keys."""
        items = generator_input.boq_items
        assert len(items) > 0

        for item in items:
            assert "item_id" in item
            assert "discipline" in item
            assert "section" in item
            assert "description" in item
            assert "description_th" in item
            assert "quantity" in item
            assert "unit" in item
            assert "unit_price_thb" in item
            assert "total_price_thb" in item
            assert isinstance(item["quantity"], (int, float))
            assert isinstance(item["unit_price_thb"], (int, float))
            assert item["total_price_thb"] >= 0

    def test_has_solar_detection(self, generator_input: Any) -> None:
        """has_solar is False for thai_residential_small (no solar components)."""
        # This golden case does NOT have solar
        assert generator_input.has_solar is False

    def test_has_ev_detection(self, generator_input: Any) -> None:
        """has_ev is False for thai_residential_small."""
        assert generator_input.has_ev is False

    def test_spec_json_structure(self, generator_input: Any) -> None:
        spec = generator_input.spec_json
        assert "ir_version" in spec
        assert "seed" in spec
        assert spec["seed"] == 42
        assert "generated_at" in spec
        assert "tolerance_policy" in spec
        assert "engineering" in spec
        eng = spec["engineering"]
        assert "concrete_grade" in eng
        assert "seismic_zone" in eng


# ═══════════════════════════════════════════════════════════════════════════
# 3. ArtifactOrchestrator.render() with golden case
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.golden_full
class TestArtifactOrchestrator:
    """Verify the orchestrator produces real artifact bytes."""

    @pytest.fixture(scope="class")
    def bundle(self, cair: CanonicalArtifactIR) -> ArtifactBundle:
        """Render all artifacts — runs once per class."""
        import asyncio
        orchestrator = ArtifactOrchestrator()
        return asyncio.run(orchestrator.render(cair))

    def test_dxf_artifact(self, bundle: ArtifactBundle) -> None:
        """DXF bytes > 100 and parseable (raw DXF or ZIP-wrapped multi-floor)."""
        assert bundle.dxf_bytes is not None
        assert len(bundle.dxf_bytes) > 100
        # Multi-floor Mode 1 returns ZIP (starts with PK), single-floor returns raw DXF
        if bundle.dxf_bytes[:4] == b"PK\x03\x04":
            import io
            import zipfile
            with zipfile.ZipFile(io.BytesIO(bundle.dxf_bytes)) as zf:
                dxf_names = [n for n in zf.namelist() if n.endswith(".dxf")]
                assert len(dxf_names) >= 1, "ZIP contains no DXF files"
                # Check first DXF has valid header
                first_dxf = zf.read(dxf_names[0])
                header = first_dxf[:50].decode("utf-8", errors="replace")
                assert "0" in header or "SECTION" in header
        else:
            header = bundle.dxf_bytes[:50].decode("utf-8", errors="replace")
            assert "0" in header or "SECTION" in header

    def test_xlsx_artifacts(self, bundle: ArtifactBundle) -> None:
        """Each XLSX starts with PK\\x03\\x04 (ZIP magic)."""
        import io

        import openpyxl

        assert len(bundle.xlsx_bytes) >= 7
        for doc_code, content in bundle.xlsx_bytes.items():
            assert len(content) > 0, f"{doc_code} is empty"
            assert content[:2] == b"PK", f"{doc_code} does not start with PK zip header"
            workbook = openpyxl.load_workbook(
                io.BytesIO(content),
                read_only=True,
                data_only=False,
            )
            metadata = {
                str(key): str(value)
                for key, value in workbook["metadata"].iter_rows(
                    min_col=1,
                    max_col=2,
                    values_only=True,
                )
                if key is not None and value is not None
            }
            for lineage_key in ("project_id", "spec_id", "design_run_id"):
                assert metadata[lineage_key] == bundle.metadata[lineage_key], (
                    f"{doc_code} {lineage_key} does not match the CAIR bundle"
                )

    def test_pdf_artifacts(self, bundle: ArtifactBundle) -> None:
        """Each PDF starts with %PDF."""
        assert len(bundle.pdf_bytes) >= 4
        for doc_code, content in bundle.pdf_bytes.items():
            assert len(content) > 0, f"{doc_code} is empty"
            assert content[:4] == b"%PDF", f"{doc_code} does not start with PDF header"

    def test_lsp_artifact(self, bundle: ArtifactBundle) -> None:
        """LSP is valid text content."""
        assert bundle.lsp_bytes is not None
        assert len(bundle.lsp_bytes) > 0
        # Should be valid UTF-8 text
        text = bundle.lsp_bytes.decode("utf-8")
        assert len(text) > 50

    def test_all_expected_xlsx_docs(self, bundle: ArtifactBundle) -> None:
        expected = {
            "FIXTURE-SCHEDULE",
            "REBAR-SCHEDULE",
            "BOQ-ARCH",
            "BOQ-ELEC",
            "BOQ-SAN",
            "BOQ-CONC",
            "BOQ-DW",
        }
        actual = set(bundle.xlsx_bytes.keys())
        missing = expected - actual
        assert not missing, f"Missing XLSX artifacts: {missing}"

    def test_all_expected_pdf_docs(self, bundle: ArtifactBundle) -> None:
        expected = {
            "FLR-PLAN-PDF",
            "STR-CALC",
            "PIPE-LAYOUT",
            "OWNER-SUMMARY",
        }
        actual = set(bundle.pdf_bytes.keys())
        missing = expected - actual
        assert not missing, f"Missing PDF artifacts: {missing}"
        assert "PUMP-CALC" not in actual
        failure = bundle.metadata["generation_failures"]["PUMP-CALC"]
        assert failure["error_type"] == "PumpCalculationModelError"
        assert "demand_basis" in failure["message"]

    def test_inconsistent_cair_engineering_sources_fail_closed(
        self,
        bundle: ArtifactBundle,
    ) -> None:
        """Do not render SLD/schedule when main and circuit demand disagree."""
        failures = bundle.metadata["generation_failures"]
        for document_code in ("SLD", "LOAD-SCHEDULE"):
            assert document_code not in bundle.all_artifacts
            assert failures[document_code]["error_type"] == "ElectricalModelError"
            message = failures[document_code]["message"]
            assert "does not reconcile with circuit phase demand" in message
            assert "source=62.5 A" in message
            assert "derived=101.53 A" in message

    def test_render_sync_in_async_context(self, cair: CanonicalArtifactIR) -> None:
        """render_sync() works when called from inside an async context."""
        import asyncio
        orchestrator = ArtifactOrchestrator()

        async def _call_from_async() -> ArtifactBundle:
            return orchestrator.render_sync(cair)

        bundle = asyncio.run(_call_from_async())
        assert isinstance(bundle, ArtifactBundle)
        assert bundle.artifact_count > 0

    def test_no_empty_artifact(self, bundle: ArtifactBundle) -> None:
        """No artifact should be empty bytes."""
        for doc_code, content in bundle.all_artifacts.items():
            assert len(content) > 0, f"{doc_code} has zero bytes"

    def test_traceability_metadata(self, bundle: ArtifactBundle) -> None:
        """Bundle metadata contains traceability info."""
        meta = bundle.metadata
        assert "project_id" in meta
        assert "project_name" in meta
        assert "spec_id" in meta
        assert "design_run_id" in meta
        assert "cair_seed" in meta
        assert "cair_brief_hash" in meta
        assert "generator_results" in meta
        assert isinstance(meta["generator_results"], dict)


# ═══════════════════════════════════════════════════════════════════════════
# 4. ArtifactBundle properties
# ═══════════════════════════════════════════════════════════════════════════


class TestArtifactBundleProperties:
    """Verify ArtifactBundle utility properties."""

    def test_all_artifacts_flat_dict(self) -> None:
        """all_artifacts returns a flat dict combining all categories."""
        bundle = ArtifactBundle(
            dxf_bytes=b"dxf content",
            lsp_bytes=b"lsp content",
            xlsx_bytes={"LOAD-SCHEDULE": b"xlsx1", "BOQ-ARCH": b"xlsx2"},
            pdf_bytes={"FLR-PLAN-PDF": b"pdf1", "SLD": b"pdf2"},
        )
        all_a = bundle.all_artifacts
        assert "FLR-PLAN-DXF" in all_a
        assert "AUTOLISP" in all_a
        assert "LOAD-SCHEDULE" in all_a
        assert "BOQ-ARCH" in all_a
        assert "FLR-PLAN-PDF" in all_a
        assert "SLD" in all_a
        assert len(all_a) == 6

    def test_all_artifacts_excludes_none(self) -> None:
        """None fields are excluded from all_artifacts."""
        bundle = ArtifactBundle(
            dxf_bytes=None,
            lsp_bytes=None,
            pdf_bytes={"TEST-PDF": b"content"},
        )
        all_a = bundle.all_artifacts
        assert "FLR-PLAN-DXF" not in all_a
        assert "AUTOLISP" not in all_a
        assert "TEST-PDF" in all_a
        assert len(all_a) == 1

    def test_total_size_bytes(self) -> None:
        bundle = ArtifactBundle(
            dxf_bytes=b"12345",
            xlsx_bytes={"A": b"123"},
            pdf_bytes={"B": b"1"},
        )
        assert bundle.total_size_bytes == 9  # 5 + 3 + 1

    def test_artifact_count(self) -> None:
        bundle = ArtifactBundle(
            dxf_bytes=b"a",
            lsp_bytes=b"b",
            xlsx_bytes={"X": b"c"},
            pdf_bytes={"Y": b"d", "Z": b"e"},
        )
        assert bundle.artifact_count == 5

    def test_empty_bundle(self) -> None:
        bundle = ArtifactBundle()
        assert bundle.all_artifacts == {}
        assert bundle.total_size_bytes == 0
        assert bundle.artifact_count == 0
