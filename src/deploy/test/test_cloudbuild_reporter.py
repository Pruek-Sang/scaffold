"""Unit tests for src/deploy/cloudbuild/summarize_junit.py anti-cheat gates."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from unittest import mock

import pytest

CLOUDBUILD_SCRIPT = Path(__file__).resolve().parents[1] / "cloudbuild" / "summarize_junit.py"
_SPEC = importlib.util.spec_from_file_location("summarize_junit", CLOUDBUILD_SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
reporter = importlib.util.module_from_spec(_SPEC)
sys.modules["summarize_junit"] = reporter
_SPEC.loader.exec_module(reporter)


def _write_junit(
    path: Path,
    *,
    tests: int,
    failures: int = 0,
    errors: int = 0,
    skipped: int = 0,
    time_sec: float = 1.25,
    cases_xml: str = "",
) -> Path:
    xml = (
        f'<?xml version="1.0" encoding="utf-8"?>'
        f'<testsuite name="{path.stem}" tests="{tests}" failures="{failures}" '
        f'errors="{errors}" skipped="{skipped}" time="{time_sec}">'
        f"{cases_xml}"
        f"</testsuite>"
    )
    path.write_text(xml, encoding="utf-8")
    return path


def test_pass_when_all_tests_pass_and_zero_skipped(tmp_path: Path) -> None:
    xml_path = _write_junit(
        tmp_path / "backend-fast.xml",
        tests=35,
        cases_xml='<testcase classname="test_a" name="test_ok" time="0.1"/>',
    )
    out_md = tmp_path / "summary.md"
    rc = reporter.main(
        [
            f"--junit-glob={xml_path}",
            "--context=cloud-build/ci-fast",
            "--min-tests=30",
            "--max-skipped=0",
            "--commit-sha=abcdef1234567890",
            "--build-url=https://console.cloud.google.com/cloud-build/builds/123",
            f"--output-markdown={out_md}",
        ]
    )
    assert rc == 0
    md = out_md.read_text(encoding="utf-8")
    assert "✅ PASS" in md
    assert "**35/35 passed**" in md
    assert "`0` skipped" in md
    assert "<!-- scaffold-cloudbuild-report:cloud-build/ci-fast -->" in md


def test_anti_cheat_rejects_skipped_tests(tmp_path: Path) -> None:
    xml_path = _write_junit(
        tmp_path / "cheated.xml",
        tests=40,
        skipped=2,
        cases_xml='<testcase classname="test_x" name="test_skip_me"><skipped message="too slow"/></testcase>',
    )
    out_md = tmp_path / "summary.md"
    rc = reporter.main(
        [
            f"--junit-glob={xml_path}",
            "--min-tests=10",
            "--max-skipped=0",
            f"--output-markdown={out_md}",
        ]
    )
    assert rc == 1
    md = out_md.read_text(encoding="utf-8")
    assert "❌ FAIL" in md
    assert "2 test(s) skipped (max allowed: 0)" in md
    assert "[SKIP] test_x::test_skip_me" in md


def test_anti_cheat_rejects_below_min_tests(tmp_path: Path) -> None:
    xml_path = _write_junit(tmp_path / "tiny.xml", tests=5)
    rc = reporter.main([f"--junit-glob={xml_path}", "--min-tests=30", "--max-skipped=0"])
    assert rc == 1


def test_anti_cheat_rejects_missing_reports(tmp_path: Path) -> None:
    rc = reporter.main([f"--junit-glob={tmp_path / 'does-not-exist-*.xml'}", "--min-tests=1"])
    assert rc == 1


def test_detects_failures_and_errors_in_report(tmp_path: Path) -> None:
    xml_path = _write_junit(
        tmp_path / "broken.xml",
        tests=12,
        failures=1,
        errors=1,
        cases_xml=(
            '<testcase classname="test_cad" name="test_scale">'
            '<failure message="AssertionError: scale 1:75 != 1:50">trace</failure></testcase>'
            '<testcase classname="test_db" name="test_conn">'
            '<error message="OperationalError: db down">trace</error></testcase>'
        ),
    )
    out_md = tmp_path / "summary.md"
    rc = reporter.main([f"--junit-glob={xml_path}", "--min-tests=1", f"--output-markdown={out_md}"])
    assert rc == 1
    md = out_md.read_text(encoding="utf-8")
    assert "**10/12 passed**" in md
    assert "[FAIL] test_cad::test_scale" in md
    assert "[ERROR] test_db::test_conn" in md


def test_parses_cad_shards_json_receipt(tmp_path: Path) -> None:
    receipt = tmp_path / "integration-1.json"
    receipt.write_text(
        json.dumps(
            {
                "suite": "integration",
                "group": 1,
                "executed_count": 21,
                "duration_seconds": 45.6,
                "outcomes": {"passed": 21, "failed": 0, "error": 0, "skipped": 0},
            }
        ),
        encoding="utf-8",
    )
    summaries = reporter.collect_summaries([], [str(receipt)])
    assert len(summaries) == 1
    assert summaries[0].name == "integration-g1"
    assert summaries[0].passed == 21
    passed, reasons, totals = reporter.evaluate_verdict(summaries, max_skipped=0, min_tests=20)
    assert passed is True
    assert reasons == []
    assert totals["passed"] == 21


def test_github_commit_status_and_pr_comment_upsert(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    xml_path = _write_junit(tmp_path / "ok.xml", tests=32)
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_dummy_test_token")
    calls: list[tuple[str, str, dict | None]] = []

    def fake_request(method: str, url: str, token: str, payload: dict | None = None):
        assert token == "ghp_dummy_test_token"
        calls.append((method, url, payload))
        if method == "GET":
            return [{"id": 999, "body": "<!-- scaffold-cloudbuild-report:cloud-build/ci-fast -->\nold"}]
        return {"id": 999}

    with mock.patch.object(reporter, "_github_request", side_effect=fake_request):
        rc = reporter.main(
            [
                f"--junit-glob={xml_path}",
                "--context=cloud-build/ci-fast",
                "--min-tests=30",
                "--github-repo=Pruek-Sang/scaffold",
                "--commit-sha=111d6cb5ec8dd9c1e0f6e61bd6639552b736fd53",
                "--pr-number=115",
                "--build-url=https://console.cloud.google.com/cloud-build/builds/abc",
            ]
        )

    assert rc == 0
    assert calls[0][0] == "POST"
    assert calls[0][1].endswith("/repos/Pruek-Sang/scaffold/statuses/111d6cb5ec8dd9c1e0f6e61bd6639552b736fd53")
    assert calls[0][2]["state"] == "success"
    assert "32/32 passed" in calls[0][2]["description"]
    assert calls[1][0] == "GET"
    assert calls[2][0] == "PATCH"
    assert calls[2][1].endswith("/issues/comments/999")
