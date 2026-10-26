"""Run real report component baselines with observed exits and source freeze."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--family", choices=("sanitary", "rcp", "rcp_convention", "stair_approach", "parking", "orientation", "roof", "roof_host", "roof_views", "panel", "sld", "solar_sld", "pump_roles", "pump_controls", "power_export", "routing_ink", "rcp_native_text", "native_dash", "rcp_curves", "rcp_c5", "rcp_c5_reader", "rcp_native_ci"), default="sanitary")
    args = parser.parse_args()
    output = args.output.resolve()
    assert output.is_relative_to(ROOT / "scratch") and not output.exists()
    output.mkdir(parents=True)
    python = [sys.executable, "-X", "utf8"]
    freeze = [*python, "scratch/freeze_phase28i_test_sources.py", "--manifest", str(output / "source-manifest.json")]
    subprocess.run(freeze, cwd=ROOT, check=True)
    env = os.environ.copy()
    env.update(PYTHONPATH=f"{ROOT / 'src/backend'};{ROOT / 'src'}", DATABASE_SSL="false", DEBUG="false")
    assert env.get("DATABASE_URL") == "postgresql+asyncpg://postgres@127.0.0.1:55439/scaffold_report_red_20261016"
    commands, exits = {}, {}
    targets = {
        "rcp_curves": (("src/backend/tests/unit/test_phase28i_native_overhead.py",
            "src/backend/tests/unit/test_phase28i_native_owners.py",
            "src/backend/tests/unit/test_phase28i_rcp_native_text.py",
            "src/backend/tests/services/test_phase28i_cad_truth_contracts.py",
            "src/backend/tests/services/test_phase28i_onefloor_routing_pipeline.py",
            "src/backend/tests/unit/test_phase28i_annotation_ink_work.py",
            "src/backend/tests/services/test_sanitary_annotation_layout.py",
            "src/backend/tests/services/test_phase28i_rcp_curve_geometry.py",
            "src/backend/tests/services/test_phase28i_report_rcp_convention.py",
            "src/backend/tests/services/test_phase28i_report_rcp_source.py",
            "src/backend/tests/unit/test_rcp_control_geometry.py"),
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_complete_power_export"),
        "native_dash": (("src/backend/tests/unit/test_phase28i_native_overhead.py",
            "src/backend/tests/unit/test_phase28i_native_owners.py",
            "src/backend/tests/unit/test_phase28i_rcp_native_text.py",
            "src/backend/tests/services/test_phase28i_cad_truth_contracts.py",
            "src/backend/tests/services/test_phase28i_onefloor_routing_pipeline.py",
            "src/backend/tests/unit/test_phase28i_annotation_ink_work.py",
            "src/backend/tests/services/test_sanitary_annotation_layout.py"),
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_complete_power_export"),
        "rcp_native_text": (("src/backend/tests/unit/test_phase28i_rcp_native_text.py",
            "src/backend/tests/services/test_phase28i_cad_truth_contracts.py",
            "src/backend/tests/services/test_phase28i_onefloor_routing_pipeline.py",
            "src/backend/tests/unit/test_phase28i_annotation_ink_work.py",
            "src/backend/tests/services/test_sanitary_annotation_layout.py"),
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_complete_power_export"),
        "routing_ink": (("src/backend/tests/services/test_phase28i_onefloor_routing_pipeline.py",
            "src/backend/tests/unit/test_phase28i_annotation_ink_work.py",
            "src/backend/tests/services/test_sanitary_annotation_layout.py"),
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_complete_power_export"),
        "power_export": ("src/backend/tests/services/test_sanitary_annotation_layout.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_complete_power_export"),
        "sanitary": ("src/backend/tests/services/test_phase28i_report_sanitary_source.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_sanitary_plan_component"),
        "rcp": ("src/backend/tests/services/test_phase28i_report_rcp_source.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_rcp_contributors"),
        "rcp_convention": ("src/backend/tests/services/test_phase28i_report_rcp_convention.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_rcp_control_convention"),
        "stair_approach": ("src/backend/tests/services/test_phase28i_report_stair_approach.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_stair_surface_approach"),
        "parking": ("src/backend/tests/services/test_phase28i_report_parking_access.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_parking_depicted_portal_bound"),
        "orientation": ("src/backend/tests/services/test_phase28i_report_orientation.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_site_facade_orientation"),
        "roof": ("src/backend/tests/services/test_phase28i_report_roof_source.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_roof_contributors"),
        "roof_host": ("src/backend/tests/services/test_phase28i_report_roof_host.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_roof_floor_identity_transport"),
        "roof_views": ("src/backend/tests/services/test_phase28i_report_roof_views.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_roof_view_coordination_gaps"),
        "panel": ("src/backend/tests/services/test_phase28i_report_panel_source.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_panel_download_and_cad_component"),
        "sld": ("src/backend/tests/services/test_phase28i_report_sld_pdf.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_sld_pdf_readability_and_ports"),
        "solar_sld": ("src/backend/tests/services/test_phase28i_report_solar_sld.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_solar_sld_limits"),
        "pump_roles": ("src/backend/tests/services/test_phase28i_report_pump_roles.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_pump_main_branch_roles"),
        "pump_controls": ("src/backend/tests/calculators/test_sanitary.py",
            "src/backend/tests/integration/test_phase28h_design_run_roundtrip.py::test_phase28i_report_actual_pump_pdf_roundtrip"),
    }
    targets["rcp_c5"] = ((*targets["rcp_curves"][0],
        "src/backend/tests/unit/test_phase28i_rcp_c5.py",
        "src/backend/tests/services/test_phase28_architectural_dxf_views.py"), targets["rcp_curves"][1])
    targets["rcp_c5_reader"] = (("src/backend/tests/unit/test_phase28i_rcp_c5.py",
        "src/backend/tests/services/test_phase28i_rcp_curve_geometry.py",
        "src/backend/tests/services/test_phase28i_cad_truth_contracts.py"), targets["rcp_curves"][1])
    targets['rcp_native_ci'] = ((*targets['rcp_c5_reader'][0],
        'src/backend/tests/unit/test_phase28i_native_rcp_ci.py',
        'src/backend/tests/unit/test_phase28i_native_overhead.py',
        'src/backend/tests/unit/test_phase28i_native_owners.py',
        'src/backend/tests/unit/test_phase28i_rcp_native_text.py',
        'src/backend/tests/golden/test_live_acceptance_test_contracts.py'), targets['rcp_curves'][1])
    for name, target in zip(("unit", "api"), targets[args.family], strict=True):
        if name == "unit":
            env["SCAFFOLD_SKIP_DB_SEED"] = "1"
        else:
            env.pop("SCAFFOLD_SKIP_DB_SEED", None)
        selected = (target,) if isinstance(target, str) else target
        command = [*python, "-m", "pytest", *selected, "-q", "--tb=long",
                   f"--basetemp={output / name}", f"--junitxml={output / (name + '.xml')}"]
        commands[name] = command
        with (output / f"{name}.log").open("wb") as log:
            result = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
        exits[name] = result.returncode
    subprocess.run([*freeze, "--verify"], cwd=ROOT, check=True)
    (output / "process-exits.json").write_text(json.dumps(exits, indent=2) + "\n", encoding="utf-8")
    (output / "commands.json").write_text(json.dumps({
        "cwd": str(ROOT), "family": args.family, "commands": commands,
        "environment_names": ["PYTHONPATH", "DATABASE_URL", "DATABASE_SSL", "DEBUG", "SCAFFOLD_SKIP_DB_SEED"],
    }, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "actual_pytest_exits": exits, "source_freeze_unchanged": True}))
    return 1 if any(exits.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
