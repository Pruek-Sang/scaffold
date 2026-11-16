"""Do not let Cloud green omit the newly required no-mock report UI gate."""
from __future__ import annotations

from pathlib import Path
import ast
import shlex
import runpy

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[4]


@pytest.mark.golden_fast
@pytest.mark.parametrize("workflow,job_name", [
    ("ci-required.yml", "document-semantic-gate"),
    ("ci-required.yml", "integration"),
    ("ci-cd.yml", "backend-test-gate"),
    ("github-hosted-canary.yml", "cad-shards"),
])
def test_actual_cad_consumers_require_real_frontend_dependencies(workflow, job_name):
    job = yaml.safe_load((ROOT / ".github/workflows" / workflow).read_text(encoding="utf-8"))["jobs"][job_name]
    steps = job["steps"]
    nodes = [step for step in steps if str(step.get("uses", "")).startswith("actions/setup-node@")]
    installs = [step for step in steps if str(step.get("run", "")).strip().startswith("npm ci")
                and str(step.get("working-directory", "")).endswith("src/frontend")]
    assert len(nodes) == len(installs) == 1, ("CAD_CI_FRONTEND_READER_DEPENDENCIES_MISSING", workflow, job_name)
    for step in (*nodes, *installs):
        assert "if" not in step and not step.get("continue-on-error", False), (workflow, job_name, step)
    assert steps.index(nodes[0]) < steps.index(installs[0])
    assert any("pytest" in str(step.get("run", "")) or "cad_shards.py run" in str(step.get("run", ""))
               for step in steps[steps.index(installs[0])+1:])


@pytest.mark.golden_fast
@pytest.mark.parametrize("workflow,job_name", [
    ("ci-required.yml", "document-semantic-gate"),
    ("ci-required.yml", "integration"),
    ("ci-cd.yml", "backend-test-gate"),
    ("github-hosted-canary.yml", "backend-canary"),
    ("github-hosted-canary.yml", "cad-shards"),
    ("ci-cd.yml", "post-deploy-live-file-open"),
    ("ci-cd.yml", "post-deploy-live-e2e"),
])
def test_actual_pdf_consumers_require_the_same_pinned_validator(workflow, job_name):
    jobs = yaml.safe_load((ROOT / ".github/workflows" / workflow).read_text(encoding="utf-8"))["jobs"]
    job = jobs[job_name]
    steps = job["steps"]
    installs = [step for step in steps if step.get("uses") == "./.github/actions/setup-verapdf"]
    assert len(installs) == 1, ("PDFA_CI_VALIDATOR_NOT_INSTALLED", workflow, job_name)
    assert not installs[0].get("continue-on-error", False) and "if" not in installs[0]
    assert not job.get("continue-on-error", False)
    assert any("pytest" in str(step.get("run", "")) or "cad_shards.py run" in str(step.get("run", ""))
               or "e2e:pdf-incident" in str(step.get("run", "")) for step in steps[steps.index(installs[0]) + 1:])


@pytest.mark.golden_fast
def test_pdfa_controls_and_same_browser_bytes_are_blocking_not_metadata_only():
    runner = runpy.run_path(str(ROOT / "scratch/ci/cad_shards.py"))
    module = "src/backend/tests/services/test_pdf_archival.py"
    assert all(module in runner["SUITES"][lane] for lane in ("cad", "semantic")), "PDFA_CONTROL_INVENTORY_MISSING"
    browser = (ROOT / "src/frontend/e2e/pdf-incident.e2e.ts").read_text(encoding="utf-8")
    assert 'stage("archival_same_download_bytes"' in browser and 'pdfa_validator.py' in browser
    assert 'execFileSync(' in browser and '"--pdf", path' in browser
    live = (ROOT / "scratch/test_live_file_open_artifacts.py").read_text(encoding="utf-8")
    assert 'validate_pdfa_file(' in live, "PDFA_LIVE_FINAL_BYTES_NOT_VALIDATED"


@pytest.mark.golden_fast
def test_downloaded_sld_cad_gate_requires_full_package_truth_not_only_content() -> None:
    tree = ast.parse((ROOT / 'src/backend/tests/helpers/report_sld_pdf.py').read_text(encoding='utf-8'))
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                    and node.name == 'verify_downloaded_cad_sld_parity')
    calls = [node for node in ast.walk(function) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == 'verify_cad_package_truth']
    assert len(calls) == 1, 'SLD_DOWNLOADED_GATE_MISSING_FULL_SOURCE_TRUTH'
    assertions = [ast.unparse(node.test) for node in ast.walk(function) if isinstance(node, ast.Assert)]
    assert "truth['verdict'] == 'PASS'" in assertions, 'SLD_DOWNLOADED_GATE_DOES_NOT_REQUIRE_SOURCE_TRUTH_PASS'


