import * as THREE from "three";
import {
  clayColors,
  colors,
  metricBox,
  metricCylinder,
  type PickedElement,
} from "./model";
import type { ElementRange, Scene, WallMode } from "./scene";

/**
 * The exploded view moves copies of the measured model on screen only. Every
 * triangle keeps its true coordinates in the geometry, and the shift lives in
 * the position of the mesh, so 0 percent is the measured model again.
 */
export const groupNames = {
  base: "ฐานราก ตอม่อ เสาเข็ม",
  outside: "งานภายนอกและเฉลียง",
  slab: "พื้น",
  column: "เสา",
  beam: "คาน",
  stair: "บันได",
  wall: "ผนัง",
  lintel: "ทับหลังและเสาเอ็น",
  opening: "ประตู หน้าต่าง ราวกันตก",
  ceiling: "ฝ้าเพดาน",
  furniture: "เฟอร์นิเจอร์และสุขภัณฑ์",
  roof: "หลังคาและรางน้ำ",
  electrical: "ไฟฟ้า",
  communication: "สื่อสาร",
  water: "น้ำดี",
  drain: "น้ำทิ้งและท่ออากาศ",
  cooling: "แอร์",
} as const;
export type PartGroup = keyof typeof groupNames;
export const partGroups = Object.keys(groupNames) as PartGroup[];
export const systemGroups: PartGroup[] = [
  "electrical",
  "communication",
  "water",
  "drain",
  "cooling",
];
export const structureGroups: PartGroup[] = [
  "base",
  "slab",
  "column",
  "beam",
  "stair",
];
const isSystem = (group: PartGroup) => systemGroups.includes(group);

export const explodeModes = {
  floor: "ตามชั้น",
  element: "ตามองค์ประกอบ",
  systems: "แยกงานระบบ",
} as const;
export type ExplodeMode = keyof typeof explodeModes;

const byCategory: Record<string, PartGroup> = {
  slab: "slab",
  column: "column",
  beam: "beam",
  stair: "stair",
  landing_post: "stair",
  wall: "wall",
  trim_band: "wall",
  opening: "opening",
  door: "opening",
  window: "opening",
  ceiling: "ceiling",
  furniture: "furniture",
  sanitary_fixture: "furniture",
  pile: "base",
  foundation: "base",
  pedestal: "base",
  lintel: "lintel",
  sill_beam: "lintel",
  lintel_post: "lintel",
  entry_porch: "outside",
  rain_pit: "outside",
};
const byStyle: Record<string, PartGroup> = {
  wall_ext: "wall",
  wall_int: "wall",
  trim_band: "wall",
  frame: "opening",
  glass: "opening",
  door_leaf: "opening",
  soffit: "opening",
  col_plastered: "column",
  slab_interior: "slab",
  slab_carport: "slab",
  stair: "stair",
  stair_wood: "stair",
  furn_wood: "furniture",
  furn_fabric: "furniture",
  furn_bedding: "furniture",
  furn_ceramic: "furniture",
  furn_counter: "furniture",
};

export interface PartMesh extends THREE.Mesh<
  THREE.BufferGeometry,
  THREE.MeshStandardMaterial
> {
  userData: {
    layer: string;
    group: PartGroup;
    floor: string;
    /** Place of a stair part from the foot up. Rails come last. */
    rank: number;
    tint?: string;
    isMergedSurface: true;
    elementRanges: ElementRange[];
  };
}
export interface Part {
  id: string;
  category: string;
  floor: string;
  group: PartGroup;
  box: THREE.Box3;
  pieces: { mesh: PartMesh; start: number; count: number }[];
}
export interface ExplodedModel {
  root: THREE.Group;
  meshes: PartMesh[];
  parts: Part[];
  /** Storeys from the lowest up. */
  floors: { id: string; floor_number: number; elevation_m: number }[];
  house: THREE.Box3;
  all: THREE.Box3;
  /** Height of the ground-floor walls. Every distance follows from the house. */
  unit: number;
}

