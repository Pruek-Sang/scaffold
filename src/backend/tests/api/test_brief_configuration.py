"""RF03 opt-in contract. Exercise the same catalog and compiler as a real Brief."""

from uuid import UUID

import pytest
from httpx import AsyncClient

from app.schemas.brief import HouseReference
from app.services.brief_configuration import freeze_configuration, resolve_reference

REFERENCE = {"archetype_id": "SC-1F-MUJI", "catalog_version": "1.0.1"}


def test_only_a_pictured_selection_adds_provenance() -> None:
    spec = {"program": {"parking_count": {"value": 0, "source": "user"}}}
    freeze_configuration(spec, {})
    assert "brief_configuration" not in spec
    reference = resolve_reference(HouseReference(**REFERENCE))
    freeze_configuration(spec, {"reference": reference})
    saved = spec["brief_configuration"]["reference"]
    assert saved["status"] == "CONCEPT_REFERENCE_ONLY"
    assert saved["overrides"]["parking_count"]["value"] == 0
    assert list(spec["program"]) == ["parking_count"]
    assert "overrides" not in reference


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
async def test_reference_contract(async_client: AsyncClient, auth_headers_fixture, project_factory, test_session):
    from app.models.bim_core import Message, ProjectSpec

    project = await project_factory(name="Gallery selection")
    url = f"/api/v1/brief/projects/{project['id']}/turns"
    text = ("2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m "
            "depth 20 m facing north north aligns with front budget 2.5 million "
            "4 people parking 0 cars architecture electrical sanitary structural BOQ")
    payload = {"input": {"content": text}, "preliminary": True}
    for bad in ({"catalog_version": "old"}, {"archetype_id": "SC-2F-COMPACT"}, {"storeys": 4}):
        response = await async_client.post(url, headers=auth_headers_fixture,
            json={**payload, "reference": {**REFERENCE, **bad}})
        assert response.status_code == 422
    response = await async_client.post(url, headers=auth_headers_fixture, json={**payload, "reference": REFERENCE})
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["spec_generated"], data["unresolved"]
    assert (await test_session.get(Message, UUID(data["user_message_id"]))).content == text
    spec = (await test_session.get(ProjectSpec, UUID(data["spec_id"]))).spec_json
    assert spec["brief_configuration"]["reference"]["archetype_id"] == "SC-1F-MUJI"
    assert spec["program"]["floor_count"]["value"] == 2
