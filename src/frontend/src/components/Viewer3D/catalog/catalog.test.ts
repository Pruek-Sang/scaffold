import * as THREE from "three";
import { describe, expect, it } from "vitest";
import type { Scene } from "../scene";
import { buildCatalog, clearView, disposeCatalog } from "./index";
import { holesFor, sideOpenings } from "./parts";

/** One rectangular storey with a window in the rear wall and one in a side wall. */
function scene(archetype: string, side: "left" | "right", rearAt = 2): Scene {
  const pane = (a: number[], b: number[]) => [
    ...a,
    b[0]!,
    b[1]!,
    a[2]!,
    ...b,
    ...a,
    ...b,
    a[0]!,
    a[1]!,
    b[2]!,
  ];
  const walls: [number, number][] = [
    [0, 0],
    [12, 0],
    [12, 11],
    [0, 11],
  ];
  return {
    schema: "scaffold.bim_3d_scene/1",
    units: "m",
    project_id: "p",
    archetype_id: archetype,
    parking_side: side,
    lineage: { design_run_id: "r", spec_id: "s" },
    storeys: [{ id: "f", floor_number: 1, elevation_m: 0.5 }],
    walls: walls.map((start, i) => ({
      id: `w${i}`,
      floor_id: "f",
      start_m: start,
      end_m: walls[(i + 1) % 4]!,
      thickness_m: 0.1,
    })),
    surfaces: {
      glass: [
        ...pane([rearAt - 0.5, 11, 1.4], [rearAt + 0.5, 11, 2.5]),
        ...pane([0, 7.5, 1.4], [0, 8.5, 2.5]),
      ],
    },
    element_ranges: {
      glass: [
        { start: 0, count: 2, id: "rear", category: "window", floor_id: "f" },
        { start: 2, count: 2, id: "side", category: "window", floor_id: "f" },
      ],
    },
    foundations: [],
    pedestals: [],
    layers: {
      lighting: [],
      power: [],
      fixtures: [],
      missing_z: 0,
      schematic_ids: [],
      xyz: [],
      xy: [],
    },
  };
}

const centre = new THREE.Vector3(6, 5.5, 0);

describe("catalogue house", () => {
  it.each(["SC-1F-MUJI", "SC-2F-HIP"])(
    "stands %s on the requested hand",
    (archetype) => {
      const left = buildCatalog(scene(archetype, "left"), centre)!;
      const right = buildCatalog(scene(archetype, "right"), centre)!;
      // The visitor stands on the street, and the two hands are mirror images.
      expect(left.camera.eye.y).toBeLessThan(left.box.min.y);
      expect(left.camera.eye.x + right.camera.eye.x).toBeCloseTo(centre.x * 2);
      expect(left.box.min.x + right.box.max.x).toBeCloseTo(centre.x * 2);
      for (const house of [left, right]) {
        const middle = house.box.getCenter(new THREE.Vector3());
        expect(middle.x).toBeCloseTo(centre.x);
        // The frame reaches one metre further towards the street for the porch and steps.
        expect(house.box.max.y - middle.y).toBeGreaterThan(0);
        expect((house.box.min.y + 1 + house.box.max.y) / 2).toBeCloseTo(
          centre.y,
        );
        let triangles = 0;
        const seen = new Set<THREE.BufferGeometry>();
        house.root.traverse((part) => {
          if (!(part instanceof THREE.Mesh) || seen.has(part.geometry)) return;
          seen.add(part.geometry);
          const at = part.geometry.getAttribute("position");
          let broken = 0;
          for (let i = 0; i < at.array.length; i += 1)
            if (!Number.isFinite(at.array[i])) broken += 1;
          expect(broken).toBe(0);
          triangles += at.count / 3;
        });
        expect(triangles).toBeGreaterThan(1000);
        // Ordinary computers and the evidence runner draw this without a graphics card.
        expect(triangles).toBeLessThan(330_000);
        disposeCatalog(house.root);
      }
    },
    20_000, // Sculpts two complete houses.
  );

  it("shows no sculpted house for another design or an unknown hand", () => {
    expect(buildCatalog(scene("SC-1F-KAZE", "left"), centre)).toBeNull();
    const unknown = scene("SC-1F-MUJI", "left");
    delete unknown.parking_side;
    expect(buildCatalog(unknown, centre)).toBeNull();
  });

  it("never changes the model response", () => {
    const source = scene("SC-1F-MUJI", "left");
    const before = structuredClone(source);
    disposeCatalog(buildCatalog(source, centre)!.root);
    expect(source).toEqual(before);
  });

  it("moves the rear window when a room swap moves it", () => {
    const at = (rear: number, side: "left" | "right") =>
      sideOpenings(scene("SC-1F-MUJI", side, rear), 0).find(
        (o) => o.id === "rear",
      )!.along;
    expect(at(2, "left")).toBeCloseTo(2 / 12);
    expect(at(9, "left")).toBeCloseTo(9 / 12);
    // The right hand is sculpted in the same frame and mirrored afterwards.
    expect(at(2, "right")).toBeCloseTo(10 / 12);
    const found = sideOpenings(scene("SC-1F-MUJI", "right"), 0);
    expect(found.map((o) => [o.id, o.side])).toEqual([
      ["rear", "rear"],
      ["side", "right"],
    ]);
    const [hole] = holesFor(found, "rear", 0, 12, 0.5, 3);
    expect(hole![2] - hole![0]).toBeCloseTo(1.08);
    expect([hole![1], hole![3]]).toEqual([
      expect.closeTo(1.4),
      expect.closeTo(2.5),
    ]);
  });

  it("hides a boundary only for a visitor outside it", () => {
    const root = new THREE.Group();
    const wall = new THREE.Group();
    wall.userData = { edge: "left", limit: -2 };
    root.add(wall);
    // Only a change asks for new shadows.
    expect(clearView(root, new THREE.Vector3(-5, 0, 2))).toBe(true);
    expect(wall.visible).toBe(false);
    expect(clearView(root, new THREE.Vector3(-6, 0, 2))).toBe(false);
    expect(clearView(root, new THREE.Vector3(1, -10, 2))).toBe(true);
    expect(wall.visible).toBe(true);
  });
});