interface Piece {
  group: PartGroup;
  floor: string;
  style: string;
  tint?: string;
  rank?: number;
  id?: string;
  category: string;
  position: ArrayLike<number>;
  normal: ArrayLike<number>;
}

/** Order the parts of each stair by their top: lower flight, landing, upper flight, rails. */
function rankStairs(pieces: Piece[]) {
  const stairs = new Map<string, Map<string, { top: number; rail: boolean }>>();
  const parts = pieces.filter((p) => p.category === "stair" && p.id);
  for (const p of parts) {
    // A part is "<stair>:<part>". Older scenes hold the stair as one part.
    const key = p.id!.split(":")[0]!;
    const rows = stairs.get(key) ?? new Map();
    stairs.set(key, rows);
    const row = rows.get(p.id!) ?? { top: -Infinity, rail: true };
    for (let i = 2; i < p.position.length; i += 3)
      row.top = Math.max(row.top, p.position[i]!);
    row.rail &&= p.style === "frame";
    rows.set(p.id!, row);
  }
  for (const rows of stairs.values()) {
    const solid = [...rows]
      .filter(([, row]) => !row.rail)
      .sort((a, b) => a[1].top - b[1].top)
      .map(([id]) => id);
    for (const p of parts)
      if (rows.has(p.id!))
        p.rank = rows.get(p.id!)!.rail ? solid.length : solid.indexOf(p.id!);
  }
}

/** A pile without a surveyed length is a short stub, as in the measured section. */
const PILE_STUB_M = 0.7;

function extraSolids(s: Scene) {
  const rows: {
    geometry: THREE.BufferGeometry;
    style: string;
    id: string;
    category: string;
    floor?: string;
  }[] = [];
  for (const b of s.beams ?? []) {
    const [x0, y0] = b.start_m;
    const [x1, y1] = b.end_m;
    rows.push({
      geometry: metricBox([0, 0, 0], [b.length_m, b.width_m, b.depth_m])
        .rotateZ(Math.atan2(y1 - y0, x1 - x0))
        .translate((x0 + x1) / 2, (y0 + y1) / 2, b.top_z_m - b.depth_m / 2),
      style: "beam",
      id: b.id,
      category: "beam",
      floor: b.floor_id,
    });
  }
  for (const p of s.piles ?? []) {
    const shown = p.length_requires_geotechnical_input
      ? PILE_STUB_M
      : p.length_m;
    const low = p.top_z_m - shown;
    rows.push({
      geometry:
        p.shape === "circular"
          ? metricCylinder(
              [p.x_m, p.y_m, low],
              [p.x_m, p.y_m, p.top_z_m],
              p.diameter_m / 2,
            )
          : metricBox(
              [p.x_m, p.y_m, p.top_z_m - shown / 2],
              [p.diameter_m, p.diameter_m, shown],
            ),
      style: "foundation",
      id: p.id,
      category: "pile",
    });
  }
  for (const c of s.ceilings ?? []) {
    const ring = (points: [number, number][]) =>
      points.map(([x, y]) => new THREE.Vector2(x, y));
    const shape = new THREE.Shape(ring(c.exterior_m));
    shape.holes = (c.holes_m ?? []).map((hole) => new THREE.Path(ring(hole)));
    rows.push({
      geometry: new THREE.ExtrudeGeometry(shape, {
        depth: c.thickness_m,
        bevelEnabled: false,
      }).translate(0, 0, c.z_top_m - c.thickness_m),
      style: "ceiling",
      id: c.id,
      category: "ceiling",
      floor: c.floor_id,
    });
  }
  return rows;
}

