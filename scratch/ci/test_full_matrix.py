"""Exercise the GitHub Actions split and aggregation contracts without executing product suites."""

import json
import xml.etree.ElementTree as ET

import pytest
import yaml

import full_matrix as matrix
import ticket_gate


def test_parallel_contract():
    jobs = yaml.safe_load((matrix.ROOT / ticket_gate.WORKFLOW).read_text(encoding="utf8"))["jobs"]
    independent = {
        "fast-regression", "full-regression", "backend-lint-and-fast-tests",
        "frontend-verify-and-build", "gateway-docker-and-ephemeral-audit", "room-swap-journey",
        "web-limits",
    }
    for name in independent:
        assert jobs[name]["needs"] == "verify-source"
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
