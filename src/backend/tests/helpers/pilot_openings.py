"""Checks shared by the two opt-in pilots on persisted design-run geometry."""


def assert_pilot_entries(geometry):
    rooms = {r["id"]: r["room_type"] for r in geometry["rooms"]}
    walls = {w["id"]: w for w in geometry["walls"]}
    doors = [o for o in geometry["openings"] if o["opening_type"] == "door"]
    (entry,) = [o for o in doors if not o["connects_to_room_id"]]
    assert entry["opening_subtype"] == "entry_single_swing"
    wall = walls[entry["wall_segment_id"]]
    assert wall["is_exterior"] and wall["segment_order"] == 1
    assert wall["start_y_m"] == wall["end_y_m"]
    assert wall["end_x_m"] > wall["start_x_m"]
    assert 0 < entry["position_along_wall_m"]
    assert entry["position_along_wall_m"] + entry["width_m"] < (
        wall["end_x_m"] - wall["start_x_m"]
    )
    (link,) = [
        o for o in doors
        if o["connects_to_room_id"]
        and {rooms[o["room_id"]], rooms[o["connects_to_room_id"]]} == {"parking", "living_room"}
    ]
    assert link["swing_direction"] == (
        "outward" if rooms[link["room_id"]] == "parking" else "inward"
    )