/** Copy the measured model into one mesh for each group, storey and finish. */
export function buildExploded(s: Scene, source: THREE.Group): ExplodedModel {
  const floors = [...s.storeys].sort((a, b) => a.elevation_m - b.elevation_m);
  const ground = floors[0]!.id;
  const top = floors.at(-1)!.id;
  const known = new Set(floors.map((f) => f.id));
  const systems = new Map<string, string | undefined>([
    ...s.layers.xyz.map((r) => ["sanitary|" + r.id, r.system] as const),
    ...(s.layers.site_routes ?? []).map(
      (r) => ["site|" + r.id, r.system] as const,
    ),
    ...(s.layers.site_nodes ?? []).map(
      (n) => ["site|" + n.id, n.system] as const,
    ),
  ]);
  const devices = new Map(
    [...s.layers.power, ...s.layers.lighting].map((d) => [d.id, d.floor_id]),
  );
  const pieces: Piece[] = [];

  const place = (
    layer: string,
    category: string | undefined,
    id: string | undefined,
    floorId: string | null | undefined,
  ): [PartGroup, string] => {
    const roof = layer.startsWith("roof/");
    const own = floorId && known.has(floorId) ? floorId : undefined;
    if (["power", "lighting", "conduits"].includes(layer))
      return ["electrical", own ?? devices.get(id ?? "") ?? ground];
    if (layer === "communication" || layer === "cooling")
      return [layer, own ?? ground];
    if (layer === "sanitary" || layer === "site") {
      const system = systems.get(layer + "|" + id);
      if (!system) return ["outside", ground];
      return [system === "supply" ? "water" : "drain", own ?? ground];
    }
    const group =
      byCategory[category ?? ""] ??
      (roof ? "roof" : (byStyle[layer] ?? "outside"));
    if (group === "base") return [group, ground];
    if (group === "outside") {
      // Cladding around an upper storey shares the porch category.
      if (category === "entry_porch" && own && own !== ground)
        return ["wall", own];
      return [group, ground];
    }
    return [group, own ?? (roof ? top : ground)];
  };
  const cut = (
    geometry: THREE.BufferGeometry,
    start: number,
    count: number,
  ) => ({
    position: geometry
      .getAttribute("position")
      .array.slice(start * 9, (start + count) * 9),
    normal: geometry
      .getAttribute("normal")
      .array.slice(start * 9, (start + count) * 9),
  });
  const push = (
    geometry: THREE.BufferGeometry,
    layer: string,
    range: { start: number; count: number },
    part: {
      id?: string;
      category?: string;
      floor?: string | null;
      tint?: string;
    },
  ) => {
    const [group, floor] = place(layer, part.category, part.id, part.floor);
    pieces.push({
      group,
      floor,
      style: layer,
      ...(part.tint ? { tint: part.tint } : {}),
      ...(part.id ? { id: part.id } : {}),
      category: part.category ?? layer,
      ...cut(geometry, range.start, range.count),
    });
  };
  const flat = (g: THREE.BufferGeometry) => (g.index ? g.toNonIndexed() : g);

  for (const m of source.children) {
    if (!(m instanceof THREE.Mesh)) continue;
    const data = m.userData as {
      layer: string;
      category?: string;
      floor_id?: string;
      tint?: string;
      isMergedSurface?: boolean;
      elementRanges?: ElementRange[];
    };
    // Hot water is a study of two arrangements. None is chosen yet.
    if (data.layer === "hot_water") continue;
    const geometry = flat(m.geometry as THREE.BufferGeometry);
    const total = geometry.getAttribute("position").count / 3;
    if (!data.isMergedSurface) {
      push(
        geometry,
        data.layer,
        { start: 0, count: total },
        {
          id: m.name,
          category: data.category ?? data.layer,
          floor: data.floor_id,
          tint: data.tint,
        },
      );
      continue;
    }
    let next = 0;
    for (const r of data.elementRanges ?? []) {
      // Older scenes leave some faces without an owner. Show them, unnamed.
      if (r.start > next)
        push(geometry, data.layer, { start: next, count: r.start - next }, {});
      push(geometry, data.layer, r, {
        id: r.id,
        category: r.category ?? data.layer,
        floor: r.floor_id,
      });
      next = r.start + r.count;
    }
    if (next < total)
      push(geometry, data.layer, { start: next, count: total - next }, {});
  }
  for (const row of extraSolids(s)) {
    const geometry = flat(row.geometry);
    push(
      geometry,
      row.style,
      { start: 0, count: geometry.getAttribute("position").count / 3 },
      { id: row.id, category: row.category, floor: row.floor },
    );
  }

  rankStairs(pieces);
  const buckets = new Map<string, Piece[]>();
  for (const p of pieces) {
    const key = [p.group, p.floor, p.style, p.tint, p.rank].join("|");
    const row = buckets.get(key);
    if (row) row.push(p);
    else buckets.set(key, [p]);
  }
  const root = new THREE.Group();
  root.name = "exploded";
  const meshes: PartMesh[] = [];
  const parts = new Map<string, Part>();
  const house = new THREE.Box3();
  const all = new THREE.Box3();
  const walls = new THREE.Box3();
  for (const rows of buckets.values()) {
    const first = rows[0]!;
    const length = rows.reduce((sum, p) => sum + p.position.length, 0);
    const position = new Float32Array(length);
    const normal = new Float32Array(length);
    const ranges: ElementRange[] = [];
    const geometry = new THREE.BufferGeometry();
    const mesh = new THREE.Mesh(
      geometry,
      new THREE.MeshStandardMaterial({ side: THREE.DoubleSide }),
    ) as unknown as PartMesh;
    mesh.userData = {
      layer: first.style,
      group: first.group,
      floor: first.floor,
      rank: first.rank ?? 0,
      ...(first.tint ? { tint: first.tint } : {}),
      isMergedSurface: true,
      elementRanges: ranges,
    };
    let at = 0;
    for (const p of rows) {
      position.set(p.position, at);
      normal.set(p.normal, at);
      const start = at / 9;
      const count = p.position.length / 9;
      at += p.position.length;
      if (!p.id) continue;
      ranges.push({
        start,
        count,
        id: p.id,
        category: p.category,
        floor_id: p.floor,
      });
      const key = [p.group, p.floor, p.id].join("|");
      let part = parts.get(key);
      if (!part) {
        part = {
          id: p.id,
          category: p.category,
          floor: p.floor,
          group: p.group,
          box: new THREE.Box3(),
          pieces: [],
        };
        parts.set(key, part);
      }
      part.pieces.push({ mesh, start, count });
      part.box.union(new THREE.Box3().setFromArray(p.position));
    }
    geometry.setAttribute("position", new THREE.BufferAttribute(position, 3));
    geometry.setAttribute("normal", new THREE.BufferAttribute(normal, 3));
    geometry.computeBoundingBox();
    geometry.computeBoundingSphere();
    const box = geometry.boundingBox!;
    all.union(box);
    if (!isSystem(first.group) && first.group !== "outside") house.union(box);
    if (first.group === "wall" && first.floor === ground) walls.union(box);
    meshes.push(mesh);
    root.add(mesh);
  }
  if (house.isEmpty()) house.copy(all);
  const height = walls.isEmpty() ? 0 : walls.max.z - walls.min.z;
  return {
    root,
    meshes,
    parts: [...parts.values()],
    floors,
    house,
    all,
    unit: height > 1 ? height : 3,
  };
}

