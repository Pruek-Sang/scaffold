"""Phase 28H no-mock Brief -> DB -> calculation -> BOQ round-trip.

These tests use the public API and the PostgreSQL service configured by CI.
They intentionally do not patch calculators, catalog lookup, materialization,
or persistence.  Cleanup is owned by ``project_factory`` and is limited to the
ephemeral project IDs created in this module.
"""

from __future__ import annotations

import hashlib
import io
import json
import uuid
import zipfile
from datetime import date, datetime
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, AsyncIterator, cast

import pytest
import pytest_asyncio
import networkx as nx
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.catalog import CatalogEntry, PriceBook, PriceBookItem
from src.database.seeds.seed_standard_profiles import (
    get_standard_profile_id,
    seed_standard_profiles,
)
from tests.helpers.report_stair_lighting import stair_floor_coverage


pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.usefixtures("auto_apply_migrations"),
]


_BASE_BRIEF = (
    # Positive Solar/price scenarios grow to onefloor3bed3bath. Original small
    # bounds remain real fail-closed cases with independent packing proofs.
    "one floor house 2 bedrooms 1 bathroom land 100 sq.wah width 16 m "
    "depth 25 m facing north north aligns with front budget 2.5 million "
    "4 people parking 1 car architecture electrical sanitary structural "
    "BOQ"
)


@pytest_asyncio.fixture
async def canonical_standard_profile(test_engine: AsyncEngine) -> str:
    """Install the production StandardProfile required by real design runs.

    The integration database is intentionally migration-only.  Reference data
    is therefore installed through the same idempotent seed function used by
    deployed environments instead of weakening the product's fail-closed
    behavior or constructing a test-only rules payload.
    """

    factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with factory() as session:
        await seed_standard_profiles(session)
        profile_id = await get_standard_profile_id(session)

    assert profile_id is not None
    return str(profile_id)


@pytest_asyncio.fixture
async def phase28i_price_books(
    test_engine: AsyncEngine,
) -> AsyncIterator[dict[str, Any]]:
    """Clone two integration-only price books and mutate one known used row."""

    target_code = "ELEC-WATER-HEATER"
    factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    created_ids: list[uuid.UUID] = []
    async with factory() as session:
        source_book_result = await session.execute(
            select(PriceBook)
            .join(PriceBookItem, PriceBookItem.price_book_id == PriceBook.id)
            .join(CatalogEntry, CatalogEntry.id == PriceBookItem.catalog_entry_id)
            .where(CatalogEntry.code == target_code)
            .order_by(PriceBook.effective_from.desc(), PriceBook.created_at.desc())
        )
        source_book = source_book_result.scalars().first()
        assert source_book is not None, (
            f"Phase 28I price mutation requires catalog code {target_code}"
        )
        source_rows_result = await session.execute(
            select(PriceBookItem, CatalogEntry)
            .join(CatalogEntry, CatalogEntry.id == PriceBookItem.catalog_entry_id)
            .where(PriceBookItem.price_book_id == source_book.id)
        )
        source_rows = list(source_rows_result.all())
        assert source_rows, source_book.id
        target_source = next(
            (
                item
                for item, catalog in source_rows
                if catalog.code == target_code
            ),
            None,
        )
        assert target_source is not None

        suffix = uuid.uuid4().hex[:10]
        baseline_book = PriceBook(
            name=f"P28I integration baseline {suffix}",
            version="1",
            effective_from=date.today(),
            is_active=False,
        )
        changed_book = PriceBook(
            name=f"P28I integration changed {suffix}",
            version="1",
            effective_from=date.today(),
            is_active=False,
        )
        session.add_all((baseline_book, changed_book))
        await session.flush()
        created_ids.extend((baseline_book.id, changed_book.id))
        price_delta = Decimal("1000.00")
        for source_item, catalog in source_rows:
            source_meta = {
                **dict(source_item.source_meta or {}),
                "test_scope": "phase28i_integration_price_mutation",
            }
            session.add(
                PriceBookItem(
                    price_book_id=baseline_book.id,
                    catalog_entry_id=catalog.id,
                    unit_price=source_item.unit_price,
                    currency=source_item.currency,
                    source_meta=source_meta,
                )
            )
            session.add(
                PriceBookItem(
                    price_book_id=changed_book.id,
                    catalog_entry_id=catalog.id,
                    unit_price=(
                        source_item.unit_price + price_delta
                        if catalog.code == target_code
                        else source_item.unit_price
                    ),
                    currency=source_item.currency,
                    source_meta=source_meta,
                )
            )
        await session.commit()

    try:
        yield {
            "baseline_id": str(created_ids[0]),
            "changed_id": str(created_ids[1]),
            "target_code": target_code,
            "baseline_unit_price": Decimal(str(target_source.unit_price)),
            "changed_unit_price": Decimal(str(target_source.unit_price))
            + Decimal("1000.00"),
        }
    finally:
        async with factory() as session:
            await session.execute(
                delete(PriceBook).where(PriceBook.id.in_(created_ids))
            )
            await session.commit()


async def _create_brief_spec(
    client: AsyncClient,
    headers: dict[str, str],
    project_id: str,
    content: str = _BASE_BRIEF,
) -> dict[str, Any]:
    first = await client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        json={"input": {"type": "text", "content": content}},
        headers=headers,
    )
    assert first.status_code == 201, first.text[:500]
    body: dict[str, Any] = first.json()
    if body.get("spec_generated"):
        assert body.get("spec_id"), body
        return body

    confirmation = await client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        json={
            "conversation_id": body["conversation_id"],
            "input": {"type": "text", "content": "yes"},
        },
        headers=headers,
    )
    assert confirmation.status_code == 201, confirmation.text[:500]
    confirmed: dict[str, Any] = confirmation.json()
    assert confirmed.get("spec_generated") is True, confirmed
    assert confirmed.get("spec_id"), confirmed
    return confirmed


async def _revise_spec(
    client: AsyncClient,
    headers: dict[str, str],
    project_id: str,
    spec_id: str,
    edits: dict[str, Any],
) -> dict[str, Any]:
    response = await client.post(
        f"/api/v1/projects/{project_id}/specs/{spec_id}/revise",
        json={"edits": edits},
        headers=headers,
    )
    assert response.status_code == 200, response.text[:1000]
    body: dict[str, Any] = response.json()
    assert body["project_id"] == project_id
    assert body["is_latest"] is True
    return body


async def _run_design(
    client: AsyncClient,
    headers: dict[str, str],
    project_id: str,
    spec_id: str,
    price_book_id: str | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, Any]]:
    response = await client.post(
        f"/api/v1/projects/{project_id}/design-runs",
        json={"spec_id": spec_id, "price_book_id": price_book_id},
        headers=headers,
    )
    if response.status_code != 201:
        failed_runs = await client.get(f"/api/v1/projects/{project_id}/design-runs", headers=headers)
        assert response.status_code == 201, json.dumps({
            "response": response.json(), "run_readback_status": failed_runs.status_code,
            "persisted_runs": failed_runs.json(),
        }, default=str)
    run = response.json()
    assert run["status"] == "completed", run

    calc_response = await client.get(
        f"/api/v1/design-runs/{run['id']}/calc-results",
        headers=headers,
    )
    assert calc_response.status_code == 200, calc_response.text[:1000]
    calculations = {
        row["discipline"]: row["output_data"] for row in calc_response.json()
    }

    boq_response = await client.get(
        f"/api/v1/design-runs/{run['id']}/boq",
        headers=headers,
    )
    assert boq_response.status_code == 200, boq_response.text[:1000]
    return run, calculations, boq_response.json()


