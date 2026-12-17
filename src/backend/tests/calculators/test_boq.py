"""
Unit tests for boq.py — Bill of Quantities.
"""

from __future__ import annotations

import pytest

from app.services.calculators.boq import (
    concrete_volume,
    line_total,
    paint_quantity,
    pipe_boq,
    qty_from_area,
    qty_from_length,
    rebar_weight,
    wire_boq,
)


class TestQtyFromLength:
    """Tests for qty_from_length function."""

    def test_standard_waste(self) -> None:
        """10 m × 1.10 = 11.0 m."""
        assert qty_from_length(10.0) == 11.0

    def test_custom_waste(self) -> None:
        """10 m × 1.05 = 10.5 m."""
        assert qty_from_length(10.0, waste_factor=1.05) == 10.5

    def test_no_waste(self) -> None:
        """Waste factor = 1.0."""
        assert qty_from_length(10.0, waste_factor=1.0) == 10.0

    def test_negative_length_raises(self) -> None:
        """Negative length raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            qty_from_length(-5.0)

    def test_waste_below_one_raises(self) -> None:
        """Waste < 1 raises."""
        with pytest.raises(ValueError, match="must be >= 1.0"):
            qty_from_length(10.0, waste_factor=0.9)


class TestQtyFromArea:
    """Tests for qty_from_area function."""

    def test_standard_waste(self) -> None:
        """20 m² × 1.05 = 21.0 m²."""
        assert qty_from_area(20.0) == 21.0

    def test_custom_waste(self) -> None:
        """20 m² × 1.10 = 22.0 m²."""
        assert qty_from_area(20.0, waste_factor=1.10) == 22.0

    def test_negative_area_raises(self) -> None:
        """Negative area raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            qty_from_area(-5.0)


class TestPipeBOQ:
    """Tests for pipe_boq function."""

    def test_three_segments(self) -> None:
        """5 + 3 + 2 = 10 × 1.10 = 11.0 m."""
        assert pipe_boq([5.0, 3.0, 2.0]) == 11.0

    def test_custom_waste(self) -> None:
        """5 + 5 = 10 × 1.05 = 10.5 m."""
        assert pipe_boq([5.0, 5.0], waste_factor=1.05) == 10.5

    def test_empty_list_raises(self) -> None:
        """Empty list raises."""
        with pytest.raises(ValueError, match="must not be empty"):
            pipe_boq([])

    def test_negative_segment_raises(self) -> None:
        """Negative segment raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            pipe_boq([5.0, -3.0])


class TestWireBOQ:
    """Tests for wire_boq function."""

    def test_single_circuit(self) -> None:
        """10 m × 3 conductors = 30 × 1.10 = 33 m."""
        result = wire_boq([
            {"route_length_m": 10.0, "conductor_count": 3},
        ])
        assert result == 33.0

    def test_multiple_circuits(self) -> None:
        """Circuit 1: 10 × 2 = 20, Circuit 2: 15 × 3 = 45 → total 65 × 1.10 = 71.5."""
        result = wire_boq([
            {"route_length_m": 10.0, "conductor_count": 2},
            {"route_length_m": 15.0, "conductor_count": 3},
        ])
        assert result == 71.5

    def test_empty_list_raises(self) -> None:
        """Empty list raises."""
        with pytest.raises(ValueError, match="must not be empty"):
            wire_boq([])

    def test_invalid_conductor_count_raises(self) -> None:
        """Conductor count < 1 raises."""
        with pytest.raises(ValueError, match="must be >= 1"):
            wire_boq([{"route_length_m": 10.0, "conductor_count": 0}])


class TestConcreteVolume:
    """Tests for concrete_volume function."""

    def test_slab(self) -> None:
        """1.0 × 0.15 × 50 = 7.5 m³."""
        assert concrete_volume(1.0, 0.15, 50.0) == 7.5

    def test_beam(self) -> None:
        """0.2 × 0.3 × 4.0 = 0.24 m³."""
        assert concrete_volume(0.2, 0.3, 4.0) == 0.24

    def test_negative_dimension_raises(self) -> None:
        """Negative width raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            concrete_volume(-1.0, 0.3, 4.0)


