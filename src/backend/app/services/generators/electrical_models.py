"""Source-driven electrical models for SLD and LOAD-SCHEDULE.

The model layer keeps electrical calculations, topology, and schedule rows
inspectable before any PDF/XLSX renderer draws them. Renderers must consume
these models instead of inventing their own circuit values.
"""

from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from typing import Any

from app.services.calculators.electrical_document import (
    ElectricalCalculationEvidenceError,
    resolve_electrical_document_source,
    verify_electrical_evidence_manifest,
)
from app.services.calculators.rcd_checker import is_integral_rcbo
from app.services.electrical_review import provision
from app.services.generators.base import GeneratorInput
from app.services.generators.electrical_symbol_registry import (
    get_electrical_symbol,
)
from app.services.mep_design_basis import MEP_EFFECTIVE_DEFAULTS


class ElectricalModelError(ValueError):
    """Raised when an electrical deliverable cannot be generated honestly."""


def branch_breaker_display_type(breaker_type: str, requires_rcd: bool, rcd_type: str) -> str:
    """Display integral protection from the circuit without changing frozen topology."""
    protection = rcd_type.strip()
    if requires_rcd and is_integral_rcbo(protection):
        return protection
    return breaker_type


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

    @property
    def breaker_display_type(self) -> str:
        return branch_breaker_display_type(self.breaker_type, self.requires_rcd, self.rcd_type)

    @property
    def load_class(self) -> str:
        """The panel, demand formulas and drawings must group a circuit identically."""
        return _classification(self.load_type, self.description)

    @property
    def has_separate_rcd(self) -> bool:
        return self.requires_rcd and self.breaker_type != "RCBO"

    @property
    def phase_demand_columns(self) -> dict[str, float]:
        """Expose the same demand allocation used by panel totals to renderers."""
        active = [phase for phase, value in self.phase_columns.items() if value > 0]
        if not active:
            raise ElectricalModelError(f"Circuit {self.circuit_id} has no assigned phase.")
        return {phase: self.demand_load_va / len(active) if phase in active else 0.0
                for phase in self.phase_columns}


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
    service_equipment: dict[str, dict[str, Any]] = field(default_factory=dict)
    panel_basis: dict[str, dict[str, Any]] = field(default_factory=dict)
    panel_layout: dict[str, Any] = field(default_factory=dict)

    @property
    def summary_note_messages(self) -> dict[str, str]:
        """Format shared source fields without changing the frozen model payload."""
        messages = {
            "grounding.system": f"System: {self.grounding['system']}",
            "grounding.earth_bar": f"Earth bar: {self.grounding['earth_bar']}",
            "grounding.earth_electrode": f"Electrode: {self.grounding['earth_electrode']}",
            "grounding.earth_resistance_ohm": f"Target: <= {self.grounding['earth_resistance_ohm']:g} ohm",
            "grounding.elcb_rcd": str(self.grounding["elcb_rcd"]),
            "demand_load_va": f"Demand: {self.demand_load_va:g} VA",
            "connected_load_va": f"Connected: {self.connected_load_va:g} VA",
        }
        if self.demand_power_kw is not None:
            messages["demand_power_kw"] = f"Demand real power: {self.demand_power_kw:g} kW"
        if self.connected_power_kw is not None:
            messages["connected_power_kw"] = f"Connected real power: {self.connected_power_kw:g} kW"
        return messages

    @property
    def solar_limitation_messages(self) -> list[str]:
        """Source disclosures shared by CAD/PDF, not new sizing calculations."""
        messages = [str(message) for message in self.solar.get("warnings") or []]
        for key, flag in (("string_voc", "within_limit"), ("mppt", "within_range")):
            check = self.solar.get(key) or {}
            if check.get(flag) is False:
                warning = check.get("warning")
                if not isinstance(warning, str) or not warning.strip():
                    raise ElectricalModelError(f"SLD source has an undisclosed solar limitation: {key}")
                messages.append(warning)
        return messages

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
    service_equipment: dict[str, dict[str, Any]] = field(default_factory=dict)
    panel_basis: dict[str, dict[str, Any]] = field(default_factory=dict)
    panel_layout: dict[str, Any] = field(default_factory=dict)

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
    effective = input_data.mep_design_basis.get("effective_rules", {})
    frozen_rules = effective.get("electrical") if isinstance(effective, dict) else None
    source_notes.append(
        "Electrical defaults are frozen from the run MEP design basis."
        if isinstance(frozen_rules, dict)
        else "Legacy input uses compatibility electrical defaults; no frozen electrical rules supplied."
    )
    grounding = {
        "system": _string(rules.get("grounding_system")),
        "earth_bar": _string(rules.get("earth_bar")),
        "earth_electrode": _string(rules.get("earth_electrode")),
        "earth_resistance_ohm": _to_float(rules.get("earth_resistance_ohm"), None),
        "elcb_rcd": _string(rules.get("wet_area_protection")),
    }
    solar = _solar_contract(input_data)
    service_equipment = _resolve_service_equipment(input_data, phase_count=phase_count)
    panel_basis, panel_layout = _resolve_panel_basis(input_data, circuits, rules)
    for name, source in panel_basis.items():
        if source["source_status"] in {"needs_data", "needs_engineer_input"}:
            source_notes.append(f"panel_basis.{name}: needs engineer input")
    if panel_layout["unplaced_circuit_ids"]:
        source_notes.append("Panel way/phase map is incomplete; circuit IDs are not panel slots.")
    for name, source in service_equipment.items():
        if source["source_status"] == "needs_data":
            source_notes.append(f"service_equipment.{name}: needs engineer input")
    devices, connections = _build_topology_graph(
        circuits=circuits,
        panel_id=panel_id,
        meter_label=_meter_label(electrical, rules),
        main_breaker_a=round(main_breaker, 2),
        phase_count=phase_count,
        grounding=grounding,
        solar=solar,
        service_equipment=service_equipment,
        surge=electrical.get("surge_protection"),
    )
    if "module_schedule" in panel_layout:
        panel_layout["required_modules"] = _panel_module_demand(panel_layout, panel_basis, devices)
    source_status = _combine_status([
        source_status,
        *(device.source_status for device in devices),
        *(source["source_status"] for source in service_equipment.values()),
        *(source["source_status"] for source in panel_basis.values()),
        panel_layout["source_status"],
    ])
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
        service_equipment=service_equipment,
        panel_basis=panel_basis,
        panel_layout=panel_layout,
    )
    schedule = PanelScheduleModel(
        schema=SCHEMA_PANEL,
        source_status=source_status,
        service_type=service_type,
        phase_count=phase_count,
        voltage_label=voltage_label,
        voltage_ln=round(voltage_ln, 2),
        panel_id=panel_id,
        upstream_panel=_string(panel_basis["upstream_panel"]["value"]),
        panel_location=_string(panel_basis["panel_location"]["value"]),
        panel_mounting=_string(panel_basis["panel_mounting"]["value"]),
        main_ic_ka=panel_basis["main_ic_ka"]["value"] or 0.0,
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
        service_equipment=service_equipment,
        panel_basis=panel_basis,
        panel_layout=panel_layout,
    )
    return _frozen_pv_topology(input_data, topology), schedule


