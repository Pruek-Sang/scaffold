"""A room swap may replace the active design only once, and only when every gate passes."""

import asyncio
import io
import json
import zipfile
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from tests.api.test_brief_configuration import _pilot_turn

PAIR = ("LIV-01", "DIN-01")
LIVE_TABLES = ("floors", "rooms", "room_boundary_vertices", "wall_segments", "openings", "roof_planes", "columns")


@pytest.fixture
async def house(async_client, auth_headers_fixture, project_factory, test_session, auto_apply_migrations):
    """A calculated MUJI house with helpers for the swap request and the active state."""
    from src.database.seeds.seed_standard_profiles import seed_standard_profiles
    from tests.integration.test_phase28h_design_run_roundtrip import _run_design

    project = await project_factory(name="Layout promotion")
    base = f"/api/v1/projects/{project['id']}"

    async def call(method, path, **kwargs):
        return await async_client.request(method, path, **{"headers": auth_headers_fixture, **kwargs})

    payload = _pilot_turn(False, False)
    payload["pilot_layout"].update(
        frame_study="fixed-frame-1217-v1", footprint_width_m=10.5, footprint_depth_m=10.5)
    response = await call("POST", f"/api/v1/brief/projects/{project['id']}/turns", json=payload)
    assert response.status_code == 201, response.text
    spec_id = response.json()["spec_id"]
    await seed_standard_profiles(test_session)
    run, _, _ = await _run_design(async_client, auth_headers_fixture, project["id"], spec_id)
    path = f"{base}/specs/{spec_id}"

    async def draft(pair=PAIR):
        request = {"swap": list(pair), "source_run_id": run["id"]}
        shown = await call("POST", path + "/layout-preview", json=request)
        assert shown.status_code == 200 and shown.json()["status"] == "FEASIBLE", shown.text
        return {**request, **{key: shown.json()[key] for key in ("draft_id", "source_fingerprint")}}

    async def rows(query):
        result = (await test_session.execute(text(query), {"project": project["id"]})).all()
        await test_session.rollback()
        return [tuple(row) for row in result]

    async def revisions():
        """Return {version: (spec id, is active)}."""
        return {version: (str(key), latest) for version, key, latest in await rows(
            "SELECT version, id, is_latest FROM bim.project_specs "
            "WHERE project_id = CAST(:project AS uuid) ORDER BY version")}

    async def live():
        """Every current geometry row, byte for byte."""
        return {table: await rows(
            f"SELECT CAST(to_jsonb(t) AS text) FROM bim.{table} t "
            "WHERE project_id = CAST(:project AS uuid) ORDER BY id") for table in LIVE_TABLES}

    async def active():
        listed = (await call("GET", base + "/design-runs")).json()
        return {
            "specs": [key for key, latest in (await revisions()).values() if latest],
            "newest_run": listed["runs"][0]["id"], "live": await live(),
        }

    return SimpleNamespace(
        project=project, base=base, path=path, spec_id=spec_id, run=run, call=call, draft=draft,
        revisions=revisions, live=live, active=active,
        commit=lambda body: call("POST", path + "/layout-commit", json=body))


async def _raise(*_args, **_kwargs):
    raise RuntimeError("Injected failure")


