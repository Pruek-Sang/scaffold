"""
RCD / RCBO Safety Checker
==========================
Residual Current Device (RCD) and RCBO selection and compliance checking
per Thai electrical standards.

Formulas from วสท. 2001-56 §4.5 and มอก. 11.
อ้างอิง: วสท. 2001-56 §4.5, มอก. 11
"""

from __future__ import annotations

import logging
import re
from typing import Any

from app.services.calculators.constants import MCB_RATINGS, RCD_SENSITIVITIES

logger = logging.getLogger("scaffold.calculators.rcd_checker")


def is_integral_rcbo(protection: str) -> bool:
    """Identify the named device family independently of its sensitivity check."""
    return protection.upper().split(maxsplit=1)[:1] == ["RCBO"]

# ── RCD requirement by room type ─────────────────────────────────────────────
# อ้างอิง: วสท. 2001-56 §4.5, มอก. 11
RCD_REQUIRED_ROOMS: set[str] = {
    "bathroom",
    "kitchen",
    "outdoor",
    "laundry",
    "swimming_pool",
}
RCD_RECOMMENDED_ROOMS: set[str] = {"garage", "workshop"}
RCD_OPTIONAL_ROOMS: set[str] = {"bedroom", "living_room", "corridor"}
RESIDENTIAL_RCD_LIMIT_MA = 30


def check_rcd_requirement(
    room_type: str,
    circuit_type: str = "general",
) -> dict:
    """Check if RCD protection is required for a room/circuit.

    Regulations:
      - RCD required (30mA): bathroom, kitchen, outdoor, laundry, swimming_pool
      - RCD recommended (30mA): garage, workshop
      - RCD optional: bedroom, living_room, corridor

    Args:
        room_type: Room type identifier. Must not be empty.
        circuit_type: Circuit type (e.g., "general", "lighting", "power").
            Default "general".

    Returns:
        Dict with keys:
        - required: True if RCD is mandatory
        - sensitivity_ma: Recommended sensitivity in mA
        - room_type: Room type evaluated
        - circuit_type: Circuit type evaluated
        - reason: Human-readable reason for the determination

    Raises:
        ValueError: If room_type is empty.

    อ้างอิง: วสท. 2001-56 §4.5
    """
    if not room_type:
        raise ValueError("Room type must not be empty")
    if not circuit_type:
        raise ValueError("Circuit type must not be empty")

    room_lower = room_type.lower()
    circuit_type.lower()

    # Special cases
    # Lighting circuits in wet areas still need RCD
    if room_lower in RCD_REQUIRED_ROOMS:
        return {
            "required": True,
            "sensitivity_ma": RESIDENTIAL_RCD_LIMIT_MA,
            "room_type": room_type,
            "circuit_type": circuit_type,
            "reason": (
                f"วสท. 2001-56 §4.5 requires 30mA RCD for {room_type} "
                f"circuits ({circuit_type}) due to wet/damp location"
            ),
        }

    if room_lower in RCD_RECOMMENDED_ROOMS:
        return {
            "required": False,
            "sensitivity_ma": 30,
            "room_type": room_type,
            "circuit_type": circuit_type,
            "reason": (
                f"วสท. 2001-56 §4.5 recommends 30mA RCD for {room_type} "
                f"({circuit_type}) — good practice"
            ),
        }

    if room_lower in RCD_OPTIONAL_ROOMS:
        return {
            "required": False,
            "sensitivity_ma": 30,
            "room_type": room_type,
            "circuit_type": circuit_type,
            "reason": (
                f"RCD is optional for {room_type} ({circuit_type}) "
                f"per วสท. 2001-56 §4.5"
            ),
        }

    # Unknown room type — default to not required
    return {
        "required": False,
        "sensitivity_ma": 30,
        "room_type": room_type,
        "circuit_type": circuit_type,
        "reason": (
            f"Room type '{room_type}' not specifically listed in "
            f"วสท. 2001-56 §4.5 — RCD not required by default"
        ),
    }


def select_rcbo(
    rating_a: float,
    sensitivity_ma: int = 30,
    poles: int = 1,
) -> dict:
    """Select an RCBO (MCB + RCD combined) for a circuit.

    Standard RCBO ratings (A): 6, 10, 16, 20, 25, 32, 40, 50, 63
    Standard sensitivities (mA): 10, 30, 100, 300

    Args:
        rating_a: Required current rating in amperes. Must be non-negative.
        sensitivity_ma: RCD sensitivity in mA. Must be in RCD_SENSITIVITIES.
            Default 30.
        poles: Number of poles (1 or 2). Default 1.

    Returns:
        Dict with keys:
        - rating_a: Selected RCBO rating in A (rounded up to standard)
        - sensitivity_ma: Sensitivity selected in mA
        - poles: Number of poles
        - type_description: Human-readable RCBO description

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. 2001-56, มอก. 11
    """
    if rating_a < 0:
        raise ValueError(f"Rating must be non-negative, got {rating_a}")
    if sensitivity_ma not in RCD_SENSITIVITIES:
        raise ValueError(
            f"Sensitivity {sensitivity_ma} mA not standard. "
            f"Valid: {RCD_SENSITIVITIES}"
        )
    if poles not in (1, 2):
        raise ValueError(f"Poles must be 1 or 2, got {poles}")

    rating_a_float = float(rating_a)

    # Round up to nearest standard MCB rating
    selected_rating = max(MCB_RATINGS)  # default to largest
    for r in MCB_RATINGS:
        if r >= rating_a_float:
            selected_rating = r
            break

    # Zero rating → smallest
    if rating_a_float == 0.0:
        selected_rating = MCB_RATINGS[0]

    # Warn if requested rating exceeds largest standard
    max_rating = max(MCB_RATINGS)
    if rating_a_float > max_rating:
        logger.warning(
            "Requested RCBO rating %s A exceeds largest standard %s A — "
            "engineer review required for custom solution",
            rating_a_float,
            max_rating,
        )

    pole_str = f"{poles}-pole"
    type_description = (
        f"RCBO {selected_rating:.0f}A/{sensitivity_ma}mA, "
        f"{pole_str}, 230V, Type AC"
    )

    return {
        "rating_a": selected_rating,
        "sensitivity_ma": sensitivity_ma,
        "poles": poles,
        "type_description": type_description,
    }


