"""
Unit tests for rcd_checker.py — RCD/RCBO safety checker functions.
"""

from __future__ import annotations

import pytest

from app.services.calculators.rcd_checker import (
    check_calculated_circuit_rcd,
    check_rcd_compliance,
    check_rcd_requirement,
    select_rcbo,
)


@pytest.mark.parametrize("label", ["", "MCB", "RCBO 100mA", "RCBO 30mA / 100mA", "RCBO 1,030mA"])
def test_invalid_planned_rcd_remains_visible_on_the_actual_circuit(label: str) -> None:
    result = check_calculated_circuit_rcd([
        {"circuit_id": "C-04", "requires_rcd": True, "rcd_type": label},
        {"circuit_id": "C-06", "requires_rcd": True, "rcd_type": "RCBO 30mA"},
    ])
    assert result["circuits_checked"] == 2
    assert result["compliance"]["compliant"] is False
    assert [row["circuit"] for row in result["compliance"]["violations"]] == ["C-04"]
    assert len(result["warnings"]) == 1 and "C-04" in result["warnings"][0]
    assert [row["status"] for row in result["circuit_checks"]] == ["FAIL", "PASS"]


def test_missing_calculated_circuits_cannot_approve_rcd() -> None:
    result = check_calculated_circuit_rcd([])
    assert result["circuits_checked"] == 0
    assert result["compliance"]["compliant"] is None
    assert result["compliance"]["summary"] == "NEEDS_EVIDENCE"
    assert result["warnings"]


class TestCheckRcdRequirement:
    """Tests for check_rcd_requirement function."""

    def test_bathroom_required(self) -> None:
        """Bathroom → RCD required 30mA."""
        result = check_rcd_requirement("bathroom", "general")
        assert result["required"] is True
        assert result["sensitivity_ma"] == 30

    def test_kitchen_required(self) -> None:
        """Kitchen → RCD required 30mA."""
        result = check_rcd_requirement("kitchen", "general")
        assert result["required"] is True
        assert result["sensitivity_ma"] == 30

    def test_outdoor_required(self) -> None:
        """Outdoor → RCD required 30mA."""
        result = check_rcd_requirement("outdoor", "general")
        assert result["required"] is True

    def test_laundry_required(self) -> None:
        """Laundry → RCD required 30mA."""
        result = check_rcd_requirement("laundry", "general")
        assert result["required"] is True

    def test_swimming_pool_required(self) -> None:
        """Swimming pool → RCD required 30mA."""
        result = check_rcd_requirement("swimming_pool", "general")
        assert result["required"] is True

    def test_bedroom_optional(self) -> None:
        """Bedroom, lighting → RCD optional."""
        result = check_rcd_requirement("bedroom", "lighting")
        assert result["required"] is False
        assert result["sensitivity_ma"] == 30

    def test_living_room_optional(self) -> None:
        """Living room → RCD optional."""
        result = check_rcd_requirement("living_room", "general")
        assert result["required"] is False

    def test_garage_recommended(self) -> None:
        """Garage → RCD recommended."""
        result = check_rcd_requirement("garage", "general")
        assert result["required"] is False
        assert "recommends" in result["reason"]

    def test_empty_room_type_raises(self) -> None:
        """Empty room type raises ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            check_rcd_requirement("", "general")

    def test_empty_circuit_type_raises(self) -> None:
        """Empty circuit type raises ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            check_rcd_requirement("bathroom", "")


