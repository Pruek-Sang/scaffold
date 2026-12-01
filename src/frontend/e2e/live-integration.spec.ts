import {
  expect,
  request as playwrightRequest,
  test,
  type APIRequestContext,
  type Page,
  type TestInfo,
} from "@playwright/test";
import { createHash } from "node:crypto";
import { promises as fs } from "node:fs";
import { writeFileSync, unlinkSync, existsSync } from "node:fs";
import readXlsxFile from "read-excel-file/node";
import { execFileSync } from "node:child_process";
import * as path from "node:path";

import {
  extractExcelFormulaTexts,
  isSupportedExcelFormula,
} from "./support/excelFormula";

/**
 * If bytes start with ZIP magic (PK\x03\x04), validate ALL DXFs inside the ZIP.
 * Otherwise validate as raw DXF via expectDxfStructureParses.
 * Returns the first (or only) DXF bytes for attachment evidence.
 *
 * Uses writeFileSync + execFileSync to avoid ALL shell escaping issues.
 * No python3 -c, no cat heredoc, no rm -f, no shell intermediaries.
 */
function validateDxfOrZip(
  bytes: Buffer,
  label: string,
  expectedLineage?: ExpectedArtifactLineage,
): Buffer {
  if (
    bytes[0] === 0x50 &&
    bytes[1] === 0x4b &&
    bytes[2] === 0x03 &&
    bytes[3] === 0x04
  ) {
    // ZIP-wrapped multi-floor DXF (Mode 1) — validate ALL DXFs + manifest
    const b64 = bytes.toString("base64");
    const tmpDir = process.env.RUNNER_TEMP ?? "/tmp";
    const scriptPath = path.join(tmpDir, "scaffold_dxf_zip_validate.py");
    const script = `\
import base64, zipfile, io, json, sys, os, tempfile, hashlib
import ezdxf

data = base64.b64decode(sys.stdin.read().strip())
with zipfile.ZipFile(io.BytesIO(data)) as zf:
    assert 'manifest.json' in zf.namelist(), 'Mode 1 ZIP must contain manifest.json'
    manifest = json.loads(zf.read('manifest.json'))
    assert 'floors' in manifest, 'manifest must contain floors key'
    expected = {
        'project_id': sys.argv[1],
        'spec_id': sys.argv[2],
        'design_run_id': sys.argv[3],
    }
    for key, value in expected.items():
        if value:
            assert str(manifest.get(key)) == value, (
                f'manifest {key} mismatch: {manifest.get(key)} != {value}'
            )
    dxf_names = sorted(n for n in zf.namelist() if n.endswith('.dxf'))
    assert len(dxf_names) >= 1, 'ZIP must contain at least one .dxf'
    floor_entries = {
        floor['dxf_file']: floor
        for floor in manifest['floors']
    }
    assert len(floor_entries) == len(manifest['floors']), 'Duplicate floor DXF entries'
    discipline_rows = manifest.get('cad_package_contract', {}).get('discipline_files', [])
    discipline_entries = {row['file_name']: row for row in discipline_rows}
    assert len(discipline_entries) == len(discipline_rows), 'Duplicate discipline DXF entries'
    assert not set(floor_entries) & set(discipline_entries), 'DXF appears in both package registries'
    file_entries = {**floor_entries, **discipline_entries}
    assert len(dxf_names) == len(set(dxf_names)), 'Duplicate DXF ZIP members'
    assert set(file_entries) == set(dxf_names), (
        f'manifest DXF files {sorted(file_entries)} != ZIP DXF files {dxf_names}'
    )
    for name in dxf_names:
        dxf_bytes = zf.read(name)
        floor_entry = file_entries[name]
        assert int(floor_entry['bytes']) == len(dxf_bytes), (
            f'{name} byte count mismatch: {floor_entry["bytes"]} != {len(dxf_bytes)}'
        )
        actual_sha256 = hashlib.sha256(dxf_bytes).hexdigest()
        assert floor_entry['sha256'] == actual_sha256, (
            f'{name} sha256 mismatch: {floor_entry["sha256"]} != {actual_sha256}'
        )
        text = dxf_bytes.decode('utf-8', errors='replace')
        assert 'SECTION' in text, name + ' must contain SECTION'
        assert 'ENTITIES' in text or 'TABLES' in text, name + ' must contain ENTITIES or TABLES'
        assert 'EOF' in text, name + ' must terminate with EOF'
        assert 'AC1024' in text[:500] or '0' in text[:200], name + ' header must contain AC1024 or group code 0'
        handle, file_path = tempfile.mkstemp(suffix='.dxf')
        try:
            with os.fdopen(handle, 'wb') as stream:
                stream.write(dxf_bytes)
            document = ezdxf.readfile(file_path)
            assert len(document.modelspace()) > 0, name + ' modelspace must contain entities'
            if name in discipline_entries:
                sheet_rows = discipline_entries[name]['sheets']
                expected_layouts = {row['sheet_id'] for row in sheet_rows}
                assert expected_layouts and len(expected_layouts) == len(sheet_rows), (
                    name + ' must declare unique nonempty sheet IDs'
                )
                actual_layouts = {layout.name for layout in document.layouts if layout.name != 'Model'}
                assert actual_layouts == expected_layouts, (
                    f'{name} layouts {actual_layouts} != manifest {expected_layouts}'
                )
            else:
                expected_layouts = {'Layout1'}
            for layout_name in expected_layouts:
                assert any(
                    entity.dxftype() == 'VIEWPORT' and int(entity.dxf.id) > 1
                    for entity in document.layout(layout_name)
                ), f'{name} {layout_name} must contain a drawing VIEWPORT'
            xdata_values = []
            for layout in document.layouts:
                for entity in layout:
                    if entity.has_xdata('SCAFFOLD'):
                        xdata_values.extend(
                            str(tag.value) for tag in entity.get_xdata('SCAFFOLD')
                        )
            for key, value in expected.items():
                if value:
                    assert f'{key}:{value}' in xdata_values or f'{key}={value}' in xdata_values, (
                        f'{name} missing lineage {key}:{value}'
                    )
        finally:
            if os.path.exists(file_path):
                os.unlink(file_path)
    sys.stdout.buffer.write(zf.read(dxf_names[0]))
`;
    writeFileSync(scriptPath, script, "utf8");
    try {
      const result = execFileSync(
        "python3",
        [
          scriptPath,
          expectedLineage?.projectId ?? "",
          expectedLineage?.specId ?? "",
          expectedLineage?.designRunId ?? "",
        ],
        {
          input: b64,
          timeout: 15_000,
          maxBuffer: 50 * 1024 * 1024,
        },
      );
      // execFileSync with no encoding returns Buffer
      const resultBuf = Buffer.isBuffer(result)
        ? result
        : Buffer.from(result as string, "binary");
      expect(
        resultBuf.length,
        `${label}: ZIP must contain at least one DXF > 0 bytes`,
      ).toBeGreaterThan(0);
      return resultBuf;
    } finally {
      try {
        if (existsSync(scriptPath)) unlinkSync(scriptPath);
      } catch {
        /* ignore cleanup error */
      }
    }
  }
  // Raw DXF — validate directly
  expectDxfStructureParses(bytes, label);
  const b64 = bytes.toString("base64");
  const tmpDir = process.env.RUNNER_TEMP ?? "/tmp";
  const scriptPath = path.join(tmpDir, "scaffold_raw_dxf_validate.py");
  const script = `\
import base64, os, sys, tempfile
import ezdxf

data = base64.b64decode(sys.stdin.read().strip())
handle, file_path = tempfile.mkstemp(suffix='.dxf')
try:
    with os.fdopen(handle, 'wb') as stream:
        stream.write(data)
    document = ezdxf.readfile(file_path)
    assert len(document.modelspace()) > 0, 'raw DXF modelspace must contain entities'
    assert any(
        entity.dxftype() == 'VIEWPORT'
        for entity in document.layout('Layout1')
    ), 'raw DXF Layout1 must contain a paperspace VIEWPORT'
    xdata_values = []
    for entity in document.modelspace():
        if entity.has_xdata('SCAFFOLD'):
            xdata_values.extend(str(tag.value) for tag in entity.get_xdata('SCAFFOLD'))
    expected = {
        'project_id': sys.argv[1],
        'spec_id': sys.argv[2],
        'design_run_id': sys.argv[3],
    }
    for key, value in expected.items():
        if value:
            assert f'{key}:{value}' in xdata_values, (
                f'raw DXF missing lineage {key}:{value}'
            )
finally:
    if os.path.exists(file_path):
        os.unlink(file_path)
`;
  writeFileSync(scriptPath, script, "utf8");
  try {
    execFileSync(
      "python3",
      [
        scriptPath,
        expectedLineage?.projectId ?? "",
        expectedLineage?.specId ?? "",
        expectedLineage?.designRunId ?? "",
      ],
      {
        input: b64,
        timeout: 15_000,
        maxBuffer: 50 * 1024 * 1024,
      },
    );
  } finally {
    try {
      if (existsSync(scriptPath)) unlinkSync(scriptPath);
    } catch {
      /* ignore cleanup error */
    }
  }
  return bytes;
}

function expectDxfArchitectureMatchesCanvas(
  bytes: Buffer,
  floors: CanvasFloorGeometry[],
): Record<string, unknown> {
  const expected = floors.map((floor) => ({
    floor_number: floor.floor_number,
    rooms: floor.rooms.map((room) => ({
      room_id: room.room_id,
      x_mm: room.x * 1000,
      y_mm: room.y * 1000,
      width_mm: room.width * 1000,
      length_mm: room.length * 1000,
    })),
    walls: floor.wall_segments.map((wall) => ({
      wall_id: wall.wall_segment_id,
      start_x_mm: wall.start_x * 1000,
      start_y_mm: wall.start_y * 1000,
      end_x_mm: wall.end_x * 1000,
      end_y_mm: wall.end_y * 1000,
    })),
    openings: floor.openings.map((opening) => ({
      opening_id: opening.opening_id,
      opening_type: opening.opening_type,
      host_wall_id: opening.wall_segment_id,
      position_along_wall_mm: opening.position_along_wall_m * 1000,
      width_mm: opening.width_m * 1000,
    })),
  }));
  const tmpDir = process.env.RUNNER_TEMP ?? "/tmp";
  const scriptPath = path.join(tmpDir, "scaffold_dxf_canvas_geometry.py");
  const script = `\
import base64, io, json, os, sys, tempfile, zipfile
import ezdxf

data = base64.b64decode(sys.stdin.read().strip())
expected_floors = json.loads(base64.b64decode(sys.argv[1]).decode("utf-8"))

def xdata_value(entity, prefix):
    if not entity.has_xdata("SCAFFOLD"):
        return None
    for tag in entity.get_xdata("SCAFFOLD"):
        value = str(tag.value)
        if value.startswith(prefix):
            return value.split("=", 1)[1]
    return None

def entity_points(entity):
    if entity.dxftype() == "LINE":
        return [
            (float(entity.dxf.start.x), float(entity.dxf.start.y)),
            (float(entity.dxf.end.x), float(entity.dxf.end.y)),
        ]
    if entity.dxftype() == "LWPOLYLINE":
        return [(float(point[0]), float(point[1])) for point in entity.get_points("xy")]
    return []

def parse_architecture(dxf_bytes):
    handle, file_path = tempfile.mkstemp(suffix=".dxf")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(dxf_bytes)
        document = ezdxf.readfile(file_path)
        rooms = {}
        walls = {}
        openings = {}
        for entity in document.modelspace():
            layer = str(entity.dxf.layer)
            if entity.dxftype() == "LWPOLYLINE" and layer == "A-ROOM":
                rid = xdata_value(entity, "room_id=")
                if not rid:
                    continue
                points = entity_points(entity)
                xs = [point[0] for point in points]
                ys = [point[1] for point in points]
                rooms[rid] = {
                    "x_mm": min(xs),
                    "y_mm": min(ys),
                    "width_mm": max(xs) - min(xs),
                    "length_mm": max(ys) - min(ys),
                }
                continue
            if entity.dxftype() == "LINE" and layer == "A-WALL":
                wall_id = xdata_value(entity, "wall_id=")
                if wall_id:
                    walls.setdefault(wall_id, []).extend(entity_points(entity))
                continue
            if entity.dxftype() == "LINE" and layer in {"A-DOOR", "A-WIND"}:
                opening_id = xdata_value(entity, "opening_id=")
                if opening_id:
                    entry = openings.setdefault(
                        opening_id,
                        {"layer": layer, "line_pairs": []},
                    )
                    entry["line_pairs"].append(entity_points(entity))
        return {"rooms": rooms, "walls": walls, "openings": openings}
    finally:
        if os.path.exists(file_path):
            os.unlink(file_path)

if data[:4] == b"PK\\x03\\x04":
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        dxf_by_floor = {
            int(item["floor_number"]): archive.read(item["dxf_file"])
            for item in manifest["floors"]
        }
else:
    assert len(expected_floors) == 1, "raw DXF can only prove one Canvas floor"
    dxf_by_floor = {int(expected_floors[0]["floor_number"]): data}

report = {
    "schema": "scaffold.canvas_dxf_architecture_oracle/2",
    "coordinate_contract": "absolute_canvas_origin_mm",
    "floors": [],
}
tolerance_mm = 2.0

def assert_close(actual, wanted, label):
    assert abs(float(actual) - float(wanted)) <= tolerance_mm, (
        f"{label}: DXF={actual} Canvas={wanted}"
    )

def canonical_segment(wall):
    first = (float(wall["start_x_mm"]), float(wall["start_y_mm"]))
    second = (float(wall["end_x_mm"]), float(wall["end_y_mm"]))
    return tuple(sorted((first, second)))

def point_close(actual, wanted):
    return (
        abs(float(actual[0]) - float(wanted[0])) <= tolerance_mm
        and abs(float(actual[1]) - float(wanted[1])) <= tolerance_mm
    )

def assert_floor_geometry(actual, expected_floor):
    floor_number = int(expected_floor["floor_number"])
    actual_rooms = actual["rooms"]
    expected_rooms = {
        str(room["room_id"]): room
        for room in expected_floor["rooms"]
    }
    assert set(actual_rooms) == set(expected_rooms), (
        f"floor {floor_number} room ids differ: "
        f"DXF={sorted(actual_rooms)} Canvas={sorted(expected_rooms)}"
    )
    room_checks = []
    for rid, expected_room in expected_rooms.items():
        actual_room = actual_rooms[rid]
        pairs = {
            "x_mm": (
                float(actual_room["x_mm"]),
                float(expected_room["x_mm"]),
            ),
            "y_mm": (
                float(actual_room["y_mm"]),
                float(expected_room["y_mm"]),
            ),
            "width_mm": (
                float(actual_room["width_mm"]),
                float(expected_room["width_mm"]),
            ),
            "length_mm": (
                float(actual_room["length_mm"]),
                float(expected_room["length_mm"]),
            ),
        }
        for key, (actual_measurement, wanted) in pairs.items():
            assert_close(
                actual_measurement,
                wanted,
                f"floor {floor_number} room {rid} {key}",
            )
        room_checks.append({"room_id": rid, "measurements": pairs})

    unique_expected_walls = {}
    for wall in expected_floor["walls"]:
        unique_expected_walls.setdefault(canonical_segment(wall), wall)
    expected_wall_ids = {
        str(wall["wall_id"])
        for wall in unique_expected_walls.values()
    }
    assert set(actual["walls"]) == expected_wall_ids, (
        f"floor {floor_number} unique wall ids differ: "
        f"DXF={sorted(actual['walls'])} Canvas={sorted(expected_wall_ids)}"
    )
    wall_checks = []
    for wall in unique_expected_walls.values():
        wall_id = str(wall["wall_id"])
        points = actual["walls"][wall_id]
        xs = [float(point[0]) for point in points]
        ys = [float(point[1]) for point in points]
        start_x = float(wall["start_x_mm"])
        start_y = float(wall["start_y_mm"])
        end_x = float(wall["end_x_mm"])
        end_y = float(wall["end_y_mm"])
        if abs(end_x - start_x) >= abs(end_y - start_y):
            assert_close(min(xs), min(start_x, end_x), f"wall {wall_id} min_x")
            assert_close(max(xs), max(start_x, end_x), f"wall {wall_id} max_x")
            assert_close(
                (min(ys) + max(ys)) / 2.0,
                start_y,
                f"wall {wall_id} center_y",
            )
        else:
            assert_close(min(ys), min(start_y, end_y), f"wall {wall_id} min_y")
            assert_close(max(ys), max(start_y, end_y), f"wall {wall_id} max_y")
            assert_close(
                (min(xs) + max(xs)) / 2.0,
                start_x,
                f"wall {wall_id} center_x",
            )
        wall_checks.append({"wall_id": wall_id, "entity_point_count": len(points)})

    wall_by_id = {
        str(wall["wall_id"]): wall
        for wall in expected_floor["walls"]
    }
    expected_opening_ids = {
        str(opening["opening_id"])
        for opening in expected_floor["openings"]
    }
    assert set(actual["openings"]) == expected_opening_ids, (
        f"floor {floor_number} opening ids differ: "
        f"DXF={sorted(actual['openings'])} Canvas={sorted(expected_opening_ids)}"
    )
    opening_checks = []
    for opening in expected_floor["openings"]:
        opening_id = str(opening["opening_id"])
        host = wall_by_id[str(opening["host_wall_id"])]
        start_x = float(host["start_x_mm"])
        start_y = float(host["start_y_mm"])
        end_x = float(host["end_x_mm"])
        end_y = float(host["end_y_mm"])
        length = ((end_x - start_x) ** 2 + (end_y - start_y) ** 2) ** 0.5
        ux = (end_x - start_x) / length
        uy = (end_y - start_y) / length
        span_start = float(opening["position_along_wall_mm"])
        span_end = min(span_start + float(opening["width_mm"]), length)
        wanted_first = (start_x + ux * span_start, start_y + uy * span_start)
        wanted_second = (start_x + ux * span_end, start_y + uy * span_end)
        actual_opening = actual["openings"][opening_id]
        wanted_layer = "A-WIND" if opening["opening_type"] == "window" else "A-DOOR"
        assert actual_opening["layer"] == wanted_layer, (
            f"opening {opening_id} layer: "
            f"DXF={actual_opening['layer']} Canvas={wanted_layer}"
        )
        has_source_span = any(
            len(pair) == 2
            and (
                (
                    point_close(pair[0], wanted_first)
                    and point_close(pair[1], wanted_second)
                )
                or (
                    point_close(pair[1], wanted_first)
                    and point_close(pair[0], wanted_second)
                )
            )
            for pair in actual_opening["line_pairs"]
        )
        assert has_source_span, (
            f"opening {opening_id} has no DXF line matching its absolute Canvas span"
        )
        opening_checks.append({
            "opening_id": opening_id,
            "layer": wanted_layer,
            "source_span": [wanted_first, wanted_second],
        })

    return {
        "floor_number": floor_number,
        "room_count": len(room_checks),
        "wall_count": len(wall_checks),
        "opening_count": len(opening_checks),
        "rooms": room_checks,
        "walls": wall_checks,
        "openings": opening_checks,
    }

def translate_architecture_dxf(dxf_bytes, dx_mm):
    handle, file_path = tempfile.mkstemp(suffix=".dxf")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(dxf_bytes)
        document = ezdxf.readfile(file_path)
        for entity in document.modelspace():
            layer = str(entity.dxf.layer)
            if layer not in {"A-ROOM", "A-WALL", "A-DOOR", "A-WIND"}:
                continue
            if entity.dxftype() == "LINE":
                entity.dxf.start = (
                    float(entity.dxf.start.x) + dx_mm,
                    float(entity.dxf.start.y),
                    float(entity.dxf.start.z),
                )
                entity.dxf.end = (
                    float(entity.dxf.end.x) + dx_mm,
                    float(entity.dxf.end.y),
                    float(entity.dxf.end.z),
                )
            elif entity.dxftype() == "LWPOLYLINE":
                translated_points = [
                    (float(point[0]) + dx_mm, float(point[1]), *point[2:])
                    for point in entity.get_points("xyseb")
                ]
                entity.set_points(translated_points, format="xyseb")
        output = io.StringIO()
        document.write(output)
        return output.getvalue().encode("utf-8")
    finally:
        if os.path.exists(file_path):
            os.unlink(file_path)

for expected_floor in expected_floors:
    floor_number = int(expected_floor["floor_number"])
    assert floor_number in dxf_by_floor, f"DXF missing floor {floor_number}"
    source_bytes = dxf_by_floor[floor_number]
    actual = parse_architecture(source_bytes)
    floor_report = assert_floor_geometry(actual, expected_floor)
    assert (
        floor_report["room_count"]
        + floor_report["wall_count"]
        + floor_report["opening_count"]
    ) > 0, f"floor {floor_number} has no architecture geometry to prove"

    translated_actual = parse_architecture(
        translate_architecture_dxf(source_bytes, 100.0)
    )
    translation_rejected = False
    try:
        assert_floor_geometry(translated_actual, expected_floor)
    except AssertionError:
        translation_rejected = True
    assert translation_rejected, (
        "oracle must reject a DXF artifact whose room, wall, and opening "
        "entities were translated 100 mm"
    )
    floor_report.update({
        "absolute_translation_negative_control_mm": 100.0,
        "absolute_translation_rejected": translation_rejected,
    })
    report["floors"].append(floor_report)

print(json.dumps(report, sort_keys=True))
`;
  writeFileSync(scriptPath, script, "utf8");
  try {
    const result = execFileSync(
      "python3",
      [
        scriptPath,
        Buffer.from(JSON.stringify(expected), "utf8").toString("base64"),
      ],
      {
        input: bytes.toString("base64"),
        encoding: "utf8",
        timeout: 30_000,
        maxBuffer: 50 * 1024 * 1024,
      },
    );
    return JSON.parse(result) as Record<string, unknown>;
  } finally {
    try {
      if (existsSync(scriptPath)) unlinkSync(scriptPath);
    } catch {
      /* ignore cleanup error */
    }
  }
}

const runLiveIntegration = process.env.SCAFFOLD_LIVE_E2E === "1";
const thaiGoldenBrief =
  "\u0e1a\u0e49\u0e32\u0e19 2 \u0e0a\u0e31\u0e49\u0e19 3 \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e2d\u0e19 2 \u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33 \u0e17\u0e35\u0e48\u0e14\u0e34\u0e19 50 \u0e15\u0e23.\u0e27. \u0e2b\u0e31\u0e19\u0e2b\u0e19\u0e49\u0e32\u0e17\u0e34\u0e28\u0e40\u0e2b\u0e19\u0e37\u0e2d \u0e07\u0e1a 2.5 \u0e25\u0e49\u0e32\u0e19 \u0e2d\u0e22\u0e39\u0e48 4 \u0e04\u0e19 \u0e08\u0e2d\u0e14\u0e23\u0e16 1 \u0e04\u0e31\u0e19 \u0e43\u0e2b\u0e49\u0e2b\u0e49\u0e2d\u0e07\u0e19\u0e49\u0e33\u0e41\u0e25\u0e30\u0e04\u0e23\u0e31\u0e27\u0e2d\u0e22\u0e39\u0e48\u0e1d\u0e31\u0e48\u0e07\u0e0b\u0e49\u0e32\u0e22";

