"""Real API/PG ownership RED; no fake rooms or substitute calculation output."""
from __future__ import annotations

import importlib
import json
from pathlib import Path
import traceback
import uuid

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
from shapely.geometry import Point, Polygon
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.discipline import ElectricalCircuit, ElectricalLoad
from app.models.bim_core import Room
from app.models.geometry_runtime import ElectricalDevicePlacement
from app.services.exports import ExportService, _build_generator_input
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _revise_spec, _run_design,
    canonical_standard_profile as canonical_standard_profile,
)


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures(
    "auto_apply_migrations", "canonical_standard_profile",
    "async_client", "auth_headers_fixture", "project_factory",
)]

_PROMPT = (
    "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
    "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
    "architecture electrical sanitary structural BOQ gable roof solar-ready"
)


@pytest.mark.parametrize("ownership", ["derived", "explicit", "missing_parking"])
async def test_actual_derived_ev_is_owned_by_its_source_parking(
        request: pytest.FixtureRequest, tmp_path: Path, ownership: str) -> None:
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    engine = request.getfixturevalue("test_engine")
    project = await request.getfixturevalue("project_factory")(name="P28I derived EV owner")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    prompt = _PROMPT.replace("parking 1 car", "parking 0 car") if ownership == "missing_parking" else _PROMPT
    brief = await _create_brief_spec(client, headers, project["id"], content=prompt)
    edits = {
        "program.has_ev": True, "ev.charger_power_kw": 7., "electrical.phases": 3,
        "electrical.voltage": 230., "electrical.voltage_ll": 400., "solar.intent": "none",
    }
    if ownership == "explicit":
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            selected = (await session.execute(select(Room).where(Room.project_id == uuid.UUID(project["id"]),
                        Room.room_type == "utility"))).scalars().one()
            edits["electrical.loads"] = [{"id": "OWNER-EV", "name": "Selected EV service position",
                "type": "ev_charger", "room_id": str(selected.id), "quantity": 1, "power_w": 7000.,
                "poles": 3, "source": "user"}]
    spec = await _revise_spec(client, headers, project["id"], brief["spec_id"], edits)
    if ownership == "missing_parking":
        response = await client.post(f"/api/v1/projects/{project['id']}/design-runs", headers=headers,
                                     json={"spec_id": spec["id"]})
        assert response.status_code == 409, response.text
        detail = response.json()["detail"]
        assert detail["code"] == "NEEDS_ENGINEER_INPUT" and "ELECTRICAL_SPATIAL_OWNER_NEEDS_DATA" in detail["message"]
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            assert not (await session.execute(select(Room).where(Room.project_id == uuid.UUID(project["id"]),
                        Room.room_type == "parking"))).scalars().all()
            for model in (ElectricalLoad, ElectricalCircuit, ElectricalDevicePlacement):
                assert not (await session.execute(select(model).where(model.project_id == uuid.UUID(project["id"])))) .scalars().all()
        (tmp_path / "ev-source-ownership.json").write_text(json.dumps({"scope": "ACTUAL_MISSING_PARKING_NO_FAKE_MEP",
            "error": response.json(), "mep_rows": 0}, indent=2), encoding="utf-8")
        return
    run, calculations, _boq = await _run_design(client, headers, project["id"], spec["id"])
    architecture = run["input_snapshot"]["architecture_geometry"]
    destination_type = "utility" if ownership == "explicit" else "parking"
    parking, = [row for row in architecture["rooms"] if row["room_type"] == destination_type]
    circuit, = [row for row in calculations["electrical"]["circuits"] if row["type"] == "ev_charger"]
    assert circuit["power_w"] == 7000. and circuit["quantity"] == 1 and circuit["poles"] == 3
    assert circuit["room_ids"] == circuit["source_room_ids"] == [parking["id"]]
    if ownership == "derived":
        assert circuit["source_ref"]["ownership_method"] == "unique_source_parking_room"
        assert circuit["source_ref"]["ownership_status"] == "derived_preliminary"
    else:
        assert circuit["load_id"] == "OWNER-EV"
    run_id = uuid.UUID(run["id"])
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        rows = []
        for model, field in ((ElectricalLoad, "load_type"), (ElectricalCircuit, "circuit_type"),
                             (ElectricalDevicePlacement, "device_type")):
            row = (await session.execute(select(model).where(model.design_run_id == run_id,
                    getattr(model, field) == "ev_charger"))).scalars().one()
            assert str(row.room_id) == parking["id"] and str(row.floor_id) == parking["floor_id"]
            rows.append({"table": row.__tablename__, "id": str(row.id), "room_id": str(row.room_id),
                         "floor_id": str(row.floor_id)})
            if model is ElectricalDevicePlacement:
                vertices = [vertex for vertex in architecture["boundaries"] if vertex["room_id"] == parking["id"]]
                boundary = Polygon([(vertex["x_m"], vertex["y_m"]) for vertex in
                                    sorted(vertices, key=lambda vertex: vertex["vertex_order"])])
                assert boundary.contains(Point(float(row.x_m), float(row.y_m)))
    (tmp_path / "ev-source-ownership.json").write_text(json.dumps({"run": run, "calculation": circuit,
        "persisted": rows}, indent=2, default=str), encoding="utf-8")


