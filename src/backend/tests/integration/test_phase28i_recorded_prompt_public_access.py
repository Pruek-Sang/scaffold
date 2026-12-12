"""Exact historical prompt through current real Brief/Run/PG, not old geometry."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import uuid

import networkx as nx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.run_results import DesignRun
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _run_design, _revise_spec,
    canonical_standard_profile as canonical_standard_profile,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures(
    "auto_apply_migrations", "canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")]


async def test_exact_recorded_prompt_creates_public_paths_on_both_current_floors(request, tmp_path):
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json").read_bytes()
    assert sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    recorded = json.loads(raw)
    client, headers = request.getfixturevalue("async_client"), request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I exact recorded prompt public access")
    brief = await _create_brief_spec(client, headers, project["id"], content=recorded["prompt"])
    electrical = recorded["runtime_snapshot"]["electrical"]
    edits = {f"electrical.{key}": electrical[key] for key in ("phases", "voltage", "voltage_ll")}
    revised = await _revise_spec(client, headers, project["id"], brief["spec_id"], edits)
    spec_id = revised["id"]
    run, calculations, _boq = await _run_design(client, headers, project["id"], spec_id)
    async with async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)() as session:
        saved = await session.get(DesignRun, uuid.UUID(run["id"]))
        assert saved is not None
        snapshot = deepcopy(saved.input_snapshot)
    architecture = snapshot["architecture_geometry"]
    assert architecture["project_id"] == project["id"]
    assert architecture["design_run_id"] == run["id"]
    assert architecture["spec_id"] == spec_id
    assert len(architecture["floors"]) == 2
    assert sum(row["room_type"] == "bedroom" for row in architecture["rooms"]) == 3
    assert sum(row["room_type"] == "bathroom" for row in architecture["rooms"]) == 2
    assert calculations["electrical"]["circuits"]
    assert calculations["electrical"]["phase_count"] == snapshot["electrical"]["phases"] == electrical["phases"] == 3
    private = {"bedroom", "master_bedroom", "bathroom", "toilet", "wc", "restroom"}
    evidence = []
    for floor in architecture["floors"]:
        rooms = {row["id"]: row for row in architecture["rooms"] if row["floor_id"] == floor["id"]}
        graph = nx.Graph()
        graph.add_nodes_from(rooms)
        roots = set()
        for opening in architecture["openings"]:
            if opening["floor_id"] != floor["id"]:
                continue
            host, destination = opening["room_id"], opening.get("connects_to_room_id")
            if (opening.get("properties") or {}).get("stair_access"):
                assert rooms[host]["room_type"] not in private
                roots.add(host)
            elif (opening["opening_type"], opening.get("opening_subtype")) == ("opening", "cased_opening"):
                # Only the documented, floor-level passage between two public rooms is an edge.
                assert destination in rooms and host != destination
                assert rooms[host]["room_type"] not in private and rooms[destination]["room_type"] not in private
                assert opening["properties"]["source_rule"] == "brief_room_cased_opening_v1"
                assert opening["sill_height_m"] == 0 and opening["height_m"] >= 2.0
                assert opening["width_m"] > 0 and not opening.get("swing_direction")
                assert any(w["id"] == opening["wall_segment_id"] and w["floor_id"] == floor["id"]
                           and w["room_id"] == host for w in architecture["walls"])
                graph.add_edge(host, destination)
            elif opening["opening_type"] == "door":
                if destination is None:
                    if floor["floor_number"] == 1:
                        graph.add_edge("exterior", host)
                        roots.add("exterior")
                else:
                    assert destination in rooms
                    graph.add_edge(host, destination)
        assert roots, f"CURRENT_PUBLIC_ROOT_MISSING:F{floor['floor_number']}"
        paths = {}
        for identity, room in rooms.items():
            allowed = {key for key, row in rooms.items() if row["room_type"] not in private or key == identity} | roots
            public_graph = graph.subgraph(allowed)
            available = [nx.shortest_path(public_graph, root, identity) for root in roots
                         if nx.has_path(public_graph, root, identity)]
            assert available, f"CURRENT_PRIVATE_TRANSIT:F{floor['floor_number']}:{room['name']}:{identity}"
            paths[identity] = min(available, key=lambda row: (len(row), row))
        evidence.append({"floor_number": floor["floor_number"], "paths": paths, "roots": sorted(roots)})
    (tmp_path / "actual-current-public-access.json").write_text(json.dumps({
        "scope": "LOCAL_REAL_BRIEF_API_PG_NOT_CLOUD_OR_PHYSICAL_CLEARANCE", "project_id": project["id"],
        "spec_id": spec_id, "design_run_id": run["id"], "prompt_sha256": sha256(recorded["prompt"].encode()).hexdigest(),
        "floors": evidence}, indent=2), encoding="utf-8")
    floor_numbers = {row["id"]: row["floor_number"] for row in architecture["floors"]}
    payload = []
    for room in architecture["rooms"]:
        vertices = [row for row in architecture["boundaries"] if row["room_id"] == room["id"]]
        assert len(vertices) == 4
        payload.append({**room, "type": room["room_type"], "area_m2": room["area_sqm"],
                        "floor_number": floor_numbers[room["floor_id"]],
                        "x": min(row["x_m"] for row in vertices), "y": min(row["y_m"] for row in vertices)})
    (tmp_path / "current-replay-input.json").write_text(json.dumps({
        "schema": "scaffold.recorded_engineering_test_input/1", "prompt": recorded["prompt"],
        "provenance": {"scope": "REAL_LOCAL_API_INPUT_NOT_CLOUD_OR_EXPECTED_OUTPUT", "project_id": project["id"],
                       "spec_id": spec_id, "design_run_id": run["id"], "replay_edits": edits,
                       "historical_input_sha256": sha256(raw).hexdigest()},
        "runtime_snapshot": snapshot, "room_payload": payload,
        "geometry_input": {"room_boundary_vertices": architecture["boundaries"]}},
        indent=2, ensure_ascii=True), encoding="utf-8")
