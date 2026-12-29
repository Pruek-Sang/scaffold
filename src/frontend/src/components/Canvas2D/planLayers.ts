import { apiRequest } from "../../services/scaffoldApi";
import { invalidRoutes, type Scene } from "../Viewer3D/scene";
import type { FloorLayoutDTO } from "./types";

type XY = [number, number];
type Point = readonly [number, number, number | null];

/** Everything that can be switched on or off on the 2D plan. */
export type LayerId =
  | "rooms"
  | "walls"
  | "openings"
  | "stairs"
  | "furniture"
  | "lights"
  | "switches"
  | "outlets"
  | "equipment"
  | "conduits"
  | "circuits"
  | "fixtures"
  | "supply"
  | "drain"
  | "soil"
  | "vent"
  | "site"
  | "cooling"
  | "communication"
  | "pipeMarks"
  | "axes"
  | "columns"
  | "beams"
  | "footings"
  | "labels"
  | "dimensions"
  | "grid";

export interface LayerGroup {
  id: string;
  label: string;
  layers: { id: LayerId; label: string; ink?: string }[];
}

export const LAYER_GROUPS: LayerGroup[] = [
  {
    id: "architecture",
    label: "สถาปัตยกรรม",
    layers: [
      { id: "rooms", label: "ห้องและพื้นที่" },
      { id: "walls", label: "ผนัง" },
      { id: "openings", label: "ประตู หน้าต่าง และช่องเปิด" },
      { id: "stairs", label: "บันได" },
      { id: "furniture", label: "เฟอร์นิเจอร์แนะนำ" },
    ],
  },
  {
    id: "electrical",
    label: "ไฟฟ้าและแสงสว่าง",
    layers: [
      { id: "lights", label: "ดวงโคม", ink: "#B45309" },
      { id: "switches", label: "สวิตช์", ink: "#7C3AED" },
      { id: "outlets", label: "เต้ารับ", ink: "#BE123C" },
      { id: "equipment", label: "ตู้ไฟและเครื่องใช้ไฟฟ้า", ink: "#374151" },
      { id: "conduits", label: "แนวท่อร้อยสายไฟ", ink: "#A21CAF" },
      { id: "circuits", label: "ป้ายวงจร" },
      {
        id: "communication",
        label: "เน็ต ทีวี WiFi และกล้อง",
        ink: "#0B6E99",
      },
    ],
  },
  {
    id: "sanitary",
    label: "สุขาภิบาล",
    layers: [
      { id: "fixtures", label: "สุขภัณฑ์", ink: "#34434D" },
      { id: "supply", label: "ท่อน้ำดี", ink: "#147EE6" },
      { id: "drain", label: "ท่อน้ำทิ้ง", ink: "#00896B" },
      { id: "soil", label: "ท่อน้ำโสโครก", ink: "#7C4A2D" },
      { id: "vent", label: "ท่ออากาศ", ink: "#C0692F" },
      { id: "site", label: "ท่อนอกบ้าน (ร่าง)", ink: "#0F766E" },
      { id: "pipeMarks", label: "รหัสท่อ" },
    ],
  },
  {
    id: "mechanical",
    label: "ปรับอากาศ",
    layers: [{ id: "cooling", label: "คอยล์ร้อนและท่อแอร์", ink: "#6D28D9" }],
  },
  {
    id: "structure",
    label: "โครงสร้าง",
    layers: [
      { id: "axes", label: "แนวแกนเสา", ink: "#64748B" },
      { id: "columns", label: "เสา", ink: "#1F2937" },
      { id: "beams", label: "คาน", ink: "#C2410C" },
      { id: "footings", label: "ฐานราก", ink: "#4D7C0F" },
    ],
  },
  {
    id: "aids",
    label: "ตัวช่วยอ่านผัง",
    layers: [
      { id: "labels", label: "ชื่อห้องและพื้นที่" },
      { id: "dimensions", label: "ระยะของห้องที่เลือก" },
      { id: "grid", label: "เส้นตาราง 1 ม." },
    ],
  },
];

const layerRows = LAYER_GROUPS.flatMap((group) => group.layers);

export const LAYER_INK = Object.fromEntries(
  layerRows.flatMap(({ id, ink }) => (ink ? [[id, ink]] : [])),
) as Partial<Record<LayerId, string>>;

/** Line patterns, so that a route can be read without its colour. */
export const LAYER_DASH: Partial<Record<LayerId, number[]>> = {
  drain: [14, 3],
  soil: [9, 3, 2, 3],
  vent: [3, 3],
  site: [18, 5],
  cooling: [10, 3, 2, 3],
  communication: [2, 3],
  conduits: [6, 3],
  axes: [16, 4, 2, 4],
  beams: [7, 3],
  footings: [4, 3],
};

