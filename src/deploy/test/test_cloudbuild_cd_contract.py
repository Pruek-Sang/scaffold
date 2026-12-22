"""Static safety and lean-architecture contracts for Google Cloud Build CI/CD."""
from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
CB_DIR = REPO_ROOT / "src" / "deploy" / "cloudbuild"
GH_DIR = REPO_ROOT / ".github" / "workflows"


def test_all_cloudbuild_yamls_parse_cleanly_without_encoding_corruption() -> None:
    yamls = sorted(CB_DIR.glob("*.yaml"))
    assert {p.name for p in yamls} >= {
        "ci-fast-verify.yaml",
        "ci-full-audit.yaml",
        "ci-live-pipeline.yaml",
        "ci-rag-golden-eval.yaml",
    }
    for path in yamls:
        raw = path.read_text(encoding="utf-8")
        assert "\u00a3{" not in raw, f"Corrupted pound-sign substitution in {path.name}"
        parsed = yaml.safe_load(raw)
        assert isinstance(parsed, dict) and parsed.get("steps"), f"Invalid YAML steps in {path.name}"


def test_only_hosted_scaffold_verification_runs_automatically() -> None:
    for wf in sorted(GH_DIR.glob("*.yml")):
        parsed = yaml.safe_load(wf.read_text(encoding="utf-8"))
        # PyYAML parses bare `on:` as boolean True
        triggers = parsed.get("on", parsed.get(True, {}))
        if isinstance(triggers, list):
            trigger_names = set(triggers)
        elif isinstance(triggers, dict):
            trigger_names = set(triggers.keys())
        else:
            trigger_names = {str(triggers)}
        if wf.name == "scaffold.yml":
            assert trigger_names == {"push", "pull_request", "workflow_dispatch"}
            assert parsed["permissions"] == {"contents": "read"}
            continue
        forbidden = trigger_names - {"workflow_dispatch"}
        assert not forbidden, (
            f"{wf.name} still has automatic GitHub Actions trigger(s) {forbidden}; "
            "only scaffold.yml can run automatic verification."
        )


def test_live_pipeline_enforces_predeploy_canary_onprod_and_policy_2a_rollback() -> None:
    raw = (CB_DIR / "ci-live-pipeline.yaml").read_text(encoding="utf-8")
    parsed = yaml.safe_load(raw)
    step_ids = [step["id"] for step in parsed["steps"]]
    required_order = [
        "verify-source",
        "backend-lint-and-fast-tests",
        "frontend-verify-and-build",
        "build-gateway-production",
        "verify-rag-production",
        "live-27-end-to-end-audit",
        "master-red-ledger",
        "verify-main-fast",
        "publish-verified-images",
        "migrate-canary-promote",
        "onprod-track-L1-api-rag",
        "onprod-track-L2-32docs-rbac",
        "onprod-track-L3-browser-e2e",
        "onprod-verdict-and-rollback",
    ]
    for step_id in required_order:
        assert step_id in step_ids, f"Missing required step '{step_id}' in ci-live-pipeline.yaml"
    assert step_ids.index("master-red-ledger") < step_ids.index("publish-verified-images")
    assert step_ids.index("publish-verified-images") < step_ids.index("migrate-canary-promote")
    assert step_ids.index("migrate-canary-promote") < step_ids.index("onprod-track-L1-api-rag")
    assert step_ids.index("onprod-track-L3-browser-e2e") < step_ids.index("onprod-verdict-and-rollback")

    # Enforce strict Cloud Build DAG topological order (every waitFor must appear earlier)
    seen_ids: set[str] = set()
    for step in parsed["steps"]:
        for dep in step.get("waitFor") or []:
            if dep != "-":
                assert dep in seen_ids, (
                    f"Step {step.get('id')} waits for '{dep}' which is not defined earlier"
                )
        if step.get("id"):
            seen_ids.add(step["id"])

    # Anti-cheat & Policy 2A rollback guards
    assert "--max-skipped=0" in raw
    assert "release.py rollback" in raw
    assert "test_v1_1_catalog_guard.py" in raw
    assert "test_wave1d_smoke.py" not in raw, "Stale alembic-018 test must not run in Cloud Build"
    assert "SCAFFOLD_LIVE_E2E=1" in raw
    assert "--mode production" in raw

    # google-cloud-cli:slim does not expose python3 on $PATH; every step running
    # Python inside google-cloud-cli:slim must resolve gcloud's bundled python.
    for step in parsed["steps"]:
        if "google-cloud-cli:slim" in str(step.get("name", "")):
            assert step.get("entrypoint") != "python3", (
                f"Step {step.get('id')} must not use entrypoint: python3 on google-cloud-cli:slim"
            )
            body = " ".join(str(a) for a in (step.get("args") or []))
            if "release.py" in body or "summarize_junit.py" in body:
                assert "basic.python_location" in body, (
                    f"Step {step.get('id')} must resolve bundled python via gcloud info"
                )


