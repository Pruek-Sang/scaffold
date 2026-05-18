"""
Regenerate expected_cair.json with correct deterministic values v2.

This completely rewrites the expected_cair.json with deterministic UUID v5
values for all IDs, correct brief_hash, catalog_snapshot_hash, and
proper cross-references.

Usage: py -3 scratch/regenerate_cair_v2.py
"""
import json
import hashlib
import uuid

NAMESPACE_SCAFFOLD = uuid.UUID("12345678-1234-5678-1234-567812345678")

def du(name: str) -> str:
    return str(uuid.uuid5(NAMESPACE_SCAFFOLD, name))

def compute_brief_hash(brief_text: str) -> str:
    return hashlib.sha256(brief_text.strip().lower().encode("utf-8")).hexdigest()

def compute_ir_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

CAIR_PATH = r"D:\Linux_Work\SCAFFOLD\tests\golden\cases\thai_residential_small\expected_cair.json"
BRIEF_PATH = r"D:\Linux_Work\SCAFFOLD\tests\golden\cases\thai_residential_small\input_brief.th.txt"

with open(BRIEF_PATH, "r", encoding="utf-8") as f:
    brief_text = f.read()

real_brief_hash = compute_brief_hash(brief_text)
cat_snapshot_hash = compute_ir_hash("catalog_snapshot_v1_thai_residential")

with open(CAIR_PATH, "r", encoding="utf-8") as f:
    cair = json.load(f)

# --- Fix top-level hashes ---
cair["brief_hash"] = real_brief_hash
cair["catalog_snapshot_hash"] = cat_snapshot_hash

# --- Collect old IDs for mapping ---
old_floor_ids = {}
old_room_ids = {}
old_wall_ids = {}
old_opening_ids = {}
old_comp_ids = {}
old_load_ids = {}

for fi, floor in enumerate(cair["spatial_ir"]["floors"]):
    old_floor_ids[floor["floor_id"]] = fi
    for ri, room in enumerate(floor["rooms"]):
        old_room_ids[room["room_id"]] = (fi, ri)
        for wi, wall in enumerate(room["walls"]):
            old_wall_ids[wall["wall_id"]] = (fi, ri, wi)
            for oi, opening in enumerate(wall["openings"]):
                old_opening_ids[opening["opening_id"]] = (fi, ri, wi, oi)

for ci, comp in enumerate(cair["component_ir"]["components"]):
    old_comp_ids[comp["component_id"]] = ci
for li, load in enumerate(cair["load_ir"]["loads"]):
    old_load_ids[load["load_id"]] = li

# --- Generate new IDs ---
new_floor_ids = {}
new_room_ids = {}
new_wall_ids = {}
new_opening_ids = {}
new_comp_ids = {}
new_load_ids = {}

for fi, floor in enumerate(cair["spatial_ir"]["floors"]):
    fn = floor["floor_number"]
    nfid = du(f"floor-{fn}")
    new_floor_ids[floor["floor_id"]] = nfid
    floor["floor_id"] = nfid

    for ri, room in enumerate(floor["rooms"]):
        rc = room["room_code"]
        nrid = du(f"room-{rc}")
        new_room_ids[room["room_id"]] = nrid
        room["room_id"] = nrid

        for wi, wall in enumerate(room["walls"]):
            nwid = du(f"wall-{rc}-{wi}")
            new_wall_ids[wall["wall_id"]] = nwid
            wall["wall_id"] = nwid

            for oi, opening in enumerate(wall["openings"]):
                noid = du(f"opening-{rc}-{wi}-{oi}")
                new_opening_ids[opening["opening_id"]] = noid
                opening["opening_id"] = noid
                # wall_ref will be resolved below

for ci, comp in enumerate(cair["component_ir"]["components"]):
    ncid = du(f"comp-{comp['object_type']}-{ci}")
    new_comp_ids[comp["component_id"]] = ncid
    comp["component_id"] = ncid

for li, load in enumerate(cair["load_ir"]["loads"]):
    nlid = du(f"load-{load['load_type']}-{li}")
    new_load_ids[load["load_id"]] = nlid
    load["load_id"] = nlid

for ci, circ in enumerate(cair["load_ir"]["circuits"]):
    circ["circuit_id"] = du(f"circuit-L{ci+1}")

for bi, item in enumerate(cair["boq_ir"]["items"]):
    item["item_id"] = du(f"boq-{item['section']}-{bi}")

# --- Resolve cross-references ---
# Opening wall_ref -> point to new wall ID
for floor in cair["spatial_ir"]["floors"]:
    for room in floor["rooms"]:
        rc = room["room_code"]
        for wi, wall in enumerate(room["walls"]):
            nwid = du(f"wall-{rc}-{wi}")
            for opening in wall["openings"]:
                if opening["wall_ref"] in old_wall_ids:
                    fi2, ri2, wi2 = old_wall_ids[opening["wall_ref"]]
                    rc2 = cair["spatial_ir"]["floors"][fi2]["rooms"][ri2]["room_code"]
                    opening["wall_ref"] = du(f"wall-{rc2}-{wi2}")

