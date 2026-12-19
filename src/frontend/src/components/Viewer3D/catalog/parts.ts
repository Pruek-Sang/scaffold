import { Leaves } from "./garden";
import { Kit, type P2, type P3, type Style } from "./kit";
import type { Scene } from "../scene";

export type Rect = [number, number, number, number];
export const rect = ([a, b, c, d]: Rect): P2[] => [
  [a, b],
  [c, b],
  [c, d],
  [a, d],
];

/** Where a wall stands: its plane, the coordinate of its outer face and the direction looking out. */
export type Wall = { plane: "xz" | "yz"; face: number; out: 1 | -1 };

/** Point on a wall: along it, up, and out from its outer face. */
export function on(wall: Wall, along: number, z: number, out: number): P3 {
  const depth = wall.face + wall.out * out;
  return wall.plane === "xz" ? [along, depth, z] : [depth, along, z];
}

export function block(
  kit: Kit,
  style: Style,
  wall: Wall,
  [a, b, c, d]: Rect,
  from: number,
  to: number,
  options?: Parameters<Kit["box"]>[3],
) {
  kit.box(style, on(wall, a, b, from), on(wall, c, d, to), options);
}

/** Wall with rectangular openings. The thickness runs inward from the outer face. */
export function wallWith(
  kit: Kit,
  style: Style,
  wall: Wall,
  outline: P2[],
  holes: (Rect | { circle: P2; r: number })[] = [],
  thick = 0.18,
) {
  const inner = wall.face - wall.out * thick;
  kit.panel(
    style,
    wall.plane,
    outline,
    Math.min(wall.face, inner),
    Math.max(wall.face, inner),
    holes.map((h) => (Array.isArray(h) ? rect(h) : h)),
  );
}

/** Aluminium window or sliding door set back inside its opening. */
export function glazing(
  kit: Kit,
  wall: Wall,
  hole: Rect,
  options: {
    columns?: number;
    rows?: number[];
    casing?: Style;
    sill?: boolean;
    bar?: number;
    curtain?: "sides" | "left" | "full" | "none";
    depth?: number;
  } = {},
) {
  const {
    columns = 2,
    rows = [],
    bar = 0.055,
    curtain = "full",
    depth = 0.09,
  } = options;
  const [a, b, c, d] = hole;
  const near = -depth + 0.05,
    far = -depth - 0.02;
  const part = (r: Rect, from = near, to = far) =>
    block(kit, "black", wall, r, from, to);
  part([a, b, a + bar, d]);
  part([c - bar, b, c, d]);
  part([a, b, c, b + bar]);
  part([a, d - bar, c, d]);
  for (let i = 1; i < columns; i += 1) {
    const x = a + ((c - a) * i) / columns;
    part([x - bar / 2, b, x + bar / 2, d]);
  }
  for (const z of rows) part([a, z - bar / 2, c, z + bar / 2]);
  block(
    kit,
    "glass",
    wall,
    [a + bar / 2, b + bar / 2, c - bar / 2, d - bar / 2],
    -depth + 0.016,
    -depth + 0.008,
  );
  if (options.casing) {
    const e = 0.07;
    for (const r of [
      [a - e, b - 0.0, a, d + e],
      [c, b - 0.0, c + e, d + e],
      [a, d, c, d + e],
    ] as Rect[])
      block(kit, options.casing, wall, r, 0.03, -0.14, {
        grain: r[3] - r[1] > 0.3 ? "z" : wall.plane === "xz" ? "x" : "y",
      });
  }
  if (options.sill)
    block(kit, "trim", wall, [a - 0.06, b - 0.06, c + 0.06, b], 0.06, -0.1);
  if (curtain === "none") return;
  const width = c - a;
  const part1 = curtain === "full" ? 0.5 : curtain === "left" ? 0.24 : 0.17;
  drape(
    kit,
    wall,
    [a + 0.03, b + 0.02, a + width * part1, d - 0.02],
    depth + 0.13,
  );
  if (curtain !== "left")
    drape(
      kit,
      wall,
      [c - width * part1, b + 0.02, c - 0.03, d - 0.02],
      depth + 0.13,
    );
}

