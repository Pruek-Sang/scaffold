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
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, AsyncIterator

import pytest
import pytest_asyncio
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.catalog import CatalogEntry, PriceBook, PriceBookItem
from src.database.seeds.seed_standard_profiles import (
    get_standard_profile_id,
    seed_standard_profiles,
)


pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.usefixtures("auto_apply_migrations"),
]


_BASE_BRIEF = (
    "one floor house 2 bedrooms 1 bathroom land 50 sq.wah width 12 m "
    "depth 16 m facing north north aligns with front budget 2.5 million "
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
) -> dict[str, Any]:
    first = await client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        json={"input": {"type": "text", "content": _BASE_BRIEF}},
        headers=headers,
    )
    assert first.status_code == 201, first.text[:500]
    body = first.json()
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
    confirmed = confirmation.json()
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
    body = response.json()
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
    assert response.status_code == 201, response.text[:1500]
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


def _semantic_result_hash(
    calculations: dict[str, dict[str, Any]],
    boq: dict[str, Any],
) -> str:
    """Hash engineering values while excluding persistence identifiers."""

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
        "electrical": calculations["electrical"],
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


async def test_phase28h_api_db_roundtrip_a_to_g(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
    canonical_standard_profile: str,
) -> None:
    assert canonical_standard_profile
    # A: a real Brief with Solar omitted must persist the default ready/on-grid
    # contract, one heater, a pump, and no installed Solar equipment cost.
    project_a = await project_factory(name="P28H API Scenario A")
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
    project_b = await project_factory(name="P28H API Scenario B")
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
    project_c = await project_factory(name="P28H API Scenario C")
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
    assert {
        "ev_charger",
        "pv_module",
        "solar_inverter",
        "solar_protection",
        "solar_mounting",
    }.issubset(electrical_kinds)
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
    project_d = await project_factory(name="P28H API Scenario D")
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
    _run_d, calc_d, boq_d = await _run_design(
        async_client, auth_headers_fixture, project_d["id"], spec_d["id"]
    )
    assert calc_d["solar"]["target_daily_kwh"] == pytest.approx(68.4)
    assert calc_d["solar"]["target_daily_kwh"] != calc_c["solar"]["target_daily_kwh"]
    assert calc_d["solar"]["panel_count"] != calc_c["solar"]["panel_count"]
    assert calc_d["solar"]["pv_kw"] != calc_c["solar"]["pv_kw"]
    assert _solar_catalog_kinds(boq_d) == _solar_catalog_kinds(boq_c)
    assert {
        (
            row["price_snapshot"].get("catalog_resolution", {}).get("kind"),
            row["quantity"],
        )
        for row in boq_d["items"]
        if row["price_snapshot"].get("catalog_resolution", {}).get("kind")
        in _solar_catalog_kinds(boq_d)
    } != {
        (
            row["price_snapshot"].get("catalog_resolution", {}).get("kind"),
            row["quantity"],
        )
        for row in boq_c["items"]
        if row["price_snapshot"].get("catalog_resolution", {}).get("kind")
        in _solar_catalog_kinds(boq_c)
    }
    _assert_boq_truth(boq_d)

    # G: the same persisted spec run twice gets different persistence IDs but
    # an identical semantic calculation/BOQ hash.
    run_g, calc_g, boq_g = await _run_design(
        async_client, auth_headers_fixture, project_c["id"], spec_c["id"]
    )
    assert run_g["id"] != run_c["id"]
    assert _semantic_result_hash(calc_g, boq_g) == _semantic_result_hash(calc_c, boq_c)
    _assert_boq_truth(boq_g)

    semantic_keys = {
        "SLD": "topology_model_hash",
        "LOAD-SCHEDULE": "panel_schedule_model_hash",
        "PIPE-LAYOUT": "route_model_hash",
        "BOQ-ELEC": "boq_truth_hash",
        "FLR-PLAN-DXF": "drawing_set_model_hash",
    }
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
    project_e = await project_factory(name="P28H API Scenario E")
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
) -> None:
    """The same spec must preserve calculations/quantities across price books."""

    assert canonical_standard_profile
    project = await project_factory(name="P28I price mutation")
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
