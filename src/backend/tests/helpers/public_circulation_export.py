"""Independent graph readback of real downloaded CAD circulation metadata."""
from io import BytesIO
import json
from zipfile import ZipFile

from app.services.calculators.opening_layout import is_room_passage

import networkx as nx


def verify_public_circulation_export(content: bytes, source: dict) -> list[dict]:
    with ZipFile(BytesIO(content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    source_floors = source["dxf_composition"]["floors"]
    assert len(manifest["floors"]) == len(source_floors)
    results = []
    for floor in source_floors:
        number = floor["floor_number"]
        rooms = {row["id"]: row["room_type"] for row in floor["rooms"]}
        internal = nx.Graph()
        internal.add_nodes_from(rooms)
        graph = internal.copy()
        graph.add_node("exterior")
        for opening in floor["openings"]:
            if not is_room_passage(str(opening.get("opening_type", "")), opening.get("opening_subtype")):
                continue
            first, second = opening["room_id"], opening["connects_to_room_id"]
            assert first in rooms and (second is None or second in rooms)
            graph.add_edge(first, second or "exterior")
            if second is not None:
                internal.add_edge(first, second)
        components = list(nx.connected_components(internal))
        roots = ({"exterior"} if graph.degree("exterior") else set()) if number == 1 else {
            key for key, kind in rooms.items()
            if kind in {"hallway", "hall", "corridor", "landing", "lobby", "foyer", "entry"}}
        private = {key for key, kind in rooms.items()
                   if kind in {"bedroom", "master_bedroom", "bathroom", "toilet", "wc", "restroom"}}
        blocked = []
        if roots:
            for target in sorted(rooms):
                allowed = (set(rooms) - private) | {target} | roots
                view = graph.subgraph(allowed)
                if not any(nx.has_path(view, root, target) for root in roots):
                    blocked.append(target)
        public_status = ("empty" if not rooms else "needs_data" if not roots else
                         "incomplete" if blocked else "complete")
        structural_status = "empty" if not rooms else "complete" if len(components) == 1 else "incomplete"
        expected = {
            "status": public_status if structural_status == "complete" else structural_status,
            "public_access_status": public_status,
            "blocked_room_ids": blocked,
            "scope": "door_graph_not_physical_clearance",
            "room_count": len(rooms),
            "connected_room_count": max(map(len, components), default=0),
            "component_count": len(components),
        }
        actual = next(row["circulation"] for row in manifest["floors"] if row["floor_number"] == number)
        assert actual == expected, f"CAD_PUBLIC_CIRCULATION_METADATA_MISMATCH floor={number}: {actual} != {expected}"
        results.append({"floor_number": number, **expected})
    return results