def _assert_boq_truth(boq: dict[str, Any]) -> None:
    assert boq["item_count"] > 0, boq
    independently_recomputed = Decimal("0")
    for row in boq["items"]:
        assert row["quantity"] > 0, row
        assert row["unit_price_thb"] > 0, row
        expected_amount = (
            Decimal(str(row["quantity"])) * Decimal(str(row["unit_price_thb"]))
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        assert Decimal(str(row["total_price_thb"])) == expected_amount, row
        independently_recomputed += expected_amount

        snapshot = row["price_snapshot"]
        source = snapshot.get("source_meta", {})
        assert source.get("supplier"), row
        assert source.get("source_url"), row
        assert source.get("captured_date"), row
        assert source.get("region"), row
        assert source.get("vat_basis"), row
        assert source.get("status") in {"PROVISIONAL", "VERIFIED"}, row
        assert snapshot.get("quantity_evidence_id"), row
        assert snapshot.get("quantity_source_status") not in {None, "needs_data"}, row

    independently_recomputed = independently_recomputed.quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    assert Decimal(str(boq["grand_total_thb"])) == independently_recomputed, boq
    assert boq["grand_total_thb"] == pytest.approx(
        sum(boq["discipline_totals"].values())
    )


def _electrical_circuits(calculations: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    circuits = calculations["electrical"].get("circuits")
    assert isinstance(circuits, list) and circuits, calculations["electrical"]
    return circuits


def _solar_catalog_kinds(boq: dict[str, Any]) -> set[str]:
    return {
        str(row["price_snapshot"].get("catalog_resolution", {}).get("kind") or "")
        for row in boq["items"]
        if str(row["price_snapshot"].get("catalog_resolution", {}).get("kind") or "")
        in {
            "pv_module",
            "solar_inverter",
            "solar_protection",
            "solar_mounting",
        }
    }


def _assert_installed_solar_inventory(
    run: dict[str, Any], solar: dict[str, Any], boq: dict[str, Any],
) -> dict[str, float]:
    """Reconcile all four quantities against the exact provisional catalog in migration 029."""
    assert solar["installed"] is True and solar["system_type"] == "on_grid"
    expected = {"pv_module": solar["panel_count"], "solar_inverter": 1, "solar_mounting": 1, "solar_protection": 1}
    ratings = {
        "solar_inverter": {"rated_power_kw": solar["inverter"]["inverter_kw"], "system_type": solar["system_type"]},
        "pv_module": {"panel_watt": solar["panel_watt"], "selection_scope": "installed_on_grid"},
    }
    unavailable = set()
    if solar["inverter"]["inverter_kw"] != 5.0:
        unavailable.add("solar_inverter")
    if solar["panel_watt"] != 550:
        unavailable.add("pv_module")
    priced = [(row["price_snapshot"]["catalog_resolution"]["kind"], row) for row in boq["items"]
              if row["price_snapshot"].get("catalog_resolution", {}).get("kind") in expected]
    pending = [(row["kind"], row) for row in run["input_snapshot"]["preliminary_boq_parameter_register"]
               if row.get("kind") in expected]
    assert {kind for kind, _ in pending} == unavailable
    assert _solar_catalog_kinds(boq) == set(expected) - unavailable
    assert len(priced) + len(pending) == len(expected)
    ids = set()
    for kind, row in priced:
        snapshot = row["price_snapshot"]
        assert row["discipline"] == "electrical" and row["quantity"] == expected[kind]
        assert snapshot["quantity_evidence_id"] and snapshot["price_book_item_id"]
        ids.add(snapshot["quantity_evidence_id"])
        for key, value in ratings.get(kind, {}).items():
            assert snapshot["catalog_presentation"]["data"][key] == value
    for kind, row in pending:
        assert row["discipline"] == "electrical" and row["quantity"] == expected[kind]
        assert row["price_status"] == "UNPRICED" and row["status"] == "PRELIMINARY"
        assert row["finding"] == "ขนาดในบัญชีกลางไม่ตรงกับผลคำนวณ"
        assert row["required_rating"] == ratings[kind]
        assert row["quantity_evidence_id"] and row["quantity_source_refs"]
        assert not any(row.get(key) is not None for key in ("unit_price_thb", "total_price_thb", "price_snapshot"))
        ids.add(row["quantity_evidence_id"])
    assert len(ids) == len(expected)
    return {kind: row["quantity"] for kind, row in priced + pending}


def _assert_drawing_placement_identity(pair: list[dict[str, Any]]) -> None:
    from app.services.generators.drawing_set_model import DrawingSetModelError, drawing_set_semantic_hash

    def digest(model):
        return drawing_set_semantic_hash(
            schema=model["schema"], source_status=model["source_status"], composition=model["composition"],
        )

    def panel(model):
        item, = [row for row in model["composition"]["devices"] if row["device_type"] == "distribution_panel"]
        return item

    first, repeat = pair
    assert panel(first)["id"] != panel(repeat)["id"]
    assert digest(first) == first["model_hash"] == digest(repeat) == repeat["model_hash"]
    corrupt = deepcopy(first)
    panel(corrupt)["id"] = panel(repeat)["id"]
    with pytest.raises(DrawingSetModelError, match="service panel run binding"):
        digest(corrupt)
    moved = deepcopy(first)
    panel(moved)["x_mm"] += 1
    assert digest(moved) != first["model_hash"]
    paths = next(row["properties"]["door_clear_control_paths"] for row in moved["composition"]["devices"]
                 if row["properties"].get("door_clear_control_paths"))
    panel(moved)["x_mm"] = panel(first)["x_mm"]
    next(iter(paths.values()))[0][0] += 1
    assert digest(moved) != first["model_hash"]
    paths["foreign"] = []
    with pytest.raises(DrawingSetModelError, match="control path binding"):
        digest(moved)


def _bind_coordination_devices(devices: list[dict[str, Any]], run_id: str) -> None:
    """Prove each persisted UUID belongs to this run before comparing the device graph."""
    from collections import Counter

    def key(row):
        room = row["room_id"] or f"site:{row['floor_id']}"
        return row["circuit_id"], room, row["type"]

    counts = Counter(map(key, devices))
    bindings = {}
    for row in devices:
        circuit, room, kind = key(row)
        if kind == "distribution_panel":
            expected = uuid.uuid5(uuid.UUID(run_id), "service-panel:" + row["label"])
            assert str(expected) == row["id"] and circuit is None
            index = 1
        else:
            assert circuit
            choices = {
                str(uuid.uuid5(uuid.NAMESPACE_URL, f"scaffold:{run_id}:{circuit}:{room}:{kind}:{i}")): i
                for i in range(1, counts[key(row)] + 1)
            }
            assert row["id"] in choices, "SAME_SPEC_DEVICE_RUN_BINDING"
            index = choices[row["id"]]
        assert row["id"] not in bindings
        bindings[row["id"]] = (circuit, room, kind, index)
    assert len(bindings) == len(set(bindings.values())) == len(devices) > 0
    for row in devices:
        row["id"] = bindings[row["id"]]
        targets = [bindings[identity] for identity in row["controlled_device_ids"]]
        assert len(targets) == len(set(targets))
        assert all(row["type"] == "switch" and target[:3] == (*key(row)[:2], "light") for target in targets)
        row["controlled_device_ids"] = targets


def _semantic_result_hash(
    run_id: str,
    calculations: dict[str, dict[str, Any]],
    boq: dict[str, Any],
) -> str:
    """Hash engineering values while excluding persistence identifiers."""
    from app.services.calculators.electrical_document import verify_electrical_evidence_manifest

    electrical = deepcopy(calculations["electrical"])
    _bind_coordination_devices(electrical["coordination_devices"], run_id)
    manifest = electrical["calculation_evidence_manifest"]
    assert verify_electrical_evidence_manifest(manifest) == [], "SEMANTIC_EVIDENCE_INVALID"
    # Own-run basis/profile/evidence linkage is checked separately before a
    # repeat comparison. Fingerprints remain in actual proofs, not this digest.
    manifest.pop("design_basis_hash")
    manifest.pop("manifest_hash")

    boq_rows = sorted(
        (
            {
                "discipline": row.get("discipline"),
                "item_code": row.get("item_code"),
                "description": row.get("description"),
                "unit": row.get("unit"),
                "quantity": row.get("quantity"),
                "unit_price_thb": row.get("unit_price_thb"),
                "total_price_thb": row.get("total_price_thb"),
                "catalog_kind": row["price_snapshot"]
                .get("catalog_resolution", {})
                .get("kind"),
            }
            for row in boq["items"]
        ),
        key=lambda row: (row["discipline"], row["item_code"], row["description"]),
    )
    payload = {
        "electrical": electrical,
        "solar": calculations["solar"],
        "boq_rows": boq_rows,
        "boq_total": boq["grand_total_thb"],
    }
    return hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            ensure_ascii=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
    ).hexdigest()


def _first_difference(left: Any, right: Any, path: str = "$") -> str:
    """Return one compact structural difference for determinism failures."""

    if type(left) is not type(right):
        return f"{path}: type {type(left).__name__} != {type(right).__name__}"
    if isinstance(left, dict):
        left_keys = set(left)
        right_keys = set(right)
        if left_keys != right_keys:
            return f"{path}: keys {sorted(left_keys ^ right_keys)} differ"
        for key in sorted(left_keys):
            difference = _first_difference(left[key], right[key], f"{path}.{key}")
            if difference:
                return difference
        return ""
    if isinstance(left, list):
        if len(left) != len(right):
            return f"{path}: length {len(left)} != {len(right)}"
        for index, (left_item, right_item) in enumerate(zip(left, right)):
            difference = _first_difference(
                left_item,
                right_item,
                f"{path}[{index}]",
            )
            if difference:
                return difference
        return ""
    if left != right:
        return f"{path}: {left!r} != {right!r}"
    return ""


async def _generate_export(
    client: AsyncClient,
    headers: dict[str, str],
    design_run_id: str,
    document_code: str,
) -> dict[str, Any]:
    generated = await client.post(
        f"/api/v1/design-runs/{design_run_id}/exports/{document_code}",
        headers=headers,
    )
    assert generated.status_code == 200, generated.text[:1500]
    record = generated.json()
    assert record.get("id"), record
    assert isinstance(record.get("metadata"), dict), record
    downloaded = await client.get(
        f"/api/v1/exports/{record['id']}/download",
        headers=headers,
    )
    assert downloaded.status_code == 200, downloaded.text[:500]
    assert len(downloaded.content) > 100, document_code
    return {
        "export_id": record["id"],
        "metadata": record["metadata"],
        "sha256": hashlib.sha256(downloaded.content).hexdigest(),
        "content": downloaded.content,
    }


def _artifact_semantic_trace(
    artifact: dict[str, Any],
    document_code: str,
) -> Any:
    if document_code == "FLR-PLAN-DXF":
        from app.services.generators.drawing_set_model import (
            _drawing_semantic_value,
        )

        with zipfile.ZipFile(io.BytesIO(artifact["content"])) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            model_path = manifest["drawing_set"]["proofs"]["model"]
            model = json.loads(bundle.read(model_path))
            return {
                "schema": model.get("schema"),
                "source_status": model.get("source_status"),
                "composition": _drawing_semantic_value(
                    model.get("composition", {})
                ),
            }
    if document_code == "PIPE-LAYOUT":
        return artifact["metadata"].get(
            "sanitary_artifact_trace",
            artifact["metadata"],
        )
    return artifact["metadata"].get(
        "electrical_artifact_trace",
        artifact["metadata"],
    )


def _assert_source_wall_coverage(snapshot: dict[str, Any], room_ids: set[str]) -> None:
    """Check exact room perimeters and separately validate extra stairwell segments."""
    from shapely.geometry import LineString, box
    from shapely.ops import unary_union

    def segment(wall):
        return LineString([(wall["start_x_m"], wall["start_y_m"]), (wall["end_x_m"], wall["end_y_m"])])

    enclosure_type = "stairwell_exterior_enclosure"
    for room_id in room_ids:
        vertices = sorted((row for row in snapshot["boundaries"] if row["room_id"] == room_id),
                          key=lambda row: row["vertex_order"])
        corners = [(row["x_m"], row["y_m"]) for row in vertices]
        assert len(corners) >= 3
        outline = LineString([*corners, corners[0]])
        walls = [segment(wall) for wall in snapshot["walls"] if wall["room_id"] == room_id
                 and wall["wall_type_code"] != enclosure_type]
        assert walls and all(wall.length > 0 for wall in walls)
        assert outline.hausdorff_distance(unary_union(walls)) <= .0002
        assert sum(wall.length for wall in walls) == pytest.approx(outline.length, abs=.0002)
    floor_numbers = {floor["id"]: floor["floor_number"] for floor in snapshot["floors"]}
    for wall in snapshot["walls"]:
        if wall["wall_type_code"] != enclosure_type:
            continue
        assert wall["is_exterior"] and wall["adjacent_wall_segment_id"] is None
        assert any(
            shaft["bottom_floor_number"] <= floor_numbers[wall["floor_id"]] <= shaft["top_floor_number"]
            and box(shaft["x_m"], shaft["y_m"], shaft["x_m"] + shaft["width_m"],
                    shaft["y_m"] + shaft["length_m"]).boundary.buffer(.0002).covers(segment(wall))
            for shaft in snapshot["ancillary_geometry"]["stair_shafts"]
        ), wall["id"]


@pytest.mark.parametrize("case,floors,bedrooms,bathrooms,phases,orientation,roof,solar,variant,land_area_sqw,plot_width_m,plot_depth_m", [
    ("one-floor-basic", 1, 2, 1, 1, "north", "hip", "none", "area_rows", 50, 10, 20),
    # The original small lot remains an actual fail-closed negative case;
    # this positive workflow preserves every feature on an explicit feasible lot.
    ("one-floor-wet-core", 1, 3, 2, 1, "east", "gable", "ready", "wet_core_left", 100, 16, 25),
    ("two-floor-three-phase", 2, 3, 2, 3, "south", "gable", "none", "wet_core_right", 50, 10, 20),
    ("two-floor-solar", 2, 4, 3, 3, "west", "hip", "installed", "area_rows", 50, 10, 20),
], ids=["one-floor-basic", "one-floor-wet-core", "two-floor-three-phase", "two-floor-solar"])
async def test_phase28i_complete_source_brief_variation(
    async_client: AsyncClient, auth_headers_fixture: dict[str, str], project_factory: Any,
    canonical_standard_profile: str, test_engine: AsyncEngine, tmp_path: Path,
    case: str, floors: int, bedrooms: int, bathrooms: int, phases: int,
    orientation: str, roof: str, solar: str, variant: str,
    land_area_sqw: int, plot_width_m: int, plot_depth_m: int,
) -> None:
    """Real Brief/DB variations; legacy four-wall fixtures cannot prove native closure."""
    from app.services.architecture_snapshot import ARCHITECTURE_SNAPSHOT_KEY
    from app.services.calculators.calculation_truth_audit import build_calculation_truth_audit
    from app.services.cross_artifact_trace import build_engineer_package_parity
    from app.models.drawing_export import Export
    from app.services.exports import ExportService, _build_generator_input
    from app.services.generators.cad_truth_gate import verify_cad_package_truth
    from app.services.cross_artifact_trace import build_sanitary_artifact_trace
    from app.services.generators.sanitary_route_model import build_sanitary_route_model
    from tests.helpers.report_sanitary_cad import verify_delivered_sanitary_binding

    assert canonical_standard_profile
    project = await project_factory(name=f"P28I complete-source {case}")
    (tmp_path / "project.json").write_text(json.dumps(project, indent=2), encoding="utf-8")
    prompt = (f"{floors} floor house {bedrooms} bedrooms {bathrooms} bathrooms land {land_area_sqw} sq.wah "
              f"width {plot_width_m} m depth {plot_depth_m} m facing {orientation} budget 2.5 million "
              f"4 people parking 1 car architecture electrical sanitary structural BOQ {roof} roof")
    brief = await _create_brief_spec(async_client, auth_headers_fixture, project["id"], content=prompt)
    ac_loads = [{"id": "AC-LIVING", "name": "AC Living", "type": "air_conditioner",
                 "power_w": 1800., "quantity": 1, "source": "user"}, *[
        {"id": f"AC-BED-{i}", "name": f"AC Bedroom {i}", "type": "air_conditioner",
         "power_w": 1800., "quantity": 1, "source": "user"} for i in range(1, bedrooms + 1)]]
    edits = {"program.layout_variant": variant, "electrical.phases": phases,
             "electrical.voltage": 230., "electrical.voltage_ll": 400. if phases == 3 else 230.,
             "electrical.loads": ac_loads, "solar.intent": solar, "solar.system_type": "on_grid"}
    if solar == "installed":
        edits.update({"solar.target_load_ids": [row["id"] for row in ac_loads],
                      "solar.ac_hours_per_day": {row["id"]: 8. for row in ac_loads},
                      "solar.peak_sun_hours": 5., "solar.derate": .8, "solar.panel_watt": 550.,
                      "solar.roof_area_m2": 80.})
    spec = await _revise_spec(async_client, auth_headers_fixture, project["id"], brief["spec_id"], edits)
    run, calculations, boq = await _run_design(async_client, auth_headers_fixture, project["id"], spec["id"])
    readback = {"scope": "LOCAL_REAL_API_DB_NOT_DEPLOYED_UI", "case": case,
                "project": project, "prompt": prompt, "brief": brief, "explicit_spec_edits": edits,
                "spec": spec, "run": run, "calculations": calculations, "boq": boq}
    (tmp_path / "source-readback.json").write_text(json.dumps(readback, indent=2, default=str), encoding="utf-8")
    snapshot = run["input_snapshot"][ARCHITECTURE_SNAPSHOT_KEY]
    assert (snapshot["project_id"], snapshot["spec_id"], snapshot["design_run_id"]) == (
        project["id"], spec["id"], run["id"])
    rooms = snapshot["rooms"]
    room_ids = {row["id"] for row in rooms}
    assert len(snapshot["floors"]) == floors
    assert sum(row["room_type"] == "bedroom" for row in rooms) == bedrooms
    assert sum(row["room_type"] == "bathroom" for row in rooms) == bathrooms
    assert sum(row["room_type"] == "parking" for row in rooms) == 1
    assert {row["room_type"] for row in rooms} >= {"living_room", "kitchen", "dining_room"}
    _assert_source_wall_coverage(snapshot, room_ids)
    assert any(not row["is_exterior"] for row in snapshot["walls"])
    assert {row["opening_type"] for row in snapshot["openings"]} >= {"door", "window"}
    assert all(row["room_id"] in room_ids for row in snapshot["walls"])
    stairs = snapshot["ancillary_geometry"]["stair_shafts"]
    assert len(stairs) == floors - 1
    if floors == 2:
        assert len(stairs[0]["properties"]["stair_geometry"]["flights"]) == 2
    assert calculations["electrical"]["phase_count"] == phases
    assert calculations["solar"]["intent"] == solar
    _assert_boq_truth(boq)
    audit = json.loads(json.dumps(build_calculation_truth_audit(calculations)))
    (tmp_path / "persisted-calculation-truth.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    assert audit["truth_status"] == "PASS", audit["errors"]
    canvas_response = await async_client.get(f"/api/v1/projects/{project['id']}/canvas-data",
        params={"run_id": run["id"]}, headers=auth_headers_fixture)
    assert canvas_response.status_code == 200, canvas_response.text[:1000]
    canvas = canvas_response.json()
    (tmp_path / "canvas.json").write_text(json.dumps(canvas, indent=2), encoding="utf-8")
    assert canvas["run_id"] == run["id"]
    assert {row["room_id"] for floor in canvas["floors"] for row in floor["rooms"]} == room_ids
    wall_by_id = {row["id"]: row for row in snapshot["walls"]}
    canvas_walls = [row for floor in canvas["floors"] for row in floor["wall_segments"]]
    assert {row["wall_segment_id"] for row in canvas_walls} == set(wall_by_id)
    for row in canvas_walls:
        source = wall_by_id[row["wall_segment_id"]]
        for field in ("start_x", "start_y", "end_x", "end_y"):
            assert row[field] == float(source[f"{field}_m"])
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as session:
        data = await ExportService()._load_generation_data(session, uuid.UUID(run["id"]))
        generator_input = _build_generator_input(*data)
    assert generator_input.spec_version == run["input_snapshot"]["version"] == canvas["spec_version"] == spec["version"]
    (tmp_path / "source-input.json").write_text(json.dumps(asdict(generator_input), indent=2, default=str), encoding="utf-8")
    source_before = asdict(generator_input)
    if case == "one-floor-wet-core":
        # Exercise the same real rows with an adverse retrieval order, even
        # when both actual DB reads happen to use the same query plan.
        measured = generator_input.calc_results["sanitary"]["route_measurements"]["rows"]
        route_ids = [row["segment_id"] for row in measured]
        assert len(route_ids) > 1 and len(set(route_ids)) == len(route_ids)
        assert [r["route_id"] for r in generator_input.house_ledger["sanitary"]["pipe_routes"]] == route_ids
        raw_segments = data[5]["plumbing_segments"]
        assert len(raw_segments) == len(route_ids)
        reordered = {**data[5], "plumbing_segments": list(reversed(raw_segments))}
        replay = _build_generator_input(*data[:5], reordered, data[6])
        assert replay.house_ledger == generator_input.house_ledger
        assert replay.house_manifest == generator_input.house_manifest
    expected_trace = json.loads(json.dumps(build_sanitary_artifact_trace(build_sanitary_route_model(generator_input))))
    artifacts = {}
    for code, name in (("FLR-PLAN-DXF", "package.zip"), ("LOAD-SCHEDULE", "load-schedule.xlsx"),
                       ("SLD", "sld.pdf"), ("PIPE-LAYOUT", "pipe-layout.pdf")):
        artifact = await _generate_export(async_client, auth_headers_fixture, run["id"], code)
        (tmp_path / name).write_bytes(artifact["content"])
        artifacts[code] = {key: value for key, value in artifact.items() if key != "content"}
    (tmp_path / "artifacts.json").write_text(json.dumps(artifacts, indent=2, default=str), encoding="utf-8")
    async with factory() as session:
        data_after = await ExportService()._load_generation_data(session, uuid.UUID(run["id"]))
        source_after = asdict(_build_generator_input(*data_after))
    reload_clocks = {}
    for collection in ("house_ledger", "house_manifest"):
        # These two loader timestamps are explicitly excluded by the ledger's
        # source-hash contract. Every other field, including hashes, stays exact.
        before_time = source_before[collection].pop("generated_at")
        after_time = source_after[collection].pop("generated_at")
        start, finish = datetime.fromisoformat(before_time), datetime.fromisoformat(after_time)
        assert start.tzinfo is not None and finish.tzinfo is not None and start <= finish
        reload_clocks[collection] = {"before": before_time, "after": after_time}
    assert source_after == source_before, ("Actual export changed persisted source", _first_difference(source_before, source_after))
    (tmp_path / "source-reload-proof.json").write_text(json.dumps({"loader_clocks": reload_clocks,
        "all_other_fields_exact": True, "ledger_hash": source_after["house_ledger"]["ledger_hash"]}, indent=2), encoding="utf-8")
    package = (tmp_path / "package.zip").read_bytes()
    truth = verify_cad_package_truth(package)
    (tmp_path / "cad-truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    assert truth["verdict"] == "PASS", truth["errors"]
    async with factory() as session:
        persisted_exports = {}
        for code, artifact in artifacts.items():
            record = await session.get(Export, uuid.UUID(artifact["export_id"]))
            assert record is not None and str(record.design_run_id) == run["id"]
            assert hashlib.sha256(record.content).hexdigest() == artifact["sha256"]
            assert record.export_metadata == artifact["metadata"]
            persisted_exports[code] = record
        parity = build_engineer_package_parity(persisted_exports)
    (tmp_path / "parity.json").write_text(json.dumps(parity, indent=2), encoding="utf-8")
    assert parity["verdict"] == "PASS", parity["errors"]
    with zipfile.ZipFile(io.BytesIO(package)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        assert str(manifest["spec_version"]) == str(generator_input.spec_version)
        assert manifest["export_id"] == artifacts["FLR-PLAN-DXF"]["export_id"]
        assert manifest["design_run_id"] == run["id"]
        model = json.loads(bundle.read(manifest["drawing_set"]["proofs"]["model"]))
        binding = verify_delivered_sanitary_binding(model, artifacts["PIPE-LAYOUT"]["metadata"], expected_trace)
        binding["persisted_source_unchanged"] = True
        (tmp_path / "delivered-sanitary-binding.json").write_text(json.dumps(binding, indent=2), encoding="utf-8")
        for mutation in ("hash", "missing_hash", "missing_fixture", "route_xy", "route_z"):
            damaged = deepcopy(model)
            if mutation == "hash":
                damaged["composition"]["fixtures"][0]["source_ref"]["source_model_hash"] = "0" * 64
            elif mutation == "missing_hash":
                damaged["composition"]["routes"][0]["source_ref"].pop("source_model_hash")
            elif mutation == "missing_fixture":
                damaged["composition"]["fixtures"].pop()
            else:
                axis = "x_mm" if mutation == "route_xy" else "z_mm"
                vertex = damaged["composition"]["routes"][0]["vertices"][0]
                vertex[axis] = float(vertex.get(axis) or 0.) + 1.
            with pytest.raises(AssertionError, match="SANITARY_DELIVERED"):
                verify_delivered_sanitary_binding(damaged, artifacts["PIPE-LAYOUT"]["metadata"], expected_trace)
        assert {row["id"] for floor in model["composition"]["floors"] for row in floor["wall_segments"]} == set(wall_by_id)
        assert json.loads(bundle.read("proofs/calculation_truth_audit.json")) == audit


async def test_phase28i_two_floor_brief_snapshot_canvas_export(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
    canonical_standard_profile: str,
    test_engine: AsyncEngine,
    tmp_path: Path,
) -> None:
    """Read real persisted geometry before accepting a source-rich CAD export."""
    from app.services.architecture_snapshot import ARCHITECTURE_SNAPSHOT_KEY

    assert canonical_standard_profile
    project = await project_factory(name="P28I two-floor source closure")
    prompt = (
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m "
        "depth 20 m facing north north aligns with front budget 2.5 million "
        "4 people parking 1 car architecture electrical sanitary structural BOQ "
        "gable roof solar-ready"
    )
    brief = await _create_brief_spec(
        async_client, auth_headers_fixture, project["id"], content=prompt,
    )
    # This is an explicit, versioned user edit, not a calculator/geometry patch.
    spec = await _revise_spec(
        async_client, auth_headers_fixture, project["id"], brief["spec_id"],
        {"electrical.phases": 3, "electrical.voltage": 230.0,
         "electrical.voltage_ll": 400.0},
    )
    run, calculations, boq = await _run_design(
        async_client, auth_headers_fixture, project["id"], spec["id"],
    )
    evidence = {"prompt": prompt, "brief": brief, "spec": spec,
                "run": run, "calculations": calculations, "boq": boq}
    evidence_path = tmp_path / "source-readback.json"
    evidence_path.write_text(json.dumps(evidence, indent=2, default=str), encoding="utf-8")
    from app.services.calculators.calculation_truth_audit import build_calculation_truth_audit

    persisted_truth = json.loads(json.dumps(build_calculation_truth_audit(calculations)))
    (tmp_path / "persisted-calculation-truth.json").write_text(
        json.dumps(persisted_truth, indent=2), encoding="utf-8",
    )
    assert persisted_truth["truth_status"] == "PASS", persisted_truth["errors"]
    snapshot = run["input_snapshot"][ARCHITECTURE_SNAPSHOT_KEY]
    assert snapshot["project_id"] == project["id"]
    assert snapshot["spec_id"] == spec["id"]
    assert snapshot["design_run_id"] == run["id"]
    assert len(snapshot["floors"]) == 2
    rooms = snapshot["rooms"]
    room_ids = {row["id"] for row in rooms}
    floor_by_id = {row["id"]: row["floor_number"] for row in snapshot["floors"]}
    assert sum(row["room_type"] == "bedroom" for row in rooms) == 3
    assert sum(row["room_type"] == "bathroom" for row in rooms) == 2
    assert sum(row["room_type"] == "parking" for row in rooms) == 1
    assert {row["room_type"] for row in rooms} >= {"living_room", "kitchen", "dining_room"}
    assert {floor_by_id[row["floor_id"]] for row in rooms if row["room_type"] == "bedroom"} == {2}
    assert {floor_by_id[row["floor_id"]] for row in rooms if row["room_type"] == "bathroom"} == {1, 2}
    assert len(snapshot["boundaries"]) == len(rooms) * 4
    # A stair enclosure can add exterior wall rows independently of room edges.
    _assert_source_wall_coverage(snapshot, room_ids)
    assert any(not row["is_exterior"] for row in snapshot["walls"])
    assert {row["opening_type"] for row in snapshot["openings"]} >= {"door", "window"}
    for collection in ("boundaries", "walls", "openings"):
        assert all(row["room_id"] in room_ids for row in snapshot[collection]), collection
    stairs = snapshot["ancillary_geometry"]["stair_shafts"]
    assert len(stairs) == 1
    assert len(stairs[0]["properties"]["stair_geometry"]["flights"]) == 2
    _assert_boq_truth(boq)

    response = await async_client.get(
        f"/api/v1/projects/{project['id']}/canvas-data",
        params={"run_id": run["id"]}, headers=auth_headers_fixture,
    )
    assert response.status_code == 200, response.text[:1000]
    canvas = response.json()
    evidence["canvas"] = canvas
    evidence_path.write_text(json.dumps(evidence, indent=2, default=str), encoding="utf-8")
    assert canvas["run_id"] == run["id"]
    assert {row["room_id"] for floor in canvas["floors"] for row in floor["rooms"]} == room_ids
    wall_by_id = {row["id"]: row for row in snapshot["walls"]}
    canvas_walls = [row for floor in canvas["floors"] for row in floor["wall_segments"]]
    assert {row["wall_segment_id"] for row in canvas_walls} == set(wall_by_id)
    for row in canvas_walls:
        source = wall_by_id[row["wall_segment_id"]]
        assert row["source_spec_id"] == spec["id"]
        assert row["design_run_id"] == run["id"]
        for field in ("start_x", "start_y", "end_x", "end_y"):
            assert row[field] == float(source[f"{field}_m"]), (row["wall_segment_id"], field)
    assert {row["opening_id"] for floor in canvas["floors"] for row in floor["openings"]} == {
        row["id"] for row in snapshot["openings"]
    }

    from app.services.exports import ExportService, _build_generator_input
    from app.models.discipline import ElectricalCircuit
    from app.models.geometry_runtime import ElectricalDevicePlacement

    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as session:
        data = await ExportService()._load_generation_data(session, uuid.UUID(run["id"]))
        generator_input = _build_generator_input(*data)
        persisted_devices = (await session.execute(
            select(ElectricalDevicePlacement, ElectricalCircuit.circuit_label)
            .join(ElectricalCircuit, ElectricalCircuit.id == ElectricalDevicePlacement.circuit_id)
            .where(ElectricalDevicePlacement.design_run_id == uuid.UUID(run["id"]))
        )).all()
        source_device_rows = {
            str(row.id): {"id": str(row.id), "circuit_id": circuit_label,
                         "device_type": row.device_type, "room_id": str(row.room_id),
                         "x_mm": float(row.x_m) * 1000, "y_mm": float(row.y_m) * 1000,
                         "status": row.status, "source": row.source,
                         "host_wall_segment_id": row.host_wall_segment_id,
                         "mounting_height_m": row.mounting_height_m,
                         "properties": row.properties}
            for row, circuit_label in persisted_devices
        }
        (tmp_path / "persisted-electrical-device-readback.json").write_text(
            json.dumps(source_device_rows, indent=2, default=str), encoding="utf-8",
        )
        (tmp_path / "source-input.json").write_text(
            json.dumps(asdict(generator_input), indent=2, default=str), encoding="utf-8",
        )

    # Served room IDs are coverage, not a physical equipment quantity.
    primary_types = {"pump": "pump", "motor": "motor", "heater": "water_heater",
                     "water_heater": "water_heater", "ac": "air_conditioner",
                     "air_conditioner": "air_conditioner", "ev": "ev_charger",
                     "ev_charger": "ev_charger"}
    quantity_readback = []
    for circuit in generator_input.calc_results["electrical"]["circuits"]:
        kind = primary_types.get(circuit.get("load_type"))
        if kind is None:
            continue
        physical = [row for row in generator_input.dxf_composition.devices
                    if row.circuit_id == circuit["circuit_id"] and row.device_type == kind]
        expected = circuit["quantity"]
        assert len(physical) == expected, (
            "CAD_SOURCE_QUANTITY_MISMATCH", circuit["circuit_id"], expected, len(physical),
        )
        persisted = [row for row in source_device_rows.values()
                     if row["circuit_id"] == circuit["circuit_id"] and row["device_type"] == kind]
        assert len(persisted) == expected, (
            "PERSISTED_DEDICATED_QUANTITY_MISMATCH", circuit["circuit_id"], expected, len(persisted),
        )
        for item in physical:
            row = source_device_rows[str(item.id)]
            persisted_ref = item.source_ref["persisted_source_ref"]
            assert persisted_ref["source_table"] == "bim.electrical_device_placements"
            assert persisted_ref["source_id"] == str(item.id)
            assert (item.x_mm, item.y_mm, str(item.room_id)) == (row["x_mm"], row["y_mm"], row["room_id"])
            assert row["source"] == "placement_model" and row["status"] == "derived_preliminary"
            if kind == "air_conditioner":
                props = row["properties"]
                assert str(row["host_wall_segment_id"]) == props["host_wall_segment_id"]
                assert props["host_wall_status"] == "derived_preliminary_host"
                assert props["clear_wall_span_m"] >= 1.10
                geometry = run["input_snapshot"]["architecture_geometry"]
                wall, = [w for w in geometry["walls"] if w["id"] == props["host_wall_segment_id"]]
                assert wall["room_id"] == row["room_id"]
                vector = [wall[f"end_{axis}_m"] - wall[f"start_{axis}_m"] for axis in "xy"]
                length = (vector[0] ** 2 + vector[1] ** 2) ** .5
                station = props["position_along_wall_m"]
                assert 0 < station < length
                for idx, axis in enumerate("xy"):
                    anchor = wall[f"start_{axis}_m"] + vector[idx] * station / length
                    inward = props["wall_inward_normal_xy"][idx]
                    assert row[f"{axis}_mm"] == pytest.approx(1000 * (anchor + .30 * inward), abs=.1)
            else:
                assert row["host_wall_segment_id"] is None
            assert row["mounting_height_m"] is None
            assert row["properties"]["physical_route_status"] == "needs_data"
            assert not row["properties"]["placement_issues"], row["properties"]["placement_issues"]
            for other in source_device_rows.values():
                if other["room_id"] == row["room_id"] and other["id"] != row["id"]:
                    distance_mm = ((row["x_mm"] - other["x_mm"]) ** 2 +
                                   (row["y_mm"] - other["y_mm"]) ** 2) ** .5
                    assert distance_mm >= 399.9, (
                        "DEDICATED_SOURCE_ANCHORS_OVERLAP", row["id"], other["id"], distance_mm,
                    )
        quantity_readback.append({"circuit_id": circuit["circuit_id"], "device_type": kind,
                                  "calculation_quantity": expected,
                                  "physical_ids": [str(row.id) for row in physical]})
    # Compare measured demand even when no payable SKU has the calculated wattage.
    pump, = [r for r in generator_input.calc_results["boq"]["items"] if r.get("kind") == "pump"]
    pump_w = generator_input.calc_results["sanitary"]["pump_power_w"]
    assert pump["required_rating"] == {"power_w": pump_w}
    ref = pump["quantity_evidence_id"]
    pending = [r for r in run["input_snapshot"]["preliminary_boq_parameter_register"]
               if r.get("kind") == "pump"]
    priced = [r for r in generator_input.boq_items
              if r["price_snapshot"]["catalog_resolution"]["kind"] == "pump"]
    assert not priced and len(pending) == 1
    assert pending[0]["price_status"] == "UNPRICED" and pending[0]["required_rating"] == pump["required_rating"]
    assert pending[0]["quantity_evidence_id"] == ref
    pump_boq = [pending[0]["quantity"]]
    pump_calculation = sum(row["quantity"] for row in generator_input.calc_results["electrical"]["circuits"]
                           if row.get("load_type") == "pump")
    assert sum(pump_boq) == pump["quantity"] == pump_calculation == 1
    (tmp_path / "dedicated-quantity-readback.json").write_text(
        json.dumps({"dedicated": quantity_readback, "pump_boq": pump_boq}, indent=2), encoding="utf-8",
    )

    artifact = await _generate_export(
        async_client, auth_headers_fixture, run["id"], "FLR-PLAN-DXF",
    )
    (tmp_path / "package.zip").write_bytes(artifact["content"])
    evidence["export"] = {key: value for key, value in artifact.items() if key != "content"}
    evidence_path.write_text(json.dumps(evidence, indent=2, default=str), encoding="utf-8")
    from app.services.generators.cad_truth_gate import verify_cad_package_truth

    truth = verify_cad_package_truth(artifact["content"])
    (tmp_path / "independent-cad-truth.json").write_text(
        json.dumps(truth, indent=2, default=str), encoding="utf-8",
    )
    assert truth["verdict"] == "PASS", truth.get("errors")
    with zipfile.ZipFile(io.BytesIO(artifact["content"])) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        exported_truth = json.loads(bundle.read("proofs/calculation_truth_audit.json"))
        assert exported_truth["truth_status"] == "PASS", exported_truth["errors"]
        assert exported_truth == json.loads(json.dumps(
            build_calculation_truth_audit(generator_input.calc_results),
        ))
        assert exported_truth == persisted_truth
        model = json.loads(bundle.read(manifest["drawing_set"]["proofs"]["model"]))
        floors = model["composition"]["floors"]
        assert len(floors) == 2
        assert {row["id"] for floor in floors for row in floor["rooms"]} == room_ids
        assert {row["id"] for floor in floors for row in floor["wall_segments"]} == set(wall_by_id)
        assert manifest["design_run_id"] == run["id"]
        assert manifest["export_id"] == artifact["export_id"]
        for member in ("A-ARCH.dxf", "E-ELECTRICAL.dxf", "P-SANITARY.dxf"):
            assert any(name.endswith(member) for name in bundle.namelist()), member


async def test_phase28h_api_db_roundtrip_a_to_g(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
    canonical_standard_profile: str,
    tmp_path: Path,
    test_engine: AsyncEngine,
) -> None:
    assert canonical_standard_profile
    owned = []

    async def create_owned(name):
        project = await project_factory(name=name)
        owned.append(project["id"])
        (tmp_path / "owned-projects.json").write_text(json.dumps(owned), encoding="utf-8")
        return project

    # A: a real Brief with Solar omitted must persist the default ready/on-grid
    # contract, one heater, a pump, and no installed Solar equipment cost.
    project_a = await create_owned("P28H API Scenario A")
    brief_a = await _create_brief_spec(
        async_client, auth_headers_fixture, project_a["id"]
    )
    spec_a = await _revise_spec(
        async_client,
        auth_headers_fixture,
        project_a["id"],
        brief_a["spec_id"],
        {
            "program.floor_count": 1,
            "program.bedroom_count": 2,
            "program.bathroom_count": 1,
            "electrical.phases": 1,
            "electrical.voltage": 230.0,
            "electrical.voltage_ll": 230.0,
            "electrical.loads": [
                {
                    "id": "AC-LIVING",
                    "name": "AC Living",
                    "type": "air_conditioner",
                    "power_w": 1800.0,
                    "quantity": 1,
                    "source": "user",
                }
            ],
            "solar.target_load_ids": ["AC-LIVING"],
            "solar.ac_hours_per_day": {"AC-LIVING": 8.0},
            "solar.peak_sun_hours": 5.0,
            "solar.derate": 0.8,
            "solar.panel_watt": 550.0,
            "solar.roof_area_m2": 40.0,
        },
    )
    run_a, calc_a, boq_a = await _run_design(
        async_client, auth_headers_fixture, project_a["id"], spec_a["id"]
    )
    assert run_a["input_snapshot"]["land_area_sqw"]["value"] == 100.
    site_a = run_a["input_snapshot"]["architecture_geometry"]["ancillary_geometry"]["site_boundary_vertices"]
    assert (max(row["x_m"] for row in site_a) - min(row["x_m"] for row in site_a),
            max(row["y_m"] for row in site_a) - min(row["y_m"] for row in site_a)) == (16., 25.)
    assert run_a["input_snapshot"]["solar_intent"]["value"] == "ready"
    assert run_a["input_snapshot"]["solar_system_type"]["value"] == "on_grid"
    assert run_a["input_snapshot"]["has_solar"]["value"] is False
    assert calc_a["solar"]["intent"] == "ready"
    circuits_a = _electrical_circuits(calc_a)
    assert sum(circuit["type"] == "water_heater" for circuit in circuits_a) == 1
    assert sum(circuit["type"] == "pump" for circuit in circuits_a) == 1
    assert not any(
        row["discipline"] == "electrical"
        and row["price_snapshot"].get("catalog_resolution", {}).get("kind")
        in {"pv_module", "solar_inverter", "solar_protection", "solar_mounting"}
        for row in boq_a["items"]
    )
    _assert_boq_truth(boq_a)

    # B: an explicit Solar-none 1P house with two bathrooms must have two
    # heater circuits and no Solar equipment in calculations or BOQ.
    project_b = await create_owned("P28H API Scenario B")
    brief_b = await _create_brief_spec(
        async_client, auth_headers_fixture, project_b["id"]
    )
    spec_b = await _revise_spec(
        async_client,
        auth_headers_fixture,
        project_b["id"],
        brief_b["spec_id"],
        {
            "program.floor_count": 1,
            "program.bedroom_count": 2,
            "program.bathroom_count": 2,
            "program.has_ev": False,
            "electrical.phases": 1,
            "electrical.voltage": 230.0,
            "electrical.voltage_ll": 230.0,
            "electrical.loads": [
                {
                    "id": "AC-LIVING",
                    "name": "AC Living",
                    "type": "air_conditioner",
                    "power_w": 1800.0,
                    "quantity": 1,
                    "source": "user",
                }
            ],
            "solar.intent": "none",
            "solar.system_type": "on_grid",
        },
    )
    run_b, calc_b, boq_b = await _run_design(
        async_client, auth_headers_fixture, project_b["id"], spec_b["id"]
    )
    assert run_b["input_snapshot"]["solar_intent"]["value"] == "none"
    assert calc_b["solar"]["intent"] == "none"
    assert calc_b["solar"]["skipped"] is True
    circuits_b = _electrical_circuits(calc_b)
    assert sum(circuit["type"] == "water_heater" for circuit in circuits_b) == 2
    assert not _solar_catalog_kinds(boq_b)
    _assert_boq_truth(boq_b)

    # C: persisted 3P installed on-grid input must produce the complete load
    # inventory and source-priced Solar/EV electrical BOQ rows.
    project_c = await create_owned("P28H API Scenario C")
    brief_c = await _create_brief_spec(
        async_client, auth_headers_fixture, project_c["id"]
    )
    ac_loads = [
        {
            "id": load_id,
            "name": label,
            "type": "air_conditioner",
            "power_w": 1800.0,
            "quantity": 1,
            "source": "user",
        }
        for load_id, label in (
            ("AC-LIVING", "AC Living"),
            ("AC-BEDROOM-2", "AC Bedroom 2"),
            ("AC-BEDROOM-3", "AC Bedroom 3"),
        )
    ]
    spec_c = await _revise_spec(
        async_client,
        auth_headers_fixture,
        project_c["id"],
        brief_c["spec_id"],
        {
            "program.floor_count": 1,
            "program.bedroom_count": 3,
            "program.bathroom_count": 3,
            "program.has_ev": True,
            "electrical.phases": 3,
            "electrical.voltage": 230.0,
            "electrical.voltage_ll": 400.0,
            "electrical.loads": ac_loads,
            "solar.intent": "installed",
            "solar.system_type": "on_grid",
            "solar.target_load_ids": [load["id"] for load in ac_loads],
            "solar.ac_hours_per_day": {
                load["id"]: 8.0 for load in ac_loads
            },
            "solar.ev_kwh_per_day": 14.0,
            "solar.peak_sun_hours": 5.0,
            "solar.derate": 0.8,
            "solar.panel_watt": 550.0,
            "solar.roof_area_m2": 80.0,
            "ev.charger_power_kw": 7.0,
        },
    )
    run_c, calc_c, boq_c = await _run_design(
        async_client, auth_headers_fixture, project_c["id"], spec_c["id"]
    )
    assert run_c["input_snapshot"]["solar_intent"]["value"] == "installed"
    assert run_c["input_snapshot"]["has_solar"]["value"] is True
    circuits_c = _electrical_circuits(calc_c)
    assert calc_c["electrical"]["phase_count"] == 3
    assert sum(circuit["type"] == "air_conditioner" for circuit in circuits_c) == 3
    assert sum(circuit["type"] == "water_heater" for circuit in circuits_c) == 3
    assert sum(circuit["type"] == "ev_charger" for circuit in circuits_c) == 1
    assert calc_c["solar"]["calculation_status"] == "calculated"
    assert calc_c["solar"]["target_daily_kwh"] == pytest.approx(57.2)
    assert calc_c["solar"]["panel_count"] > 0
    electrical_kinds = {
        row["price_snapshot"].get("catalog_resolution", {}).get("kind")
        for row in boq_c["items"]
        if row["discipline"] == "electrical"
    }
    assert "ev_charger" in electrical_kinds
    inventory_c = _assert_installed_solar_inventory(run_c, calc_c["solar"], boq_c)
    assert all(
        row["discipline"] == "electrical"
        for row in boq_c["items"]
        if row["price_snapshot"].get("catalog_resolution", {}).get("kind")
        in electrical_kinds
        and row["price_snapshot"].get("catalog_resolution", {}).get("kind")
        in {
            "ev_charger",
            "pv_module",
            "solar_inverter",
            "solar_protection",
            "solar_mounting",
        }
    )
    assert any(row["discipline"] == "sanitary" for row in boq_c["items"])
    _assert_boq_truth(boq_c)

    # D: different daily usage, EV energy, panel rating, and roof area must
    # change Solar sizing and the generated material quantities.
    project_d = await create_owned("P28H API Scenario D")
    brief_d = await _create_brief_spec(
        async_client, auth_headers_fixture, project_d["id"]
    )
    spec_d = await _revise_spec(
        async_client,
        auth_headers_fixture,
        project_d["id"],
        brief_d["spec_id"],
        {
            "program.floor_count": 1,
            "program.bedroom_count": 3,
            "program.bathroom_count": 3,
            "program.has_ev": True,
            "electrical.phases": 3,
            "electrical.voltage": 230.0,
            "electrical.voltage_ll": 400.0,
            "electrical.loads": ac_loads,
            "solar.intent": "installed",
            "solar.system_type": "on_grid",
            "solar.target_load_ids": [load["id"] for load in ac_loads],
            "solar.ac_hours_per_day": {
                "AC-LIVING": 6.0,
                "AC-BEDROOM-2": 10.0,
                "AC-BEDROOM-3": 12.0,
            },
            "solar.ev_kwh_per_day": 18.0,
            "solar.peak_sun_hours": 5.0,
            "solar.derate": 0.8,
            "solar.panel_watt": 450.0,
            "solar.roof_area_m2": 120.0,
            "ev.charger_power_kw": 7.0,
        },
    )
    run_d, calc_d, boq_d = await _run_design(
        async_client, auth_headers_fixture, project_d["id"], spec_d["id"]
    )
    assert calc_d["solar"]["target_daily_kwh"] == pytest.approx(68.4)
    assert calc_d["solar"]["target_daily_kwh"] != calc_c["solar"]["target_daily_kwh"]
    assert calc_d["solar"]["panel_count"] != calc_c["solar"]["panel_count"]
    assert calc_d["solar"]["pv_kw"] != calc_c["solar"]["pv_kw"]
    inventory_d = _assert_installed_solar_inventory(run_d, calc_d["solar"], boq_d)
    assert inventory_d.keys() == inventory_c.keys()
    assert inventory_d["pv_module"] != inventory_c["pv_module"]
    _assert_boq_truth(boq_d)

    # G: the same persisted spec run twice gets different persistence IDs but
    # an identical semantic calculation/BOQ hash.
    run_g, calc_g, boq_g = await _run_design(
        async_client, auth_headers_fixture, project_c["id"], spec_c["id"]
    )
    (tmp_path / "semantic-roundtrip-source.json").write_text(json.dumps({
        "scope": "ACTUAL_SAME_SPEC_API_RESULTS_BEFORE_UNCHANGED_SEMANTIC_ASSERT",
        "run_c": run_c, "calc_c": calc_c, "boq_c": boq_c,
        "run_g": run_g, "calc_g": calc_g, "boq_g": boq_g,
    }, indent=2, default=str), encoding="utf-8")
    assert run_g["id"] != run_c["id"]
    from tests.helpers.same_spec_mep_source import assert_same_physical_mep_basis

    assert_same_physical_mep_basis(run_c, run_g, calc_c, calc_g)
    assert _semantic_result_hash(run_g["id"], calc_g, boq_g) == _semantic_result_hash(run_c["id"], calc_c, boq_c), {
        "electrical": _first_difference(calc_c["electrical"], calc_g["electrical"]),
        "solar": _first_difference(calc_c["solar"], calc_g["solar"]),
    }
    assert _assert_installed_solar_inventory(run_g, calc_g["solar"], boq_g) == inventory_c
    _assert_boq_truth(boq_g)

    semantic_keys = {
        "SLD": "topology_model_hash",
        "LOAD-SCHEDULE": "panel_schedule_model_hash",
        "PIPE-LAYOUT": "route_model_hash",
        "BOQ-ELEC": "boq_truth_hash",
        "FLR-PLAN-DXF": "drawing_set_model_hash",
    }
    from app.services.exports import ExportService, _build_generator_input

    async with async_sessionmaker(test_engine, expire_on_commit=False)() as session:
        data = await ExportService()._load_generation_data(session, uuid.UUID(run_c["id"]))
        source_input = _build_generator_input(*data)
    (tmp_path / "source-input.json").write_text(json.dumps(asdict(source_input), indent=2, default=str), encoding="utf-8")
    repeat_receipts = {}
    for document_code, semantic_key in semantic_keys.items():
        artifact_c = await _generate_export(
            async_client,
            auth_headers_fixture,
            run_c["id"],
            document_code,
        )
        artifact_g = await _generate_export(
            async_client,
            auth_headers_fixture,
            run_g["id"],
            document_code,
        )
        repeat_receipts[document_code] = {
            name: {"export_id": artifact["export_id"], "sha256": artifact["sha256"],
                   "semantic_key": semantic_key, "semantic_hash": artifact["metadata"].get(semantic_key)}
            for name, artifact in (("first", artifact_c), ("repeat", artifact_g))}
        (tmp_path / "repeat-export-receipts.json").write_text(json.dumps(repeat_receipts, indent=2), encoding="utf-8")
        if document_code == "FLR-PLAN-DXF":
            # Retain one delivered ZIP,not duplicate full C/G export galleries.
            (tmp_path / "package.zip").write_bytes(artifact_c["content"])
            pair = []
            for artifact in (artifact_c, artifact_g):
                with zipfile.ZipFile(io.BytesIO(artifact["content"])) as bundle:
                    manifest = json.loads(bundle.read("manifest.json"))
                    pair.append(json.loads(bundle.read(manifest["drawing_set"]["proofs"]["model"])))
            (tmp_path / "delivered-drawing-pair.json").write_text(json.dumps(pair, indent=2), encoding="utf-8")
            _assert_drawing_placement_identity(pair)
        assert artifact_g["export_id"] != artifact_c["export_id"]
        assert len(str(artifact_c["metadata"].get(semantic_key) or "")) == 64
        assert artifact_g["metadata"][semantic_key] == (
            artifact_c["metadata"][semantic_key]
        ), (
                f"{document_code} {semantic_key} changed across an identical rerun; "
                + _first_difference(
                    _artifact_semantic_trace(artifact_c, document_code),
                    _artifact_semantic_trace(artifact_g, document_code),
                )
            )

    # F: an old explicit has_solar=false remains none and still completes.
    project_f = await project_factory(name="P28H API Scenario F")
    brief_f = await _create_brief_spec(
        async_client, auth_headers_fixture, project_f["id"]
    )
    spec_f = await _revise_spec(
        async_client,
        auth_headers_fixture,
        project_f["id"],
        brief_f["spec_id"],
        {
            "program.floor_count": 1,
            "program.bathroom_count": 2,
            "program.has_solar": False,
            "electrical.phases": 1,
        },
    )
    run_f, calc_f, boq_f = await _run_design(
        async_client, auth_headers_fixture, project_f["id"], spec_f["id"]
    )
    assert run_f["input_snapshot"]["solar_intent"]["value"] == "none"
    assert calc_f["solar"]["intent"] == "none"
    assert calc_f["solar"]["skipped"] is True
    assert not any(
        str(row["price_snapshot"].get("catalog_resolution", {}).get("kind", ""))
        .startswith("solar")
        or row["price_snapshot"].get("catalog_resolution", {}).get("kind")
        == "pv_module"
        for row in boq_f["items"]
    )
    _assert_boq_truth(boq_f)

    # E: incomplete off-grid input fails closed at the design-run API before
    # any artifact can be accepted.
    project_e = await create_owned("P28H API Scenario E")
    brief_e = await _create_brief_spec(
        async_client, auth_headers_fixture, project_e["id"]
    )
    spec_e = await _revise_spec(
        async_client,
        auth_headers_fixture,
        project_e["id"],
        brief_e["spec_id"],
        {
            "program.floor_count": 1,
            "program.bathroom_count": 1,
            "electrical.loads": [
                {
                    "id": "AC-LIVING",
                    "name": "AC Living",
                    "type": "air_conditioner",
                    "power_w": 1800.0,
                    "quantity": 1,
                    "source": "user",
                }
            ],
            "solar.intent": "installed",
            "solar.system_type": "off_grid",
            "solar.target_load_ids": ["AC-LIVING"],
        },
    )
    failed = await async_client.post(
        f"/api/v1/projects/{project_e['id']}/design-runs",
        json={"spec_id": spec_e["id"]},
        headers=auth_headers_fixture,
    )
    assert failed.status_code == 409, failed.text[:1500]
    detail = failed.json()["detail"]
    assert detail["code"] == "NEEDS_ENGINEER_INPUT", detail
    assert "off-grid Solar requires" in detail["message"], detail


async def test_phase28i_price_book_mutation_changes_only_price_derived_outputs(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
    canonical_standard_profile: str,
    phase28i_price_books: dict[str, Any],
    tmp_path: Path,
) -> None:
    """The same spec must preserve calculations/quantities across price books."""

    assert canonical_standard_profile
    project = await project_factory(name="P28I price mutation")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    brief = await _create_brief_spec(
        async_client,
        auth_headers_fixture,
        project["id"],
    )
    spec = await _revise_spec(
        async_client,
        auth_headers_fixture,
        project["id"],
        brief["spec_id"],
        {
            "program.floor_count": 1,
            "program.bedroom_count": 2,
            "program.bathroom_count": 2,
            "program.layout_variant": "wet_core_left",
            "program.has_ev": False,
            "electrical.phases": 1,
            "solar.intent": "none",
            "solar.system_type": "on_grid",
        },
    )
    run_base, calc_base, boq_base = await _run_design(
        async_client,
        auth_headers_fixture,
        project["id"],
        spec["id"],
        phase28i_price_books["baseline_id"],
    )
    run_changed, calc_changed, boq_changed = await _run_design(
        async_client,
        auth_headers_fixture,
        project["id"],
        spec["id"],
        phase28i_price_books["changed_id"],
    )
    assert run_base["price_book_id"] == phase28i_price_books["baseline_id"]
    assert run_changed["price_book_id"] == phase28i_price_books["changed_id"]
    _assert_boq_truth(boq_base)
    _assert_boq_truth(boq_changed)

    circuit_fields = (
        "circuit_id",
        "type",
        "load_va",
        "demand_load_va",
        "current_a",
        "phase",
        "poles",
        "breaker_a",
        "ic_ka",
        "wire_mm2",
        "conductor_count",
        "ground_wire_mm2",
        "conduit_size_mm",
        "route_length_m",
        "voltage_drop_pct",
        "rcd_type",
        "requires_rcd",
    )

    def circuit_projection(calculations: dict[str, dict[str, Any]]) -> list[dict]:
        return sorted(
            (
                {field: row.get(field) for field in circuit_fields}
                for row in _electrical_circuits(calculations)
            ),
            key=lambda row: str(row["circuit_id"]),
        )

    assert circuit_projection(calc_base) == circuit_projection(calc_changed)
    assert calc_base["solar"] == calc_changed["solar"]

    def boq_rows_by_key(boq: dict[str, Any]) -> dict[tuple[str, str, str], dict]:
        return {
            (
                str(row.get("discipline") or ""),
                str(
                    row.get("price_snapshot", {})
                    .get("catalog_resolution", {})
                    .get("code_hint")
                    or ""
                ),
                str(row.get("description") or ""),
            ): row
            for row in boq["items"]
        }

    base_rows = boq_rows_by_key(boq_base)
    changed_rows = boq_rows_by_key(boq_changed)
    assert set(base_rows) == set(changed_rows)
    target_code = phase28i_price_books["target_code"]
    target_keys = sorted(key for key in base_rows if key[1] == target_code)
    assert target_keys
    heater_quantity = sum(
        Decimal(str(circuit.get("quantity") or 1))
        for circuit in _electrical_circuits(calc_base)
        if circuit.get("type") == "water_heater"
    )
    assert (
        sum(Decimal(str(base_rows[key]["quantity"])) for key in target_keys)
        == heater_quantity
    )
    for key, base_row in base_rows.items():
        changed_row = changed_rows[key]
        assert changed_row["quantity"] == base_row["quantity"], key
        assert changed_row["unit"] == base_row["unit"], key
        if key not in target_keys:
            assert changed_row["unit_price_thb"] == base_row["unit_price_thb"], key
            assert changed_row["total_price_thb"] == base_row["total_price_thb"], key

    expected_delta = Decimal("0")
    for target_key in target_keys:
        base_target = base_rows[target_key]
        changed_target = changed_rows[target_key]
        base_price = Decimal(str(base_target["unit_price_thb"]))
        changed_price = Decimal(str(changed_target["unit_price_thb"]))
        quantity = Decimal(str(base_target["quantity"]))
        assert base_price == phase28i_price_books["baseline_unit_price"]
        assert changed_price == phase28i_price_books["changed_unit_price"]
        expected_delta += quantity * (changed_price - base_price)
        assert (
            base_target["price_snapshot"]["price_book_id"]
            == phase28i_price_books["baseline_id"]
        )
        assert (
            changed_target["price_snapshot"]["price_book_id"]
            == phase28i_price_books["changed_id"]
        )
    expected_delta = expected_delta.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    actual_delta = (
        Decimal(str(boq_changed["grand_total_thb"]))
        - Decimal(str(boq_base["grand_total_thb"]))
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    assert actual_delta == expected_delta

    export_base = await _generate_export(
        async_client,
        auth_headers_fixture,
        run_base["id"],
        "BOQ-ELEC",
    )
    export_changed = await _generate_export(
        async_client,
        auth_headers_fixture,
        run_changed["id"],
        "BOQ-ELEC",
    )
    assert export_base["sha256"] != export_changed["sha256"]
    assert export_base["metadata"]["boq_truth_hash"] != (
        export_changed["metadata"]["boq_truth_hash"]
    )

    for artifact, expected_rows in (
        (export_base, [base_rows[key] for key in target_keys]),
        (export_changed, [changed_rows[key] for key in target_keys]),
    ):
        workbook = load_workbook(io.BytesIO(artifact["content"]), data_only=False)
        sheet = workbook["BOQ-ELEC"]
        for expected_row in expected_rows:
            row_number = next(
                row
                for row in range(1, sheet.max_row + 1)
                if sheet.cell(row, 2).value == expected_row["description"]
            )
            assert Decimal(str(sheet.cell(row_number, 5).value)) == Decimal(
                str(expected_row["quantity"])
            )
            assert Decimal(str(sheet.cell(row_number, 7).value)) == Decimal(
                str(expected_row["unit_price_thb"])
            )
            assert sheet.cell(row_number, 8).value == (
                f"=ROUND(E{row_number}*G{row_number},2)"
            )


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("issue", [
    "wire_minimum", "pump_membership", "implicit_ac", "utility_access", "bedroom_access", "bathroom_access", "public_status",
])
async def test_phase28i_report_real_api_source_design_constraints(
    request: pytest.FixtureRequest, tmp_path: Path, issue: str,
) -> None:
    """Assert report design constraints on real persisted API results before CAD.

    Auth fixtures are initialized by usefixtures, not printed as pytest argument
    reprs in expected RED tracebacks. No engine/DB/materializer is mocked.
    """
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    create_project = request.getfixturevalue("project_factory")
    project = await create_project(name=f"P28I report RED {issue}")
    (tmp_path / "owned-project.json").write_text(
        json.dumps({"project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_RED"}), encoding="utf-8",
    )
    prompt = (
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m "
        "depth 20 m facing north north aligns with front budget 2.5 million "
        "4 people parking 1 car architecture electrical sanitary structural BOQ "
        "gable roof solar-ready"
    )
    brief = await _create_brief_spec(client, headers, project["id"], content=prompt)
    spec = await _revise_spec(
        client, headers, project["id"], brief["spec_id"],
        {"electrical.phases": 3, "electrical.voltage": 230.0, "electrical.voltage_ll": 400.0},
    )
    run, calculations, _boq = await _run_design(client, headers, project["id"], spec["id"])
    assert run["project_id"] == project["id"]
    snapshot = run["input_snapshot"]["architecture_geometry"]
    assert snapshot["spec_id"] == spec["id"] and snapshot["design_run_id"] == run["id"]
    circuits = _electrical_circuits(calculations)
    source_rooms = {row["id"]: row for row in snapshot["rooms"]}
    evidence = {"issue": issue, "project_id": project["id"], "spec_id": spec["id"],
                "design_run_id": run["id"], "circuits": circuits, "rooms": snapshot["rooms"],
                "floors": snapshot["floors"], "openings": snapshot["openings"]}
    (tmp_path / "report-source-readback.json").write_text(
        json.dumps(evidence, indent=2, default=str), encoding="utf-8",
    )
    if issue == "public_status":
        response = await client.get(f"/api/v1/projects/{project['id']}/canvas-data",
                                    params={"run_id": run["id"]}, headers=headers)
        assert response.status_code == 200, response.text
        for floor in snapshot["floors"]:
            local = {key: row for key, row in source_rooms.items() if row["floor_id"] == floor["id"]}
            graph = nx.Graph()
            graph.add_nodes_from(["exterior", *local])
            from app.services.calculators.opening_layout import is_room_passage

            for door in snapshot["openings"]:
                if is_room_passage(str(door.get("opening_type", "")), door.get("opening_subtype")) and door["floor_id"] == floor["id"]:
                    graph.add_edge(door["room_id"], door.get("connects_to_room_id") or "exterior")
            roots = ["exterior"] if floor["floor_number"] == 1 else [
                key for key, row in local.items() if row["room_type"] in {"hallway", "corridor", "landing"}]
            assert roots
            blocked = set()
            for target in local:
                allowed = {"exterior", target, *(key for key, row in local.items()
                            if row["room_type"] not in {"bedroom", "bathroom"})}
                if not any(nx.has_path(graph.subgraph(allowed), root, target) for root in roots):
                    blocked.add(target)
            actual = next(row for row in response.json()["floors"] if row["floor_id"] == floor["id"])
            expected = "incomplete" if blocked else "complete"
            assert actual["circulation_status"] == expected, "CANVAS_PRIVATE_TRANSIT_FALSE_COMPLETE"
            assert actual["public_access_status"] == expected
            assert set(actual["public_access_blocked_room_ids"]) == blocked
        return
    if issue == "wire_minimum":
        assert {"lighting", "receptacle", "air_conditioner", "pump"} <= {row["type"] for row in circuits}
        violations = [{"circuit_id": row["circuit_id"], "type": row["type"],
                       "wire_mm2": row["wire_mm2"], "minimum_wire_size_mm2": row["minimum_wire_size_mm2"]}
            for row in circuits if float(row["wire_mm2"]) < float(row["minimum_wire_size_mm2"])]
        assert violations == [], f"R16-E601-1/R16-E602-1: real persisted wire is below declared minimum: {violations}"
    elif issue == "pump_membership":
        assert len([row for row in circuits if row["type"] == "pump"]) > 0
        invented = [{"circuit_id": row["circuit_id"], "source_room_ids": row.get("source_room_ids", []),
                     "room_ids": row.get("room_ids", [])}
            for row in circuits if row["type"] == "pump"
            and not row.get("source_room_ids") and row.get("room_ids")]
        assert invented == [], f"R16-E201-2: geometry fallback fabricated physical pump membership: {invented}"
    elif issue == "implicit_ac":
        assert any(row["type"] == "air_conditioner" for row in circuits)
        assert {"parking", "hallway"} <= {row["room_type"] for row in source_rooms.values()}
        unexpected = [{"circuit_id": row["circuit_id"], "room_id": key,
                       "room_type": source_rooms[key]["room_type"], "load_va": row["connected_load_va"]}
            for row in circuits if row["type"] == "air_conditioner"
            for key in row["room_ids"]
            if source_rooms[key]["room_type"] in {"parking", "utility", "utility_room", "hallway"}]
        assert unexpected == [], f"R16-E201-1/R16-E202-1: real API created unselected unconditioned-room AC: {unexpected}"
    else:
        floor_number = 1 if issue == "utility_access" else 2
        floor_ids = {row["id"] for row in snapshot["floors"] if row["floor_number"] == floor_number}
        rooms = {key: row for key, row in source_rooms.items() if row["floor_id"] in floor_ids}
        target_types = {"utility", "utility_room"} if issue == "utility_access" else {
            "bedroom" if issue == "bedroom_access" else "bathroom",
        }
        targets = [key for key, row in rooms.items() if row["room_type"] in target_types]
        assert len(targets) > 0 and len(floor_ids) == 1
        graph = nx.Graph()
        graph.add_nodes_from(["exterior", *rooms])
        for door in snapshot["openings"]:
            if door["floor_id"] not in floor_ids:
                continue
            # Only authenticated room-to-room passages provide an additional walking edge.
            passage = door["opening_type"] == "opening" and door["opening_subtype"] == "cased_opening"
            if passage:
                assert door["properties"]["source_rule"] == "brief_room_cased_opening_v1"
                assert door["properties"]["source_status"] == "derived_preliminary"
                assert door["connects_to_room_id"] in rooms and door["connects_to_room_id"] != door["room_id"]
                assert door["sill_height_m"] == 0 and door["width_m"] > 0 and door["height_m"] > 0
                assert any(wall["id"] == door["wall_segment_id"] and wall["room_id"] == door["room_id"]
                           and wall["floor_id"] == door["floor_id"] for wall in snapshot["walls"])
            if door["opening_type"] == "door" or passage:
                assert door["room_id"] in rooms
                other = door.get("connects_to_room_id") or "exterior"
                assert other == "exterior" or other in rooms
                graph.add_edge(door["room_id"], other)
        roots = ["exterior"] if floor_number == 1 else [
            key for key, row in rooms.items() if row["room_type"] in {"hallway", "corridor", "landing"}
        ]
        assert len(roots) > 0
        blocked_rooms: list[dict[str, Any]] = []
        for target in targets:
            allowed = {"exterior", target, *(key for key, row in rooms.items()
                if row["room_type"] not in {"bedroom", "bathroom"})}
            public_graph = graph.subgraph(allowed)
            if not any(nx.has_path(public_graph, root, target) for root in roots):
                blocked_rooms.append({"room_id": target, "room_name": rooms[target]["name"],
                    "existing_paths": [nx.shortest_path(graph, root, target)
                        for root in roots if nx.has_path(graph, root, target)]})
        issue_id = "R16-A201-2" if floor_number == 1 else "R16-A202-1"
        assert blocked_rooms == [], f"{issue_id}: real persisted {issue} requires private transit: {blocked_rooms}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("audit", ["numeric", "layout"])
async def test_phase28i_report_actual_pump_pdf_roundtrip(
    request: pytest.FixtureRequest, tmp_path: Path, audit: str,
) -> None:
    """NEW actual PUMP PDF, not the unavailable historical report artifact."""
    import pymupdf

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    create_project = request.getfixturevalue("project_factory")
    project = await create_project(name=f"P28I report PUMP {audit}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_PUMP"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    artifact = await _generate_export(client, headers, run["id"], "PUMP-CALC")
    assert artifact["content"].startswith(b"%PDF-")
    metadata = artifact["metadata"]
    manifest = metadata["house_manifest"]
    assert manifest["project_id"] == project["id"]
    assert manifest["spec_id"] == brief["spec_id"] and manifest["design_run_id"] == run["id"]
    bound = [row for row in manifest["documents"] if row["doc_code"] == "PUMP-CALC"]
    assert len(bound) == 1
    assert bound[0]["export_id"] == artifact["export_id"]
    assert bound[0]["file_hash_sha256"] == artifact["sha256"]
    assert metadata["engineer_review_required"] is True
    assert metadata["renderer_calculation_policy"] == "display_only"
    source = calculations["sanitary"]
    (tmp_path / "PUMP-CALC.pdf").write_bytes(artifact["content"])
    (tmp_path / "source-export-readback.json").write_text(json.dumps({
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "export_id": artifact["export_id"], "file_sha256": artifact["sha256"],
        "metadata": metadata, "sanitary_source": source}, indent=2, default=str), encoding="utf-8")
    with pymupdf.open(stream=artifact["content"], filetype="pdf") as document:
        # The portrait report carries a full identity in PDF metadata and a
        # compact audit reference on each page. Validate both independently.
        assert document.metadata["subject"] == (
            f"Design run {run['id']} | Model {metadata['source_model_hash'][:16]}"
        )
        assert document.page_count == 2
        for page in document:
            # PUMP-CALC uses the unified portrait A4 report (210 x 297 mm).
            assert page.rect.width * 25.4 / 72 == pytest.approx(210, abs=0.01)
            assert page.rect.height * 25.4 / 72 == pytest.approx(297, abs=0.01)
            assert f"REF: {run['id'][:8].upper()}" in page.get_text(), "PUMP footer lost actual source run"
        if audit == "numeric":
            basis = source["demand_basis"]
            pump = source["pump_basis"]
            exact_lpm = Decimal(str(source["wsfu"]["calculation_peak_flow_lpm"]))
            q_m3_s = exact_lpm / Decimal(60000)
            assert Decimal(str(pump["flow_m3_s"])) == pytest.approx(q_m3_s, abs=Decimal("1e-12"))
            expected_power = (Decimal(str(pump["fluid_density_kg_m3"])) * Decimal(str(pump["gravity_m_s2"]))
                * q_m3_s * Decimal(str(pump["head_m"])) / Decimal(str(pump["efficiency"])))
            expected_daily = (Decimal(str(basis["occupants"])) * Decimal(str(basis["demand_l_per_person_day"]))
                + Decimal(str(basis["special_demand_l"])))
            # The portrait renderer prints L/min at six places and m³/s at
            # eight. Retain the full-precision source check above rounding.
            rows = [(0, "Occupants", Decimal(str(basis["occupants"])), "0.0001"),
                (0, "Total daily demand", expected_daily, "0.0001"),
                (1, "(Peak flow)", exact_lpm, "0.1"),
                (1, "Calculation flow", exact_lpm, "0.000001"),
                (1, "Flow Q", q_m3_s, "0.00000001"),
                (1, "Total head", Decimal(str(pump["head_m"])), "0.0001"),
                (1, "Input power", expected_power, "0.1"),
                (1, "Main supply", Decimal(str(source["route_constraints"]["main_supply_diameter_mm"])), "0.0001"),
                (1, "Supply branch", Decimal(str(source["route_constraints"]["supply_diameter_mm"])), "0.0001"),
                (1, "Supply riser", Decimal(str(source["route_constraints"]["riser_supply_diameter_mm"])), "0.0001")]
            from tests.helpers.report_pump_roles import input_nominal, pump_numeric_cell
            assert source["route_constraints"]["main_supply_diameter_mm"] == input_nominal(run["input_snapshot"]["sanitary"], "main")
            for page_index, label, expected, precision in rows:
                actual = Decimal(pump_numeric_cell(document[page_index], label)["value"])
                assert actual == expected.quantize(Decimal(precision), rounding=ROUND_HALF_UP), (
                    f"R16-PUMP-1: PDF row {label} differs from independently recomputed source", actual, expected)
        else:
            outside = []
            for page in document:
                for block in page.get_text("dict")["blocks"]:
                    for line in block.get("lines", []):
                        for span in line["spans"]:
                            if span["text"].strip() and not page.rect.contains(pymupdf.Rect(span["bbox"])):
                                outside.append({"page": page.number + 1, "text": span["text"],
                                    "bbox_pt": span["bbox"], "page_pt": tuple(page.rect)})
                page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5)).save(tmp_path / f"PUMP-CALC-page-{page.number + 1}.png")
            (tmp_path / "layout-errors.json").write_text(json.dumps(outside, indent=2), encoding="utf-8")
            assert outside == [], f"R16-PUMP-1/R16-X-1: actual PUMP PDF text extends outside page: {outside}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("issue", ["runtime_area", "single_frontage", "building_setback", "roof_lot_containment"])
async def test_phase28i_report_actual_site_source_constraints(
    request: pytest.FixtureRequest, tmp_path: Path, issue: str,
) -> None:
    """Source-declared geometry consistency, not legal setback certification."""
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    create_project = request.getfixturevalue("project_factory")
    project = await create_project(name=f"P28I report SITE {issue}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_SITE"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    snapshot = run["input_snapshot"]
    architecture = snapshot["architecture_geometry"]
    assert architecture["project_id"] == project["id"]
    assert architecture["spec_id"] == brief["spec_id"] and architecture["design_run_id"] == run["id"]
    ancillary = architecture["ancillary_geometry"]
    site = sorted(ancillary["site_boundary_vertices"], key=lambda row: row["vertex_order"])
    assert len(site) == 4 and snapshot["orientation"]["value"] == "north"
    assert len({row["x_m"] for row in site}) == len({row["y_m"] for row in site}) == 2
    lo_x, hi_x = min(row["x_m"] for row in site), max(row["x_m"] for row in site)
    lo_y, hi_y = min(row["y_m"] for row in site), max(row["y_m"] for row in site)
    (tmp_path / "source-readback.json").write_text(json.dumps({
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "input_snapshot": snapshot, "architecture_calculation": calculations["architecture"]},
        indent=2, default=str), encoding="utf-8")
    if issue == "runtime_area":
        area_sqw = (hi_x - lo_x) * (hi_y - lo_y) / 4.0
        assert area_sqw == 50.0, "Brief/site rectangle must retain explicit50sqwah"
        assert snapshot["land_area_sqw"]["value"] == area_sqw, (
            "R16-A101-1/R16-X-1: real design run land area differs from its own explicit site",
            snapshot["land_area_sqw"], area_sqw)
        assert snapshot["land_area_sqw"]["provenance"]["source"] == "user"
    elif issue == "single_frontage":
        marked = [row for row in site if row["properties"].get("is_road_frontage")]
        assert len(marked) == 1, (
            "R16-A101-3: single-front brief became multiple frontage edges",
            [{"id": row["id"], "vertex_order": row["vertex_order"]} for row in marked])
    else:
        rules = site[0]["properties"]["setback_rules"]
        assert set(rules) == {"front_m", "rear_m", "left_m", "right_m"}
        bounds = (lo_x, lo_y, hi_x, hi_y)
        points = ancillary["roof_plane_boundary_vertices"]
        issue_id = "R16-A301-2"
        if issue == "building_setback":
            bounds = (lo_x + rules["left_m"], lo_y + rules["front_m"],
                      hi_x - rules["right_m"], hi_y - rules["rear_m"])
            points = architecture["boundaries"]
            issue_id = "R16-A101-1"
        assert len(points) > 0 and bounds[0] < bounds[2] and bounds[1] < bounds[3]
        # One micrometre numerical tolerance; physical source geometry is metres.
        violations = [{"source_id": row["id"], "x_m": row["x_m"], "y_m": row["y_m"],
            "signed_clearance_m": min(row["x_m"] - bounds[0], row["y_m"] - bounds[1],
                                      bounds[2] - row["x_m"], bounds[3] - row["y_m"])}
            for row in points if not (bounds[0] - 1e-6 <= row["x_m"] <= bounds[2] + 1e-6
                                  and bounds[1] - 1e-6 <= row["y_m"] <= bounds[3] + 1e-6)]
        assert violations == [], f"{issue_id}: real {issue} contradicts declared bounds {bounds}: {violations}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("field,aliases,number", [
    ("land_area_sqw", ["area_sqw", "lot_area", "area_sqwah", "land_area_sqw"], 55.),
    ("side_setback_m", ["side_setback_m", "setback_side", "setback_side_m"], 1.75),
])
async def test_phase28i_actual_site_alias_revision_roundtrip(
    request: pytest.FixtureRequest, tmp_path: Path, field: str, aliases: list[str], number: float,
) -> None:
    """Real revised spec, immutable DB readback and runtime, without core replacements."""
    from app.models.bim_core import ProjectSpec

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I SITE ALIAS {field}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_SITE_ALIAS_REVISION"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"))
    leaf = {"value": number, "source": "user", "confidence": .96, "source_ref": "explicit-site-revision"}
    edits: dict[str, Any] = {f"site.{aliases[0]}": leaf}
    if field == "land_area_sqw":
        edits["site.plot_depth_m"] = 22.
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        previous = await session.get(ProjectSpec, uuid.UUID(brief["spec_id"]))
        assert previous is not None
        original_spec_before = deepcopy(previous.spec_json)
    revised = await _revise_spec(client, headers, project["id"], brief["spec_id"], edits)
    run, calculations, _boq = await _run_design(client, headers, project["id"], revised["id"])
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        original = await session.get(ProjectSpec, uuid.UUID(brief["spec_id"]))
        persisted = await session.get(ProjectSpec, uuid.UUID(revised["id"]))
        assert original is not None and persisted is not None
        original_spec_after = deepcopy(original.spec_json)
        original_site, actual_site = deepcopy(original.spec_json["site"]), deepcopy(persisted.spec_json["site"])
    snapshot = run["input_snapshot"]
    architecture = snapshot["architecture_geometry"]
    site_vertices = sorted(architecture["ancillary_geometry"]["site_boundary_vertices"],
                           key=lambda row: row["vertex_order"])
    assert architecture["project_id"] == project["id"] and architecture["spec_id"] == revised["id"]
    assert architecture["design_run_id"] == run["id"] and len(site_vertices) == 4
    (tmp_path / "site-alias-readback.json").write_text(json.dumps({
        "project_id": project["id"], "original_spec_id": brief["spec_id"], "spec_id": revised["id"],
        "design_run_id": run["id"], "field": field, "aliases": aliases, "expected_leaf": leaf,
        "original_site": original_site, "revised_site": actual_site, "snapshot": snapshot,
        "original_spec_before": original_spec_before, "original_spec_after": original_spec_after,
        "site_vertices": site_vertices, "calculations": calculations}, indent=2, default=str), encoding="utf-8")
    assert all(actual_site[name] == leaf for name in aliases), ("R16-A101-1 alias revision divergence", field, actual_site)
    assert snapshot[field]["value"] == number and snapshot[field]["provenance"] == {
        "source": "user", "confidence": .96, "is_assumption": False,
        "source_ref": "explicit-site-revision", "standard_ref": None}
    assert original_spec_after == original_spec_before, "Previous immutable spec JSON changed"
    assert original_site["lot_area"]["value"] == 50.
    if field == "land_area_sqw":
        assert (max(row["x_m"] for row in site_vertices)-min(row["x_m"] for row in site_vertices)) * (
            max(row["y_m"] for row in site_vertices)-min(row["y_m"] for row in site_vertices)) / 4. == number
    else:
        assert site_vertices[0]["properties"]["setback_rules"]["left_m"] == number
        assert site_vertices[0]["properties"]["setback_rules"]["right_m"] == number


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("floor_number", [1, 2])
@pytest.mark.parametrize("criterion", ["light_ids", "controlled_stair_light_ids"])
async def test_phase28i_report_actual_stair_lighting_inventory(
    request: pytest.FixtureRequest, tmp_path: Path, floor_number: int, criterion: str,
) -> None:
    """Inspect actual persisted devices, not a replacement placement engine."""
    from app.models.geometry_runtime import ElectricalDevicePlacement

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    create_project = request.getfixturevalue("project_factory")
    project = await create_project(name=f"P28I report STAIR {floor_number} {criterion}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_STAIR"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    architecture = run["input_snapshot"]["architecture_geometry"]
    assert (architecture["project_id"], architecture["spec_id"], architecture["design_run_id"]) == (
        project["id"], brief["spec_id"], run["id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        persisted = (await session.execute(select(ElectricalDevicePlacement).where(
            ElectricalDevicePlacement.design_run_id == uuid.UUID(run["id"]),
            ElectricalDevicePlacement.project_id == uuid.UUID(project["id"]),
        ))).scalars().all()
        devices = [{"id": str(row.id), "device_type": row.device_type,
                    "room_id": None if row.room_id is None else str(row.room_id), "floor_id": str(row.floor_id),
                    "x_m": float(row.x_m), "y_m": float(row.y_m),
                    "properties": row.properties} for row in persisted]
    circuits = _electrical_circuits(calculations)
    assert sum(row["device_type"] == "light" for row in devices) == sum(
        int(row["quantity"]) for row in circuits if row["type"] == "lighting") > 0
    coverage = stair_floor_coverage(architecture, devices, floor_number)
    (tmp_path / "stair-source-readback.json").write_text(json.dumps({
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "criterion": criterion, "coverage": coverage, "devices": devices,
        "architecture_geometry": architecture, "circuits": circuits}, indent=2, default=str), encoding="utf-8")
    missing = [row for row in coverage if not row[criterion]]
    assert missing == [], f"R16-E101-1/R16-E102-1: real persisted stair {criterion} missing: {missing}"
    from app.services.exports import ExportService, _build_generator_input

    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        generation_data = await ExportService()._load_generation_data(session, uuid.UUID(run["id"]))
        exported = _build_generator_input(*generation_data)
    assert exported.dxf_composition is not None
    projected = {str(row.id): row for row in exported.dxf_composition.devices}
    source_floors = {row["id"]: row["floor_number"] for row in architecture["floors"]}
    for device in devices:
        assert device["id"] in projected, f"ST5_EXPORT_DEVICE_MISSING: {device['id']}"
        drawing = projected[device["id"]]
        assert drawing.floor_number == source_floors[device["floor_id"]], (
            f"ST5_EXPORT_PHYSICAL_FLOOR_CHANGED: {device['id']} "
            f"expected={source_floors[device['floor_id']]} actual={drawing.floor_number}")
        assert drawing.x_mm == pytest.approx(device["x_m"] * 1000, abs=.001)
        assert drawing.y_mm == pytest.approx(device["y_m"] * 1000, abs=.001)
    import ezdxf
    from app.services.generators.drawing_conventions import APPID_SCAFFOLD
    from app.services.generators.dxf_architectural_views import draw_reflected_ceiling_view

    floor = next(row for row in exported.dxf_composition.floors if row.floor_number == floor_number)
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    view = draw_reflected_ceiling_view(
        document.modelspace(), floor, exported.dxf_composition.devices,
        offset_x=0, offset_y=0, audit_tag="actual-api-stair-rcp", ceiling_height_m=None,
        stair_sources=exported.dxf_composition.stair_sources,
    )
    assert view is not None, "ST6_RCP_VIEW_MISSING"
    actual_lights = {}
    for entity in document.modelspace().query("CIRCLE"):
        if not entity.has_xdata(APPID_SCAFFOLD):
            continue
        tags = [str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)]
        if "RCP_LIGHT" not in tags:
            continue
        identity = next(tag.split("=", 1)[1] for tag in tags if tag.startswith("device_id="))
        assert identity not in actual_lights, f"ST6_DUPLICATE_LIGHT_INK: {identity}"
        actual_lights[identity] = tuple(entity.dxf.center)[:2]
        fields = dict(tag.split("=", 1) for tag in tags if "=" in tag)
        for name in ("circuit_no", "poles", "load_va", "demand_load_va", "current_a"):
            assert float(fields[name]) == pytest.approx(float(getattr(projected[identity], name)), abs=.000001), (
                "ST6_RCP_LIGHT_NUMERIC_SOURCE_MISMATCH", identity, name)
        for name in ("description", "load_type", "phase"):
            assert fields[name] == getattr(projected[identity], name), (
                "ST6_RCP_LIGHT_SOURCE_MISMATCH", identity, name)
    expected_lights = {row["id"]: (row["x_m"] * 1000, row["y_m"] * 1000)
                       for row in devices if row["device_type"] == "light"
                       and source_floors[row["floor_id"]] == floor_number}
    assert set(actual_lights) == set(expected_lights), "ST6_RCP_LIGHT_INVENTORY_MISMATCH"
    for identity, point in expected_lights.items():
        assert actual_lights[identity] == pytest.approx(point, abs=.001)
    relations = {}
    for entity in document.modelspace():
        if not entity.has_xdata(APPID_SCAFFOLD):
            continue
        tags = [str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)]
        if not ({"RCP_CONTROL", "RCP_CONTROL_CONTINUATION"} & set(tags)):
            continue
        fields = dict(tag.split("=", 1) for tag in tags if "=" in tag)
        pair = (fields["switch_id"], fields["controlled_device_id"])
        assert pair not in relations, f"ST6_DUPLICATE_CONTROL: {pair}"
        relations[pair] = (entity, fields)
    expected_pairs = set()
    for switch in devices:
        if switch["device_type"] != "switch" or source_floors[switch["floor_id"]] != floor_number:
            continue
        for target_id in switch["properties"]["controlled_device_ids"]:
            pair = (switch["id"], target_id)
            expected_pairs.add(pair)
            assert pair in relations, f"ST6_CONTROL_RELATION_MISSING: {pair}"
            entity, fields = relations[pair]
            target = projected[target_id]
            if target.floor_number != floor_number:
                assert entity.dxftype() == "TEXT"
                assert "RCP_NOTE" in [str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)], (
                    "ST6_REMOTE_CONTROL_MUST_USE_PAPER_NOTE_RESERVATION")
                assert entity.dxf.text == f"{projected[switch['id']].label} TO {target.label} / E-1{target.floor_number:02d}"
                assert fields["target_floor"] == str(target.floor_number)
                assert entity.dxf.height > 0 and entity.dxf.invisible == 0
            else:
                assert entity.dxftype() == "LWPOLYLINE"
                from ezdxf.entities import LWPolyline
                points = list(cast(LWPolyline, entity).get_points("xyb"))
                assert len(points) >= 2 and any(abs(point[2]) > 0 for point in points)
                assert points[0][:2] == pytest.approx((switch["x_m"] * 1000, switch["y_m"] * 1000), abs=.001)
                assert points[-1][:2] == pytest.approx((target.x_mm, target.y_mm), abs=.001)
    assert set(relations) == expected_pairs
    from copy import deepcopy
    from app.services.generators.dxf_architectural_views import _rcp_devices_for_floor

    polygons = [(str(room["id"]), str(room.get("name", "")), room["boundary_vertices"])
                for room in floor.rooms]
    for corruption in ("unknown_floor", "missing_target", "foreign_group"):
        corrupted = deepcopy(exported.dxf_composition.devices)
        stair_switch = next(row for row in corrupted if row.device_type == "switch"
                            and row.floor_number == floor_number and row.properties.get("stair_shaft_id"))
        if corruption == "unknown_floor":
            stair_switch.floor_number = max(row.floor_number for row in exported.dxf_composition.floors) + 1
        elif corruption == "missing_target":
            stair_switch.properties["controlled_device_ids"] = [str(uuid.uuid4())]
        else:
            stair_switch.properties["control_group_id"] = str(uuid.uuid4())
        with pytest.raises(ValueError, match="RCP_.*(FLOOR|SOURCE|CONTROL)"):
            _rcp_devices_for_floor(floor, corrupted, polygons, exported.dxf_composition.stair_sources)
    document.saveas(tmp_path / f"actual-api-rcp-floor-{floor_number}.dxf")
    from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
    import fitz

    pdf = await LightingRCPGenerator().generate(exported)
    assert pdf.file_size_bytes == len(pdf.content)
    pdf_document = fitz.open(stream=pdf.content, filetype="pdf")
    assert pdf_document.page_count == len(exported.dxf_composition.floors)
    page_manifest = next(page for page in pdf.metadata["pages"] if page["floor_number"] == floor_number)
    expected_devices = {row["id"] for row in devices if row["device_type"] in {"light", "switch"}
                        and source_floors[row["floor_id"]] == floor_number}
    assert set(page_manifest["device_ids"]) == expected_devices
    page_text = pdf_document[page_manifest["sheet_index"] - 1].get_text()
    for identity in expected_devices:
        assert projected[identity].label in page_text, f"ST6_PDF_DEVICE_CODE_MISSING: {identity}"
    pdf_document.close()
    (tmp_path / "actual-api-lighting-rcp.pdf").write_bytes(pdf.content)


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("audit", ["counter_clearance", "dimensions_floor1", "dimensions_floor2"])
async def test_phase28i_report_actual_architectural_contributors(
    request: pytest.FixtureRequest, tmp_path: Path, audit: str,
) -> None:
    """Real API -> frozen DB -> export adapter -> actual architectural DXF parts."""
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_architectural_cad import (
        kitchen_counter_door_collisions, render_architectural_probe, verify_dimension_source_endpoints,
    )

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report ARCH {audit}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_ARCHITECTURE"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        actual_data = await ExportService()._load_generation_data(session, uuid.UUID(run["id"]))
        source = _build_generator_input(*actual_data)
    assert source.project_id == uuid.UUID(project["id"])
    assert source.spec_id == uuid.UUID(brief["spec_id"]) and source.design_run_id == uuid.UUID(run["id"])
    composition = source.dxf_composition
    assert composition is not None and len(composition.floors) == 2
    floor_number = 2 if audit == "dimensions_floor2" else 1
    floor = next(row for row in composition.floors if row.floor_number == floor_number)
    source_payload = json.dumps(asdict(source), sort_keys=True, default=str)
    document, proof = render_architectural_probe(floor, tmp_path)
    assert json.dumps(asdict(source), sort_keys=True, default=str) == source_payload
    collisions = kitchen_counter_door_collisions(document, floor) if audit == "counter_clearance" else []
    dimensions = verify_dimension_source_endpoints(document, floor, proof)
    path = tmp_path / f"partial-architecture-floor-{floor_number}.dxf"
    (tmp_path / "architecture-source-readback.json").write_text(json.dumps({
        "scope": "PARTIAL_ACTUAL_ARCHITECTURAL_DXF_NOT_FULL_EXPORT_OR_NATIVE",
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "source_payload_sha256": hashlib.sha256(source_payload.encode()).hexdigest(),
        "dxf_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "floor": asdict(floor),
        "audit": audit, "collisions": collisions, "dimension_proof": proof,
        "independent_dimensions": dimensions}, indent=2, default=str), encoding="utf-8")
    assert collisions == [], f"R16-A201-4: actual API export contributor counter/door overlap: {collisions}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("audit", ["own_label_overlap", "monochrome_pipe_distinction"])
