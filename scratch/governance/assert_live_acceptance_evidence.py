#!/usr/bin/env python3
"""Post-deploy anti-forgery gate for live acceptance evidence.

Validates that post-test evidence downloaded from the CD pipeline meets
anti-forgery constraints: required files exist, binding fields match env,
timestamps are recent, pipeline-performance proof is PASS, and summary
verdict matches verdict.json.

Usage:
    python3 assert_live_acceptance_evidence.py \\
        --evidence-dir <path> \\
        [--commit-sha <sha>] \\
        [--run-id <id>] \\
        [--gateway-url <url>]

Returns exit code 0 on pass, 1 on failure.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Required evidence files in the downloaded evidence directory.
# These mirror the post-test evidence emitted by _write_evidence_summary().
# The external Level B proof lives in live-e2e-evidence artifact and is not
# expected here, so it is excluded from REQUIRED_FILES.
ORACLE_REQUIRED_FILES: list[str] = [
    "native-autocad-verdict.json",
    "cad-rendered-drafting-verdict.json",
    "boq-truth-oracle.json",
    "sld-topology-oracle.json",
    "sld-render-oracle.json",
    "load-schedule-oracle.json",
    "pipe-route-oracle.json",
    "pipe-render-oracle.json",
    "structural-cross-doc-oracle.json",
    "pdf-sheet-contract-oracle.json",
    "thai-render-proof.json",
    "x2-full-consistency-oracle.json",
    "phase28h-live-variation-oracle.json",
    "phase28i-live-cad-truth-oracle.json",
]

BINARY_REQUIRED_FILES: list[str] = [
    "sld-render-oracle.png",
    "pipe-render-oracle.png",
]

REQUIRED_FILES: list[str] = [
    "verdict.json",
    "run-context.json",
    "coverage-matrix.json",
    "artifact-index.json",
    "lineage.json",
    "db-contract.json",
    "negative-controls.json",
    "pipeline-performance-proof.json",
    "live-acceptance-proof-index.json",
    "LIVE_ACCEPTANCE_SUMMARY.md",
    "REVIEW_PACKET.md",
    "data-pollution-level-a-proof.json",
    "data-pollution-level-c-proof.json",
    # Domain/cross-document oracle evidence files
    *ORACLE_REQUIRED_FILES,
    *BINARY_REQUIRED_FILES,
]

# Maximum age for proof timestamps (6 hours)
MAX_PROOF_AGE_SECONDS: int = 6 * 3600


def fail(message: str) -> None:
    print(f"::error::ANTI-FORGERY FAIL: {message}", file=sys.stderr)
    sys.exit(1)


def parse_timestamp(ts_str: str) -> datetime | None:
    """Try to parse an ISO timestamp string."""
    for fmt in [
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y%m%dT%H%M%SZ",
    ]:
        try:
            return datetime.strptime(ts_str, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(ts_str)
    except (ValueError, TypeError):
        return None


def read_json(path: Path) -> dict:
    if not path.exists():
        fail(f"Required file missing: {path}")
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        fail(f"Failed to parse JSON in {path}: {e}")
    if not isinstance(data, dict):
        fail(f"Expected dict in {path}, got {type(data).__name__}")
    return data


def validate_cad_scenario_coverage(native_cad: dict, rendered_cad: dict) -> None:
    # Full-mode coverage is runner-owned, never selected by submitted evidence.
    required = {"canonical", "A", "B", "C"}
    for evidence in (native_cad, rendered_cad):
        names = evidence.get("required_scenarios")
        if (
            not isinstance(names, list)
            or not all(isinstance(name, str) for name in names)
            or len(names) != len(required)
            or set(names) != required
        ):
            fail("Rendered CAD drafting proof scenario set differs from required coverage")
    lineage = rendered_cad.get("lineage")
    if not isinstance(lineage, dict):
        fail("Rendered CAD drafting lineage is missing")
    for rows in (native_cad.get("packages"), lineage.get("packages")):
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            fail("CAD scenario packages must be objects")
        names = [row.get("scenario") for row in rows]
        if (
            not all(isinstance(name, str) for name in names)
            or len(names) != len(required)
            or set(names) != required
        ):
            fail("Rendered CAD drafting lineage does not cover every native scenario")


def validate_native_package_identity(package: dict, scenario: str) -> None:
    source_zip = package.get("source_zip")
    source_hash = source_zip.get("sha256") if isinstance(source_zip, dict) else None
    if (
        not isinstance(source_hash, str)
        or len(source_hash) != 64
        or any(char not in "0123456789abcdef" for char in source_hash)
    ):
        fail(f"Native CAD proof {scenario} requires a valid ZIP SHA-256")
    for key in ("project_id", "spec_id", "design_run_id", "export_id"):
        if not isinstance(package.get(key), str) or not package[key].strip():
            fail(f"Native CAD proof {scenario} requires {key}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Post-deploy anti-forgery gate for live acceptance evidence"
    )
    parser.add_argument(
        "--evidence-dir",
        required=True,
        help="Path to downloaded post-test evidence directory",
    )
    parser.add_argument(
        "--commit-sha",
        default=None,
        help="Expected commit SHA (from GITHUB_SHA env)",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="Expected GitHub run ID (from GITHUB_RUN_ID env)",
    )
    parser.add_argument(
        "--gateway-url",
        default=None,
        help="Expected gateway URL (from LIVE_API_URL env)",
    )
    args = parser.parse_args()

    evidence_dir = Path(args.evidence_dir)
    if not evidence_dir.is_dir():
        fail(f"Evidence directory does not exist: {evidence_dir}")

    print("=== Anti-Forgery Gate ===")
    print(f"Evidence dir: {evidence_dir}")

    # 1. Required files exist
    print("\n[1] Checking required files...")
    for filename in REQUIRED_FILES:
        filepath = evidence_dir / filename
        if not filepath.exists():
            fail(f"Required file missing: {filename}")
        print(f"  [OK] {filename}")
    for filename in BINARY_REQUIRED_FILES:
        filepath = evidence_dir / filename
        body = filepath.read_bytes()
        if len(body) <= 1000:
            fail(f"Rendered evidence too small: {filename} ({len(body)} bytes)")
        if not body.startswith(b"\x89PNG\r\n\x1a\n"):
            fail(f"Rendered evidence has invalid PNG signature: {filename}")
    print("  All required files present.")

    # 2. commit_sha and github_run_id match env — validate ALL bindings
    print("\n[2] Checking binding fields match environment...")
    verdict = read_json(evidence_dir / "verdict.json")
    run_ctx = read_json(evidence_dir / "run-context.json")
    perf = read_json(evidence_dir / "pipeline-performance-proof.json")
    pi = read_json(evidence_dir / "live-acceptance-proof-index.json")
    oracle_evidence = {
        filename: read_json(evidence_dir / filename)
        for filename in ORACLE_REQUIRED_FILES
    }

    native_cad = oracle_evidence["native-autocad-verdict.json"]
    rendered_cad = oracle_evidence["cad-rendered-drafting-verdict.json"]
    validate_cad_scenario_coverage(native_cad, rendered_cad)
    rendered_lineage = rendered_cad.get("lineage", {})
    if rendered_lineage.get("source_zip_sha256") != native_cad.get(
        "source_zip_sha256"
    ):
        fail("Rendered CAD drafting proof is not bound to the native source ZIP")
    for key in ("project_id", "spec_id", "design_run_id", "export_id"):
        if rendered_lineage.get(key) != native_cad.get(key):
            fail(f"Rendered CAD drafting proof {key} differs from native evidence")
    required_cad_scenarios = set(native_cad.get("required_scenarios", []))
    native_packages = {
        str(row.get("scenario")): row
        for row in native_cad.get("packages", [])
        if row.get("scenario")
    }
    rendered_packages = {
        str(row.get("scenario")): row
        for row in rendered_lineage.get("packages", [])
        if row.get("scenario")
    }
    for scenario in sorted(required_cad_scenarios):
        native_package = native_packages.get(scenario, {})
        rendered_package = rendered_packages[scenario]
        validate_native_package_identity(native_package, scenario)
        if rendered_package.get("source_zip_sha256") != native_package.get(
            "source_zip", {}
        ).get("sha256"):
            fail(f"Rendered CAD drafting proof {scenario} ZIP SHA differs from native")
        for key in ("project_id", "spec_id", "design_run_id", "export_id"):
            if rendered_package.get(key) != native_package.get(key):
                fail(
                    f"Rendered CAD drafting proof {scenario} {key} differs from native"
                )

    # Bind every rendered page to its oracle JSON and exact source PDF hash.
    for oracle_filename in ("sld-render-oracle.json", "pipe-render-oracle.json"):
        oracle = oracle_evidence[oracle_filename]
        rendered = oracle.get("rendered_evidence")
        if not isinstance(rendered, list) or not rendered:
            fail(f"{oracle_filename}: missing rendered_evidence page bindings")
        render_metrics = oracle.get("extracted_values", {}).get("render_metrics", {})
        if len(rendered) != render_metrics.get("page_count"):
            fail(
                f"{oracle_filename}: rendered page count mismatch: "
                f"bindings={len(rendered)} metrics={render_metrics.get('page_count')}"
            )
        artifact_hashes = {
            str(value.get("sha256") or "")
            for value in oracle.get("artifacts", {}).values()
            if isinstance(value, dict)
        }
        seen_filenames: set[str] = set()
        for expected_page_index, item in enumerate(rendered):
            if not isinstance(item, dict):
                fail(f"{oracle_filename}: rendered evidence entry is not an object")
            filename = str(item.get("filename") or "")
            if Path(filename).name != filename or not filename.endswith(".png"):
                fail(f"{oracle_filename}: unsafe rendered evidence filename: {filename!r}")
            if filename in seen_filenames:
                fail(f"{oracle_filename}: duplicate rendered evidence filename: {filename}")
            seen_filenames.add(filename)
            if item.get("page_index") != expected_page_index:
                fail(
                    f"{oracle_filename}: non-contiguous page index for {filename}: "
                    f"got={item.get('page_index')} expected={expected_page_index}"
                )
            source_hash = str(item.get("source_pdf_sha256") or "")
            if not source_hash or source_hash not in artifact_hashes:
                fail(f"{oracle_filename}: {filename} is not bound to the source PDF hash")
            filepath = evidence_dir / filename
            if not filepath.exists():
                fail(f"{oracle_filename}: rendered evidence missing: {filename}")
            body = filepath.read_bytes()
            if len(body) != item.get("png_byte_size"):
                fail(
                    f"{oracle_filename}: PNG byte-size mismatch for {filename}: "
                    f"actual={len(body)} proof={item.get('png_byte_size')}"
                )
            actual_hash = hashlib.sha256(body).hexdigest()
            if actual_hash != item.get("png_sha256"):
                fail(
                    f"{oracle_filename}: PNG SHA-256 mismatch for {filename}: "
                    f"actual={actual_hash} proof={item.get('png_sha256')}"
                )

    # Validate binding on all files that carry commit/run/gateway fields
    binding_sources: list[tuple[str, dict]] = [
        ("verdict.json", verdict),
        ("run-context.json", run_ctx),
        ("pipeline-performance-proof.json", perf),
        ("live-acceptance-proof-index.json", pi),
    ]
    binding_sources.extend(oracle_evidence.items())

    for source_name, source_dict in binding_sources:
        for field_key, env_value, field_label in [
            ("commit_sha", args.commit_sha, "commit_sha"),
            ("github_run_id", args.run_id, "github_run_id"),
        ]:
            if env_value is not None:
                if field_key not in source_dict:
                    fail(f"{source_name}: missing required binding field '{field_key}'")
                proof_value = source_dict.get(field_key, "unknown")
                if proof_value == "unknown":
                    fail(f"{source_name}: {field_label} is 'unknown', expected '{env_value}'")
                if proof_value != env_value:
                    fail(
                        f"{source_name}: {field_label} mismatch: "
                        f"proof='{proof_value}' env='{env_value}'"
                    )
    # Check gateway_url in run-context and pipeline proof (where it exists)
    if args.gateway_url is not None:
        verdict_gateway = verdict.get("gateway_url", "")
        if verdict_gateway != args.gateway_url:
            fail(f"verdict.json gateway_url mismatch: proof='{verdict_gateway}' env='{args.gateway_url}'")
        ctx_gateway = run_ctx.get("gateway_url", "")
        if ctx_gateway != args.gateway_url:
            fail(f"run-context.json gateway_url mismatch: proof='{ctx_gateway}' env='{args.gateway_url}'")
        perf_gateway = perf.get("gateway_url", "")
        if perf_gateway and perf_gateway != args.gateway_url:
            fail(f"pipeline-performance-proof.json gateway_url mismatch: proof='{perf_gateway}' env='{args.gateway_url}'")
        pi_gateway = pi.get("gateway_url", "")
        if pi_gateway != args.gateway_url:
            fail(f"live-acceptance-proof-index.json gateway_url mismatch: proof='{pi_gateway}' env='{args.gateway_url}'")
    print("  All binding fields match.")

    # 3. Proof timestamps are parseable and not older than MAX_PROOF_AGE_SECONDS
    print(f"\n[3] Checking proof timestamps (max age: {MAX_PROOF_AGE_SECONDS}s)...")
    now_utc = datetime.now(timezone.utc)
    timestamp_sources: list[tuple[str, dict, str]] = [
        ("verdict.json", verdict, "timestamp_utc"),
        ("run-context.json", run_ctx, "timestamp_utc"),
        ("pipeline-performance-proof.json", perf, "proof_generated_at"),
        ("live-acceptance-proof-index.json", pi, "generated_at"),
    ]
    timestamp_sources.extend(
        (filename, data, "timestamp_utc")
        for filename, data in oracle_evidence.items()
    )
    for source_name, source_dict, ts_key in timestamp_sources:
        ts_str = source_dict.get(ts_key, "")
        if not ts_str:
            fail(f"{source_name}: missing timestamp key '{ts_key}'")
        ts = parse_timestamp(ts_str)
        if ts is None:
            fail(f"{source_name}: unable to parse timestamp '{ts_str}'")
        age = (now_utc - ts).total_seconds()
        if age < 0:
            fail(f"{source_name}: timestamp is in the future: {ts_str}")
        if age > MAX_PROOF_AGE_SECONDS:
            fail(
                f"{source_name}: timestamp is too old: {age:.0f}s > {MAX_PROOF_AGE_SECONDS}s"
            )
        print(f"  [OK] {source_name}: {ts_str} (age={age:.0f}s)")
    print("  All timestamps valid.")

    # 4. Pipeline performance proof is PASS, missing_document_codes empty, elapsed_ms <= limit_ms
    print("\n[4] Checking pipeline-performance-proof.json...")
    perf_verdict = perf.get("verdict", "UNKNOWN")
    missing_codes = perf.get("missing_document_codes", [])
    elapsed_ms = perf.get("elapsed_ms", 0)
    limit_ms = perf.get("limit_ms", 300000)

    if perf_verdict != "PASS":
        fail(f"Pipeline performance verdict is {perf_verdict}, expected PASS")
    if missing_codes:
        fail(f"Pipeline performance has missing document codes: {missing_codes}")
    if elapsed_ms > limit_ms:
        fail(f"Pipeline performance elapsed {elapsed_ms}ms exceeds limit {limit_ms}ms")
    print(f"  [OK] Verdict: {perf_verdict}, elapsed: {elapsed_ms}ms <= {limit_ms}ms")
    print("  Pipeline performance proof OK.")

    # 5. Summary verdict matches verdict.json verdict
    print("\n[5] Checking LIVE_ACCEPTANCE_SUMMARY.md matches verdict.json...")
    summary_path = evidence_dir / "LIVE_ACCEPTANCE_SUMMARY.md"
    summary_text = summary_path.read_text(encoding="utf-8-sig")
    summary_verdict_line = [
        line for line in summary_text.splitlines() if line.startswith("**Verdict:**")
    ]
    if not summary_verdict_line:
        fail("LIVE_ACCEPTANCE_SUMMARY.md missing **Verdict:** line")
    summary_verdict = summary_verdict_line[0].replace("**Verdict:**", "").strip()
    verdict_verdict = verdict.get("verdict", "UNKNOWN")
    if summary_verdict != verdict_verdict:
        fail(
            f"Summary verdict '{summary_verdict}' does not match "
            f"verdict.json verdict '{verdict_verdict}'"
        )
    print(f"  [OK] Summary verdict: {summary_verdict} matches verdict.json: {verdict_verdict}")

    # 6. If verdict.json has needs_evidence_count > 0, verdict must be NEEDS_EVIDENCE (not PASS)
    print("\n[6] Checking needs_evidence_count honesty...")
    needs_count = verdict.get("needs_evidence_count", 0)
    verdict_value = verdict.get("verdict", "UNKNOWN")
    if needs_count > 0 and verdict_value == "PASS":
        fail(
            f"verdict.json has needs_evidence_count={needs_count} but verdict='PASS'. "
            "When needs_evidence_count > 0, verdict must be NEEDS_EVIDENCE (not PASS)."
        )
    print(f"  [OK] needs_evidence_count={needs_count}, verdict={verdict_value} (consistent)")

    # Blocking post-deploy acceptance requires a clean PASS. Honest
    # NEEDS_EVIDENCE can be preserved in verdict.json/summary, but it must not
    # be accepted by this final gate as release-ready evidence.
    fail_count = int(verdict.get("fail_count", 0))
    if verdict_value != "PASS" or fail_count != 0 or needs_count != 0:
        fail(
            "Blocking live acceptance requires verdict=PASS, fail_count=0, "
            f"needs_evidence_count=0. Got verdict={verdict_value}, "
            f"fail_count={fail_count}, needs_evidence_count={needs_count}."
        )
    print("  [OK] Blocking acceptance verdict is clean PASS.")

    # 7. Oracle files must be independently PASS, not just present.
    print("\n[7] Checking domain/cross-document oracle evidence verdicts...")
    for filename, data in oracle_evidence.items():
        expected_oracle_name = filename.removesuffix(".json")
        oracle_name = data.get("oracle", "")
        if oracle_name != expected_oracle_name:
            fail(
                f"{filename}: oracle name mismatch: "
                f"proof='{oracle_name}' expected='{expected_oracle_name}'"
            )
        oracle_verdict = data.get("verdict", "UNKNOWN")
        if oracle_verdict != "PASS":
            fail(f"{filename}: oracle verdict is {oracle_verdict}, expected PASS")
        assertions = data.get("assertions", [])
        if not isinstance(assertions, list) or not assertions:
            fail(f"{filename}: missing non-empty assertions list")
        failed_assertions = [
            item.get("name", "<unnamed>")
            for item in assertions
            if item.get("passed") is not True
        ]
        if failed_assertions:
            fail(f"{filename}: failed oracle assertions: {failed_assertions}")
        failure_reasons = data.get("failure_reasons", [])
        if failure_reasons:
            fail(f"{filename}: PASS oracle still carries failure_reasons={failure_reasons}")
        artifacts = data.get("artifacts", {})
        if not isinstance(artifacts, dict) or not artifacts:
            fail(f"{filename}: missing artifact hash/size bindings")
        print(f"  [OK] {filename}: PASS with {len(assertions)} assertion(s)")
    print("  All oracle evidence files are PASS and bound to artifacts.")

    # 8. Validate live-acceptance-proof-index.json file list against disk
    print("\n[8] Checking proof index file references exist on disk...")
    pi_files = pi.get("files", [])
    if not pi_files:
        fail("live-acceptance-proof-index.json has empty or missing 'files' entry")
    missing_refs = []
    for ref_file in pi_files:
        # The external Level B reference is a special note, not a local file
        if "data-pollution-level-b" in ref_file:
            continue
        ref_path = evidence_dir / ref_file
        if not ref_path.exists():
            missing_refs.append(ref_file)
    if missing_refs:
        fail(
            f"Proof index references files that do not exist on disk: {missing_refs}"
        )
    print(f"  [OK] All {len(pi_files)} proof index file references exist on disk "
          f"({len(missing_refs)} missing)")

    print("\n[OK] All anti-forgery checks passed.")


if __name__ == "__main__":
    main()
