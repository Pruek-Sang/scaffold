import * as THREE from "three";
import type { ElementRange, Scene, SiteNode, XYZ, WallMode } from "./scene";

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
    /** What the part is, when its layer holds more than one kind. */
    category?: string;
    floor_id?: string;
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
    ? {
        id: hit.object.name,
        category: data.category ?? data.layer,
        style: data.layer,
        ...(data.floor_id ? { floor_id: data.floor_id } : {}),
      }
    : null;
}

export const colors: Record<string, string> = {
  beam: "#8fa3b0",
  ceiling: "#f1eee6",
  slab_interior: "#d6ccba",
  slab_carport: "#c2bdb4",
  concrete: "#d4cbb9",
  parapet_cap: "#454549",
  wall_int: "#faf8f3",
  wall_ext: "#f4ede0",
  frame: "#393332",
  glass: "#779398",
  door_leaf: "#a25e31",
  col_plastered: "#efe8da",
  trim_band: "#d8d1c4",
  stair_wood: "#c49067",
  stair: "#d6dce2",
  roof: "#57565b",
  soffit: "#ae7141",
  foundation: "#4e959c",
  lintel: "#c98a5a",
  sill_beam: "#c98a5a",
  lintel_post: "#8f9fb3",
  furn_wood: "#a3754d",
  furn_fabric: "#858f9e",
  furn_bedding: "#ede8de",
  furn_ceramic: "#f5f7fa",
  furn_counter: "#c9c4ba",
  lighting: "#ffcd28",
  power: "#ed3b41",
  sanitary: "#00b5d9",
  hot_water: "#ff5a2b",
  conduits: "#c33273",
  site: "#00866b",
  cooling: "#7257d6",
  communication: "#0b6e99",
};
/** One colour for each pipe system, in the house and on the site. */
export const pipeTints: Record<string, string> = {
  supply: "#1179cd",
  drain: "#00866b",
  soil: "#5a4632",
  vent: "#c27a3a",
  storm: "#5b6fb5",
};
const inWall = new Set(["lintel", "sill_beam", "lintel_post"]);
const mep = new Set([
  "lighting",
  "power",
  "sanitary",
  "hot_water",
  "site",
  "conduits",
  "cooling",
  "communication",
]);
/**
 * The hit a click means. Pipes, ducts and site work win over the surface in
 * front of them. Lintels, sill beams and posts share their faces with the wall
 * around them, so one click lands on both at one distance.
 */
export function clickedHit<
  T extends { distance: number; object: THREE.Object3D },
