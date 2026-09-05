"""Generate one source-driven Phase 28I CAD package for local acceptance probes."""

from __future__ import annotations

import asyncio
import hashlib
import json
import zipfile
from pathlib import Path

from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.schedule_generator import ScheduleGenerator
from tests.services.test_phase28_mep_dxf_mapper import (
    _input_from_spec,
    _scenario_spec,
    _three_phase_spec,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = REPO_ROOT / "scratch" / "acceptance-runs" / "phase28i-local-current"


async def main() -> None:
    output_dir = OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    scenario_specs = {
        "canonical": _three_phase_spec(),
        "A": _scenario_spec(
            floors=1,
            bedrooms=2,
            bathrooms=1,
            phases=1,
            solar_intent="ready",
            layout_variant="wet_core_left",
        ),
        "B": {
            **_scenario_spec(
                floors=2,
                bedrooms=2,
                bathrooms=2,
                phases=1,
                solar_intent="none",
                layout_variant="wet_core_right",
            ),
            "orientation": "east",
        },
        "C": {
            **_scenario_spec(
                floors=2,
                bedrooms=3,
                bathrooms=3,
                phases=3,
                solar_intent="installed",
                layout_variant="wet_core_left",
            ),
            "orientation": "south",
        },
    }
    package_names = {
        "canonical": "PT-CAD-QC-001_FLR-PLAN-DXF_local.zip",
        "A": "PT-P28H-A_FLR-PLAN-DXF_local.zip",
        "B": "PT-P28H-B_FLR-PLAN-DXF_local.zip",
        "C": "PT-P28H-C_FLR-PLAN-DXF_local.zip",
    }
    packages: list[dict[str, object]] = []
    for scenario, spec in scenario_specs.items():
        input_data = await _input_from_spec(spec)
        result = await DXFGenerator().generate(input_data)
        package_path = output_dir / package_names[scenario]
        package_path.write_bytes(result.content)
        if scenario == "canonical":
            (output_dir / "phase28i-engineer-cad.zip").write_bytes(result.content)

        sanitary_artifacts = []
        for code, generator, suffix in (
            ("PIPE-LAYOUT", PipeLayoutGenerator(), "pdf"),
            ("FIXTURE-SCHEDULE", ScheduleGenerator("FIXTURE-SCHEDULE"), "xlsx"),
        ):
            artifact = await generator.generate(input_data)
            artifact_path = output_dir / f"{scenario}-{code}.{suffix}"
            artifact_path.write_bytes(artifact.content)
            sanitary_artifacts.append({
                "doc_code": code, "path": str(artifact_path),
                "sha256": hashlib.sha256(artifact.content).hexdigest(),
                "bytes": len(artifact.content),
            })

        with zipfile.ZipFile(package_path) as archive:
            names = sorted(archive.namelist())
            manifest = json.loads(archive.read("manifest.json"))
        packages.append(
            {
                "scenario": scenario,
                "package": str(package_path),
                "sha256": hashlib.sha256(result.content).hexdigest(),
                "size_bytes": len(result.content),
                "project_id": str(input_data.project_id),
                "spec_id": str(input_data.spec_id),
                "design_run_id": str(input_data.design_run_id),
                "export_id": str(input_data.export_id),
                "drawing_model_hash": manifest["drawing_set"]["model_hash"],
                "entries": names,
                "sanitary_artifacts": sanitary_artifacts,
            }
        )

    evidence = {
        "schema": "scaffold.phase28i_local_package_probe/2",
        "packages": packages,
    }
    (output_dir / "package-probe.json").write_text(
        json.dumps(evidence, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(json.dumps(evidence, indent=2, sort_keys=True))


if __name__ == "__main__":
    asyncio.run(main())
