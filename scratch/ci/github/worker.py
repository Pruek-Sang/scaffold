"""Early feedback on worker pushes. Only main Full + ROUND can issue receipts."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from regression import ROOT, local_database, publish_summary, run_suite

POLICY = (
    "../../scratch/ci/test_github.py::test_worker_routes_are_disjoint_from_integration",
    "../../scratch/ci/test_github.py::test_only_explicit_production_dispatch_may_use_secrets",
)
# Keep selectors static. No part of a branch or commit message becomes a test command.
SCOPES = {
    "claude": (
        "tests/unit/test_roof_site_wind.py",
        "tests/unit/test_opening_details.py",
        "tests/unit/test_structural_basis_register.py",
        "tests/unit/test_sld_supply_sheet.py",
        "tests/unit/test_sanitary_site_works.py",
        "tests/unit/test_phase28i_estimate_review.py",
        "tests/unit/test_phase27g_mep_contract.py",
        "tests/unit/test_roof_joints_and_ceiling_zones.py",
        "tests/unit/civil/test_civil_v2_benchmarks.py",
        "tests/unit/civil/test_civil_v2_documents_readback.py",
        "tests/services/test_runtime_spec.py",
        "tests/unit/test_wave_2_3_contract_helpers.py",
        "tests/api/test_brief_configuration.py",
        "tests/unit/test_phase28i_roof_source_eligibility.py",
        "tests/services/test_phase28_mep_dxf_mapper.py",
    ),
    "agy": (
        "tests/unit/test_phase28i_estimate_review.py",
        "tests/unit/test_lighting_rcp_source_parity.py",
        "tests/unit/test_phase28i_coordination_closeout.py::test_shared_din_rows_respect_main_phase_and_capacity",
        "tests/unit/test_phase28i_coordination_closeout.py::test_light_distribution_and_emitter_height_change_direct_lux_without_changing_watts",
    ),
    "codex": (
        "tests/unit/bim_lapin/test_viewer_scene.py",
        "tests/unit/bim_lapin/test_bim_lapin_bridge.py::test_lapin_3d_ifc4_and_intent_determinism_and_coordinate_parity",
        "tests/unit/test_phase28i_coordination_closeout.py",
        "tests/unit/test_phase28i_roof_drainage_delivery.py::test_hydraulic_evidence_separates_missing_sources_from_capacity_shortfalls",
        "tests/unit/test_phase28i_roof_drainage_delivery.py::test_receiver_ratings_reject_unbound_or_invalid_source",
    ),
}


def main() -> None:
    env = os.environ
    if (env.get("GITHUB_ACTIONS") != "true" or env.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or env.get("GITHUB_EVENT_NAME") != "push" or env.get("GITHUB_REPOSITORY") != "Pruek-Sang/scaffold"):
        raise RuntimeError("Worker checks require a hosted SCAFFOLD push")
    ref = env["GITHUB_REF"].split("/", 4)
    if len(ref) != 5 or ref[:3] != ["refs", "heads", "worker"] or ref[3] not in SCOPES or not ref[4]:
        raise ValueError("Expected worker/{claude,agy,codex}/<topic> in lowercase")
    lane = ref[3]
    selectors = POLICY + SCOPES[lane]
    out = ROOT / "_worker_report"
    out.mkdir()
    evidence = {
        "scope": lane, "revision": env["GITHUB_SHA"], "run": env["GITHUB_RUN_ID"],
        "attempt": env["GITHUB_RUN_ATTEMPT"], "ref": env["GITHUB_REF"],
        "selectors": selectors, "closure": False,
    }
    (out / "scope.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf8")
    print(f"{lane} · worker checks only · integration and main Full + ROUND still required", flush=True)

    local_database(5432, None)
    with TemporaryDirectory() as tmp:
        run_suite("migrate", Path(tmp))
        xml = Path(tmp) / "pytest.xml"
        result = subprocess.run(
            # Both scratch/ci and src/backend need module identities in the JUnit report.
            [sys.executable, "-B", "-m", "pytest", f"--rootdir={ROOT}", "-c", "pytest.ini", "-o", "addopts=",
             "-m", "not live and not post_test", "-p", "no:cacheprovider",
             f"--junitxml={xml}", *selectors],
            cwd=ROOT / "src/backend", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if not xml.is_file():
            raise RuntimeError(f"No worker JUnit report, pytest exit {result.returncode}")
        tree = ET.parse(xml)
        # Temporary check branch: read the locations before the summary drops the traces.
        for case in tree.iter("testcase"):
            for child in case:
                if child.tag in ("error", "failure", "skipped"):
                    rows = re.findall(r"(?m)^([\w./]*(?:tests|app|ai|shared|scratch)/[a-zA-Z0-9_/]+\.py:\d+): (\w*)", child.text or "")
                    print("Location", child.tag, case.get("name"), rows[-3:])
    publish_summary(out / "worker.xml", tree)
    cases = list(tree.iter("testcase"))
    unsuccessful = [c for c in cases if any(c.find(tag) is not None for tag in ("error", "failure", "skipped"))]
    for case in unsuccessful:
        # Only source locations, never captured output, payloads or exception messages.
        locations = re.findall(r"(?m)^((?:tests|app)/[a-zA-Z0-9_/]+\.py:\d+):", case[0].text or "")
        print("Unsuccessful test", case.get("classname"), case.get("name"), locations[-3:])
    if result.returncode or not cases or unsuccessful:
        raise RuntimeError(f"Worker check failed, {len(unsuccessful)} unsuccessful of {len(cases)} tests")
    # A green policy check cannot conceal a missing or entirely deselected module.
    for selector in selectors:
        path, _, name = selector.partition("::")
        present = any(
            Path(path).stem in c.get("classname", "").split(".")
            and (
                not name
                or c.get("name", "").split("[", 1)[0] == name
                or c.get("classname", "").endswith(f".{Path(path).stem}.{name}")
            )
            for c in cases
        )
        if not present:
            raise RuntimeError(f"Missing worker coverage for {selector}")
    summary = f"{lane} · {len(cases)} tests passed · worker scope only · no ticket closure"
    print(summary)
    with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as stream:
        print(summary, file=stream)


if __name__ == "__main__":
    main()
