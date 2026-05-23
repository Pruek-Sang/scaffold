import json
import os
import sys

REQUIRED_TOP_KEYS = ["_metadata", "project", "floors", "rooms", "room_boundary_vertices", "wall_segments", "openings", "roof_planes", "site_boundary_vertices", "footings", "section_lines"]

def validate_case_file(filepath):
    print(f"Validating {os.path.basename(filepath)}...")
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    errors = []
    
    # 1. Top-level keys validation
    for key in REQUIRED_TOP_KEYS:
        if key not in data:
            errors.append(f"Missing top-level key: {key}")
            
    if errors:
        return False, errors

    # 2. Metadata & Lineage
    meta = data["_metadata"]
    if meta.get("valid_for_construction") is not False:
        errors.append("Metadata must contain 'valid_for_construction': false")
    if "units" not in meta:
        errors.append("Metadata must contain 'units'")
    else:
        units = meta["units"]
        for u in ["length", "angle", "coordinate_system"]:
            if u not in units:
                errors.append(f"Missing unit definition: {u}")
                
    # 3. Project Identity
    proj = data["project"]
    for pk in ["id", "code", "name", "status"]:
        if pk not in proj:
            errors.append(f"Project missing key: {pk}")

    # 4. Standard Lineage Check (source, status, confidence) for collections
    for collection_name in ["room_boundary_vertices", "roof_planes", "site_boundary_vertices", "footings"]:
        items = data.get(collection_name, [])
        for i, item in enumerate(items):
            for lk in ["status", "source"]:
                if lk not in item:
                    errors.append(f"Collection {collection_name}[{i}] missing lineage column: {lk}")
            if "confidence" not in item:
                errors.append(f"Collection {collection_name}[{i}] missing lineage column: confidence")

    # Core tables lineage check (floors, rooms have limited lineage in the core schema)
    for f in data.get("floors", []):
        if "status" not in f:
            errors.append("Floor missing status column")
    for r in data.get("rooms", []):
        for lk in ["status", "source"]:
            if lk not in r:
                errors.append(f"Room missing lineage column: {lk}")

    # 5. Document Specific Source Groups validation
    # Site
    if not data.get("site_boundary_vertices"):
        errors.append("Site Plan (X3) requires site_boundary_vertices")
    # Roof
    # A7 requires roof_planes
    if "roof_planes" not in data:
        errors.append("Roof Plan (A7) requires roof_planes")
    # Foundation
    # C4 requires footings
    if "footings" not in data:
        errors.append("Foundation Plan (C4) requires footings")
    # Section
    # A6 requires section_lines & floors
    if not data.get("section_lines"):
        errors.append("Building Sections (A6) requires section_lines")
    if not data.get("floors"):
        errors.append("Building Sections (A6) requires floors")

    if errors:
        return False, errors
    return True, []

def main():
    cases_dir = "src/backend/tests/fixtures/geometry_cases"
    case_files = [
        "geometry_case_a_canonical.json",
        "geometry_case_b_narrow_lot.json",
        "geometry_case_c_corner_lot.json",
        "geometry_case_d_soft_soil.json"
    ]
    
    all_ok = True
    for filename in case_files:
        path = os.path.join(cases_dir, filename)
        if not os.path.exists(path):
            print(f"Error: {path} does not exist!")
            all_ok = False
            continue
        ok, errs = validate_case_file(path)
        if ok:
            print("  -> PASS")
        else:
            print("  -> FAIL:")
            for e in errs:
                print(f"     - {e}")
            all_ok = False
            
    if not all_ok:
        sys.exit(1)
    print("All geometry case files are structurally VALID.")

if __name__ == "__main__":
    main()
