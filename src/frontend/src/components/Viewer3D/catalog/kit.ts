import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import * as paint from "./textures";

// Presentation geometry only. Units are metres: X to the right seen from the street, Y to the back, Z up.
export type P2 = [number, number];
export type P3 = [number, number, number];
type Axis = "x" | "y" | "z";
type Look = {
  color: string;
  label: string;
  map?: () => THREE.Texture;
  rough?: number;
  metal?: number;
  opacity?: number;
  glow?: number;
  twoSided?: boolean;
  env?: number;
};
export type Style = keyof typeof looks;

const looks = {
  white: { color: "#f3f0ea", label: "ผนังฉาบสีงาช้าง", map: paint.plaster },
  taupe: {
    color: "#aea79e",
    label: "ผนังฉาบสีเทาอมน้ำตาล",
    map: paint.plaster,
  },
  trim: { color: "#f7f5f0", label: "บัวปูนสีขาว", map: paint.plaster },
  base: { color: "#77736f", label: "ฐานผนังสีเทา", map: paint.concrete },
  concrete: { color: "#c9c4bb", label: "คอนกรีตขัด", map: paint.concrete },
  drive: { color: "#d2cdc4", label: "ลานคอนกรีต", map: paint.concrete },
  joint: { color: "#7d7972", label: "แนวรอยต่อพื้น" },
  pavers: { color: "#bdb9b4", label: "พื้นบล็อกปูถนน", map: paint.pavers },
  asphalt: { color: "#6f7072", label: "ถนน", map: paint.concrete },
  timber: {
    color: "#a56f48",
    label: "ไม้ตกแต่ง",
    map: paint.woodGrain,
    rough: 0.62,
  },
  timberDark: { color: "#55402f", label: "แผ่นรองหลังไม้", rough: 0.9 },
  teak: {
    color: "#b07e5b",
    label: "ไม้ระแนงโทนสัก",
    map: paint.woodGrain,
    rough: 0.62,
  },
  metal: {
    color: "#68696d",
    label: "หลังคาเมทัลชีท",
    rough: 0.6,
    metal: 0.15,
    env: 0.45,
  },
  tile: {
    color: "#9b9ca0",
    label: "กระเบื้องหลังคา",
    map: paint.roofTiles,
    rough: 0.78,
  },
  ridge: { color: "#898a8e", label: "ครอบสันหลังคา", rough: 0.75 },
  fascia: { color: "#4b4948", label: "เชิงชาย", rough: 0.6 },
  soffit: { color: "#dddddb", label: "ฝ้าชายคา", glow: 0.04 },
  black: {
    color: "#1f2021",
    label: "กรอบอะลูมิเนียมดำ",
    rough: 0.45,
    metal: 0.4,
  },
  glass: {
    color: "#474c50",
    label: "กระจก",
    rough: 0.04,
    metal: 0.6,
    opacity: 0.5,
    env: 1.5,
  },
  railGlass: {
    color: "#c5d6d8",
    label: "ราวกระจกใส",
    rough: 0.04,
    metal: 0.3,
    opacity: 0.2,
    env: 1.4,
  },
  curtain: { color: "#f4eee2", label: "ผ้าม่าน", glow: 0.14, twoSided: true },
  room: { color: "#c9ab86", label: "ผนังภายใน", glow: 0.22 },
  hall: { color: "#edc08a", label: "ผนังโถงบันได", glow: 1 },
  roomFloor: {
    color: "#a97a50",
    label: "พื้นไม้ภายใน",
    map: paint.woodGrain,
    glow: 0.12,
  },
  fabric: { color: "#cfc6b8", label: "เฟอร์นิเจอร์", glow: 0.08 },
  lamp: { color: "#ffe2b0", label: "โคมไฟ", glow: 1.6 },
  carWhite: {
    color: "#f1f2f3",
    label: "รถยนต์",
    rough: 0.2,
    metal: 0.1,
    env: 1.2,
  },
  carSilver: {
    color: "#b8bcc0",
    label: "รถยนต์",
    rough: 0.22,
    metal: 0.5,
    env: 1.3,
  },
  carDark: {
    color: "#3d4146",
    label: "รถยนต์",
    rough: 0.2,
    metal: 0.45,
    env: 1.4,
  },
  carGlass: {
    color: "#15191c",
    label: "กระจกรถ",
    rough: 0.06,
    metal: 0.5,
    env: 1.5,
  },
  tyre: { color: "#1b1b1c", label: "ยางรถ", rough: 0.9 },
  chrome: {
    color: "#d6d9dc",
    label: "ล้อแม็ก",
    rough: 0.25,
    metal: 0.8,
    env: 1.3,
  },
  grass: { color: "#8d9c5c", label: "สนามหญ้า", map: paint.lawn, rough: 1 },
  soil: { color: "#5b4a38", label: "ดินปลูก", rough: 1 },
  leaf: {
    color: "#eeeeee",
    label: "ต้นไม้",
    rough: 0.85,
    twoSided: true,
  },
  foliage: {
    color: "#eeeeee",
    label: "ต้นไม้",
    rough: 0.85,
    twoSided: true,
  },
  bark: { color: "#94836f", label: "ลำต้น", rough: 1 },
  fence: { color: "#bdb9b1", label: "รั้ว", map: paint.concrete },
} satisfies Record<string, Look>;

