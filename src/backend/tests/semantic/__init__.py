"""Wave 4 Semantic Tests — content-aware artifact validation.

Tests in this package parse generated artifacts (PDF, XLSX, DXF, ZIP) and
assert that their content matches the golden brief specification.

These tests run against a real PostgreSQL database with Alembic migrations.
All assertions are content-based — no mocks, no stubs.
"""
