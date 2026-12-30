import { Box3, MathUtils, Vector3 } from "three";
import type { Scene } from "./scene";

export const views = {
  cover: "มุมปก",
  front: "ด้านหน้า",
  left: "ด้านซ้าย",
  right: "ด้านขวา",
  rear: "ด้านหลัง",
  frontLeft: "เฉียงหน้าซ้าย",
  frontRight: "เฉียงหน้าขวา",
  rearLeft: "เฉียงหลังซ้าย",
  rearRight: "เฉียงหลังขวา",
  low: "มุมเสย",
  overview: "มองเฉียงจากด้านบน",
  top: "มองจากด้านบน",
};
export type View = keyof typeof views;

// Work in source metres, Z up. Hidden utilities and below-grade foundations
// must not shrink the exterior framing. No camera transform touches the model.
export function exteriorBounds(s: Scene) {
  const box = new Box3();
  const p = new Vector3();
  for (const coords of Object.values(s.surfaces))
    for (let i = 0; i < coords.length; i += 3)
      box.expandByPoint(p.fromArray(coords, i));
  return box;
}

export function houseCamera(
  box: Box3,
  side: Scene["parking_side"],
  view: View,
  aspect: number,
  fov: number,
  archetype?: string,
) {
  const hand = side === "right" ? 1 : -1;
  const tilt = Math.min(1, aspect / 1.55);
  const directions: Record<View, [number, number, number]> = {
    cover: side
      ? archetype === "SC-1F-MUJI"
        ? [1.14 * hand, -1, -0.112 * tilt]
        : [0.38 * hand, -1, -0.065 * tilt]
      : [0.68, -0.85, 0.67],
    front: [0, -1, 0],
    rear: [0, 1, 0],
    left: [-1, 0, 0],
    right: [1, 0, 0],
    frontLeft: [-1, -1, 0.14],
    frontRight: [1, -1, 0.14],
    rearLeft: [-1, 1, 0.14],
    rearRight: [1, 1, 0.14],
    low: [0.6 * hand, -1, -0.105 * tilt],
    overview: [-0.68 * hand, -0.85, 0.67],
    top: [0, -0.0001, 1],
  };
  return fitCamera(box, new Vector3(...directions[view]), aspect, fov);
}

/** Frame a box from any direction. `toward` points from the box to the eye. */
export function fitCamera(
  box: Box3,
  toward: Vector3,
  aspect: number,
  fov: number,
) {
  const back = toward.clone().normalize();
  const right = new Vector3(-back.y, back.x, 0).normalize();
  const up = back.clone().cross(right);
  const target = box.getCenter(new Vector3());
  const slope = Math.tan(MathUtils.degToRad(fov / 2));
  const sx = slope * aspect * 0.91,
    sy = slope * 0.83;
  // Intersect the camera frustum constraints from all eight corners, then
  // center the feasible interval. Accounts for the depth of projecting eaves.
  let l = -Infinity,
    r = -Infinity,
    t = -Infinity,
    b = -Infinity;
  for (const x of [box.min.x, box.max.x])
    for (const y of [box.min.y, box.max.y])
      for (const z of [box.min.z, box.max.z]) {
        const p = new Vector3(x, y, z).sub(target);
        const depth = p.dot(back);
        l = Math.max(l, depth - p.dot(right) / sx);
        r = Math.max(r, depth + p.dot(right) / sx);
        b = Math.max(b, depth - p.dot(up) / sy);
        t = Math.max(t, depth + p.dot(up) / sy);
      }
  const distance = Math.max(1, (l + r) / 2, (b + t) / 2);
  target
    .addScaledVector(right, ((r - l) * sx) / 2)
    .addScaledVector(up, ((t - b) * sy) / 2);
  return {
    target,
    position: target.clone().addScaledVector(back, distance),
    distance,
  };
}