async def test_phase28i_report_actual_sanitary_plan_component(
    request: pytest.FixtureRequest, tmp_path: Path, audit: str,
) -> None:
    """Fresh real API/DB P plan stages; not a complete/downloaded CAD export."""
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_sanitary_cad import (
        monochrome_pipe_signatures, own_label_pairs, render_actual_sanitary_plan_component,
        tags, verify_sanitary_component_inventory,
    )

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report SAN {audit}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_SANITARY"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (
        project["id"], brief["spec_id"], run["id"])
    document, record = render_actual_sanitary_plan_component(source, tmp_path / "component")
    fixture_inventory = verify_sanitary_component_inventory(source.dxf_composition, document, record)
    errors: list[dict[str, Any]] = []
    measurements = []
    for row in record["sheets"]:
        sid = row["sheet_id"]
        if audit == "own_label_overlap":
            pairs = own_label_pairs(document.layout(sid))
            measurements.extend(pairs)
            errors.extend(pair for pair in pairs if pair["overlap_area_mm2"] > 1e-8)
        else:
            signatures = monochrome_pipe_signatures(document, sid)
            assert {"CW", "DR", "VT"} <= set(signatures)
            measurements.append({"sheet_id": sid, "signatures": signatures})
            if signatures["CW"] == signatures["DR"]:
                errors.append({"sheet_id": sid, "signatures": signatures})
    (tmp_path / "sanitary-measurements.json").write_text(json.dumps({
        "audit": audit, "source": record, "fixture_inventory": fixture_inventory,
        "measurements": measurements, "errors": errors}, indent=2), encoding="utf-8")
    assert errors == [], f"R16-P201-1/R16-P211-1/R16-P201211-2: fresh actual API P component {audit}: {errors}"
    incomplete = deepcopy(record)
    incomplete["sheets"].pop()
    with pytest.raises(AssertionError, match="SANITARY_COMPONENT_SHEET_INVENTORY"):
        verify_sanitary_component_inventory(source.dxf_composition, document, incomplete)
    overview = next(identity for identity, fixtures in fixture_inventory.items() if fixtures)
    layout = document.layout(overview)
    label = next(entity for entity in layout if tags(entity).get("fixture_id")
                 and tags(entity).get("callout_label_role") == "name")
    layout.delete_entity(label)
    with pytest.raises(AssertionError, match="SANITARY_COMPONENT_SOURCE_FIXTURE_INVENTORY"):
        verify_sanitary_component_inventory(source.dxf_composition, document, record)