class TestRebarWeight:
    """Tests for rebar_weight function."""

    def test_db12_10m(self) -> None:
        """10 m × (12² / 162) = 10 × 0.8889 = 8.89 kg."""
        w = rebar_weight(10.0, 12.0)
        assert w == pytest.approx(8.89, rel=1e-2)

    def test_db16_1m(self) -> None:
        """1 m × (16² / 162) = 256/162 = 1.58 kg."""
        w = rebar_weight(1.0, 16.0)
        assert w == pytest.approx(1.58, rel=1e-2)

    def test_zero_length(self) -> None:
        """Zero length → zero weight."""
        assert rebar_weight(0.0, 12.0) == 0.0

    def test_negative_length_raises(self) -> None:
        """Negative length raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            rebar_weight(-1.0, 12.0)

    def test_zero_diameter_raises(self) -> None:
        """Zero diameter raises."""
        with pytest.raises(ValueError, match="must be positive"):
            rebar_weight(10.0, 0.0)


class TestPaintQuantity:
    """Tests for paint_quantity function."""

    def test_standard(self) -> None:
        """50 m² × 2 coats / 10 = 10 L."""
        assert paint_quantity(50.0) == 10.0

    def test_single_coat(self) -> None:
        """50 m² × 1 coat / 10 = 5 L."""
        assert paint_quantity(50.0, coat_count=1) == 5.0

    def test_custom_coverage(self) -> None:
        """50 m² × 2 / 8 = 12.5 L."""
        assert paint_quantity(50.0, coverage_m2_per_liter=8.0) == 12.5

    def test_negative_area_raises(self) -> None:
        """Negative area raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            paint_quantity(-10.0)