def _frozen_pv_topology(source: GeneratorInput, current: ElectricalTopologyModel) -> ElectricalTopologyModel:
    """Replay the original PV-ready attributes only for a fully bound older composition."""
    composition = source.dxf_composition
    if not composition or current.solar.get("intent") != "ready":
        return current
    saved = [row for row in composition.devices if row.topology_device_id == "PV-FUTURE"]
    if len(saved) != 1:
        return current
    row = saved[0]
    if (row.semantic_type != "future_connection" or row.device_type != "future_connection"
            or row.source_ref.get("source_table") != "scaffold.electrical_topology_model"
            or row.source_ref.get("source_id") != "PV-FUTURE"
            or "provision_status" in row.properties or "provision_reason" in row.properties):
        return current
    # The original contract predates the two explanatory fields. Keep every
    # calculated value, label and source binding, including the frozen roof area.
    devices = list(current.devices)
    for index, device in enumerate(devices):
        if device.device_id != "PV-FUTURE":
            continue
        attrs = {k: v for k, v in device.attributes.items() if k not in {"provision_status", "provision_reason"}}
        if (row.properties != {**attrs, "render_scope": "electrical_sld"}
                or row.label != device.label or row.source_ref.get("calculation_source_ref") != device.source_ref):
            return current
        devices[index] = replace(device, attributes=attrs)
        original = replace(current, devices=devices)
        expected = original.to_payload()["model_hash"]
        if all(item.source_ref.get("source_model_hash") == expected for item in composition.devices):
            return original
        break
    return current