/** Pleated curtain made of narrow alternating strips. */
export function drape(
  kit: Kit,
  wall: Wall,
  [a, b, c, d]: Rect,
  inside: number,
) {
  const count = Math.max(4, Math.round((c - a) / 0.055));
  for (let i = 0; i < count; i += 1) {
    const s = a + ((c - a) * i) / count,
      e = a + ((c - a) * (i + 1)) / count;
    const shift = i % 2 ? 0.035 : 0;
    block(
      kit,
      "curtain",
      wall,
      [s, b, e, d],
      -inside - shift,
      -inside - shift - 0.03,
      {
        tint: i % 2 ? 0.82 : 1,
      },
    );
  }
}

/** Simple lit space behind a window, so glass never looks into an empty shell. */
export function roomBehind(
  kit: Kit,
  wall: Wall,
  [a, b, c, d]: Rect,
  deep: number,
) {
  block(kit, "room", wall, [a, b, c, d], -deep, -deep - 0.05);
  block(kit, "room", wall, [a - 0.05, b, a, d], -0.2, -deep, { tint: 0.85 });
  block(kit, "room", wall, [c, b, c + 0.05, d], -0.2, -deep, { tint: 0.85 });
  block(kit, "room", wall, [a, d, c, d + 0.05], -0.2, -deep, { tint: 1.1 });
  block(kit, "roomFloor", wall, [a, b - 0.05, c, b], -0.2, -deep);
}

export function panelDoor(
  kit: Kit,
  wall: Wall,
  [a, b, c, d]: Rect,
  style: Style,
  handle: "low" | "high",
  planks = false,
) {
  const e = 0.07;
  const grain = { grain: "z" as const };
  block(kit, style, wall, [a, b, a + e, d], 0.035, -0.06, {
    ...grain,
    tint: 0.8,
  });
  block(kit, style, wall, [c - e, b, c, d], 0.035, -0.06, {
    ...grain,
    tint: 0.8,
  });
  block(kit, style, wall, [a, d - e, c, d], 0.035, -0.06, {
    grain: "x",
    tint: 0.8,
  });
  const inner: Rect = [a + e, b, c - e, d - e];
  block(kit, "timberDark", wall, inner, -0.05, -0.08);
  if (planks) {
    const rows = 7;
    const step = (inner[3] - inner[1]) / rows;
    for (let i = 0; i < rows; i += 1)
      block(
        kit,
        style,
        wall,
        [
          inner[0] + 0.01,
          inner[1] + i * step + 0.006,
          inner[2] - 0.01,
          inner[1] + (i + 1) * step - 0.006,
        ],
        0,
        -0.06,
        { grain: "x", tint: 0.95 + 0.1 * (i % 2) },
      );
  } else {
    block(
      kit,
      style,
      wall,
      [inner[0] + 0.01, inner[1] + 0.01, inner[2] - 0.01, inner[3] - 0.01],
      -0.015,
      -0.06,
      grain,
    );
    const m = 0.13,
      mid = b + (d - b) * 0.4;
    for (const r of [
      [inner[0] + m, b + m * 1.4, inner[2] - m, mid - 0.06],
      [inner[0] + m, mid + 0.06, inner[2] - m, d - e - m],
    ] as Rect[]) {
      block(kit, "timberDark", wall, r, -0.01, -0.03);
      block(
        kit,
        style,
        wall,
        [r[0] + 0.015, r[1] + 0.015, r[2] - 0.015, r[3] - 0.015],
        0.002,
        -0.03,
        {
          ...grain,
          tint: 1.06,
        },
      );
    }
  }
  const x = handle === "low" ? a + e + 0.09 : c - e - 0.09;
  block(
    kit,
    "black",
    wall,
    [x - 0.018, b + 0.85, x + 0.018, b + 1.3],
    0.07,
    0.04,
  );
  block(
    kit,
    "black",
    wall,
    [x - 0.03, b + 1.0, x + 0.03, b + 1.16],
    0.045,
    -0.01,
  );
}

export function downlight(kit: Kit, x: number, y: number, ceiling: number) {
  kit.tube(
    "trim",
    [x, y, ceiling + 0.01],
    [x, y, ceiling - 0.012],
    0.075,
    0.075,
    20,
  );
  kit.tube("lamp", [x, y, ceiling], [x, y, ceiling - 0.016], 0.052, 0.052, 20);
}

