import type { Vector3, Plane } from "three";
import { apiRequest } from "../../services/scaffoldApi";

export type WallMode = "up" | "cutaway" | "down" | "translucent";
type XY = [number, number];
export type XYZ = [number, number, number];
interface Position {
  id: string;
  floor_id: string;
  x_m: number;
  y_m: number;
}
export interface Fixture extends Position {
  kind?: string;
  tag?: string;
  model?: string | null;
  shape_status?: string;
  clearances?: {
    dry_entry_widths_mm?: number[];
    dry_entry_target_mm?: number;
    wet_zone_review?: boolean;
  };
  /** Outside box in metres: x0, y0, z0, x1, y1, z1. Older runs do not have it. */
  body_m?: [number, number, number, number, number, number];
}
interface Device extends Position {
  type?: string;
  circuit_id?: string | null;
  z_m: number | null;
  label: string;
}
interface Route {
  id: string;
  floor_id: string;
  dn_mm: number;
  system: string;
}
/** A sanitary route of the house. Its ID is the route code in BOQ-SAN. */
export interface HousePipe extends Route {
  points: XYZ[];
  length_m?: number;
  material?: string | null;
  slope?: string | null;
  fixture_id?: string | null;
  /** The mark printed on PIPE-LAYOUT. Older runs have none. */
  mark?: string;
}
export interface CoordinationRoute {
  id: string;
  design_run_id?: string;
  floor_id: string;
  points: XYZ[];
  from: string;
  to: string;
  dn_mm: number;
  length_m: number;
}
/** A pipe between an indoor unit and its outdoor unit, or its water drain. */
export type CoolingRoute = CoordinationRoute & {
  unit_id: string;
  system: "refrigerant" | "condensate";
  liquid_mm?: number;
};
export type CommunicationKind = "data_tv" | "wifi" | "cctv" | "entry";
/** A draft conduit from the rack to one point, or the provider line that reaches the entry point. */
export type CommunicationRoute = CoordinationRoute & {
  point_id: string;
  system: CommunicationKind;
  cables: number;
};
/** The line of the internet provider from the lot boundary. It is not a conduit of the house. */
export const isProviderLine = (r: CommunicationRoute) =>
  r.system === "entry" && r.from === "ROAD";