async def _report_actual_rcp_contributors(
    request: pytest.FixtureRequest, tmp_path: Path, audit: str,
) -> None:
    """Real API/DB -> real export source -> saved actual RCP modelspace parts."""
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_rcp_cad import rcp_control_convention, rcp_dimension_clearance, render_actual_rcp, verify_rcp_control_source

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report RCP {audit}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_RCP"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (
        project["id"], brief["spec_id"], run["id"])
    composition = source.dxf_composition
    assert composition is not None and {row.floor_number for row in composition.floors} == {1, 2}
    original = json.dumps(asdict(source), sort_keys=True, default=str)
    measurements, errors = [], []
    for floor in composition.floors:
        document = render_actual_rcp(floor, composition.devices, tmp_path / f"floor-{floor.floor_number}",
                                     stair_sources=composition.stair_sources)
        edges = verify_rcp_control_source(document, floor, composition.devices)
        numerical = rcp_dimension_clearance(document, floor)
        convention = rcp_control_convention(document, floor, composition.devices)
        if audit == "dimension_clearance":
            errors.extend(numerical["collisions"])
        elif audit in {"curved", "dashed"}:
            errors.extend(row for row in convention if not row[audit])
        measurements.append({"floor": asdict(floor), "control_edges": edges, "numerical_ink": numerical,
                             "control_convention": convention})
    assert json.dumps(asdict(source), sort_keys=True, default=str) == original
    (tmp_path / "rcp-source-readback.json").write_text(json.dumps({
        "scope": "FRESH_REAL_API_RCP_COMPONENT_NOT_FULL_EXPORT_OR_NATIVE", "audit": audit,
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "source_payload_sha256": hashlib.sha256(original.encode()).hexdigest(),
        "devices": [asdict(row) for row in composition.devices], "measurements": measurements,
        "errors": errors}, indent=2, default=str), encoding="utf-8")
    assert errors == [], f"R16-E101102-2: actual API RCP {audit} failed: {errors}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("audit", ["control_identity", "dimension_clearance"])
