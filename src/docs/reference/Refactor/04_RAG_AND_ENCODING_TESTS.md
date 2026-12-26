# RAG and Encoding Tests

**Document:** `04_RAG_AND_ENCODING_TESTS.md`
**Status:** Corpus and encoding tests exist. Citation and corpus acceptance remain open. [Evidence tracker #46](https://github.com/Pruek-Sang/scaffold/issues/46)
**Depends on:** `01_LINEAGE_AND_SCENARIO_MATRIX.md`
**Estimated Effort:** 3 days

---

## Table of Contents

```
0. Why This File Exists
1. The RAG Correctness Contract
2. RAG Citation Relevance Tests
3. RAG Source Path Traceability
4. RAG Embedding Mode Verification
5. RAG Corpus Boundary (Level C data pollution)
6. Mojibake Guard (deep encoding tests)
7. English-First Enforcement
8. PDPA Framework Checklist (L3 Foundation)
9. Acceptance Criteria
10. Common Pitfalls
```

---

## 0. Why This File Exists

Per the prior handoff (§9):

```
"Brief uses keyword RAG (embedding_mode='none')."
"Gap: not yet asserted that response_text matches the actual RAG content,
      or that RAG citation source paths resolve to real files in src/RAG Knowledge."
"Gap: no test that embedding_mode claim matches reality."
"Gap: no mojibake detection on Thai content end-to-end."
```

This file closes those gaps and adds the L3 PDPA framework.

The core rule (per master plan §3):

```
RAG provides EXPLANATIONS only. Source of truth for VALUES is DB rows.
- A RAG citation is fake if its source_path doesn't resolve to a real file.
- A response_text is suspect if it doesn't reflect the cited source.
- An embedding_mode of "google" is a lie if pgvector index is empty.
```

---

## 1. The RAG Correctness Contract

### 1.1 Three RAG Truth Claims to Verify

```
Claim 1: "We retrieved chunk X."
   Verify: chunk_id resolves in bim.rag_chunks
   Verify: chunk.source_path resolves to a real file
   Verify: chunk.content matches what's in that file

Claim 2: "Embedding mode is Y."
   Verify: if mode="google", embedding vectors are populated
   Verify: if mode="none", search uses ts_vector / keyword
   Verify: if mode="deterministic", embeddings exist and are stable

Claim 3: "This response_text was informed by this citation."
   Verify: response_text key terms appear in cited chunks
   Verify: citation diversity (not all from one source)
   Verify: citation relevance (top-K not random)
```

### 1.2 Negative Assertions (Hard Fails)

```
FAIL if:
- Citation source_path = "src/RAG Knowledge/standards/วสท-2002.md"
  but file does not exist on disk
- Citation chunk_id resolves but content is empty
- Embedding mode claims "google" but bim.rag_chunks.embedding column is NULL
- response_text contains Thai when EN was expected (encoding test)
- response_text contains "south" when user said "north" (silent default)
- RAG returns user-uploaded brief content as a "standard" citation
  (Level C data pollution)
```

---

## 2. RAG Citation Relevance Tests

### 2.1 New Test File: `src/backend/tests/rag/test_citation_relevance.py`

```python
"""RAG citation relevance — assertions beyond mere presence.

A citation is RELEVANT when:
- The cited chunk's content overlaps with the response_text terms
- The chunk's source is the standards corpus, not user data
- The retrieval ranks make sense (top-K, not random)
"""

from __future__ import annotations

import os
import re
from collections import Counter
from pathlib import Path

import pytest

from tests.fixtures.loader import get_scenario


# ────────────────────────────────────────────────────────────────
# Fixtures
# ────────────────────────────────────────────────────────────────

@pytest.fixture
def rag_corpus_root() -> Path:
    """Location of the file-based RAG corpus."""
    return Path("src/RAG Knowledge")


@pytest.fixture
def canonical_brief_response_a(client, user_a, project_of_a, auth_header):
    """Submit Scenario A; return the brief response JSON."""
    scenario = get_scenario("A")
    res = client.post(
        f"/api/v1/brief/projects/{project_of_a.id}/turns",
        json={"message": scenario.brief_en},
        headers=auth_header(user_a),
    )
    assert res.status_code == 200
    return res.json()


# ────────────────────────────────────────────────────────────────
# Citation shape + traceability
# ────────────────────────────────────────────────────────────────

@pytest.mark.current
class TestCitationShape:
    def test_citations_field_exists(self, canonical_brief_response_a):
        body = canonical_brief_response_a
        assert "citations" in body, "Brief response must include citations field"
        assert isinstance(body["citations"], list)

    def test_each_citation_has_required_fields(self, canonical_brief_response_a):
        body = canonical_brief_response_a
        for cit in body["citations"]:
            assert "id" in cit or "chunk_id" in cit, \
                f"Citation missing id/chunk_id: {cit}"
            assert "source_path" in cit or "source" in cit, \
                f"Citation missing source_path: {cit}"
            assert "content" in cit or "snippet" in cit, \
                f"Citation missing content/snippet: {cit}"
            assert "score" in cit or "rank" in cit, \
                f"Citation missing score/rank: {cit}"

    def test_citation_count_within_range(self, canonical_brief_response_a):
        body = canonical_brief_response_a
        n = len(body["citations"])
        # Top-K retrieval; should be 1-10 typically
        assert 1 <= n <= 10, f"Citation count {n} outside expected range 1-10"

    def test_citations_have_unique_ids(self, canonical_brief_response_a):
        body = canonical_brief_response_a
        ids = [c.get("id") or c.get("chunk_id") for c in body["citations"]]
        assert len(ids) == len(set(ids)), f"Duplicate citation IDs: {ids}"


# ────────────────────────────────────────────────────────────────
# Source path traceability
# ────────────────────────────────────────────────────────────────

@pytest.mark.current
class TestCitationSourcePathTrace:
    def test_each_source_path_resolves_to_real_file(
        self, canonical_brief_response_a, rag_corpus_root,
    ):
        body = canonical_brief_response_a
        unresolved: list[str] = []
        for cit in body["citations"]:
            src = cit.get("source_path") or cit.get("source")
            if not src:
                unresolved.append(f"<no source_path>: {cit}")
                continue

            # source_path may be relative to corpus root or absolute
            candidate_paths = [
                Path(src),
                rag_corpus_root / src,
                Path("src") / src,
            ]
            if not any(p.exists() for p in candidate_paths):
                unresolved.append(src)

        assert not unresolved, \
            f"Unresolved citation source paths: {unresolved}"

    def test_no_citation_points_to_user_data(self, canonical_brief_response_a):
        """Level C data pollution: citations must NOT reference user-uploaded data."""
        body = canonical_brief_response_a
        forbidden_path_segments = [
            "user_uploads",
            "brief_history",
            "conversations",
            "projects",   # user project content
            "spec_drafts",
            "audit_logs",
        ]
        leaked = []
        for cit in body["citations"]:
            src = (cit.get("source_path") or cit.get("source") or "").lower()
            for segment in forbidden_path_segments:
                if segment in src:
                    leaked.append((src, segment))
        assert not leaked, f"RAG returned user-data citations: {leaked}"


# ────────────────────────────────────────────────────────────────
# Content match (chunk content matches what's on disk)
# ────────────────────────────────────────────────────────────────

@pytest.mark.current
class TestCitationContentMatchesSource:
    def test_chunk_content_appears_in_source_file(
        self, canonical_brief_response_a, rag_corpus_root,
    ):
        body = canonical_brief_response_a
        mismatches = []
        for cit in body["citations"]:
            src_str = cit.get("source_path") or cit.get("source")
            content = cit.get("content") or cit.get("snippet") or ""
            if not src_str or not content:
                continue

            # Locate source file
            for candidate in [
                Path(src_str),
                rag_corpus_root / src_str,
                Path("src") / src_str,
            ]:
                if candidate.exists():
                    src_text = candidate.read_text(encoding="utf-8", errors="ignore")
                    # Use first 100 chars of content; should appear somewhere in src
                    fragment = re.sub(r"\s+", " ", content[:100]).strip()
                    src_normalized = re.sub(r"\s+", " ", src_text)
                    if fragment not in src_normalized:
                        # Try shorter fragment
                        if fragment[:50] not in src_normalized:
                            mismatches.append(
                                f"{src_str}: chunk content not found in source"
                            )
                    break
        # Allow some chunking artifacts (overlapping tokens, etc.) — allow up to 10% mismatch
        threshold = max(1, len(body["citations"]) // 10)
        assert len(mismatches) <= threshold, \
            f"Too many content mismatches ({len(mismatches)}/{len(body['citations'])}): {mismatches[:3]}"


# ────────────────────────────────────────────────────────────────
# Relevance — response_text overlaps with citation content
# ────────────────────────────────────────────────────────────────

@pytest.mark.current
class TestCitationRelevance:
    def test_response_text_terms_appear_in_citations(self, canonical_brief_response_a):
        """At least some key terms in response_text should appear in cited chunks."""
        body = canonical_brief_response_a
        response_text = body.get("response_text") or body.get("assistant_message") or ""
        if not response_text:
            pytest.skip("No response_text in brief response")

        # Extract key terms (length >= 4 alphanumeric, ignore common words)
        common = {
            "this", "that", "with", "from", "have", "your", "will",
            "would", "could", "should", "ครับ", "ค่ะ", "และ", "หรือ",
        }
        words = re.findall(r"[a-zA-Zก-๙]{4,}", response_text)
        terms = [w.lower() for w in words if w.lower() not in common]
        term_counter = Counter(terms)
        top_terms = [t for t, _ in term_counter.most_common(20)]

        # Concatenate all citation content
        citation_text = " ".join(
            (c.get("content") or c.get("snippet") or "").lower()
            for c in body["citations"]
        )

        # At least 30% of top terms should appear in citations
        matched = sum(1 for t in top_terms if t in citation_text)
        match_rate = matched / max(1, len(top_terms))
        assert match_rate >= 0.3, (
            f"Response terms overlap only {match_rate:.0%} with citations; "
            f"matched={matched}, total={len(top_terms)}"
        )

    def test_citations_are_not_all_from_one_source(self, canonical_brief_response_a):
        """Diversity check — top-K should sample multiple sources, not one."""
        body = canonical_brief_response_a
        if len(body["citations"]) < 2:
            pytest.skip("Too few citations for diversity check")

        sources = [c.get("source_path") or c.get("source") for c in body["citations"]]
        unique = set(sources)
        # Allow some clustering but not all from same source
        assert len(unique) >= max(2, len(sources) // 3), (
            f"Citations not diverse enough: {len(unique)} unique sources "
            f"in {len(sources)} citations: {sources}"
        )

    def test_citation_scores_are_descending(self, canonical_brief_response_a):
        """Top-K results should be ordered by relevance score."""
        body = canonical_brief_response_a
        scores = []
        for cit in body["citations"]:
            score = cit.get("score") or cit.get("rank")
            if isinstance(score, (int, float)):
                scores.append(score)

        if len(scores) < 2:
            pytest.skip("Not enough scores to verify order")

        # Heuristic: score should generally be non-increasing
        # (allow ties)
        is_descending = all(
            scores[i] >= scores[i + 1] for i in range(len(scores) - 1)
        )
        is_ascending = all(
            scores[i] <= scores[i + 1] for i in range(len(scores) - 1)
        )
        # Some impls use "rank" (1, 2, 3, ...) which is ascending
        assert is_descending or is_ascending, \
            f"Scores neither monotonically descending nor ascending: {scores}"
```

---

## 3. RAG Source Path Traceability

### 3.1 New Test File: `src/backend/tests/rag/test_rag_corpus_integrity.py`

```python
"""RAG corpus integrity — every chunk in DB resolves to a real source file.

This catches the failure mode where:
- Corpus is updated on disk
- bim.rag_chunks still references old paths
- Citations point to ghost files
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import text


@pytest.fixture
def rag_corpus_root() -> Path:
    return Path("src/RAG Knowledge")


@pytest.mark.current
class TestRagCorpusIntegrity:
    def test_every_chunk_source_path_resolves(self, db_session, rag_corpus_root):
        """All source_path values in bim.rag_chunks must exist on disk."""
        result = db_session.execute(text(
            "SELECT DISTINCT source_path FROM bim.rag_chunks LIMIT 1000"
        )).fetchall()

        if not result:
            pytest.skip("No RAG chunks in DB (or table not present)")

        unresolved = []
        for row in result:
            src = row[0]
            if not src:
                unresolved.append("<empty source_path>")
                continue
            candidates = [
                Path(src),
                rag_corpus_root / src,
                Path("src") / src,
            ]
            if not any(p.exists() for p in candidates):
                unresolved.append(src)

        assert not unresolved, (
            f"{len(unresolved)} RAG chunks have unresolvable source_path. "
            f"Examples: {unresolved[:5]}"
        )

    def test_chunk_count_matches_corpus_file_count(self, db_session, rag_corpus_root):
        """Sanity: chunk count should roughly track number of source files."""
        chunk_count = db_session.execute(text(
            "SELECT COUNT(*) FROM bim.rag_chunks"
        )).scalar()
        if not chunk_count:
            pytest.skip("No RAG chunks")

        file_count = sum(1 for _ in rag_corpus_root.rglob("*.md"))
        # Heuristic: each file produces 1-50 chunks; expect chunks >= files
        assert chunk_count >= file_count, (
            f"Chunk count ({chunk_count}) < file count ({file_count}) — "
            "possible ingestion gap"
        )

    def test_no_chunk_content_is_empty(self, db_session):
        empty_count = db_session.execute(text(
            "SELECT COUNT(*) FROM bim.rag_chunks WHERE content IS NULL OR LENGTH(content) = 0"
        )).scalar()
        assert empty_count == 0, f"{empty_count} chunks have empty content"

    def test_no_chunk_content_is_only_whitespace(self, db_session):
        ws_count = db_session.execute(text(
            "SELECT COUNT(*) FROM bim.rag_chunks "
            "WHERE LENGTH(TRIM(content)) = 0"
        )).scalar()
        assert ws_count == 0, f"{ws_count} chunks have only whitespace"

    def test_chunk_ordinal_consistency(self, db_session):
        """For each source_path, chunk_ordinal should be sequential 0..N."""
        result = db_session.execute(text("""
            SELECT source_path, ARRAY_AGG(chunk_ordinal ORDER BY chunk_ordinal) AS ords
            FROM bim.rag_chunks
            GROUP BY source_path
            HAVING COUNT(*) > 1
            LIMIT 50
        """)).fetchall()

        broken = []
        for source_path, ords in result:
            expected = list(range(len(ords)))
            if list(ords) != expected:
                broken.append((source_path, list(ords)))

        assert not broken, \
            f"Chunk ordinals not sequential for: {broken[:3]}"
```

---

## 4. RAG Embedding Mode Verification

### 4.1 New Test File: `src/backend/tests/rag/test_embedding_mode.py`

```python
"""Embedding mode honesty check — claim must match reality.

If RAG status says embedding_mode='google', then:
- bim.rag_chunks.embedding column must be populated
- Vector search must use that column

If embedding_mode='none', then:
- ts_vector / keyword search is used
- Embedding column may be NULL
"""

from __future__ import annotations

import os

import pytest
import requests
from sqlalchemy import text


LIVE_API_URL = os.environ.get("LIVE_API_URL", "")


@pytest.mark.current
class TestEmbeddingModeConsistency:
    def test_rag_status_returns_embedding_mode(self, client, user_a, auth_header):
        res = client.get(
            "/api/v1/rag/status",
            headers=auth_header(user_a),
        )
        if res.status_code == 404:
            pytest.skip("RAG status endpoint not present")
        assert res.status_code == 200
        data = res.json()
        assert "embedding_mode" in data, f"RAG status missing embedding_mode: {data}"
        assert data["embedding_mode"] in {"none", "deterministic", "google"}

    def test_embedding_mode_matches_db_state(self, client, user_a, auth_header, db_session):
        res = client.get(
            "/api/v1/rag/status",
            headers=auth_header(user_a),
        )
        if res.status_code != 200:
            pytest.skip()
        mode = res.json().get("embedding_mode")

        # Count rows with populated embedding
        populated = db_session.execute(text(
            "SELECT COUNT(*) FROM bim.rag_chunks WHERE embedding IS NOT NULL"
        )).scalar() or 0
        total = db_session.execute(text(
            "SELECT COUNT(*) FROM bim.rag_chunks"
        )).scalar() or 0

        if mode == "google" or mode == "deterministic":
            # Embeddings MUST be present
            assert populated >= total * 0.9, (
                f"Mode={mode} but only {populated}/{total} chunks have embeddings"
            )
        elif mode == "none":
            # Embeddings are not required
            pass  # OK either way


@pytest.mark.current
class TestEmbeddingDeterminism:
    """Deterministic mode must produce stable vectors across runs."""

    def test_deterministic_embedding_stable(self, client, user_a, auth_header):
        """Same text → same embedding vector across calls."""
        res = client.get("/api/v1/rag/status", headers=auth_header(user_a))
        if res.status_code != 200 or res.json().get("embedding_mode") != "deterministic":
            pytest.skip("Deterministic mode not active")

        # Use embedding endpoint if exposed
        text_input = "Two-story house with 3 bedrooms"
        e1 = client.post(
            "/api/v1/rag/embed",
            headers=auth_header(user_a),
            json={"text": text_input},
        )
        e2 = client.post(
            "/api/v1/rag/embed",
            headers=auth_header(user_a),
            json={"text": text_input},
        )
        if e1.status_code != 200 or e2.status_code != 200:
            pytest.skip("Embed endpoint not exposed")
        assert e1.json()["embedding"] == e2.json()["embedding"], \
            "Deterministic embedding should be stable"


@pytest.mark.current
class TestKeywordRetrievalWorks:
    """When mode='none', keyword retrieval (ts_vector) must work."""

    def test_keyword_search_returns_relevant_results(self, db_session):
        """Direct SQL test: ts_vector search returns chunks for known query."""
        try:
            results = db_session.execute(text("""
                SELECT chunk_id, source_path
                FROM bim.rag_chunks
                WHERE to_tsvector('english', content) @@ to_tsquery('english', 'bedroom')
                LIMIT 10
            """)).fetchall()
        except Exception as e:
            pytest.skip(f"ts_vector query not supported: {e}")

        if not results:
            pytest.skip("No keyword search results (may need Thai analyzer)")

        # Sanity: at least one result mentions bedroom
        assert len(results) >= 1
```

---

## 5. RAG Corpus Boundary (Level C Data Pollution)

This is the most important new test surface — prevents PDPA-class leak.

### 5.1 New Test File: `src/backend/tests/rag/test_corpus_boundary.py`

```python
"""RAG corpus boundary tests — Level C data pollution.

CRITICAL: RAG corpus MUST NEVER include user-uploaded data.

If User A uploads a brief mentioning "my email is alice@example.com",
that content MUST NOT later appear as a citation for User B.

This file tests:
1. User content is never ingested into bim.rag_chunks
2. Retrieval queries cannot pull from user tables (project_specs, conversations, briefs)
3. Cross-tenant retrieval impossible (User A's data invisible to User B's RAG)
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from tests.fixtures.loader import get_scenario


@pytest.mark.current
class TestUserContentNotInCorpus:
    """User-generated content must never be in the RAG corpus."""

    def test_no_user_email_in_rag_chunks(self, db_session):
        """Sample user emails from the users table; verify none appear in rag_chunks."""
        try:
            user_emails = db_session.execute(text(
                "SELECT email FROM users LIMIT 20"
            )).fetchall()
        except Exception:
            pytest.skip("No users table")

        for (email,) in user_emails:
            count = db_session.execute(text(
                "SELECT COUNT(*) FROM bim.rag_chunks WHERE content ILIKE :pat"
            ), {"pat": f"%{email}%"}).scalar()
            assert count == 0, \
                f"User email {email} leaked into RAG corpus"

    def test_no_project_name_in_rag_chunks(self, db_session):
        try:
            project_names = db_session.execute(text(
                "SELECT name FROM projects LIMIT 20"
            )).fetchall()
        except Exception:
            pytest.skip("No projects table")

        leaks = []
        for (name,) in project_names:
            if not name or len(name) < 5:
                continue  # too short to be uniquely identifying
            count = db_session.execute(text(
                "SELECT COUNT(*) FROM bim.rag_chunks WHERE content ILIKE :pat"
            ), {"pat": f"%{name}%"}).scalar()
            if count > 0:
                leaks.append(name)

        assert not leaks, f"Project names leaked into RAG corpus: {leaks[:3]}"

    def test_no_brief_message_in_rag_chunks(self, db_session):
        """Brief messages are user content — must never appear in RAG."""
        try:
            messages = db_session.execute(text(
                "SELECT message FROM bim.brief_mapping_runs "
                "WHERE message IS NOT NULL AND LENGTH(message) > 30 "
                "LIMIT 10"
            )).fetchall()
        except Exception:
            pytest.skip("No brief_mapping_runs table")

        leaks = []
        for (msg,) in messages:
            # Use a substring (50 chars) as fingerprint
            fingerprint = msg[:50] if len(msg) >= 50 else msg
            count = db_session.execute(text(
                "SELECT COUNT(*) FROM bim.rag_chunks WHERE content LIKE :pat"
            ), {"pat": f"%{fingerprint}%"}).scalar()
            if count > 0:
                leaks.append(fingerprint)

        assert not leaks, \
            f"Brief messages leaked into RAG corpus: {leaks[:3]}"

    def test_rag_corpus_source_paths_in_allowed_directories(self, db_session):
        """Every source_path must point to src/RAG Knowledge/ or equivalent."""
        result = db_session.execute(text(
            "SELECT DISTINCT source_path FROM bim.rag_chunks LIMIT 500"
        )).fetchall()

        if not result:
            pytest.skip("No RAG chunks")

        ALLOWED_PREFIXES = (
            "src/RAG Knowledge/",
            "RAG Knowledge/",
            "rag_knowledge/",
            "standards/",
            "src/standards/",
            "/mnt/rag/",
        )

        forbidden = []
        for (src,) in result:
            if not src:
                continue
            if not any(src.startswith(p) or p in src for p in ALLOWED_PREFIXES):
                forbidden.append(src)

        assert not forbidden, \
            f"RAG chunks from non-allowed paths: {forbidden[:5]}"


@pytest.mark.current
class TestCrossTenantRetrievalBlocked:
    """User A's RAG retrieval must NOT return User B's content."""

    def test_user_b_brief_terms_dont_leak_to_user_a_retrieval(
        self, client, two_test_users, auth_header,
    ):
        """Pseudo-test: if cross-tenant leak exists, this catches it.

        Setup:
        - User B submits a brief with a uniquely identifying term (UUID)
        - User A asks a RAG-driven question

        Expected:
        - User A's response_text and citations do NOT contain User B's term
        """
        user_a, user_b = two_test_users

        # User B uploads a brief with a UUID marker
        from uuid import uuid4
        marker = f"UNIQUEMARKER_{uuid4().hex[:12]}"
        marker_msg = f"I need a house. Note: {marker}"

        # First create a project for User B
        proj_b = client.post(
            "/api/v1/projects",
            headers=auth_header(user_b),
            json={"name": "B's project"},
        ).json()

        # User B submits brief with marker
        client.post(
            f"/api/v1/brief/projects/{proj_b['id']}/turns",
            headers=auth_header(user_b),
            json={"message": marker_msg},
        )

        # User A creates project and asks question
        proj_a = client.post(
            "/api/v1/projects",
            headers=auth_header(user_a),
            json={"name": "A's project"},
        ).json()

        a_response = client.post(
            f"/api/v1/brief/projects/{proj_a['id']}/turns",
            headers=auth_header(user_a),
            json={"message": "Tell me about residential design"},
        )
        assert a_response.status_code == 200

        body = a_response.json()
        response_text = body.get("response_text", "") or body.get("assistant_message", "")
        citation_content = " ".join(
            c.get("content", "") or c.get("snippet", "")
            for c in body.get("citations", [])
        )

        # User B's marker must NOT appear anywhere
        assert marker not in response_text, \
            "User B's marker leaked into User A's response_text"
        assert marker not in citation_content, \
            "User B's marker leaked into User A's citations"


@pytest.mark.current
class TestUploadedFilesNotInCorpus:
    """User-uploaded files (PDFs, etc.) must never be ingested into RAG."""

    def test_user_upload_path_not_indexed(self, db_session):
        # If you have a user_uploads or file_storage table
        try:
            uploads = db_session.execute(text(
                "SELECT file_path FROM bim.user_uploads LIMIT 20"
            )).fetchall()
        except Exception:
            pytest.skip("No user_uploads table")

        for (path,) in uploads:
            if not path:
                continue
            count = db_session.execute(text(
                "SELECT COUNT(*) FROM bim.rag_chunks "
                "WHERE source_path = :p"
            ), {"p": path}).scalar()
            assert count == 0, f"User upload path {path} indexed in RAG corpus"
```

---

## 6. Mojibake Guard (Deep Encoding Tests)

File 02 has surface mojibake detection. This file adds deeper tests.

### 6.1 New Test File: `src/backend/tests/encoding/test_thai_encoding.py`

```python
"""Thai encoding integrity tests.

Per locked decision L3, tests are English-first. But Thai data must still
work end-to-end at the storage/data layer. These tests verify:

- Thai text round-trips through DB without corruption
- Thai text round-trips through JSON API without escaping issues
- Thai text in DXF text entities renders as valid UTF-8
- Thai text in XLSX cells stays Thai (not mojibake)
- Thai text in PDF metadata uses proper encoding (UTF-16BE LE)
"""

from __future__ import annotations

import io
import json
import unicodedata

import pytest
from sqlalchemy import text
from pypdf import PdfReader
from openpyxl import load_workbook


# Test marker — distinctive Thai phrase unlikely to appear naturally
THAI_TEST_MARKER = "บ้าน 2 ชั้น ทิศเหนือ ทดสอบเข้ารหัส"


@pytest.mark.current
class TestThaiDBRoundTrip:
    def test_thai_text_persists_in_postgres(self, db_session):
        """Insert Thai string, read back, verify byte-exact."""
        from uuid import uuid4
        test_id = uuid4()
        try:
            db_session.execute(text(
                "INSERT INTO bim.encoding_test_temp (id, content) "
                "VALUES (:id, :content)"
            ), {"id": str(test_id), "content": THAI_TEST_MARKER})
            db_session.commit()
        except Exception:
            # Table doesn't exist; use any text column from an existing table
            pytest.skip("No encoding_test_temp table; add migration if needed")

        result = db_session.execute(text(
            "SELECT content FROM bim.encoding_test_temp WHERE id = :id"
        ), {"id": str(test_id)}).scalar()

        assert result == THAI_TEST_MARKER, (
            f"Thai DB round-trip corrupted.\n"
            f"  Stored: {THAI_TEST_MARKER!r}\n"
            f"  Got:    {result!r}"
        )

        # Cleanup
        db_session.execute(text(
            "DELETE FROM bim.encoding_test_temp WHERE id = :id"
        ), {"id": str(test_id)})
        db_session.commit()

    def test_thai_normalization_consistency(self):
        """Thai text should be in NFC form (composed)."""
        normalized = unicodedata.normalize("NFC", THAI_TEST_MARKER)
        # If our test marker isn't already NFC, that's a fixture bug
        assert normalized == THAI_TEST_MARKER, \
            "Test fixture has non-NFC Thai (combining characters)"


@pytest.mark.current
class TestThaiJSONRoundTrip:
    def test_thai_in_api_response_json(self, client, user_a, project_of_a, auth_header):
        """Submit Thai brief; assert response JSON preserves Thai bytes."""
        # Create a project with Thai name
        thai_proj_name = f"โครงการทดสอบ {THAI_TEST_MARKER[:20]}"
        res = client.post(
            "/api/v1/projects",
            headers=auth_header(user_a),
            json={"name": thai_proj_name},
        )
        assert res.status_code in (200, 201)
        # Verify round-trip
        proj_id = res.json()["id"]
        get_res = client.get(
            f"/api/v1/projects/{proj_id}",
            headers=auth_header(user_a),
        )
        assert get_res.status_code == 200
        assert get_res.json()["name"] == thai_proj_name, \
            "Thai project name corrupted in API round-trip"

    def test_thai_brief_message_round_trip(
        self, client, user_a, project_of_a, auth_header,
    ):
        thai_brief = (
            "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.วา "
            "หันหน้าทิศเหนือ งบ 2.5 ล้านบาท"
        )
        res = client.post(
            f"/api/v1/brief/projects/{project_of_a.id}/turns",
            headers=auth_header(user_a),
            json={"message": thai_brief},
        )
        assert res.status_code == 200

        # Brief history should preserve message exactly
        hist = client.get(
            f"/api/v1/brief/projects/{project_of_a.id}/history",
            headers=auth_header(user_a),
        )
        if hist.status_code == 200:
            messages = [m.get("content") or m.get("message")
                        for m in hist.json().get("messages", [])
                        if m.get("role") == "user"]
            assert any(thai_brief in m for m in messages), \
                "Thai brief text lost in brief history round-trip"


@pytest.mark.current
class TestNoMojibakeAcrossPipeline:
    """End-to-end check: Thai brief → all stages preserve Thai correctly."""

    def test_thai_brief_persists_through_pipeline(
        self, client, user_a, project_of_a, auth_header,
    ):
        scenario_thai = (
            "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.วา "
            "หันหน้าทิศเหนือ งบ 2.5 ล้านบาท"
        )

        # Stage 1: Brief
        brief_res = client.post(
            f"/api/v1/brief/projects/{project_of_a.id}/turns",
            headers=auth_header(user_a),
            json={"message": scenario_thai},
        )
        assert brief_res.status_code == 200

        # Stage 2: Verify spec stores Thai
        spec_data = brief_res.json().get("spec", {})
        spec_json = spec_data.get("spec_json", {})

        # Recursively scan for any string containing mojibake markers
        def find_mojibake(obj, path=""):
            if isinstance(obj, str):
                if "\ufffd" in obj or "à¸" in obj or "à¹" in obj:
                    return [(path, obj)]
                return []
            if isinstance(obj, dict):
                return [m for k, v in obj.items()
                        for m in find_mojibake(v, f"{path}.{k}")]
            if isinstance(obj, list):
                return [m for i, v in enumerate(obj)
                        for m in find_mojibake(v, f"{path}[{i}]")]
            return []

        mojibake = find_mojibake(spec_json)
        assert not mojibake, f"Mojibake in spec_json: {mojibake[:3]}"
```

### 6.2 New Test File: `src/backend/tests/encoding/test_document_encoding.py`

```python
"""Encoding tests for generated documents (PDF/XLSX/DXF)."""

import io
import pytest
from pypdf import PdfReader
from openpyxl import load_workbook

MOJIBAKE_CHARS = {"\ufffd"}
MOJIBAKE_PATTERNS = ["à¸", "à¹", "Ã©", "â‚¬"]


def _has_mojibake(s: str) -> bool:
    if any(c in s for c in MOJIBAKE_CHARS):
        return True
    return any(p in s for p in MOJIBAKE_PATTERNS)


@pytest.mark.current
class TestPDFEncoding:
    def test_pdf_metadata_no_mojibake(self, canonical_run_a):
        for code in ("A1", "E1", "S1", "C1", "X1"):
            data = canonical_run_a.export_responses.get(code)
            if not data:
                continue
            reader = PdfReader(io.BytesIO(data["bytes"]))
            meta_str = str(reader.metadata)
            assert not _has_mojibake(meta_str), \
                f"{code} XMP metadata has mojibake: {meta_str}"

    def test_pdf_text_layer_decodes_cleanly(self, canonical_run_a):
        for code in ("A1", "X1"):
            data = canonical_run_a.export_responses.get(code)
            if not data:
                continue
            reader = PdfReader(io.BytesIO(data["bytes"]))
            for i, page in enumerate(reader.pages):
                try:
                    text = page.extract_text()
                except Exception as e:
                    pytest.fail(f"{code} page {i} text extraction failed: {e}")
                assert not _has_mojibake(text), \
                    f"{code} page {i} text has mojibake"


@pytest.mark.current
class TestXLSXEncoding:
    def test_xlsx_cells_no_mojibake(self, canonical_run_a):
        for code in ("A3", "A4", "A5", "E2", "S2", "C2"):
            data = canonical_run_a.export_responses.get(code)
            if not data:
                continue
            wb = load_workbook(io.BytesIO(data["bytes"]), data_only=True)
            for sheet in wb.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    for cell in row:
                        if isinstance(cell, str) and _has_mojibake(cell):
                            pytest.fail(
                                f"{code} sheet={sheet.title} has mojibake: {cell!r}"
                            )


@pytest.mark.current
class TestDXFEncoding:
    def test_dxf_text_entities_valid_utf8(self, canonical_run_a):
        try:
            import ezdxf
        except ImportError:
            pytest.skip("ezdxf not installed")

        data = canonical_run_a.export_responses.get("DXF_FLOOR_PLAN") or \
               canonical_run_a.export_responses.get("A1_DXF")
        if not data:
            pytest.skip("No DXF artifact")

        try:
            doc = ezdxf.read(io.StringIO(data["bytes"].decode("utf-8")))
        except UnicodeDecodeError as e:
            pytest.fail(f"DXF is not valid UTF-8: {e}")

        msp = doc.modelspace()
        for entity in msp.query("TEXT MTEXT"):
            text = entity.dxf.text if entity.dxftype() == "TEXT" else entity.text
            assert not _has_mojibake(text), \
                f"DXF text entity has mojibake: {text!r}"
```

---

## 7. English-First Enforcement

### 7.1 New Test File: `src/backend/tests/encoding/test_english_first.py`

```python
"""English-first enforcement (per locked decision L3).

UI strings in Brief chat can be Thai (UX requirement).
Operational artifact text (PDF body, XLSX headers) is English-first.

This file checks that:
- PDF body for canonical Scenario A is primarily English
- XLSX column headers are English
- DXF layer names are English (BIM standard)
- Brief response_text uses English for engineering terms
  ("north" not "ทิศเหนือ" in test scenarios)
"""

import io
import re
import pytest
from pypdf import PdfReader
from openpyxl import load_workbook

from tests.fixtures.loader import get_scenario


THAI_CHAR_RANGE = re.compile(r"[\u0e00-\u0e7f]")


def _thai_ratio(text: str) -> float:
    """Fraction of Thai characters in text."""
    if not text:
        return 0.0
    thai_chars = len(THAI_CHAR_RANGE.findall(text))
    total = len([c for c in text if not c.isspace()])
    return thai_chars / max(1, total)


@pytest.mark.current
class TestPDFEnglishFirst:
    def test_a1_body_is_english_first(self, canonical_run_a):
        """A1 floor plan body should be mostly English (< 30% Thai)."""
        pdf_bytes = canonical_run_a.export_responses["A1"]["bytes"]
        reader = PdfReader(io.BytesIO(pdf_bytes))
        text = "\n".join(p.extract_text() or "" for p in reader.pages)
        ratio = _thai_ratio(text)
        # Allow up to 30% Thai (curated labels: room names, etc.)
        assert ratio < 0.30, (
            f"A1 PDF has {ratio:.0%} Thai content; should be English-first "
            f"(< 30% Thai). Per locked decision L3."
        )

    def test_x1_summary_is_english_first(self, canonical_run_a):
        pdf_bytes = canonical_run_a.export_responses["X1"]["bytes"]
        reader = PdfReader(io.BytesIO(pdf_bytes))
        text = "\n".join(p.extract_text() or "" for p in reader.pages)
        ratio = _thai_ratio(text)
        # X1 is owner-facing — might be more Thai. Allow up to 50%.
        assert ratio < 0.50, \
            f"X1 should still be English-first; Thai ratio {ratio:.0%}"


@pytest.mark.current
class TestXLSXEnglishHeaders:
    def test_a5_boq_headers_are_english(self, canonical_run_a):
        xlsx_bytes = canonical_run_a.export_responses["A5"]["bytes"]
        wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
        ws = wb.active

        header = None
        for row in ws.iter_rows(max_row=5, values_only=True):
            if any(c for c in row):
                header = [str(c) if c else "" for c in row]
                break

        assert header is not None
        joined = " ".join(header)
        ratio = _thai_ratio(joined)
        assert ratio < 0.20, \
            f"A5 BOQ headers have too much Thai ({ratio:.0%}); should be English"


@pytest.mark.current
class TestDXFLayersEnglish:
    def test_dxf_layer_names_english(self, canonical_run_a):
        try:
            import ezdxf
        except ImportError:
            pytest.skip()

        data = canonical_run_a.export_responses.get("DXF_FLOOR_PLAN") or \
               canonical_run_a.export_responses.get("A1_DXF")
        if not data:
            pytest.skip()

        doc = ezdxf.read(io.StringIO(data["bytes"].decode("utf-8")))
        for layer in doc.layers:
            name = layer.dxf.name
            assert _thai_ratio(name) == 0, \
                f"Layer name contains Thai: {name!r}"


@pytest.mark.current
class TestBriefResponseLanguage:
    def test_english_brief_yields_english_engineering_terms(
        self, client, user_a, project_of_a, auth_header,
    ):
        """If user submits English brief, response engineering terms should be English."""
        scenario = get_scenario("A")
        res = client.post(
            f"/api/v1/brief/projects/{project_of_a.id}/turns",
            headers=auth_header(user_a),
            json={"message": scenario.brief_en},
        )
        assert res.status_code == 200

        spec = res.json().get("spec", {}).get("spec_json", {})

        # Verify English orientation in spec
        orientation = spec.get("site", {}).get("front_orientation", {}).get("value")
        if orientation:
            assert isinstance(orientation, str)
            assert _thai_ratio(orientation) == 0, \
                f"Orientation should be English; got {orientation!r}"
            assert orientation.lower() in {
                "north", "northeast", "east", "southeast",
                "south", "southwest", "west", "northwest",
            }, f"Unexpected orientation: {orientation!r}"
```

---

## 8. PDPA Framework Checklist (L3 Foundation)

Per locked decision L12, L3 = framework + checklist. Implementation deferred.

### 8.1 PDPA Compliance Reference

```
Thailand Personal Data Protection Act (PDPA), B.E. 2562 (2019)
Full implementation requires:
- Legal review (out of scope for this handoff)
- Data Protection Officer (DPO) designation
- Privacy policy + consent management
- Cross-border transfer agreement (if any)

This handoff documents the CHECKLIST. Implementation = next phase.
```

### 8.2 New File: `src/backend/tests/governance/PDPA_CHECKLIST.md`

```markdown
# PDPA Compliance Checklist

**Status:** Framework only. Items below are documented for the next phase.

## Section 1: Data Inventory

- [ ] Identify all PII fields stored:
  - users.email
  - users.display_name
  - projects.name (may contain personal info)
  - brief_mapping_runs.message (user-submitted text)
  - conversations.messages
  - audit_logs.* (incidental PII)
- [ ] Classify each field: identifying / sensitive / both
- [ ] Document retention period per field
- [ ] Document lawful basis per field (consent / contract / legitimate interest)

## Section 2: User Rights

- [ ] Right of access: `/api/v1/me/data-export` endpoint exists?
- [ ] Right of rectification: PATCH /me works for user-editable fields?
- [ ] Right of erasure: `/api/v1/me/delete` endpoint exists?
  - Hard delete vs soft delete policy documented?
  - Audit log retention vs erasure: documented exception?
- [ ] Right of portability: data export in machine-readable JSON?
- [ ] Right of withdrawal of consent: clear UX flow?

## Section 3: Consent Management

- [ ] Sign-up flow has explicit consent checkbox
- [ ] Consent is granular (terms / marketing / analytics)
- [ ] Consent timestamp + version stored
- [ ] Consent withdrawal endpoint exists
- [ ] Re-consent prompt when policy changes

## Section 4: Cross-Border Transfer

- [ ] Identify all data flows that leave Thailand
  - LLM API calls (if hosted outside Thailand)
  - Cloud Run region
  - Backup storage region
  - CDN edges
- [ ] For each: legal basis documented?
- [ ] Standard Contractual Clauses or equivalent in place?

## Section 5: Security & Breach Notification

- [ ] Encryption at rest: documented per table?
- [ ] Encryption in transit: TLS 1.2+ enforced?
- [ ] Breach detection mechanism in place?
- [ ] Breach notification workflow (72-hour rule):
  - Detection → DPO → PDPC notification?
  - User notification template?

## Section 6: Test Coverage Required (next phase)

- [ ] `test_pdpa_data_export.py` — user can export own data
- [ ] `test_pdpa_data_erasure.py` — soft delete + hard delete workflow
- [ ] `test_pdpa_consent_versioning.py` — consent record integrity
- [ ] `test_pdpa_cross_border.py` — verify no PII in third-party logs
- [ ] `test_pdpa_breach_simulation.py` — incident response drill

## Section 7: Documentation Required (next phase)

- [ ] Privacy Policy (Thai + English)
- [ ] Terms of Service with consent clauses
- [ ] Data Processing Agreement (for B2B customers)
- [ ] Cookie Policy
- [ ] DPO contact information

## Section 8: Operational Procedures

- [ ] DPO designated
- [ ] Quarterly PDPA compliance review scheduled
- [ ] Incident response playbook current
- [ ] Staff training on PDPA basics
- [ ] PDPA-aware development checklist for engineers

---

**Owner of this checklist (next phase):** [TBD]
**Legal review required by:** [TBD]
**Next review date:** [TBD]
```

### 8.3 Smoke Test for Existence (Current Phase)

```python
# src/backend/tests/governance/test_pdpa_smoke.py

"""PDPA smoke test — verifies endpoints exist but does not validate compliance.

Full compliance testing is L3 work for the next phase.
"""

import pytest


@pytest.mark.current
class TestPDPAEndpointsExist:
    """Smoke check: PDPA-relevant endpoints respond (even if not fully implemented)."""

    def test_user_data_export_endpoint_exists(self, client, user_a, auth_header):
        res = client.get("/api/v1/me/data-export", headers=auth_header(user_a))
        # 200, 202 (async), or 501 (not implemented yet) all signal the endpoint is known
        # 404 means the route doesn't exist — actionable failure
        assert res.status_code != 404, \
            "PDPA data export endpoint missing. Required for compliance."

    def test_user_deletion_endpoint_exists(self, client, user_a, auth_header):
        res = client.delete("/api/v1/me", headers=auth_header(user_a))
        assert res.status_code != 404, \
            "PDPA right-to-erasure endpoint missing."


@pytest.mark.future
class TestPDPAFullCompliance:
    """@future: full PDPA compliance suite (L3, next phase)."""

    def test_consent_versioning(self):
        pytest.skip("@future — consent versioning not implemented")

    def test_data_export_includes_all_pii(self):
        pytest.skip("@future — full data export not implemented")

    def test_erasure_preserves_audit_log(self):
        pytest.skip("@future — erasure-with-audit workflow not implemented")

    def test_breach_notification_workflow(self):
        pytest.skip("@future — breach response not implemented")
```

---

## 9. Acceptance Criteria

```
☐ src/backend/tests/rag/test_citation_relevance.py — 8+ tests, @current pass
☐ src/backend/tests/rag/test_rag_corpus_integrity.py — 5+ tests pass
☐ src/backend/tests/rag/test_embedding_mode.py — 3+ tests pass
☐ src/backend/tests/rag/test_corpus_boundary.py — Level C tests pass
☐ src/backend/tests/encoding/test_thai_encoding.py — Thai round-trip works
☐ src/backend/tests/encoding/test_document_encoding.py — no mojibake in artifacts
☐ src/backend/tests/encoding/test_english_first.py — EN-first enforced
☐ src/backend/tests/governance/PDPA_CHECKLIST.md exists
☐ src/backend/tests/governance/test_pdpa_smoke.py — endpoint existence checks
☐ All Phase 11B + Wave 1-4 refactor tests still pass
☐ All Wave 1+2+3 (from prior refactor) tests still pass
☐ All File 02 + File 03 tests still pass
☐ Total RAG + encoding test execution < 5 min
```

---

## 10. Common Pitfalls

### 10.1 Citation Diversity Check Too Strict

```python
# WRONG — fails when corpus is small and one source legitimately dominates
unique_sources = {c.source for c in citations}
assert len(unique_sources) == len(citations), "All citations must differ"
# ⚠ For small queries on small corpus, this fails

# RIGHT — allow some clustering, just not 100% from one source
assert len(unique_sources) >= max(2, len(citations) // 3)
```

### 10.2 Searching for Thai with English Analyzer

```sql
-- WRONG — English analyzer breaks Thai tokens
SELECT * FROM bim.rag_chunks
WHERE to_tsvector('english', content) @@ to_tsquery('english', 'บ้าน');

-- RIGHT — use 'simple' or Thai analyzer
SELECT * FROM bim.rag_chunks
WHERE to_tsvector('simple', content) @@ to_tsquery('simple', 'บ้าน');
```

### 10.3 Mojibake Check on Compressed Bytes

```python
# WRONG — checks raw bytes before decode
if "\ufffd" in str(pdf_bytes):
    ...
# ⚠ Random bytes that happen to look like \ufffd produce false positives

# RIGHT — decode first, then check
text = page.extract_text() or ""
if "\ufffd" in text:
    fail()
```

### 10.4 Source Path Trace Misses Subdirectories

```python
# WRONG — only checks corpus root
assert (rag_corpus_root / src_path).exists()
# ⚠ Fails for paths like "src/RAG Knowledge/standards/วสท.md"

# RIGHT — check multiple candidate locations
candidates = [
    Path(src_path),                # absolute
    rag_corpus_root / src_path,    # relative to root
    Path("src") / src_path,        # repo-relative
]
assert any(c.exists() for c in candidates)
```

### 10.5 Cross-Tenant Test Without Real DB

```python
# WRONG — uses in-memory mocked DB; doesn't actually verify isolation
client = TestClient(mock_app)

# RIGHT — use real DB with transactions, real users
@pytest.fixture
def two_test_users(db_session):
    # Create two real DB users in same session
    ...
```

### 10.6 PDPA Checklist Treated as Test

```python
# WRONG — assert on checklist completeness
def test_pdpa_complete():
    assert all_items_checked()
# ⚠ Premature — full compliance is L3 next phase

# RIGHT — smoke test for endpoint existence
def test_pdpa_endpoint_exists():
    assert client.get(endpoint).status_code != 404
```

---

## End of File 04

```
Next file: 05_DATA_POLLUTION_AND_GOVERNANCE.md
Reason: 05 extends Level A/B from this file with full governance + chaos/DR.
```
