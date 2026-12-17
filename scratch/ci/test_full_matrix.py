"""Exercise the real CircleCI split and aggregation contracts without executing product suites."""

import json
import xml.etree.ElementTree as ET

import pytest
import yaml

import full_matrix as matrix
import ticket_gate


def test_parallel_contract():
    cfg = yaml.safe_load((matrix.ROOT / ".circleci/config.yml").read_text(encoding="utf8"))
    entries = cfg["workflows"]["scaffold-full-parity-pipeline"]["jobs"]
    jobs = {k: v for entry in entries if isinstance(entry, dict) for k, v in entry.items()}
    independent = {
        "fast-regression", "full-regression", "backend-lint-and-fast-tests",
        "frontend-verify-and-build", "gateway-docker-and-ephemeral-audit",
    }
    for name in independent:
        assert jobs[name]["requires"] == ["verify-source"]
    assert set(jobs["master-red-ledger"]["requires"]) == independent
    assert jobs["cd-publish-and-deploy-cloudrun"]["requires"] == ["master-red-ledger"]
    assert jobs["onprod-track-L2-32docs-rbac"]["requires"] == ["onprod-track-L3-browser-e2e"]
    for name in ("fast-regression", "full-regression"):
        job = cfg["jobs"][name]
        assert job["parallelism"] == matrix.PARTS == 4
        assert job["docker"][1]["environment"]["POSTGRES_DB"] == "scaffold_ci"
        assert "prepare-regression" in job["steps"]
    assert not any(p["default"] for p in cfg["parameters"].values())


def test_full_mode_commands_use_the_same_strict_main_selector():
    cfg = yaml.safe_load((matrix.ROOT / ".circleci/config.yml").read_text(encoding="utf8"))
    subject = "ci: request isolated Full and ROUND on main"
    # The workflow filters and artifact condition are covered by the CD contract.
    # Independently ensure the two shell selectors keep the matching case owners.
    selector = [
        'if [ "$CIRCLE_BRANCH" = "main" ] && {',
        f'[ "$(git log -1 --format=%s)" = "{subject}" ] ||',
        '[ "<< pipeline.parameters.force_full_run >>" = "true" ] ||',
        '[ "<< pipeline.parameters.deploy_production >>" = "true" ] ||',
        '[ "<< pipeline.parameters.run_onprod_livetest >>" = "true" ]',
        '}; then',
    ]
    for name in ("backend-lint-and-fast-tests", "master-red-ledger"):
        steps = cfg["jobs"][name]["steps"]
        cmd, = [step["run"]["command"] for step in steps if isinstance(step, dict)
                and "run" in step and subject in step["run"]["command"]]
        lines = [line.strip() for line in cmd.splitlines()]
        start = lines.index(selector[0])
        assert lines[start:start + len(selector)] == selector
        assert lines[start + len(selector)] == (
            "extra=()" if name == "backend-lint-and-fast-tests" else "flags+=(--full)"
        )
        assert "<< pipeline.git.commit.subject >>" not in cmd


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