const clay: Partial<Record<Style, string>> = {
  metal: "#cfccc4",
  tile: "#cfccc4",
  ridge: "#c4c1b9",
  fascia: "#b5b2aa",
  timber: "#d3cec4",
  teak: "#d3cec4",
  timberDark: "#aaa69d",
  black: "#8f8c85",
  glass: "#c6d0d7",
  railGlass: "#c6d0d7",
  carGlass: "#9a9da0",
  tyre: "#8f8c85",
  grass: "#dbd8cf",
  leaf: "#d5d3ca",
  foliage: "#d5d3ca",
  asphalt: "#c4c1b9",
};

type Put = {
  grain?: Axis;
  tint?: number | THREE.Color;
  uv?: (p: Record<Axis, number>) => P2;
};

/** Collects parts by finish and joins each finish into one mesh. */
export class Kit {
  private parts = new Map<Style, THREE.BufferGeometry[]>();
  constructor(readonly name: string) {}

  put(style: Style, source: THREE.BufferGeometry, options: Put = {}) {
    const g = source.index ? source.toNonIndexed() : source;
    if (g !== source) source.dispose();
    if (!g.getAttribute("normal")) g.computeVertexNormals();
    const position = g.getAttribute("position"),
      normal = g.getAttribute("normal");
    const uv = new Float32Array(position.count * 2),
      color = new Float32Array(position.count * 3);
    const tint =
      options.tint instanceof THREE.Color
        ? options.tint
        : new THREE.Color().setScalar(options.tint ?? 1);
    const own = g.getAttribute("color");
    for (let i = 0; i < position.count; i += 1) {
      const p: Record<Axis, number> = {
        x: position.getX(i),
        y: position.getY(i),
        z: position.getZ(i),
      };
      const n: Record<Axis, number> = {
        x: Math.abs(normal.getX(i)),
        y: Math.abs(normal.getY(i)),
        z: Math.abs(normal.getZ(i)),
      };
      const face: Axis =
        n.z >= n.x && n.z >= n.y ? "z" : n.x >= n.y ? "x" : "y";
      let v: Axis = options.grain ?? (face === "z" ? "y" : "z");
      if (v === face) v = face === "z" ? "y" : "z";
      const u = (["x", "y", "z"] as Axis[]).find(
        (axis) => axis !== v && axis !== face,
      )!;
      uv.set(options.uv?.(p) ?? [p[u], p[v]], i * 2);
      color.set(
        own
          ? [own.getX(i), own.getY(i), own.getZ(i)]
          : [tint.r, tint.g, tint.b],
        i * 3,
      );
    }
    const clean = new THREE.BufferGeometry();
    clean.setAttribute("position", position);
    clean.setAttribute("normal", normal);
    clean.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    clean.setAttribute("color", new THREE.BufferAttribute(color, 3));
    const list = this.parts.get(style) ?? [];
    list.push(clean);
    this.parts.set(style, list);
  }

