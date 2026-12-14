"""House calculation model and its stable dictionary contract for design runs."""
from __future__ import annotations

from typing import Any


class HouseCalculationResult:
    """Aggregated result from all discipline calculations."""

    def __init__(self) -> None:
        self.architecture: dict[str, Any] = {}
        self.electrical: dict[str, Any] = {}
        self.civil: dict[str, Any] = {}
        self.sanitary: dict[str, Any] = {}
        self.solar: dict[str, Any] = {}
        self.boq: dict[str, Any] = {}
        self.hvac: dict[str, Any] = {}
        self.earthing: dict[str, Any] = {}
        self.rcd_compliance: dict[str, Any] = {}
        self.warnings: list[str] = []
        self.errors: list[dict[str, str]] = []
        self.duration_ms: int = 0
        self.discipline_count: int = 0
        self.discipline_results: dict[str, str] = {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "architecture": self.architecture,
            "electrical": self.electrical,
            "civil": self.civil,
            "sanitary": self.sanitary,
            "solar": self.solar,
            "boq": self.boq,
            "hvac": self.hvac,
            "earthing": self.earthing,
            "rcd_compliance": self.rcd_compliance,
            "warnings": self.warnings,
            "errors": self.errors,
            "duration_ms": self.duration_ms,
            "discipline_count": self.discipline_count,
            "discipline_results": self.discipline_results,
        }
