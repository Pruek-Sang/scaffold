import { describe, it, expect } from "vitest";
import * as THREE from "three";
import { validateScene, filterSectionHits, type Scene } from "./scene";
import {
  metricBox,
  metricCylinder,
  applyView,
  buildModel,
  disposeModel,
  resolvePickedElement,
} from "./model";

function sample(): Scene {
  return {
    project_id: "p",
    lineage: { design_run_id: "r", spec_id: "s" },
    schema: "scaffold.bim_3d_scene/1",
    units: "m",
    walls: [],
    storeys: [{ id: "f", floor_number: 1, elevation_m: 0 }],
    foundations: [],
    pedestals: [],
    surfaces: {
      wall_ext: [0, 0, 0, 1, 0, 0, 1, 1, 1],
      "roof/frame": [0, 0, 2, 1, 0, 2, 1, 1, 3],
    },
    layers: {
      power: [
        { id: "d", floor_id: "f", x_m: 1, y_m: 2, z_m: 0, label: "outlet" },
      ],
      lighting: [
        { id: "u", floor_id: "f", x_m: 2, y_m: 4, z_m: null, label: "pending" },
      ],
      fixtures: [],
      schematic_ids: [],
      missing_z: 2,
      xy: [
        {
          id: "plan",
          floor_id: "f",
          dn_mm: 50,
          system: "vent",
          points: [
            [0, 1, null],
            [2, 3, null],
          ],
        },
      ],
      xyz: [
        {
          id: "axis",
          floor_id: "f",
          dn_mm: 50,
          system: "vent",
          points: [
            [0, 1, 0],
            [2, 3, -0.1],
          ],
        },
      ],
    },
  };
}

describe("3D coordination", () => {
  it("keeps only sourced heights, including a measured zero", () => {
    const s = sample(),
      copy = structuredClone(s);
    const g = buildModel(validateScene(s, "p", "r"));
    expect(g.children.map((o) => o.name)).toEqual([
      "wall_ext",
      "roof/frame",
      "outlet",
      "axis",
    ]);
    expect(s).toEqual(copy);
    disposeModel(g);
  });
  it("rejects wrong lineage, invalid meshes and missing XYZ", () => {
    const s = sample();
    expect(() => validateScene(s, "other", "r")).toThrow();
    expect(() => validateScene(s, "p", "other")).toThrow();
    expect(() =>
      validateScene({ ...s, surfaces: { wall: [0, 1] } }, "p", "r"),
    ).toThrow();
    s.layers.xyz[0]!.points[0]![2] = NaN;
    expect(() => validateScene(s, "p", "r")).toThrow();
  });
  it("resolves metric extents for boxes and nonvertical axes", () => {
    const b = metricBox([1, 2, 3], [2, 4, 6]);
    b.computeBoundingBox();
    expect(b.boundingBox?.max.toArray()).toEqual([2, 4, 6]);
    const c = metricCylinder([1, 2, 3], [4, 2, 3], 0.05);
    c.computeBoundingBox();
    expect(c.boundingBox?.max.x).toBeCloseTo(4);
    expect(c.boundingBox?.max.z).toBeCloseTo(3.05);
    expect(() => metricCylinder([0, 1, 2], [0, 1, 2], 1)).toThrow();
    expect(() => metricBox([1, 2, 3], [2, 4, -6])).toThrow();
    b.dispose();
    c.dispose();
  });
  it("ignores clipped intersections and restores hidden layers", () => {
    const g = buildModel(sample());
    const wall = g.children[0] as THREE.Mesh<
      THREE.BufferGeometry,
      THREE.MeshStandardMaterial
    >;
    const options = {
      section: true,
      cut: 1,
      level: 0,
      power: false,
      lighting: false,
      sanitary: true,
      roof: false,
    };
    applyView(g, { ...options, wall: "cutaway" });
    const hits = [
      new THREE.Vector3(2, 0, 1),
      new THREE.Vector3(1, 2, 2),
      new THREE.Vector3(1, 0, 1),
    ].map((point) => ({ point }));
    expect(filterSectionHits(hits, wall.material.clippingPlanes!)).toEqual([
      hits[2],
    ]);
    expect(g.children.map((m) => m.visible)).toEqual([
      true,
      false,
      false,
      true,
    ]);
    applyView(g, { ...options, wall: "down" });
    expect(wall.visible).toBe(false);
    applyView(g, { ...options, wall: "translucent" });
    expect(wall.material.opacity).toBeLessThan(1);
    applyView(g, {
      ...options,
      wall: "up",
      section: false,
      power: true,
      roof: true,
    });
    expect(wall.material.clippingPlanes).toEqual([]);
    expect(g.children.every((m) => m.visible)).toBe(true);
    disposeModel(g);
  });
  it("resolves distinct BIM IDs from merged surface ranges", () => {
    const s = sample();
    const wallSouth = [0, 0, 0, 1, 0, 0, 1, 0, 2];
    const wallNorth = [0, 4, 0, 1, 4, 0, 1, 4, 2];
    s.surfaces.wall_ext = [...wallSouth, ...wallNorth];
    s.element_ranges = {
      wall_ext: [
        {
          start: 0,
          count: 1,
          id: "wall-south",
          category: "wall",
          floor_id: "f",
        },
        {
          start: 1,
          count: 1,
          id: "wall-north",
          category: "wall",
          floor_id: "f",
        },
      ],
    };
    const g = buildModel(validateScene(s, "p", "r"));
    const wallMesh = g.children[0]!;
    expect(resolvePickedElement({ object: wallMesh, faceIndex: 0 })).toEqual({
      id: "wall-south",
      category: "wall",
      floor_id: "f",
      style: "wall_ext",
    });
    expect(resolvePickedElement({ object: wallMesh, faceIndex: 1 })).toEqual({
      id: "wall-north",
      category: "wall",
      floor_id: "f",
      style: "wall_ext",
    });
    const outletMesh = g.children.find((m) => m.name === "outlet")!;
    const outletPick = resolvePickedElement({
      object: outletMesh,
      faceIndex: 0,
    });
    expect(outletPick?.id).toBe("outlet");
    disposeModel(g);

    const legacy = buildModel(validateScene(sample(), "p", "r"));
    const legacyMesh = legacy.children[0]!;
    const legacyPick = resolvePickedElement({
      object: legacyMesh,
      faceIndex: 0,
    });
    expect(legacyPick).toBeNull();
    disposeModel(legacy);

    const bad = {
      ...s,
      element_ranges: {
        wall_ext: [{ start: 0, count: 5, id: "wall-overflow" }],
      },
    };
    expect(() => validateScene(bad, "p", "r")).toThrow();
  });
});