export interface ExplodeState {
  mode: ExplodeMode;
  /** 0 is the measured house and 1 is fully apart. */
  amount: number;
  groups: ReadonlySet<PartGroup>;
  /** One storey, or every storey when empty. */
  floor: string;
  wall: WallMode;
  section: boolean;
  cut: number;
  neutral: boolean;
}

/** Heights of the groups above their own floor, in wall heights. */
const lifts: Record<ExplodeMode, Partial<Record<PartGroup, number>>> = {
  floor: { base: -0.8, ceiling: 0.55, roof: 1.3 },
  element: {
    base: -1.2,
    beam: -0.4,
    furniture: 0.25,
    stair: 0.25,
    column: 0.7,
    wall: 1.5,
    lintel: 2.15,
    opening: 2.5,
    ceiling: 3.2,
    roof: 3.8,
  },
  systems: {},
};
/** Between two parts of one stair, in wall heights. */
const stairGap = 0.15;
const floorGap: Record<ExplodeMode, number> = {
  floor: 1.7,
  element: 4,
  systems: 0,
};

/** The full shift of one group on one storey, or of one stair part. It never depends on the house name. */
export function explodeOffset(
  model: ExplodedModel,
  state: Pick<ExplodeState, "mode" | "groups">,
  group: PartGroup,
  floor: string,
  rank = 0,
) {
  const { mode } = state;
  const level = Math.max(
    0,
    model.floors.findIndex((f) => f.id === floor),
  );
  const shift = new THREE.Vector3(
    0,
    0,
    (level * floorGap[mode] +
      (lifts[mode][group] ?? 0) +
      (mode === "element" ? rank * stairGap : 0)) *
      model.unit,
  );
  if (mode === "element" && group === "outside")
    shift.y = -0.35 * (model.house.max.y - model.house.min.y);
  if (mode !== "floor" && isSystem(group)) {
    // Shown systems stand on alternate sides of the house: right, left, right.
    const slot = systemGroups
      .filter((key) => state.groups.has(key))
      .indexOf(group);
    if (slot >= 0) {
      const pitch = (model.all.max.x - model.all.min.x) * 1.1;
      shift.x = (Math.floor(slot / 2) + 1) * (slot % 2 ? -pitch : pitch);
    }
  }
  return shift;
}
const shifted = (
  model: ExplodedModel,
  state: ExplodeState,
  { group, floor, rank }: PartMesh["userData"],
) =>
  // Exactly zero at 0 percent, so nothing can drift after reassembly.
  state.amount === 0
    ? new THREE.Vector3()
    : explodeOffset(model, state, group, floor, rank).multiplyScalar(
        state.amount,
      );