>(hits: T[]): T | undefined {
  const layer = (hit: T) => hit.object.userData.layer as string;
  return (
    hits.find((h) =>
      ["site", "conduits", "cooling", "communication", "sanitary"].includes(
        layer(h),
      ),
    ) ??
    hits.find(
      (h) => inWall.has(layer(h)) && h.distance - hits[0]!.distance < 0.001,
    ) ??
    hits[0]
  );
}
// Illustrative finishes only. Derive them from metre coordinates on existing
// faces so toggling a finish cannot move an opening or change picking or BOQ.
function displayFinish(
  mat: THREE.MeshStandardMaterial,
  style: string,
  muji: boolean,
  neutral: boolean,
) {
  const wood = style === "door_leaf" || style === "roof/soffit";
  const seam = muji && style === "roof/roof";
  const finish = neutral ? "plain" : wood ? "timber" : seam ? "seam" : "plain";
  mat.customProgramCacheKey = () => finish;
  mat.onBeforeCompile = (shader) => {
    if (finish === "plain") return;
    const varying = "varying vec3 vMetric;\nvarying vec3 vFace;\n";
    shader.vertexShader =
      varying +
      shader.vertexShader.replace(
        "#include <begin_vertex>",
        "#include <begin_vertex>\nvMetric = position; vFace = normal;",
      );
    const pattern =
      finish === "timber"
        ? `
      float along = abs(vFace.x) > 0.5 ? vMetric.y : vMetric.x;
      float height = abs(vFace.z) > 0.5 ? vMetric.y : vMetric.z;
      float board = along / 0.135;
      float grain = along * 235.0 + sin(height * 3.0 + board) * 2.0;
      float groove = smoothstep(0.0, max(0.025, fwidth(board)), abs(fract(board + 0.5)-0.5));
      diffuseColor.rgb *= (0.96 + 0.08*sin(floor(board)*39.1) + 0.05*sin(grain)) * mix(0.76,1.0,groove);
    `
        : `
      float sheet = vMetric.x / 0.38;
      float rib = abs(fract(sheet+0.5)-0.5);
      float edge = smoothstep(0.012, 0.025 + fwidth(sheet), rib);
      if (abs(vFace.z) > 0.2 && abs(vFace.z) < 0.999)
        diffuseColor.rgb *= mix(0.32, 1.0, edge);
    `;
    shader.fragmentShader =
      varying +
      shader.fragmentShader.replace(
        "#include <color_fragment>",
        "#include <color_fragment>\n" + pattern,
      );
  };
}
export function metricBox(center: XYZ, size: XYZ) {
  if (
    !size.every((v) => Number.isFinite(v) && v > 0) ||
    !center.every(Number.isFinite)
  )
    throw new Error("Invalid box");
  return new THREE.BoxGeometry(...size).translate(...center);
}
/** A body with a size in the run is drawn at that size. Any other point stays a small ball. */
export function siteNodeGeometry(node: SiteNode) {
  const { x_m: x, y_m: y, level_m: z } = node;
  const low = node.bottom_m;
  const high = node.top_m;
  if (node.diameter_m && low !== undefined && high !== undefined)
    return metricCylinder([x, y, low], [x, y, high], node.diameter_m / 2);
  if (node.side_m) {
    // The cover of a chamber is at the assumed ground level.
    const base = z - 0.1;
    if (base < 0)
      return metricBox([x, y, base / 2], [node.side_m, node.side_m, -base]);
  }
  return new THREE.SphereGeometry(0.08, 12, 8).translate(x, y, z);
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
export function buildModel(s: Scene, study = true) {
  const root = new THREE.Group();
  root.name = s.lineage.design_run_id;
  root.userData = {
    spec: s.lineage.spec_id,
    units: "m",
    status: "preliminary",
    archetype: s.archetype_id,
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
    m.castShadow = !mep.has(style) && style !== "glass";
    m.receiveShadow = !mep.has(style);
    mat.clipShadows = true;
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
    return m;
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
  // One layer switch covers both, but a pedestal is not its footing. A post
  // whose host is no footing stands on a ground beam and carries a landing.
  const footings = new Set(s.foundations.map((f) => f.code));
  for (const p of s.pedestals) {
    const category =
      p.footing_code && !footings.has(p.footing_code)
        ? "landing_post"
        : "pedestal";
    add(
      metricBox(
        [p.x_m, p.y_m, p.z_bottom_m + p.height_m / 2],
        [p.width_m, p.depth_m, p.height_m],
      ),
      "foundation",
      p.id,
    ).userData.category = category;
  }
  for (const p of s.lintels ?? []) {
    const turn = Math.atan2(
      p.end_m[1] - p.start_m[1],
      p.end_m[0] - p.start_m[0],
    );
    add(
      metricBox([0, 0, p.height_m / 2], [p.length_m, p.width_m, p.height_m])
        .rotateZ(turn)
        .translate(
          (p.start_m[0] + p.end_m[0]) / 2,
          (p.start_m[1] + p.end_m[1]) / 2,
          p.z_bottom_m,
        ),
      p.kind,
      p.id,
    ).userData.floor_id = p.floor_id;
  }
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
      add(geometry, key, d.id);
    }
  }
  for (const r of s.layers.xyz)
    r.points.slice(1).forEach((end, i) => {
      const start = r.points[i]!;
      if (!start.some((v, j) => v !== end[j])) return;
      const m = add(
        metricCylinder(start, end, r.dn_mm / 2000),
        "sanitary",
        r.id,
      );
      const tint = pipeTints[r.system];
      Object.assign(m.userData, { floor_id: r.floor_id, tint });
      if (tint) {
        m.material.color.set(tint);
        m.material.emissive.set(tint);
      }
    });
  for (const unit of s.layers.cooling_units ?? []) {
    const outline = new THREE.Shape(
      unit.footprint_m.map(([x, y]) => new THREE.Vector2(x, y)),
    );
    const m = add(
      new THREE.ExtrudeGeometry(outline, {
        depth: unit.height_m,
        bevelEnabled: false,
      }).translate(0, 0, unit.z_m),
      "cooling",
      unit.id,
    );
    Object.assign(m.userData, { floor_id: unit.floor_id });
  }
  const tints: Record<string, string> = {
    ...pipeTints,
    condensate: "#3f9dc4",
    refrigerant: colors.cooling!,
    data_tv: colors.communication!,
    wifi: "#2e7d32",
    cctv: "#b3261e",
    entry: "#6a1b9a",
    rack: "#37474f",
  };
  for (const [layer, routes] of [
    ["conduits", s.layers.conduits],
    ["site", s.layers.site_routes],
    ["cooling", s.layers.cooling_routes],
    ["communication", s.layers.communication_routes],
  ] as const) {
    for (const r of routes ?? []) {
      const tint =
        "system" in r
          ? (tints[r.system] ?? colors.site)
          : r.layer === "lighting"
            ? "#bd7814"
            : colors.conduits;
      // Bare copper is under 1 cm. Draw the wrapped pair, so that it can be seen.
      const radius =
        layer === "cooling"
          ? 0.02
          : layer === "communication"
            ? Math.max(r.dn_mm / 2000, 0.01)
            : r.dn_mm / 2000;
      for (let i = 1; i < r.points.length; i++) {
        const m = add(
          metricCylinder(r.points[i - 1]!, r.points[i]!, radius),
          layer,
          r.id,
        );
        Object.assign(m.userData, {
          floor_id: r.floor_id,
          from: r.from,
          to: r.to,
          length_m: r.length_m,
          nominal_mm: r.dn_mm,
          tint,
        });
        m.material.color.set(tint!);
        m.material.emissive.set(tint!);
      }
    }
  }
  // A place to coordinate. The box is a symbol, not the size of a product.
  for (const spot of s.layers.communication_points ?? []) {
    const size: XYZ =
      spot.kind === "rack" ? [0.3, 0.3, 0.35] : [0.14, 0.14, 0.14];
    const m = add(
      metricBox([spot.x_m, spot.y_m, spot.z_m], size),
      "communication",
      spot.id,
    );
    Object.assign(m.userData, {
      floor_id: spot.floor_id,
      anchor: true,
      tint: tints[spot.kind],
    });
  }
  for (const node of s.layers.site_nodes ?? []) {
    const m = add(siteNodeGeometry(node), "site", node.id);
    Object.assign(m.userData, { floor_id: node.floor_id, anchor: true });
  }
  // Study routes. They never enter the exported model, because no arrangement is chosen.
  if (study)
    for (const [arrangement, pipes] of Object.entries(s.layers.hot_water ?? {}))
      for (const r of pipes)
        r.points.slice(1).forEach((end, i) => {
          const start = r.points[i]!;
          if (!start.some((v, j) => v !== end[j])) return;
          add(metricCylinder(start, end, r.dn_mm / 2000), "hot_water", r.id);
          root.children.at(-1)!.userData.arrangement = arrangement;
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
  neutral?: boolean;
  foundation?: boolean;
  hot?: string;
  site?: boolean;
  conduits?: boolean;
  cooling?: boolean;
  communication?: boolean;
  focusRoute?: string;
};
export const clayColors: Record<string, string> = {
  wall_ext: "#ebe9e2",
  wall_int: "#f0eee8",
  col_plastered: "#e7e5de",
  concrete: "#dcd9d0",
  slab_interior: "#e2dfd7",
  roof: "#d4d1c8",
  trim_band: "#d9d6ce",
  soffit: "#cfcbc2",
  door_leaf: "#c8c4ba",
  stair: "#c4c0b6",
  frame: "#ada99f",
  glass: "#c6d0d7",
  furn_wood: "#d6d1c7",
  furn_fabric: "#cbc7be",
  furn_bedding: "#eae7e0",
  furn_ceramic: "#f2f0eb",
  furn_counter: "#dedad1",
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
    m.visible =
      key === "foundation"
        ? (options.foundation ?? true)
        : overlay
          ? key === "hot_water"
            ? options.sanitary && options.hot === m.userData.arrangement
            : !!options[
                key as
                  | "power"
                  | "lighting"
                  | "sanitary"
                  | "site"
                  | "conduits"
                  | "cooling"
                  | "communication"
              ]
          : isRoof
            ? options.roof
            : inWall.has(key)
              ? // Solid walls cover them, and their faces lie on the wall faces.
                options.wall === "down" || ghost
              : !(options.wall === "down" && isWall);
    const mat = m.material as THREE.MeshStandardMaterial;
    const neutral = !!options.neutral && !overlay;
    const style = key.replace(/^roof\//, "");
    const tone = neutral
      ? (clayColors[style] ?? "#e5e3dc")
      : (colors[style] ?? "#b1bcc6");
    const route = [
      "conduits",
      "site",
      "sanitary",
      "cooling",
      "communication",
    ].includes(key);
    const focused = route && m.name === options.focusRoute;
    mat.color.set(focused ? "#ff7151" : (m.userData.tint ?? tone));
    if (route) {
      mat.emissive.copy(mat.color);
      const order = key === "sanitary" ? 3 : 4;
      m.renderOrder = focused ? 6 : m.userData.anchor ? 5 : order;
    }
    const clayRough = style === "glass" ? 0.25 : 0.88;
    let matRough = 0.76;
    if (style === "roof") matRough = 0.43;
    else if (style === "glass") matRough = 0.17;
    mat.roughness = neutral ? clayRough : matRough;
    displayFinish(mat, key, root.userData.archetype === "SC-1F-MUJI", neutral);
    m.castShadow = !ghost && !overlay && key !== "glass";
    const glassAlpha = neutral ? 0.42 : 0.48;
    let alpha = 1;
    if (ghost && !overlay && !inWall.has(key)) alpha = 0.2;
    else if (key === "glass" && !overlay) alpha = glassAlpha;
    mat.opacity = route && options.focusRoute && !focused ? 0.16 : alpha;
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
  const g = buildModel(s, false);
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