def _resolve_panel_basis(
    input_data: GeneratorInput,
    circuits: list[ElectricalCircuitModel],
    rules: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Freeze panel fields and physical positions, never infer them from ratings/IDs."""
    basis = input_data.mep_design_basis
    effective = basis.get("effective_rules", {})
    effective = effective if isinstance(effective, dict) else {}
    owners: list[tuple[dict[str, Any], str, bool]] = []
    for parent, path, profile in (
        (input_data.calc_results, "calc_results", False),
        (input_data.house_ledger, "house_ledger", False),
        (basis, "mep_design_basis", False),
        (effective, "mep_design_basis.effective_rules", True),
    ):
        electrical = parent.get("electrical", {}) if isinstance(parent, dict) else {}
        if not isinstance(electrical, dict) or "panel_basis" not in electrical:
            continue
        owner = electrical["panel_basis"]
        if not isinstance(owner, dict):
            raise ElectricalModelError(f"Panel basis at {path} must be an object.")
        owners.append((owner, path + ".electrical.panel_basis.", profile))

    legacy_names = {
        "main_ic_ka": "main_interrupting_capacity_ka", "upstream_panel": "upstream_panel",
        "panel_location": "panel_location", "panel_mounting": "panel_mounting",
    }
    frozen = effective.get("electrical")
    frozen = frozen if isinstance(frozen, dict) else {}
    fields: dict[str, dict[str, Any]] = {}
    statuses = {
        "needs_data", "needs_engineer_input", "derived_preliminary", "preliminary",
        "profile_default", "explicit_design_input", "calculated", "user_provided", "engineer_verified",
    }
    for name in (
        "bus_rating_a", "usable_ways", "module_capacity", "main_ic_ka",
        "upstream_panel", "panel_location", "panel_mounting",
    ):
        owner, path, profile = next(
            ((owner, path, profile) for owner, path, profile in owners if name in owner),
            ({}, "", False),
        )
        value = owner.get(name)
        source_map = owner.get("field_sources", {})
        if not isinstance(source_map, dict) or not isinstance(source_map.get(name, {}), dict):
            raise ElectricalModelError(f"Panel field_sources.{name} must be an object.")
        ref = dict(source_map.get(name, {}))
        ref["source_path"] = path + name if path else None
        if profile:
            ref["profile_id"] = owner.get("profile_id")
        status = str(ref.get("source_status") or ("profile_default" if profile else "needs_data"))
        # Legacy identity/IC remains visibly preliminary. Capacity and bus rating
        # have no compatibility floor and cannot be borrowed from main AT.
        if not path and name in legacy_names:
            legacy = legacy_names[name]
            value = rules.get(legacy)
            ref["source_path"] = (
                "mep_design_basis.effective_rules.electrical." + legacy if legacy in frozen
                else "MEP_EFFECTIVE_DEFAULTS.electrical." + legacy
            )
            status = "profile_default" if legacy in frozen else "needs_data"
        if value is not None:
            if name in {"bus_rating_a", "main_ic_ka"}:
                valid = type(value) in (int, float) and math.isfinite(value) and value > 0
            elif name in {"usable_ways", "module_capacity"}:
                valid = type(value) is int and value > 0
            else:
                valid = isinstance(value, str) and bool(value.strip())
            if not valid:
                raise ElectricalModelError(f"Panel basis.{name} has an invalid value: {value!r}.")
        else:
            status = "needs_data"
        if status not in statuses:
            raise ElectricalModelError(f"Panel basis.{name} has invalid source_status: {status!r}.")
        fields[name] = {"value": value, "source_status": status, "source_ref": ref}

    owner, path, profile = next(
        ((owner, path, profile) for owner, path, profile in owners if "way_layout" in owner),
        ({}, "", False),
    )
    raw = owner.get("way_layout")
    circuit_ids = [c.circuit_id for c in circuits]
    layout: dict[str, Any] = {
        "profile_id": None, "layout_kind": None, "source_status": "needs_data", "source_ref": {"source_path": path + "way_layout" if path else None},
        "ways": [], "circuit_slots": {}, "unplaced_circuit_ids": circuit_ids,
    }
    if raw is None:
        return fields, layout
    if not isinstance(raw, dict) or not isinstance(raw.get("ways"), list) or not isinstance(raw.get("circuit_slots"), dict):
        raise ElectricalModelError("Panel way_layout requires ways and circuit_slots objects.")
    from app.services.calculators import din_panel

    from app.services.calculators import hip_panel

    if raw.get("layout_kind") == hip_panel.KIND:
        frozen = input_data.calc_results.get("electrical") or {}
        candidate = hip_panel.layout(frozen)
        equipment = frozen.get("service_equipment") or {}
        if (candidate is None or json.dumps(candidate, sort_keys=True) != json.dumps(raw, sort_keys=True)
                or any(equipment.get(k) != v for k, v in hip_panel.SERVICE.items())
                or any(fields[k]["value"] != v or fields[k]["source_status"] != "derived_preliminary"
                       or fields[k]["source_ref"].get("source_sha256") != raw["source_id"]
                       for k, v in hip_panel.PANEL.items())
                or len(circuit_ids) != len(raw["circuit_slots"]) or set(circuit_ids) != set(raw["circuit_slots"])
                or any(c.phase != raw["ways"][raw["circuit_slots"][c.circuit_id][0] - 1]["phase"]
                       or c.poles != 1 or c.breaker_a != raw["branch_amps"][c.circuit_id]
                       or c.breaker_type != "RCBO" or c.rcd_type != "RCBO 30mA" or c.ic_ka != 6
                       for c in circuits)):
            raise ElectricalModelError("HIP DIN layout differs from its preliminary source or circuit schedule.")
        return fields, {**candidate, "source_ref": {"source_path": path + "way_layout", "source_id": raw["source_id"]},
                        "unplaced_circuit_ids": []}
    if raw.get("layout_kind") == din_panel.KIND:
        # DIN rows are linear. Do not translate positions into odd/even slots.
        calc = input_data.calc_results.get("electrical") or {}
        service = calc.get("service_equipment") or {}
        kinds = din_panel.circuit_types(calc.get("circuits") or [])
        expected_din = din_panel.layout(calc["circuits"]) if kinds else {}
        if (not kinds or json.dumps(raw, sort_keys=True) != json.dumps(expected_din, sort_keys=True)
                or not din_panel.matches(calc)
                or service.get("main_breaker_type") != "MCB" or service.get("main_breaker_poles") != 2
                or [fields[k]["value"] for k in ("usable_ways", "module_capacity", "bus_rating_a", "main_ic_ka")]
                != [16, 36, 100, 10]
                or len(circuit_ids) != len(kinds) or set(circuit_ids) != set(expected_din["circuit_slots"])
                or any(c.poles != 1 or c.phase != "L1" or c.load_type != kinds[c.circuit_id]
                       or c.breaker_type != "RCBO" or c.rcd_type != "RCBO 30mA" or c.ic_ka != 6
                       for c in circuits)):
            raise ElectricalModelError("LP-1 DIN layout differs from its preliminary source or circuit schedule.")
        return fields, {
            **expected_din, "source_ref": {"source_path": path + "way_layout", "source_id": raw["source_id"]},
            "unplaced_circuit_ids": [],
        }
    if raw.get("layout_kind") != "odd_even_per_pole":
        raise ElectricalModelError("Panel layout_kind is unsupported; no factory positions may be assumed.")
    capacity = fields["usable_ways"]["value"]
    if capacity is None:
        raise ElectricalModelError("Panel way_layout needs source-known usable_ways.")
    if not isinstance(raw.get("profile_id"), str) or not raw["profile_id"].strip():
        raise ElectricalModelError("Panel way_layout needs an identified physical layout profile.")
    way_status = str(raw.get("source_status") or ("profile_default" if profile else "needs_data"))
    if way_status not in statuses:
        raise ElectricalModelError("Panel way_layout has invalid source_status.")
    ways: dict[int, dict[str, Any]] = {}
    positions: set[tuple[str, int]] = set()
    for way in raw["ways"]:
        if not isinstance(way, dict) or type(way.get("slot")) is not int or type(way.get("row")) is not int:
            raise ElectricalModelError("Panel way numbers/rows must be integers.")
        slot, row, side, phase = way["slot"], way["row"], way.get("side"), way.get("phase")
        if slot <= 0 or slot > capacity or row <= 0 or side not in {"odd", "even"} or phase not in {"A", "B", "C", "L1", "N"}:
            raise ElectricalModelError("Panel way has invalid slot, row, side or phase.")
        if (slot % 2 == 1) != (side == "odd") or row != (slot + 1) // 2:
            raise ElectricalModelError("Panel odd/even profile slot position does not reconcile.")
        if slot in ways or (side, row) in positions:
            raise ElectricalModelError("Panel way/position is duplicated.")
        ways[slot] = {"slot": slot, "row": row, "side": side, "phase": phase}
        positions.add((side, row))
    if len(ways) != capacity:
        raise ElectricalModelError("Panel way map must cover every declared usable way.")
    assignments: dict[str, list[int]] = {}
    occupied: set[int] = set()
    by_id = {c.circuit_id: c for c in circuits}
    if len(by_id) != len(circuits):
        raise ElectricalModelError("Panel circuit IDs must be unique.")
    for circuit_id, slots in raw["circuit_slots"].items():
        if circuit_id not in by_id:
            raise ElectricalModelError(f"Panel assignment references unknown circuit {circuit_id!r}.")
        circuit = by_id[circuit_id]
        if not isinstance(slots, list) or len(slots) != circuit.poles or any(type(slot) is not int or slot not in ways for slot in slots):
            raise ElectricalModelError(f"Panel {circuit_id} slots must match its pole count and known ways.")
        if len(set(slots)) != len(slots) or occupied.intersection(slots):
            raise ElectricalModelError("Panel circuits occupy duplicate ways.")
        selected = [ways[slot] for slot in slots]
        rows = sorted(way["row"] for way in selected)
        if len({way["side"] for way in selected}) != 1 or rows != list(range(rows[0], rows[0] + len(rows))):
            raise ElectricalModelError("Panel multipole device must occupy adjacent ways on one side.")
        live_phases = [way["phase"] for way in selected if way["phase"] != "N"]
        expected = {phase for phase, va in circuit.phase_columns.items() if va > 0}
        if set(live_phases) != expected or len(live_phases) != len(expected):
            raise ElectricalModelError(f"Panel {circuit_id} way phases do not match source circuit phases.")
        occupied.update(slots)
        assignments[circuit_id] = sorted(slots, key=lambda slot: ways[slot]["row"])
    missing = [circuit_id for circuit_id in circuit_ids if circuit_id not in assignments]
    layout.update({
        "profile_id": raw["profile_id"], "layout_kind": raw["layout_kind"], "source_status": "needs_data" if missing else way_status,
        "source_ref": {"source_path": path + "way_layout", "source_id": raw.get("source_id")},
        "ways": [ways[slot] for slot in sorted(ways)], "circuit_slots": assignments,
        "unplaced_circuit_ids": missing,
    })
    if "module_schedule" in raw:
        layout["module_schedule"] = deepcopy(raw["module_schedule"])
    return fields, layout


def _panel_module_demand(
    layout: dict[str, Any],
    fields: dict[str, dict[str, Any]],
    devices: list[ElectricalDeviceModel],
) -> int | None:
    """Count sourced device widths independently of the electrical way map."""
    schedule = layout["module_schedule"]
    if not isinstance(schedule, dict) or not isinstance(schedule.get("devices"), dict):
        raise ElectricalModelError("Panel module_schedule needs a device map.")
    source = schedule.get("source_id")
    if not isinstance(source, str) or not source.strip() or schedule.get("profile_id") != layout["profile_id"]:
        raise ElectricalModelError("Panel module_schedule source or profile is invalid.")
    reserve = schedule.get("reserve_modules")
    if type(reserve) is not int or reserve < 0:
        raise ElectricalModelError("Panel module_schedule requires explicit nonnegative reserve_modules.")
    if fields["module_capacity"]["value"] is None:
        raise ElectricalModelError("Panel module_schedule requires a sourced module_capacity.")
    required = {
        d.device_id: d for d in devices if d.semantic_type in {
            "main_breaker", "branch_breaker", "rcd", "phase_indicator", "fuse", "pv_protection",
        }
    }
    rows = schedule["devices"]
    if rows.keys() - required.keys():
        raise ElectricalModelError("Panel module_schedule references an unknown device.")
    total = reserve
    model_widths: dict[str, int] = {}
    for key, row in rows.items():
        if (not isinstance(row, dict) or not isinstance(row.get("model"), str)
                or not row["model"].strip() or type(row.get("modules")) is not int or row["modules"] <= 0):
            raise ElectricalModelError(f"Panel module_schedule needs a model and positive width for {key}.")
        model = row["model"].strip()
        if model_widths.setdefault(model, row["modules"]) != row["modules"]:
            raise ElectricalModelError(f"Panel module_schedule gives conflicting widths for {model}.")
        device = required[key]
        attrs = device.attributes
        if device.semantic_type in {"main_breaker", "branch_breaker"}:
            expected = {name: attrs.get(name) for name in ("breaker_type", "poles", "breaker_a")}
            expected["ic_ka"] = fields["main_ic_ka"]["value"] if key == "MAIN-BREAKER" else attrs["ic_ka"]
            if attrs.get("requires_rcd") and is_integral_rcbo(attrs["rcd_type"]):
                expected["rcd_type"] = attrs["rcd_type"]
        elif device.semantic_type == "rcd":
            expected = {"rcd_type": attrs["rcd_type"]}
        else:
            expected = {}
        if any(value is None or isinstance(row.get(name), bool) or row.get(name) != value
               for name, value in expected.items()):
            raise ElectricalModelError(f"Panel module_schedule differs from device {key}.")
        total += row["modules"]
    if (rows.keys() != required.keys() or layout["unplaced_circuit_ids"]
            or any(record.get("source_status") not in ("explicit_design_input", "engineer_verified")
                   for record in (schedule, layout, fields["module_capacity"]))):
        return None
    return total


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


def _resolve_service_equipment(
    input_data: GeneratorInput,
    *,
    phase_count: int,
) -> dict[str, dict[str, Any]]:
    """Resolve field-level equipment intent without inventing approval or ratings."""
    basis = input_data.mep_design_basis
    effective = basis.get("effective_rules", {})
    effective = effective if isinstance(effective, dict) else {}
    owners: list[tuple[dict[str, Any], str, bool]] = []
    # Resolve each field, not the whole projection: an explicit False/None must
    # survive, and a richer frozen input must not vanish from a partial ledger.
    for parent, path, is_profile in (
        (input_data.calc_results, "calc_results", False),
        (input_data.house_ledger, "house_ledger", False),
        (basis, "mep_design_basis", False),
        (effective, "mep_design_basis.effective_rules", True),
        (MEP_EFFECTIVE_DEFAULTS, "MEP_EFFECTIVE_DEFAULTS", True),
    ):
        section = parent.get("electrical", {}) if isinstance(parent, dict) else {}
        if not isinstance(section, dict) or "service_equipment" not in section:
            continue
        owner = section["service_equipment"]
        if not isinstance(owner, dict):
            raise ElectricalModelError(f"{path}.electrical.service_equipment must be an object.")
        owners.append((owner, f"{path}.electrical.service_equipment.", is_profile))
    resolved: dict[str, dict[str, Any]] = {}
    for name in (
        "metering_type", "incoming_fuse_required", "phase_indicator_required",
        "main_breaker_type", "main_breaker_poles",
    ):
        owner, path, is_profile = next(
            ((owner, path, is_profile) for owner, path, is_profile in owners if name in owner),
            ({}, "", False),
        )
        value = owner.get(name)
        if name in {"incoming_fuse_required", "phase_indicator_required"}:
            valid = value is None or type(value) is bool
        elif name == "metering_type":
            valid = value is None or value in ("direct", "ct")
        elif name == "main_breaker_type":
            valid = value is None or value in ("MCB", "MCCB", "RCBO")
        else:
            valid = value is None or (
                type(value) is int and value in ((1, 2) if phase_count == 1 else (3, 4))
            )
        if not valid:
            raise ElectricalModelError(f"service_equipment.{name} has an unsupported value: {value!r}.")
        sources = owner.get("field_sources", {})
        if not isinstance(sources, dict):
            raise ElectricalModelError("service_equipment.field_sources must be an object.")
        field_source = sources.get(name, {})
        if not isinstance(field_source, dict):
            raise ElectricalModelError(f"service_equipment.field_sources.{name} must be an object.")
        source_ref = dict(field_source)
        source_ref["source_path"] = path + name if path else None
        if is_profile:
            source_ref["profile_id"] = owner.get("profile_id")
        status = (
            "needs_data" if value is None
            else str(field_source.get("source_status") or ("profile_default" if is_profile else "needs_data"))
        )
        if status not in {
            "needs_data", "needs_engineer_input", "derived_preliminary", "preliminary",
            "profile_default", "explicit_design_input", "calculated", "user_provided",
            "engineer_verified",
        }:
            raise ElectricalModelError(f"service_equipment.{name} has unsupported source_status: {status!r}.")
        resolved[name] = {"value": value, "source_status": status, "source_ref": source_ref}
    return resolved


def _build_topology_graph(
    *,
    circuits: list[ElectricalCircuitModel],
    panel_id: str,
    meter_label: str,
    main_breaker_a: float,
    phase_count: int,
    grounding: dict[str, Any],
    solar: dict[str, Any],
    service_equipment: dict[str, dict[str, Any]],
    surge: dict[str, Any] | None = None,
) -> tuple[list[ElectricalDeviceModel], list[ElectricalConnectionModel]]:
    """Build explicit devices, semantic ports, and connections for renderers."""

    devices: list[ElectricalDeviceModel] = []
    connections: list[ElectricalConnectionModel] = []

    def add_device(
        device_id: str,
        semantic_type: str,
        label: str,
        *,
        source_status: str = "profile_default",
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

    main_ref = {"source_path": "mep_design_basis.effective_rules.electrical"}
    add_device("UTILITY", "utility_supply", "FROM ELECTRICAL PUBLIC", source_ref=main_ref)
    fuse_source = service_equipment["incoming_fuse_required"]
    if fuse_source["value"] is True:
        add_device("INCOMING-FUSE", "fuse", "INCOMING FUSE",
                   source_status=fuse_source["source_status"], source_ref=fuse_source["source_ref"])
    add_device("METER", "energy_meter", f"kWh {meter_label}", source_ref=main_ref)
    metering_source = service_equipment["metering_type"]
    if metering_source["value"] == "ct":
        add_device("CT", "current_transformer", "CT METERING",
                   source_status=metering_source["source_status"], source_ref=metering_source["source_ref"])
    main_type = service_equipment["main_breaker_type"]
    main_poles = service_equipment["main_breaker_poles"]
    main_attributes: dict[str, Any] = {"breaker_a": main_breaker_a}
    if main_type["value"] is not None:
        main_attributes["breaker_type"] = main_type["value"]
    if main_poles["value"] is not None:
        main_attributes["poles"] = main_poles["value"]
    add_device(
        "MAIN-BREAKER",
        "main_breaker",
        (f"{main_type['value']} {main_breaker_a:g} A" if main_type["value"] is not None
         else f"MAIN BREAKER {main_breaker_a:g} A (TYPE NEEDS ENGINEER INPUT)"),
        source_status=_combine_status([main_type["source_status"], main_poles["source_status"]]),
        attributes=main_attributes,
        source_ref={
            "source_path": "calc_results.electrical.main_breaker_a",
            "profile_id": main_type["source_ref"].get("profile_id"),
            "field_sources": {
                "main_breaker_type": main_type["source_ref"],
                "main_breaker_poles": main_poles["source_ref"],
            },
        },
    )
    add_device(
        "PANEL-BUS",
        "panel_bus",
        f"PANEL {panel_id} BUS",
        source_ref=main_ref,
    )
    indicator_source = service_equipment["phase_indicator_required"]
    if indicator_source["value"] is True:
        add_device(
            "PHASE-INDICATOR", "phase_indicator",
            "R/Y/B INDICATOR" if phase_count == 3 else "SUPPLY INDICATOR",
            source_status=indicator_source["source_status"], source_ref=indicator_source["source_ref"],
        )
    add_device("NEUTRAL-BUS", "neutral_bus", "N BUS", source_ref=main_ref)
    add_device("GROUND-BUS", "ground_bus", "G BUS", source_ref=main_ref)
    add_device(
        "EARTH",
        "earth",
        f"EARTH <= {grounding['earth_resistance_ohm']:g} ohm",
        source_ref=main_ref,
    )
    device_ids = {device.device_id for device in devices}
    incoming = tuple(device_id for device_id in
                     ("UTILITY", "INCOMING-FUSE", "METER", "CT", "MAIN-BREAKER", "PANEL-BUS")
                     if device_id in device_ids)
    for index, (source, target) in enumerate(zip(incoming, incoming[1:]), start=1):
        connect(
            f"EDGE-INCOMING-{index:02d}",
            source,
            "outgoing",
            target,
            "incoming",
            source_ref=main_ref,
        )
    if "PHASE-INDICATOR" in device_ids:
        connect("EDGE-INDICATOR", "PANEL-BUS", "branch", "PHASE-INDICATOR", "incoming",
                source_ref=indicator_source["source_ref"])
    connect("EDGE-NEUTRAL", "PANEL-BUS", "neutral", "NEUTRAL-BUS", "incoming", source_ref=main_ref)
    connect("EDGE-GROUND-BUS", "PANEL-BUS", "ground", "GROUND-BUS", "incoming", source_ref=main_ref)
    connect("EDGE-EARTH", "GROUND-BUS", "outgoing", "EARTH", "incoming", source_ref=main_ref)

    if surge:
        # The device of the Run on its own breaker. A Run without the record keeps its diagram.
        surge_ref = {"source_path": "calc_results.electrical.surge_protection", "source_id": surge["model"]}
        breaker = surge["breaker"]
        add_device("SPD-BREAKER", "surge_breaker", f"CB SPD {breaker['name']}", source_ref=surge_ref,
                   attributes={"model": breaker["model"], "poles": breaker["poles"], "breaker_a": breaker["amps"]})
        add_device("SPD", "surge_protection", f"SPD {surge['name']}", source_ref=surge_ref,
                   attributes={"model": surge["model"], "type": surge["type"], "in_ka": surge["in_ka"],
                               "imax_ka": surge["imax_ka"], "uc_v": surge["uc_v"], "up_kv": surge["up_kv"],
                               "earth_to": "GROUND-BUS"})
        connect("EDGE-SPD-BUS", "PANEL-BUS", "branch", "SPD-BREAKER", "incoming", source_ref=surge_ref)
        connect("EDGE-SPD", "SPD-BREAKER", "outgoing", "SPD", "incoming", source_ref=surge_ref)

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
        if circuit.has_separate_rcd:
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
                **provision("future_connection"),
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
    live_poles = _poles(raw_phase, phase_count)
    poles = raw.get("poles", live_poles)
    if type(poles) is not int or poles not in {live_poles, live_poles + 1}:
        raise ElectricalModelError(f"Circuit {circuit_id} poles must match its live phases plus an optional neutral pole.")
    phase = _phase_label(raw_phase, index=index, phase_count=phase_count, poles=live_poles)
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
    minimum_conductor_count = 5 if live_poles == 3 else 3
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
    phase_columns = _phase_columns(load_va, phase=phase, phase_count=phase_count, poles=live_poles)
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

    # New calculations declare the branch device. Keep the original topology
    # for historical snapshots without this field.
    breaker_type = "MCCB" if float(breaker) > 63 else "MCB"
    if "breaker_type" in raw:
        breaker_type = _string(raw["breaker_type"]).upper()
        if breaker_type not in {"MCB", "MCCB", "RCBO"} or (
            (breaker_type == "RCBO") != (requires_rcd and is_integral_rcbo(rcd_type))
        ):
            raise ElectricalModelError(f"Circuit {circuit_id} has conflicting branch protection.")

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
        breaker_type=breaker_type,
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
        for phase, demand in circuit.phase_demand_columns.items():
            totals[phase] += demand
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
        key = circuit.load_class
        value = circuit.demand_load_va if use_demand else circuit.load_va
        buckets[key] = round(buckets.get(key, 0.0) + value, 2)
    return buckets


LOAD_CLASS_THAI = {
    "Lighting": "แสงสว่าง", "Receptacle": "เต้ารับ", "Water Heater": "เครื่องทำน้ำอุ่น",
    "A/C": "เครื่องปรับอากาศ", "Motor/Pump": "มอเตอร์และปั๊ม", "EV": "ที่ชาร์จรถไฟฟ้า",
    "Appliance": "โหลดอื่น ๆ",
}
_LOAD_CLASSES = {
    "lighting": "Lighting", "light": "Lighting", "lights": "Lighting",
    "receptacle": "Receptacle", "receptacles": "Receptacle", "outlet": "Receptacle",
    "outlets": "Receptacle", "socket": "Receptacle", "power": "Receptacle",
    "power_outlets_le10": "Receptacle", "power_outlets_gt10": "Receptacle",
    "water_heater": "Water Heater", "heater": "Water Heater",
    "air_conditioner": "A/C", "air_conditioning": "A/C", "ac": "A/C", "hvac": "A/C",
    "pump": "Motor/Pump", "motor": "Motor/Pump", "water_pump": "Motor/Pump",
    "ventilation_fan": "Motor/Pump",
    "ev": "EV", "ev_charger": "EV", "electric_vehicle_charger": "EV",
    "cooking": "Appliance", "appliance": "Appliance",
}


def _classification(load_type: str, description: str) -> str:
    kind = re.sub(r"[\s-]+", "_", load_type.strip().casefold().replace("a/c", "ac"))
    if kind in _LOAD_CLASSES:
        return _LOAD_CLASSES[kind]
    # Older runs may only supply a description. Never infer AC from "backup"
    # or EV from "level", or let an ambiguous label select a specific class.
    text = description.casefold().replace("a/c", "ac").replace("_", " ")
    terms = re.findall(r"\b(?:air[ -]condition(?:er|ing)|electric vehicle charger|[a-z]+)\b", text)
    matches = {_LOAD_CLASSES[key] for term in terms
               if (key := re.sub(r"[ -]", "_", term)) in _LOAD_CLASSES and key != "power"}
    return matches.pop() if len(matches) == 1 else "Appliance"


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
    if status_set & {"needs_data", "needs_engineer_input"}:
        return "needs_data"
    if "derived_preliminary" in status_set or "preliminary" in status_set:
        return "derived_preliminary"
    if "profile_default" in status_set:
        return "profile_default"
    if status_set == {"engineer_verified"}:
        return "engineer_verified"
    if status_set <= {"explicit_design_input", "engineer_verified"}:
        return "explicit_design_input"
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
