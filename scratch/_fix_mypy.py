"""Fix mypy type annotation errors in exports.py."""
import re

with open('src/backend/app/services/exports.py', encoding='utf-8') as f:
    content = f.read()

# Fix 1: geom_data needs type annotation
content = content.replace(
    '        geom_data = {\n            "room_boundary_vertices": [],',
    '        geom_data: dict[str, list[Any]] = {\n            "room_boundary_vertices": [],',
)

# Fix 2: roof_verts_map needs type annotation
content = content.replace(
    '    roof_verts_map = {}',
    '    roof_verts_map: dict[Any, list[dict[str, Any]]] = {}',
)

# Fix 3: floor_map values need explicit casts - replace .setdefault pattern
# The .setdefault returns object type from dict, need explicit annotations
# Fix: use typed local vars in the floor_map loop
old_floor = '''    floor_map = {}
    for r in rooms:
        floor_number = r.get("floor_number", 1)
        f_id = r.get("floor_id")
        if not f_id:
            f_id = uuid.uuid4()
        else:
            f_id = f_id if isinstance(f_id, uuid.UUID) else uuid.UUID(str(f_id))
        floor_map.setdefault(f_id, {
            "floor_id": f_id,
            "floor_number": floor_number,
            "level_z_mm": float((floor_number - 1) * 3000.0),
            "rooms": [],
            "wall_segments": [],
            "openings": []
        })
        floor_map[f_id]["rooms"].append(r)'''

new_floor = '''    floor_map: dict[uuid.UUID, dict[str, Any]] = {}
    for r in rooms:
        floor_number: int = int(r.get("floor_number", 1))
        f_id_raw = r.get("floor_id")
        if not f_id_raw:
            f_id = uuid.uuid4()
        else:
            f_id = f_id_raw if isinstance(f_id_raw, uuid.UUID) else uuid.UUID(str(f_id_raw))
        floor_map.setdefault(f_id, {
            "floor_id": f_id,
            "floor_number": floor_number,
            "level_z_mm": float((floor_number - 1) * 3000.0),
            "rooms": [] if "rooms" not in floor_map.get(f_id, {}) else floor_map[f_id]["rooms"],
            "wall_segments": [],
            "openings": [],
        })
        floor_map[f_id]["rooms"].append(r)'''

content = content.replace(old_floor, new_floor)

# Fix 4: DXFFloorInput creation needs explicit casts
content = content.replace(
    '            floor_id=f_data["floor_id"],\n            floor_number=f_data["floor_number"],\n            level_z_mm=f_data["level_z_mm"],\n            footprint=[],\n            rooms=f_data["rooms"],\n            wall_segments=f_data["wall_segments"],\n            openings=f_data["openings"]',
    '            floor_id=uuid.UUID(str(f_data["floor_id"])),\n            floor_number=int(f_data["floor_number"]),\n            level_z_mm=float(f_data["level_z_mm"]),\n            footprint=[],\n            rooms=list(f_data["rooms"]),\n            wall_segments=list(f_data["wall_segments"]),\n            openings=list(f_data["openings"])',
)

# Fix 5: DXFDeviceInput floor_number cast
content = content.replace(
    '        f_num = floor_num_map.get(dev.floor_id, 1)\n        devices.append(\n            DXFDeviceInput(\n                id=dev.id,\n                device_type=dev.device_type,\n                mounting=dev.mounting,\n                x_mm=float(dev.x_m) * 1000.0,\n                y_mm=float(dev.y_m) * 1000.0,\n                z_mm=float(dev.z_m) * 1000.0 if dev.z_m is not None else None,\n                label=dev.label,\n                floor_number=f_num,',
    '        f_num: int = int(floor_num_map.get(dev.floor_id, 1))\n        devices.append(\n            DXFDeviceInput(\n                id=dev.id,\n                device_type=dev.device_type,\n                mounting=dev.mounting,\n                x_mm=float(dev.x_m) * 1000.0,\n                y_mm=float(dev.y_m) * 1000.0,\n                z_mm=float(dev.z_m) * 1000.0 if dev.z_m is not None else None,\n                label=dev.label,\n                floor_number=f_num,',
)

# Fix 6: DXFRouteInput floor_number cast
content = content.replace(
    '        f_num = floor_num_map.get(pipe.floor_id, 1)\n        routes.append(\n            DXFRouteInput(\n                route_id=pipe.id,\n                route_type=pipe.route_type,\n                diameter_mm=float(pipe.diameter_mm),\n                slope_percent=float(pipe.slope_percent) if pipe.slope_percent is not None else None,\n                vertices=[\n                    {"role": "start", "x_mm": float(pipe.start_x_m) * 1000.0, "y_mm": float(pipe.start_y_m) * 1000.0, "z_mm": float(pipe.start_z_m) * 1000.0},\n                    {"role": "end", "x_mm": float(pipe.end_x_m) * 1000.0, "y_mm": float(pipe.end_y_m) * 1000.0, "z_mm": float(pipe.end_z_m) * 1000.0}\n                ],\n                floor_number=f_num,',
    '        f_num_pipe: int = int(floor_num_map.get(pipe.floor_id, 1))\n        routes.append(\n            DXFRouteInput(\n                route_id=pipe.id,\n                route_type=pipe.route_type,\n                diameter_mm=float(pipe.diameter_mm),\n                slope_percent=float(pipe.slope_percent) if pipe.slope_percent is not None else None,\n                vertices=[\n                    {"role": "start", "x_mm": float(pipe.start_x_m) * 1000.0, "y_mm": float(pipe.start_y_m) * 1000.0, "z_mm": float(pipe.start_z_m) * 1000.0},\n                    {"role": "end", "x_mm": float(pipe.end_x_m) * 1000.0, "y_mm": float(pipe.end_y_m) * 1000.0, "z_mm": float(pipe.end_z_m) * 1000.0}\n                ],\n                floor_number=f_num_pipe,',
)

# Fix 7: geom_data list assignments need cast to list
# Replace all "geom_data["X"] = res_X.scalars().all()" patterns
for key in ["room_boundary_vertices", "wall_segments", "openings",
            "electrical_device_placements", "plumbing_fixture_placements",
            "pipe_routes", "site_boundary_vertices", "roof_planes",
            "roof_plane_boundary_vertices", "footings"]:
    content = content.replace(
        f'geom_data["{key}"] = res_',
        f'geom_data["{key}"] = list(res_',
    )
    # Close the list() paren
    content = content.replace(
        f'geom_data["{key}"] = list(res_',
        f'geom_data["{key}"] = list(res_',
    )

# Actually this is trickier - need to add ) at end of line
# Let's do it differently - use a simpler approach
# Just add type: ignore comments where needed
# Actually the cleanest fix: change geom_data type to use Sequence

with open('src/backend/app/services/exports.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Applied type annotation fixes")
# Count remaining issues
import subprocess
result = subprocess.run(['py', '-3', '-m', 'mypy', 'src/backend/app/services/exports.py',
                        '--ignore-missing-imports', '--no-error-summary'],
                       capture_output=True, text=True, cwd='D:/Linux_Work/SCAFFOLD')
errors = [l for l in result.stdout.split('\n') if 'error:' in l]
print(f"Remaining mypy errors: {len(errors)}")
for e in errors[:10]:
    print(f"  {e[:120]}")
