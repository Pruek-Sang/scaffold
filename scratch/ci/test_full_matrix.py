"""Exercise the GitHub Actions split and aggregation contracts without executing product suites."""

import json
import xml.etree.ElementTree as ET

import pytest
import yaml

import db_transfer
import document_jobs
import full_matrix as matrix
import ticket_gate
import viewer_inputs


def test_postgres_transfer_does_not_double_count_parallel_requests():
    windows = db_transfer.RequestWindows(100)
    windows.sample(107)
    windows.active["layout-commit"] = 1
    windows.sample(110)
    windows.active["layout-commit"] += 1
    windows.sample(140)
    windows.active["boq"] = 1
    windows.sample(144)
    del windows.active["layout-commit"]
    windows.sample(160)
    assert windows.sizes == {"outside_http": 7, "layout-commit": 33, "concurrent_routes": 4, "boq": 16}
    assert sum(windows.sizes.values()) == 60


@pytest.mark.parametrize(("path", "group"), [
    ("/projects/p/design-runs/r/bim/scene.json", "scene_3d"),
    ("/projects/p/canvas-data", "canvas-data"),
    ("/design-runs/r", "run_detail"),
    ("/design-runs/r/boq", "boq"),
    ("/design-runs/r/exports", "export_list"),
    ("/design-runs/r/exports/batches/b", "export_status"),
    ("/exports/e/download", "download"),
])
def test_postgres_transfer_splits_project_reads(path, group):
    assert db_transfer.category("GET", "/api/v1" + path) == group


def test_documents_have_disjoint_jobs_and_a_single_ledger(tmp_path):
    # A repeated module within the main job also duplicates JUnit IDs at fan-in.
    runner = (matrix.ROOT / "scratch/ci/github/backend.sh").read_text(encoding="utf8")
    extra = runner.split("\nextra=(\n", 1)[1].split("\n)", 1)[0]
    paths = [line.strip() for line in extra.splitlines() if line.strip().startswith("tests/")]
    assert len(paths) == len(set(paths))
    assert {
        "tests/unit/civil/test_rc_detailing_and_supports.py",
        "tests/unit/test_roof_site_wind.py",
        "tests/unit/test_structural_basis_register.py",
    } <= set(paths)
    cfg = yaml.safe_load((matrix.ROOT / ".github/workflows/scaffold.yml").read_text(encoding="utf8"))
    job = cfg["jobs"]["backend-lint-and-fast-tests"]
    groups = job["strategy"]["matrix"]["part"]
    assert json.dumps(["backend", *document_jobs.PARTS], separators=(",", ":")) in groups
    assert "document_jobs.py run" in str(job["steps"])
    assert "document_jobs.py" in str(cfg["jobs"]["master-red-ledger"]["steps"])
    assert job["strategy"]["fail-fast"] is False
    modules = {n.split("::")[0] for parts in document_jobs.PARTS.values() for n in parts if n.startswith("tests/")}
    assert len(modules) == 16
    assert {"src/backend/" + m for m in modules} <= set(json.loads(matrix.SUITES.read_text())["full"])
    expected = ["01-backend-fast", *document_jobs.PARTS]
    for name in expected:
        (tmp_path / f"{name}.xml").write_text(
            f'<testsuites><testsuite><testcase classname="docs" name="{name}"/></testsuite></testsuites>'
        )
    document_jobs.merge(tmp_path)
    assert matrix.junit(tmp_path / "01-backend-fast.xml") == [f"docs::{n}" for n in expected]
    with pytest.raises(ValueError, match="Overlapping"):
        document_jobs.merge(tmp_path)


def test_parallel_contract():
    jobs = yaml.safe_load((matrix.ROOT / ticket_gate.WORKFLOW).read_text(encoding="utf8"))["jobs"]
    independent = {
        "fast-regression", "full-regression", "backend-lint-and-fast-tests",
        "frontend-verify-and-build", "gateway-docker-and-ephemeral-audit", "room-swap-journey",
        "web-documents", "web-limits",
    }
    for name in independent:
        assert jobs[name]["needs"] == "verify-source"
    # The shared, house-independent checks must have exactly one required owner.
    assert jobs["web-limits"]["strategy"]["matrix"]["house"].count("muji right") == 1
    assert not jobs["web-limits"].get("continue-on-error", False)
    assert set(jobs["master-red-ledger"]["needs"]) == independent | {"verify-source", "viewer-evidence"}
    assert jobs["production"]["needs"] == "master-red-ledger"
    commands = "\n".join(step.get("run", "") for step in jobs["production"]["steps"])
    assert commands.index("publish.sh") < commands.index("l1.sh") < commands.index("l3.sh") < commands.index("l2.sh")
    assert commands.index("l2.sh") < commands.index("live_result.py")
    for name in ("fast-regression", "full-regression"):
        job = jobs[name]
        assert len(job["strategy"]["matrix"]["part"]) == matrix.PARTS == 4
        assert job["strategy"]["fail-fast"] is False
        assert job["services"]["postgres"]["env"]["POSTGRES_DB"] == "scaffold_ci"
        assert "scratch/ci/requirements.txt" in str(job["steps"])


