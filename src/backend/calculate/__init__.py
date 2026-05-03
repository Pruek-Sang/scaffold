"""SCAFFOLD Electrical Calculation Engine — อ้างอิงจาก ACA_Mozart MCP Core.

Pipeline: Input → Sanitize → Derate → Balance → Calculate → Inject → Result

All core calculation modules and context injectors are assembled by the
CalculationPipeline.  End users interact primarily with the pipeline and
the top-level configuration.

References:
    NEC NFPA 70 — National Electrical Code
    IEC 60364 — Low-voltage electrical installations
    วสท. 2564 — มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย
"""

from __future__ import annotations

from .config import CalculateConfig
from .pipeline import CalculationPipeline

__all__ = [
    "CalculationPipeline",
    "CalculateConfig",
]