class TestLineTotal:
    """Tests for line_total function."""

    def test_simple(self) -> None:
        """10 units × 500 = 5000."""
        assert line_total(10.0, 500.0) == 5000.0

    def test_negative_quantity_raises(self) -> None:
        """Negative quantity raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            line_total(-5.0, 100.0)

    def test_negative_price_raises(self) -> None:
        """Negative price raises."""
        with pytest.raises(ValueError, match="must be non-negative"):
            line_total(5.0, -100.0)

    def test_zero_quantity(self) -> None:
        """Zero quantity → zero total."""
        assert line_total(0.0, 100.0) == 0.0


def test_cp5_rebar_db12_moc_ton_to_kg_trace_and_unpriced_stays_null() -> None:
    from decimal import Decimal

    from app.services.calculators.boq_price_trace import (
        ConversionRule,
        SourceRateRecord,
        price_quantity_line,
    )

    moc_db12 = SourceRateRecord(
        source_code="0401020203000000",
        description="Deformed bar SD40 DB12",
        purchase_unit="ton",
        purchase_unit_price_thb=Decimal("22300.00"),
        status="PROVISIONAL",
        vat_basis="excl_vat",
        includes_labor=False,
        supplier="MOC CSI 2026-Q2",
        captured_date="2026-04-01",
        region="Bangkok",
        spec_attributes={"grade": "SD40", "diameter_mm": 12},
    )
    traced = price_quantity_line(
        catalog_code="CIV-REBAR-SD40-DB12",
        quantity_evidence_id="boq.civil_v2.rebar.SD40.12",
        installed_quantity=Decimal("1384.25"),
        installed_unit="kg",
        required_spec={"grade": "SD40", "diameter_mm": 12},
        candidate=moc_db12,
        conversion=ConversionRule(
            from_unit="ton",
            to_unit="kg",
            units_per_purchase=Decimal("1000"),
            basis="linear_pro_rata",
            formula_ref="si_ton_to_kg/1",
        ),
    )
    assert traced["source_code"] == "0401020203000000"
    assert Decimal(traced["unit_price_thb"]) == Decimal("22.30")
    assert Decimal(traced["exact_extended_thb"]) == Decimal("30868.775")
    assert traced["extended_thb"] == "30868.78"
    assert traced["status"] == "PROVISIONAL"
    assert traced["includes_labor"] is False
    assert set(traced["excludes"]) == {"labor", "waste_factor", "factor_f", "vat"}

    # Unpriced items must remain null (never coerced to 0)
    pending = price_quantity_line(
        catalog_code="ELEC-AC-UNIT",
        quantity_evidence_id="boq.hvac.ac.01",
        installed_quantity=Decimal("2"),
        installed_unit="each",
        required_spec={"btu": 12000},
        candidate=None,
    )
    assert pending["status"] == "UNPRICED"
    assert pending["unit_price_thb"] is None
    assert pending["extended_thb"] is None


def test_cp5_ppr_conversion_basis_and_spec_mismatch_guards() -> None:
    from decimal import Decimal

    from app.services.calculators.boq_price_trace import (
        ConversionRule,
        PriceGovernanceError,
        SourceRateRecord,
        price_quantity_line,
    )

    ppr_pn10_25 = SourceRateRecord(
        source_code="0523010100100000",
        description="PPR Pipe PN10 SDR11 25mm x 4m",
        purchase_unit="stick",
        purchase_unit_price_thb=Decimal("211.60"),
        status="PROVISIONAL",
        vat_basis="excl_vat",
        includes_labor=False,
        supplier="MOC CSI 2026-Q2",
        captured_date="2026-04-01",
        region="Bangkok",
        spec_attributes={"material": "PPR", "pn": "PN10", "dn_mm": 25},
    )
    linear = price_quantity_line(
        catalog_code="SAN-PPR-25-PN10",
        quantity_evidence_id="boq.sanitary.ppr.25",
        installed_quantity=Decimal("6"),
        installed_unit="m",
        required_spec={"material": "PPR", "pn": "PN10", "dn_mm": 25},
        candidate=ppr_pn10_25,
        conversion=ConversionRule(
            from_unit="stick", to_unit="m", units_per_purchase=Decimal("4"), basis="linear_pro_rata"
        ),
    )
    assert Decimal(linear["unit_price_thb"]) == Decimal("52.90")
    assert linear["extended_thb"] == "317.40"

    whole = price_quantity_line(
        catalog_code="SAN-PPR-25-PN10",
        quantity_evidence_id="boq.sanitary.ppr.25",
        installed_quantity=Decimal("6"),
        installed_unit="m",
        required_spec={"material": "PPR", "pn": "PN10", "dn_mm": 25},
        candidate=ppr_pn10_25,
        conversion=ConversionRule(
            from_unit="stick", to_unit="m", units_per_purchase=Decimal("4"), basis="whole_purchase_unit"
        ),
    )
    assert whole["purchase_quantity"] == "2"
    assert whole["extended_thb"] == "423.20"

    # Reject PN20 or 20mm mismatch
    with pytest.raises(PriceGovernanceError, match="SPEC_MISMATCH"):
        price_quantity_line(
            catalog_code="SAN-PPR-25-PN20",
            quantity_evidence_id="boq.sanitary.ppr.25.pn20",
            installed_quantity=Decimal("6"),
            installed_unit="m",
            required_spec={"material": "PPR", "pn": "PN20", "dn_mm": 25},
            candidate=ppr_pn10_25,
            conversion=ConversionRule(from_unit="stick", to_unit="m", units_per_purchase=Decimal("4")),
        )

    # Reject ELEC-THW-25 (2.5 mm2) matching MOC 2002020300700000 (25 mm2)
    moc_thw_25mm2 = SourceRateRecord(
        source_code="2002020300700000",
        description="THW 1x25 sq.mm 100m roll",
        purchase_unit="roll",
        purchase_unit_price_thb=Decimal("13117.60"),
        status="PROVISIONAL",
        vat_basis="excl_vat",
        includes_labor=False,
        supplier="MOC CSI 2026-Q2",
        captured_date="2026-04-01",
        region="Bangkok",
        spec_attributes={"conductor": "THW", "cross_section_mm2": Decimal("25")},
    )
    with pytest.raises(PriceGovernanceError, match="SPEC_MISMATCH"):
        price_quantity_line(
            catalog_code="ELEC-THW-25",
            quantity_evidence_id="boq.electrical.cable.C-01",
            installed_quantity=Decimal("46.66"),
            installed_unit="m",
            required_spec={"conductor": "THW", "cross_section_mm2": Decimal("2.5")},
            candidate=moc_thw_25mm2,
            conversion=ConversionRule(from_unit="roll", to_unit="m", units_per_purchase=Decimal("100")),
        )


def test_cp5_rejects_unverified_missing_vat_and_labor_or_factor_f_double_count() -> None:
    from decimal import Decimal

    from app.services.calculators.boq_price_trace import (
        PriceGovernanceError,
        SourceRateRecord,
        price_quantity_line,
    )

    unverified = SourceRateRecord(
        source_code="0523010100100000",
        description="Raw seed unverified",
        purchase_unit="m",
        purchase_unit_price_thb=Decimal("52.90"),
        status="unverified",
        vat_basis="excl_vat",
        includes_labor=False,
        supplier="seed_v2",
        captured_date="2026-04-01",
        region="Bangkok",
        spec_attributes={"dn_mm": 25},
    )
    with pytest.raises(PriceGovernanceError, match="UNVERIFIED_PRICE_SOURCE"):
        price_quantity_line(
            catalog_code="SAN-PPR-25-PN10",
            quantity_evidence_id="boq.1",
            installed_quantity=Decimal("6"),
            installed_unit="m",
            required_spec={"dn_mm": 25},
            candidate=unverified,
        )

    missing_vat = SourceRateRecord(
        source_code="0401020203000000",
        description="No VAT basis",
        purchase_unit="kg",
        purchase_unit_price_thb=Decimal("22.30"),
        status="PROVISIONAL",
        vat_basis=None,
        includes_labor=False,
        supplier="MOC",
        captured_date="2026-04-01",
        region="Bangkok",
        spec_attributes={"grade": "SD40"},
    )
    with pytest.raises(PriceGovernanceError, match="MISSING_VAT_BASIS"):
        price_quantity_line(
            catalog_code="CIV-REBAR-SD40-DB12",
            quantity_evidence_id="boq.2",
            installed_quantity=Decimal("100"),
            installed_unit="kg",
            required_spec={"grade": "SD40"},
            candidate=missing_vat,
        )

    # Turnkey / combined rate (concrete 240 ksc incl. labor) rejects extra labor or Factor F
    conc_240 = SourceRateRecord(
        source_code="CIV-STRUCTURAL-CONCRETE-240-CYLINDER",
        description="Concrete 240 ksc cylinder incl labor",
        purchase_unit="m3",
        purchase_unit_price_thb=Decimal("3029.00"),
        status="PROVISIONAL",
        vat_basis="excl_vat",
        includes_labor=True,
        supplier="Phase28H PR4",
        captured_date="2026-03-01",
        region="Bangkok",
        spec_attributes={"fc_ksc": 240, "specimen": "cylinder"},
    )
    with pytest.raises(PriceGovernanceError, match="LABOR_DOUBLE_COUNT"):
        price_quantity_line(
            catalog_code="CIV-STRUCTURAL-CONCRETE-240-CYLINDER",
            quantity_evidence_id="boq.civil_v2.concrete.footing",
            installed_quantity=Decimal("6.4684"),
            installed_unit="m3",
            required_spec={"fc_ksc": 240, "specimen": "cylinder"},
            candidate=conc_240,
            apply_extra_labor_thb=Decimal("522.00"),
        )
    with pytest.raises(PriceGovernanceError, match="FACTOR_F_ON_TURNKEY"):
        price_quantity_line(
            catalog_code="CIV-STRUCTURAL-CONCRETE-240-CYLINDER",
            quantity_evidence_id="boq.civil_v2.concrete.footing",
            installed_quantity=Decimal("6.4684"),
            installed_unit="m3",
            required_spec={"fc_ksc": 240, "specimen": "cylinder"},
            candidate=conc_240,
            apply_factor_f=Decimal("1.28"),
        )


def test_cp5_same_price_book_revision_comparison_isolates_quantity_delta() -> None:
    from app.services.calculators.boq_price_trace import (
        PriceGovernanceError,
        compare_boq_revisions_same_book,
    )

    book = "8ba21528-bc12-552f-b2cb-27df30cd45f3"
    base_lines = [
        {"quantity_evidence_id": "boq.wall.int", "extended_thb": "10000.00"},
        {"quantity_evidence_id": "boq.ac.01", "extended_thb": None},
    ]
    rev_lines = [
        {"quantity_evidence_id": "boq.wall.int", "extended_thb": "12500.00"},
        {"quantity_evidence_id": "boq.ac.01", "extended_thb": None},
    ]
    diff = compare_boq_revisions_same_book(
        baseline_price_book_id=book,
        revised_price_book_id=book,
        baseline_lines=base_lines,
        revised_lines=rev_lines,
    )
    assert diff["quantity_driven_delta_thb"] == "2500.00"
    assert diff["baseline_unpriced_ids"] == ["boq.ac.01"]
    assert diff["revised_unpriced_ids"] == ["boq.ac.01"]

    with pytest.raises(PriceGovernanceError, match="PRICE_BOOK_MISMATCH"):
        compare_boq_revisions_same_book(
            baseline_price_book_id=book,
            revised_price_book_id="00000000-0000-0000-0000-000000000001",
            baseline_lines=base_lines,
            revised_lines=rev_lines,
        )