def test_migrate_entrypoint_preserves_seed_purge_quota_safety_order() -> None:
    raw = (CB_DIR / "migrate.py").read_text(encoding="utf-8")
    assert "pg_try_advisory_lock" in raw
    assert "seed_preliminary_price_book" in raw
    seed_pos = raw.index("await seed_e2e_test_accounts(")
    purge_pos = raw.index("await run_maintenance(")
    quota_pos = raw.index("await reset_ci_ai_quota(")
    assert seed_pos < purge_pos < quota_pos
    assert "retention_hours=24" in raw
    assert "apply=True" in raw


def test_rag_golden_eval_uses_valid_register_and_project_schema() -> None:
    raw = (REPO_ROOT / "src" / "ai" / "tests" / "test_golden_eval_runner.py").read_text(
        encoding="utf-8"
    )
    assert '"display_name"' in raw
    assert '"full_name"' not in raw
    assert '"owner_id"' in raw
    assert "/api/v1/projects/{project_id}" in raw


def test_circleci_pipeline_mirrors_cloudbuild_ci_cd_livetest_and_rollback() -> None:
    cfg_path = REPO_ROOT / ".circleci" / "config.yml"
    assert cfg_path.is_file(), "Missing .circleci/config.yml failover pipeline"
    raw = cfg_path.read_text(encoding="utf-8")
    parsed = yaml.safe_load(raw)
    assert parsed["version"] == 2.1
    jobs = parsed["jobs"]
    workflow_jobs = parsed["workflows"]["scaffold-full-parity-pipeline"]["jobs"]

    required_jobs = [
        "verify-source",
        "backend-lint-and-fast-tests",
        "frontend-verify-and-build",
        "gateway-docker-and-ephemeral-audit",
        "viewer-evidence",
        "master-red-ledger",
        "cd-publish-and-deploy-cloudrun",
        "onprod-track-L1-api-rag",
        "onprod-track-L3-browser-e2e",
        "onprod-track-L2-32docs-rbac",
        "onprod-verdict-and-rollback",
    ]
    for job_name in required_jobs:
        assert job_name in jobs, f"Missing CircleCI job '{job_name}'"

    # Every workflow entry must reference an existing job and valid requires
    declared_in_workflow: list[str] = []
    for entry in workflow_jobs:
        name = entry if isinstance(entry, str) else next(iter(entry.keys()))
        assert name in jobs, f"Workflow references undefined CircleCI job '{name}'"
        if isinstance(entry, dict):
            for req in entry[name].get("requires") or []:
                assert req in declared_in_workflow, (
                    f"CircleCI job '{name}' requires '{req}' which is not defined earlier"
                )
        declared_in_workflow.append(name)

    # Full parity checks against Cloud Build ci-live-pipeline.yaml
    assert "--max-skipped=0" in raw
    assert "--min-tests=150" in raw
    assert "--min-tests=40" in raw
    assert "release.py gate" in raw
    assert "release.py release" in raw
    assert "release.py rollback" in raw
    assert "run_live_27_audit.py" in raw
    assert "--mode ephemeral" in raw
    assert "--mode production" in raw
    assert "SCAFFOLD_LIVE_E2E=1" in raw or 'SCAFFOLD_LIVE_E2E: "1"' in raw
    assert "test_v1_1_catalog_guard.py" in raw

    # Permit commit metadata only in the declarative receipt condition.
    # A raw heredoc or a commit subject interpolated in a shell must fail.
    import re

    receipt_condition = (
        '- equal: ["ci: request isolated Full and ROUND on main", '
        '<< pipeline.git.commit.subject >>]'
    )
    assert sum(line.strip() == receipt_condition for line in raw.splitlines()) == 1
    receipt_step, = [
        s["when"] for s in jobs["master-red-ledger"]["steps"]
        if isinstance(s, dict) and "when" in s
    ]
    assert receipt_step["condition"] == {"or": [
        {"equal": ["ci: request isolated Full and ROUND on main", "<< pipeline.git.commit.subject >>"]},
        "<< pipeline.parameters.force_full_run >>",
        "<< pipeline.parameters.deploy_production >>",
        "<< pipeline.parameters.run_onprod_livetest >>",
    ]}
    assert receipt_step["steps"] == [{"store_artifacts": {
        "path": "_cb_live_report/full-receipt.json",
        "destination": "full-receipt.json",
    }}]
    for lineno, line in enumerate(raw.splitlines(), start=1):
        if "<<" in line and line.strip() != receipt_condition:
            cleaned = re.sub(r"<<\s*(?:pipeline\.)?parameters\.[a-zA-Z0-9_]+\s*>>", "", line)
            assert "<<" not in cleaned, (
                f".circleci/config.yml:{lineno} contains raw '<<' outside CircleCI parameter syntax: {line.strip()}"
            )

    # Never attach_workspace into `.` before `checkout` (git clone fails on non-empty `.`).
    for job_name, job_def in jobs.items():
        steps = job_def.get("steps") or []
        seen_checkout = False
        for step in steps:
            if step == "checkout":
                seen_checkout = True
            elif isinstance(step, dict) and "attach_workspace" in step and not seen_checkout:
                target = str((step["attach_workspace"] or {}).get("at", "")).strip()
                assert target not in {".", "./"}, (
                    f"CircleCI job '{job_name}' attaches workspace to '{target}' before checkout"
                )


