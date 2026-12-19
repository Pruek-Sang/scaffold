import * as THREE from "three";
import type { Scene } from "../scene";
import { buildHip, hipCamera, hipSize } from "./hip";
import { belt, Leaves } from "./garden";
import { Kit, texture } from "./kit";
import { buildMuji, mujiCamera, mujiSize } from "./muji";
import { sky, treeline } from "./textures";

export { applyClay } from "./kit";

const houses = {
  "SC-1F-MUJI": {
    build: buildMuji,
    camera: mujiCamera,
    size: mujiSize,
    ground: 0.04,
    verge: -20,
  },
  "SC-2F-HIP": {
    build: buildHip,
    camera: hipCamera,
    size: hipSize,
    ground: -0.45,
    verge: -32,
  },
};
type House = keyof typeof houses;

export interface CatalogHouse {
  root: THREE.Group;
  /** House only, without the garden, for framing every preset view. */
  box: THREE.Box3;
  camera: { eye: THREE.Vector3; target: THREE.Vector3; spread: number };
  sun: THREE.Vector3;
}

/**
 * Presentation house shaped after the catalogue photograph.
 * It is a picture in three dimensions. Drawings, quantities, prices, IFC and GLB
 * keep reading the coordination model, which this group never touches.
 */
export function buildCatalog(
  s: Scene,
  centre: THREE.Vector3,
): CatalogHouse | null {
  const house = houses[s.archetype_id as House];
  if (!house || !s.parking_side) return null;
  const { size, ground } = house;
  const hand = s.parking_side === "right" ? -1 : 1;
  const root = new THREE.Group();
  root.name = "catalog";
  const inner = house.build(s);
  root.add(
    inner,
    backdrop(size.width),
    field(size.width),
    verge(size.width, house.verge),
  );
  root.scale.x = hand;
  root.position.set(
    centre.x - (hand * size.width) / 2,
    centre.y - size.depth / 2,
    ground,
  );
  root.updateMatrixWorld(true);
  const { eye, heading, tilt, spread } = house.camera;
  const yaw = THREE.MathUtils.degToRad(heading),
    pitch = THREE.MathUtils.degToRad(tilt);
  const from = new THREE.Vector3(...eye);
  const to = from
    .clone()
    .add(
      new THREE.Vector3(
        Math.sin(yaw) * Math.cos(pitch),
        Math.cos(yaw) * Math.cos(pitch),
        Math.sin(pitch),
      ).multiplyScalar(-eye[1] + size.depth * 0.3),
    );
  return {
    root,
    box: new THREE.Box3(
      new THREE.Vector3(0, -1, 0),
      new THREE.Vector3(size.width, size.depth, size.height),
    ).applyMatrix4(root.matrixWorld),
    camera: {
      eye: from.applyMatrix4(root.matrixWorld),
      target: to.applyMatrix4(root.matrixWorld),
      spread,
    },
    sun: new THREE.Vector3(0.66 * hand, -1, 0.56).normalize(),
  };
}

/**
 * Hide the boundary and trees on the side where the visitor stands outside the garden.
 * Returns whether anything appeared or disappeared, since shadows then need redrawing.
 */
export function clearView(root: THREE.Object3D, eye: THREE.Vector3) {
  let changed = false;
  root.traverse((part) => {
    const { edge, limit } = part.userData as { edge?: string; limit?: number };
    if (!edge || limit == null || !part.parent) return;
    const p = part.parent.worldToLocal(eye.clone());
    const inside = {
      left: p.x - limit,
      right: limit - p.x,
      rear: limit - p.y,
      front: p.y - limit,
    };
    const visible = inside[edge as keyof typeof inside] > 0.3;
    changed ||= visible !== part.visible;
    part.visible = visible;
  });
  return changed;
}

/** Trees across the street, seen past the house from the back garden. */
function verge(width: number, y: number) {
  const group = new THREE.Group();
  group.name = "verge";
  group.userData = { edge: "front", limit: y + 4 };
  // Short stretches, so the renderer skips those outside the picture.
  const from = -75,
    step = (width - 2 * from) / 6;
  for (let i = 0; i < 6; i += 1) {
    const kit = new Kit("verge"),
      leaves = new Leaves(8123 + i);
    belt(leaves, [from + i * step, y], [from + (i + 1) * step, y], 6.5);
    leaves.into(kit, "foliage");
    group.add(kit.build());
  }
  return group;
}

function backdrop(width: number) {
  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(160, 48, 24).rotateX(Math.PI / 2),
    new THREE.MeshBasicMaterial({
      map: texture(sky),
      side: THREE.BackSide,
      depthWrite: false,
      toneMapped: false,
    }),
  );
  dome.position.set(width / 2, 0, 0);
  dome.name = "sky";
  // Last of the solid parts, so only the open sky is painted.
  dome.renderOrder = 1;
  dome.raycast = () => {};
  return dome;
}

/** Ground out to the horizon, so a high view never ends at a cut edge. */
function field(width: number) {
  const land = new THREE.Mesh(
    new THREE.CircleGeometry(159, 64),
    new THREE.MeshStandardMaterial({ color: "#7f8a5c", roughness: 1 }),
  );
  land.position.set(width / 2, 0, -0.4);
  land.name = "land";
  land.renderOrder = 1;
  land.raycast = () => {};
  return land;
}

/** Soft reflections from the same sky. Trees stand on the horizon and warm paving lies below it. */
export function skyLight(gl: THREE.WebGLRenderer) {
  const world = new THREE.Scene();
  const dome = backdrop(0);
  dome.material.color.set("#fff9f2");
  world.add(dome);
  const trees = new THREE.Mesh(
    new THREE.CylinderGeometry(120, 120, 34, 48, 1, true).rotateX(Math.PI / 2),
    new THREE.MeshBasicMaterial({
      map: texture(treeline),
      side: THREE.BackSide,
    }),
  );
  trees.position.z = 5;
  world.add(trees);
  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(150, 32),
    new THREE.MeshBasicMaterial({ color: "#b0aba1" }),
  );
  ground.position.z = -4;
  world.add(ground);
  const generator = new THREE.PMREMGenerator(gl);
  const target = generator.fromScene(world, 0.02, 0.1, 400);
  generator.dispose();
  disposeCatalog(world);
  return target;
}

export function disposeCatalog(root: THREE.Object3D) {
  root.traverse((m) => {
    if (!(m instanceof THREE.Mesh)) return;
    m.geometry.dispose();
    (m.material as THREE.Material).dispose();
  });
}