# Component room_id
for comp in cair["component_ir"]["components"]:
    oid = comp["room_id"]
    if oid in new_room_ids:
        comp["room_id"] = new_room_ids[oid]
    # else keep as-is (empty string for building-level)

# Load room_id
for load in cair["load_ir"]["loads"]:
    oid = load["room_id"]
    if oid in new_room_ids:
        load["room_id"] = new_room_ids[oid]

# Load component_id
for load in cair["load_ir"]["loads"]:
    oid = load["component_id"]
    if oid in new_comp_ids:
        load["component_id"] = new_comp_ids[oid]

# Circuit connected_load_ids
for circ in cair["load_ir"]["circuits"]:
    new_ids = []
    for lid in circ["connected_load_ids"]:
        if lid in new_load_ids:
            new_ids.append(new_load_ids[lid])
        else:
            new_ids.append(lid)
    circ["connected_load_ids"] = new_ids

# --- Convert section_totals from dict to list of tuples ---
if isinstance(cair["boq_ir"]["section_totals"], dict):
    cair["boq_ir"]["section_totals"] = list(cair["boq_ir"]["section_totals"].items())

# --- Convert derivation_diff from dict to list of tuples ---
if isinstance(cair["revision_chain"]["derivation_diff"], dict):
    cair["revision_chain"]["derivation_diff"] = list(cair["revision_chain"]["derivation_diff"].items())

# --- Write back ---
with open(CAIR_PATH, "w", encoding="utf-8") as f:
    json.dump(cair, f, indent=2, ensure_ascii=False)

print("OK Regenerated successfully!")
print("  brief_hash =", real_brief_hash)
print("  catalog_snapshot_hash =", cat_snapshot_hash)

# --- Verification ---
def is_v5(uid_str):
    try:
        return uuid.UUID(uid_str).version == 5
    except ValueError:
        return False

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

non_v5 = [u for u in all_uuids if not is_v5(u)]
if non_v5:
    print("FAIL:", len(non_v5), "UUIDs are NOT version 5")
    for u in non_v5[:5]:
        print("  ", u)
else:
    print("OK All", len(all_uuids), "UUIDs are version 5")

# Verify brief_hash
if cair["brief_hash"] == compute_brief_hash(brief_text):
    print("OK brief_hash is correct")
else:
    print("FAIL brief_hash mismatch")

# Verify empty room_ids
empty = [c for c in cair["component_ir"]["components"] if c["room_id"] == ""]
print("INFO:", len(empty), "building-level components with empty room_id")

# Verify component-to-room refs
existing_rooms = set()
for floor in cair["spatial_ir"]["floors"]:
    for room in floor["rooms"]:
        existing_rooms.add(room["room_id"])
existing_rooms.add("")  # building-level is OK

bad_comps = [c for c in cair["component_ir"]["components"] if c["room_id"] not in existing_rooms]
if bad_comps:
    print("FAIL:", len(bad_comps), "components have bad room refs")
    for c in bad_comps[:3]:
        print("  ", c["component_id"][:20], "->", c["room_id"])
else:
    print("OK All component room refs are valid")

# Load room refs
bad_loads = [l for l in cair["load_ir"]["loads"] if l["room_id"] not in existing_rooms]
if bad_loads:
    print("FAIL:", len(bad_loads), "loads have bad room refs")
    for l in bad_loads[:3]:
        print("  ", l["load_id"][:20], "->", l["room_id"])
else:
    print("OK All load room refs are valid")

# Load component refs
existing_comps = {c["component_id"] for c in cair["component_ir"]["components"]}
bad_lcrefs = [l for l in cair["load_ir"]["loads"] if l["component_id"] and l["component_id"] not in existing_comps]
if bad_lcrefs:
    print("FAIL:", len(bad_lcrefs), "loads have bad component refs")
    for l in bad_lcrefs[:3]:
        print("  ", l["load_id"][:20], "->", l["component_id"][:20])
else:
    print("OK All load component refs are valid")

# Circuit load refs
existing_loads = {l["load_id"] for l in cair["load_ir"]["loads"]}
bad_clrefs = []
for circ in cair["load_ir"]["circuits"]:
    for lid in circ["connected_load_ids"]:
        if lid not in existing_loads:
            bad_clrefs.append((circ["circuit_id"], lid))
if bad_clrefs:
    print("FAIL:", len(bad_clrefs), "circuit load refs invalid")
    for cid, lid in bad_clrefs[:3]:
        print("  ", cid[:20], "->", lid[:20])
else:
    print("OK All circuit load refs are valid")

# Component counts
by_source = {}
for c in cair["component_ir"]["components"]:
    by_source[c["source"]] = by_source.get(c["source"], 0) + 1
print("Components:", len(cair["component_ir"]["components"]), "by source:", by_source)

by_disc = {}
for c in cair["component_ir"]["components"]:
    by_disc[c["discipline"]] = by_disc.get(c["discipline"], 0) + 1
print("Components by discipline:", by_disc)

total_rooms = sum(len(f["rooms"]) for f in cair["spatial_ir"]["floors"])
print("Total rooms:", total_rooms)
print("Floor count:", len(cair["spatial_ir"]["floors"]))