export function wallLamp(kit: Kit, wall: Wall, along: number, z: number) {
  block(
    kit,
    "black",
    wall,
    [along - 0.05, z - 0.15, along + 0.05, z + 0.15],
    0.11,
    0.0,
  );
  block(
    kit,
    "lamp",
    wall,
    [along - 0.035, z - 0.158, along + 0.035, z - 0.15],
    0.095,
    0.02,
  );
  block(
    kit,
    "lamp",
    wall,
    [along - 0.035, z + 0.15, along + 0.035, z + 0.158],
    0.095,
    0.02,
  );
}

export type Opening = {
  id: string;
  side: "rear" | "left" | "right";
  along: number;
  width: number;
  low: number;
  high: number;
};

/**
 * Rear and side windows follow this version of the house, so a room swap shows here too.
 * Positions are read from the model response. Nothing is written back.
 */
export function sideOpenings(s: Scene, storey: number): Opening[] {
  const floor = s.storeys[storey];
  if (!floor) return [];
  const walls = s.walls.filter((w) => w.floor_id === floor.id);
  const xs = walls.flatMap((w) => [w.start_m[0], w.end_m[0]]),
    ys = walls.flatMap((w) => [w.start_m[1], w.end_m[1]]);
  if (!xs.length) return [];
  const left = Math.min(...xs),
    right = Math.max(...xs),
    rear = Math.max(...ys);
  const mirror = s.parking_side === "right";
  const coords = s.surfaces.glass ?? [];
  const found: Opening[] = [];
  for (const range of s.element_ranges?.glass ?? []) {
    if (range.floor_id !== floor.id || range.category !== "window") continue;
    const low = [Infinity, Infinity, Infinity],
      high = [-Infinity, -Infinity, -Infinity];
    for (let i = range.start * 9; i < (range.start + range.count) * 9; i += 1) {
      const k = i % 3;
      low[k] = Math.min(low[k]!, coords[i]!);
      high[k] = Math.max(high[k]!, coords[i]!);
    }
    const x = (low[0]! + high[0]!) / 2,
      y = (low[1]! + high[1]!) / 2;
    const near = (a: number, b: number) => Math.abs(a - b) < 0.2;
    const across = high[0]! - low[0]! > high[1]! - low[1]!;
    const base = {
      id: range.id,
      low: low[2]! - floor.elevation_m,
      high: high[2]! - floor.elevation_m,
    };
    const share = (x - left) / (right - left);
    if (across && near(y, rear))
      found.push({
        ...base,
        side: "rear",
        along: mirror ? 1 - share : share,
        width: high[0]! - low[0]!,
      });
    else if (!across && (near(x, left) || near(x, right)))
      found.push({
        ...base,
        side: near(x, left) !== mirror ? "left" : "right",
        along: (y - Math.min(...ys)) / (rear - Math.min(...ys)),
        width: high[1]! - low[1]!,
      });
  }
  return found;
}

/** Fit the read openings to a sculpted wall. Keeps their order and size. */
export function holesFor(
  openings: Opening[],
  side: Opening["side"],
  from: number,
  to: number,
  floor: number,
  top: number,
): Rect[] {
  const holes: Rect[] = [];
  for (const o of openings
    .filter((item) => item.side === side)
    .sort((a, b) => a.along - b.along)) {
    const half = Math.min(o.width, (to - from) * 0.4) / 2 + 0.04;
    const last = holes.at(-1);
    const start = last ? last[2] + 0.2 + half : from + 0.3 + half;
    const at = Math.min(
      Math.max(from + o.along * (to - from), start),
      to - 0.3 - half,
    );
    if (last && at - half < last[2] + 0.1) continue;
    holes.push([
      at - half,
      floor + o.low,
      at + half,
      Math.min(top, floor + o.high),
    ]);
  }
  return holes;
}

export type Side = "left" | "right" | "rear";
export type Surroundings = Record<
  Side,
  { kit: Kit; leaves: Leaves; limit: number }
>;

/** Boundary walls and neighbouring trees, one group a side, so none can stand in front of a view. */
export function surroundings(limits: Record<Side, number>): Surroundings {
  const one = (name: Side, seed: number) => ({
    kit: new Kit(name),
    leaves: new Leaves(seed),
    limit: limits[name],
  });
  return {
    left: one("left", 501),
    right: one("right", 502),
    rear: one("rear", 503),
  };
}

export function finish(around: Surroundings) {
  return (Object.keys(around) as Side[]).map((name) => {
    const { kit, leaves, limit } = around[name];
    leaves.into(kit, "foliage");
    const group = kit.build();
    group.userData = { edge: name, limit };
    return group;
  });
}
