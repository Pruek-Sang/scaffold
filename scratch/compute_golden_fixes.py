"""
Compute deterministic values for golden test CAIR JSON.
Run: py -3 scratch/compute_golden_fixes.py
"""
import sys
import json
import hashlib
import uuid

# Add src to path
sys.path.insert(0, r"D:\Linux_Work\SCAFFOLD\src")

# Replicate the deterministic functions here for independence
NAMESPACE_SCAFFOLD = uuid.UUID("12345678-1234-5678-1234-567812345678")

def deterministic_uuid(name: str) -> str:
    return str(uuid.uuid5(NAMESPACE_SCAFFOLD, name))

def compute_brief_hash(brief_text: str) -> str:
    normalized = brief_text.strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

def compute_ir_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

# Load the brief text
with open(r"D:\Linux_Work\SCAFFOLD\tests\golden\cases\thai_residential_small\input_brief.th.txt", "r", encoding="utf-8") as f:
    brief_text = f.read()

# CRITICAL 1: Real brief_hash
real_brief_hash = compute_brief_hash(brief_text)
print(f"brief_hash = {real_brief_hash}")

# CRITICAL 2: catalog_snapshot_hash  
cat_hash = compute_ir_hash("catalog_snapshot_v1_thai_residential")
print(f"catalog_snapshot_hash = {cat_hash}")

# CRITICAL 3: All UUIDs
print("\n--- FLOOR IDs ---")
for fn in [1, 2]:
    uid = deterministic_uuid(f"floor-{fn}")
    print(f"floor-{fn}: {uid} (version nibble: {uid[14]})")

print("\n--- ROOM IDs ---")
room_codes = ["R-001", "R-002", "R-003", "R-004", "R-005", "R-006", "R-007", "R-008", "R-009"]
for rc in room_codes:
    uid = deterministic_uuid(f"room-{rc}")
    print(f"room-{rc}: {uid} (version: {uid[14]})")

print("\n--- WALL IDs per room ---")
wall_map = {}
for rc in room_codes:
    for wi in range(4):
        name = f"wall-{rc}-{wi}"
        uid = deterministic_uuid(name)
        wall_map[name] = uid
        print(f"{name}: {uid} (version: {uid[14]})")

print("\n--- COMPONENT IDs ---")
comp_types = {}
# We need a unique name per component. Let's use the index in the components array.
# Actually, let me generate based on the actual component list.