class TestSelectRcbo:
    """Tests for select_rcbo function."""

    def test_20a_30ma(self) -> None:
        """20A, 30mA, 1-pole → RCBO 20A/30mA."""
        result = select_rcbo(20.0, sensitivity_ma=30, poles=1)
        assert result["rating_a"] == 20.0
        assert result["sensitivity_ma"] == 30
        assert result["poles"] == 1
        assert "20A" in result["type_description"]

    def test_rounds_up_rating(self) -> None:
        """22A → rounds up to 25A."""
        result = select_rcbo(22.0, sensitivity_ma=30)
        assert result["rating_a"] == 25.0

    def test_10ma_sensitivity(self) -> None:
        """10mA sensitivity."""
        result = select_rcbo(16.0, sensitivity_ma=10)
        assert result["sensitivity_ma"] == 10

    def test_2_pole(self) -> None:
        """2-pole RCBO."""
        result = select_rcbo(32.0, sensitivity_ma=30, poles=2)
        assert result["poles"] == 2
        assert "2-pole" in result["type_description"]

    def test_invalid_sensitivity_raises(self) -> None:
        """Invalid sensitivity raises ValueError."""
        with pytest.raises(ValueError, match="not standard"):
            select_rcbo(20.0, sensitivity_ma=50)

    def test_invalid_poles_raises(self) -> None:
        """Invalid poles raises ValueError."""
        with pytest.raises(ValueError, match="Poles must be 1 or 2"):
            select_rcbo(20.0, poles=3)

    def test_negative_rating_raises(self) -> None:
        """Negative rating raises ValueError."""
        with pytest.raises(ValueError, match="must be non-negative"):
            select_rcbo(-10.0)


class TestCheckRcdCompliance:
    """Tests for check_rcd_compliance function."""

    def test_bathroom_without_rcd(self) -> None:
        """Bathroom without RCD → violation."""
        circuits = [
            {"name": "Bathroom Power", "room_type": "bathroom",
             "circuit_type": "general", "has_rcd": False},
        ]
        result = check_rcd_compliance(circuits)
        assert result["compliant"] is False
        assert len(result["violations"]) == 1
        assert result["violations"][0]["circuit"] == "Bathroom Power"
        assert result["summary"] == "Non-compliant"

    def test_bathroom_with_rcd(self) -> None:
        """Bathroom with RCD → compliant."""
        circuits = [
            {"name": "Bathroom Power", "room_type": "bathroom",
             "circuit_type": "general", "has_rcd": True},
        ]
        result = check_rcd_compliance(circuits)
        assert result["compliant"] is True
        assert len(result["violations"]) == 0
        assert result["summary"] == "Compliant"

    def test_mixed_circuits(self) -> None:
        """Mixed circuits → partial compliance."""
        circuits = [
            {"name": "Bathroom Power", "room_type": "bathroom",
             "circuit_type": "general", "has_rcd": False},
            {"name": "Bedroom Power", "room_type": "bedroom",
             "circuit_type": "general", "has_rcd": False},
            {"name": "Kitchen Power", "room_type": "kitchen",
             "circuit_type": "general", "has_rcd": False},
        ]
        result = check_rcd_compliance(circuits)
        assert result["compliant"] is False
        assert len(result["violations"]) == 2  # bathroom + kitchen
        assert result["summary"] == "Partial"

    def test_all_compliant(self) -> None:
        """All circuits with RCD where required → compliant."""
        circuits = [
            {"name": "Bathroom Power", "room_type": "bathroom",
             "circuit_type": "general", "has_rcd": True},
            {"name": "Kitchen Power", "room_type": "kitchen",
             "circuit_type": "general", "has_rcd": True},
            {"name": "Bedroom Power", "room_type": "bedroom",
             "circuit_type": "general", "has_rcd": False},
        ]
        result = check_rcd_compliance(circuits)
        assert result["compliant"] is True

    def test_empty_circuits_raises(self) -> None:
        """Empty circuits list raises ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            check_rcd_compliance([])

    def test_missing_room_type_raises(self) -> None:
        """Circuit missing room_type raises ValueError."""
        with pytest.raises(ValueError, match="missing 'room_type'"):
            check_rcd_compliance([
                {"name": "Test", "circuit_type": "general", "has_rcd": False},
            ])

    def test_non_bool_has_rcd_raises(self) -> None:
        """Non-boolean has_rcd raises ValueError."""
        with pytest.raises(ValueError, match="must be boolean"):
            check_rcd_compliance([
                {"name": "Test", "room_type": "bathroom",
                 "circuit_type": "general", "has_rcd": "yes"},
            ])