@pytest.mark.golden_fast
def test_required_integration_compares_numeric_file_count_and_runs_manual_acceptance() -> None:
    job = yaml.safe_load((ROOT / ".github/workflows/ci-required.yml").read_text(encoding="utf-8"))["jobs"]["integration"]
    expression = " ".join(job["if"].split())
    assert "fromJSON(needs.detect.outputs.file_count || '0') >= 5" in expression, "CI_NUMERIC_FILE_THRESHOLD_REQUIRED_298_IS_NOT_LESS_THAN_5"
    assert "github.event_name == 'workflow_dispatch'" in expression, "CI_MANUAL_ACCEPTANCE_MUST_EXECUTE_INTEGRATION"
    assert "needs.detect.outputs.risk_paths == 'true'" in expression
    assert not job.get("continue-on-error", False)


@pytest.mark.golden_fast
@pytest.mark.parametrize("job_name,suite", [("test-backend", "unit"), ("document-semantic-gate", "semantic")])
def test_required_whole_python_suites_are_complete_audited_partitions(job_name: str, suite: str) -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci-required.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"][job_name]
    strategy = job.get("strategy", {})
    assert strategy.get("matrix", {}).get("group") == list(range(1, 9)), ("CI_SERIAL_WHOLE_SUITE_TIMEOUT", job_name)
    assert strategy.get("fail-fast") is False
    commands = [step["run"] for step in job["steps"] if "run" in step]
    assert any("scratch/ci/cad_shards.py run" in command and f"--suite {suite}" in command for command in commands)
    runner = runpy.run_path(str(ROOT / "scratch/ci/cad_shards.py"))
    assert runner["GROUPS"].get(suite) == 8
    configured = runner["SUITES"].get(suite, ())
    if suite == "unit":
        assert configured == ("src/backend/tests/unit/",)
    else:
        assert {
            "src/backend/tests/generators", "src/backend/tests/semantic",
            "src/backend/tests/services/test_phase27_electrical_models.py",
            "src/backend/tests/services/test_sanitary_annotation_layout.py",
            "src/backend/tests/services/test_phase28i_cad_truth_contracts.py",
            "src/backend/tests/unit/test_electrical_placement_model.py",
        } <= set(configured)
    aggregate = workflow["jobs"].get("python-suite-audit", {})
    assert job_name in aggregate.get("needs", [])
    assert aggregate.get("if") == "${{ always() && (needs.test-backend.result != 'skipped' || needs.document-semantic-gate.result != 'skipped') }}"
    assert not aggregate.get("continue-on-error", False)
    assert "python-suite-audit" in workflow["jobs"]["ci-pass"]["needs"]


@pytest.mark.golden_fast
def test_live_sld_cad_downloads_are_read_for_actual_content_not_just_hashes() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci-cd.yml").read_text(encoding="utf-8"))
    gate = workflow["jobs"]["post-deploy-live-gate"]
    steps = [step for step in gate["steps"] if "verify_live_sld_cad_parity.py" in str(step.get("run", ""))]
    assert len(steps) == 1, "SLD_LIVE_CAD_PDF_CONTENT_READER_NOT_INVOKED"
    assert "if" not in steps[0] and not steps[0].get("continue-on-error", False)
    command = shlex.split(steps[0]["run"])
    assert command[:2] == ["python", "scratch/verify_live_sld_cad_parity.py"]
    assert command[command.index("--directory") + 1] == "live-e2e-evidence"
    assert "--require-ui" in command
    browser = (ROOT / "src/frontend/e2e/report-source.e2e.ts").read_text(encoding="utf-8")
    assert '["SLD", "FLR-PLAN-DXF"]' in browser
    assert 'actual-sld-cad-ui-readback.json' in browser
    assert 'page.waitForEvent("download")' in browser


@pytest.mark.golden_fast
def test_actual_panel_api_shards_install_the_real_frontend_workbook_consumer() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/github-hosted-canary.yml").read_text(encoding="utf-8"))
    steps = workflow["jobs"]["cad-shards"]["steps"]
    installs = [step for step in steps if str(step.get("run", "")).startswith("npm ci")
                and step.get("working-directory") == "src/frontend"]
    assert len(installs) == 1, "CAD_API_REAL_XLSX_CONSUMER_DEPENDENCIES_MISSING"
    assert installs[0].get("continue-on-error", False) is False
    api = next(step for step in steps if step.get("id") == "api")
    assert steps.index(installs[0]) < steps.index(api)


