"""A room swap may replace the active design only once, and only when every gate passes."""

import asyncio
import io
import json
import zipfile
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text, update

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

    async def rows(query, project_id=None):
        result = (await test_session.execute(text(query), {"project": project_id or project["id"]})).all()
        await test_session.rollback()
        return [tuple(row) for row in result]

    async def revisions():
        """Return {version: (spec id, is active)}."""
        return {version: (str(key), latest) for version, key, latest in await rows(
            "SELECT version, id, is_latest FROM bim.project_specs "
            "WHERE project_id = CAST(:project AS uuid) ORDER BY version")}

    async def live(project_id=None):
        """Every current geometry row, byte for byte."""
        return {table: await rows(
            f"SELECT CAST(to_jsonb(t) AS text) FROM bim.{table} t "
            "WHERE project_id = CAST(:project AS uuid) ORDER BY id", project_id) for table in LIVE_TABLES}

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


SUPERSEDED = {
    "code": "SPEC_REVISION_SUPERSEDED",
    "message": "The current plan belongs to another revision. Open the current revision and calculate it."}
CHANGED = {
    "code": "PLAN_CHANGED_DURING_RUN",
    "message": "This plan changed while it was being calculated. Open the current revision and calculate it again."}


async def _run_until(house, monkeypatch, release, late, module, name, base, spec_id):
    """Start a run and hold it where it calls this step."""
    reached, step = asyncio.Event(), getattr(module, name)

    paused = {}

    async def held(*args, **kwargs):
        paused.update(kwargs)
        reached.set()
        # The limit frees every lock of this run, so a blocked writer fails the test instead of hanging it.
        await asyncio.wait_for(release.wait(), 300)
        return await step(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(module, name, held)
        late.append(asyncio.create_task(house.call("POST", base + "/design-runs", json={"spec_id": spec_id})))
        signal = asyncio.create_task(reached.wait())
        try:
            await asyncio.wait({signal, late[-1]}, timeout=120, return_when=asyncio.FIRST_COMPLETED)
            assert reached.is_set(), (
                name, late[-1].result().status_code if late[-1].done() else "timeout before pause")
        finally:
            signal.cancel()
    return paused


async def _saved_plan(house, project_factory, **spec_json):
    """Return (project id, its URL, spec id) of a plain house that has rooms but no run."""
    project = await project_factory()
    base = f"/api/v1/projects/{project['id']}"
    bare = await house.call("POST", base + "/specs", json={"spec_json": spec_json})
    assert bare.status_code == 201, bare.text
    # Only a revision writes the rooms.
    saved = await house.call("POST", f"{base}/specs/{bare.json()['id']}/revise", json={
        "edits": {"program.occupant_count.value": 3}})
    assert saved.status_code == 200, saved.text
    return project["id"], base, saved.json()["id"]


def _given(**values):
    return {key: {"value": value, "source": "user", "confidence": 1.0} for key, value in values.items()}


async def _lose_the_openings(test_session, project):
    """A plan without a door is repaired by its next run."""
    await test_session.execute(
        text("DELETE FROM bim.openings WHERE project_id = CAST(:project AS uuid)"), {"project": project})
    await test_session.commit()


async def _repair_is_kept_only_with_its_run(house, project_factory, test_session, monkeypatch):
    from app.services.calculators import orchestrator

    project, base, spec_id = await _saved_plan(
        house, project_factory,
        program=_given(floor_count=2, bedroom_count=3, bathroom_count=2, occupant_count=4, car_parking=1),
        site=_given(area_sqw=50, front_orientation="north"), budget=_given(total_thb=2500000))
    await _lose_the_openings(test_session, project)
    before, calculated = await house.live(project), []
    assert before["rooms"] and before["wall_segments"] and before["openings"] == []

    async def fail(spec):
        calculated.append([row["opening_type"] for row in spec["openings"]])
        raise RuntimeError("Injected failure")

    with monkeypatch.context() as patch:
        patch.setattr(orchestrator, "calculate_house", fail)
        failed = await house.call("POST", base + "/design-runs", json={"spec_id": spec_id})
    assert failed.status_code == 500, failed.text
    # The calculation received the repaired doors, and none of that repair was kept.
    (repaired,) = calculated
    assert "door" in repaired
    assert await house.live(project) == before

    # A Brief turn starts by marking every revision as not latest. It is still open when the run finishes.
    release, late = asyncio.Event(), []
    try:
        await _run_until(house, monkeypatch, release, late, orchestrator, "calculate_house", base, spec_id)
        await test_session.execute(text(
            "UPDATE bim.project_specs SET is_latest = false WHERE project_id = CAST(:project AS uuid)"),
            {"project": project})
    finally:
        release.set()
        refused, = await asyncio.gather(*late)
        await test_session.rollback()
    assert (refused.status_code, refused.json()["detail"]) == (409, CHANGED), refused.text
    assert await house.live(project) == before

    # Without another change the same repair is kept.
    kept = await house.call("POST", base + "/design-runs", json={"spec_id": spec_id})
    assert kept.status_code == 201 and kept.json()["status"] == "completed", kept.text
    assert "door" in {json.loads(row)["opening_type"] for row, in (await house.live(project))["openings"]}
    await _late_run_reports_a_removed_floor(house, monkeypatch, project, base, spec_id)


async def _late_run_reports_a_removed_floor(house, monkeypatch, project, base, old):
    """A complete two-storey plan needs no repair, but its stair lights are checked against the live floors."""
    from app.services import brief_materialization, mep_materializer
    from app.services.calculators import orchestrator

    conflict, before = "ELECTRICAL_STAIR_FLOOR_SOURCE_CONFLICT", await house.live(project)
    assert len(before["floors"]) == 2
    materialize, repair = mep_materializer.materialize_mep_results, brief_materialization.materialize_brief_to_rooms
    raised, repaired = [], []

    async def conflicting(*_args, **_kwargs):
        raise ValueError(conflict)

    async def watched(*args, **kwargs):
        try:
            return await materialize(*args, **kwargs)
        except ValueError as error:
            raised.append(str(error))
            raise

    async def watched_repair(**kwargs):
        repaired.append(kwargs["project_spec"].id)
        return await repair(**kwargs)

    # Nothing replaced the plan, so the same conflict is a real error.
    with monkeypatch.context() as patch:
        patch.setattr(mep_materializer, "materialize_mep_results", conflicting)
        failed = await house.call("POST", base + "/design-runs", json={"spec_id": old})
    assert failed.status_code == 500, failed.text
    assert await house.live(project) == before

    release, late = asyncio.Event(), []
    with monkeypatch.context() as patch:
        patch.setattr(mep_materializer, "materialize_mep_results", watched)
        patch.setattr(brief_materialization, "materialize_brief_to_rooms", watched_repair)
        try:
            # The old run has read both floors and is calculating.
            await _run_until(house, monkeypatch, release, late, orchestrator, "calculate_house", base, old)
            revised = await house.call("POST", f"{base}/specs/{old}/revise", json={"edits": {
                "program.floor_count.value": 1, "program.bedroom_count.value": 1,
                "program.bathroom_count.value": 1, "program.car_parking.value": 0}})
            assert revised.status_code == 200, revised.text
            newer = await house.live(project)
            assert len(newer["floors"]) == 1
        finally:
            release.set()
            refused, = await asyncio.gather(*late)
    # The real check met the removed floor, and no repair took part.
    assert (raised, repaired) == ([conflict], [])
    assert (refused.status_code, refused.json()["detail"]) == (409, SUPERSEDED), refused.text
    assert await house.live(project) == newer


async def _late_run_leaves_a_plan_with_fewer_rooms(house, project_factory, test_session, monkeypatch):
    from app.services import brief_materialization, geometry_selection

    project, base, old = await _saved_plan(
        house, project_factory,
        program=_given(floor_count=1, bedroom_count=2, bathroom_count=1, occupant_count=2, car_parking=2))
    release, late, repaired = asyncio.Event(), [], []
    repair = brief_materialization.materialize_brief_to_rooms

    async def watched_repair(**kwargs):
        repaired.append(kwargs["project_spec"].id)
        return await repair(**kwargs)

    def codes(live):
        return {json.loads(row)["room_code"] for row, in live["rooms"]}

    first = await house.live(project)
    try:
        # The old run has read its rooms but not its walls yet.
        await _run_until(house, monkeypatch, release, late, geometry_selection, "load_atomic_room_geometry", base, old)
        revised = await house.call("POST", f"{base}/specs/{old}/revise", json={
            "edits": {"program.car_parking.value": 0}})
        assert revised.status_code == 200, revised.text
        newer = await house.live(project)
        assert codes(first) - codes(newer) == {"PARK-01"}
        monkeypatch.setattr(brief_materialization, "materialize_brief_to_rooms", watched_repair)
    finally:
        release.set()
        finished = await asyncio.gather(*late)
    refused, = finished
    assert (refused.status_code, refused.json()["detail"]) == (409, SUPERSEDED), refused.text
    assert repaired == []
    assert await house.live(project) == newer

    # This run has checked its revision and is about to repair the plan when a newer one replaces it.
    middle = revised.json()["id"]
    await _lose_the_openings(test_session, project)
    release, late = asyncio.Event(), []
    try:
        await _run_until(
            house, monkeypatch, release, late, brief_materialization, "materialize_brief_to_rooms", base, middle)
        revised = await house.call("POST", f"{base}/specs/{middle}/revise", json={
            "edits": {"program.car_parking.value": 1}})
        assert revised.status_code == 200, revised.text
        newest = await house.live(project)
        assert codes(newest) - codes(newer) == {"PARK-01"}
    finally:
        release.set()
        refused, = await asyncio.gather(*late)
    assert repaired == [UUID(middle)]
    assert (refused.status_code, refused.json()["detail"]) == (409, CHANGED), refused.text
    assert await house.live(project) == newest


async def _late_results_name_a_removed_room(house, project_factory, test_session, monkeypatch):
    """The calculation is finished and its rows are about to be saved when a room disappears."""
    from app.models.run_results import DesignRun
    from app.services import brief_materialization, mep_materializer

    project, base, old = await _saved_plan(
        house, project_factory,
        program=_given(floor_count=1, bedroom_count=2, bathroom_count=1, occupant_count=4, car_parking=1),
        site=_given(plot_width_m=16, plot_depth_m=25, front_orientation="north"), budget=_given(total_thb=2500000))
    seen = set()

    def codes(live):
        return {json.loads(row)["room_code"] for row, in live["rooms"]}

    async def revise(spec_id, edits):
        response = await house.call("POST", f"{base}/specs/{spec_id}/revise", json={"edits": edits})
        assert response.status_code == 200, response.text
        return response.json()["id"]

    async def late_run(spec_id, change, removed=None):
        """Change the plan after this run has calculated. Return (change result, answer, stored error)."""
        release, late = asyncio.Event(), []
        try:
            # A repair would take locks and exercise the separate PLAN_CHANGED_DURING_RUN path.
            async def unexpected_repair(**_kwargs):
                pytest.fail("The saved plan must reach persistence without a repair")

            with monkeypatch.context() as patch:
                patch.setattr(brief_materialization, "materialize_brief_to_rooms", unexpected_repair)
                paused = await _run_until(
                    house, monkeypatch, release, late, mep_materializer, "materialize_mep_results", base, spec_id)
            if removed:
                stale, = [str(room.id) for room in paused["rooms"] if room.room_code == removed]
                # Plain houses construct placements inside the materializer. Their circuit
                # inputs already identify the old room before the saving transaction resumes.
                circuits = paused["calc_results"]["electrical"]["circuits"]
                assert any(stale in circuit.get("room_ids", []) or stale == str(circuit.get("room_id"))
                           for circuit in circuits), removed
            changed = await change()
        finally:
            release.set()
            answers = await asyncio.gather(*late)
        answer, = answers
        listed = (await house.call("GET", base + "/design-runs")).json()["runs"]
        run, = [row for row in listed if row["id"] not in seen]
        seen.add(run["id"])
        assert run["status"] == "failed", run["status"]
        error = run["result_summary"]["error"]
        for shown in (error, answer.text):
            assert not any(part in shown for part in ("INSERT", "UPDATE", "[SQL", "[parameters")), shown
        # Nothing of the failed run is kept.
        for table in ("electrical_loads", "electrical_device_placements", "calc_results", "boq_items"):
            kept = await test_session.scalar(text(
                f"SELECT count(*) FROM bim.{table} WHERE project_id = CAST(:project AS uuid)"), {"project": project})
            assert kept == 0, table
        await test_session.rollback()
        return changed, answer, error

    # A newer revision without the car park owns the plan.
    first = await house.live(project)
    newer, refused, error = await late_run(old, lambda: revise(old, {"program.car_parking.value": 0}), "PARK-01")
    assert "PARK-01" in codes(first) - codes(await house.live(project))
    assert (refused.status_code, refused.json()["detail"]) == (409, SUPERSEDED), refused.text
    assert "23503" in error and "_room_id_fkey" in error, error

    # Another broken key is a real error, even when a newer revision owns the plan.
    async def unrelated(db, *, design_run, **_kwargs):
        await db.execute(update(DesignRun).where(DesignRun.id == design_run.id).values(
            spec_id=uuid4()).execution_options(synchronize_session=False))

    with monkeypatch.context() as patch:
        patch.setattr(mep_materializer, "materialize_mep_results", unrelated)
        newest, failed, error = await late_run(newer, lambda: revise(newer, {"program.occupant_count.value": 2}))
    assert failed.status_code == 500, failed.text
    assert "23503" in error and "design_runs_spec_id_fkey" in error, error

    # A room removed without a newer revision is a real error too.
    async def remove_a_bedroom():
        await test_session.execute(text(
            "DELETE FROM bim.rooms WHERE project_id = CAST(:project AS uuid) AND room_code = 'BED-02'"),
            {"project": project})
        await test_session.commit()
        return await house.live(project)

    assert "BED-02" in codes(await house.live(project))
    left, failed, error = await late_run(newest, remove_a_bedroom, "BED-02")
    assert "BED-02" not in codes(left)
    assert failed.status_code == 500, failed.text
    assert "23503" in error and "_room_id_fkey" in error, error
    assert await house.live(project) == left


@pytest.mark.asyncio
async def test_late_result_does_not_replace_newer_work(house, project_factory, test_session, monkeypatch):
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
    await _repair_is_kept_only_with_its_run(house, project_factory, test_session, monkeypatch)
    await _late_run_leaves_a_plan_with_fewer_rooms(house, project_factory, test_session, monkeypatch)
    await _late_results_name_a_removed_room(house, project_factory, test_session, monkeypatch)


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
    from app.services import architecture_snapshot, brief_materialization, geometry_selection
    from app.services.calculators import orchestrator
    from app.services.exports import ExportService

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
    generate, repair = ExportService.generate_all, brief_materialization.materialize_brief_to_rooms
    release, late, repaired = asyncio.Event(), [], []

    async def recalculations_still_running(self, db, run_id, **kwargs):
        batch = await generate(self, db, run_id, **kwargs)
        # The second run has read its rooms but not its walls yet, the third not its columns and roof.
        for module, step in (
                (orchestrator, "calculate_house"), (geometry_selection, "load_atomic_room_geometry"),
                (architecture_snapshot, "load_architecture_ancillary_geometry")):
            await _run_until(house, monkeypatch, release, late, module, step, house.base, house.spec_id)
        return batch

    async def watched_repair(**kwargs):
        repaired.append(kwargs["project_spec"].id)
        return await repair(**kwargs)

    monkeypatch.setattr(brief_materialization, "materialize_brief_to_rooms", watched_repair)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(ExportService, "generate_all", recalculations_still_running)
            saved = await house.commit(body)
        assert saved.status_code == 201, saved.text
        result = saved.json()
        revisions = {1: (house.spec_id, False), 2: (result["spec_id"], True)}
        # Only a finished run is current, so the unfinished ones do not stop the swap.
        assert await house.revisions() == revisions
        assert await _current_run(house) == result["design_run_id"]
        assert [task.done() for task in late] == [False] * 3
        promoted = await house.live()
    finally:
        release.set()
        finished = await asyncio.gather(*late)
    completed, *torn = finished
    # The first run read its whole plan before the promotion. It completes, but it is not the current design.
    assert completed.status_code == 201 and completed.json()["status"] == "completed", completed.text
    floors = completed.json()["input_snapshot"]["architecture_geometry"]["floors"]
    assert {row["source_spec_id"] for row in floors} == {house.spec_id}
    # The live plan belongs to the promoted revision now. The old one must neither use it nor repair it.
    stale = await house.call("POST", house.base + "/design-runs", json={"spec_id": house.spec_id})
    for refused in (*torn, stale):
        assert refused.status_code == 409, refused.text
        assert refused.json()["detail"] == SUPERSEDED
    assert repaired == []
    unknown = await house.call("POST", house.base + "/design-runs", json={"spec_id": str(uuid4())})
    assert unknown.status_code == 404, unknown.text
    assert await house.revisions() == revisions
    assert await house.live() == promoted
    assert await _current_run(house) == result["design_run_id"]
    canvas = await house.call("GET", house.base + "/canvas-data")
    assert (canvas.status_code, canvas.json()["run_id"]) == (200, result["design_run_id"]), canvas.text[:300]
    # A later run must not break a repeated request that already succeeded.
    latest = await _run_again(house, result["spec_id"])
    again = await house.commit(body)
    assert again.status_code == 201, again.text
    assert [again.json()[key] for key in ("spec_id", "design_run_id")] == [
        result[key] for key in ("spec_id", "design_run_id")]
    assert again.json()["promotion"]["status"] == "promoted"
    assert await house.revisions() == revisions
    assert await _current_run(house) == latest
    # An older revision can still be calculated while the live rooms are its own.
    bare = await house.call("POST", house.base + "/specs", json={"spec_json": {}})
    assert bare.status_code == 201, bare.text
    assert (await house.revisions())[2] == (result["spec_id"], False)
    await _run_again(house, result["spec_id"])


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


async def _lost_rows_stop_new_files_only(house, test_session):
    """Deleting a room really deletes rows of a finished run. Its issued file stays, a new one is refused."""
    run_id = house.run["id"]
    exports = f"/api/v1/design-runs/{run_id}/exports"
    summary = (await house.call("GET", f"/api/v1/design-runs/{run_id}")).json()["result_summary"]
    recorded = {
        "calculation results": ("calc_results", summary["calc_result_count"]),
        "priced BOQ rows": ("boq_items", summary["boq_priced_row_count"]),
        "electrical circuits": ("electrical_circuits", summary["mep_materialized"]["electrical_circuits"]),
        "electrical devices": ("electrical_device_placements", summary["mep_materialized"]["electrical_devices"]),
        "sanitary fixtures": ("plumbing_fixture_placements", summary["mep_materialized"]["sanitary_fixtures"]),
        "sanitary segments": ("plumbing_segments", summary["mep_materialized"]["sanitary_segments"]),
    }

    async def stored():
        counts = {label: await test_session.scalar(text(
            f"SELECT count(*) FROM bim.{table} WHERE design_run_id = CAST(:run AS uuid)"), {"run": run_id})
            for label, (table, _) in recorded.items()}
        await test_session.rollback()
        return counts

    # The saved counts describe a complete run, so it can issue a file.
    assert await stored() == {label: count for label, (_, count) in recorded.items()}
    issued = await house.call("POST", exports + "/BOQ-ARCH")
    assert issued.status_code == 200, issued.text
    download = f"/api/v1/exports/{issued.json()['id']}/download"
    original, listed = await house.call("GET", download), (await house.call("GET", exports)).json()
    assert original.status_code == 200 and [row["id"] for row in listed] == [issued.json()["id"]]

    # Every calculation result hangs on one room, so another room goes first.
    result_room, = (await test_session.execute(text(
        "SELECT DISTINCT room_id FROM bim.calc_results WHERE design_run_id = CAST(:run AS uuid)"),
        {"run": run_id})).scalars().all()
    device_room = (await test_session.execute(text(
        "SELECT room_id FROM bim.electrical_device_placements WHERE design_run_id = CAST(:run AS uuid) "
        "AND room_id <> :other ORDER BY room_id LIMIT 1"), {"run": run_id, "other": result_room})).scalar_one()
    for room, kind in ((device_room, "electrical devices"), (result_room, "calculation results")):
        removed = (await test_session.execute(text(
            "DELETE FROM bim.rooms WHERE id = :room RETURNING id"), {"room": room})).scalars().all()
        await test_session.commit()
        assert removed == [room]
        left = await stored()
        lost = [f"{label} {left[label]}/{count}" for label, (_, count) in recorded.items() if left[label] < count]
        assert any(row.startswith(kind) for row in lost), lost
        assert left["priced BOQ rows"] == recorded["priced BOQ rows"][1]
        assert (left["calculation results"] == 0) is (room == result_room)

        refused = await house.call("POST", exports + "/BOQ-ARCH")
        assert refused.status_code == 400, refused.text
        detail = refused.json()["detail"]["message"]
        assert detail.startswith("RUN_SOURCE_ROWS_LOST") and f"({', '.join(lost)})" in detail, detail
        assert "Use the files already issued" in detail
        batch = await house.call("POST", exports)
        assert batch.status_code == 202, batch.text
        state = (await house.call("GET", f"{exports}/batches/{batch.json()['batch_id']}")).json()
        assert (state["status"], state["failed_codes"]) == ("failed", []), state

        # No new record was written, and the issued file is still the same file.
        assert (await house.call("GET", exports)).json() == listed
        again = await house.call("GET", download)
        assert (again.status_code, again.content) == (200, original.content)
        run = (await house.call("GET", f"/api/v1/design-runs/{run_id}")).json()
        assert (run["status"], run["result_summary"]) == ("completed", summary)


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
    # Those edits were rolled back, so the house is complete again.
    await _lost_rows_stop_new_files_only(house, test_session)