@pytest.mark.parametrize("fault", ["none", "partial", "old_attempt", "other_run", "duplicate", "wrong_source"])
def test_viewer_preflight_matches_each_tested_version(tmp_path, fault):
    stamp = dict(sha="a" * 40, workflow="52351822580", attempt="2", source_sha256="b" * 64)
    binding = dict(source=stamp["sha"], workflow=stamp["workflow"], attempt=stamp["attempt"])
    cases = [(f, h) for f in viewer_inputs.FAMILIES for h in viewer_inputs.HANDS]
    for index, (family, hand) in enumerate(cases):
        if fault == "partial" and index != 2:
            continue
        folder = tmp_path / str(index)
        folder.mkdir()
        identity = dict(stamp, index=index, mode="fast")
        if fault == "wrong_source" and index == 2:
            identity["source_sha256"] = "c" * 64
        (folder / "identity.json").write_text(json.dumps(identity))
        for version, pattern in viewer_inputs.VERSIONS.items():
            case = pattern.format(family, hand)
            owner = dict(binding, run=case, project=str(index), spec=version)
            view = dict(binding, canvas=dict(project_id=str(index), run_id=case), scene=dict(
                project_id=str(index), lineage=dict(design_run_id=case, spec_id=version)))
            if index == 2 and version == "V2":
                if fault == "old_attempt":
                    view["attempt"] = "1"
                elif fault == "other_run":
                    view["scene"]["lineage"]["design_run_id"] = "not-the-verified-run"
                elif fault == "duplicate":
                    (tmp_path / "0" / f"viewer-{case}.json").write_text(json.dumps(view))
            (folder / f"consistency-{case}.json").write_text(json.dumps(owner))
            (folder / f"viewer-{case}.json").write_text(json.dumps(view))
    report = viewer_inputs.inspect(tmp_path, stamp)
    assert len(report["cases"]) == 12
    assert bool(report["problems"]) == (fault != "none")
    if fault == "partial":
        assert report["missing"] == ["ci-2-fast-0", "ci-2-fast-1", "ci-2-fast-3"]


def test_full_mode_commands_use_the_same_strict_main_selector():
    cfg = yaml.safe_load((matrix.ROOT / ticket_gate.WORKFLOW).read_text(encoding="utf8"))
    jobs = cfg["jobs"]
    selector, = [s["run"] for s in jobs["verify-source"]["steps"] if s.get("id") == "check"]
    for guard in ('full|live|deploy|preview)', 'test "$GITHUB_EVENT_NAME" = workflow_dispatch',
                  'test "$GITHUB_REF" = refs/heads/main', "echo full=true"):
        assert guard in selector
    assert cfg[True]["workflow_dispatch"]["inputs"]["mode"]["default"] == "fast"
    for name, script, command in (
        ("backend-lint-and-fast-tests", "backend.sh", "extra=()"),
        ("master-red-ledger", "ledger.sh", "flags+=(--full)"),
    ):
        assert jobs[name]["env"]["FULL"] == "${{ needs.verify-source.outputs.full }}"
        assert f"bash scratch/ci/github/{script}" in str(jobs[name]["steps"])
        body = (matrix.ROOT / "scratch/ci/github" / script).read_text(encoding="utf8")
        assert 'if [[ "$FULL" == true ]]; then\n  ' + command in body


def test_backend_full_does_not_repeat_matrix_modules():
    # Full clears extra; its regular JUnit must be disjoint from every matrix tier.
    backend = (matrix.ROOT / "scratch/ci/github/backend.sh").read_text(encoding="utf8")
    ordinary, full = backend.split("extra=()", 1)
    regular = full.split("--junitxml=", 1)[0].split("pytest -c pytest.ini", 1)[1].split()
    suites = json.loads(matrix.SUITES.read_text(encoding="utf8"))
    registered = {path.removeprefix("src/backend/") for files in suites.values() for path in files}
    # A file::case selector also repeats work when Full owns the entire file.
    overlap = {arg for arg in regular if arg.partition("::")[0] in registered}
    assert not overlap, sorted(overlap)
    fast_only = ordinary.split("extra=(", 1)[1].split()
    assert "tests/unit/test_floor_notes_fit.py" in fast_only
    assert "tests/unit/test_phase28i_estimate_review.py" in fast_only


