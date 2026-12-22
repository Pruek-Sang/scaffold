"""Fail-closed production comparison contracts. No network requests."""
from pathlib import Path

import pytest
import yaml

import parity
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