@pytest.mark.parametrize("audit", ["optional_room_persistence", "exterior_source_geometry", "frozen_spatial_basis",
                                 "migration_roundtrip", "migration_refuses_lossy_downgrade"])
async def test_actual_pump_spatial_ownership(
    request: pytest.FixtureRequest, tmp_path: Path, audit: str,
) -> None:
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    engine = request.getfixturevalue("test_engine")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    project = await request.getfixturevalue("project_factory")(name=f"P28I SPATIAL {audit}")
    (tmp_path / "owned-project.json").write_text(json.dumps({
        "project_id": project["id"], "scope": "LOCAL_REAL_API_SPATIAL_RED",
    }), encoding="utf-8")
    # Positive old-schema compatibility requires ALL facts to be room-owned;
    # two-floor stair controls legitimately have no room and must stay so.
    prompt = (_PROMPT.replace("two floor house 3 bedrooms 2 bathrooms", "one floor house 2 bedrooms 1 bathroom")
              if audit == "migration_roundtrip" else _PROMPT)
    brief = await _create_brief_spec(client, headers, project["id"], content=prompt)
    spec_id = brief["spec_id"]
    selected_room = None
    if audit == "migration_roundtrip":
        # Positive rollback compatibility needs a genuinely room-selected
        # source, not a fabricated Room FK on the now-correct exterior pump.
        async with factory() as session:
            selected_room = str((await session.execute(select(Room.id).where(
                Room.project_id == uuid.UUID(project["id"]), Room.room_type == "kitchen",
            ))).scalar_one())
        revised = await _revise_spec(client, headers, project["id"], spec_id, {
            "electrical.circuit.max_lights_per_circuit": 1,
            "electrical.circuit.max_outlets_per_circuit": 1,
            "electrical.loads": [
            {"circuit_id": "OWNER-PUMP", "name": "Selected service pump", "type": "pump",
             "room_id": selected_room, "quantity": 1, "power_w": 750., "source": "user"},
        ]})
        spec_id = revised["id"]
    run, calculations, _boq = await _run_design(client, headers, project["id"], spec_id)
    run_id = uuid.UUID(run["id"])
    architecture = run["input_snapshot"]["architecture_geometry"]
    assert (architecture["project_id"], architecture["spec_id"], architecture["design_run_id"]) == (
        project["id"], spec_id, run["id"],
    )
    source_pumps = [row for row in calculations["electrical"]["circuits"] if row["type"] == "pump"]
    assert len(source_pumps) == 1 and source_pumps[0]["quantity"] == 1
    assert source_pumps[0]["source_room_ids"] == ([] if selected_room is None else [selected_room])
    assert source_pumps[0]["power_w"] == (calculations["sanitary"]["pump_power_w"] if selected_room is None else 750.) > 0
    if selected_room is not None:
        assert source_pumps[0]["circuit_id"] == "OWNER-PUMP"
    async with factory() as session:
        load = (await session.execute(select(ElectricalLoad).where(
            ElectricalLoad.design_run_id == run_id, ElectricalLoad.load_type == "pump",
        ))).scalars().one()
        circuit = (await session.execute(select(ElectricalCircuit).where(
            ElectricalCircuit.design_run_id == run_id, ElectricalCircuit.circuit_type == "pump",
        ))).scalars().one()
        pump = (await session.execute(select(ElectricalDevicePlacement).where(
            ElectricalDevicePlacement.design_run_id == run_id,
            ElectricalDevicePlacement.device_type == "pump",
        ))).scalars().one()
        assert pump.project_id == load.project_id == circuit.project_id == uuid.UUID(project["id"])
        assert pump.floor_id == load.floor_id == circuit.floor_id
        assert str(pump.floor_id) in {row["id"] for row in architecture["floors"]}
        assert pump.electrical_load_id == load.id and pump.circuit_id == circuit.id
        assert float(load.connected_load_w) == source_pumps[0]["power_w"]
        assert float(load.connected_load_va) == float(circuit.connected_load_va) == source_pumps[0]["connected_load_va"]
        before_rows = [{"table": row.__tablename__, "id": str(row.id),
                       "room_id": str(row.room_id) if row.room_id is not None else None,
                       "floor_id": str(row.floor_id)} for row in (load, circuit, pump)]
        complete_before = []
        for model, row in ((ElectricalLoad, load), (ElectricalCircuit, circuit),
                           (ElectricalDevicePlacement, pump)):
            complete_before.append(dict((await session.execute(select(model.__table__).where(
                model.id == row.id,
            ))).mappings().one()))
        (tmp_path / "source-readback.json").write_text(json.dumps({
            "project_id": project["id"], "spec_id": spec_id, "design_run_id": run["id"],
            "source_pump": source_pumps[0], "pump_xy_m": [float(pump.x_m), float(pump.y_m)],
            "typed_rows": before_rows, "architecture": architecture,
        }, indent=2), encoding="utf-8")
        if audit.startswith("migration_"):
            inventory_before = {}
            for model in (ElectricalLoad, ElectricalCircuit, ElectricalDevicePlacement):
                inventory_before[model.__tablename__] = [dict(row) for row in (await session.execute(
                    select(model.__table__).where(model.project_id == uuid.UUID(project["id"])).order_by(model.id)
                )).mappings()]
            (tmp_path / "migration-source-inventory.json").write_text(json.dumps({
                "rows": inventory_before,
                "roomless_counts": {key: sum(row["room_id"] is None for row in rows)
                                    for key, rows in inventory_before.items()},
            }, indent=2, default=str), encoding="utf-8")
            migration = importlib.import_module("src.database.migrations.versions.030_electrical_optional_room")

            def migrate(sync_session, direction: str) -> None:
                context = MigrationContext.configure(sync_session.connection())
                with Operations.context(context):
                    getattr(migration, direction)()

            async def nullability() -> dict[str, tuple[str, str]]:
                result = await session.execute(text(
                    "SELECT table_name,column_name,is_nullable FROM information_schema.columns "
                    "WHERE table_schema='bim' AND table_name IN "
                    "('electrical_loads','electrical_circuits','electrical_device_placements') "
                    "AND column_name IN ('room_id','floor_id')"
                ))
                rows = {(row.table_name, row.column_name): row.is_nullable for row in result}
                assert len(rows) == 6
                return {table: (rows[(table, "room_id")], rows[(table, "floor_id")])
                        for table in ("electrical_loads", "electrical_circuits", "electrical_device_placements")}

            expected = {row["table"]: ("YES", "NO") for row in before_rows}
            assert await nullability() == expected
            if audit == "migration_roundtrip":
                assert len(architecture["floors"]) == 1
                assert all(rows and all(row["room_id"] is not None for row in rows)
                           for rows in inventory_before.values()), "Positive downgrade source is not wholly room-owned"
                await session.run_sync(migrate, "downgrade")
                assert await nullability() == {table: ("NO", "NO") for table in expected}
                await session.run_sync(migrate, "upgrade")
                assert await nullability() == expected
            else:
                await session.execute(update(ElectricalDevicePlacement).where(
                    ElectricalDevicePlacement.id == pump.id,
                    ElectricalDevicePlacement.design_run_id == run_id,
                ).values(room_id=None).execution_options(synchronize_session=False))
                with pytest.raises(RuntimeError, match="ELECTRICAL_ROOM_OWNERSHIP_REQUIRED"):
                    await session.run_sync(migrate, "downgrade")
                assert await nullability() == expected, "Refused downgrade changed schema"
                await session.rollback()
            complete_after = []
            for model, source_row in zip((ElectricalLoad, ElectricalCircuit, ElectricalDevicePlacement), complete_before):
                complete_after.append(dict((await session.execute(select(model.__table__).where(
                    model.id == source_row["id"],
                ))).mappings().one()))
            assert complete_after == complete_before, "Migration changed original engineering rows"
            inventory_after = {}
            for model in (ElectricalLoad, ElectricalCircuit, ElectricalDevicePlacement):
                inventory_after[model.__tablename__] = [dict(row) for row in (await session.execute(
                    select(model.__table__).where(model.project_id == uuid.UUID(project["id"])).order_by(model.id)
                )).mappings()]
            assert inventory_after == inventory_before, "Migration changed full electrical source inventory/fields"
            (tmp_path / "migration-proof.json").write_text(json.dumps({
                "scope": "ACTUAL_MIGRATION_FUNCTIONS_ROLLBACK_TRANSACTION_NOT_REMOTE_DEPLOY",
                "audit": audit, "before": complete_before, "after": complete_after,
                "nullability": await nullability(),
                "all_source_fields_retained": True,
                "source_table_counts": {key: len(rows) for key, rows in inventory_after.items()},
            }, indent=2, default=str), encoding="utf-8")
        elif audit == "frozen_spatial_basis":
            spatial = run["input_snapshot"]["mep_design_basis"].get("electrical_spatial_source")
            assert isinstance(spatial, dict), "ES1: real API run froze basis before architecture sources"
            assert spatial["schema"] == "scaffold.electrical_spatial_source/1"
            assert spatial["source_schema"] == architecture["schema"]
            for key in ("floors", "rooms", "boundaries", "walls", "openings", "stair_shafts", "site_boundary_vertices"):
                source_rows = (architecture[key] if key in architecture
                               else architecture["ancillary_geometry"][key])
                expected = [{k: v for k, v in row.items() if k != "design_run_id"} for row in source_rows]
                assert spatial[key] == expected, f"ES1: actual API frozen {key} differs from architecture"
        elif audit == "optional_room_persistence":
            rejected = []
            # Each savepoint is rolled back, including successful writes. Only
            # actual API-created pump rows are touched; no fixture SQL models.
            for model, row in ((ElectricalLoad, load), (ElectricalCircuit, circuit),
                               (ElectricalDevicePlacement, pump)):
                identifier, floor_id = row.id, row.floor_id
                savepoint = await session.begin_nested()
                try:
                    await session.execute(update(model).where(
                        model.id == identifier, model.design_run_id == run_id,
                        model.project_id == uuid.UUID(project["id"]),
                    ).values(room_id=None).execution_options(synchronize_session=False))
                    readback = (await session.execute(select(model.room_id, model.floor_id).where(
                        model.id == identifier, model.design_run_id == run_id,
                    ))).one()
                    assert readback == (None, floor_id), f"ES5: ownership write/read diverged: {model.__tablename__}"
                except IntegrityError as exc:
                    rejected.append({"table": model.__tablename__, "row_id": str(identifier),
                                     "error": str(exc), "traceback": traceback.format_exc()})
                finally:
                    await savepoint.rollback()
            after_rows = []
            for model, row in ((ElectricalLoad, load), (ElectricalCircuit, circuit),
                               (ElectricalDevicePlacement, pump)):
                actual = (await session.execute(select(model.room_id, model.floor_id).where(model.id == row.id))).one()
                after_rows.append({"table": model.__tablename__, "id": str(row.id),
                                   "room_id": str(actual.room_id) if actual.room_id is not None else None,
                                   "floor_id": str(actual.floor_id)})
            assert after_rows == before_rows, "Savepoint probe changed original API-created ownership"
            constraints = []
            for model, source_row in zip((ElectricalLoad, ElectricalCircuit, ElectricalDevicePlacement), complete_before):
                for column, invalid, expected_state in (("floor_id", None, "23502"),
                                                        ("floor_id", uuid.uuid4(), "23503"),
                                                        ("room_id", uuid.uuid4(), "23503")):
                    with pytest.raises(IntegrityError) as rejection:
                        async with session.begin_nested():
                            await session.execute(update(model).where(model.id == source_row["id"]).values(
                                {column: invalid},
                            ).execution_options(synchronize_session=False))
                    assert rejection.value.orig.sqlstate == expected_state, (
                        model.__tablename__, column, rejection.value,
                    )
                    constraints.append({"table": model.__tablename__, "column": column,
                                        "sqlstate": rejection.value.orig.sqlstate})
                actual = dict((await session.execute(select(model.__table__).where(
                    model.id == source_row["id"],
                ))).mappings().one())
                assert actual == source_row, "Ownership/constraint probes changed original engineering values"
            (tmp_path / "retained-constraints.json").write_text(json.dumps(constraints, indent=2), encoding="utf-8")
            (tmp_path / "persistence-rejections.json").write_text(json.dumps(rejected, indent=2), encoding="utf-8")
            assert rejected == [], f"ES5: actual roomless floor-owned writes rejected; full traces in {tmp_path}: {[row['table'] for row in rejected]}"
        else:
            point = Point(float(pump.x_m), float(pump.y_m))
            site_vertices = sorted(architecture["ancillary_geometry"]["site_boundary_vertices"],
                                   key=lambda row: row["vertex_order"])
            site = Polygon([(row["x_m"], row["y_m"]) for row in site_vertices])
            assert site.is_valid and site.area > 0
            ground_id = next(row["id"] for row in architecture["floors"] if row["floor_number"] == 1)
            ground_rooms = [row for row in architecture["rooms"] if row["floor_id"] == ground_id]
            polygons = []
            for room in ground_rooms:
                vertices = sorted((row for row in architecture["boundaries"] if row["room_id"] == room["id"]),
                                  key=lambda row: row["vertex_order"])
                polygon = Polygon([(row["x_m"], row["y_m"]) for row in vertices])
                assert polygon.is_valid and polygon.area > 0
                polygons.append((room["id"], polygon))
            source = _build_generator_input(*await ExportService()._load_generation_data(session, run_id))
            assert source.dxf_composition is not None
            exported = [row for row in source.dxf_composition.devices if str(row.id) == str(pump.id)]
            assert len(exported) == 1
            assert (exported[0].x_mm, exported[0].y_mm) == (float(pump.x_m) * 1000, float(pump.y_m) * 1000)
            violations = {
                "invented_room_owner": pump.room_id is not None,
                "outside_site": not site.covers(point),
                "inside_ground_room_ids": [identifier for identifier, polygon in polygons if polygon.covers(point)],
                "export_room_owner": exported[0].room_id,
            }
            (tmp_path / "spatial-violations.json").write_text(json.dumps(violations, indent=2), encoding="utf-8")
            assert violations == {"invented_room_owner": False, "outside_site": False,
                                  "inside_ground_room_ids": [], "export_room_owner": None}, (
                f"ES3/ES7: actual source pump remains indoor or export invents ownership: {violations}"
            )
