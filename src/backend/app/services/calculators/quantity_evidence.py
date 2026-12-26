"""Calculator-owned BOQ quantities and independent evidence verification."""

from __future__ import annotations

import json
import math
from copy import deepcopy
from hashlib import sha256
from typing import Any

from app.services.calculators.boq_selection import floor_selection
from app.services.calculators.floor_plate_source import FloorSlabBasis, floor_slab_basis
from app.services.calculators.preliminary_boq import (
    ARCH_FORMULA, GRADE_BEAM_FORMULA, GRADE_BEAM_FORMWORK_CODE, GRADE_BEAM_FORMWORK_FORMULA, GRADE_BEAM_FORMWORK_METHOD,
    SUPPORT_CONCRETE_FORMULA, measure_grade_beam_takeoff, measure_preliminary_architecture, measure_support_concrete,
)

from app.services.calculators.evidence_contract import (
    QUANTITY_EVIDENCE_SCHEMA_V1,
    QUANTITY_EVIDENCE_SCHEMA_V2,
    finalize_evidence_manifest,
    verify_evidence_contract,
)


QUANTITY_EVIDENCE_SCHEMA = QUANTITY_EVIDENCE_SCHEMA_V2
FLOOR_FINISH_WASTE_FACTOR = 1.05
CABLE_WASTE_FACTOR = 1.10
CONDUIT_WASTE_FACTOR = 1.10
DEFAULT_SLAB_THICKNESS_M = 0.15
CIVIL_V2_CONCRETE_FORMULA = "scaffold.boq.civil-v2-net-concrete/1"
CIVIL_V2_REBAR_FORMULA = "scaffold.boq.civil-v2-rebar-mass/1"
CIVIL_V2_FORMWORK_FORMULA = "scaffold.boq.civil-v2-grade-beam-formwork/1"
CIVIL_V2_QUANTITY_PREFIX = "boq.civil_v2."
_CIVIL_V2_CONCRETE_SECTIONS = {
    "footing": ("footing_concrete", "คอนกรีตฐานราก"),
    "pedestal": ("pedestal_concrete", "คอนกรีตตอม่อ"),
    "stair": ("stair_concrete", "คอนกรีตบันไดและเสารับชานพัก"),
    "column": ("column_concrete", "คอนกรีตเสา"),
    "grade_beam": ("grade_beam_concrete", "คอนกรีตคานคอดิน"),
    "floor_beam": ("beam_concrete", "คอนกรีตคานพื้น"),
    "slab_on_ground": ("concrete", "คอนกรีตพื้นวางบนดิน"),
    "suspended_slab": ("concrete", "คอนกรีตพื้นยกระดับ"),
}


class QuantityEvidenceError(ValueError):
    """Raised when a quantity source cannot be reconciled honestly."""


def civil_v2_boq_takeoff_source(
    civil: dict[str, Any], *, include_grade_beam_formwork: bool = False,
) -> dict[str, Any] | None:
    """Select the frozen Civil V2 quantity authority when it is present."""
    bundle = _mapping(civil.get("civil_v2"))
    if "rebar_takeoff" not in bundle:
        return None
    material = _mapping(_mapping(bundle.get("profile")).get("materials"))
    return {
        "rebar_takeoff": bundle["rebar_takeoff"],
        "concrete_grade_ksc": material.get("concrete_grade_ksc"),
        **({"grade_beam_formwork": CIVIL_V2_FORMWORK_FORMULA} if include_grade_beam_formwork else {}),
    }


def _civil_v2_measurements(source: dict[str, Any]) -> dict[str, dict[str, Any]]:
    takeoff = _mapping(source.get("rebar_takeoff"))
    if takeoff.get("schema") != "scaffold.civil_v2_rebar_takeoff/1":
        raise QuantityEvidenceError("Unsupported Civil V2 BOQ takeoff schema.")
    measurements: dict[str, dict[str, Any]] = {}
    concrete_grade = _positive_float(source.get("concrete_grade_ksc"), "Civil V2 concrete grade")
    for collection, field, unit, total_field, precision in (
        ("concrete_rows", "net_volume_m3", "m3", "total_net_concrete_m3", 4),
        ("rebar_rows", "weight_kg", "kg", "total_rebar_kg", 2),
    ):
        rows = takeoff.get(collection)
        if not isinstance(rows, list) or not rows:
            raise QuantityEvidenceError(f"Civil V2 {collection} must contain measured members.")
        quantities: dict[str, list[float]] = {}
        for index, raw in enumerate(rows, start=1):
            row = _mapping(raw)
            member_id = row.get("member_id")
            if not isinstance(member_id, str) or not member_id.strip():
                raise QuantityEvidenceError(f"Civil V2 {collection} row {index} has no member ID.")
            if unit == "m3":
                category = str(row.get("category") or "")
                if category not in _CIVIL_V2_CONCRETE_SECTIONS:
                    raise QuantityEvidenceError(f"Unknown Civil V2 concrete category {category!r}.")
                section, description = _CIVIL_V2_CONCRETE_SECTIONS[category]
                evidence_id = f"{CIVIL_V2_QUANTITY_PREFIX}concrete.{category}"
                kind = "concrete"
                catalog_code = f"CIV-STRUCTURAL-CONCRETE-{concrete_grade:g}-CYLINDER"
            else:
                grade = str(row.get("grade") or "").strip().upper()
                if not grade.startswith(("SR", "SD")) or not grade[2:].isdigit():
                    raise QuantityEvidenceError(f"Unsupported Civil V2 reinforcement grade {grade!r}.")
                diameter = _positive_int(row.get("size_mm"), "Civil V2 reinforcement diameter")
                round_bar = grade.startswith("SR")
                section = "rebar_round" if round_bar else "rebar_deformed"
                bar = f"{'RB' if round_bar else 'DB'}{diameter}"
                description = f"{'เหล็กเส้นกลม' if round_bar else 'เหล็กข้ออ้อย'} {bar} {grade}"
                evidence_id = f"{CIVIL_V2_QUANTITY_PREFIX}rebar.{grade}.{diameter}"
                kind = "rebar"
                catalog_code = f"CIV-REBAR-{grade}-{bar}"
            measurement = measurements.setdefault(evidence_id, {
                "discipline": "civil", "section": section, "kind": kind,
                "catalog_code": catalog_code, "description": description, "unit": unit,
                "source_path": f"civil.civil_v2.rebar_takeoff.{collection}",
                "source_ids": [], "room_ids": [],
                "basis": "Frozen Civil V2 canonical member takeoff",
            })
            measurement["source_ids"].append(f"{member_id}:{index}")
            quantities.setdefault(evidence_id, []).append(_positive_float(row.get(field), f"{collection}.{field}"))
        for evidence_id, values in quantities.items():
            measurements[evidence_id]["quantity"] = round(math.fsum(values), precision)
        expected = _positive_float(_mapping(takeoff.get("summary")).get(total_field), total_field)
        if round(math.fsum(measurements[key]["quantity"] for key in quantities), precision) != expected:
            raise QuantityEvidenceError(f"Civil V2 {collection} does not reconcile with {total_field}.")
    if source.get("grade_beam_formwork") == CIVIL_V2_FORMWORK_FORMULA:
        evidence_id = f"{CIVIL_V2_QUANTITY_PREFIX}formwork.grade_beam"
        beams = [
            (f"{row['member_id']}:{index}", _positive_float(row["formwork_m2"], "Grade beam formwork"))
            for index, row in enumerate(takeoff["concrete_rows"], 1) if row["category"] == "grade_beam"
        ]
        if beams:
            quantity = round(math.fsum(area for _, area in beams), 4)
            if quantity != takeoff["summary"]["formwork_by_category_m2"]["grade_beam"]:
                raise QuantityEvidenceError("Civil V2 grade beam formwork does not reconcile with the takeoff.")
            measurements[evidence_id] = {
                "discipline": "civil", "section": "grade_beam_formwork", "kind": "formwork",
                "catalog_code": GRADE_BEAM_FORMWORK_CODE,
                "description": "วัสดุผิวแบบและค่าแรงทำแบบหล่อด้านข้างคานคอดิน",
                "unit": "m2", "quantity": quantity, "source_path": "civil.civil_v2.rebar_takeoff.concrete_rows",
                "source_ids": [identity for identity, _ in beams], "room_ids": [],
                "basis": "Frozen Civil V2 contact area of the two formed sides over the clear span",
            }
    return measurements