export const DEFAULT_LAYERS: ReadonlySet<LayerId> = new Set<LayerId>([
  "rooms",
  "walls",
  "openings",
  "stairs",
  "furniture",
  "fixtures",
  "labels",
  "dimensions",
  "grid",
]);

/** The pipes that the blueprint button switches on. */
export const PIPE_LAYERS = ["supply", "drain", "soil", "vent"] as const;
type PipeLayer = (typeof PIPE_LAYERS)[number];

/** Layers drawn from the systems of the run, which load only when one is on. */
export const SYSTEM_LAYERS = [
  "lights",
  "switches",
  "outlets",
  "equipment",
  "conduits",
  "circuits",
  ...PIPE_LAYERS,
  "site",
  "cooling",
  "communication",
  "pipeMarks",
  "axes",
  "columns",
  "beams",
  "footings",
] as const satisfies LayerId[];

export const needsSystems = (visible: ReadonlySet<LayerId>) =>
  SYSTEM_LAYERS.some((id) => visible.has(id));

/** The systems of one run on plan, without the 3D surfaces. */
export type PlanModel = Pick<
  Scene,
  | "units"
  | "project_id"
  | "lineage"
  | "storeys"
  | "walls"
  | "foundations"
  | "layers"
> & {
  schema: string;
  grids: {
    id: string;
    axis_label: string;
    axis_direction: string;
    position_m: number;
  }[];
  columns: {
    id: string;
    label: string;
    floor_id: string;
    x_m: number;
    y_m: number;
    width_m: number;
    depth_m: number;
  }[];
  beams: {
    id: string;
    code: string;
    floor_id: string;
    start_m: XY;
    end_m: XY;
    width_m: number;
  }[];
};

const finite = (...values: unknown[]) => values.every(Number.isFinite);

export function validatePlan(plan: PlanModel, project: string, run: string) {
  const { layers } = plan;
  const floors = new Set(plan.storeys.map((storey) => storey.id));
  const devices = [...layers.lighting, ...layers.power];
  const pipes = [...layers.xyz, ...layers.xy];
  if (
    plan.schema !== "scaffold.bim_plan/1" ||
    plan.units !== "m" ||
    plan.project_id !== project ||
    plan.lineage.design_run_id !== run ||
    !floors.size ||
    invalidRoutes(plan) ||
    [...devices, ...pipes, ...plan.columns, ...plan.beams].some(
      (row) => !row.id || !floors.has(row.floor_id),
    ) ||
    [...devices, ...plan.columns].some((row) => !finite(row.x_m, row.y_m)) ||
    pipes.some((pipe) => pipe.points.some(([x, y]) => !finite(x, y))) ||
    plan.columns.some((row) => !finite(row.width_m, row.depth_m)) ||
    plan.beams.some((row) => !finite(...row.start_m, ...row.end_m)) ||
    plan.foundations.some(
      (row) => !finite(...row.center_m, row.width_m, row.length_m),
    ) ||
    plan.grids.some((axis) => !finite(axis.position_m))
  )
    throw new Error("ข้อมูลงานระบบไม่ตรงกับโครงการหรือรุ่นแบบ");
  return plan;
}

export async function fetchPlan(
  project: string,
  run: string,
  signal: AbortSignal,
) {
  const plan = await apiRequest<PlanModel>(
    `/projects/${encodeURIComponent(project)}/design-runs/${encodeURIComponent(run)}/bim/scene.json?view=plan`,
    { signal },
  );
  return validatePlan(plan, project, run);
}

type DeviceLayer = "lights" | "switches" | "outlets" | "equipment";
export type RouteLayer =
  | PipeLayer
  | "conduits"
  | "site"
  | "cooling"
  | "communication";

export interface PlanDevice {
  id: string;
  layer: DeviceLayer;
  type: string;
  label: string;
  circuit?: string;
  x: number;
  y: number;
}

export interface PlanRoute {
  id: string;
  layer: RouteLayer;
  mark?: string;
  /** At least two different positions on plan. Empty when the route is vertical. */
  path: XY[];
  /** Where it passes through a floor, or stands if it runs only vertically. */
  risers: XY[];
}

export interface LayerStatus {
  /** Items of this layer on this floor. */
  count: number;
  /** Items of this layer in the whole run. */
  total: number;
  note?: string;
}

export interface FloorSystems {
  devices: PlanDevice[];
  routes: PlanRoute[];
  axes: PlanModel["grids"];
  columns: PlanModel["columns"];
  beams: PlanModel["beams"];
  footings: PlanModel["foundations"];
  status: Partial<Record<LayerId, LayerStatus>>;
  /** Pipes of the whole run that cannot be placed on any floor. */
  unplaced: string[];
}

