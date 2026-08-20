"""Seed the Phase 28H source-backed provisional BOQ catalog.

Revision ID: 029_phase28h_provisional_catalog
Revises: 028_structural_calculation_profile

These rows are an engineer-baseline price reference, not a quotation.  Every
price carries supplier/source/date/region/VAT provenance and is deliberately
marked PROVISIONAL so the workbook cannot present it as a verified purchase
price.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterable
from typing import Any

from alembic import op
import sqlalchemy as sa


revision = "029_phase28h_provisional_catalog"
down_revision = "028_structural_calculation_profile"
branch_labels = None
depends_on = None


_NAMESPACE = uuid.UUID("6a8fdf56-a638-4dc8-b82d-3fd8c1f7e9ab")
_PRICE_BOOK_ID = uuid.uuid5(_NAMESPACE, "phase28h-price-book-2026-08")
_CAPTURED_DATE = "2026-08-14"
_MOC_URL = "https://data.moc.go.th/OpenData/CSIProductIndexes"
_HOMEPRO_BATH_URL = "https://www.homepro.co.th/c/BAT01"
_HOMEPRO_ELECTRICAL_URL = "https://www.homepro.co.th/c/ELT"


def _source(
    *,
    supplier: str,
    source_url: str,
    vat_basis: str = "VAT_INCLUDED",
) -> dict[str, str]:
    return {
        "supplier": supplier,
        "source_url": source_url,
        "captured_date": _CAPTURED_DATE,
        "region": "TH-CENTRAL",
        "vat_basis": vat_basis,
        "status": "PROVISIONAL",
    }


def _item(
    code: str,
    name: str,
    *,
    kind: str,
    discipline: str,
    unit: str,
    unit_price: float,
    supplier: str,
    source_url: str,
    data: dict[str, Any] | None = None,
    vat_basis: str = "VAT_INCLUDED",
) -> dict[str, Any]:
    return {
        "code": code,
        "name": name,
        "kind": kind,
        "discipline": discipline,
        "unit": unit,
        "unit_price": unit_price,
        "data": {
            "selection_status": "engineer_baseline",
            "price_status": "PROVISIONAL",
            **(data or {}),
        },
        "source_meta": _source(
            supplier=supplier,
            source_url=source_url,
            vat_basis=vat_basis,
        ),
    }


def _base_items() -> list[dict[str, Any]]:
    return [
        _item(
            "ARCH-FLOOR-FINISH-GENERIC",
            "Residential floor finish baseline",
            kind="floor_finish",
            discipline="architecture",
            unit="m2",
            unit_price=450.0,
            supplier="Ministry of Commerce construction material index",
            source_url=_MOC_URL,
            vat_basis="VAT_EXCLUDED",
        ),
        _item(
            "CIV-CONCRETE-FLOOR-SLAB",
            "Ready-mixed concrete floor slab baseline",
            kind="concrete",
            discipline="civil",
            unit="m3",
            unit_price=2543.4,
            supplier="Ministry of Commerce construction material index",
            source_url=_MOC_URL,
            vat_basis="VAT_EXCLUDED",
        ),
        _item(
            "ELEC-MDB-RESIDENTIAL",
            "Residential main distribution panel baseline",
            kind="distribution_panel",
            discipline="electrical",
            unit="set",
            unit_price=15000.0,
            supplier="Ministry of Commerce construction material index",
            source_url=_MOC_URL,
            vat_basis="VAT_EXCLUDED",
        ),
        _item(
            "ELEC-AC-UNIT",
            "Wall-mounted air conditioner 12,000 BTU baseline",
            kind="air_conditioner",
            discipline="electrical",
            unit="each",
            unit_price=14900.0,
            supplier="HomePro",
            source_url="https://www.homepro.co.th/p/1319712",
            data={"power_profile": "air_conditioner_residential", "btu": 12000},
        ),
        _item(
            "ELEC-WATER-HEATER",
            "Water heater 3,500 W baseline",
            kind="water_heater",
            discipline="electrical",
            unit="each",
            unit_price=3290.0,
            supplier="HomePro",
            source_url="https://www.homepro.co.th/p/291915?lang=th",
            data={"power_w": 3500, "integral_earth_leakage_protection": True},
        ),
        _item(
            "ELEC-WATER-PUMP",
            "Automatic residential water pump 180 W baseline",
            kind="pump",
            discipline="electrical",
            unit="each",
            unit_price=3150.0,
            supplier="HomePro",
            source_url="https://www.homepro.co.th/p/1139086",
            data={"power_w": 180},
        ),
        _item(
            "ELEC-EV-CHARGER",
            "EV charger 7 kW 1-phase baseline",
            kind="ev_charger",
            discipline="electrical",
            unit="each",
            unit_price=22000.0,
            supplier="HomePro marketplace / Pitigroup",
            source_url="https://www.homepro.co.th/p/888166100137",
            data={"power_kw": 7.0, "phase_count": 1},
        ),
        _item(
            "SAN-FIXTURE-WATER_CLOSET",
            "One-piece water closet baseline",
            kind="water_closet",
            discipline="sanitary",
            unit="each",
            unit_price=7590.0,
            supplier="HomePro",
            source_url="https://www.homepro.co.th/p/1098571?lang=th",
        ),
        _item(
            "SAN-FIXTURE-LAVATORY",
            "Wall-hung lavatory baseline",
            kind="lavatory",
            discipline="sanitary",
            unit="each",
            unit_price=3250.0,
            supplier="HomePro",
            source_url="https://www.homepro.co.th/p/1172128",
        ),
        _item(
            "SAN-FIXTURE-SHOWER",
            "Residential shower fitting baseline",
            kind="shower",
            discipline="sanitary",
            unit="each",
            unit_price=1500.0,
            supplier="HomePro",
            source_url=_HOMEPRO_BATH_URL,
        ),
        _item(
            "SAN-FIXTURE-FLOOR_DRAIN",
            "Floor drain baseline",
            kind="floor_drain",
            discipline="sanitary",
            unit="each",
            unit_price=250.0,
            supplier="HomePro",
            source_url=_HOMEPRO_BATH_URL,
        ),
        _item(
            "SAN-FIXTURE-KITCHEN_SINK",
            "Residential kitchen sink baseline",
            kind="kitchen_sink",
            discipline="sanitary",
            unit="each",
            unit_price=2900.0,
            supplier="HomePro",
            source_url="https://www.homepro.co.th/c/KIT0401",
        ),
        _item(
            "ARCH-DOOR-GENERIC",
            "Residential door set baseline",
            kind="door",
            discipline="door_window",
            unit="each",
            unit_price=5000.0,
            supplier="Ministry of Commerce construction material index",
            source_url=_MOC_URL,
            vat_basis="VAT_EXCLUDED",
        ),
        _item(
            "ARCH-WINDOW-GENERIC",
            "Residential window set baseline",
            kind="window",
            discipline="door_window",
            unit="each",
            unit_price=4500.0,
            supplier="Ministry of Commerce construction material index",
            source_url=_MOC_URL,
            vat_basis="VAT_EXCLUDED",
        ),
        _item(
            "ELEC-SOLAR-PV-MODULE",
            "PV module 550 W baseline",
            kind="pv_module",
            discipline="electrical",
            unit="each",
            unit_price=6300.0,
            supplier="HomePro",
            source_url="https://www.homepro.co.th/p/1224464",
            data={"panel_watt": 550, "selection_scope": "installed_on_grid"},
        ),
        _item(
            "ELEC-SOLAR-INVERTER-ON-GRID",
            "On-grid inverter 5 kW 3-phase baseline",
            kind="solar_inverter",
            discipline="electrical",
            unit="each",
            unit_price=39900.0,
            supplier="HomePro",
            source_url="https://www.homepro.co.th/p/1242934?lang=th",
            data={"rated_power_kw": 5.0, "system_type": "on_grid"},
        ),
        _item(
            "ELEC-SOLAR-PROTECTION-SET",
            "PV DC/AC protection baseline set",
            kind="solar_protection",
            discipline="electrical",
            unit="set",
            unit_price=15000.0,
            supplier="HomePro solar installation catalog",
            source_url="https://www.homepro.co.th/sales/solar_rooftop",
            data={"selection_scope": "preliminary_installed_system"},
        ),
        _item(
            "ELEC-SOLAR-MOUNTING-SET",
            "PV roof mounting baseline set",
            kind="solar_mounting",
            discipline="electrical",
            unit="set",
            unit_price=18000.0,
            supplier="HomePro solar installation catalog",
            source_url="https://www.homepro.co.th/sales/solar_rooftop",
            data={"selection_scope": "preliminary_installed_system"},
        ),
    ]


def _breaker_items() -> Iterable[dict[str, Any]]:
    ratings = (6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160)
    one_pole_prices = {
        6: 270,
        10: 270,
        16: 270,
        20: 270,
        25: 320,
        32: 320,
        40: 460,
        50: 560,
        63: 680,
        80: 1100,
        100: 1450,
        125: 1900,
        160: 2600,
    }
    for poles in (1, 3):
        for rating in ratings:
            yield _item(
                f"ELEC-MCB-{poles}P-{rating}A",
                f"{poles}-pole {rating} A branch protective device baseline",
                kind="branch_breaker",
                discipline="electrical",
                unit="each",
                unit_price=float(one_pole_prices[rating] * (1 if poles == 1 else 3)),
                supplier="Ministry of Commerce construction material index",
                source_url=_MOC_URL,
                data={"poles": poles, "rating_a": rating},
                vat_basis="VAT_EXCLUDED",
            )


def _wire_and_conduit_items() -> Iterable[dict[str, Any]]:
    wire_prices = {
        1.5: 9.5,
        2.5: 15.0,
        4: 25.0,
        6: 38.0,
        10: 63.0,
        16: 98.0,
        25: 165.0,
        35: 240.0,
        50: 350.0,
        70: 500.0,
        95: 720.0,
        120: 900.0,
    }
    for size_mm2, price in wire_prices.items():
        size_label = f"{size_mm2:g}"
        yield _item(
            f"ELEC-CABLE-THW-{size_label}MM2",
            f"Copper THW cable {size_label} mm2 baseline",
            kind="cable",
            discipline="electrical",
            unit="m",
            unit_price=price,
            supplier="Ministry of Commerce construction material index",
            source_url=_MOC_URL,
            data={"conductor_material": "copper", "wire_mm2": size_mm2},
            vat_basis="VAT_EXCLUDED",
        )

    conduit_prices = {16: 12.0, 20: 18.0, 25: 28.0, 32: 45.0, 40: 70.0}
    for size_mm, price in conduit_prices.items():
        yield _item(
            f"ELEC-CONDUIT-PVC-{size_mm}MM",
            f"PVC electrical conduit {size_mm} mm baseline",
            kind="conduit",
            discipline="electrical",
            unit="m",
            unit_price=price,
            supplier="Ministry of Commerce construction material index",
            source_url=_MOC_URL,
            data={"material": "PVC", "diameter_mm": size_mm},
            vat_basis="VAT_EXCLUDED",
        )


def _catalog_items() -> list[dict[str, Any]]:
    return [*_base_items(), *_breaker_items(), *_wire_and_conduit_items()]


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            INSERT INTO bim.price_books
                (id, name, version, effective_from, effective_to, is_active,
                 created_at, updated_at)
            VALUES
                (:id, :name, :version, CAST(:effective_from AS date), NULL, true,
                 now(), now())
            ON CONFLICT (name, version) DO UPDATE
            SET effective_from = EXCLUDED.effective_from,
                effective_to = NULL,
                is_active = true,
                updated_at = now()
            """
        ),
        {
            "id": _PRICE_BOOK_ID,
            "name": "SCAFFOLD Phase 28H Engineer Baseline",
            "version": "2026-08-provisional-v1",
            "effective_from": _CAPTURED_DATE,
        },
    )
    price_book_id = bind.execute(
        sa.text(
            """
            SELECT id FROM bim.price_books
            WHERE name = :name AND version = :version
            """
        ),
        {
            "name": "SCAFFOLD Phase 28H Engineer Baseline",
            "version": "2026-08-provisional-v1",
        },
    ).scalar_one()

    for item in _catalog_items():
        catalog_id = uuid.uuid5(_NAMESPACE, item["code"])
        bind.execute(
            sa.text(
                """
                INSERT INTO bim.catalog_entries
                    (id, kind, code, name, description, manufacturer, model,
                     unit, discipline, data, is_active, created_at, updated_at)
                VALUES
                    (:id, :kind, :code, :name, :description, NULL, NULL,
                     :unit, :discipline, CAST(:data AS jsonb), true, now(), now())
                ON CONFLICT (code) DO UPDATE
                SET kind = EXCLUDED.kind,
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    unit = EXCLUDED.unit,
                    discipline = EXCLUDED.discipline,
                    data = EXCLUDED.data,
                    is_active = true,
                    updated_at = now()
                """
            ),
            {
                "id": catalog_id,
                "kind": item["kind"],
                "code": item["code"],
                "name": item["name"],
                "description": "Preliminary engineer baseline; verify before procurement.",
                "unit": item["unit"],
                "discipline": item["discipline"],
                "data": json.dumps(item["data"], sort_keys=True),
            },
        )
        resolved_catalog_id = bind.execute(
            sa.text("SELECT id FROM bim.catalog_entries WHERE code = :code"),
            {"code": item["code"]},
        ).scalar_one()
        bind.execute(
            sa.text(
                """
                INSERT INTO bim.price_book_items
                    (id, price_book_id, catalog_entry_id, unit_price, currency,
                     source_meta, created_at)
                VALUES
                    (:id, :price_book_id, :catalog_entry_id, :unit_price, 'THB',
                     CAST(:source_meta AS jsonb), now())
                ON CONFLICT (price_book_id, catalog_entry_id) DO UPDATE
                SET unit_price = EXCLUDED.unit_price,
                    currency = EXCLUDED.currency,
                    source_meta = EXCLUDED.source_meta
                """
            ),
            {
                "id": uuid.uuid5(
                    _NAMESPACE,
                    f"{price_book_id}:{resolved_catalog_id}",
                ),
                "price_book_id": price_book_id,
                "catalog_entry_id": resolved_catalog_id,
                "unit_price": item["unit_price"],
                "source_meta": json.dumps(item["source_meta"], sort_keys=True),
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    price_book_id = bind.execute(
        sa.text(
            """
            SELECT id FROM bim.price_books
            WHERE name = :name AND version = :version
            """
        ),
        {
            "name": "SCAFFOLD Phase 28H Engineer Baseline",
            "version": "2026-08-provisional-v1",
        },
    ).scalar_one_or_none()
    if price_book_id is not None:
        bind.execute(
            sa.text("DELETE FROM bim.price_books WHERE id = :id"),
            {"id": price_book_id},
        )
    for item in _catalog_items():
        bind.execute(
            sa.text(
                """
                DELETE FROM bim.catalog_entries AS catalog
                WHERE catalog.code = :code
                  AND NOT EXISTS (
                      SELECT 1 FROM bim.price_book_items AS priced
                      WHERE priced.catalog_entry_id = catalog.id
                  )
                  AND NOT EXISTS (
                      SELECT 1 FROM bim.boq_items AS boq
                      WHERE boq.catalog_entry_id = catalog.id
                  )
                """
            ),
            {"code": item["code"]},
        )
