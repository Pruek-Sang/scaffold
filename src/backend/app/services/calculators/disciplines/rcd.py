"""Residual current protection review for calculated circuits."""
from __future__ import annotations

from typing import Any


def _calc_rcd(spec: dict[str, Any], electrical: dict[str, Any]) -> dict[str, Any]:
    """Check planned protection on the same circuit rows consumed by SLD."""
    from app.services.calculators.rcd_checker import check_calculated_circuit_rcd

    result = check_calculated_circuit_rcd(electrical.get("circuits", []))
    if spec.get("rcd_installed") is False:
        result["warnings"].append("Existing installation was reported without RCD. Circuit assignments are design only.")
    return result