async def test_phase28i_report_actual_rcp_contributors(
    request: pytest.FixtureRequest, tmp_path: Path, audit: str,
) -> None:
    await _report_actual_rcp_contributors(request, tmp_path, audit)


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("audit", ["curved", "dashed"])
async def test_phase28i_report_actual_rcp_control_convention(
    request: pytest.FixtureRequest, tmp_path: Path, audit: str,
) -> None:
    await _report_actual_rcp_contributors(request, tmp_path, audit)


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("floor_number", [1, 2])
async def test_phase28i_report_actual_stair_surface_approach(
    request: pytest.FixtureRequest, tmp_path: Path, floor_number: int,
) -> None:
    """Fresh real Brief/design/DB source, actual stair ink and necessary contact."""
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_stair_approach import render_actual_stair_approach

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report STAIR APPROACH {floor_number}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_STAIR_APPROACH"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (
        project["id"], brief["spec_id"], run["id"])
    composition = source.dxf_composition
    assert composition is not None and {row.floor_number for row in composition.floors} == {1, 2}
    original = json.dumps(asdict(source), sort_keys=True, default=str)
    _document, record = render_actual_stair_approach(composition, floor_number, tmp_path)
    assert json.dumps(asdict(source), sort_keys=True, default=str) == original
    (tmp_path / "source-input.json").write_text(original, encoding="utf-8")
    (tmp_path / "stair-approach-source-readback.json").write_text(json.dumps({
        "scope": "FRESH_REAL_API_STAIR_APPROACH_COMPONENT_NOT_FULL_EXPORT_OR_NATIVE",
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "source_payload_sha256": hashlib.sha256(original.encode()).hexdigest(),
        "floor": asdict(next(row for row in composition.floors if row.floor_number == floor_number)),
        "stairs": composition.stair_sources, "readback": record}, indent=2, default=str), encoding="utf-8")
    assert record["stair_ink_errors"] == [], f"R16-STAIR_PLAN_INK: actual API {record}"
    missing = [row for row in record["approaches"] if not row["has_necessary_surface_contact"]]
    assert missing == [], f"R16-A201-1/R16-A202-1: real API lacks sourced public landing approach: {missing}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("orientation", ["north", "east", "south", "west"])
