import * as THREE from "three";
import type { ElementRange, Scene, XYZ, WallMode } from "./scene";

export interface PickedElement {
  id: string;
  category?: string;
  floor_id?: string | null;
  style?: string;
}

export function resolvePickedElement(hit: {
  object: THREE.Object3D;
  faceIndex?: number | null;
}): PickedElement | null {
  const data = hit.object.userData as {
    layer?: string;
    isMergedSurface?: boolean;
    elementRanges?: ElementRange[];
  };
  if (data.isMergedSurface) {
    const ranges = data.elementRanges;
    if (!Array.isArray(ranges) || typeof hit.faceIndex !== "number") {
      // Legacy scenes without triangle-range metadata must not guess a logical BIM ID.
      return null;
    }
    for (const r of ranges) {
      if (hit.faceIndex >= r.start && hit.faceIndex < r.start + r.count) {
        return {
          id: r.id,
          category: r.category ?? data.layer,
          floor_id: r.floor_id ?? null,
          style: data.layer,
        };
      }
    }
    return null;
  }
  return hit.object.name
    ? { id: hit.object.name, category: data.layer, style: data.layer }
    : null;
}

const colors: Record<string, string> = {
  slab_interior: "#cbd5da",
  wall_int: "#faf8f3",
  wall_ext: "#f4ede0",
  frame: "#30465a",
  glass: "#70c9da",
  door_leaf: "#be875c",
  col_plastered: "#dadbd9",
  trim_band: "#aac1ca",
  stair_wood: "#c49067",
  stair: "#d6dce2",
  roof: "#36414d",
  soffit: "#bc8a58",
  foundation: "#4e959c",
  lighting: "#ffcd28",
  power: "#ed3b41",
  sanitary: "#00b5d9",
};
const mep = new Set(["lighting", "power", "sanitary"]);
export function metricBox(center: XYZ, size: XYZ) {
  if (
    !size.every((v) => Number.isFinite(v) && v > 0) ||
    !center.every(Number.isFinite)
  )
    throw new Error("Invalid box");
  return new THREE.BoxGeometry(...size).translate(...center);
}
export function metricCylinder(a: XYZ, b: XYZ, r: number) {
  const from = new THREE.Vector3(...a),
    to = new THREE.Vector3(...b);
  const axis = to.clone().sub(from),
    len = axis.length();
  if (
    !a.every(Number.isFinite) ||
    !b.every(Number.isFinite) ||
    !Number.isFinite(r) ||
    r <= 0 ||
    len <= 0
  )
    throw new Error("Invalid axis");
  const q = new THREE.Quaternion().setFromUnitVectors(
    new THREE.Vector3(0, 1, 0),
    axis.normalize(),
  );
  const mid = from.lerp(to, 0.5);
  return new THREE.CylinderGeometry(r, r, len, 16)
    .applyQuaternion(q)
    .translate(mid.x, mid.y, mid.z);
}
export function buildModel(s: Scene) {
  const root = new THREE.Group();
  root.name = s.lineage.design_run_id;
  root.userData = {
    spec: s.lineage.spec_id,
    units: "m",
    status: "preliminary",
    missing_z: s.layers.missing_z,
  };
  function add(
    g: THREE.BufferGeometry,
    style: string,
    id = style,
    ranges?: ElementRange[],
    isMergedSurface = false,
  ) {
    const color = colors[style.replace(/^roof\//, "")] ?? "#b1bcc6";
    const mat = new THREE.MeshStandardMaterial({
      color,
      side: THREE.DoubleSide,
      roughness: 0.8,
    });
    const m = new THREE.Mesh(g, mat);
    m.name = id;
    m.userData.layer = style;
    if (isMergedSurface) {
      m.userData.isMergedSurface = true;
      if (ranges) m.userData.elementRanges = ranges;
    }
    if (mep.has(style)) {
      mat.emissive.set(color);
      mat.emissiveIntensity = 0.55;
      m.renderOrder = 3;
    }
    root.add(m);
  }
  for (const [style, coords] of Object.entries(s.surfaces)) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(coords, 3));
    g.computeVertexNormals();
    add(g, style, style, s.element_ranges?.[style], true);
  }
  for (const f of s.foundations)
    add(
      metricBox(
        [...f.center_m, f.top_z_m - f.depth_m / 2],
        [f.width_m, f.length_m, f.depth_m],
      ),
      "foundation",
      f.id,
    );
  for (const p of s.pedestals)
    add(
      metricBox(
        [p.x_m, p.y_m, p.z_bottom_m + p.height_m / 2],
        [p.width_m, p.depth_m, p.height_m],
      ),
      "foundation",
      p.id,
    );
  for (const key of ["lighting", "power"] as const) {
    for (const d of s.layers[key]) {
      if (d.z_m == null) continue;
      const z = d.z_m;
      // Coordination glyphs only. No physical equipment envelope is implied.
      const geometry =
        key === "power"
          ? metricBox([d.x_m, d.y_m, z], [0.16, 0.16, 0.16])
          : metricCylinder(
              [d.x_m, d.y_m, z - 0.06],
              [d.x_m, d.y_m, z + 0.06],
              0.12,
            );
      add(geometry, key, d.label || d.id);
    }
  }
  for (const r of s.layers.xyz)
    r.points.slice(1).forEach((end, i) => {
      const start = r.points[i]!;
      if (start.some((v, j) => v !== end[j]))
        add(metricCylinder(start, end, r.dn_mm / 2000), "sanitary", r.id);
    });
  return root;
}
export function disposeModel(root: THREE.Group) {
  for (const m of root.children)
    if (m instanceof THREE.Mesh) {
      m.geometry.dispose();
      m.material.dispose();
    }
}
export type Options = {
  wall: WallMode;
  section: boolean;
  cut: number;
  level: number;
  power: boolean;
  lighting: boolean;
  sanitary: boolean;
  roof: boolean;
};
export function applyView(root: THREE.Group, options: Options) {
  const planes = options.section
    ? [new THREE.Plane(new THREE.Vector3(-1, 0, 0), options.cut)]
    : [];
  const top = new THREE.Plane(
    new THREE.Vector3(0, 0, -1),
    options.level + 1.45,
  );
  const ghost = options.wall === "translucent";
  for (const m of root.children) {
    if (!(m instanceof THREE.Mesh)) continue;
    const key = m.userData.layer as string;
    const isWall = [
      "wall_ext",
      "wall_int",
      "frame",
      "glass",
      "soffit", // Window sills. Eaves are grouped separately under roof/soffit.
      "door_leaf",
      "trim_band",
      "col_plastered",
    ].includes(key);
    const isRoof = key.startsWith("roof/");
    const overlay = mep.has(key);
    m.visible = overlay
      ? options[key as "power" | "lighting" | "sanitary"]
      : isRoof
        ? options.roof
        : !(options.wall === "down" && isWall);
    const mat = m.material as THREE.MeshStandardMaterial;
    mat.opacity = overlay ? 1 : ghost ? 0.2 : key === "glass" ? 0.48 : 1;
    mat.transparent = mat.opacity < 1 || overlay;
    mat.depthTest = !overlay;
    mat.depthWrite = !mat.transparent;
    mat.clippingPlanes = options.wall === "cutaway" ? [...planes, top] : planes;
    mat.needsUpdate = true;
  }
}
export async function exportModel(s: Scene) {
  const { GLTFExporter } =
    await import("three/examples/jsm/exporters/GLTFExporter.js");
  // Export the complete model independent of camera, clipping and layer visibility.
  const g = buildModel(s);
  try {
    g.rotation.x = -Math.PI / 2;
    g.updateMatrixWorld(true);
    const bytes = await new GLTFExporter().parseAsync(g, { binary: true });
    if (!(bytes instanceof ArrayBuffer)) throw new Error("GLB");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob([bytes], { type: "model/gltf-binary" }),
    );
    link.download = "SCAFFOLD-" + s.lineage.design_run_id + ".glb";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  } finally {
    disposeModel(g);
  }
}
