"""
SCAFFOLD — Golden Test Validators Package
==========================================
Implements the 81 validator checks from SCAFFOLD Artifact Golden Test Strategy v1.1.

Artifact validators:
- dxf_validator    — 18 checks
- bim_validator    — 14 checks
- xlsx_validator   — 13 checks
- pdf_validator    — 12 checks
- boq_validator    — New: validates BOQ metrics structure
- load_validator   — 14 checks (safety critical)
- cross_artifact   — 10 checks
"""

from __future__ import annotations

from . import dxf_validator
from . import bim_validator
from . import xlsx_validator
from . import pdf_validator
from . import load_validator
from . import cross_artifact

__all__ = [
    "dxf_validator",
    "bim_validator",
    "xlsx_validator",
    "pdf_validator",
    "load_validator",
    "cross_artifact",
]
