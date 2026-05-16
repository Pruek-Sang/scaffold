"""
Golden Test Runner — CAIR Schema Validation
============================================
Parametrized test suite that verifies every golden test case conforms to
the CAIR schema.

Test markers
------------
- ``golden_fast``  — Quick-loading tests (no generators, just fixture loading)
- ``golden_full``  — Full schema validation + cross-field integrity checks

Run with::

    pytest tests/golden/ -m golden_fast -v
    pytest tests/golden/ -m golden_full -v

Reference: SCAFFOLD Artifact Golden Test Strategy v1.1
"""

from __future__ import annotations

from tests.golden.conftest import discover_golden_cases, load_golden_case

import pytest


# ═══════════════════════════════════════════════════════════════════════════
# Golden Fast — Case loading
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.golden_fast
class TestGoldenCaseLoading:
    """Verify all golden cases load correctly and have required files."""

    def test_thai_residential_small_loads(
        self, thai_residential_small: dict
    ) -> None:
        """First golden case: verify brief is non-empty and core keys exist."""
        assert thai_residential_small["input_brief"] != ""
        assert thai_residential_small["expected_extraction"]["program"]["floor_count"] == 2
        assert "spatial_ir" in thai_residential_small["expected_cair"]
        assert thai_residential_small["expected_cair"]["spatial_ir"]["floors"]

    def test_all_golden_cases_have_required_files(self) -> None:
        """Every discovered golden case must have the 8 required files."""
        cases = discover_golden_cases()
        assert len(cases) >= 1, "No golden test cases discovered"
        for case_name in cases:
            case = load_golden_case(case_name)
            assert "input_brief" in case, (
                f"{case_name}: missing input_brief"
            )
            assert "expected_extraction" in case, (
                f"{case_name}: missing expected_extraction"
            )
            assert "expected_cair" in case, (
                f"{case_name}: missing expected_cair"
            )
            assert "expected_dxf_metrics" in case, (
                f"{case_name}: missing expected_dxf_metrics"
            )
            assert "expected_bim_metrics" in case, (
                f"{case_name}: missing expected_bim_metrics"
            )
            assert "expected_xlsx_metrics" in case, (
                f"{case_name}: missing expected_xlsx_metrics"
            )
            assert "expected_pdf_metrics" in case, (
                f"{case_name}: missing expected_pdf_metrics"
            )
            assert "expected_boq_metrics" in case, (
                f"{case_name}: missing expected_boq_metrics"
            )

    # ── Parametrized discovery tests (WARNING 6 fix) ──────────────────


    @pytest.mark.parametrize(
        "case_name",
        discover_golden_cases(),
    )
    def test_case_brief_nonempty(self, case_name: str) -> None:
        """Every discovered case must have a non-empty brief."""
        case = load_golden_case(case_name)
        assert case["input_brief"] != "", (
            f"{case_name}: brief text is empty"
        )

    @pytest.mark.parametrize(
        "case_name",
        discover_golden_cases(),
    )
    def test_case_cair_has_floors(self, case_name: str) -> None:
        """Every discovered case must have floors in spatial_ir."""
        case = load_golden_case(case_name)
        assert "spatial_ir" in case["expected_cair"]
        assert case["expected_cair"]["spatial_ir"]["floors"], (
            f"{case_name}: no floors in spatial_ir"
        )