  /** Axis aligned block between two corners. */
  box(style: Style, a: P3, b: P3, options?: Put) {
    const size = a.map((v, i) => Math.abs(b[i]! - v)) as P3;
    const mid = a.map((v, i) => (b[i]! + v) / 2) as P3;
    this.put(style, new THREE.BoxGeometry(...size).translate(...mid), options);
  }

  /** Straight bar from a to b. `up` fixes the direction of its height. */
  bar(
    style: Style,
    a: P3,
    b: P3,
    width: number,
    height: number,
    options?: Put & { up?: P3 },
  ) {
    const from = new THREE.Vector3(...a),
      to = new THREE.Vector3(...b);
    const along = to.clone().sub(from);
    const length = along.length();
    along.normalize();
    const side = along
      .clone()
      .cross(new THREE.Vector3(...(options?.up ?? [0, 0, 1])));
    if (side.lengthSq() < 1e-9) side.set(1, 0, 0);
    side.normalize();
    const top = side.clone().cross(along);
    const frame = new THREE.Matrix4()
      .makeBasis(side, along, top)
      .setPosition(from.lerp(to, 0.5));
    this.put(
      style,
      new THREE.BoxGeometry(width, length, height).applyMatrix4(frame),
      options,
    );
  }

  tube(
    style: Style,
    a: P3,
    b: P3,
    r0: number,
    r1 = r0,
    sides = 10,
    options?: Put,
  ) {
    const from = new THREE.Vector3(...a),
      to = new THREE.Vector3(...b);
    const along = to.clone().sub(from);
    const g = new THREE.CylinderGeometry(r1, r0, along.length(), sides);
    g.applyQuaternion(
      new THREE.Quaternion().setFromUnitVectors(
        new THREE.Vector3(0, 1, 0),
        along.normalize(),
      ),
    );
    const mid = from.lerp(to, 0.5);
    this.put(style, g.translate(mid.x, mid.y, mid.z), options);
  }

  /**
   * Flat panel with openings. Plane "xz" faces the street and has its thickness in Y.
   * Plane "yz" faces sideways and has its thickness in X. Plane "xy" is horizontal.
   */
  panel(
    style: Style,
    plane: "xz" | "yz" | "xy",
    outline: P2[],
    from: number,
    to: number,
    holes: (P2[] | { circle: P2; r: number })[] = [],
    options?: Put & { curve?: number },
  ) {
    const shape = new THREE.Shape(outline.map((p) => new THREE.Vector2(...p)));
    for (const hole of holes) {
      const path = new THREE.Path();
      if (Array.isArray(hole))
        path.setFromPoints(hole.map((p) => new THREE.Vector2(...p)));
      else path.absarc(...hole.circle, hole.r, 0, Math.PI * 2, true);
      shape.holes.push(path);
    }
    const g = new THREE.ExtrudeGeometry(shape, {
      depth: to - from,
      bevelEnabled: false,
      curveSegments: options?.curve ?? 48,
    }).translate(0, 0, from);
    const u = new THREE.Vector3(),
      v = new THREE.Vector3(),
      w = new THREE.Vector3();
    if (plane === "yz") u.setY(1);
    else u.setX(1);
    if (plane === "xy") v.setY(1);
    else v.setZ(1);
    if (plane === "xz") w.setY(1);
    else if (plane === "yz") w.setX(1);
    else w.setZ(1);
    const frame = new THREE.Matrix4().makeBasis(u, v, w);
    g.applyMatrix4(frame);
    this.put(style, frame.determinant() < 0 ? flipped(g) : g, options);
  }

