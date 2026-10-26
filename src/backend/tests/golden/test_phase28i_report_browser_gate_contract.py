"""Do not let Cloud green omit the newly required no-mock report UI gate."""
from __future__ import annotations

from pathlib import Path
import shlex

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[4]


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