def _inject(case, patch):
    """Break one step of the swap. Every target is the real function that step calls."""
    from app.api import specs
    from app.models.run_results import CalcResult
    from app.services import exports
    from app.services.calculators import orchestrator
    from app.services.spec_service import SpecService
    from sqlalchemy import delete

    if case == "run-not-created":
        patch.setattr(specs, "create_design_run", _raise)
    elif case == "run-fails":
        patch.setattr(orchestrator, "calculate_house", _raise)
    elif case == "discipline-fails-midway":
        patch.setattr(orchestrator, "_calc_hvac", _raise)
    elif case == "completed-but-incomplete":
        execute = specs.execute_run_or_http_error

        async def without_civil(db, run_id, **kwargs):
            run = await execute(db, run_id, **kwargs)
            assert run.status == "completed"
            await db.execute(delete(CalcResult).where(
                CalcResult.design_run_id == run_id, CalcResult.discipline == "civil"))
            await db.commit()
            return run

        patch.setattr(specs, "execute_run_or_http_error", without_civil)
    elif case == "document-missing":
        patch.setitem(exports.DOCUMENT_GENERATORS, "A3", lambda: SimpleNamespace(generate=_raise))
    elif case == "document-batch-stops":
        patch.setattr(exports.ExportService, "generate_all", _raise)
    elif case == "preview-from-another-run":
        render = exports._render_export

        def wrong_preview(source, code, export_id):
            result, content, metadata = render(source, code, export_id)
            if code == "A-12":
                metadata["preview_binding"]["run"] = str(uuid4())
            return result, content, metadata

        patch.setattr(exports, "_render_export", wrong_preview)
    else:
        assert case == "promotion-fails"
        patch.setattr(SpecService, "require_unsigned", _raise, raising=False)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", [
    "run-not-created", "run-fails", "discipline-fails-midway", "completed-but-incomplete",
    "document-missing", "document-batch-stops", "promotion-fails", "preview-from-another-run",
])
async def test_failed_swap_leaves_the_active_design_unchanged(case, house, monkeypatch):
    before = await house.active()
    body = await house.draft()
    with monkeypatch.context() as patch:
        _inject(case, patch)
        response = await house.commit(body)
    # The request was accepted and saved as a draft. That alone must not change the design.
    assert response.status_code == 201, response.text
    assert await house.active() == before
    result = response.json()
    assert (await house.revisions())[2] == (result["spec_id"], False)
    state = (await house.call("GET", f"{house.base}/specs/{result['spec_id']}/layout-promotion")).json()
    assert state["status"] == "held" and state["gate_status"] == "GATE_FAILED", state
    assert [row["code"] for row in state["gates"] if row["status"] == "FAIL"], state
    if case == "preview-from-another-run":
        assert any(row["code"] == "VIEWER" and row["status"] == "FAIL" for row in state["gates"])
    listed, = (await house.call("GET", house.base + "/specs/layout-drafts")).json()
    assert (listed["spec_id"], listed["version"], listed["status"]) == (result["spec_id"], 2, "held")
    # A draft keeps only a run that finished its calculation. A failed run has nothing to open.
    calculated = case not in {"run-not-created", "run-fails", "discipline-fails-midway"}
    assert (listed["design_run_id"], listed["run_status"]) == (
        (result["design_run_id"], "completed") if calculated else (None, None))
    if case == "document-missing":
        await _open_draft_by_run(house, result["design_run_id"])
    # The source can still be previewed, and the same request finishes the same draft.
    assert await house.draft() == body
    if case in {"run-not-created", "document-missing"}:
        retried = await house.commit(body)
        assert retried.status_code == 201 and retried.json()["spec_id"] == result["spec_id"], retried.text
        assert await house.revisions() == {1: (house.spec_id, False), 2: (result["spec_id"], True)}
        assert (await house.call("GET", house.base + "/specs/layout-drafts")).json() == []
        for run_id, latest in ((house.run["id"], False), (retried.json()["design_run_id"], True)):
            canvas = await house.call("GET", house.base + "/canvas-data", params={"run_id": run_id})
            assert (canvas.status_code, canvas.json()["is_latest"]) == (200, latest), canvas.text[:300]