// Seed accounts — created by seed_e2e_test_accounts.py in the CD pipeline.
const SEED_LIVE_EMAIL = "e2e-live@scaffold-ci.example.com";
const SEED_LIVE_PASSWORD = "E2eLive!2026";
const SEED_LIVE_DISPLAY = "E2E Live Test";

const SEED_ISO_A_EMAIL = "e2e-isolation@scaffold-ci.example.com";
const SEED_ISO_A_PASSWORD = "E2eIsolation!2026";

let timestamp: string;
let authEmail: string;
let authPassword: string;

type BriefTurnBody = {
  citations: unknown[];
  follow_up_questions?: string[];
  mapping: Record<string, unknown>;
  project_id: string;
  response_text: string;
  spec_generated: boolean;
  spec_id: string | null;
  unresolved?: string[];
};

type DesignRunBody = {
  id: string;
  status: string;
};

type ExportBody = {
  id: string;
  document_code?: string;
  doc_code?: string;
  file_size_bytes?: number;
};

interface ExpectedArtifactLineage {
  designRunId: string;
  projectId: string;
  specId: string;
}

interface CanvasRoomGeometry {
  design_run_id: string | null;
  dimension_source: string;
  geometry_lineage_status: string;
  length: number;
  room_id: string;
  source_spec_id: string;
  source_status: string;
  width: number;
  x: number;
  y: number;
}

interface CanvasWallGeometry {
  adjacent_wall_segment_id: string | null;
  design_run_id: string | null;
  end_x: number;
  end_y: number;
  is_exterior: boolean;
  room_id: string;
  source: string;
  source_spec_id: string;
  start_x: number;
  start_y: number;
  status: string;
  wall_segment_id: string;
}

interface CanvasOpeningGeometry {
  connects_to_room_id: string | null;
  design_run_id: string | null;
  opening_id: string;
  opening_subtype: string | null;
  opening_type: string;
  position_along_wall_m: number;
  room_id: string;
  source: string;
  source_spec_id: string;
  status: string;
  wall_segment_id: string;
  width_m: number;
}

interface CanvasFloorGeometry {
  circulation_component_count: number;
  circulation_connected_room_count: number;
  circulation_room_count: number;
  circulation_status: "complete" | "incomplete" | "empty";
  floor_number: number;
  geometry_lineage_status: string;
  layout_source_status: string;
  layout_variant: string;
  openings: CanvasOpeningGeometry[];
  rooms: CanvasRoomGeometry[];
  wall_segments: CanvasWallGeometry[];
}

function expectNoCanvasRoomOverlap(floors: CanvasFloorGeometry[]): void {
  for (const floor of floors) {
    for (const [index, room] of floor.rooms.entries()) {
      for (const other of floor.rooms.slice(index + 1)) {
        const separated =
          room.x + room.width <= other.x ||
          other.x + other.width <= room.x ||
          room.y + room.length <= other.y ||
          other.y + other.length <= room.y;
        expect(
          separated,
          `Canvas rooms ${room.room_id} and ${other.room_id} must not overlap`,
        ).toBe(true);
      }
    }
  }
}

function expectSourceDrivenArchitecturalGeometry(
  floors: CanvasFloorGeometry[],
  expectedSpecId: string,
  expectedRunId: string,
): void {
  for (const floor of floors) {
    if (floor.rooms.length === 0) {
      expect(floor.wall_segments).toHaveLength(0);
      expect(floor.openings).toHaveLength(0);
      continue;
    }
    const wallIds = new Set(
      floor.wall_segments.map((wall) => wall.wall_segment_id),
    );
    const wallById = new Map(
      floor.wall_segments.map((wall) => [wall.wall_segment_id, wall]),
    );
    expect(floor.geometry_lineage_status).not.toBe("incomplete");
    expect(
      floor.circulation_status,
      "Fresh non-empty Canvas floors must expose connected preliminary circulation",
    ).toBe("complete");
    expect(floor.circulation_connected_room_count).toBe(
      floor.circulation_room_count,
    );
    expect(floor.circulation_component_count).toBe(1);
    for (const room of floor.rooms) {
      expect(room.source_spec_id).toBe(expectedSpecId);
      expect(room.design_run_id).toBe(expectedRunId);
      expect(room.source_status).toBeTruthy();
      expect(room.geometry_lineage_status).not.toBe("incomplete");
      expect([
        "persisted_room",
        "persisted_boundary",
        "run_calculation",
      ]).toContain(room.dimension_source);
      const roomWalls = floor.wall_segments.filter(
        (wall) => wall.room_id === room.room_id,
      );
      expect(
        roomWalls.length,
        `Canvas room ${room.room_id} must have a closed persisted wall outline`,
      ).toBeGreaterThanOrEqual(4);
      const endpointDegree = new Map<string, number>();
      for (const wall of roomWalls) {
        for (const [x, y] of [
          [wall.start_x, wall.start_y],
          [wall.end_x, wall.end_y],
        ]) {
          const key = `${x.toFixed(3)}:${y.toFixed(3)}`;
          endpointDegree.set(key, (endpointDegree.get(key) ?? 0) + 1);
        }
      }
      expect(
        [...endpointDegree.values()].every((degree) => degree === 2),
        `Canvas room ${room.room_id} wall endpoints must form closed topology`,
      ).toBe(true);
      const roomLineages = new Set(
        roomWalls.map(
          (wall) =>
            `${wall.design_run_id ?? "baseline"}:${wall.source_spec_id ?? "none"}`,
        ),
      );
      expect(
        roomLineages.size,
        `Canvas room ${room.room_id} must use one atomic wall lineage`,
      ).toBe(1);
    }
    expect(
      floor.openings.length,
      "Canvas must expose persisted openings",
    ).toBeGreaterThan(0);
    const openingTypes = new Set(
      floor.openings.map((opening) => opening.opening_type),
    );
    expect(
      openingTypes.has("door"),
      "Canonical live Canvas must include source-driven doors",
    ).toBe(true);
    expect(
      openingTypes.has("window"),
      "Canonical live Canvas must include source-driven windows",
    ).toBe(true);
    for (const wall of floor.wall_segments) {
      expect(wall.source_spec_id).toBe(expectedSpecId);
      expect(wall.design_run_id).toBe(expectedRunId);
      expect(wall.source).toBeTruthy();
      expect(wall.status).toBeTruthy();
      expect(
        Math.hypot(wall.end_x - wall.start_x, wall.end_y - wall.start_y),
      ).toBeGreaterThan(0);
    }
    for (const opening of floor.openings) {
      expect(opening.source_spec_id).toBe(expectedSpecId);
      expect(opening.design_run_id).toBe(expectedRunId);
      expect(wallIds.has(opening.wall_segment_id)).toBe(true);
      const hostWall = wallById.get(opening.wall_segment_id);
      expect(hostWall?.room_id).toBe(opening.room_id);
      const hostLength = hostWall
        ? Math.hypot(
            hostWall.end_x - hostWall.start_x,
            hostWall.end_y - hostWall.start_y,
          )
        : 0;
      expect(opening.position_along_wall_m).toBeGreaterThanOrEqual(0);
      expect(
        opening.position_along_wall_m + opening.width_m,
      ).toBeLessThanOrEqual(hostLength + 0.01);
      expect(
        `${opening.design_run_id ?? "baseline"}:${opening.source_spec_id ?? "none"}`,
      ).toBe(
        `${hostWall?.design_run_id ?? "baseline"}:${hostWall?.source_spec_id ?? "none"}`,
      );
      if (opening.opening_type === "door") {
        expect(
          opening.connects_to_room_id !== null ||
            opening.opening_subtype === "entry_single_swing",
        ).toBe(true);
        if (opening.connects_to_room_id !== null) {
          expect(hostWall?.adjacent_wall_segment_id).toBeTruthy();
          const adjacentWall = hostWall?.adjacent_wall_segment_id
            ? wallById.get(hostWall.adjacent_wall_segment_id)
            : undefined;
          expect(adjacentWall?.room_id).toBe(opening.connects_to_room_id);
        }
      }
      if (opening.opening_type === "window") {
        expect(hostWall?.is_exterior).toBe(true);
      }
      expect(opening.source).toBeTruthy();
      expect(opening.status).toBeTruthy();
    }
  }
}

function apiPath(url: string): string {
  return new URL(url).pathname;
}

async function readBoundPreviewBlob(
  page: Page,
  expectedExportId: string,
): Promise<Buffer> {
  const dialog = page.getByRole("dialog");
  await expect(dialog).toHaveAttribute(
    "data-preview-export-id",
    expectedExportId,
    { timeout: 30_000 },
  );
  await expect(dialog).toHaveAttribute("data-preview-object-url", /^blob:/, {
    timeout: 30_000,
  });
  await expect(dialog).toHaveAttribute("data-preview-byte-size", /^[1-9]\d*$/, {
    timeout: 30_000,
  });
  const objectUrl = await dialog.getAttribute("data-preview-object-url");
  expect(
    objectUrl,
    "The preview must expose the exact in-memory Blob consumed by the viewer",
  ).toMatch(/^blob:/);
  const byteValues = await page.evaluate(async (url) => {
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`Preview Blob fetch failed with HTTP ${response.status}`);
    }
    return Array.from(new Uint8Array(await response.arrayBuffer()));
  }, objectUrl!);
  const bytes = Buffer.from(byteValues);
  const advertisedSize = Number(
    await dialog.getAttribute("data-preview-byte-size"),
  );
  expect(bytes.length).toBe(advertisedSize);
  expect(bytes.length).toBeGreaterThan(100);
  return bytes;
}

function expectReadableText(text: string, label: string): void {
  expect(
    text,
    `${label} must not contain Unicode replacement characters`,
  ).not.toContain("\uFFFD");
  expect(text, `${label} must not contain question-mark mojibake`).not.toMatch(
    /\?{4,}/,
  );
  // Removed \u00c3 and \u00e0\u00b8 from the pattern:
  // \u00c3 (Ã) is a valid Latin character that appears in proper UTF-8 text.
  // \u00e0\u00b8 are Thai UTF-8 lead byte fragments — valid in UTF-8 context.
  // Both were false-positiveing on legitimate content. Remaining checks:
  // \u0e42\u20ac = garbled Thai+Euro pattern, \u0e50\u009f = Thai digit + control char,
  // Thai pattern repetition (actual mojibake repetition).
  expect(
    text,
    `${label} must not contain common UTF-8 mojibake markers`,
  ).not.toMatch(
    /(\u0e42\u20ac|\u0e50\u009f|(?:\u0e40\u0e18|\u0e40\u0e19){4,})/,
  );
}

const STANDARD_LAYERS = new Set([
  "0",
  "DEFPOINTS",
  "A-WALL",
  "A-DOOR",
  "A-WINDOW",
  "A-TEXT",
  "A-DIMS",
  "A-TITLE",
  "A-ELEV",
  "A-ROOF",
  "A-ROOM-NAME",
  "A-ROOM-AREA",
  "A-GRID",
  "A-NORTH",
  "A-ANNO-NOTE",
  "E-LIGHT",
  "E-POWER",
  "E-PANEL",
  "E-TEXT",
  "E-DIMS",
  "C-COL",
  "C-FOOT",
  "C-BEAM",
  "C-TEXT",
  "C-DIMS",
  "S-PIPE",
  "S-VENT",
  "S-TEXT",
  "S-DIMS",
  "X-SITE",
  "X-ROOF",
  "X-ROAD",
  "X-TEXT",
  "X-DIMS",
  "X-SCAL-BAR",
]);

async function expectXlsxParses(
  bytes: Buffer,
  label: string,
  testInfo: TestInfo,
  expectedLineage: ExpectedArtifactLineage,
): Promise<void> {
  const filePath = testInfo.outputPath(`${label}.xlsx`);
  await fs.writeFile(filePath, bytes);

  // 1. Parse the exact downloaded bytes with openpyxl. The UI response is
  // hash-bound to these bytes later in the journey.
  const tmpDir = process.env.RUNNER_TEMP ?? "/tmp";
  const openpyxlScriptPath = path.join(
    tmpDir,
    `scaffold_openpyxl_validate_${process.pid}_${Date.now()}.py`,
  );
  writeFileSync(
    openpyxlScriptPath,
    `\
import json
import sys
from openpyxl import load_workbook

workbook = load_workbook(sys.argv[1], data_only=False)
document_code = sys.argv[2].upper()
is_load_schedule = "LOAD-SCHEDULE" in document_code
required_sheets = {"metadata"}
if is_load_schedule:
    required_sheets.update({
        "LOAD-SCHEDULE",
        "PER-ROOM-LOAD",
        "DEMAND-CALC",
        "VD-DETAIL",
        "COMPLIANCE",
    })
missing_sheets = sorted(required_sheets.difference(workbook.sheetnames))
assert not missing_sheets, f"missing required sheets: {missing_sheets}"

metadata_sheet = workbook["metadata"]
metadata = {
    str(row[0].value): row[1].value
    for row in metadata_sheet.iter_rows(min_row=1, max_col=2)
    if row[0].value is not None
}
for lineage_key in ("project_id", "spec_id", "design_run_id"):
    assert metadata.get(lineage_key), f"metadata missing {lineage_key}"

circuit_rows = []
if is_load_schedule:
    assert metadata.get("panel_presentation"), "LOAD-SCHEDULE missing printed panel registry"
    panel = json.loads(metadata["panel_presentation"])
    assert panel["source_model_hash"] == metadata["panel_schedule_model_hash"], "panel source hash differs"
    expected_ids = json.loads(metadata["circuit_ids"])
    assert expected_ids and len(set(expected_ids)) == len(expected_ids), "panel must contain unique actual circuits"
    assert panel["pages"] and panel["pages"][0]["sheet_name"] == "LOAD-SCHEDULE" and panel["pages"][0]["kind"] == "main", "panel main page missing"
    detail_ids = []
    for page in panel["pages"]:
        assert page["sheet_name"] in workbook.sheetnames, "panel printed page missing"
        sheet = workbook[page["sheet_name"]]
        assert sheet.sheet_state == "visible", "panel printed page hidden"
        assert str(sheet.page_setup.paperSize) == str(sheet.PAPERSIZE_A3), "panel print is not A3"
        assert sheet.page_setup.scale == 100 and not sheet.sheet_properties.pageSetUpPr.fitToPage, "panel print shrinks"
        headers = [" ".join(str(sheet[cell["address"]].value or "").split())
                   for cell in page["cells"] if cell["field"] == "column_header"]
        if page["kind"] == "main":
            expected = (["CKT", "DESCRIPTION", "POLES", "AT A", "TYPE", "IC kA", "CONDUCTORS + PE", "TYPE", "SIZE", "TYPE", "VA"]
                        if int(metadata["phase_count"]) == 1 else
                        ["DESCRIPTION", "BKR A", "P", "SLOT", "ODD", "EVEN", "ODD", "EVEN", "ODD", "EVEN", "SLOT", "P", "BKR A", "DESCRIPTION"])
            assert headers == expected, "panel invalid column header"
        for cell in page["cells"]:
            if cell["field"] == "protective_detail":
                text = " ".join(str(sheet[cell["address"]].value or "").split())
                assert text.startswith(cell["circuit_id"] + " - "), "panel actual detail identity differs"
                assert "mm²" in text and "conduit" in text, "panel cable units/details missing"
                detail_ids.append(cell["circuit_id"])
    assert sorted(detail_ids) == sorted(expected_ids), "panel actual circuit detail inventory differs"
    circuit_rows = [row for row in workbook["PER-ROOM-LOAD"].iter_rows(min_row=4, values_only=True)
                    if row[0] in expected_ids]
    assert sorted(row[0] for row in circuit_rows) == sorted(expected_ids), "panel calculation circuit inventory differs"

formulas = [
    cell.coordinate
    for sheet in workbook.worksheets
    for row in sheet.iter_rows()
    for cell in row
    if isinstance(cell.value, str) and cell.value.startswith("=")
]
if is_load_schedule:
    assert formulas, "LOAD-SCHEDULE contains no auditable formulas"

print(json.dumps({
    "parser": "openpyxl",
    "sheet_names": workbook.sheetnames,
    "lineage": {
        key: str(metadata[key])
        for key in ("project_id", "spec_id", "design_run_id")
    },
    "circuit_row_count": len(circuit_rows),
    "formula_count": len(formulas),
}))
`,
    "utf8",
  );
  try {
    const pythonCommand = process.platform === "win32" ? "py" : "python3";
    const pythonArgs =
      process.platform === "win32"
        ? ["-3", openpyxlScriptPath, filePath, label]
        : [openpyxlScriptPath, filePath, label];
    const openpyxlOutput = execFileSync(pythonCommand, pythonArgs, {
      encoding: "utf8",
      timeout: 30_000,
      maxBuffer: 10 * 1024 * 1024,
    });
    const openpyxlSummary = JSON.parse(openpyxlOutput) as {
      circuit_row_count: number;
      formula_count: number;
      lineage: Record<string, string>;
      parser: string;
      sheet_names: string[];
    };
    expect(openpyxlSummary.parser).toBe("openpyxl");
    if (label.toUpperCase().includes("LOAD-SCHEDULE")) {
      expect(openpyxlSummary.circuit_row_count).toBeGreaterThan(0);
      expect(openpyxlSummary.formula_count).toBeGreaterThan(0);
    }
    expect(
      openpyxlSummary.lineage,
      `${label} openpyxl lineage must match this live project/spec/design run`,
    ).toEqual({
      design_run_id: expectedLineage.designRunId,
      project_id: expectedLineage.projectId,
      spec_id: expectedLineage.specId,
    });
    await testInfo.attach(`${label}-openpyxl-proof.json`, {
      body: Buffer.from(JSON.stringify(openpyxlSummary, null, 2)),
      contentType: "application/json",
    });
  } finally {
    try {
      if (existsSync(openpyxlScriptPath)) unlinkSync(openpyxlScriptPath);
    } catch {
      /* The runner workspace cleanup removes stale validation scripts. */
    }
  }

  // 2. Browser-compatible read-excel-file validations
  const sheets = await readXlsxFile(filePath, { getSheets: true });
  const sheetNames = sheets.map((s) => s.name);
  expect(sheetNames, `${label} must contain metadata sheet`).toContain(
    "metadata",
  );

  const metadataRows = await readXlsxFile(filePath, { sheet: "metadata" });
  const keys = metadataRows.map((row) => String(row[0] ?? ""));
  expect(
    keys.some((k) => ["project_id", "design_run_id", "spec_id"].includes(k)),
    `${label} metadata sheet must contain lineage keys`,
  ).toBe(true);

  // 3. Unpack XLSX and deeply check XML structures
  const unpackDir = testInfo.outputPath(`unpacked-${label}-${Date.now()}`);
  await fs.mkdir(unpackDir, { recursive: true });

  try {
    // Unpack XLSX (ZIP format) using writeFileSync + execFileSync — no shell escaping
    const tmpDir = process.env.RUNNER_TEMP ?? "/tmp";
    const xlsxUnpackScript = path.join(
      tmpDir,
      `scaffold_xlsx_unpack_${Date.now()}.py`,
    );
    writeFileSync(
      xlsxUnpackScript,
      `\
import zipfile, sys
zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])
`,
      "utf8",
    );
    try {
      execFileSync("python3", [xlsxUnpackScript, filePath, unpackDir], {
        timeout: 15_000,
        maxBuffer: 10 * 1024 * 1024,
      });
    } finally {
      try {
        if (existsSync(xlsxUnpackScript)) unlinkSync(xlsxUnpackScript);
      } catch {
        /* ignore */
      }
    }

    // Verify metadata sheet is hidden in xl/workbook.xml
    const workbookXmlPath = path.join(unpackDir, "xl", "workbook.xml");
    const workbookXml = await fs.readFile(workbookXmlPath, "utf-8");
    const metadataSheetRegex =
      /<sheet[^>]*name="metadata"[^>]*state="(hidden|veryHidden)"/i;
    expect(
      workbookXml,
      `${label} metadata sheet must be hidden in workbook.xml`,
    ).toMatch(metadataSheetRegex);

    // Verify presence of formulas in sheets
    const worksheetsDir = path.join(unpackDir, "xl", "worksheets");
    const sheetFiles = await fs.readdir(worksheetsDir);

    let hasFormula = false;
    for (const file of sheetFiles) {
      if (file.endsWith(".xml")) {
        const sheetXml = await fs.readFile(
          path.join(worksheetsDir, file),
          "utf-8",
        );
        const formulaTexts = extractExcelFormulaTexts(sheetXml);
        if (formulaTexts.length > 0) {
          hasFormula = true;
          // Verify formula syntax
          for (const formulaText of formulaTexts) {
            expect(
              isSupportedExcelFormula(formulaText),
              `${label} has invalid formula syntax: ${formulaText}`,
            ).toBe(true);
          }
        }
      }
    }

    if (
      label.toLowerCase().includes("boq") ||
      label.toLowerCase().includes("schedule")
    ) {
      expect(
        hasFormula,
        `${label} BOQ/Schedule workbook must contain Excel formulas`,
      ).toBe(true);
    }
  } finally {
    // Cleanup unpacked files
    try {
      await fs.rm(unpackDir, { recursive: true, force: true });
    } catch (_) {}
  }
}

/**
 * PDF structure-level validation (NOT text extraction).
 *
 * Evidence mapping:
 *   - live-e2e → this function = structure/font/paper-size proof
 *   - post-deploy-live-file-open → pypdf PdfReader.extract_text() = extracted-text proof
 *
 * This function reads PDF bytes as latin1 for structure parsing (headers, MediaBox, fonts).
 * It does NOT use PdfReader/extract_text(). Thai UTF-8 bytes appear as \u00e0\u00b8 sequences
 * which are valid UTF-8, NOT mojibake. For actual extracted-text validation, see
 * scratch/test_live_file_open_artifacts.py and src/backend/tests/semantic/test_mojibake_guard.py.
 */
