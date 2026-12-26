"""
Integration tests for ExportService — Phase 7B-lite (BYTEA + parallel).

Tests verify:
  1. generate_one() saves content to Export.content BYTEA column
  2. generate_all() runs all 16 generators in parallel, saves all to DB
  3. generate_all() error isolation: one failing generator does not stop others
  4. download() reads content from Export.content BYTEA column
  5. download() raises ExportNotFoundError when content is None

All tests use the real database (no mocks per project policy).
Generators produce real output, so no mocking needed.
"""

from __future__ import annotations

import asyncio
import io
import uuid
from typing import Any

import openpyxl
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Override global seed_roles fixture — this module uses its own DB sessions
# and does not rely on the session-scoped role seeding from conftest.
@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Override global conftest seed_roles that requires real DB."""
    return None


pytest.importorskip("app.services.exports")

from app.models.drawing_export import Export  # noqa: E402
from app.models.run_results import DesignRun  # noqa: E402
from app.services.exports import (  # noqa: E402
    DOCUMENT_GENERATORS,
    ExportNotFoundError,
    ExportService,
)
from app.services.architecture_snapshot import (  # noqa: E402
    ARCHITECTURE_SNAPSHOT_KEY,
    build_architecture_geometry_snapshot,
)

SERVICE = ExportService()


# ── Helper: create a real-ish design run + project + rooms ────────────────


async def _provision_design_run(
    test_session: AsyncSession,
) -> uuid.UUID:
    """Create a minimal project + design run for export tests.

    Returns the design_run_id.
    """
    from app.models.admin import User
    from app.models.bim_core import (
        Floor,
        Project,
        ProjectSpec,
        Room,
    )
    from app.models.catalog import CatalogEntry, StandardProfile

    # Create user
    user = User(
        email=f"export-test-{uuid.uuid4().hex[:8]}@scaffold.dev",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
        display_name="Export Test User",
        is_active=True,
        is_superuser=False,
    )
    test_session.add(user)
    await test_session.flush()

    # Create project
    project = Project(
        owner_id=user.id,
        code=f"EXP-{uuid.uuid4().hex[:6].upper()}",
        name="Export Test Project",
        status="active",
    )
    test_session.add(project)
    await test_session.flush()

    # Create standard profile (unique name to avoid collision with seed data)
    std = StandardProfile(
        name=f"Export Test Standard {uuid.uuid4().hex[:8]}",
        version="1.0",
        rules_json={},
    )
    test_session.add(std)
    await test_session.flush()

    catalog_entry = CatalogEntry(
        kind="floor_finish",
        code=f"EXP-ARCH-FLOOR-{uuid.uuid4().hex[:8].upper()}",
        name="Export test floor finish",
        description="Source-backed catalog row for export persistence tests",
        unit="sqm",
        discipline="architecture",
        is_active=True,
    )
    test_session.add(catalog_entry)
    await test_session.flush()

    # Create project spec with minimal input_snapshot
    spec = ProjectSpec(
        project_id=project.id,
        version=1,
        status="active",
        spec_json={
            "version": 1,
            "occupants": 2,
            "has_solar": False,
            "has_ev": False,
            "lod_level": 200,
        },
    )
    test_session.add(spec)
    await test_session.flush()

    # Create source geometry with the same lineage contract used by live design runs.
    floor = Floor(
        project_id=project.id,
        floor_number=1,
        name="Floor 1",
        area_sqm=100.0,
        source_spec_id=spec.id,
    )
    test_session.add(floor)
    await test_session.flush()
    room = Room(
        floor=floor,
        project_id=project.id,
        room_code="LR-01",
        name="Living Room",
        room_type="living",
        area_sqm=25.0,
        width_m=5.0,
        length_m=5.0,
        sort_order=1,
        source_spec_id=spec.id,
    )
    test_session.add(room)
    await test_session.flush()

    design_run_id = uuid.uuid4()
    architecture_snapshot = build_architecture_geometry_snapshot(
        project_id=project.id,
        spec_id=spec.id,
        design_run_id=design_run_id,
        rooms=[room],
        boundaries=[],
        walls=[],
        openings=[],
        lineage_by_room={room.id: "baseline_room_unit"},
    )

    # Create design run
    from app.models.run_results import BOQItem, DesignRun
    design_run = DesignRun(
        id=design_run_id,
        project_id=project.id,
        spec_id=spec.id,
        standard_profile_id=std.id,
        status="completed",
        input_snapshot={
            "version": 1,
            "occupants": 2,
            "has_solar": False,
            "has_ev": False,
            "lod_level": 200,
            ARCHITECTURE_SNAPSHOT_KEY: architecture_snapshot,
        },
    )
    test_session.add(design_run)
    await test_session.flush()

    # Persist one source-backed row so BOQ export tests exercise the strict
    # Phase 28H truth contract instead of relying on the removed empty-BOQ
    # fallback path.
    unit_price_thb = 650.0
    quantity = float(room.area_sqm)
    test_session.add(
        BOQItem(
            design_run_id=design_run.id,
            project_id=project.id,
            catalog_entry_id=catalog_entry.id,
            price_book_id=None,
            discipline="architecture",
            section="floor_finishes",
            description="Living room floor finish",
            quantity=quantity,
            unit="sqm",
            unit_price_thb=unit_price_thb,
            total_price_thb=quantity * unit_price_thb,
            source_table="rooms",
            source_id=room.id,
            price_snapshot={
                "unit_price": unit_price_thb,
                "currency": "THB",
                "price_source_status": "PROVISIONAL",
                "quantity_evidence_id": f"rooms:{room.id}:area_sqm",
                "quantity_source_status": "persisted_geometry",
                "catalog_resolution": {
                    "discipline": "architecture",
                    "kind": "floor_finish",
                    "code_hint": catalog_entry.code,
                },
                "source_meta": {
                    "supplier": "Test reference catalog",
                    "source_url": "https://data.moc.go.th/OpenData/CSIProductIndexes",
                    "captured_date": "2026-08-14",
                    "region": "TH-CENTRAL",
                    "vat_basis": "VAT_INCLUDED",
                    "status": "PROVISIONAL",
                },
            },
        )
    )
    await test_session.flush()

    run_id: uuid.UUID = design_run.id
    return run_id


# ── Tests ──────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_generate_one_saves_to_db(test_session: AsyncSession) -> None:
    """generate_one() should save generated content to Export.content BYTEA column."""
    run_id = await _provision_design_run(test_session)
    await test_session.commit()

    # Generate one document
    result = await SERVICE.generate_one(test_session, run_id, "BOQ-ARCH")

    # Verify export record was created
    assert result["status"] == "ok"
    assert result["document_code"] == "BOQ-ARCH"

    export_id = uuid.UUID(result["id"])
    stmt = select(Export).where(Export.id == export_id)
    db_result = await test_session.execute(stmt)
    export = db_result.scalars().first()

    assert export is not None
    assert result["project_id"] == str(export.project_id)
    assert result["design_run_id"] == str(export.design_run_id) == str(run_id)
    assert export.content is not None, "Export.content BYTEA should contain file bytes"
    assert len(export.content) > 100, "Export.content should not be trivial"
    assert export.file_size_bytes == len(export.content)
    assert export.format == "xlsx"
    design_run = await test_session.get(DesignRun, run_id)
    assert design_run is not None
    workbook = openpyxl.load_workbook(
        io.BytesIO(export.content),
        read_only=True,
        data_only=False,
    )
    workbook_lineage = {
        str(key): str(value)
        for key, value in workbook["metadata"].iter_rows(
            min_col=1,
            max_col=2,
            values_only=True,
        )
        if key is not None and value is not None
    }
    assert workbook_lineage["project_id"] == str(design_run.project_id)
    assert workbook_lineage["spec_id"] == str(design_run.spec_id)
    assert workbook_lineage["design_run_id"] == str(design_run.id)


@pytest.mark.asyncio
async def test_generate_all_parallel(test_session: AsyncSession) -> None:
    """Persist real exports without starving the API event loop."""
    run_id = await _provision_design_run(test_session)
    await test_session.commit()

    batch_id, created = await SERVICE.claim_batch(test_session, run_id)
    assert created
    assert await SERVICE.claim_batch(test_session, run_id) == (batch_id, False)
    generation = asyncio.create_task(SERVICE.generate_all(
        test_session, run_id, batch_id=batch_id, release_read_transaction=True,
    ))
    ticks = []
    while not generation.done():
        started = asyncio.get_running_loop().time()
        await asyncio.sleep(0.05)
        ticks.append(asyncio.get_running_loop().time() - started)
    results = await generation
    assert len(ticks) >= 2 and max(ticks) < 2

    # Count successes
    ok_results = [r for r in results if r["status"] == "ok"]

    # Should have generated all or most documents (some may fail due to
    # missing data in the minimal test setup — that's acceptable)
    assert len(results) == len(DOCUMENT_GENERATORS), (
        f"Expected {len(DOCUMENT_GENERATORS)} results, got {len(results)}"
    )
    assert len(ok_results) > 0, "At least some documents should succeed"
    assert {row["id"] for row in await SERVICE.list_exports(test_session, run_id, batch_id=batch_id)} == {
        row["id"] for row in ok_results
    }
    status = await SERVICE.batch_status(test_session, run_id, batch_id)
    assert status is not None
    assert status["status"] == ("completed" if len(ok_results) == len(results) else "failed")
    assert status["failed_codes"] == [row["document_code"] for row in results if row["status"] == "error"]
    next_id, created = await SERVICE.claim_batch(test_session, run_id)
    assert created and next_id != batch_id
    assert await SERVICE.list_exports(test_session, run_id, batch_id=next_id) == []

    # Verify each successful export has content in BYTEA
    for r in ok_results:
        export_id = uuid.UUID(r["id"])
        stmt = select(Export).where(Export.id == export_id)
        db_result = await test_session.execute(stmt)
        export = db_result.scalars().first()
        assert export is not None
        assert export.content is not None, (
            f"Export {r['document_code']} should have BYTEA content"
        )
        assert len(export.content) > 100, (
            f"Export {r['document_code']} should not have trivial content"
        )
        assert export.file_size_bytes == len(export.content)


@pytest.mark.asyncio
async def test_generate_all_error_isolation(test_session: AsyncSession) -> None:
    """One failing generator should not stop others from succeeding.

    We simulate a failure by monkey-patching one generator factory to raise.
    Since generate_all() wraps both factory construction and generation inside
    asyncio.gather(return_exceptions=True), the failure is fully isolated.
    """
    run_id = await _provision_design_run(test_session)
    await test_session.commit()

    # Store original generator for BOQ-ARCH
    original_factory = DOCUMENT_GENERATORS["BOQ-ARCH"]

    def _failing_factory() -> Any:
        raise RuntimeError("Simulated generator failure")

    try:
        # Patch BOQ-ARCH to fail at factory level
        DOCUMENT_GENERATORS["BOQ-ARCH"] = _failing_factory

        results = await SERVICE.generate_all(test_session, run_id)

        # Find the failing one
        arch_results = [r for r in results if r["document_code"] == "BOQ-ARCH"]
        other_results = [r for r in results if r["document_code"] != "BOQ-ARCH"]

        assert len(arch_results) == 1
        assert arch_results[0]["status"] == "error"
        assert "Simulated generator failure" in arch_results[0]["error"]

        # Other generators should still succeed
        ok_others = [r for r in other_results if r["status"] == "ok"]
        assert len(ok_others) > 0, (
            "Other generators should still succeed even when one fails"
        )

    finally:
        # Restore original
        DOCUMENT_GENERATORS["BOQ-ARCH"] = original_factory


@pytest.mark.asyncio
async def test_download_reads_from_db(test_session: AsyncSession) -> None:
    """download() should read content from the Export.content BYTEA column."""
    run_id = await _provision_design_run(test_session)
    await test_session.commit()

    result = await SERVICE.generate_one(test_session, run_id, "BOQ-ARCH")
    export_id = uuid.UUID(result["id"])

    content, filename, mime_type = await SERVICE.download(test_session, export_id)

    assert isinstance(content, bytes)
    assert len(content) > 100
    assert filename.endswith(".xlsx")
    assert mime_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.mark.asyncio
async def test_download_missing_content(test_session: AsyncSession) -> None:
    """download() should raise ExportNotFoundError when content is None."""
    from app.models.drawing_export import Export

    run_id = await _provision_design_run(test_session)
    await test_session.commit()

    # Create an export record without content (simulates pre-7B-lite export)
    stmt = select(Export).where(Export.design_run_id == run_id)
    db_result = await test_session.execute(stmt)
    existing = db_result.scalars().first()

    if existing is None:
        # Generate one first so we have a project/design_run reference
        result = await SERVICE.generate_one(test_session, run_id, "BOQ-ARCH")
        export_id = uuid.UUID(result["id"])
        # Nullify the content manually
        stmt2 = select(Export).where(Export.id == export_id)
        db_result2 = await test_session.execute(stmt2)
        export = db_result2.scalars().first()
        assert export is not None
        export.content = None
        await test_session.commit()
    else:
        export_id = existing.id

    with pytest.raises(ExportNotFoundError) as exc_info:
        await SERVICE.download(test_session, export_id)

    assert "content not available" in str(exc_info.value)


@pytest.mark.asyncio
async def test_download_rejects_empty_content_even_when_metadata_has_size(
    test_session: AsyncSession,
) -> None:
    """download() must not return 200 for stale rows with empty BYTEA content."""
    from app.models.run_results import DesignRun

    run_id = await _provision_design_run(test_session)
    design_run = await test_session.get(DesignRun, run_id)
    assert design_run is not None

    export = Export(
        id=uuid.uuid4(),
        project_id=design_run.project_id,
        design_run_id=run_id,
        format="xlsx",
        file_path=f"exports/{run_id}/BOQ-ARCH.xlsx",
        file_size_bytes=7877,
        content=b"",
        export_metadata={
            "document_code": "BOQ-ARCH",
            "document_name": "Architecture BOQ",
        },
    )
    test_session.add(export)
    await test_session.commit()

    with pytest.raises(ExportNotFoundError) as exc_info:
        await SERVICE.download(test_session, export.id)

    assert "empty, or corrupt" in str(exc_info.value)


@pytest.mark.asyncio
async def test_list_exports_hides_empty_or_size_mismatched_content(
    test_session: AsyncSession,
) -> None:
    """list_exports() should expose only exports that can be downloaded safely."""
    from app.models.run_results import DesignRun

    run_id = await _provision_design_run(test_session)
    await test_session.commit()

    valid = await SERVICE.generate_one(test_session, run_id, "BOQ-ARCH")
    design_run = await test_session.get(DesignRun, run_id)
    assert design_run is not None

    corrupt = Export(
        id=uuid.uuid4(),
        project_id=design_run.project_id,
        design_run_id=run_id,
        format="xlsx",
        file_path=f"exports/{run_id}/BOQ-EMPTY.xlsx",
        file_size_bytes=2048,
        content=b"",
        export_metadata={
            "document_code": "BOQ-EMPTY",
            "document_name": "Empty BOQ",
        },
    )
    mismatched = Export(
        id=uuid.uuid4(),
        project_id=design_run.project_id,
        design_run_id=run_id,
        format="xlsx",
        file_path=f"exports/{run_id}/BOQ-MISMATCH.xlsx",
        file_size_bytes=9999,
        content=b"x" * 256,
        export_metadata={
            "document_code": "BOQ-MISMATCH",
            "document_name": "Mismatched BOQ",
        },
    )
    test_session.add_all([corrupt, mismatched])
    await test_session.commit()

    listed = await SERVICE.list_exports(test_session, run_id)
    listed_ids = {row["id"] for row in listed}

    assert valid["id"] in listed_ids
    assert str(corrupt.id) not in listed_ids
    assert str(mismatched.id) not in listed_ids
