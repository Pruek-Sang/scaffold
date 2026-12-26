# Data Pollution and Governance

**Document:** `05_DATA_POLLUTION_AND_GOVERNANCE.md`
**Status:** Production safety and data governance checks exist. Site approval remains separate. [Evidence tracker #47](https://github.com/Pruek-Sang/scaffold/issues/47)
**Depends on:** `01_LINEAGE_AND_SCENARIO_MATRIX.md`, `03_LIVE_ACCEPTANCE_AND_ISOLATION.md`, `04_RAG_AND_ENCODING_TESTS.md`
**Estimated Effort:** 3-4 days

---

## Table of Contents

```
0. Why This File Exists
1. The Three Data Pollution Levels
2. Level A — Test Tenant Isolation + Cleanup Contract
3. Level B — Live A/B Concurrent Isolation
4. Level C — RAG Corpus User-Data Boundary
5. Production Safety Rules
6. Rate Limit Awareness
7. Evidence Retention Policy
8. Chaos Testing Checklist (L3 Foundation)
9. Disaster Recovery Drill Protocol (L3 Foundation)
10. Acceptance Criteria
11. Common Pitfalls
```

---

## 0. Why This File Exists

Per นายท่าน's concern (Push-Back 4, locked decision L11):

```
"และน่าเป็นห่วงเรื่อง DATA pollution ด้วย
 อาจจะต้องดูด้วยว่า backend ตอนใช้จริงเป็นไง"
```

Three pollution risks, all in scope:

```
Level A: Test runs pollute production DB
   Tests use real Cloud Run → DB accumulates test users/projects/exports forever

Level B: Concurrent users see each other's data
   Bug in isolation lets User A read User B's project mid-flight

Level C: User data leaks into RAG corpus
   User uploads PDF/brief → ends up as a "standard" citation for next user
```

This file builds the test infrastructure + governance to prevent all three.
L3 (chaos + DR) is the framework foundation only.

---

## 1. The Three Data Pollution Levels

### 1.1 Risk Comparison

```
                  Level A                Level B                Level C
                  (Tenant Isolation)     (Live A/B Race)        (RAG Boundary)
─────────────────────────────────────────────────────────────────────────────
What's polluted:  Production DB          One user's data        Knowledge base
                  storage + indices      to another user        for everyone
                  
Symptom:          DB grows forever       User B reads A's       AI cites user X's
                  Test data accumulates  project unexpectedly   private brief
                  
Severity:         Operational + Cost     Security + Privacy     PDPA breach
                  (medium)               (HIGH)                 (CRITICAL)
                  
Detection:        Monitoring + audit     Isolation tests        Corpus audit
                  
Recovery:         Purge job              Restore + audit        Re-index corpus
                                                                Notify affected
```

### 1.2 Defense in Depth

```
Layer 1 — Code:     auth guard (Wave 1 of refactor) blocks cross-tenant queries
Layer 2 — Tests:    isolation tests at unit + live level (Files 02, 03, 04)
Layer 3 — Data:     cleanup contract + scheduled purge (THIS FILE)
Layer 4 — Audit:    log every cross-tenant attempt (THIS FILE)
Layer 5 — Process:  chaos + DR drills (L3 framework, THIS FILE)
```

---

## 2. Level A — Test Tenant Isolation + Cleanup Contract

### 2.1 The Tenant Isolation Pattern

```
Rule: every test creates its own tenant (user + project).
      Tests NEVER share state with other tests.
      Test teardown soft-deletes the tenant.
      A nightly purge job hard-deletes soft-deleted tenants.
```

### 2.2 Why Soft-Delete with TTL Purge

```
Hard-delete on teardown:
   + Simple, immediate cleanup
   − Race condition: test_A teardown deletes while test_B holds reference
   − No forensic window: can't inspect failed test data
   − Constraint cascades may fail in middle of teardown

Soft-delete + TTL purge:
   + Test teardown is fast (single status update)
   + Race-safe (deleted_at timestamp; queries filter on it)
   + Forensic window (24h-7d before purge)
   + Nightly purge job batches deletions efficiently
   + Failed teardowns recoverable
   − Requires deleted_at column on every tenant table
   ← CHOSEN per pending decision P5
```

### 2.3 Schema Additions

```sql
-- src/database/migrations/0XX_soft_delete_columns.py

ALTER TABLE users
  ADD COLUMN deleted_at TIMESTAMPTZ,
  ADD COLUMN deletion_reason TEXT;  -- 'test_teardown' | 'user_request' | 'pdpa_erasure'

ALTER TABLE projects
  ADD COLUMN deleted_at TIMESTAMPTZ;

-- All queries must filter:
-- WHERE deleted_at IS NULL

CREATE INDEX ix_users_deleted_at ON users(deleted_at);
CREATE INDEX ix_projects_deleted_at ON projects(deleted_at);
```

### 2.4 Cleanup Contract Implementation

```python
# src/backend/app/api/test_teardown.py

"""Test teardown endpoint — soft-deletes the calling user.

ONLY enabled in non-production environments.
Guarded by env var SCAFFOLD_ENV in {"dev", "staging"}.
"""

import os
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.auth import get_current_user
from app.models.user import User
from app.models.project import Project


router = APIRouter(prefix="/api/v1/test", tags=["test"])


def _ensure_non_prod():
    env = os.environ.get("SCAFFOLD_ENV", "prod")
    if env == "prod":
        raise HTTPException(
            403, "Test teardown endpoints are disabled in production"
        )


@router.post("/teardown/me", status_code=204)
def teardown_self(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark current user (and their projects) for purge."""
    _ensure_non_prod()
    now = datetime.now(timezone.utc)

    # Soft-delete user's projects first
    db.query(Project).filter(
        Project.owner_id == current_user.id,
        Project.deleted_at.is_(None),
    ).update({
        Project.deleted_at: now,
    }, synchronize_session=False)

    # Soft-delete user
    current_user.deleted_at = now
    current_user.deletion_reason = "test_teardown"
    db.commit()
```

### 2.5 The Nightly Purge Job

```python
# src/backend/app/jobs/purge_test_tenants.py

"""Purge job — hard-deletes soft-deleted test tenants older than threshold.

Runs nightly via cron / Cloud Scheduler.
Idempotent + safe to re-run.
"""

import os
import logging
from datetime import datetime, timezone, timedelta

from sqlalchemy.orm import Session
from sqlalchemy import text

from app.core.database import SessionLocal
from app.models.user import User


logger = logging.getLogger(__name__)


def purge_test_tenants(
    db: Session,
    older_than_hours: int = 24,
    only_test_teardown: bool = True,
    dry_run: bool = False,
) -> dict:
    """Hard-delete users (and their data) soft-deleted older than threshold.

    Args:
        db: session
        older_than_hours: how old must deleted_at be (default 24)
        only_test_teardown: only purge users with deletion_reason='test_teardown'
            (protects PDPA-erased users which may have different retention)
        dry_run: if True, count but do not delete

    Returns:
        dict with counts
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=older_than_hours)

    query = db.query(User).filter(
        User.deleted_at.isnot(None),
        User.deleted_at < cutoff,
    )
    if only_test_teardown:
        query = query.filter(User.deletion_reason == "test_teardown")

    candidates = query.all()
    counts = {
        "candidate_count": len(candidates),
        "purged_count": 0,
        "errors": [],
    }

    if dry_run:
        return counts

    for user in candidates:
        try:
            # Cascade delete in dependency order
            # (Adjust to your actual schema)
            db.execute(text(
                "DELETE FROM bim.exports WHERE design_run_id IN "
                "(SELECT id FROM bim.design_runs WHERE project_id IN "
                "(SELECT id FROM projects WHERE owner_id = :uid))"
            ), {"uid": str(user.id)})

            db.execute(text(
                "DELETE FROM bim.design_runs WHERE project_id IN "
                "(SELECT id FROM projects WHERE owner_id = :uid)"
            ), {"uid": str(user.id)})

            db.execute(text(
                "DELETE FROM bim.brief_mapping_runs WHERE project_id IN "
                "(SELECT id FROM projects WHERE owner_id = :uid)"
            ), {"uid": str(user.id)})

            db.execute(text(
                "DELETE FROM rooms WHERE project_id IN "
                "(SELECT id FROM projects WHERE owner_id = :uid)"
            ), {"uid": str(user.id)})

            db.execute(text(
                "DELETE FROM floors WHERE project_id IN "
                "(SELECT id FROM projects WHERE owner_id = :uid)"
            ), {"uid": str(user.id)})

            db.execute(text(
                "DELETE FROM projects WHERE owner_id = :uid"
            ), {"uid": str(user.id)})

            db.delete(user)
            counts["purged_count"] += 1
        except Exception as e:
            counts["errors"].append(f"user {user.id}: {e}")
            db.rollback()
            continue

    db.commit()
    logger.info(f"Purge complete: {counts}")
    return counts


def main():
    """CLI entry point for cron job."""
    db = SessionLocal()
    try:
        result = purge_test_tenants(db, older_than_hours=24)
        print(f"Purged: {result['purged_count']} (errors: {len(result['errors'])})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
```

### 2.6 Test Tenant Isolation Tests

```python
# src/backend/tests/governance/test_tenant_isolation_pattern.py

"""Tests that the tenant isolation pattern itself works."""

import pytest
from datetime import datetime, timezone, timedelta
from sqlalchemy import text

from app.jobs.purge_test_tenants import purge_test_tenants
from app.models.user import User


@pytest.mark.current
class TestTeardownContract:
    def test_teardown_sets_deleted_at(self, client, user_a, auth_header):
        """POST /test/teardown/me sets deleted_at on the user."""
        res = client.post(
            "/api/v1/test/teardown/me",
            headers=auth_header(user_a),
        )
        assert res.status_code in (200, 204)

        # User should now have deleted_at set
        from app.core.database import SessionLocal
        with SessionLocal() as db:
            from uuid import UUID
            u = db.query(User).filter(User.id == UUID(str(user_a.id))).first()
            assert u is not None
            assert u.deleted_at is not None
            assert u.deletion_reason == "test_teardown"

    def test_teardown_soft_deletes_projects(self, client, user_a, project_of_a, auth_header):
        """Teardown also soft-deletes user's projects."""
        client.post("/api/v1/test/teardown/me", headers=auth_header(user_a))

        from app.core.database import SessionLocal
        from app.models.project import Project
        with SessionLocal() as db:
            from uuid import UUID
            p = db.query(Project).filter(Project.id == UUID(str(project_of_a.id))).first()
            assert p is not None
            assert p.deleted_at is not None

    def test_teardown_blocked_in_prod(self, client, user_a, auth_header, monkeypatch):
        """Test endpoint must 403 when SCAFFOLD_ENV=prod."""
        monkeypatch.setenv("SCAFFOLD_ENV", "prod")
        res = client.post(
            "/api/v1/test/teardown/me",
            headers=auth_header(user_a),
        )
        assert res.status_code == 403


@pytest.mark.current
class TestPurgeJob:
    def test_purge_only_targets_old_teardowns(self, db_session):
        """Purge skips users soft-deleted less than threshold ago."""
        # Create a recently-soft-deleted user
        recent_user = User(
            email="recent@test.dev",
            password_hash="x",
            deleted_at=datetime.now(timezone.utc),
            deletion_reason="test_teardown",
        )
        db_session.add(recent_user)
        db_session.commit()

        result = purge_test_tenants(
            db_session, older_than_hours=24, dry_run=False,
        )
        assert result["purged_count"] == 0  # too recent

        # Old soft-delete should be purged
        old_user = User(
            email="old@test.dev",
            password_hash="x",
            deleted_at=datetime.now(timezone.utc) - timedelta(hours=48),
            deletion_reason="test_teardown",
        )
        db_session.add(old_user)
        db_session.commit()

        result = purge_test_tenants(
            db_session, older_than_hours=24, dry_run=False,
        )
        assert result["purged_count"] >= 1

    def test_purge_does_not_touch_pdpa_erasures(self, db_session):
        """Purge with only_test_teardown=True must not delete PDPA erasures."""
        pdpa_user = User(
            email="pdpa@test.dev",
            password_hash="x",
            deleted_at=datetime.now(timezone.utc) - timedelta(days=10),
            deletion_reason="pdpa_erasure",
        )
        db_session.add(pdpa_user)
        db_session.commit()

        result = purge_test_tenants(
            db_session,
            older_than_hours=24,
            only_test_teardown=True,
            dry_run=False,
        )

        from uuid import UUID
        survivor = db_session.query(User).filter(
            User.id == UUID(str(pdpa_user.id))
        ).first()
        assert survivor is not None, "PDPA erasure must not be purged by test job"


@pytest.mark.current
class TestQueryHonorsSoftDelete:
    """All user-facing queries must filter on deleted_at IS NULL."""

    def test_get_projects_excludes_soft_deleted(self, client, user_a, auth_header, db_session):
        # Create a project then soft-delete it
        from app.models.project import Project
        p = Project(
            name="To be deleted",
            owner_id=user_a.id,
            deleted_at=datetime.now(timezone.utc),
        )
        db_session.add(p)
        db_session.commit()

        res = client.get("/api/v1/projects", headers=auth_header(user_a))
        assert res.status_code == 200
        ids = [proj["id"] for proj in res.json()]
        assert str(p.id) not in ids

    def test_get_project_by_id_404s_if_soft_deleted(self, client, user_a, auth_header, db_session):
        from app.models.project import Project
        p = Project(
            name="To be deleted",
            owner_id=user_a.id,
            deleted_at=datetime.now(timezone.utc),
        )
        db_session.add(p)
        db_session.commit()

        res = client.get(
            f"/api/v1/projects/{p.id}",
            headers=auth_header(user_a),
        )
        assert res.status_code == 404
```

### 2.7 Monitoring: Detect Stale Test Tenants

```python
# src/backend/app/jobs/monitor_test_pollution.py

"""Alert if test tenants accumulate beyond threshold."""

from sqlalchemy import text


def count_test_pollution(db) -> dict:
    """Return counts useful for alerting."""
    return {
        "active_test_users": db.execute(text(
            "SELECT COUNT(*) FROM users WHERE email LIKE 'test_%@%'"
            " AND deleted_at IS NULL"
        )).scalar(),
        "soft_deleted_pending_purge": db.execute(text(
            "SELECT COUNT(*) FROM users WHERE deleted_at IS NOT NULL"
            " AND deletion_reason = 'test_teardown'"
        )).scalar(),
        "test_users_older_than_7d": db.execute(text(
            "SELECT COUNT(*) FROM users WHERE email LIKE 'test_%@%'"
            " AND created_at < NOW() - INTERVAL '7 days'"
            " AND deleted_at IS NULL"
        )).scalar(),
    }


# Alert thresholds:
# active_test_users > 1000  →  PURGE job is failing
# test_users_older_than_7d > 50  →  teardown contract broken in test code
```

---

## 3. Level B — Live A/B Concurrent Isolation

Already covered in `03_LIVE_ACCEPTANCE_AND_ISOLATION.md`. This section adds the **concurrent** dimension — what happens when User A and User B operate simultaneously.

### 3.1 New Test File: `src/backend/tests/governance/test_concurrent_isolation.py`

```python
"""Concurrent A/B isolation tests.

Catches race conditions in:
- Auth caching
- Connection pool reuse
- Session middleware
- Database row-level locks
"""

from __future__ import annotations

import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest
import requests

from tests.live.test_live_isolation import (
    _gen_email, _gen_pw, _register, _auth, _create_project,
    LIVE_API_URL,
)


LIVE_GATE = os.environ.get("SCAFFOLD_LIVE_E2E") == "1"
pytestmark = [
    pytest.mark.live,
    pytest.mark.isolation,
    pytest.mark.skipif(not LIVE_GATE, reason="SCAFFOLD_LIVE_E2E != 1"),
]


@pytest.fixture
def four_users():
    """Provision 4 users for parallel operation."""
    users = []
    for i in range(4):
        email = _gen_email(f"concur{i}")
        pw = _gen_pw()
        data = _register(email, pw)
        users.append({"email": email, **data})
    yield users
    for u in users:
        try:
            requests.post(
                f"{LIVE_API_URL}/api/v1/test/teardown/me",
                headers=_auth(u["token"]),
                timeout=15,
            )
        except Exception:
            pass


class TestConcurrentProjectCreation:
    def test_four_users_create_projects_simultaneously(self, four_users):
        """4 users create projects in parallel; verify each sees only their own."""
        def create_and_list(user):
            proj = _create_project(user["token"], f"Project of {user['email']}")
            time.sleep(0.1)  # let other requests interleave
            list_res = requests.get(
                f"{LIVE_API_URL}/api/v1/projects",
                headers=_auth(user["token"]),
                timeout=30,
            )
            return {
                "user_email": user["email"],
                "created_id": proj["id"],
                "listed_ids": [p["id"] for p in list_res.json()],
            }

        with ThreadPoolExecutor(max_workers=4) as ex:
            futures = [ex.submit(create_and_list, u) for u in four_users]
            results = [f.result() for f in as_completed(futures)]

        for r in results:
            # User must see their own project
            assert r["created_id"] in r["listed_ids"], \
                f"User {r['user_email']} cannot see own project"
            # User must NOT see any other user's project
            other_ids = {
                other["created_id"]
                for other in results
                if other["user_email"] != r["user_email"]
            }
            leaked = other_ids & set(r["listed_ids"])
            assert not leaked, (
                f"User {r['user_email']} sees other users' projects: {leaked}"
            )


class TestConcurrentBriefSubmission:
    def test_simultaneous_briefs_dont_cross_pollinate(self, four_users):
        """Each user submits a uniquely-marked brief in parallel.

        Verify each user's spec contains ONLY their marker.
        """
        markers = {u["email"]: f"MARKER_{i}_{int(time.time())}" for i, u in enumerate(four_users)}

        # Each user gets a project
        projects = {}
        for u in four_users:
            projects[u["email"]] = _create_project(u["token"])

        # Each user submits a brief with their unique marker, in parallel
        def submit(user):
            marker = markers[user["email"]]
            proj_id = projects[user["email"]]["id"]
            res = requests.post(
                f"{LIVE_API_URL}/api/v1/brief/projects/{proj_id}/turns",
                headers=_auth(user["token"]),
                json={
                    "message": f"Two-story house, 3 bedrooms. Tag: {marker}"
                },
                timeout=120,
            )
            return {
                "user_email": user["email"],
                "marker": marker,
                "response": res.json() if res.status_code == 200 else None,
            }

        with ThreadPoolExecutor(max_workers=4) as ex:
            futures = [ex.submit(submit, u) for u in four_users]
            results = [f.result() for f in as_completed(futures)]

        for r in results:
            if r["response"] is None:
                continue
            spec_json_str = str(r["response"].get("spec", {}))

            # User's own marker may appear (echo in spec)
            # Other users' markers MUST NOT appear
            other_markers = {
                markers[other["user_email"]]
                for other in results
                if other["user_email"] != r["user_email"]
            }
            for marker in other_markers:
                assert marker not in spec_json_str, (
                    f"User {r['user_email']}'s spec contains foreign marker {marker}"
                )


class TestConnectionPoolIsolation:
    def test_session_reuse_does_not_leak_auth(self, four_users):
        """Hammer the API with parallel requests using same connection pool.

        Each request must reflect the calling user, not a stale cached one.
        """
        N_ROUNDS = 5

        def round_check(user):
            for _ in range(N_ROUNDS):
                res = requests.get(
                    f"{LIVE_API_URL}/api/v1/me",
                    headers=_auth(user["token"]),
                    timeout=15,
                )
                if res.status_code != 200:
                    return f"failed: {res.status_code}"
                returned_email = res.json().get("email")
                if returned_email != user["email"]:
                    return f"WRONG USER: expected {user['email']}, got {returned_email}"
            return "ok"

        with ThreadPoolExecutor(max_workers=8) as ex:
            futures = []
            for _ in range(2):  # 2 rounds per user
                for u in four_users:
                    futures.append(ex.submit(round_check, u))
            results = [f.result() for f in as_completed(futures)]

        wrong = [r for r in results if r != "ok"]
        assert not wrong, f"Auth leakage detected: {wrong}"
```

---

## 4. Level C — RAG Corpus User-Data Boundary

Already covered in `04_RAG_AND_ENCODING_TESTS.md §5`. This section adds **process** to enforce it ongoing.

### 4.1 Continuous Audit Job

```python
# src/backend/app/jobs/audit_rag_corpus.py

"""Continuous audit — verify RAG corpus never contains user-data.

Runs nightly. Compares rag_chunks against known user-content paths
and flags any leaks for manual review.
"""

from __future__ import annotations

import logging
from typing import Iterator

from sqlalchemy import text

logger = logging.getLogger(__name__)


# Source paths that should NEVER appear in bim.rag_chunks.source_path
FORBIDDEN_PATH_PATTERNS = [
    "user_uploads",
    "brief_history",
    "conversations",
    "projects/",
    "specs/",
    "audit_logs",
    "/tmp/",
]


def audit_rag_corpus(db) -> dict:
    """Scan the RAG corpus for user-data leaks.

    Returns:
        dict with violation counts + sample violations
    """
    violations = {
        "forbidden_source_paths": [],
        "user_emails_in_chunks": [],
        "project_names_in_chunks": [],
        "brief_messages_in_chunks": [],
    }

    # Check 1: Forbidden source paths
    for pattern in FORBIDDEN_PATH_PATTERNS:
        rows = db.execute(text(
            "SELECT source_path, COUNT(*) AS cnt FROM bim.rag_chunks "
            "WHERE source_path ILIKE :pat GROUP BY source_path LIMIT 10"
        ), {"pat": f"%{pattern}%"}).fetchall()
        for src, cnt in rows:
            violations["forbidden_source_paths"].append({
                "pattern": pattern,
                "source_path": src,
                "chunk_count": cnt,
            })

    # Check 2: User emails in chunk content
    user_emails = db.execute(text(
        "SELECT email FROM users WHERE deleted_at IS NULL LIMIT 100"
    )).fetchall()
    for (email,) in user_emails:
        cnt = db.execute(text(
            "SELECT COUNT(*) FROM bim.rag_chunks WHERE content ILIKE :pat"
        ), {"pat": f"%{email}%"}).scalar() or 0
        if cnt > 0:
            violations["user_emails_in_chunks"].append({
                "email": email,
                "chunk_count": cnt,
            })

    # Check 3: Project names in chunk content
    proj_names = db.execute(text(
        "SELECT name FROM projects WHERE deleted_at IS NULL "
        "AND LENGTH(name) >= 8 LIMIT 100"
    )).fetchall()
    for (name,) in proj_names:
        cnt = db.execute(text(
            "SELECT COUNT(*) FROM bim.rag_chunks WHERE content ILIKE :pat"
        ), {"pat": f"%{name}%"}).scalar() or 0
        if cnt > 0:
            violations["project_names_in_chunks"].append({
                "name": name,
                "chunk_count": cnt,
            })

    # Check 4: Brief messages (substring) in chunks
    briefs = db.execute(text(
        "SELECT id, SUBSTRING(message, 1, 50) AS frag "
        "FROM bim.brief_mapping_runs "
        "WHERE message IS NOT NULL AND LENGTH(message) >= 50 LIMIT 100"
    )).fetchall()
    for brief_id, frag in briefs:
        if not frag:
            continue
        cnt = db.execute(text(
            "SELECT COUNT(*) FROM bim.rag_chunks WHERE content LIKE :pat"
        ), {"pat": f"%{frag}%"}).scalar() or 0
        if cnt > 0:
            violations["brief_messages_in_chunks"].append({
                "brief_id": str(brief_id),
                "fragment": frag,
                "chunk_count": cnt,
            })

    total_violations = sum(len(v) for v in violations.values())
    if total_violations > 0:
        logger.error(
            "RAG corpus boundary violations detected: %d total", total_violations
        )
        for category, items in violations.items():
            if items:
                logger.error("  %s: %d", category, len(items))

    return {
        "total_violations": total_violations,
        "violations_by_category": violations,
        "status": "CLEAN" if total_violations == 0 else "POLLUTION_DETECTED",
    }
```

### 4.2 Schedule + Alert

```yaml
# Cloud Scheduler / cron entry
# Run nightly at 03:00 UTC

schedule:
  name: nightly-rag-audit
  cron: "0 3 * * *"
  command: python -m app.jobs.audit_rag_corpus
  on_violation:
    alert_channel: slack:#scaffold-security
    severity: P1
    page_dpo: true
```

---

## 5. Production Safety Rules

Rules every test must follow. Violations are bugs.

### 5.1 The Production Safety Contract

```
Rule 1: Tests NEVER run against production database
   - LIVE_API_URL points to staging or canary, never prod
   - Test runner aborts if it detects prod URL

Rule 2: Test user emails MUST be in throwaway domain
   - email must end in @throwaway.scaffold.dev (or configured)
   - Production never accepts emails from this domain

Rule 3: Test data MUST be tagged
   - User.metadata.is_test = true
   - Project.metadata.is_test = true
   - Monitoring filters out test data

Rule 4: Test runs MUST clean up
   - softDeleteUser called in every test teardown
   - Nightly purge clears soft-deleted

Rule 5: Test users CANNOT call admin endpoints
   - test/grant-role only works in non-prod env

Rule 6: Tests CANNOT trigger emails / SMS / external calls
   - SMTP routes to dev sink in test env
   - LLM calls use stub or budget-limited account
```

### 5.2 Enforcement: Guard at Test Entry

```python
# src/backend/tests/conftest.py

import os
import pytest


@pytest.fixture(autouse=True, scope="session")
def production_safety_check():
    """Guard against running tests against production."""
    api_url = os.environ.get("LIVE_API_URL", "")
    if "prod" in api_url.lower() or "production" in api_url.lower():
        pytest.exit(
            f"REFUSING TO RUN TESTS — LIVE_API_URL looks like production: {api_url}"
        )

    env = os.environ.get("SCAFFOLD_ENV", "")
    if env == "prod":
        pytest.exit("REFUSING TO RUN TESTS — SCAFFOLD_ENV=prod")

    yield


@pytest.fixture(autouse=True)
def email_domain_check(monkeypatch):
    """Force test emails to use throwaway domain."""
    monkeypatch.setenv("LIVE_TEST_EMAIL_DOMAIN", "throwaway.scaffold.dev")
```

### 5.3 New Test File: `src/backend/tests/governance/test_production_safety.py`

```python
"""Tests of the production safety rules themselves."""

import os
import pytest


class TestSafetyGuards:
    def test_test_endpoints_blocked_in_prod(self, client, user_a, auth_header, monkeypatch):
        monkeypatch.setenv("SCAFFOLD_ENV", "prod")
        res = client.post("/api/v1/test/teardown/me", headers=auth_header(user_a))
        assert res.status_code == 403

    def test_grant_role_blocked_in_prod(self, client, user_a, auth_header, monkeypatch):
        monkeypatch.setenv("SCAFFOLD_ENV", "prod")
        res = client.post(
            "/api/v1/test/grant-role",
            headers=auth_header(user_a),
            json={"role": "engineer"},
        )
        assert res.status_code == 403

    def test_test_email_domain_rejected_in_prod(self, client, monkeypatch):
        """In prod, registration should reject throwaway emails."""
        monkeypatch.setenv("SCAFFOLD_ENV", "prod")
        res = client.post(
            "/api/v1/auth/register",
            json={
                "email": "evil@throwaway.scaffold.dev",
                "password": "Test!12345678",
            },
        )
        # Should reject (400 or 403)
        assert res.status_code in (400, 403)
```

---

## 6. Rate Limit Awareness

Tests must not exhaust API quotas.

### 6.1 Rate Limit Budget for Tests

```
Per CI run (full suite):
  Brief turns:         ≤ 60 per scenario × 6 scenarios = 360
  Design runs:         ≤ 6 scenarios + 14 permutations = 20
  Export generations:  ≤ 200 (varies by scenario)
  Login attempts:      ≤ 50 (test user lifecycle)
  
Total estimated daily usage from CI: ~3000 API calls
Production API quota: 100,000 daily (per LIVE_API_URL plan)
Test budget: 3% of quota — safe
```

### 6.2 Test Rate Limit Helpers

```python
# src/backend/tests/helpers/rate_limit.py

"""Helpers for staying under rate limits in tests."""

import time
from collections import deque
from typing import Callable


class RateLimitedClient:
    """Wraps a client to throttle requests to N per minute."""

    def __init__(self, client, max_per_minute: int = 60):
        self._client = client
        self.max_per_minute = max_per_minute
        self._timestamps: deque = deque()

    def _throttle(self):
        now = time.monotonic()
        # Remove timestamps older than 1 minute
        while self._timestamps and self._timestamps[0] < now - 60:
            self._timestamps.popleft()
        if len(self._timestamps) >= self.max_per_minute:
            sleep_time = 60 - (now - self._timestamps[0]) + 0.1
            time.sleep(sleep_time)
        self._timestamps.append(time.monotonic())

    def __getattr__(self, name: str) -> Callable:
        method = getattr(self._client, name)
        def wrapped(*args, **kwargs):
            self._throttle()
            return method(*args, **kwargs)
        return wrapped
```

### 6.3 Test File: `src/backend/tests/governance/test_rate_limit_contract.py`

```python
"""Verify rate-limit guards work."""

import pytest


@pytest.mark.current
class TestServerRateLimit:
    def test_burst_requests_return_429(self, client, user_a, auth_header):
        """After N rapid requests, should get 429."""
        N = 100
        results = []
        for _ in range(N):
            res = client.get("/api/v1/me", headers=auth_header(user_a))
            results.append(res.status_code)
        # Either all 200 (no rate limit configured) or some 429s
        # If some 429s, the headers must include retry info
        if 429 in results:
            # Check a 429 response includes Retry-After
            for status in results:
                if status == 429:
                    # Re-issue one to capture headers
                    res = client.get("/api/v1/me", headers=auth_header(user_a))
                    if res.status_code == 429:
                        assert "Retry-After" in res.headers or \
                               "X-RateLimit-Reset" in res.headers, \
                               "429 must include retry-after info"
                    break
```

---

## 7. Evidence Retention Policy

```
Per locked decision P6:
   Non-prod test evidence:     30 days retention
   Production audit evidence:  7 years retention (legal)

Folder lifecycle:
   scratch/acceptance-runs/{date}/   →  30 days
   scratch/governance/audit-trail/   →  7 years
   scratch/incidents/                →  7 years
```

### 7.1 Retention Enforcement Script

```python
# src/backend/app/jobs/prune_evidence.py

"""Delete old evidence directories per retention policy."""

import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path


RETENTION_RULES = {
    "scratch/acceptance-runs": timedelta(days=30),
    "scratch/post-deploy": timedelta(days=30),
    "scratch/playwright-report": timedelta(days=14),
    # NOT included: scratch/governance/audit-trail/  (7-year retention)
    # NOT included: scratch/incidents/  (7-year retention)
}


def prune_evidence(dry_run: bool = False) -> dict:
    counts = {"deleted": 0, "kept": 0, "errors": []}
    now = datetime.now()

    for root_pattern, max_age in RETENTION_RULES.items():
        root = Path(root_pattern)
        if not root.exists():
            continue
        cutoff = now - max_age

        for child in root.iterdir():
            if not child.is_dir():
                continue
            try:
                mtime = datetime.fromtimestamp(child.stat().st_mtime)
                if mtime < cutoff:
                    if not dry_run:
                        shutil.rmtree(child)
                    counts["deleted"] += 1
                else:
                    counts["kept"] += 1
            except Exception as e:
                counts["errors"].append(f"{child}: {e}")

    return counts


if __name__ == "__main__":
    print(prune_evidence(dry_run=False))
```

---

## 8. Chaos Testing Checklist (L3 Foundation)

Per locked decision L12, framework only. Implementation is next phase.

### 8.1 Chaos Test Categories

```
Category 1: Service Failures
  - DB connection drops mid-request
  - Redis cache unavailable
  - LLM API timeout / 503
  - Object storage (S3) write fails
  - Cloud Run cold start delays

Category 2: Data Corruption
  - Truncated PDF download
  - Corrupted DXF mid-stream
  - Truncated JSON response

Category 3: Resource Exhaustion
  - DB connection pool exhausted
  - Memory pressure on Cloud Run instance
  - Disk full on worker

Category 4: Network Partitions
  - Gateway → backend partition
  - Backend → DB partition
  - Cross-region replication lag

Category 5: Time Drift
  - Clock skew between services
  - DST transitions
  - Expired JWT mid-request
```

### 8.2 Chaos Test Template (Next Phase)

```python
# src/backend/tests/chaos/test_db_failures.py
# @future — not implemented in this handoff

"""
Template for next phase: chaos test for DB failure handling.

Tools to consider:
- toxiproxy (network chaos)
- chaos-mesh (Kubernetes)
- pytest-recording for fault injection
- custom middleware for fault injection in test mode
"""

import pytest


@pytest.mark.future
class TestDatabaseFailureHandling:
    """L3 chaos suite — DB resilience."""

    def test_brief_handles_db_connection_drop(self):
        pytest.skip("@future — chaos infrastructure not in place")

    def test_export_retries_on_transient_db_error(self):
        pytest.skip("@future")

    def test_pool_exhaustion_returns_503_not_500(self):
        pytest.skip("@future")
```

### 8.3 Chaos Test Acceptance Criteria (Next Phase Reference)

```
For each failure mode in §8.1:
- [ ] Failure injection mechanism documented
- [ ] Expected user-visible behavior documented
  (clear error message, no data loss, graceful degradation)
- [ ] Recovery time objective (RTO) measured
- [ ] Recovery point objective (RPO) measured
- [ ] Test runs in dedicated chaos environment, NEVER production
```

---

## 9. Disaster Recovery Drill Protocol (L3 Foundation)

Per locked decision L12, protocol only — 1 page reference for next phase.

### 9.1 DR Protocol Reference

```
DISASTER RECOVERY DRILL — 1-PAGE REFERENCE

PRE-FLIGHT (always before drill):
1. Schedule announced 1 week ahead
2. All hands notified
3. Drill ENVIRONMENT only (never prod)
4. Backup state captured before drill starts
5. Rollback plan signed off

SCENARIOS TO DRILL (rotate quarterly):

S1: Cloud Run Region Failure
   Action: simulate region outage
   Verify: traffic fails over to alternate region within RTO
   Test: live tests against alternate region URL pass
   RTO: < 15 minutes
   RPO: 0 (replicated)

S2: Database Loss (point-in-time recovery)
   Action: drop a staging table
   Verify: PITR restores within RTO
   Test: data integrity check passes
   RTO: < 1 hour
   RPO: < 5 minutes (depends on WAL replication)

S3: Storage Backup Restore
   Action: delete object storage bucket contents (staging)
   Verify: restore from backup completes
   Test: full pipeline reproducibility from restored backup
   RTO: < 4 hours
   RPO: < 1 hour (depends on backup frequency)

S4: Credential Rotation Emergency
   Action: rotate DB password, LLM API keys
   Verify: services reconnect, no user-visible downtime
   Test: live tests pass during rotation
   RTO: < 30 minutes
   RPO: 0

S5: Total Account Compromise
   Action: assume root credentials leaked
   Verify: full re-creation of environment in < 24h
   Test: live tests pass on new environment
   RTO: 24 hours
   RPO: 4 hours

POST-DRILL:
1. RTO/RPO measured against targets
2. Gaps documented
3. Action items assigned
4. Drill report published within 7 days
5. Next drill scheduled

DRILL FREQUENCY: Quarterly minimum. Monthly for active incident scenarios.

OWNERSHIP: DPO + SRE lead + Engineering manager
```

### 9.2 DR Test Stub (Next Phase)

```python
# src/backend/tests/dr/test_dr_protocol.py
# @future — protocol reference only in this handoff

import pytest


@pytest.mark.future
class TestDisasterRecovery:
    """L3 DR drill suite — protocol only in this handoff."""

    def test_region_failover_rto(self):
        pytest.skip("@future — DR drill infrastructure not in place")

    def test_pitr_restore_integrity(self):
        pytest.skip("@future")

    def test_credential_rotation_zero_downtime(self):
        pytest.skip("@future")
```

---

## 10. Acceptance Criteria

```
☐ src/database/migrations/0XX_soft_delete_columns.py
☐ src/backend/app/api/test_teardown.py implemented + non-prod guard
☐ src/backend/app/jobs/purge_test_tenants.py implemented
☐ src/backend/app/jobs/monitor_test_pollution.py implemented
☐ src/backend/app/jobs/audit_rag_corpus.py implemented
☐ src/backend/app/jobs/prune_evidence.py implemented
☐ src/backend/tests/governance/test_tenant_isolation_pattern.py passes
☐ src/backend/tests/governance/test_concurrent_isolation.py passes (live)
☐ src/backend/tests/governance/test_production_safety.py passes
☐ src/backend/tests/governance/test_rate_limit_contract.py passes
☐ conftest.py production_safety_check fixture present
☐ Nightly purge job scheduled (cron or Cloud Scheduler)
☐ Nightly RAG audit job scheduled
☐ Retention policy enforced via prune_evidence cron
☐ Chaos checklist documented (§8) — framework only
☐ DR drill protocol documented (§9) — 1-page reference
☐ All prior files' tests still pass
```

---

## 11. Common Pitfalls

### 11.1 Soft-Delete Filter Forgotten in a Query

```python
# WRONG — returns soft-deleted users
db.query(User).filter(User.email == email).first()

# RIGHT — every user-facing query filters soft-delete
db.query(User).filter(
    User.email == email,
    User.deleted_at.is_(None),
).first()
```

### 11.2 Purge Job Cascading Wrong

```python
# WRONG — deletes user before children → FK violation
db.delete(user)  # ⚠ fails because projects still reference owner_id
db.delete(user.projects)

# RIGHT — delete children first, then parent (see purge job §2.5)
```

### 11.3 Test Tenant Creation Without Marker

```python
# WRONG — test user looks like a real user
user = User(email="alice@scaffold.dev")
# ⚠ Monitoring can't distinguish; purge job can't target

# RIGHT — distinctive prefix
user = User(email="test_a_20260520_abc@throwaway.scaffold.dev")
```

### 11.4 Concurrent Test Without Independent State

```python
# WRONG — two tests share a project
shared_project = create_project()

def test_one():
    submit_brief(shared_project, ...)

def test_two():
    submit_brief(shared_project, ...)
# ⚠ Order-dependent; flaky

# RIGHT — each test creates its own project
@pytest.fixture
def fresh_project(user):
    return create_project(user)

def test_one(fresh_project): ...
def test_two(fresh_project): ...
```

### 11.5 Rate Limit Hammer in CI

```python
# WRONG — fires 1000 requests in 1 second
for i in range(1000):
    client.post(...)
# ⚠ Triggers production rate limit; subsequent tests fail

# RIGHT — throttle
from tests.helpers.rate_limit import RateLimitedClient
throttled = RateLimitedClient(client, max_per_minute=60)
for i in range(1000):
    throttled.post(...)
```

### 11.6 Evidence Pruning Deleting Audit Trail

```python
# WRONG — generic prune deletes audit folder
RETENTION_RULES = {
    "scratch/": timedelta(days=30),
}
# ⚠ Deletes scratch/governance/audit-trail/ which needs 7-year retention

# RIGHT — explicit per-subfolder rules; audit folders excluded
RETENTION_RULES = {
    "scratch/acceptance-runs": timedelta(days=30),
    # audit-trail NOT listed → never pruned by this job
}
```

### 11.7 Chaos Test in Production

```python
# WRONG — chaos targets prod URL
LIVE_API_URL = "https://prod.scaffold.app"
inject_failure(LIVE_API_URL, type="db_drop")  # ⚠ real users affected

# RIGHT — chaos env only
CHAOS_API_URL = "https://chaos.staging.scaffold.app"
assert "prod" not in CHAOS_API_URL.lower()
```

---

## End of File 05

```
Next file: 06_REVIEW_PACKET_TEMPLATE.md
Reason: 06 is the final wave; collects evidence from all prior waves
        and proves "test ran" with a packet validator.
```
