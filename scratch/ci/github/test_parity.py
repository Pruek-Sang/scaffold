"""Fail-closed production comparison contracts. No network requests."""
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
import yaml

import parity
from export_batch import issued_exports
from parity_api import LiveProject, ParityError, _pilot


def test_production_comparison_is_manual_private_and_bound():
    config = yaml.safe_load(Path(__file__).parents[3].joinpath(".github/workflows/parity.yml").read_text(encoding="utf8"))
    assert set(config[True]) == {"workflow_dispatch"}
    assert config["permissions"] == {"actions": "read", "contents": "read"}
    assert "refs/heads/main" in config["jobs"]["verify"]["if"]
    job = config["jobs"]["production"]
    assert job["strategy"]["max-parallel"] == 2
    assert job["needs"] == "verify" and job["environment"] == "production"
    assert job["env"]["RELEASE_MODE"] == "live"
    assert tuple(r["case"] for r in job["strategy"]["matrix"]["include"]) == parity.PARTS
    actions = str(job["steps"])
    assert "upload-artifact" not in actions and "publish.sh" not in actions
    assert "--if-generation-match=0" in actions


@pytest.mark.parametrize("name", parity.PARTS)
def test_parity_rejects_local_or_branch_execution(name, monkeypatch):
    family, hand = name.split("-")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/worker/claude/invalid")
    with pytest.raises(ParityError, match="invalid_context"):
        with LiveProject(family, hand):
            pytest.fail("Worker must never access production")
    payload = _pilot(family == "hip", hand == "right")
    assert payload["pilot_layout"]["mirror_x"] == (hand == "right")
    assert payload["pilot_layout"]["frame_study"] == "fixed-frame-1217-v1"
    assert payload["pilot_layout"]["footprint_depth_m"] == (11.0 if family == "hip" else 10.5)


def test_bad_document_is_rejected():
    with pytest.raises(ValueError):
        parity.doc_signature("PUMP-CALC", b"<html>not a PDF</html>")


def test_equal_triangle_counts_do_not_hide_moved_faces_or_material_changes():
    a, b = list(range(9)), list(range(1, 10))
    reference = parity.triangles({"glass": a+b})
    assert reference == parity.triangles({"glass": b+a})
    assert reference != parity.triangles({"glass": a+a})
    assert reference != parity.triangles({"frame": a+b})
    with pytest.raises(ValueError):
        parity.triangles({"glass": a[:-1]})

@pytest.mark.parametrize("error,code", [
    ("Reference price rows changed since the source run", "price_reference_changed"),
    ("private detail", "incomplete_run"),
])
def test_failed_layout_commit_exposes_only_local_codes(monkeypatch, error, code):
    project = LiveProject("muji", "left")
    project._base = "/projects/test"
    replies = iter([{"status": "FEASIBLE", "draft_id": "draft", "source_fingerprint": "fingerprint"},
                    {"source_spec_id": "source", "run_status": "not_created", "run_error": error}])
    monkeypatch.setattr(project, "_post", lambda *args, **kwargs: next(replies))
    with pytest.raises(ParityError) as caught:
        project._swap("source", "run")
    assert caught.value.stage == "layout_commit" and caught.value.reason == code
    assert error not in str(caught.value)


@pytest.mark.parametrize("reuse", [False, True])
def test_complete_revision_downloads_all_files_with_at_most_one_generation(monkeypatch, reuse):
    project = LiveProject("hip", "left")
    run, batch = str(uuid4()), str(uuid4())
    project._runs.add(run)
    root = f"/design-runs/{run}/exports"
    rows = [dict(document_code=f"D-{i}", file_size_bytes=3, file_format="pdf",
                 batch_id=batch, id=str(uuid4())) for i in range(31)]
    calls = []
    replies = {root: rows if reuse else [], root + "?batch_id=" + batch: rows,
               root + "/batches/" + batch: dict(batch_id=batch, status="completed", failed_codes=[])}

    def post(path, status):
        calls.append(path)
        assert path == root and status == 202
        return dict(design_run_id=run, batch_id=batch, document_count=31, status="processing")

    def request(method, path, timeout):
        assert method == "GET"
        calls.append(path)
        return SimpleNamespace(content=b"pdf")

    monkeypatch.setattr(project, "get", replies.__getitem__)
    monkeypatch.setattr(project, "_post", post)
    monkeypatch.setattr(project, "_request", request)
    records = project.prepare_documents(run, [r["document_code"] for r in rows])
    assert all(project.download(code, row, "pdf") == b"pdf" for code, row in records.items())
    assert calls == ([] if reuse else [root]) + [f"/exports/{r['id']}/download" for r in rows]


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", ["partial", "duplicate", "other", "failed", "expired", "timeout", "mixed", "size"])
async def test_bad_issued_batch_never_falls_back_to_regeneration(fault):
    run, batch = str(uuid4()), str(uuid4())
    row = dict(document_code="A", file_size_bytes=3, file_format="pdf", batch_id=batch, id=str(uuid4()))
    second = {**row, "id": str(uuid4()), "document_code": "B"}
    state = dict(status="completed", failed_codes=[], batch_id=batch)
    rows = [row, second]
    if fault == "partial":
        rows.pop()
    if fault == "duplicate":
        second["id"] = row["id"]
    if fault == "other":
        state["batch_id"] = str(uuid4())
    if fault == "mixed":
        second["batch_id"] = str(uuid4())
    if fault == "size":
        second["file_size_bytes"] = 0
    if fault in ("failed", "expired", "timeout"):
        state["status"] = "processing" if fault == "timeout" else fault

    async def get(path):
        return state if "/batches/" in path else rows

    async def pause(delay):
        assert 0 < delay <= 12

    with pytest.raises(TimeoutError if fault == "timeout" else ValueError):
        await issued_exports(run, ["A", "B"], get=get, start=pytest.fail, pause=pause)


def test_test_jobs_cannot_use_hosted_database_or_implicitly_run_live():
    workflows = Path(__file__).parents[3] / ".github/workflows"
    nightly = yaml.safe_load((workflows / "ci-nightly.yml").read_text(encoding="utf8"))
    for name in ("isolated-regression", "nlp-comprehensive"):
        job = nightly["jobs"][name]
        assert job["services"]["postgres"]["env"]["POSTGRES_DB"] == "scaffold_ci"
        assert "secrets." not in str(job) and "continue-on-error" not in str(job)
    for name, job in (("parity", "verify"), ("scaffold", "verify-source"),
                      ("nightly-rag-eval", "golden-eval"), ("live-smoke-fast", None)):
        config = yaml.safe_load((workflows / f"{name}.yml").read_text(encoding="utf8"))
        assert config[True]["workflow_dispatch"]["inputs"]["confirm_production"]["default"] is False
        guard = str(config["jobs"][job or next(iter(config["jobs"]))]["steps"])
        assert "inputs.confirm_production" in guard and 'test "$CONFIRM_PRODUCTION" = true' in guard
