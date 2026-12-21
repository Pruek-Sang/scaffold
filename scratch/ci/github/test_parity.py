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