def civil_v2_boq_export_measurements(
    calc_results: dict[str, Any],
    runtime_snapshot: dict[str, Any],
    persisted_items: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Check frozen V2 data and return measured rows without a usable Run rate."""
    manifest = _mapping(_mapping(calc_results.get("boq")).get("quantity_evidence_manifest"))
    if "civil_v2_takeoff_source" not in manifest:
        return None, []
    frozen_source = _mapping(manifest["civil_v2_takeoff_source"])
    current_source = civil_v2_boq_takeoff_source(
        _mapping(calc_results.get("civil")), include_grade_beam_formwork="grade_beam_formwork" in frozen_source,
    )
    if current_source is None or manifest["civil_v2_takeoff_source"] != current_source:
        raise QuantityEvidenceError("BOQ and STR-CALC Civil V2 takeoff sources differ.")
    errors = verify_quantity_evidence_manifest(manifest)
    if errors:
        raise QuantityEvidenceError("Civil V2 export evidence is invalid: " + "; ".join(errors))
    measurements = _civil_v2_measurements(current_source)
    priced: dict[str, dict[str, Any]] = {}
    for item in persisted_items:
        evidence_id = str(item.get("quantity_evidence_id") or "")
        if evidence_id in measurements:
            if evidence_id in priced:
                raise QuantityEvidenceError(f"Duplicate priced Civil V2 item {evidence_id}.")
            priced[evidence_id] = item
        elif (
            item.get("discipline") in {"civil", "structural"}
            and (item.get("unit") in {"m3", "kg"} or item.get("section") == "grade_beam_formwork")
        ):
            raise QuantityEvidenceError("Priced legacy structural items overlap Civil V2 takeoff.")
    unpriced = {
        entry["quantity_evidence_id"]: entry
        for entry in runtime_snapshot.get("preliminary_boq_parameter_register", [])
        if isinstance(entry, dict) and entry.get("quantity_evidence_id") in measurements
        and entry.get("price_status") == "UNPRICED"
    }
    pending = []
    for evidence_id, measured in measurements.items():
        if (evidence_id in priced) == (evidence_id in unpriced):
            raise QuantityEvidenceError(f"{evidence_id} requires a single frozen pricing decision.")
        frozen = priced.get(evidence_id) or unpriced[evidence_id]
        snapshot = _mapping(frozen.get("price_snapshot"))
        source_ids = snapshot.get("quantity_source_ids") if evidence_id in priced else frozen.get("source_ids")
        catalog_code = _mapping(snapshot.get("catalog_resolution")).get("code_hint") if evidence_id in priced else frozen.get("catalog_code")
        if (
            frozen.get("quantity") != measured["quantity"] or frozen.get("unit") != measured["unit"]
            or frozen.get("section") != measured["section"] or catalog_code != measured["catalog_code"]
            or source_ids != measured["source_ids"]
        ):
            raise QuantityEvidenceError(f"Frozen price decision for {evidence_id} differs from Civil V2 takeoff.")
        if evidence_id in unpriced:
            pending.append({
                **measured, "unpriced": True, "quantity_evidence_id": evidence_id,
                "price_source_status": "UNPRICED", "price_source": frozen["finding"],
                "unit_price_thb": None, "total_price_thb": None, "trace_text": evidence_id,
            })
    return {
        "source_manifest_hash": manifest["manifest_hash"],
        "quantity_summary": current_source["rebar_takeoff"]["summary"],
        "priced_line_count": len(priced),
        "unpriced_line_count": len(pending),
    }, pending


def resolve_quantity_evidence(
    calc_results: dict[str, Any],
    runtime_snapshot: dict[str, Any],
) -> dict[str, Any]:
    """Build BOQ rows from calculation and geometry sources only."""

    architecture = _mapping(calc_results.get("architecture"))
    electrical = _mapping(calc_results.get("electrical"))
    rooms = [row for row in architecture.get("rooms", []) if isinstance(row, dict)]
    if not rooms:
        raise QuantityEvidenceError("BOQ quantity authority requires architecture rooms.")

    entries: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    room_area_inputs: list[dict[str, Any]] = []

    for index, room in enumerate(rooms, start=1):
        room_id = str(room.get("room_id") or room.get("id") or f"room-{index:03d}")
        room_name = str(room.get("name") or room_id)
        area_m2 = _positive_float(room.get("area_m2"), f"{room_id}.area_m2")
        floor_number = max(int(room.get("floor_number") or 1), 1)
        quantity = round(area_m2 * FLOOR_FINISH_WASTE_FACTOR, 2)
        evidence_id = f"boq.floor_finish.{room_id}"
        finish = floor_selection(room, runtime_snapshot)
        source_status = str(room.get("source_status") or "calculated")
        entry = _entry(
            evidence_id=evidence_id,
            formula_id="scaffold.boq.quantity-from-area/1",
            inputs={
                "measured_area_m2": area_m2,
                "catalog_code": finish["catalog_code"],
                "waste_factor": FLOOR_FINISH_WASTE_FACTOR,
                "room_id": room_id,
                "floor_number": floor_number,
            },
            outputs={"quantity": quantity, "unit": "m2"},
            source_refs=[
                {
                    "source_field": f"architecture.rooms[{room_id}].area_m2",
                    "source_status": source_status,
                }
            ],
            status=source_status,
        )
        entries.append(entry)
        items.append(
            {
                "item_id": f"BOQ-ARCH-FLOOR-{room_id}",
                "item": f"Floor finish {room_name}",
                **finish,
                "discipline": "architecture",
                "section": "floor_finish",
                "kind": "floor_finish",
                "quantity": quantity,
                "unit": "m2",
                "quantity_evidence_id": evidence_id,
                "quantity_source_status": source_status,
                "quantity_trace": {room_id: quantity},
            }
        )
        room_area_inputs.append(
            {
                "room_id": room_id,
                "area_m2": area_m2,
                "floor_number": floor_number,
            }
        )

    geometry = _mapping(runtime_snapshot.get("architecture_geometry"))
    v2_takeoff = civil_v2_boq_takeoff_source(
        _mapping(calc_results.get("civil")), include_grade_beam_formwork=True,
    )
    v2_measurements = _civil_v2_measurements(v2_takeoff) if v2_takeoff is not None else {}
    if not v2_measurements:
        inventory_scope = str(
            architecture.get("room_inventory_scope") or "per_floor_template"
        )
        floor_count = max(int(architecture.get("floor_count") or 1), 1)
        slab_rows = _slab_rows(
            room_area_inputs,
            runtime_snapshot,
            inventory_scope=inventory_scope,
            floor_count=floor_count,
        )
        slab_quantity = round(
            sum(row["area_m2"] * row["slab_thickness_m"] for row in slab_rows),
            3,
        )
        plate_basis = floor_slab_basis(geometry) if "floors" in geometry else None
        slab_formula = "scaffold.boq.concrete-volume/1"
        slab_inputs = {
            "room_slabs": slab_rows,
            "room_inventory_scope": inventory_scope,
            "floor_count": floor_count,
        }
        slab_refs = [
            {"source_field": "architecture.rooms[*].area_m2"},
            {"source_field": "architecture_geometry.floors[*].slab_thickness_m"},
        ]
        slab_status = _slab_source_status(runtime_snapshot)
        if plate_basis is not None:
            slab_quantity = round(sum(row["net_area_m2"] * row["slab_thickness_m"] for row in plate_basis), 3)
            slab_formula = "scaffold.boq.concrete-volume/2"
            slab_inputs = {"architecture_geometry": deepcopy(geometry),
                "trace_allocation_rule": "floor-volume-proportional-room-source-area/1"}
            slab_refs = [{"source_field": "architecture_geometry.floors[*].floor_plate_source|slab_thickness_m"}]
            slab_status = "derived_preliminary"
        slab_evidence_id = "boq.concrete.floor_slab"
        entries.append(
            _entry(
                evidence_id=slab_evidence_id,
                formula_id=slab_formula,
                inputs=slab_inputs,
                outputs={"quantity": slab_quantity, "unit": "m3"},
                source_refs=slab_refs,
                status=slab_status,
            )
        )
        slab_trace: dict[str, float] = {}
        for row in slab_rows:
            room_id = row["room_id"]
            room_volume = row["area_m2"] * row["slab_thickness_m"]
            slab_trace[room_id] = round(
                slab_trace.get(room_id, 0.0) + room_volume,
                3,
            )
        if plate_basis is not None:
            # Room traces are attribution only;physical volume remains floor-owned.
            slab_trace = _plate_room_allocation(plate_basis, geometry, slab_quantity)
        items.append(
            {
                "item_id": "BOQ-CONC-FLOOR-SLAB",
                "item": "Concrete floor slab",
                "description": "Concrete floor slab",
                "discipline": "civil",
                "section": "concrete",
                "kind": "concrete",
                "catalog_code": "CIV-CONCRETE-FLOOR-SLAB",
                "quantity": slab_quantity,
                "unit": "m3",
                "quantity_evidence_id": slab_evidence_id,
                "quantity_source_status": slab_status,
                "quantity_trace": slab_trace,
            }
        )

    circuits = [row for row in electrical.get("circuits", []) if isinstance(row, dict)]
    for index, circuit in enumerate(circuits, start=1):
        circuit_id = str(circuit.get("circuit_id") or f"C-{index:02d}")
        route_length = _optional_positive_float(circuit.get("route_length_m"))
        if route_length is None:
            warnings.append(
                f"NEEDS_DATA: electrical.circuits[{circuit_id}].route_length_m"
            )
            continue
        conductor_count = _positive_int(
            circuit.get("conductor_count"),
            f"{circuit_id}.conductor_count",
        )
        branch = circuit.get("branch_route")
        if branch is not None:
            from app.services.calculators.branch_route import segment_totals

            if (branch.get("schema") != "scaffold.branch_route/1" or branch["circuit_id"] != circuit_id
                    or branch["ticks_per_m"] != 10_000 or not branch["segments"]
                    or abs(branch["longest_m"] - route_length) > .005001
                    or branch["longest_m"] != max(branch["path_lengths_m"].values())
                    or segment_totals(branch["segments"]) != (
                        branch["conduit_m"], branch["wire_m"], branch["peak_conductors"])):
                raise QuantityEvidenceError(f"{circuit_id}: inconsistent branch takeoff")
        elif (circuit.get("source_ref") or {}).get("route_basis") == "scaffold.branch_route/1":
            raise QuantityEvidenceError(f"{circuit_id}: missing branch takeoff")
        route_field = "branch_route" if branch else "route_length_m"
        wire_length = branch["wire_m"] if branch else route_length * conductor_count
        quantity = round(wire_length * CABLE_WASTE_FACTOR, 2)
        evidence_id = f"boq.electrical.cable.{circuit_id}"
        room_ids = [str(value) for value in circuit.get("room_ids", []) if value]
        route_status = str(circuit.get("route_source_status") or "needs_data")
        entries.append(
            _entry(
                evidence_id=evidence_id,
                formula_id="scaffold.boq.wire-route-length/2" if branch else "scaffold.boq.wire-route-length/1",
                inputs={
                    "circuit_id": circuit_id,
                    **({"segments": branch["segments"]} if branch else {"route_length_m": route_length}),
                    "conductor_count": conductor_count,
                    "waste_factor": CABLE_WASTE_FACTOR,
                },
                outputs={"quantity": quantity, "unit": "m"},
                source_refs=[
                    {
                        "source_field": (
                            f"electrical.circuits[{circuit_id}].{route_field}"
                        ),
                        "source_status": route_status,
                    }
                ],
                status=route_status,
            )
        )
        wire_mm2 = _positive_float(circuit.get("wire_mm2"), f"{circuit_id}.wire_mm2")
        items.append(
            {
                "item_id": f"BOQ-ELEC-CABLE-{circuit_id}",
                "item": f"Cable {circuit_id}",
                "description": (
                    f"Cable {circuit_id} - {circuit.get('name') or 'branch'} - "
                    f"{conductor_count}C x {wire_mm2:g} mm2"
                ),
                "discipline": "electrical",
                "section": "wiring",
                "kind": "cable",
                "catalog_code": f"ELEC-CABLE-THW-{wire_mm2:g}MM2",
                "quantity": quantity,
                "unit": "m",
                "quantity_evidence_id": evidence_id,
                "quantity_source_status": route_status,
                "quantity_trace": _distributed_trace(room_ids, quantity),
            }
        )

        conduit_size_mm = _positive_float(
            circuit.get("conduit_size_mm"),
            f"{circuit_id}.conduit_size_mm",
        )
        conduit_length = branch["conduit_m"] if branch else route_length
        conduit_quantity = round(conduit_length * CONDUIT_WASTE_FACTOR, 2)
        conduit_evidence_id = f"boq.electrical.conduit.{circuit_id}"
        entries.append(
            _entry(
                evidence_id=conduit_evidence_id,
                formula_id="scaffold.boq.conduit-route-length/2" if branch else "scaffold.boq.conduit-route-length/1",
                inputs={
                    "circuit_id": circuit_id,
                    **({"segments": branch["segments"]} if branch else {"route_length_m": route_length}),
                    "waste_factor": CONDUIT_WASTE_FACTOR,
                },
                outputs={"quantity": conduit_quantity, "unit": "m"},
                source_refs=[
                    {
                        "source_field": (
                            f"electrical.circuits[{circuit_id}].{route_field}"
                        ),
                        "source_status": route_status,
                    },
                    {
                        "source_field": (
                            f"electrical.circuits[{circuit_id}].conduit_size_mm"
                        ),
                        "source_status": route_status,
                    },
                ],
                status=route_status,
            )
        )
        items.append(
            {
                "item_id": f"BOQ-ELEC-CONDUIT-{circuit_id}",
                "item": f"Conduit {circuit_id}",
                "description": (
                    f"PVC conduit {conduit_size_mm:g} mm for {circuit_id}"
                ),
                "discipline": "electrical",
                "section": "conduit",
                "kind": "conduit",
                "catalog_code": f"ELEC-CONDUIT-PVC-{conduit_size_mm:g}MM",
                "quantity": conduit_quantity,
                "unit": "m",
                "quantity_evidence_id": conduit_evidence_id,
                "quantity_source_status": route_status,
                "quantity_trace": _distributed_trace(room_ids, conduit_quantity),
            }
        )

    # The discipline calculator owns equipment, protection, openings, fixtures,
    # and Solar inventory. Attach independent evidence without replacing those
    # rows with a second, incomplete BOQ implementation.
    authoritative_boq = _mapping(calc_results.get("boq"))
    for index, raw_item in enumerate(authoritative_boq.get("items", []), start=1):
        if not isinstance(raw_item, dict):
            raise QuantityEvidenceError(
                f"BOQ calculator item {index} must be a mapping."
            )
        if str(raw_item.get("kind") or "") in {"floor_finish", "concrete"}:
            continue
        if v2_measurements and raw_item.get("section") in {"rebar_round", "rebar_deformed", "grade_beam_formwork"}:
            continue
        quantity = _positive_float(
            raw_item.get("quantity"),
            f"boq.items[{index}].quantity",
        )
        unit = str(raw_item.get("unit") or "").strip()
        if not unit:
            raise QuantityEvidenceError(f"boq.items[{index}].unit is required.")
        discipline = str(raw_item.get("discipline") or "").strip().lower()
        kind = str(raw_item.get("kind") or "general").strip().lower()
        catalog_code = str(raw_item.get("catalog_code") or "").strip()
        if not discipline or not catalog_code:
            raise QuantityEvidenceError(
                f"boq.items[{index}] requires discipline and catalog_code."
            )
        evidence_id = str(
            raw_item.get("quantity_evidence_id")
            or f"boq.{discipline}.{kind}.{index:03d}"
        )
        source_refs = raw_item.get("quantity_source_refs")
        if not isinstance(source_refs, list) or not source_refs:
            raise QuantityEvidenceError(
                f"boq.items[{index}] requires quantity_source_refs."
            )
        source_status = str(
            raw_item.get("quantity_source_status") or "needs_data"
        )
        entries.append(
            _entry(
                evidence_id=evidence_id,
                formula_id="scaffold.boq.authoritative-quantity/1",
                inputs={
                    "quantity": quantity,
                    "unit": unit,
                    "catalog_code": catalog_code,
                },
                outputs={"quantity": quantity, "unit": unit},
                source_refs=[dict(ref) for ref in source_refs if isinstance(ref, dict)],
                status=source_status,
            )
        )
        item = deepcopy(raw_item)
        item["item_id"] = str(
            item.get("item_id") or f"BOQ-{discipline.upper()}-{kind.upper()}-{index:03d}"
        )
        item["quantity"] = quantity
        item["unit"] = unit
        item["quantity_evidence_id"] = evidence_id
        item["quantity_source_status"] = source_status
        items.append(item)

    architecture_source: dict[str, Any] = {}
    grade_beam_source: dict[str, Any] = {}
    architecture_measurements = {}
    grade_beam_measurements: dict[str, dict[str, Any]] = {}
    grade_beam_formwork: dict[str, dict[str, Any]] = {}
    support_concrete = {}
    if runtime_snapshot.get("wall_datum_policy") and geometry:
        finishes = _mapping(runtime_snapshot.get("architecture")).get("ceiling_finishes", [])
        if not isinstance(finishes, list):
            raise QuantityEvidenceError("Invalid frozen ceiling finish inventory.")
        architecture_measurements = measure_preliminary_architecture(geometry, finishes)
        if architecture_measurements:
            architecture_source = {
                "architecture_geometry": {key: geometry[key] for key in (
                    "schema", "project_id", "spec_id", "design_run_id", "floors", "rooms", "boundaries", "walls", "openings",
                )},
                "ceiling_finishes": finishes,
            }
            if "wall_head_assemblies" in geometry:
                for key in ("wall_head_assemblies", "wall_datum_basis"):
                    architecture_source["architecture_geometry"][key] = geometry[key]
        if "grade_beam_design" in geometry and not v2_measurements:
            profile = _mapping(_mapping(calc_results.get("civil")).get("calculation_profile"))
            grade_beam_measurements, grade_beam_formwork = measure_grade_beam_takeoff(
                geometry, profile, formwork_method=GRADE_BEAM_FORMWORK_METHOD,
            )
            if grade_beam_measurements:
                grade_beam_source = {"architecture_geometry": {key: geometry[key] for key in (
                    "project_id", "spec_id", "design_run_id", "floors", "walls", "grade_beam_design",
                )}, "calculation_profile": profile, "formwork_method": GRADE_BEAM_FORMWORK_METHOD}
                grade_beam_source["architecture_geometry"]["ancillary_geometry"] = {key: geometry["ancillary_geometry"][key]
                    for key in ("columns", "footings", "grade_beams")}
                support_concrete = measure_support_concrete(geometry, profile)
                if support_concrete:
                    grade_beam_source["support_concrete_method"] = SUPPORT_CONCRETE_FORMULA
    for formula, measurements in (
        (ARCH_FORMULA, architecture_measurements), (GRADE_BEAM_FORMULA, grade_beam_measurements),
        (GRADE_BEAM_FORMWORK_FORMULA, grade_beam_formwork),
        (SUPPORT_CONCRETE_FORMULA, support_concrete),
        (CIVIL_V2_CONCRETE_FORMULA, {key: value for key, value in v2_measurements.items() if value["unit"] == "m3"}),
        (CIVIL_V2_REBAR_FORMULA, {key: value for key, value in v2_measurements.items() if value["unit"] == "kg"}),
        (CIVIL_V2_FORMWORK_FORMULA, {key: value for key, value in v2_measurements.items() if value["unit"] == "m2"}),
    ):
        for evidence_id, row in measurements.items():
            quantity = row["quantity"]
            entries.append(_entry(
                evidence_id=evidence_id, formula_id=formula, inputs={"measurement_id": evidence_id},
                outputs={"quantity": quantity, "unit": row["unit"]},
                source_refs=[{"source_field": row["source_path"], "source_ids": row["source_ids"]}],
                status="derived_preliminary",
            ))
            items.append({
                "item_id": evidence_id, "discipline": row.get("discipline", "architecture"), "section": row["section"],
                "kind": row["kind"], "catalog_code": row["catalog_code"], "description": row["description"],
                "quantity": quantity, "unit": row["unit"], "quantity_evidence_id": evidence_id,
                "quantity_source_ids": row["source_ids"], "quantity_source_status": "derived_preliminary",
                "quantity_basis": row["basis"],
                **({"solid_takeoff": row["solid_takeoff"]} if "solid_takeoff" in row else {}),
                "quantity_trace": _distributed_trace(row["room_ids"], quantity),
            })

    manifest = finalize_evidence_manifest({
        "schema": QUANTITY_EVIDENCE_SCHEMA,
        "discipline": "boq",
        "design_basis_hash": str(
            _mapping(runtime_snapshot.get("mep_design_basis")).get(
                "design_basis_hash", ""
            )
        ),
        "entries": entries,
        "items": [
            {
                key: item.get(key)
                for key in (
                    "item_id",
                    "discipline",
                    "section",
                    "kind",
                    "catalog_code",
                    "quantity",
                    "unit",
                    "quantity_evidence_id",
                )
            } | ({"quantity_source_ids": item["quantity_source_ids"]} if "quantity_source_ids" in item else {})
            for item in items
        ],
        "warnings": warnings,
        **({"preliminary_architecture_source": architecture_source} if architecture_source else {}),
        **({"preliminary_grade_beam_source": grade_beam_source} if grade_beam_source else {}),
        **({"civil_v2_takeoff_source": deepcopy(v2_takeoff)} if v2_takeoff is not None else {}),
    }, schema=QUANTITY_EVIDENCE_SCHEMA)
    verification_errors = verify_quantity_evidence_manifest(manifest)
    if verification_errors:
        raise QuantityEvidenceError(
            "Quantity evidence failed verification: "
            + "; ".join(verification_errors)
        )
    return {
        "items": items,
        "item_count": len(items),
        "warnings": warnings,
        "source_status": "needs_data" if warnings else "calculated",
        "quantity_evidence_manifest": manifest,
    }


def _verify_quantity_sources(
    entries: list[Any], items: list[Any], errors: list[str],
) -> None:
    """Check version 2 source identities independently of the manifest digest."""
    projected: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        item_id = item.get("item_id")
        if not isinstance(item_id, str) or not item_id.strip() or item_id in seen:
            errors.append(f"duplicate or missing BOQ item_id {item_id!r}")
        else:
            seen.add(item_id)
        projected[str(item.get("quantity_evidence_id"))] = item

    routes: dict[str, dict[str, Any]] = {}
    factors = {
        "scaffold.boq.quantity-from-area/1": FLOOR_FINISH_WASTE_FACTOR,
        "scaffold.boq.wire-route-length/1": CABLE_WASTE_FACTOR,
        "scaffold.boq.conduit-route-length/1": CONDUIT_WASTE_FACTOR,
        "scaffold.boq.wire-route-length/2": CABLE_WASTE_FACTOR,
        "scaffold.boq.conduit-route-length/2": CONDUIT_WASTE_FACTOR,
    }
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        key = str(entry.get("evidence_id"))
        formula = str(entry.get("formula_id"))
        inputs = _mapping(entry.get("inputs"))
        unit = _mapping(entry.get("outputs")).get("unit")
        line = projected.get(key, {})
        if formula == "scaffold.boq.authoritative-quantity/1":
            if not inputs.get("catalog_code") or line.get("catalog_code") != inputs["catalog_code"]:
                errors.append(f"{key} catalog code differs from the source")
            if inputs.get("unit") != unit:
                errors.append(f"{key} unit differs from the source")
            continue
        if formula in ("scaffold.boq.concrete-volume/1", "scaffold.boq.concrete-volume/2"):
            if unit != "m3":
                errors.append(f"{key} concrete volume requires m3")
            continue
        if formula not in factors:
            continue
        if inputs.get("waste_factor") != factors[formula]:
            errors.append(f"{key} waste factor differs from the formula")
        if formula == "scaffold.boq.quantity-from-area/1":
            room = inputs.get("room_id")
            fields = [f"architecture.rooms[{room}].area_m2"]
            if not room or key != f"boq.floor_finish.{room}" or unit != "m2":
                errors.append(f"{key} floor finish identity or unit mismatch")
            # Older frozen quantities predate the selection field.
            if "catalog_code" in inputs and inputs["catalog_code"] != line.get("catalog_code"):
                errors.append(f"{key} floor catalog code differs from the source")
        else:
            circuit = str(inputs.get("circuit_id") or "")
            kind = "cable" if formula.startswith("scaffold.boq.wire-route-length/") else "conduit"
            if (not circuit or key != f"boq.electrical.{kind}.{circuit}"
                    or line.get("kind") != kind or unit != "m"):
                errors.append(f"{key} route identity or unit mismatch")
            field = "branch_route" if formula.endswith("/2") else "route_length_m"
            fields = [f"electrical.circuits[{circuit}].{field}"]
            if kind == "conduit":
                fields.append(f"electrical.circuits[{circuit}].conduit_size_mm")
            routes.setdefault(circuit, {})[kind] = inputs.get("segments" if field == "branch_route" else field)
        refs = entry.get("source_refs")
        if not isinstance(refs, list) or [_mapping(ref).get("source_field") for ref in refs] != fields:
            errors.append(f"{key} source references do not match the measured input")
    for circuit, pair in routes.items():
        if pair.keys() != {"cable", "conduit"} or pair["cable"] != pair["conduit"]:
            errors.append(f"{circuit} cable and conduit must share the same measured route")


def verify_quantity_evidence_manifest(manifest: dict[str, Any]) -> list[str]:
    """Recompute every quantity and compare it with the item projection."""

    errors: list[str] = []
    schema = manifest.get("schema")
    if schema not in {QUANTITY_EVIDENCE_SCHEMA, QUANTITY_EVIDENCE_SCHEMA_V1}:
        errors.append("manifest schema is invalid")
    if manifest.get("discipline") != "boq":
        errors.append("manifest discipline is invalid")
    entries = manifest.get("entries")
    items = manifest.get("items")
    if not isinstance(entries, list):
        return ["manifest entries must be a list"]
    if not isinstance(items, list):
        return ["manifest items must be a list"]
    if schema == QUANTITY_EVIDENCE_SCHEMA:
        _verify_quantity_sources(entries, items, errors)

    quantities: dict[str, tuple[float, str]] = {}
    preliminary = {}
    if "preliminary_architecture_source" in manifest:
        source = _mapping(manifest["preliminary_architecture_source"])
        try:
            preliminary = measure_preliminary_architecture(source["architecture_geometry"], source["ceiling_finishes"])
        except (KeyError, ValueError, TypeError) as error:
            errors.append(f"preliminary architecture source is invalid: {error}")
    grade_beams: dict[str, dict[str, Any]] = {}
    formwork: dict[str, dict[str, Any]] = {}
    supports = {}
    if "preliminary_grade_beam_source" in manifest:
        source = _mapping(manifest["preliminary_grade_beam_source"])
        try:
            grade_beams, formwork = measure_grade_beam_takeoff(
                source["architecture_geometry"], source["calculation_profile"],
                formwork_method=source.get("formwork_method"),
            )
            if "support_concrete_method" in source:
                if source["support_concrete_method"] != SUPPORT_CONCRETE_FORMULA:
                    raise ValueError("Unknown support concrete method")
                supports = measure_support_concrete(source["architecture_geometry"], source["calculation_profile"])
        except (KeyError, ValueError, TypeError) as error:
            errors.append(f"preliminary grade beam source is invalid: {error}")
    v2_measurements = {}
    if "civil_v2_takeoff_source" in manifest:
        try:
            v2_measurements = _civil_v2_measurements(_mapping(manifest["civil_v2_takeoff_source"]))
        except (KeyError, ValueError, TypeError) as error:
            errors.append(f"Civil V2 BOQ takeoff source is invalid: {error}")
    preliminary_by_formula = {
        ARCH_FORMULA: preliminary, GRADE_BEAM_FORMULA: grade_beams, GRADE_BEAM_FORMWORK_FORMULA: formwork,
        SUPPORT_CONCRETE_FORMULA: supports,
        CIVIL_V2_CONCRETE_FORMULA: {key: value for key, value in v2_measurements.items() if value["unit"] == "m3"},
        CIVIL_V2_REBAR_FORMULA: {key: value for key, value in v2_measurements.items() if value["unit"] == "kg"},
        CIVIL_V2_FORMWORK_FORMULA: {key: value for key, value in v2_measurements.items() if value["unit"] == "m2"},
    }
    preliminary_measurements = preliminary | grade_beams | formwork | supports | v2_measurements
    for raw_entry in entries:
        if not isinstance(raw_entry, dict):
            errors.append("quantity entry is invalid")
            continue
        evidence_id = str(raw_entry.get("evidence_id") or "")
        if not evidence_id or evidence_id in quantities:
            errors.append(f"duplicate or missing evidence_id {evidence_id!r}")
            continue
        inputs = raw_entry.get("inputs")
        outputs = raw_entry.get("outputs")
        if not isinstance(inputs, dict) or not isinstance(outputs, dict):
            errors.append(f"{evidence_id} inputs/outputs are invalid")
            continue
        formula_id = str(raw_entry.get("formula_id") or "")
        if formula_id in preliminary_by_formula:
            measurement = preliminary_by_formula[formula_id].get(evidence_id)
            if measurement is None or inputs.get("measurement_id") != evidence_id:
                errors.append(f"{evidence_id} has no verified source quantity")
                continue
            expected = measurement["quantity"]
            if raw_entry.get("source_refs") != [
                {"source_field": measurement["source_path"], "source_ids": measurement["source_ids"]}
            ] or outputs.get("unit") != measurement["unit"]:
                errors.append(f"{evidence_id} source or unit does not reconcile")
        else:
            expected = _oracle_quantity(formula_id, inputs, evidence_id, errors)
        actual = _oracle_float(outputs.get("quantity"), evidence_id, errors)
        unit = str(outputs.get("unit") or "")
        if evidence_id in v2_measurements:
            quantity_mismatch = actual != expected
        elif formula_id in preliminary_by_formula:
            quantity_mismatch = round(actual, 3) != round(expected, 3)
        elif schema == QUANTITY_EVIDENCE_SCHEMA:
            # The oracle already applied the registered rounding profile.
            quantity_mismatch = actual != expected
        else:
            quantity_mismatch = abs(actual - expected) > 0.011
        if quantity_mismatch:
            errors.append(f"{evidence_id} quantity does not reconcile")
        if not unit:
            errors.append(f"{evidence_id} unit is missing")
        quantities[evidence_id] = (actual, unit)

    projected_ids: set[str] = set()
    for raw_item in items:
        if not isinstance(raw_item, dict):
            errors.append("quantity item projection is invalid")
            continue
        evidence_id = str(raw_item.get("quantity_evidence_id") or "")
        if evidence_id in projected_ids:
            errors.append(f"duplicate item evidence link {evidence_id}")
        projected_ids.add(evidence_id)
        if evidence_id not in quantities:
            errors.append(f"item evidence link {evidence_id!r} is missing")
            continue
        expected_quantity, expected_unit = quantities[evidence_id]
        actual_quantity = _oracle_float(
            raw_item.get("quantity"), f"item.{evidence_id}", errors
        )
        if schema == QUANTITY_EVIDENCE_SCHEMA or evidence_id in v2_measurements:
            item_mismatch = actual_quantity != expected_quantity
        elif evidence_id in preliminary_measurements:
            item_mismatch = round(actual_quantity, 3) != round(expected_quantity, 3)
        else:
            item_mismatch = abs(actual_quantity - expected_quantity) > 0.011
        if item_mismatch:
            errors.append(f"item {evidence_id} quantity does not reconcile")
        if str(raw_item.get("unit") or "") != expected_unit:
            errors.append(f"item {evidence_id} unit does not reconcile")
        if evidence_id in preliminary_measurements:
            measurement = preliminary_measurements[evidence_id]
            if (raw_item.get("quantity_source_ids") != measurement["source_ids"]
                    or raw_item.get("catalog_code") != measurement["catalog_code"]
                    or raw_item.get("kind") != measurement["kind"]
                    or raw_item.get("section") != measurement["section"]):
                errors.append(f"item {evidence_id} {raw_item.get('discipline')} lineage or catalog selection differs")
    if projected_ids != set(quantities):
        errors.append("quantity entries and item projections do not match")
    if not set(preliminary_measurements).issubset(projected_ids):
        errors.append("preliminary source quantities are missing from the item projection")
    if v2_measurements and any(legacy in projected_ids for legacy in (
        "boq.concrete.floor_slab", *grade_beams, *formwork, *supports,
    )):
        errors.append("Civil V2 quantities overlap legacy structural quantities")

    stable = deepcopy(manifest)
    recorded_hash = str(stable.pop("manifest_hash", ""))
    if recorded_hash != _hash_payload(stable):
        errors.append("manifest_hash does not match payload")
    if schema == QUANTITY_EVIDENCE_SCHEMA:
        errors.extend(
            verify_evidence_contract(
                manifest,
                accepted_schemas={QUANTITY_EVIDENCE_SCHEMA},
            )
        )
    return errors


def _oracle_quantity(
    formula_id: str,
    inputs: dict[str, Any],
    evidence_id: str,
    errors: list[str],
) -> float:
    if formula_id == "scaffold.boq.concrete-volume/2":
        try:
            basis = floor_slab_basis(_mapping(inputs.get("architecture_geometry")))
            if basis is None:
                raise ValueError("validated floor profiles are missing")
        except ValueError as error:
            errors.append(f"{evidence_id} {error}")
            return 0.0
        if inputs.get("trace_allocation_rule") != "floor-volume-proportional-room-source-area/1":
            errors.append(f"{evidence_id} room attribution rule is invalid")
        return round(sum(row["net_area_m2"] * row["slab_thickness_m"] for row in basis), 3)
    if formula_id == "scaffold.boq.quantity-from-area/1":
        area = _oracle_float(inputs.get("measured_area_m2"), evidence_id, errors)
        waste = _oracle_float(inputs.get("waste_factor"), evidence_id, errors)
        return round(area * waste, 2)
    if formula_id in {"scaffold.boq.wire-route-length/2", "scaffold.boq.conduit-route-length/2"}:
        from app.services.calculators.branch_route import segment_totals

        try:
            conduit, wire, peak = segment_totals(inputs["segments"])
            if not peak or (formula_id == "scaffold.boq.wire-route-length/2"
                            and not 3 <= inputs["conductor_count"] <= peak):
                raise ValueError("Invalid conductor count")
        except (KeyError, TypeError, AttributeError, ValueError):
            errors.append(f"{evidence_id} invalid measured branch")
            return 0.
        waste = _oracle_float(inputs.get("waste_factor"), evidence_id, errors)
        return round((wire if formula_id == "scaffold.boq.wire-route-length/2" else conduit) * waste, 2)
    if formula_id == "scaffold.boq.wire-route-length/1":
        route = _oracle_float(inputs.get("route_length_m"), evidence_id, errors)
        count = _oracle_float(inputs.get("conductor_count"), evidence_id, errors)
        waste = _oracle_float(inputs.get("waste_factor"), evidence_id, errors)
        if not count.is_integer() or count < 1:
            errors.append(f"{evidence_id} conductor_count is invalid")
        return round(route * count * waste, 2)
    if formula_id == "scaffold.boq.conduit-route-length/1":
        route = _oracle_float(inputs.get("route_length_m"), evidence_id, errors)
        waste = _oracle_float(inputs.get("waste_factor"), evidence_id, errors)
        return round(route * waste, 2)
    if formula_id == "scaffold.boq.authoritative-quantity/1":
        return _oracle_float(inputs.get("quantity"), evidence_id, errors)
    if formula_id == "scaffold.boq.concrete-volume/1":
        rows = inputs.get("room_slabs")
        if not isinstance(rows, list) or not rows:
            errors.append(f"{evidence_id} room_slabs are invalid")
            return 0.0
        total = 0.0
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                errors.append(f"{evidence_id} slab row {index} is invalid")
                continue
            area = _oracle_float(row.get("area_m2"), evidence_id, errors)
            thickness = _oracle_float(
                row.get("slab_thickness_m"), evidence_id, errors
            )
            total += area * thickness
        return round(total, 3)
    errors.append(f"{evidence_id} formula_id is unsupported")
    return 0.0


def _slab_rows(
    room_rows: list[dict[str, Any]],
    runtime_snapshot: dict[str, Any],
    *,
    inventory_scope: str,
    floor_count: int,
) -> list[dict[str, Any]]:
    geometry = _mapping(runtime_snapshot.get("architecture_geometry"))
    floor_thickness = {
        max(int(row.get("floor_number") or 1), 1): _positive_float(
            row.get("slab_thickness_m"),
            f"floor-{row.get('floor_number') or 1}.slab_thickness_m",
        )
        for row in geometry.get("floors", [])
        if isinstance(row, dict) and row.get("slab_thickness_m") not in (None, "")
    }
    civil = _mapping(runtime_snapshot.get("civil"))
    default_thickness = _optional_positive_float(civil.get("slab_thickness_m"))
    if default_thickness is None:
        default_thickness = DEFAULT_SLAB_THICKNESS_M

    rows: list[dict[str, Any]] = []
    for room in room_rows:
        repeats = 1 if inventory_scope == "all_floors" else floor_count
        for repeat in range(repeats):
            floor_number = (
                int(room["floor_number"])
                if inventory_scope == "all_floors"
                else repeat + 1
            )
            rows.append(
                {
                    "room_id": str(room["room_id"]),
                    "floor_number": floor_number,
                    "area_m2": float(room["area_m2"]),
                    "slab_thickness_m": floor_thickness.get(
                        floor_number, default_thickness
                    ),
                }
            )
    return rows


def _plate_room_allocation(
    basis: list[FloorSlabBasis], geometry: dict[str, Any], total: float,
) -> dict[str, float]:
    """Allocate floor volume to real source rooms,not fictitious room slabs."""
    allocation: dict[str, float] = {}
    for floor in basis:
        rooms = sorted((row for row in geometry["rooms"] if row["floor_id"] == floor["floor_id"]),
                       key=lambda row: row["id"])
        area_sum = sum(float(room["area_sqm"]) for room in rooms)
        if not rooms or area_sum <= 0:
            raise QuantityEvidenceError("Floor slab attribution requires actual source rooms.")
        volume = floor["net_area_m2"] * floor["slab_thickness_m"]
        for room in rooms:
            allocation[str(room["id"])] = round(volume * float(room["area_sqm"]) / area_sum, 4)
    last = next(reversed(allocation))
    allocation[last] = round(allocation[last] + total - sum(allocation.values()), 4)
    return allocation


def _slab_source_status(runtime_snapshot: dict[str, Any]) -> str:
    geometry = _mapping(runtime_snapshot.get("architecture_geometry"))
    if any(
        isinstance(row, dict) and row.get("slab_thickness_m") not in (None, "")
        for row in geometry.get("floors", [])
    ):
        return "persisted_geometry"
    if _optional_positive_float(
        _mapping(runtime_snapshot.get("civil")).get("slab_thickness_m")
    ) is not None:
        return "user_or_profile_provided"
    return "profile_default"


def _distributed_trace(room_ids: list[str], quantity: float) -> dict[str, float]:
    unique = list(dict.fromkeys(room_ids))
    if not unique:
        return {}
    share = round(quantity / len(unique), 4)
    trace = {room_id: share for room_id in unique}
    trace[unique[-1]] = round(quantity - share * (len(unique) - 1), 4)
    return trace


def _entry(
    *,
    evidence_id: str,
    formula_id: str,
    inputs: dict[str, Any],
    outputs: dict[str, Any],
    source_refs: list[dict[str, Any]],
    status: str,
) -> dict[str, Any]:
    return {
        "evidence_id": evidence_id,
        "formula_id": formula_id,
        "formula_version": formula_id.rsplit("/", 1)[-1],
        "inputs": inputs,
        "outputs": outputs,
        "source_refs": source_refs,
        "status": status,
    }


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _positive_float(value: Any, label: str) -> float:
    parsed = _optional_positive_float(value)
    if parsed is None:
        raise QuantityEvidenceError(f"{label} must be a positive finite number.")
    return parsed


def _optional_positive_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if math.isfinite(parsed) and parsed > 0 else None


def _positive_int(value: Any, label: str) -> int:
    parsed = _positive_float(value, label)
    if not parsed.is_integer():
        raise QuantityEvidenceError(f"{label} must be an integer.")
    return int(parsed)


def _oracle_float(value: Any, label: str, errors: list[str]) -> float:
    if isinstance(value, bool):
        errors.append(f"{label} must be numeric")
        return 0.0
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        errors.append(f"{label} must be numeric")
        return 0.0
    if not math.isfinite(parsed) or parsed <= 0:
        errors.append(f"{label} must be positive and finite")
        return 0.0
    return parsed


def _hash_payload(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()
