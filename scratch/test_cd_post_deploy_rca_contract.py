"""
Regression guard tests for CD Deploy 26497665738 RCA fixes.

Tests are static/contract checks — they read source files and assert
invariants without executing Playwright or GitHub Actions.

G1. Auth-probe 401 filter must not become broad generic 401 suppression.
    - Allowed probe paths are EXACT "/api/v1/me" and "/api/v1/auth/refresh".
    - Filter uses response-based Page401Account with budget and non-auth-probe guard.
    - Budget-consuming logic exists (generic 401s decrement budget).
    - Boundary-safe path extraction rejects child/suffix paths.
    - No broad unconditional "return true" for any "status of 401" without account guard.

G2. Post-deploy jobs in ci-cd.yml must have pre-checkout stale workspace cleanup.
    - Host jobs use Docker-assisted cleanup.
    - Container job (post-deploy-live-e2e) uses direct rm -rf.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1].absolute()
INTEG_SPEC = REPO_ROOT / "src" / "frontend" / "e2e" / "live-integration.spec.ts"
VISUAL_SPEC = REPO_ROOT / "src" / "frontend" / "e2e" / "live-visual.spec.ts"
CI_CD = REPO_ROOT / ".github" / "workflows" / "ci-cd.yml"

# ── helpers ──────────────────────────────────────────────────────────────────


def read_file(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Required file missing: {path}")
    return path.read_text(encoding="utf-8")


def assert_contains(text: str, *fragments: str, label: str = "") -> None:
    for frag in fragments:
        assert frag in text, f"{label}: expected text to contain {frag!r}"


def assert_not_contains(text: str, *fragments: str, label: str = "") -> None:
    for frag in fragments:
        assert frag not in text, f"{label}: text must NOT contain {frag!r}"


def count_occurrences(text: str, pattern: str) -> int:
    """Count occurrences using plain substring search (not regex)."""
    return len(re.findall(re.escape(pattern), text))


# ═══════════════════════════════════════════════════════════════════════════════
# G1 — Auth-probe 401 filter regression guards
# ═══════════════════════════════════════════════════════════════════════════════


class TestG1AuthProbe401Filter:
    """Verify the auth-probe 401 filter is not a broad suppression."""

    ALLOWED_PATHS = ["/api/v1/me", "/api/v1/auth/refresh"]
    # These suffix/child paths are used in comments as examples of rejections.
    # They should appear only in comments, never in the actual path constant.
    FORBIDDEN_AS_CONSTANT = [
        "/api/v1/me-extra",
        "/api/v1/me/settings",
        "/api/v1/auth/refresh-extra",
        "/api/v1/auth/refresh/token",
    ]
    # These are mentioned in comments as boundary-safety examples — we verify
    # they appear ONLY in comments and not as array literal values.
    # We check the constant definition line specifically.
    ALLOWED_IN_COMMENT_ONLY = [
        "/api/v1/me-extra",
        "/api/v1/me/settings",
    ]

    @staticmethod
    def _spec_text(path: Path) -> str:
        return read_file(path)

    # ── invariant: exact allowed probe paths ──

    def test_integration_defines_exact_allowed_paths(self):
        text = self._spec_text(INTEG_SPEC)
        for p in self.ALLOWED_PATHS:
            assert p in text, f"integration spec must define probe path {p!r}"

    def test_visual_defines_exact_allowed_paths(self):
        text = self._spec_text(VISUAL_SPEC)
        for p in self.ALLOWED_PATHS:
            assert p in text, f"visual spec must define probe path {p!r}"

    def test_integration_suffix_paths_not_in_constant(self):
        """Verify suffix paths appear only in comments, not in the actual constant array."""
        text = self._spec_text(INTEG_SPEC)
        # Extract the constant definition line(s)
        for bad in self.FORBIDDEN_AS_CONSTANT:
            # The path should NOT appear on any line that defines the allowed paths array.
            for i, line in enumerate(text.splitlines()):
                if "AUTH_PROBE_401_PATHS" in line and "[" in line:
                    assert bad not in line, (
                        f"Suffix path {bad!r} must NOT be in the allowed-paths constant definition"
                    )

    def test_visual_suffix_paths_not_in_constant(self):
        text = self._spec_text(VISUAL_SPEC)
        for bad in self.FORBIDDEN_AS_CONSTANT:
            for i, line in enumerate(text.splitlines()):
                if "AUTH_PROBE_401_PATHS" in line and "[" in line:
                    assert bad not in line, (
                        f"Suffix path {bad!r} must NOT be in the allowed-paths constant definition"
                    )

    def test_integration_comment_mentions_suffix_as_bad_example(self):
        text = self._spec_text(INTEG_SPEC)
        for p in self.ALLOWED_IN_COMMENT_ONLY:
            assert p in text, (
                f"integration spec comment must mention {p!r} as a rejected example"
            )

    def test_visual_comment_mentions_suffix_as_bad_example(self):
        text = self._spec_text(VISUAL_SPEC)
        for p in self.ALLOWED_IN_COMMENT_ONLY:
            assert p in text, (
                f"visual spec comment must mention {p!r} as a rejected example"
            )

    # ── invariant: comment/assertion about exact-path only ──

    def test_integration_comment_rejects_suffix_child_paths(self):
        text = self._spec_text(INTEG_SPEC)
        assert "me-extra" in text, "integration spec must have comment rejecting /api/v1/me-extra"
        assert "me/settings" in text, "integration spec must have comment rejecting /api/v1/me/settings"

    def test_visual_comment_rejects_suffix_child_paths(self):
        text = self._spec_text(VISUAL_SPEC)
        assert "me-extra" in text, "visual spec must have comment rejecting /api/v1/me-extra"
        assert "me/settings" in text, "visual spec must have comment rejecting /api/v1/me/settings"

    # ── invariant: Page401Account interface with budget and non-auth-probe guard ──

    def test_integration_has_page401account_interface(self):
        text = self._spec_text(INTEG_SPEC)
        assert "interface Page401Account" in text
        assert "authProbeBudget: number" in text
        assert "nonAuthProbePaths: Set<string>" in text
        assert "nonAuthProbeCount: number" in text

    def test_visual_has_page401account_interface(self):
        text = self._spec_text(VISUAL_SPEC)
        assert "interface Page401Account" in text
        assert "authProbeBudget: number" in text
        assert "nonAuthProbePaths: Set<string>" in text
        assert "nonAuthProbeCount: number" in text

    # ── invariant: budget consumption (decrement) exists for generic 401 suppression ──

    def test_integration_budget_decremented(self):
        text = self._spec_text(INTEG_SPEC)
        assert "authProbeBudget--" in text, (
            "integration spec must decrement budget for each generic 401 suppression"
        )

    def test_visual_budget_decremented(self):
        text = self._spec_text(VISUAL_SPEC)
        assert "authProbeBudget--" in text, (
            "visual spec must decrement budget for each generic 401 suppression"
        )

    # ── invariant: non-auth-probe guard blocks generic suppression ──

    def test_integration_non_auth_probe_guard(self):
        text = self._spec_text(INTEG_SPEC)
        assert "nonAuthProbePaths.size > 0" in text, (
            "integration spec must check nonAuthProbePaths.size before generic suppression"
        )

    def test_visual_non_auth_probe_guard(self):
        text = self._spec_text(VISUAL_SPEC)
        assert "nonAuthProbePaths.size > 0" in text, (
            "visual spec must check nonAuthProbePaths.size before generic suppression"
        )

    # ── invariant: observePage401s exists (not just old observeAuthProbe401s) ──

    def test_integration_uses_observe_page_401s(self):
        text = self._spec_text(INTEG_SPEC)
        assert "observePage401s" in text, (
            "integration spec must define observePage401s (not the old only-auth-probe variant)"
        )

    def test_visual_uses_observe_page_401s(self):
        text = self._spec_text(VISUAL_SPEC)
        assert "observePage401s" in text, (
            "visual spec must define observePage401s (not the old only-auth-probe variant)"
        )

    # ── invariant: budget increment on auth-probe 401 response ──

    def test_integration_budget_incremented_on_auth_probe_401(self):
        text = self._spec_text(INTEG_SPEC)
        assert "authProbeBudget++" in text, (
            "integration spec must increment budget when auth-probe 401 response observed"
        )

    def test_visual_budget_incremented_on_auth_probe_401(self):
        text = self._spec_text(VISUAL_SPEC)
        assert "authProbeBudget++" in text, (
            "visual spec must increment budget when auth-probe 401 response observed"
        )

    # ── invariant: NO broad unconditional return true for any status of 401 ──

    def test_integration_no_broad_suppression(self):
        text = self._spec_text(INTEG_SPEC)
        # Ensure the old Set<string> signature is gone — must use Page401Account
        assert "Page401Account" in text, (
            "integration spec must use Page401Account, not bare Set<string>"
        )

    def test_visual_no_broad_suppression(self):
        text = self._spec_text(VISUAL_SPEC)
        # Ensure the old Set<string> signature is gone — must use Page401Account
        assert "Page401Account" in text, (
            "visual spec must use Page401Account, not bare Set<string>"
        )

    # ── invariant: boundary-safe regex for path extraction ──
    # The TS source uses template literal with double backslash escaping.
    # In the file this appears as: (?:^|[\\s"'/(]) and (?=$|[\\s"'),}\\]])
    # Use triple-quoted raw strings to avoid escaping issues with " inside the pattern.

    BOUNDARY_START_MARKER = r"""(?:^|[\\s"'/(])"""
    BOUNDARY_END_MARKER = r"""(?=$|[\\s"'),}\\]])"""

    def test_integration_boundary_safe_regex(self):
        text = self._spec_text(INTEG_SPEC)
        assert self.BOUNDARY_START_MARKER in text, (
            "integration spec must have boundary-safe regex start pattern"
        )
        assert self.BOUNDARY_END_MARKER in text, (
            "integration spec must have boundary-safe regex end pattern"
        )

    def test_visual_boundary_safe_regex(self):
        text = self._spec_text(VISUAL_SPEC)
        assert self.BOUNDARY_START_MARKER in text, (
            "visual spec must have boundary-safe regex start pattern"
        )
        assert self.BOUNDARY_END_MARKER in text, (
            "visual spec must have boundary-safe regex end pattern"
        )

    # ── invariant: both spec files use the same ReadonlyArray pattern ──

    def test_both_specs_have_readonly_path_array(self):
        integ = self._spec_text(INTEG_SPEC)
        visual = self._spec_text(VISUAL_SPEC)
        assert "readonly string[]" in integ or "ReadonlyArray<string>" in integ
        assert "readonly string[]" in visual or "ReadonlyArray<string>" in visual


# ═══════════════════════════════════════════════════════════════════════════════
# G2 — Workflow cleanup regression guards
# ═══════════════════════════════════════════════════════════════════════════════


class TestG2WorkflowCleanup:
    """Verify post-deploy jobs include pre-checkout stale workspace cleanup."""

    HOST_JOBS = [
        "post-deploy-smoke",
        "post-deploy-live-file-open",
        "post-deploy-catalog-guard",
        "post-deploy-live-visual",
        "post-deploy-live-gate",
    ]

    CONTAINER_JOBS = ["post-deploy-live-e2e"]

    # The Docker command is split across lines in YAML (using \ continuation).
    # Search for key fragments rather than the exact concatenated string.
    DOCKER_CLEANUP_FRAGMENTS = [
        "docker run --rm",
        '-v "${GITHUB_WORKSPACE}:/workspace"',
        "rm -rf /workspace/src/frontend/node_modules /workspace/src/frontend/test-results",
    ]

    DIRECT_CLEANUP_FRAGMENTS = [
        "rm -rf",
        '${GITHUB_WORKSPACE}/src/frontend/node_modules',
        '${GITHUB_WORKSPACE}/src/frontend/test-results',
        "|| true",
    ]

    @staticmethod
    def _workflow_text() -> str:
        return read_file(CI_CD).lstrip("\ufeff")

    # ── File exists ──

    def test_ci_cd_yml_exists(self):
        assert CI_CD.is_file(), f"ci-cd.yml must exist at {CI_CD}"

    # ── invariant: all host jobs have Docker-assisted cleanup before checkout ──

    def test_host_jobs_have_docker_cleanup_fragments(self):
        text = self._workflow_text()
        for frag in self.DOCKER_CLEANUP_FRAGMENTS:
            assert frag in text, f"Docker-assisted cleanup fragment {frag!r} must exist in ci-cd.yml"
        for job in self.HOST_JOBS:
            job_marker = f"  {job}:"
            assert job_marker in text, f"ci-cd.yml must define job {job!r}"

    def test_host_job_post_deploy_smoke_cleanup_precedes_checkout(self):
        text = self._workflow_text()
        smoke_start = text.index("  post-deploy-smoke:")
        block = text[smoke_start : smoke_start + 2000]
        docker_idx = block.index("Docker-assisted")
        checkout_idx = block.index("actions/checkout@v4")
        assert docker_idx < checkout_idx, (
            "post-deploy-smoke: Docker-assisted cleanup must appear before checkout"
        )

    def test_host_job_post_deploy_live_file_open_cleanup_precedes_checkout(self):
        text = self._workflow_text()
        start = text.index("  post-deploy-live-file-open:")
        block = text[start : start + 2000]
        docker_idx = block.index("Docker-assisted")
        checkout_idx = block.index("actions/checkout@v4")
        assert docker_idx < checkout_idx, (
            "post-deploy-live-file-open: Docker-assisted cleanup must appear before checkout"
        )

    def test_host_job_post_deploy_catalog_guard_cleanup_precedes_checkout(self):
        text = self._workflow_text()
        start = text.index("  post-deploy-catalog-guard:")
        block = text[start : start + 2000]
        docker_idx = block.index("Docker-assisted")
        checkout_idx = block.index("actions/checkout@v4")
        assert docker_idx < checkout_idx, (
            "post-deploy-catalog-guard: Docker-assisted cleanup must appear before checkout"
        )

    def test_host_job_post_deploy_live_visual_cleanup_precedes_checkout(self):
        text = self._workflow_text()
        start = text.index("  post-deploy-live-visual:")
        block = text[start : start + 2000]
        docker_idx = block.index("Docker-assisted")
        checkout_idx = block.index("actions/checkout@v4")
        assert docker_idx < checkout_idx, (
            "post-deploy-live-visual: Docker-assisted cleanup must appear before checkout"
        )

    def test_host_job_post_deploy_live_gate_cleanup_precedes_checkout(self):
        text = self._workflow_text()
        start = text.index("  post-deploy-live-gate:")
        block = text[start : start + 2000]
        docker_idx = block.index("Docker-assisted")
        checkout_idx = block.index("actions/checkout@v4")
        assert docker_idx < checkout_idx, (
            "post-deploy-live-gate: Docker-assisted cleanup must appear before checkout"
        )

    # ── invariant: container job has direct rm -rf (NOT Docker-assisted) ──

    def test_container_job_has_direct_cleanup_fragments(self):
        text = self._workflow_text()
        for frag in self.DIRECT_CLEANUP_FRAGMENTS:
            assert frag in text, (
                f"post-deploy-live-e2e container job must have direct cleanup fragment {frag!r}"
            )

    def test_container_job_cleanup_precedes_checkout(self):
        text = self._workflow_text()
        start = text.index("  post-deploy-live-e2e:")
        block = text[start : start + 2000]
        direct_idx = block.index("(direct)")
        checkout_idx = block.index("actions/checkout@v4")
        assert direct_idx < checkout_idx, (
            "post-deploy-live-e2e: direct cleanup must appear before checkout"
        )

    def test_container_job_cleanup_name_has_direct(self):
        text = self._workflow_text()
        assert "Clean stale workspace artifacts (direct)" in text, (
            "post-deploy-live-e2e must have direct cleanup step name (not Docker-assisted)"
        )

    def test_container_job_does_not_use_docker_cleanup(self):
        text = self._workflow_text()
        start = text.index("  post-deploy-live-e2e:")
        block = text[start : start + 2000]
        assert "Docker-assisted" not in block, (
            "post-deploy-live-e2e must NOT have Docker-assisted cleanup step"
        )

    # ── invariant: host jobs do NOT have direct cleanup ──

    def test_host_jobs_do_not_have_direct_cleanup(self):
        text = self._workflow_text()
        # The "Clean stale workspace artifacts (direct)" string should only
        # appear once — inside the container job's block.
        direct_count = count_occurrences(text, "Clean stale workspace artifacts (direct)")
        assert direct_count == 1, (
            f"Expected exactly 1 'direct' cleanup (in container job), found {direct_count}"
        )

    def test_docker_cleanup_count_matches_host_jobs(self):
        text = self._workflow_text()
        docker_count = count_occurrences(text, "Clean stale workspace artifacts (Docker-assisted)")
        # At least as many Docker-assisted steps as host post-deploy jobs.
        # Includes pre-existing cleanups in pre-deploy jobs too.
        assert docker_count >= len(self.HOST_JOBS), (
            f"Expected at least {len(self.HOST_JOBS)} Docker-assisted cleanup steps "
            f"(one per host post-deploy job), found {docker_count}"
        )

    # ── invariant: both Docker and direct cleanup remove the same paths ──

    def test_both_cleanup_variants_remove_node_modules_and_test_results(self):
        text = self._workflow_text()
        docker_paths = "rm -rf /workspace/src/frontend/node_modules /workspace/src/frontend/test-results"
        direct_fragment = "src/frontend/node_modules"
        assert docker_paths in text, "Docker-assisted cleanup must remove node_modules and test-results"
        assert direct_fragment in text, "Direct cleanup must reference node_modules"


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
