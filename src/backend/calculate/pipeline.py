"""Main orchestration pipeline for the SCAFFOLD Electrical Calculation Engine.

Pipeline: Input → Sanitize → Derate → Balance → Calculate → Inject → Result

Every step logs with a ``[PIPELINE]`` prefix.  Errors are collected into
a list so that downstream steps can still execute where possible.

References:
    NEC NFPA 70 — National Electrical Code
    IEC 60364 — Low-voltage electrical installations
    วสท. 2564 — มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from .config import CalculateConfig
from .models.contracts import (
    BreakerSelection,
    BreakerType,
    CircuitGroup,
    ComplianceIssue,
    DesignRequest,
    DesignResult,
    LoadSpec,
    LoadType,
    VoltageType,
    WireSizingResult,
    ConductorMaterial,
)

# ── Core modules ────────────────────────────────────────────────────────────
from .core.load_calculator import LoadCalculator
from .core.wire_sizer import WireSizer
from .core.breaker_selector import BreakerSelector
from .core.conduit_sizer import ConduitSizer
from .core.compliance_checker import ComplianceChecker
from .core.circuit_grouper import CircuitGrouper
from .core.lighting_calculator import LightingCalculator
from .core.room_defaults import RoomDefaults
from .core.result_builder import ResultBuilder
from .core.voltage_drop import VoltageDropCalculator
from .core.derating import DeratingCalculator

# ── Context injectors ───────────────────────────────────────────────────────
from .context.input_sanitizer import InputSanitizer
from .context.derating_injector import DeratingInjector
from .context.phase_balance import PhaseBalanceInjector
from .context.ka_rating_injector import KaRatingInjector
from .context.ng_link_injector import NgLinkInjector
from .context.solar_cell import SolarCellInjector
from .context.ev_charger import EVChargerInjector
from .context.three_phase import ThreePhaseInjector
from .context.service_vd import ServiceVDInjector

logger = logging.getLogger(__name__)

_PIPELINE_PREFIX = "[PIPELINE]"


def _pipeline_log(level: int, msg: str, *args: Any, **kwargs: Any) -> None:
    """Emit a pipeline-log message with a consistent prefix."""
    logger.log(level, f"{_PIPELINE_PREFIX} {msg}", *args, **kwargs)


# ── Voltage helpers ─────────────────────────────────────────────────────────

_VOLTAGE_MAP_NUMERIC: Dict[VoltageType, float] = {
    VoltageType.SINGLE_PHASE_230V: 230.0,
    VoltageType.THREE_PHASE_400V: 400.0,
    VoltageType.SINGLE_PHASE_120V: 120.0,
    VoltageType.SINGLE_PHASE_240V: 240.0,
    VoltageType.THREE_PHASE_208V: 208.0,
    VoltageType.THREE_PHASE_480V: 480.0,
}

_PHASE_COUNT: Dict[VoltageType, int] = {
    VoltageType.SINGLE_PHASE_230V: 1,
    VoltageType.THREE_PHASE_400V: 3,
    VoltageType.SINGLE_PHASE_120V: 1,
    VoltageType.SINGLE_PHASE_240V: 1,
    VoltageType.THREE_PHASE_208V: 3,
    VoltageType.THREE_PHASE_480V: 3,
}


def _is_single_phase(vt: VoltageType) -> bool:
    return _PHASE_COUNT.get(vt, 1) == 1


def _resolve_phase_type(vt: VoltageType) -> str:
    return "single" if _PHASE_COUNT.get(vt, 1) == 1 else "three"


def _numeric_voltage(vt: VoltageType, default: float = 230.0) -> float:
    return _VOLTAGE_MAP_NUMERIC.get(vt, default)


def _detect_breaker_type_for_load(
    load: LoadSpec,
    room_type_map: Dict[str, str],
) -> BreakerType:
    """Determine the appropriate breaker type for a given load.

    - Water heaters in bathrooms → RCBO
    - Outdoor / wet-location receptacles → RCBO
    - EV chargers → RCBO
    - General → STANDARD
    """
    room_type = room_type_map.get(load.room_id, "")
    wet_rooms = {"bathroom", "exterior", "outdoor", "kitchen", "garage", "basement"}

    if load.load_type == LoadType.WATER_HEATER and room_type == "bathroom":
        return BreakerType.RCBO
    if load.load_type == LoadType.EV_CHARGER:
        return BreakerType.RCBO
    if load.load_type == LoadType.RECEPTACLE and room_type in wet_rooms:
        return BreakerType.RCBO
    return BreakerType.STANDARD


def _get_phase_assignment(load: LoadSpec) -> str:
    """Safely retrieve phase_assignment from a LoadSpec (may not be set)."""
    try:
        return getattr(load, "phase_assignment", "L1")
    except Exception:
        return "L1"


# ══════════════════════════════════════════════════════════════════════════════
#  CalculationPipeline
# ══════════════════════════════════════════════════════════════════════════════


class CalculationPipeline:
    """Complete electrical calculation pipeline — 8-step orchestration.

    Orchestrates ALL modules in the correct sequence:

      0. PRE-FLIGHT   — InputSanitizer
      1. AUTO-FILL    — LightingCalculator + RoomDefaults
      2. DERATE       — DeratingInjector
      3. BALANCE      — PhaseBalanceInjector (3-phase only)
      4. CALCULATE    — LoadCalculator → CircuitGrouper → WireSizer →
                        BreakerSelector → ConduitSizer
      5. COMPLIANCE   — ComplianceChecker
      6. SPECIAL      — SolarCellInjector / EVChargerInjector /
                        ThreePhaseInjector / ServiceVDInjector
      7. SAFETY       — KaRatingInjector + NgLinkInjector
      8. BUILD        — ResultBuilder.assemble
    """

    def __init__(self) -> None:
        """Initialise ALL modules."""
        self.config = CalculateConfig()

        # Core calculators
        self.load_calc = LoadCalculator()
        self.wire_sizer = WireSizer()
        self.breaker_sel = BreakerSelector()
        self.conduit_sizer = ConduitSizer()
        self.compliance = ComplianceChecker()
        self.circuit_grouper = CircuitGrouper(num_floors=1)
        self.lighting_calc = LightingCalculator()
        self.room_defaults = RoomDefaults()
        self.result_builder = ResultBuilder()
        self.vd_calc = VoltageDropCalculator()
        self.derating_calc = DeratingCalculator()

        # Context injectors
        self.sanitizer = InputSanitizer()
        self.derating_inj = DeratingInjector()
        self.phase_balancer = PhaseBalanceInjector()
        self.ka_injector = KaRatingInjector()
        self.ng_injector = NgLinkInjector()
        self.solar_injector = SolarCellInjector()
        self.ev_injector = EVChargerInjector()
        self.three_phase_inj = ThreePhaseInjector()
        self.service_vd_inj = ServiceVDInjector()

        _pipeline_log(logging.INFO, "Pipeline initialised with %d modules", 20)

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def execute(self, request: DesignRequest) -> DesignResult:
        """Execute the complete 8-step pipeline.

        Args:
            request: Complete electrical design request.

        Returns:
            Complete DesignResult with calculations, wire sizing, breaker
            selections, conduit sizing, compliance report, and metadata.
        """
        pipeline_errors: List[str] = []
        pipeline_warnings: List[str] = []

        _pipeline_log(logging.INFO, "╔══════════════════════════════════════╗")
        _pipeline_log(logging.INFO, "║  PIPELINE EXECUTE — %s  ║", request.session_id)
        _pipeline_log(logging.INFO, "╚══════════════════════════════════════╝")
        _pipeline_log(
            logging.INFO, "Project: %s | Building: %s | Voltage: %s",
            request.project_name,
            request.building_type or "N/A",
            request.service_voltage.value,
        )

        # ── Make a mutable copy of loads ──────────────────────────────────
        loads: List[LoadSpec] = list(request.loads)
        rooms = list(request.rooms)
        panels = list(request.panels)

        # Build room_type map
        room_type_map: Dict[str, str] = {r.room_id: r.room_type for r in rooms}

        # Determine floor count
        floor_set = {r.floor for r in rooms}
        num_floors = max(floor_set) if floor_set else 1

        # ──────────────────────────────────────────────────────────────────
        #  Step 0: PRE-FLIGHT — InputSanitizer
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 0/8: PRE-FLIGHT validation...")
        try:
            sanitize_result = self.sanitizer.sanitize(request)
            pipeline_warnings.extend(sanitize_result.get("warnings", []))
            if not sanitize_result["is_valid"]:
                pipeline_errors.extend(sanitize_result["errors"])
                _pipeline_log(
                    logging.ERROR,
                    "PRE-FLIGHT FAILED: %d error(s)",
                    len(sanitize_result["errors"]),
                )
                # Return early with errors
                return DesignResult(
                    request_id=request.session_id,
                    calculations={},
                    wire_sizing={},
                    breaker_selections={},
                    conduit_sizing={},
                    compliance_report={},
                    grouped_circuits=[],
                    warnings=pipeline_warnings,
                    errors=pipeline_errors,
                )
            _pipeline_log(logging.INFO, "Step 0/8: PRE-FLIGHT passed.")
        except Exception as exc:
            pipeline_errors.append(f"PRE-FLIGHT exception: {exc}")
            _pipeline_log(logging.ERROR, "PRE-FLIGHT exception: %s", exc)

        # ──────────────────────────────────────────────────────────────────
        #  Step 1: AUTO-FILL — Lighting + Receptacles
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 1/8: AUTO-FILL loads...")
        try:
            if not loads and rooms:
                _pipeline_log(logging.INFO, "No loads defined — auto-filling from rooms")
                lighting_loads = self.lighting_calc.auto_fill(rooms)
                receptacle_loads = self.room_defaults.auto_fill_outlets(rooms)
                loads = lighting_loads + receptacle_loads
                _pipeline_log(
                    logging.INFO,
                    "Auto-filled %d lighting + %d receptacle loads",
                    len(lighting_loads),
                    len(receptacle_loads),
                )
            else:
                _pipeline_log(
                    logging.INFO,
                    "Using %d user-defined loads (auto-fill skipped)",
                    len(loads),
                )
        except Exception as exc:
            pipeline_errors.append(f"AUTO-FILL exception: {exc}")
            _pipeline_log(logging.ERROR, "AUTO-FILL exception: %s", exc)

        # ──────────────────────────────────────────────────────────────────
        #  Step 2: DERATE — DeratingInjector
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 2/8: DERATE loads...")
        try:
            site_dict: Dict[str, Any] = {}
            if request.site_context is not None:
                site_dict = request.site_context.model_dump()
            self.derating_inj.inject(loads, site_dict)
            _pipeline_log(logging.INFO, "Derating applied to %d loads", len(loads))
        except Exception as exc:
            pipeline_errors.append(f"DERATE exception: {exc}")
            _pipeline_log(logging.ERROR, "DERATE exception: %s", exc)

        # ──────────────────────────────────────────────────────────────────
        #  Step 3: BALANCE — PhaseBalanceInjector
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 3/8: BALANCE phases...")
        try:
            self.phase_balancer.inject(loads, request.service_voltage)
            _pipeline_log(logging.INFO, "Phase balancing complete")
        except Exception as exc:
            pipeline_errors.append(f"BALANCE exception: {exc}")
            _pipeline_log(logging.ERROR, "BALANCE exception: %s", exc)

        # ──────────────────────────────────────────────────────────────────
        #  Step 4a: CALCULATE — Load currents
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 4a/8: CALCULATE load currents...")
        calc_results: Dict[str, Any] = {}
        load_currents: Dict[str, float] = {}
        try:
            for load in loads:
                current = self.load_calc.calculate_load_current(load)
                load_currents[load.load_id] = round(current, 2)

            # Panel load calculations
            panel_loads_dict: Dict[str, Any] = {}
            for panel in panels:
                pl = self.load_calc.calculate_panel_load(panel, loads)
                panel_loads_dict[panel.id] = pl

            calc_results["load_currents"] = load_currents
            calc_results["panel_loads"] = panel_loads_dict
            _pipeline_log(
                logging.INFO,
                "Calculated currents for %d loads, %d panels",
                len(load_currents),
                len(panels),
            )
        except Exception as exc:
            pipeline_errors.append(f"CALCULATE (load) exception: {exc}")
            _pipeline_log(logging.ERROR, "CALCULATE (load) exception: %s", exc)

        # ──────────────────────────────────────────────────────────────────
        #  Step 4b: Group circuits
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 4b/8: GROUP circuits...")
        try:
            self.circuit_grouper = CircuitGrouper(num_floors=num_floors)
            circuits: List[CircuitGroup] = self.circuit_grouper.group(loads)
            calc_results["circuits"] = [c.model_dump() for c in circuits]
            _pipeline_log(logging.INFO, "Grouped into %d circuits", len(circuits))
        except Exception as exc:
            pipeline_errors.append(f"GROUP exception: {exc}")
            _pipeline_log(logging.ERROR, "GROUP exception: %s", exc)
            circuits = []

        # ──────────────────────────────────────────────────────────────────
        #  Step 4c: Wire sizing per circuit + Breaker selection + Conduit
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 4c/8: WIRE sizing + BREAKER selection...")

        wire_sizing: Dict[str, WireSizingResult] = {}
        breaker_selections: Dict[str, BreakerSelection] = {}
        conduit_sizing: Dict[str, Any] = {}

        try:
            for circuit in circuits:
                circuit_id = circuit.circuit_id
                circuit_type = circuit.circuit_type

                # Determine voltage
                if circuit.voltage is not None:
                    v_type = circuit.voltage
                else:
                    v_type = VoltageType.SINGLE_PHASE_230V
                v_numeric = _numeric_voltage(v_type)
                phase_type = _resolve_phase_type(v_type)
                num_poles = 1 if phase_type == "single" else 3

                # Find the circuit loads to pick the "representative" distance
                circuit_loads = [ld for ld in loads if ld.load_id in circuit.loads]
                distance_m = 20.0  # default
                for ld in circuit_loads:
                    if ld.branch_distance_m is not None and ld.branch_distance_m > 0:
                        distance_m = ld.branch_distance_m
                        break

                # Determine if continuous
                is_cont = any(getattr(ld, "is_continuous", False) for ld in circuit_loads)

                # Wire sizing
                try:
                    # Use the larger of individual load currents or circuit current
                    sizing_current = max(
                        circuit.total_current,
                        max((load_currents.get(lid, 0.0) for lid in circuit.loads), default=0.0),
                    )
                    if sizing_current <= 0:
                        sizing_current = circuit.total_power / v_numeric if v_numeric > 0 else 1.0

                    load_type_str = circuit_type

                    wire_result = self.wire_sizer.size_with_vd(
                        current=sizing_current,
                        distance_m=distance_m,
                        voltage=v_numeric,
                        max_vd_percent=self.config.VD_LIMIT_BRANCH_PERCENT,
                        material=ConductorMaterial.COPPER,
                        ambient_temp_c=self.config.DEFAULT_AMBIENT_TEMP_C,
                        num_conductors=3,
                        power_factor=self.config.DEFAULT_POWER_FACTOR,
                        load_type=load_type_str,
                        breaker_rating=None,
                    )
                    wire_sizing[circuit_id] = wire_result
                except (ValueError, Exception) as exc:
                    pipeline_warnings.append(
                        f"Wire sizing failed for {circuit_id}: {exc}"
                    )
                    wire_sizing[circuit_id] = WireSizingResult(
                        wire_size="unknown",
                        ampacity=0,
                        voltage_drop=0.0,
                        voltage_drop_percent=0.0,
                        material=ConductorMaterial.COPPER,
                        sized_for="error",
                    )

                # Breaker selection
                try:
                    # Determine breaker type
                    btype = BreakerType.STANDARD
                    # Check if any load in this circuit is a water heater in bathroom
                    for ld in circuit_loads:
                        detected = _detect_breaker_type_for_load(ld, room_type_map)
                        if detected != BreakerType.STANDARD:
                            btype = detected
                            break
                    # Receptacle circuits with bathroom loads → RCBO
                    if circuit_type == "receptacle":
                        for ld in circuit_loads:
                            rt = room_type_map.get(ld.room_id, "")
                            if rt in ("bathroom", "exterior", "outdoor"):
                                btype = BreakerType.RCBO
                                break

                    if btype == BreakerType.RCBO:
                        breaker = self.breaker_sel.select_rcbo(
                            load_current=circuit.total_current,
                            poles=num_poles,
                            trip_current_ma=30,
                        )
                    else:
                        breaker = self.breaker_sel.select(
                            load_current=circuit.total_current,
                            poles=num_poles,
                            breaker_type=btype,
                            continuous_load=is_cont,
                        )
                    breaker_selections[circuit_id] = breaker
                except (ValueError, Exception) as exc:
                    pipeline_warnings.append(
                        f"Breaker selection failed for {circuit_id}: {exc}"
                    )
                    breaker_selections[circuit_id] = BreakerSelection(
                        breaker_rating=0,
                        poles=num_poles,
                        breaker_type=BreakerType.STANDARD,
                        load_current=circuit.total_current,
                    )

                # Conduit sizing
                try:
                    ws = wire_sizing.get(circuit_id)
                    if ws and ws.wire_size != "unknown":
                        phase_count = 2 if _is_single_phase(v_type) else 3
                        conduit_result = self.conduit_sizer.size_for_circuit(
                            phase_wire=ws.wire_size,
                            num_phases=phase_count,
                            neutral_wire=ws.wire_size,
                            ground_wire=ws.wire_size,  # same as phase for simplicity
                        )
                        conduit_sizing[circuit_id] = conduit_result
                    else:
                        conduit_sizing[circuit_id] = {
                            "conduit_size": "unknown",
                            "fill_percentage": 0.0,
                            "max_fill_percentage": 40.0,
                            "is_compliant": False,
                            "wire_details": [],
                        }
                except (ValueError, Exception) as exc:
                    pipeline_warnings.append(
                        f"Conduit sizing failed for {circuit_id}: {exc}"
                    )

            _pipeline_log(
                logging.INFO,
                "Wired %d circuits, selected breakers for %d, sized conduit for %d",
                len(wire_sizing),
                len(breaker_selections),
                len(conduit_sizing),
            )
        except Exception as exc:
            pipeline_errors.append(f"CALCULATE (wire/breaker) exception: {exc}")
            _pipeline_log(logging.ERROR, "CALCULATE (wire/breaker) exception: %s", exc)

        # ──────────────────────────────────────────────────────────────────
        #  Step 5: COMPLIANCE — ComplianceChecker
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 5/8: COMPLIANCE check...")
        compliance_report: Dict[str, List[ComplianceIssue]] = {}
        try:
            ws_dict: Dict[str, Any] = {
                k: v.model_dump() for k, v in wire_sizing.items()
            }
            compliance_result = self.compliance.check(request, wire_sizing=ws_dict)
            compliance_report["all"] = compliance_result.get("issues", [])
            compliance_report["warnings"] = compliance_result.get("warnings", [])
            is_compliant = compliance_result.get("compliant", True)
            _pipeline_log(
                logging.INFO,
                "Compliance: %s (%d issues, %d warnings)",
                "PASS" if is_compliant else "FAIL",
                len(compliance_report.get("all", [])),
                len(compliance_report.get("warnings", [])),
            )
        except Exception as exc:
            pipeline_errors.append(f"COMPLIANCE exception: {exc}")
            _pipeline_log(logging.ERROR, "COMPLIANCE exception: %s", exc)

        # ──────────────────────────────────────────────────────────────────
        #  Step 6: SPECIAL SYSTEMS
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 6/8: SPECIAL systems...")

        # Build a minimal DesignResult for injectors
        intermediate_result = DesignResult(
            request_id=request.session_id,
            calculations=calc_results,
            wire_sizing=wire_sizing,
            breaker_selections=breaker_selections,
            conduit_sizing={},  # will be re-assembled later
            compliance_report=compliance_report,
            grouped_circuits=circuits,
            warnings=list(pipeline_warnings),
            errors=list(pipeline_errors),
        )

        # 6a. Solar
        try:
            if self.solar_injector.should_inject(request):
                intermediate_result = self.solar_injector.inject(request, intermediate_result)
                _pipeline_log(logging.INFO, "Solar PV injection complete")
        except Exception as exc:
            pipeline_errors.append(f"SOLAR exception: {exc}")
            _pipeline_log(logging.ERROR, "SOLAR exception: %s", exc)

        # 6b. EV Charger
        try:
            if self.ev_injector.should_inject(request):
                intermediate_result = self.ev_injector.inject(request, intermediate_result)
                _pipeline_log(logging.INFO, "EV Charger injection complete")
        except Exception as exc:
            pipeline_errors.append(f"EV exception: {exc}")
            _pipeline_log(logging.ERROR, "EV exception: %s", exc)

        # 6c. Three-phase
        try:
            if self.three_phase_inj.should_inject(request):
                intermediate_result = self.three_phase_inj.inject(request, intermediate_result)
                _pipeline_log(logging.INFO, "Three-phase injection complete")
        except Exception as exc:
            pipeline_errors.append(f"THREE-PHASE exception: {exc}")
            _pipeline_log(logging.ERROR, "THREE-PHASE exception: %s", exc)

        # 6d. Service VD
        try:
            if self.service_vd_inj.should_inject(request):
                intermediate_result = self.service_vd_inj.inject(request, intermediate_result)
                _pipeline_log(logging.INFO, "Service VD injection complete")
        except Exception as exc:
            pipeline_errors.append(f"SERVICE-VD exception: {exc}")
            _pipeline_log(logging.ERROR, "SERVICE-VD exception: %s", exc)

        # Refresh wire_sizing and breaker_selections (may have been modified)
        wire_sizing = intermediate_result.wire_sizing
        breaker_selections = intermediate_result.breaker_selections
        pipeline_warnings = list(intermediate_result.warnings)
        pipeline_errors = list(intermediate_result.errors)

        # ──────────────────────────────────────────────────────────────────
        #  Step 7: SAFETY — KaRatingInjector + NgLinkInjector
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 7/8: SAFETY checks...")

        try:
            # Rebuild intermediate with conduit data.
            # Use intermediate_result.calculations (may have been enriched by
            # SolarCellInjector, EVChargerInjector, etc.) or fall back to calc_results.
            enriched_calculations = intermediate_result.calculations or calc_results
            intermediate_result = DesignResult(
                request_id=request.session_id,
                calculations=enriched_calculations,
                wire_sizing=wire_sizing,
                breaker_selections=breaker_selections,
                conduit_sizing=conduit_sizing,
                compliance_report=compliance_report,
                grouped_circuits=circuits,
                warnings=list(pipeline_warnings),
                errors=list(pipeline_errors),
            )

            intermediate_result = self.ka_injector.inject(intermediate_result, site_dict)
            _pipeline_log(logging.INFO, "kA rating injection complete")
        except Exception as exc:
            pipeline_errors.append(f"KA-RATING exception: {exc}")
            _pipeline_log(logging.ERROR, "KA-RATING exception: %s", exc)

        try:
            intermediate_result = self.ng_injector.inject(intermediate_result, site_dict)
            _pipeline_log(logging.INFO, "N-G Link injection complete")
        except Exception as exc:
            pipeline_errors.append(f"NG-LINK exception: {exc}")
            _pipeline_log(logging.ERROR, "NG-LINK exception: %s", exc)

        # Refresh
        pipeline_warnings = list(intermediate_result.warnings)
        pipeline_errors = list(intermediate_result.errors)

        # ──────────────────────────────────────────────────────────────────
        #  Step 8: BUILD — ResultBuilder.assemble
        # ──────────────────────────────────────────────────────────────────
        _pipeline_log(logging.INFO, "Step 8/8: BUILD final result...")

        try:
            # Build compliance report as Dict[str, List[ComplianceIssue]]
            comp_out: Dict[str, List[ComplianceIssue]] = {}
            for cat, issues in compliance_report.items():
                validated: List[ComplianceIssue] = []
                for iss in issues:
                    if isinstance(iss, ComplianceIssue):
                        validated.append(iss)
                    elif isinstance(iss, dict):
                        try:
                            validated.append(ComplianceIssue(**iss))
                        except Exception:
                            pass
                comp_out[cat] = validated

            final_result = self.result_builder.build(
                request=request,
                calculations=enriched_calculations,
                wire_sizing=wire_sizing,
                breaker_selections=breaker_selections,
                conduit_sizing=conduit_sizing,
                compliance_report=comp_out,
                grouped_circuits=circuits,
                warnings=pipeline_warnings,
                errors=pipeline_errors,
            )
        except Exception as exc:
            pipeline_errors.append(f"BUILD exception: {exc}")
            _pipeline_log(logging.ERROR, "BUILD exception: %s", exc)
            final_result = DesignResult(
                request_id=request.session_id,
                calculations=intermediate_result.calculations if intermediate_result.calculations else calc_results,
                wire_sizing=wire_sizing,
                breaker_selections=breaker_selections,
                conduit_sizing=conduit_sizing,
                compliance_report=compliance_report,
                grouped_circuits=circuits,
                warnings=pipeline_warnings,
                errors=pipeline_errors,
            )

        _pipeline_log(
            logging.INFO,
            "╔══════════════════════════════════════╗\n"
            "║  PIPELINE COMPLETE — %-20s  ║\n"
            "║  Circuits: %-3d  |  Warnings: %-3d  |  Errors: %-3d  ║\n"
            "╚══════════════════════════════════════╝",
            request.session_id,
            len(final_result.grouped_circuits) if final_result.grouped_circuits else 0,
            len(final_result.warnings) if final_result.warnings else 0,
            len(final_result.errors) if final_result.errors else 0,
        )

        return final_result

    # ──────────────────────────────────────────────────────────────────────────
    #  execute_quick — lightweight variant
    # ──────────────────────────────────────────────────────────────────────────

    def execute_quick(self, request: DesignRequest) -> Dict[str, Any]:
        """Quick calculation without special systems — for fast responses.

        Runs Steps 0–5 only (no solar, EV, three-phase, service VD, kA, NG).
        Returns a plain dict instead of a full DesignResult for speed.

        Args:
            request: The design request.

        Returns:
            Dict with keys:
                - wire_sizing: per-circuit wire sizes
                - breaker_selections: per-circuit breaker data
                - compliance: compliance check summary
                - circuits: grouped circuit summary
                - warnings: list of warning strings
                - errors: list of error strings
        """
        errors: List[str] = []
        warnings: List[str] = []

        # Steps 0–5 same as execute()
        sanitize_result = self.sanitizer.sanitize(request)
        warnings.extend(sanitize_result.get("warnings", []))
        if not sanitize_result["is_valid"]:
            return {
                "wire_sizing": {},
                "breaker_selections": {},
                "compliance": {"compliant": False, "issues": sanitize_result["errors"]},
                "circuits": [],
                "warnings": warnings,
                "errors": sanitize_result["errors"],
            }

        loads = list(request.loads)
        rooms = list(request.rooms)

        # Auto-fill
        if not loads and rooms:
            loads = self.lighting_calc.auto_fill(rooms) + self.room_defaults.auto_fill_outlets(rooms)

        # Derate
        site_dict: Dict[str, Any] = {}
        if request.site_context is not None:
            site_dict = request.site_context.model_dump()
        self.derating_inj.inject(loads, site_dict)

        # Balance
        self.phase_balancer.inject(loads, request.service_voltage)

        # Group
        floor_set = {r.floor for r in rooms}
        num_floors = max(floor_set) if floor_set else 1
        self.circuit_grouper = CircuitGrouper(num_floors=num_floors)
        circuits = self.circuit_grouper.group(loads)

        # Wire + Breaker for each circuit
        room_type_map: Dict[str, str] = {r.room_id: r.room_type for r in rooms}
        wire_sizing: Dict[str, Any] = {}
        breaker_sel: Dict[str, Any] = {}

        for circuit in circuits:
            cid = circuit.circuit_id
            v_type = circuit.voltage or VoltageType.SINGLE_PHASE_230V
            v_num = _numeric_voltage(v_type)
            phase_type = _resolve_phase_type(v_type)
            num_poles = 1 if phase_type == "single" else 3
            distance_m = 20.0

            circuit_loads = [ld for ld in loads if ld.load_id in circuit.loads]
            for ld in circuit_loads:
                if ld.branch_distance_m is not None and ld.branch_distance_m > 0:
                    distance_m = ld.branch_distance_m
                    break

            try:
                wire_res = self.wire_sizer.size_with_vd(
                    current=circuit.total_current,
                    distance_m=distance_m,
                    voltage=v_num,
                    max_vd_percent=self.config.VD_LIMIT_BRANCH_PERCENT,
                    material=ConductorMaterial.COPPER,
                    ambient_temp_c=self.config.DEFAULT_AMBIENT_TEMP_C,
                    num_conductors=3,
                    power_factor=self.config.DEFAULT_POWER_FACTOR,
                    load_type=circuit.circuit_type,
                )
                wire_sizing[cid] = {
                    "wire_size": wire_res.wire_size,
                    "ampacity": wire_res.ampacity,
                    "voltage_drop_percent": wire_res.voltage_drop_percent,
                    "sized_for": wire_res.sized_for,
                }
            except (ValueError, Exception) as exc:
                warnings.append(f"Quick wire sizing failed for {cid}: {exc}")
                wire_sizing[cid] = {"wire_size": "unknown", "ampacity": 0, "voltage_drop_percent": 0.0, "sized_for": "error"}

            try:
                btype = BreakerType.STANDARD
                for ld in circuit_loads:
                    detected = _detect_breaker_type_for_load(ld, room_type_map)
                    if detected != BreakerType.STANDARD:
                        btype = detected
                        break

                is_cont = any(getattr(ld, "is_continuous", False) for ld in circuit_loads)
                if btype == BreakerType.RCBO:
                    brk = self.breaker_sel.select_rcbo(circuit.total_current, poles=num_poles)
                else:
                    brk = self.breaker_sel.select(circuit.total_current, poles=num_poles, breaker_type=btype, continuous_load=is_cont)
                breaker_sel[cid] = {
                    "breaker_rating": brk.breaker_rating,
                    "poles": brk.poles,
                    "breaker_type": brk.breaker_type.value,
                    "load_current": brk.load_current,
                }
            except (ValueError, Exception) as exc:
                warnings.append(f"Quick breaker selection failed for {cid}: {exc}")
                breaker_sel[cid] = {"breaker_rating": 0, "poles": num_poles, "breaker_type": "standard", "load_current": 0.0}

        # Compliance
        ws_dict_for_check: Dict[str, Any] = {}
        for k, v in wire_sizing.items():
            if isinstance(v, dict):
                ws_dict_for_check[k] = v
        compliance_result = self.compliance.check(request, wire_sizing=ws_dict_for_check)

        return {
            "wire_sizing": wire_sizing,
            "breaker_selections": breaker_sel,
            "compliance": {
                "compliant": compliance_result.get("compliant", True),
                "issue_count": len(compliance_result.get("issues", [])),
                "warning_count": len(compliance_result.get("warnings", [])),
            },
            "circuits": [
                {
                    "circuit_id": c.circuit_id,
                    "circuit_name": c.circuit_name,
                    "circuit_type": c.circuit_type,
                    "total_current": c.total_current,
                    "total_power": c.total_power,
                    "load_count": len(c.loads),
                }
                for c in circuits
            ],
            "warnings": warnings,
            "errors": errors,
        }