  /** Smooth skin over rounded rectangles placed along Y. */
  loft(
    style: Style,
    stations: {
      y: number;
      half: number;
      low: number;
      high: number;
      power?: number;
    }[],
    place: P3,
    turn = 0,
  ) {
    const around = 28;
    const points: number[] = [],
      index: number[] = [];
    for (const s of stations)
      for (let i = 0; i < around; i += 1) {
        const angle = (i / around) * Math.PI * 2;
        const e = 2 / (s.power ?? 4);
        const c = Math.cos(angle),
          d = Math.sin(angle);
        points.push(
          Math.sign(c) * Math.abs(c) ** e * s.half,
          s.y,
          (s.low + s.high) / 2 +
            (Math.sign(d) * Math.abs(d) ** e * (s.high - s.low)) / 2,
        );
      }
    for (let k = 0; k + 1 < stations.length; k += 1)
      for (let i = 0; i < around; i += 1) {
        const a = k * around + i,
          b = k * around + ((i + 1) % around);
        index.push(a, a + around, b, b, a + around, b + around);
      }
    for (const k of [0, stations.length - 1]) {
      const s = stations[k]!;
      points.push(0, s.y, (s.low + s.high) / 2);
      const centre = points.length / 3 - 1;
      for (let i = 0; i < around; i += 1) {
        const a = k * around + i,
          b = k * around + ((i + 1) % around);
        if (k) index.push(centre, b, a);
        else index.push(centre, a, b);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
    g.setIndex(index);
    g.rotateZ(turn).translate(...place);
    g.computeVertexNormals();
    this.put(style, g);
  }

  /** Vertical or horizontal cladding: separate boards over a dark backing. */
  slats(
    style: Style,
    plane: "xz" | "yz",
    area: [number, number, number, number],
    face: number,
    outward: 1 | -1,
    options: {
      pitch?: number;
      gap?: number;
      depth?: number;
      seed?: number;
      holes?: [number, number, number, number][];
    } = {},
  ) {
    const { pitch = 0.1, gap = 0.016, depth = 0.028, holes = [] } = options;
    const random = paint.seeded(options.seed ?? 7);
    const [a0, z0, a1, z1] = area;
    const count = Math.max(1, Math.round((a1 - a0) / pitch));
    const step = (a1 - a0) / count;
    const board = (
      s: number,
      e: number,
      low: number,
      high: number,
      tint: number,
    ) => {
      if (high - low < 0.01 || e - s < 0.004) return;
      const near = face,
        far = face + outward * depth;
      const p: P3 = plane === "xz" ? [s, near, low] : [near, s, low];
      const q: P3 = plane === "xz" ? [e, far, high] : [far, e, high];
      this.box(style, p, q, { grain: "z", tint });
    };
    for (let i = 0; i < count; i += 1) {
      const s = a0 + i * step + gap / 2,
        e = a0 + (i + 1) * step - gap / 2;
      const tint = 0.84 + 0.3 * random();
      // Split the board at the sides of an opening so its edge stays straight.
      const cuts = [...new Set([s, e, ...holes.flatMap((h) => [h[0], h[2]])])]
        .filter((c) => c >= s && c <= e)
        .sort((m, n) => m - n);
      for (let k = 0; k + 1 < cuts.length; k += 1) {
        const mid = (cuts[k]! + cuts[k + 1]!) / 2;
        const over = holes
          .filter((h) => mid > h[0] && mid < h[2])
          .sort((m, n) => m[1] - n[1]);
        let low = z0;
        for (const h of over) {
          board(cuts[k]!, cuts[k + 1]!, low, h[1], tint);
          low = h[3];
        }
        board(cuts[k]!, cuts[k + 1]!, low, z1, tint);
      }
    }
  }

  build() {
    const group = new THREE.Group();
    group.name = this.name;
    for (const [style, list] of this.parts) {
      const look: Look = looks[style];
      const g = mergeGeometries(list)!;
      list.forEach((part) => part.dispose());
      const map = look.map ? texture(look.map) : null;
      const m = new THREE.Mesh(
        g,
        new THREE.MeshStandardMaterial({
          color: look.color,
          map,
          vertexColors: true,
          roughness: look.rough ?? 0.92,
          metalness: look.metal ?? 0,
          envMapIntensity: look.env ?? matte,
          side: look.twoSided ? THREE.DoubleSide : THREE.FrontSide,
          transparent: look.opacity != null,
          opacity: look.opacity ?? 1,
          depthWrite: look.opacity == null,
          ...(look.glow
            ? {
                emissive: look.color,
                emissiveIntensity: look.glow,
                emissiveMap: map,
              }
            : {}),
        }),
      );
      m.name = look.label;
      const shiny = (look.rough ?? 0.92) <= 0.6;
      if (shiny) m.material.onBeforeCompile = mirrored;
      m.userData = { style, glow: look.glow ?? 0, map, shiny };
      m.castShadow =
        look.opacity == null && style !== "lamp" && style !== "foliage";
      m.receiveShadow = look.opacity == null;
      if (look.opacity != null) m.renderOrder = 2;
      group.add(m);
      if (look.opacity == null) group.add(veil(g, !!look.twoSided));
    }
    this.parts.clear();
    return group;
  }
}

/** Share of the sky light that reaches plaster, timber, paving and leaves. */
export const matte = 0.55;

/** Shiny parts take the whole sky from its reflection, so they skip the soft sky light of matte parts. */
function mirrored(shader: { fragmentShader: string }) {
  shader.fragmentShader = shader.fragmentShader.replace(
    "#include <lights_fragment_begin>",
    "#undef USE_LIGHT_PROBES\n#include <lights_fragment_begin>",
  );
}

/** Give the sky reflection to the shiny parts, or take it away. */
export function reflect(root: THREE.Object3D, sky: THREE.Texture | null) {
  root.traverse((m) => {
    if (!(m instanceof THREE.Mesh) || !m.userData.shiny) return;
    const mat = m.material as THREE.MeshStandardMaterial;
    mat.envMap = sky;
    mat.needsUpdate = true;
  });
}

/**
 * Depth only, drawn before the colours. Leaves and walls hide one another many times
 * over, and this way each pixel is lit once. It sits a hair behind its own surface.
 */
function veil(g: THREE.BufferGeometry, twoSided: boolean) {
  const m = new THREE.Mesh(
    g,
    new THREE.MeshBasicMaterial({
      colorWrite: false,
      side: twoSided ? THREE.DoubleSide : THREE.FrontSide,
      polygonOffset: true,
      polygonOffsetFactor: 1,
      polygonOffsetUnits: 1,
    }),
  );
  m.renderOrder = -1;
  m.raycast = () => {};
  return m;
}

function flipped(g: THREE.BufferGeometry) {
  const plain = g.index ? g.toNonIndexed() : g;
  for (const name of ["position", "normal", "uv"]) {
    const at = plain.getAttribute(name);
    if (!at) continue;
    const width = at.itemSize,
      data = at.array;
    for (let i = 0; i < at.count; i += 3)
      for (let k = 0; k < width; k += 1) {
        const b = (i + 1) * width + k,
          c = (i + 2) * width + k;
        [data[b], data[c]] = [data[c]!, data[b]!];
      }
  }
  return plain;
}

const cache = new Map<() => THREE.Texture, THREE.Texture>();
/** Textures are small and shared by every visit to the viewer. */
export function texture(make: () => THREE.Texture) {
  let map = cache.get(make);
  if (!map) cache.set(make, (map = make()));
  return map;
}

/** One plain tone for checking the shape. */
export function applyClay(root: THREE.Object3D, on: boolean) {
  root.traverse((m) => {
    if (!(m instanceof THREE.Mesh) || !m.userData.style) return;
    const style = m.userData.style as Style;
    const mat = m.material as THREE.MeshStandardMaterial;
    const map = on ? null : (m.userData.map as THREE.Texture | null);
    mat.color.set(on ? (clay[style] ?? "#ebe8e0") : looks[style].color);
    mat.map = map;
    mat.emissiveMap = map;
    mat.vertexColors = !on;
    mat.emissiveIntensity = on ? 0 : (m.userData.glow as number);
    mat.needsUpdate = true;
  });
}