async def _open_draft_by_run(house, draft_run):
    """Every page and file of an open draft must come from its own run."""
    history = house.base + "/run-history"
    first = (await house.call("GET", history, params={"limit": 1})).json()
    assert first["has_more"]
    assert "input_snapshot" not in first["runs"][0]
    second = (await house.call("GET", history, params={"limit": 1, "offset": 1})).json()
    by_run = {item["id"]: item for item in first["runs"] + second["runs"]}
    assert by_run[draft_run]["draft_status"] == "held"
    assert not by_run[draft_run]["is_current"]
    assert by_run[house.run["id"]]["is_current"]
    pair = {"run_id": house.run["id"], "compare_id": draft_run}
    entries = (await house.call("GET", history, params=pair)).json()["runs"]
    assert {row["version"] for row in entries} == {1, 2}
    invalid = await house.call("GET", history, params={**pair, "compare_id": str(uuid4())})
    assert invalid.status_code == 404

    async def package(audience, run_id=None):
        return await house.call(
            "GET", f"{house.base}/packages/{audience}.zip", params={"run_id": run_id} if run_id else None)

    canvas = await house.call("GET", house.base + "/canvas-data", params={"run_id": draft_run})
    assert canvas.status_code == 200 and canvas.json()["run_id"] == draft_run, canvas.text[:300]
    assert canvas.json()["is_latest"] is False
    preview = await package("preview", draft_run)
    assert preview.status_code == 200, preview.text
    with zipfile.ZipFile(io.BytesIO(preview.content)) as files:
        assert json.loads(files.read("manifest.json"))["design_run_id"] == draft_run
    issued = await package("owner", draft_run)
    assert (issued.status_code, issued.json()["detail"]["code"]) == (409, "draft_not_promoted")
    # The source has no files yet. Neither spelling may fall back to the files of the draft.
    for run_id in (None, house.run["id"]):
        source = await package("preview", run_id)
        assert (source.status_code, source.json()["detail"]["code"]) == (409, "preview_empty")
    unknown = await package("preview", str(uuid4()))
    assert (unknown.status_code, unknown.json()["detail"]["code"]) == (404, "run_not_found")


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["private-transit", "below-minimum-area"])
async def test_refused_pair_writes_nothing(case, house, monkeypatch):
    from app.services import bounded_relayout

    pair = ("DIN-01", "BED-02") if case == "private-transit" else PAIR
    if case == "below-minimum-area":
        monkeypatch.setattr(bounded_relayout, "THAI_MIN_BEDROOM_NET_AREA_M2", 30.0)
    before = await house.revisions(), await house.active()
    request = {"swap": list(pair), "source_run_id": house.run["id"]}
    shown = (await house.call("POST", house.path + "/layout-preview", json=request)).json()
    assert shown["status"] == "INFEASIBLE" and shown["infeasibility_reasons"], shown
    refused = await house.commit({**request, **{key: shown[key] for key in ("draft_id", "source_fingerprint")}})
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"]["code"] == "LAYOUT_NOT_FEASIBLE"
    assert (await house.revisions(), await house.active()) == before


@pytest.mark.asyncio
async def test_one_request_owns_one_revision_and_waits_for_every_document(house, monkeypatch):
    from app.services.exports import ExportService

    body, seen = await house.draft(), []
    generate = ExportService.generate_all
    before = await house.active()

    async def watched(self, db, run_id, **kwargs):
        # Documents are still being written, so every reader must see the old design.
        seen.append(await house.active() == before)
        return await generate(self, db, run_id, **kwargs)

    monkeypatch.setattr(ExportService, "generate_all", watched)
    answers = sorted(await asyncio.gather(house.commit(body), house.commit(body)), key=lambda r: r.status_code)
    result = answers[0].json()
    # The late request either meets the work in progress or reads the finished revision.
    assert answers[0].status_code == 201, answers[0].text
    assert answers[1].status_code == 409 or answers[1].json()["spec_id"] == result["spec_id"], answers[1].text
    assert seen == [True]
    again = await house.commit(body)
    assert again.status_code == 201, again.text
    assert (again.json()["spec_id"], again.json()["design_run_id"]) == (
        result["spec_id"], result["design_run_id"])
    assert seen == [True]
    assert await house.revisions() == {1: (house.spec_id, False), 2: (result["spec_id"], True)}
    after = await house.active()
    assert after["newest_run"] == result["design_run_id"] and after["live"] != before["live"]
    state = again.json()["promotion"]
    # Gates without a checker are named, never counted as passed.
    missing = {row["code"] for row in state["gates"] if row["status"] in {"OPEN", "NOT_REGISTERED"}}
    assert state["status"] == "promoted"
    assert state["gate_status"] == ("GATE_INCOMPLETE" if missing else "GATE_COMPLETE")


