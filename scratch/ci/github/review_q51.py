"""Run test files that Fast and Full do not select, one group at a time. Evidence only, no closure."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from regression import ROOT, local_database, publish_summary, run_suite

# Static lists. No branch name or commit message becomes a test command.
GROUPS = {
    "access": (
        "tests/test_child_resource_access.py",
        "tests/governance/test_pdpa_smoke.py",
        "tests/governance/test_production_safety.py",
        "tests/middleware/test_rate_limit_storage.py",
        "tests/api/test_totp.py",
        "tests/api/test_project_surface.py",
        "tests/live/test_ops_security_runtime.py",
        "tests/api/test_error_codes.py",
    ),
    "selected-c": (
        "tests/calculators/test_architecture.py",
        "tests/geometry/test_geometry_models_metadata.py",
        "tests/test_canvas_schema.py",
        "tests/unit/test_error_payload_encoding.py",
        "tests/unit/test_event_bus.py",
        "tests/unit/test_export_spec_version.py",
        "tests/unit/test_assumption_lifecycle.py",
        "tests/unit/test_phase28i_catalog_units.py",
        "tests/unit/test_phase28i_compact_room_profile.py",
        "tests/unit/test_phase28i_hallway_source_design.py",
        "tests/unit/test_phase28i_optional_export_manifest.py",
        "tests/unit/test_phase28i_protected_layout_constraints.py",
        "tests/unit/test_phase28i_public_room_packing.py",
        "tests/unit/test_phase28i_stair_surface_type_contract.py",
        "tests/unit/test_phase28i_preliminary_gravity_basis.py",
        "tests/unit/test_phase28i_rc_wind_path.py",
        "tests/unit/test_phase28i_roof_wind_enclosure_model.py",
        "tests/unit/test_phase28i_roof_wind_geometry_domain.py",
        "tests/unit/test_phase28i_thai_grid_sls.py",
        "tests/unit/test_phase28i_thai_sls.py",
        "tests/unit/test_phase28i_thai_strength_combinations.py",
        "tests/unit/test_phase28i_body_stress_screen.py",
        "tests/unit/test_phase28i_calculated_link_rating.py",
        "tests/unit/test_phase28i_independent_local_shaft.py",
        "tests/unit/test_phase28i_narrow_raised_solid_heads.py",
        "tests/unit/test_phase28i_roof_bearing_link_mechanics.py",
        "tests/unit/test_phase28i_roof_embedded_anchor_contact.py",
        "tests/unit/test_phase28i_roof_embedded_anchor_fit.py",
        "tests/unit/test_phase28i_roof_embedded_plate_fem.py",
        "tests/unit/test_phase28i_roof_screw_candidate.py",
        "tests/unit/test_phase28i_calculated_local_resistance.py",
        "tests/unit/test_phase28i_roof_elastic_stability.py",
        "tests/unit/test_phase28i_roof_material_catalog.py",
    ),
    "current": (
        "tests/encoding/test_document_encoding.py",
        "tests/encoding/test_english_first.py",
        "tests/encoding/test_thai_encoding.py",
        "tests/foundation/test_fixture_loader.py",
        "tests/foundation/test_legacy_path_guard.py",
        "tests/foundation/test_lineage_helper.py",
        "tests/rag/test_citation_relevance.py",
        "tests/rag/test_corpus_boundary.py",
        "tests/rag/test_embedding_mode.py",
        "tests/rag/test_rag_corpus_integrity.py",
        "tests/review_packet/test_review_packet_service.py",
        "tests/semantic/test_future_document_quality.py",
        "tests/semantic/test_generator_content_depth.py",
        "tests/semantic/test_geometry_document_content.py",
        "tests/semantic/test_mojibake_guard.py",
        "tests/semantic/test_negative_controls.py",
        "tests/semantic/test_pdf_architecture.py",
        "tests/semantic/test_pdf_civil.py",
        "tests/semantic/test_pdf_content.py",
        "tests/semantic/test_pdf_cross.py",
        "tests/semantic/test_pdf_electrical.py",
        "tests/semantic/test_pdf_sanitary.py",
        "tests/semantic/test_phase28_electrical_placements.py",
        "tests/semantic/test_xlsx_load_schedule.py",
        "tests/semantic/test_xlsx_schedules.py",
    ),
}
WITH_MESSAGES = frozenset({"current", "selected-c"})


def outcome(case: ET.Element) -> ET.Element | None:
    for tag in ("failure", "error", "skipped"):
        found = case.find(tag)
        if found is not None:
            return found
    return None


def short_message(found: ET.Element) -> str:
    text = re.sub(r"(?:\x1b|#x1B)\[[0-9;]*m", "", found.get("message") or "")
    text = re.sub(r"eyJ[\w-]+(?:\.[\w-]+)+|(?<=://)[^/\s@]+@", "<removed>", text)
    return " ".join(text.split())[:1500]


def main() -> None:
    env = os.environ
    if (env.get("GITHUB_REF") != "refs/heads/worker/codex/bim124-q51-followup-20261226"
            or env.get("GITHUB_EVENT_NAME") != "push"
            or env.get("GITHUB_ACTIONS") != "true" or env.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or env.get("GITHUB_REPOSITORY") != "Pruek-Sang/scaffold"):
        raise RuntimeError("Access checks require a hosted SCAFFOLD runner")
    group = sys.argv[1]
    files = GROUPS[group]
    out = ROOT / "_access_report"
    out.mkdir()
    # Pins every database URL to the local service container, including the file marked live.
    local_database(5432, None)
    missing, bad, total = [], 0, 0
    messages: list[dict[str, str | None]] = []
    with TemporaryDirectory() as tmp:
        run_suite("migrate", Path(tmp))
        for name in files:
            xml = Path(tmp) / (Path(name).stem + ".xml")
            # One process for each file, so one broken import cannot hide the other files.
            result = subprocess.run(
                [sys.executable, "-B", "-m", "pytest", f"--rootdir={ROOT}", "-c", "pytest.ini",
                 "-o", "addopts=", "-p", "no:cacheprovider", f"--junitxml={xml}", name],
                cwd=ROOT / "src/backend", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if not xml.is_file():
                missing.append(name)
                print(f"NO REPORT {name}, pytest exit {result.returncode}")
                continue
            tree = ET.parse(xml)
            cases = list(tree.iter("testcase"))
            skipped = [c for c in cases if c.find("skipped") is not None]
            failed = [c for c in cases if outcome(c) is not None and c not in skipped]
            # Read the details first: publish_summary replaces them with fingerprints.
            details = {c: (re.findall(r"(?m)^((?:tests|app)/[a-zA-Z0-9_/]+\.py:\d+):", found.text or ""),
                           short_message(found))
                       for c in cases if (found := outcome(c)) is not None}
            publish_summary(out / xml.name, tree)
            total += len(cases)
            bad += len(failed)
            if not cases or (result.returncode and not failed):
                missing.append(name)
            print(f"{name}: {len(cases) - len(failed) - len(skipped)} passed, {len(failed)} failed, "
                  f"{len(skipped)} skipped, pytest exit {result.returncode}")
            for case in failed + skipped:
                # Other groups print names and source lines only, never exception text.
                lines, message = details[case]
                kind = "SKIPPED" if case in skipped else "FAILED"
                print("  ", kind, case.get("classname"), case.get("name"), lines[-3:])
                if group in WITH_MESSAGES:
                    messages.append({"file": name, "case": case.get("name"), "kind": kind, "message": message, "where": " ".join(lines[-3:])})
    if messages:
        (out / "messages.json").write_text(
            json.dumps(messages, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    (out / "scope.json").write_text(json.dumps({
        "revision": env["GITHUB_SHA"], "run": env["GITHUB_RUN_ID"], "attempt": env["GITHUB_RUN_ATTEMPT"],
        "group": group, "files": files, "no_report": missing, "cases": total, "failed": bad, "closure": False,
    }, indent=2) + "\n", encoding="utf8")
    if missing or bad:
        raise RuntimeError(f"{bad} of {total} cases failed, {len(missing)} files incomplete")


if __name__ == "__main__":
    main()
