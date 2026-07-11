"""Source-driven electrical models for SLD and LOAD-SCHEDULE.

The model layer keeps electrical calculations, topology, and schedule rows
inspectable before any PDF/XLSX renderer draws them. Renderers must consume
these models instead of inventing their own circuit values.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from typing import Any

from app.services.calculators.breaker_sizer import select_breaker
from app.services.calculators.wire_sizer import calculate_load_current, select_wire_size
from app.services.generators.base import GeneratorInput


class ElectricalModelError(ValueError):
    """Raised when an electrical deliverable cannot be generated honestly."""


@dataclass(frozen=True)
class ElectricalCircuitModel:
    circuit_id: str
    circuit_no: int
    description: str
    load_type: str
    load_va: float
    current_a: float
    phase: str
    phase_columns: dict[str, float]
    poles: int
    breaker_a: float
    breaker_type: str
    wire_size_mm2: float
    wire_label: str
    conduit_label: str
    ic_ka: float
    utilization_pct: float
    source_status: str
    source_ref: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ElectricalTopologyModel:
    schema: str
    source_status: str
    service_type: str
    phase_count: int
    voltage_label: str
    panel_id: str
    meter_label: str
    main_breaker_a: float
    main_current_a: float
    connected_load_va: float
    demand_load_va: float
    connected_power_kw: float | None
    demand_power_kw: float | None
    spare_capacity_pct: float
    circuits: list[ElectricalCircuitModel]
    grounding: dict[str, Any]
    source_notes: list[str] = field(default_factory=list)

    def to_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["model_hash"] = _hash_payload(payload)
        payload["counts"] = {
            "circuits": len(self.circuits),
            "branch_edges": len(self.circuits),
            "phase_count": self.phase_count,
        }
        return payload


@dataclass(frozen=True)
class PanelScheduleModel:
    schema: str
    source_status: str
    service_type: str
    phase_count: int
    voltage_label: str
    panel_id: str
    main_breaker_a: float
    connected_load_va: float
    demand_load_va: float
    demand_factor: float
    phase_totals_va: dict[str, float]
    phase_currents_a: dict[str, float]
    circuits: list[ElectricalCircuitModel]
    load_classification: dict[str, float]
    source_notes: list[str] = field(default_factory=list)

    def to_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["model_hash"] = _hash_payload(payload)
        payload["counts"] = {
            "circuits": len(self.circuits),
            "phase_count": self.phase_count,
        }
        return payload


SCHEMA_TOPOLOGY = "scaffold.electrical_topology_model/1"
SCHEMA_PANEL = "scaffold.panel_schedule_model/1"
DEFAULT_PANEL_ID = "LP-1"
DEFAULT_IC_KA = 6.0
DEFAULT_CONDUIT = '1/2" PVC'
GROUNDING_BASIS = {
    "system": "TN-C-S",
    "earth_bar": "50x6 mm copper earth bar at MDB",
    "earth_electrode": "Copper-clad rod 16 mm x 2.4 m",
    "earth_resistance_ohm": 5.0,
    "elcb_rcd": "30 mA ELCB/RCD for wet-area and socket circuits",
}


def build_electrical_models(input_data: GeneratorInput) -> tuple[ElectricalTopologyModel, PanelScheduleModel]:
    """Build the shared topology and panel schedule models from source data."""

    electrical = _electrical_source(input_data)
    raw_circuits = _raw_circuits(electrical)
    if not raw_circuits:
        raise ElectricalModelError(
            "SLD/LOAD-SCHEDULE require electrical circuits from calculation results or ledger; "
            "refusing placeholder output."
        )

    phase_count = _phase_count(electrical)
    voltage_ln = _line_neutral_voltage(electrical, phase_count)
    voltage_ll = _line_line_voltage(electrical, phase_count)
    voltage_label = f"{int(voltage_ln)} V" if phase_count == 1 else f"{int(voltage_ll)}/{int(voltage_ln)} V"

    circuits: list[ElectricalCircuitModel] = []
    source_notes: list[str] = []
    for index, raw in enumerate(raw_circuits, start=1):
        circuit = _normalise_circuit(
            raw,
            index=index,
            phase_count=phase_count,
            voltage_ln=voltage_ln,
            voltage_ll=voltage_ll,
        )
        if circuit.source_status != "verified":
            source_notes.append(f"{circuit.circuit_id}: {circuit.source_status}")
        circuits.append(circuit)

    connected = round(sum(c.load_va for c in circuits), 2)
    connected_power_w = _to_float(electrical.get("total_connected_w"), None)
    demand_power_w = _to_float(electrical.get("total_demand_w"), None)
    demand_factor = _to_float(electrical.get("demand_factor") or electrical.get("overall_factor"), None)
    demand = _to_float(electrical.get("total_demand_va") or electrical.get("total_demand_w"), None)
    if demand is None:
        demand_factor = demand_factor if demand_factor is not None else _residential_demand_factor(connected)
        demand = connected * demand_factor
        source_notes.append("Demand load derived from connected load using residential demand factor.")
    elif demand_factor is None:
        demand_factor = (demand / connected) if connected > 0 else 0.0

    main_current = _to_float(electrical.get("main_current_a"), None)
    if main_current is None:
        main_current = _current_from_load(demand, phase_count=phase_count, voltage_ln=voltage_ln, voltage_ll=voltage_ll)
        source_notes.append("Main current derived from demand load.")

    main_breaker = _main_breaker(electrical)
    if main_breaker <= 0:
        main_breaker, _ = select_breaker(main_current)
        source_notes.append("Main breaker derived from calculated main current.")

    spare_pct = _to_float(electrical.get("spare_capacity_pct"), None)
    if spare_pct is None:
        spare_pct = ((main_breaker - main_current) / main_breaker * 100.0) if main_breaker > 0 else 0.0

    panel_id = _string(electrical.get("panel_id") or electrical.get("panel") or DEFAULT_PANEL_ID)
    service_type = _service_type_label(phase_count, voltage_label)
    phase_totals = _phase_totals(circuits)
    phase_currents = {
        phase: round(load_va / voltage_ln, 2) if voltage_ln > 0 else 0.0
        for phase, load_va in phase_totals.items()
    }

    source_status = _combine_status(c.source_status for c in circuits)
    topology = ElectricalTopologyModel(
        schema=SCHEMA_TOPOLOGY,
        source_status=source_status,
        service_type=service_type,
        phase_count=phase_count,
        voltage_label=voltage_label,
        panel_id=panel_id,
        meter_label=_meter_label(electrical),
        main_breaker_a=round(main_breaker, 2),
        main_current_a=round(main_current, 2),
        connected_load_va=connected,
        demand_load_va=round(demand, 2),
        connected_power_kw=(round(connected_power_w / 1000.0, 3) if connected_power_w is not None else None),
        demand_power_kw=(round(demand_power_w / 1000.0, 3) if demand_power_w is not None else None),
        spare_capacity_pct=round(spare_pct, 1),
        circuits=circuits,
        grounding=GROUNDING_BASIS,
        source_notes=source_notes,
    )
    schedule = PanelScheduleModel(
        schema=SCHEMA_PANEL,
        source_status=source_status,
        service_type=service_type,
        phase_count=phase_count,
        voltage_label=voltage_label,
        panel_id=panel_id,
        main_breaker_a=round(main_breaker, 2),
        connected_load_va=connected,
        demand_load_va=round(demand, 2),
        demand_factor=round(demand_factor or 0.0, 4),
        phase_totals_va=phase_totals,
        phase_currents_a=phase_currents,
        circuits=circuits,
        load_classification=_load_classification(circuits),
        source_notes=source_notes,
    )
    return topology, schedule


def _electrical_source(input_data: GeneratorInput) -> dict[str, Any]:
    ledger = input_data.house_ledger if isinstance(input_data.house_ledger, dict) else {}
    raw_electrical_ledger = ledger.get("electrical")
    electrical_ledger = raw_electrical_ledger if isinstance(raw_electrical_ledger, dict) else {}
    calc_electrical = input_data.calc_results.get("electrical")
    calc = calc_electrical if isinstance(calc_electrical, dict) else {}
    merged: dict[str, Any] = dict(calc)
    for key, value in electrical_ledger.items():
        if value not in (None, "", [], {}):
            merged[key] = value
    return merged


def _raw_circuits(electrical: dict[str, Any]) -> list[dict[str, Any]]:
    value = electrical.get("circuits") or electrical.get("circuit_loads") or electrical.get("panel_schedule")
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _normalise_circuit(
    raw: dict[str, Any],
    *,
    index: int,
    phase_count: int,
    voltage_ln: float,
    voltage_ll: float,
) -> ElectricalCircuitModel:
    circuit_id = _string(raw.get("circuit_id") or raw.get("id") or f"C-{index:02d}")
    description = _string(raw.get("description") or raw.get("load_description") or raw.get("name") or circuit_id)
    load_type = _string(raw.get("type") or raw.get("load_type") or "general")
    load_va = _to_float(
        raw.get("load_va")
        or raw.get("connected_load_va")
        or raw.get("va")
        or raw.get("power_w")
        or raw.get("total_demand_w"),
        None,
    )
    if load_va is None or load_va <= 0:
        raise ElectricalModelError(f"Circuit {circuit_id} has no positive connected load.")

    raw_phase = _string(raw.get("phase") or raw.get("line") or "")
    poles = _poles(raw_phase, phase_count)
    phase = _phase_label(raw_phase, index=index, phase_count=phase_count, poles=poles)
    current = _to_float(raw.get("current_a") or raw.get("current"), None)
    if current is None:
        current = _current_from_load(
            load_va,
            phase_count=poles if poles == 3 else 1,
            voltage_ln=voltage_ln,
            voltage_ll=voltage_ll,
        )

    breaker = _to_float(raw.get("breaker_a") or raw.get("mcb_a") or raw.get("breaker") or raw.get("breaker_rating"), None)
    utilization = _to_float(raw.get("utilization_pct"), None)
    if breaker is None or breaker <= 0:
        breaker, utilization = select_breaker(current)
    elif utilization is None:
        utilization = (current / breaker * 100.0) if breaker > 0 else 0.0

    wire = _wire_size(raw)
    if wire is None:
        wire, _ampacity = select_wire_size(current)
    conduit = _string(raw.get("conduit") or raw.get("conduit_size") or raw.get("conduit_label") or DEFAULT_CONDUIT)
    raw_source_ref = raw.get("source_ref")
    source_ref: dict[str, Any] = raw_source_ref if isinstance(raw_source_ref, dict) else {}
    source_status = _string(source_ref.get("source_status") or raw.get("source_status") or "verified")
    phase_columns = _phase_columns(load_va, phase=phase, phase_count=phase_count, poles=poles)

    return ElectricalCircuitModel(
        circuit_id=circuit_id,
        circuit_no=index,
        description=description,
        load_type=load_type,
        load_va=round(load_va, 2),
        current_a=round(current, 2),
        phase=phase,
        phase_columns=phase_columns,
        poles=poles,
        breaker_a=round(float(breaker), 2),
        breaker_type="MCCB" if float(breaker) > 63 else "MCB",
        wire_size_mm2=round(float(wire), 3),
        wire_label=f"2x{_format_number(float(wire))} mm^2 + G 2.5 mm^2",
        conduit_label=conduit,
        ic_ka=round(_to_float(raw.get("ic_ka") or raw.get("interrupting_capacity_ka"), DEFAULT_IC_KA) or DEFAULT_IC_KA, 2),
        utilization_pct=round(float(utilization or 0.0), 1),
        source_status=source_status or "verified",
        source_ref=source_ref,
    )


def _phase_count(electrical: dict[str, Any]) -> int:
    raw = _string(electrical.get("service_type") or electrical.get("phase_system") or electrical.get("phases") or "")
    compact = raw.lower().replace(" ", "").replace("-", "").replace("_", "")
    if "3ph" in compact or "3p" in compact or "380" in compact or "400" in compact:
        return 3
    if _to_float(electrical.get("phases"), 1.0) == 3:
        return 3
    return 1


def _line_neutral_voltage(electrical: dict[str, Any], phase_count: int) -> float:
    value = _to_float(electrical.get("voltage_ln") or electrical.get("voltage_v") or electrical.get("voltage"), None)
    if value is not None:
        if phase_count == 3 and value > 300:
            return 230.0
        return value
    return 230.0 if phase_count == 3 else 220.0


def _line_line_voltage(electrical: dict[str, Any], phase_count: int) -> float:
    value = _to_float(electrical.get("voltage_ll") or electrical.get("line_voltage_v"), None)
    if value is not None:
        return value
    return 400.0 if phase_count == 3 else _line_neutral_voltage(electrical, phase_count)


def _poles(raw_phase: str, phase_count: int) -> int:
    compact = raw_phase.lower().replace(" ", "")
    if phase_count == 3 and ("3" in compact or "abc" in compact):
        return 3
    return 1


def _phase_label(raw_phase: str, *, index: int, phase_count: int, poles: int) -> str:
    compact = raw_phase.upper().replace("PH", "").replace("Φ", "").strip()
    if phase_count == 1:
        return "L1"
    if poles == 3:
        return "ABC"
    if compact in {"A", "B", "C", "L1", "L2", "L3"}:
        return {"L1": "A", "L2": "B", "L3": "C"}.get(compact, compact)
    return ("A", "B", "C")[(index - 1) % 3]


def _phase_columns(load_va: float, *, phase: str, phase_count: int, poles: int) -> dict[str, float]:
    if phase_count == 1:
        return {"L1": round(load_va, 2)}
    columns = {"A": 0.0, "B": 0.0, "C": 0.0}
    if poles == 3 or phase == "ABC":
        each = round(load_va / 3.0, 2)
        return {"A": each, "B": each, "C": each}
    if phase in columns:
        columns[phase] = round(load_va, 2)
    return columns


def _phase_totals(circuits: list[ElectricalCircuitModel]) -> dict[str, float]:
    phases = {"A": 0.0, "B": 0.0, "C": 0.0}
    single = {"L1": 0.0}
    for circuit in circuits:
        target = phases if set(circuit.phase_columns).issubset({"A", "B", "C"}) else single
        for phase, value in circuit.phase_columns.items():
            target[phase] = round(target.get(phase, 0.0) + value, 2)
    return phases if any(phases.values()) else single


def _load_classification(circuits: list[ElectricalCircuitModel]) -> dict[str, float]:
    buckets: dict[str, float] = {}
    for circuit in circuits:
        key = _classification(circuit.load_type, circuit.description)
        buckets[key] = round(buckets.get(key, 0.0) + circuit.load_va, 2)
    return buckets


def _classification(load_type: str, description: str) -> str:
    text = f"{load_type} {description}".lower()
    if "light" in text:
        return "Lighting"
    if "receptacle" in text or "outlet" in text or "power" in text:
        return "Receptacle"
    if "heater" in text:
        return "Water Heater"
    if "ac" in text or "air" in text or "hvac" in text:
        return "A/C"
    if "pump" in text or "motor" in text:
        return "Motor/Pump"
    if "ev" in text:
        return "EV"
    return "Appliance"


def _current_from_load(load_va: float, *, phase_count: int, voltage_ln: float, voltage_ll: float) -> float:
    if load_va <= 0:
        return 0.0
    voltage = voltage_ll if phase_count == 3 else voltage_ln
    try:
        return calculate_load_current(load_va, voltage=voltage, pf=0.85, phases=phase_count)
    except ValueError:
        return 0.0


def _wire_size(raw: dict[str, Any]) -> float | None:
    value = raw.get("wire_mm2") or raw.get("wire") or raw.get("wire_size") or raw.get("cable_size")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        digits = ""
        for char in value:
            if char.isdigit() or char == ".":
                digits += char
            elif digits:
                break
        return _to_float(digits, None)
    return None


def _main_breaker(electrical: dict[str, Any]) -> float:
    direct = _to_float(electrical.get("main_breaker_a"), None)
    if direct is not None:
        return direct
    main = electrical.get("main_breaker")
    if isinstance(main, dict):
        return _to_float(main.get("rating_a") or main.get("breaker_a") or main.get("ampere"), 0.0) or 0.0
    return 0.0


def _meter_label(electrical: dict[str, Any]) -> str:
    meter = electrical.get("meter")
    if isinstance(meter, dict):
        rating = meter.get("rating") or meter.get("rating_a") or meter.get("label")
        if rating:
            return f"Meter {rating}"
    return "Meter 15(45)A"


def _service_type_label(phase_count: int, voltage_label: str) -> str:
    return f"{phase_count}ph-{voltage_label.replace(' ', '')}"


def _residential_demand_factor(connected_va: float) -> float:
    connected_kw = connected_va / 1000.0
    if connected_kw <= 10:
        return 0.80
    if connected_kw <= 20:
        return 0.70
    return 0.60


def _combine_status(statuses: Any) -> str:
    status_set = {str(status or "").lower() for status in statuses}
    if not status_set:
        return "needs_data"
    if "needs_data" in status_set:
        return "needs_data"
    if "derived_preliminary" in status_set or "preliminary" in status_set:
        return "preliminary"
    return "verified"


def _to_float(value: Any, default: float | None = None) -> float | None:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _string(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _format_number(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    return f"{value:g}"


def _hash_payload(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()
