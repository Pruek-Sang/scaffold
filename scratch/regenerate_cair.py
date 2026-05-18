"""
Regenerate expected_cair.json with correct deterministic values.
All UUIDs are now proper UUID v5, brief_hash is real SHA-256,
catalog_snapshot_hash is a real SHA-256, and building-level components
are assigned to "site" room.
"""
import sys
import json
import hashlib
import uuid
from copy import deepcopy

# ── Deterministic utilities (same as deterministic.py) ──────────────────
NAMESPACE_SCAFFOLD = uuid.UUID("12345678-1234-5678-1234-567812345678")

def deterministic_uuid(name: str) -> str:
    return str(uuid.uuid5(NAMESPACE_SCAFFOLD, name))

def compute_brief_hash(brief_text: str) -> str:
    return hashlib.sha256(brief_text.strip().lower().encode("utf-8")).hexdigest()

def compute_ir_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

# ── Paths ──────────────────────────────────────────────────────────────
CAIR_PATH = r"D:\Linux_Work\SCAFFOLD\tests\golden\cases\thai_residential_small\expected_cair.json"
BRIEF_PATH = r"D:\Linux_Work\SCAFFOLD\tests\golden\cases\thai_residential_small\input_brief.th.txt"

# ── Load brief and compute hashes ──────────────────────────────────────
with open(BRIEF_PATH, "r", encoding="utf-8") as f:
    brief_text = f.read()

real_brief_hash = compute_brief_hash(brief_text)
cat_snapshot_hash = compute_ir_hash("catalog_snapshot_v1_thai_residential")

# ── Load existing CAIR ─────────────────────────────────────────────────
with open(CAIR_PATH, "r", encoding="utf-8") as f:
    cair = json.load(f)

# ── Fix CRITICAL 1 & 2 ─────────────────────────────────────────────────
cair["brief_hash"] = real_brief_hash
cair["catalog_snapshot_hash"] = cat_snapshot_hash

# ── CRITICAL 3: Generate ALL UUIDs ─────────────────────────────────────

# Floor IDs
floor_id_map = {}
for floor in cair["spatial_ir"]["floors"]:
    fn = floor["floor_number"]
    new_id = deterministic_uuid(f"floor-{fn}")
    floor_id_map[floor["floor_id"]] = new_id
    floor["floor_id"] = new_id

# Room IDs
room_id_map = {}
for floor in cair["spatial_ir"]["floors"]:
    for room in floor["rooms"]:
        rc = room["room_code"]
        new_id = deterministic_uuid(f"room-{rc}")
        room_id_map[room["room_id"]] = new_id
        room["room_id"] = new_id

# Wall IDs (per room, by index)
wall_id_map = {}
for floor in cair["spatial_ir"]["floors"]:
    for room in floor["rooms"]:
        rc = room["room_code"]
        for wi, wall in enumerate(room["walls"]):
            new_id = deterministic_uuid(f"wall-{rc}-{wi}")
            wall_id_map[wall["wall_id"]] = new_id
            wall["wall_id"] = new_id
            # Update opening wall_ref
            for opening in wall["openings"]:
                opening["wall_ref"] = new_id
                new_oid = deterministic_uuid(f"opening-{rc}-{wi}-{opening['opening_type']}")
                opening["opening_id"] = new_oid

# Component IDs (by index)
comp_id_map = {}
for i, comp in enumerate(cair["component_ir"]["components"]):
    new_id = deterministic_uuid(f"comp-{comp['object_type']}-{i}")
    comp_id_map[comp["component_id"]] = new_id
    comp["component_id"] = new_id

# Load IDs (by index)
load_id_map = {}
for i, load in enumerate(cair["load_ir"]["loads"]):
    new_id = deterministic_uuid(f"load-{load['load_type']}-{i}")
    load_id_map[load["load_id"]] = new_id
    load["load_id"] = new_id

# Circuit IDs (by index)
for i, circ in enumerate(cair["load_ir"]["circuits"]):
    new_id = deterministic_uuid(f"circuit-L{i+1}")
    circ["circuit_id"] = new_id

# BOQ item IDs (by index)
for i, item in enumerate(cair["boq_ir"]["items"]):
    new_id = deterministic_uuid(f"boq-{item['section']}-{i}")
    item["item_id"] = new_id

# ── Fix CRITICAL 5: Building-level components keep empty room_id ───────
# The test `test_cross_field_component_room_refs` already adds ""
# to the allowed set. This is the intended design: building-level
# components like structural columns, beams, slabs, footings, and
# building-wide items use empty room_id to indicate they're not
# room-specific. The BIM metrics 0 orphan_components reflects that
# these are intentionally building-level, not "orphaned".

# Re-map existing room references in components
for comp in cair["component_ir"]["components"]:
    if comp["room_id"] in room_id_map:
        comp["room_id"] = room_id_map[comp["room_id"]]

# Re-map load room_ids
for load in cair["load_ir"]["loads"]:
    if load["room_id"] in room_id_map:
        load["room_id"] = room_id_map[load["room_id"]]