@pytest.mark.asyncio
async def test_two_windows_on_one_source_have_one_winner(house):
    # The reversed pair is a different request for the same source.
    bodies = [await house.draft(), await house.draft(PAIR[::-1])]
    assert bodies[0]["draft_id"] != bodies[1]["draft_id"]
    answers = await asyncio.gather(*(house.commit(body) for body in bodies))
    saved = [r.json()["spec_id"] for r in answers if r.status_code == 201]
    assert {r.status_code for r in answers} <= {201, 409}, [r.text for r in answers]
    states = [(await house.call("GET", f"{house.base}/specs/{key}/layout-promotion")).json() for key in saved]
    winner, = [s for s in states if s["status"] == "promoted"]
    assert all(s["status"] == "superseded" for s in states if s is not winner), states
    assert [key for key, latest in (await house.revisions()).values() if latest] == [winner["spec_id"]]
    run = (await house.call("GET", f"/api/v1/design-runs/{winner['design_run_id']}")).json()
    frozen = {r["id"]: r["source_spec_id"] for r in run["input_snapshot"]["architecture_geometry"]["floors"]}
    assert set(frozen.values()) == {winner["spec_id"]}


@pytest.mark.asyncio
async def test_late_result_does_not_replace_newer_work(house, monkeypatch):
    from app.services.exports import ExportService

    body = await house.draft()
    generate, newer = ExportService.generate_all, []

    async def revised_meanwhile(self, db, run_id, **kwargs):
        batch = await generate(self, db, run_id, **kwargs)
        response = await house.call("POST", house.path + "/revise", json={"edits": {"program.occupant_count.value": 5}})
        assert response.status_code in {200, 201}, response.text
        newer.append((response.json()["id"], await house.live()))
        return batch

    monkeypatch.setattr(ExportService, "generate_all", revised_meanwhile)
    response = await house.commit(body)
    assert response.status_code == 201, response.text
    (newest, rows), = newer
    assert [key for key, latest in (await house.revisions()).values() if latest] == [newest]
    assert await house.live() == rows
    state = (await house.call(
        "GET", f"{house.base}/specs/{response.json()['spec_id']}/layout-promotion")).json()
    assert state["status"] == "superseded", state
    refused = await house.commit(body)
    assert refused.status_code == 409, refused.text


async def _run_again(house, spec_id=None):
    """Calculate a revision again without editing it."""
    response = await house.call("POST", house.base + "/design-runs", json={"spec_id": spec_id or house.spec_id})
    assert response.status_code == 201 and response.json()["status"] == "completed", response.text
    return response.json()["id"]


async def _current_run(house):
    listed = (await house.call("GET", house.base + "/run-history")).json()["runs"]
    current, = [row["id"] for row in listed if row["is_current"]]
    return current