const deviceLayer: Record<string, DeviceLayer> = {
  light: "lights",
  switch: "switches",
  receptacle: "outlets",
};

const pipeLayer: Record<string, PipeLayer> = {
  supply: "supply",
  supply_cold: "supply",
  drain: "drain",
  drainage: "drain",
  waste: "drain",
  soil: "soil",
  vent: "vent",
};

const NEAR = 1e-4;
const samePlace = (a: Point, b: Point) =>
  Math.abs(a[0] - b[0]) < NEAR && Math.abs(a[1] - b[1]) < NEAR;

/** The line of a route on plan, without repeating a point that only changes level. */
function planPath(points: readonly Point[]): XY[] {
  const path: XY[] = [];
  points.forEach((point, index) => {
    const previous = points[index - 1];
    if (!previous || !samePlace(point, previous))
      path.push([point[0], point[1]]);
  });
  return path;
}

/** Where a route passes from one side of a level to the other. */
function crossings(points: readonly Point[], level: number): XY[] {
  const found: XY[] = [];
  let side = 0;
  let last: [number, number, number] | null = null;
  for (const [x, y, z] of points) {
    if (z == null) {
      side = 0;
      last = null;
      continue;
    }
    const gap = Math.abs(z - level) < NEAR ? 0 : z - level;
    if (gap && side && Math.sign(gap) !== side && last) {
      const share = (level - last[2]) / (z - last[2]);
      found.push([
        last[0] + (x - last[0]) * share,
        last[1] + (y - last[1]) * share,
      ]);
    }
    if (gap) side = Math.sign(gap);
    last = [x, y, z];
  }
  return found;
}

const list = (ids: string[]) =>
  ids.slice(0, 6).join(", ") +
  (ids.length > 6 ? ` และอีก ${ids.length - 6}` : "");

