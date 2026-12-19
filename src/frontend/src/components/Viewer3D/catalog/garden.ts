import * as THREE from "three";
import type { Kit, P3, Style } from "./kit";
import { seeded } from "./textures";

const tones = {
  canopy: ["#647b43", "#778e4e", "#536b39", "#8a9d5d", "#485f32"],
  deep: ["#4d6c3a", "#5c7c45", "#3f5c32", "#6b8850"],
  bright: ["#7f9a4c", "#92aa5c", "#6c8843", "#a5b671"],
  grass: ["#6f853f", "#83964c", "#5f7437", "#93a05a"],
  plume: ["#d9c9a6", "#cbb994", "#e4d8bd"],
  flower: ["#fffdf4", "#fff6dc"],
};
type Tone = keyof typeof tones;

/** Leaves share one mesh. Normals follow the crown, so light falls softly across it. */
export class Leaves {
  private position: number[] = [];
  private normal: number[] = [];
  private color: number[] = [];
  private random: () => number;
  constructor(seed: number) {
    this.random = seeded(seed);
  }
  next(low = 0, high = 1) {
    return low + (high - low) * this.random();
  }
  private tone(name: Tone, shade = 1) {
    const list = tones[name];
    return new THREE.Color(
      list[Math.floor(this.next() * list.length)]!,
    ).multiplyScalar(shade * this.next(0.88, 1.1));
  }
  private triangle(p: THREE.Vector3[], n: THREE.Vector3, color: THREE.Color) {
    const [a, b, c] = p as [THREE.Vector3, THREE.Vector3, THREE.Vector3];
    const face = b.clone().sub(a).cross(c.clone().sub(a));
    for (const v of face.dot(n) < 0 ? [a, c, b] : [a, b, c]) {
      this.position.push(v.x, v.y, v.z);
      this.normal.push(n.x, n.y, n.z);
      this.color.push(color.r, color.g, color.b);
    }
  }

  /** Curved blade for grass, palms and broad leaves. */
  blade(
    base: P3,
    turn: number,
    lift: number,
    length: number,
    width: number,
    options: {
      droop?: number;
      tone?: Tone;
      steps?: number;
      shade?: number;
    } = {},
  ) {
    const { droop = 0.8, tone = "bright", steps = 4, shade = 1 } = options;
    const color = this.tone(tone, shade);
    const side = new THREE.Vector3(-Math.sin(turn), Math.cos(turn), 0);
    let at = new THREE.Vector3(...base);
    let angle = lift;
    let left = at.clone(),
      right = at.clone();
    for (let k = 1; k <= steps; k += 1) {
      const t = k / steps;
      const along = new THREE.Vector3(
        Math.cos(turn) * Math.cos(angle),
        Math.sin(turn) * Math.cos(angle),
        Math.sin(angle),
      );
      at = at.clone().addScaledVector(along, length / steps);
      const half =
        (width / 2) * Math.sin(Math.PI * Math.min(0.999, t * 0.86 + 0.14));
      const normal = along.clone().cross(side).normalize();
      if (normal.z < 0) normal.negate();
      normal.z += 0.4;
      normal.normalize();
      const l = at.clone().addScaledVector(side, k === steps ? 0 : half),
        r = at.clone().addScaledVector(side, k === steps ? 0 : -half);
      this.triangle([left, right, r], normal, color);
      if (k < steps) this.triangle([left, r, l], normal, color);
      left = l;
      right = r;
      angle -= (droop / steps) * (0.6 + t);
    }
  }