export function isShown(
  state: ExplodeState,
  part: { group: PartGroup; floor: string },
) {
  return (
    state.groups.has(part.group) &&
    (!state.floor || state.floor === part.floor) &&
    !(
      state.wall === "down" &&
      (part.group === "wall" || part.group === "opening")
    )
  );
}

/**
 * What the camera frames. Switching one group off does not move the visitor,
 * but a storey filter or a system pulled aside does.
 */
export function explodedBox(model: ExplodedModel, state: ExplodeState) {
  const box = new THREE.Box3();
  for (const m of model.meshes) {
    const { group, floor } = m.userData;
    if (state.floor && state.floor !== floor) continue;
    if (isSystem(group) && !state.groups.has(group)) continue;
    box.union(
      m.geometry
        .boundingBox!.clone()
        .translate(shifted(model, state, m.userData)),
    );
  }
  return box.isEmpty() ? model.house.clone() : box;
}

export function applyExplode(model: ExplodedModel, state: ExplodeState) {
  const ghost = state.wall === "translucent";
  for (const m of model.meshes) {
    const { group, floor, layer, tint } = m.userData;
    const system = isSystem(group);
    m.visible = isShown(state, m.userData);
    m.position.copy(shifted(model, state, m.userData));
    // A cut stays at its true coordinate, so its plane travels with the part.
    const planes: THREE.Plane[] = [];
    const clip = (normal: THREE.Vector3, constant: number) =>
      planes.push(new THREE.Plane(normal, constant - normal.dot(m.position)));
    if (state.section) clip(new THREE.Vector3(-1, 0, 0), state.cut);
    if (state.wall === "cutaway")
      clip(
        new THREE.Vector3(0, 0, -1),
        model.floors.find((f) => f.id === floor)!.elevation_m + 1.45,
      );
    const mat = m.material;
    const style = layer.replace(/^roof\//, "");
    const neutral = state.neutral && !system;
    mat.color.set(
      tint ??
        (neutral
          ? (clayColors[style] ?? "#e5e3dc")
          : (colors[style] ?? "#b1bcc6")),
    );
    mat.emissive.copy(mat.color);
    mat.emissiveIntensity = system ? 0.35 : 0;
    mat.roughness = style === "glass" ? 0.2 : 0.8;
    // Lintels and sill beams stand inside the walls and share their faces.
    mat.polygonOffset = group === "lintel";
    mat.polygonOffsetFactor = mat.polygonOffsetUnits = 1;
    let alpha = 1;
    if (ghost && !system && group !== "lintel") alpha = 0.2;
    else if (style === "glass") alpha = 0.45;
    mat.opacity = alpha;
    // The shader of an opaque material ignores opacity.
    if (mat.transparent !== alpha < 1) mat.needsUpdate = true;
    mat.transparent = alpha < 1;
    mat.depthWrite = alpha === 1;
    mat.clippingPlanes = planes;
  }
}

/** The part a click means. In this view the nearest visible face wins. */
export function findPart(model: ExplodedModel, picked: PickedElement | null) {
  if (!picked) return undefined;
  const same = model.parts.filter((p) => p.id === picked.id);
  return same.find((p) => p.category === picked.category) ?? same[0];
}

/** Colour one part, at the shift that its group has now. */
export function buildHighlight(part: Part) {
  const { mesh } = part.pieces[0]!;
  const rows = part.pieces.map(({ mesh: m, start, count }) =>
    m.geometry
      .getAttribute("position")
      .array.slice(start * 9, (start + count) * 9),
  );
  const position = new Float32Array(rows.reduce((n, r) => n + r.length, 0));
  let at = 0;
  for (const row of rows) {
    position.set(row, at);
    at += row.length;
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(position, 3));
  const mark = new THREE.Mesh(
    geometry,
    new THREE.MeshBasicMaterial({
      color: "#ff7151",
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.8,
      polygonOffset: true,
      polygonOffsetFactor: -2,
      polygonOffsetUnits: -2,
      clippingPlanes: mesh.material.clippingPlanes,
    }),
  );
  mark.name = "highlight";
  mark.raycast = () => {};
  mark.position.copy(mesh.position);
  mark.visible = mesh.visible;
  return mark;
}

export function disposeExploded(model: ExplodedModel) {
  for (const m of model.meshes) {
    m.geometry.dispose();
    m.material.dispose();
  }
}

export interface LabelSource {
  key: string;
  title: string;
  detail: string;
  /** Centres of its parts in screen pixels. */
  points: { x: number; y: number }[];
}
export interface PlacedLabel {
  key: string;
  title: string;
  detail: string;
  side: "left" | "right";
  x: number;
  y: number;
  width: number;
  height: number;
  anchor: { x: number; y: number };
}
/** Two columns of labels that never cover each other. Labels without room are counted. */
export function layoutLabels(
  sources: LabelSource[],
  width: number,
  height: number,
) {
  const narrow = width < 600;
  const box = { width: narrow ? 112 : 214, height: narrow ? 20 : 36 };
  const pad = 6;
  const top = narrow ? 64 : 52;
  const bottom = height - 8;
  const step = box.height + 4;
  const room = Math.max(0, Math.floor((bottom - top + 4) / step));
  const ordered = sources
    .filter((s) => s.points.length)
    .map((s) => ({
      ...s,
      middle: s.points.reduce((sum, p) => sum + p.y, 0) / s.points.length,
    }))
    .sort((a, b) => a.middle - b.middle || a.key.localeCompare(b.key));
  const kept = ordered.slice(0, room * 2);
  const labels: PlacedLabel[] = [];
  for (const side of ["left", "right"] as const) {
    const sign = side === "left" ? 1 : -1;
    const rows = kept
      .filter((_, i) => (i % 2 === 0) === (side === "left"))
      .map((s) => ({
        ...s,
        anchor: s.points.reduce((a, b) => (b.x * sign < a.x * sign ? b : a)),
      }))
      .sort((a, b) => a.anchor.y - b.anchor.y || a.key.localeCompare(b.key));
    rows.forEach((row, i) => {
      const previous = labels.at(-1);
      const free = i && previous?.side === side ? previous.y + step : top;
      // Leave room below for every label that still has to come.
      const last = bottom - box.height - (rows.length - 1 - i) * step;
      const y = Math.min(Math.max(free, row.anchor.y - box.height / 2), last);
      labels.push({
        key: row.key,
        title: row.title,
        detail: narrow ? "" : row.detail,
        side,
        x: side === "left" ? pad : width - pad - box.width,
        y,
        ...box,
        anchor: row.anchor,
      });
    });
  }
  return { labels, hidden: ordered.length - kept.length };
}