async def test_phase28i_report_actual_site_facade_orientation(
    request: pytest.FixtureRequest, tmp_path: Path, orientation: str,
) -> None:
    from app.services.exports import ExportService, _build_generator_input
    from app.services.generators.drawing_conventions import extract_orientation
    from tests.helpers.report_orientation_cad import frontage_compass_readback, render_actual_orientation

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report ORIENTATION {orientation}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_ORIENTATION"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    spec = await _revise_spec(client, headers, project["id"], brief["spec_id"], {"site.front_orientation": orientation})
    run, _calculations, _boq = await _run_design(client, headers, project["id"], spec["id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (
        project["id"], spec["id"], run["id"])
    assert extract_orientation(source.spec_json) == orientation
    composition = source.dxf_composition
    assert composition is not None
    original = json.dumps(asdict(source), sort_keys=True, default=str)
    document = render_actual_orientation(composition, orientation, tmp_path)
    record = frontage_compass_readback(document, composition, orientation)
    assert json.dumps(asdict(source), sort_keys=True, default=str) == original
    (tmp_path / "source-input.json").write_text(original, encoding="utf-8")
    (tmp_path / "orientation-source-readback.json").write_text(json.dumps({
        "project_id": project["id"], "spec_id": spec["id"], "design_run_id": run["id"],
        "source_payload_sha256": hashlib.sha256(original.encode()).hexdigest(),
        "orientation": orientation, "revised_spec_json": spec["spec_json"],
        "readback": record}, indent=2, default=str), encoding="utf-8")
    errors = [row for row in record["frontages"] if not row["frontage_matches_front"]]
    assert errors == [], f"R16-A101-2: actual API site/access and FRONT bearing disagree: {errors}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("audit", ["source_geometry", "dimension_clearance"])
async def test_phase28i_report_actual_roof_contributors(
    request: pytest.FixtureRequest, tmp_path: Path, audit: str,
) -> None:
    """Real Brief/design/DB export source through the actual A-301 contributor."""
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_roof_cad import render_actual_roof, verify_roof_source

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report ROOF {audit}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_ROOF"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (
        project["id"], brief["spec_id"], run["id"])
    composition = source.dxf_composition
    assert composition is not None and composition.roof is not None
    original = json.dumps(asdict(source), sort_keys=True, default=str)
    document = render_actual_roof(composition.roof, tmp_path)
    result = verify_roof_source(document, composition.roof)
    assert json.dumps(asdict(source), sort_keys=True, default=str) == original
    (tmp_path / "roof-source-readback.json").write_text(json.dumps({
        "scope": "FRESH_REAL_API_ROOF_COMPONENT_NOT_FULL_EXPORT_OR_NATIVE", "audit": audit,
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "source_payload_sha256": hashlib.sha256(original.encode()).hexdigest(),
        "roof": asdict(composition.roof), "readback": result}, indent=2, default=str), encoding="utf-8")
    if audit == "dimension_clearance":
        collisions = [row for plane in result["planes"] for row in plane["collisions"]]
        assert collisions == [], f"R16-A301-2: actual API roof dimension line crosses its numerical text bounds: {collisions}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("assign_host", [False, True])
async def test_phase28i_report_actual_roof_floor_identity_transport(
    request: pytest.FixtureRequest, tmp_path: Path, assign_host: bool,
) -> None:
    """Real API/design/DB with an explicit owned editable-input FK variation."""
    from app.models.bim_core import Floor
    from app.models.geometry_runtime import RoofPlane
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_roof_cad import render_actual_roof, verify_roof_source
    from tests.helpers.report_roof_host import roof_host_readback

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report ROOF HOST {assign_host}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_DB_INPUT_REPORT_ROOF_HOST"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        roof = (await session.execute(select(RoofPlane).where(
            RoofPlane.project_id == uuid.UUID(project["id"]), RoofPlane.source_spec_id == uuid.UUID(brief["spec_id"]),
            RoofPlane.design_run_id.is_(None)))).scalar_one()
        floors = (await session.execute(select(Floor).where(
            Floor.project_id == uuid.UUID(project["id"]), Floor.source_spec_id == uuid.UUID(brief["spec_id"]))))
        actual_floor = max(floors.scalars().all(), key=lambda row: row.floor_number)
        roof.floor_id = actual_floor.id if assign_host else None
        selected_floor_id = str(roof.floor_id) if roof.floor_id is not None else None
        await session.commit()
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    architecture = run["input_snapshot"]["architecture_geometry"]
    assert (architecture["project_id"], architecture["spec_id"], architecture["design_run_id"]) == (
        project["id"], brief["spec_id"], run["id"])
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    composition = source.dxf_composition
    assert composition is not None and composition.roof is not None
    original = json.dumps(asdict(source), sort_keys=True, default=str)
    document = render_actual_roof(composition.roof, tmp_path)
    geometry = verify_roof_source(document, composition.roof)
    rows = roof_host_readback(
        architecture, composition, civil_method_version=run["input_snapshot"].get("civil_method_version"),
    )
    assert json.dumps(asdict(source), sort_keys=True, default=str) == original
    (tmp_path / "source-input.json").write_text(original, encoding="utf-8")
    (tmp_path / "roof-host-source-readback.json").write_text(json.dumps({
        "scope": "REAL_API_DB_OWNED_INPUT_VARIATION_NOT_PURE_UI_OR_ENGINEER_APPROVAL",
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "assign_host": assign_host, "editable_selected_floor_id": selected_floor_id,
        "architecture": architecture, "host_identity": rows, "roof_geometry": geometry,
        "source_payload_sha256": hashlib.sha256(original.encode()).hexdigest()}, indent=2), encoding="utf-8")
    if assign_host:
        assert all(row["expected_source_floor_id"] == selected_floor_id for row in rows)
    missing = [row for row in rows if not row["host_identity_retained"]]
    assert missing == [], f"R16-A301-1: actual frozen roof FK lost at export model: {missing}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("phase_count", [1, 3])