export interface CommunicationPoint extends Position {
  id: string;
  design_run_id?: string;
  floor_id: string;
  room_id: string;
  kind: CommunicationKind | "rack";
  z_m: number;
}
export interface CoolingUnit extends Position {
  id: string;
  design_run_id?: string;
  floor_id: string;
  room_id: string;
  model: string;
  z_m: number;
  height_m: number;
  footprint_m: XY[];
}
export interface SiteNode {
  id: string;
  design_run_id?: string;
  system?: "supply" | "drain" | "vent" | "storm";
  kind?: string;
  /** Plan size and levels of a body whose size is in the run. */
  diameter_m?: number;
  side_m?: number;
  top_m?: number;
  bottom_m?: number;
  level_out_m?: number | null;
  segment_id?: string;
  name: string;
  floor_id: string;
  x_m: number;
  y_m: number;
  level_m: number;
}
export interface ElementRange {
  start: number;
  count: number;
  id: string;
  category?: string;
  floor_id?: string | null;
}
export interface Scene {
  schema: string;
  units: string;
  project_id: string;
  parking_side?: "left" | "right";
  archetype_id?: string;
  lineage: { design_run_id: string; spec_id: string };
  surfaces: Record<string, number[]>;
  element_ranges?: Record<string, ElementRange[]>;
  /** Codes printed in the drawings and quantity books, by part ID. */
  part_marks?: Record<string, { mark: string; type?: string }>;
  storeys: { id: string; floor_number: number; elevation_m: number }[];
  walls: {
    id: string;
    floor_id: string;
    start_m: XY;
    end_m: XY;
    thickness_m: number;
  }[];
  foundations: {
    id: string;
    code?: string;
    center_m: XY;
    top_z_m: number;
    depth_m: number;
    width_m: number;
    length_m: number;
  }[];
  pedestals: (Position & {
    /** The part it stands on: a footing, or a ground beam for a landing post. */
    footing_code?: string;
    z_bottom_m: number;
    width_m: number;
    depth_m: number;
    height_m: number;
  })[];
  /** Lintels, sill beams and posts of A-24. They stand inside the walls. */
  lintels?: {
    id: string;
    kind: "lintel" | "sill_beam" | "lintel_post";
    floor_id: string;
    start_m: XY;
    end_m: XY;
    length_m: number;
    width_m: number;
    height_m: number;
    z_bottom_m: number;
  }[];
  /** Structure for the exploded view. Older runs do not have these rows. */
  beams?: {
    id: string;
    code: string;
    floor_id: string;
    start_m: XY;
    end_m: XY;
    length_m: number;
    width_m: number;
    depth_m: number;
    top_z_m: number;
  }[];
  piles?: {
    id: string;
    x_m: number;
    y_m: number;
    top_z_m: number;
    length_m: number;
    diameter_m: number;
    shape: string;
    length_requires_geotechnical_input?: boolean;
  }[];
  ceilings?: {
    id: string;
    floor_id: string;
    exterior_m: XY[];
    holes_m?: XY[][];
    z_top_m: number;
    thickness_m: number;
  }[];
  /** Quantities of the frozen takeoff, without prices. */
  takeoff?: {
    members: {
      id: string;
      category: string;
      floor_number: number | null;
      footing_code: string | null;
      concrete_m3: number;
      formwork_m2: number;
    }[];
    /** Reinforcement by member category for the whole house. */
    steel_kg: Record<string, number>;
    lines: {
      id: string | null;
      section: string | null;
      /** Null for a total of the whole house. */
      floor_id: string | null;
      quantity: number;
      unit: string;
    }[];
  };
  layers: {
    lighting: Device[];
    power: Device[];
    fixtures: Fixture[];
    missing_z: number;
    schematic_ids: string[];
    /** Draft hot pipes by arrangement. Present only when the run holds a hot-water study. */
    hot_water?: Record<string, { id: string; dn_mm: number; points: XYZ[] }[]>;
    conduits?: (CoordinationRoute & {
      layer: "lighting" | "power";
      circuit_id: string;
      conductors: number;
      shared?: boolean;
    })[];
    site_routes?: (CoordinationRoute & {
      system: "supply" | "drain" | "vent" | "storm";
    })[];
    site_nodes?: SiteNode[];
    cooling_units?: CoolingUnit[];
    cooling_routes?: CoolingRoute[];
    communication_points?: CommunicationPoint[];
    communication_routes?: CommunicationRoute[];
    site_status?: string;
    xyz: HousePipe[];
    xy: (Route & { points: [number, number, number | null][] })[];
  };
}
/** True when a conduit, site, cooling or communication route is malformed, repeated or from another run. */
export function invalidRoutes(
  s: Pick<Scene, "layers" | "lineage" | "storeys">,
) {
  const seen = new Set<string>();
  const validId = (r: {
    id: string;
    floor_id: string;
    design_run_id?: string;
  }) => {
    if (
      typeof r.id !== "string" ||
      !r.id.trim() ||
      seen.has(r.id) ||
      (r.design_run_id !== undefined &&
        r.design_run_id !== s.lineage.design_run_id) ||
      !s.storeys.some((f) => f.id === r.floor_id)
    )
      return false;
    seen.add(r.id);
    return true;
  };
  const nodes = s.layers.site_nodes ?? [];
  if (
    nodes.some(
      (n) =>
        !validId(n) ||
        ![n.x_m, n.y_m, n.level_m].every(Number.isFinite) ||
        (n.level_out_m != null && !Number.isFinite(n.level_out_m)),
    )
  )
    return true;
  const anchors = new Map(nodes.map((n) => [n.id, n] as const));
  for (const route of s.layers.site_routes ?? []) {
    if (!["supply", "drain", "vent", "storm"].includes(route.system))
      return true;
    for (const id of [route.from, route.to]) {
      const anchor = anchors.get(id);
      if (
        !anchor ||
        (anchor.system !== undefined &&
          anchor.system !== route.system &&
          // The vent of the treatment tank starts at a tank of the drains.
          !(
            route.system === "vent" &&
            id === route.from &&
            anchor.kind === "treatment_tank"
          ))
      )
        return true;
    }
  }
  const units = s.layers.cooling_units ?? [];
  if (
    units.some(
      (u) =>
        !validId(u) ||
        !(u.height_m > 0) ||
        !Array.isArray(u.footprint_m) ||
        u.footprint_m.length < 3 ||
        ![u.x_m, u.y_m, u.z_m, u.height_m, ...u.footprint_m.flat()].every(
          Number.isFinite,
        ),
    ) ||
    (s.layers.cooling_routes ?? []).some(
      (r) =>
        (r.system !== "refrigerant" && r.system !== "condensate") ||
        !units.some((u) => u.id === r.unit_id),
    )
  )
    return true;
  const spots = s.layers.communication_points ?? [];
  if (
    spots.some(
      (p) =>
        !validId(p) ||
        !["rack", "data_tv", "wifi", "cctv", "entry"].includes(p.kind) ||
        ![p.x_m, p.y_m, p.z_m].every(Number.isFinite),
    ) ||
    (s.layers.communication_routes ?? []).some(
      (r) =>
        !Number.isInteger(r.cables) ||
        r.cables < (r.system === "entry" ? 0 : 1) ||
        !spots.some((p) => p.id === r.point_id && p.kind === r.system) ||
        (!isProviderLine(r) &&
          !spots.some((p) => p.id === r.from && p.kind === "rack")),
    )
  )
    return true;
  for (const leg of s.layers.conduits ?? []) {
    if (
      typeof leg.id !== "string" ||
      typeof leg.circuit_id !== "string" ||
      !leg.circuit_id.trim() ||
      !leg.id.startsWith(leg.circuit_id + ":") ||
      (leg.layer !== "lighting" && leg.layer !== "power") ||
      !Number.isInteger(leg.conductors) ||
      leg.conductors <= 0 ||
      (leg.shared !== undefined && typeof leg.shared !== "boolean")
    )
      return true;
  }
  return [
    ...(s.layers.conduits ?? []),
    ...(s.layers.site_routes ?? []),
    ...(s.layers.cooling_routes ?? []),
    ...(s.layers.communication_routes ?? []),
  ].some((r) => {
    if (
      !validId(r) ||
      typeof r.from !== "string" ||
      !r.from.trim() ||
      typeof r.to !== "string" ||
      !r.to.trim() ||
      !Array.isArray(r.points) ||
      !Number.isFinite(r.dn_mm) ||
      r.dn_mm <= 0 ||
      !Number.isFinite(r.length_m) ||
      r.length_m <= 0 ||
      r.points.length < 2
    )
      return true;
    let length = 0;
    for (const [i, p] of r.points.entries()) {
      if (!Array.isArray(p) || p.length !== 3 || !p.every(Number.isFinite))
        return true;
      if (!i) continue;
      const q = r.points[i - 1]!;
      const d = Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
      if (d === 0) return true;
      length += d;
    }
    return Math.abs(length - r.length_m) > 0.0006;
  });
}
export function validateScene(s: Scene, project: string, run: string) {
  if (
    s.schema !== "scaffold.bim_3d_scene/1" ||
    s.units !== "m" ||
    s.project_id !== project ||
    s.lineage.design_run_id !== run ||
    !s.lineage.spec_id ||
    !s.storeys.length ||
    invalidRoutes(s) ||
    !Object.keys(s.surfaces).length ||
    Object.values(s.surfaces).some(
      (a) => !a.length || a.length % 9 !== 0 || !a.every(Number.isFinite),
    ) ||
    s.layers.xyz.some(
      (r) =>
        r.points.length < 2 ||
        r.points.some((p) => p.length !== 3 || !p.every(Number.isFinite)),
    ) ||
    Object.values(s.layers.hot_water ?? {}).some((pipes) =>
      pipes.some(
        (r) =>
          r.points.length < 2 ||
          r.points.some((p) => p.length !== 3 || !p.every(Number.isFinite)),
      ),
    ) ||
    s.layers.fixtures.some(
      (f) =>
        f.body_m != null &&
        (f.body_m.length !== 6 ||
          !f.body_m.every(Number.isFinite) ||
          [0, 1, 2].some((i) => f.body_m![i + 3]! <= f.body_m![i]!) ||
          !f.tag),
    ) ||
    (s.element_ranges != null &&
      Object.entries(s.element_ranges).some(([style, ranges]) => {
        const coords = s.surfaces[style];
        const triCount = coords ? coords.length / 9 : 0;
        return (
          !coords ||
          !Array.isArray(ranges) ||
          ranges.some(
            (r, i) =>
              typeof r.id !== "string" ||
              !r.id.trim() ||
              !Number.isInteger(r.start) ||
              !Number.isInteger(r.count) ||
              r.start < 0 ||
              (i > 0 &&
                r.start < ranges[i - 1]!.start + ranges[i - 1]!.count) ||
              r.count <= 0 ||
              r.start + r.count > triCount,
          )
        );
      }))
  )
    throw new Error("ข้อมูลเรขาคณิตหรือรุ่นแบบไม่ตรงกับโครงการ");
  return s;
}
const fixtureStatus: Record<string, string> = {
  PRODUCT_SIZE: "ขนาดตามรุ่น",
  PRODUCT_SIZE_ASSUMED_LEVEL: "ขนาดตามรุ่น ระดับติดตั้งสมมติ",
  ASSUMED_BOX: "กล่องขนาดสมมติ",
};
/** Name a picked fixture as the drawings do, with its size and what the size rests on. */
export function describeFixture(s: Scene, id: string | undefined) {
  const f = s.layers.fixtures.find((row) => row.id === id);
  if (!f?.body_m || !f.tag) return null;
  const [x0, y0, z0, x1, y1, z1] = f.body_m;
  const check = f.clearances;
  const widths = check?.dry_entry_widths_mm;
  const target = check?.dry_entry_target_mm;
  let warning = "";
  if (check?.wet_zone_review) {
    warning = "ทบทวนโซนเปียกและทางเข้าห้องน้ำ";
    if (
      Array.isArray(widths) &&
      widths.length > 0 &&
      widths.every(Number.isFinite) &&
      typeof target === "number" &&
      Number.isFinite(target)
    ) {
      const width = Math.min(...widths);
      warning = `ทบทวนโซนเปียก ทางแห้ง ${width} มม. เป้าร่าง ${target} มม.`;
    }
  }
  const size = [x1 - x0, y1 - y0, z1 - z0].map((v) => Math.round(v * 1000));
  return [
    f.tag,
    f.model ?? "ยังไม่เลือกรุ่น",
    size.join("×") + " มม.",
    fixtureStatus[f.shape_status ?? ""] ?? f.shape_status,
    warning,
  ]
    .filter(Boolean)
    .join(" · ");
}
const partSheets: Record<string, [string, string]> = {
  door: ["ประตู", "A-11, A-24, BOQ-DW"],
  window: ["หน้าต่าง", "A-11, A-24, BOQ-DW"],
  opening: ["ช่องเปิด", "A-11, A-24"],
  column: ["เสา", "C4, STR-CALC, BOQ-CONC"],
  foundation: ["ฐานราก", "C4, STR-CALC, BOQ-CONC"],
  pedestal: ["ตอม่อ", "REBAR-SCHEDULE, BOQ-CONC"],
  beam: ["คาน", "REBAR-SCHEDULE, BOQ-CONC"],
  landing_post: ["เสารับชานพัก", "REBAR-SCHEDULE, BOQ-CONC"],
  lintel: ["ทับหลัง", "A-24"],
  sill_beam: ["ทับหลังล่าง", "A-24"],
  lintel_post: ["เสาเอ็น", "A-24"],
};
/** Name a picked part with its printed code and the documents that list it. */
export function describePart(
  s: Scene,
  part: { id: string; category?: string } | null,
) {
  if (!part) return null;
  const beam =
    part.category === "beam" && s.beams?.find((b) => b.id === part.id);
  const code: { mark: string; type?: string } | undefined =
    s.part_marks?.[part.id] ?? (beam ? { mark: beam.code } : undefined);
  const known = partSheets[part.category ?? ""];
  if (!code || !known) return null;
  const [name, sheets] = known;
  const host =
    (part.category === "pedestal" || part.category === "landing_post") &&
    s.pedestals.find((p) => p.id === part.id)?.footing_code;
  return [
    name + " " + code.mark,
    code.type && "แบบ " + code.type,
    host && "ตั้งบน " + host,
    "ดูใน " + sheets,
  ]
    .filter(Boolean)
    .join(" · ");
}
const pipeSystems: Record<string, string> = {
  supply: "น้ำดี",
  drain: "น้ำทิ้ง",
  soil: "น้ำโสโครก",
  vent: "ท่ออากาศ",
  storm: "น้ำฝน",
};
/** Read a picked house pipe with the values that BOQ-SAN lists under the same ID. */
export function describePipe(s: Scene, pipe: HousePipe) {
  const fixture = s.layers.fixtures.find((f) => f.id === pipe.fixture_id);
  return [
    pipe.mark ? pipe.mark + " (" + pipe.id + ")" : pipe.id,
    pipeSystems[pipe.system] ?? pipe.system,
    "DN " + pipe.dn_mm + " มม.",
    pipe.material,
    pipe.length_m != null && pipe.length_m.toFixed(3) + " ม.",
    pipe.slope && "ลาด " + pipe.slope,
    fixture?.tag && "ต่อกับ " + fixture.tag,
  ]
    .filter(Boolean)
    .join(" · ");
}
export async function fetchScene(
  project: string,
  run: string,
  signal: AbortSignal,
) {
  const s = await apiRequest<Scene>(
    `/projects/${encodeURIComponent(project)}/design-runs/${encodeURIComponent(run)}/bim/scene.json`,
    { signal },
  );
  return validateScene(s, project, run);
}
export function filterSectionHits<T extends { point: Vector3 }>(
  hits: T[],
  planes: Plane[],
) {
  return hits.filter((hit) =>
    planes.every((p) => p.distanceToPoint(hit.point) >= -1e-6),
  );
}