/** What the run holds for one floor, and what it does not hold. */
export function floorSystems(
  plan: PlanModel,
  floorId: string,
): FloorSystems | null {
  const { layers } = plan;
  const storeys = [...plan.storeys].sort(
    (a, b) => a.elevation_m - b.elevation_m,
  );
  const index = storeys.findIndex((storey) => storey.id === floorId);
  if (index < 0) return null;
  // The slabs under and over this storey. The ground floor passes none below.
  const level = index > 0 ? storeys[index]!.elevation_m : undefined;
  const levels = [level, storeys[index + 1]?.elevation_m].filter(
    (value) => value !== undefined,
  );
  const here = <T extends { floor_id: string }>(rows: T[]) =>
    rows.filter((row) => row.floor_id === floorId);

  const devices = [...layers.lighting, ...layers.power].map(
    (row): PlanDevice & { floor_id: string } => ({
      id: row.id,
      floor_id: row.floor_id,
      layer: deviceLayer[row.type ?? ""] ?? "equipment",
      type: row.type ?? "",
      label: row.label,
      circuit: row.circuit_id ?? undefined,
      x: row.x_m,
      y: row.y_m,
    }),
  );

  type Source = {
    id: string;
    layer: RouteLayer;
    mark?: string;
    floor_id: string;
    points: readonly Point[];
  };
  const pipes = [...layers.xyz, ...layers.xy];
  const unknown = pipes.filter((pipe) => !pipeLayer[pipe.system]);
  const sources: Source[] = [
    ...pipes.flatMap((pipe): Source[] => {
      const layer = pipeLayer[pipe.system];
      return layer ? [{ ...pipe, layer }] : [];
    }),
    ...(layers.conduits ?? []).map(
      (row): Source => ({
        ...row,
        layer: "conduits",
      }),
    ),
    ...(layers.site_routes ?? []).map(
      (row): Source => ({
        ...row,
        layer: "site",
        mark: row.id,
      }),
    ),
    ...(layers.cooling_routes ?? []).map(
      (row): Source => ({ ...row, layer: "cooling", mark: row.id }),
    ),
    ...(layers.communication_routes ?? []).map(
      (row): Source => ({ ...row, layer: "communication" }),
    ),
    // The rack and each point are one spot with their mark.
    ...(layers.communication_points ?? []).map(
      (row): Source => ({
        id: row.id,
        layer: "communication",
        mark: row.id,
        floor_id: row.floor_id,
        points: [[row.x_m, row.y_m, row.z_m]],
      }),
    ),
    // The outdoor unit is drawn as its own outline.
    ...(layers.cooling_units ?? []).map(
      (unit): Source => ({
        id: unit.id,
        layer: "cooling",
        mark: unit.id,
        floor_id: unit.floor_id,
        points: [...unit.footprint_m, unit.footprint_m[0]!].map(
          ([x, y]): Point => [x, y, unit.z_m],
        ),
      }),
    ),
  ];
  const routes = sources.flatMap((row): PlanRoute[] => {
    const { id, layer, mark, points } = row;
    if (row.floor_id === floorId) {
      const path = planPath(points);
      const risers = levels.flatMap((at) => crossings(points, at));
      if (path.length > 1) return [{ id, layer, mark, path, risers }];
      return path.length ? [{ id, layer, mark, path: [], risers: path }] : [];
    }
    // Another floor's route shows here only where it really passes this floor.
    // A pipe of an upper air conditioner comes down past the ground floor to its unit.
    const at = level ?? (layer === "cooling" ? levels[0] : undefined);
    const risers = at === undefined ? [] : crossings(points, at);
    return risers.length ? [{ id, layer, mark, path: [], risers }] : [];
  });

  const ground = index === 0;
  const status: FloorSystems["status"] = {
    axes: { count: plan.grids.length, total: plan.grids.length },
    columns: { count: here(plan.columns).length, total: plan.columns.length },
    beams: { count: here(plan.beams).length, total: plan.beams.length },
    footings: {
      count: ground ? plan.foundations.length : 0,
      total: plan.foundations.length,
    },
  };
  for (const layer of ["lights", "switches", "outlets", "equipment"] as const) {
    const rows = devices.filter((row) => row.layer === layer);
    status[layer] = { count: here(rows).length, total: rows.length };
  }
  for (const layer of [
    ...PIPE_LAYERS,
    "conduits",
    "site",
    "cooling",
    "communication",
  ] as const)
    status[layer] = {
      count: routes.filter((row) => row.layer === layer).length,
      total: sources.filter((row) => row.layer === layer).length,
    };

  // A circuit with devices here but no conduit anywhere has no known route.
  const routed = new Set((layers.conduits ?? []).map((row) => row.circuit_id));
  const waiting = [
    ...new Set(here(devices).flatMap((row) => row.circuit ?? [])),
  ]
    .filter((circuit) => !routed.has(circuit))
    .sort();
  if (waiting.length)
    status.conduits!.note = `ยังไม่มีแนวท่อของวงจร ${list(waiting)}`;

  const loose = here(devices).filter(
    (row) => !row.circuit && row.type !== "distribution_panel",
  );
  const circuits = (rows: PlanDevice[]) =>
    new Set(rows.flatMap((row) => row.circuit ?? [])).size;
  status.circuits = {
    count: circuits(here(devices)),
    total: circuits(devices),
    note: loose.length ? `ไม่ระบุวงจร ${loose.length} จุด` : undefined,
  };

  for (const layer of PIPE_LAYERS) {
    const rows = here(pipes).filter((pipe) => pipeLayer[pipe.system] === layer);
    const flat = rows.reduce(
      (sum, pipe) => sum + pipe.points.filter((p) => p[2] == null).length,
      0,
    );
    const lost = rows.filter((pipe) => !pipe.points.length);
    const notes = [
      flat && `ขาดระดับ ${flat} จุด แสดงเฉพาะแนวราบ`,
      lost.length && `ไม่มีพิกัด ${list(lost.map((pipe) => pipe.id))}`,
    ].filter(Boolean);
    if (notes.length) status[layer]!.note = notes.join(" · ");
  }
  const marked = (rows: { mark?: string; layer: RouteLayer }[]) =>
    rows.filter((row) => row.mark && row.layer !== "conduits").length;
  status.pipeMarks = { count: marked(routes), total: marked(sources) };
  return {
    devices: here(devices),
    routes,
    axes: plan.grids,
    columns: here(plan.columns),
    beams: here(plan.beams),
    footings: ground ? plan.foundations : [],
    status,
    unplaced: [
      layers.schematic_ids.length &&
        `ท่อดิ่งไม่มีพิกัด ${list(layers.schematic_ids)}`,
      unknown.length &&
        `ไม่รู้ชนิดท่อ ${list(unknown.map((pipe) => `${pipe.id} (${pipe.system})`))}`,
    ].filter((note) => typeof note === "string"),
  };
}

/** The items of an architectural layer on this floor. */
export function floorStatus(
  floor: FloorLayoutDTO,
  id: LayerId,
): LayerStatus | undefined {
  const counts: Partial<Record<LayerId, number>> = {
    rooms: floor.rooms.length,
    walls: floor.wall_segments.length,
    openings: floor.openings.length,
    stairs: floor.stair ? 1 : 0,
    fixtures: floor.fixtures?.length ?? 0,
  };
  const count = counts[id];
  if (count === undefined) return undefined;
  return {
    count,
    total: count,
    note:
      id === "fixtures" && !floor.fixtures
        ? "แบบรุ่นนี้ไม่มีบันทึกตำแหน่งสุขภัณฑ์"
        : undefined,
  };
}