async def test_phase28i_report_actual_panel_download_and_cad_component(
    request: pytest.FixtureRequest, tmp_path: Path, phase_count: int,
) -> None:
    """Real API workbook download plus panel-only CAD, never full CAD success."""
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_panel_cad import panel_actual_cell_bounds, probe_frontend_xlsx_reader, render_actual_panel, verify_panel_values

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report PANEL {phase_count}P")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_PANEL"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    spec = await _revise_spec(client, headers, project["id"], brief["spec_id"],
        {"electrical.phases": phase_count, "electrical.voltage": 230., "electrical.voltage_ll": 400.})
    run, calculations, _boq = await _run_design(client, headers, project["id"], spec["id"])
    downloaded = await _generate_export(client, headers, run["id"], "LOAD-SCHEDULE")
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (project["id"], spec["id"], run["id"])
    document, workbook, model = await render_actual_panel(source, tmp_path / "component", workbook_bytes=downloaded["content"])
    assert model["phase_count"] == phase_count
    values = verify_panel_values(document, workbook, model, calculations["electrical"])
    bounds = panel_actual_cell_bounds(document)
    composition = source.dxf_composition
    assert composition is not None
    inventory = []
    for circuit in calculations["electrical"]["circuits"]:
        devices = [device for device in composition.devices
                   if device.circuit_id == circuit["circuit_id"] and device.device_type != "switch"]
        expected_type = "light" if circuit["type"] == "lighting" else circuit["type"]
        assert len(devices) == circuit["quantity"] and all(device.device_type == expected_type for device in devices), (
            "R16-PANEL_DEVICE_COUNT", circuit["circuit_id"], circuit["quantity"], len(devices))
        inventory.append({"circuit_id": circuit["circuit_id"], "quantity": circuit["quantity"],
                          "device_ids": [str(device.id) for device in devices]})
    assert hashlib.sha256((tmp_path / "component/LOAD-SCHEDULE.xlsx").read_bytes()).hexdigest() == downloaded["sha256"]
    assert downloaded["metadata"]["panel_schedule_model_hash"] == model["model_hash"]
    (tmp_path / "panel-source-readback.json").write_text(json.dumps({
        "scope": "REAL_DOWNLOADED_WORKBOOK_AND_PARTIAL_CAD_NOT_FULL_PACKAGE_OR_NATIVE",
        "project_id": project["id"], "spec_id": spec["id"], "design_run_id": run["id"],
        "workbook_export_id": downloaded["export_id"], "workbook_sha256": downloaded["sha256"],
        "workbook_metadata": downloaded["metadata"], "values": values, "cell_bounds": bounds,
        "circuit_device_inventory": inventory,
        "calculated_electrical": calculations["electrical"]}, indent=2, default=str), encoding="utf-8")
    errors = [row for row in bounds if not row["fits"] or row["text_height_paper_mm"] < 2.5]
    assert errors == [], f"R16-E602-2: actual API panel cell bounds/readable size failed: {errors}"
    consumer = probe_frontend_xlsx_reader(tmp_path / "component/LOAD-SCHEDULE.xlsx")
    (tmp_path / "consumer-readback.json").write_text(json.dumps(consumer, indent=2), encoding="utf-8")
    assert consumer["exit_code"] == 0, f"R16-E602/R16-X-1: actual installed consumer rejects API-downloaded workbook: {consumer}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("phase_count", [1, 3])
async def test_phase28i_report_actual_sld_pdf_readability_and_ports(
    request: pytest.FixtureRequest, tmp_path: Path, phase_count: int,
) -> None:
    """Real API generation/download; check actual PDF, not metadata-only SLD."""
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_sld_pdf import render_actual_sld, sld_branch_bus_contacts, sld_cap_metrics, verify_sld_values

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report SLD {phase_count}P")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_SLD"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    spec = await _revise_spec(client, headers, project["id"], brief["spec_id"],
        {"electrical.phases": phase_count, "electrical.voltage": 230., "electrical.voltage_ll": 400.})
    run, calculations, _boq = await _run_design(client, headers, project["id"], spec["id"])
    downloaded = await _generate_export(client, headers, run["id"], "SLD")
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (project["id"], spec["id"], run["id"])
    document, topology = await render_actual_sld(source, tmp_path / "actual", pdf_bytes=downloaded["content"])
    try:
        from tests.helpers.pdfa_validator import validate_pdfa_file

        archival = validate_pdfa_file(tmp_path / "actual/SLD.pdf")
        assert archival["sha256"] == downloaded["sha256"]
        (tmp_path / "sld-pdfa-readback.json").write_text(json.dumps({
            **archival, "project_id": project["id"], "spec_id": spec["id"],
            "design_run_id": run["id"], "export_id": downloaded["export_id"],
            "document_code": "SLD", "scope": "ACTUAL_API_DOWNLOADED_BYTES_NOT_CLOUD",
        }, indent=2), encoding="utf-8")
        assert topology.phase_count == phase_count
        assert downloaded["metadata"]["topology_model_hash"] == topology.to_payload()["model_hash"]
        values = verify_sld_values(document, topology, calculations["electrical"])
        metrics, contacts = sld_cap_metrics(document, topology), sld_branch_bus_contacts(document, topology)
        failures = {"text": [row for row in metrics if row["declared_cap_height_mm"] < 2.5 or not row["inside_page"]],
                    "bus": [row for row in contacts if not row["connected"]]}
        (tmp_path / "sld-source-readback.json").write_text(json.dumps({
            "scope": "ACTUAL_API_DOWNLOADED_SLD_PDF_NOT_CAD_NATIVE_OR_CLOUD", "project_id": project["id"],
            "spec_id": spec["id"], "design_run_id": run["id"], "export_id": downloaded["export_id"],
            "sha256": downloaded["sha256"], "metadata": downloaded["metadata"],
            "values": values, "cap_metrics": metrics, "bus_contacts": contacts, "failures": failures,
            "calculated_electrical": calculations["electrical"]}, indent=2, default=str), encoding="utf-8")
        assert failures == {"text": [], "bus": []}, f"R16-E601-3/R16-X-1: actual API SLD text/printed bus-port defects: {failures}"
        from tests.helpers.report_sld_pdf import verify_downloaded_cad_sld_parity

        cad = await _generate_export(client, headers, run["id"], "FLR-PLAN-DXF")
        (tmp_path / "same-run-cad.zip").write_bytes(cad["content"])
        parity = verify_downloaded_cad_sld_parity(cad["content"], topology)
        assert {key: parity["lineage"][key] for key in ("project_id", "spec_id", "design_run_id")} == {
            "project_id": project["id"], "spec_id": spec["id"], "design_run_id": run["id"]}
        assert parity["lineage"]["export_id"] == cad["export_id"] != downloaded["export_id"]
        (tmp_path / "same-run-cad-pdf-parity.json").write_text(json.dumps({
            **parity, "cad_sha256": cad["sha256"], "pdf_sha256": downloaded["sha256"],
            "pdf_export_id": downloaded["export_id"], "pdf_values": values}, indent=2), encoding="utf-8")
        from tests.helpers.cad_archive_readback import assert_complete_inventory, verify_frontend_archive_readback

        assert_complete_inventory(cad["content"])
        frontend = verify_frontend_archive_readback(tmp_path / "same-run-cad.zip", tmp_path / "same-run-cad-pdf-parity.json")
        (tmp_path / "frontend-cad-readback.json").write_text(json.dumps(frontend, indent=2), encoding="utf-8")
        from tests.helpers.cad_roundtrip_readback import verify_dxf_roundtrip_archive

        roundtrip = verify_dxf_roundtrip_archive(cad["content"], tmp_path / "roundtrip")
        assert roundtrip["verdict"] == "PASS" and roundtrip["archive_sha256"] == cad["sha256"]
        from tests.helpers.cad_plan_source_readback import verify_wall_faces, verify_wall_regions, verify_opening_geometry

        plan_source = json.loads(json.dumps(asdict(source), default=str))
        plan = {name: reader(cad["content"], plan_source) for name, reader in (
            ("wall_faces", verify_wall_faces), ("wall_regions", verify_wall_regions), ("openings", verify_opening_geometry))}
        assert all(row["verdict"] == "PASS" and row["archive_sha256"] == cad["sha256"] for row in plan.values())
        (tmp_path / "plan-source-readback.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    finally:
        document.close()


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("intent", ["none", "ready", "installed"])
async def test_phase28i_report_actual_solar_sld_limits(
    request: pytest.FixtureRequest, tmp_path: Path, intent: str,
) -> None:
    """Actual revisions/calculations/BOQ/downloads; no manufacturer approval claim."""
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_sld_pdf import render_actual_sld
    from tests.helpers.report_solar_sld import SOLAR_KINDS, solar_source_controls, solar_warning_visibility

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report SOLAR SLD {intent}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_SOLAR_SLD"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    spec = await _revise_spec(client, headers, project["id"], brief["spec_id"], {
        "electrical.phases": 3, "electrical.voltage": 230., "electrical.voltage_ll": 400.,
        "solar.intent": intent, "solar.system_type": "on_grid", "solar.roof_area_m2": 30.,
    })
    run, calculations, boq = await _run_design(client, headers, project["id"], spec["id"])
    downloaded = await _generate_export(client, headers, run["id"], "SLD")
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (project["id"], spec["id"], run["id"])
    assert run["input_snapshot"]["solar_intent"]["value"] == intent
    assert source.calc_results["solar"] == calculations["solar"]
    document, topology = await render_actual_sld(source, tmp_path / "actual", pdf_bytes=downloaded["content"])
    try:
        warnings = solar_warning_visibility(document, calculations["solar"])
        missing = [row for row in warnings if not row["present_in_page_text"] or not row["readable_inside_page"]]
        record = {
            "scope": "ACTUAL_API_DOWNLOADED_SOLAR_SLD_NOT_NATIVE_UI_CLOUD_OR_SAFETY_APPROVAL",
            "project_id": project["id"], "spec_id": spec["id"], "design_run_id": run["id"],
            "export_id": downloaded["export_id"], "sha256": downloaded["sha256"],
            "metadata": downloaded["metadata"], "intent": intent, "warnings": warnings, "missing_warnings": missing,
            "input_snapshot": run["input_snapshot"], "revised_spec": spec, "persisted_boq": boq,
        }
        readback = tmp_path / "solar-source-readback.json"
        readback.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
        assert topology.phase_count == 3
        assert downloaded["metadata"]["topology_model_hash"] == topology.to_payload()["model_hash"]
        assert downloaded["metadata"]["solar"] == topology.solar
        assert hashlib.sha256((tmp_path / "actual/SLD.pdf").read_bytes()).hexdigest() == downloaded["sha256"]
        controls = solar_source_controls(document, topology, source)
        if intent == "installed":
            inventory = _assert_installed_solar_inventory(run, calculations["solar"], boq)
            assert set(inventory) == SOLAR_KINDS and inventory["pv_module"] == controls["panel_count"]
        else:
            assert not _solar_catalog_kinds(boq)
            assert not any(row.get("kind") in SOLAR_KINDS for row in
                           run["input_snapshot"].get("preliminary_boq_parameter_register", []))
        solar_rows = [row for row in boq["items"]
                      if row["price_snapshot"].get("catalog_resolution", {}).get("kind") in SOLAR_KINDS]
        record.update(controls=controls, persisted_solar_boq=solar_rows)
        readback.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
        assert missing == [], f"R16-E601-2: actual API SLD hides source solar limitations: {missing}"
    finally:
        document.close()


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("main_mm,branch_mm", [(None, None), (32, 20), (32, 25)], ids=["original", "main32-branch20", "main32-branch25"])
async def test_phase28i_report_actual_pump_main_branch_roles(
    request: pytest.FixtureRequest, tmp_path: Path, main_mm, branch_mm,
) -> None:
    """Real nominal-input revisions, never actual-ID or hydraulic approval."""
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_pump_roles import input_nominal, pump_role_readback, render_actual_pump, verify_pump_arithmetic
    from tests.helpers.pdfa_validator import validate_pdfa_file

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report PUMP ROLES {main_mm}-{branch_mm}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_PUMP_ROLES"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    spec_id = brief["spec_id"]
    if main_mm is not None:
        revised = await _revise_spec(client, headers, project["id"], spec_id, {
            "sanitary.water_supply.pipe_size_main": main_mm,
            "sanitary.water_supply.pipe_size_branch": branch_mm,
        })
        spec_id = revised["id"]
    run, calculations, _boq = await _run_design(client, headers, project["id"], spec_id)
    artifact = await _generate_export(client, headers, run["id"], "PUMP-CALC")
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (project["id"], spec_id, run["id"])
    if main_mm is not None:
        assert input_nominal(run["input_snapshot"]["sanitary"], "main") == main_mm
        assert input_nominal(run["input_snapshot"]["sanitary"], "branch") == branch_mm
        assert input_nominal(source.spec_json["sanitary"], "main") == main_mm
        assert input_nominal(source.spec_json["sanitary"], "branch") == branch_mm
    document, model = await render_actual_pump(source, tmp_path / "actual", pdf_bytes=artifact["content"])
    validate_pdfa_file(tmp_path / "actual/PUMP-CALC.pdf")
    with document:
        arithmetic = verify_pump_arithmetic(document, model, source)
        roles = pump_role_readback(document, model, source)
        failed = {key: value for key, value in roles["boundaries"].items() if not value["retained"]}
        record = {
            "scope": "ACTUAL_API_PUMP_ROLE_SOURCE_NOT_HISTORICAL_ID_OR_SAFETY_APPROVAL",
            "project_id": project["id"], "spec_id": spec_id, "design_run_id": run["id"],
            "export_id": artifact["export_id"], "sha256": artifact["sha256"], "metadata": artifact["metadata"],
            "input_snapshot": run["input_snapshot"], "calculations": calculations["sanitary"],
            "arithmetic": arithmetic, "roles": roles, "failed_boundaries": failed,
            "input_main_mm": main_mm, "input_branch_mm": branch_mm,
        }
        (tmp_path / "pump-role-source-readback.json").write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
        assert artifact["metadata"]["pump_calculation_model_hash"] == model.to_payload()["model_hash"]
        assert hashlib.sha256((tmp_path / "actual/PUMP-CALC.pdf").read_bytes()).hexdigest() == artifact["sha256"]
        assert failed == {}, f"R16-PUMP-2: actual API main/branch roles lost across boundaries: {failed}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("audit", ["elevation_gaps", "section_gaps"])
