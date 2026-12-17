"""Canonical MEP traces and fail-closed engineer-package parity checks.

The renderers remain responsible only for presentation.  This module records
the source models they consumed and verifies that PDF, XLSX, and DXF artifacts
from one design run carry the same engineering values.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from typing import TYPE_CHECKING, Any
from zipfile import BadZipFile, ZipFile

if TYPE_CHECKING:
    from app.services.generators.electrical_models import (
        ElectricalTopologyModel,
        PanelScheduleModel,
    )
    from app.services.generators.sanitary_route_model import SanitaryRouteModel


ELECTRICAL_TRACE_SCHEMA = "scaffold.electrical_artifact_trace/1"
SANITARY_TRACE_SCHEMA = "scaffold.sanitary_artifact_trace/1"
ENGINEER_PARITY_SCHEMA = "scaffold.engineer_package_parity/1"

_ELECTRICAL_REQUIRED_FIELDS = (
    "circuit_id",
    "circuit_no",
    "description",
    "load_type",
    "load_va",
    "current_a",
    "phase",
    "poles",
    "breaker_a",
    "breaker_type",
    "wire_size_mm2",
    "conductor_count",
    "ground_wire_mm2",
    "wire_label",
    "conduit_size_mm",
    "conduit_label",
    "route_length_m",
    "voltage_drop_pct",
    "rcd_type",
    "requires_rcd",
    "ic_ka",
    "demand_factor",
    "demand_load_va",
    "source_status",
    "source_ref",
)
_SANITARY_FIXTURE_REQUIRED_FIELDS = (
    "fixture_id",
    "fixture_type",
    "room_id",
    "floor_number",
    "drain_diameter_mm",
    "supply_diameter_mm",
    "vent_diameter_mm",
    "dfu",
    "wsfu",
    "source_status",
    "source_ref",
)
_SANITARY_ROUTE_REQUIRED_FIELDS = (
    "segment_id",
    "system_class",
    "points",
    "diameter_mm",
    "direction_label",
    "material",
    "source_status",
    "source_ref",
)
_REJECTED_SOURCE_STATUSES = {"", "mock", "needs_data", "placeholder", "unknown"}


def build_electrical_artifact_trace(
    topology: ElectricalTopologyModel,
    panel: PanelScheduleModel,
) -> dict[str, Any]:
    """Return the exact electrical values shared by SLD, XLSX, and DXF."""

    topology_payload = topology.to_payload()
    panel_payload = panel.to_payload()
    topology_circuits = sorted(
        (asdict(circuit) for circuit in topology.circuits),
        key=lambda row: (int(row["circuit_no"]), str(row["circuit_id"])),
    )
    panel_circuits = sorted(
        (asdict(circuit) for circuit in panel.circuits),
        key=lambda row: (int(row["circuit_no"]), str(row["circuit_id"])),
    )
    if topology_circuits != panel_circuits:
        raise ValueError("Electrical topology and panel schedule circuits differ.")
    if topology.service_equipment != panel.service_equipment:
        raise ValueError("Electrical topology and panel schedule differ at service_equipment.")
    for field in (
        "service_type",
        "phase_count",
        "voltage_label",
        "panel_id",
        "main_breaker_a",
        "main_current_a",
        "main_current_basis",
        "connected_load_va",
        "demand_load_va",
    ):
        if not _same_value(getattr(topology, field), getattr(panel, field)):
            raise ValueError(
                f"Electrical topology and panel schedule differ at {field}."
            )

    payload: dict[str, Any] = {
        "schema": ELECTRICAL_TRACE_SCHEMA,
        "topology_model_hash": topology_payload["model_hash"],
        "panel_schedule_model_hash": panel_payload["model_hash"],
        "source_status": topology.source_status,
        "service_type": topology.service_type,
        "phase_count": topology.phase_count,
        "voltage_label": topology.voltage_label,
        "voltage_ln": panel.voltage_ln,
        "panel_id": topology.panel_id,
        "service_equipment": topology_payload["service_equipment"],
        "main_breaker_a": topology.main_breaker_a,
        "main_current_a": topology.main_current_a,
        "main_current_basis": topology.main_current_basis,
        "connected_load_va": topology.connected_load_va,
        "demand_load_va": topology.demand_load_va,
        "phase_totals_va": dict(panel.phase_totals_va),
        "phase_currents_a": dict(panel.phase_currents_a),
        "phase_demand_totals_va": dict(panel.phase_demand_totals_va),
        "phase_demand_currents_a": dict(panel.phase_demand_currents_a),
        "circuits": topology_circuits,
        "devices": topology_payload["devices"],
        "connections": topology_payload["connections"],
        "solar": topology_payload["solar"],
    }
    payload["actual_source_completeness_pct"] = _source_completeness(
        payload["circuits"],
        required_fields=_ELECTRICAL_REQUIRED_FIELDS,
    )
    payload["trace_hash"] = _semantic_hash(payload)
    return payload


def build_sanitary_artifact_trace(model: SanitaryRouteModel) -> dict[str, Any]:
    """Return the exact sanitary values shared by PDF and DXF."""

    model_payload = model.to_payload()
    payload: dict[str, Any] = {
        "schema": SANITARY_TRACE_SCHEMA,
        "route_model_hash": model_payload["model_hash"],
        "source_status": model.source_status,
        "fixtures": sorted(
            (asdict(fixture) for fixture in model.fixtures),
            key=lambda row: str(row["fixture_id"]),
        ),
        "routes": sorted(
            (asdict(segment) for segment in model.segments),
            key=lambda row: str(row["segment_id"]),
        ),
    }
    fixture_pct = _source_completeness(
        payload["fixtures"],
        required_fields=_SANITARY_FIXTURE_REQUIRED_FIELDS,
    )
    route_pct = _source_completeness(
        payload["routes"],
        required_fields=_SANITARY_ROUTE_REQUIRED_FIELDS,
    )
    total_rows = len(payload["fixtures"]) + len(payload["routes"])
    payload["actual_source_completeness_pct"] = (
        round(
            (
                fixture_pct * len(payload["fixtures"])
                + route_pct * len(payload["routes"])
            )
            / total_rows,
            2,
        )
        if total_rows
        else 0.0
    )
    payload["trace_hash"] = _semantic_hash(payload)
    return payload


def canonical_dxf_route_type(system_class: str) -> str:
    """Map route-model system classes to the canonical DXF route classes."""

    normalized = system_class.strip().lower().replace("-", "_")
    exact = {
        "supply": "supply_cold",
        "vent": "vent",
        "soil": "drainage",
        "drain": "drainage",
    }.get(normalized)
    if exact:
        return exact
    if normalized.startswith("supply"):
        return "supply_cold"
    if normalized.startswith("vent"):
        return "vent"
    if normalized.startswith(("soil", "drain", "waste")):
        return "drainage"
    return normalized


def sanitary_slope_percent(label: str | None) -> float | None:
    """Normalize slope labels to the numeric percentage stored in DXF."""

    if not label:
        return None
    ratio = re.search(r"1\s*:\s*([0-9]+(?:\.[0-9]+)?)", label)
    if ratio:
        denominator = float(ratio.group(1))
        return round(100.0 / denominator, 4) if denominator > 0 else None
    percent = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*%", label)
    return float(percent.group(1)) if percent else None


def build_engineer_package_parity(
    export_map: Mapping[str, Any],
) -> dict[str, Any]:
    """Verify exact MEP parity before an engineer package can be created."""
    return _build_parity(export_map, engineer=True)


def build_document_parity(export_map: Mapping[str, Any]) -> dict[str, Any]:
    """Verify the three MEP documents independently of the engineer bundle."""
    return _build_parity(export_map, engineer=False)


def _build_parity(export_map: Mapping[str, Any], *, engineer: bool) -> dict[str, Any]:
    """Keep full drawing proof mandatory for every engineer bundle."""
    errors: list[str] = []
    checks: list[dict[str, Any]] = []
    required_codes = ("SLD", "LOAD-SCHEDULE", "PIPE-LAYOUT") + (("FLR-PLAN-DXF",) if engineer else ())
    for code in required_codes:
        if code not in export_map:
            errors.append(f"missing export {code}")

    if errors:
        return _parity_result(errors, checks, {}, {})

    sld_trace = _require_trace(
        export_map["SLD"],
        "electrical_artifact_trace",
        ELECTRICAL_TRACE_SCHEMA,
        errors,
    )
    load_trace = _require_trace(
        export_map["LOAD-SCHEDULE"],
        "electrical_artifact_trace",
        ELECTRICAL_TRACE_SCHEMA,
        errors,
    )
    pipe_trace = _require_trace(
        export_map["PIPE-LAYOUT"],
        "sanitary_artifact_trace",
        SANITARY_TRACE_SCHEMA,
        errors,
    )
    drawing_set = _read_drawing_set_proof(export_map["FLR-PLAN-DXF"], errors) if engineer else None

    if sld_trace and load_trace:
        same_trace = sld_trace == load_trace
        checks.append(
            {
                "check": "sld_load_schedule_exact_trace",
                "pass": same_trace,
                "sld_trace_hash": sld_trace.get("trace_hash"),
                "load_trace_hash": load_trace.get("trace_hash"),
            }
        )
        if not same_trace:
            errors.append("SLD and LOAD-SCHEDULE electrical traces differ")

    if sld_trace and drawing_set:
        _compare_electrical_to_dxf(sld_trace, drawing_set, errors, checks)
    if pipe_trace and drawing_set:
        _compare_sanitary_to_dxf(pipe_trace, drawing_set, errors, checks)

    design_basis = {
        code: str(_metadata(export_map[code]).get("design_basis_hash") or "")
        for code in required_codes
    }
    basis_values = {value for value in design_basis.values() if value}
    basis_ok = len(basis_values) == 1 and all(design_basis.values())
    checks.append(
        {
            "check": "single_design_basis_hash",
            "pass": basis_ok,
            "values": design_basis,
        }
    )
    if not basis_ok:
        errors.append("required artifacts do not share one design_basis_hash")

    design_runs = {
        code: str(getattr(export_map[code], "design_run_id", "") or "")
        for code in required_codes
    }
    run_values = {value for value in design_runs.values() if value}
    run_ok = len(run_values) == 1 and all(design_runs.values())
    checks.append(
        {
            "check": "single_design_run",
            "pass": run_ok,
            "values": design_runs,
        }
    )
    if not run_ok:
        errors.append("required artifacts do not belong to one design run")

    completeness = {
        "electrical_pct": float(
            (sld_trace or {}).get("actual_source_completeness_pct") or 0.0
        ),
        "sanitary_pct": float(
            (pipe_trace or {}).get("actual_source_completeness_pct") or 0.0
        ),
    }
    completeness["overall_pct"] = round(
        (completeness["electrical_pct"] + completeness["sanitary_pct"]) / 2,
        2,
    )
    complete = all(value == 100.0 for value in completeness.values())
    checks.append(
        {
            "check": "actual_source_completeness_100_pct",
            "pass": complete,
            **completeness,
        }
    )
    if not complete:
        errors.append("MEP actual-source completeness is below 100 percent")

    documents = {
        code: _document_proof(export_map[code]) for code in required_codes
    }
    return _parity_result(errors, checks, documents, completeness)


def _verify_packaged_floor_plans(bundle: ZipFile, manifest: Mapping[str, Any]) -> list[str]:
    """Pair the standalone CAD proofs with the actual recipient PDF in memory."""
    from app.services.generators.cross_artifact_verifier import cross_artifact_verify

    names = bundle.namelist()
    if len(set(names)) != len(names):
        return ["Duplicate filenames in engineer package"]
    documents = [_mapping(x) for x in _sequence(manifest.get("documents"))]
    plans = [str(x.get("filename") or "") for x in documents if x.get("doc_code") == "FLR-PLAN-PDF"]
    if len(plans) != 1 or not plans[0].startswith("engineer/") or not plans[0].lower().endswith(".pdf"):
        return ["Expected one engineer floor-plan PDF"]
    cad_manifest = json.loads(bundle.read("engineer/dxf_manifest.json"))
    run = manifest.get("design_run_id")
    if not run or cad_manifest.get("design_run_id") != run:
        return ["Floor-plan CAD and package design runs differ"]
    floors = cad_manifest.get("floors")
    if not isinstance(floors, list) or not floors:
        return ["Missing CAD floor records"]
    drawings = {str(x.get("filename")) for x in documents if x.get("doc_code") == "FLR-PLAN-DXF"}
    files = {
        name.removeprefix("engineer/"): bundle.read(name)
        for name in names if name.startswith("engineer/proofs/")
    }
    for floor in floors:
        path = str(floor.get("dxf_file") or "")
        if path not in drawings or not path.startswith("engineer/") or not path.lower().endswith(".dxf"):
            return ["Floor drawing is not bound to the engineer manifest"]
        local = path.removeprefix("engineer/")
        floor["dxf_file"] = local
        files[local] = bundle.read(path)
    files["manifest.json"] = json.dumps(cad_manifest).encode()
    files["FLR-PLAN-PDF.pdf"] = bundle.read(plans[0])
    result = cross_artifact_verify(files)
    if result.get("verdict") != "PASS":
        return ["Floor-plan PDF and CAD evidence disagree", *map(str, result.get("errors", []))]
    return []


def verify_engineer_package_bytes(content: bytes) -> list[str]:
    """Verify hashes and parity proof from the downloaded engineer ZIP."""

    errors: list[str] = []
    try:
        with ZipFile(io.BytesIO(content)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            parity = _mapping(manifest.get("cross_artifact_parity"))
            if parity.get("schema") != ENGINEER_PARITY_SCHEMA:
                errors.append("engineer parity proof schema is missing or invalid")
                return errors
            proof_hash = str(parity.get("proof_hash") or "")
            expected_proof_hash = _semantic_hash(
                {
                    key: value
                    for key, value in parity.items()
                    if key != "proof_hash"
                }
            )
            if proof_hash != expected_proof_hash:
                errors.append("engineer parity proof hash is invalid")
            if parity.get("verdict") != "PASS":
                errors.append("engineer parity verdict is not PASS")
            if not all(
                bool(_mapping(check).get("pass"))
                for check in _sequence(parity.get("checks"))
            ):
                errors.append("one or more engineer parity checks failed")

            parity_documents = _mapping(parity.get("documents"))
            for raw_entry in _sequence(manifest.get("documents")):
                entry = _mapping(raw_entry)
                filename = str(entry.get("filename") or "")
                if not filename:
                    errors.append("package manifest entry has no filename")
                    continue
                entry_bytes = bundle.read(filename)
                if len(entry_bytes) != int(entry.get("bytes") or -1):
                    errors.append(f"package byte count mismatch: {filename}")
                if hashlib.sha256(entry_bytes).hexdigest() != str(
                    entry.get("sha256") or ""
                ):
                    errors.append(f"package hash mismatch: {filename}")

                doc_code = str(entry.get("doc_code") or "")
                parity_document = _mapping(parity_documents.get(doc_code))
                if doc_code == "FLR-PLAN-DXF":
                    expected_export_hash = str(
                        entry.get("container_sha256") or ""
                    )
                    source_filename = str(entry.get("source_filename") or "")
                    protected_entries = {
                        str(_mapping(item).get("filename") or ""): _mapping(item)
                        for item in _sequence(parity_document.get("archive_entries"))
                    }
                    protected_entry = protected_entries.get(source_filename)
                    if not protected_entry:
                        errors.append(
                            f"DXF entry is not bound to the parity proof: {filename}"
                        )
                    elif (
                        str(protected_entry.get("sha256") or "")
                        != str(entry.get("sha256") or "")
                        or int(protected_entry.get("bytes") or -1)
                        != int(entry.get("bytes") or -1)
                    ):
                        errors.append(f"DXF parity hash mismatch: {filename}")
                else:
                    expected_export_hash = str(entry.get("sha256") or "")
                if parity_document and expected_export_hash != str(
                    parity_document.get("sha256") or ""
                ):
                    errors.append(
                        f"parity export hash mismatch for {doc_code or filename}"
                    )
            if not errors:
                errors.extend(_verify_packaged_floor_plans(bundle, manifest))
    except (BadZipFile, KeyError, OSError, ValueError, TypeError, AttributeError, IndexError) as exc:
        errors.append(f"engineer package cannot be verified: {exc}")
    return errors


def _compare_electrical_to_dxf(
    trace: Mapping[str, Any],
    drawing_set: Mapping[str, Any],
    errors: list[str],
    checks: list[dict[str, Any]],
) -> None:
    expected_rows = _rows_by_id(trace.get("circuits"), "circuit_id", errors)
    devices = _sequence(_mapping(drawing_set.get("composition")).get("devices"))
    actual_rows: dict[str, list[Mapping[str, Any]]] = {}
    for raw in devices:
        row = _mapping(raw)
        circuit_id = str(row.get("circuit_id") or "")
        if circuit_id:
            actual_rows.setdefault(circuit_id, []).append(row)

    expected_ids = set(expected_rows)
    actual_ids = set(actual_rows)
    values_ok = expected_ids == actual_ids
    mismatch_ids: list[str] = []
    fields = (
        "description",
        "load_type",
        "phase",
        "poles",
        "load_va",
        "demand_factor",
        "demand_load_va",
        "current_a",
        "breaker_type",
        "breaker_a",
        "ic_ka",
        "wire_size_mm2",
        "conductor_count",
        "ground_wire_mm2",
        "wire_label",
        "conduit_label",
        "conduit_size_mm",
        "route_length_m",
        "voltage_drop_pct",
        "rcd_type",
        "requires_rcd",
    )
    for circuit_id in sorted(expected_ids & actual_ids):
        expected = expected_rows[circuit_id]
        if any(
            not all(_same_value(expected.get(field), row.get(field)) for field in fields)
            for row in actual_rows[circuit_id]
        ):
            values_ok = False
            mismatch_ids.append(circuit_id)

    checks.append(
        {
            "check": "electrical_dxf_exact_values",
            "pass": values_ok,
            "expected_count": len(expected_ids),
            "actual_count": len(actual_ids),
            "missing_ids": sorted(expected_ids - actual_ids),
            "extra_ids": sorted(actual_ids - expected_ids),
            "mismatch_ids": mismatch_ids,
            "compared_fields": list(fields),
        }
    )
    if not values_ok:
        errors.append("DXF electrical entities differ from the shared circuit trace")

    expected_topology_devices: dict[str, str] = {}
    for raw_device in _sequence(trace.get("devices")):
        device = _mapping(raw_device)
        device_id = str(device.get("device_id") or "")
        if device_id.startswith("PV-"):
            expected_topology_devices[device_id] = str(
                device.get("semantic_type") or ""
            )
    actual_topology_devices = {
        str(row.get("topology_device_id") or ""): str(
            row.get("semantic_type") or ""
        )
        for row in (_mapping(raw) for raw in devices)
        if str(row.get("topology_device_id") or "")
    }
    topology_devices_ok = (
        expected_topology_devices == actual_topology_devices
    )
    checks.append(
        {
            "check": "electrical_dxf_topology_devices",
            "pass": topology_devices_ok,
            "expected": expected_topology_devices,
            "actual": actual_topology_devices,
        }
    )
    if not topology_devices_ok:
        errors.append("DXF Solar topology devices differ from the shared SLD model")

    expected_hash = str(trace.get("topology_model_hash") or "")
    source_hashes = {
        str(_mapping(row.get("source_ref")).get("source_model_hash") or "")
        for rows in actual_rows.values()
        for row in rows
    }
    source_hash_ok = source_hashes == {expected_hash} and bool(expected_hash)
    checks.append(
        {
            "check": "electrical_dxf_source_model_hash",
            "pass": source_hash_ok,
            "expected": expected_hash,
            "actual": sorted(source_hashes),
        }
    )
    if not source_hash_ok:
        errors.append("DXF electrical source-model hash is inconsistent")

    topology_source_hashes = {
        str(_mapping(row.get("source_ref")).get("source_model_hash") or "")
        for row in (_mapping(raw) for raw in devices)
        if str(row.get("topology_device_id") or "")
    }
    topology_source_hash_ok = (
        topology_source_hashes == {expected_hash}
        if expected_topology_devices
        else not topology_source_hashes
    )
    checks.append(
        {
            "check": "electrical_dxf_topology_source_model_hash",
            "pass": topology_source_hash_ok,
            "expected": expected_hash if expected_topology_devices else None,
            "actual": sorted(topology_source_hashes),
        }
    )
    if not topology_source_hash_ok:
        errors.append("DXF Solar topology source-model hash is inconsistent")


def _compare_sanitary_to_dxf(
    trace: Mapping[str, Any],
    drawing_set: Mapping[str, Any],
    errors: list[str],
    checks: list[dict[str, Any]],
) -> None:
    composition = _mapping(drawing_set.get("composition"))
    expected_fixtures = _rows_by_id(trace.get("fixtures"), "fixture_id", errors)
    actual_fixtures = _rows_by_id(composition.get("fixtures"), "fixture_id", errors)
    fixture_fields = {
        "fixture_type": "fixture_type",
        "room_id": "room_id",
        "floor_number": "floor_number",
        "drain_diameter_mm": "drain_size_mm",
    }
    fixture_ok, fixture_mismatches = _compare_rows(
        expected_fixtures,
        actual_fixtures,
        fixture_fields,
    )
    checks.append(
        {
            "check": "sanitary_fixture_dxf_exact_values",
            "pass": fixture_ok,
            **fixture_mismatches,
        }
    )
    if not fixture_ok:
        errors.append("DXF fixtures differ from the sanitary fixture trace")

    expected_routes = _rows_by_id(trace.get("routes"), "segment_id", errors)
    actual_routes = _rows_by_id(composition.get("routes"), "source_route_id", errors)
    route_ok = set(expected_routes) == set(actual_routes)
    mismatch_ids: list[str] = []
    for route_id in sorted(set(expected_routes) & set(actual_routes)):
        expected = expected_routes[route_id]
        actual = actual_routes[route_id]
        comparisons = (
            _same_value(
                canonical_dxf_route_type(str(expected.get("system_class") or "")),
                actual.get("route_type"),
            ),
            _same_value(expected.get("diameter_mm"), actual.get("diameter_mm")),
            _same_value(
                sanitary_slope_percent(_optional_text(expected.get("slope_label"))),
                actual.get("slope_percent"),
            ),
            _same_value(expected.get("fixture_id"), actual.get("fixture_id")),
            _same_value(expected.get("floor_number"), actual.get("floor_number")),
            _same_value(
                expected.get("start_floor_number"),
                actual.get("start_floor_number"),
            ),
            _same_value(
                expected.get("end_floor_number"),
                actual.get("end_floor_number"),
            ),
        )
        if not all(comparisons):
            route_ok = False
            mismatch_ids.append(route_id)
    checks.append(
        {
            "check": "sanitary_route_dxf_exact_values",
            "pass": route_ok,
            "expected_count": len(expected_routes),
            "actual_count": len(actual_routes),
            "missing_ids": sorted(set(expected_routes) - set(actual_routes)),
            "extra_ids": sorted(set(actual_routes) - set(expected_routes)),
            "mismatch_ids": mismatch_ids,
        }
    )
    if not route_ok:
        errors.append("DXF routes differ from the sanitary route trace")

    coordinate_mismatches: list[str] = []
    for route_id in sorted(set(expected_routes) & set(actual_routes)):
        expected = expected_routes[route_id]
        points = _sequence(expected.get("points"))
        elevations = _sequence(expected.get("elevations_m"))
        vertices = _sequence(actual_routes[route_id].get("vertices"))
        if len(points) < 2 or len(vertices) != len(points) or (elevations and len(elevations) != len(points)):
            coordinate_mismatches.append(f"{route_id}.vertices: missing/mismatched ordered source vertices")
            continue
        for index, (point, vertex) in enumerate(zip(points, vertices, strict=True)):
            if not isinstance(point, (list, tuple)) or len(point) != 2 or not isinstance(vertex, Mapping):
                coordinate_mismatches.append(f"{route_id}.vertices[{index}]: malformed")
                continue
            source_xyz = [*point, elevations[index] if elevations else None]
            for axis, source_value in zip(("x_mm", "y_mm", "z_mm"), source_xyz, strict=True):
                path = f"{route_id}.vertices[{index}].{axis}"
                observed = vertex.get(axis)
                if source_value is None:
                    if observed is not None:
                        coordinate_mismatches.append(f"{path}: source missing, got {observed!r}")
                    continue
                try:
                    if observed is None:
                        raise TypeError("Missing delivered coordinate")
                    wanted, actual_value = float(source_value)*1000., float(observed)
                except (TypeError, ValueError, OverflowError):
                    coordinate_mismatches.append(f"{path}: invalid/missing numeric coordinate")
                    continue
                if (isinstance(source_value, bool) or isinstance(observed, bool)
                        or not math.isfinite(wanted) or not math.isfinite(actual_value)
                        or not math.isclose(wanted, actual_value, rel_tol=0., abs_tol=1e-6)):
                    coordinate_mismatches.append(f"{path}: expected {wanted:g}, got {observed!r}")
    coordinate_ok = set(expected_routes) == set(actual_routes) and not coordinate_mismatches
    checks.append({"check": "sanitary_route_dxf_coordinate_parity", "pass": coordinate_ok,
                   "expected_count": len(expected_routes), "actual_count": len(actual_routes),
                   "mismatch_paths": coordinate_mismatches, "tolerance_mm": 1e-6})
    if not coordinate_ok:
        errors.append("DXF ordered sanitary X/Y/Z differs from PIPE-LAYOUT source trace: "
                      + "; ".join(coordinate_mismatches))

    expected_hash = str(trace.get("route_model_hash") or "")
    source_hashes = {
        str(_mapping(row.get("source_ref")).get("source_model_hash") or "")
        for row in [*actual_fixtures.values(), *actual_routes.values()]
    }
    source_hash_ok = source_hashes == {expected_hash} and bool(expected_hash)
    checks.append(
        {
            "check": "sanitary_dxf_source_model_hash",
            "pass": source_hash_ok,
            "expected": expected_hash,
            "actual": sorted(source_hashes),
        }
    )
    if not source_hash_ok:
        errors.append("DXF sanitary source-model hash is inconsistent")


def _compare_rows(
    expected: Mapping[str, Mapping[str, Any]],
    actual: Mapping[str, Mapping[str, Any]],
    fields: Mapping[str, str],
) -> tuple[bool, dict[str, Any]]:
    expected_ids = set(expected)
    actual_ids = set(actual)
    mismatch_ids = [
        row_id
        for row_id in sorted(expected_ids & actual_ids)
        if any(
            not _same_value(expected[row_id].get(source), actual[row_id].get(target))
            for source, target in fields.items()
        )
    ]
    return not (expected_ids ^ actual_ids or mismatch_ids), {
        "expected_count": len(expected_ids),
        "actual_count": len(actual_ids),
        "missing_ids": sorted(expected_ids - actual_ids),
        "extra_ids": sorted(actual_ids - expected_ids),
        "mismatch_ids": mismatch_ids,
    }


def _read_drawing_set_proof(export: Any, errors: list[str]) -> dict[str, Any]:
    content = _content_bytes(export)
    try:
        with ZipFile(io.BytesIO(content)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            drawing = _mapping(manifest.get("drawing_set"))
            proofs = _mapping(drawing.get("proofs"))
            proof_hashes = _mapping(drawing.get("proof_hashes"))
            proof_name = str(proofs.get("model") or "")
            proof_bytes = bundle.read(proof_name)
            actual_hash = hashlib.sha256(proof_bytes).hexdigest()
            expected_hash = str(proof_hashes.get("model") or "")
            raw_model = json.loads(proof_bytes)
    except (BadZipFile, KeyError, json.JSONDecodeError, OSError) as exc:
        errors.append(f"DXF drawing-set proof cannot be read: {exc}")
        return {}

    if not isinstance(raw_model, dict):
        errors.append("DXF drawing-set proof is not a mapping")
        return {}
    model: dict[str, Any] = raw_model
    if actual_hash != expected_hash:
        errors.append("DXF drawing-set proof hash does not match its manifest")
    if str(model.get("model_hash") or "") != str(drawing.get("model_hash") or ""):
        errors.append("DXF drawing-set model hash does not match its manifest")
    return model


def _require_trace(
    export: Any,
    key: str,
    schema: str,
    errors: list[str],
) -> dict[str, Any]:
    trace = _metadata(export).get(key)
    if not isinstance(trace, dict):
        errors.append(f"{key} is missing")
        return {}
    if trace.get("schema") != schema:
        errors.append(f"{key} has unsupported schema")
        return {}
    expected_hash = _semantic_hash(
        {name: value for name, value in trace.items() if name != "trace_hash"}
    )
    if trace.get("trace_hash") != expected_hash:
        errors.append(f"{key} trace hash is invalid")
        return {}
    return trace


def _rows_by_id(
    value: Any,
    key: str,
    errors: list[str],
) -> dict[str, Mapping[str, Any]]:
    rows: dict[str, Mapping[str, Any]] = {}
    for raw in _sequence(value):
        row = _mapping(raw)
        row_id = str(row.get(key) or "")
        if not row_id:
            errors.append(f"row is missing {key}")
        elif row_id in rows:
            errors.append(f"duplicate {key} {row_id}")
        else:
            rows[row_id] = row
    return rows


def _source_completeness(
    rows: Sequence[Mapping[str, Any]],
    *,
    required_fields: Sequence[str],
) -> float:
    if not rows:
        return 0.0
    valid = sum(
        1
        for row in rows
        if all(_has_required_value(row.get(field)) for field in required_fields)
        and str(row.get("source_status") or "").strip().lower()
        not in _REJECTED_SOURCE_STATUSES
        and bool(_mapping(row.get("source_ref")).get("source_table"))
    )
    return round(valid * 100.0 / len(rows), 2)


def _has_required_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, Mapping):
        return bool(value)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return bool(value)
    return True


def _document_proof(export: Any) -> dict[str, Any]:
    content = _content_bytes(export)
    metadata = _metadata(export)
    proof: dict[str, Any] = {
        "export_id": str(getattr(export, "id", "") or ""),
        "design_run_id": str(getattr(export, "design_run_id", "") or ""),
        "format": str(getattr(export, "format", "") or ""),
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "design_basis_hash": str(metadata.get("design_basis_hash") or ""),
        "source_model_hash": str(metadata.get("source_model_hash") or ""),
    }
    if content.startswith(b"PK\x03\x04"):
        try:
            with ZipFile(io.BytesIO(content)) as archive:
                proof["archive_entries"] = [
                    {
                        "filename": name,
                        "bytes": len(entry_bytes),
                        "sha256": hashlib.sha256(entry_bytes).hexdigest(),
                    }
                    for name in sorted(archive.namelist())
                    if name.lower().endswith(".dxf")
                    for entry_bytes in (archive.read(name),)
                ]
        except (BadZipFile, KeyError, OSError):
            proof["archive_entries"] = []
    return proof


def _parity_result(
    errors: list[str],
    checks: list[dict[str, Any]],
    documents: dict[str, Any],
    completeness: dict[str, Any],
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema": ENGINEER_PARITY_SCHEMA,
        "verdict": "FAIL" if errors else "PASS",
        "errors": errors,
        "checks": checks,
        "documents": documents,
        "actual_source_completeness": completeness,
    }
    payload["proof_hash"] = _semantic_hash(payload)
    return payload


def _same_value(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return abs(float(left) - float(right)) <= 1e-6
    return str(left) == str(right)


def _metadata(export: Any) -> dict[str, Any]:
    value = getattr(export, "export_metadata", {})
    return dict(value) if isinstance(value, dict) else {}


def _content_bytes(export: Any) -> bytes:
    value = getattr(export, "content", b"")
    if isinstance(value, bytes):
        return value
    if isinstance(value, (bytearray, memoryview)):
        return bytes(value)
    return b""


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _sequence(value: Any) -> list[Any]:
    if isinstance(value, Sequence) and not isinstance(
        value,
        (str, bytes, bytearray),
    ):
        return list(value)
    return []


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _semantic_hash(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            default=str,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


__all__ = [
    "build_electrical_artifact_trace",
    "build_document_parity",
    "build_engineer_package_parity",
    "build_sanitary_artifact_trace",
    "canonical_dxf_route_type",
    "sanitary_slope_percent",
    "verify_engineer_package_bytes",
]
