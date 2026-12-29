"""Sanitary coordination from persisted Run evidence, in WCS metres."""
from __future__ import annotations

import math
import re
from typing import Any

from app.services.sanitary_fixture_profile import canonical_fixture_type, resolve_fixture_presentation


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError(f"Invalid sanitary {field}")
    return float(value)


def _keyed(rows: Any, key: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(rows, list):
        raise ValueError(f"Sanitary collection for {key} must be a list")
    for row in rows:
        value = row.get(key) if isinstance(row, dict) else None
        if not isinstance(value, str) or not value.strip() or value.strip() != value or value in result:
            raise ValueError(f"Missing or duplicate sanitary {key}: {value}")
        result[value] = row
    return result


def _route_points(route: dict[str, Any], row: dict[str, Any]) -> list[tuple[float, float, float | None]]:
    points = route.get("points")
    if not isinstance(points, list) or len(points) < 2:
        raise ValueError("Incomplete sanitary centreline")
    xyz: list[tuple[float, float, float | None]] = []
    for p in points:
        if not isinstance(p, dict):
            raise ValueError("Invalid sanitary point")
        z = p.get("z_m")
        xyz.append((_number(p.get("x_m"), "X"), _number(p.get("y_m"), "Y"),
                    None if z is None else _number(z, "Z")))
    missing = sum(p[2] is None for p in xyz)
    if missing != row["missing_z"]:
        raise ValueError("Sanitary point elevations disagree with the register")
    basis = row["length_basis"]
    if basis == "schematic_riser":
        return []
    vectors = [tuple(_number(a, "coordinate") for a in p[:2 if missing else 3]) for p in xyz]
    distances = [math.dist(a, b) for a, b in zip(vectors, vectors[1:], strict=False)]
    if any(d < 0.0001 for d in distances):
        raise ValueError("Degenerate sanitary span at IFC export precision")
    length = math.fsum(distances)
    if not math.isclose(length, row["length_m"], abs_tol=0.000501, rel_tol=0):
        raise ValueError("Sanitary length disagrees with the frozen register")
    return xyz


def sanitary_coordination(
    arch: dict[str, Any], run_id: str, spec_id: str, calc: dict[str, Any] | None,
    routes: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Use only the frozen measurement register, never regenerate routes from room defaults."""
    if not calc or not calc.get("route_measurements"):
        return {}  # Historical snapshots without a measured model.
    if (str(arch.get("design_run_id") or "") != run_id or
            (arch.get("spec_id") and str(arch["spec_id"]) != spec_id)):
        raise ValueError("Sanitary Run or spec lineage mismatch")
    register = calc["route_measurements"]
    if not isinstance(register, dict) or not re.fullmatch(r"[0-9a-f]{64}", str(register.get("model_hash", ""))):
        raise ValueError("Missing sanitary model hash")
    digest = register["model_hash"]
    floors = {f["floor_number"]: str(f["id"]) for f in arch["floors"]}
    if len(floors) != len(arch["floors"]) or len(set(floors.values())) != len(floors):
        raise ValueError("Ambiguous sanitary storey numbers")

    def storey(n: Any) -> str:
        if type(n) is not int or n not in floors:
            raise ValueError(f"Missing sanitary source storey {n}")
        return floors[n]

    rooms = {str(r["id"]): str(r["floor_id"]) for r in arch.get("rooms", [])}
    if len(rooms) != len(arch.get("rooms", [])):
        raise ValueError("Ambiguous sanitary room identity")
    fixtures = _keyed(calc.get("fixtures", []), "fixture_id")
    marks = register.get("printed_marks") or {}
    segments = _keyed(register.get("rows"), "segment_id")
    bound = "axis_binding" in register
    if (bound and register["axis_binding"] != "sha256/1") or (
        not bound and any("axis_sha256" in row for row in segments.values())
    ):
        raise ValueError("Invalid sanitary axis binding version")
    elevation_bound = "elevation_binding" in register
    if elevation_bound:
        if not bound or register["elevation_binding"] != "vertex/1":
            raise ValueError("Invalid sanitary elevation provenance version")
    elif any("elevation_evidence" in row for row in segments.values()):
        raise ValueError("Unversioned sanitary elevation provenance")
    persisted = _keyed(routes or [], "route_id")
    if set(persisted) - set(segments):
        raise ValueError("Unexpected sanitary route outside the register")
    devices: list[dict[str, Any]] = []
    for fid, f in sorted(fixtures.items()):
        sid = storey(f.get("floor_number"))
        if rooms.get(str(f.get("room_id"))) != sid:
            raise ValueError(f"Sanitary fixture {fid}: source room or floor mismatch")
        kind = canonical_fixture_type(str(f.get("fixture_type", "")))
        info = f.get("presentation")
        profile = None
        if info is not None:
            if not isinstance(info, dict) or not {"width_mm", "depth_mm", "rotation_deg"} <= info.keys():
                raise ValueError(f"Incomplete sanitary plan envelope {fid}")
            if any(info[key] is None for key in ("width_mm", "depth_mm", "rotation_deg")):
                raise ValueError(f"Empty sanitary plan envelope {fid}")
            profile = resolve_fixture_presentation(kind, f)
        devices.append({"id": fid, "floor_id": sid, "room_id": f["room_id"], "kind": kind,
                        "x_m": _number(f.get("x_m"), "X"), "y_m": _number(f.get("y_m"), "Y"),
                        "profile": profile, "status": f.get("source_status") or "needs_data"})

    pipes: list[dict[str, Any]] = []
    schematic: list[str] = []
    missing_count = 0
    plan_count = 0
    source_ids: set[str] = set()
    for key, row in sorted(segments.items()):
        if not isinstance(row.get("system"), str) or not row["system"].strip():
            raise ValueError(f"Missing sanitary system for {key}")
        basis, missing = row.get("length_basis"), row.get("missing_z")
        if type(missing) is not int or missing < 0:
            raise ValueError(f"Invalid sanitary Z count for {key}")
        if basis not in ("plan_projection_only", "schematic_riser", "source_xyz_centerline"):
            raise ValueError(f"Invalid sanitary measurement basis for {key}")
        if (basis == "source_xyz_centerline") != (missing == 0):
            raise ValueError(f"Sanitary elevation status mismatch for {key}")
        if basis != "schematic_riser" and _number(row.get("length_m"), "length") <= 0:
            raise ValueError(f"Invalid measured sanitary length for {key}")
        missing_count += missing
        plan_count += int(basis == "plan_projection_only")
        number = row.get("floor")
        first, last = row.get("from_floor"), row.get("to_floor")
        if first is not None or last is not None or basis == "schematic_riser":
            storey(first)
            storey(last)
        sid = storey(number if number is not None else first)
        if _number(row.get("diameter_mm"), "nominal diameter") <= 0:
            raise ValueError(f"Invalid nominal diameter for {key}")
        route = persisted.get(key)
        if basis == "source_xyz_centerline" and route is None:
            raise ValueError(f"Missing persisted XYZ axis for {key}")
        if bound and route is None:
            raise ValueError(f"Missing bound sanitary axis for {key}")
        pts: list[tuple[float, float, float | None]] = []
        ref: dict[str, Any] = {}
        fid_ref = None
        if route is not None:
            ref = route.get("source_ref") or {}
            if (not isinstance(ref, dict) or ref.get("source_model_hash") != digest
                    or not ref.get("source_id") or ref.get("source_table") != "bim.plumbing_segments"):
                raise ValueError(f"Sanitary route provenance mismatch for {key}")
            if not isinstance(ref["source_id"], str) or ref["source_id"] in source_ids:
                raise ValueError(f"Ambiguous persisted sanitary ID for {key}")
            source_ids.add(ref["source_id"])
            if (route.get("route_type") != row.get("system") or route.get("material") != row.get("material")
                    or _number(route.get("diameter_mm"), "diameter") != row["diameter_mm"]
                    or route.get("floor_number") != number or route.get("start_floor_number") != first
                    or route.get("end_floor_number") != last):
                raise ValueError(f"Sanitary pipe specification or storey mismatch for {key}")
            fid_ref = route.get("fixture_id") or None
            if fid_ref is not None and (fid_ref not in fixtures or
                                        fixtures[fid_ref]["floor_number"] not in (number, first, last)):
                raise ValueError(f"Invalid sanitary fixture reference for {key}")
            pts = _route_points(route, row)
            if bound:
                from app.services.mep_design_basis import sanitary_axis_digest, sanitary_elevation_evidence

                if row.get("axis_sha256") != sanitary_axis_digest(key, fid_ref, route["points"]):
                    raise ValueError(f"Sanitary axis or fixture differs from the frozen register for {key}")
                if elevation_bound:
                    evidence = sanitary_elevation_evidence(route["points"], ref.get("source_status") or "needs_data")
                    if row.get("elevation_evidence") != evidence:
                        raise ValueError(f"Sanitary elevation provenance mismatch for {key}")
        if basis == "schematic_riser":
            if first == last or row.get("length_m") is not None:
                raise ValueError(f"Invalid schematic riser {key}")
            schematic.append(key)
            continue
        pipes.append({"id": key, "floor_id": sid, "points": pts, "basis": basis,
                      **({"cross_storey": True} if first != last else {}),
                      "missing_z": missing, "length_m": row["length_m"], "dn_mm": row["diameter_mm"],
                      "system": row.get("system"), "material": row.get("material"), "slope": row.get("slope"),
                      "fixture_id": fid_ref, "source_id": ref.get("source_id"),
                      **({"mark": marks[key]} if key in marks else {}),
                      "status": ref.get("source_status") or "needs_data"})
    for field, count in (("missing_z_count", missing_count), ("plan_only_count", plan_count),
                         ("schematic_riser_count", len(schematic))):
        if type(register.get(field)) is not int or register[field] != count:
            raise ValueError(f"Sanitary register total mismatch: {field}")
    result: dict[str, Any] = {"model_hash": digest, "fixtures": devices, "pipes": pipes,
                              "schematic_ids": schematic, "missing_z": missing_count}
    if "accessory_axis_binding" in register:
        from app.services.calculators.pipe_accessories import EDITIONS, takeoff

        base = min(_number(f["level_z_m"], "floor") for f in arch["floors"])
        if (register["accessory_axis_binding"] != "source_xyz/1" or register.get("accessory_edition") not in EDITIONS
                or base != register.get("support_base_z_m") or missing_count or schematic):
            raise ValueError(f"Invalid pipe accessory basis for {run_id}")
        expected = takeoff(pipes, base, register["accessory_edition"])
        if "support_check" in register:
            from app.services.calculators.pipe_accessories import check_supports

            if check_supports(pipes, expected, base) != register["support_check"]:
                raise ValueError(f"Pipe support spacing mismatch for {run_id}")
        if expected != register.get("accessories"):
            actual = _keyed(register.get("accessories"), "id")
            targets = {p["id"]: p for p in expected}
            changed = sorted(k for k in targets.keys() | actual.keys() if targets.get(k) != actual.get(k))
            if changed or len(actual) != len(expected):
                raise ValueError(f"Pipe accessory mismatch for {run_id}: {changed[:3]}")
        result["accessories"] = expected
    if elevation_bound:
        result["elevation_evidence"] = {key: row["elevation_evidence"] for key, row in sorted(segments.items())}
    return result