def test_full_workers_overlap_and_propagate_failure(tmp_path, monkeypatch):
    import threading
    import regression

    barrier = threading.Barrier(2, timeout=10)
    called = []
    envs = {
        tier: {key: f"{tier}-{key}" for key in ("DATABASE_URL", "TMPDIR", "XDG_CACHE_HOME")}
        for tier in ("full", "round")
    }

    def run(tier, out, *, part, env):
        assert env == envs[tier] and out == tmp_path and part == 2
        barrier.wait()
        called.append(tier)
        if tier == "round":
            raise RuntimeError("round failed")

    monkeypatch.setattr(regression, "run_suite", run)
    with pytest.raises(RuntimeError, match="round failed"):
        matrix.parallel_full(tmp_path, 2, envs)
    assert sorted(called) == ["full", "round"]
    for key in envs["round"]:
        shared = {**envs["round"], key: envs["full"][key]}
        with pytest.raises(ValueError, match="Shared regression resource"):
            matrix.parallel_full(tmp_path, 2, {**envs, "round": shared})


def test_schedule_on_measured_groups():
    history = json.loads(matrix.TIMINGS.read_text(encoding="utf8"))["tiers"]
    for mode, tiers in matrix.TIERS.items():
        owners = matrix.schedule(mode, {})
        loads = [0.0] * matrix.PARTS
        for tier in tiers:
            costs = history[tier]["seconds"]
            assert {owners[k] for k in costs} == set(range(matrix.PARTS))
            for k, cost in costs.items():
                loads[owners[k]] += cost
        if mode == "full":
            assert max(loads) - min(loads) < 60
        else:
            swaps = [k for k in owners if "::test_room_swap_recalculates_the_house" in k]
            assert len(swaps) == matrix.PARTS == len({owners[k] for k in swaps})
            cases = [node for node in history["fast"]["additions"]
                     if node.startswith("tests/api/test_layout_promotion.py::")]
            selected = matrix.schedule("fast", {"fast": swaps + cases})
            assert len(cases) >= 16 and set(selected) == set(swaps + cases)
            assert len({selected[node] for node in cases}) > 1
            assert len({selected[node] for node in swaps}) == matrix.PARTS
    assert matrix.case_name("tests/x.py::Y::test_f[a.b::c]") == "tests.x.Y::test_f[a.b::c]"


@pytest.fixture()
def reports(tmp_path, monkeypatch):
    stamp = {"sha": "a" * 40, "workflow": "flow", "source_sha256": "b" * 64}
    nodes = [f"tests/t{i}.py::test_x[v.1]" for i in range(4)]
    suites = tmp_path / "suites.json"
    suites.write_text(json.dumps({"fast": ["src/backend/" + n.split("::")[0] for n in nodes]}))
    times = tmp_path / "times.json"
    times.write_text(json.dumps({"tiers": {"fast": {
        "seconds": {}, "count": 4, "inventory": matrix.digest(list(map(matrix.case_name, nodes))),
    }}}))
    monkeypatch.setattr(matrix, "TIMINGS", times)
    monkeypatch.setattr(matrix, "SUITES", suites)
    root = tmp_path / "results"
    for i, node in enumerate(nodes):
        folder = root / str(i)
        folder.mkdir(parents=True)
        (folder / "identity.json").write_text(json.dumps({**stamp, "index": i, "mode": "fast"}))
        (folder / "fast.json").write_text(json.dumps({
            "collection": nodes, "phases": {node: ["setup", "call", "teardown"]},
        }))
        tree = ET.Element("testsuite")
        ET.SubElement(tree, "testcase", classname=f"tests.t{i}", name="test_x[v.1]")
        ET.ElementTree(tree).write(folder / "regression-fast.xml")
    return root, stamp


@pytest.mark.parametrize("defect", [
    "sha", "workflow", "source_sha256", "index", "missing", "phase", "collection",
    "skipped", "error", "failure", "substitution", "duplicate",
])
def test_matrix_rejects_bad_evidence(reports, defect):
    root, stamp = reports
    assert matrix.audit(root, stamp, "fast")["groups"] == [{"fast": 1}] * 4
    directory = root / "0"
    if defect == "missing":
        directory.rename(root / "extra")
    elif defect in (*stamp, "index"):
        path = directory / "identity.json"
        info = json.loads(path.read_text())
        info[defect] = "invalid"
        path.write_text(json.dumps(info))
    elif defect in ("phase", "collection"):
        path = directory / "fast.json"
        data = json.loads(path.read_text())
        if defect == "phase":
            next(iter(data["phases"].values())).pop()
        else:
            data["collection"].pop()
        path.write_text(json.dumps(data))
    else:
        path = directory / "regression-fast.xml"
        xml = ET.parse(path)
        case = xml.find("testcase")
        if defect == "substitution":
            case.set("name", "test_x[v.2]")
        elif defect == "duplicate":
            xml.getroot().append(case)
        else:
            ET.SubElement(case, defect)
        xml.write(path)
    with pytest.raises(ValueError):
        matrix.audit(root, stamp, "fast")


