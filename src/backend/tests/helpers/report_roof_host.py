"""Actual existing roof/floor identity transport, not roof-bearing approval."""
from __future__ import annotations

from copy import deepcopy
from typing import Any
import uuid

from app.services.architecture_snapshot import load_architecture_geometry_snapshot
from app.services.generators.base import DXFCompositionInput


def roof_host_readback(
    architecture: dict[str, Any],
    composition: DXFCompositionInput,
    *,
    civil_method_version: str | None = None,
) -> list[dict[str, Any]]:
    before = deepcopy((architecture, composition))
    # Preserve the bound version. The loader rejects incomplete Civil V2
    # collections and must not infer a version from the fields present.
    snapshot = load_architecture_geometry_snapshot(
        {"architecture_geometry": architecture, "civil_method_version": civil_method_version},
        project_id=uuid.UUID(architecture["project_id"]), spec_id=uuid.UUID(architecture["spec_id"]),
        design_run_id=uuid.UUID(architecture["design_run_id"]))
    assert snapshot is not None and composition.roof is not None
    original = {str(row["id"]): row for row in architecture["ancillary_geometry"]["roof_planes"]}
    hydrated = {str(row.id): row for row in snapshot.ancillary_geometry["roof_planes"]}
    emitted = {str(row["id"]): row for row in composition.roof.planes}
    floors = {str(row["id"]) for row in architecture["floors"]}
    assert original and len(original) == len(architecture["ancillary_geometry"]["roof_planes"])
    assert len(hydrated) == len(snapshot.ancillary_geometry["roof_planes"])
    assert len(emitted) == len(composition.roof.planes) and set(original) == set(hydrated) == set(emitted), (
        "R16-ROOF_HOST_INVENTORY", list(original), list(hydrated), [str(row["id"]) for row in composition.roof.planes])
    rows = []
    for identity, source in original.items():
        assert "floor_id" in source
        expected = str(source["floor_id"]) if source["floor_id"] is not None else None
        assert expected is None or expected in floors, ("R16-ROOF_HOST_SOURCE_FLOOR", identity, expected)
        actual_hydrated = str(hydrated[identity].floor_id) if hydrated[identity].floor_id is not None else None
        assert actual_hydrated == expected, ("R16-ROOF_HOST_SNAPSHOT", identity, expected, actual_hydrated)
        plane = emitted[identity]
        actual = str(plane["floor_id"]) if plane.get("floor_id") is not None else None
        rows.append({"roof_id": identity, "expected_source_floor_id": expected,
                     "hydrated_floor_id": actual_hydrated, "export_field_present": "floor_id" in plane,
                     "exported_floor_id": actual,
                     "host_identity_retained": bool("floor_id" in plane and actual == expected),
                     "scope": "OWNERSHIP_FK_TRANSPORT_NOT_BEARING_OR_HOST_REGION_APPROVAL"})
    assert (architecture, composition) == before
    return rows