  /** Loose ball of small leaves, denser near the surface. */
  ball(
    centre: P3,
    radius: P3,
    count: number,
    size: number,
    tone: Tone = "canopy",
  ) {
    const c = new THREE.Vector3(...centre);
    for (let i = 0; i < count; i += 1) {
      const z = this.next(-1, 1),
        turn = this.next(0, Math.PI * 2);
      const flat = Math.sqrt(1 - z * z);
      const out = new THREE.Vector3(
        Math.cos(turn) * flat,
        Math.sin(turn) * flat,
        z,
      );
      const depth = this.next(0.55, 1.05);
      const p = c
        .clone()
        .add(
          new THREE.Vector3(
            out.x * radius[0] * depth,
            out.y * radius[1] * depth,
            out.z * radius[2] * depth,
          ),
        );
      const normal = out
        .clone()
        .add(
          new THREE.Vector3(
            this.next(-0.6, 0.6),
            this.next(-0.6, 0.6),
            this.next(0, 0.9),
          ),
        )
        .normalize();
      const u = new THREE.Vector3(
        this.next(-1, 1),
        this.next(-1, 1),
        this.next(-1, 1),
      )
        .cross(normal)
        .normalize();
      const v = normal.clone().cross(u);
      const l = size * this.next(0.7, 1.35);
      // Inner and lower leaves sit in shade.
      const color = this.tone(tone, 0.55 + 0.3 * depth + 0.16 * z);
      const a = p.clone().addScaledVector(u, -l / 2),
        b = p.clone().addScaledVector(v, l * 0.26),
        d = p.clone().addScaledVector(v, -l * 0.26),
        e = p.clone().addScaledVector(u, l / 2);
      this.triangle([a, b, e], normal, color);
      this.triangle([a, e, d], normal, color);
    }
  }

  tuft(at: P3, height: number, count: number, spread = 0.1, plume = false) {
    for (let i = 0; i < count; i += 1) {
      const turn = this.next(0, Math.PI * 2);
      this.blade(
        [
          at[0] + this.next(-spread, spread),
          at[1] + this.next(-spread, spread),
          at[2],
        ],
        turn,
        this.next(1.05, 1.5),
        height * this.next(0.65, 1.15),
        0.018,
        { droop: this.next(0.5, 1.3), tone: "grass", steps: 3 },
      );
    }
    if (!plume) return;
    for (let i = 0; i < count / 6; i += 1)
      this.blade(
        at,
        this.next(0, Math.PI * 2),
        this.next(1.25, 1.5),
        height * this.next(1.3, 1.7),
        0.024,
        { droop: 0.5, tone: "plume", steps: 3 },
      );
  }

  /** Clump of broad tropical leaves. */
  clump(
    at: P3,
    height: number,
    count: number,
    tone: Tone = "deep",
    width = 0.26,
  ) {
    for (let i = 0; i < count; i += 1)
      this.blade(
        at,
        (i / count) * Math.PI * 2 + this.next(-0.4, 0.4),
        this.next(0.65, 1.4),
        height * this.next(0.75, 1.15),
        height * width * this.next(0.8, 1.2),
        { droop: this.next(0.9, 1.7), tone, steps: 6 },
      );
  }

  flowers(at: P3, spread: number, count: number, size = 0.07) {
    for (let i = 0; i < count; i += 1) {
      const p: P3 = [
        at[0] + this.next(-spread, spread),
        at[1] + this.next(-spread, spread),
        at[2] + this.next(0, spread),
      ];
      const start = this.next(0, 6);
      for (let k = 0; k < 5; k += 1)
        this.blade(p, start + k * 1.2566, 0.5, size, size * 0.6, {
          droop: 0.7,
          tone: "flower",
          steps: 2,
        });
    }
  }