function expectPdfStructureParses(
  bytes: Buffer,
  label: string,
  expectedPaperSize: "A3" | "A4" = "A3",
  checkFont: string | null = "Sarabun",
): void {
  const text = bytes.toString("latin1");
  expect(text.startsWith("%PDF"), `${label} must start with PDF header`).toBe(
    true,
  );
  expect(text.includes("%%EOF"), `${label} must contain PDF EOF marker`).toBe(
    true,
  );

  // Parse MediaBox
  const mediaBoxes = [
    ...text.matchAll(
      /\/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]/g,
    ),
  ];
  expect(
    mediaBoxes.length,
    `${label} PDF must contain at least one MediaBox`,
  ).toBeGreaterThan(0);

  for (const match of mediaBoxes) {
    const width = parseFloat(match[3]) - parseFloat(match[1]);
    const height = parseFloat(match[4]) - parseFloat(match[2]);

    if (expectedPaperSize === "A3") {
      const isLandscapeA3 =
        Math.abs(width - 1190.55) < 15 && Math.abs(height - 841.89) < 15;
      const isPortraitA3 =
        Math.abs(width - 841.89) < 15 && Math.abs(height - 1190.55) < 15;
      expect(
        isLandscapeA3 || isPortraitA3,
        `${label} page size ${width}x${height} pt does not match A3 paper dimensions (1190.55 x 841.89 pt)`,
      ).toBe(true);
    } else if (expectedPaperSize === "A4") {
      const isPortraitA4 =
        Math.abs(width - 595.27) < 15 && Math.abs(height - 841.89) < 15;
      const isLandscapeA4 =
        Math.abs(width - 841.89) < 15 && Math.abs(height - 595.27) < 15;
      expect(
        isPortraitA4 || isLandscapeA4,
        `${label} page size ${width}x${height} pt does not match A4 paper dimensions (595.27 x 841.89 pt)`,
      ).toBe(true);
    }
  }

  // Parse Fonts — strict: reject Helvetica fallback for Thai fonts (DoD §10.1)
  if (checkFont) {
    const fontMatches = [...text.matchAll(/\/BaseFont\s*\/([^\s\/>]+)/g)];
    const fontNames = fontMatches.map((m) => m[1]);
    const hasTargetFont = fontNames.some((name) =>
      name.toLowerCase().includes(checkFont.toLowerCase()),
    );
    const hasHelvetica = fontNames.some((name) =>
      name.toLowerCase().includes("helvetica"),
    );
    // If fonts are declared in the PDF, the target font MUST be present.
    // Helvetica fallback is NOT acceptable for Thai content (Sarabun required).
    // If no fonts are declared (fontNames.length === 0), the PDF may be image-only;
    // this is acceptable only for non-text pages but NOT for Thai text content.
    if (fontNames.length > 0) {
      expect(
        hasTargetFont,
        `${label} must embed required font '${checkFont}'. Helvetica fallback is NOT acceptable for Thai PDFs. Fonts found: ${fontNames.join(", ")}`,
      ).toBe(true);
    }
  }

  // Note: PDF binary is read as latin1 (for structure parsing).
  // Thai UTF-8 bytes in the content stream produce \u00e0\u00b8 sequences
  // which are NOT mojibake — they are valid UTF-8 encoding of Thai chars.
  // The \u00c3 check was removed because embedded font subset binary data
  // (glyph outlines, CID maps) naturally contains 0xC3 bytes that
  // false-positive as double-encoding when read as latin1.
  // Proven locally: ASCII-only PDF with Sarabun font produces 22 \u00c3 hits.
  // Remaining checks: replacement chars, consecutive ? marks, Thai pattern.
  expect(
    text,
    `${label} PDF must not contain Unicode replacement characters`,
  ).not.toContain("\uFFFD");
  expect(
    text,
    `${label} PDF must not contain question-mark mojibake`,
  ).not.toMatch(/\?{4,}/);
  expect(
    text,
    `${label} PDF must not contain double-encoded UTF-8 Thai mojibake`,
  ).not.toMatch(/(?:\u0e40\u0e18|\u0e40\u0e19){4,}/);
}

function expectDxfStructureParses(bytes: Buffer, label: string): void {
  const text = bytes.toString("utf-8");
  expect(text, `${label} must contain DXF SECTION records`).toMatch(
    /\bSECTION\b/,
  );
  expect(text, `${label} must contain DXF ENTITIES or TABLES section`).toMatch(
    /\b(ENTITIES|TABLES)\b/,
  );
  expect(text, `${label} must terminate with EOF`).toMatch(/\bEOF\b/);
  expectReadableText(text.slice(0, 4096), `${label} parsed DXF text`);

  // Parse DXF headers and entities
  const lines = text.split(/\r?\n/).map((line) => line.trim());
  const headerVars: Record<string, string> = {};
  let currentVar = "";
  const entities: { type: string; layer: string }[] = [];

  let inHeader = false;
  let inEntities = false;
  let currentEntity: { type: string; layer: string } | null = null;

  for (let i = 0; i < lines.length; i++) {
    const code = lines[i];
    const val = lines[i + 1];
    if (val === undefined) break;

    if (code === "0" && val === "SECTION") {
      const nextCode = lines[i + 2];
      const nextVal = lines[i + 3];
      if (nextCode === "2" && nextVal === "HEADER") inHeader = true;
      if (nextCode === "2" && nextVal === "ENTITIES") inEntities = true;
    } else if (code === "0" && val === "ENDSEC") {
      inHeader = false;
      inEntities = false;
    }

    if (inHeader) {
      if (code === "9") {
        currentVar = val;
      } else if (
        currentVar &&
        (code === "70" || code === "1" || code === "90")
      ) {
        headerVars[currentVar] = val;
        currentVar = "";
      }
    }

    if (inEntities) {
      if (code === "0") {
        if (currentEntity) {
          entities.push(currentEntity);
        }
        currentEntity = { type: val, layer: "0" };
      } else if (currentEntity && code === "8") {
        currentEntity.layer = val;
      }
    }

    i++; // Skip val line
  }
  if (currentEntity) {
    entities.push(currentEntity);
  }

  const insunits = parseInt(headerVars["$INSUNITS"] ?? "0", 10);
  expect(insunits, `${label} $INSUNITS must be 4 (millimeters)`).toBe(4);

  const acadver = headerVars["$ACADVER"] ?? "";
  expect(
    acadver.localeCompare("AC1024") >= 0,
    `${label} DXF version must be R2010 (AC1024) or later, got ${acadver}`,
  ).toBe(true);

  for (const ent of entities) {
    expect(
      STANDARD_LAYERS.has(ent.layer),
      `${label} entity ${ent.type} is on unregistered layer '${ent.layer}'`,
    ).toBe(true);
  }
}

async function expectZipStructureParses(
  bytes: Buffer,
  label: string,
  testInfo: TestInfo,
  requiredFiles: string[],
  forbiddenFiles: string[] = [],
): Promise<void> {
  const filePath = testInfo.outputPath(`${label}.zip`);
  await fs.writeFile(filePath, bytes);

  // Unpack ZIP
  const unpackDir = testInfo.outputPath(`unpacked-${label}-${Date.now()}`);
  await fs.mkdir(unpackDir, { recursive: true });

  try {
    // Unpack ZIP using writeFileSync + execFileSync — no shell escaping
    const tmpDir2 = process.env.RUNNER_TEMP ?? "/tmp";
    const zipUnpackScript = path.join(
      tmpDir2,
      `scaffold_zip_unpack_${Date.now()}.py`,
    );
    writeFileSync(
      zipUnpackScript,
      `\
import zipfile, sys
zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])
`,
      "utf8",
    );
    try {
      execFileSync("python3", [zipUnpackScript, filePath, unpackDir], {
        timeout: 15_000,
        maxBuffer: 50 * 1024 * 1024,
      });
    } finally {
      try {
        if (existsSync(zipUnpackScript)) unlinkSync(zipUnpackScript);
      } catch {
        /* ignore */
      }
    }

    // Read list of files extracted
    async function getFilesRecursive(dir: string): Promise<string[]> {
      const entries = await fs.readdir(dir, { withFileTypes: true });
      const files = await Promise.all(
        entries.map(async (entry) => {
          const res = path.join(dir, entry.name);
          return entry.isDirectory() ? getFilesRecursive(res) : [res];
        }),
      );
      return files.flat();
    }

    const absoluteFiles = await getFilesRecursive(unpackDir);
    const files = absoluteFiles.map((file) =>
      path.relative(unpackDir, file).replace(/\\/g, "/"),
    );

    // Check required files
    for (const req of requiredFiles) {
      expect(files, `${label} ZIP must contain ${req}`).toContain(req);
    }

    // Check forbidden files
    for (const forb of forbiddenFiles) {
      expect(files, `${label} ZIP must NOT contain ${forb}`).not.toContain(
        forb,
      );
    }
  } finally {
    try {
      await fs.rm(unpackDir, { recursive: true, force: true });
    } catch (_) {}
  }
}

function sha256Hex(bytes: Buffer): string {
  return createHash("sha256").update(bytes).digest("hex");
}

function expectLspStructureParses(bytes: Buffer, label: string): void {
  const text = bytes.toString("utf-8");
  expect(text.length, `${label} LSP must not be empty`).toBeGreaterThan(100);
  expect(text, `${label} LSP must contain opening parenthesis`).toContain("(");
  expect(text, `${label} LSP must contain closing parenthesis`).toContain(")");
  expect(
    /defun|SCAFFOLD/i.test(text),
    `${label} LSP must contain AutoLISP function or SCAFFOLD marker`,
  ).toBe(true);
  expectReadableText(text.slice(0, 4096), `${label} LSP text`);
}

async function expectCanonicalArtifactParses(
  code: CanonicalDocumentCode,
  bytes: Buffer,
  testInfo: TestInfo,
  expectedLineage: ExpectedArtifactLineage,
): Promise<{
  byte_size: number;
  document_code: CanonicalDocumentCode;
  file_format: CanonicalDocumentExpectation["format"];
  sha256: string;
}> {
  const expectation = CANONICAL_DOCUMENT_EXPECTATIONS[code];
  expect(
    bytes.length,
    `${code} downloaded artifact must contain non-trivial bytes`,
  ).toBeGreaterThan(100);

  if (expectation.format === "PDF") {
    expectPdfStructureParses(
      bytes,
      code,
      expectation.expectedPaperSize ?? "A3",
      "Sarabun",
    );
  } else if (expectation.format === "XLSX") {
    await expectXlsxParses(bytes, code, testInfo, expectedLineage);
  } else if (expectation.format === "DXF") {
    const dxfBytes = validateDxfOrZip(bytes, code, expectedLineage);
    expect(
      dxfBytes.length,
      `${code} must expose at least one parseable DXF payload`,
    ).toBeGreaterThan(100);
  } else {
    expectLspStructureParses(bytes, code);
  }

  return {
    byte_size: bytes.length,
    document_code: code,
    file_format: expectation.format,
    sha256: sha256Hex(bytes),
  };
}

function exportCode(entry: ExportBody): string {
  return String(entry.document_code ?? entry.doc_code ?? "").toUpperCase();
}

function hasNontrivialExportBody(entry: ExportBody): boolean {
  return (
    Number.isFinite(entry.file_size_bytes) &&
    Number(entry.file_size_bytes) > 100
  );
}

function isCanonicalDocumentCode(code: string): code is CanonicalDocumentCode {
  return (CANONICAL_DOCUMENT_CODES as readonly string[]).includes(code);
}

async function waitForCanonicalExportsViaDocumentsPage(
  page: Page,
  designRunId: string,
): Promise<ExportBody[]> {
  return new Promise<ExportBody[]>((resolve, reject) => {
    let latestExports: ExportBody[] = [];
    let settled = false;
    const timeout = setTimeout(() => {
      finish(
        new Error(
          `Documents page did not update all canonical cards for design run ${designRunId}. ` +
            `Expected=${CANONICAL_DOCUMENT_CODES.join(", ")} ` +
            `Actual=${latestExports.map(exportCode).sort().join(", ")}`,
        ),
      );
    }, 95_000);

    const finish = (error?: Error) => {
      if (settled) return;
      settled = true;
      clearTimeout(timeout);
      page.off("response", onResponse);
      if (error) reject(error);
      else resolve(latestExports);
    };

    const onResponse = async (response: Response) => {
      if (
        apiPath(response.url()) !==
          `/api/v1/design-runs/${designRunId}/exports` ||
        response.request().method() !== "GET"
      ) {
        return;
      }
      const responseText = await response.text();
      if (!response.ok()) {
        finish(new Error(`Documents export polling failed: ${responseText}`));
        return;
      }
      const exportsBody = JSON.parse(responseText) as ExportBody[];
      latestExports = exportsBody.filter(hasNontrivialExportBody);
      const exportedCodes = new Set(latestExports.map(exportCode));
      if (!CANONICAL_DOCUMENT_CODES.every((code) => exportedCodes.has(code))) {
        return;
      }

      try {
        for (const code of CANONICAL_DOCUMENT_CODES) {
          const card = page
            .getByTestId("document-card")
            .filter({ hasText: code });
          await expect(
            card,
            `${code} must update without route reload`,
          ).toHaveAttribute("data-status", "live", { timeout: 10_000 });
          await expect(
            card.getByRole("button", { name: "Preview" }),
          ).toBeVisible();
        }
        finish();
      } catch (error) {
        finish(error instanceof Error ? error : new Error(String(error)));
      }
    };

    page.on("response", onResponse);
  });
}

// ── Track 401 responses from known unauthenticated auth-probe endpoints ────
// Only EXACT paths /api/v1/me and /api/v1/auth/refresh are allowed.
// Suffix/child paths like /api/v1/me-extra or /api/v1/me/settings are NOT allowed.
const INTEGRATION_AUTH_PROBE_401_PATHS: readonly string[] = [
  "/api/v1/me",
  "/api/v1/auth/refresh",
];

/**
 * Observed 401 response accounting for a page session.
 *
 * - `authProbePaths`: set of exact auth-probe paths that returned 401.
 * - `authProbeBudget`: count of generic 401 console messages still eligible for
 *   suppression.  Each generic 401 consumes one budget unit.
 * - `nonAuthProbePaths`: set of paths that returned 401 but are NOT allowed
 *   auth probes.  If non-empty, NO generic 401 may be suppressed.
 * - `nonAuthProbeCount`: total non-auth-probe 401 responses observed.
 */
interface Page401Account {
  readonly authProbePaths: Set<string>;
  authProbeBudget: number;
  readonly nonAuthProbePaths: Set<string>;
  nonAuthProbeCount: number;
}

function createPage401Account(): Page401Account {
  return {
    authProbePaths: new Set(),
    authProbeBudget: 0,
    nonAuthProbePaths: new Set(),
    nonAuthProbeCount: 0,
  };
}

/**
 * Extract the exact API path from a console error message.
 * Tries URL parsing first (for absolute URLs), then falls back to
 * boundary-safe path extraction for relative-path references.
 * Returns null if no known auth-probe path can be extracted.
 */