def test_larger_inventory_cannot_replace_a_baseline_parameter():
    a, b, c, d = [f"tests/a.py::test_case[{key}]" for key in "abcd"]
    history = {"count": 2, "inventory": matrix.digest(list(map(matrix.case_name, [a, b])))}
    with pytest.raises(ValueError):
        matrix.verify_inventory("full", [b, c, d], history)
    history["additions"] = [d]
    matrix.verify_inventory("full", [b, d, a], history)
    for changed in ([b, c, d], [b, a], [b, d, d, a]):
        with pytest.raises(ValueError):
            matrix.verify_inventory("full", changed, history)


def test_unregistered_tests_are_named_before_main():
    import inventory_check as check

    assert check.file_problems(check.modules(), check.named_by_ci(), json.loads(
        check.UNLISTED.read_text(encoding="utf8"))) == []
    new, = check.file_problems({"tests/a.py", "tests/b.py"}, {"tests/a.py"}, [])
    assert new.startswith("tests/b.py runs in no CI list")
    assert len(check.file_problems({"tests/a.py"}, {"tests/a.py"}, ["tests/a.py", "tests/gone.py"])) == 2
    suites = {"fast": ["src/backend/tests/a.py"], "full": ["src/backend/tests/b.py"]}
    moved, = check.misplaced_cases(suites, {"fast": {"additions": ["tests/a.py::x", "tests/b.py::y"]}, "full": {}})
    assert moved.startswith("fast: tests/b.py")
    a, b, c = [f"tests/a.py::test_case[{key}]" for key in "abc"]
    history = {"count": 1, "inventory": matrix.digest([matrix.case_name(a)]), "additions": [b]}
    assert check.case_problem("full", [a, b], history) is None
    assert "1 collected cases have no reviewed ID" in check.case_problem("full", [a, b, c], history)
    assert b in check.case_problem("full", [a], history)


def test_full_receipt_cannot_mix_or_omit_teams():
    proof = {
        "provider": "circleci", "workflow": "01234567-1234-1234-1234-123456789abc",
        "revision": "a" * 40, "source_sha256": "b" * 64, "inventory": "c" * 64,
        "counts": dict(fast=308, full=2600, round=68, smoke=16, vitest=254,
                       regressions=0, round_failures=0),
        "groups": [{"full": 650, "round": 17}] * 4, "fast_groups": [{"fast": 77}] * 4,
    }
    ticket_gate.validate_hosted(proof, "a" * 40, "b" * 64)
    for key, change in (("groups", proof["groups"][:3]), ("fast_groups", []),
                        ("provider", "offline"), ("revision", "d" * 40), ("workflow", "")):
        with pytest.raises(ValueError):
            ticket_gate.validate_hosted({**proof, key: change}, "a" * 40, "b" * 64)


def test_document_scope_filters_by_exact_function_before_sharding():
    policy = {"retired_tests": {"tests/a.py": ["test_old"]}, "retired_modules": ["tests/b.py"]}
    nodes = ["tests/a.py::test_old[1]", "tests/a.py::test_old_pdf", "tests/c.py::test_old"]
    assert matrix.active_nodes(nodes, policy) == nodes[1:]
    with pytest.raises(ValueError, match="re-registered"):
        matrix.active_nodes(["tests/b.py::test_pdf"], policy)


def test_document_only_closeout_preserves_reviewed_limits():
    policy = json.loads(matrix.SUITES.with_name("document_scope.json").read_text(encoding="utf8"))
    for tier, counts in policy["counts"].items():
        assert counts["original"] == counts["active"] + counts["retired"]
        assert ticket_gate.MINIMUM[tier] == counts["active"]
        short = {**ticket_gate.MINIMUM, tier: counts["active"] - 1, "regressions": 0, "round_failures": 0}
        with pytest.raises(RuntimeError):
            ticket_gate.validate_counts({"source_sha256": "a", "counts": short}, "a")
    assert not any(set(policy["retired_modules"]) & {p.removeprefix("src/backend/") for p in files}
                   for files in json.loads(matrix.SUITES.read_text(encoding="utf8")).values())