def test_circleci_pushes_do_not_run_production_jobs() -> None:
    raw = (REPO_ROOT / ".circleci" / "config.yml").read_text(encoding="utf-8")
    config = yaml.safe_load(raw)
    for key in ("deploy_production", "run_onprod_livetest"):
        param = config["parameters"][key]
        assert param["type"] == "boolean" and param["default"] is False
    for legacy_flag in ("CIRCLE_ENABLE_CD_DEPLOY", "CIRCLE_RUN_ONPROD_LIVETEST"):
        assert legacy_flag not in raw

    # A project environment setting must never turn a push into a live run.
    gate = (
        'pipeline.git.branch == "main" and '
        '(pipeline.parameters.deploy_production or pipeline.parameters.run_onprod_livetest)'
    )
    jobs = config["workflows"]["scaffold-full-parity-pipeline"]["jobs"]
    for entry in jobs:
        name, options = (entry, {}) if isinstance(entry, str) else next(iter(entry.items()))
        if name.startswith(("cd-", "onprod-")):
            assert options["filters"] == gate
        elif name == "viewer-evidence":
            assert options["requires"] == ["fast-regression"]
            assert options["filters"] == (
                'pipeline.git.branch == "main" and '
                'pipeline.git.commit.subject == "ci: capture Three.js pilot views on main"'
            )
            steps = config["jobs"][name]["steps"]
            command, = [s["run"]["command"] for s in steps if isinstance(s, dict) and "run" in s]
            assert "SCAFFOLD_LIVE_E2E=0 SCAFFOLD_VISUAL_LIVE_GATE=0" in command
            assert "RF05_INPUT=/tmp/workspace/_cb_live_report/matrix/fast" in command
            assert "e2e/viewer-evidence.spec.ts" in command
            assert not any(term in command for term in ("release.py", "gcloud", "SCAFFOLD_LIVE_E2E=1"))
        elif name == "full-regression":
            assert options["filters"] == (
                'pipeline.git.branch == "main" and '
                '(pipeline.git.commit.subject == "ci: request isolated Full and ROUND on main" or '
                'pipeline.parameters.force_full_run or pipeline.parameters.deploy_production or '
                'pipeline.parameters.run_onprod_livetest)'
            )
        else:
            assert "filters" not in options
    deploy = config["jobs"]["cd-publish-and-deploy-cloudrun"]
    commands = [s["run"]["command"] for s in deploy["steps"] if isinstance(s, dict) and "run" in s]
    assert 'if [ "<< pipeline.parameters.deploy_production >>" != "true" ]; then' in commands[0]
    assert "circleci-agent step halt" in commands[1]