function extractIntegrationReferencedAuthPath(msgText: string): string | null {
  // Try absolute URL parsing first
  const urlMatch = msgText.match(/https?:\/\/[^\s"')}\]]+/);
  if (urlMatch) {
    try {
      const pathname = new URL(urlMatch[0]).pathname;
      if (INTEGRATION_AUTH_PROBE_401_PATHS.some((p) => pathname === p)) {
        return pathname;
      }
    } catch {
      // ignore malformed URLs
    }
  }

  // Fall back to boundary-safe regex matching for relative-path references.
  for (const probePath of INTEGRATION_AUTH_PROBE_401_PATHS) {
    const escaped = probePath.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const boundaryRe = new RegExp(
      `(?:^|[\\s"'/(])${escaped}(?=$|[\\s"'),}\\]])`,
    );
    if (boundaryRe.test(msgText)) {
      return probePath;
    }
  }

  return null;
}

/**
 * Determine whether a console error message should be suppressed as a
 * known auth-probe 401.  Uses response-based 401 accounting:
 *
 * 1. If the console message itself contains an exact known auth-probe path,
 *    suppress it if that path was observed as a 401 response.
 * 2. If the console message is a generic "status of 401" (no path embedded),
 *    suppress it ONLY if:
 *    a. No non-auth-probe 401 response was observed in the session,
 *    b. At least one auth-probe 401 was observed,
 *    c. There is remaining budget (authProbeBudget > 0).
 * 3. Each suppressed generic 401 consumes one budget unit.
 *
 * This prevents unlimited hiding while still tolerating Chromium's
 * generic console error format for known auth probes.
 */
function isIntegrationAuthProbe401Error(
  msgText: string,
  account: Page401Account,
): boolean {
  const is401Pattern =
    msgText.includes("status of 401") || msgText.includes("401 ()");
  if (!is401Pattern) {
    return false;
  }

  // Case 1: Console message contains an explicit path reference.
  const referencedPath = extractIntegrationReferencedAuthPath(msgText);
  if (referencedPath !== null && account.authProbePaths.has(referencedPath)) {
    return true;
  }

  // Case 2: Generic 401 console message (no path) — budget-based suppression.
  if (account.nonAuthProbePaths.size > 0) {
    // Observed a non-auth-probe 401 response — do NOT suppress anything.
    return false;
  }
  if (account.authProbeBudget <= 0) {
    return false;
  }
  account.authProbeBudget--;
  return true;
}

/**
 * Observe ALL 401 responses during a page session, both auth-probe and
 * non-auth-probe.  Populates the Page401Account for later filtering.
 *
 * For each observed auth-probe 401, the budget is incremented so that
 * generic Chromium 401 console messages can be suppressed one-for-one.
 * Non-auth-probe 401 paths are tracked separately and prevent generic
 * suppression.
 */
function observePage401s(page: Page): Page401Account {
  const account = createPage401Account();
  page.on("response", (response) => {
    if (response.status() === 401) {
      const pathname = new URL(response.url()).pathname;
      if (INTEGRATION_AUTH_PROBE_401_PATHS.some((p) => pathname === p)) {
        account.authProbePaths.add(pathname);
        account.authProbeBudget++;
      } else {
        account.nonAuthProbePaths.add(pathname);
        account.nonAuthProbeCount++;
      }
    }
  });
  return account;
}

function unwrapMappingValue(value: unknown): unknown {
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    if (record._missing === true) {
      return null;
    }
    if ("value" in record) {
      return record.value;
    }
  }
  return value;
}

function lookupMappingValue(
  mapping: Record<string, unknown>,
  pathName: string,
): unknown {
  let current: unknown = mapping;
  for (const part of pathName.split(".")) {
    if (current && typeof current === "object" && part in current) {
      current = (current as Record<string, unknown>)[part];
    } else {
      return null;
    }
  }
  return unwrapMappingValue(current);
}

function expectNumericMapping(
  mapping: Record<string, unknown>,
  pathName: string,
  expected: number,
): void {
  const raw = lookupMappingValue(mapping, pathName);
  expect(raw, `${pathName} must exist in live brief mapping`).not.toBeNull();
  expect(Number(raw), `${pathName} must equal ${expected}`).toBe(expected);
}

function expectGoldenBriefMapping(mapping: Record<string, unknown>): void {
  expectNumericMapping(mapping, "program.floor_count", 2);
  expectNumericMapping(mapping, "program.bedroom_count", 3);
  expectNumericMapping(mapping, "program.bathroom_count", 2);
  expectNumericMapping(mapping, "site.land_area_sqw", 50);
  expectNumericMapping(mapping, "program.occupant_count", 4);
  expectNumericMapping(mapping, "program.parking_count", 1);
  const budget =
    lookupMappingValue(mapping, "program.budget_million_thb") ??
    lookupMappingValue(mapping, "budget_million_thb") ??
    lookupMappingValue(mapping, "budget.million_thb");
  expect(Number(budget), "budget must equal 2.5M THB").toBe(2.5);
  const orientation = lookupMappingValue(mapping, "site.front_orientation");
  expect(String(orientation).toLowerCase()).toContain("north");
  expect(lookupMappingValue(mapping, "program.layout_variant")).toBe(
    "wet_core_left",
  );
}

async function attachScreenshot(
  page: Page,
  testInfo: TestInfo,
  name: string,
): Promise<void> {
  await testInfo.attach(name, {
    body: await page.screenshot({ fullPage: true }),
    contentType: "image/png",
  });
}

// Must match src/backend/app/services/package_bundles.py::DOCUMENT_GENERATOR_CODES.
// Duplicated because the E2E cannot import backend Python. Update both when
// the canonical document set changes.
const CANONICAL_DOCUMENT_CODES = [
  "BOQ-ARCH",
  "BOQ-ELEC",
  "BOQ-SAN",
  "BOQ-CONC",
  "BOQ-DW",
  "LOAD-SCHEDULE",
  "FIXTURE-SCHEDULE",
  "REBAR-SCHEDULE",
  "OWNER-SUMMARY",
  "STR-CALC",
  "PUMP-CALC",
  "SLD",
  "FLR-PLAN-PDF",
  "FLR-PLAN-DXF",
  "PIPE-LAYOUT",
  "AUTOLISP",
] as const;

type CanonicalDocumentCode = (typeof CANONICAL_DOCUMENT_CODES)[number];

type CanonicalDocumentExpectation = {
  readonly format: "PDF" | "XLSX" | "DXF" | "LSP";
  readonly expectedPaperSize?: "A3" | "A4";
};

const CANONICAL_DOCUMENT_EXPECTATIONS: Record<
  CanonicalDocumentCode,
  CanonicalDocumentExpectation
> = {
  "BOQ-ARCH": { format: "XLSX" },
  "BOQ-ELEC": { format: "XLSX" },
  "BOQ-SAN": { format: "XLSX" },
  "BOQ-CONC": { format: "XLSX" },
  "BOQ-DW": { format: "XLSX" },
  "LOAD-SCHEDULE": { format: "XLSX" },
  "FIXTURE-SCHEDULE": { format: "XLSX" },
  "REBAR-SCHEDULE": { format: "XLSX" },
  "OWNER-SUMMARY": { format: "PDF", expectedPaperSize: "A4" },
  "STR-CALC": { format: "PDF", expectedPaperSize: "A4" },
  "PUMP-CALC": { format: "PDF", expectedPaperSize: "A3" },
  SLD: { format: "PDF", expectedPaperSize: "A3" },
  "FLR-PLAN-PDF": { format: "PDF", expectedPaperSize: "A3" },
  "FLR-PLAN-DXF": { format: "DXF" },
  "PIPE-LAYOUT": { format: "PDF", expectedPaperSize: "A3" },
  AUTOLISP: { format: "LSP" },
};

async function writeLiveE2eEvidence(
  testInfo: TestInfo,
  name: string,
  payload: Record<string, unknown>,
): Promise<void> {
  const evidenceDir =
    process.env.SCAFFOLD_LIVE_E2E_EVIDENCE_DIR ??
    path.join("test-results", "live-e2e-evidence");
  await fs.mkdir(evidenceDir, { recursive: true });
  const filePath = path.join(evidenceDir, name);
  // Enrich with anti-forgery binding fields that identify the commit, run, and
  // environment. Keep existing payload fields unchanged so existing guards
  // (assert_live_e2e_lod_adjust_proof.js) continue working.
  const commitSha = process.env.GITHUB_SHA ?? "unknown";
  const githubRunId = process.env.GITHUB_RUN_ID ?? "unknown";
  const githubRunAttempt = process.env.GITHUB_RUN_ATTEMPT ?? "unknown";
  const githubWorkflow = process.env.GITHUB_WORKFLOW ?? "unknown";
  const baseUrl = process.env.PLAYWRIGHT_BASE_URL ?? "unknown";
  const apiUrl = process.env.LIVE_API_URL ?? "unknown";
  const proofGeneratedAt = new Date().toISOString();
  const enriched: Record<string, unknown> = {
    ...payload,
    // Top-level aliases for quick scanning without descending into evidence_binding
    commit_sha: commitSha,
    github_run_id: githubRunId,
    github_run_attempt: githubRunAttempt,
    github_workflow: githubWorkflow,
    base_url: baseUrl,
    api_url: apiUrl,
    evidence_file: name,
    proof_generated_at: proofGeneratedAt,
    // Nested binding for structured validation
    evidence_binding: {
      commit_sha: commitSha,
      github_run_id: githubRunId,
      github_run_attempt: githubRunAttempt,
      github_workflow: githubWorkflow,
      base_url: baseUrl,
      api_url: apiUrl,
    },
  };
  const body = Buffer.from(`${JSON.stringify(enriched, null, 2)}\n`, "utf-8");
  await fs.writeFile(filePath, body);
  await testInfo.attach(name, {
    body,
    contentType: "application/json",
  });
}

const LIVE_FAST_REQUEST_TIMEOUT_MS = 15_000;
const LIVE_GENERATION_REQUEST_TIMEOUT_MS = 300_000;

async function createApiContext(
  timeout = LIVE_FAST_REQUEST_TIMEOUT_MS,
): Promise<APIRequestContext> {
  const liveApiUrl = process.env.LIVE_API_URL;
  expect(
    liveApiUrl,
    "LIVE_API_URL must be set; otherwise this test is not proving deployed gateway wiring.",
  ).toBeTruthy();

  return playwrightRequest.newContext({
    baseURL: liveApiUrl!,
    extraHTTPHeaders: { Accept: "application/json" },
    timeout,
  });
}

async function fetchLiveAccessToken(): Promise<string> {
  const context = await createApiContext();
  try {
    const loginResp = await context.post("/api/v1/auth/login", {
      data: { email: authEmail, password: authPassword },
    });
    expect(
      loginResp.ok(),
      `Cleanup token login must succeed: ${await loginResp.text()}`,
    ).toBe(true);
    const loginBody = (await loginResp.json()) as { access_token: string };
    expect(
      loginBody.access_token,
      "cleanup token must be returned",
    ).toBeTruthy();
    return loginBody.access_token;
  } finally {
    await context.dispose();
  }
}

async function archiveLiveTestProject(
  projectId: string,
  testInfo: TestInfo,
  label: string,
): Promise<void> {
  if (!projectId) {
    return;
  }

  const token = await fetchLiveAccessToken();
  const context = await createApiContext();
  try {
    const headers = { Authorization: `Bearer ${token}` };
    const beforeResp = await context.get(
      "/api/v1/projects?limit=100&sort_by=updated_at&order=desc",
      { headers },
    );
    expect(
      beforeResp.ok(),
      `${label}: project inventory before cleanup must load`,
    ).toBe(true);
    const beforeBody = (await beforeResp.json()) as {
      items: Array<{ id: string }>;
    };
    const beforeIds = new Set(beforeBody.items.map((project) => project.id));
    expect(
      beforeIds.has(projectId),
      `${label}: cleanup target must be present in active project inventory`,
    ).toBe(true);
    const controlIds = [...beforeIds].filter((id) => id !== projectId);
    expect(
      controlIds.length,
      `${label}: seeded live account must expose a non-test control project`,
    ).toBeGreaterThan(0);

    const deleteResp = await context.delete(`/api/v1/projects/${projectId}`, {
      headers,
    });
    const getResp = await context.get(`/api/v1/projects/${projectId}`, {
      headers,
    });
    const afterResp = await context.get(
      "/api/v1/projects?limit=100&sort_by=updated_at&order=desc",
      { headers },
    );
    expect(
      afterResp.ok(),
      `${label}: project inventory after cleanup must load`,
    ).toBe(true);
    const afterBody = (await afterResp.json()) as {
      items: Array<{ id: string }>;
    };
    const afterIds = new Set(afterBody.items.map((project) => project.id));
    const missingControlIds = controlIds.filter((id) => !afterIds.has(id));
    const proof = {
      scenario_id: label,
      project_id: projectId,
      delete_status: deleteResp.status(),
      post_cleanup_get_status: getResp.status(),
      before_project_ids: [...beforeIds].sort(),
      after_project_ids: [...afterIds].sort(),
      control_project_ids: controlIds.sort(),
      missing_control_project_ids: missingControlIds,
      cleanup_contract:
        "archive only the project created by this live E2E test; product data outside this project is untouched",
      verdict:
        (deleteResp.status() === 204 || deleteResp.status() === 404) &&
        getResp.status() === 404 &&
        missingControlIds.length === 0
          ? "PASS"
          : "FAIL",
      collected_at: new Date().toISOString(),
    };
    await writeLiveE2eEvidence(testInfo, `${label}-cleanup-proof.json`, proof);

    expect(
      [204, 404],
      `${label}: cleanup DELETE should archive only the test project`,
    ).toContain(deleteResp.status());
    expect(
      getResp.status(),
      `${label}: archived test project should be hidden from active product access`,
    ).toBe(404);
    expect(
      missingControlIds,
      `${label}: cleanup must leave every control project visible`,
    ).toEqual([]);
  } finally {
    await context.dispose();
  }
}

test.beforeAll(() => {
  timestamp = Date.now().toString();
  authEmail = SEED_LIVE_EMAIL;
  authPassword = SEED_LIVE_PASSWORD;
});

test.describe("SCAFFOLD live integration (deployed)", () => {
  test.skip(
    !runLiveIntegration,
    "Set SCAFFOLD_LIVE_E2E=1 and PLAYWRIGHT_BASE_URL to run no-mock deployed tests.",
  );

  test("frontend drives brief, canvas, and documents against deployed APIs", async ({
    page,
  }, testInfo) => {
    test.setTimeout(360_000); // 6 min
    const apiCalls: string[] = [];
    const apiResponses: Array<{ method: string; path: string; status: number }> = [];
    const consoleErrors: string[] = [];
    page.on("request", (request) => {
      const pathName = apiPath(request.url());
      if (pathName.includes("/api/v1/")) {
        apiCalls.push(`${request.method()} ${pathName}`);
      }
    });
    page.on("response", (response) => {
      const pathName = apiPath(response.url());
      if (pathName.includes("/api/v1/")) {
        apiResponses.push({
          method: response.request().method(),
          path: pathName,
          status: response.status(),
        });
      }
    });
    page.on("console", (msg) => {
      if (msg.type() === "error" || msg.type() === "warning") {
        consoleErrors.push(`[${msg.type()}] ${msg.text()}`);
      }
    });
    page.on("pageerror", (error) => {
      consoleErrors.push(`[pageerror] ${error.message}\n${error.stack ?? ""}`);
    });

    const page401Account = observePage401s(page);

    const rootResponse = await page.goto("/", {
      waitUntil: "domcontentloaded",
    });
    expect(rootResponse?.ok(), "deployed frontend root must return 2xx").toBe(
      true,
    );
    expect(
      rootResponse?.headers()["content-type"]?.toLowerCase() ?? "",
      "frontend root must serve HTML, not XML bucket listing",
    ).toContain("text/html");
    await expect(page.locator("text=ListBucketResult")).toHaveCount(0);

    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 60_000,
    });
    await expect(page).toHaveURL(/\/login(\?.*)?$/, { timeout: 10_000 });

    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();

    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    const projectName = `E2E Project ${timestamp}`;
    const projectCode = `E2E-${timestamp}`;

    // --- UI-driven project creation (no API context bypass) ---
    // Navigate to the dashboard so we can create via UI.
    await page.goto("/", { waitUntil: "domcontentloaded" });

    // Wait for the dashboard to show the create button (after login redirect).
    const createButton = page.getByTestId("dashboard-create-project-button");
    await expect(createButton).toBeVisible({ timeout: 30_000 });

    await createButton.click();

    // Fill the create project form
    await expect(page.getByTestId("create-project-form")).toBeVisible({
      timeout: 10_000,
    });
    await page.getByTestId("project-name-input").fill(projectName);
    await page.getByTestId("project-code-input").fill(projectCode);

    // Intercept the POST /api/v1/projects response to capture projectId
    const projectResponsePromise = page.waitForResponse(
      (response) =>
        response.url().includes("/api/v1/projects") &&
        response.request().method() === "POST",
      { timeout: 30_000 },
    );

    await page.getByTestId("create-project-submit").click();
    const projectResponse = await projectResponsePromise;
    expect(projectResponse.ok(), await projectResponse.text()).toBe(true);
    const projectBody = (await projectResponse.json()) as { id: string };
    const projectId = projectBody.id;
    expect(
      projectId,
      "UI create project must return a project id",
    ).toBeTruthy();

    // After creation, the form navigates to /projects/:id/brief automatically.
    await expect(page).toHaveURL(/\/projects\/[^/]+\/brief$/, {
      timeout: 15_000,
    });

    // Wait for the brief page to load.
    await expect(page.getByTestId("brief-chat-shell")).toBeVisible({
      timeout: 30_000,
    });

    // Obtain accessToken for later design run/export API calls (not for project creation).
    const loginApiContext = await createApiContext();
    let accessToken = "";
    try {
      const loginResp = await loginApiContext.post("/api/v1/auth/login", {
        data: { email: authEmail, password: authPassword },
      });
      expect(
        loginResp.ok(),
        `Token fetch login: ${await loginResp.text()}`,
      ).toBe(true);
      const loginBody = (await loginResp.json()) as { access_token: string };
      accessToken = loginBody.access_token;
      expect(accessToken, "E2E login must return access_token").toBeTruthy();
    } finally {
      await loginApiContext.dispose();
    }

    await page.getByTestId("brief-input").fill(thaiGoldenBrief);

    const briefResponsePromise = page.waitForResponse(
      (response) => {
        return (
          apiPath(response.url()) ===
            `/api/v1/brief/projects/${projectId}/turns` &&
          response.request().method() === "POST"
        );
      },
      { timeout: 120_000 },
    );
    await page.getByTestId("brief-send-button").click();
    const briefResponse = await briefResponsePromise;
    expect(briefResponse.ok(), await briefResponse.text()).toBe(true);
    const briefBody = (await briefResponse.json()) as BriefTurnBody;
    expect(briefBody.project_id).toBe(projectId);
    expect(briefBody.spec_generated).toBe(true);
    expect(briefBody.spec_id).toBeTruthy();
    expectReadableText(briefBody.response_text, "brief response_text");
    expectGoldenBriefMapping(briefBody.mapping);

    const bodyText = await page.locator("body").innerText();
    expect(bodyText.toLowerCase(), "UI must show 2 floors/ชั้น").toMatch(
      /2\s*(ชั้น|floor)/i,
    );
    expect(bodyText, "UI must show 3 bedrooms/ห้องนอน").toMatch(/3\s*ห้องนอน/);
    expect(bodyText, "UI must show 2 bathrooms/ห้องน้ำ").toMatch(/2\s*ห้องน้ำ/);

    const citations = briefBody.citations ?? [];
    expect(
      citations.length,
      "Brief response must include at least 1 RAG citation for live acceptance evidence",
    ).toBeGreaterThan(0);
    const citationPanel = page.locator(
      "[data-testid='citation-list'], [data-testid='citations'], .citation, [class*='citation']",
    );
    await expect(
      citationPanel.first(),
      "Citation panel must be visible when API returns citations",
    ).toBeVisible({ timeout: 15_000 });
    for (const [index, cit] of citations.entries()) {
      const citText = JSON.stringify(cit);
      expectReadableText(citText, `citation[${index}] data`);
      const citationRecord = cit as Record<string, unknown>;
      const hasSourceMetadata = Boolean(
        citationRecord.chunk_id ??
        citationRecord.source_path ??
        citationRecord.source ??
        citationRecord.title ??
        citationRecord.document_id,
      );
      expect(
        hasSourceMetadata,
        `citation[${index}] must include source metadata`,
      ).toBe(true);
      const rawScore = citationRecord.score ?? citationRecord.relevance_score;
      if (rawScore !== undefined && rawScore !== null) {
        expect(
          Number(rawScore),
          `citation[${index}] raw score must be non-negative`,
        ).toBeGreaterThanOrEqual(0);
      }
    }
    console.log(
      `[brief-citations] ${citations.length} citations returned and UI verified MANDATORY`,
    );

    await expect(
      page.getByTestId("brief-assistant-message").last(),
    ).toBeVisible({
      timeout: 30_000,
    });
    expectReadableText(await page.locator("body").innerText(), "brief UI");
    await attachScreenshot(page, testInfo, "brief-live.png");

    // A design run and its generated artifacts are synchronous product work.
    // Keep ordinary auth/readback probes on the 15s default, but let this
    // context use the same bounded five-minute budget as the live file gate.
    const setupContext = await createApiContext(
      LIVE_GENERATION_REQUEST_TIMEOUT_MS,
    );
    let designRunId = "";
    let exportId = "";
    let parsedDxfDownloadBytes = Buffer.alloc(0);
    let parsedLoadScheduleExportId = "";
    let parsedLoadScheduleSha256 = "";
    try {
      const headers = { Authorization: `Bearer ${accessToken}` };
      const designRunResponse = await setupContext.post(
        `/api/v1/projects/${projectId}/design-runs`,
        {
          data: { spec_id: briefBody.spec_id },
          headers,
        },
      );
      expect(designRunResponse.ok(), await designRunResponse.text()).toBe(true);
      const designRunBody = (await designRunResponse.json()) as DesignRunBody;
      expect(designRunBody.status.toLowerCase()).toBe("completed");
      designRunId = designRunBody.id;

      const exportResponse = await setupContext.post(
        `/api/v1/design-runs/${designRunId}/exports/LOAD-SCHEDULE`,
        { headers },
      );
      expect(exportResponse.ok(), await exportResponse.text()).toBe(true);

      const exportsResponse = await setupContext.get(
        `/api/v1/design-runs/${designRunId}/exports`,
        { headers },
      );
      expect(exportsResponse.ok(), await exportsResponse.text()).toBe(true);
      const exportsBody = (await exportsResponse.json()) as ExportBody[];
      const loadSchedule = exportsBody.find((entry) =>
        String(entry.document_code ?? entry.doc_code ?? "")
          .toUpperCase()
          .includes("LOAD-SCHEDULE"),
      );
      expect(loadSchedule?.id, "LOAD-SCHEDULE export must exist").toBeTruthy();
      exportId = loadSchedule!.id;

      const lineage = {
        project_id: projectId,
        spec_id: briefBody.spec_id,
        design_run_id: designRunId,
        export_id: exportId,
        collected_at: new Date().toISOString(),
      };
      await testInfo.attach("lineage.json", {
        body: Buffer.from(JSON.stringify(lineage, null, 2)),
        contentType: "application/json",
      });

      async function createAndDownloadExport(
        docCode: string,
      ): Promise<{ exportId: string; downloadBytes: Buffer }> {
        const createResp = await setupContext.post(
          `/api/v1/design-runs/${designRunId}/exports/${docCode}`,
          { headers },
        );
        expect(
          createResp.ok(),
          `POST /exports/${docCode} must succeed: ${createResp.status()} ${await createResp.text()}`,
        ).toBe(true);
        const createBody = (await createResp.json()) as { id: string };
        const eId = createBody.id;
        expect(eId, `${docCode} export id must be returned`).toBeTruthy();

        const downloadResp = await setupContext.get(
          `/api/v1/exports/${eId}/download`,
          { headers },
        );
        expect(
          downloadResp.ok(),
          `GET /exports/${eId}/download for ${docCode} must succeed: ${downloadResp.status()}`,
        ).toBe(true);
        const downloadBytes = await downloadResp.body();
        expect(
          downloadBytes.byteLength,
          `downloaded ${docCode} bytes must not be empty`,
        ).toBeGreaterThan(0);
        return { exportId: eId, downloadBytes: Buffer.from(downloadBytes) };
      }

      // BOQ-ARCH (XLSX)
      const boqResult = await createAndDownloadExport("BOQ-ARCH");
      expect(
        boqResult.downloadBytes[0],
        "BOQ-ARCH byte 0 must be 0x50 ('P')",
      ).toBe(0x50);
      expect(
        boqResult.downloadBytes[1],
        "BOQ-ARCH byte 1 must be 0x4B ('K')",
      ).toBe(0x4b);
      await expectXlsxParses(
        boqResult.downloadBytes,
        "export-BOQ-ARCH",
        testInfo,
        {
          designRunId,
          projectId,
          specId: String(briefBody.spec_id),
        },
      );
      await testInfo.attach("export-BOQ-ARCH.bin", {
        body: boqResult.downloadBytes.slice(0, 256),
        contentType: "application/octet-stream",
      });

      // FLR-PLAN-DXF (DXF or ZIP-wrapped multi-floor DXF)
      const dxfResult = await createAndDownloadExport("FLR-PLAN-DXF");
      parsedDxfDownloadBytes = dxfResult.downloadBytes;
      // validateDxfOrZip handles both raw DXF and ZIP — validates ALL DXFs inside
      const dxfFirstBytes = validateDxfOrZip(
        dxfResult.downloadBytes,
        "FLR-PLAN-DXF",
        {
          designRunId,
          projectId,
          specId: String(briefBody.spec_id),
        },
      );
      const dxfHeaderText = dxfFirstBytes.slice(0, 256).toString("utf-8");
      expect(
        dxfHeaderText.includes("AC1024") ||
          dxfHeaderText.includes("SECTION") ||
          dxfHeaderText.includes("0"),
        "FLR-PLAN-DXF must contain AC1024, SECTION, or group code 0",
      ).toBe(true);
      await testInfo.attach("export-FLR-PLAN-DXF.bin", {
        body: dxfFirstBytes.slice(0, 2048),
        contentType: "application/octet-stream",
      });
      expectReadableText(dxfHeaderText, "FLR-PLAN-DXF header");

      // OWNER-SUMMARY (PDF)
      const pdfResult = await createAndDownloadExport("OWNER-SUMMARY");
      expect(
        pdfResult.downloadBytes[0],
        "OWNER-SUMMARY byte 0 must be 0x25 ('%')",
      ).toBe(0x25);
      expect(
        pdfResult.downloadBytes[1],
        "OWNER-SUMMARY byte 1 must be 0x50 ('P')",
      ).toBe(0x50);
      expect(
        pdfResult.downloadBytes[2],
        "OWNER-SUMMARY byte 2 must be 0x44 ('D')",
      ).toBe(0x44);
      expect(
        pdfResult.downloadBytes[3],
        "OWNER-SUMMARY byte 3 must be 0x46 ('F')",
      ).toBe(0x46);
      expectPdfStructureParses(
        pdfResult.downloadBytes,
        "OWNER-SUMMARY",
        "A4",
        "Sarabun",
      );
      await testInfo.attach("export-OWNER-SUMMARY.bin", {
        body: pdfResult.downloadBytes.slice(0, 256),
        contentType: "application/octet-stream",
      });

      // PUMP-CALC (PDF A3)
      const pumpResult = await createAndDownloadExport("PUMP-CALC");
      expectPdfStructureParses(
        pumpResult.downloadBytes,
        "export-PUMP-CALC",
        "A3",
        "Sarabun",
      );
      await testInfo.attach("export-PUMP-CALC.bin", {
        body: pumpResult.downloadBytes.slice(0, 256),
        contentType: "application/octet-stream",
      });

      // LOAD-SCHEDULE (XLSX)
      const loadResult = await createAndDownloadExport("LOAD-SCHEDULE");
      parsedLoadScheduleExportId = loadResult.exportId;
      parsedLoadScheduleSha256 = sha256Hex(loadResult.downloadBytes);
      await expectXlsxParses(
        loadResult.downloadBytes,
        "export-LOAD-SCHEDULE",
        testInfo,
        {
          designRunId,
          projectId,
          specId: String(briefBody.spec_id),
        },
      );
      await testInfo.attach("export-LOAD-SCHEDULE.bin", {
        body: loadResult.downloadBytes.slice(0, 256),
        contentType: "application/octet-stream",
      });

      // owner.zip (ZIP Package)
      const ownerZipResponse = await setupContext.get(
        `/api/v1/projects/${projectId}/packages/owner.zip`,
        { headers },
      );
      expect(
        ownerZipResponse.ok() || ownerZipResponse.status() === 409,
        `Owner package download status must be 200 or 409: ${ownerZipResponse.status()}`,
      ).toBe(true);

      if (ownerZipResponse.ok()) {
        const ownerZipBytes = await ownerZipResponse.body();
        await expectZipStructureParses(
          Buffer.from(ownerZipBytes),
          "owner-package",
          testInfo,
          ["manifest.json", "cover.pdf"],
        );
      }
    } finally {
      await setupContext.dispose();
    }

    const canvasResponsePromise = page.waitForResponse(
      (response) =>
        apiPath(response.url()) === `/api/v1/projects/${projectId}/canvas-data`,
      { timeout: 60_000 },
    );
    await page.goto(`/projects/${projectId}/canvas`, {
      waitUntil: "domcontentloaded",
    });
    await page.waitForTimeout(5_000);
    if (consoleErrors.length > 0) {
      console.log(
        `[canvas-diagnostics] Console errors after canvas navigation:\n${consoleErrors.join("\n")}`,
      );
    }
    console.log(
      `[canvas-diagnostics] API calls before canvas-data wait:\n${apiCalls.join("\n")}`,
    );
    await attachScreenshot(page, testInfo, "canvas-before-wait.png");
    const canvasResponse = await canvasResponsePromise;
    expect(canvasResponse.ok(), await canvasResponse.text()).toBe(true);
    const canvasBody = (await canvasResponse.json()) as {
      floors: CanvasFloorGeometry[];
      project_id: string;
      run_id: string | null;
    };
    expect(canvasBody.project_id).toBe(projectId);
    expect(
      canvasBody.floors.length,
      "2-floor Brief must materialize exactly two Canvas floors",
    ).toBe(2);
    expect(
      canvasBody.floors.map((floor) => floor.floor_number).sort(),
      "Canvas floor numbers must preserve the 2-floor Brief",
    ).toEqual([1, 2]);
    expect(
      canvasBody.floors.flatMap((floor) => floor.rooms).length,
      "canvas-data must include rooms",
    ).toBeGreaterThan(0);
    expectNoCanvasRoomOverlap(canvasBody.floors);
    expectSourceDrivenArchitecturalGeometry(
      canvasBody.floors,
      String(briefBody.spec_id),
      designRunId,
    );
    for (const floor of canvasBody.floors) {
      expect(
        floor.layout_source_status,
        "Canvas must render persisted Brief geometry, not a request-time fallback",
      ).toBe("persisted_geometry");
      expect(["wet_core_left", "wet_core_right", "area_rows"]).toContain(
        floor.layout_variant,
      );
    }
    const canvasDxfGeometryProof = expectDxfArchitectureMatchesCanvas(
      parsedDxfDownloadBytes,
      canvasBody.floors,
    );
    await writeLiveE2eEvidence(testInfo, "canvas-dxf-geometry-oracle.json", {
      project_id: projectId,
      spec_id: briefBody.spec_id,
      design_run_id: designRunId,
      export_sha256: sha256Hex(parsedDxfDownloadBytes),
      ...canvasDxfGeometryProof,
    });
    await expect(page.getByTestId("canvas-workbench")).toBeVisible({
      timeout: 30_000,
    });
    const activeFloorGeometry = canvasBody.floors[0];
    const canvasViewport = page.getByTestId("canvas-viewport-fill");
    await expect(canvasViewport).toHaveAttribute(
      "data-architectural-detail",
      "rendered",
    );
    await expect(canvasViewport).toHaveAttribute(
      "data-wall-count",
      String(activeFloorGeometry.wall_segments.length),
    );
    await expect(canvasViewport).toHaveAttribute(
      "data-opening-count",
      String(activeFloorGeometry.openings.length),
    );
    await expect(canvasViewport).toHaveAttribute(
      "data-layout-variant",
      activeFloorGeometry.layout_variant,
    );
    await expect(canvasViewport).toHaveAttribute(
      "data-circulation-status",
      activeFloorGeometry.circulation_status,
    );
    await expect(canvasViewport).toHaveAttribute(
      "data-circulation-room-count",
      String(activeFloorGeometry.circulation_room_count),
    );
    await expect(canvasViewport).toHaveAttribute(
      "data-circulation-connected-room-count",
      String(activeFloorGeometry.circulation_connected_room_count),
    );
    expect(
      Number(
        await canvasViewport.getAttribute("data-rendered-plan-detail-count"),
      ),
      "Canvas must render preliminary room-use detail nodes from persisted room types",
    ).toBeGreaterThan(0);
    await expect(canvasViewport).toHaveAttribute(
      "data-plan-detail-source",
      "room_type_schematic_intent",
    );
    await attachScreenshot(page, testInfo, "canvas-live.png");

    const scheduleResponsePromise = page.waitForResponse(
      (response) =>
        apiPath(response.url()) === `/api/v1/projects/${projectId}/schedule`,
      { timeout: 60_000 },
    );
    const exportsResponsePromise = page.waitForResponse(
      (response) =>
        apiPath(response.url()) ===
        `/api/v1/design-runs/${designRunId}/exports`,
      { timeout: 60_000 },
    );
    await page.goto(`/projects/${projectId}/documents`, {
      waitUntil: "domcontentloaded",
    });
    const scheduleResponse = await scheduleResponsePromise;
    expect(scheduleResponse.ok(), await scheduleResponse.text()).toBe(true);
    const scheduleBody = (await scheduleResponse.json()) as {
      design_run_id: string | null;
      project_id: string;
    };
    expect(scheduleBody.project_id).toBe(projectId);
    expect(scheduleBody.design_run_id).toBe(designRunId);
    const exportsUiResponse = await exportsResponsePromise;
    expect(exportsUiResponse.ok()).toBe(true);
    // Re-derive exportId from the UI-facing exports list so the download URL
    // matches whichever LOAD-SCHEDULE export the frontend will actually request.
    // The test may have created multiple LOAD-SCHEDULE exports (once early for
    // lineage capture, once later via createAndDownloadExport).  The frontend
    // uses Map(document_code → export) which keeps the last entry, so we must
    // match the last LOAD-SCHEDULE id from the same response the frontend sees.
    const exportsUiBody = (await exportsUiResponse.json()) as ExportBody[];
    const lastLoadSchedule = [...exportsUiBody].reverse().find((entry) =>
      String(entry.document_code ?? entry.doc_code ?? "")
        .toUpperCase()
        .includes("LOAD-SCHEDULE"),
    );
    expect(
      lastLoadSchedule?.id,
      "LOAD-SCHEDULE export must appear in UI exports list",
    ).toBeTruthy();
    const uiExportId = lastLoadSchedule!.id;
    expect(
      uiExportId,
      "The UI must preview the exact LOAD-SCHEDULE export parsed earlier in this journey",
    ).toBe(parsedLoadScheduleExportId);

    await expect(page.getByTestId("documents-browser")).toBeVisible({
      timeout: 30_000,
    });
    const loadScheduleCard = page
      .getByTestId("document-card")
      .filter({ hasText: "LOAD-SCHEDULE" });
    await expect(loadScheduleCard).toBeVisible({ timeout: 30_000 });

    // Diagnostic: log which button is visible on the card
    const previewButton = loadScheduleCard.getByRole("button", {
      name: "Preview",
    });
    const generateButton = loadScheduleCard.getByRole("button", {
      name: "Generate",
    });
    const previewCount = await previewButton.count();
    const generateCount = await generateButton.count();
    console.log(
      `[documents-diagnostics] Preview buttons=${previewCount} Generate buttons=${generateCount}`,
    );
    if (previewCount === 0) {
      // Take screenshot for debugging before failing
      await attachScreenshot(page, testInfo, "documents-no-preview-button.png");
      // If no Preview button, the card may still be loading. Wait a bit more.
      await page.waitForTimeout(5_000);
      const retryCount = await loadScheduleCard
        .getByRole("button", { name: "Preview" })
        .count();
      console.log(
        `[documents-diagnostics] After 5s wait: Preview buttons=${retryCount}`,
      );
    }

    const downloadResponsePromise = page.waitForResponse(
      (response) => {
        const matched =
          apiPath(response.url()) === `/api/v1/exports/${uiExportId}/download`;
        if (matched) {
          console.log(
            `[documents-diagnostics] Download response matched: ${response.url()} status=${response.status()}`,
          );
        }
        return matched;
      },
      { timeout: 120_000 },
    );
    await previewButton.click();
    const downloadResponse = await downloadResponsePromise;
    expect(
      downloadResponse.ok(),
      `UI LOAD-SCHEDULE download failed with HTTP ${downloadResponse.status()}`,
    ).toBe(true);
    const uiDownloadBytes = await readBoundPreviewBlob(page, uiExportId);
    expect(
      sha256Hex(uiDownloadBytes),
      "UI preview bytes must match the same LOAD-SCHEDULE bytes parsed by the E2E",
    ).toBe(parsedLoadScheduleSha256);
    const documentDialog = page.getByRole("dialog");
    await expect(documentDialog).toBeVisible({ timeout: 30_000 });
    await expect(
      documentDialog.getByRole("button", {
        name: "Download LOAD-SCHEDULE.xlsx",
      }),
      "The browser must receive the canonical filename through exposed CORS headers",
    ).toBeVisible({ timeout: 30_000 });
    const workbookRows = documentDialog.locator(".xlsx-preview-table tbody tr");
    await expect(workbookRows.first()).toBeVisible({ timeout: 30_000 });
    expect(
      await workbookRows.count(),
      "The live workbook preview must expose real panel-schedule rows",
    ).toBeGreaterThanOrEqual(8);
    await expect(documentDialog).toContainText("Circuit");
    await expect(documentDialog).toContainText("CONNECTED LOAD");
    await writeLiveE2eEvidence(testInfo, "load-schedule-preview-binding.json", {
      project_id: projectId,
      spec_id: briefBody.spec_id,
      design_run_id: designRunId,
      export_id: uiExportId,
      sha256: parsedLoadScheduleSha256,
      parser: "read-excel-file + worksheet XML/formula checks",
      binary_parser: "openpyxl",
      preview: "deployed XLSX DOM table",
    });
    await attachScreenshot(page, testInfo, "documents-live.png");

    expect(apiCalls).toContain(
      `POST /api/v1/brief/projects/${projectId}/turns`,
    );
    expect(apiCalls).toContain(`GET /api/v1/projects/${projectId}/canvas-data`);
    expect(apiCalls).toContain(`GET /api/v1/projects/${projectId}/schedule`);
    expect(apiCalls).toContain(
      `GET /api/v1/design-runs/${designRunId}/exports`,
    );
    expect(apiCalls).toContain(`GET /api/v1/exports/${uiExportId}/download`);
    const duplicatedApiPrefix = "/api/v1/" + "api/v1";
    expect(apiCalls.some((call) => call.includes(duplicatedApiPrefix))).toBe(
      false,
    );
    for (const call of [
      `POST /api/v1/brief/projects/${projectId}/turns`,
      `GET /api/v1/projects/${projectId}/canvas-data`,
      `GET /api/v1/projects/${projectId}/schedule`,
      `GET /api/v1/design-runs/${designRunId}/exports`,
      `GET /api/v1/exports/${uiExportId}/download`,
    ]) {
      expect(
        apiResponses.some(
          (row) =>
            `${row.method} ${row.path}` === call &&
            row.status >= 200 &&
            row.status < 300,
        ),
        `Missing successful API response for ${call}`,
      ).toBe(true);
    }
    await writeLiveE2eEvidence(testInfo, "ui-api-response-receipt.json", {
      scenario_id: "frontend-brief-canvas-documents",
      project_id: projectId,
      design_run_id: designRunId,
      export_id: uiExportId,
      responses: apiResponses,
    });

    // ── Console error gate: fail if any console errors or pageerror accumulated ──
    // Response-based 401 accounting: only suppress 401s when:
    // 1) All observed 401 responses are exact allowed auth-probe paths
    //    (/api/v1/me, /api/v1/auth/refresh) — no suffix/child paths.
    // 2) Each generic Chromium console 401 consumes one budget unit from
    //    observed auth-probe 401 count.
    // 3) If any non-auth-probe 401 response was observed, NO generic 401 is
    //    suppressed (path-bearing messages are still handled individually).
    const criticalErrors = consoleErrors.filter(
      (e) =>
        !e.includes("[warning]") &&
        !e.includes("Download the React DevTools") &&
        !e.includes("CORS") &&
        !e.includes("favicon.ico") &&
        !isIntegrationAuthProbe401Error(e, page401Account),
    );
    expect(
      criticalErrors,
      `Live E2E must have zero critical console errors. Got ${criticalErrors.length}:\n${criticalErrors.join("\n")}`,
    ).toHaveLength(0);
  });

  // ── Phase 25 Wave A — Prompt Robustness ─────────────────────────────
  // These tests verify the brief handles incomplete/typo/partial-forgot
  // prompts gracefully without crashing, hallucinating, or silently inventing
  // critical values. Each test creates a fresh project via UI, then submits
  // a prompt variant via the brief input/send control.
  //
  // Assertions check behavior contracts (not exact wording):
  //   - Response exists and is readable (no mojibake)
  //   - spec_generated is true OR unresolved fields list is non-empty
  //   - If spec_generated, mapping values are plausible
  //   - For incomplete/partial: missing critical fields are visible in
  //     unresolved OR follow-up evidence clearly asks for more info
  //   - No critical console/page errors
  //   - Assistant message renders on UI

  /**
   * Create a project through the UI and return its ID.
   * No API context — pure Playwright UI interaction.
   */
  async function uiCreateProject(
    page: Page,
    timestamp: string,
  ): Promise<string> {
    const projectName = `E2E Phase25 ${timestamp}`;
    const projectCode = `P25-${timestamp}`;

    await page.goto("/", { waitUntil: "domcontentloaded" });
    const createButton = page.getByTestId("dashboard-create-project-button");
    await expect(createButton).toBeVisible({ timeout: 30_000 });
    await createButton.click();
    await expect(page.getByTestId("create-project-form")).toBeVisible({
      timeout: 10_000,
    });
    await page.getByTestId("project-name-input").fill(projectName);
    await page.getByTestId("project-code-input").fill(projectCode);

    const projectResponsePromise = page.waitForResponse(
      (response) =>
        response.url().includes("/api/v1/projects") &&
        response.request().method() === "POST",
      { timeout: 30_000 },
    );
    await page.getByTestId("create-project-submit").click();
    const projectResponse = await projectResponsePromise;
    expect(projectResponse.ok(), await projectResponse.text()).toBe(true);
    const projectBody = (await projectResponse.json()) as { id: string };
    const projectId = projectBody.id;
    expect(
      projectId,
      "UI create project must return a project id",
    ).toBeTruthy();

    // After creation, the form navigates to /projects/:id/brief automatically.
    await expect(page).toHaveURL(/\/projects\/[^/]+\/brief$/, {
      timeout: 15_000,
    });
    await expect(page.getByTestId("brief-chat-shell")).toBeVisible({
      timeout: 30_000,
    });
    return projectId;
  }

  type PromptRobustnessExpectation = {
    expectedResolved?: Record<string, unknown>;
    expectedStillMissing?: string[];
    expectedUnresolvedFields?: string[];
    requireFollowUpEvidence?: boolean;
  };

  function setupConsoleCapture(page: Page): {
    consoleErrors: string[];
    page401Account: Page401Account;
  } {
    const consoleErrors: string[] = [];
    const page401Account = observePage401s(page);
    page.on("console", (msg) => {
      if (msg.type() === "error" || msg.type() === "warning") {
        consoleErrors.push(`[${msg.type()}] ${msg.text()}`);
      }
    });
    page.on("pageerror", (error) => {
      consoleErrors.push(`[pageerror] ${error.message}\n${error.stack ?? ""}`);
    });
    return { consoleErrors, page401Account };
  }

  function expectNoCriticalConsoleErrors(
    consoleErrors: string[],
    page401Account: Page401Account,
    label: string,
  ): void {
    const criticalErrors = consoleErrors.filter(
      (e) =>
        !e.includes("[warning]") &&
        !e.includes("Download the React DevTools") &&
        !e.includes("CORS") &&
        !e.includes("favicon.ico") &&
        !isIntegrationAuthProbe401Error(e, page401Account),
    );
    expect(
      criticalErrors,
      `${label}: expected zero critical console/page errors. Got ${criticalErrors.length}:\n${criticalErrors.join("\n")}`,
    ).toHaveLength(0);
  }

  function valueIsMissing(value: unknown): boolean {
    return value === null || value === undefined || value === "";
  }

  function responseLooksLikeFollowUp(responseText: string): boolean {
    return /\?|อะไร|ไหน|ขอ|กรุณา|เพิ่มเติม|ต้องการ|ระบุ|please|need|missing|confirm/i.test(
      responseText,
    );
  }

  function normalizeBriefFieldName(field: string): string {
    return field.replace(/\./g, "_").toLowerCase();
  }

  function normalizeBriefList(
    values: readonly string[] | undefined,
  ): Set<string> {
    return new Set(
      (values ?? []).map((value) => normalizeBriefFieldName(value)),
    );
  }

  function expectBriefFieldResolved(
    body: BriefTurnBody,
    fieldName: string,
    mappingPath: string,
  ): void {
    const unresolved = normalizeBriefList(body.unresolved);
    expect(
      unresolved.has(normalizeBriefFieldName(fieldName)),
      `${fieldName} must not remain unresolved after the user answered it. unresolved=${JSON.stringify(body.unresolved ?? [])}`,
    ).toBe(false);
    const value = lookupMappingValue(body.mapping, mappingPath);
    expect(
      valueIsMissing(value),
      `${mappingPath} must be present in accumulated mapping after convergence`,
    ).toBe(false);
  }

  function expectFollowUpsDoNotMention(
    body: BriefTurnBody,
    forbidden: readonly RegExp[],
    label: string,
  ): void {
    const followUps = body.follow_up_questions ?? [];
    for (const question of followUps) {
      for (const pattern of forbidden) {
        expect(
          pattern.test(question),
          `${label}: answered field was asked again in follow_up_questions. question=${question}`,
        ).toBe(false);
      }
    }
  }

  async function sendBriefAndAssert(
    page: Page,
    projectId: string,
    promptText: string,
    testInfo: TestInfo,
    scenarioLabel: string,
    expectation: PromptRobustnessExpectation = {},
  ): Promise<BriefTurnBody> {
    await page.getByTestId("brief-input").fill(promptText);

    const briefResponsePromise = page.waitForResponse(
      (response) => {
        return (
          apiPath(response.url()) ===
            `/api/v1/brief/projects/${projectId}/turns` &&
          response.request().method() === "POST"
        );
      },
      { timeout: 120_000 },
    );

    await page.getByTestId("brief-send-button").click();
    const briefResponse = await briefResponsePromise;
    expect(
      briefResponse.ok(),
      `${scenarioLabel}: POST /brief/turns must succeed: ${await briefResponse.text()}`,
    ).toBe(true);

    const briefBody = (await briefResponse.json()) as BriefTurnBody;
    expect(
      briefBody.project_id,
      `${scenarioLabel}: project_id must match`,
    ).toBe(projectId);

    // Behavior contract: response must be readable
    expectReadableText(
      briefBody.response_text,
      `${scenarioLabel} response_text`,
    );

    expect(
      briefBody.mapping,
      `${scenarioLabel}: mapping must exist`,
    ).toBeTruthy();

    for (const [pathName, expectedValue] of Object.entries(
      expectation.expectedResolved ?? {},
    )) {
      const actualValue = unwrapMappingValue(
        lookupMappingValue(briefBody.mapping, pathName),
      );
      expect(
        actualValue,
        `${scenarioLabel}: expected ${pathName} to resolve`,
      ).toBe(expectedValue);
    }

    const unresolved = briefBody.unresolved ?? [];
    const normalizedUnresolved = new Set(
      unresolved.map(normalizeBriefFieldName),
    );
    for (const pathName of expectation.expectedStillMissing ?? []) {
      const actualValue = unwrapMappingValue(
        lookupMappingValue(briefBody.mapping, pathName),
      );
      expect(
        valueIsMissing(actualValue),
        `${scenarioLabel}: ${pathName} must remain missing; do not silently invent critical values. Actual=${String(actualValue)}`,
      ).toBe(true);
    }

    for (const fieldName of expectation.expectedUnresolvedFields ?? []) {
      expect(
        normalizedUnresolved.has(normalizeBriefFieldName(fieldName)),
        `${scenarioLabel}: unresolved must contain exact missing field '${fieldName}'. Actual unresolved=${JSON.stringify(unresolved)}`,
      ).toBe(true);
    }

    if (expectation.requireFollowUpEvidence) {
      const bodyText = await page.locator("body").innerText();
      const followUps = briefBody.follow_up_questions ?? [];
      const hasUnresolved = unresolved.length > 0;
      const uiShowsUnresolved =
        /inputs still need confirmation|Missing inputs|Needs check/i.test(
          bodyText,
        );
      const hasFollowUpQuestion =
        followUps.length > 0 ||
        responseLooksLikeFollowUp(briefBody.response_text);
      expect(
        hasUnresolved || uiShowsUnresolved || hasFollowUpQuestion,
        `${scenarioLabel}: incomplete/partial prompt must expose unresolved/follow-up evidence, not silently pass as complete`,
      ).toBe(true);
    }

    // Assistant message renders on UI
    await expect(
      page.getByTestId("brief-assistant-message").last(),
    ).toBeVisible({
      timeout: 15_000,
    });
    expectReadableText(
      await page.locator("body").innerText(),
      `${scenarioLabel} UI text`,
    );

    await attachScreenshot(page, testInfo, `p25-brief-${scenarioLabel}.png`);
    return briefBody;
  }

  // Phase 25 — Typo prompt: Thai with typos should not crash
  test("Phase 25 Wave A: typo prompt handles gracefully", async ({
    page,
  }, testInfo) => {
    test.setTimeout(240_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);

    const p25Timestamp = `TYPO-${Date.now()}`;
    // Login via UI
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 30_000,
    });
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    const projectId = await uiCreateProject(page, p25Timestamp);

    // Typo: "สร้างบาน" (typo for "สร้างบ้าน"), "2 ช้น" (missing tone mark for "ชั้น"),
    // "ห้อน้ำ" (typo for "ห้องน้ำ")
    const typoPrompt = "สร้างบาน 2 ช้น 3 ห้องนอน 2 ห้อน้ำ";
    await sendBriefAndAssert(
      page,
      projectId,
      typoPrompt,
      testInfo,
      "typo-prompt",
      {
        expectedStillMissing: [
          "program.budget_million_thb",
          "site.land_area_sqw",
          "site.plot_width_m",
          "site.plot_depth_m",
        ],
        expectedUnresolvedFields: [
          "land_area_sqw",
          "plot_width",
          "plot_depth",
          "budget_range",
        ],
        requireFollowUpEvidence: true,
      },
    );
    expectNoCriticalConsoleErrors(consoleErrors, page401Account, "typo-prompt");
  });

  // Phase 25 — Incomplete prompt: very brief input should not hallucinate critical values
  test("Phase 25 Wave A: incomplete prompt marks missing fields unresolved", async ({
    page,
  }, testInfo) => {
    test.setTimeout(240_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);

    const p25Timestamp = `INC-${Date.now()}`;
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 30_000,
    });
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    const projectId = await uiCreateProject(page, p25Timestamp);

    // Incomplete prompt: no rooms, no land, no budget
    const incompletePrompt = "อยากสร้างบ้านสองชั้น";
    await sendBriefAndAssert(
      page,
      projectId,
      incompletePrompt,
      testInfo,
      "incomplete-prompt",
      {
        expectedResolved: {
          "program.floor_count": 2,
        },
        expectedStillMissing: [
          "program.bedroom_count",
          "program.bathroom_count",
          "program.budget_million_thb",
          "site.land_area_sqw",
          "site.plot_width_m",
          "site.plot_depth_m",
        ],
        expectedUnresolvedFields: [
          "land_area_sqw",
          "plot_width",
          "plot_depth",
          "budget_range",
        ],
        requireFollowUpEvidence: true,
      },
    );
    expectNoCriticalConsoleErrors(
      consoleErrors,
      page401Account,
      "incomplete-prompt",
    );
  });

  // Phase 25 — Partial forgot: has floors+rooms but missing land/budget
  test("Phase 25 Wave A: partial-forgot prompt leaves missing fields as preliminary", async ({
    page,
  }, testInfo) => {
    test.setTimeout(240_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);

    const p25Timestamp = `PAR-${Date.now()}`;
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 30_000,
    });
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    const projectId = await uiCreateProject(page, p25Timestamp);

    // Partial forgot: has floors+rooms but missing land area and budget
    const partialPrompt = "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ";
    await sendBriefAndAssert(
      page,
      projectId,
      partialPrompt,
      testInfo,
      "partial-forgot-prompt",
      {
        expectedResolved: {
          "program.floor_count": 2,
          "program.bedroom_count": 3,
          "program.bathroom_count": 2,
        },
        expectedStillMissing: [
          "program.budget_million_thb",
          "site.land_area_sqw",
          "site.plot_width_m",
          "site.plot_depth_m",
        ],
        expectedUnresolvedFields: [
          "land_area_sqw",
          "plot_width",
          "plot_depth",
          "budget_range",
        ],
        requireFollowUpEvidence: true,
      },
    );
    expectNoCriticalConsoleErrors(
      consoleErrors,
      page401Account,
      "partial-forgot-prompt",
    );
  });

  // ── Phase 25 Wave B6 — Source status tooltip visible on unresolved fields ──
  // After an incomplete prompt, at least one property field should display a
  // status icon (the "!" badge) that is visible in the parameter panel.
  // This test proves the end-to-end path:
  //   backend source_status → parseApiResponse → PropertyField tooltip
  test("Phase 25 Wave B6: incomplete prompt shows status tooltip on unresolved field", async ({
    page,
  }, testInfo) => {
    test.setTimeout(240_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);

    const b6Timestamp = `B6-${Date.now()}`;
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 30_000,
    });
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    const projectId = await uiCreateProject(page, b6Timestamp);

    // Send incomplete prompt (same as A-INCOMPLETE)
    const incompletePrompt = "อยากสร้างบ้านสองชั้น";
    await sendBriefAndAssert(
      page,
      projectId,
      incompletePrompt,
      testInfo,
      "b6-tooltip",
      {
        expectedResolved: { "program.floor_count": 2 },
        expectedStillMissing: [
          "program.bedroom_count",
          "program.bathroom_count",
          "program.budget_million_thb",
          "site.land_area_sqw",
        ],
        expectedUnresolvedFields: ["land_area_sqw", "plot_width", "plot_depth"],
        requireFollowUpEvidence: true,
      },
    );

    // B6 assertion: at least one status icon button exists in the parameter panel.
    // PropertyField renders a <button> with role="button" and aria-label containing
    // the word "confidence" (from getStatusDescription).
    const statusButtons = page.locator(
      '[data-testid="brief-chat-shell"] button[aria-label]',
    );
    const tooltipCount = await statusButtons.count();

    // Also check for the more specific status tooltip pattern:
    // PropertyField uses a <button> inside a TooltipPrimitive.Trigger
    // with aria-label set by getStatusDescription().
    const allAriaButtons = page.locator("button[aria-label]");
    let foundStatusTooltip = false;
    for (let i = 0; i < (await allAriaButtons.count()); i++) {
      const label =
        (await allAriaButtons.nth(i).getAttribute("aria-label")) ?? "";
      if (
        label.toLowerCase().includes("confidence") ||
        label.toLowerCase().includes("missing") ||
        label.toLowerCase().includes("needs") ||
        label.toLowerCase().includes("inferred") ||
        label.toLowerCase().includes("preliminary")
      ) {
        foundStatusTooltip = true;
        break;
      }
    }

    expect(
      foundStatusTooltip || tooltipCount > 0,
      `B6: At least one status tooltip must appear after incomplete prompt. Found ${tooltipCount} status buttons.`,
    ).toBe(true);

    await attachScreenshot(page, testInfo, "b6-tooltip-visible.png");
    expectNoCriticalConsoleErrors(consoleErrors, page401Account, "b6-tooltip");
  });

  // ── Phase 25 Wave B7 — Tooltip accessibility: focus ring + aria-label ──
  // Tab to the status icon → assert it receives focus and has a descriptive
  // aria-label. This proves keyboard accessibility (SPEC §4.2).
  test("Phase 25 Wave B7: status tooltip is keyboard-focusable with descriptive aria-label", async ({
    page,
  }, testInfo) => {
    test.setTimeout(240_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);

    const b7Timestamp = `B7-${Date.now()}`;
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 30_000,
    });
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    const projectId = await uiCreateProject(page, b7Timestamp);

    // Send incomplete prompt
    const incompletePrompt = "อยากสร้างบ้านสองชั้น";
    await sendBriefAndAssert(
      page,
      projectId,
      incompletePrompt,
      testInfo,
      "b7-focus",
      {
        expectedResolved: { "program.floor_count": 2 },
        expectedStillMissing: [
          "program.bedroom_count",
          "program.budget_million_thb",
          "site.land_area_sqw",
        ],
        expectedUnresolvedFields: ["land_area_sqw", "plot_width", "plot_depth"],
        requireFollowUpEvidence: true,
      },
    );

    // Find the first status icon button in the parameter panel.
    // PropertyField renders <button aria-label="..."> inside TooltipPrimitive.Trigger.
    // The status tooltip button lives inside a .property-field or [data-property-field]
    // container. We scope to the brief parameter panel to avoid matching unrelated
    // buttons like "Notifications" in the header.
    const parameterPanel = page.locator(
      '[data-testid="brief-chat-shell"], .brief-parameter-panel, [class*="property-panel"]',
    );
    await expect(
      parameterPanel.first(),
      "B7: Parameter panel must be visible",
    ).toBeVisible({
      timeout: 10_000,
    });

    // Within the parameter panel, find a button whose aria-label contains
    // status-related keywords. This targets the PropertyField status icon.
    const statusButton = parameterPanel.first().locator("button[aria-label]");
    const buttonCount = await statusButton.count();

    let targetButton = null;
    let targetLabel = "";
    for (let i = 0; i < buttonCount; i++) {
      const label =
        (await statusButton.nth(i).getAttribute("aria-label")) ?? "";
      const lower = label.toLowerCase();
      if (
        lower.includes("confidence") ||
        lower.includes("missing") ||
        lower.includes("needs") ||
        lower.includes("inferred") ||
        lower.includes("preliminary") ||
        lower.includes("verified") ||
        lower.includes("source")
      ) {
        targetButton = statusButton.nth(i);
        targetLabel = label;
        break;
      }
    }

    expect(
      targetButton,
      `B7: Must find at least one status tooltip button in parameter panel with descriptive aria-label. Found ${buttonCount} buttons, none matched status keywords.`,
    ).not.toBeNull();

    // B7 assertion 1: aria-label is non-empty and descriptive
    expect(
      targetLabel.length,
      `B7: aria-label must be non-empty, got: "${targetLabel}"`,
    ).toBeGreaterThan(0);

    // The aria-label should describe the field status (contains "confidence",
    // "missing", "needs", "inferred", or "preliminary")
    const labelLower = targetLabel.toLowerCase();
    const isDescriptive =
      labelLower.includes("confidence") ||
      labelLower.includes("missing") ||
      labelLower.includes("needs") ||
      labelLower.includes("inferred") ||
      labelLower.includes("preliminary") ||
      labelLower.includes("verified") ||
      labelLower.includes("source");
    expect(
      isDescriptive,
      `B7: aria-label must describe status, got: "${targetLabel}"`,
    ).toBe(true);

    // B7 assertion 2: the button is focusable via keyboard (Tab)
    // Click somewhere neutral first, then focus the button directly.
    await page.locator("body").click();
    await targetButton!.focus();
    await expect(
      targetButton!,
      "B7: Status button must be focusable",
    ).toBeFocused();

    // B7 assertion 3: after focusing, the tooltip content should be accessible
    // (either visible or announced by screen reader via aria-describedby/aria-label)
    await attachScreenshot(page, testInfo, "b7-focus-ring.png");
    expectNoCriticalConsoleErrors(consoleErrors, page401Account, "b7-focus");
  });

  // ── Phase 25 bug fixes — multi-turn correction (Bug #1A/#1B/#2/#3/A6) ──
  // Acceptance proof for the "asks the same questions forever / answers lost"
  // loop reported on 2026-05-30. Sends a real Turn 1 → Turn 2 (triggers a
  // correction) → Turn 3 ("ใช่") and asserts the conversation CONVERGES:
  // answers persist, answered questions are not re-asked, a spec is generated.
  // No mocks, no page.route — drives the deployed brief endpoint via the UI.
  test("Phase 25: multi-turn correction merges answers and stops re-asking", async ({
    page,
  }, testInfo) => {
    test.setTimeout(300_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);

    const ts = `MT-${Date.now()}`;
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 30_000,
    });
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    const projectId = await uiCreateProject(page, ts);

    // Turn 1 — land area given (plot dims assumed), no orientation/plot dims yet.
    await sendBriefAndAssert(
      page,
      projectId,
      "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. อยู่ 4 คน จอดรถ 1 คัน งบ 2.5 ล้าน",
      testInfo,
      "mt-turn1",
      {
        expectedResolved: { "program.floor_count": 2 },
        requireFollowUpEvidence: true,
      },
    );

    // Turn 2 — explicit plot dims (changes lot_dimension_status → triggers a
    // correction) + orientation + north alignment + engineer deferral.
    await sendBriefAndAssert(
      page,
      projectId,
      "หน้ากว้าง 12 ม. ลึก 16 ม. ทิศเหนือตรงกับหน้าบ้าน ให้ engineer ยืนยันทีหลัง",
      testInfo,
      "mt-turn2",
    );

    // Turn 3 — confirm the correction.
    const t3 = await sendBriefAndAssert(
      page,
      projectId,
      "ใช่",
      testInfo,
      "mt-turn3",
    );

    const t3Unresolved = normalizeBriefList(t3.unresolved);

    // (a) Bug #1A — the explicit plot width the user provided is merged, not lost.
    expectNumericMapping(t3.mapping, "site.plot_width_m", 12);
    expectNumericMapping(t3.mapping, "site.plot_depth_m", 16);
    // (b) Bug #1B — answered fields are not re-asked.
    expect(t3Unresolved.has("plot_width")).toBe(false);
    expect(t3Unresolved.has("plot_depth")).toBe(false);
    // (c) Bug #2/#3 — north_direction resolved, engineer confirmation dismissed.
    expectBriefFieldResolved(t3, "north_direction", "site.north_direction");
    expectBriefFieldResolved(
      t3,
      "engineer_default_confirmation",
      "engineering.engineer_ack",
    );
    expect(lookupMappingValue(t3.mapping, "engineering.engineer_ack")).toBe(
      true,
    );
    // (d) follow-up questions do not repeat the already-answered plot questions.
    expectFollowUpsDoNotMention(
      t3,
      [/หน้ากว้าง/i, /ที่ดินลึก/i, /plot\s*width/i, /plot\s*depth/i],
      "multi-turn-correction",
    );
    // (e) Real artifact — the final turn must converge to a generated spec.
    expect(
      t3.spec_generated,
      "Turn 3 must generate a spec after all fields converge",
    ).toBe(true);
    expect(
      t3.spec_id,
      "Turn 3 generated spec must return spec_id",
    ).toBeTruthy();

    await attachScreenshot(page, testInfo, "mt-converged.png");
    expectNoCriticalConsoleErrors(
      consoleErrors,
      page401Account,
      "multi-turn-correction",
    );
  });

  test("Phase 25: complete brief bare engineer confirmation keeps lot dimensions", async ({
    page,
  }, testInfo) => {
    test.setTimeout(300_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);

    const ts = `ENG-ACK-${Date.now()}`;
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 30_000,
    });
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    const projectId = await uiCreateProject(page, ts);
    const completeBrief =
      "บ้านพักอาศัย 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หน้ากว้าง 12 ม. ลึก 16 ม. หันหน้าทิศเหนือ ทิศเหนือตรงกับหน้าบ้าน งบประมาณ 2.5 ล้านบาท อยู่ 4 คน จอดรถ 1 คัน ต้องการแบบสถาปัตย์ ไฟฟ้า ประปา โครงสร้าง และเอกสาร BOQ";

    const t1 = await sendBriefAndAssert(
      page,
      projectId,
      completeBrief,
      testInfo,
      "complete-brief-turn1",
      {
        expectedResolved: {
          "program.floor_count": 2,
          "program.bedroom_count": 3,
          "program.bathroom_count": 2,
          "site.front_orientation": "north",
        },
        expectedUnresolvedFields: ["engineer_default_confirmation"],
        requireFollowUpEvidence: true,
      },
    );
    expectNumericMapping(t1.mapping, "site.plot_width_m", 12);
    expectNumericMapping(t1.mapping, "site.plot_depth_m", 16);
    expect(
      unwrapMappingValue(
        lookupMappingValue(t1.mapping, "site.lot_dimension_status"),
      ),
      "Turn 1 must preserve user-provided lot dimension status",
    ).toBe("user_provided");

    const t2 = await sendBriefAndAssert(
      page,
      projectId,
      "ใช่",
      testInfo,
      "complete-brief-bare-engineer-ack",
    );
    expect(
      t2.response_text,
      "Bare engineer acknowledgement must not trigger a fake lot_dimension_status correction",
    ).not.toMatch(/lot dimension status|needs_data|ตรวจพบการแก้ไข/i);
    expectNumericMapping(t2.mapping, "site.plot_width_m", 12);
    expectNumericMapping(t2.mapping, "site.plot_depth_m", 16);
    expect(
      unwrapMappingValue(
        lookupMappingValue(t2.mapping, "site.lot_dimension_status"),
      ),
      "Bare acknowledgement must not downgrade user-provided lot dimensions",
    ).toBe("user_provided");
    expect(lookupMappingValue(t2.mapping, "engineering.engineer_ack")).toBe(
      true,
    );
    expect(
      lookupMappingValue(
        t2.mapping,
        "engineering.engineer_confirmation_status",
      ),
    ).toBe("accepted");

    const t2Unresolved = normalizeBriefList(t2.unresolved);
    expect(t2Unresolved.has("engineer_default_confirmation")).toBe(false);
    expect(t2Unresolved.has("plot_width")).toBe(false);
    expect(t2Unresolved.has("plot_depth")).toBe(false);
    expectFollowUpsDoNotMention(
      t2,
      [/lot dimension status/i, /needs_data/i, /หน้ากว้าง/i, /ที่ดินลึก/i],
      "complete-brief-bare-engineer-ack",
    );
    expect(
      t2.spec_generated,
      "Bare engineer acknowledgement must converge to a generated spec",
    ).toBe(true);
    expect(
      t2.spec_id,
      "Bare engineer acknowledgement must return spec_id",
    ).toBeTruthy();

    const noProjectId = await uiCreateProject(page, `${ts}-NO`);
    const noTurn1 = await sendBriefAndAssert(
      page,
      noProjectId,
      completeBrief,
      testInfo,
      "complete-brief-turn1-no",
      {
        expectedUnresolvedFields: ["engineer_default_confirmation"],
        requireFollowUpEvidence: true,
      },
    );
    expectNumericMapping(noTurn1.mapping, "site.plot_width_m", 12);
    expectNumericMapping(noTurn1.mapping, "site.plot_depth_m", 16);

    const noTurn2 = await sendBriefAndAssert(
      page,
      noProjectId,
      "\u0e44\u0e21\u0e48",
      testInfo,
      "complete-brief-bare-engineer-decline",
    );
    expect(
      noTurn2.response_text,
      "Bare engineer decline must not trigger a fake lot_dimension_status correction",
    ).not.toMatch(/lot dimension status|needs_data|ตรวจพบการแก้ไข/i);
    expectNumericMapping(noTurn2.mapping, "site.plot_width_m", 12);
    expectNumericMapping(noTurn2.mapping, "site.plot_depth_m", 16);
    expect(
      lookupMappingValue(noTurn2.mapping, "engineering.engineer_ack"),
    ).toBe(false);
    expect(
      lookupMappingValue(
        noTurn2.mapping,
        "engineering.engineer_confirmation_status",
      ),
    ).toBe("declined");
    expect(
      normalizeBriefList(noTurn2.unresolved).has(
        "engineer_default_confirmation",
      ),
    ).toBe(false);
    expect(
      noTurn2.spec_generated,
      "Bare engineer decline must converge to a generated spec",
    ).toBe(true);
    expect(
      noTurn2.spec_id,
      "Bare engineer decline must return spec_id",
    ).toBeTruthy();

    await attachScreenshot(
      page,
      testInfo,
      "complete-brief-bare-engineer-ack.png",
    );
    expectNoCriticalConsoleErrors(
      consoleErrors,
      page401Account,
      "complete-brief-bare-engineer-ack",
    );
  });

  // Phase 25 claimed LOD 200-300 parameter editing. This must prove the
  // visible parameter-row edit path, not only the "Adjust parameters" button
  // focusing the chat input. Broken builds show the LOD draft but clicking a
  // parameter never opens an editor and never calls the spec revise endpoint.
  test("Phase 25: LOD 200-300 parameter Adjust revises the spec", async ({
    page,
  }, testInfo) => {
    test.setTimeout(300_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);

    const ts = `ADJUST-${Date.now()}`;
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 30_000,
    });
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    const projectId = await uiCreateProject(page, ts);
    const finalTurn = await sendBriefAndAssert(
      page,
      projectId,
      thaiGoldenBrief,
      testInfo,
      "adjust-before",
    );

    expect(
      finalTurn.spec_generated,
      "Adjust flow requires a generated spec",
    ).toBe(true);
    expect(
      finalTurn.spec_id,
      "Adjust flow requires spec_id for revise endpoint",
    ).toBeTruthy();
    await expect(page.getByText("LOD 200-300 Draft")).toBeVisible({
      timeout: 15_000,
    });

    const bedroomRow = page
      .getByTestId("brief-property-row")
      .filter({ hasText: /Bedrooms|Bedroom Count|bedroom/i })
      .first();
    await expect(
      bedroomRow,
      "A generated bedroom parameter row must be visible and clickable for LOD edits",
    ).toBeVisible({ timeout: 15_000 });
    await bedroomRow.click();

    const editInput = page.getByTestId("brief-property-edit-input");
    await expect(
      editInput,
      "Clicking a LOD 200-300 parameter row must open the inline editor",
    ).toBeVisible({ timeout: 10_000 });
    await editInput.fill("4");

    const reviseEndpoint = `/projects/${projectId}/specs/${String(finalTurn.spec_id)}/revise`;
    const reviseResponsePromise = page.waitForResponse(
      (response) => {
        return (
          apiPath(response.url()).endsWith(reviseEndpoint) &&
          response.request().method() === "POST"
        );
      },
      { timeout: 60_000 },
    );
    const rerunResponsePromise = page.waitForResponse(
      (response) =>
        apiPath(response.url()) ===
          `/api/v1/projects/${projectId}/design-runs` &&
        response.request().method() === "POST",
      { timeout: 120_000 },
    );

    await editInput.press("Enter");
    const reviseResponse = await reviseResponsePromise;
    const reviseStatus = reviseResponse.status();
    const reviseResponseText = await reviseResponse.text();
    expect(
      reviseResponse.ok(),
      `Spec revise endpoint must accept the inline parameter edit: ${reviseStatus} ${reviseResponseText}`,
    ).toBe(true);

    await expect(page.getByTestId("brief-property-edit-input")).toHaveCount(0, {
      timeout: 15_000,
    });
    await expect(page.locator(".brief-parameter-panel")).toContainText("4", {
      timeout: 15_000,
    });

    await attachScreenshot(page, testInfo, "adjust-parameter-revised.png");
    let revisedSpecId: unknown = null;
    try {
      revisedSpecId =
        (JSON.parse(reviseResponseText) as { id?: unknown }).id ?? null;
    } catch {
      revisedSpecId = null;
    }
    expect(
      revisedSpecId,
      "LOD Adjust must return a revised spec id for immutable versioning proof",
    ).toBeTruthy();
    expect(
      String(revisedSpecId),
      "LOD Adjust must create a new ProjectSpec row, not mutate the source spec in place",
    ).not.toBe(String(finalTurn.spec_id));

    const rerunResponse = await rerunResponsePromise;
    const rerunResponseText = await rerunResponse.text();
    expect(
      rerunResponse.ok(),
      `LOD Adjust must regenerate a design run after spec revision: ${rerunResponse.status()} ${rerunResponseText}`,
    ).toBe(true);
    const rerunBody = JSON.parse(rerunResponseText) as DesignRunBody;
    const rerunRequest = rerunResponse.request().postDataJSON() as {
      spec_id?: string;
    };
    expect(
      rerunRequest.spec_id,
      "LOD Adjust design-run request must use the revised spec id",
    ).toBe(String(revisedSpecId));
    expect(
      rerunBody.id,
      "LOD Adjust rerun must return a design run id",
    ).toBeTruthy();
    expect(
      rerunBody.status,
      "LOD Adjust rerun must finish successfully before documents/canvas can be trusted",
    ).toBe("completed");

    const scheduleResponsePromise = page.waitForResponse(
      (response) =>
        apiPath(response.url()) === `/api/v1/projects/${projectId}/schedule`,
      { timeout: 60_000 },
    );
    await page.goto(`/projects/${projectId}/documents`, {
      waitUntil: "domcontentloaded",
    });
    const scheduleResponse = await scheduleResponsePromise;
    const scheduleResponseText = await scheduleResponse.text();
    expect(scheduleResponse.ok(), scheduleResponseText).toBe(true);
    const scheduleBody = JSON.parse(scheduleResponseText) as {
      design_run_id?: string | null;
    };
    expect(
      scheduleBody.design_run_id,
      "Documents schedule must point to the rerun created from the revised spec",
    ).toBe(rerunBody.id);
    await expect(
      page.getByRole("button", { name: /Generate all/i }),
      "Generate all must be enabled after the revised spec has a completed design run",
    ).toBeEnabled({ timeout: 30_000 });

    const canvasResponsePromise = page.waitForResponse(
      (response) =>
        apiPath(response.url()) === `/api/v1/projects/${projectId}/canvas-data`,
      { timeout: 60_000 },
    );
    await page.goto(`/projects/${projectId}/canvas`, {
      waitUntil: "domcontentloaded",
    });
    const canvasResponse = await canvasResponsePromise;
    const canvasResponseText = await canvasResponse.text();
    expect(canvasResponse.ok(), canvasResponseText).toBe(true);
    const canvasBody = JSON.parse(canvasResponseText) as {
      run_id?: string | null;
    };
    expect(
      canvasBody.run_id,
      "Canvas must point to the rerun created from the revised spec",
    ).toBe(rerunBody.id);
    await expect(
      page.getByTestId("canvas-viewport-fill"),
      "Canvas viewport must render the revised model in a fitted viewport",
    ).toHaveAttribute("data-fit-ratio", /^(0\.[4-9]|1\.00)/, {
      timeout: 30_000,
    });

    const proof = {
      test_name: "Phase 25: LOD 200-300 parameter Adjust revises the spec",
      project_id: projectId,
      source_spec_id: String(finalTurn.spec_id),
      revised_spec_id: revisedSpecId,
      rerun_design_run_id: rerunBody.id,
      rerun_status: rerunBody.status,
      schedule_design_run_id: scheduleBody.design_run_id,
      canvas_run_id: canvasBody.run_id,
      revise_endpoint: reviseEndpoint,
      revise_endpoint_observed: true,
      rerun_endpoint_observed: true,
      revise_method: "POST",
      revise_status: reviseStatus,
      edited_field_hint: "program.bedroom_count",
      edited_value: "4",
      ui_value_verified: true,
      downstream_canvas_and_documents_verified: true,
      screenshot: "adjust-parameter-revised.png",
      verdict: "PASS",
      collected_at: new Date().toISOString(),
    };
    await writeLiveE2eEvidence(testInfo, "lod-adjust-revise-proof.json", proof);
    console.log(
      `[LOD_ADJUST_PROOF] test_name="${proof.test_name}" ` +
        `revise_endpoint_observed=true endpoint="${reviseEndpoint}" ` +
        `rerun_endpoint_observed=true rerun_design_run_id="${rerunBody.id}" ` +
        `status=${reviseStatus} screenshot="${proof.screenshot}" ` +
        `evidence_file="lod-adjust-revise-proof.json"`,
    );
    expectNoCriticalConsoleErrors(
      consoleErrors,
      page401Account,
      "adjust-parameter-revise",
    );
  });

  // ── Phase 25 Bug #0 — conversation survives a page refresh ──
  // Sends a brief, then reloads (F5). The extracted parameters must still be
  // present afterward (NOT reset to the welcome-only screen). The discriminator
  // is the extracted parameter panel content, which is absent on a fresh load.
  test("Phase 25: brief conversation survives a page refresh (Bug #0)", async ({
    page,
  }, testInfo) => {
    test.setTimeout(240_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);

    const ts = `REFRESH-${Date.now()}`;
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 30_000,
    });
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });

    const projectId = await uiCreateProject(page, ts);

    await sendBriefAndAssert(
      page,
      projectId,
      "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หันหน้าทิศเหนือ อยู่ 4 คน จอดรถ 1 คัน งบ 2.5 ล้าน",
      testInfo,
      "refresh-before",
    );

    // Discriminator: the extracted parameter is visible BEFORE refresh.
    const bodyBefore = await page.locator("body").innerText();
    expect(bodyBefore, "params must render before refresh").toMatch(
      /3\s*ห้องนอน/,
    );
    const snapshotBefore = (await page.evaluate((id) => {
      const raw = window.localStorage.getItem(`scaffold.brief.v1.${id}`);
      return raw ? JSON.parse(raw) : null;
    }, projectId)) as {
      conversationId?: string;
      messages?: unknown[];
      properties?: unknown[];
    } | null;
    expect(
      snapshotBefore?.conversationId,
      "refresh persistence must store conversation id",
    ).toBeTruthy();
    expect(
      snapshotBefore?.messages?.length ?? 0,
      "refresh persistence must store the user/assistant conversation, not welcome-only state",
    ).toBeGreaterThan(1);
    expect(
      snapshotBefore?.properties?.length ?? 0,
      "refresh persistence must store extracted parameters before reload",
    ).toBeGreaterThan(0);

    // ── Refresh (F5) ──
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(page.getByTestId("brief-chat-shell")).toBeVisible({
      timeout: 30_000,
    });
    await page.waitForTimeout(2_000); // allow hydration from localStorage

    // Bug #0: the extracted parameters must survive the refresh. On the broken
    // build this resets to the welcome screen and the parameter is gone.
    const bodyAfter = await page.locator("body").innerText();
    expect(
      bodyAfter,
      "extracted parameters must survive a page refresh (Bug #0)",
    ).toMatch(/3\s*ห้องนอน/);
    const snapshotAfter = (await page.evaluate((id) => {
      const raw = window.localStorage.getItem(`scaffold.brief.v1.${id}`);
      return raw ? JSON.parse(raw) : null;
    }, projectId)) as {
      conversationId?: string;
      messages?: unknown[];
      properties?: unknown[];
    } | null;
    expect(
      snapshotAfter?.conversationId,
      "refresh must preserve the same saved conversation id",
    ).toBe(snapshotBefore?.conversationId);
    expect(
      snapshotAfter?.properties?.length ?? 0,
      "refresh must preserve extracted parameter snapshot",
    ).toBeGreaterThan(0);

    await attachScreenshot(page, testInfo, "refresh-after.png");
    expectNoCriticalConsoleErrors(
      consoleErrors,
      page401Account,
      "session-refresh",
    );
  });

  // 7d. User A/B Isolation Test
  test("account isolation blocks cross-user access to project resources", async ({
    page,
  }, testInfo) => {
    test.setTimeout(180_000); // 3 min
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");

    const userATimestamp = Date.now().toString();
    const userAEmail = SEED_ISO_A_EMAIL;
    const userAPassword = SEED_ISO_A_PASSWORD;
    const userBEmail = `e2e-isolation-b-${userATimestamp}@scaffold-ci.example.com`;
    const userBPassword = "IsolationB!2026";

    let userAProjectId = "";
    let userAAccessToken = "";
    let userASpecId = "";
    let userADesignRunId = "";
    let userAExportId = "";

    // ── UI-driven project creation (no API context bypass) ──
    const isolationProjectCode = `ISOL-A-${userATimestamp}`;
    const isolationProjectName = `User A Isolation Project ${userATimestamp}`;
    {
      // Login through UI as User A — wait for redirect to dashboard (/)
      await page.goto("/login", { waitUntil: "domcontentloaded" });
      await expect(page.locator('input[type="email"]')).toBeVisible({
        timeout: 30_000,
      });
      await page.locator('input[type="email"]').fill(userAEmail);
      await page.locator('input[type="password"]').fill(userAPassword);
      await page.locator('button[type="submit"]').click();
      // Login succeeds when we leave /login and land on dashboard (/)
      await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });

      // Navigate to dashboard and create project via UI
      await page.goto("/", { waitUntil: "domcontentloaded" });
      const createButton = page.getByTestId("dashboard-create-project-button");
      await expect(createButton).toBeVisible({ timeout: 30_000 });
      await createButton.click();
      await expect(page.getByTestId("create-project-form")).toBeVisible({
        timeout: 10_000,
      });
      await page.getByTestId("project-name-input").fill(isolationProjectName);
      await page.getByTestId("project-code-input").fill(isolationProjectCode);

      const projectResponsePromise = page.waitForResponse(
        (response) =>
          response.url().includes("/api/v1/projects") &&
          response.request().method() === "POST",
        { timeout: 30_000 },
      );
      await page.getByTestId("create-project-submit").click();
      const projectResponse = await projectResponsePromise;
      expect(projectResponse.ok(), await projectResponse.text()).toBe(true);
      userAProjectId = ((await projectResponse.json()) as { id: string }).id;
      expect(
        userAProjectId,
        "UI create project must return a project id",
      ).toBeTruthy();

      // After creation, the form navigates to /projects/:id/brief automatically.
      await expect(page).toHaveURL(/\/projects\/[^/]+\/brief$/, {
        timeout: 15_000,
      });
    }

    // ── API-context setup (brief turn, design run, export) — NOT project creation ──
    const apiContextA = await createApiContext(
      LIVE_GENERATION_REQUEST_TIMEOUT_MS,
    );
    try {
      const loginA = await apiContextA.post("/api/v1/auth/login", {
        data: { email: userAEmail, password: userAPassword },
      });
      expect(
        loginA.ok(),
        `Seed isolation account token fetch must succeed: ${loginA.status()} ${await loginA.text()}`,
      ).toBe(true);
      const loginABody = (await loginA.json()) as { access_token: string };
      userAAccessToken = loginABody.access_token;
      const headersA = { Authorization: `Bearer ${userAAccessToken}` };

      const briefResponse = await apiContextA.post(
        `/api/v1/brief/projects/${userAProjectId}/turns`,
        { data: { input: { content: thaiGoldenBrief } }, headers: headersA },
      );
      expect(
        briefResponse.ok(),
        `Brief for isolation: ${await briefResponse.text()}`,
      ).toBe(true);
      const briefBody = (await briefResponse.json()) as { spec_id: string };
      userASpecId = briefBody.spec_id;
      expect(userASpecId, "spec_id must exist after brief turn").toBeTruthy();

      const designRunResponse = await apiContextA.post(
        `/api/v1/projects/${userAProjectId}/design-runs`,
        { data: { spec_id: userASpecId }, headers: headersA },
      );
      expect(
        designRunResponse.ok(),
        `Design run for isolation: ${await designRunResponse.text()}`,
      ).toBe(true);
      const designRunBody = (await designRunResponse.json()) as { id: string };
      userADesignRunId = designRunBody.id;

      const exportResponse = await apiContextA.post(
        `/api/v1/design-runs/${userADesignRunId}/exports/LOAD-SCHEDULE`,
        { headers: headersA },
      );
      expect(
        exportResponse.ok(),
        `Export for isolation: ${await exportResponse.text()}`,
      ).toBe(true);
      const exportBody = (await exportResponse.json()) as { id: string };
      userAExportId = exportBody.id;
    } finally {
      await apiContextA.dispose();
    }
    expect(userAProjectId).toBeTruthy();
    expect(userADesignRunId).toBeTruthy();
    expect(userAExportId).toBeTruthy();

    const apiContextB = await createApiContext();
    let userBAccessToken = "";
    let userBId = "";
    try {
      const registerB = await apiContextB.post("/api/v1/auth/register", {
        data: {
          email: userBEmail,
          password: userBPassword,
          display_name: `User B ${userATimestamp}`,
        },
      });
      if (!registerB.ok()) {
        if (registerB.status() === 429) {
          const retryAfter = registerB.headers()["retry-after"];
          const delay = retryAfter
            ? Math.max(65_000, Number(retryAfter) * 1000)
            : 65_000;
          console.log(
            `[E2E Isolation] User B register 429, waiting ${delay / 1000}s...`,
          );
          await page.waitForTimeout(delay);
          const retryReg = await apiContextB.post("/api/v1/auth/register", {
            data: {
              email: userBEmail,
              password: userBPassword,
              display_name: `User B ${userATimestamp}`,
            },
          });
          expect(
            retryReg.ok(),
            `User B registration retry: ${await retryReg.text()}`,
          ).toBe(true);
        } else {
          expect(
            registerB.ok(),
            `User B registration: ${await registerB.text()}`,
          ).toBe(true);
        }
      }

      const loginB = await apiContextB.post("/api/v1/auth/login", {
        data: { email: userBEmail, password: userBPassword },
      });
      expect(
        loginB.ok(),
        `User B login must succeed: ${loginB.status()} ${await loginB.text()}`,
      ).toBe(true);
      const loginBBody = (await loginB.json()) as { access_token: string };
      userBAccessToken = loginBBody.access_token;
      const headersB = { Authorization: `Bearer ${userBAccessToken}` };

      const meB = await apiContextB.get("/api/v1/me", { headers: headersB });
      expect(meB.ok(), await meB.text()).toBe(true);
      userBId = ((await meB.json()) as { id: string }).id;
    } finally {
      await apiContextB.dispose();
    }
    expect(userBAccessToken).toBeTruthy();

    const probeApiContext = await createApiContext();
    const probeHeaders = { Authorization: `Bearer ${userBAccessToken}` };
    const isolationResults: Record<string, unknown>[] = [];

    async function probeEndpoint(
      method: string,
      url: string,
      expected: number,
    ): Promise<void> {
      let resp: Awaited<ReturnType<typeof probeApiContext.get>>;
      if (method === "GET") {
        resp = await probeApiContext.get(url, { headers: probeHeaders });
      } else if (method === "POST") {
        resp = await probeApiContext.post(url, {
          headers: probeHeaders,
          data: {},
        });
      } else {
        resp = await probeApiContext.get(url, { headers: probeHeaders });
      }
      isolationResults.push({
        endpoint: `${method} ${url}`,
        status: resp.status(),
        expected,
        pass: resp.status() === expected || resp.status() === 403,
      });
      expect(
        [expected, 403].includes(resp.status()),
        `User B accessing ${method} ${url} should return ${expected}/403, got ${resp.status()}`,
      ).toBe(true);
    }

    try {
      await probeEndpoint("GET", `/api/v1/projects/${userAProjectId}`, 404);
      await probeEndpoint(
        "GET",
        `/api/v1/projects/${userAProjectId}/canvas-data`,
        404,
      );
      await probeEndpoint(
        "GET",
        `/api/v1/projects/${userAProjectId}/schedule`,
        404,
      );
      await probeEndpoint(
        "GET",
        `/api/v1/projects/${userAProjectId}/design-runs`,
        404,
      );
      await probeEndpoint(
        "GET",
        `/api/v1/design-runs/${userADesignRunId}`,
        404,
      );
      await probeEndpoint(
        "GET",
        `/api/v1/design-runs/${userADesignRunId}/exports`,
        404,
      );
      await probeEndpoint(
        "GET",
        `/api/v1/exports/${userAExportId}/download`,
        404,
      );
      // Probe 8: GET ZIP package
      await probeEndpoint(
        "GET",
        `/api/v1/projects/${userAProjectId}/packages/owner.zip`,
        404,
      );
    } finally {
      await probeApiContext.dispose();
    }

    await testInfo.attach("isolation-probe-results.json", {
      body: Buffer.from(JSON.stringify(isolationResults, null, 2)),
      contentType: "application/json",
    });
    await attachScreenshot(page, testInfo, "isolation-final-state.png");

    // T2 Level B: data-pollution proof — user A/B probe results with lineage.
    await writeLiveE2eEvidence(testInfo, "data-pollution-level-b-proof.json", {
      proof_type: "live_e2e_level_b",
      scenario_id: "account-isolation-level-b",
      project_id: userAProjectId,
      spec_id: userASpecId,
      design_run_id: userADesignRunId,
      export_id: userAExportId,
      user_a_email: userAEmail,
      user_b_email: userBEmail,
      user_b_id: userBId,
      probe_results: isolationResults,
      all_blocked: isolationResults.every((r) => r.pass === true),
      pass: isolationResults.every((r) => r.pass === true),
      verdict: isolationResults.every((r) => r.pass === true) ? "PASS" : "FAIL",
    });
  });

  // ═══════════════════════════════════════════════════════════════════════
  // Phase 25 — Live Test Hardening (2026-06-01)
  // See src/docs/testing/manual-test/2026-06-01-live-test-hardening-plan.md
  //
  // Five "real tester" cases that target bug *classes*, not single instances:
  //   A. Pure-UI journey that proves the design-run happy path (G1 fixed).
  //   1. Negative / over-resolve controls.
  //   2. Dual-engine drift guard (follow-ups ⊆ unresolved).
  //   3. Answer-ordering permutation matrix.
  //   4. Loop-bound invariant.
  // All gated by runLiveIntegration; none use mocks/page.route.
  // ═══════════════════════════════════════════════════════════════════════

  // ── Shared helpers for the hardening suite ──────────────────────────────
  async function uiLogin(page: Page): Promise<void> {
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.locator('input[type="email"]')).toBeVisible({
      timeout: 30_000,
    });
    await page.locator('input[type="email"]').fill(authEmail);
    await page.locator('input[type="password"]').fill(authPassword);
    await page.locator('button[type="submit"]').click();
    await expect(page.getByText(SEED_LIVE_DISPLAY).first()).toBeVisible({
      timeout: 30_000,
    });
  }

  function mappingHasConcreteValue(
    mapping: Record<string, unknown>,
    pathName: string,
  ): boolean {
    // lookupMappingValue already unwraps {_missing}/{value} wrappers.
    return !valueIsMissing(lookupMappingValue(mapping, pathName));
  }

  // Known field → accumulated-mapping path. Used by the drift/over-resolve guards.
  const HARDENING_FIELD_PATHS: Record<string, string> = {
    plot_width: "site.plot_width_m",
    plot_depth: "site.plot_depth_m",
    land_area_sqw: "site.land_area_sqw",
    north_direction: "site.north_direction",
    road_orientation: "site.road_orientation",
    budget_range: "program.budget_million_thb",
  };

  // Known field → Thai/EN keyword that a follow-up question would use to ask it.
  // IMPORTANT: patterns must be specific enough to avoid cross-field false positives.
  // `road_orientation` template uses "ถนนอยู่ทิศ" — must not match `north_direction`.
  // `north_direction` template uses "ทิศเหนือจริง" — must not match `road_orientation`.
  // `land_area_sqw` template uses "ตารางวา" — "ที่ดิน" is too broad (shared by plot_width/depth).
  // `plot_width` template uses "หน้ากว้าง" — distinct from "ลึก" and "ตารางวา".
  const HARDENING_FIELD_KEYWORDS: { field: string; pattern: RegExp }[] = [
    { field: "plot_width", pattern: /หน้ากว้าง|plot\s*width/i },
    { field: "plot_depth", pattern: /ลึก|plot\s*depth/i },
    {
      field: "land_area_sqw",
      pattern: /ตารางวา|ตร\.?\s*ว|land\s*area/i,
    },
    {
      field: "north_direction",
      pattern: /ทิศเหนือจริง|เหนือจริง|north\s*direction/i,
    },
    {
      field: "road_orientation",
      pattern: /ถนนอยู่ทิศ|road\s*orientation/i,
    },
    { field: "budget_range", pattern: /งบ|budget|ล้าน/i },
    { field: "engineer_default_confirmation", pattern: /engineer|วิศวกร/i },
  ];

  /**
   * Guards the A1/A2 "two unresolved engines drift" class
   * (manual-test bugs.md:462-465) with three invariants:
   *   1. A field listed as unresolved must NOT already hold a concrete value.
   *   2. Follow-up questions are asked only when something is unresolved.
   *   3. Any field a follow-up asks about must be present in `unresolved`.
   */
  function expectNoEngineDrift(body: BriefTurnBody, label: string): void {
    const unresolved = normalizeBriefList(body.unresolved);

    for (const [field, pathName] of Object.entries(HARDENING_FIELD_PATHS)) {
      if (unresolved.has(normalizeBriefFieldName(field))) {
        expect(
          mappingHasConcreteValue(body.mapping, pathName),
          `${label}: drift — '${field}' is unresolved yet mapping.${pathName} already has a value`,
        ).toBe(false);
      }
    }

    const followUps = body.follow_up_questions ?? [];
    if (followUps.length > 0) {
      expect(
        (body.unresolved ?? []).length,
        `${label}: drift — follow-up questions asked while unresolved is empty`,
      ).toBeGreaterThan(0);
    }

    for (const question of followUps) {
      for (const { field, pattern } of HARDENING_FIELD_KEYWORDS) {
        if (pattern.test(question)) {
          expect(
            unresolved.has(normalizeBriefFieldName(field)),
            `${label}: drift — follow-up asks '${field}' but it is not in unresolved. q="${question}"`,
          ).toBe(true);
        }
      }
    }
  }

  function normalizeFollowUpSignature(questions: string[] | undefined): string {
    return (questions ?? [])
      .map((q) => q.trim().toLowerCase().replace(/\s+/g, " "))
      .sort()
      .join(" | ");
  }

  // ── Case A — Pure-UI design-run happy path (G1 fixed) ────────────────────
  // A real tester driving ONLY the UI (zero API-context bypass) must be able to
  // submit a brief, generate a spec, click the real "Run design model" action,
  // and reach Canvas/Documents with the same non-null design_run_id.
  test("Phase 25: pure-UI journey runs design model and unlocks documents (G1)", async ({
    page,
  }, testInfo) => {
    test.setTimeout(600_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);
    let projectId = "";

    try {
      await uiLogin(page);
      projectId = await uiCreateProject(page, `G1RUN-${Date.now()}`);

      // Full golden brief — driven entirely through the brief input/send control.
      const brief = await sendBriefAndAssert(
        page,
        projectId,
        thaiGoldenBrief,
        testInfo,
        "pureui-brief",
      );
      expect(
        brief.spec_generated,
        "golden brief must generate a spec via the UI",
      ).toBe(true);
      await expect(page.getByText("LOD 200-300 Draft")).toBeVisible({
        timeout: 15_000,
      });

      // Engineer Review action — still UI-only. It must navigate and render the
      // real review payload, not behave as an enabled no-op.
      const engineerReviewResponsePromise = page.waitForResponse(
        (r) =>
          apiPath(r.url()) ===
            `/api/v1/projects/${projectId}/engineer/review` &&
          r.request().method() === "GET",
        { timeout: 60_000 },
      );
      await page.getByTestId("brief-engineer-review-button").click();
      await expect(page).toHaveURL(
        new RegExp(`/projects/${projectId}/engineer/review`),
        { timeout: 30_000 },
      );
      const engineerReviewResponse = await engineerReviewResponsePromise;
      expect(
        engineerReviewResponse.ok(),
        await engineerReviewResponse.text(),
      ).toBe(true);
      const engineerReviewBody = (await engineerReviewResponse.json()) as {
        project_id: string;
        spec_id: string;
        discipline_status: unknown[];
        engineer_only_props: unknown[];
        signoff_history: unknown[];
      };
      expect(engineerReviewBody.project_id).toBe(projectId);
      expect(engineerReviewBody.spec_id).toBe(brief.spec_id);
      expect(engineerReviewBody.discipline_status.length).toBeGreaterThan(0);
      await expect(page.getByTestId("engineer-review-page")).toBeVisible({
        timeout: 30_000,
      });
      await expect(
        page.getByTestId("engineer-review-discipline-row").first(),
      ).toBeVisible({
        timeout: 30_000,
      });
      await expect(
        page.getByTestId("engineer-review-owner-readonly-notice"),
        "owner/non-engineer must see read-only review status, not active signoff controls",
      ).toBeVisible({ timeout: 30_000 });
      await expect(page.getByTestId("engineer-review-submit")).toHaveCount(0);
      await attachScreenshot(
        page,
        testInfo,
        "engineer-review-owner-readonly.png",
      );

      await page.goto(`/projects/${projectId}/brief`, {
        waitUntil: "domcontentloaded",
      });
      await expect(
        page.getByTestId("brief-run-design-model-button"),
      ).toBeVisible({
        timeout: 30_000,
      });

      // Run the real model action from the Brief UI — no API context bypass.
      const runButton = page.getByTestId("brief-run-design-model-button");
      await expect(runButton).toBeVisible({ timeout: 15_000 });
      await expect(runButton).toBeEnabled();

      const designRunRequestPromise = page.waitForRequest(
        (r) =>
          apiPath(r.url()) === `/api/v1/projects/${projectId}/design-runs` &&
          r.method() === "POST",
        { timeout: 120_000 },
      );
      const designRunResponsePromise = page.waitForResponse(
        (r) =>
          apiPath(r.url()) === `/api/v1/projects/${projectId}/design-runs` &&
          r.request().method() === "POST",
        { timeout: 120_000 },
      );
      const canvasResponsePromise = page.waitForResponse(
        (r) => apiPath(r.url()) === `/api/v1/projects/${projectId}/canvas-data`,
        { timeout: 120_000 },
      );
      await runButton.click();
      const designRunRequest = await designRunRequestPromise;
      const designRunRequestBody = JSON.parse(
        designRunRequest.postData() ?? "{}",
      ) as { spec_id: string; [k: string]: unknown };
      expect(
        designRunRequestBody.spec_id,
        "G1 happy path: design run request must carry spec_id from the generated brief spec",
      ).toBe(brief.spec_id);
      const designRunResponse = await designRunResponsePromise;
      expect(designRunResponse.ok(), await designRunResponse.text()).toBe(true);
      const designRunBody = (await designRunResponse.json()) as {
        id: string;
        status: string;
      };
      expect(
        designRunBody.id,
        "design run response must include id",
      ).toBeTruthy();
      expect(
        designRunBody.status,
        "design run must complete successfully",
      ).toBe("completed");
      await expect(page).toHaveURL(
        new RegExp(`/projects/${projectId}/canvas`),
        {
          timeout: 120_000,
        },
      );
      const canvasResponse = await canvasResponsePromise;
      expect(canvasResponse.ok(), await canvasResponse.text()).toBe(true);
      const canvasBody = (await canvasResponse.json()) as {
        floors: CanvasFloorGeometry[];
        run_id: string | null;
      };
      expect(
        canvasBody.run_id,
        "G1 happy path: canvas-data must use the design run created from the Brief UI",
      ).toBe(designRunBody.id);
      expectNoCanvasRoomOverlap(canvasBody.floors);
      expectSourceDrivenArchitecturalGeometry(
        canvasBody.floors,
        String(brief.spec_id),
        designRunBody.id,
      );
      await attachScreenshot(page, testInfo, "pureui-canvas-design-run.png");

      // Documents — navigate via the app and prove same run unlocks generation.
      const scheduleResponsePromise = page.waitForResponse(
        (r) => apiPath(r.url()) === `/api/v1/projects/${projectId}/schedule`,
        { timeout: 60_000 },
      );
      await page.goto(`/projects/${projectId}/documents`, {
        waitUntil: "domcontentloaded",
      });
      const scheduleResponse = await scheduleResponsePromise;
      expect(scheduleResponse.ok(), await scheduleResponse.text()).toBe(true);
      const scheduleBody = (await scheduleResponse.json()) as {
        design_run_id: string | null;
      };
      expect(
        scheduleBody.design_run_id,
        "G1 happy path: schedule must expose same design_run_id",
      ).toBe(designRunBody.id);

      await expect(page.getByTestId("documents-browser")).toBeVisible({
        timeout: 30_000,
      });
      await expect(
        page.getByRole("button", { name: /Generate all/i }),
        "G1 happy path: documents Generate all must be enabled after UI-created design run",
      ).toBeEnabled();

      const generateAllStartTime = Date.now();
      const generateAllResponsePromise = page.waitForResponse(
        (r) =>
          apiPath(r.url()) ===
            `/api/v1/design-runs/${designRunBody.id}/exports` &&
          r.request().method() === "POST",
        { timeout: 120_000 },
      );
      const documentsTransitionPromise =
        waitForCanonicalExportsViaDocumentsPage(page, designRunBody.id);
      await page.getByRole("button", { name: /Generate all/i }).click();
      const generateAllResponse = await generateAllResponsePromise;
      const generateAllElapsed = Date.now() - generateAllStartTime;
      expect(generateAllResponse.ok(), await generateAllResponse.text()).toBe(
        true,
      );
      // Assert Generate all accepted: document_count equals canonical set length
      const generateAllBody = (await generateAllResponse.json()) as {
        document_count?: number;
      };
      expect(
        generateAllBody.document_count,
        "G1 happy path: Generate all response must include document_count",
      ).toBeDefined();
      expect(
        generateAllBody.document_count,
        "G1 happy path: Generate all must accept the full canonical document set",
      ).toBe(CANONICAL_DOCUMENT_CODES.length);

      const uiExports = await documentsTransitionPromise;
      const exportByCode = new Map<CanonicalDocumentCode, ExportBody>();
      for (const entry of uiExports) {
        const code = exportCode(entry);
        if (isCanonicalDocumentCode(code)) {
          exportByCode.set(code, entry);
        }
      }
      expect(
        exportByCode.size,
        "Documents page must expose one UI-facing export for every canonical document",
      ).toBe(CANONICAL_DOCUMENT_CODES.length);

      const artifactProofs: (Awaited<
        ReturnType<typeof expectCanonicalArtifactParses>
      > & {
        browser_download_filename: string;
        ui_preview_content_length: number;
      })[] = [];
      for (const code of CANONICAL_DOCUMENT_CODES) {
        const entry = exportByCode.get(code);
        expect(
          entry?.id,
          `${code} must have a UI-facing export id`,
        ).toBeTruthy();

        const card = page
          .getByTestId("document-card")
          .filter({ hasText: code });
        await expect(
          card,
          `${code} card must render in Documents UI`,
        ).toBeVisible({ timeout: 30_000 });
        await expect(
          card.locator(".status-badge"),
          `${code} card must be live after Generate all`,
        ).toContainText("live", { timeout: 30_000 });

        const previewButton = card.getByRole("button", { name: "Preview" });
        await expect(
          previewButton,
          `${code} must expose Preview after Generate all`,
        ).toBeVisible({ timeout: 30_000 });

        const downloadResponsePromise = page.waitForResponse(
          (response) =>
            apiPath(response.url()) === `/api/v1/exports/${entry!.id}/download`,
          { timeout: 120_000 },
        );
        await previewButton.scrollIntoViewIfNeeded();
        await previewButton.click();
        const downloadResponse = await downloadResponsePromise;
        const downloadResponseText = downloadResponse.ok()
          ? ""
          : await downloadResponse.text();
        expect(
          downloadResponse.ok(),
          `${code} UI Preview download must succeed: ${downloadResponseText}`,
        ).toBe(true);
        const uiPreviewContentLength = Number(
          downloadResponse.headers()["content-length"] ?? "0",
        );
        expect(
          uiPreviewContentLength,
          `${code} UI Preview response must advertise non-trivial content`,
        ).toBeGreaterThan(100);
        const previewBytes = await readBoundPreviewBlob(page, entry!.id);
        expect(
          previewBytes.length,
          `${code} exact UI Preview response must contain non-trivial bytes`,
        ).toBeGreaterThan(100);
        const dialog = page.getByRole("dialog");
        const browserDownloadPromise = page.waitForEvent("download", {
          timeout: 120_000,
        });
        await dialog.getByRole("button", { name: /^Download / }).click();
        const browserDownload = await browserDownloadPromise;
        const browserFilename = browserDownload.suggestedFilename();
        const previewFilename = await dialog.getAttribute(
          "data-preview-filename",
        );
        expect(
          browserFilename,
          `${code} browser download must expose a concrete filename`,
        ).toMatch(/\.[A-Za-z0-9]+$/);
        expect(
          previewFilename,
          `${code} Preview and browser Download must expose the same canonical filename`,
        ).toBe(browserFilename);
        await expect(
          dialog.getByRole("button", {
            name: `Download ${browserFilename}`,
          }),
        ).toBeVisible();
        const browserDownloadPath = testInfo.outputPath(
          `${code}-${entry!.id}-${browserFilename}`,
        );
        await browserDownload.saveAs(browserDownloadPath);
        const downloadBytes = await fs.readFile(browserDownloadPath);
        expect(
          sha256Hex(downloadBytes),
          `${code} Preview Blob and browser Download must be the same export bytes`,
        ).toBe(sha256Hex(previewBytes));
        const proof = await expectCanonicalArtifactParses(
          code,
          downloadBytes,
          testInfo,
          {
            designRunId: designRunBody.id,
            projectId,
            specId: String(brief.spec_id),
          },
        );
        if (code === "FLR-PLAN-DXF") {
          const canvasDxfGeometryProof = expectDxfArchitectureMatchesCanvas(
            downloadBytes,
            canvasBody.floors,
          );
          await writeLiveE2eEvidence(
            testInfo,
            "pure-ui-canvas-dxf-architecture-oracle.json",
            {
              project_id: projectId,
              spec_id: brief.spec_id,
              design_run_id: designRunBody.id,
              export_id: entry!.id,
              preview_sha256: sha256Hex(previewBytes),
              browser_download_sha256: sha256Hex(downloadBytes),
              ui_generated: true,
              ui_previewed: true,
              ui_downloaded: true,
              ...canvasDxfGeometryProof,
            },
          );
        }
        artifactProofs.push({
          ...proof,
          browser_download_filename: browserFilename,
          ui_preview_content_length: uiPreviewContentLength,
        });

        await expect(dialog).toBeVisible({
          timeout: 30_000,
        });
        await expect(
          page.getByText("This file could not be opened"),
          `${code} preview modal must not show stale/missing-file error`,
        ).toHaveCount(0);
        await dialog.getByRole("button", { name: "Close" }).click();
        await expect(page.getByRole("dialog")).toHaveCount(0);
      }

      await attachScreenshot(
        page,
        testInfo,
        "pureui-documents-generate-all.png",
      );

      await writeLiveE2eEvidence(
        testInfo,
        "pure-ui-design-run-happy-path-proof.json",
        {
          scenario_id: "pure-ui-design-run-happy-path",
          project_id: projectId,
          spec_id: brief.spec_id,
          spec_generated_via_ui: brief.spec_generated,
          engineer_review_endpoint_observed: true,
          engineer_review_endpoint: `/api/v1/projects/${projectId}/engineer/review`,
          engineer_review_discipline_count:
            engineerReviewBody.discipline_status.length,
          engineer_review_owner_readonly_verified: true,
          design_run_endpoint_observed: true,
          design_run_endpoint: `/api/v1/projects/${projectId}/design-runs`,
          design_run_request_spec_id: designRunRequestBody.spec_id,
          design_run_id: designRunBody.id,
          design_run_status: designRunBody.status,
          canvas_run_id: canvasBody.run_id,
          schedule_design_run_id: scheduleBody.design_run_id,
          documents_generate_all_enabled: true,
          documents_generate_all_endpoint_observed: true,
          documents_generate_all_endpoint: `/api/v1/design-runs/${designRunBody.id}/exports`,
          // UI pipeline timing — elapsed from Generate all click to response
          generate_all_ui_elapsed_ms: generateAllElapsed,
          generate_all_accepted_document_count: generateAllBody.document_count,
          canonical_document_set_length: CANONICAL_DOCUMENT_CODES.length,
          canonical_documents_all_live: true,
          ui_downloads_parsed: true,
          ui_downloaded_document_count: artifactProofs.length,
          ui_downloaded_document_codes: artifactProofs.map(
            (proof) => proof.document_code,
          ),
          artifact_proofs: artifactProofs,
          console_errors_observed: consoleErrors.length,
          verdict: "PASS",
          collected_at: new Date().toISOString(),
        },
      );
      expectNoCriticalConsoleErrors(
        consoleErrors,
        page401Account,
        "g1-happy-path",
      );
    } finally {
      await archiveLiveTestProject(
        projectId,
        testInfo,
        "pure-ui-full-documents-journey",
      );
    }
  });

  // ── Case 1 — Negative / over-resolve controls ───────────────────────────
  // Every existing brief test proves "answered → clears". These prove the
  // inverse: "not answered / ambiguous → must NOT clear or invent". Guards the
  // mirror image of Bug #1/#3.
  test("Phase 25: negative controls — over-resolution is rejected", async ({
    page,
  }, testInfo) => {
    test.setTimeout(300_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);
    await uiLogin(page);

    // Scenario 1: a bare "ใช่" as the FIRST message (no engineer context, no
    // pending correction) must NOT acknowledge engineer defaults.
    const p1 = await uiCreateProject(page, `NEG1-${Date.now()}`);
    const s1 = await sendBriefAndAssert(
      page,
      p1,
      "ใช่",
      testInfo,
      "neg-bare-yes",
    );
    expect(
      lookupMappingValue(s1.mapping, "engineering.engineer_ack"),
      "bare 'ใช่' with no engineer context must NOT acknowledge engineer defaults",
    ).not.toBe(true);

    // Scenario 1B: a bare "ใช่" after a partial brief with multiple open
    // questions must not guess that the user meant engineer confirmation.
    const p1b = await uiCreateProject(page, `NEG1B-${Date.now()}`);
    await sendBriefAndAssert(
      page,
      p1b,
      "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah",
      testInfo,
      "neg-partial-before-bare-yes",
      {
        expectedUnresolvedFields: [
          "plot_width",
          "plot_depth",
          "engineer_default_confirmation",
        ],
        requireFollowUpEvidence: true,
      },
    );
    const s1b = await sendBriefAndAssert(
      page,
      p1b,
      "\u0e43\u0e0a\u0e48",
      testInfo,
      "neg-partial-bare-yes",
      {
        expectedUnresolvedFields: [
          "plot_width",
          "plot_depth",
          "engineer_default_confirmation",
        ],
        requireFollowUpEvidence: true,
      },
    );
    expect(
      lookupMappingValue(s1b.mapping, "engineering.engineer_ack"),
      "bare yes with multiple unresolved fields must not acknowledge engineer defaults",
    ).not.toBe(true);
    expect(
      lookupMappingValue(
        s1b.mapping,
        "engineering.engineer_confirmation_status",
      ),
      "bare yes with multiple unresolved fields must not set an engineer decision",
    ).toBeNull();
    expect(s1b.response_text).toContain(
      "\u0e2b\u0e25\u0e32\u0e22\u0e02\u0e49\u0e2d\u0e21\u0e39\u0e25",
    );

    // Scenario 2: an ambiguous answer must keep the targeted field unresolved
    // and must not invent a value.
    const p2 = await uiCreateProject(page, `NEG2-${Date.now()}`);
    await sendBriefAndAssert(
      page,
      p2,
      "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ",
      testInfo,
      "neg-partial",
      { expectedUnresolvedFields: ["land_area_sqw"] },
    );
    const s2 = await sendBriefAndAssert(
      page,
      p2,
      "เรื่องที่ดิน ยังไม่แน่ใจ ขอคิดดูก่อน",
      testInfo,
      "neg-ambiguous",
    );
    expect(
      normalizeBriefList(s2.unresolved).has("land_area_sqw"),
      "ambiguous answer must NOT resolve land_area_sqw",
    ).toBe(true);
    expect(
      valueIsMissing(lookupMappingValue(s2.mapping, "site.land_area_sqw")),
      "ambiguous answer must NOT invent a land-area value",
    ).toBe(true);

    expectNoCriticalConsoleErrors(
      consoleErrors,
      page401Account,
      "negative-controls",
    );
  });

  // ── Case 2 — Dual-engine drift guard ────────────────────────────────────
  // After every turn, follow-up questions and `unresolved` must agree. Guards
  // root cause A1/A2 as a class with one invariant instead of per-field checks.
  test("Phase 25: no drift between unresolved engine and follow-up questions", async ({
    page,
  }, testInfo) => {
    test.setTimeout(300_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);
    await uiLogin(page);
    const projectId = await uiCreateProject(page, `DRIFT-${Date.now()}`);

    const t1 = await sendBriefAndAssert(
      page,
      projectId,
      "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ",
      testInfo,
      "drift-t1",
    );
    expectNoEngineDrift(t1, "drift-t1");

    const t2 = await sendBriefAndAssert(
      page,
      projectId,
      "ที่ดิน 50 ตร.ว.",
      testInfo,
      "drift-t2",
    );
    expectNoEngineDrift(t2, "drift-t2");

    const t3 = await sendBriefAndAssert(
      page,
      projectId,
      "หน้ากว้าง 12 ม. ลึก 16 ม. ทิศเหนือตรงกับหน้าบ้าน",
      testInfo,
      "drift-t3",
    );
    expectNoEngineDrift(t3, "drift-t3");

    expectNoCriticalConsoleErrors(
      consoleErrors,
      page401Account,
      "engine-drift",
    );
  });

  // ── Case 3 — Answer-ordering permutation matrix ─────────────────────────
  // The same 4 answers, delivered in different shapes, must converge to the
  // same spec. Bug #1 was order-dependent (bugs.md:62-67); convergence must be
  // order-invariant. Each ordering is its own test() to respect the per-test
  // timeout budget. Base brief omits land area so explicit plot dims don't
  // fight an assumed-from-area value — keeps the matrix focused on merge order.
  const HARDENING_ANSWER_ORDERINGS: { label: string; turns: string[] }[] = [
    {
      label: "all-at-once",
      turns: [
        "ที่ดิน 50 ตร.ว. หน้ากว้าง 12 ม. ลึก 16 ม. ทิศเหนือตรงกับหน้าบ้าน ให้ engineer ยืนยันทีหลัง",
      ],
    },
    {
      label: "one-per-turn",
      turns: [
        "ที่ดิน 50 ตร.ว.",
        "หน้ากว้าง 12 ม.",
        "ลึก 16 ม.",
        "ทิศเหนือตรงกับหน้าบ้าน ให้ engineer ยืนยันทีหลัง",
      ],
    },
    {
      label: "two-plus-two",
      turns: [
        "ที่ดิน 50 ตร.ว. หน้ากว้าง 12 ม.",
        "ลึก 16 ม. ทิศเหนือตรงกับหน้าบ้าน ให้ engineer ยืนยันทีหลัง",
      ],
    },
  ];

  for (const ordering of HARDENING_ANSWER_ORDERINGS) {
    test(`Phase 25: answer-ordering [${ordering.label}] converges to the same spec`, async ({
      page,
    }, testInfo) => {
      test.setTimeout(360_000);
      test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
      const { consoleErrors, page401Account } = setupConsoleCapture(page);
      await uiLogin(page);
      const projectId = await uiCreateProject(
        page,
        `ORD-${ordering.label}-${Date.now()}`,
      );

      const bodies: BriefTurnBody[] = [];
      bodies.push(
        await sendBriefAndAssert(
          page,
          projectId,
          "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ อยู่ 4 คน จอดรถ 1 คัน งบ 2.5 ล้าน",
          testInfo,
          `ord-${ordering.label}-base`,
        ),
      );
      for (const [i, turn] of ordering.turns.entries()) {
        bodies.push(
          await sendBriefAndAssert(
            page,
            projectId,
            turn,
            testInfo,
            `ord-${ordering.label}-ans${i}`,
          ),
        );
      }
      // Defensive confirm — applies any pending correction, no-ops otherwise.
      const final = await sendBriefAndAssert(
        page,
        projectId,
        "ใช่",
        testInfo,
        `ord-${ordering.label}-confirm`,
      );
      bodies.push(final);

      expect(
        bodies.some((b) => b.spec_generated),
        `ordering [${ordering.label}] must converge to a generated spec`,
      ).toBe(true);
      expectNumericMapping(final.mapping, "site.plot_width_m", 12);
      expectNumericMapping(final.mapping, "site.plot_depth_m", 16);
      expectNumericMapping(final.mapping, "site.land_area_sqw", 50);
      expect(normalizeBriefList(final.unresolved).has("plot_width")).toBe(
        false,
      );
      expect(normalizeBriefList(final.unresolved).has("plot_depth")).toBe(
        false,
      );
      expectFollowUpsDoNotMention(
        final,
        [/หน้ากว้าง/i, /plot\s*width/i, /plot\s*depth/i],
        `ordering-${ordering.label}`,
      );

      expectNoCriticalConsoleErrors(
        consoleErrors,
        page401Account,
        `ordering-${ordering.label}`,
      );
    });
  }

  // ── Case 4 — Loop-bound invariant ───────────────────────────────────────
  // Generalizes the hardcoded anti-loop check (:2090) to ANY future loop: track
  // a normalized signature of each turn's follow-ups; fail if the same set
  // recurs 3+ times, or if the brief does not converge within MAX_TURNS.
  test("Phase 25: brief converges without a follow-up loop (loop-bound invariant)", async ({
    page,
  }, testInfo) => {
    test.setTimeout(360_000);
    test.skip(!runLiveIntegration, "Set SCAFFOLD_LIVE_E2E=1 to run.");
    const { consoleErrors, page401Account } = setupConsoleCapture(page);
    await uiLogin(page);
    const projectId = await uiCreateProject(page, `LOOP-${Date.now()}`);

    const MAX_TURNS = 5;
    // Replays the manual-bug shape: brief → explicit dims (historically looped)
    // → confirmations. A correct build converges; a regressed build re-asks the
    // same question set each turn.
    const drive = [
      "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. อยู่ 4 คน จอดรถ 1 คัน งบ 2.5 ล้าน",
      "หน้ากว้าง 12 ม. ลึก 16 ม. ทิศเหนือตรงกับหน้าบ้าน ให้ engineer ยืนยันทีหลัง",
      "ใช่",
      "ใช่",
      "ใช่",
    ];
    const signatures: string[] = [];
    let convergedInTurns = -1;
    for (let i = 0; i < MAX_TURNS; i++) {
      const body = await sendBriefAndAssert(
        page,
        projectId,
        drive[i] ?? "ใช่",
        testInfo,
        `loop-t${i}`,
      );
      const sig = normalizeFollowUpSignature(body.follow_up_questions);
      if (sig) signatures.push(sig);
      if (body.spec_generated && convergedInTurns < 0) {
        convergedInTurns = i + 1;
        break;
      }
    }

    const counts = new Map<string, number>();
    for (const sig of signatures) counts.set(sig, (counts.get(sig) ?? 0) + 1);
    let loopDetected = false;
    let loopSig = "";
    for (const [sig, n] of counts) {
      if (n >= 3) {
        loopDetected = true;
        loopSig = sig;
      }
    }

    await writeLiveE2eEvidence(testInfo, "brief-loop-bound-proof.json", {
      scenario_id: "manual-2026-05-30-loop-bound",
      project_id: projectId,
      converged_in_turns: convergedInTurns,
      max_turns: MAX_TURNS,
      follow_up_signatures: signatures,
      loop_detected: loopDetected,
      verdict: !loopDetected && convergedInTurns > 0 ? "PASS" : "FAIL",
      collected_at: new Date().toISOString(),
    });

    expect(
      loopDetected,
      `follow-up loop detected (same question set >=3x): "${loopSig}"`,
    ).toBe(false);
    expect(
      convergedInTurns,
      `brief must converge to a spec within ${MAX_TURNS} turns`,
    ).toBeGreaterThan(0);
    expectNoCriticalConsoleErrors(consoleErrors, page401Account, "loop-bound");
  });
});