@pytest.mark.asyncio
async def test_a_newer_run_of_the_same_revision_becomes_the_only_swap_source(house, monkeypatch):
    from app.services.calculators import orchestrator

    old = await house.draft()
    # A calculation that fails does not replace the run that finished.
    with monkeypatch.context() as patch:
        patch.setattr(orchestrator, "calculate_house", _raise)
        failed = await house.call("POST", house.base + "/design-runs", json={"spec_id": house.spec_id})
    assert failed.status_code == 500, failed.text
    assert await _current_run(house) == house.run["id"]
    assert await house.draft() == old

    newer = await _run_again(house)
    assert await _current_run(house) == newer
    before = await house.revisions(), await house.active()
    shown = await house.call("POST", house.path + "/layout-preview", json={
        "swap": list(PAIR), "source_run_id": house.run["id"]})
    for refused in (shown, await house.commit(old)):
        assert refused.status_code == 409, refused.text
        assert refused.json()["detail"]["code"] == "LAYOUT_RUN_SUPERSEDED"
    assert (await house.revisions(), await house.active()) == before

    shown = await house.call("POST", house.path + "/layout-preview", json={
        "swap": list(PAIR), "source_run_id": newer})
    assert shown.status_code == 200 and shown.json()["status"] == "FEASIBLE", shown.text
    body = {"swap": list(PAIR), "source_run_id": newer,
            **{key: shown.json()[key] for key in ("draft_id", "source_fingerprint")}}
    saved = await house.commit(body)
    assert saved.status_code == 201, saved.text
    result = saved.json()
    revisions = {1: (house.spec_id, False), 2: (result["spec_id"], True)}
    assert await house.revisions() == revisions
    assert await _current_run(house) == result["design_run_id"]
    # A later run must not break a repeated request that already succeeded.
    latest = await _run_again(house, result["spec_id"])
    again = await house.commit(body)
    assert again.status_code == 201, again.text
    assert [again.json()[key] for key in ("spec_id", "design_run_id")] == [
        result[key] for key in ("spec_id", "design_run_id")]
    assert again.json()["promotion"]["status"] == "promoted"
    assert await house.revisions() == revisions
    assert await _current_run(house) == latest


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["during-the-check", "after-it-was-held"])
async def test_a_newer_run_of_the_same_revision_stops_an_unfinished_swap(case, house, monkeypatch):
    from app.services import exports

    body, live, newer = await house.draft(), await house.live(), []
    generate = exports.ExportService.generate_all

    async def recalculated_meanwhile(self, db, run_id, **kwargs):
        batch = await generate(self, db, run_id, **kwargs)
        newer.append(await _run_again(house))
        return batch

    held = case == "after-it-was-held"
    with monkeypatch.context() as patch:
        patch.setattr(exports.ExportService, "generate_all", _raise if held else recalculated_meanwhile)
        response = await house.commit(body)
    assert response.status_code == 201, response.text
    if held:
        newer.append(await _run_again(house))
    draft = f"{house.base}/specs/{response.json()['spec_id']}/layout-promotion"
    expected = "held" if held else "superseded"
    assert (await house.call("GET", draft)).json()["status"] == expected
    refused = await house.commit(body)
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"]["code"] == "LAYOUT_DRAFT_SUPERSEDED"
    assert (await house.call("GET", draft)).json()["status"] == expected
    assert await house.revisions() == {1: (house.spec_id, True), 2: (response.json()["spec_id"], False)}
    assert await house.live() == live
    assert await _current_run(house) == newer[0]