  /** "foliage" looks like "leaf" but throws no shadow. Use it for lawn and for trees beyond the garden. */
  into(kit: Kit, style: "leaf" | "foliage" = "leaf") {
    const g = new THREE.BufferGeometry();
    g.setAttribute(
      "position",
      new THREE.Float32BufferAttribute(this.position, 3),
    );
    g.setAttribute("normal", new THREE.Float32BufferAttribute(this.normal, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(this.color, 3));
    kit.put(style, g);
  }
}

export function tree(
  kit: Kit,
  leaves: Leaves,
  at: P3,
  height: number,
  tone: Tone = "canopy",
  density = 1,
) {
  const [x, y, z] = at;
  const fork: P3 = [x, y, z + height * 0.34];
  kit.tube("bark", at, fork, height * 0.022, height * 0.016, 8);
  const limbs = 12;
  for (let i = 0; i < limbs; i += 1) {
    const turn = (i / limbs) * Math.PI * 2 + leaves.next(-0.4, 0.4);
    const out = height * leaves.next(0.06, 0.31);
    const tip: P3 = [
      x + Math.cos(turn) * out,
      y + Math.sin(turn) * out,
      z + height * leaves.next(0.5, 0.94),
    ];
    kit.tube("bark", fork, tip, height * 0.009, height * 0.004, 6);
    const r = height * leaves.next(0.13, 0.2);
    leaves.ball(
      tip,
      [r * 1.15, r * 1.15, r * 0.8],
      Math.round(700 * density),
      height * 0.024,
      tone,
    );
  }
}

/** Distant belt of trees that closes the horizon. Large leaves, so it stays light to draw. */
export function belt(
  leaves: Leaves,
  from: [number, number],
  to: [number, number],
  height: number,
) {
  const length = Math.hypot(to[0] - from[0], to[1] - from[1]);
  const wide = Math.min(2.6, height * 0.5);
  const count = Math.max(2, Math.round(length / (wide * 1.2)));
  for (let i = 0; i <= count; i += 1) {
    const t = i / count;
    const h = height * leaves.next(0.65, 1.1);
    const x = from[0] + (to[0] - from[0]) * t + leaves.next(-1, 1),
      y = from[1] + (to[1] - from[1]) * t + leaves.next(-1, 1);
    leaves.ball(
      [x, y, h * 0.5],
      [wide, wide * 0.85, h * 0.52],
      620,
      wide * 0.17,
      "canopy",
    );
  }
}

/** Frangipani: bare forked limbs ending in whorls of long leaves and white flowers. */
export function frangipani(kit: Kit, leaves: Leaves, at: P3, height: number) {
  const grow = (
    from: P3,
    turn: number,
    lift: number,
    length: number,
    r: number,
    depth: number,
  ) => {
    const to: P3 = [
      from[0] + Math.cos(turn) * Math.cos(lift) * length,
      from[1] + Math.sin(turn) * Math.cos(lift) * length,
      from[2] + Math.sin(lift) * length,
    ];
    kit.tube("bark", from, to, r, r * 0.8, 8);
    if (depth === 0) {
      for (let i = 0; i < 24; i += 1)
        leaves.blade(
          to,
          (i / 24) * Math.PI * 10 + leaves.next(-0.2, 0.2),
          leaves.next(-0.5, 1.2),
          height * leaves.next(0.13, 0.2),
          height * 0.05,
          {
            droop: leaves.next(0.3, 0.9),
            tone: i % 3 ? "deep" : "bright",
            steps: 4,
          },
        );
      if (leaves.next() > 0.35)
        leaves.flowers(
          [to[0], to[1], to[2] + height * 0.06],
          height * 0.04,
          8,
          0.09,
        );
      return;
    }
    const forks = 3;
    for (let i = 0; i < forks; i += 1)
      grow(
        to,
        turn + (i - (forks - 1) / 2) * 1.5 + leaves.next(-0.35, 0.35),
        Math.max(0.45, lift - leaves.next(0.05, 0.4)),
        length * leaves.next(0.62, 0.8),
        r * 0.72,
        depth - 1,
      );
  };
  for (let i = 0; i < 3; i += 1)
    grow(at, i * 2.1 + 0.5, 1.2, height * 0.34, height * 0.016, 2);
}

/** Traveller's palm: a flat fan of tall paddles. */
export function fanPalm(
  kit: Kit,
  leaves: Leaves,
  at: P3,
  height: number,
  turn = 0,
) {
  kit.tube("bark", at, [at[0], at[1], at[2] + height * 0.25], 0.12, 0.09, 8);
  for (let i = 0; i < 13; i += 1) {
    const lean = ((i - 6) / 6) * 1.1;
    const along = Math.sin(lean) * height * 0.34,
      up = Math.cos(lean) * height * 0.4;
    const from: P3 = [at[0], at[1], at[2] + height * 0.22];
    const to: P3 = [
      at[0] + Math.cos(turn) * along,
      at[1] + Math.sin(turn) * along,
      from[2] + up,
    ];
    kit.tube("leaf", from, to, 0.022, 0.014, 5, {
      tint: new THREE.Color("#86a04c"),
    });
    leaves.blade(
      to,
      lean < 0 ? turn + Math.PI : turn,
      Math.PI / 2 - Math.abs(lean) * 0.8,
      height * 0.42,
      height * 0.085,
      { droop: 0.7, tone: i % 3 ? "deep" : "bright", steps: 8 },
    );
  }
}

/** Continuous low planting along a line. */
export function hedge(
  leaves: Leaves,
  from: P3,
  to: P3,
  radius: number,
  tone: Tone = "deep",
) {
  const length = Math.hypot(to[0] - from[0], to[1] - from[1]);
  const count = Math.max(1, Math.round(length / (radius * 0.9)));
  for (let i = 0; i <= count; i += 1) {
    const t = i / count;
    const r = radius * leaves.next(0.85, 1.2);
    leaves.ball(
      [
        from[0] + (to[0] - from[0]) * t,
        from[1] + (to[1] - from[1]) * t,
        from[2] + r * 0.7,
      ],
      [r, r, r * 0.9],
      Math.round(300 * Math.min(1.5, radius / 0.4)),
      0.1,
      tone,
    );
  }
}

/** Short blades scattered over the lawn keep it from reading as a flat sheet. */
export function lawnBlades(
  leaves: Leaves,
  area: [number, number, number, number],
  z: number,
  count: number,
  clear: (x: number, y: number) => boolean,
) {
  for (let i = 0; i < count; i += 1) {
    const x = leaves.next(area[0], area[2]),
      y = leaves.next(area[1], area[3]);
    if (!clear(x, y)) continue;
    leaves.blade(
      [x, y, z],
      leaves.next(0, 6.3),
      leaves.next(0.7, 1.4),
      leaves.next(0.05, 0.1),
      0.012,
      { droop: 0.7, tone: "grass", steps: 2 },
    );
  }
}

/** Car facing the street (-Y). `at` is the middle of the front axle line on the ground. */
export function car(
  kit: Kit,
  paint: Style,
  at: P3,
  size: { length: number; width: number; height: number; hatch?: boolean },
) {
  const { length: l, width: w, height: h, hatch = false } = size;
  const half = w / 2;
  const [x, y, z] = at;
  const g = (p: P3): P3 => [x + p[0], y + p[1], z + p[2]];
  const nose = -0.17 * l;
  const s = (t: number) => nose + t * l;
  const belt = h * 0.64;
  // Lower body from the bumper to the tail.
  kit.loft(
    paint,
    [
      { y: s(0), half: half * 0.66, low: h * 0.2, high: h * 0.4, power: 4 },
      {
        y: s(0.012),
        half: half * 0.82,
        low: h * 0.16,
        high: h * 0.46,
        power: 4,
      },
      {
        y: s(0.05),
        half: half * 0.95,
        low: h * 0.125,
        high: h * 0.525,
        power: 6,
      },
      {
        y: s(0.13),
        half: half * 0.99,
        low: h * 0.115,
        high: h * 0.575,
        power: 7,
      },
      { y: s(0.27), half, low: h * 0.115, high: h * 0.63, power: 7 },
      { y: s(0.5), half, low: h * 0.115, high: belt, power: 7 },
      { y: s(0.8), half, low: h * 0.115, high: h * 0.665, power: 7 },
      {
        y: s(0.94),
        half: half * 0.97,
        low: h * 0.17,
        high: h * (hatch ? 0.67 : 0.66),
        power: 5,
      },
      { y: s(0.985), half: half * 0.9, low: h * 0.2, high: h * 0.62, power: 4 },
      { y: s(1), half: half * 0.78, low: h * 0.26, high: h * 0.56, power: 4 },
    ],
    [x, y, z],
  );
  // Glasshouse, then the painted roof over it.
  const back = hatch ? [0.8, 0.92, 0.97] : [0.7, 0.84, 0.9];
  const cabin = (grow: number, low: number) => [
    { y: s(0.265), half: half * 0.8, low, high: h * 0.64, power: 4 },
    { y: s(0.34), half: half * 0.8, low, high: h * 0.79 + grow, power: 4 },
    { y: s(0.43), half: half * 0.77, low, high: h * 0.945 + grow, power: 4.5 },
    { y: s(0.52), half: half * 0.75, low, high: h * 0.99 + grow, power: 4.5 },
    {
      y: s(back[0]!),
      half: half * 0.73,
      low,
      high: h * 0.965 + grow,
      power: 4.5,
    },
    { y: s(back[1]!), half: half * 0.7, low, high: h * 0.8 + grow, power: 4 },
    { y: s(back[2]!), half: half * 0.66, low, high: h * 0.655, power: 4 },
  ];
  kit.loft("carGlass", cabin(0, h * 0.5), [x, y, z]);
  const top = [0.42, 0.47, 0.55, back[0]! - 0.02, back[0]! + 0.035];
  kit.loft(
    paint,
    top.map((t, i) => ({
      y: s(t),
      half: half * (i === 0 ? 0.6 : 0.665),
      low: h * [0.9, 0.95, 0.965, 0.945, 0.9][i]!,
      high: h * [0.94, 0.99, 1.006, 0.985, 0.94][i]!,
      power: 4,
    })),
    [x, y, z],
  );
  for (const hand of [-1, 1]) {
    // Pillars and waist line.
    const p = (t: number, q: number, height: number): P3 =>
      g([hand * half * q, s(t), h * height]);
    kit.bar(paint, p(0.28, 0.79, 0.63), p(0.43, 0.7, 0.955), 0.05, 0.045);
    kit.bar(
      paint,
      p(back[2]!, 0.66, 0.64),
      p(back[0]!, 0.67, 0.955),
      0.07,
      0.06,
    );
    kit.bar("black", p(0.55, 0.785, 0.63), p(0.55, 0.69, 0.96), 0.05, 0.03);
    kit.bar(
      "chrome",
      p(0.29, 0.86, 0.645),
      p(back[1]!, 0.83, 0.665),
      0.02,
      0.018,
    );
    kit.loft(
      paint,
      [
        { y: -0.1, half: 0.05, low: 0, high: 0.07, power: 3 },
        { y: -0.04, half: 0.1, low: -0.02, high: 0.12, power: 3 },
        { y: 0.06, half: 0.09, low: -0.01, high: 0.11, power: 3 },
      ],
      g([hand * (half + 0.02), s(0.315), h * 0.63]),
    );
    kit.bar(
      "black",
      g([hand * half * 0.74, s(0.33), h * 0.655]),
      g([hand * half * 0.98, s(0.32), h * 0.655]),
      0.05,
      0.03,
    );
    // Swept lamps set into the corner of the wing, with a bright bar inside.
    const lamp = (style: Style, grow: number, out: number) =>
      kit.loft(
        style,
        [
          { y: -0.02, half: 0.1 * grow, low: -0.035, high: 0.03, power: 2.6 },
          { y: 0.05, half: 0.17 * grow, low: -0.045, high: 0.045, power: 2.6 },
          { y: 0.2, half: 0.13 * grow, low: -0.03, high: 0.055, power: 2.6 },
        ],
        g([hand * half * 0.68, s(0.012) - out, h * 0.455]),
        hand * 0.42,
      );
    lamp("chrome", 1, 0);
    lamp("carGlass", 0.72, 0.012);
    kit.bar(
      "lamp",
      g([hand * half * 0.52, s(0.004), h * 0.437]),
      g([hand * half * 0.82, s(0.03), h * 0.452]),
      0.05,
      0.014,
    );
    kit.bar(
      "black",
      g([hand * half * 0.6, s(0.004), h * 0.25]),
      g([hand * half * 0.84, s(0.032), h * 0.262]),
      0.07,
      h * 0.05,
    );
    for (const t of [0.17, 0.79]) {
      const c = g([hand * (half - 0.1), s(t), h * 0.225]);
      const r = h * 0.225;
      const e = (from: number, to: number): [P3, P3] => [
        [c[0] + hand * from, c[1], c[2]],
        [c[0] + hand * to, c[1], c[2]],
      ];
      kit.tube("black", ...e(-0.1, 0.103), r * 1.17, r * 1.17, 28);
      kit.tube("tyre", ...e(-0.1, 0.108), r, r, 28);
      kit.tube("chrome", ...e(0, 0.112), r * 0.68, r * 0.68, 24);
      kit.tube("tyre", ...e(0, 0.1135), r * 0.55, r * 0.55, 24);
      for (let k = 0; k < 5; k += 1) {
        const turn = (k / 5) * Math.PI * 2;
        const x1 = c[0] + hand * 0.114;
        kit.bar(
          "chrome",
          [x1, c[1], c[2]],
          [
            x1,
            c[1] + Math.cos(turn) * r * 0.62,
            c[2] + Math.sin(turn) * r * 0.62,
          ],
          0.05,
          0.012,
          { up: [1, 0, 0] },
        );
      }
    }
  }
  // Grille, plate and lower intake.
  const front = s(0) - 0.006;
  const shield = (grow: number): [number, number][] =>
    [
      [-0.43, 0.405],
      [-0.4, 0.43],
      [0.4, 0.43],
      [0.43, 0.405],
      [0.3, 0.285],
      [0.24, 0.27],
      [-0.24, 0.27],
      [-0.3, 0.285],
    ].map(([u, v]) => [
      x + half * u! * grow,
      z + h * (0.35 + (v! - 0.35) * (1 + (grow - 1) * 2)),
    ]);
  kit.panel("chrome", "xz", shield(1.05), y + front - 0.004, y + front + 0.08);
  kit.panel("black", "xz", shield(1), y + front - 0.01, y + front + 0.08);
  for (let k = 0; k < 4; k += 1) {
    const wide = half * (0.27 + k * 0.035);
    kit.box(
      "chrome",
      g([-wide, front - 0.014, h * (0.3 + k * 0.03)]),
      g([wide, front, h * (0.3035 + k * 0.03)]),
    );
  }
  kit.box(
    "trim",
    g([-0.2, front - 0.024, h * 0.3]),
    g([0.2, front - 0.01, h * 0.365]),
  );
  kit.box(
    "black",
    g([-half * 0.5, front + 0.004, h * 0.185]),
    g([half * 0.5, front + 0.08, h * 0.23]),
  );
  kit.box(
    "black",
    g([-half * 0.86, s(0.06), h * 0.11]),
    g([half * 0.86, s(0.92), h * 0.2]),
  );
}

/** Plastered boundary wall with a coping and shallow panel joints. */
export function boundary(
  kit: Kit,
  from: [number, number],
  to: [number, number],
  z: number,
  height: number,
) {
  const length = Math.hypot(to[0] - from[0], to[1] - from[1]);
  const a: P3 = [from[0], from[1], z + height / 2],
    b: P3 = [to[0], to[1], z + height / 2];
  kit.bar("fence", a, b, 0.12, height);
  kit.bar(
    "trim",
    [a[0], a[1], z + height + 0.03],
    [b[0], b[1], z + height + 0.03],
    0.2,
    0.07,
    {
      tint: 0.82,
    },
  );
  const posts = Math.round(length / 3);
  for (let i = 0; i <= posts; i += 1) {
    const t = i / posts;
    const x = from[0] + (to[0] - from[0]) * t,
      y = from[1] + (to[1] - from[1]) * t;
    kit.box(
      "fence",
      [x - 0.1, y - 0.1, z],
      [x + 0.1, y + 0.1, z + height + 0.02],
    );
  }
}
