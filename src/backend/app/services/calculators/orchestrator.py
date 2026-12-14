"""
House Calculator Orchestrator — Multi-Discipline Calculation
=====================================================================
Runs all discipline calculators in source-dependency order:

Pass 1: Architecture, Sanitary, HVAC and Earthing source calculations.
Pass 2: Electrical consumes Sanitary and HVAC.
Pass 3: Solar and RCD review consume authoritative Electrical circuits.
Pass 4: Civil and BOQ consume the completed discipline result.

Input: HouseSpec (dict with all project parameters)
Output: HouseCalculationResult (aggregated results from all disciplines)

อ้างอิง: วสท. 1008-38, วสท. 2001-56, DEDE คู่มือออกแบบ
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from typing import Any

# Retain the original import and test patch points while moving calculation bodies by discipline.
from .disciplines.architecture import _calc_architecture
from .disciplines.boq import _OpeningQuantity as _OpeningQuantity
from .disciplines.boq import _calc_boq
from .disciplines.civil import _calc_civil
from .disciplines.earthing import _calc_earthing
from .disciplines.electrical import _calc_electrical
from .disciplines.electrical_loads import _split_room_device_counts as _split_room_device_counts
from .disciplines.electrical_loads import _derived_residential_loads as _derived_residential_loads
from .disciplines.hvac import _calc_hvac
from .disciplines.inputs import _nested as _nested
from .disciplines.inputs import _room_area as _room_area
from .disciplines.inputs import _room_floor as _room_floor
from .disciplines.inputs import _room_key as _room_key
from .disciplines.inputs import _profile_rules as _profile_rules
from .disciplines.rcd import _calc_rcd
from .disciplines.sanitary import _calc_sanitary
from .disciplines.solar import _calc_solar
from .disciplines.supply import _branch_supply as _branch_supply
from .house_result import HouseCalculationResult as HouseCalculationResult

logger = logging.getLogger("scaffold.calculators.orchestrator")


async def calculate_house(spec: dict[str, Any]) -> HouseCalculationResult:
    """
    Run all discipline calculators in source-dependency order.

    Errors in one discipline do NOT affect others — captured and reported.
    """
    result = HouseCalculationResult()
    start = time.monotonic()

    async def _run_discipline(name: str, func: Any, *args: Any, **kwargs: Any) -> None:
        """Run a single discipline off the event loop when synchronous, capturing errors."""
        try:
            if inspect.iscoroutinefunction(func):
                output = await func(*args, **kwargs)
            else:
                output = await asyncio.to_thread(func, *args, **kwargs)
                if asyncio.iscoroutine(output):
                    output = await output
            setattr(result, name, output)
            result.discipline_results[name] = "ok"
            result.discipline_count += 1
        except Exception as exc:
            logger.error("Discipline %s failed: %s", name, exc)
            result.errors.append({"discipline": name, "error": str(exc)})
            result.discipline_results[name] = "error"

    # ── Pass 1: Independent disciplines (deterministic order off event loop) ──
    await _run_discipline("architecture", _calc_architecture, spec)
    await _run_discipline("sanitary", _calc_sanitary, spec)
    await _run_discipline("hvac", _calc_hvac, spec)
    await _run_discipline("earthing", _calc_earthing, spec)

    # Electrical is the source consumed by Solar, SLD and schedules.
    await _run_discipline("electrical", _calc_electrical, spec, result)
    await _run_discipline("solar", _calc_solar, spec, result)
    await _run_discipline("rcd_compliance", _calc_rcd, spec, result.electrical)

    # Civil and BOQ consume completed discipline outputs. They do not repeat
    # electrical or sanitary engineering calculations.
    await _run_discipline("civil", _calc_civil, spec, result)
    await _run_discipline("boq", _calc_boq, spec, result)

    result.duration_ms = int((time.monotonic() - start) * 1000)

    # Collect warnings from all disciplines
    for discipline_name in [
        "architecture",
        "electrical",
        "civil",
        "sanitary",
        "solar",
        "boq",
        "hvac",
        "earthing",
        "rcd_compliance",
    ]:
        data = getattr(result, discipline_name, {})
        if isinstance(data, dict):
            for w in data.get("warnings", []):
                result.warnings.append(f"[{discipline_name}] {w}")

    return result