def check_rcd_compliance(circuits: list[dict]) -> dict:
    """Check RCD compliance for a list of circuits.

    Given a list of circuit dicts, evaluates each against วสท. requirements
    and produces a compliance report.

    Expected circuit dict format:
        {"name": str, "room_type": str, "circuit_type": str, "has_rcd": bool}

    Args:
        circuits: List of circuit dicts. Must not be empty.
            Each circuit must have keys: name, room_type, circuit_type, has_rcd.

    Returns:
        Dict with keys:
        - compliant: True if ALL circuits comply
        - violations: List of violation dicts [{circuit, reason, fix}]
        - summary: Compliant / Partial / Non-compliant

    Raises:
        ValueError: If circuits list is empty or any circuit is invalid.

    อ้างอิง: วสท. 2001-56 §4.5
    """
    if not circuits:
        raise ValueError("Circuits list must not be empty")

    violations: list[dict[str, str]] = []

    for i, circuit in enumerate(circuits):
        name = circuit.get("name", f"circuit_{i}")
        room_type = circuit.get("room_type", "")
        circuit_type = circuit.get("circuit_type", "general")
        has_rcd = circuit.get("has_rcd", False)

        # Validate all required keys exist
        if "name" not in circuit or not circuit["name"]:
            raise ValueError(
                f"Circuit at index {i} missing or empty 'name'"
            )
        if not room_type:
            raise ValueError(f"Circuit at index {i} missing 'room_type'")
        if "circuit_type" not in circuit or not circuit["circuit_type"]:
            raise ValueError(
                f"Circuit at index {i} missing or empty 'circuit_type'"
            )

        if not isinstance(has_rcd, bool):
            raise ValueError(
                f"Circuit at index {i} 'has_rcd' must be boolean"
            )

        requirement = check_rcd_requirement(room_type, circuit_type)

        if requirement["required"] and not has_rcd:
            violations.append({
                "circuit": name,
                "reason": (
                    f"RCD required for {room_type} ({circuit_type}) "
                    f"per วสท. 2001-56 §4.5"
                ),
                "fix": "Install 30mA RCD/RCBO",
            })
        elif requirement["required"] and has_rcd:
            # Required and present — good
            pass

    compliant = len(violations) == 0

    if compliant:
        summary = "Compliant"
    elif len(violations) < len(circuits):
        summary = "Partial"
    else:
        summary = "Non-compliant"

    return {
        "compliant": compliant,
        "violations": violations,
        "summary": summary,
    }


def check_calculated_circuit_rcd(circuits: list[dict[str, Any]]) -> dict[str, Any]:
    """Read one preliminary RCD assessment per calculated circuit."""
    circuit_ids = [row["circuit_id"] for row in circuits]
    if len(circuit_ids) != len(set(circuit_ids)):
        raise ValueError("RCD design assessment requires unique circuit IDs.")
    checks = []
    violations = []
    warnings = []
    if not circuits:
        warnings.append("RCD protection needs calculated circuit evidence.")
    for circuit in circuits:
        circuit_id = circuit["circuit_id"]
        required = bool(circuit["requires_rcd"])
        label = str(circuit.get("rcd_type") or "").strip()
        sensitivities = re.findall(r"(?<![\w.,])(\d+)\s*mA\b", label, flags=re.IGNORECASE)
        protection_type = re.match(r"^(?:RCBO|RCCB|RCD)\b", label, flags=re.IGNORECASE)
        sensitivity = int(sensitivities[0]) if protection_type and len(sensitivities) == 1 else None
        status = "NOT_REQUIRED"
        if required:
            valid = (
                sensitivity is not None
                and sensitivity in RCD_SENSITIVITIES
                and sensitivity <= RESIDENTIAL_RCD_LIMIT_MA
            )
            status = "PASS" if valid else "FAIL"
        checks.append({
            "circuit_id": circuit_id, "requires_rcd": required, "rcd_type": label,
            "sensitivity_ma": sensitivity, "status": status,
        })
        if status == "FAIL":
            reason = (
                f"Planned protection {label or 'unspecified'} requires a verified "
                f"RCD/RCBO rating at or below {RESIDENTIAL_RCD_LIMIT_MA} mA."
            )
            violations.append({"circuit": circuit_id, "reason": reason, "fix": "Verify the circuit protection selection"})
            warnings.append(f"RCD violation ({circuit_id}): {reason}")
    return {
        "compliance": {
            "compliant": not violations if circuits else None,
            "violations": violations,
            "summary": "NEEDS_EVIDENCE" if not circuits else "Non-compliant" if violations else "Compliant",
        },
        "circuits_checked": len(checks),
        "circuit_checks": checks,
        "warnings": warnings,
    }
