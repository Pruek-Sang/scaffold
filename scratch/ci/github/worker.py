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
        "tests/unit/test_phase28i_roof_source_eligibility.py",
        "tests/services/test_pdf_archival.py::test_actual_roof_notes_continue_without_losing_source_or_scale",
        "tests/services/test_phase27_sanitary_route_model.py::test_pipe_plan_draws_source_geometry_and_bar_at_the_printed_scale",
        "tests/test_generators.py::TestOwnerSummaryGenerator",
        "tests/unit/test_w1_06_pdf_layout_polish.py::test_pipe_layout_callouts_avoid_overlapping_each_other",
        "tests/unit/test_wave_2_3_contract_helpers.py::test_preview_accepts_partial_draft_but_never_an_empty_or_release_package",
        "tests/unit/test_wave_2_3_contract_helpers.py::test_owner_package_names_the_documents_it_does_not_hold_yet",
        "tests/unit/bim_lapin/test_bim_lapin_bridge.py::test_lapin_3d_ifc4_and_intent_determinism_and_coordinate_parity",
        "tests/unit/test_warning_register.py",
        "tests/unit/test_source_gap_evidence.py",
        "tests/unit/test_sanitary_route_design.py",
        "tests/unit/test_sanitary_installation_evidence.py",
        "tests/unit/test_sanitary_wall_layout.py",
        "tests/unit/test_sanitary_fixture_bodies.py",
        "tests/unit/test_sanitary_products.py",
        "tests/unit/test_hot_water_study.py",
        "tests/unit/bim_lapin/test_viewer_scene.py",
        "tests/unit/bim_lapin/test_sanitary_ifc.py",
        "tests/unit/test_phase1_coherence_gate.py",
        "tests/services/test_phase28_mep_dxf_mapper.py",
        "tests/calculators/test_phase28i_sanitary_fixture_placement.py",
        "tests/unit/test_phase28i_sanitary_spatial_basis.py",
        # Fast runs the complete module, with the four long room swaps on separate runners.
        "tests/api/test_brief_configuration.py::test_fixed_frame_readback",
        "tests/unit/test_phase28i_inclined_pipe_clearance.py",
        "tests/services/test_phase28i_pump_calc_soil_slope_row.py",
        "tests/unit/test_phase28i_coordination_closeout.py::test_vehicle_clearance_uses_full_width_ramp_and_unrounded_pipe_invert",
        "tests/unit/test_phase28i_coordination_closeout.py::test_stair_headroom_measures_tread_edges_landings_and_roof_coverage_before_rounding",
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
    q51 = env["GITHUB_REF"] == "refs/heads/worker/codex/bim124-q51-b12-20261226"
    if q51:
        selectors += (
            "tests/semantic/test_future_document_quality.py::test_xlsx_exports_preserve_formulas_units_and_totals[BOQ-ARCH]",
            "tests/semantic/test_future_document_quality.py::test_actual_boq_reader_rejects_single_cell_corruption",
            "tests/semantic/test_future_document_quality.py::test_pdf_font_helper_selects_sarabun_when_asset_exists",
            "tests/semantic/test_generator_content_depth.py::TestAllGeneratorsProduceContent::test_all_twenty_codes_generate",
            "tests/semantic/test_pdf_architecture.py::TestA1FloorPlansPDF::test_a1_contains_floor_labels",
            "tests/semantic/test_pdf_content.py::TestOwnerSummaryPDF::test_floor_plan_pdf_contains_room_names",
            "tests/semantic/test_pdf_sanitary.py::TestS1PipeLayoutPDF::test_s1_pipe_layout_pdf_has_required_systems",
        )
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
    cases = list(tree.iter("testcase"))
    if q51:
        # The summary strips tracebacks. Keep source locations only.
        for case in cases:
            if ".semantic." not in case.get("classname", ""):
                continue
            for problem in case:
                if problem.tag in ("error", "failure"):
                    lines = re.findall(r"(?m)^((?:tests|app)/[a-zA-Z0-9_/]+\.py:\d+):", problem.text or "")
                    print("Q51 source locations", case.get("name"), lines[-3:])
    publish_summary(out / "worker.xml", tree)
    if q51:
        targeted = [c for c in cases if ".semantic." in c.get("classname", "")]
        if len(targeted) != 12 or len({c.get("name") for c in targeted}) != 12:
            raise RuntimeError(f"Q51 requires 12 distinct cases, found {len(targeted)}")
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
        if q51 and path.startswith("tests/semantic/"):
            leaf, _, parameter = name.rpartition("::")
            if not any(
                Path(path).stem in c.get("classname", "").split(".")
                and (not leaf or c.get("classname", "").endswith("." + leaf))
                and (c.get("name") == parameter if "[" in parameter
                     else c.get("name", "").split("[", 1)[0] == parameter)
                for c in cases
            ):
                raise RuntimeError(f"Missing Q51 case for {selector}")
            continue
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
