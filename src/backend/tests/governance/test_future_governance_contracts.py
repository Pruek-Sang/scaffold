"""Documented future tests for File 05 governance infrastructure gaps."""

from __future__ import annotations

import pytest


pytestmark = [pytest.mark.future, pytest.mark.governance]


def test_soft_delete_columns_migration_exists() -> None:
    pytest.skip("future #47: soft-delete migration is not implemented yet")


def test_test_teardown_endpoint_has_non_prod_guard() -> None:
    pytest.skip("future #47: test teardown API is not implemented yet")


def test_nightly_rag_audit_job_is_scheduled() -> None:
    pytest.skip("future #47: RAG audit scheduler is not implemented yet")


def test_evidence_retention_prune_job_is_scheduled() -> None:
    pytest.skip("future #47: evidence retention job is not implemented yet")