def test_audit_accepts_a_pending_price_only_where_no_rate_exists() -> None:
    from openpyxl import Workbook

    from src.deploy.cloudbuild.run_live_27_audit import PRICE_PENDING, _honest_pending

    def judge(formula: str, shown: object, rate: float | None = None, linked: object = PRICE_PENDING) -> bool:
        live, values = Workbook(), Workbook()
        for book in (live, values):
            book.active.title = "แบบ ปร.4"
            book.create_sheet("แบบ ปร.5")
        sheet = live["แบบ ปร.4"]
        sheet["A9"], sheet["E9"], sheet["F9"] = 1, rate, formula
        values["แบบ ปร.4"]["F9"], values["แบบ ปร.5"]["E8"] = shown, linked
        return _honest_pending(sheet, sheet["F9"], values)

    amount = f'=IF(ISNUMBER(E9),ROUND(C9*E9,2),"{PRICE_PENDING}")'
    assert judge(amount, PRICE_PENDING)
    assert judge("='แบบ ปร.5'!E8", PRICE_PENDING)
    # A known rate, an empty cache, a plain formula or a priced link must not read as pending.
    assert not judge(amount, PRICE_PENDING, rate=100.0)
    assert not judge(amount, None)
    assert not judge("=ROUND(C9*E9,2)", PRICE_PENDING)
    assert not judge("='แบบ ปร.5'!E8", PRICE_PENDING, linked=200.0)


def test_owner_package_waits_for_delivery_without_skipping_contractor_guard(monkeypatch):
    import io
    import zipfile

    from src.deploy.cloudbuild import run_live_27_audit as audit

    monkeypatch.setenv("SMOKE_ISOLATION_PASSWORD", "")
    monkeypatch.setattr(audit, "_login_with_retry", lambda *args: (200, b'{"access_token":"test"}', {}))
    contents = io.BytesIO()
    with zipfile.ZipFile(contents, "w") as z:
        z.writestr("manifest.json", "{}")
        z.writestr("sample", b"x" * 256)

    for scenario in ("slow", "timeout", "corrupt", "missing_manifest", "unlocked"):
        calls = []

        def request(method, path, *, token, timeout):
            assert method == "GET"
            calls.append(path)
            if path.endswith("/owner.zip"):
                assert 123 < timeout <= 180
                if scenario == "timeout":
                    raise TimeoutError("do not log the request")
                if scenario == "corrupt":
                    return 200, b"x" * 512, {}
                if scenario == "missing_manifest":
                    return 200, contents.getvalue().replace(b"manifest.json", b"not_here.json"), {}
                return 200, contents.getvalue(), {}
            if path.endswith("/contractor.zip"):
                if scenario == "unlocked":
                    return 200, contents.getvalue(), {}
                return 409, b"contractor_pack_locked", {}
            return (401 if len(calls) == 1 else 404), b"", {}

        client = audit.HttpClient("https://example.invalid")
        monkeypatch.setattr(client, "request", request)
        checks, report = [], {"reds": []}
        audit.run_rbac_security_controls(client, "project", "owner", checks, report)
        assert len(calls) == len(checks) == 5
        assert calls[-1].endswith("/contractor.zip")
        assert all(c.passed for c in checks[:3])
        assert checks[3].passed == (scenario in {"slow", "unlocked"})
        assert checks[4].passed == (scenario != "unlocked")
        assert len(report["reds"]) == int(scenario != "slow")
        assert "do not log" not in str(report)