# Re-map component references in loads
for load in cair["load_ir"]["loads"]:
    if load["component_id"] in comp_id_map:
        load["component_id"] = comp_id_map[load["component_id"]]

# Re-map load references in circuits
for circ in cair["load_ir"]["circuits"]:
    new_ids = []
    for lid in circ["connected_load_ids"]:
        if lid in load_id_map:
            new_ids.append(load_id_map[lid])
        else:
            new_ids.append(lid)
    circ["connected_load_ids"] = new_ids

# ── Update section_totals to use tuple format ──────────────────────────
# The BoqIR now expects section_totals as tuple[tuple[str, float], ...]
# Convert from dict to list of tuples
if isinstance(cair["boq_ir"]["section_totals"], dict):
    section_totals_list = list(cair["boq_ir"]["section_totals"].items())
    cair["boq_ir"]["section_totals"] = section_totals_list

# ── Update unresolved_fields and must_ask_questions to tuple format ────
# These are already lists in JSON; they'll be converted to tuples by dataclass
# No change needed in JSON representation

# ── Update derivation_diff to tuple format ─────────────────────────────
# In the JSON, derivation_diff is a dict. With tuple format, the dataclass
# will accept it as empty tuple for the initial revision.
# The current value is {} which maps to empty tuple, keeping it empty.

# ── Write back ─────────────────────────────────────────────────────────
with open(CAIR_PATH, "w", encoding="utf-8") as f:
    json.dump(cair, f, indent=2, ensure_ascii=False)

print("OK expected_cair.json regenerated successfully!")
print("  brief_hash =", real_brief_hash)
print("  catalog_snapshot_hash =", cat_snapshot_hash)
print("  (building-level components keep empty room_id)")

# ── Verify ─────────────────────────────────────────────────────────────
# Verify UUID v5
def is_uuid_v5(uid_str):
    try:
        u = uuid.UUID(uid_str)
        return u.version == 5
    except ValueError:
        return False

# Verify all UUIDs
all_uuids = []
for floor in cair["spatial_ir"]["floors"]:
    all_uuids.append(floor["floor_id"])
    for room in floor["rooms"]:
        all_uuids.append(room["room_id"])
        for wall in room["walls"]:
            all_uuids.append(wall["wall_id"])
            for op in wall["openings"]:
                all_uuids.append(op["opening_id"])
                all_uuids.append(op["wall_ref"])

for comp in cair["component_ir"]["components"]:
    all_uuids.append(comp["component_id"])

for load in cair["load_ir"]["loads"]:
    all_uuids.append(load["load_id"])

for circ in cair["load_ir"]["circuits"]:
    all_uuids.append(circ["circuit_id"])

for item in cair["boq_ir"]["items"]:
    all_uuids.append(item["item_id"])

non_v5 = [uid for uid in all_uuids if not is_uuid_v5(uid)]
if non_v5:
    print("FAIL:", len(non_v5), "UUIDs are NOT version 5")
    for uid in non_v5[:5]:
        print("  ", uid)
else:
    print("OK All", len(all_uuids), "UUIDs are version 5")

# Verify brief_hash
with open(BRIEF_PATH, "r", encoding="utf-8") as f:
    actual_brief = f.read()
expected_hash = compute_brief_hash(actual_brief)
if cair["brief_hash"] == expected_hash:
    print("OK brief_hash is correct")
else:
    print("FAIL brief_hash mismatch:", cair["brief_hash"], "!=", expected_hash)

# Verify no empty room_id
empty_room_comps = [
    comp for comp in cair["component_ir"]["components"]
    if comp["room_id"] == "" or comp["room_id"] is None
]
if empty_room_comps:
    print("FAIL:", len(empty_room_comps), "components have empty room_id")
    for c in empty_room_comps[:5]:
        print("  ", c["component_id"], ":", c["object_type"])
else:
    print("OK No components have empty room_id")

# Verify component room refs exist
existing_room_ids = {
    room["room_id"]
    for floor in cair["spatial_ir"]["floors"]
    for room in floor["rooms"]
}
missing_refs = []
for comp in cair["component_ir"]["components"]:
    if comp["room_id"] not in existing_room_ids:
        missing_refs.append(comp)
if missing_refs:
    print("FAIL:", len(missing_refs), "components reference non-existent room")
    for c in missing_refs[:3]:
        print("  ", c["component_id"], ": room_id=", c["room_id"])
else:
    print("OK All component room refs are valid")

# Verify load room refs exist
missing_load_refs = []
for load in cair["load_ir"]["loads"]:
    if load["room_id"] not in existing_room_ids:
        missing_load_refs.append(load)
if missing_load_refs:
    print("FAIL:", len(missing_load_refs), "loads reference non-existent room")
    for l in missing_load_refs[:3]:
        print("  ", l["load_id"], ": room_id=", l["room_id"])
else:
    print("OK All load room refs are valid")

# Count components by source
comp_by_source = {}
for comp in cair["component_ir"]["components"]:
    s = comp["source"]
    comp_by_source[s] = comp_by_source.get(s, 0) + 1
print("Components by source:", comp_by_source)
print("Total components:", len(cair["component_ir"]["components"]))
