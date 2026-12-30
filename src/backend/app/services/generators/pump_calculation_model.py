"""Source-driven pump and water-supply calculation model.

The model validates calculator outputs before a PDF renderer sees them.
It does not select engineering defaults or synthesize missing values.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from typing import Any

from app.services.generators.base import GeneratorInput
from app.services.sanitary_site_works import drafted_site_works


class PumpCalculationModelError(ValueError):
    """Raised when PUMP-CALC cannot be generated from traceable source data."""


@dataclass(frozen=True)
class PumpCalculationModel:
    schema: str
    source_status: str
    daily_demand_l: float
    occupants: int
    demand_l_per_person_day: float
    special_demand_l: float
    daily_demand_formula: str
    tank_required_l: float
    tank_installed_l: float
    tank_unit_sizes_l: list[int]
    tank_reserve_days: float
    tank_safety_factor: float
    tank_selection_status: str
    total_wsfu: float
    total_dfu: float
    fixture_count: int
    peak_flow_lpm: float
    calculation_peak_flow_lpm: float
    peak_flow_gpm: float
    pump_flow_m3_s: float
    pump_head_m: float
    pump_efficiency: float
    fluid_density_kg_m3: float
    gravity_m_s2: float
    pump_power_w: float
    pump_power_formula: str
    fixture_profile_id: str
    demand_profile_id: str
    pipe_sizes_mm: dict[str, float | None]
    minimum_slope: str
    engineer_review_required: bool
    source_notes: list[str] = field(default_factory=list)
    duty: dict[str, Any] | None = None
    head_check: dict[str, Any] | None = None
    # The same check with the pipes from the storage tank to the house. None means that this Run
    # predates the site works, so nothing may be said about them.
    site_head: dict[str, Any] | None = None
    # Soil drain slope from the same frozen rule as PIPE-LAYOUT. None means
    # a legacy source carries no soil rule; the PDF then prints NEEDS INPUT.
    soil_slope: str | None = None
    # Only pipe marks actually recorded by this Run. Never size the pump discharge from the utility main.
    site_supply_mm: dict[str, int] = field(default_factory=dict)

    def to_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.duty is None:
            payload.pop("duty")
        if self.head_check is None:
            payload.pop("head_check")
        if self.site_head is None:
            payload.pop("site_head")
        if self.soil_slope is None:
            payload.pop("soil_slope")
        if not self.site_supply_mm:
            payload.pop("site_supply_mm")
        encoded = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        payload["model_hash"] = sha256(encoded).hexdigest()
        return payload


SCHEMA_PUMP_CALCULATION = "scaffold.pump_calculation_model/2"
EXPECTED_DAILY_DEMAND_FORMULA = (
    "Q_day_L=occupants*demand_L_per_person_day+special_demand_L"
)
EXPECTED_PUMP_POWER_FORMULA = (
    "P_W=rho_kg_m3*g_m_s2*Q_m3_s*H_m/eta"
)
PUMP_HYDRAULIC_FIELDS = frozenset({
    "demand_basis", "daily_demand_l", "tank", "wsfu", "dfu_total",
    "fixture_count", "fixtures", "pump_basis", "pump_power_w", "route_constraints",
})


def build_pump_calculation_model(
    input_data: GeneratorInput,
) -> PumpCalculationModel:
    sanitary = _sanitary_source(input_data)
    demand_basis = _required_dict(sanitary, "demand_basis")
    tank = _required_dict(sanitary, "tank")
    wsfu = _required_dict(sanitary, "wsfu")
    pump_basis = _required_dict(sanitary, "pump_basis")
    route_constraints = _required_dict(sanitary, "route_constraints")

    occupants = _positive_int(demand_basis.get("occupants"), "occupants")
    demand_rate = _positive_float(
        demand_basis.get("demand_l_per_person_day"),
        "demand_l_per_person_day",
    )
    special_demand = _non_negative_float(
        demand_basis.get("special_demand_l"),
        "special_demand_l",
    )
    daily_formula = str(demand_basis.get("formula") or "")
    if daily_formula != EXPECTED_DAILY_DEMAND_FORMULA:
        raise PumpCalculationModelError(
            "sanitary.demand_basis formula is missing or unsupported"
        )
    daily_demand = _positive_float(
        sanitary.get("daily_demand_l"),
        "daily_demand_l",
    )
    expected_daily_demand = occupants * demand_rate + special_demand
    _assert_close(
        daily_demand,
        expected_daily_demand,
        label="daily water demand",
        absolute_tolerance=0.05,
    )

    tank_required = _positive_float(tank.get("volume_l"), "tank.volume_l")
    tank_reserve_days = _positive_float(
        tank.get("reserve_days"),
        "tank.reserve_days",
    )
    tank_safety_factor = _positive_float(
        tank.get("safety_factor"),
        "tank.safety_factor",
    )
    _assert_close(
        tank_required,
        daily_demand * tank_reserve_days * tank_safety_factor,
        label="required water tank volume",
        absolute_tolerance=0.05,
    )
    tank_installed = _positive_float(
        tank.get("recommended_tank_l"),
        "tank.recommended_tank_l",
    )
    raw_units = tank.get("tank_unit_sizes_l")
    if not isinstance(raw_units, list) or not raw_units:
        raise PumpCalculationModelError(
            "sanitary.tank.tank_unit_sizes_l must contain selected catalog units"
        )
    tank_units = [
        _positive_int(value, f"tank_unit_sizes_l[{index}]")
        for index, value in enumerate(raw_units)
    ]
    if sum(tank_units) != round(tank_installed):
        raise PumpCalculationModelError(
            "sanitary tank bank units do not equal installed capacity"
        )
    if tank_installed + 0.01 < tank_required:
        raise PumpCalculationModelError(
            "sanitary installed tank capacity is below required volume"
        )
    tank_selection_status = str(tank.get("selection_status") or "")
    if not tank_selection_status:
        raise PumpCalculationModelError(
            "sanitary.tank.selection_status is required"
        )

    total_wsfu = _non_negative_float(wsfu.get("total_wsfu"), "wsfu.total_wsfu")
    total_dfu = _non_negative_float(sanitary.get("dfu_total"), "dfu_total")
    fixture_count = _positive_int(
        sanitary.get("fixture_count"),
        "fixture_count",
    )
    wsfu_fixture_count = _positive_int(
        wsfu.get("fixture_count"),
        "wsfu.fixture_count",
    )
    if wsfu_fixture_count != fixture_count:
        raise PumpCalculationModelError(
            "sanitary fixture count does not match WSFU fixture count"
        )
    fixtures = sanitary.get("fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        raise PumpCalculationModelError(
            "sanitary.fixtures is required for fixture-unit reconciliation"
        )
    fixture_quantity = 0
    fixture_wsfu = 0.0
    fixture_dfu = 0.0
    for index, fixture in enumerate(fixtures):
        if not isinstance(fixture, dict):
            raise PumpCalculationModelError(
                f"sanitary.fixtures[{index}] must be an object"
            )
        quantity = _positive_int(
            fixture.get("quantity", 1),
            f"fixtures[{index}].quantity",
        )
        fixture_quantity += quantity
        fixture_wsfu += quantity * _non_negative_float(
            fixture.get("wsfu"),
            f"fixtures[{index}].wsfu",
        )
        fixture_dfu += quantity * _non_negative_float(
            fixture.get("dfu"),
            f"fixtures[{index}].dfu",
        )
    if fixture_quantity != fixture_count:
        raise PumpCalculationModelError(
            "sanitary fixture rows do not match fixture_count"
        )
    _assert_close(
        total_wsfu,
        fixture_wsfu,
        label="fixture WSFU total",
        absolute_tolerance=0.05,
    )
    _assert_close(
        total_dfu,
        fixture_dfu,
        label="fixture DFU total",
        absolute_tolerance=0.05,
    )
    peak_flow_lpm = _positive_float(
        wsfu.get("peak_flow_lpm"),
        "wsfu.peak_flow_lpm",
    )
    exact_flow_lpm = _positive_float(
        wsfu.get("calculation_peak_flow_lpm"),
        "wsfu.calculation_peak_flow_lpm",
    )
    peak_flow_gpm = _positive_float(
        wsfu.get("peak_flow_gpm"),
        "wsfu.peak_flow_gpm",
    )
    _assert_close(
        peak_flow_lpm,
        round(exact_flow_lpm, 1),
        label="display peak flow",
        absolute_tolerance=0.05,
    )
    _assert_close(
        exact_flow_lpm,
        peak_flow_gpm * 3.785411784,
        label="WSFU flow unit conversion",
        absolute_tolerance=0.03,
    )
    pump_exact_flow_lpm = _positive_float(
        pump_basis.get("calculation_peak_flow_lpm"),
        "pump_basis.calculation_peak_flow_lpm",
    )
    _assert_close(
        pump_exact_flow_lpm,
        exact_flow_lpm,
        label="pump and WSFU flow basis",
        absolute_tolerance=1e-8,
    )

    flow_m3_s = _positive_float(
        pump_basis.get("flow_m3_s"),
        "pump_basis.flow_m3_s",
    )
    _assert_close(
        flow_m3_s,
        exact_flow_lpm / 60_000.0,
        label="pump flow unit conversion",
        absolute_tolerance=1e-10,
    )
    head_m = _positive_float(pump_basis.get("head_m"), "pump_basis.head_m")
    duty = None
    if (input_data.spec_json or {}).get("pump_curve_edition") or pump_basis.get("duty") is not None:
        from app.services.calculators.pump_duty import validate_duty

        duty = validate_duty(pump_basis.get("duty"), exact_flow_lpm, head_m)
        if input_data.spec_json.get("pump_curve_edition") != duty["edition"]:
            raise PumpCalculationModelError("Pump curve edition differs from the frozen run")
    efficiency = _positive_float(
        pump_basis.get("efficiency"),
        "pump_basis.efficiency",
    )
    if efficiency > 1.0:
        raise PumpCalculationModelError(
            "pump_basis.efficiency must be a ratio in (0, 1]"
        )
    density = _positive_float(
        pump_basis.get("fluid_density_kg_m3"),
        "pump_basis.fluid_density_kg_m3",
    )
    gravity = _positive_float(
        pump_basis.get("gravity_m_s2"),
        "pump_basis.gravity_m_s2",
    )
    pump_formula = str(pump_basis.get("hydraulic_power_formula") or "")
    if pump_formula != EXPECTED_PUMP_POWER_FORMULA:
        raise PumpCalculationModelError(
            "sanitary.pump_basis hydraulic power formula is missing or unsupported"
        )
    pump_power = _positive_float(
        sanitary.get("pump_power_w"),
        "pump_power_w",
    )
    expected_pump_power = density * gravity * flow_m3_s * head_m / efficiency
    _assert_close(
        pump_power,
        expected_pump_power,
        label="pump power",
        absolute_tolerance=0.15,
    )

    pipe_sizes: dict[str, float | None] = {
        "supply": (_positive_int(route_constraints["main_supply_diameter_mm"],
                                   "route_constraints.main_supply_diameter_mm")
                   if route_constraints.get("main_supply_diameter_mm") is not None else None),
        "branch_supply": _positive_float(
            route_constraints.get("supply_diameter_mm"),
            "route_constraints.supply_diameter_mm",
        ),
        "riser_supply": (_positive_float(route_constraints["riser_supply_diameter_mm"],
                                         "route_constraints.riser_supply_diameter_mm")
                         if route_constraints.get("riser_supply_diameter_mm") is not None else None),
        "waste": _positive_float(
            route_constraints.get("waste_diameter_mm"),
            "route_constraints.waste_diameter_mm",
        ),
        "soil": _positive_float(
            route_constraints.get("soil_diameter_mm"),
            "route_constraints.soil_diameter_mm",
        ),
        "vent": _positive_float(
            route_constraints.get("vent_diameter_mm"),
            "route_constraints.vent_diameter_mm",
        ),
    }
    minimum_slope = str(route_constraints.get("minimum_slope") or "")
    if not minimum_slope:
        raise PumpCalculationModelError(
            "sanitary.route_constraints.minimum_slope is required"
        )
    soil_slope = _soil_slope(route_constraints)

    fixture_profile_id = str(
        wsfu.get("fixture_profile_id")
        or pump_basis.get("fixture_profile_id")
        or ""
    )
    demand_profile_id = str(
        wsfu.get("demand_profile_id")
        or pump_basis.get("flow_formula_profile")
        or ""
    )
    if not fixture_profile_id or not demand_profile_id:
        raise PumpCalculationModelError(
            "sanitary WSFU fixture and demand profile IDs are required"
        )

    source_status = str(sanitary.get("source_status") or "needs_data")
    if source_status.lower() in {"needs_data", "mock", "fixture", "unknown"}:
        raise PumpCalculationModelError(
            f"sanitary source_status={source_status!r} cannot support PUMP-CALC"
        )
    notes = [
        "Values are calculator/ledger outputs; the PDF renderer performs no sizing.",
        "Pipe velocities and final pump selection require route and manufacturer data.",
    ]
    head_check = (sanitary.get("route_measurements") or {}).get("head_check")
    if duty:
        notes = ["Preliminary curve comparison at design Q and H. Confirm site losses before installation."]
        if head_check and (head_check["flow_lpm"] != exact_flow_lpm or head_check["design_m"] != head_m):
            raise PumpCalculationModelError("Measured route does not match the pump operating point")
    register = sanitary.get("route_measurements") or {}
    site_head = _site_head(register, head_check, head_m)
    site_supply, supply_issues = _site_supply_sizes(register, pipe_sizes["supply"])
    notes.extend(supply_issues)
    if pipe_sizes["supply"] is None:
        notes.append("MAIN SUPPLY NOMINAL SIZE NEEDS INPUT: absent from frozen calculation; branch is not a main.")
    if soil_slope is None:
        notes.append("SOIL SLOPE NEEDS INPUT: frozen calculation has no soil slope rule; the waste minimum is not reused.")
    ledger = input_data.house_ledger.get("sanitary", {})
    geometry_status = str(ledger.get("source_status") or "") if isinstance(ledger, dict) else ""
    if geometry_status and geometry_status != source_status:
        notes.append(
            f"GEOMETRY SOURCE STATUS: {geometry_status}; hydraulic basis: {source_status}. "
            "Geometry status is independent of hydraulic calculations; engineer review remains required."
        )
    return PumpCalculationModel(
        schema=SCHEMA_PUMP_CALCULATION,
        source_status=source_status,
        daily_demand_l=round(daily_demand, 2),
        occupants=occupants,
        demand_l_per_person_day=round(demand_rate, 2),
        special_demand_l=round(special_demand, 2),
        daily_demand_formula=daily_formula,
        tank_required_l=round(tank_required, 2),
        tank_installed_l=round(tank_installed, 2),
        tank_unit_sizes_l=tank_units,
        tank_reserve_days=tank_reserve_days,
        tank_safety_factor=tank_safety_factor,
        tank_selection_status=tank_selection_status,
        total_wsfu=round(total_wsfu, 2),
        total_dfu=round(total_dfu, 2),
        fixture_count=fixture_count,
        peak_flow_lpm=round(peak_flow_lpm, 1),
        calculation_peak_flow_lpm=exact_flow_lpm,
        peak_flow_gpm=round(peak_flow_gpm, 2),
        pump_flow_m3_s=flow_m3_s,
        pump_head_m=round(head_m, 2),
        pump_efficiency=round(efficiency, 4),
        fluid_density_kg_m3=round(density, 2),
        gravity_m_s2=round(gravity, 5),
        pump_power_w=round(pump_power, 1),
        pump_power_formula=pump_formula,
        fixture_profile_id=fixture_profile_id,
        demand_profile_id=demand_profile_id,
        pipe_sizes_mm=pipe_sizes,
        minimum_slope=minimum_slope,
        engineer_review_required=bool(
            pump_basis.get("engineer_review_required", True)
        ) or pipe_sizes["supply"] is None or soil_slope is None
        or bool(site_head and site_head["status"] != "WITHIN DESIGN") or bool(supply_issues)
        or bool(geometry_status and geometry_status not in {"engineer_verified", "verified"}),
        source_notes=notes, duty=duty, head_check=head_check, site_head=site_head, soil_slope=soil_slope,
        site_supply_mm=site_supply,
    )


def _checked_slope(value: Any, field: str) -> str:
    label = value.strip() if isinstance(value, str) else ""
    if not re.fullmatch(r"1:[0-9]+(?:\.[0-9]+)?", label):
        raise PumpCalculationModelError(f"{field} must be a 1:N slope label")
    _positive_float(label[2:], field)
    return label


def _site_supply_sizes(register: dict[str, Any], main: float | None) -> tuple[dict[str, int], list[str]]:
    """Match the printed SN endpoints, independently of the order of the frozen pipes."""
    try:
        works = drafted_site_works(register)
    except (KeyError, TypeError, ValueError):
        return {}, ["SN · ทะเบียนท่อนอกบ้านไม่ตรงกับแบบ ตรวจรหัส จุดต่อ และความยาว"]
    if not works:
        return {}, []
    if not register.get("model_hash"):
        return {}, ["SN · ระบุรุ่นของแนวท่อน้ำดีไม่ได้ จึงไม่แสดงขนาดท่อนอกบ้าน"]
    pipes = {p["id"]: p for p in works["pipes"]}
    if not any(p.get("system") == "supply" or str(key).startswith("SW-") for key, p in pipes.items()):
        return {}, []
    sizes: dict[str, int] = {}
    issues: list[str] = []
    invalid = []
    for mark, start, end in (("SW-01", "CW-01", "WM-01"), ("SW-02", "WM-01", "WT-01"),
                             ("SW-03", "WT-01", "PU-01"), ("SW-04", "PU-01", "IN-01")):
        pipe = pipes.get(mark, {})
        dn = pipe.get("diameter_mm")
        if ((pipe.get("system"), pipe.get("from"), pipe.get("to")) != ("supply", start, end)
                or isinstance(dn, bool) or not isinstance(dn, (int, float)) or not math.isfinite(dn)
                or dn <= 0 or not float(dn).is_integer()):
            invalid.append(mark)
            continue
        sizes[mark] = int(dn)
        if mark in ("SW-01", "SW-02") and main is not None and dn != main:
            issues.append(f"SN · {mark} DN{dn:g} ต่างจากเมนก่อนถังตามสเปก DN{main:g}")
    if invalid:
        issues.append(f"SN · ตรวจรหัส จุดต่อ หรือขนาดท่อ {', '.join(invalid)}")
    return sizes, issues


def _site_head(register: dict[str, Any], head_check: dict[str, Any] | None, design_m: float) -> dict[str, Any] | None:
    """Read the frozen head that includes the site pipes. Never infer a pass from the house pipes alone."""
    works = register.get("site_works")
    if works is None:
        return None
    if works.get("model_hash") != register.get("model_hash"):
        raise PumpCalculationModelError("Site works belong to another sanitary model")
    required = works.get("head_with_site_feed_m")
    if required is None or head_check is None:
        reasons = sorted(set((works.get("missing") or {}).values()))
        return {"status": "NOT VERIFIED", "missing": reasons or ["ไม่มีค่าเฮดที่รวมท่อนอกบ้านใน Run นี้"]}
    required = _positive_float(required, "site_works.head_with_site_feed_m")
    within = works.get("meets_design_head")
    # The frozen head is rounded to a millimetre, so its flag is only compared outside that rounding.
    if (works.get("design_head_m") != design_m or type(within) is not bool
            or required < head_check["required_m"] - 0.0006
            or abs(required - design_m) > 0.0006 and within != (required < design_m)):
        raise PumpCalculationModelError("The head with site pipes contradicts the pump operating point")
    return {"status": "WITHIN DESIGN" if within else "EXCEEDS DESIGN", "required_m": required, "design_m": design_m}


def _soil_slope(route_constraints: dict[str, Any]) -> str | None:
    """Reconcile the PIPE-LAYOUT label with the frozen soil rule, never the waste minimum."""
    from app.services.mep_design_basis import sanitary_slope_for_diameter

    field = "sanitary.route_constraints.soil_slope_label"
    raw = route_constraints.get("soil_slope_label")
    label = None if raw is None or (isinstance(raw, str) and not raw.strip()) else _checked_slope(raw, field)
    mapping = route_constraints.get("slope_by_diameter_mm")
    if mapping is None:
        return label
    rule_field = "sanitary.route_constraints.slope_by_diameter_mm"
    if not isinstance(mapping, dict):
        raise PumpCalculationModelError(f"{rule_field} must be a diameter map")
    # Reject invalid entries before the shared resolver can fall through to a smaller pipe.
    rules: dict[int, str] = {}
    for key, value in mapping.items():
        threshold = _positive_int(key, rule_field)
        if threshold in rules or isinstance(key, bool):
            raise PumpCalculationModelError(f"{rule_field} has an invalid or duplicate diameter")
        rules[threshold] = _checked_slope(value, rule_field)
    diameter = _positive_int(route_constraints["soil_diameter_mm"], "route_constraints.soil_diameter_mm")
    if not any(size <= diameter for size in rules):
        return label
    ruled = sanitary_slope_for_diameter({"slope_by_diameter_mm": rules}, diameter)
    if label is not None and label != ruled:
        raise PumpCalculationModelError(f"{field} does not reconcile with {rule_field}")
    return label or ruled


def _sanitary_source(input_data: GeneratorInput) -> dict[str, Any]:
    raw_calc = input_data.calc_results.get("sanitary")
    calc = raw_calc if isinstance(raw_calc, dict) else {}
    ledger = (
        input_data.house_ledger.get("sanitary")
        if isinstance(input_data.house_ledger, dict)
        else None
    )
    merged = dict(calc)
    complete_calc = all(key in calc and calc[key] not in (None, "", [], {}) for key in PUMP_HYDRAULIC_FIELDS)
    if isinstance(ledger, dict):
        for key, value in ledger.items():
            if complete_calc and key in PUMP_HYDRAULIC_FIELDS:
                if key != "fixtures" and value not in (None, "", [], {}) and value != calc[key]:
                    raise PumpCalculationModelError(f"conflicting hydraulic source: sanitary.{key}")
                continue
            if complete_calc and key == "source_status":
                continue
            # Fixture placement is a drawing concern. It can add x/y/rotation
            # without WSFU/DFU, so it must never replace the calculator's
            # fixture-unit snapshot used by demand and pump equations.
            if (
                key == "fixtures"
                and isinstance(calc.get("fixtures"), list)
                and calc["fixtures"]
            ):
                continue
            if value not in (None, "", [], {}):
                merged[key] = value
    if not merged:
        raise PumpCalculationModelError(
            "PUMP-CALC requires sanitary calculator or ledger source data"
        )
    return merged


def _required_dict(source: dict[str, Any], key: str) -> dict[str, Any]:
    value = source.get(key)
    if not isinstance(value, dict) or not value:
        raise PumpCalculationModelError(f"sanitary.{key} is required")
    return value


def _positive_float(value: Any, label: str) -> float:
    parsed = _finite_float(value, label)
    if parsed <= 0:
        raise PumpCalculationModelError(f"{label} must be positive")
    return parsed


def _non_negative_float(value: Any, label: str) -> float:
    parsed = _finite_float(value, label)
    if parsed < 0:
        raise PumpCalculationModelError(f"{label} must be non-negative")
    return parsed


def _positive_int(value: Any, label: str) -> int:
    parsed = _finite_float(value, label)
    if parsed <= 0 or not parsed.is_integer():
        raise PumpCalculationModelError(f"{label} must be a positive integer")
    return int(parsed)


def _finite_float(value: Any, label: str) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise PumpCalculationModelError(f"{label} must be numeric") from exc
    if not math.isfinite(parsed):
        raise PumpCalculationModelError(f"{label} must be finite")
    return parsed


def _assert_close(
    actual: float,
    expected: float,
    *,
    label: str,
    absolute_tolerance: float,
) -> None:
    if abs(actual - expected) > absolute_tolerance:
        raise PumpCalculationModelError(
            f"{label} does not reconcile: source={actual:g}, "
            f"recomputed={expected:g}"
        )