# Let's also generate for all components the correct names
comp_names = [
    ("comp-living_room-light_fixture-0", "living_room light fixture 0"),
    ("comp-living_room-outlet-0", "living_room outlet 0"),
    ("comp-living_room-switch-0", "living_room switch 0"),
    ("comp-kitchen-light_fixture-0", "kitchen light fixture 0"),
    ("comp-kitchen-outlet-0", "kitchen outlet 0"),
    ("comp-kitchen-switch-0", "kitchen switch 0"),
    ("comp-bathroom1-light_fixture-0", "bathroom1 light fixture 0"),
    ("comp-bathroom1-exhaust_fan-0", "bathroom1 exhaust fan 0"),
    ("comp-bathroom1-water_heater-0", "bathroom1 water heater 0"),
    ("comp-bathroom1-sink-0", "bathroom1 sink 0"),
    ("comp-bathroom1-toilet-0", "bathroom1 toilet 0"),
    ("comp-bathroom1-shower-0", "bathroom1 shower 0"),
    ("comp-bedroom1-light_fixture-0", "bedroom1 light fixture 0"),
    ("comp-bedroom1-outlet-0", "bedroom1 outlet 0"),
    ("comp-bedroom1-ac_unit-0", "bedroom1 ac_unit 0"),
    ("comp-bedroom1-switch-0", "bedroom1 switch 0"),
    ("comp-bedroom2-light_fixture-0", "bedroom2 light fixture 0"),
    ("comp-bedroom2-outlet-0", "bedroom2 outlet 0"),
    ("comp-bedroom2-ac_unit-0", "bedroom2 ac_unit 0"),
    ("comp-bedroom2-switch-0", "bedroom2 switch 0"),
    ("comp-bedroom3-light_fixture-0", "bedroom3 light fixture 0"),
    ("comp-bedroom3-outlet-0", "bedroom3 outlet 0"),
    ("comp-bedroom3-ac_unit-0", "bedroom3 ac_unit 0"),
    ("comp-bedroom3-switch-0", "bedroom3 switch 0"),
    ("comp-bathroom2-light_fixture-0", "bathroom2 light fixture 0"),
    ("comp-bathroom2-exhaust_fan-0", "bathroom2 exhaust fan 0"),
    ("comp-bathroom2-water_heater-0", "bathroom2 water heater 0"),
    ("comp-bathroom2-sink-0", "bathroom2 sink 0"),
    ("comp-bathroom2-toilet-0", "bathroom2 toilet 0"),
    ("comp-bathroom2-shower-0", "bathroom2 shower 0"),
    ("comp-hallway1-light_fixture-0", "hallway1 light fixture 0"),
    ("comp-hallway1-switch-0", "hallway1 switch 0"),
    ("comp-hallway2-light_fixture-0", "hallway2 light fixture 0"),
    ("comp-hallway2-switch-0", "hallway2 switch 0"),
    ("comp-building-structural_column-0", "building structural_column 0"),
    ("comp-building-structural_beam-0", "building structural_beam 0"),
    ("comp-building-structural_slab-0", "building structural_slab 0"),
    ("comp-building-structural_footing-0", "building structural_footing 0"),
    ("comp-hallway1-staircase-0", "hallway1 staircase 0"),
    ("comp-kitchen-kitchen_sink-0", "kitchen kitchen_sink 0"),
    ("comp-hallway1-water_pump-0", "hallway1 water pump 0"),
    ("comp-building-water_tank-0", "building water_tank 0"),
    ("comp-living_room-floor_tile-0", "living_room floor_tile 0"),
    ("comp-kitchen-floor_tile-0", "kitchen floor_tile 0"),
    ("comp-bathroom1-floor_tile-0", "bathroom1 floor_tile 0"),
    ("comp-bathroom1-wall_tile-0", "bathroom1 wall_tile 0"),
    ("comp-bathroom2-floor_tile-0", "bathroom2 floor_tile 0"),
    ("comp-bathroom2-wall_tile-0", "bathroom2 wall_tile 0"),
    ("comp-bedroom1-floor_tile-0", "bedroom1 floor_tile 0"),
    ("comp-bedroom2-floor_tile-0", "bedroom2 floor_tile 0"),
    ("comp-bedroom3-floor_tile-0", "bedroom3 floor_tile 0"),
    ("comp-living_room-door-0", "living_room door 0"),
    ("comp-living_room-door-1", "living_room door 1"),
    ("comp-kitchen-door-0", "kitchen door 0"),
    ("comp-bathroom1-door-0", "bathroom1 door 0"),
    ("comp-bedroom1-door-0", "bedroom1 door 0"),
    ("comp-bedroom2-door-0", "bedroom2 door 0"),
    ("comp-bedroom3-door-0", "bedroom3 door 0"),
    ("comp-bathroom2-door-0", "bathroom2 door 0"),
    ("comp-hallway1-door-0", "hallway1 door 0"),
    ("comp-living_room-window-0", "living_room window 0"),
    ("comp-living_room-window-1", "living_room window 1"),
    ("comp-kitchen-window-0", "kitchen window 0"),
    ("comp-building-window-0", "building window 0"),
    ("comp-bathroom1-window-0", "bathroom1 window 0"),
    ("comp-bathroom2-window-0", "bathroom2 window 0"),
    ("comp-building-paint-0", "building paint 0"),
    ("comp-building-paint-1", "building paint 1"),
]
# Wait, there are 66+ components, but BIM says 80. Let me count the actual JSON components...
# The issue says to use: deterministic_uuid(f"comp-{room_code}-{object_type}-{index}")
# Let me use a different approach - just iterate through the actual JSON

# Load the cair JSON  
with open(r"D:\Linux_Work\SCAFFOLD\tests\golden\cases\thai_residential_small\expected_cair.json", "r", encoding="utf-8") as f:
    cair = json.load(f)

print("\n--- COMPONENT IDs ---")
components = cair["component_ir"]["components"]
for i, comp in enumerate(components):
    room_code = "building" if comp["room_id"] == "" else f"room-{comp.get('room_id', 'unknown')[:8]}"
    name = f"comp-{comp['object_type']}-{i}"
    uid = deterministic_uuid(name)
    print(f"  [{i}] {name}: {uid} (v5={uid[14]=='5'})")

print("\n--- LOAD IDs ---")
loads = cair["load_ir"]["loads"]
for i, load in enumerate(loads):
    name = f"load-{load['load_type']}-{i}"
    uid = deterministic_uuid(name)
    print(f"  [{i}] {name}: {uid} (v5={uid[14]=='5'})")

print("\n--- CIRCUIT IDs ---")
circuits = cair["load_ir"]["circuits"]
for i, circ in enumerate(circuits):
    name = f"circuit-L{i+1}"
    uid = deterministic_uuid(name)
    print(f"  [{i}] {name}: {uid} (v5={uid[14]=='5'})")

print("\n--- BOQ IDs ---")
items = cair["boq_ir"]["items"]
for i, item in enumerate(items):
    name = f"boq-{item['section']}-{i}"
    uid = deterministic_uuid(name)
    print(f"  [{i}] {name}: {uid} (v5={uid[14]=='5'})")
