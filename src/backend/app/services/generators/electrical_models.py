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

from app.services.calculators.electrical_document import (
    ElectricalCalculationEvidenceError,
    resolve_electrical_document_source,
    verify_electrical_evidence_manifest,
)
from app.services.generators.base import GeneratorInput
from app.services.generators.electrical_symbol_registry import (
    get_electrical_symbol,
)
from app.services.mep_design_basis import MEP_EFFECTIVE_DEFAULTS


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
    conductor_count: int
    ground_wire_mm2: float
    wire_label: str
    ampacity_a: float | None
    ampacity_derating_factor: float
    ampacity_derating_source_status: str
    effective_ampacity_a: float | None
    wire_ampacity_status: str
    conduit_label: str
    conduit_size_mm: float
    conduit_fill_pct: float | None
    conduit_within_limit: bool | None
    ic_ka: float
    utilization_pct: float
    demand_factor: float
    demand_load_va: float
    route_length_m: float | None
    voltage_drop_pct: float | None
    voltage_drop_limit_pct: float
    power_factor: float
    conductor_temperature_c: float
    reactance_ohm_per_km: float
    voltage_drop_formula_profile: str
    rcd_type: str
    requires_rcd: bool
    floor_number: int
    room_ids: list[str]
    source_status: str
    source_ref: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ElectricalDeviceModel:
    device_id: str
    semantic_type: str
    label: str
    source_status: str
    attributes: dict[str, Any] = field(default_factory=dict)
    source_ref: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ElectricalConnectionModel:
    connection_id: str
    from_device_id: str
    from_port: str
    to_device_id: str
    to_port: str
    line_style: str = "solid"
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
    main_current_basis: str
    connected_load_va: float
    demand_load_va: float
    phase_demand_totals_va: dict[str, float]
    phase_demand_currents_a: dict[str, float]
    connected_power_kw: float | None
    demand_power_kw: float | None
    spare_capacity_pct: float
    circuits: list[ElectricalCircuitModel]
    grounding: dict[str, Any]
    devices: list[ElectricalDeviceModel] = field(default_factory=list)
    connections: list[ElectricalConnectionModel] = field(default_factory=list)
    solar: dict[str, Any] = field(default_factory=dict)
    optional_equipment: list[str] = field(default_factory=list)
    source_notes: list[str] = field(default_factory=list)

    def to_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["model_hash"] = _hash_payload(payload)
        payload["counts"] = {
            "circuits": len(self.circuits),
            "devices": len(self.devices),
            "connections": len(self.connections),
            "branch_edges": sum(
                1
                for connection in self.connections
                if connection.connection_id.startswith("EDGE-CIRCUIT-")
            ),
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
    voltage_ln: float
    panel_id: str
    upstream_panel: str
    panel_location: str
    panel_mounting: str
    main_ic_ka: float
    main_breaker_a: float
    main_current_a: float
    main_current_basis: str
    connected_load_va: float
    demand_load_va: float
    demand_factor: float
    phase_totals_va: dict[str, float]
    phase_currents_a: dict[str, float]
    phase_demand_totals_va: dict[str, float]
    phase_demand_currents_a: dict[str, float]
    circuits: list[ElectricalCircuitModel]
    load_classification: dict[str, float]
    demand_load_classification: dict[str, float]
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


def build_electrical_models(input_data: GeneratorInput) -> tuple[ElectricalTopologyModel, PanelScheduleModel]:
    """Build the shared topology and panel schedule models from source data."""

    rules = _electrical_rules(input_data)
    electrical = _electrical_source(input_data)
    electrical.setdefault("voltage_ln", rules.get("voltage_ln"))
    electrical.setdefault("voltage_ll", rules.get("voltage_ll"))
    electrical.setdefault("phases", rules.get("default_phase_count"))
    if not _raw_circuits(electrical):
        raise ElectricalModelError(
            "SLD and Load Schedule require electrical circuits from the design run."
        )
    basis = (
        input_data.mep_design_basis
        if isinstance(input_data.mep_design_basis, dict)
        else {}
    )
    try:
        electrical = resolve_electrical_document_source(
            electrical,
            rules,
            design_basis_hash=_string(basis.get("design_basis_hash")),
        )
        manifest = electrical.get("calculation_evidence_manifest")
        if not isinstance(manifest, dict):
            raise ElectricalCalculationEvidenceError(
                "Electrical calculation evidence manifest was not produced."
            )
        evidence_errors = verify_electrical_evidence_manifest(manifest)
        if evidence_errors:
            raise ElectricalCalculationEvidenceError(
                "Electrical calculation evidence failed verification: "
                + "; ".join(evidence_errors)
            )
    except ElectricalCalculationEvidenceError as exc:
        raise ElectricalModelError(str(exc)) from exc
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
    source_notes = [
        str(note)
        for note in electrical.get("calculation_source_notes", [])
        if str(note).strip()
    ]
    for index, raw in enumerate(raw_circuits, start=1):
        circuit = _normalise_circuit(
            raw,
            index=index,
            phase_count=phase_count,
            rules=rules,
        )
        if circuit.source_status != "engineer_verified":
            source_notes.append(f"{circuit.circuit_id}: {circuit.source_status}")
        if circuit.ampacity_derating_source_status == "needs_data":
            source_notes.append(
                f"{circuit.circuit_id}: cable installation derating needs engineer input"
            )
        circuits.append(circuit)

    connected = round(sum(c.load_va for c in circuits), 2)
    connected_power_w = _to_float(electrical.get("total_connected_w"), None)
    demand_power_w = _to_float(electrical.get("total_demand_w"), None)
    demand_factor = _required_float(
        electrical.get("demand_factor"),
        "Electrical demand factor",
    )
    demand = _required_float(
        electrical.get("total_demand_va"),
        "Electrical total demand load",
    )
    if demand < 0 or demand > connected + 0.01:
        raise ElectricalModelError(
            f"Demand load {demand:g} VA must be between zero and connected load {connected:g} VA."
        )

    phase_totals = _phase_totals(circuits)
    phase_currents = {
        phase: round(load_va / voltage_ln, 2) if voltage_ln > 0 else 0.0
        for phase, load_va in phase_totals.items()
    }
    phase_demand_totals = _phase_demand_totals(circuits, phase_count=phase_count)
    phase_demand_currents = {
        phase: round(load_va / voltage_ln, 2) if voltage_ln > 0 else 0.0
        for phase, load_va in phase_demand_totals.items()
    }
    _assert_phase_source_matches(
        electrical.get("phase_demand_totals_va"),
        phase_demand_totals,
        label="phase demand totals",
    )
    _assert_phase_source_matches(
        electrical.get("phase_demand_currents_a"),
        phase_demand_currents,
        label="phase demand currents",
    )

    derived_main_current = (
        max(phase_demand_currents.values(), default=0.0)
        if phase_count == 3
        else phase_demand_currents.get("L1", phase_demand_currents.get("A", 0.0))
    )
    expected_main_current_basis = (
        "max_phase_demand_va_over_voltage_ln"
        if phase_count == 3
        else "single_phase_demand_va_over_voltage_ln"
    )
    main_current = _required_float(
        electrical.get("main_current_a"),
        "Electrical main current",
    )
    if abs(main_current - derived_main_current) > 0.05:
        raise ElectricalModelError(
            "Electrical main current does not reconcile with circuit phase "
            f"demand: source={main_current:g} A, derived={derived_main_current:g} A."
        )
    main_current_basis = _string(
        electrical.get("main_current_basis") or expected_main_current_basis
    )
    if main_current_basis != expected_main_current_basis:
        raise ElectricalModelError(
            f"Main current basis {main_current_basis!r} does not match "
            f"{expected_main_current_basis!r} for {phase_count}-phase service."
        )

    main_breaker = _main_breaker(electrical)
    if main_breaker <= 0:
        raise ElectricalModelError("Electrical main breaker is missing.")
    if main_breaker + 0.01 < main_current:
        raise ElectricalModelError(
            f"Main breaker {main_breaker:g} A is below calculated main current "
            f"{main_current:g} A."
        )

    spare_pct = _required_float(
        electrical.get("spare_capacity_pct"),
        "Electrical spare capacity",
    )

    panel_id = _string(
        electrical.get("panel_id")
        or electrical.get("panel")
        or rules.get("default_panel_id")
    )
    service_type = _service_type_label(phase_count, voltage_label)
    source_status = _combine_status(c.source_status for c in circuits)
    source_notes.append(
        "Electrical defaults are frozen from the run MEP design basis."
    )
    grounding = {
        "system": _string(rules.get("grounding_system")),
        "earth_bar": _string(rules.get("earth_bar")),
        "earth_electrode": _string(rules.get("earth_electrode")),
        "earth_resistance_ohm": _to_float(rules.get("earth_resistance_ohm"), None),
        "elcb_rcd": _string(rules.get("wet_area_protection")),
    }
    solar = _solar_contract(input_data)
    devices, connections = _build_topology_graph(
        circuits=circuits,
        panel_id=panel_id,
        meter_label=_meter_label(electrical, rules),
        main_breaker_a=round(main_breaker, 2),
        phase_count=phase_count,
        grounding=grounding,
        solar=solar,
    )
    topology = ElectricalTopologyModel(
        schema=SCHEMA_TOPOLOGY,
        source_status=source_status,
        service_type=service_type,
        phase_count=phase_count,
        voltage_label=voltage_label,
        panel_id=panel_id,
        meter_label=_meter_label(electrical, rules),
        main_breaker_a=round(main_breaker, 2),
        main_current_a=round(main_current, 2),
        main_current_basis=main_current_basis,
        connected_load_va=connected,
        demand_load_va=round(demand, 2),
        phase_demand_totals_va=phase_demand_totals,
        phase_demand_currents_a=phase_demand_currents,
        connected_power_kw=(round(connected_power_w / 1000.0, 3) if connected_power_w is not None else None),
        demand_power_kw=(round(demand_power_w / 1000.0, 3) if demand_power_w is not None else None),
        spare_capacity_pct=round(spare_pct, 1),
        circuits=circuits,
        grounding=grounding,
        devices=devices,
        connections=connections,
        solar=solar,
        optional_equipment=_optional_equipment(solar, circuits),
        source_notes=source_notes,
    )
    schedule = PanelScheduleModel(
        schema=SCHEMA_PANEL,
        source_status=source_status,
        service_type=service_type,
        phase_count=phase_count,
        voltage_label=voltage_label,
        voltage_ln=round(voltage_ln, 2),
        panel_id=panel_id,
        upstream_panel=_string(rules.get("upstream_panel")),
        panel_location=_string(rules.get("panel_location")),
        panel_mounting=_string(rules.get("panel_mounting")),
        main_ic_ka=round(
            _to_float(rules.get("main_interrupting_capacity_ka"), 0.0) or 0.0,
            2,
        ),
        main_breaker_a=round(main_breaker, 2),
        main_current_a=round(main_current, 2),
        main_current_basis=main_current_basis,
        connected_load_va=connected,
        demand_load_va=round(demand, 2),
        demand_factor=round(demand_factor or 0.0, 4),
        phase_totals_va=phase_totals,
        phase_currents_a=phase_currents,
        phase_demand_totals_va=phase_demand_totals,
        phase_demand_currents_a=phase_demand_currents,
        circuits=circuits,
        load_classification=_load_classification(circuits),
        demand_load_classification=_load_classification(
            circuits,
            use_demand=True,
        ),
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
        if key == "circuits":
            continue
        if merged.get(key) in (None, "", [], {}) and value not in (None, "", [], {}):
            merged[key] = value
    merged["circuits"] = _merge_authoritative_circuits(
        _raw_circuits(calc),
        _raw_circuits(electrical_ledger),
    )
    return merged


def _merge_authoritative_circuits(
    calculated: list[dict[str, Any]],
    ledger_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Preserve calculator evidence while enriching it with ledger lineage.

    The ledger is a normalized projection of ``calc_results`` and may omit
    engineering fields. It must never replace the richer calculator row.
    """
    if not calculated:
        return [dict(row) for row in ledger_rows]
    if not ledger_rows:
        return [dict(row) for row in calculated]

    ledger_by_id = {
        _string(row.get("circuit_id") or row.get("id")): row
        for row in ledger_rows
        if _string(row.get("circuit_id") or row.get("id"))
    }
    merged_rows: list[dict[str, Any]] = []
    for index, calculated_row in enumerate(calculated, start=1):
        circuit_id = _string(
            calculated_row.get("circuit_id")
            or calculated_row.get("id")
            or f"C-{index:02d}"
        )
        ledger_row = ledger_by_id.get(circuit_id, {})
        merged_row = {
            key: value
            for key, value in ledger_row.items()
            if value not in (None, "", [], {})
        }
        merged_row.update(calculated_row)

        ledger_ref = ledger_row.get("source_ref")
        calculated_ref = calculated_row.get("source_ref")
        if isinstance(ledger_ref, dict) or isinstance(calculated_ref, dict):
            source_ref = dict(ledger_ref) if isinstance(ledger_ref, dict) else {}
            if isinstance(calculated_ref, dict):
                source_ref.update(calculated_ref)
            merged_row["source_ref"] = source_ref
        merged_rows.append(merged_row)
    return merged_rows


def _electrical_rules(input_data: GeneratorInput) -> dict[str, Any]:
    rules = dict(MEP_EFFECTIVE_DEFAULTS["electrical"])
    basis = input_data.mep_design_basis
    effective = basis.get("effective_rules") if isinstance(basis, dict) else None
    electrical = effective.get("electrical") if isinstance(effective, dict) else None
    if isinstance(electrical, dict):
        rules.update(electrical)
    return rules


def _raw_circuits(electrical: dict[str, Any]) -> list[dict[str, Any]]:
    value = electrical.get("circuits") or electrical.get("circuit_loads") or electrical.get("panel_schedule")
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _solar_contract(input_data: GeneratorInput) -> dict[str, Any]:
    """Resolve the structured Solar state without using it as load credit."""

    calculation = input_data.calc_results.get("solar")
    solar = dict(calculation) if isinstance(calculation, dict) else {}
    spec_solar = input_data.spec_json.get("solar")
    if not isinstance(spec_solar, dict):
        program = input_data.spec_json.get("program")
        spec_solar = program.get("solar") if isinstance(program, dict) else None
    if isinstance(spec_solar, dict):
        for key, value in spec_solar.items():
            if key not in solar and value not in (None, "", [], {}):
                solar[key] = value

    intent = _string(solar.get("intent"))
    if not intent:
        intent = "installed" if input_data.has_solar else "none"
    system_type = _string(solar.get("system_type") or "on_grid")
    if intent not in {"none", "ready", "installed"}:
        raise ElectricalModelError(f"Unsupported Solar intent: {intent!r}.")
    if system_type not in {"on_grid", "off_grid"}:
        raise ElectricalModelError(f"Unsupported Solar system type: {system_type!r}.")

    if intent != "none" and system_type == "off_grid":
        missing = [
            key
            for key in ("critical_load_ids", "autonomy_hours", "battery")
            if not solar.get(key)
        ]
        if missing:
            raise ElectricalModelError(
                "NEEDS_ENGINEER_INPUT: off-grid Solar requires "
                + ", ".join(missing)
            )

    pv_kw = _to_float(solar.get("pv_kw") or solar.get("system_kw"), None)
    panel_count = int(_to_float(solar.get("panel_count"), 0.0) or 0)
    if intent in {"ready", "installed"} and (pv_kw is None or pv_kw <= 0):
        raise ElectricalModelError(
            f"Solar intent {intent!r} requires calculation-owned PV capacity."
        )
    if intent in {"ready", "installed"} and panel_count <= 0:
        raise ElectricalModelError(
            f"Solar intent {intent!r} requires calculation-owned panel count."
        )

    return {
        **solar,
        "intent": intent,
        "system_type": system_type,
        "installed": intent == "installed",
        "pv_kw": round(float(pv_kw), 3) if pv_kw is not None else 0.0,
        "panel_count": panel_count,
        "source_status": _string(solar.get("source_status") or "derived_preliminary"),
    }


def _build_topology_graph(
    *,
    circuits: list[ElectricalCircuitModel],
    panel_id: str,
    meter_label: str,
    main_breaker_a: float,
    phase_count: int,
    grounding: dict[str, Any],
    solar: dict[str, Any],
) -> tuple[list[ElectricalDeviceModel], list[ElectricalConnectionModel]]:
    """Build explicit devices, semantic ports, and connections for renderers."""

    devices: list[ElectricalDeviceModel] = []
    connections: list[ElectricalConnectionModel] = []

    def add_device(
        device_id: str,
        semantic_type: str,
        label: str,
        *,
        source_status: str = "engineer_verified",
        attributes: dict[str, Any] | None = None,
        source_ref: dict[str, Any] | None = None,
    ) -> None:
        get_electrical_symbol(semantic_type)
        devices.append(
            ElectricalDeviceModel(
                device_id=device_id,
                semantic_type=semantic_type,
                label=label,
                source_status=source_status,
                attributes=dict(attributes or {}),
                source_ref=dict(source_ref or {}),
            )
        )

    def connect(
        connection_id: str,
        from_device_id: str,
        from_port: str,
        to_device_id: str,
        to_port: str,
        *,
        line_style: str = "solid",
        source_ref: dict[str, Any] | None = None,
    ) -> None:
        connections.append(
            ElectricalConnectionModel(
                connection_id=connection_id,
                from_device_id=from_device_id,
                from_port=from_port,
                to_device_id=to_device_id,
                to_port=to_port,
                line_style=line_style,
                source_ref=dict(source_ref or {}),
            )
        )

    main_ref = {"source_path": "calc_results.electrical"}
    add_device("UTILITY", "utility_supply", "FROM ELECTRICAL PUBLIC", source_ref=main_ref)
    add_device("INCOMING-FUSE", "fuse", "INCOMING FUSE", source_ref=main_ref)
    add_device("METER", "energy_meter", f"kWh {meter_label}", source_ref=main_ref)
    add_device(
        "CT",
        "current_transformer",
        "CT METERING" if phase_count == 3 else "CURRENT SENSING",
        source_ref=main_ref,
    )
    add_device(
        "MAIN-BREAKER",
        "main_breaker",
        f"MCCB {main_breaker_a:g} A",
        attributes={"breaker_a": main_breaker_a, "poles": 3 if phase_count == 3 else 2},
        source_ref=main_ref,
    )
    add_device(
        "PANEL-BUS",
        "panel_bus",
        f"PANEL {panel_id} BUS",
        source_ref=main_ref,
    )
    add_device(
        "PHASE-INDICATOR",
        "phase_indicator",
        "R/Y/B INDICATOR" if phase_count == 3 else "SUPPLY INDICATOR",
        source_ref=main_ref,
    )
    add_device("NEUTRAL-BUS", "neutral_bus", "N BUS", source_ref=main_ref)
    add_device("GROUND-BUS", "ground_bus", "G BUS", source_ref=main_ref)
    add_device(
        "EARTH",
        "earth",
        f"EARTH <= {grounding['earth_resistance_ohm']:g} ohm",
        source_ref=main_ref,
    )
    incoming = ("UTILITY", "INCOMING-FUSE", "METER", "CT", "MAIN-BREAKER", "PANEL-BUS")
    for index, (source, target) in enumerate(zip(incoming, incoming[1:]), start=1):
        connect(
            f"EDGE-INCOMING-{index:02d}",
            source,
            "outgoing",
            target,
            "incoming",
            source_ref=main_ref,
        )
    connect("EDGE-INDICATOR", "PANEL-BUS", "branch", "PHASE-INDICATOR", "incoming", source_ref=main_ref)
    connect("EDGE-NEUTRAL", "PANEL-BUS", "neutral", "NEUTRAL-BUS", "incoming", source_ref=main_ref)
    connect("EDGE-GROUND-BUS", "PANEL-BUS", "ground", "GROUND-BUS", "incoming", source_ref=main_ref)
    connect("EDGE-EARTH", "GROUND-BUS", "outgoing", "EARTH", "incoming", source_ref=main_ref)

    for circuit in circuits:
        exact_fields = asdict(circuit)
        breaker_id = f"BREAKER-{circuit.circuit_id}"
        load_id = f"LOAD-{circuit.circuit_id}"
        add_device(
            breaker_id,
            "branch_breaker",
            f"{circuit.circuit_id} {circuit.breaker_type} {circuit.breaker_a:g} A",
            source_status=circuit.source_status,
            attributes=exact_fields,
            source_ref=circuit.source_ref,
        )
        add_device(
            load_id,
            "load_terminal",
            f"{circuit.description} | {circuit.load_va:g} VA",
            source_status=circuit.source_status,
            attributes=exact_fields,
            source_ref=circuit.source_ref,
        )
        first_target = breaker_id
        connect(
            f"EDGE-CIRCUIT-{circuit.circuit_id}-BUS",
            "PANEL-BUS",
            "branch",
            first_target,
            "incoming",
            source_ref=circuit.source_ref,
        )
        previous = breaker_id
        if circuit.requires_rcd:
            rcd_id = f"RCD-{circuit.circuit_id}"
            add_device(
                rcd_id,
                "rcd",
                f"{circuit.rcd_type} | {circuit.circuit_id}",
                source_status=circuit.source_status,
                attributes={"circuit_id": circuit.circuit_id, "rcd_type": circuit.rcd_type},
                source_ref=circuit.source_ref,
            )
            connect(
                f"EDGE-CIRCUIT-{circuit.circuit_id}-RCD",
                breaker_id,
                "outgoing",
                rcd_id,
                "incoming",
                source_ref=circuit.source_ref,
            )
            previous = rcd_id
        connect(
            f"EDGE-CIRCUIT-{circuit.circuit_id}-LOAD",
            previous,
            "outgoing",
            load_id,
            "incoming",
            source_ref=circuit.source_ref,
        )

    solar_ref = {
        "source_path": "calc_results.solar",
        "source_status": solar.get("source_status"),
    }
    solar_label = f"{float(solar.get('pv_kw') or 0):g} kWp / {int(solar.get('panel_count') or 0)} modules"
    if solar["intent"] == "ready":
        add_device(
            "PV-FUTURE",
            "future_connection",
            f"PV READY: {solar_label}",
            source_status=str(solar["source_status"]),
            attributes={
                "intent": "ready",
                "reserved_panel_space": bool(solar.get("reserved_panel_space")),
                "reserved_conduit": bool(solar.get("reserved_conduit")),
                "roof_area": solar.get("roof_area"),
            },
            source_ref=solar_ref,
        )
        connect(
            "EDGE-PV-FUTURE",
            "PV-FUTURE",
            "outgoing",
            "PANEL-BUS",
            "solar",
            line_style="dashed",
            source_ref=solar_ref,
        )
    elif solar["intent"] == "installed":
        if solar["system_type"] != "on_grid":
            raise ElectricalModelError(
                "Installed off-grid SLD requires a battery topology model not yet approved."
            )
        solar_devices = (
            ("PV-ARRAY", "pv_array", f"PV ARRAY {solar_label}"),
            ("PV-DC-ISOLATOR", "dc_isolator", "DC ISOLATOR / PROTECTION"),
            ("PV-INVERTER", "inverter", "ON-GRID INVERTER"),
            ("PV-AC-ISOLATOR", "ac_isolator", "AC ISOLATOR"),
            ("PV-AC-PROTECTION", "pv_protection", "PV AC PROTECTION"),
        )
        for device_id, semantic_type, label in solar_devices:
            add_device(
                device_id,
                semantic_type,
                label,
                source_status=str(solar["source_status"]),
                attributes=dict(solar),
                source_ref=solar_ref,
            )
        connect("EDGE-PV-DC-1", "PV-ARRAY", "dc_out", "PV-DC-ISOLATOR", "incoming", source_ref=solar_ref)
        connect("EDGE-PV-DC-2", "PV-DC-ISOLATOR", "outgoing", "PV-INVERTER", "dc_in", source_ref=solar_ref)
        connect("EDGE-PV-AC-1", "PV-INVERTER", "ac_out", "PV-AC-ISOLATOR", "incoming", source_ref=solar_ref)
        connect("EDGE-PV-AC-2", "PV-AC-ISOLATOR", "outgoing", "PV-AC-PROTECTION", "incoming", source_ref=solar_ref)
        connect("EDGE-PV-TIE", "PV-AC-PROTECTION", "outgoing", "PANEL-BUS", "solar", source_ref=solar_ref)
        connect("EDGE-PV-EARTH", "PV-ARRAY", "ground", "GROUND-BUS", "incoming", source_ref=solar_ref)

    _validate_topology_graph(devices, connections)
    return devices, connections


def _validate_topology_graph(
    devices: list[ElectricalDeviceModel],
    connections: list[ElectricalConnectionModel],
) -> None:
    by_id = {device.device_id: device for device in devices}
    if len(by_id) != len(devices):
        raise ElectricalModelError("Electrical topology contains duplicate device IDs.")
    for connection in connections:
        source = by_id.get(connection.from_device_id)
        target = by_id.get(connection.to_device_id)
        if source is None or target is None:
            raise ElectricalModelError(
                f"Connection {connection.connection_id} references an unknown device."
            )
        source_ports = {
            port.name for port in get_electrical_symbol(source.semantic_type).ports
        }
        target_ports = {
            port.name for port in get_electrical_symbol(target.semantic_type).ports
        }
        if connection.from_port not in source_ports:
            raise ElectricalModelError(
                f"Connection {connection.connection_id} uses missing source port "
                f"{connection.from_port!r}."
            )
        if connection.to_port not in target_ports:
            raise ElectricalModelError(
                f"Connection {connection.connection_id} uses missing target port "
                f"{connection.to_port!r}."
            )
        if connection.line_style not in {"solid", "dashed"}:
            raise ElectricalModelError(
                f"Connection {connection.connection_id} has invalid line style."
            )


def _optional_equipment(
    solar: dict[str, Any],
    circuits: list[ElectricalCircuitModel],
) -> list[str]:
    """Describe optional run equipment without inventing branch load values."""
    equipment: list[str] = []
    intent = str(solar.get("intent") or "none")
    if intent == "ready":
        equipment.append("PV-ready reserved tie-in (preliminary; not installed)")
    elif intent == "installed":
        equipment.append("PV on-grid branch (preliminary; utility approval required)")
    if any(
        "ev" in circuit.load_type.lower() or "ev" in circuit.description.lower()
        for circuit in circuits
    ):
        equipment.append("EV charger dedicated circuit")
    return equipment


def _normalise_circuit(
    raw: dict[str, Any],
    *,
    index: int,
    phase_count: int,
    rules: dict[str, Any],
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
    current = _required_float(raw.get("current_a"), f"Circuit {circuit_id} current")
    conductor_count_value = _required_float(
        raw.get("conductor_count"),
        f"Circuit {circuit_id} conductor count",
    )
    if not conductor_count_value.is_integer():
        raise ElectricalModelError(
            f"Circuit {circuit_id} conductor count must be an integer."
        )
    conductor_count = int(conductor_count_value)
    minimum_conductor_count = 5 if poles == 3 else 3
    if conductor_count < minimum_conductor_count:
        raise ElectricalModelError(
            f"Circuit {circuit_id} conductor count {conductor_count} is below "
            f"the {minimum_conductor_count}-conductor minimum."
        )

    breaker = _required_float(
        raw.get("breaker_a"),
        f"Circuit {circuit_id} breaker",
    )
    utilization = _required_float(
        raw.get("utilization_pct"),
        f"Circuit {circuit_id} breaker utilization",
    )

    wire = _wire_size(raw)
    if wire is None:
        raise ElectricalModelError(f"Circuit {circuit_id} wire size is missing.")
    ground_wire = _required_float(
        raw.get("ground_wire_mm2"),
        f"Circuit {circuit_id} ground conductor size",
    )
    if ground_wire <= 0:
        raise ElectricalModelError(
            f"Circuit {circuit_id} ground conductor size must be positive."
        )
    ampacity = _to_float(raw.get("ampacity_a"), None)
    derating_factor = _to_float(raw.get("ampacity_derating_factor"), 1.0)
    if derating_factor is None or not 0 < derating_factor <= 1:
        raise ElectricalModelError(
            f"Circuit {circuit_id} has invalid ampacity derating factor."
        )
    derating_source_status = _string(
        raw.get("ampacity_derating_source_status") or "needs_data"
    )
    effective_ampacity = _to_float(raw.get("effective_ampacity_a"), None)
    wire_ampacity_status = _string(
        raw.get("wire_ampacity_status")
        or ("NEEDS_DATA" if derating_source_status == "needs_data" else "PASS")
    ).upper()
    conduit_material = _string(
        raw.get("conduit")
        or raw.get("conduit_type")
        or rules.get("conduit_material")
    )
    raw_source_ref = raw.get("source_ref")
    source_ref: dict[str, Any] = raw_source_ref if isinstance(raw_source_ref, dict) else {}
    source_status = _string(
        source_ref.get("source_status") or raw.get("source_status") or "needs_data"
    )
    phase_columns = _phase_columns(load_va, phase=phase, phase_count=phase_count, poles=poles)
    demand_factor = _required_float(
        raw.get("demand_factor"),
        f"Circuit {circuit_id} demand factor",
    )
    demand_load_va = _required_float(
        raw.get("demand_load_va"),
        f"Circuit {circuit_id} demand load",
    )
    conduit_size = _required_float(
        raw.get("conduit_size_mm"),
        f"Circuit {circuit_id} conduit size",
    )
    conduit = _string(raw.get("conduit_label") or f"{_format_number(conduit_size)} mm {conduit_material}")
    route_length = _to_float(raw.get("route_length_m"), None)
    voltage_drop = _to_float(raw.get("voltage_drop_pct"), None)
    voltage_drop_limit = _to_float(raw.get("voltage_drop_limit_pct"), 3.0) or 3.0
    power_factor = _to_float(
        _first_present(raw.get("power_factor"), source_ref.get("power_factor")),
        _to_float(rules.get("power_factor"), 1.0),
    ) or 1.0
    conductor_temperature_c = _to_float(
        _first_present(
            raw.get("conductor_temperature_c"),
            source_ref.get("conductor_temperature_c"),
        ),
        _to_float(rules.get("conductor_temperature_c"), 20.0),
    )
    reactance_ohm_per_km = _to_float(
        _first_present(
            raw.get("reactance_ohm_per_km"),
            source_ref.get("reactance_ohm_per_km"),
        ),
        _to_float(rules.get("voltage_drop_reactance_ohm_per_km"), 0.08),
    )
    voltage_drop_formula_profile = _string(
        _first_present(
            raw.get("voltage_drop_formula_profile"),
            source_ref.get("voltage_drop_formula_profile"),
            rules.get("voltage_drop_formula_profile"),
        )
    )
    if not 0 < power_factor <= 1:
        raise ElectricalModelError(
            f"Circuit {circuit_id} has invalid power factor {power_factor:g}."
        )
    if conductor_temperature_c is None or not -50 <= conductor_temperature_c <= 250:
        raise ElectricalModelError(
            f"Circuit {circuit_id} has invalid conductor temperature."
        )
    if reactance_ohm_per_km is None or reactance_ohm_per_km < 0:
        raise ElectricalModelError(
            f"Circuit {circuit_id} has invalid conductor reactance."
        )
    if not voltage_drop_formula_profile:
        raise ElectricalModelError(
            f"Circuit {circuit_id} has no voltage-drop formula profile."
        )
    requires_rcd = bool(raw.get("requires_rcd", False))
    rcd_type = _string(
        raw.get("rcd_type")
        or (
            rules.get("wet_area_protection")
            if requires_rcd
            else rules.get("general_protection")
        )
    )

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
        conductor_count=conductor_count,
        ground_wire_mm2=round(float(ground_wire), 3),
        wire_label=(
            f"{conductor_count - 1}x{_format_number(float(wire))} mm² "
            f"+ G {_format_number(float(ground_wire))} mm²"
        ),
        ampacity_a=round(float(ampacity), 3) if ampacity is not None else None,
        ampacity_derating_factor=round(float(derating_factor), 4),
        ampacity_derating_source_status=derating_source_status,
        effective_ampacity_a=(
            round(float(effective_ampacity), 3)
            if effective_ampacity is not None
            else None
        ),
        wire_ampacity_status=wire_ampacity_status,
        conduit_label=conduit,
        conduit_size_mm=round(float(conduit_size), 2),
        conduit_fill_pct=_to_float(raw.get("conduit_fill_pct"), None),
        conduit_within_limit=(
            bool(raw["conduit_within_limit"])
            if raw.get("conduit_within_limit") is not None
            else None
        ),
        ic_ka=round(
            _to_float(
                raw.get("ic_ka") or raw.get("interrupting_capacity_ka"),
                _to_float(rules.get("branch_interrupting_capacity_ka"), 0.0),
            )
            or 0.0,
            2,
        ),
        utilization_pct=round(float(utilization or 0.0), 1),
        demand_factor=round(float(demand_factor), 4),
        demand_load_va=round(float(demand_load_va), 2),
        route_length_m=round(float(route_length), 2) if route_length is not None else None,
        voltage_drop_pct=round(float(voltage_drop), 3) if voltage_drop is not None else None,
        voltage_drop_limit_pct=round(float(voltage_drop_limit), 3),
        power_factor=round(float(power_factor), 4),
        conductor_temperature_c=round(float(conductor_temperature_c), 1),
        reactance_ohm_per_km=round(float(reactance_ohm_per_km), 4),
        voltage_drop_formula_profile=voltage_drop_formula_profile,
        rcd_type=rcd_type,
        requires_rcd=requires_rcd,
        floor_number=int(_to_float(raw.get("floor_number"), 1.0) or 1),
        room_ids=[str(value) for value in raw.get("room_ids", [])] if isinstance(raw.get("room_ids"), list) else [],
        source_status=source_status or "needs_data",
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
    return 230.0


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


def _phase_demand_totals(
    circuits: list[ElectricalCircuitModel],
    *,
    phase_count: int,
) -> dict[str, float]:
    if phase_count == 1:
        return {
            "L1": round(sum(circuit.demand_load_va for circuit in circuits), 2)
        }

    totals = {"A": 0.0, "B": 0.0, "C": 0.0}
    for circuit in circuits:
        active_phases = [
            phase
            for phase, connected_va in circuit.phase_columns.items()
            if phase in totals and connected_va > 0
        ]
        if not active_phases:
            raise ElectricalModelError(
                f"Circuit {circuit.circuit_id} has no assigned phase."
            )
        demand_share = circuit.demand_load_va / len(active_phases)
        for phase in active_phases:
            totals[phase] += demand_share
    return {phase: round(value, 2) for phase, value in totals.items()}


def _assert_phase_source_matches(
    raw_source: Any,
    derived: dict[str, float],
    *,
    label: str,
) -> None:
    if raw_source in (None, "", {}):
        return
    if not isinstance(raw_source, dict):
        raise ElectricalModelError(f"Electrical {label} must be an object.")
    source: dict[str, float] = {}
    for phase, value in raw_source.items():
        parsed_value = _to_float(value, None)
        if parsed_value is None:
            raise ElectricalModelError(
                f"Electrical {label} keys/values do not match derived phases."
            )
        source[str(phase)] = parsed_value
    if set(source) != set(derived):
        raise ElectricalModelError(
            f"Electrical {label} keys/values do not match derived phases."
        )
    mismatches = {
        phase: (source[phase], derived[phase])
        for phase in derived
        if abs(source[phase] - derived[phase]) > 0.05
    }
    if mismatches:
        raise ElectricalModelError(
            f"Electrical {label} do not reconcile with circuits: {mismatches}."
        )


def _load_classification(
    circuits: list[ElectricalCircuitModel],
    *,
    use_demand: bool = False,
) -> dict[str, float]:
    buckets: dict[str, float] = {}
    for circuit in circuits:
        key = _classification(circuit.load_type, circuit.description)
        value = circuit.demand_load_va if use_demand else circuit.load_va
        buckets[key] = round(buckets.get(key, 0.0) + value, 2)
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


def _meter_label(electrical: dict[str, Any], rules: dict[str, Any]) -> str:
    meter = electrical.get("meter")
    if isinstance(meter, dict):
        rating = meter.get("rating") or meter.get("rating_a") or meter.get("label")
        if rating:
            return f"Meter {rating}"
    return f"Meter {_string(rules.get('meter_rating'))}"


def _service_type_label(phase_count: int, voltage_label: str) -> str:
    return f"{phase_count}ph-{voltage_label.replace(' ', '')}"


def _combine_status(statuses: Any) -> str:
    status_set = {str(status or "").lower() for status in statuses}
    if not status_set:
        return "needs_data"
    if "needs_data" in status_set:
        return "needs_data"
    if "derived_preliminary" in status_set or "preliminary" in status_set:
        return "derived_preliminary"
    if "profile_default" in status_set:
        return "profile_default"
    if status_set == {"engineer_verified"}:
        return "engineer_verified"
    if "calculated" in status_set or "user_provided" in status_set:
        return "calculated"
    return "needs_data"


def _to_float(value: Any, default: float | None = None) -> float | None:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _required_float(value: Any, label: str) -> float:
    parsed = _to_float(value, None)
    if parsed is None:
        raise ElectricalModelError(f"{label} is missing or non-numeric.")
    return parsed


def _first_present(*values: Any) -> Any:
    for value in values:
        if value is not None and value != "":
            return value
    return None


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
