"""One-Way SCAFFOLD -> Lapin 3D BIM Bridge (`app.services.bim_lapin`).

# NOTE (Discipline & Interchange Isolation):
# This package is strictly separated from Civil (`calculators/civil_v2/`),
# Electrical, and Sanitary modules. It compiles frozen DesignRun geometry into:
#   1. `BIM-MODEL.ifc`     — Pure-Python deterministic IFC4 STEP (0 native C++ deps)
#   2. `LAPIN-INTENT.json` — Parametric centerline/grid command recipe for Lapin Host / MCP
#   3. `lapin-package.zip` — Bundled download ready to open and edit in Lapin 3D.
"""

from app.services.bim_lapin.ifc4_writer import render_ifc4_step
from app.services.bim_lapin.lapin_intent_writer import (
    build_lapin_intent_payload,
    build_lapin_package_zip,
)
from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene

__all__ = [
    "build_lapin_intent_payload",
    "build_lapin_package_zip",
    "compile_bim_3d_scene",
    "render_ifc4_step",
]
