"""Real API repeat source/model before expensive CAD rendering; no core spies."""
from dataclasses import asdict
import json
from pathlib import Path
import uuid

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.exports import ExportService, _build_generator_input
from app.services.generators.drawing_set_model import build_drawing_set_model, _drawing_semantic_value
from tests.helpers.same_spec_mep_source import assert_same_physical_mep_basis
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _revise_spec, _run_design,
    canonical_standard_profile as canonical_standard_profile,
)


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures(
    "auto_apply_migrations", "canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")]


def differences(first, second, path="$"):
    if type(first) is not type(second):
        return [{"path": path, "first": first, "second": second}]
    if isinstance(first, dict):
        result = []
        for key in sorted(first.keys() | second.keys()):
            if key not in first or key not in second:
                result.append({"path": f"{path}.{key}", "first": first.get(key), "second": second.get(key), "missing": True})
            else:
                result.extend(differences(first[key], second[key], f"{path}.{key}"))
        return result
    if isinstance(first, list):
        if len(first) != len(second):
            return [{"path": path, "first_length": len(first), "second_length": len(second)}]
        return [difference for index, (left, right) in enumerate(zip(first, second, strict=True))
                for difference in differences(left, right, f"{path}[{index}]")]
    return [] if first == second else [{"path": path, "first": first, "second": second}]


async def test_actual_same_spec_drawing_model_repeat(request: pytest.FixtureRequest, tmp_path: Path):
    client, headers, engine = (request.getfixturevalue(key) for key in ("async_client", "auth_headers_fixture", "test_engine"))
    project = await request.getfixturevalue("project_factory")(name="P28I same-spec DrawingSet source")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "one floor house 3 bedrooms 3 bathrooms land 100 sq.wah width 16 m depth 25 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ"))
    loads = [{"id": identity, "name": name, "type": "air_conditioner", "power_w": 1800., "quantity": 1, "source": "user"}
             for identity, name in (("AC-LIVING", "AC Living"), ("AC-BEDROOM-2", "AC Bedroom 2"), ("AC-BEDROOM-3", "AC Bedroom 3"))]
    spec = await _revise_spec(client, headers, project["id"], brief["spec_id"], {
        "program.has_ev": True, "electrical.phases": 3, "electrical.voltage": 230., "electrical.voltage_ll": 400.,
        "electrical.loads": loads, "solar.intent": "installed", "solar.system_type": "on_grid",
        "solar.target_load_ids": [row["id"] for row in loads],
        "solar.ac_hours_per_day": {row["id"]: 8. for row in loads}, "solar.ev_kwh_per_day": 14.,
        "solar.peak_sun_hours": 5., "solar.derate": .8, "solar.panel_watt": 550., "solar.roof_area_m2": 80.,
        "ev.charger_power_kw": 7.,
    })
    runs, calculations, inputs, models = [], [], [], []
    for _ in range(2):
        run, calc, _boq = await _run_design(client, headers, project["id"], spec["id"])
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
        assert (str(source.project_id), str(source.spec_id), str(source.design_run_id)) == (project["id"], spec["id"], run["id"])
        runs.append(run)
        calculations.append(calc)
        inputs.append(json.loads(json.dumps(asdict(source), default=str)))
        models.append(build_drawing_set_model(source).to_payload())
    assert_same_physical_mep_basis(*runs, *calculations)
    semantic = [_drawing_semantic_value(model["composition"]) for model in models]
    delta = differences(*semantic)
    record = {"scope": "ACTUAL_API_PG_SAME_SPEC_DRAWING_MODELS_NOT_RENDERED_OR_CLOUD",
              "runs": runs, "calculations": calculations, "inputs": inputs, "models": models, "all_semantic_differences": delta}
    (tmp_path / "actual-drawing-pair.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    assert models[0]["model_hash"] == models[1]["model_hash"], ("DRAWING_SAME_PHYSICAL_SOURCE_DIFFERENT_HASH", delta)