async def test_phase28i_report_actual_roof_view_coordination_gaps(
    request: pytest.FixtureRequest, tmp_path: Path, audit: str,
) -> None:
    """Real frozen API input and saved components, not full/native CAD export."""
    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_roof_views import render_actual_roof_views, roof_gap_readback, verify_roof_view_geometry

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report ROOF VIEWS {audit}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_ROOF_VIEWS"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (project["id"], brief["spec_id"], run["id"])
    composition = source.dxf_composition
    assert composition is not None and composition.roof is not None and len(composition.section_lines) == 2
    original = json.dumps(asdict(source), sort_keys=True, default=str)
    document = render_actual_roof_views(composition, tmp_path)
    geometry = verify_roof_view_geometry(document, composition)
    gaps = roof_gap_readback(document, composition)
    prefix = "ELEV-" if audit == "elevation_gaps" else "SECTION-"
    missing = [row for row in gaps if row["view"].startswith(prefix) and not row["visible"]]
    assert original == json.dumps(asdict(source), sort_keys=True, default=str)
    (tmp_path / "source-input.json").write_text(original, encoding="utf-8")
    (tmp_path / "roof-view-source-readback.json").write_text(json.dumps({
        "scope": "REAL_API_FROZEN_SOURCE_PARTIAL_ROOF_VIEWS_NOT_FULL_EXPORT_NATIVE_OR_BEARING_APPROVAL",
        "audit": audit, "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "source_payload_sha256": hashlib.sha256(original.encode()).hexdigest(),
        "geometry": geometry, "gaps": gaps, "missing": missing}, indent=2), encoding="utf-8")
    assert missing == [], f"R16-A401-1/R16-A501-1: actual API roof views omit source coordination gaps: {missing}"


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("case,floors,bedrooms,bathrooms", [
    ("brief-default-one-floor", 1, 2, 1), ("report-two-floor", 2, 3, 2),
    ("canonical-basic", 1, 2, 1),
    ("protected-expanded-hallway", 2, 4, 3),
])
async def test_phase28i_report_actual_complete_power_export(
    request: pytest.FixtureRequest, tmp_path: Path, case: str,
    floors: int, bedrooms: int, bathrooms: int,
) -> None:
    """Unwrapped real Brief/DB/Generate/Download; never use partial output."""
    from app.services.exports import ExportService, _build_generator_input
    from app.services.generators.cad_truth_gate import verify_cad_package_truth
    from tests.helpers.report_power_export import verify_downloaded_power_sheets, verify_downloaded_rcp_sheets
    from tests.helpers.public_circulation_export import verify_public_circulation_export
    from tests.helpers.report_wet_room_export import verify_downloaded_wet_room_dimensions

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report POWER EXPORT {case}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_FULL_CAD_POWER_EXPORT"}), encoding="utf-8")
    canonical_basic = case == "canonical-basic"
    roof = "hip" if canonical_basic else "gable"
    solar_words = "" if canonical_basic else " solar-ready"
    prompt = (f"{floors} floor house {bedrooms} bedrooms {bathrooms} bathrooms land 50 sq.wah "
        "width 10 m depth 20 m facing north north aligns with front budget 2.5 million "
        f"4 people parking 1 car architecture electrical sanitary structural BOQ {roof} roof{solar_words}")
    expanded_source = case == "protected-expanded-hallway"
    if expanded_source:
        # Establish real prior source first; this is not a static or dummy
        # design-run snapshot. DB authorship is not claimed as UI editing.
        prompt = prompt.replace("4 bedrooms 3 bathrooms", "3 bedrooms 2 bathrooms")
    brief = await _create_brief_spec(client, headers, project["id"], content=prompt)
    spec_id = brief["spec_id"]
    engine = request.getfixturevalue("test_engine")
    owned_geometry = None
    if expanded_source:
        from app.models.bim_core import Assumption, Room
        from app.models.geometry_runtime import Opening, RoomBoundaryVertex, WallSegment

        async def actual_owned_geometry(session, identity):
            image = {}
            for model, fields in (
                (Room, ("id", "room_code", "name", "room_type", "width_m", "length_m", "area_sqm", "status")),
                (RoomBoundaryVertex, ("id", "vertex_order", "x_m", "y_m")),
                (WallSegment, ("id", "start_x_m", "start_y_m", "end_x_m", "end_y_m", "thickness_m", "height_m")),
                (Opening, ("id", "wall_segment_id", "width_m", "height_m", "position_along_wall_m", "properties")),
            ):
                clause = model.id == identity if model is Room else model.room_id == identity
                rows = (await session.execute(select(model).where(clause))).scalars().all()
                assert rows, f"ACTUAL_PROTECTED_SOURCE_MISSING {model.__name__}"
                image[model.__name__] = sorted(json.dumps({field: getattr(row, field) for field in fields},
                    sort_keys=True, default=str) for row in rows)
            return image

        await _run_design(client, headers, project["id"], spec_id)
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            room = (await session.execute(select(Room).where(Room.project_id == uuid.UUID(project["id"]),
                Room.room_type == "living_room"))).scalar_one()
            room.status = "confirmed"
            await session.commit()
            owned_room_id = room.id
            owned_geometry = await actual_owned_geometry(session, owned_room_id)
        revision = await _revise_spec(client, headers, project["id"], spec_id, {
            "program.bedroom_count": bedrooms, "program.bathroom_count": bathrooms,
            "site.area_sqw": 100., "site.plot_width_m": 16., "site.plot_depth_m": 25.})
        spec_id = revision["id"]
    edits = {}
    if canonical_basic:
        loads = [{"id": "AC-LIVING", "name": "AC Living", "type": "air_conditioner",
                  "power_w": 1800., "quantity": 1, "source": "user"}, *[
            {"id": f"AC-BED-{i}", "name": f"AC Bedroom {i}", "type": "air_conditioner",
             "power_w": 1800., "quantity": 1, "source": "user"} for i in range(1, bedrooms+1)]]
        edits = {"program.layout_variant": "area_rows", "electrical.phases": 1,
            "electrical.voltage": 230., "electrical.voltage_ll": 230., "electrical.loads": loads,
            "solar.intent": "none", "solar.system_type": "on_grid"}
        revised = await _revise_spec(client, headers, project["id"], spec_id, edits)
        spec_id = revised["id"]
    run, calculations, boq = await _run_design(client, headers, project["id"], spec_id)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
        if expanded_source:
            assert await actual_owned_geometry(session, owned_room_id) == owned_geometry
            record = (await session.execute(select(Assumption).where(Assumption.project_spec_id == uuid.UUID(spec_id),
                Assumption.field_path == "program.hallway_design"))).scalar_one()
            design = json.loads(record.assumption_text)
            chosen, = design["rooms"]
            assert design["source_spec_id"] == spec_id and chosen["length_m"] > chosen["initial_length_m"] == 4.
            (tmp_path/"protected-hallway-source.json").write_text(json.dumps({
                "scope": "ACTUAL_API_DB_AUTHORED_SOURCE_NOT_MANUAL_UI_OR_CLOUD", "source_spec_id": spec_id,
                "protected_room_id": str(owned_room_id), "preserved_geometry": owned_geometry,
                "hallway_design": design}, indent=2), encoding="utf-8")
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (project["id"], spec_id, run["id"])
    assert source.dxf_composition is not None and len(source.dxf_composition.floors) == floors
    original = json.dumps(asdict(source), sort_keys=True, default=str)
    (tmp_path / "source-input.json").write_text(original, encoding="utf-8")
    (tmp_path / "source-readback.json").write_text(json.dumps({"case": case, "prompt": prompt,
        "project": project, "brief": brief, "source_spec_id": spec_id, "explicit_spec_edits": edits,
        "run": run, "calculations": calculations, "boq": boq,
        "source_sha256": hashlib.sha256(original.encode()).hexdigest()}, indent=2, default=str), encoding="utf-8")
    response = await client.post(f"/api/v1/design-runs/{run['id']}/exports/FLR-PLAN-DXF", headers=headers)
    (tmp_path / "generate-response.json").write_text(json.dumps({"status_code": response.status_code,
        "body": response.json()}, indent=2), encoding="utf-8")
    assert original == json.dumps(asdict(source), sort_keys=True, default=str)
    assert response.status_code == 200, (
        f"R16-E201202-3/R16-E202Z01-1: full CAD export prerequisite failed for {case}; "
        "download/scale/leader/detail checks NOT EXECUTED; no partial-file fallback", response.text)
    result = response.json()
    export_id = str(uuid.UUID(result["id"]))
    downloaded = await client.get(f"/api/v1/exports/{export_id}/download", headers=headers)
    assert downloaded.status_code == 200, downloaded.text
    content = downloaded.content
    (tmp_path / "package.zip").write_bytes(content)
    wet_dimensions = verify_downloaded_wet_room_dimensions(content)
    (tmp_path / "wet-dimension-readback.json").write_text(json.dumps({
        "scope": "REAL_DOWNLOADED_CAD_NOT_NATIVE_OR_CLOUD", "export_id": export_id,
        "sha256": hashlib.sha256(content).hexdigest(), "sheets": wet_dimensions}, indent=2), encoding="utf-8")
    circulation = verify_public_circulation_export(content, json.loads(original))
    canvas_response = await client.get(f"/api/v1/projects/{project['id']}/canvas-data",
                                       params={"run_id": run["id"]}, headers=headers)
    assert canvas_response.status_code == 200, canvas_response.text
    canvas_floors = canvas_response.json()["floors"]
    assert len(canvas_floors) == floors
    for row in circulation:
        canvas_floor = next(item for item in canvas_floors if item["floor_number"] == row["floor_number"])
        assert canvas_floor["circulation_status"] == row["status"]
        assert canvas_floor["public_access_status"] == row["public_access_status"]
        assert sorted(canvas_floor["public_access_blocked_room_ids"]) == row["blocked_room_ids"]
        for field in ("room_count", "connected_room_count", "component_count"):
            assert canvas_floor[f"circulation_{field}"] == row[field]
    (tmp_path / "circulation-readback.json").write_text(json.dumps({
        "scope": "REAL_DOWNLOADED_CAD_DOOR_GRAPH_NOT_PHYSICAL_ACCESS_APPROVAL",
        "export_id": export_id, "sha256": hashlib.sha256(content).hexdigest(),
        "floors": circulation}, indent=2), encoding="utf-8")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        from app.models.drawing_export import Export

        persisted = await session.get(Export, uuid.UUID(export_id))
        assert persisted is not None and persisted.design_run_id == uuid.UUID(run["id"])
        assert bytes(persisted.content) == content and persisted.export_metadata == result["metadata"]
    truth = verify_cad_package_truth(content)
    (tmp_path / "cad-truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    assert truth["verdict"] == "PASS" and truth["errors"] == [], truth
    readback = verify_downloaded_power_sheets(content, source, export_id)
    (tmp_path / "power-sheets-readback.json").write_text(json.dumps({
        "scope": "REAL_API_DOWNLOADED_CAD_NOT_NATIVE_OR_CLOUD", "export_id": export_id,
        "sha256": hashlib.sha256(content).hexdigest(), "sheets": readback}, indent=2), encoding="utf-8")
    failures = {row["sheet_id"]: row["critical_failures"] for row in readback if row["critical_failures"]}
    assert failures == {}, f"R16-E201202-3/R16-E202Z01-1: actual downloaded power ink fails: {failures}"
    rcp = verify_downloaded_rcp_sheets(content, source)
    (tmp_path / "rcp-curves-readback.json").write_text(json.dumps({
        "scope": "REAL_DOWNLOADED_CAD_NOT_NATIVE_OR_CLOUD", "export_id": export_id,
        "sha256": hashlib.sha256(content).hexdigest(), "sheets": rcp}, indent=2), encoding="utf-8")


@pytest.mark.usefixtures("canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")
@pytest.mark.parametrize("audit", ["necessary_vehicle_width", "source_geometry"])
async def test_phase28i_report_actual_parking_depicted_portal_bound(
    request: pytest.FixtureRequest, tmp_path: Path, audit: str,
) -> None:
    """Fresh source/actual CAD car and doors; not selected vehicle or swept path."""
    import ezdxf

    from app.services.exports import ExportService, _build_generator_input
    from tests.helpers.report_architectural_cad import render_architectural_probe
    from tests.helpers.report_parking_access import parking_access_readback

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I report PARKING {audit}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_REPORT_PARKING"}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (project["id"], brief["spec_id"], run["id"])
    composition = source.dxf_composition
    assert composition is not None
    floor = next(row for row in composition.floors if row.floor_number == 1)
    original = json.dumps(asdict(source), sort_keys=True, default=str)
    render_architectural_probe(floor, tmp_path)
    document = ezdxf.readfile(tmp_path / "partial-architecture-floor-1.dxf")
    (tmp_path / "source-input.json").write_text(original, encoding="utf-8")
    parking_rooms = [row for row in floor.rooms if row["room_type"] == "parking"]
    portals = [row for row in floor.openings if row["opening_type"] == "opening"
               and row.get("opening_subtype") == "vehicle_open_front"]
    assert len(portals) == len(parking_rooms) == 1, "R16-PARKING_ACTUAL_VEHICLE_APERTURE_MISSING"
    assert portals[0]["properties"]["assembly_profile"] is None, "R16-PARKING_OPEN_BAY_HAS_INVENTED_FRAME"
    assert portals[0]["swing_side"] is None and portals[0]["swing_direction"] is None
    assert str(portals[0]["source_spec_id"]) == brief["spec_id"]
    host, = [wall for wall in floor.wall_segments if wall["id"] == portals[0]["host_wall_segment_id"]]
    site = asdict(composition.site_boundary)
    assert site["road_frontage_edges"] == [[0, 1]] or site["road_frontage_edges"] == [(0, 1)]
    assert any(row["feature_type"] == "driveway_candidate" and row["y_mm"] == 0. for row in site["access_points"])
    front_y = site["setback_rules"]["front_m"]*1000+host["thickness_mm"]/2
    record = parking_access_readback(document, floor, frontage_y_mm=front_y)
    assert original == json.dumps(asdict(source), sort_keys=True, default=str)
    (tmp_path / "source-input.json").write_text(original, encoding="utf-8")
    (tmp_path / "parking-source-readback.json").write_text(json.dumps({
        "scope": "REAL_API_FROZEN_SOURCE_PARTIAL_PARKING_CAD_NOT_NATIVE_SELECTED_VEHICLE_OR_SWEPT_PATH",
        "audit": audit, "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
        "source_payload_sha256": hashlib.sha256(original.encode()).hexdigest(),
        "readback": record}, indent=2), encoding="utf-8")
    if audit == "necessary_vehicle_width":
        failures = [row for row in record["vehicles"] if not row["necessary_depicted_vehicle_width"]]
        assert failures == [], f"R16-A201-3: actual API optimistic portal bound narrower than depicted car: {failures}"
        for corruption in ("missing_jamb", "wrong_jamb", "wrong_source_width"):
            damaged = ezdxf.readfile(tmp_path / "partial-architecture-floor-1.dxf")
            damaged_floor = deepcopy(floor)
            from ezdxf.entities import DXFGraphic
            jamb = cast(DXFGraphic, damaged.entitydb[record["vehicle_portal_source_ink"][0]["jamb_handles"][0]])
            if corruption == "missing_jamb":
                damaged.modelspace().delete_entity(jamb)
            elif corruption == "wrong_jamb":
                jamb.translate(50., 0., 0.)
            else:
                bad, = [row for row in damaged_floor.openings if row["opening_subtype"] == "vehicle_open_front"]
                bad["width_mm"] -= 100.
            with pytest.raises(AssertionError, match="R16-PARKING_VEHICLE_"):
                parking_access_readback(damaged, damaged_floor, frontage_y_mm=front_y)
        with pytest.raises(AssertionError, match="R16-PARKING_VEHICLE_SOURCE_FRONTAGE"):
            parking_access_readback(document, floor, frontage_y_mm=front_y+1000.)
        assert original == json.dumps(asdict(source), sort_keys=True, default=str)
        from app.services.generators.cad_truth_gate import verify_cad_package_truth
        from app.services.calculators.vehicle_opening_source import validate_vehicle_opening_sources
        from tests.helpers.report_rcp_cad import data, markers

        frozen_floors = [asdict(row) for row in composition.floors]
        portal_id = str(portals[0]["id"])
        assert validate_vehicle_opening_sources(frozen_floors) == {portal_id}
        for field, value in (("width_mm", 2900.), ("height_mm", float("nan")), ("floor_id", "foreign"),
                             ("room_id", "foreign"), ("swing_side", "left")):
            damaged_floors = deepcopy(frozen_floors)
            damaged_portal = next(row for row in damaged_floors[0]["openings"] if str(row["id"]) == portal_id)
            damaged_portal[field] = value
            with pytest.raises(ValueError, match="VEHICLE_OPENING_SOURCE"):
                validate_vehicle_opening_sources(damaged_floors)
        damaged_floors = deepcopy(frozen_floors)
        damaged_portal = next(row for row in damaged_floors[0]["openings"] if str(row["id"]) == portal_id)
        framed_door = next(row for row in damaged_floors[0]["openings"]
                           if row["opening_type"] == "door" and row["properties"].get("assembly_profile"))
        damaged_portal["properties"]["assembly_profile"] = framed_door["properties"]["assembly_profile"]
        with pytest.raises(ValueError, match="VEHICLE_OPENING_SOURCE"):
            validate_vehicle_opening_sources(damaged_floors)

        exported = await _generate_export(client, headers, run["id"], "FLR-PLAN-DXF")
        (tmp_path / "package.zip").write_bytes(exported["content"])
        with zipfile.ZipFile(io.BytesIO(exported["content"])) as bundle:
            architecture = ezdxf.read(io.StringIO(bundle.read("A-ARCH.dxf").decode("utf-8-sig")))
        facade_ink = [row for row in architecture.modelspace() if data(row).get("opening_id") == portal_id]
        assert any("ELEVATION_OPENING" in markers(row) for row in facade_ink), "R16-PARKING_MISSING_FACADE_APERTURE"
        assert not any({"ELEVATION_FRAME_INNER", "SECTION_JOINERY_COMPONENT"} & set(markers(row))
                       for row in facade_ink), "R16-PARKING_INVENTED_JOINERY_IN_DELIVERED_CAD"
        truth = verify_cad_package_truth(exported["content"])
        (tmp_path / "cad-truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
        assert truth["verdict"] == "PASS", truth["errors"]
        checks = [row for row in truth["checks"] if row["check"].startswith("A-ARCH.dxf:")
                  and "joinery" in row["check"]]
        assert any(portal_id in row.get("evidence", {}).get("source_unframed_openings", []) for row in checks), (
            "R16-PARKING_FACADE_APERTURE_NOT_AUTHENTICATED_AS_UNFRAMED", portal_id, checks)
        elevation = await _generate_export(client, headers, run["id"], "A2")
        from pypdf import PdfReader

        assert len(PdfReader(io.BytesIO(elevation["content"])).pages) == 4
        assert portal_id in elevation["metadata"]["source_unframed_opening_ids"]
        assert "OPENING_ASSEMBLY_MISSING" not in elevation["metadata"]["gaps"]
        (tmp_path / "elevation.pdf").write_bytes(elevation["content"])


async def test_rf01_version_three_and_lost_run_response(
    async_client: AsyncClient, auth_headers_fixture: dict[str, str], project_factory: Any,
    canonical_standard_profile: str, test_engine: AsyncEngine, tmp_path: Path,
) -> None:
    """Exercise the browser's retry key against a real calculator, database and CAD export."""
    from app.services.exports import ExportService, _build_generator_input

    assert canonical_standard_profile
    headers = auth_headers_fixture
    project = await project_factory(name="RF01 third version retry")
    pid = project["id"]
    brief = await _create_brief_spec(
        async_client, headers, pid,
        content="1 floor house 2 bedrooms 1 bathrooms land 50 sq.wah width 10 m depth 20 m facing north "
                "budget 2.5 million 4 people parking 1 car architecture electrical sanitary structural BOQ hip roof",
    )
    second = await _revise_spec(async_client, headers, pid, brief["spec_id"], {"program.layout_variant": "area_rows"})
    # Match the explicit room owners of the one-floor-basic source above.
    loads = [{"id": key, "name": name, "type": "air_conditioner",
              "power_w": 1800., "quantity": 1, "source": "user"} for key, name in (
                  ("AC-LIVING", "AC Living"), ("AC-BED-1", "AC Bedroom 1"), ("AC-BED-2", "AC Bedroom 2"),
              )]
    spec = await _revise_spec(async_client, headers, pid, second["id"], {
        "electrical.phases": 1, "electrical.voltage": 230., "electrical.voltage_ll": 230.,
        "electrical.loads": loads, "solar.intent": "none", "solar.system_type": "on_grid",
    })
    assert spec["version"] == 3
    url = f"/api/v1/projects/{pid}/design-runs"
    payload = {"spec_id": spec["id"], "request_id": spec["id"], "region_code": "central_bkk"}
    first = await async_client.post(url, headers=headers, json=payload)
    assert first.status_code == 201, first.text[:500]
    retry = await async_client.post(url, headers=headers, json=payload)
    assert retry.status_code == 201, retry.text[:500]
    run = retry.json()
    assert run["status"] == "completed" and run["id"] == first.json()["id"]
    assert (await async_client.get(url, headers=headers)).json()["total"] == 1
    canvas = await async_client.get(f"/api/v1/projects/{pid}/canvas-data",
                                    headers=headers, params={"run_id": run["id"]})
    assert canvas.status_code == 200
    async with async_sessionmaker(test_engine, expire_on_commit=False)() as db:
        loaded = await ExportService()._load_generation_data(db, uuid.UUID(run["id"]))
        source = _build_generator_input(*loaded)
        assert str(source.spec_id) == spec["id"]
        assert source.spec_version == canvas.json()["spec_version"] == run["input_snapshot"]["version"] == 3
        # Isolate a legacy missing pin and a bad pin in memory. Never flush either.
        row = loaded[0]
        with db.no_autoflush:
            row.input_snapshot = {k: v for k, v in row.input_snapshot.items() if k != "version"}
            recovered = _build_generator_input(*await ExportService()._load_generation_data(db, row.id))
            assert recovered.spec_version == 3 and "version" not in row.input_snapshot
            row.input_snapshot = {**row.input_snapshot, "version": 1}
            with pytest.raises(ValueError, match="conflicts"):
                await ExportService()._load_generation_data(db, row.id)
        await db.rollback()
    artifact = await _generate_export(async_client, headers, run["id"], "FLR-PLAN-DXF")
    with zipfile.ZipFile(io.BytesIO(artifact["content"])) as bundle:
        assert bundle.testzip() is None
        manifest = json.loads(bundle.read("manifest.json"))
        assert manifest["design_run_id"] == run["id"] and manifest["spec_id"] == spec["id"]
        assert str(manifest["spec_version"]) == "3"
    (tmp_path / "rf01-v3.zip").write_bytes(artifact["content"])