def _invokes_all_pdf_gate(run: str) -> bool:
    for line in run.replace("\\\n", " ").splitlines():
        if not line.lstrip().startswith(("npm ", "pnpm ", "npx ")):
            continue
        words = shlex.split(line, comments=True)
        if any(words[:len(prefix)] == prefix for prefix in (
            ["npm", "run", "e2e:pdf-incident"], ["pnpm", "run", "e2e:pdf-incident"],
            ["pnpm", "e2e:pdf-incident"],
        )):
            return True
        for prefix in (["npx", "playwright", "test"], ["pnpm", "exec", "playwright", "test"]):
            if words[:len(prefix)] != prefix:
                continue
            arguments = words[len(prefix):]
            if "--config=playwright.pdf-incident.config.ts" in arguments:
                return True
            if "--config" in arguments:
                position = arguments.index("--config") + 1
                if position < len(arguments) and arguments[position] == "playwright.pdf-incident.config.ts":
                    return True
    return False


@pytest.mark.golden_fast
@pytest.mark.parametrize("command,expected", [
    ("npm run e2e:pdf-incident", True),
    ("npx playwright test --config playwright.pdf-incident.config.ts", True),
    ("echo npm run e2e:pdf-incident", False),
    ('echo "npx playwright test --config playwright.pdf-incident.config.ts"', False),
    ("# npm run e2e:pdf-incident", False),
    ("npx playwright test --config playwright.report-source.config.ts", False),
])
def test_pdf_gate_command_reader_rejects_echo_comments_and_wrong_suite(command: str, expected: bool) -> None:
    assert _invokes_all_pdf_gate(command) is expected


@pytest.mark.golden_fast
def test_report_source_browser_gate_is_required_in_postdeploy_workflow() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci-cd.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"]["post-deploy-live-e2e"]
    steps = [step for step in job["steps"] if isinstance(step.get("run"), str)
        and any(command in step["run"] for command in ("e2e:report-source", "playwright.report-source.config.ts"))]
    assert len(steps) == 1, (
        "R16-X-1-CI-WIRING: Cloud live job does not execute exactly one required report-source browser gate",
        [step.get("name") for step in job["steps"]],
    )
    gate = steps[0]
    assert job.get("continue-on-error", False) is False
    assert gate.get("continue-on-error", False) is False
    assert str(gate.get("if", "")).strip().lower() not in {"false", "${{ false }}"}
    assert gate["env"]["PLAYWRIGHT_BASE_URL"] == "${{ needs.deploy.outputs.frontend_url }}"
    assert gate["env"]["LIVE_API_URL"] == "${{ needs.deploy.outputs.gateway_url }}"
    assert "playwright.report-source.config.ts" in (ROOT / "src/frontend/package.json").read_text(encoding="utf-8")


@pytest.mark.golden_fast
def test_all_pdf_paint_and_download_gate_is_required_in_postdeploy_workflow() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci-cd.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"]["post-deploy-live-e2e"]
    steps = [step for step in job["steps"] if isinstance(step.get("run"), str)
        and _invokes_all_pdf_gate(step["run"])]
    assert len(steps) == 1, (
        "R17-REG-1-CI-WIRING: post-deploy job omits the required all-PDF paint/browser-download gate; "
        "Blob/parser checks and the PUMP-only local gate are not substitutes",
        [step.get("name") for step in job["steps"]],
    )
    gate = steps[0]
    assert job.get("continue-on-error", False) is False
    assert gate.get("continue-on-error", False) is False
    assert "if" not in gate, "Do not conditionally suppress the required PDF gate"
    assert gate["env"]["PLAYWRIGHT_BASE_URL"] == "${{ needs.deploy.outputs.frontend_url }}"
    assert gate["env"]["LIVE_API_URL"] == "${{ needs.deploy.outputs.gateway_url }}"


@pytest.mark.golden_fast
def test_hosted_font_positive_diagnostic_reads_fresh_source_verified_cad_not_historical_negative() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/github-hosted-canary.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"]["cad-font-diagnostic"]
    steps = job["steps"]
    diagnostic, = [s for s in steps if "diagnose_phase28i_cad_font_landing.py" in str(s.get("run", ""))]
    args = shlex.split(diagnostic["run"])
    package = args[args.index("--package")+1]
    assert package == "scratch/cad-font-current/test_actual_failed_source_repl0/actual-frozen-source-after.zip", (
        "CAD_FONT_DIAGNOSTIC_REUSES_HISTORICAL_NEGATIVE_AS_POSITIVE", package)
    producers = [s for s in steps if "test_actual_failed_source_replay_preserves_reference_cad_and_numeric_proofs"
                 in str(s.get("run", ""))]
    producer, = producers
    assert steps.index(producer) < steps.index(diagnostic)
    tokens = shlex.split(producer["run"])
    assert tokens[:3] == ["python", "-m", "pytest"]
    assert tokens[tokens.index("--basetemp")+1] == "scratch/cad-font-current"
    assert job.get("continue-on-error", False) is False
    for step in (producer, diagnostic):
        assert step.get("continue-on-error", False) is False and "if" not in step