@pytest.mark.asyncio
async def test_sales_and_outsiders_cannot_write_through_any_layout_path(
    house, async_client, auth_user, test_engine, test_session,
):
    from app.auth.jwt import create_access_token
    from app.auth.password import hash_password
    from app.models.admin import Role, User, UserRole
    from app.models.bim_core import ProjectMember
    from sqlalchemy import delete, select
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    factory = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        role = (await session.execute(select(Role).where(Role.name == "Contractor"))).scalar_one()
        people = {name: User(
            email=f"layout_{name}_{uuid4().hex[:8]}@scaffold-test.dev", password_hash=hash_password("Layout123!"),
            display_name=name, is_active=True, is_superuser=False) for name in ("sales", "outsider")}
        session.add_all(people.values())
        await session.flush()
        session.add_all(UserRole(user_id=user.id, role_id=role.id) for user in people.values())
        session.add(ProjectMember(
            project_id=UUID(house.project["id"]), user_id=people["sales"].id, role="sales"))
        await session.commit()
    try:
        body, before = await house.draft(), (await house.revisions(), await house.live())
        room = (await house.call("GET", house.base + "/rooms")).json()["items"][0]
        turn = _pilot_turn(False, True)
        brief = f"/api/v1/brief/projects/{house.project['id']}"
        writes = [
            ("POST", house.base + "/rooms", {
                "floor_id": room["floor_id"], "room_code": "X-01", "name": "X", "room_type": "bedroom"}),
            ("PATCH", f"{house.base}/rooms/{room['id']}", {"width_m": 5}),
            ("DELETE", f"{house.base}/rooms/{room['id']}", None),
            ("POST", brief + "/turns", turn),
            ("POST", house.base + "/specs", {"spec_json": {}}),
            ("PATCH", house.path, {"status": "approved"}),
            ("POST", house.path + "/finalize", None),
            ("POST", house.path + "/revise", {"edits": {"program.occupant_count.value": 5}}),
            ("POST", house.path + "/layout-commit", body),
            ("POST", house.base + "/design-runs", {"spec_id": house.spec_id}),
        ]
        preview = ("POST", house.path + "/layout-preview", {"swap": list(PAIR), "source_run_id": house.run["id"]})
        answers = {}
        for name, status in (("sales", 403), ("outsider", 404)):
            token = create_access_token(user_id=str(people[name].id), role_names=["Contractor"])
            headers = {"Authorization": f"Bearer {token}"}
            for method, path, payload in writes + ([preview] if name == "outsider" else []):
                response = await async_client.request(method, path, headers=headers, json=payload)
                if response.status_code != status:
                    answers[name, method, path] = (response.status_code, response.text[:200])
            # A sales member may look at a swap. Looking must not write anything.
            if name == "sales":
                shown = await async_client.request(preview[0], preview[1], headers=headers, json=preview[2])
                assert shown.status_code == 200, shown.text
            state = await async_client.get(house.path + "/layout-promotion", headers=headers)
            assert state.status_code == (200 if name == "sales" else 404), state.text
        assert not answers
        assert (await house.revisions(), await house.live()) == before
    finally:
        async with factory() as session:
            await session.execute(delete(User).where(User.id.in_([user.id for user in people.values()])))
            await session.commit()


def test_a_gate_without_a_checker_never_counts_as_passed():
    from app.services.layout_gates import REQUIRED_GATES, gate, gate_status, register_gate

    passed = [gate(code, []) for code in REQUIRED_GATES]
    assert gate_status(passed) == "GATE_COMPLETE"
    assert gate_status(passed[1:]) == "GATE_INCOMPLETE"
    assert gate_status([{**passed[0], "status": "NOT_REGISTERED"}, *passed[1:]]) == "GATE_INCOMPLETE"
    assert gate_status([gate(passed[0]["code"], ["broken"]), *passed[1:]]) == "GATE_FAILED"
    with pytest.raises(ValueError):
        register_gate("UNKNOWN")
    with pytest.raises(ValueError):
        register_gate("CALCULATION")(None)


@pytest.mark.asyncio
async def test_room_trigger_restores_original_timestamp_then_stamps_normal_edits(house, test_session):
    from app.services.layout_drafts import apply_geometry, capture_geometry

    project = UUID(str(house.project["id"]))
    before = await capture_geometry(test_session, project)
    assert before["rooms"] != "[]"

    async def edit():
        changed = (await test_session.execute(text(
            "UPDATE bim.rooms SET updated_at = TIMESTAMPTZ '2000-01-01 00:00:00+00' "
            "WHERE project_id = CAST(:project AS uuid) RETURNING updated_at = now()"
        ), {"project": str(project)})).scalars().all()
        assert changed and all(changed)

    try:
        await edit()
        await apply_geometry(test_session, project, before)
        assert await capture_geometry(test_session, project) == before
        await edit()
    finally:
        await test_session.rollback()