# ═══════════════════════════════════════════════════════════════════════════
# Golden Full — CAIR schema validation
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.golden_full
class TestCAIRSchemaValidation:
    """Verify expected_cair.json files conform to the CAIR schema."""

    # ── Top-level fields ────────────────────────────────────────────────

    def test_cair_has_required_top_level_fields(
        self, thai_residential_small: dict
    ) -> None:
        """All 19 required top-level fields must be present."""
        cair = thai_residential_small["expected_cair"]
        required_top = [
            "ir_version",
            "generator_version",
            "seed",
            "generated_at",
            "brief_hash",
            "brief_text",
            "brief_language",
            "coordinate_system",
            "revision_chain",
            "unresolved_fields",
            "must_ask_questions",
            "tolerance_policy",
            "catalog_snapshot_hash",
            "currency_code",
            "spatial_ir",
            "component_ir",
            "load_ir",
            "boq_ir",
            "report_ir",
            "engineering_ir",
        ]
        for field in required_top:
            assert field in cair, f"CAIR missing required field: {field}"

    def test_cair_version(self, thai_residential_small: dict) -> None:
        """IR version must be '1.1'."""
        cair = thai_residential_small["expected_cair"]
        assert cair["ir_version"] == "1.1"

    def test_cair_language(self, thai_residential_small: dict) -> None:
        """Language must be 'th' for Thai brief."""
        assert thai_residential_small["expected_cair"]["brief_language"] == "th"

    def test_cair_currency(self, thai_residential_small: dict) -> None:
        """Currency code must default to 'THB'."""
        assert thai_residential_small["expected_cair"]["currency_code"] == "THB"

    # ── Coordinate system ───────────────────────────────────────────────

    def test_coordinate_system(
        self, thai_residential_small: dict
    ) -> None:
        """Coordinate system must have valid origin, axis, and units."""
        cs = thai_residential_small["expected_cair"]["coordinate_system"]
        assert cs["origin_type"] in ("building", "floor")
        assert cs["axis_convention"] == "right_hand_z_up"
        assert cs["units"] == "mm"

    # ── Tolerance policy ────────────────────────────────────────────────

    def test_tolerance_policy(
        self, thai_residential_small: dict
    ) -> None:
        """Tolerance policy must have all required fields."""
        tol = thai_residential_small["expected_cair"]["tolerance_policy"]
        assert tol["geometry_mm"] >= 0
        assert tol["currency_thb"] >= 0
        assert tol["area_sqm"] >= 0
        assert tol["rounding_policy"] in ("bankers", "standard", "ceil", "floor")

    # ── Revision chain ──────────────────────────────────────────────────

    def test_revision_chain(
        self, thai_residential_small: dict
    ) -> None:
        """Initial revision must have no parent and index 0."""
        rc = thai_residential_small["expected_cair"]["revision_chain"]
        assert rc["parent_ir_id"] is None
        assert rc["revision_index"] == 0

    # ── Spatial IR ──────────────────────────────────────────────────────

    def test_spatial_ir_floor_count(
        self, thai_residential_small: dict
    ) -> None:
        """Must have exactly 2 floors."""
        spatial = thai_residential_small["expected_cair"]["spatial_ir"]
        assert len(spatial["floors"]) == 2

    def test_spatial_ir_floor1_rooms(
        self, thai_residential_small: dict
    ) -> None:
        """Floor 1 must have 4 rooms: living, kitchen, bath1, hallway."""
        spatial = thai_residential_small["expected_cair"]["spatial_ir"]
        floor1 = spatial["floors"][0]
        assert floor1["floor_number"] == 1
        assert len(floor1["rooms"]) == 4

    def test_spatial_ir_floor2_rooms(
        self, thai_residential_small: dict
    ) -> None:
        """Floor 2 must have 5 rooms: 3 BR, 1 bath, hallway."""
        spatial = thai_residential_small["expected_cair"]["spatial_ir"]
        floor2 = spatial["floors"][1]
        assert floor2["floor_number"] == 2
        assert len(floor2["rooms"]) == 5

    def test_spatial_ir_rooms_have_walls(
        self, thai_residential_small: dict
    ) -> None:
        """Every room must have at least 4 walls forming a closed polygon."""
        spatial = thai_residential_small["expected_cair"]["spatial_ir"]
        for floor in spatial["floors"]:
            for room in floor["rooms"]:
                assert len(room["walls"]) >= 4, (
                    f"Room {room['room_code']} has too few walls "
                    f"({len(room['walls'])} < 4)"
                )
                # Verify wall closure: last wall end == first wall start
                walls = room["walls"]
                last_end = walls[-1]["end"]
                first_start = walls[0]["start"]
                assert (
                    last_end["x"] == first_start["x"]
                    and last_end["y"] == first_start["y"]
                    and last_end["z"] == first_start["z"]
                ), (
                    f"Room {room['room_code']} walls don't close: "
                    f"last end {last_end} != first start {first_start}"
                )

    def test_spatial_ir_room_area_minimum(
        self, thai_residential_small: dict
    ) -> None:
        """Minimum room area must be 4.0 sqm (bathrooms)."""
        spatial = thai_residential_small["expected_cair"]["spatial_ir"]
        min_area = min(
            room["area_sqm"]
            for floor in spatial["floors"]
            for room in floor["rooms"]
        )
        assert min_area == 4.0

    def test_spatial_ir_total_area(
        self, thai_residential_small: dict
    ) -> None:
        """Total area must be 92.0 sqm (20+12+4+6+16+14+12+4+4)."""
        spatial = thai_residential_small["expected_cair"]["spatial_ir"]
        total = sum(
            room["area_sqm"]
            for floor in spatial["floors"]
            for room in floor["rooms"]
        )
        assert total == 92.0

    def test_spatial_ir_floor_elevation(
        self, thai_residential_small: dict
    ) -> None:
        """Floor 1 at 0mm, Floor 2 at 3000mm (3.0m floor-to-floor)."""
        spatial = thai_residential_small["expected_cair"]["spatial_ir"]
        assert spatial["floors"][0]["elevation_mm"] == 0.0
        assert spatial["floors"][1]["elevation_mm"] == 3000.0

    # ── Component IR ────────────────────────────────────────────────────

    def test_component_ir_has_components(
        self, thai_residential_small: dict
    ) -> None:
        """Component IR must contain components."""
        comp = thai_residential_small["expected_cair"]["component_ir"]
        assert len(comp["components"]) > 0

    def test_component_ir_required_fields(
        self, thai_residential_small: dict
    ) -> None:
        """Every component must have all 6 required fields."""
        comp = thai_residential_small["expected_cair"]["component_ir"]
        required = [
            "component_id",
            "object_type",
            "room_id",
            "source",
            "confidence",
            "discipline",
        ]
        for c in comp["components"]:
            for field in required:
                assert field in c, (
                    f"Component {c.get('component_id', '?')} "
                    f"missing required field: {field}"
                )

    def test_component_ir_disciplines(
        self, thai_residential_small: dict
    ) -> None:
        """Components must cover arch, elec, plumb, structural disciplines."""
        comp = thai_residential_small["expected_cair"]["component_ir"]
        disciplines = {c["discipline"] for c in comp["components"]}
        for expected in ("arch", "elec", "plumb", "structural"):
            assert expected in disciplines, (
                f"Missing discipline: {expected}"
            )

    def test_component_ir_sources(
        self, thai_residential_small: dict
    ) -> None:
        """Components must use brief, template, and default sources."""
        comp = thai_residential_small["expected_cair"]["component_ir"]
        sources = {c["source"] for c in comp["components"]}
        for expected in ("brief", "template", "default"):
            assert expected in sources, f"Missing source: {expected}"

    def test_component_ir_confidences(
        self, thai_residential_small: dict
    ) -> None:
        """All components must have valid confidence levels."""
        comp = thai_residential_small["expected_cair"]["component_ir"]
        valid = {"high", "medium", "low"}
        for c in comp["components"]:
            assert c["confidence"] in valid, (
                f"Component {c['component_id']} has invalid "
                f"confidence: {c['confidence']}"
            )

    # ── Load IR ─────────────────────────────────────────────────────────

    def test_load_ir_has_loads(
        self, thai_residential_small: dict
    ) -> None:
        """Load IR must contain loads and circuits."""
        load_ir = thai_residential_small["expected_cair"]["load_ir"]
        assert len(load_ir["loads"]) > 0
        assert len(load_ir["circuits"]) > 0

    def test_load_ir_has_summary(
        self, thai_residential_small: dict
    ) -> None:
        """Load IR must have a summary with positive total demand."""
        load_ir = thai_residential_small["expected_cair"]["load_ir"]
        assert "summary" in load_ir
        assert load_ir["summary"]["total_demand_w"] > 0

    def test_load_ir_circuit_ids_valid(
        self, thai_residential_small: dict
    ) -> None:
        """Every circuit references valid connected load IDs."""
        load_ir = thai_residential_small["expected_cair"]["load_ir"]
        load_ids = {l["load_id"] for l in load_ir["loads"]}
        for circuit in load_ir["circuits"]:
            for lid in circuit["connected_load_ids"]:
                assert lid in load_ids, (
                    f"Circuit {circuit['circuit_id']} references "
                    f"unknown load {lid}"
                )

    def test_load_ir_demand_factors_valid(
        self, thai_residential_small: dict
    ) -> None:
        """All demand factors must be between 0 and 1."""
        load_ir = thai_residential_small["expected_cair"]["load_ir"]
        for load in load_ir["loads"]:
            assert 0.0 < load["demand_factor"] <= 1.0, (
                f"Load {load['load_id']} has invalid demand factor: "
                f"{load['demand_factor']}"
            )

    def test_load_ir_audit_trail(
        self, thai_residential_small: dict
    ) -> None:
        """Load IR must have an audit trail with assumptions."""
        load_ir = thai_residential_small["expected_cair"]["load_ir"]
        assert load_ir["audit_trail"] is not None
        assert len(load_ir["audit_trail"]["assumptions"]) > 0

    # ── BOQ IR ──────────────────────────────────────────────────────────

    def test_boq_ir_has_items(
        self, thai_residential_small: dict
    ) -> None:
        """BOQ IR must contain items."""
        boq = thai_residential_small["expected_cair"]["boq_ir"]
        assert len(boq["items"]) > 0

    def test_boq_ir_section_totals_match(
        self, thai_residential_small: dict
    ) -> None:
        """BOQ section_total must match sum of item total_price_thb."""
        boq = thai_residential_small["expected_cair"]["boq_ir"]
        # section_totals stored as list of [section, total] pairs (immutable tuple representation)
        section_totals_map: dict[str, float] = {
            pair[0]: pair[1] for pair in boq["section_totals"]
        }
        calculated_totals: dict[str, float] = {}
        for item in boq["items"]:
            section = item["section"]
            calculated_totals[section] = (
                calculated_totals.get(section, 0.0) + item["total_price_thb"]
            )
        for section, total in calculated_totals.items():
            assert section in section_totals_map, (
                f"Section {section} missing from section_totals"
            )
            assert abs(section_totals_map[section] - total) < 0.02, (
                f"BOQ section {section} total mismatch: "
                f"{section_totals_map[section]} vs calculated {total}"
            )

    def test_boq_ir_grand_total_matches(
        self, thai_residential_small: dict
    ) -> None:
        """BOQ grand_total_thb must match sum of section_totals."""
        boq = thai_residential_small["expected_cair"]["boq_ir"]
        section_totals_map: dict[str, float] = {
            pair[0]: pair[1] for pair in boq["section_totals"]
        }
        calculated_grand = sum(section_totals_map.values())
        assert abs(boq["grand_total_thb"] - calculated_grand) < 0.02, (
            f"BOQ grand total mismatch: "
            f"{boq['grand_total_thb']} vs calculated {calculated_grand}"
        )

    def test_boq_ir_all_items_have_fields(
        self, thai_residential_small: dict
    ) -> None:
        """Every BOQ item must have required fields."""
        boq = thai_residential_small["expected_cair"]["boq_ir"]
        required = [
            "item_id",
            "section",
            "description_th",
            "description_en",
            "unit",
            "quantity",
            "unit_price_thb",
            "total_price_thb",
            "discipline",
        ]
        for item in boq["items"]:
            for field in required:
                assert field in item, (
                    f"BOQ item {item.get('item_id', '?')} "
                    f"missing field: {field}"
                )

    def test_boq_ir_total_price_correct(
        self, thai_residential_small: dict
    ) -> None:
        """Every BOQ item total_price_thb must be quantity * unit_price_thb
        (within floating-point tolerance)."""
        boq = thai_residential_small["expected_cair"]["boq_ir"]
        for item in boq["items"]:
            expected = item["quantity"] * item["unit_price_thb"]
            assert abs(item["total_price_thb"] - expected) < 0.02, (
                f"BOQ item {item['item_id']} total_price_thb mismatch: "
                f"{item['total_price_thb']} vs {expected}"
            )

    # ── Engineering IR ──────────────────────────────────────────────────

    def test_engineering_ir_floor_to_floor(
        self, thai_residential_small: dict
    ) -> None:
        """Floor-to-floor must be 3.0m."""
        eng = thai_residential_small["expected_cair"]["engineering_ir"]
        assert eng["floor_to_floor_m"] == 3.0

    def test_engineering_ir_ceiling_height(
        self, thai_residential_small: dict
    ) -> None:
        """Ceiling height must be 2.7m."""
        eng = thai_residential_small["expected_cair"]["engineering_ir"]
        assert eng["ceiling_height_m"] == 2.7

    def test_engineering_ir_wall_thickness(
        self, thai_residential_small: dict
    ) -> None:
        """Exterior wall 200mm, interior wall 100mm."""
        eng = thai_residential_small["expected_cair"]["engineering_ir"]
        assert eng["wall_exterior_mm"] == 200
        assert eng["wall_interior_mm"] == 100

    # ── Cross-field integrity ───────────────────────────────────────────

    def test_cross_field_floor_count_matches(
        self, thai_residential_small: dict
    ) -> None:
        """Extraction floor_count, spatial floor count, and engineering
        building height must be consistent."""
        cair = thai_residential_small["expected_cair"]
        extraction = thai_residential_small["expected_extraction"]
        floor_count_spatial = len(cair["spatial_ir"]["floors"])
        assert extraction["program"]["floor_count"] == floor_count_spatial
        assert cair["engineering_ir"]["floor_to_floor_m"] * floor_count_spatial == pytest.approx(
            cair["engineering_ir"]["building_height_m"]
        )

    def test_cross_field_component_room_refs(
        self, thai_residential_small: dict
    ) -> None:
        """Every component must reference a room that actually exists."""
        cair = thai_residential_small["expected_cair"]
        existing_room_ids = {
            room["room_id"]
            for floor in cair["spatial_ir"]["floors"]
            for room in floor["rooms"]
        }
        existing_room_ids.add("")  # Allow empty string for building-level components
        for comp in cair["component_ir"]["components"]:
            assert comp["room_id"] in existing_room_ids, (
                f"Component {comp['component_id']} references unknown "
                f"room_id: {comp['room_id']}"
            )

    def test_cross_field_load_room_refs(
        self, thai_residential_small: dict
    ) -> None:
        """Every load must reference a room that actually exists."""
        cair = thai_residential_small["expected_cair"]
        existing_room_ids = {
            room["room_id"]
            for floor in cair["spatial_ir"]["floors"]
            for room in floor["rooms"]
        }
        for load in cair["load_ir"]["loads"]:
            assert load["room_id"] in existing_room_ids, (
                f"Load {load['load_id']} references unknown "
                f"room_id: {load['room_id']}"
            )

    def test_cross_field_load_component_refs(
        self, thai_residential_small: dict
    ) -> None:
        """Every load must reference a component that actually exists,
        or component_id may be empty for aggregate loads."""
        cair = thai_residential_small["expected_cair"]
        existing_comp_ids = {
            c["component_id"] for c in cair["component_ir"]["components"]
        }
        for load in cair["load_ir"]["loads"]:
            if load["component_id"]:
                assert load["component_id"] in existing_comp_ids, (
                    f"Load {load['load_id']} references unknown "
                    f"component_id: {load['component_id']}"
                )


