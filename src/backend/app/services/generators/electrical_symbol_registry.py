"""Renderer-neutral electrical symbol vocabulary.

The registry describes semantic ports and simple drawing primitives only.
PDF and DXF renderers translate the same normalized geometry into their own
coordinate systems; neither renderer may infer electrical connectivity.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class SymbolPort:
    name: str
    x: float
    y: float


@dataclass(frozen=True)
class SymbolPrimitive:
    kind: str
    points: tuple[tuple[float, float], ...] = ()
    radius: float = 0.0
    width: float = 0.0
    height: float = 0.0
    dashed: bool = False


@dataclass(frozen=True)
class ElectricalSymbolDefinition:
    semantic_type: str
    label: str
    dxf_block_name: str
    ports: tuple[SymbolPort, ...]
    primitives: tuple[SymbolPrimitive, ...]


def _line(
    start: tuple[float, float],
    end: tuple[float, float],
    *,
    dashed: bool = False,
) -> SymbolPrimitive:
    return SymbolPrimitive(kind="line", points=(start, end), dashed=dashed)


def _rect(width: float, height: float, *, dashed: bool = False) -> SymbolPrimitive:
    return SymbolPrimitive(kind="rect", width=width, height=height, dashed=dashed)


def _circle(radius: float) -> SymbolPrimitive:
    return SymbolPrimitive(kind="circle", radius=radius)


VERTICAL_PORTS = (
    SymbolPort("incoming", 0.0, 1.0),
    SymbolPort("outgoing", 0.0, -1.0),
)
HORIZONTAL_PORTS = (
    SymbolPort("incoming", -1.0, 0.0),
    SymbolPort("outgoing", 1.0, 0.0),
)

# One normalized symbol unit equals 150 mm in editable DXF model space.
# PDF uses its own scale, while topology ports remain renderer-neutral.
DXF_SYMBOL_UNIT_MM = 150.0

# Presentation dimensions only, not equipment ratings or IEC certification.
SLD_PRESENTATION_PROFILE = "scaffold.sld-paper-symbols/2"
SLD_PAPER_UNITS_MM: dict[str, float] = {
    "utility_supply": 4.0, "fuse": 5.0, "energy_meter": 5.0,
    "current_transformer": 4.0, "main_breaker": 4.0, "panel_bus": 4.0,
    "branch_breaker": 3.0, "rcd": 3.5, "load_terminal": 3.0,
    "phase_indicator": 4.0, "neutral_bus": 4.0, "ground_bus": 4.0,
    "earth": 4.0, "future_connection": 4.0, "pv_array": 5.0,
    "dc_isolator": 4.0, "inverter": 5.0, "ac_isolator": 4.0,
    "pv_protection": 4.0, "surge_breaker": 3.0, "surge_protection": 4.0,
}


SYMBOL_REGISTRY: dict[str, ElectricalSymbolDefinition] = {
    "utility_supply": ElectricalSymbolDefinition(
        "utility_supply",
        "Utility supply",
        "SCAFFOLD-E-UTILITY",
        (SymbolPort("outgoing", 0.0, -1.0),),
        (
            _line((-0.8, 0.0), (0.8, 0.0)),
            _line((-0.65, 0.0), (-0.45, 0.45)),
            _line((0.65, 0.0), (0.45, 0.45)),
            _line((0.0, 0.0), (0.0, -1.0)),
        ),
    ),
    "fuse": ElectricalSymbolDefinition(
        "fuse",
        "Fuse",
        "SCAFFOLD-E-FUSE",
        VERTICAL_PORTS,
        (
            _line((0.0, 1.0), (0.0, 0.6)),
            _rect(0.6, 1.2),
            _line((0.0, 0.6), (0.0, -0.6)),
            _line((0.0, -0.6), (0.0, -1.0)),
        ),
    ),
    "energy_meter": ElectricalSymbolDefinition(
        "energy_meter",
        "Energy meter",
        "SCAFFOLD-E-METER",
        VERTICAL_PORTS,
        (_circle(0.8), _line((0.0, 1.0), (0.0, 0.8)),
         _line((0.0, -0.8), (0.0, -1.0))),
    ),
    "current_transformer": ElectricalSymbolDefinition(
        "current_transformer",
        "Current transformer",
        "SCAFFOLD-E-CT",
        VERTICAL_PORTS,
        (_circle(0.75), _line((0.0, 1.0), (0.0, -1.0)),
         _line((0.75, 0.25), (1.2, 0.25)),
         _line((0.75, -0.25), (1.2, -0.25))),
    ),
    "main_breaker": ElectricalSymbolDefinition(
        "main_breaker",
        "Main breaker",
        "SCAFFOLD-E-MAIN-BREAKER",
        VERTICAL_PORTS,
        (
            _line((0.0, 1.0), (0.0, 0.3)),
            _line((-0.15, 0.3), (0.15, 0.3)),
            _line((0.0, 0.3), (0.55, -0.35)),
            _line((-0.15, -0.45), (0.15, -0.45)),
            _line((0.25, -0.05), (0.55, -0.05)),
            _line((0.55, -0.05), (0.55, 0.2)),
            _line((0.0, -0.45), (0.0, -1.0)),
        ),
    ),
    "panel_bus": ElectricalSymbolDefinition(
        "panel_bus",
        "Panel bus",
        "SCAFFOLD-E-PANEL-BUS",
        (
            SymbolPort("incoming", 0.0, 1.0),
            SymbolPort("branch", 1.0, 0.0),
            SymbolPort("neutral", -0.35, -1.0),
            SymbolPort("ground", 0.35, -1.0),
            SymbolPort("solar", -1.0, 0.0),
        ),
        (_rect(1.8, 0.8), _line((-0.9, 0.0), (0.9, 0.0)),
         _line((0.0, 1.0), (0.0, 0.4)),
         _line((0.9, 0.0), (1.0, 0.0)),
         _line((-0.9, 0.0), (-1.0, 0.0)),
         _line((-0.35, -0.4), (-0.35, -1.0)),
         _line((0.35, -0.4), (0.35, -1.0))),
    ),
    "branch_breaker": ElectricalSymbolDefinition(
        "branch_breaker",
        "Branch breaker",
        "SCAFFOLD-E-BRANCH-BREAKER",
        VERTICAL_PORTS,
        (
            _line((0.0, 1.0), (0.0, 0.3)),
            _line((-0.15, 0.3), (0.15, 0.3)),
            _line((0.0, 0.3), (0.45, -0.35)),
            _line((-0.15, -0.45), (0.15, -0.45)),
            _line((0.2, -0.05), (0.45, -0.05)),
            _line((0.45, -0.05), (0.45, 0.2)),
            _line((0.0, -0.45), (0.0, -1.0)),
        ),
    ),
    "rcd": ElectricalSymbolDefinition(
        "rcd",
        "RCD / RCBO",
        "SCAFFOLD-E-RCD",
        VERTICAL_PORTS,
        (_rect(1.2, 0.9), _circle(0.35),
         _line((0.0, 1.0), (0.0, -1.0)),
         _line((0.35, 0.0), (0.6, 0.0))),
    ),
    "load_terminal": ElectricalSymbolDefinition(
        "load_terminal",
        "Load terminal",
        "SCAFFOLD-E-LOAD",
        (SymbolPort("incoming", 0.0, 1.0),),
        (_circle(0.42), _line((0.0, 1.0), (0.0, 0.42))),
    ),
    "phase_indicator": ElectricalSymbolDefinition(
        "phase_indicator",
        "Phase indicator",
        "SCAFFOLD-E-PHASE-INDICATOR",
        (SymbolPort("incoming", -1.0, 0.0),),
        (_circle(0.5), _line((-0.35, -0.35), (0.35, 0.35)),
         _line((-0.35, 0.35), (0.35, -0.35)),
         _line((-1.0, 0.0), (-0.5, 0.0))),
    ),
    "neutral_bus": ElectricalSymbolDefinition(
        "neutral_bus",
        "Neutral bus",
        "SCAFFOLD-E-NEUTRAL-BUS",
        VERTICAL_PORTS,
        (_line((-0.8, 0.0), (0.8, 0.0)), _line((0.0, 1.0), (0.0, -1.0))),
    ),
    "ground_bus": ElectricalSymbolDefinition(
        "ground_bus",
        "Ground bus",
        "SCAFFOLD-E-GROUND-BUS",
        VERTICAL_PORTS,
        (_line((-0.8, 0.0), (0.8, 0.0)), _line((0.0, 1.0), (0.0, -1.0))),
    ),
    "earth": ElectricalSymbolDefinition(
        "earth",
        "Earth",
        "SCAFFOLD-E-EARTH",
        (SymbolPort("incoming", 0.0, 1.0),),
        (
            _line((0.0, 1.0), (0.0, 0.3)),
            _line((-0.75, 0.3), (0.75, 0.3)),
            _line((-0.5, 0.0), (0.5, 0.0)),
            _line((-0.25, -0.3), (0.25, -0.3)),
        ),
    ),
    "future_connection": ElectricalSymbolDefinition(
        "future_connection",
        "Future connection",
        "SCAFFOLD-E-FUTURE",
        HORIZONTAL_PORTS,
        (_rect(1.5, 0.9, dashed=True),
         _line((-1.0, 0.0), (-0.75, 0.0), dashed=True),
         _line((0.75, 0.0), (1.0, 0.0), dashed=True)),
    ),
    "pv_array": ElectricalSymbolDefinition(
        "pv_array",
        "PV array",
        "SCAFFOLD-E-PV-ARRAY",
        (SymbolPort("dc_out", 1.0, 0.0), SymbolPort("ground", 0.0, -1.0)),
        (
            _rect(1.6, 1.0),
            _line((-0.8, 0.0), (0.8, 0.0)),
            _line((0.0, -0.5), (0.0, 0.5)),
            _line((0.8, 0.0), (1.0, 0.0)),
            _line((0.0, -0.5), (0.0, -1.0)),
        ),
    ),
    "dc_isolator": ElectricalSymbolDefinition(
        "dc_isolator",
        "DC isolator",
        "SCAFFOLD-E-DC-ISOLATOR",
        HORIZONTAL_PORTS,
        (_line((-1.0, 0.0), (-0.35, 0.0)),
         _line((-0.35, 0.0), (0.35, 0.45)),
         _line((0.35, -0.15), (0.35, 0.15)),
         _line((0.35, 0.0), (1.0, 0.0))),
    ),
    "inverter": ElectricalSymbolDefinition(
        "inverter",
        "Inverter",
        "SCAFFOLD-E-SOLAR-INVERTER",
        (SymbolPort("dc_in", -1.0, 0.0), SymbolPort("ac_out", 1.0, 0.0)),
        (_rect(1.5, 1.1), _line((-0.55, 0.35), (0.55, -0.35)),
         _line((-1.0, 0.0), (-0.75, 0.0)),
         _line((0.75, 0.0), (1.0, 0.0)),
         _line((-0.5, -0.1), (-0.15, -0.1)),
         _line((0.15, 0.15), (0.3, 0.3)),
         _line((0.3, 0.3), (0.5, 0.15))),
    ),
    "ac_isolator": ElectricalSymbolDefinition(
        "ac_isolator",
        "AC isolator",
        "SCAFFOLD-E-AC-ISOLATOR",
        HORIZONTAL_PORTS,
        (_line((-1.0, 0.0), (-0.35, 0.0)),
         _line((-0.35, 0.0), (0.35, 0.45)),
         _line((0.35, -0.15), (0.35, 0.15)),
         _line((0.35, 0.0), (1.0, 0.0))),
    ),
    "pv_protection": ElectricalSymbolDefinition(
        "pv_protection",
        "PV AC protection",
        "SCAFFOLD-E-PV-PROTECTION",
        HORIZONTAL_PORTS,
        (_rect(1.1, 0.8), _line((-1.0, 0.0), (-0.3, 0.0)),
         _line((-0.3, 0.0), (0.3, 0.3)),
         _line((0.3, 0.0), (1.0, 0.0))),
    ),
    "surge_breaker": ElectricalSymbolDefinition(
        "surge_breaker",
        "Surge device breaker",
        "SCAFFOLD-E-SURGE-BREAKER",
        VERTICAL_PORTS,
        (
            _line((0.0, 1.0), (0.0, 0.3)),
            _line((-0.15, 0.3), (0.15, 0.3)),
            _line((0.0, 0.3), (0.45, -0.35)),
            _line((-0.15, -0.45), (0.15, -0.45)),
            _line((0.2, -0.05), (0.45, -0.05)),
            _line((0.45, -0.05), (0.45, 0.2)),
            _line((0.0, -0.45), (0.0, -1.0)),
        ),
    ),
    # The box with the lightning sign, down to the earth sign of the panel earth bar.
    "surge_protection": ElectricalSymbolDefinition(
        "surge_protection",
        "Surge protective device",
        "SCAFFOLD-E-SURGE-DEVICE",
        (SymbolPort("incoming", 0.0, 1.0),),
        (
            _rect(0.8, 1.1),
            _line((0.0, 1.0), (0.0, 0.55)),
            _line((0.15, 0.4), (-0.15, 0.0)),
            _line((-0.15, 0.0), (0.15, 0.0)),
            _line((0.15, 0.0), (-0.15, -0.4)),
            _line((0.0, -0.55), (0.0, -0.8)),
            _line((-0.4, -0.8), (0.4, -0.8)),
            _line((-0.25, -0.95), (0.25, -0.95)),
            _line((-0.1, -1.1), (0.1, -1.1)),
        ),
    ),
    "switch": ElectricalSymbolDefinition(
        "switch",
        "Switch",
        "SCAFFOLD-E-SWITCH",
        (SymbolPort("incoming", 0.0, 1.0),),
        (_circle(2.0 / 3.0),
         _line((-7.0 / 15.0, -7.0 / 15.0), (7.0 / 15.0, 7.0 / 15.0))),
    ),
    "lighting_fixture": ElectricalSymbolDefinition(
        "lighting_fixture",
        "Lighting fixture",
        "SCAFFOLD-E-LIGHT",
        (SymbolPort("incoming", 0.0, 1.0),),
        (
            _circle(0.7),
            _line((-0.5, -0.5), (0.5, 0.5)),
            _line((-0.5, 0.5), (0.5, -0.5)),
        ),
    ),
    "outlet": ElectricalSymbolDefinition(
        "outlet",
        "Receptacle outlet",
        "SCAFFOLD-E-OUTLET",
        (SymbolPort("incoming", 0.0, 1.0),),
        (_circle(0.65), _line((-0.3, 0.1), (0.3, 0.1)), _line((-0.3, -0.15), (0.3, -0.15))),
    ),
    "ac_unit": ElectricalSymbolDefinition(
        "ac_unit",
        "Air-conditioning unit",
        "SCAFFOLD-E-AC",
        (SymbolPort("incoming", 0.0, 1.0),),
        (_rect(1.5, 0.9), _circle(0.3)),
    ),
    "water_heater": ElectricalSymbolDefinition(
        "water_heater",
        "Water heater",
        "SCAFFOLD-E-WATER-HEATER",
        (SymbolPort("incoming", 0.0, 1.0),),
        (_circle(0.7), _line((-0.35, 0.0), (0.35, 0.0))),
    ),
    "water_pump": ElectricalSymbolDefinition(
        "water_pump",
        "Water pump",
        "SCAFFOLD-E-WATER-PUMP",
        (SymbolPort("incoming", 0.0, 1.0),),
        (_circle(0.7), _line((-0.2, -0.35), (0.4, 0.0)), _line((0.4, 0.0), (-0.2, 0.35))),
    ),
    "exhaust_fan": ElectricalSymbolDefinition(
        "exhaust_fan",
        "Exhaust fan",
        "SCAFFOLD-E-EXHAUST-FAN",
        (SymbolPort("incoming", 0.0, 1.0),),
        (_rect(1.4, 1.4), _circle(0.5), _line((-0.35, -0.35), (0.35, 0.35)), _line((-0.35, 0.35), (0.35, -0.35))),
    ),
    "ev_charger": ElectricalSymbolDefinition(
        "ev_charger",
        "EV charger",
        "SCAFFOLD-E-EV-CHARGER",
        (SymbolPort("incoming", 0.0, 1.0),),
        (_rect(1.2, 1.5), _line((-0.25, 0.35), (0.25, 0.35))),
    ),
    "solar_inverter": ElectricalSymbolDefinition(
        "solar_inverter",
        "Solar inverter",
        "SCAFFOLD-E-INVERTER",
        (SymbolPort("incoming", 0.0, 1.0),),
        (_rect(1.5, 1.1), _line((-0.55, 0.35), (0.55, -0.35))),
    ),
    "electrical_load": ElectricalSymbolDefinition(
        "electrical_load",
        "Electrical load",
        "SCAFFOLD-E-FLOOR-LOAD",
        (SymbolPort("incoming", 0.0, 1.0),),
        (_circle(0.7),),
    ),
}


def get_electrical_symbol(semantic_type: str) -> ElectricalSymbolDefinition:
    try:
        return SYMBOL_REGISTRY[semantic_type]
    except KeyError as exc:
        raise ValueError(f"Unknown electrical symbol type: {semantic_type}") from exc


def device_inward_normal(properties: Mapping[str, object]) -> tuple[float, float] | None:
    """Get the facing vector recorded by the wall-hosted placement."""
    values = properties.get("wall_inward_normal_xy")
    if not isinstance(values, (tuple, list)) or len(values) != 2:
        return None
    x, y = values
    if not all(isinstance(value, (float, int)) and not isinstance(value, bool) for value in (x, y)):
        return None
    if not math.isclose(math.hypot(x, y), 1.0, abs_tol=1e-5):
        return None
    return float(x), float(y)


def lighting_plan_device_kind(device_type: str) -> str | None:
    kind = device_type.casefold()
    # A light_switch controls a luminaire; it is not another luminaire.
    if "switch" in kind:
        return "switch"
    if any(token in kind for token in ("light", "lamp", "ceiling")):
        return "lighting_fixture"
    return None


def validate_electrical_symbol_registry() -> list[str]:
    errors: list[str] = []
    block_names: set[str] = set()
    for key, definition in SYMBOL_REGISTRY.items():
        if key != definition.semantic_type:
            errors.append(f"registry key {key} differs from semantic type")
        port_names = [port.name for port in definition.ports]
        if len(port_names) != len(set(port_names)):
            errors.append(f"{key} has duplicate port names")
        if not definition.ports:
            errors.append(f"{key} has no semantic ports")
        if not definition.primitives:
            errors.append(f"{key} has no drawing primitives")
        if definition.dxf_block_name in block_names:
            errors.append(f"duplicate DXF block {definition.dxf_block_name}")
        block_names.add(definition.dxf_block_name)
    return errors


__all__ = [
    "DXF_SYMBOL_UNIT_MM",
    "ElectricalSymbolDefinition",
    "SYMBOL_REGISTRY",
    "SymbolPort",
    "SymbolPrimitive",
    "get_electrical_symbol",
    "lighting_plan_device_kind",
    "validate_electrical_symbol_registry",
]