# ═══════════════════════════════════════════════════════════════════════════
# Golden Case Metrics — DXF/BIM/XLSX/PDF/BOQ
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.golden_full
class TestGoldenCaseMetrics:
    """Validate all metrics files for the first golden case."""

    def test_dxf_metrics(self, thai_residential_small: dict) -> None:
        """DXF metrics must have required fields and correct room count."""
        dxf = thai_residential_small["expected_dxf_metrics"]
        assert dxf["unit_insinits"] == 4
        assert len(dxf["layers"]) >= 4
        assert dxf["room_count"] == 9
        assert dxf["rooms_closed"] is True
        assert dxf["min_room_area_sqm"] == 4.0
        assert dxf["total_area_sqm"] == 92.0

    def test_bim_metrics(self, thai_residential_small: dict) -> None:
        """BIM metrics must have the correct room and component counts."""
        bim = thai_residential_small["expected_bim_metrics"]
        assert bim["total_rooms"] == 9
        assert bim["rooms_by_type"]["bedroom"] == 3
        assert bim["rooms_by_type"]["bathroom"] == 2
        assert bim["total_components"] == 68
        assert bim["orphan_components"] == 0

    def test_xlsx_metrics(self, thai_residential_small: dict) -> None:
        """XLSX metrics must have multiple sheets."""
        xlsx = thai_residential_small["expected_xlsx_metrics"]
        assert xlsx["sheet_count"] >= 3
        sheet_names = {s["name"] for s in xlsx["sheets"]}
        assert "BOQ Summary" in sheet_names or "BOQ" in xlsx["sheets"][0]["name"]

    def test_pdf_metrics(self, thai_residential_small: dict) -> None:
        """PDF metrics must have multiple pages."""
        pdf = thai_residential_small["expected_pdf_metrics"]
        assert pdf["page_count"] >= 3
        assert pdf["has_bookmarks"] is True

    def test_boq_metrics(self, thai_residential_small: dict) -> None:
        """BOQ metrics must match the CAIR BOQ grand total."""
        boq_metrics = thai_residential_small["expected_boq_metrics"]
        cair = thai_residential_small["expected_cair"]
        assert boq_metrics["grand_total_thb"] == cair["boq_ir"]["grand_total_thb"]
        assert boq_metrics["total_items"] == len(cair["boq_ir"]["items"])
        assert boq_metrics["budget_utilization_pct"] > 0
